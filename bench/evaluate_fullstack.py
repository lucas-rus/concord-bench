#!/usr/bin/env python3
"""Held-out end-to-end evaluator for the PulseBoard full-stack benchmark.

Checks:
  1. SQLite schema (`db/schema.sql`) loads cleanly with foreign keys enabled.
  2. Strict TypeScript compilation (`tsc`) of `frontend/`.
  3. Live Python HTTP server (`backend/server.py`) backed by a fresh SQLite DB.
  4. 25 real end-to-end tests (`projects/fullstack/eval_e2e.mjs`) importing the
     compiled TypeScript frontend and hitting the live server over HTTP fetch().
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "projects" / "fullstack"
EVAL_E2E = PROJECT / "eval_e2e.mjs"


def ensure_node_modules(repo: Path) -> None:
    nm = repo / "frontend" / "node_modules"
    if nm.exists():
        return
    scaffold_nm = PROJECT / "scaffold" / "frontend" / "node_modules"
    if scaffold_nm.exists():
        nm.symlink_to(scaffold_nm)
        return
    subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=repo / "frontend", check=True)


def evaluate(repo: Path, python_exe: str | None = None) -> dict:
    repo = repo.resolve()
    py = python_exe or sys.executable
    result = {
        "schema_ok": False,
        "tsc_ok": False,
        "server_ok": False,
        "passed": 0,
        "total": 25,
        "failures": [],
        "error": None,
    }

    # 1. SQLite schema check
    schema_file = repo / "db" / "schema.sql"
    if not schema_file.exists():
        result["error"] = "db/schema.sql missing"
        return result
    try:
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(schema_file.read_text(encoding="utf-8"))
        conn.close()
        result["schema_ok"] = True
    except Exception as exc:
        result["error"] = f"schema.sql error: {exc}"
        return result

    # 2. TypeScript strict build
    try:
        ensure_node_modules(repo)
        tsc = subprocess.run(
            ["npm", "run", "build"],
            cwd=repo / "frontend",
            capture_output=True,
            text=True,
            timeout=60,
        )
        if tsc.returncode != 0:
            result["error"] = f"tsc failed:\n{(tsc.stdout + tsc.stderr)[-1200:]}"
            return result
        result["tsc_ok"] = True
    except Exception as exc:
        result["error"] = f"tsc error: {exc}"
        return result

    # 3. Boot live Python+SQLite backend server on ephemeral port
    with tempfile.TemporaryDirectory(prefix="pulseboard-e2e-") as tmpdir:
        db_file = str(Path(tmpdir) / "e2e.sqlite3")
        env = os.environ.copy()
        env["PYTHONPATH"] = str(repo)
        env["PULSEBOARD_HOST"] = "127.0.0.1"
        env["PULSEBOARD_PORT"] = "0"
        env["PULSEBOARD_DB"] = db_file

        srv = subprocess.Popen(
            [py, "-m", "backend.server"],
            cwd=repo,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        base_url = None
        try:
            deadline = time.time() + 10.0
            while time.time() < deadline:
                if srv.poll() is not None:
                    err = srv.stderr.read() if srv.stderr else ""
                    result["error"] = f"server exited early ({srv.returncode}): {err[-800:]}"
                    return result
                line = srv.stdout.readline() if srv.stdout else ""
                if line.startswith("READY "):
                    base_url = line.strip().split(" ", 1)[1]
                    break
            if not base_url:
                result["error"] = "server did not print READY within 10s"
                return result
            result["server_ok"] = True

            # 4. Run held-out Node E2E suite against live server
            e2e_env = os.environ.copy()
            e2e_env["PULSEBOARD_URL"] = base_url
            e2e_env["PULSEBOARD_FRONTEND_DIST"] = str(repo / "frontend" / "dist")
            proc = subprocess.run(
                ["node", "--test", "--test-reporter=tap", str(EVAL_E2E)],
                cwd=repo / "frontend",
                env=e2e_env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            tap = proc.stdout + "\n" + proc.stderr
            passed = 0
            failures = []
            for line in tap.splitlines():
                m_ok = re.match(r"^ok\s+\d+\s+-\s+(.*)$", line)
                m_fail = re.match(r"^not ok\s+\d+\s+-\s+(.*)$", line)
                if m_ok:
                    passed += 1
                elif m_fail:
                    failures.append(m_fail.group(1).strip())
            result["passed"] = passed
            result["failures"] = failures
            if passed == 0 and not failures and proc.returncode != 0:
                result["error"] = tap[-1200:]
        finally:
            srv.terminate()
            try:
                srv.wait(timeout=3)
            except subprocess.TimeoutExpired:
                srv.kill()

    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluate a PulseBoard full-stack repo")
    ap.add_argument("repo", type=Path)
    ap.add_argument("--python", default=None)
    args = ap.parse_args()
    res = evaluate(args.repo, python_exe=args.python)
    print(json.dumps(res, indent=2))
    return 0 if res["passed"] == res["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
