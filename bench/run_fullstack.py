#!/usr/bin/env python3
"""Run a team of coding agents on the PulseBoard polyglot full-stack benchmark.

Supports:
  - parallel-regions-efficient (Seamlock: --mode enforce --regions --trim-outputs)
  - parallel-integrator (uncoordinated team + 7th integrator agent)
  - parallel-off (uncoordinated team)
  - sequential (one agent per ticket, one after another)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "projects" / "fullstack"
SCAFFOLD = PROJECT / "scaffold"
TICKETS_FILE = PROJECT / "tickets.json"

sys.path.insert(0, str(ROOT / "bench"))
from evaluate_fullstack import evaluate  # noqa: E402


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def init_repo(dest: Path) -> str:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(SCAFFOLD, dest, symlinks=True, ignore=shutil.ignore_patterns("node_modules", "dist", "__pycache__", "*.sqlite3"))
    scaffold_nm = SCAFFOLD / "frontend" / "node_modules"
    if not scaffold_nm.exists():
        subprocess.run(["npm", "install", "--no-audit", "--no-fund"], cwd=SCAFFOLD / "frontend", check=True)
    (dest / "frontend" / "node_modules").symlink_to(scaffold_nm)
    (dest / "scripts" / "test.sh").chmod(0o755)
    git(dest, "init", "-b", "main")
    git(dest, "config", "user.email", "bench@seamlock.dev")
    git(dest, "config", "user.name", "Seamlock Bench")
    git(dest, "add", ".")
    git(dest, "commit", "-m", "Initial PulseBoard full-stack scaffold")
    return git(dest, "rev-parse", "HEAD")


def run_one(
    condition: str,
    run_num: int,
    agent_cli: str,
    model: str,
    seamlock_bin: str,
    python_exe: str,
    out_dir: Path,
) -> dict:
    tag = f"{condition}-{model.replace('/', '_')}-{run_num}"
    run_dir = out_dir / tag
    repo = run_dir / "repo"
    base = init_repo(repo)
    tickets = json.loads(TICKETS_FILE.read_text(encoding="utf-8"))

    env = os.environ.copy()
    env["PULSEBOARD_PYTHON"] = python_exe

    runs_root = run_dir / "runs"
    runs_root.mkdir(parents=True, exist_ok=True)
    tasks_path = runs_root / "tasks.json"
    tasks_path.write_text(json.dumps(tickets, indent=2), encoding="utf-8")

    t0 = time.time()
    print(f"[{tag}] start", flush=True)

    if condition == "sequential":
        head = base
        for tk in tickets:
            single_tasks = runs_root / f"task-{tk['name']}.json"
            single_tasks.write_text(json.dumps([tk], indent=2), encoding="utf-8")
            cmd = [
                seamlock_bin, "run",
                "--repo", str(repo),
                "--base", head,
                "--tasks", str(single_tasks),
                "--mode", "off",
                "--agent-cli", agent_cli,
                "--model", model,
                "--test-cmd", "./scripts/test.sh",
                "--out", str(runs_root / tk["name"]),
            ]
            subprocess.run(cmd, env=env, check=False)
            rpts = sorted((runs_root / tk["name"]).glob("*/report.json"))
            if rpts:
                rpt = json.loads(rpts[-1].read_text())
                if rpt.get("integration", {}).get("commit"):
                    head = rpt["integration"]["commit"]
        git(repo, "checkout", "-f", head)
        conflicts = []
    else:
        cmd = [
            seamlock_bin, "run",
            "--repo", str(repo),
            "--base", base,
            "--tasks", str(tasks_path),
            "--agent-cli", agent_cli,
            "--model", model,
            "--test-cmd", "./scripts/test.sh",
            "--out", str(runs_root / "team"),
        ]
        if condition == "parallel-regions-efficient":
            cmd += ["--mode", "enforce", "--regions", "--trim-outputs"]
        elif condition == "parallel-regions":
            cmd += ["--mode", "enforce", "--regions", "--no-lean"]
        else:
            cmd += ["--mode", "off"]
        subprocess.run(cmd, env=env, check=False)

        rpts = sorted((runs_root / "team").glob("*/report.json"))
        rpt = json.loads(rpts[-1].read_text()) if rpts else {}
        integ = rpt.get("integration", {})
        conflicts = integ.get("conflicts", [])
        head = integ.get("commit") or base
        git(repo, "checkout", "-f", head)

        if condition == "parallel-integrator" and conflicts:
            print(f"[{tag}] integrator: {len(conflicts)} conflicting branches", flush=True)
            branch_list = "\n".join(f"- {b}" for b in conflicts)
            integ_task = [{
                "name": "integrator",
                "description": (
                    "You are the integrator for the PulseBoard full-stack app (SQLite + Python backend + TypeScript frontend).\n"
                    f"The following teammate branches conflicted during integration:\n{branch_list}\n\n"
                    "Merge every listed branch cleanly into HEAD, resolve all conflicts in db/schema.sql, backend/, and frontend/, "
                    "and ensure `./scripts/test.sh` passes completely."
                ),
            }]
            it_path = runs_root / "integrator-tasks.json"
            it_path.write_text(json.dumps(integ_task, indent=2), encoding="utf-8")
            icmd = [
                seamlock_bin, "run",
                "--repo", str(repo),
                "--base", head,
                "--tasks", str(it_path),
                "--mode", "off",
                "--agent-cli", agent_cli,
                "--model", model,
                "--test-cmd", "./scripts/test.sh",
                "--out", str(runs_root / "integrator"),
            ]
            subprocess.run(icmd, env=env, check=False)
            irpts = sorted((runs_root / "integrator").glob("*/report.json"))
            if irpts:
                irpt = json.loads(irpts[-1].read_text())
                if irpt.get("integration", {}).get("commit"):
                    head = irpt["integration"]["commit"]
                    git(repo, "checkout", "-f", head)

    wall_secs = round(time.time() - t0, 1)
    ev = evaluate(repo, python_exe=python_exe)
    row = {
        "run": tag,
        "condition": condition,
        "model": model,
        "passed": ev["passed"],
        "total": ev["total"],
        "schema_ok": ev["schema_ok"],
        "tsc_ok": ev["tsc_ok"],
        "server_ok": ev["server_ok"],
        "merge_conflicts": conflicts,
        "wall_seconds": wall_secs,
        "failures": ev["failures"],
        "error": ev["error"],
    }
    with (out_dir / "results.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    print(
        f"[{tag}] {ev['passed']}/{ev['total']} E2E tests (schema={ev['schema_ok']}, tsc={ev['tsc_ok']}, server={ev['server_ok']}), "
        f"conflicts={len(conflicts)}, {wall_secs/60:.1f} min",
        flush=True,
    )
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description="Run PulseBoard full-stack benchmark")
    ap.add_argument("--condition", required=True)
    ap.add_argument("--agent-cli", default="opencode")
    ap.add_argument("--model", required=True)
    ap.add_argument("--first-run", type=int, default=1)
    ap.add_argument("--seamlock", default="seamlock")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    run_one(args.condition, args.first_run, args.agent_cli, args.model, args.seamlock, args.python, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
