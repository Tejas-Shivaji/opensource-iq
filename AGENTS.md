# Project conventions

## Project layout

- Keep the React application in `frontend/` and the FastAPI service in `backend/`.
- Keep API clients and integrations in their own modules as they are introduced.
- Do not add generated build output, local databases, virtual environments, or secrets to version control.

## Engineering

- Use TypeScript for frontend application code and Python type hints for backend code.
- Keep UI components small and make interactive controls accessible by keyboard and screen reader.
- Read credentials and environment-specific settings from environment variables. Never commit real credentials.
- Do not present placeholder values as repository facts. Clearly label data that has not been loaded.
- Do not add AI behavior until a real provider integration is implemented.

## Verification

- Frontend: run `npm test` and `npm run build` from `frontend/`.
- Backend: run `python -m pytest` from `backend/`.
- Add focused tests for implemented behavior when extending either application.
