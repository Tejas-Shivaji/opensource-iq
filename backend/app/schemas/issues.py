from datetime import datetime

from pydantic import BaseModel


class IssueLabel(BaseModel):
    name: str
    color: str | None = None


class RepositoryIssue(BaseModel):
    number: int
    title: str
    html_url: str
    state: str
    comments: int
    created_at: datetime
    updated_at: datetime
    labels: list[IssueLabel]
    body: str | None = None


class IssueSnapshot(BaseModel):
    repository_full_name: str
    synced_at: datetime
    stale: bool = False
    issues: list[RepositoryIssue]
