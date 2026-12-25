"""Retrieve bounded public evidence before asking the configured AI provider."""

import re
from collections import deque
from threading import Lock
from time import monotonic

from app.integrations.gemini import GeminiProvider, ProviderUnavailable
from app.integrations.github import GitHubClient, GitHubIntegrationError
from app.intelligence import RepositoryIntelligence
from app.schemas.product import ContributionPlan, Evidence, IssueRequest

STOP_WORDS = set("about after also been before change code could does from have into issue make more need should some that their there these this when with would your using".split())
SOURCE_EXTENSIONS = (".py", ".go", ".ts", ".tsx", ".js", ".rs", ".java", ".c", ".cpp", ".md", ".yaml", ".yml")
SECRET_PATTERN = re.compile(r"(?i)(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{30,})")


def scrub(text: str) -> str:
    return SECRET_PATTERN.sub("[redacted]", text)


def terms(text: str) -> set[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return {word.lower() for word in re.findall(r"[A-Za-z][A-Za-z0-9]{3,}", text)} - STOP_WORDS


class RateLimited(Exception):
    pass


class PlannerLimiter:
    def __init__(self, clock=monotonic) -> None:
        self.clock = clock
        self.requests: deque[float] = deque()
        self.lock = Lock()

    def check(self) -> None:
        now = self.clock()
        with self.lock:
            while self.requests and self.requests[0] <= now - 60:
                self.requests.popleft()
            if len(self.requests) >= 5:
                raise RateLimited()
            self.requests.append(now)


def make_plan(request: IssueRequest, client: GitHubClient, intelligence: RepositoryIntelligence,
              provider: GeminiProvider, limiter: PlannerLimiter) -> ContributionPlan:
    provider.ensure_configured()
    limiter.check()
    client.get_public_default_branch(request.owner, request.repo)
    issue = client.get_issue(request.owner, request.repo, request.number)
    tree = intelligence.tree(request.owner, request.repo)
    query = terms(issue.title + " " + (issue.body or "")[:12000])
    candidates = []
    for entry in tree.entries:
        path = entry.path
        if entry.type != "blob" or not path.lower().endswith(SOURCE_EXTENSIONS):
            continue
        if re.search(r"(^|/)(\.env|secrets?|credentials?|vendor|node_modules)(/|\.|$)", path, re.I):
            continue
        overlap = query & terms(path.replace("/", " ").replace("_", " ").replace("-", " "))
        if overlap:
            candidates.append((len(overlap), path, entry))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    evidence: list[Evidence] = []
    for _, path, entry in candidates[:8]:
        try:
            doc = intelligence._document(request.owner, request.repo, path)
        except GitHubIntegrationError:
            continue
        if not doc:
            continue
        lines = doc.content.splitlines()
        hits = [i for i, line in enumerate(lines) if query & terms(line)]
        if not hits:
            continue
        start = max(0, hits[0] - 3)
        excerpt = scrub("\n".join(lines[start:start + 35])[:6000])
        evidence.append(Evidence(id=f"E{len(evidence) + 1}", path=path, source_url=entry.source_url, excerpt=excerpt))
        if len(evidence) == 5:
            break
    context = {
        "issue": {"number": issue.number, "title": scrub(issue.title), "body": scrub((issue.body or "")[:12000]),
                  "labels": [scrub(label.name) for label in issue.labels[:30]]},
        "evidence": [{"id": e.id, "path": e.path, "excerpt": e.excerpt} for e in evidence],
        "tree_truncated": tree.truncated,
    }
    draft = provider.generate(context)
    known = {e.id: e for e in evidence}
    if any(key not in known for key in draft.evidence_ids):
        raise ProviderUnavailable()
    reasons = {r.id: r.rationale for r in draft.evidence_reasons}
    if set(reasons) != set(draft.evidence_ids):
        raise ProviderUnavailable()
    prose = " ".join([draft.summary, draft.explanation, *draft.concepts, *draft.steps, *draft.tests,
                      *draft.risks, *draft.questions, *reasons.values()])
    paths = re.findall(r"(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+|\b[A-Za-z0-9_-]+\.(?:go|py|tsx?|jsx?|rs|java|cpp|md|ya?ml)\b", prose)
    if any(path not in {e.path for e in evidence} for path in paths):
        raise ProviderUnavailable()
    selected = [known[key].model_copy(update={"reason": reasons[key]}) for key in dict.fromkeys(draft.evidence_ids)]
    return ContributionPlan(issue=request, issue_title=issue.title, issue_url=issue.html_url,
                            draft=draft, evidence=selected,
                            context_note=("Only matching retrieved file excerpts are evidence. All proposed steps are hypotheses. "
                                          + ("The GitHub tree was truncated." if tree.truncated else "")
                                          + (" No matching file excerpts were found." if not evidence else "")))
