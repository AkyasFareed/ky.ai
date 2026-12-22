# Testing Guide

Automated tests are organized alongside each service, with this top-level `tests/` directory reserved for cross-service integration and end-to-end verification in future sprints.

## Backend Tests (`backend/tests/`)

Framework: `pytest` + `fastapi.testclient.TestClient`

Coverage in Sprint 1:
- `test_app_startup.py`: FastAPI initialization, route registration, production docs guard, structured 404 envelope, `X-Request-ID` correlation.
- `test_config.py`: Default Shafi'i madhhab, invalid madhhab rejection, empty/invalid `DATABASE_URL` rejection, wildcard CORS + credentials rejection, production `DEBUG=true` rejection, `GEMINI_API_KEY` secret masking.
- `test_database.py`: SQLAlchemy connectivity, health check helper, ORM round-trip for `system_metadata` and `audit_events`.
- `test_health.py`: `/health`, `/api/v1/health`, `/health/db`, and 503 degraded behavior without credential leakage.

Run:
```bash
cd backend && pytest
```

## Frontend Tests (`frontend/tests/`)

Framework: `Vitest` + `@testing-library/react` + `jsdom`

Coverage in Sprint 1:
- `home.test.tsx`: Header/Footer rendering, platform principles, all four Sunni madhhabs with Shafi'i marked default, and `SystemStatusCard` healthy/unavailable states.

Run:
```bash
cd frontend && npm test
```
