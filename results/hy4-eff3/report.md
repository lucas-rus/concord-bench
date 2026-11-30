# Efficiency benchmark `hy4-eff3`

Concord 192af58, `opencode-go/hy4-flash-free`, 12-agent CommonMark 0.31.2 (652 spec examples). Registered in [PROTOCOL.md](../../PROTOCOL.md) before any run; conditions interleaved in rounds 11–13, n = 3 valid runs each. Cost is at the provider's list price ($0.070 input, $0.003 cache read, $0.281 output per 1M tokens), computed by `bench/tokens.py` from the agents' own OpenCode streams.

- `parallel-regions-efficient`: `concord run --mode enforce --regions --trim-outputs` (lean gate, the 0.2 default).
- `parallel-integrator`: 12 uncoordinated agents, then a 13th agent that merges the branches and fixes regressions.

## Runs

| Condition | Round | Passed | Integration loss | Merge conflicts | Time (min) | Tokens (M) | Work (M) | Coordination (M) | Fresh input (M) | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| `parallel-regions-efficient` | 11 | 652/652 | 0 | 0 | 21.8 | 62.5 | 45.7 | 16.9 | 1.55 | $0.427 |
| `parallel-regions-efficient` | 12 | 652/652 | 0 | 0 | 26.3 | 61.8 | 41.5 | 20.3 | 1.35 | $0.405 |
| `parallel-regions-efficient` | 13 | 652/652 | 0 | 0 | 13.8 | 59.3 | 43.9 | 15.4 | 1.46 | $0.410 |
| `parallel-integrator` | 11 | 652/652 | 0 | 7 | 33.3 | 61.6 | 39.2 | 22.4 | 1.87 | $0.450 |
| `parallel-integrator` | 12 | 652/652 | 0 | 9 | 27.2 | 59.2 | 34.9 | 24.3 | 1.75 | $0.431 |
| `parallel-integrator` | 13 | 652/652 | 0 | 10 | 45.9 | 85.6 | 49.5 | 36.1 | 2.27 | $0.565 |

Integrator round 12 was repeated twice under the protocol's validity rules: once stopped while the benchmark was paused at the user's request (`stopped-*`), once invalid after a provider quota error (`invalid-retry1-*`). Neither is counted.

## Comparison (mean ± SD, n = 3 each; Mann–Whitney U two-sided, Cliff's δ = efficient vs integrator)

| Outcome | Efficient | Integrator | Cliff's δ | p |
|---|---|---|---|---|
| Wall time (min) | 20.6 ± 6.3 | 35.5 ± 9.5 | -1.00 | 0.10 |
| Coordination tokens (M), primary | 17.5 ± 2.5 | 27.6 ± 7.4 | -1.00 | 0.10 |
| Total tokens (M) | 61.2 ± 1.7 | 68.8 ± 14.6 | +0.11 | 1.00 |
| Work tokens (M), first turns | 43.7 ± 2.1 | 41.2 ± 7.5 | +0.33 | 0.70 |
| Fresh (uncached) input (M) | 1.45 ± 0.10 | 1.97 ± 0.27 | -1.00 | 0.10 |
| List-price cost (USD) | 0.414 ± 0.012 | 0.482 ± 0.072 | -1.00 | 0.10 |
| Merge conflicts | 0.0 ± 0.0 | 8.7 ± 1.5 | -1.00 | 0.06 |

With n = 3 per condition, p = 0.10 is the smallest two-sided p-value an exact Mann–Whitney U test can give (merge conflicts: normal approximation, because of ties), so these comparisons are descriptive.

## Reading

- **Correctness:** both conditions passed 652/652 in every run with no integration loss. Efficient Concord had no merge conflicts; the integrator agent resolved 7–10 per run.
- **Time:** efficient Concord was faster in all 9 pairings (20.6 against 35.5 min on average, −42%).
- **Coordination tokens (primary):** lower in all 9 pairings (17.5M against 27.6M, −36%).
- **Cost:** lower in all 9 pairings ($0.41 against $0.48, −14%), because the efficient runs send less uncached input.
- **Total tokens:** no clear difference. The integrator's mean is raised by round 13 (85.6M); in rounds 11 and 12 it used 0.9–2.6M fewer tokens than efficient Concord. The agents' own first turns (work, 43.7 against 41.2M) do not differ clearly and are most of the total, so lowering total tokens further means making the agents' own work cheaper, not only the coordination.
- **Against the main study's region coherence** (previous gate, 20.8 min, 82.9M tokens, $0.54 on average, n = 5, earlier build): about the same time with about 26% fewer tokens and 23% lower cost. Builds and dates differ, so this comparison is indicative only.
