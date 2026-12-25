import base64
import json
from io import BytesIO
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from app.integrations.gemini import GeminiProvider, ProviderNotConfigured, ProviderUnavailable
from app.integrations.github import GitHubClient, GitHubRedirectHandler, GitHubRateLimitExceeded, is_github_api_url
from app.intelligence import RepositoryIntelligence
from app.main import app, get_github_client, get_issue_store
from app.planner import PlannerLimiter, RateLimited, make_plan
from app.product import check_pr, parse_pr_url, suitability
from app.schemas.issues import RepositoryIssue
from app.schemas.product import IssueRequest, PlanDraft
from app.storage import SQLiteIssueStore


def issue():
    return RepositoryIssue.model_validate({
        "number": 12, "title": "Fix cursor encoding", "body": "Steps to reproduce cursor encoding",
        "html_url": "https://github.com/org/repo/issues/12", "state": "open", "comments": 2,
        "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-02T00:00:00Z",
        "labels": [{"name": "good first issue"}],
    })


def draft(ids=None):
    return PlanDraft(summary="Investigate cursor encoding", explanation="The issue reports an encoding problem.",
                     concepts=["Serialization"], evidence_ids=ids or [],
                     evidence_reasons=[{"id": key, "rationale": "The excerpt contains cursor encoding."} for key in (ids or [])],
                     steps=["Inspect the encoder"],
                     tests=["Add a regression test"], risks=["Compatibility"], questions=["Which format is expected?"])


def test_suitability_distinguishes_labels_from_inference():
    assert suitability(issue()).kind == "explicit_label"
    unlabeled = issue().model_copy(update={"labels": []})
    assert suitability(unlabeled).kind == "appears_approachable"
    assert suitability(unlabeled.model_copy(update={"body": None})).kind == "unspecified"


def test_github_redirects_cannot_forward_credentials_to_other_hosts():
    handler = GitHubRedirectHandler()
    request = Mock()
    assert is_github_api_url("https://api.github.com/repos/org/repo")
    for url in ("https://evil.test/", "http://api.github.com/", "https://api.github.com.evil.test/"):
        assert not is_github_api_url(url)
        assert handler.redirect_request(request, None, 302, "Found", {}, url) is None


def test_explorer_marks_saved_snapshot_stale_when_github_is_limited(tmp_path, monkeypatch):
    store = SQLiteIssueStore(tmp_path / "issues.sqlite3")
    store.initialize()
    store.replace_open_issues("org", "repo", "org/repo", [issue()])
    client = Mock(spec=GitHubClient)
    client.get_public_default_branch.side_effect = GitHubRateLimitExceeded()
    monkeypatch.setitem(app.dependency_overrides, get_github_client, lambda: client)
    monkeypatch.setitem(app.dependency_overrides, get_issue_store, lambda: store)
    with TestClient(app) as api:
        response = api.get("/api/repositories/org/repo/issue-explorer")
        assert response.status_code == 200
        assert response.json()["stale"] is True
        assert response.json()["issues"][0]["issue"]["number"] == 12
        assert api.get("/api/repositories/org/repo/issue-explorer?state=closed").status_code == 429


def test_issue_listing_excludes_prs_and_respects_state():
    client = GitHubClient()
    payload = [issue().model_dump(mode="json"), {"pull_request": {}, "state": "open"},
               issue().model_copy(update={"state": "closed"}).model_dump(mode="json")]
    with patch.object(client, "_request_json", return_value=payload) as request:
        assert len(client.list_issues("org", "repo", "closed", 50)) == 1
    assert "state=closed" in request.call_args.args[0]


@pytest.mark.parametrize("url", [
    "http://github.com/org/repo/pull/1", "https://github.com.evil.test/org/repo/pull/1",
    "https://user@github.com/org/repo/pull/1", "https://github.com/org/repo/issues/1",
    "https://github.com/org/repo/pull/1?next=http://localhost", "http://127.0.0.1/pull/1",
])
def test_pr_url_rejects_non_github_or_non_pr_targets(url):
    with pytest.raises(ValueError):
        parse_pr_url(url)


def test_pr_checks_use_changed_files_and_distinguish_unavailable_checks():
    client = GitHubClient()
    sha = "a" * 40
    def respond(url):
        if "/pulls/7/files" in url:
            return [{"filename": "src/cursor.py"}, {"filename": "tests/test_cursor.py"}, {"filename": "README.md"}]
        if "/check-runs" in url:
            return {"total_count": 1, "check_runs": [{"status": "completed", "conclusion": "success"}]}
        if "/reviews" in url:
            return []
        return {"title": "Fix cursor", "body": "Fixes #12. Tests: pytest", "head": {"sha": sha}}
    with patch.object(client, "get_public_default_branch", return_value="main"), patch.object(client, "_request_json", side_effect=respond):
        report = check_pr(client, "https://github.com/org/repo/pull/7", None)
    assert report.linked_issues == [12]
    assert {c.name: c.status for c in report.checks}["Test files"] == "present"
    assert {c.name: c.status for c in report.checks}["CI checks"] == "present"
    assert any("not executed" in text for text in report.limitations)
    assert check_pr(client, None, "Changes cursor handling").source_url is None
    with pytest.raises(ValueError):
        check_pr(client, None, None)


def test_provider_missing_key_and_invalid_response_are_safe():
    with pytest.raises(ProviderNotConfigured):
        GeminiProvider().generate({})
    opener = Mock()
    opener.open.return_value = BytesIO(json.dumps({"candidates": [{"finishReason": "STOP",
        "content": {"parts": [{"text": draft().model_dump_json()}]}}]}).encode())
    with patch("app.integrations.gemini.build_opener", return_value=opener):
        result = GeminiProvider("test-key").generate({"issue": {"number": 12}})
    request = opener.open.call_args.args[0]
    assert "test-key" not in request.full_url
    assert request.get_header("X-goog-api-key") == "test-key"
    assert result.summary == draft().summary
    opener.open.return_value = BytesIO(b'{"candidates":[]}')
    with patch("app.integrations.gemini.build_opener", return_value=opener):
        with pytest.raises(ProviderUnavailable):
            GeminiProvider("test-key").generate({})


def test_planner_uses_verified_evidence_ids_and_rate_limit():
    client = GitHubClient()
    intelligence = RepositoryIntelligence(client)
    raw = b"def cursor_encoding(value):\n    return value\n"
    def respond(url):
        if "/git/trees/" in url:
            return {"truncated": False, "tree": [{"path": "cursor_encoding.py", "type": "blob"}]}
        if "/contents/" in url:
            return {"path": "cursor_encoding.py", "size": len(raw), "encoding": "base64",
                    "content": base64.b64encode(raw).decode(), "html_url": "https://github.com/org/repo/blob/main/cursor_encoding.py"}
        raise AssertionError(url)
    provider = Mock()
    provider.generate.return_value = draft(["E1"])
    ref = IssueRequest(owner="org", repo="repo", number=12)
    with patch.object(client, "get_public_default_branch", return_value="main"), \
         patch.object(client, "get_issue", return_value=issue()), patch.object(client, "_request_json", side_effect=respond):
        plan = make_plan(ref, client, intelligence, provider, PlannerLimiter())
        assert plan.evidence[0].path == "cursor_encoding.py"
        assert "cursor_encoding" in plan.evidence[0].excerpt
        provider.generate.return_value = draft(["invented"])
        with pytest.raises(ProviderUnavailable):
            make_plan(ref, client, intelligence, provider, PlannerLimiter())
    now = [0.0]
    limiter = PlannerLimiter(lambda: now[0])
    for _ in range(5):
        limiter.check()
    with pytest.raises(RateLimited):
        limiter.check()
    now[0] = 60
    limiter.check()


def test_workspace_crud_and_api_validation(tmp_path, monkeypatch):
    store = SQLiteIssueStore(tmp_path / "workspace.sqlite3")
    store.initialize()
    client = Mock(spec=GitHubClient)
    client.get_issue.return_value = issue()
    monkeypatch.setitem(app.dependency_overrides, get_github_client, lambda: client)
    monkeypatch.setitem(app.dependency_overrides, get_issue_store, lambda: store)
    with TestClient(app) as api:
        payload = {"kind": "issue", "issue": {"owner": "org", "repo": "repo", "number": 12}}
        assert api.get("/api/workspace").json() == []
        saved = api.post("/api/workspace", json=payload)
        assert saved.status_code == 200
        entry_id = saved.json()["id"]
        assert api.post("/api/workspace", json=payload).json()["id"] == entry_id
        assert api.patch(f"/api/workspace/{entry_id}", json={"progress": "done"}).json()["progress"] == "done"
        assert api.patch(f"/api/workspace/{entry_id}", json={"progress": "invalid"}).status_code == 422
        assert api.post("/api/workspace", json=payload | {"kind": "plan"}).status_code == 422
        assert api.delete(f"/api/workspace/{entry_id}").status_code == 204
        assert api.delete(f"/api/workspace/{entry_id}").status_code == 404
        assert api.post("/api/pr-readiness", json={"url": "http://localhost"}).status_code == 422
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        assert api.post("/api/plans", json=payload["issue"]).status_code == 503
