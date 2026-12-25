import json
from contextlib import closing
from datetime import datetime, timezone

from app.planner import SECRET_PATTERN
from app.schemas.product import ContributionPlan, IssueRequest, WorkspaceCreate, WorkspaceEntry
from app.storage import SQLiteIssueStore


class WorkspaceStore:
    """Local single-user workspace. Only validated issue and plan fields are stored."""

    def __init__(self, database: SQLiteIssueStore) -> None:
        self.database = database

    def initialize(self) -> None:
        with closing(self.database._connect()) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workspace_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL, owner TEXT NOT NULL, repo TEXT NOT NULL,
                    number INTEGER NOT NULL, title TEXT NOT NULL, source_url TEXT NOT NULL,
                    plan TEXT, progress TEXT NOT NULL, created_at TEXT NOT NULL,
                    UNIQUE(kind, owner, repo, number)
                )
            """)
            connection.commit()

    @staticmethod
    def _entry(row) -> WorkspaceEntry:
        return WorkspaceEntry(id=row["id"], kind=row["kind"],
                              issue=IssueRequest(owner=row["owner"], repo=row["repo"], number=row["number"]),
                              title=row["title"], source_url=row["source_url"],
                              plan=ContributionPlan.model_validate_json(row["plan"]) if row["plan"] else None,
                              progress=row["progress"], created_at=row["created_at"])

    def list(self) -> list[WorkspaceEntry]:
        with closing(self.database._connect()) as connection:
            return [self._entry(row) for row in connection.execute(
                "SELECT * FROM workspace_entries ORDER BY id DESC LIMIT 200"
            )]

    def save(self, request: WorkspaceCreate, title: str, source_url: str) -> WorkspaceEntry:
        if (request.kind == "plan") != (request.plan is not None):
            raise ValueError("A plan is required only for plan entries.")
        if request.plan and request.plan.issue != request.issue:
            raise ValueError("Plan and issue must match.")
        plan = request.plan.model_dump_json() if request.plan else None
        if SECRET_PATTERN.search((plan or "") + title):
            raise ValueError("Credential-like text cannot be saved.")
        issue = request.issue
        with closing(self.database._connect()) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO workspace_entries (kind, owner, repo, number, title, source_url, plan, progress, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(kind, owner, repo, number) DO UPDATE SET
                        title=excluded.title, source_url=excluded.source_url, plan=excluded.plan
                """, (request.kind, issue.owner.lower(), issue.repo.lower(), issue.number, title, source_url,
                      plan, request.progress, datetime.now(timezone.utc).isoformat()))
                row = connection.execute("""
                    SELECT * FROM workspace_entries WHERE kind=? AND owner=? AND repo=? AND number=?
                """, (request.kind, issue.owner.lower(), issue.repo.lower(), issue.number)).fetchone()
            return self._entry(row)

    def update(self, entry_id: int, progress: str) -> WorkspaceEntry | None:
        with closing(self.database._connect()) as connection:
            with connection:
                connection.execute("UPDATE workspace_entries SET progress=? WHERE id=?", (progress, entry_id))
                row = connection.execute("SELECT * FROM workspace_entries WHERE id=?", (entry_id,)).fetchone()
            return self._entry(row) if row else None

    def delete(self, entry_id: int) -> bool:
        with closing(self.database._connect()) as connection:
            with connection:
                result = connection.execute("DELETE FROM workspace_entries WHERE id=?", (entry_id,))
                return result.rowcount > 0
