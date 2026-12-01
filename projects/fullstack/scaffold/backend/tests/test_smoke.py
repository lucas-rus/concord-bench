"""Smoke tests for TrackHub backend."""

from pathlib import Path

from backend.app.routes import create_app


def test_health(tmp_path: Path) -> None:
    app = create_app(str(tmp_path / "test.db"))
    resp = app.dispatch("GET", "/api/health")
    assert resp.status == 200
    assert resp.body == {"status": "ok"}
