# OpenSource IQ

OpenSource IQ is an AI-powered open source contribution intelligence platform. The initial repository scope is `datazip-inc/olake-go`.

The React + TypeScript + Vite dashboard reads live public repository metadata and open issues from GitHub through the separate FastAPI service. Issue snapshots and labels are stored in SQLite. Gemini analysis is not integrated yet.

## Requirements

- Node.js 22.12+ (Vite 8 requirement)
- Python 3.10+

## Configure local environment

```powershell
Copy-Item .env.example .env
```

`VITE_API_BASE_URL` points the frontend to FastAPI. `GITHUB_TOKEN` is optional for public repository data and is read only by the backend. Keep real credentials in the ignored `.env` file.

## Start the frontend

```powershell
cd frontend
npm install
npm run dev
```

## Start the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m uvicorn app.main:app --reload --env-file ..\.env
```

The API exposes `GET /api/health`, `GET /api/repositories/{owner}/{repo}`, and `GET /api/repositories/{owner}/{repo}/issues`. The issue endpoint refreshes the latest open issue snapshot and excludes pull requests. If GitHub is temporarily unavailable or rate-limited, it returns the last saved snapshot with `stale: true`.

## Verify

```powershell
# Frontend
cd frontend
npm test
npm run build

# Backend
cd ..\backend
python -m pytest
```

The root `.env.example` is shared by Vite and Uvicorn. The SQLite file is created under `backend/data/` by default. Never commit real API credentials.
