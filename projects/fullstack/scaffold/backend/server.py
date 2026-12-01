"""CLI entrypoint to run the PulseBoard HTTP server."""

from __future__ import annotations

import os
import sys

from .app import create_server


def main() -> None:
    host = os.environ.get("PULSEBOARD_HOST", "127.0.0.1")
    port = int(os.environ.get("PULSEBOARD_PORT", "8080"))
    db_path = os.environ.get("PULSEBOARD_DB", "pulseboard.sqlite3")
    srv = create_server(host=host, port=port, db_path=db_path)
    actual_port = srv.server_address[1]
    print(f"READY http://{host}:{actual_port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
