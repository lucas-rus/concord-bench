"""Smoke test for the PulseBoard backend scaffold."""

from backend.app import app


def test_health(tmp_path):
    db_file = str(tmp_path / "test.sqlite3")
    status, payload = app.dispatch("GET", "/api/health", db_path=db_file)
    assert status == 200
    assert payload == {"status": "ok", "service": "pulseboard"}
