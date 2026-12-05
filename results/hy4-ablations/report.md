# Controlled Ablation & Industry Baseline Study (`hy4-ablations`)

Seamlock `ab6b1e5`, `opencode-go/hy4-flash`, 12-agent CommonMark 0.31.2 (652 official spec examples). Seven conditions interleaved across rounds 11–13, **n = 3 valid runs per condition** (21 valid runs total; two runs with provider quota errors were retried under [PROTOCOL.md](../../PROTOCOL.md) validity rules and excluded from means).

List-price cost uses Hy4 Flash rates ($0.070/1M fresh input, $0.003/1M cache read, $0.281/1M output + reasoning), computed by `bench/tokens.py` from each agent's OpenCode JSONL stream. RQ3 serialisation ratio and RQ4 notice precision (with 95% Wilson confidence intervals) are computed by `bench/telemetry.py` from `events.jsonl`.

## Conditions

- **`parallel-regions`** (Full Seamlock): contract-level coherence + live region coherence + AST-verified insertion union + finish gate (`--mode enforce --regions`, lean gate default, without `--trim-outputs`).
- **`parallel-allcontracts`** (Ablation A1): treats every body edit as a breaking contract change (removes contract vs. body separation).
- **`parallel-no-notices`** (Ablation A2): finish gate only, suppresses live `PostToolUse` notices (`--no-notices`).
- **`parallel-no-gate`** (Ablation A4): live notices only, disables finish-gate blocking (`--no-gate`).
- **`parallel-contracts`** (Ablation A3): contract layer only, disables region coherence.
- **`parallel-fileleases`** (Baseline B3): exclusive whole-file locking (`--file-leases --no-contracts`, Agent Mail / pessimistic locking baseline).
- **`parallel-overlaps`** (Baseline B4): passive textual overlap warnings without ownership or gating (`--overlap-warnings --no-contracts --no-gate`, Clash / Grove baseline).

## Summary (mean across n = 3 valid runs per condition)

| Condition | Role | Spec Passed | Integration Loss | Merge Conflicts | Wall Time | Turns | Notices | Gate Blocks | Total Tokens | Work (`turn1`) | Coord Tokens | List Cost | RQ3 Serial. | RQ4 Notice Prec. (95% CI) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`parallel-regions`** | **Full Seamlock** | **652.0/652** | **0.0** | **0.0** | **16.3 min** | 45.7 | 45.0 | 4.3 | **55.3M** | 29.1M | 26.2M | **$0.407** | **6.8%** | **98.9%** (186/188, [96.2–99.7%]) |
| `parallel-allcontracts` | A1 (no contract/body split) | 652.0/652 | 0.0 | 0.0 | 23.5 min | 53.7 | 329.7 | 19.3 | 64.0M | 29.8M | 34.2M | $0.445 | 25.1% | 97.2% (1246/1282, [96.1–98.0%]) |
| `parallel-no-notices` | A2 (gate only, no notices) | 605.7/652 | 31.3 | 0.7 | 25.8 min | 56.0 | 0.0 | 23.0 | 71.3M | 29.5M | 41.8M | $0.475 | 22.9% | — |
| `parallel-no-gate` | A4 (notices only, no gate) | 503.7/652 | 55.7 | 1.7 | 10.7 min | 23.7 | 32.7 | 0.0 | 34.6M | 29.7M | 4.9M | $0.310 | 0.0% | 93.5% (129/138, [88.1–96.5%]) |
| `parallel-contracts` | A3 (no region coherence) | 367.7/652 | 125.0 | 4.7 | 10.4 min | 24.0 | 13.3 | 0.0 | 33.6M | 28.3M | 5.3M | $0.300 | 0.0% | 97.6% (40/41, [87.4–99.6%]) |
| `parallel-fileleases` | B3 (whole-file locks) | 309.7/652 | 168.7 | 6.3 | 12.8 min | 25.7 | 42.3 | 1.3 | 41.4M | 36.0M | 5.3M | $0.359 | 15.9% | — |
| `parallel-overlaps` | B4 (passive overlap warn) | 246.3/652 | 213.7 | 6.3 | 10.2 min | 24.0 | 68.7 | 0.0 | 35.0M | 29.7M | 5.3M | $0.319 | 0.0% | — |

## Key Findings

1. **Full Seamlock is the only configuration that reaches 652/652 cleanly at low latency and cost:** `16.3 min` mean wall time (`13.9–18.0 min`), `55.3M` total tokens (`$0.407` list cost), `0` merge conflicts, `0` integration loss, `6.8%` serialisation ratio, `55.7` automatic verified region unions per run, and `98.9%` notice precision at `0.100s` detection latency.
2. **Contract vs. body separation (`allcontracts` vs. `regions`):** treating body edits as contracts preserves 652/652 but multiplies notice volume **7.3×** (`45.0 → 329.7`), gate blocks **4.5×** (`4.3 → 19.3`), serialisation **3.7×** (`6.8% → 25.1%`), and wall time **+44%** (`16.3 → 23.5 min`).
3. **Live notices (`no-notices` vs. `regions`):** disabling mid-turn notices drops pass rate (`605.7/652`), multiplies gate blocks **5.3×** (`4.3 → 23.0`), adds **+9.5 min** (`+58%`), and adds **+16.0M tokens** (`+15.6M` coordination tokens).
4. **Finish gate (`no-gate` vs. `regions`):** passive notices without finish-gate enforcement collapse to `503.7/652` (`55.7` integration loss, `1.7` conflicts).
5. **Region coherence (`contracts` vs. `regions`):** contract tracking alone without live region coherence and verified insertion union collapses to `367.7/652` (`125.0` loss, `4.7` conflicts) on shared-file workloads.
6. **Industry baselines fail on both integration and parallelism:** whole-file exclusive locking (`fileleases`, B3) stalls agents into file convoys (**2.3× higher serialisation**, `15.9%` vs. `6.8%`, `+24%` higher turn-1 work tokens) yet still finishes at `309.7/652` with `6.3` conflicts because releasing a lock does not update waiting worktrees' git base; passive overlap warnings (`overlaps`, B4) drop further to `246.3/652` with `6.3` conflicts.
