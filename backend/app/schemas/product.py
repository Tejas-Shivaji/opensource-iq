from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.issues import RepositoryIssue

RepoName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IssueRequest(InputModel):
    owner: RepoName
    repo: RepoName
    number: int = Field(ge=1, le=2_147_483_647)


class Suitability(BaseModel):
    kind: Literal["explicit_label", "appears_approachable", "unspecified"]
    reasons: list[str]


class ExploredIssue(BaseModel):
    issue: RepositoryIssue
    suitability: Suitability


class ExplorerResponse(BaseModel):
    issues: list[ExploredIssue]
    state: str
    limit: int
    stale: bool = False
    synced_at: datetime | None = None


class EvidenceReason(BaseModel):
    id: str
    rationale: ShortText


class PlanDraft(BaseModel):
    summary: ShortText
    explanation: ShortText
    concepts: list[ShortText] = Field(max_length=12)
    evidence_ids: list[str] = Field(max_length=6)
    evidence_reasons: list[EvidenceReason] = Field(default_factory=list, max_length=6)
    steps: list[ShortText] = Field(max_length=12)
    tests: list[ShortText] = Field(max_length=12)
    risks: list[ShortText] = Field(max_length=12)
    questions: list[ShortText] = Field(max_length=12)


class Evidence(BaseModel):
    id: str
    path: str
    source_url: str
    excerpt: str
    reason: str | None = None


class ContributionPlan(BaseModel):
    issue: IssueRequest
    issue_title: str
    issue_url: str
    draft: PlanDraft
    evidence: list[Evidence]
    context_note: str


class PRRequest(InputModel):
    url: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=12000)


class ReadinessCheck(BaseModel):
    name: str
    status: Literal["present", "missing", "unknown"]
    explanation: str


class PRReport(BaseModel):
    title: str | None
    source_url: str | None
    linked_issues: list[int]
    checks: list[ReadinessCheck]
    suggestions: list[str]
    limitations: list[str]
    changed_files: list[str] = Field(default_factory=list)
    files_complete: bool = False


class WorkspaceCreate(InputModel):
    kind: Literal["issue", "plan"]
    issue: IssueRequest
    plan: ContributionPlan | None = None
    progress: Literal["saved", "in_progress", "done"] = "saved"


class WorkspaceUpdate(InputModel):
    progress: Literal["saved", "in_progress", "done"]


class WorkspaceEntry(BaseModel):
    id: int
    kind: Literal["issue", "plan"]
    issue: IssueRequest
    title: str
    source_url: str
    plan: ContributionPlan | None
    progress: Literal["saved", "in_progress", "done"]
    created_at: datetime
