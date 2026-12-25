import json
from datetime import datetime, timezone
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

from app.integrations.github import (
    GitHubClient,
    GitHubRateLimitExceeded,
    GitHubRepositoryNotFound,
    GitHubUnavailable,
)
from app.main import app, get_github_client, get_issue_store
from app.schemas.issues import RepositoryIssue
from app.schemas.repository import RepositoryOverview
from app.storage import SQLiteIssueStore


@pytest.fixture
def api_client():
    with TestClient(app) as client:
        yield client


def repository_payload() -> dict[str, object]:
    return {
        "full_name": "datazip-inc/olake-go",
        "description": "OpenLake connectors written in Go.",
        "html_url": "https://github.com/datazip-inc/olake-go",
        "stargazers_count": 128,
        "open_issues_count": 14,
        "forks_count": 21,
        "default_branch": "main",
        "language": "Go",
        "updated_at": "2026-12-20T10:30:00Z",
    }


def issue_payload(number: int = 1613) -> dict[str, object]:
    return {
        "number": number,
        "title": "Keep backfill cursors consistent",
        "html_url": f"https://github.com/datazip-inc/olake-go/issues/{number}",
        "state": "open",
        "comments": 3,
        "created_at": "2026-12-18T14:56:26Z",
        "updated_at": "2026-12-23T15:24:46Z",
        "labels": [{"name": "todo", "color": "00B0D8"}],
    }


class StubGitHubClient:
    def __init__(self, result: RepositoryOverview | None = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error

    def get_repository(self, owner: str, repo: str) -> RepositoryOverview:
        assert owner == "datazip-inc"
        assert repo == "olake-go"
        if self.error:
            raise self.error
        assert self.result is not None
        return self.result


class StubIssueClient:
    def __init__(self, issues: list[RepositoryIssue] | None = None, error: Exception | None = None) -> None:
        self.issues = issues or []
        self.error = error

    def get_public_default_branch(self, owner: str, repo: str) -> str:
        return "main"

    def list_open_issues(self, owner: str, repo: str, limit: int = 50) -> list[RepositoryIssue]:
        assert owner == "datazip-inc"
        assert repo == "olake-go"
        assert 1 <= limit <= 100
        if self.error:
            raise self.error
        return self.issues


def test_health_endpoint_reports_ok(api_client: TestClient) -> None:
    response = api_client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_github_client_requests_and_maps_repository_fields() -> None:
    response = BytesIO(json.dumps(repository_payload()).encode("utf-8"))

    with patch("app.integrations.github.urlopen", return_value=response) as mocked_urlopen:
        result = GitHubClient(token="test-token").get_repository("datazip-inc", "olake-go")

    request = mocked_urlopen.call_args.args[0]
    headers = {name.lower(): value for name, value in request.header_items()}
    assert request.full_url == "https://api.github.com/repos/datazip-inc/olake-go"
    assert headers["accept"] == "application/vnd.github+json"
    assert headers["x-github-api-version"] == "2026-03-10"
    assert headers["authorization"] == "Bearer test-token"
    assert result.full_name == "datazip-inc/olake-go"
    assert result.stargazers_count == 128
    assert result.updated_at == datetime(2026, 12, 20, 10, 30, tzinfo=timezone.utc)


def test_github_client_maps_rate_limit_response() -> None:
    headers = Message()
    headers["Retry-After"] = "60"
    response_error = HTTPError(
        "https://api.github.com/repos/datazip-inc/olake-go",
        403,
        "rate limited",
        headers,
        BytesIO(b"rate limited"),
    )

    with patch("app.integrations.github.urlopen", side_effect=response_error):
        with pytest.raises(GitHubRateLimitExceeded):
            GitHubClient().get_repository("datazip-inc", "olake-go")


def test_github_client_excludes_pull_requests_from_issue_results() -> None:
    issue = issue_payload()
    pull_request = {**issue_payload(1640), "pull_request": {"url": "https://api.github.com/repos/datazip-inc/olake-go/pulls/1640"}}
    github = GitHubClient()

    with patch.object(github, "_request_json", return_value=[pull_request, issue]) as request_json:
        results = github.list_open_issues("datazip-inc", "olake-go", limit=10)

    assert len(results) == 1
    assert results[0].number == 1613
    assert results[0].labels[0].name == "todo"
    assert "state=open" in request_json.call_args.args[0]


def test_github_client_paginates_after_pull_request_filtering() -> None:
    first_page = [
        {**issue_payload(number), "pull_request": {"url": f"https://api.github.com/repos/datazip-inc/olake-go/pulls/{number}"}}
        for number in range(1600, 1699)
    ]
    first_page.append(issue_payload(1500))
    second_page = [issue_payload(1499)]
    github = GitHubClient()

    with patch.object(github, "_request_json", side_effect=[first_page, second_page]) as request_json:
        results = github.list_open_issues("datazip-inc", "olake-go", limit=2)

    assert [issue.number for issue in results] == [1500, 1499]
    assert request_json.call_count == 2
    assert "page=2" in request_json.call_args.args[0]


def test_sqlite_store_replaces_snapshots_and_persists_labels(tmp_path: Path) -> None:
    store = SQLiteIssueStore(tmp_path / "issues.sqlite3")
    issue = RepositoryIssue.model_validate(issue_payload())
    store.initialize()

    first_sync = store.replace_open_issues("datazip-inc", "olake-go", "datazip-inc/olake-go", [issue])
    first_snapshot = store.get_snapshot("datazip-inc", "olake-go")

    assert first_snapshot is not None
    assert first_snapshot.synced_at == first_sync
    assert first_snapshot.issues[0].title == "Keep backfill cursors consistent"
    assert first_snapshot.issues[0].labels[0].name == "todo"

    store.replace_open_issues("datazip-inc", "olake-go", "datazip-inc/olake-go", [])
    refreshed_snapshot = store.get_snapshot("datazip-inc", "olake-go")
    assert refreshed_snapshot is not None
    assert refreshed_snapshot.issues == []


def test_repository_endpoint_returns_upstream_data(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = RepositoryOverview.model_validate(repository_payload())
    monkeypatch.setitem(app.dependency_overrides, get_github_client, lambda: StubGitHubClient(result=result))

    response = api_client.get("/api/repositories/datazip-inc/olake-go")

    assert response.status_code == 200
    assert response.json()["full_name"] == "datazip-inc/olake-go"
    assert response.json()["stargazers_count"] == 128
    assert response.json()["default_branch"] == "main"


def test_repository_endpoint_maps_missing_repository_to_404(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_client = StubGitHubClient(error=GitHubRepositoryNotFound())
    monkeypatch.setitem(app.dependency_overrides, get_github_client, lambda: missing_client)

    response = api_client.get("/api/repositories/datazip-inc/olake-go")

    assert response.status_code == 404
    assert response.json()["detail"] == "GitHub repository datazip-inc/olake-go was not found."


def test_repository_endpoint_maps_rate_limit_to_429(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    limited_client = StubGitHubClient(error=GitHubRateLimitExceeded())
    monkeypatch.setitem(app.dependency_overrides, get_github_client, lambda: limited_client)

    response = api_client.get("/api/repositories/datazip-inc/olake-go")

    assert response.status_code == 429
    assert "rate limit" in response.json()["detail"].lower()


def test_issue_endpoint_saves_live_snapshot_in_sqlite(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    issues = [RepositoryIssue.model_validate(issue_payload())]
    store = SQLiteIssueStore(tmp_path / "issues.sqlite3")
    store.initialize()
    monkeypatch.setitem(app.dependency_overrides, get_github_client, lambda: StubIssueClient(issues=issues))
    monkeypatch.setitem(app.dependency_overrides, get_issue_store, lambda: store)

    response = api_client.get("/api/repositories/datazip-inc/olake-go/issues")

    assert response.status_code == 200
    assert response.json()["stale"] is False
    assert response.json()["issues"][0]["number"] == 1613
    assert response.json()["issues"][0]["labels"][0]["name"] == "todo"
    assert store.get_snapshot("datazip-inc", "olake-go") is not None


def test_issue_endpoint_returns_stale_sqlite_snapshot_when_github_is_unavailable(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    issue = RepositoryIssue.model_validate(issue_payload())
    store = SQLiteIssueStore(tmp_path / "issues.sqlite3")
    store.initialize()
    store.replace_open_issues("datazip-inc", "olake-go", "datazip-inc/olake-go", [issue])
    monkeypatch.setitem(
        app.dependency_overrides,
        get_github_client,
        lambda: StubIssueClient(error=GitHubUnavailable()),
    )
    monkeypatch.setitem(app.dependency_overrides, get_issue_store, lambda: store)

    response = api_client.get("/api/repositories/datazip-inc/olake-go/issues")

    assert response.status_code == 200
    assert response.json()["stale"] is True
    assert response.json()["issues"][0]["number"] == 1613
