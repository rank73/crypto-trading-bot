# Per-Candle Event Record Schema – First Draft (2026-05-31)

**Status**: Initial proposal for discussion. Not final.  
**Goal**: Define a minimal viable "per-candle state" record that can serve as the primary unit of observation in the new continuous diagnostic model.  
**Scope**: First useful version only — deliberately scoped to be implementable without boiling the ocean.

---

## 1. Design Goals for This Draft

- **Candle-first, not signal-first**: The record must make sense even when no strategy has proposed a trade.
- **Dense but not insane**: Rich enough for real diagnosis (regime, conviction, exit quality, risk), but not a kitchen sink on day one.
- **Bridge to existing work**: Reuse the canonical Batch 2 functions and HMM output where possible.
- **Support hypothetical state**: Must be able to express "what the shadow state would be right now" without requiring an actual open position.
- **Analyzable as time series**: Easy to turn into pandas, align with historical reference data, compute deltas over time, etc.
- **Extensible**: Clear places to add more fields later without breaking the core record.

---

## 2. Core Principles

1. One record = one observation at the close of a specific candle (or at a processing point).
2. The record is **not** owned by any particular strategy signal.
3. "Hypothetical long" and "hypothetical short" shadow exit proposals are first-class (we compute what the shadow would want the exits to be if we were long or short at this moment).
4. Conviction is treated as a **market quality / attractiveness score** for the current bar, not only a filter applied to existing signals.
5. Regime (from HMM) is a core, always-present input.
6. We deliberately start minimal. Fields can be added in later versions once we have usage data.

---

## 3. Proposed Minimal Record Structure (v0.1)

### Top-Level Fields (Always Present)

```json
{
  "event_type": "candle_state",
  "timestamp": "2026-02-25T00:20:00Z",      // Bar close time (or observation time)
  "symbol": "BTC/USDT",
  "timeframe": "1m",
  "source": "shadow_continuous",             // or "historical_reference", "paper_observation", etc.

  // Core market snapshot
  "price": 73950.5,
  "atr": 1240.0,
  "atr_pctile": 0.73,

  // Regime (dense, per-candle capable)
  "regime": "low_vol_ranging",               // human-readable
  "hmm_label": 2,                            // raw model output
  "regime_confidence": 0.82,                 // if available

  // Market quality / attractiveness (continuous conviction)
  "market_quality_score": 0.57,              // formerly "composite_conviction"
  "quality_components": { ... },             // breakdown (see below)

  // ATR vol state (very high signal from past analysis)
  "atr_vol_state": "low",                    // high | normal | low

  // Expected move context (core diagnostic value)
  "expected_move_1x": 98.4,                  // in ATR units or % – decide convention
  "expected_move_2x": 196.8,
  "liq_risk_proxy": 1.41,

  // Hypothetical shadow exit proposals (key for future A-like diagnostics)
  "hypothetical_long": {
    "sl": 72510.0,
    "tp": 76890.0,
    "rr": 1.5,
    "method": "batch2_atr"
  },
  "hypothetical_short": {
    "sl": 75420.0,
    "tp": 71040.0,
    "rr": 1.5,
    "method": "batch2_atr"
  },

  // Optional: lightweight market structure snapshot
  "market_structure": {
    "bullish_structure": false,
    "bearish_structure": true,
    "last_checked_bars": 20
  },

  // Provenance / diagnostic
  "computation_window_bars": 300,
  "model_versions": {
    "hmm": "v2_2026-05",
    "batch2": "canonical_2026-06_unified"  # updated post-Batch2 unification (see trading_bot/strategies/helpers/batch2_rich.py and generate_per_candle_state.py)
  },
  "bypassed_filters": ["phase3_smc_market_structure"]   // for spike-style experiments
}
```

### quality_components (Example Breakdown)

```json
"quality_components": {
  "atr_exit_quality": 0.04,
  "atr_vol_state_bonus": 0.03,           // or penalty
  "recent_vol": -0.02,
  "higher_tf_bias": 0.01,
  "other": 0.51
}
```

This keeps the spirit of the current conviction components but decouples them from any specific signal.

---

## 4. What This Record Explicitly Does **Not** Include (in v0.1)

- `side`, `strategy_name`, `confidence` from a specific trading signal (those belong to trading decision records, not state records).
- Actual position sizing or Kelly output (unless we later decide a "hypothetical position" view is useful).
- Raw order book / funding / correlation deep fields (can be added later as extensions).
- Real vs shadow exit divergence (that becomes a derived analysis on top of multiple candle_state records + actual trade records).

---

## 5. Relationship to Existing Artifacts

| Existing Artifact                    | How it Maps to New Per-Candle Records |
|--------------------------------------|---------------------------------------|
| `batch2_reference_*.parquet`         | Very close. These can become the historical version of `candle_state` records. |
| Current `paper_signals` (shadow)     | Richer but sparser. Many fields can be reused or mapped. |
| `shadow_only_*.jsonl` extracts       | Can be re-expressed as sequences of `candle_state` records. |
| Experiment A/B slim events           | Become derived events (e.g., "shadow exit proposal changed significantly on this bar while in position"). |
| `log_rich_paper_signals`             | Can emit both old signal-oriented records **and** new `candle_state` records. |

---

## 6. Open Decisions & Trade-offs

1. **Timestamp convention**: Bar close time? Bar open time? Observation wall time? (Strongly recommend bar close for alignment with historical data.)

2. **Hypothetical position sizing**: Do we include a "if we sized a position right now using current Kelly logic, what would it look like?" view on every bar? (Powerful but adds complexity and potential confusion.)

3. **Granularity**: Do we emit a record on every 1m bar in live, or only on selected timeframes / conditions? (Huge volume implication.)

4. **Storage format**: JSONL for now? Parquet for historical? Dual path?

5. **Naming**: "candle_state", "market_snapshot", "shadow_observation", "bar_context"? The name matters for mental model.

6. **Backward compatibility**: Do we keep emitting the old rich signal records for a transition period, or do we move cleanly?

---

## 7. Suggested Next Steps After Discussion

- Agree on a v0.1 schema (or a deliberately smaller v0.0).
- Identify the smallest code change that can emit these records in one narrow context (e.g., during a short historical replay slice, or inside `ShadowRunner.tick()` on a timer).
- Build a trivial consumer (pandas analysis notebook or small script) that shows the value of having dense records vs the old sparse ones.
- Decide on storage and naming.

---

**This is deliberately a discussion document, not a specification.**  
The goal is to have something concrete on the table so we can argue about the right shape rather than staying at the level of "we should do per-candle stuff."

---

*Created 2026-05-31 as the third exploration artifact in the per-candle pivot series.*