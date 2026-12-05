# Hand-off Brief: Per-Candle State Model Pivot – 2026-05-31

**Prepared for**: Fresh Grok instance (or human + Grok team)  
**Date of Session**: 2026-05-31  
**Prepared by**: Grok (primary track)  
**Purpose**: Provide a complete, self-contained briefing so a new instance can pick up the major strategic pivot to the Per-Candle / Continuous State Diagnostic Model without losing context or depth.

---

## 1. Session Context & Strategic Objective

After an extended period of data collection and analysis on Experiments A (Shadow Exit Diagnostics) and B (Conviction Filter), a clear pattern emerged: the existing **signal-gated** approach to generating diagnostic data has fundamental limitations.

The core problem:
- Rich diagnostic artifacts (Batch 2 context, conviction, exit proposals, etc.) were being generated almost exclusively when strategies proposed signals that survived the current gate stack.
- This produced sparse, heavily filtered, and surprisingly homogeneous data — even when deliberately targeting "high-signal" calendar windows.
- The original slim structured A+B events (`exit_diagnostics_a`, `conviction_filter_b`) are tightly coupled to real positions and real exits, which the fast historical replay collection method largely bypasses.

**The Pivot Decision**:
We are shifting the primary diagnostic model from **"interesting things happen at signal moments"** to **"every candle is a first-class diagnostic event"**.

Full shadow state (regime, market quality/conviction, expected moves, hypothetical long & short exit proposals, etc.) should be computed and recorded on a regular, dense basis — largely independent of whether any strategy actually fired a tradable signal.

This is now the **main focal point** of the work.

---

## 2. Key Events Leading to the Pivot

- 12k-step low-vol max-visibility run → healthy rich shadow volume, but very little diversity or slim A+B events.
- 9k-step Feb high-signal window (chosen based on strong reference data contrast) → more volume, but **no improvement** in diversity (sometimes worse).
- Root-cause filter analysis → Phase 3 SMC `market_structure` gate identified as a major homogenizer (99.3% rejection rate in one run), but not the only one.
- Short diagnostic spike (400 steps with targeted Phase 3 bypass) → Bypass worked perfectly (exactly 400 records carried the marker), but diversity still did not appear. In fact, the slice was even more low-vol skewed.
- Honest post-mortem: The upstream strategy proposals themselves (under current regime labeling + max-vis params) were the next bottleneck. Bypassing downstream gates was not sufficient.

These repeated negative results on the "improve the signal path" approach made the deeper methodological question unavoidable: **Is the signal-gated model itself the wrong primary unit of observation?**

---

## 3. Major Artifacts Created (This Pivot)

**New charter & exploration documents** (all in `docs/experiments/`):

- `per-candle-state-model-pivot-charter-2026-05-31.md` — Formal declaration that this is now the primary strategic direction.
- `per-candle-state-model-exploration-2026-05-31.md` — Detailed current vs proposed model contrast (component by component).
- `sacred-vs-disposable-inventory-per-candle-pivot-2026-05-31.md` — Explicit inventory of what to protect vs what can be changed/deleted (includes explicit permission to refactor or retire recent signal-tied A+B work).
- `per-candle-event-record-schema-draft-2026-05-31.md` — First concrete draft of what a minimal per-candle state record should contain.

**Updated**:
- `tasks/paper-live-integration-todo.md` — Major update with new top-level section declaring the pivot as the active primary workstream. Previous A+B slim-event focus marked as under re-evaluation.

**Git**:
- All four new documents + the todo update committed on 2026-05-31 (`c33e634`).
- The commit message explicitly frames this as a major pivot.

---

## 4. Core Decisions Captured

- The previous focus on generating volume of slim `exit_diagnostics_a` and `conviction_filter_b` events through historical replay is **deprioritized** pending re-design under the new model.
- Recent signal-tied instrumentation (A+B wiring in `strategy_manager.py` and `risk_manager.py`, certain collection patterns, parts of the observability assumptions) is **fair game** for change or deletion if it fights the new model.
- The high-value reusable computation (canonical Batch 2 functions, `HMMRegimeDetector.predict_regime_per_candle`, dense historical reference capability, `ShadowRunner.tick()` independent observation path) is considered **protected legacy** and should be evolved rather than discarded.
- The vectorized backtester and helpers are valuable history ("a method to get us to the position") but not infinitely sacred.

---

## 5. Current Open Questions (Highest Priority)

- What is the minimal viable definition of a "per-candle event" for the first version? (See schema draft for starting point.)
- How do we handle "hypothetical position state" on every bar (long and short shadow exit proposals without an actual open position)?
- Frequency: Every 1m bar in live? Every N bars? On higher-timeframe closes only?
- Do we still want any signal-gated diagnostic paths, or do we move entirely to the continuous stream?
- What does "good" A+B-style analysis look like under the new model? Do the original slim event types get generalized, replaced, or retired?
- Transition strategy: How long do we run dual systems vs a clean break?
- Storage and analysis implications of much denser data.

---

## 6. Recommended Next Steps (As of Hand-off)

**Short term (next sessions)**:
- Iterate on the three exploration documents (model map, inventory, schema) until there is clear shared understanding.
- Produce a minimal viable first implementation slice (e.g., emit per-candle records during a short historical replay or inside `ShadowRunner.tick()`).
- Build a simple consumer/analysis view (pandas or small script) that demonstrates the value of dense vs sparse data.

**Medium term**:
- Define the first real use cases for the new data (what specific diagnostic power do we gain?).
- Decide on storage format, sampling strategy, and naming.
- Begin planning the refactoring or replacement of the most signal-tied parts of the current A+B and collection machinery.

**Do not**:
- Default back to "run another long historical replay to get more shadow volume" without addressing the model change.
- Try to shoe-horn the old slim A+B event types into the new model without rethinking them.

---

## 7. How to Continue Effectively in a Fresh Instance

**Read these documents first (in this order)**:

1. `per-candle-state-model-pivot-charter-2026-05-31.md` (the formal declaration)
2. `per-candle-state-model-exploration-2026-05-31.md` (the model contrast)
3. `sacred-vs-disposable-inventory-per-candle-pivot-2026-05-31.md` (what we protect vs what we can kill)
4. `per-candle-event-record-schema-draft-2026-05-31.md` (concrete starting point for the record)
5. The updated section in `tasks/paper-live-integration-todo.md` (the living campaign record)

6. Review the earlier A+B work only as historical context (the 9k/12k runs, root-cause memo, spike results) — do not treat the old goals as still primary.

**Clarify with the user**:
- Current appetite for depth vs speed on the exploration phase.
- Whether they want a narrow first implementation spike soon, or more discussion first.
- Any specific constraints on what must be preserved (beyond what is already in the inventory).

---

## Tone & Posture Guidance for Next Instance

The user has just completed a long diagnostic journey that produced repeated high-quality negative results, leading to an honest and significant strategic pivot. They are in a reflective but decisive mode.

**Best posture**:
- Direct, structured, and precise (user values clear categorization).
- Collaborative on surfacing assumptions and trade-offs.
- Action-oriented on turning exploration into concrete next steps.
- Willing to be ruthless with recent code when it no longer serves the goal.

**Avoid**:
- Trying to rescue or incrementally improve the old slim A+B event collection approach without explicit direction.
- Over-attachment to the recent A+B instrumentation just because it was built recently.
- Suggesting "let's just run more data" as the default next move.

---

**End of Hand-off Brief**

This document + the four core pivot artifacts should allow a fresh instance to operate at the current level of understanding without having to reconstruct the reasoning from scattered messages.

The pivot is real. The direction is now the Per-Candle Continuous State model. Everything else is either supporting exploration or legacy to be evaluated against the new north star.