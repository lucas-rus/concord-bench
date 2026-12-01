"""Run the TrackHub HTTP server on 127.0.0.1:<port> (prints READY <port> to stdout)."""

from __future__ import annotations

import argparse
import sys

from backend.app.router import make_server
from backend.app.routes import create_app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--db", default=None)
    args = parser.parse_args()

    app = create_app(args.db)
    server = make_server(app, args.host, args.port)
    actual_port = server.server_address[1]
    print(f"READY {actual_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
