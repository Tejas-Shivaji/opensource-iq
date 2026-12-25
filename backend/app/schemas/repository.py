from datetime import datetime

from pydantic import BaseModel


class RepositoryOverview(BaseModel):
    """Verified fields returned by GitHub's repository endpoint."""

    full_name: str
    description: str | None
    html_url: str
    stargazers_count: int
    open_issues_count: int
    forks_count: int
    default_branch: str
    language: str | None
    updated_at: datetime
