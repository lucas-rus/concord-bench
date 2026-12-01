# seamlock-bench

A multi-language benchmark for **teams of AI coding agents building one project in parallel**, and the empirical evaluation harness for [Seamlock](https://github.com/lucas-rus/seamlock).

## Benchmark Suites

### 1. `projects/commonmark` — Python, 12 Parallel Agents, 652 Official Spec Examples

Twelve agents build a [CommonMark 0.31.2](https://spec.commonmark.org/0.31.2/) Markdown→HTML converter in pure Python from a minimal scaffold (`projects/commonmark/scaffold`: parsing architecture, paragraphs only). Each agent receives one ordinary feature ticket (`projects/commonmark/tickets.json`) covering one to three spec sections (headings, lists, emphasis, links, HTML blocks, etc.) with no instructions about interfaces or peer agents:
- emphasis and links share the delimiter-stack algorithm;
- links depend on link reference definitions;
- images reuse link destination/title parsing;
- lists and block quotes share container continuation logic.

**The judge** is the official CommonMark 0.31.2 specification suite (**652 examples**), executed by `bench/evaluate.py` in isolation with per-example timeouts.

**Seamlock vs an AI merge integrator** (pre-registered benchmark, `opencode-go/hy4-flash-free`, interleaved rounds, n = 3 each, cost at the provider's list price; [report](results/hy4-eff3/report.md)):

| Condition | Spec examples passed | Merge conflicts | Wall-clock time | Coordination tokens | Total tokens | Cost per run |
|---|---|---|---|---|---|---|
| `parallel-integrator` (12 agents + 13th integrator agent) | 652 in every run | 8.7 ± 1.5, resolved by the integrator | 35.5 ± 9.5 min | 27.6 ± 7.4M | 68.8 ± 14.6M | $0.48 ± 0.07 |
| **Seamlock (`--regions --trim-outputs`)** | **652 in every run** | **0** | **20.6 ± 6.3 min** | **17.5 ± 2.5M** | **61.2 ± 1.7M** | **$0.41 ± 0.01** |

Seamlock was faster, used fewer coordination tokens, and cost less in all nine pairings (Cliff's δ = −1.00, p = 0.10, the smallest possible with n = 3); total tokens do not differ clearly (δ = +0.11).

**Second model & additional benchmarks: DeepSeek V4.1 Flash** (`opencode-go/deepseek-v4.1-flash`; Seamlock against `parallel-integrator`; means per run, cost at the provider's list price; [protocol](PROTOCOL.md)). Correctness matched the integrator on every benchmark (CommonMark 652/652 and the private TypeScript dispatch app 48/48 in every run; on the real product sprint every miss was in an agent's own ticket code under both conditions), and Seamlock had **0 merge conflicts** where the integrator resolved 1–10 per run:

| Benchmark | Condition | n | Time | Tokens | Cost |
|---|---|---|---|---|---|
| 12-agent CommonMark | **Seamlock** | 2 | **20.6 min** | **34.6M** | **$1.00** |
| | Integrator | 4 | 31.7 min | 43.8M | $1.15 |
| Real product sprint (5 agents, a week of a private Next.js/Postgres app) | **Seamlock** | 2 | **16.7 min** | **31.5M** | **$0.69** |
| | Integrator | 3 | 19.1 min | 33.6M | $0.76 |
| 6-agent private TypeScript dispatch app | **Seamlock** | 2 | **3.7 min** | **2.1M** | **$0.16** |
| | Integrator | 2 | 6.8 min | 4.0M | $0.21 |
| 6-agent polyglot full-stack (`projects/fullstack`, SQL + Python + TS `@/`, 30 live E2E tests; [report](results/ds-fullstack-030/report.md)) | **Seamlock 0.3.0** | 3 | **13.3 min** | 11.1M *(1.1M coord)* | $0.44 |
| | Integrator | 3 | 13.8 min | **8.2M** *(2.4M coord)* | **$0.33** |

On CommonMark that is about 35% faster, 21% fewer tokens, and 13% cheaper than the integrator. On the small (~200-line, mostly additive) polyglot full-stack scaffold, both reached 30/30 (Seamlock with 0 conflicts and 2.2× fewer coordination tokens; the integrator resolved 5/6 conflicts in a short pass for lower total cost)—showing the crossover point where live coordination pays off most on larger, tightly coupled codebases. Exploratory (n = 2–3 Seamlock runs per benchmark).

<details>
<summary><strong>Earlier main study (pre-lean gate, n = 5 vs sequential and uncoordinated parallel)</strong></summary>

Pre-registered in [PROTOCOL.md](PROTOCOL.md) (`opencode-go/hy4-flash-free`, interleaved rounds, mean ± SD over n valid runs). Full report with bootstrap CIs, statistical tests, and figures: [`results/hy4m/report`](results/hy4m/report/report.md).

| Condition | n | Spec examples passed (of 652) | Integration loss | Merge conflicts (of 12 branches) | Wall-clock time |
|---|---|---|---|---|---|
| `sequential` (1 agent, ticket by ticket) | 5 | 651.2 ± 0.8 (650–652) | 0 | 0 | 65.1 ± 5.9 min (1.0×) |
| `parallel-off` (12 agents, uncoordinated) | 5 | 199.0 ± 30.1 (161–236) | 301.8 ± 45.8 | 9.0 ± 1.4 | 13.7 ± 1.9 min |
| `parallel-integrator` (12 agents + 13th integrator agent) | 5 | 652 in every run | 0 | 9.4 ± 1.1, resolved by the integrator | 34.2 ± 4.8 min (1.9×) |
| Seamlock, peer merge (earlier build) | 3 | 652 in every run | 0 | 0 | 27.1 ± 3.5 min (2.4×) |
| **Seamlock, region coherence (pre-lean gate)** | **5** | **652 in every run** | **0** | **0** | **20.8 ± 1.9 min (3.1×)** |

Pre-registered tests (Mann–Whitney U, Holm-corrected, Cliff's δ), region coherence vs `parallel-off` on examples passed (H1) and integration loss (H2), and vs `sequential` on wall time (H3): δ = ±1.00, p = 0.03 each. Against the pre-lean gate, the current default lean gate runs in about the same time with ~26% fewer tokens and ~23% lower cost.

</details>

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
    --model opencode-go/hy4-flash-free --runs 1 --python .venv/bin/python --out results/raw
.venv/bin/python bench/analyze.py results/raw/results.jsonl \
    --model opencode-go/hy4-flash-free --out results/report
python3 bench/evaluate.py projects/commonmark/scaffold

```

## License

- **Code:** MIT.
- **CommonMark spec examples:** `projects/commonmark/spec.json` and `projects/commonmark/scaffold/tests/spec.json` are from the [CommonMark 0.31.2 specification](https://spec.commonmark.org/0.31.2/) by John MacFarlane, licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
