# experiments/configs/ – Experiment Configuration Archive

This directory contains YAML configuration files used across the 2022–2026 campaigns focused on:

- Volume-first permissive baselines
- Rich per-candle state (HMM regime, market quality, hypothesis RR, trajectory, etc.)
- Empirical Intelligence Layer (IL) with 5y+ tables
- Entry context (prior candle return, adverse momentum, ATR)
- Regime persistence
- Min-n / recency regularization
- Dynamic ensemble and v2 empirical exits
- Upstream signal quality tagging (refinement reasons)
- Regime-adaptive ensemble experiments

## Purpose

These configs serve two main roles:

1. **Active / Promoted** — The "fixed" inherit-style configs used for three-way validation, paper trading, and Shadow testing.
2. **Historical Reference** — Snapshots of experiment setups from specific phases. They allow exact reproduction of past three-ways, ablations, hold-outs, and table builds.

## Naming Conventions

| Pattern                          | Meaning |
|----------------------------------|--------|
| `max_volume*.yaml`               | Permissive volume-first baselines (SMC often off, high allocation to all strats including stoch in bad regimes) |
| `test_*_fixed.yaml`              | Inherit configs: full copy of a `max_volume` structure + `intelligence_layer` override only (tables path + rich parquet). Used for fair three-way comparisons. |
| `test_*_regularised.yaml`        | Variants using regularised tables (e.g. `--drop-atr --coarse-persistence`) |
| `test_*_previous_pers.yaml`      | Using earlier persistence / ctx table versions for delta analysis |
| `broad_*.yaml`                   | Broader multi-period builds (2020–2026) |
| `holdout_*.yaml`                 | Specific hold-out window experiments |
| `test_rich_*.yaml`               | Rich-state focused variants |
| `test_ctx_aware_*.yaml`          | Early entry-ctx bucket experiments |
| `*_pers*.yaml`                   | Regime persistence variants |
| `regime_adaptive_ensemble_*.yaml`| Ensemble / dynamic allocation experiments |

**Key promoted configs (as of June 2026)**:
- `test_2023_full_regularised_fixed.yaml`
- `test_2025h2_full_regularised_fixed.yaml`
- `test_recent_60d_fixed_il.yaml`
- `test_2024_full_regularised_fixed.yaml`

These point at the current recommended tables:  
`logs/empirical_intelligence_tables/broad_fixed_min8_recency_20260603/`

## Philosophy Notes

- Always start from a `max_volume*.yaml` (or `max_volume_layer*.yaml`) as the independent permissive baseline.
- For IL experiments, **copy the structure** and override **only** the `intelligence_layer` section (plus `ATTACH_ENTRY_CONTEXT` and `backtest_detailed_export` when needed).
- Never add hard gates/blacklists on rich features or regimes without first proving a soft advisory version is insufficient (see `AGENTS.md` and syntheses).

## References

- Main syntheses:
  - `docs/SYNTHESIS_MULTI_STRAT_CTX_PERSISTENCE_MINN_RECENCY_2026-06.md`
  - `docs/SYNTHESIS_2025H2_HOLDOUT_VALIDATION_2026-06.md`
  - `docs/SYNTHESIS_THIRD_HOLDOUT_PAPER_ABLATION_SCRIPT_2026-06.md`
- `STRATEGY_REFINEMENT_WORKTREE_PLAN.md` (detailed execution log + commands)
- `tasks/lessons.md` (Lesson 18–20 cover the repeatable processes and validation discipline)
- `docs/experiments/00_index.md` (higher-level experiment tracker)

Most files in this directory are **not** intended for direct production/paper use. They document the empirical journey that led to the stabilized min-n=8 + recency-weighted + config-inherit approach.

For new work, prefer the promoted "fixed" configs + the semi-adaptive rebuild script (`scripts/semi_adaptive_rebuild.py`).
