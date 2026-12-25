from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.integrations.gemini import GeminiProvider, ProviderNotConfigured, ProviderUnavailable
from app.integrations.github import GitHubClient, GitHubIntegrationError, GitHubRateLimitExceeded, GitHubUnavailable
from app.intelligence import RepositoryIntelligence
from app.planner import PlannerLimiter, RateLimited, make_plan
from app.product import check_pr, explore
from app.schemas.product import (
    ContributionPlan, ExplorerResponse, IssueRequest, PRReport, PRRequest, RepoName,
    WorkspaceCreate, WorkspaceEntry, WorkspaceUpdate,
)
from app.storage import SQLiteIssueStore
from app.workspace import WorkspaceStore


def create_product_router(get_client: Callable, get_intelligence: Callable,
                          get_store: Callable, map_error: Callable) -> APIRouter:
    router = APIRouter()
    limiter = PlannerLimiter()

    def run(owner: str, repo: str, operation: Callable):
        try:
            return operation()
        except GitHubIntegrationError as error:
            raise map_error(owner, repo, error) from error
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    def workspace(database: Annotated[SQLiteIssueStore, Depends(get_store)]) -> WorkspaceStore:
        store = WorkspaceStore(database)
        store.initialize()
        return store

    @router.get("/api/repositories/{owner}/{repo}/issue-explorer", response_model=ExplorerResponse)
    def issue_explorer(owner: RepoName, repo: RepoName,
                       client: Annotated[GitHubClient, Depends(get_client)],
                       intelligence: Annotated[RepositoryIntelligence, Depends(get_intelligence)],
                       database: Annotated[SQLiteIssueStore, Depends(get_store)],
                       state: Literal["open", "closed", "all"] = "open",
                       limit: Annotated[int, Query(ge=1, le=100)] = 50):
        def load():
            try:
                return intelligence.cache.get((owner.lower(), repo.lower(), "issues", state, str(limit)),
                                              lambda: explore(client, owner, repo, state, limit))
            except (GitHubRateLimitExceeded, GitHubUnavailable):
                snapshot = database.get_snapshot(owner, repo) if state == "open" else None
                if snapshot is None:
                    raise
                from app.product import suitability
                from app.schemas.product import ExploredIssue
                return ExplorerResponse(issues=[ExploredIssue(issue=i, suitability=suitability(i))
                                                 for i in snapshot.issues[:limit]],
                                        state=state, limit=limit, stale=True, synced_at=snapshot.synced_at)
        return run(owner, repo, load)

    @router.post("/api/plans", response_model=ContributionPlan)
    def plan(request: IssueRequest, client: Annotated[GitHubClient, Depends(get_client)],
             intelligence: Annotated[RepositoryIntelligence, Depends(get_intelligence)]):
        try:
            return run(request.owner, request.repo, lambda: make_plan(
                request, client, intelligence, GeminiProvider.from_environment(), limiter))
        except ProviderNotConfigured as error:
            raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY on the backend to generate plans.") from error
        except ProviderUnavailable as error:
            raise HTTPException(status_code=502, detail="The AI provider could not return a valid plan. Try again later.") from error
        except RateLimited as error:
            raise HTTPException(status_code=429, detail="Plan generation is limited to five requests per minute.") from error

    @router.post("/api/pr-readiness", response_model=PRReport)
    def readiness(request: PRRequest, client: Annotated[GitHubClient, Depends(get_client)]):
        try:
            return check_pr(client, request.url, request.description)
        except GitHubIntegrationError as error:
            raise map_error("repository", "pull request", error) from error
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @router.get("/api/workspace", response_model=list[WorkspaceEntry])
    def list_workspace(store: Annotated[WorkspaceStore, Depends(workspace)]):
        return store.list()

    @router.post("/api/workspace", response_model=WorkspaceEntry)
    def save_workspace(request: WorkspaceCreate, store: Annotated[WorkspaceStore, Depends(workspace)],
                       client: Annotated[GitHubClient, Depends(get_client)],
                       intelligence: Annotated[RepositoryIntelligence, Depends(get_intelligence)]):
        issue = request.issue

        def save():
            client.get_public_default_branch(issue.owner, issue.repo)
            actual = client.get_issue(issue.owner, issue.repo, issue.number)
            if request.plan:
                if request.plan.issue != issue:
                    raise ValueError("Plan and issue must match.")
                tree = intelligence.tree(issue.owner, issue.repo)
                paths = {entry.path: entry.source_url for entry in tree.entries if entry.type == "blob"}
                if any(paths.get(e.path) != e.source_url for e in request.plan.evidence):
                    raise ValueError("Plan evidence must reference verified repository files.")
                if set(request.plan.draft.evidence_ids) != {e.id for e in request.plan.evidence}:
                    raise ValueError("Plan evidence IDs do not match.")
                request.plan.issue_title = actual.title
                request.plan.issue_url = actual.html_url
            return store.save(request, actual.title, actual.html_url)
        return run(issue.owner, issue.repo, save)

    @router.patch("/api/workspace/{entry_id}", response_model=WorkspaceEntry)
    def update_workspace(entry_id: int, request: WorkspaceUpdate, store: Annotated[WorkspaceStore, Depends(workspace)]):
        entry = store.update(entry_id, request.progress)
        if not entry:
            raise HTTPException(status_code=404, detail="Workspace entry not found.")
        return entry

    @router.delete("/api/workspace/{entry_id}", status_code=204)
    def delete_workspace(entry_id: int, store: Annotated[WorkspaceStore, Depends(workspace)]):
        if not store.delete(entry_id):
            raise HTTPException(status_code=404, detail="Workspace entry not found.")

    return router
