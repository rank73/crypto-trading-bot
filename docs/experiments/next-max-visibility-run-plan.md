# Next Maximum Visibility Collection Window – Run Plan

**Date**: 2026-05-30 (updated after 300-iteration run)  
**Phase**: Exploration / Data Generation (static aggressive parameters)  
**Mode**: Fast historical-replay through the paper execution engine

## Latest Result (300-iteration Maximum Visibility window)

A 300-iteration run was executed with the aggressive static parameters:
- MA min_crossover_pct = 0.008
- RSI 36/64
- etc. + regime disabling bypass active

**Key finding from [DIAG] logs**: Raw signals before aggregation remained **0** throughout the run.

This confirms that, on the current low-volatility historical slice, even quite aggressive static overrides are insufficient to generate meaningful raw signal volume from the trend-following strategies.

## Revised Decision

We are staying with **Option 1** (static aggressive parameters), but with an important refinement:

Instead of simply making runs larger on the same quiet data, the next Maximum Visibility window(s) should target **historical slices with materially higher volatility** (closer to the 60-90 day style windows used successfully in the backtester era).

Rationale: The current data slice is in the bottom ~10-14th percentile of historical volatility. Larger runs here will mostly produce more of the same (near-zero MA/RSI signals). Higher-vol slices will give the aggressive parameters a real chance to demonstrate improved signal flow.

## Recommended Parameters (Aggressive but Reasonable)

Unchanged from previous:
- MA Crossover: `min_crossover_pct = 0.008`
- RSI: `oversold_level = 36`, `overbought_level = 64`
- Stochastic: `oversold_level = 26`, `overbought_level = 74`
- StochRSI: `oversold_level = 26`, `overbought_level = 74`
- MACD: Standard

**Collection-only flags**: Same as before (`_diagnostic_bypass_regime_disabling = True` + enhanced DIAG logging).

**Reference file**: `scripts/max_visibility_collection_overrides.py`

## Suggested Next Run Size & Data Selection

**Recommended approach**:
- Identify 1–2 historical windows with meaningfully higher volatility / larger moves (e.g., mean abs returns in the 0.06–0.10%+ range).
- Run a 300–500 iteration (or 3–6+ hour) Maximum Visibility window on those slices.
- Compare [DIAG] raw signal counts and A+B event volume against the recent low-vol runs.

This is likely higher return than simply running 600+ iterations on the current quiet data.

## Execution Command

Using the dedicated launcher:

```bash
./launch_max_visibility.sh --iterations 250
```

or for a longer time-based run:

```bash
./launch_max_visibility.sh --minutes 240
```

## Post-Run Actions

1. Review `[DIAG]` logs for raw signal improvement (especially MA and RSI).
2. Check growth in A+B experiment events (exit_diagnostics_a and conviction_filter_b).
3. Feed new events into Instance 2’s reference comparison utilities.
4. Decide:
   - Is the data volume now sufficient for meaningful analysis?
   - If not → schedule a significantly larger follow-up window.
   - If yes → move into deeper analysis + contrast with historical reference data.

## Notes

- All changes remain fully reversible after the window.
- We are deliberately keeping parameter logic static during this exploration phase to maintain speed and clarity of results.
- Dynamic regime-adaptive parameters remain a candidate for a later phase, once we have richer paper data.

---
**Owner**: Instance 1 (Primary)
**Status**: Ready to execute
