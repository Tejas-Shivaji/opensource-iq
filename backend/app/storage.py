import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.issues import IssueLabel, IssueSnapshot, RepositoryIssue


class SQLiteIssueStore:
    """Persist the latest open issue snapshot for each tracked repository."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)

    @classmethod
    def from_environment(cls) -> "SQLiteIssueStore":
        backend_root = Path(__file__).resolve().parents[1]
        configured_path = os.getenv("SQLITE_DATABASE_PATH")
        if configured_path:
            path = Path(configured_path)
            if not path.is_absolute():
                path = backend_root / path
        else:
            path = backend_root / "data" / "opensource-iq.sqlite3"
        return cls(path)

    def _connect(self) -> sqlite3.Connection:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS repositories (
                    owner TEXT NOT NULL,
                    name TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    synced_at TEXT NOT NULL,
                    PRIMARY KEY (owner, name)
                );

                CREATE TABLE IF NOT EXISTS issues (
                    owner TEXT NOT NULL,
                    repository TEXT NOT NULL,
                    number INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    html_url TEXT NOT NULL,
                    state TEXT NOT NULL,
                    comments INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (owner, repository, number),
                    FOREIGN KEY (owner, repository)
                        REFERENCES repositories(owner, name) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS issue_labels (
                    owner TEXT NOT NULL,
                    repository TEXT NOT NULL,
                    issue_number INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    color TEXT,
                    PRIMARY KEY (owner, repository, issue_number, name),
                    FOREIGN KEY (owner, repository, issue_number)
                        REFERENCES issues(owner, repository, number) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS issues_by_repository_updated
                    ON issues(owner, repository, updated_at DESC);
                """
            )

    def replace_open_issues(
        self,
        owner: str,
        repository: str,
        full_name: str,
        issues: list[RepositoryIssue],
    ) -> datetime:
        canonical_owner = owner.lower()
        canonical_repository = repository.lower()
        synced_at = datetime.now(timezone.utc)

        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO repositories (owner, name, full_name, synced_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(owner, name) DO UPDATE SET
                        full_name = excluded.full_name,
                        synced_at = excluded.synced_at
                    """,
                    (canonical_owner, canonical_repository, full_name, synced_at.isoformat()),
                )
                connection.execute(
                    "DELETE FROM issues WHERE owner = ? AND repository = ?",
                    (canonical_owner, canonical_repository),
                )

                for issue in issues:
                    connection.execute(
                        """
                        INSERT INTO issues (
                            owner, repository, number, title, html_url, state,
                            comments, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            canonical_owner,
                            canonical_repository,
                            issue.number,
                            issue.title,
                            issue.html_url,
                            issue.state,
                            issue.comments,
                            issue.created_at.isoformat(),
                            issue.updated_at.isoformat(),
                        ),
                    )
                    connection.executemany(
                        """
                        INSERT INTO issue_labels (owner, repository, issue_number, name, color)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        [
                            (canonical_owner, canonical_repository, issue.number, label.name, label.color)
                            for label in issue.labels
                        ],
                    )
        return synced_at

    def get_snapshot(self, owner: str, repository: str) -> IssueSnapshot | None:
        canonical_owner = owner.lower()
        canonical_repository = repository.lower()
        with closing(self._connect()) as connection:
            repository_row = connection.execute(
                "SELECT full_name, synced_at FROM repositories WHERE owner = ? AND name = ?",
                (canonical_owner, canonical_repository),
            ).fetchone()
            if repository_row is None:
                return None

            issue_rows = connection.execute(
                """
                SELECT number, title, html_url, state, comments, created_at, updated_at
                FROM issues
                WHERE owner = ? AND repository = ?
                ORDER BY updated_at DESC, number DESC
                """,
                (canonical_owner, canonical_repository),
            ).fetchall()
            label_rows = connection.execute(
                """
                SELECT issue_number, name, color
                FROM issue_labels
                WHERE owner = ? AND repository = ?
                ORDER BY name COLLATE NOCASE
                """,
                (canonical_owner, canonical_repository),
            ).fetchall()

        labels_by_issue: dict[int, list[IssueLabel]] = {}
        for label_row in label_rows:
            labels_by_issue.setdefault(label_row["issue_number"], []).append(
                IssueLabel(name=label_row["name"], color=label_row["color"])
            )

        issues = [
            RepositoryIssue(
                number=row["number"],
                title=row["title"],
                html_url=row["html_url"],
                state=row["state"],
                comments=row["comments"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                labels=labels_by_issue.get(row["number"], []),
            )
            for row in issue_rows
        ]
        return IssueSnapshot(
            repository_full_name=repository_row["full_name"],
            synced_at=repository_row["synced_at"],
            issues=issues,
        )
