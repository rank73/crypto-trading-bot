"""
Maximum Visibility Collection Window – Parameter Overrides
Generated: 2026-05-30 (based on diagnosis findings)

This file contains the recommended aggressive (but still diagnostic) settings
for the next focused paper collection window.

Usage:
- Copy the relevant sections into the collection script or use as a reference
  when calling get_diagnostic_strategy_config().
- All changes are intended to be temporary for this window only.
- Revert after the run.

Primary Recommendation: "Aggressive but Reasonable" variant.
"""

# =============================================================================
# STRATEGY-LEVEL RELAXATIONS (pass to get_diagnostic_strategy_config)
# =============================================================================

DIAGNOSTIC_OVERRIDES_AGGRESSIVE = {
    # MA Crossover – the biggest current bottleneck
    "min_crossover_pct": 0.008,          # Was 0.05 originally, 0.003–0.005 in earlier diagnostic runs

    # RSI – needs moderate help
    "oversold_level": 36,
    "overbought_level": 64,

    # Stochastic – already very productive, only mild relaxation
    "stochastic_oversold_level": 26,
    "stochastic_overbought_level": 74,

    # StochRSI – already productive
    "stochrsi_oversold_level": 26,
    "stochrsi_overbought_level": 74,

    # MACD – already generating decent volume, no change needed
}

# Even more aggressive "Maximum Volume" variant (use only if the above is still too quiet)
DIAGNOSTIC_OVERRIDES_MAX_VOLUME = {
    "min_crossover_pct": 0.005,
    "oversold_level": 34,
    "overbought_level": 66,
    "stochastic_oversold_level": 24,
    "stochastic_overbought_level": 76,
    "stochrsi_oversold_level": 24,
    "stochrsi_overbought_level": 76,
}

# =============================================================================
# FLAGS TO SET ON THE STRATEGY MANAGER FOR THIS WINDOW ONLY
# =============================================================================

COLLECTION_ONLY_FLAGS = {
    "_diagnostic_bypass_regime_disabling": True,   # Already implemented in strategy_manager
    "_force_diagnostic_logging": True,             # Enables [DIAG] at INFO level
}

# =============================================================================
# EXPECTED OUTCOME & NOTES
# =============================================================================

"""
With the "Aggressive but Reasonable" set above we expect:

- Substantial increase in raw MA and RSI signals compared to previous runs.
- Much richer data for both Experiment A (exit diagnostics) and Experiment B (conviction filter).
- Still reversible and clearly marked as a one-time diagnostic push.

After the window:
- Revert all overrides in the collection script.
- Turn off _diagnostic_bypass_regime_disabling and _force_diagnostic_logging.
- Feed the resulting events into the comparison utilities from Instance 2 for rapid analysis.

Suggested run length for this window: 150–300 iterations or 2–4 hours (whichever produces richer data first).
"""

print("Maximum Visibility Collection Overrides loaded.")
print("Use DIAGNOSTIC_OVERRIDES_AGGRESSIVE as the base for the next run.")
