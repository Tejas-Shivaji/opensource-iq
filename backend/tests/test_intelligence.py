import base64
import json
from email.message import Message
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest
from fastapi.testclient import TestClient

from app.integrations.github import (
    GitHubAccessDenied, GitHubBranchNotFound, GitHubClient, GitHubDocumentTooLarge,
    GitHubInvalidResponse, GitHubRateLimitExceeded,
    GitHubRepositoryNotFound, GitHubUnavailable,
)
from app.intelligence import CACHE_ENTRIES, CACHE_SECONDS, IntelligenceCache, RepositoryIntelligence, extract_setup
from app.main import app, get_intelligence
from app.schemas.intelligence import RepositoryDocument


def document(path: str, text: str) -> dict[str, object]:
    raw = text.encode()
    return {
        "path": path, "size": len(raw), "encoding": "base64",
        "content": base64.b64encode(raw).decode(),
        "html_url": "https://github.com/org/repo/blob/main/" + path,
    }


@pytest.fixture
def service():
    client = GitHubClient()
    with patch.object(client, "get_public_default_branch", return_value="main"):
        yield RepositoryIntelligence(client)


def test_readme_decodes_content_and_preserves_source(service):
    with patch.object(service.client, "_request_json", return_value=document("README.md", "# Hello\n")) as request:
        result = service.readme("org", "repo")
    assert result.document.path == "README.md"
    assert result.document.content == "# Hello\n"
    assert result.document.source_url.endswith("/README.md")
    assert request.call_args.args[0].endswith("/readme?ref=main")


def test_missing_readme_and_missing_repository_are_distinct(service):
    with patch.object(service.client, "_request_json", side_effect=GitHubRepositoryNotFound):
        assert service.readme("org", "repo").document is None
    other = RepositoryIntelligence(GitHubClient())
    with patch.object(other.client, "get_public_default_branch", side_effect=GitHubRepositoryNotFound):
        with pytest.raises(GitHubRepositoryNotFound):
            other.readme("org", "missing")


def test_guides_are_discovered_from_tree_in_priority_order(service):
    paths = ["docs/CONTRIBUTING.md", "tools/CONTRIBUTING.rst", ".github/CONTRIBUTING.md", "CONTRIBUTING.md", "not-a-guide.md"]
    tree = {"truncated": False, "tree": [{"path": path, "type": "blob"} for path in paths]}

    def respond(url):
        if "/git/trees/" in url:
            return tree
        path = url.split("/contents/")[1].split("?")[0]
        return document(path, "Guide for " + path)

    with patch.object(service.client, "_request_json", side_effect=respond) as request:
        result = service.guides("org", "repo")
        assert service.tree("org", "repo").branch == "main"
    assert [doc.path for doc in result.guides] == [
        "CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md", "tools/CONTRIBUTING.rst",
    ]
    assert request.call_count == 5


def test_tree_parsing_truncation_and_source_links(service):
    payload = {"truncated": True, "tree": [
        {"path": "src", "type": "tree"}, {"path": "src/a b.go", "type": "blob"},
        {"path": "submodule", "type": "commit"},
    ]}
    with patch.object(service.client, "_request_json", return_value=payload):
        result = service.tree("org", "repo")
        guides = service.guides("org", "repo")
    assert result.truncated and len(result.entries) == 2
    assert result.entries[1].source_url == "https://github.com/org/repo/blob/main/src/a%20b.go"
    assert guides.tree_truncated and not guides.guides


@pytest.mark.parametrize("payload", [
    {"tree": [], "truncated": "false"},
    {"tree": [{"path": "../bad", "type": "blob"}], "truncated": False},
    {"tree": [{"path": "x", "type": "unexpected"}], "truncated": False},
])
def test_invalid_tree_is_rejected(service, payload):
    with patch.object(service.client, "_request_json", return_value=payload):
        with pytest.raises(GitHubInvalidResponse):
            service.tree("org", "repo")


@pytest.mark.parametrize("payload,total,percentages", [
    ({"Go": 75, "Python": 25}, 100, [75, 25]),
    ({}, 0, []), ({"Go": 0}, 0, [0]),
])
def test_language_shares_use_actual_bytes(service, payload, total, percentages):
    with patch.object(service.client, "_request_json", return_value=payload):
        result = service.languages("org", "repo")
    assert result.total_bytes == total
    assert [item.percentage for item in result.languages] == percentages


def test_extraction_only_copies_documented_sections_and_sources():
    doc = RepositoryDocument(path="README.md", source_url="https://github.com/org/repo/blob/main/README.md",
                             content=('# Project\n## Prerequisites\nGo 1.22\n## Installation\n'
                                      + chr(96) * 3 + 'sh\ngo install ./...\n' + chr(96) * 3
                                      + '\n## Other\nUnrelated\n## Tests\nRun go test ./...\n'))
    instructions, limited = extract_setup([doc])
    assert [item.category for item in instructions] == ["prerequisites", "installation", "tests"]
    assert all(item.source_path == "README.md" for item in instructions)
    assert "Unrelated" not in "".join(item.text for item in instructions)
    assert not limited
    assert extract_setup([doc.model_copy(update={"content": "# Project\nNo instructions."})]) == ([], False)


def test_cache_expiry_eviction_and_failed_loads():
    now = [0.0]
    cache = IntelligenceCache(lambda: now[0])
    calls = []

    def load():
        calls.append(1)
        return len(calls)

    assert cache.get(("a",), load) == 1
    assert cache.get(("a",), load) == 1
    now[0] = CACHE_SECONDS
    assert cache.get(("a",), load) == 2
    for index in range(CACHE_ENTRIES):
        cache.get((str(index),), load)
    assert len(cache.entries) == CACHE_ENTRIES
    with pytest.raises(GitHubUnavailable):
        cache.get(("failure",), lambda: (_ for _ in ()).throw(GitHubUnavailable()))
    assert cache.get(("failure",), load) > 0


@pytest.mark.parametrize("error,expected", [
    (HTTPError("https://api.github.com", 429, "limited", Message(), BytesIO()), GitHubRateLimitExceeded),
    (URLError("offline"), GitHubUnavailable),
])
def test_http_failures_are_mapped(error, expected):
    with patch("app.integrations.github.urlopen", side_effect=error):
        with pytest.raises(expected):
            GitHubClient()._request_json("https://api.github.com")


def test_malformed_document_and_language_responses_are_rejected(service):
    bad = document("README.md", "text") | {"content": "%%%"}
    with patch.object(service.client, "_request_json", return_value=bad):
        with pytest.raises(GitHubInvalidResponse):
            service.readme("org", "repo")
    with patch.object(service.client, "_request_json", return_value={"Go": -1}):
        with pytest.raises(GitHubInvalidResponse):
            service.languages("org", "repo")


def test_private_repositories_and_missing_branches_are_rejected():
    client = GitHubClient()
    with patch.object(client, "_request_json", return_value={"private": True, "default_branch": "main"}):
        with pytest.raises(GitHubAccessDenied):
            client.get_public_default_branch("org", "repo")
    with patch.object(client, "_request_json", return_value={"private": False, "default_branch": ""}):
        with pytest.raises(GitHubBranchNotFound):
            client.get_public_default_branch("org", "repo")


def test_missing_tree_branch_and_oversized_documents_are_reported(service):
    with patch.object(service.client, "_request_json", side_effect=GitHubRepositoryNotFound):
        with pytest.raises(GitHubBranchNotFound):
            service.tree("org", "repo")
    with patch.object(service.client, "_request_json", return_value={"size": 1_000_001}):
        with pytest.raises(GitHubDocumentTooLarge):
            service.readme("org", "repo")


def test_endpoint_maps_errors_and_returns_typed_data(service, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_intelligence, lambda: service)
    with TestClient(app) as client:
        with patch.object(service.client, "_request_json", return_value={"Go": 10}):
            response = client.get("/api/repositories/org/repo/languages")
        assert response.status_code == 200
        assert response.json()["languages"][0]["percentage"] == 100
        with patch.object(service.client, "_request_json", side_effect=GitHubRateLimitExceeded()):
            assert client.get("/api/repositories/org/other/tree").status_code == 429
        assert client.get("/api/repositories/bad%20owner/repo/tree").status_code == 422
