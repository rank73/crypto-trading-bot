# Recommended "Maximum Visibility" Collection Window Parameters

**Task**: Task 2 from `targeted-support-tasks-2026-05-30-v2.md`  
**Date**: 2026-05-30  
**Status**: Ready for use by primary instance

---

## Objective

Provide Instance 1 with two concrete, ready-to-apply parameter sets for the next focused paper collection window. These sets are designed to generate meaningful raw signal volume in the current ultra-low-volatility / low_vol_ranging regime while staying as conservative as possible.

The goal is to produce rich data for Experiments A (Exit Diagnostics) and B (Conviction Filter) without completely abandoning quality discipline.

---

## Background (from latest quantification)

In the current regime (late April – May 2026 data):
- MA Crossover is the most suppressed strategy. Even with regime-adaptive short/long periods (8/30), the vast majority of actual crossovers are extremely small (< 0.01%).
- RSI is weak but responds well to moderate band tightening.
- Stochastic and StochRSI are already relatively productive.
- MACD has shown better robustness than MA/RSI.

The current `get_diagnostic_strategy_config` already has some relaxations (min_crossover_pct=0.003, RSI 38/62, Stoch 28/72). These have helped but are still insufficient for strong volume on MA and borderline on RSI.

---

## Two Recommended Versions

### Version 1: "Aggressive but Reasonable" (Recommended for primary next collection window)

Use this for a solid 1–3 day focused collection run. Balances volume with some remaining quality.

**Apply via temporary modification of the collection script or by enhancing `get_diagnostic_strategy_config`:**

```python
diagnostic_overrides = {
    # === MA Crossover (biggest lever) ===
    "short_period": 8,                    # Low-vol regime adaptive
    "long_period": 30,                    # Low-vol regime adaptive
    "min_crossover_pct": 0.004,           # ~0.004% — captures median+ crossovers

    # === RSI (second biggest lever) ===
    "rsi_period": 8,
    "oversold_level": 40,
    "overbought_level": 60,

    # === Stochastic (already reasonably productive — light touch) ===
    "stochastic_oversold_level": 30,
    "stochastic_overbought_level": 70,

    # === StochRSI (same as Stochastic) ===
    "stochrsi_oversold_level": 30,
    "stochrsi_overbought_level": 70,

    # === MACD (leave mostly alone — relatively robust) ===
    "macd_fast_period": 14,
    "macd_slow_period": 18,
    "macd_signal_period": 8,
}
```

**Expected outcome**:
- Significantly higher raw signal counts than current diagnostic settings, especially from MA and RSI.
- Still filters out the absolute smallest noise.
- Good balance for a multi-day collection window.

**Revert instruction**: After the collection window ends, immediately revert to the previous `diagnostic_defaults` (or disable the diagnostic mode entirely for normal paper runs).

---

### Version 2: "Maximum Volume" (For one high-intensity diagnostic push)

Use this only for a short, high-intensity window (e.g., 12–36 hours) when you want the absolute maximum number of raw events for A+B analysis.

```python
diagnostic_overrides = {
    # === MA Crossover (maximum aggression) ===
    "short_period": 8,
    "long_period": 30,
    "min_crossover_pct": 0.002,           # Very aggressive — will capture a lot of tiny moves

    # === RSI (maximum aggression) ===
    "rsi_period": 8,
    "oversold_level": 42,
    "overbought_level": 58,

    # === Stochastic / StochRSI (aggressive) ===
    "stochastic_oversold_level": 32,
    "stochastic_overbought_level": 68,
    "stochrsi_oversold_level": 32,
    "stochrsi_overbought_level": 68,

    # === MACD (mild relaxation only) ===
    "macd_fast_period": 12,
    "macd_slow_period": 16,
    "macd_signal_period": 6,
}
```

**Expected outcome**:
- Highest possible raw signal volume in the current regime.
- Will include many very low-quality signals.
- Best used when you specifically want to stress-test downstream filters (SMC, conviction, exit logic) with high event counts.

**Strong warning**: This version is intentionally noisy. Use only for a short, contained diagnostic push. Monitor closely for any unintended side effects on the paper environment.

---

## Strategy Prioritization Guidance

| Strategy     | Current Productivity in Regime | Recommended Aggression Level | Notes |
|--------------|--------------------------------|------------------------------|-------|
| **MA Crossover** | Very low                      | **Highest** (Version 1 or 2) | The biggest single lever for volume. |
| **RSI**          | Low–Medium                    | **High**                     | Responds cleanly to band tightening. |
| **Stochastic**   | Good                          | Low–Moderate                 | Already producing usable volume. |
| **StochRSI**     | Good                          | Low–Moderate                 | Similar to Stochastic. |
| **MACD**         | Best of the five              | Minimal                      | Least in need of relaxation. |

Focus the majority of the relaxation budget on **MA Crossover** and **RSI**.

---

## How to Apply These Settings

1. **Preferred method (temporary)**: Modify the calls inside `scripts/run_paper_diagnostic_collection.py` (or `main.py` diagnostic paths) to pass the desired overrides into `get_diagnostic_strategy_config(**overrides)`.

2. **Alternative**: Temporarily edit the `diagnostic_defaults` dict inside `trading_bot/config.py:get_diagnostic_strategy_config()` for the duration of the collection window.

3. After the window ends:
   - Revert the changes immediately.
   - Consider logging the exact parameter set used in the experiment artifacts for reproducibility.

---

## Reversion & Governance Note

These parameters are **strictly temporary** and for diagnostic data collection only during the controlled A+B paper phase.

- Do **not** leave them active for normal paper trading or any live trading.
- After the collection window, the system should return to the previous (more conservative) diagnostic defaults or fully disable diagnostic mode.
- Any learnings from the richer data should be fed back into proper, validated strategy improvements rather than permanent ad-hoc relaxations.

---

## Summary Recommendation

**For the immediate next collection window, start with Version 1 ("Aggressive but Reasonable")**.

It represents the best current balance between generating enough raw events for meaningful Experiment A + B analysis and not completely abandoning signal quality.

Once you have run Version 1 and reviewed the resulting data volume + quality, you can decide whether a short Version 2 push is warranted for additional edge-case coverage.

---

**Ready for Instance 1 to consume and action.** 

All numbers are grounded in direct analysis of recent low-vol data using the actual vectorized strategy runners. No permanent code changes are proposed.