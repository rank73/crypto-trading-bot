# Strategy Signal Quality Gates Review

**Date**: 2026-05-30  
**Status**: Active Review (Shifted from diagnostic collection to strategy health workstream)  
**Context**: After sustained paper replay experiments (including 6000-step max-visibility run on Feb 2026 window) continued to produce near-zero raw signals even with aggressive diagnostic overrides.

## Executive Summary

The internal "quality gates" added to the vectorized strategy runners in April 2026 are the dominant reason the execution path (paper/live) produces extremely low raw signal volume. These gates were intentionally added after backtests showed ~0.35% win rates on weak signals. While they improved quality, the current relaxed versions still suppress the majority of potential signals in realistic conditions.

This is now treated as a **first-class blocker** to the paper-live integration plan. Healthy signal volume from the strategies used in the real execution path is a prerequisite for meaningful integration experiments and for building a functional trading bot.

## Origin (from Team Memory)

From `/memory/team/crypto-trading-bot-signal-quality-gates.md` (2026-04-26):

> "Win rate was catastrophically low (~0.35%) because signals fired on weak crossovers with no volume confirmation, no multi-indicator agreement, and trivial confidence calculations."

Quality gates were added across all strategies:

| Strategy   | Original Gate                              |
|------------|--------------------------------------------|
| MA         | Volume spike ≥20% + min crossover 3%       |
| RSI        | Momentum ≥2.0 + deep oversold/overbought (≤25/≥75) |
| Stochastic | Both %K/%D in extreme zone + momentum ≥1.5 |
| StochRSI   | Both %K/%D in extreme zone + momentum ≥1.5 |
| MACD       | Histogram momentum + min crossover 0.002   |

Same-day relaxation (from `crypto-trading-bot-quality-gates-relaxation.md`):

- RSI: 25/75 → **28/72**, momentum 2.0 → **1.5**
- Similar targeted relaxations across other strategies

These relaxed values are what currently sit in `trading_bot/strategies/helpers/strategy_runners.py`.

## Current Hard Gates (as of 2026-05-30)

### RSI (Highest Impact on Volume)
Location: `strategy_runners.py` lines ~472-476 and ~500-504

```python
# Long
if prev_rsi <= oversold_level and current_rsi > oversold_level:
    if prev_rsi > 28:          # Hard "deep" requirement
        continue
    if rsi_momentum < 1.5:     # Hard momentum requirement
        continue

# Short
if prev_rsi >= overbought_level and current_rsi < overbought_level:
    if prev_rsi < 72:
        continue
    if rsi_momentum > -1.5:
        continue
```

**Note**: The `oversold_level`/`overbought_level` passed from config (currently relaxed to 36/64 in diagnostic mode) only set the final crossing level. The deeper 28/72 + momentum gates are **not** controlled by the diagnostic overrides.

### MA Crossover
Location: `strategy_runners.py` ~306 and ~352

```python
pct_change = ((short - long) / long) * 100
if pct_change >= min_crossover_pct:
    # emit signal
```

`min_crossover_pct` **is** exposed (set to 0.008 in max-visibility), but it is applied *after* crossover detection. Weak crosses are still generated internally and then discarded.

### Other Strategies
- Stochastic / StochRSI: Similar "both in extreme zone + momentum" requirements.
- MACD: Histogram momentum + minimum separation.

## Impact Observed in Recent Experiments

- Multiple long replay runs (including 2500-step and 6000-step on Feb 2026 high-signal reference window) with full max-visibility settings + regime bypass produced **zero raw signals** before aggregation across thousands of steps.
- The `[DIAG-DEEP] raw returned N` logging (added during this campaign) showed the strategy functions themselves returning near-empty results on the rolling windows.
- This matches the user's observation that isolated/direct checks on static slices can find setups, while sustained replay through the real path does not.

## Why This Matters for Integration

The paper-live integration roadmap depends on the execution path (`StrategyManager` + current strategies) being able to generate enough activity to:
- Run meaningful A+B experiments (Exit Diagnostics + Conviction Filter).
- Validate ported logic from the vectorized backtester.
- Actually trade in paper/live with the improved regime-aware intelligence.

If the base signal layer remains this starved, the integration plan cannot produce representative results, and we cannot build a bot that trades with any reasonable frequency.

## Recommended Approach Going Forward

1. **Inventory** (this document) — Complete.
2. **Measurement** — Enhance per-gate rejection logging during both replay and live-like paper runs.
3. **Options per Gate** — For each hard gate, evaluate:
   - Make fully configurable (via `StrategyConfig` + diagnostic overrides).
   - Make regime-aware (different thresholds by HMM regime).
   - Convert from hard `continue` to soft penalty on confidence.
   - Data-driven threshold (set from historical distributions).
   - Remove if evidence shows it is no longer adding value.
4. **Controlled Experiments** — Run side-by-side backtests + paper replays with current vs proposed gate settings. Use `/analyze-export` + rich artifacts for comparison.
5. **Governance** — Any change to production gates must follow the process in `PRODUCTION.md` (multi-window rich validation).

## Next Actions

- [ ] Add granular per-gate rejection logging in `strategy_runners.py` (under diagnostic flag).
- [ ] Run targeted backtests comparing current gates vs relaxed versions across multiple regimes and date ranges.
- [ ] Update `get_diagnostic_strategy_config()` and related helpers to expose the internal gates for collection/exploration.
- [ ] Decide per gate whether to relax, make configurable, or leave as-is (with justification).

---

**Owner**: Primary instance (Grok)  
**Priority**: High — Blocking healthy progress on paper-live integration.
