# seamlock-bench

A multi-language benchmark for **teams of AI coding agents building one project in parallel**, and the empirical evaluation harness for [Seamlock](https://github.com/lucas-rus/seamlock).

## Benchmark Suites

### 1. `projects/commonmark` — Python, 12 Parallel Agents, 652 Official Spec Examples

Twelve agents build a [CommonMark 0.31.2](https://spec.commonmark.org/0.31.2/) Markdown→HTML converter in pure Python from a minimal paragraph-only scaffold (`projects/commonmark/scaffold`). Each agent receives one ordinary feature ticket (`projects/commonmark/tickets.json`) covering one to three spec sections (headings, lists, emphasis, links, HTML blocks, etc.) with no instructions about interfaces or peer agents:
- emphasis and links share the delimiter-stack algorithm;
- links depend on link reference definitions;
- images reuse link destination/title parsing;
- lists and block quotes share container continuation logic.

**The judge** is the official CommonMark 0.31.2 specification suite (**652 examples**), executed by `bench/evaluate.py` in isolation with per-example timeouts.

### 2. `projects/fullstack` — Polyglot Full-Stack (SQL + Python + TypeScript `@/`), 6 Parallel Agents, 30 Live E2E Tests

Six agents build an issue-tracker web application across SQLite (`db/schema.sql`), a Python HTTP API (`backend/`), and a strict TypeScript frontend (`frontend/src/` using `@/` path aliases and `fetch("/api/...")` calls), judged by 30 held-out live HTTP end-to-end tests (`projects/fullstack/eval_spec.mjs`, executed by `bench/evaluate_fullstack.py`).

---

## Latest Results (DeepSeek V4.1 Flash + Pre-Registered Baselines)

On 12-agent CommonMark, **uncoordinated parallel agents (`parallel-off`) collapse to 199/652** (~9 merge conflicts, ~302 integration-loss regressions), and a **single sequential agent takes 65.1 min** (`3.1×` slower than Seamlock). The primary head-to-head comparison below is against the strongest baseline, **`parallel-integrator`** (all DeepSeek runs use `opencode-go/deepseek-v4.1-flash`, default `--mode enforce --regions --trim-outputs`, list-price API cost; [protocol](PROTOCOL.md)). The coordination engine has been unchanged since `v0.3.1` (`v0.3.2–v0.3.4` added multi-registry packaging, Windows support, and 8-client auto-setup):

| Benchmark Suite | Condition | Tests Passed | Conflicts | Wall Time | Total Tokens | List Cost |
|---|---|---:|---:|---:|---:|---:|
| **12-agent Python CommonMark** (652 official spec examples) | **Seamlock** | **652/652** | **0** | **20.0 min** | **34.0M** | **$0.99** |
| | `parallel-integrator` (n=4) | 652/652 | ~9 resolved | 31.7 min | 43.8M | $1.15 |
| | `sequential` (1 agent, `hy4` n=5) | 651.2/652 | 0 | 65.1 min *(3.1× slower)* | 34.0M | — |
| | `parallel-off` (uncoordinated, `hy4` n=5) | 199/652 *(broken)* | ~9 unresolved | 13.7 min | 48.0M | — |
| **6-agent Polyglot Full-Stack** (`projects/fullstack`, 30 live E2E) | **Seamlock** (n=2) | **30/30** | **0** | **8.8 min** | **7.7M** | $0.40 |
| | `parallel-integrator` (n=3) | 30/30 | 5–6 resolved | 13.8 min | 8.2M | **$0.33** |
| **5-agent Product Sprint** (private Next.js/Postgres app) | **Seamlock** (n=2) | Matched | **0** | **16.7 min** | **31.5M** | **$0.69** |
| | `parallel-integrator` (n=3) | Matched | 1–3 resolved | 19.1 min | 33.6M | $0.76 |
| **6-agent TypeScript Dispatch App** (private, 48 tests) | **Seamlock** (n=2) | **48/48** | **0** | **3.7 min** | **2.1M** | **$0.16** |
| | `parallel-integrator` (n=2) | 48/48 | 2–3 resolved | 6.8 min | 4.0M | $0.21 |

---

## Release & Study History

<details>
<summary><strong>Version-by-version progression (v0.1 → v0.3.4)</strong></summary>

| Release | Key Changes | CommonMark (12 agents) | Polyglot Full-Stack (6 agents) |
|---|---|---|---|
| **v0.1.x** | Initial contract coherence, peer merge, region coherence. | `652/652`, `0` conflicts, `20.8 min` (`hy4-flash-free`, n=5, pre-lean gate) | — |
| **v0.2.0 – v0.2.4** | Lean finish gate default, `--trim-outputs` (8,000-char head/tail), finish-order integration, silent waits, base-failure filtering. | `652/652`, `0` conflicts, `20.6 min`, `61.2M` tok, `$0.41` (`hy4`, n=3) · `20.6 min`, `34.6M` tok, `$1.00` (DeepSeek) | — |
| **v0.3.0** | Renamed from Concord to Seamlock; added `projects/fullstack` suite. | `652/652`, `0` conflicts, `22.3 min`, `39.8M` tok, `$1.09` (DeepSeek) | `30/30`, `0` conflicts, `13.3 min`, `11.1M` tok, `$0.44` (n=3; [report](results/ds-fullstack-030/report.md)) |
| **v0.3.1** | OpenCode 2.x `shell`/`execute` hook fix, worktree/log-snooping guard, compact region notices, `silent_wait` livelock fix. | `652/652`, `0` conflicts, **`20.0 min`**, **`34.0M` tok**, **`$0.99`** (DeepSeek) | `30/30`, `0` conflicts, **`8.8 min`**, **`7.7M` tok**, **`$0.40`** (n=2) |
| **v0.3.2 – v0.3.4** *(current)* | Multi-registry publishing (npm, PyPI, crates.io, Homebrew, MCP Registry), native Windows support, and 8-client `seamlock setup`. | Same coordination engine as `v0.3.1` | Same coordination engine as `v0.3.1` |

</details>

<details>
<summary><strong>Pre-registered statistical studies (hy4-flash-free, n = 3 and n = 5)</strong></summary>

**1. Lean Seamlock vs. AI Integrator (`opencode-go/hy4-flash-free`, n = 3 interleaved; [report](results/hy4-eff3/report.md)):**

| Condition | Spec examples passed | Merge conflicts | Wall-clock time | Coordination tokens | Total tokens | Cost per run |
|---|---:|---|---:|---:|---:|---:|
| `parallel-integrator` (12 agents + integrator) | 652 in every run | 8.7 ± 1.5 resolved | 35.5 ± 9.5 min | 27.6 ± 7.4M | 68.8 ± 14.6M | $0.48 ± 0.07 |
| **Seamlock (`--regions --trim-outputs`)** | **652 in every run** | **0** | **20.6 ± 6.3 min** | **17.5 ± 2.5M** | **61.2 ± 1.7M** | **$0.41 ± 0.01** |

Seamlock was faster, used fewer coordination tokens, and cost less in all nine pairings (Cliff's δ = −1.00, p = 0.10, the minimum possible with n = 3).

**2. Main baseline study vs. Sequential & Uncoordinated Parallel (`opencode-go/hy4-flash-free`, n = 5 interleaved, pre-lean gate; [report](results/hy4m/report/report.md)):**

| Condition | n | Spec examples (of 652) | Integration loss | Merge conflicts (of 12) | Wall-clock time |
|---|---:|---:|---:|---|---:|
| `sequential` (1 agent, ticket by ticket) | 5 | 651.2 ± 0.8 (650–652) | 0 | 0 | 65.1 ± 5.9 min (1.0×) |
| `parallel-off` (12 agents, uncoordinated) | 5 | 199.0 ± 30.1 (161–236) | 301.8 ± 45.8 | 9.0 ± 1.4 | 13.7 ± 1.9 min |
| `parallel-integrator` (12 agents + integrator) | 5 | 652 in every run | 0 | 9.4 ± 1.1 resolved | 34.2 ± 4.8 min (1.9×) |
| Seamlock, peer merge (v0.1 build) | 3 | 652 in every run | 0 | 0 | 27.1 ± 3.5 min (2.4×) |
| **Seamlock, region coherence (v0.1 pre-lean)** | **5** | **652 in every run** | **0** | **0** | **20.8 ± 1.9 min (3.1×)** |

Pre-registered tests (Mann–Whitney U, Holm-corrected): region coherence vs. `parallel-off` on examples passed (H1) and integration loss (H2), and vs. `sequential` on wall time (H3) all reached Cliff's δ = ±1.00, p = 0.03.

</details>

---

## Conditions

| Condition | Description |
|---|---|
| `sequential` | Tickets implemented one after another on a single branch (quality & wall-clock baseline) |
| `parallel-off` | All agents in parallel in isolated git worktrees, uncoordinated `git merge` |
| `parallel-fileleases` | Exclusive whole-file locks (`--mode enforce --file-leases --no-contracts`) |
| `parallel-overlaps` | Advisory textual overlap warnings (`--mode enforce --overlap-warnings --no-contracts --no-gate`) |
| `parallel-integrator` | Like `parallel-off`, followed by an extra AI Integrator agent resolving conflicts & fixing regressions |
| `parallel-seamlock` | Seamlock contract notices + finish gate + peer merge (`--mode enforce --peer-merge`) |
| `parallel-regions` | Seamlock contract coherence + live region coherence + AST-verified insertion union (`--mode enforce --regions`) |
| `parallel-contracts`, `parallel-peeronly`, `parallel-allcontracts` | Controlled ablations of Seamlock's mechanisms |

**Metrics:** spec tests passed, strict compilation status, **integration loss** (tests passing on an agent's branch alone that fail after integration), cross-ticket synergy, merge conflicts, wall-clock speedup, token cost, and SASE Merge-Readiness Pack (`mrp.json`) readiness. Hypotheses and protocol are pre-registered in [PROTOCOL.md](PROTOCOL.md).

## Running

```bash
# Install Seamlock: https://github.com/lucas-rus/seamlock

# 1. Python CommonMark 0.31.2 benchmark (12 agents, 652 spec examples)
python3 -m venv .venv && .venv/bin/pip install pytest numpy scipy matplotlib
python3 bench/run.py --condition parallel-regions --agent-cli opencode \
    --model opencode-go/deepseek-v4.1-flash --runs 1 --python .venv/bin/python --out results/raw
.venv/bin/python bench/analyze.py results/raw/results.jsonl \
    --model opencode-go/deepseek-v4.1-flash --out results/report
python3 bench/evaluate.py projects/commonmark/scaffold

# 2. Polyglot Full-Stack benchmark (6 agents, SQL + Python + TS @/, 30 live E2E tests)
python3 bench/run_fullstack.py --condition parallel-regions --agent-cli opencode \
    --model opencode-go/deepseek-v4.1-flash --runs 1 --out results/fullstack-raw
```

## License

- **Code:** MIT.
- **CommonMark spec examples:** `projects/commonmark/spec.json` and `projects/commonmark/scaffold/tests/spec.json` are from the [CommonMark 0.31.2 specification](https://spec.commonmark.org/0.31.2/) by John MacFarlane, licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
