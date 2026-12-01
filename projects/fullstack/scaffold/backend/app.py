"""Lightweight zero-dependency HTTP router for PulseBoard.

Supports FastAPI/Flask-style route decorators:
    @app.get("/api/health")
    @app.post("/api/tasks")
    @app.patch("/api/tasks/{task_id}")
    @app.delete("/api/tasks/{task_id}")
"""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from . import db

Handler = Callable[..., tuple[int, Any] | Any]


class Router:
    def __init__(self) -> None:
        self.routes: list[tuple[str, re.Pattern[str], str, Handler]] = []

    def add_route(self, method: str, path: str, fn: Handler) -> Handler:
        pattern_str = "^" + re.sub(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}", r"(?P<\1>[^/]+)", path) + "$"
        self.routes.append((method.upper(), re.compile(pattern_str), path, fn))
        return fn

    def get(self, path: str) -> Callable[[Handler], Handler]:
        return lambda fn: self.add_route("GET", path, fn)

    def post(self, path: str) -> Callable[[Handler], Handler]:
        return lambda fn: self.add_route("POST", path, fn)

    def patch(self, path: str) -> Callable[[Handler], Handler]:
        return lambda fn: self.add_route("PATCH", path, fn)

    def put(self, path: str) -> Callable[[Handler], Handler]:
        return lambda fn: self.add_route("PUT", path, fn)

    def delete(self, path: str) -> Callable[[Handler], Handler]:
        return lambda fn: self.add_route("DELETE", path, fn)

    def dispatch(
        self,
        method: str,
        raw_path: str,
        body: dict[str, Any] | None = None,
        db_path: str | None = None,
    ) -> tuple[int, Any]:
        parsed = urlparse(raw_path)
        query = {k: v[0] if len(v) == 1 else v for k, v in parse_qs(parsed.query).items()}
        for m, regex, _tpl, fn in self.routes:
            if m != method.upper():
                continue
            match = regex.match(parsed.path)
            if not match:
                continue
            conn = db.init_db(db_path)
            try:
                res = fn(conn=conn, params=match.groupdict(), query=query, body=body or {})
                if isinstance(res, tuple) and len(res) == 2:
                    return int(res[0]), res[1]
                return 200, res
            except ValueError as exc:
                return 400, {"error": str(exc)}
            except LookupError as exc:
                return 404, {"error": str(exc)}
            finally:
                conn.close()
        return 404, {"error": f"Route not found: {method.upper()} {parsed.path}"}


app = Router()


@app.get("/api/health")
def health(conn, params, query, body):
    return 200, {"status": "ok", "service": "pulseboard"}


def create_server(host: str = "127.0.0.1", port: int = 0, db_path: str | None = None) -> ThreadingHTTPServer:
    db.init_db(db_path).close()

    class RequestHandler(BaseHTTPRequestHandler):
        def _handle(self, method: str) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = None
            if length > 0:
                raw = self.rfile.read(length).decode("utf-8")
                try:
                    body = json.loads(raw)
                except json.JSONDecodeError:
                    self._send(400, {"error": "Invalid JSON body"})
                    return
            status, payload = app.dispatch(method, self.path, body=body, db_path=db_path)
            self._send(status, payload)

        def _send(self, status: int, payload: Any) -> None:
            data = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._handle("GET")

        def do_POST(self) -> None:
            self._handle("POST")

        def do_PATCH(self) -> None:
            self._handle("PATCH")

        def do_PUT(self) -> None:
            self._handle("PUT")

        def do_DELETE(self) -> None:
            self._handle("DELETE")

        def log_message(self, format: str, *args: Any) -> None:
            pass

    return ThreadingHTTPServer((host, port), RequestHandler)
