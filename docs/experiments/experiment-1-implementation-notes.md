# Experiment 1 Implementation Notes (A + B Combined)

**Date**: 2026-05-29

## Code Insertion Points

### Part A – Shadow Exit Diagnostics
Primary locations in `trading_bot/risk_manager.py`:

1. `check_and_apply_exits` (around line 388)
   - Best place to compute shadow exit context on every price check.

2. `update_trailing_stop` (around line 372)
   - Good secondary location for trailing stop comparisons.

### Part B – Shadow Conviction Filter
Primary location in `trading_bot/strategy_manager.py`:

1. `generate_all_signals` method, after this line:
   ```python
   filtered_signals = self.filter_cooldown_signals(aggregated_signals, regime)
   ```
   - This is the ideal point to add conviction calculation + optional filtering before returning signals.

## Minimal Change Strategy

- Add two config flags (paper-only):
  - `PAPER_SHADOW_EXIT_DIAGNOSTICS`
  - `PAPER_SHADOW_CONVICTION_FILTER` + threshold

- When flags are off, zero behavior change and zero performance impact.

- All new data routed through existing `log_rich_paper_signals` hook.

- Shadow methods can be called defensively with broad try/except (same pattern as current shadow code).

## Recommended First Implementation Order

1. Part A (Exit Diagnostics) first — lower risk, pure logging.
2. Part B (Conviction Filter) second — can start with logging only, then enable filtering once comfortable.

## Open Questions for User

- Preferred conviction threshold to start with? (suggestion: 0.45–0.48 conservative)
- Should Part B start as "log only" for first 1–2 weeks even if the flag is on?
- Any preference on how aggressively we want to log (every bar vs summary per position)?

