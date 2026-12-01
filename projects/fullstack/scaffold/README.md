# PulseBoard

Full-stack issue & sprint tracker benchmark (SQLite + Python HTTP API + strict TypeScript frontend).

## Layout
- `db/schema.sql` — SQLite schema (foreign keys enabled)
- `backend/db.py` — SQLite connection & schema bootstrap
- `backend/app.py` — Decorator-based HTTP router (`@app.get`, `@app.post`, `@app.patch`, `@app.delete`) and `create_server()`
- `backend/server.py` — CLI server (`PULSEBOARD_HOST`, `PULSEBOARD_PORT`, `PULSEBOARD_DB`)
- `frontend/src/types.ts` — Shared TypeScript domain interfaces
- `frontend/src/api.ts` — `PulseClient` HTTP client using `fetch`
- `scripts/test.sh` — Runs backend `pytest` + frontend `tsc --noEmit` + `node --test`
