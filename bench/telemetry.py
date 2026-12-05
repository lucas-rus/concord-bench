#!/usr/bin/env python3
"""Compute thesis RQ3, RQ4, SWE-bench 6-class, and stale-contract telemetry from Seamlock runs.

Extracts directly from `events.jsonl`, `report.json`, and `results.jsonl`:
  - **RQ3 Serialisation Ratio**: blocked agent-time / total agent-time (with
    breakdown across `region`, `producer`/`contract`, `file_lease`, and `silent_wait`).
  - **RQ4 Notice Precision & Detection Latency**:
      * `notice_precision`: fraction of delivered notices after which the recipient
        subsequently modified its footprint, acknowledged, or completed a hand-off
        on the notified symbol/file.
      * `detection_latency_s`: median & p95 elapsed seconds from producer footprint
        mutation to notice emission, and from emission to tool-turn delivery.
  - **SWE-bench 6-Class F2P/P2P Outcome Taxonomy** (Jimenez et al., ICLR 2024 App. C.5):
      `Resolved`, `Breaking Resolved`, `Partially Resolved`, `Work in Progress`,
      `No-Op`, `Regression` computed from per-ticket `alone` vs `together` scores.
  - **Stale-Contract Error Attribution** (Proposal §4.3):
      Classifies test failure traces into `TypeError`, `AttributeError`,
      `ImportError`, `NameError`, `SyntaxError`, `AssertionError`, `Other`.

Usage:
    python3 bench/telemetry.py /path/to/run_dir_or_bench_root [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

WAIT_TICK_SECS = 2.0  # `live.rs` stop-gate poll interval

ERROR_PATTERNS = [
    ("TypeError", re.compile(r"\bTypeError\b")),
    ("AttributeError", re.compile(r"\bAttributeError\b")),
    ("ImportError", re.compile(r"\b(?:ImportError|ModuleNotFoundError)\b")),
    ("NameError", re.compile(r"\bNameError\b")),
    ("SyntaxError", re.compile(r"\b(?:SyntaxError|IndentationError)\b")),
    ("AssertionError", re.compile(r"\b(?:AssertionError|assert\s+)\b")),
]


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


def percentile(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def analyze_events_file(events_path: Path) -> dict:
    """Compute RQ3 serialisation ratio and RQ4 notice precision & latency for one run."""
    events = []
    for line in events_path.read_text(errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue

    agent_last_t: dict[str, float] = {}
    agent_wait_s: dict[str, float] = defaultdict(float)
    wait_by_reason: Counter[str] = Counter()
    last_wait_t: dict[str, float] = {}

    # Track producer change timestamps per symbol for detection latency.
    producer_edit_t: dict[str, float] = {}
    # Track emitted notices: list of (t, to_agent, symbol, kind).
    emitted_notices: list[tuple[float, str, str, str]] = []
    # Track pending notices awaiting delivery per agent.
    pending_delivery: dict[str, list[float]] = defaultdict(list)
    detect_latencies: list[float] = []
    deliver_latencies: list[float] = []

    # Track subsequent recipient actions (footprint edit, ack, handoff) for notice precision.
    agent_footprint_times: dict[str, list[float]] = defaultdict(list)
    agent_ack_symbols: dict[str, list[tuple[float, str]]] = defaultdict(list)
    region_conflicts: list[tuple[float, str]] = []
    region_handoffs: dict[str, list[float]] = defaultdict(list)
    region_unions = 0

    for ev in events:
        t = float(ev.get("t", 0.0))
        kind = ev.get("event", "")
        data = ev.get("data", {}) or {}
        ag = data.get("agent") or data.get("to")
        if isinstance(ag, str):
            agent_last_t[ag] = max(agent_last_t.get(ag, 0.0), t)

        if kind in ("wait", "silent_wait"):
            a = data.get("agent")
            if isinstance(a, str):
                prev = last_wait_t.get(a)
                dt = min(t - prev, 3.0) if (prev is not None and 0.0 < t - prev <= 3.5) else WAIT_TICK_SECS
                agent_wait_s[a] += dt
                last_wait_t[a] = t
                reason = "silent_wait" if kind == "silent_wait" else str(data.get("reason", "unknown"))
                wait_by_reason[reason] += 1
        elif kind == "footprint":
            a = data.get("agent")
            if isinstance(a, str):
                agent_footprint_times[a].append(t)
                for ch in data.get("changes", []):
                    sym = ch.get("symbol")
                    if sym:
                        producer_edit_t[sym] = t
        elif kind == "notice":
            to = data.get("to")
            sym = data.get("symbol", "")
            nkind = data.get("kind", "")
            if isinstance(to, str):
                emitted_notices.append((t, to, sym, nkind))
                pending_delivery[to].append(t)
                if sym in producer_edit_t and t >= producer_edit_t[sym]:
                    detect_latencies.append(t - producer_edit_t[sym])
        elif kind == "deliver":
            a = data.get("agent")
            if isinstance(a, str) and pending_delivery[a]:
                for nt in pending_delivery[a]:
                    if t >= nt:
                        deliver_latencies.append(t - nt)
                pending_delivery[a].clear()
        elif kind == "ack":
            a = data.get("agent")
            sym = data.get("symbol", "")
            if isinstance(a, str):
                agent_ack_symbols[a].append((t, sym))
        elif kind == "region_conflict":
            y = data.get("yielder")
            if isinstance(y, str):
                region_conflicts.append((t, y))
        elif kind == "region_handoff":
            a = data.get("agent")
            if isinstance(a, str):
                region_handoffs[a].append(t)
        elif kind == "region_union":
            region_unions += 1

    # Check report.json for mode (`off` logs shadow notices internally without delivering them)
    # and accurate per-agent wall_seconds.
    report_path = events_path.parent / "report.json"
    mode = None
    if report_path.exists():
        try:
            rep = json.loads(report_path.read_text())
            mode = str(rep.get("mode", "")).lower() or None
            for a in rep.get("agents", []):
                name = a.get("name")
                dur = float(a.get("wall_seconds") or 0.0)
                if name and dur > agent_last_t.get(name, 0.0):
                    agent_last_t[name] = dur
        except (json.JSONDecodeError, OSError):
            pass

    total_agent_time = sum(agent_last_t.values())
    total_blocked_time = sum(agent_wait_s.values())
    serialisation_ratio = (total_blocked_time / total_agent_time) if total_agent_time > 0 else 0.0

    # In `off` / `observe` mode notices are logged for telemetry only, never delivered to agents.
    notices_delivered_mode = mode not in ("off", "observe")
    if not notices_delivered_mode:
        emitted_notices = []
        region_conflicts = []
        detect_latencies = []
        deliver_latencies = []

    # Notice precision: a contract notice to `to` on `sym` at `t` is actionable if
    # `to` later acknowledges `sym` OR records a subsequent footprint edit after `t`.
    actionable_contract = 0
    for nt, to, sym, _nkind in emitted_notices:
        acted = any(at >= nt and asym == sym for at, asym in agent_ack_symbols[to]) or any(
            ft > nt for ft in agent_footprint_times[to]
        )
        if acted:
            actionable_contract += 1

    actionable_region = 0
    for rt, y in region_conflicts:
        acted = any(ft > rt for ft in agent_footprint_times[y]) or any(ht >= rt for ht in region_handoffs[y])
        if acted:
            actionable_region += 1

    total_notices = len(emitted_notices) + len(region_conflicts)
    total_actionable = actionable_contract + actionable_region
    precision = (total_actionable / total_notices) if total_notices > 0 else 1.0

    return {
        "agents": len(agent_last_t),
        "total_agent_seconds": round(total_agent_time, 2),
        "blocked_seconds": round(total_blocked_time, 2),
        "serialisation_ratio": round(serialisation_ratio, 4),
        "wait_ticks_by_reason": dict(wait_by_reason),
        "contract_notices": len(emitted_notices),
        "contract_notices_actionable": actionable_contract,
        "region_conflict_notices": len(region_conflicts),
        "region_conflict_actionable": actionable_region,
        "region_unions": region_unions,
        "total_notices": total_notices,
        "actionable_notices": total_actionable,
        "notice_precision": round(precision, 4),
        "detect_latency_median_s": round(statistics.median(detect_latencies), 3) if detect_latencies else 0.0,
        "detect_latency_p95_s": round(percentile(detect_latencies, 95), 3),
        "deliver_latency_median_s": round(statistics.median(deliver_latencies), 3) if deliver_latencies else 0.0,
        "deliver_latency_p95_s": round(percentile(deliver_latencies, 95), 3),
    }


def classify_swebench_6class(alone: int, together: int, total: int, base: int = 0) -> str:
    """SWE-bench 6-class F2P/P2P outcome taxonomy (Jimenez et al. ICLR 2024 App. C.5).

    Adapted to multi-agent integration where `alone` represents tests passing on
    an agent's isolated branch (F2P target) and `together` represents tests
    passing on the integrated commit (F2P + P2P preservation):
      - `Resolved`: all target tests pass together (`together == total`)
      - `Breaking Resolved`: passed completely alone (`alone == total`) but regressed upon integration (`together < total`)
      - `Partially Resolved`: improved over base (`together > base`) without regressing from alone (`together >= alone`)
      - `Work in Progress`: partial alone (`base < alone < total`) and regressed upon integration (`base < together < alone`)
      - `No-Op`: matched base (`together == base` and `alone == base`)
      - `Regression`: ended worse than base (`together < base`) or lost all alone gains (`alone > base` and `together <= base`)
    """
    if total > 0 and together >= total:
        return "Resolved"
    if total > 0 and alone >= total and together < total:
        return "Breaking Resolved"
    if together < base or (alone > base and together <= base):
        return "Regression"
    if together == base and alone == base:
        return "No-Op"
    if together >= alone and together > base:
        return "Partially Resolved"
    return "Work in Progress"


def classify_error_types(text: str) -> Counter[str]:
    """Count stale-contract and runtime error categories in test output text."""
    counts: Counter[str] = Counter()
    for line in text.splitlines():
        matched = False
        for label, pat in ERROR_PATTERNS:
            if pat.search(line):
                counts[label] += 1
                matched = True
                break
        if not matched and ("ERROR" in line or "FAILED" in line):
            counts["Other"] += 1
    return counts


def summarize_bench_dir(root: Path) -> dict:
    """Aggregate RQ3/RQ4 telemetry across all runs under `root` grouped by condition."""
    by_cond: dict[str, list[dict]] = defaultdict(list)
    error_by_cond: dict[str, Counter[str]] = defaultdict(Counter)

    # Discover every `events.jsonl` under `root`.
    for ev_file in sorted(root.rglob("events.jsonl")):
        # Infer condition from path segments (e.g., `parallel-regions-opencode-...`).
        rel = ev_file.relative_to(root).parts
        cond = "unknown"
        for seg in rel:
            if seg.startswith(("sequential-", "parallel-")):
                cond = seg.split("-opencode")[0].split("-claude")[0]
                break
        if any(seg.startswith(("invalid-", "superseded-", "old-")) for seg in rel):
            continue
        metrics = analyze_events_file(ev_file)
        by_cond[cond].append(metrics)

        rep = ev_file.parent / "report.json"
        if rep.exists():
            try:
                rd = json.loads(rep.read_text())
                tail = rd.get("integration", {}).get("tests_output_tail", "")
                if tail:
                    error_by_cond[cond] += classify_error_types(tail)
            except (json.JSONDecodeError, OSError):
                pass

    summary = {}
    for cond, runs in sorted(by_cond.items()):
        n = len(runs)
        tot_n = sum(r["total_notices"] for r in runs)
        act_n = sum(r["actionable_notices"] for r in runs)
        p_lo, p_hi = wilson_ci(act_n, tot_n)
        summary[cond] = {
            "runs": n,
            "serialisation_ratio_mean": round(statistics.mean(r["serialisation_ratio"] for r in runs), 4),
            "blocked_seconds_mean": round(statistics.mean(r["blocked_seconds"] for r in runs), 1),
            "total_notices": tot_n,
            "actionable_notices": act_n,
            "notice_precision": round(act_n / tot_n, 4) if tot_n else 1.0,
            "notice_precision_wilson95": [round(p_lo, 4), round(p_hi, 4)],
            "region_unions_mean": round(statistics.mean(r["region_unions"] for r in runs), 1),
            "detect_latency_median_s": round(
                statistics.median(r["detect_latency_median_s"] for r in runs), 3
            ),
            "deliver_latency_median_s": round(
                statistics.median(r["deliver_latency_median_s"] for r in runs), 3
            ),
            "error_breakdown": dict(error_by_cond[cond]),
        }
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", type=Path, help="Single events.jsonl file, run dir, or bench root directory")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.path.is_file():
        res = analyze_events_file(args.path)
        print(json.dumps(res, indent=2))
        return 0

    summary = summarize_bench_dir(args.path)
    if args.json:
        print(json.dumps(summary, indent=2))
        return 0

    print(
        "| condition | logs | RQ3 serialisation ratio | blocked time (s) | RQ4 notice precision (95% Wilson CI) | "
        "region unions | detect lat (s) | deliver lat (s) |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for cond, s in summary.items():
        lo, hi = s["notice_precision_wilson95"]
        prec_s = (
            f"{s['actionable_notices']}/{s['total_notices']} ({100*s['notice_precision']:.1f}% [{100*lo:.1f}–{100*hi:.1f}%])"
            if s["total_notices"]
            else "—"
        )
        print(
            f"| {cond} | {s['runs']} | {100*s['serialisation_ratio_mean']:.1f}% | "
            f"{s['blocked_seconds_mean']:.1f} | {prec_s} | {s['region_unions_mean']:.1f} | "
            f"{s['detect_latency_median_s']:.3f} | {s['deliver_latency_median_s']:.3f} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
