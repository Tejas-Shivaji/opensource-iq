# Deployment

## Free public demo on Render

The root `Dockerfile` and `render.yaml` prepare a single free web service. The image serves the built React frontend and FastAPI API from the same origin. The Blueprint selects the Free compute plan.

Public demo mode disables Gemini and all workspace endpoints. The full local experience remains available with the normal development commands. GitHub requests remain subject to public API limits. Local SQLite files on Render's free service are temporary.

The public frontend falls back to a dated OLake snapshot when GitHub returns a rate-limit or unavailable response. Saved data is labelled in the interface. It contains public repository metadata, documentation, and open-issue metadata without issue descriptions. Other repositories and closed-issue queries require a live response. Refresh the snapshot using `tools/capture-demo-snapshot.py` with the backend environment and review the changes before publishing.

For an eligible Render account, open the Render Dashboard, choose New → Blueprint, connect this repository, and review the proposed Free service before approving it. Keep payment details off the account if you want usage to stop at the included limits. Do not add Gemini credentials to the public demo. Verify the service URL and its `/api/health` endpoint after deployment.

Render's [terms](https://render.com/terms) require users to be at least 16 and legally able to enter the agreement. Render's [free hosting documentation](https://render.com/docs/free) describes idle sleep, storage loss, and usage limits. The [billing FAQ](https://render.com/docs/faq) explains possible overages when a payment method is attached.

## Local containers

Install Docker with Compose, then run from the repository root.

    Copy-Item .env.example .env
    docker compose up --build

Open [http://localhost:8080](http://localhost:8080). The frontend proxies API requests to the backend. The named `workspace-data` volume persists SQLite data across container restarts. The backend health check uses `/api/health`. The Compose ports bind to loopback.

Configure optional `GITHUB_TOKEN` and `GEMINI_API_KEY` in the ignored environment file or the hosting platform's secret manager. Never include credentials in the frontend build. To stop containers, use `docker compose down`. Avoid `down -v` unless you intend to delete the workspace volume.

## Hosted deployment

Deploy the backend as a Python service using the backend Dockerfile or install the package from `backend` and run `uvicorn app.main:app --host 0.0.0.0 --port <PORT>`. Mount a persistent writable disk and set `SQLITE_DATABASE_PATH` to a file on it. Back up the database. An ephemeral filesystem will lose saved work.

Deploy the frontend as a static Vite build or use its Dockerfile with a reverse proxy configured for the backend. For a separate API origin, set `VITE_API_BASE_URL` at build time and set `CORS_ORIGINS` on the backend to the exact frontend origin. Rebuild the frontend when its API origin changes.

The MVP has no user authentication. Its workspace and expensive plan endpoint must be protected by an authenticated reverse proxy or equivalent access control before public exposure. Use TLS, restrict backend access to the proxy, configure service-level rate limits and provider spending limits, and keep secrets in the host's secret manager. The per-process planner limiter is not a distributed abuse control.

Verify the deployed frontend, `/api/health`, repository retrieval, workspace persistence, and a real Gemini plan. Check logs for errors without recording keys or request bodies. No deployment has been performed by this repository's configuration alone.
