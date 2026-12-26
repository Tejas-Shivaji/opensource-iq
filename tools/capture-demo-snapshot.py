"""Capture a public, timestamped OLake fallback for the read-only demo.

Run from the repository root with the backend environment's Python. The output
omits issue bodies and is used only when the live GitHub API is unavailable.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.integrations.github import GitHubClient, GitHubIntegrationError  # noqa: E402
from app.intelligence import RepositoryIntelligence  # noqa: E402
from app.product import suitability  # noqa: E402


def main() -> None:
    client = GitHubClient()
    owner, repo = "datazip-inc", "olake-go"
    client.get_public_default_branch(owner, repo)
    overview = client.get_repository(owner, repo)
    issues = client.list_open_issues(owner, repo, limit=50)
    explored = []
    for issue in issues:
        data = issue.model_dump(mode="json")
        data.pop("body", None)
        explored.append({"issue": data, "suitability": suitability(issue).model_dump(mode="json")})
    snapshot = {
        "source": "https://github.com/datazip-inc/olake-go",
        "snapshot_at": datetime.now(timezone.utc).isoformat(),
        "overview": overview.model_dump(mode="json"),
        "issues": explored,
        "intelligence": {},
    }
    intelligence = RepositoryIntelligence(client)
    for resource, load in (
        ("readme", intelligence.readme), ("languages", intelligence.languages),
        ("tree", intelligence.tree), ("contribution-guide", intelligence.guides),
        ("setup", intelligence.setup),
    ):
        try:
            snapshot["intelligence"][resource] = load(owner, repo).model_dump(mode="json")
        except GitHubIntegrationError as error:
            print(f"Skipped {resource}: {type(error).__name__}")
    destination = ROOT / "frontend" / "public" / "olake-snapshot.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Captured {len(explored)} public issues to {destination}")


if __name__ == "__main__":
    main()
