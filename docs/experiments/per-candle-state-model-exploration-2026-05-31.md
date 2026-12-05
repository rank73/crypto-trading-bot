# Per-Candle State Model Exploration – Current vs Proposed (2026-05-31)

**Status**: Initial draft for discussion. Living document.  
**Purpose**: Make the architectural pivot explicit by contrasting the existing signal-gated diagnostic model with a proposed "every candle as a first-class event" continuous state model.  
**Audience**: Primary track + anyone involved in the A+B diagnostic work.

---

## 1. Executive Framing

After the 12k low-vol run, the 9k "high-signal" Feb run, the root-cause filter analysis, and the Phase 3 SMC bypass spike, a recurring pattern has become clear:

The current system generates diagnostic richness **only at the moments when strategies propose signals that survive the current gate stack**. This creates sparse, biased data that is poorly aligned with the dense historical reference work and fundamentally limits what Experiments A and B can observe.

The proposed pivot is to treat **every candle (or every bar in a processing window) as a primary diagnostic event**, computing and emitting the full shadow state regardless of whether any strategy actually fired a tradable signal.

This document maps the two models side-by-side so we can have a concrete discussion about scope, compatibility, and what we are willing to change or retire.

---

## 2. Side-by-Side Model Comparison

### 2.1 High-Level Philosophy

| Aspect                        | Current Model (Signal-Gated)                                      | Proposed Model (Per-Candle State)                                      |
|-------------------------------|-------------------------------------------------------------------|------------------------------------------------------------------------|
| Primary unit of observation   | A strategy signal that passes filters                             | Every new candle / bar arrival                                         |
| When rich shadow state is computed | Only when signals are generated and survive gates                | On every candle (continuous or high-frequency)                         |
| Role of ShadowRunner          | Signal enricher + occasional diagnostic probe                     | Continuous market state observer                                       |
| Role of strategy signals      | The main trigger for almost all diagnostic activity               | One possible consumer of state; no longer the only source              |
| Density of diagnostic data    | Sparse (only at signal times)                                     | Dense / regular (time-series friendly)                                 |
| Alignment with reference data | Poor (reference is bar-based, collection is signal-based)         | High (both become bar/candle-based)                                    |
| Natural home for A+B          | Tied to real signals + real positions                             | Can be re-expressed around continuous state (with or without positions)|

### 2.2 Component-by-Component Breakdown

#### HMM Regime Detection
- **Current**: Used both in dense backtester paths (`predict_regime_per_candle`) and in shadow `tick()`. However, most downstream diagnostic logging only happens when signals exist.
- **Proposed**: HMM becomes a core per-candle input. `predict_regime_per_candle` (or an equivalent streaming version) runs on every window. Regime is a first-class field on every candle event.

**Compatibility**: High. The capability already exists.

#### Batch 2 Computation Functions (`compute_batch2_*`)
- **Current**: Canonical functions in `execution_helpers.py`. Used heavily for dense historical reference generation and inside ShadowRunner.
- **Proposed**: These become the primary computation engines for every candle event. No change to the functions themselves required.

**Compatibility**: Very high. This work was already building toward dense state.

#### ShadowRunner Core
- **Current**: Has two modes — enrichment when attached to real signals, and independent `tick()` observation (used in live shadow mode).
- **Proposed**: `tick()` (or a new `observe_candle()` equivalent) becomes the dominant/primary path. Real signals can still request shadow context, but the continuous stream is generated independently.

**Compatibility**: High. The independent observation path already exists and is the closest thing we have to the proposed model today.

#### Strategy Signal Generation (`StrategyManager.generate_all_signals`)
- **Current**: Central hub. Almost all rich logging, A+B logic, and shadow attachment happens here or immediately downstream.
- **Proposed**: Still exists for actual trading decisions, but is largely decoupled from the diagnostic state stream. It can optionally consume the latest per-candle state.

**Compatibility**: Medium. This is one of the biggest decoupling points.

#### Experiment A (Shadow Exit Diagnostics)
- **Current**: Lives inside `RiskManager.check_and_apply_exits` and `_create_exit_signal`. Only fires when real (or simulated) positions exist and exits are being evaluated.
- **Proposed**: Can evolve into "on every candle, what would the shadow recommend as SL/TP for a hypothetical long or short at current price?" This can be computed continuously without requiring an actual open position.

**Compatibility**: Low-Medium. Requires rethinking the event model.

#### Experiment B (Conviction Filter)
- **Current**: Applied to real filtered signals in `StrategyManager` after cooldown.
- **Proposed**: Conviction becomes a continuous "market quality / signal attractiveness" score emitted on every candle. Filtering decisions can still exist for actual trading, but the diagnostic value is available densely.

**Compatibility**: Low-Medium. Similar rethinking required.

#### Observability & Logging (`log_rich_paper_signals`)
- **Current**: Primary emission point. Schema and call sites are heavily oriented around signals.
- **Proposed**: Needs evolution (or a parallel path) to support "candle state" records that are not tied to a specific trading signal.

**Compatibility**: Medium (works today via dummies in `tick()`, but the schema and downstream consumers are signal-oriented).

#### Collection & Replay Harness
- **Current**: Fast thin replay calling `generate_all_signals` with empty positions for volume.
- **Proposed**: Would need a mode that advances candle-by-candle and triggers full shadow observation on each bar (with optional light position simulation if we still want A/B in the old sense).

**Compatibility**: Low for the fast path. The current speed advantage comes from avoiding full state on every bar.

#### Historical Reference Data
- **Current**: Already generated densely (or sampled densely) on historical bars using the Batch 2 functions.
- **Proposed**: Becomes the direct "ground truth" counterpart to the new live/paper per-candle stream.

**Compatibility**: Very high. This work is already aligned.

---

## 3. Major Shifts Required

### 3.1 Mental Model Shift
- From: "Interesting things happen when strategies propose signals."
- To: "Every bar carries interesting state. Strategies are one (optional) consumer of that state."

### 3.2 Data Density & Volume
- Expect a large increase in diagnostic records.
- Requires decisions on sampling strategy (every 1m bar? every N bars? on significant moves only?).

### 3.3 Position State Becomes Hypothetical
- Many current A+B concepts assume real or simulated positions.
- In the new model we must decide how to handle "what the shadow would have wanted the exit to be on this bar" without an actual position existing.

### 3.4 Decoupling Diagnostic State from Trading Decisions
- This is both the biggest opportunity and one of the hardest cultural/technical shifts.

---

## 4. Open Questions for Discussion

1. What is the minimal viable definition of a "per-candle event" for the first version of this model? (Which fields are mandatory on day one?)

2. How frequently do we actually need to compute full state? (Every 1m bar in live? Every 5m? Only on higher-timeframe closes?)

3. Do we still want any signal-gated diagnostic paths at all, or do we move entirely to the continuous stream?

4. How do we handle the transition period where both models may need to coexist?

5. What does "good" A+B data look like under the new model? (Do the original `exit_diagnostics_a` and `conviction_filter_b` event types survive, get generalized, or get retired?)

---

**Next Steps (Suggested)**

- Iterate on this document until the high-level contrast is clear.
- Produce the companion "Sacred vs Disposable Inventory" document.
- Define a minimal per-candle record schema.
- Identify the smallest possible slice of the codebase we could stand up as a proof-of-concept for the new model.

---

*Document created 2026-05-31 as part of the post-spike pivot exploration. Expected to evolve significantly through discussion.*