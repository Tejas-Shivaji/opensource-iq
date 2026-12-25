from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware

from app.integrations.github import (
    GitHubAccessDenied,
    GitHubClient,
    GitHubIntegrationError,
    GitHubInvalidResponse,
    GitHubRateLimitExceeded,
    GitHubRepositoryNotFound,
    GitHubUnavailable,
)
from app.schemas.issues import IssueSnapshot
from app.schemas.repository import RepositoryOverview
from app.storage import SQLiteIssueStore

app = FastAPI(
    title="OpenSource IQ API",
    description="GitHub repository and contribution data for OpenSource IQ.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_origin_regex=r"^http://(?:localhost|127\.0\.0\.1)(?::\d+)?$",
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return the API process health without exposing environment details."""
    return {"status": "ok"}


def get_github_client() -> GitHubClient:
    return GitHubClient.from_environment()


def get_issue_store() -> SQLiteIssueStore:
    store = SQLiteIssueStore.from_environment()
    store.initialize()
    return store


def github_http_exception(owner: str, repo: str, error: GitHubIntegrationError) -> HTTPException:
    if isinstance(error, GitHubRepositoryNotFound):
        return HTTPException(status_code=404, detail=f"GitHub repository {owner}/{repo} was not found.")
    if isinstance(error, GitHubRateLimitExceeded):
        return HTTPException(
            status_code=429,
            detail="GitHub API rate limit reached. Try again later or configure GITHUB_TOKEN.",
        )
    if isinstance(error, GitHubAccessDenied):
        return HTTPException(status_code=403, detail="GitHub denied access to this repository.")
    if isinstance(error, GitHubInvalidResponse):
        return HTTPException(status_code=502, detail="GitHub returned an unexpected repository response.")
    return HTTPException(status_code=503, detail="GitHub could not be reached. Try again shortly.")


@app.get("/api/repositories/{owner}/{repo}", response_model=RepositoryOverview, tags=["repositories"])
def get_repository_overview(
    owner: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]+$")],
    repo: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]+$")],
    github: Annotated[GitHubClient, Depends(get_github_client)],
) -> RepositoryOverview:
    try:
        return github.get_repository(owner, repo)
    except GitHubIntegrationError as error:
        raise github_http_exception(owner, repo, error) from error


@app.get("/api/repositories/{owner}/{repo}/issues", response_model=IssueSnapshot, tags=["issues"])
def get_repository_issues(
    owner: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]+$")],
    repo: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]+$")],
    github: Annotated[GitHubClient, Depends(get_github_client)],
    store: Annotated[SQLiteIssueStore, Depends(get_issue_store)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> IssueSnapshot:
    try:
        issues = github.list_open_issues(owner, repo, limit=limit)
        synced_at = store.replace_open_issues(owner, repo, f"{owner}/{repo}", issues)
        return IssueSnapshot(repository_full_name=f"{owner}/{repo}", synced_at=synced_at, issues=issues)
    except GitHubIntegrationError as error:
        if isinstance(error, (GitHubRateLimitExceeded, GitHubUnavailable)):
            cached_snapshot = store.get_snapshot(owner, repo)
            if cached_snapshot is not None:
                return cached_snapshot.model_copy(update={"stale": True})
        raise github_http_exception(owner, repo, error) from error
