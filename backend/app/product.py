"""Deterministic, evidence-based issue and pull-request checks."""

import re
from urllib.parse import urlsplit

from app.integrations.github import GitHubClient, GitHubIntegrationError, GitHubInvalidResponse
from app.schemas.issues import RepositoryIssue
from app.schemas.product import ExplorerResponse, ExploredIssue, PRReport, ReadinessCheck, Suitability


def suitability(issue: RepositoryIssue) -> Suitability:
    labels = [label.name.lower().strip() for label in issue.labels]
    beginner = [label for label in labels if label in ("good first issue", "good-first-issue", "beginner", "first-timers-only")]
    if beginner:
        return Suitability(kind="explicit_label", reasons=[
            "Maintainer label: " + ", ".join(beginner) + ".",
            "A label is a starting signal. Review the issue and project guidance before committing.",
        ])
    reasons = []
    narrow = [label for label in labels if label in ("documentation", "docs", "typo")]
    if narrow:
        reasons.append("Documentation-related label: " + ", ".join(narrow) + ".")
    if issue.body and re.search(r"\b(reproduce|reproduction|steps to reproduce|expected behavior)\b", issue.body, re.I):
        reasons.append("The description includes a reproduction or expected-behavior signal.")
    if reasons:
        return Suitability(kind="appears_approachable", reasons=reasons + [
            "These signals do not establish difficulty or guarantee a good fit.",
        ])
    return Suitability(kind="unspecified", reasons=["No explicit beginner label or recognized approachability signal was found."])


def explore(client: GitHubClient, owner: str, repo: str, state: str, limit: int) -> ExplorerResponse:
    client.get_public_default_branch(owner, repo)
    issues = client.list_issues(owner, repo, state, limit)
    return ExplorerResponse(issues=[ExploredIssue(issue=i, suitability=suitability(i)) for i in issues],
                            state=state, limit=limit)


def parse_pr_url(value: str) -> tuple[str, str, int]:
    try:
        parsed = urlsplit(value)
    except ValueError as error:
        raise ValueError("Use a public GitHub pull request URL.") from error
    match = re.fullmatch(r"/([A-Za-z0-9_][A-Za-z0-9_.-]{0,99})/([A-Za-z0-9_][A-Za-z0-9_.-]{0,99})/pull/([1-9][0-9]{0,9})/?", parsed.path)
    if parsed.scheme != "https" or parsed.netloc != "github.com" or parsed.query or parsed.fragment or not match:
        raise ValueError("Use a public GitHub pull request URL.")
    return match[1], match[2], int(match[3])


def _check(name: str, status: str, explanation: str) -> ReadinessCheck:
    return ReadinessCheck(name=name, status=status, explanation=explanation)


def _description_checks(body: str) -> list[ReadinessCheck]:
    return [
        _check("Description", "present" if body.strip() else "missing", "A nonempty description is supplied." if body.strip() else "Add a description of the change."),
        _check("Testing details", "present" if re.search(r"\b(test|tests|testing|pytest|unittest)\b", body, re.I) else "missing",
               "Testing is mentioned in the description. Execution is unverified." if re.search(r"\b(test|tests|testing|pytest|unittest)\b", body, re.I) else "Describe how the change was tested."),
    ]


def check_pr(client: GitHubClient, url: str | None, description: str | None) -> PRReport:
    if not url:
        if not description or not description.strip():
            raise ValueError("Provide a GitHub PR URL or description.")
        return PRReport(title=None, source_url=None, linked_issues=[], checks=_description_checks(description),
                        suggestions=["Add a PR URL to check changed files, checks, and review state."],
                        limitations=["Description-only review. Source files and CI were not inspected."])
    owner, repo, number = parse_pr_url(url)
    client.get_public_default_branch(owner, repo)
    base = client._repository_url(owner, repo)
    pr = client._request_json(base + f"/pulls/{number}")
    if not isinstance(pr, dict) or not isinstance(pr.get("title"), str) or not isinstance(pr.get("body") or "", str):
        raise GitHubInvalidResponse()
    body = pr.get("body") or ""
    checks = _description_checks(body)
    linked = sorted({int(n) for n in re.findall(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d{1,9})\b", body, re.I)})
    checks.append(_check("Linked issue", "present" if linked else "missing",
                         "Closing references found in the description." if linked else "No closing issue reference was found."))
    limitations = ["Checks inspect metadata only. Tests were not executed by OpenSource IQ."]
    filenames: list[str] = []
    files_complete = False
    try:
        for page in range(1, 4):
            files = client._request_json(base + f"/pulls/{number}/files?per_page=100&page={page}")
            if not isinstance(files, list) or any(not isinstance(f, dict) or not isinstance(f.get("filename"), str) for f in files):
                raise GitHubInvalidResponse()
            filenames.extend(f["filename"] for f in files)
            if len(files) < 100:
                files_complete = True
                break
    except GitHubIntegrationError:
        limitations.append("Changed files could not be fully retrieved.")
    if not files_complete:
        limitations.append("Changed-file coverage is incomplete.")
    for name, pattern in (
        ("Test files", r"(^|/)(tests?|__tests__)(/|$)|(^|/)(test_|.*[._-](test|spec)\.)"),
        ("Documentation files", r"(^|/)(docs?|readme|contributing|changelog)(/|\.|$)|\.(md|rst)$"),
    ):
        found = any(re.search(pattern, f, re.I) for f in filenames)
        checks.append(_check(name, "present" if found else "missing" if files_complete else "unknown",
                             "Matching changed files were found." if found else "No matching files found in the retrieved changes."))
    head = pr.get("head")
    sha = head.get("sha") if isinstance(head, dict) else None
    check_status = "unknown"
    check_detail = "CI check results were unavailable."
    if isinstance(sha, str) and re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        try:
            runs = client._request_json(base + f"/commits/{sha}/check-runs?per_page=100")
            if isinstance(runs, dict) and isinstance(runs.get("check_runs"), list):
                rows = runs["check_runs"]
                total = runs.get("total_count", len(rows))
                if rows and isinstance(total, int) and total <= len(rows) and all(isinstance(r, dict) and r.get("status") == "completed" and r.get("conclusion") == "success" for r in rows):
                    check_status, check_detail = "present", "All returned check runs completed successfully."
                elif rows:
                    check_detail = "Checks are pending, unsuccessful, or incompletely retrieved."
                else:
                    check_status, check_detail = "missing", "No check runs were returned."
        except GitHubIntegrationError:
            pass
    checks.append(_check("CI checks", check_status, check_detail))
    try:
        reviews = client._request_json(base + f"/pulls/{number}/reviews?per_page=100")
        if isinstance(reviews, list):
            latest = {}
            for review in reviews:
                if isinstance(review, dict) and isinstance(review.get("user"), dict):
                    login = review["user"].get("login")
                    state = review.get("state")
                    if isinstance(login, str) and state in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
                        latest[login] = state
            states = ", ".join(sorted(set(latest.values())))
            checks.append(_check("Review activity", "present" if reviews else "missing",
                                 ("Latest decisive review states in the first 100 records: " + states + ".") if states
                                 else "Review records exist without a decisive state." if reviews else "No review records were returned."))
        else:
            checks.append(_check("Review activity", "unknown", "Review data was unavailable."))
    except GitHubIntegrationError:
        checks.append(_check("Review activity", "unknown", "Review data was unavailable."))
    suggestions = ["Review the " + c.name.lower() + " item." for c in checks if c.status == "missing"]
    return PRReport(title=pr["title"], source_url=f"https://github.com/{owner}/{repo}/pull/{number}",
                    linked_issues=linked, checks=checks, suggestions=suggestions, limitations=limitations,
                    changed_files=filenames, files_complete=files_complete)
