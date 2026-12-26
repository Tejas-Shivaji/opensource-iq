from functools import lru_cache
from collections.abc import Callable
import os
from pathlib import Path as FilePath
from typing import Annotated, TypeVar

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

load_dotenv(FilePath(__file__).resolve().parents[2] / ".env", override=False)

from app.integrations.github import (
    GitHubAccessDenied,
    GitHubBranchNotFound,
    GitHubClient,
    GitHubDocumentTooLarge,
    GitHubIntegrationError,
    GitHubInvalidResponse,
    GitHubRateLimitExceeded,
    GitHubRepositoryNotFound,
    GitHubUnavailable,
)
from app.schemas.issues import IssueSnapshot
from app.intelligence import RepositoryIntelligence
from app.schemas.intelligence import GuideResponse, LanguagesResponse, ReadmeResponse, SetupResponse, TreeResponse
from app.schemas.repository import RepositoryOverview
from app.storage import SQLiteIssueStore

app = FastAPI(
    title="OpenSource IQ API",
    description="GitHub repository and contribution data for OpenSource IQ.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()],
    allow_origin_regex=r"^http://(?:localhost|127\.0\.0\.1)(?::\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


@app.middleware("http")
async def protect_public_demo(request, call_next):
    if os.getenv("PUBLIC_DEMO_MODE") == "1":
        path = request.url.path
        if path == "/api/plans" or path == "/api/workspace" or path.startswith("/api/workspace/"):
            return JSONResponse(status_code=403, content={
                "detail": "This feature is disabled in the public demo. Run locally to use the workspace."
            })
    return await call_next(request)


@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return the API process health without exposing environment details."""
    return {"status": "ok"}


def get_github_client() -> GitHubClient:
    return GitHubClient.from_environment()


@lru_cache(maxsize=1)
def get_intelligence() -> RepositoryIntelligence:
    return RepositoryIntelligence(GitHubClient.from_environment())


def get_issue_store() -> SQLiteIssueStore:
    store = SQLiteIssueStore.from_environment()
    store.initialize()
    return store


def github_http_exception(owner: str, repo: str, error: GitHubIntegrationError) -> HTTPException:
    if isinstance(error, GitHubBranchNotFound):
        return HTTPException(status_code=404, detail="The repository's default branch could not be found.")
    if isinstance(error, GitHubDocumentTooLarge):
        return HTTPException(status_code=413, detail="A repository document exceeds the 1 MB display limit.")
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
        github.get_public_default_branch(owner, repo)
        issues = github.list_open_issues(owner, repo, limit=limit)
        synced_at = store.replace_open_issues(owner, repo, f"{owner}/{repo}", issues)
        return IssueSnapshot(repository_full_name=f"{owner}/{repo}", synced_at=synced_at, issues=issues)
    except GitHubIntegrationError as error:
        if isinstance(error, (GitHubRateLimitExceeded, GitHubUnavailable)):
            cached_snapshot = store.get_snapshot(owner, repo)
            if cached_snapshot is not None:
                return cached_snapshot.model_copy(update={"stale": True})
        raise github_http_exception(owner, repo, error) from error


Result = TypeVar("Result")
RepoPart = Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]+$")]
Intelligence = Annotated[RepositoryIntelligence, Depends(get_intelligence)]


def intelligence_result(owner: str, repo: str, load: Callable[[str, str], Result]) -> Result:
    try:
        return load(owner, repo)
    except GitHubIntegrationError as error:
        raise github_http_exception(owner, repo, error) from error


@app.get("/api/repositories/{owner}/{repo}/readme", response_model=ReadmeResponse)
def get_readme(owner: RepoPart, repo: RepoPart, service: Intelligence) -> ReadmeResponse:
    return intelligence_result(owner, repo, service.readme)


@app.get("/api/repositories/{owner}/{repo}/contribution-guide", response_model=GuideResponse)
def get_contribution_guide(owner: RepoPart, repo: RepoPart, service: Intelligence) -> GuideResponse:
    return intelligence_result(owner, repo, service.guides)


@app.get("/api/repositories/{owner}/{repo}/tree", response_model=TreeResponse)
def get_repository_tree(owner: RepoPart, repo: RepoPart, service: Intelligence) -> TreeResponse:
    return intelligence_result(owner, repo, service.tree)


@app.get("/api/repositories/{owner}/{repo}/languages", response_model=LanguagesResponse)
def get_repository_languages(owner: RepoPart, repo: RepoPart, service: Intelligence) -> LanguagesResponse:
    return intelligence_result(owner, repo, service.languages)


@app.get("/api/repositories/{owner}/{repo}/setup", response_model=SetupResponse)
def get_repository_setup(owner: RepoPart, repo: RepoPart, service: Intelligence) -> SetupResponse:
    return intelligence_result(owner, repo, service.setup)


from app.product_routes import create_product_router

app.include_router(create_product_router(get_github_client, get_intelligence, get_issue_store, github_http_exception))

frontend_dist = os.getenv("FRONTEND_DIST_PATH")
if frontend_dist:
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
