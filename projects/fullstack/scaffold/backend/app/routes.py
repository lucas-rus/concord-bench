"""HTTP API route handlers for TrackHub."""

from __future__ import annotations

from backend.app.db import init_db
from backend.app.router import App, Request, Response

app = App()


@app.get("/api/health")
def health(_req: Request) -> Response:
    return Response(status=200, body={"status": "ok"})


def create_app(db_path: str | None = None) -> App:
    init_db(db_path)
    return app
