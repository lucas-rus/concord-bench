# Polyglot Full-Stack Benchmark (`ds-fullstack-030`)

- **Project:** `projects/fullstack` (SQLite `db/schema.sql` + Python HTTP `@app.get/post/patch/put` backend + strict TypeScript `@/` frontend calling `fetch("/api/...")`, 6 coupled agents, zero per-ticket checks, `--test-cmd ./scripts/run-tests.sh`).
- **Judge:** 30 held-out live HTTP end-to-end tests (`bench/evaluate_fullstack.py` + `projects/fullstack/eval_spec.mjs`) plus SQLite schema validation and strict `tsc --noEmit`.
- **Build & Model:** Seamlock `v0.3.0` (`50b749f`), `opencode-go/deepseek-v4.1-flash`, 3 interleaved rounds (runs 11–13).

## Per-Run Results

| Run | Held-Out E2E | `tsc` | Merge Conflicts | Wall Time | Coord Tokens | Work (`turn1`) | Total Tokens | List-Price Cost |
|---|---|---|---|---|---|---|---|---|
| `parallel-regions-efficient` 11 | 30/30 | Pass | 0 | 11.4 min | 1.59M | 9.13M | 10.72M | $0.420 |
| `parallel-integrator` 11 | 30/30 | Pass | 5 (resolved) | 9.2 min | 3.09M | 3.04M | 6.13M | $0.282 |
| `parallel-regions-efficient` 12 | 30/30 | Pass | 0 | 10.8 min | 0.87M | 5.76M | 6.64M | $0.375 |
| `parallel-integrator` 12 | 30/30 | Pass | 5 (resolved) | 17.4 min | 2.27M | 5.67M | 7.94M | $0.330 |
| `parallel-regions-efficient` 13 | 30/30 | Pass | 0 | 17.6 min | 0.75M | 15.34M | 16.08M | $0.510 |
| `parallel-integrator` 13 | 30/30 | Pass | 5 (resolved) | 14.8 min | 1.68M | 8.87M | 10.55M | $0.386 |

## Averages (`n = 3`)

| Condition | Score | Conflicts | Wall Time | Coord Tokens | Work Tokens | Total Tokens | Cost |
|---|---|---|---|---|---|---|---|
| **Seamlock `v0.3.0`** | **30/30** | **0 / 6** | **13.3 min** | **1.07M** | 10.08M | 11.15M | $0.435 |
| `parallel-integrator` | 30/30 | 5 / 6 (resolved) | 13.8 min | 2.35M | 5.86M | 8.21M | $0.333 |

## Interpretation

Both conditions reached 30/30 end-to-end tests in every run (the integrator resolved all 5 conflicting branches in each round). Seamlock eliminated all merge conflicts (0 vs 5/6), used 2.2× fewer coordination tokens (1.07M vs 2.35M), and averaged slightly faster wall time (13.3 vs 13.8 min), while using more `turn1` work tokens (10.08M vs 5.86M) and slightly higher total cost ($0.435 vs $0.333). On a small (~200-line) mostly additive scaffold, post-hoc integration is cheap (2.35M tokens) whereas mid-turn region-conflict notices on tiny shared files (`types.ts`, `api.ts`, `routes.py`) add extra `turn1` edits; on larger, more tightly coupled codebases (CommonMark, real Next.js/Postgres product sprint), Seamlock wins on time, tokens, and cost together.
