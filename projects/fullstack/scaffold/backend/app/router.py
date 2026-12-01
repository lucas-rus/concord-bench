"""Lightweight zero-dependency HTTP router with FastAPI-style decorators."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse


@dataclass
class Request:
    method: str
    path: str
    path_params: dict[str, str]
    query: dict[str, str]
    body: Any


@dataclass
class Response:
    status: int = 200
    body: Any = None


class HttpError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


class App:
    def __init__(self) -> None:
        self._routes: list[tuple[str, str, re.Pattern[str], Callable[..., Any]]] = []

    def _add(self, method: str, pattern: str, fn: Callable[..., Any]) -> Callable[..., Any]:
        # Convert /api/issues/{id} -> ^/api/issues/(?P<id>[^/]+)$
        regex_str = "^" + re.sub(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}", r"(?P<\1>[^/]+)", pattern) + "$"
        self._routes.append((method.upper(), pattern, re.compile(regex_str), fn))
        return fn

    def get(self, pattern: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        return lambda fn: self._add("GET", pattern, fn)

    def post(self, pattern: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        return lambda fn: self._add("POST", pattern, fn)

    def put(self, pattern: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        return lambda fn: self._add("PUT", pattern, fn)

    def patch(self, pattern: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        return lambda fn: self._add("PATCH", pattern, fn)

    def delete(self, pattern: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        return lambda fn: self._add("DELETE", pattern, fn)

    def dispatch(self, method: str, raw_path: str, body: Any = None) -> Response:
        parsed = urlparse(raw_path)
        path = parsed.path.rstrip("/") or "/"
        query = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}
        method_u = method.upper()
        for r_method, _pat, regex, fn in self._routes:
            if r_method != method_u:
                continue
            m = regex.match(path)
            if m:
                req = Request(
                    method=method_u,
                    path=path,
                    path_params=m.groupdict(),
                    query=query,
                    body=body,
                )
                try:
                    result = fn(req)
                except HttpError as err:
                    return Response(status=err.status, body={"error": err.detail})
                except Exception as err:
                    return Response(status=500, body={"error": str(err)})
                if isinstance(result, Response):
                    return result
                return Response(status=200, body=result)
        return Response(status=404, body={"error": f"Not found: {method_u} {path}"})


def make_server(app: App, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _handle(self, method: str) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length) if length > 0 else b""
            body: Any = None
            if raw:
                try:
                    body = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    self._send(Response(status=400, body={"error": "Invalid JSON body"}))
                    return
            resp = app.dispatch(method, self.path, body)
            self._send(resp)

        def _send(self, resp: Response) -> None:
            payload = json.dumps(resp.body).encode("utf-8") if resp.body is not None else b""
            self.send_response(resp.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if payload:
                self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            self._handle("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._handle("POST")

        def do_PUT(self) -> None:  # noqa: N802
            self._handle("PUT")

        def do_PATCH(self) -> None:  # noqa: N802
            self._handle("PATCH")

        def do_DELETE(self) -> None:  # noqa: N802
            self._handle("DELETE")

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return ThreadingHTTPServer((host, port), Handler)
