# Standing Rules for Audit Agents (post v0.1)

**Read this before any further analysis, v0.2 deep dive, or fix work.**

## Single source of truth

**Champion Soak** = sole primary system for live economics, promotion, and edge decisions.

- Config: `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`
- Ledger: `logs/paper_status/ledger/champion_*.jsonl`
- Status: `logs/paper_status/champion_status.json`

**H1 harness** (offline) = research gold standard to beat or explain — not a live arm, **not** Sacred.

## Forbidden comparisons for promotion

- Do **not** treat Sacred as peer or gold standard.
- Do **not** gate promotion on Sacred PnL/WR/exit mix.
- Sacred is multi-market, different regimes, known issues → **comparator/reference only**.
- GRC, micro capacity, RTHI, other soaks → **exploratory only**.

## Required labels in every finding

| Label | When |
|-------|------|
| `live-champion` | Affects Champion soak economics/ops |
| `sacred-comparator` | Sacred-only; secondary |
| `research-only` | Offline hybrid stack or exploratory arms |
| `both` | Shared code — state that **success criteria remain Champion** |

## Required boilerplate in agent outputs

Include near the top:

> Champion Soak is the single source of truth for live economics. Sacred and other arms are secondary/reference/exploratory only. H1 harness is the offline gold standard to beat or explain.

## Wave 1

See `02_WAVE1_FIX_PLAN.md` — Champion-only acceptance criteria.
