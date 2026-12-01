#!/usr/bin/env python3
"""Held-out end-to-end evaluator for the polyglot full-stack benchmark (`projects/fullstack`).

Verifies:
1. `db/schema.sql` loads cleanly into a fresh SQLite database.
2. `frontend/tsconfig.json` compiles cleanly under strict `tsc`.
3. Starts the real Python HTTP server (`backend/app/server.py`) on an ephemeral port.
4. Runs all 30 held-out end-to-end tests (`projects/fullstack/eval_spec.mjs`) from
   compiled TypeScript calling the live Python backend over HTTP via `fetch`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "projects" / "fullstack"
EVAL_SPEC = PROJECT / "eval_spec.mjs"


def find_tsc(repo: Path) -> str | None:
    env_tsc = os.environ.get("TRACKHUB_TSC")
    if env_tsc and os.access(env_tsc, os.X_OK):
        return env_tsc
    for cand in [
        repo / "frontend" / "node_modules" / ".bin" / "tsc",
        repo / "node_modules" / ".bin" / "tsc",
        Path.home() / "bsc" / "node_modules" / ".bin" / "tsc",
        Path("/Users/a/BSc/eval-cache/private/node-cache/node_modules/.bin/tsc"),
    ]:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return shutil.which("tsc")


def evaluate(repo: Path, python_exe: str = sys.executable) -> dict:
    repo = repo.resolve()
    result: dict = {
        "schema_ok": False,
        "tsc_ok": False,
        "server_ok": False,
        "passed": 0,
        "total": 30,
        "sections": {},
        "failures": [],
    }

    tmp_dir = Path(tempfile.mkdtemp(prefix="trackhub-eval-"))
    server_proc: subprocess.Popen | None = None
    try:
        # 1. SQL schema check
        schema_path = repo / "db" / "schema.sql"
        db_path = tmp_dir / "eval.db"
        if not schema_path.is_file():
            result["failures"].append("db/schema.sql missing")
            return result
        try:
            conn = sqlite3.connect(str(db_path))
            conn.executescript(schema_path.read_text(encoding="utf-8"))
            conn.commit()
            conn.close()
            result["schema_ok"] = True
        except Exception as exc:
            result["failures"].append(f"schema.sql error: {exc}")
            return result

        # 2. Strict TypeScript build
        tsc = find_tsc(repo)
        if not tsc:
            result["failures"].append("tsc binary not found")
            return result
        tsc_res = subprocess.run(
            [tsc, "-p", str(repo / "frontend" / "tsconfig.json")],
            cwd=str(repo),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if tsc_res.returncode != 0:
            result["failures"].append(f"tsc failed: {(tsc_res.stdout + tsc_res.stderr)[:600]}")
            return result
        result["tsc_ok"] = True

        # 3. Start real Python HTTP server on ephemeral port with fresh DB
        live_db = tmp_dir / "live.db"
        env = os.environ.copy()
        env["PYTHONPATH"] = str(repo)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        server_proc = subprocess.Popen(
            [python_exe, "-m", "backend.app.server", "--port", "0", "--db", str(live_db)],
            cwd=str(repo),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        port: int | None = None
        deadline = time.time() + 15.0
        while time.time() < deadline:
            line = server_proc.stdout.readline() if server_proc.stdout else ""
            if line.startswith("READY "):
                port = int(line.strip().split()[1])
                break
            if server_proc.poll() is not None:
                break
        if port is None:
            err = server_proc.stderr.read() if server_proc.stderr else ""
            result["failures"].append(f"server failed to start: {err[:400]}")
            return result
        result["server_ok"] = True

        # 4. Run held-out eval_spec.mjs against live server
        eval_copy = tmp_dir / "eval_spec.mjs"
        shutil.copy2(EVAL_SPEC, eval_copy)
        node_env = os.environ.copy()
        node_env["TRACKHUB_BASE_URL"] = f"http://127.0.0.1:{port}"
        node_res = subprocess.run(
            [
                "node",
                "--import",
                str(repo / "scripts" / "ts-alias.mjs"),
                "--test",
                "--test-reporter",
                "tap",
                str(eval_copy),
            ],
            cwd=str(repo),
            env=node_env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        tap = node_res.stdout + "\n" + node_res.stderr
        passed = 0
        sections: dict[str, list[int]] = {}
        for line in tap.splitlines():
            m = re.match(r"^(ok|not ok)\s+\d+\s+-\s+(.+)$", line.strip())
            if not m:
                continue
            ok = m.group(1) == "ok"
            name = m.group(2).strip()
            sec = name.split(":", 1)[0].strip() if ":" in name else "other"
            sections.setdefault(sec, [0, 0])
            sections[sec][1] += 1
            if ok:
                passed += 1
                sections[sec][0] += 1
            else:
                result["failures"].append(name)
        result["passed"] = passed
        result["sections"] = {k: {"passed": v[0], "total": v[1]} for k, v in sections.items()}
        return result
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", type=Path)
    ap.add_argument("--python", default=sys.executable)
    args = ap.parse_args()
    res = evaluate(args.repo, args.python)
    print(json.dumps(res, indent=2))
    return 0 if res["passed"] == res["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
