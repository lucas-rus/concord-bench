#!/usr/bin/env python3
"""Run a team of coding agents on the polyglot full-stack benchmark (`projects/fullstack`).

Tests SQL schema (`db/schema.sql`), Python HTTP backend (`backend/app/routes.py`),
and strict TypeScript frontend (`frontend/src/` with `@/` aliases + `fetch("/api/...")`)
with zero per-ticket check hints (`--test-cmd ./scripts/run-tests.sh` only).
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
TICKETS_PATH = PROJECT / "tickets.json"

sys.path.insert(0, str(ROOT / "bench"))
from evaluate_fullstack import evaluate  # noqa: E402
from run import quota_errors  # noqa: E402


CONDITIONS = {
    "parallel-regions-efficient": ["--mode", "enforce", "--regions", "--trim-outputs"],
    "parallel-integrator": ["--mode", "off"],
    "parallel-off": ["--mode", "off"],
    "sequential": ["--mode", "off"],
}


def init_repo(dest: Path) -> str:
    shutil.copytree(SCAFFOLD, dest)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=dest, check=True)
    subprocess.run(["git", "config", "user.email", "bench@seamlock.local"], cwd=dest, check=True)
    subprocess.run(["git", "config", "user.name", "Seamlock Bench"], cwd=dest, check=True)
    subprocess.run(["git", "add", "-A"], cwd=dest, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial scaffold"], cwd=dest, check=True)
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=dest, text=True).strip()


def run_integrator(
    repo: Path,
    base: str,
    seamlock: str,
    model: str,
    agent_cli: str,
    python_exe: str,
    conflicts: list[str],
    out_dir: Path,
) -> tuple[float, int, list[str], str]:
    prompt = (
        "You are the integrator for a 6-agent polyglot full-stack sprint (SQLite `db/schema.sql`, "
        "Python HTTP backend `backend/app/routes.py`, strict TypeScript frontend `frontend/src/` with `@/` aliases).\n"
        f"The following branches conflicted when merging into the integration branch: {', '.join(conflicts)}.\n"
        "Merge every conflicting branch (`git merge --no-edit <branch>`), resolve all conflicts while preserving "
        "every ticket's SQL schema columns/tables, Python routes, and TypeScript types/API functions/workflows, "
        "run `./scripts/run-tests.sh` until all backend tests, strict `tsc`, and frontend tests pass, and commit.\n"
    )
    tasks_file = out_dir / "tasks.json"
    tasks_file.write_text(json.dumps([{"name": "integrator", "prompt": prompt}], indent=2))
    t0 = time.monotonic()
    cmd = [
        seamlock,
        "run",
        "--repo",
        str(repo),
        "--base",
        base,
        "--tasks",
        str(tasks_file),
        "--mode",
        "off",
        "--agent-cli",
        agent_cli,
        "--model",
        model,
        "--budget-usd",
        "2.00",
        "--test-cmd",
        "true",
        "--out",
        str(out_dir),
    ]
    env = os.environ.copy()
    env["PYTHON"] = python_exe
    subprocess.run(cmd, env=env, check=False)
    elapsed = time.monotonic() - t0
    qerr = quota_errors(out_dir)
    # Check remaining unmerged branches against the integrator's integration branch
    irep = list(out_dir.glob("*/report.json"))
    final_rev = base
    if irep:
        ird = json.loads(irep[0].read_text())
        irid = ird.get("run_id")
        if irid:
            final_rev = subprocess.check_output(
                ["git", "rev-parse", f"seamlock/{irid}/integration"], cwd=repo, text=True
            ).strip()
    unmerged = []
    for br in conflicts:
        chk = subprocess.run(
            ["git", "merge-base", "--is-ancestor", br, final_rev],
            cwd=repo,
            capture_output=True,
        )
        if chk.returncode != 0:
            unmerged.append(br)
    return elapsed, qerr, unmerged, final_rev


def run_one(
    condition: str,
    run_idx: int,
    seamlock: str,
    model: str,
    agent_cli: str,
    python_exe: str,
    out_root: Path,
) -> dict:
    slug = model.replace("/", "_")
    run_name = f"{condition}-{slug}-{run_idx}"
    run_root = out_root / run_name
    if run_root.exists():
        shutil.rmtree(run_root)
    repo = run_root / "repo"
    runs_dir = run_root / "runs"
    team_dir = runs_dir / "team"
    team_dir.mkdir(parents=True, exist_ok=True)

    base = init_repo(repo)
    tickets = json.loads(TICKETS_PATH.read_text(encoding="utf-8"))
    print(f"[{run_name}] start", flush=True)

    t0 = time.monotonic()
    qerr = 0
    conflicts: list[str] = []
    unmerged: list[str] = []
    result_commit = base
    report_data: dict = {}

    run_env = os.environ.copy()
    run_env["PYTHON"] = python_exe

    if condition == "sequential":
        cur = base
        for idx, t in enumerate(tickets):
            step_dir = runs_dir / f"step-{idx}-{t['name']}"
            step_dir.mkdir(parents=True, exist_ok=True)
            tf = step_dir / "tasks.json"
            tf.write_text(json.dumps([t], indent=2))
            cmd = [
                seamlock,
                "run",
                "--repo",
                str(repo),
                "--base",
                cur,
                "--tasks",
                str(tf),
                "--mode",
                "off",
                "--agent-cli",
                agent_cli,
                "--model",
                model,
                "--budget-usd",
                "1.50",
                "--test-cmd",
                "./scripts/run-tests.sh",
                "--out",
                str(step_dir),
            ]
            subprocess.run(cmd, env=run_env, check=False)
            qerr += quota_errors(step_dir)
            rep_files = list(step_dir.glob("*/report.json"))
            if rep_files:
                rd = json.loads(rep_files[0].read_text())
                srid = rd.get("run_id")
                if srid:
                    cur = subprocess.check_output(
                        ["git", "rev-parse", f"seamlock/{srid}/integration"], cwd=repo, text=True
                    ).strip()
        result_commit = cur
        subprocess.run(["git", "checkout", "-q", result_commit], cwd=repo, check=True)
    else:
        tf = team_dir / "tasks.json"
        tf.write_text(json.dumps(tickets, indent=2))
        cmd = [
            seamlock,
            "run",
            "--repo",
            str(repo),
            "--base",
            base,
            "--tasks",
            str(tf),
            *CONDITIONS[condition],
            "--agent-cli",
            agent_cli,
            "--model",
            model,
            "--budget-usd",
            "1.50",
            "--test-cmd",
            "./scripts/run-tests.sh",
            "--out",
            str(team_dir),
            "--max-wait-secs",
            "300",
        ]
        subprocess.run(cmd, env=run_env, check=False)
        qerr += quota_errors(team_dir)
        rep_files = list(team_dir.glob("*/report.json"))
        team_run_id = None
        if rep_files:
            report_data = json.loads(rep_files[0].read_text())
            team_run_id = report_data.get("run_id")
            integ = report_data.get("integration", {})
            conflicts = list(integ.get("conflicts", []))
            if team_run_id:
                result_commit = subprocess.check_output(
                    ["git", "rev-parse", f"seamlock/{team_run_id}/integration"], cwd=repo, text=True
                ).strip()
                subprocess.run(["git", "checkout", "-q", result_commit], cwd=repo, check=True)

        if condition == "parallel-integrator" and conflicts and team_run_id:
            branches = [f"seamlock/{team_run_id}/{n}" for n in conflicts]
            print(f"[{run_name}] integrator: {len(branches)} branches", flush=True)
            int_dir = runs_dir / "integrator"
            int_dir.mkdir(parents=True, exist_ok=True)
            _, iqerr, unmerged, result_commit = run_integrator(
                repo, result_commit, seamlock, model, agent_cli, python_exe, branches, int_dir
            )
            qerr += iqerr
            subprocess.run(["git", "checkout", "-q", result_commit], cwd=repo, check=True)

    wall_seconds = round(time.monotonic() - t0, 1)
    ev = evaluate(repo, python_exe)
    valid = qerr == 0 and ev["schema_ok"]
    row = {
        "run": run_name,
        "project": "fullstack",
        "condition": condition,
        "agent_cli": agent_cli,
        "model": model,
        "tickets": len(tickets),
        "passed": ev["passed"],
        "total": ev["total"],
        "schema_ok": ev["schema_ok"],
        "tsc_ok": ev["tsc_ok"],
        "server_ok": ev["server_ok"],
        "sections": ev["sections"],
        "failures": ev["failures"],
        "merge_conflicts": conflicts,
        "unmerged_after_integrator": unmerged,
        "wall_seconds": wall_seconds,
        "quota_errors": qerr,
        "valid": valid,
        "result_commit": result_commit,
    }
    with (out_root / "results.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    print(
        f"[{run_name}] {ev['passed']}/{ev['total']} fullstack tests, "
        f"tsc={ev['tsc_ok']}, conflicts={len(conflicts)}, {wall_seconds/60:.1f} min, valid={valid}",
        flush=True,
    )
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=list(CONDITIONS.keys()))
    ap.add_argument("--agent-cli", default="opencode")
    ap.add_argument("--model", required=True)
    ap.add_argument("--first-run", type=int, default=1)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--seamlock", default="seamlock")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    for i in range(args.runs):
        run_one(
            args.condition,
            args.first_run + i,
            args.seamlock,
            args.model,
            args.agent_cli,
            args.python,
            args.out,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
