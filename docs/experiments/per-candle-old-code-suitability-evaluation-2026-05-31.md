# Per-Candle Continuous State Model — Old Code Suitability Evaluation (2026-05-31)

**Purpose**: Systematic, ruthless-but-fair review of the major pre-pivot code paths against the new north star ("every candle is a first-class diagnostic event; full shadow state computed densely and independently of real signals or positions").

**Posture** (per user direction): We evaluate strictly on demonstrated or potential usefulness for the continuous per-candle model. Things that work well or can be repurposed cleanly stay and evolve. Things that create drag, are fundamentally signal-tied, or produce only sparse/homogeneous data get decoupled, generalized, or retired. No sunk-cost sentimentality.

**Context**: Historical per-candle runner spike just completed (`scripts/generate_per_candle_state.py` + first `data/per_candle_reference/` artifacts with `hypothetical_long` + `hypothetical_short` on every bar). Live observation half is the obvious next move.

---

## 1. Summary Table

| Component | Current Location | Suitability for Per-Candle Model | Verdict | Recommended Action |
|-----------|------------------|----------------------------------|---------|--------------------|
| ShadowRunner core + `tick()` independent observation | `trading_bot/shadow.py` | **High** | Keep + evolve | Add clean `candle_state` emission path (reuse the record shape we just proved in the historical generator). This is already the closest live implementation of the model. |
| Batch 2 canonical functions (`compute_batch2_*`) | `trading_bot/execution_helpers.py` | **Very High** | Strongly keep / protect by value | Core computation engine. Already support hypothetical long/short via `side=` param. No changes needed for the model. |
| HMM per-candle regime | `trading_bot/regime_hmm.py` + `predict_regime_per_candle` | **Very High** | Strongly keep / protect by value | Delivers the dense regime labels the model requires. Already used successfully in ShadowRunner. |
| `log_rich_paper_signals` + observability hook | `trading_bot/observability.py` | **High as infrastructure** | Keep + extend | Extremely flexible via `signal_metadata`. Can (and should) carry both old signal records *and* new `candle_state` records. Excellent bridge. |
| Experiment A (Shadow Exit Diagnostics) | `trading_bot/risk_manager.py` (`check_and_apply_exits` + Experiment A block) | **Low** | Decouple / retire as primary diagnostic | Fundamentally tied to *real open positions* and only fires at exit evaluation time. Uses tiny synthetic dfs. The useful computation (`_compute_exit_context`) already lives in ShadowRunner. The "real vs shadow at exit" comparison can be re-expressed as derived analysis on top of dense `candle_state` + actual trade outcome records. |
| Experiment B (Conviction Filter) | `trading_bot/strategy_manager.py` (post-cooldown block) | **Medium-Low** | Decouple the diagnostic part | Applies filter on *real filtered signals*. The valuable part (calling `_compute_composite_conviction` on current market state) is already duplicated in ShadowRunner. Continuous conviction should live in every `candle_state` record. The actual trading-time filter decision can remain (or evolve) for real execution logic. |
| Fast thin historical replay collection | `scripts/run_paper_diagnostic_collection.py` (`--replay` path) | **Low** for rich diagnostics | Demote for diagnostic use | Deliberately skips full state for speed and calls `generate_all_signals({})`. Produced the volume we needed for the pre-pivot A+B campaigns but is misaligned with the dense model. The new `generate_per_candle_state.py` is the superior replacement for reference/dense work. Keep the script for "volume of real strategy proposals under different gates" testing if useful. |
| Old reference generator | `scripts/generate_batch2_reference.py` | **Medium-High (pattern)** | Keep pattern, evolve or merge | The bar-walking + canonical function pattern was the direct ancestor of the new per-candle emitter. Existing consumers still rely on its output shape. No urgent deletion. Future: consider merging the two generators or having the new one subsume the old output format when consumers are ready. |
| Slim A/B experiment event types + dedicated logger | `trading_bot/experiment_logger.py` + `log_experiment_event("exit_diagnostics_a", ...)` etc. | **Low** as primary mechanism | Keep for transition only | These were purpose-built for the signal-gated slim events. They served their campaign well. The future is dense `candle_state` records + actual trade outcome streams. Retire the slim types as primary diagnostic source once we have equivalent (or better) coverage from the new model. The logger infrastructure itself can stay for any future narrow experiments. |
| Strategy signal generation hub | `trading_bot/strategy_manager.py` + `signal_processor.py` | **Medium** (for trading decisions) | Keep for real trading; decouple for diagnostics | Still the correct place for actual tradable signal decisions. Should become a *consumer* of the latest per-candle state rather than the primary trigger for rich diagnostics. |
| Real risk / exit / position paths | `risk_manager.py`, `execution.py`, `position_manager.py` | **Low for diagnostics** | Leave alone for real behavior | These must stay tightly coupled to real positions and orders. They are not the home for the continuous diagnostic model. Hypothetical shadow state lives in the observation layer (ShadowRunner / future per-candle observer). |

---

## 2. Detailed Evaluation Notes

### 2.1 Strongest Assets (High Reuse Value)
- **ShadowRunner + Batch2 + HMM per-candle**: These three together already implement the "continuous market state observer" role described in the 2026-05-31 exploration doc. `tick()` runs on its own cadence, computes everything needed for a rich per-candle record, and is already defensively isolated. The only real work left is re-shaping the *emission* so the primary artifact is a clean `candle_state` (with both hypotheticals) instead of (or in addition to) a dummy "shadow" Signal record.
- **Observability hook flexibility**: The `signal_metadata` escape hatch + promotion logic means we can start emitting the new shape *today* with almost zero changes to the hook itself.

### 2.2 The Two Big Misalignments (A + B Experiments)
Both Experiment A and B were built under the old mental model ("interesting things happen when real or near-real signals exist and survive gates").

- They only produce data when there is a real (or recently proposed) position/signal.
- They duplicate computation that ShadowRunner already does better and more continuously.
- Their output events (`exit_diagnostics_a`, `conviction_filter_b`) are sparse and tied to discrete moments.

**Recommendation**: Treat the *computation* they call (`_compute_exit_context`, `_compute_composite_conviction`, etc.) as valuable reusable pieces (they already are — ShadowRunner calls the same methods). The *experiment wiring and slim event emission* around them in risk/strategy_manager can be left in place for now (they are behind flags and harmless) but should be deprioritized. Future A/B-style analysis should be built on top of the dense `candle_state` stream + actual fill/exit outcome data.

### 2.3 Collection & Replay Machinery
The fast `--replay` path in `run_paper_diagnostic_collection.py` was optimized for the old goal (maximum volume of slim A+B events in minimal wall time). It achieved that, but at the cost of exactly the richness and density the pivot now requires.

The new historical per-candle generator we just shipped is the correct spiritual successor for dense reference work. The old replay script retains value for stress-testing the *actual strategy proposal + gate* path under different market slices.

### 2.4 Logging & Persistence
- `paper_rich/` artifacts (via observability) remain the right place for live per-candle records during the transition.
- `logs/experiments/experiment_ab_*.jsonl` (via experiment_logger) can become secondary / legacy.
- Future: we may want a dedicated `per_candle_state_*.jsonl` or parquet sink, but the existing flexible hook is sufficient for the next 1-2 slices.

---

## 3. Immediate Next Moves (Prioritized by Leverage)

1. **Highest leverage (do this next)**: Evolve `ShadowRunner.tick()` to also (or primarily) emit clean `candle_state` records using the exact same shape we just proved works in the historical generator.
   - This gives us *live* dense per-candle data for the first time.
   - Enables immediate historical-vs-live comparison on the same windows.
   - Reuses all the context already computed in `tick()` (exit_long/short, market, conviction, regime, entry, etc.).
   - Can be done defensively inside the existing broad try/except.

2. **Parallel or soon after**: Small consumer/analysis view that loads the new `per_candle_reference` artifacts + any new live shadow candle_state records and produces the first "dense vs old sparse" quantitative contrast (record counts, regime coverage, hypothetical RR distribution, conviction stationarity, etc.).

3. **Later / as needed**:
   - Decide on long-term home for the two slim A/B event types (generalize? replace with derived events from candle_state + outcomes? retire?).
   - Clean up or document the old `generate_batch2_reference.py` vs new per-candle generator relationship.
   - When ready for live paper per-candle collection: wire the enhanced ShadowRunner into normal paper runs (behind the existing `ENABLE_SHADOW_MODE` flag).

4. **Do not prioritize** (low value for the new model):
   - Further investment in making Experiment A/B produce richer data inside their current locations.
   - Major refactoring of the fast replay collection script for diagnostic density.

---

## 4. Governance Notes

- This evaluation will be referenced in future plan mode sessions when we touch any of the above components.
- Any decision to delete or heavily refactor a component should cite this document + the original `sacred-vs-disposable-inventory-per-candle-pivot-2026-05-31.md` + concrete evidence that the replacement (dense candle_state) provides superior or equivalent diagnostic power.
- The "usefulness only" filter applies to the new code we write too. The per-candle emitter we just shipped will be judged by the same standard once we have usage data.

---

**Date**: 2026-05-31 (immediately after first historical per-candle spike + 1/2/3 follow-up)  
**Status**: Living evaluation. Update as we gain experience with the new records and as we evolve the live observation path.

**2026-05-31 Follow-up Executed**:
- (1) `scripts/analyze_per_candle_pivot_value.py` created and run — first combined consumer producing density, regime, hypothetical RR, and conviction tables + narrative.
- (2) Deprecation comments + pivot references added to the Experiment A block in `risk_manager.py` and Experiment B block in `strategy_manager.py`.
- (3) `generate_per_candle_state.py` improved with lazy HMM loading + diagnostics matching ShadowRunner; fresh denser artifact generated (1437 records on May 10-15 window).

The three items requested by the user after the initial spike are now complete.

*This document + the approved narrow spike plan + the four original 2026-05-31 pivot exploration artifacts together form the current working theory of the per-candle transition.*