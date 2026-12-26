# OpenSource IQ

OpenSource IQ helps contributors understand public GitHub repositories, find issues, build evidence-backed contribution plans, and check pull request readiness. The default repository is `datazip-inc/olake-go`. The repository picker also accepts other public repositories.

The frontend uses React, TypeScript, and Vite. The separate FastAPI backend calls GitHub and, when configured, Gemini. SQLite stores issue snapshots and a local contributor workspace.

## Product walkthrough

1. **Overview** loads live repository metadata.
2. **Repository Intelligence** shows the README, contribution guides, file tree, language byte counts, and documented setup and testing sections with GitHub source links.
3. **Issue Explorer** searches the retrieved issue titles and descriptions, filters by state and label, sorts results, and explains suitability signals. An explicit beginner label is distinguished from a heuristic.
4. **Contribution Planner** retrieves the issue and matching repository excerpts before requesting a structured Gemini plan. File links come from the retrieved tree, and proposed steps remain hypotheses.
5. **PR Readiness** checks a public PR's description, linked issues, changed-file names, CI check runs, and review activity where available. A description-only check is also available.
6. **My Workspace** saves issues and plans in SQLite, tracks progress, and removes entries.

![OpenSource IQ overview](docs/screenshots/overview.jpg)

![Issue Explorer](docs/screenshots/issue-explorer.jpg)

![PR Readiness](docs/screenshots/pr-readiness.jpg)

Screenshots show the local application. The explorer uses a saved snapshot when GitHub was rate-limited. The PR report uses a labeled sample description.

## Architecture

    Browser → React / Vite → FastAPI → GitHub REST API
                                ├── Gemini API (optional)
                                └── SQLite (local workspace and snapshots)

## Public demo deployment

Open the [live OpenSource IQ demo](https://opensource-iq-demo.onrender.com/).

For an eligible Render account, use [Deploy to Render](https://render.com/deploy?repo=https://github.com/Tejas-Shivaji/opensource-iq) to review the included Free Blueprint. The service serves the React build and FastAPI API from the same origin. No API keys are required for the read-only demo.

Public demo mode disables plan generation and the shared workspace. GitHub rate limits apply, and free hosting can sleep or lose local files. See [deployment notes](docs/DEPLOYMENT.md) for details and verification steps. A live URL will be available only after the hosting service completes deployment.

If GitHub rate-limits the public demo, the default OLake repository can display a dated, read-only snapshot of its overview, documentation, and open issues. The interface labels saved data. Other repositories and closed-issue searches require a live response. The snapshot omits issue descriptions. Maintainers can refresh it with `python tools/capture-demo-snapshot.py` using the backend environment.

The backend validates repository and PR inputs, retrieves public source data, and keeps provider credentials on the server. The frontend renders external content without raw HTML.

## Prerequisites

- Python 3.10 or newer
- Node.js 22.12 or newer and npm
- Internet access for live GitHub data
- A Gemini API key for plan generation

## Local setup

From the repository root in PowerShell, create the local configuration.

    Copy-Item .env.example .env

Edit the ignored `.env` file privately if you want Gemini or authenticated GitHub requests. Do not commit it or share its contents.

Start the backend in one terminal.

    cd backend
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    python -m uvicorn app.main:app --reload

Start the frontend from the repository root in another terminal.

    cd frontend
    npm ci
    npm run dev

Open [the dashboard](http://localhost:5173). The API documentation is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs), and the health endpoint is at [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health).

## Environment variables

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | Browser-visible API origin for the frontend. Defaults to `http://127.0.0.1:8000`. Never put secrets in variables prefixed `VITE_`. |
| `SQLITE_DATABASE_PATH` | Backend database path. The example uses `./data/opensource-iq.sqlite3` relative to the backend working directory. |
| `GITHUB_TOKEN` | Optional server-side token for public GitHub API requests. Higher rate limits depend on GitHub. |
| `GEMINI_API_KEY` | Server-side key required for AI plans. An absent key produces a clear unavailable response. |
| `GEMINI_MODEL` | Gemini model ID. The example defaults to `gemini-4-hydrogen`. Availability depends on the account and region. |
| `CORS_ORIGINS` | Comma-separated browser origins allowed to call the API. Localhost and 127.0.0.1 development origins are also accepted. |

## Verification

Run from the repository root in PowerShell.

    cd backend
    .\.venv\Scripts\python.exe -m pytest
    cd ..\frontend
    npm test
    npm run build
    npx tsc --noEmit -p tsconfig.app.json

Tests mock external services and do not require credentials. See [the demo guide](docs/DEMO.md) for a walkthrough, [deployment notes](docs/DEPLOYMENT.md) for container configuration, and [the quality report](docs/QUALITY-REPORT.md) for verification results.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Process health |
| GET | `/api/repositories/{owner}/{repo}` | Repository overview |
| GET | `/api/repositories/{owner}/{repo}/issues` | Open issue snapshot |
| GET | `/api/repositories/{owner}/{repo}/readme` | README |
| GET | `/api/repositories/{owner}/{repo}/contribution-guide` | Contribution guides |
| GET | `/api/repositories/{owner}/{repo}/tree` | Recursive file tree |
| GET | `/api/repositories/{owner}/{repo}/languages` | Language byte counts |
| GET | `/api/repositories/{owner}/{repo}/setup` | Documented setup and testing sections |
| GET | `/api/repositories/{owner}/{repo}/issue-explorer` | Issues and suitability signals, with `state` and `limit` |
| POST | `/api/plans` | Generate a plan for an issue |
| POST | `/api/pr-readiness` | Check a PR URL or description |
| GET, POST | `/api/workspace` | List or save entries |
| PATCH, DELETE | `/api/workspace/{id}` | Update progress or remove an entry |

## Limitations and security

- GitHub limits unauthenticated requests. Responses are bounded and some endpoints cache results for five minutes. Issue Explorer searches the retrieved set, up to 100 issues. Saved open snapshots may omit descriptions and are marked stale.
- Large GitHub trees and PR file lists can be truncated. The interface reports incomplete data. A PR check inspects metadata and file names and does not execute tests or perform a code review.
- Plan quality depends on matching source excerpts and the model. Review all suggestions before coding. The backend limits plan requests per process and rejects unknown evidence IDs and unverified paths.
- The workspace is a single-user local MVP without authentication. Anyone with API access can read or modify it. Keep it on loopback until an authenticated, TLS-protected deployment is configured. Public demo mode disables workspace access.
- Secrets are excluded from Git and container contexts. Public source excerpts and issue text are sent to Gemini when generating a plan. Avoid submitting sensitive content.
- Deployment and live Gemini verification require external access and credentials. No public deployment is implied by the included configuration.
