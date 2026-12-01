# TrackHub — Polyglot Full-Stack Issue & SLA Tracker

Monorepo with three layers:
- `db/schema.sql`: SQLite schema (`CREATE TABLE ...`).
- `backend/app/`: Pure Python 3 (stdlib only) HTTP API (`@app.get/post/patch/put/delete("/api/...")`) backed by SQLite.
- `frontend/`: Strict TypeScript (`strict: true`, `@/*` path aliases) client & workflow layer calling the backend via `fetch("/api/...")`.

## Running tests
```bash
./scripts/run-tests.sh
```
