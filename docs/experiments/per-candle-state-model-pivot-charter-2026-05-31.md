# Per-Candle State Model Pivot Charter (2026-05-31)

**Status**: **Active – Primary Strategic Direction**  
**Date Declared**: 2026-05-31  
**Owner**: Primary track (with user direction)  
**Supersedes**: Previous focus on slim structured A+B events (`exit_diagnostics_a`, `conviction_filter_b`) via signal-gated collection.

---

## 1. Declaration

Effective immediately, the main focal point of diagnostic and integration work is shifting to a **Per-Candle / Continuous State Diagnostic Model**.

The core idea:
> Every candle (or every bar in a processing window) is treated as a first-class diagnostic event. Full shadow state (regime, market quality / conviction, expected moves, hypothetical exit proposals, etc.) is computed and recorded on a regular, dense basis — independent of whether any strategy actually generated a tradable signal.

This replaces the previous primary approach of generating diagnostic richness only at the moments when strategies propose signals that survive the current gate stack.

---

## 2. Rationale (Why This Pivot Now)

After multiple major data collection and analysis cycles (12k low-vol, 9k high-signal Feb, root-cause filter analysis, Phase 3 SMC bypass spike), consistent patterns emerged:

- The current signal-gated approach produces sparse, heavily filtered diagnostic data.
- Even deliberate attempts to increase signal volume and bypass major filters (e.g., Phase 3 market_structure) did not produce the expected diversity in shadow diagnostics.
- The original slim A+B structured events (`exit_diagnostics_a`, `conviction_filter_b`) are fundamentally tied to real positions and exits, which the thin historical replay collection method does not exercise.
- Dense historical reference data already exists and demonstrates the value of bar-level Batch 2 computation. The live/paper collection path has remained misaligned with that density.

The conclusion: continuing to optimize within the old "wait for interesting signals" model has sharply diminishing returns for the learning goals of the A+B program.

---

## 3. Scope of the Pivot

This is a **significant architectural and methodological shift**, not an incremental improvement.

It explicitly includes permission (and expectation) to:
- Re-think or retire recent signal-tied instrumentation (including large parts of the current A+B experiment wiring).
- Modify or deprecate sections of the collection harness and observability patterns.
- Treat the vectorized backtester and helpers as valuable historical vehicles rather than sacred code.
- Delete or heavily refactor recent work if it creates drag on the new model.

The canonical reusable computation (Batch 2 functions, HMM per-candle regime detection, dense reference generation capability, ShadowRunner independent observation logic) is considered high-value legacy and should be protected and evolved.

---

## 4. Current Primary Artifacts (Exploration Phase)

The following documents form the current foundation for this pivot:

- `per-candle-state-model-exploration-2026-05-31.md` — Current vs Proposed model contrast.
- `sacred-vs-disposable-inventory-per-candle-pivot-2026-05-31.md` — Explicit inventory of what to protect vs what can change.
- `per-candle-event-record-schema-draft-2026-05-31.md` — First draft of the minimal per-candle state record.
- This charter document.

These are living exploration documents. They will be iterated on heavily before any major implementation begins.

---

## 5. Immediate Posture

- All new diagnostic collection and analysis work should be evaluated against whether it advances the per-candle state model.
- The previous A+B experiment implementation (paper_shadow_exit_diagnostics / conviction_filter) is now under re-evaluation. It may be generalized, partially retained for actual trading decisions, or largely retired in favor of continuous state equivalents.
- The fast thin historical replay collection mode remains useful for certain volume tasks but is no longer the default path for high-quality A+B-style diagnostics.
- `enter_plan_mode` will be used for any non-trivial implementation work once the exploration phase matures.

---

## 6. Governance

- This charter can only be superseded by an explicit new declaration (in a subsequent charter document or major todo update).
- Major implementation work on the new model requires a dedicated plan (via `enter_plan_mode`).
- The `tasks/paper-live-integration-todo.md` file will be updated to reflect this as the primary active workstream.

---

**Declared**: 2026-05-31  
**Signed off by direction of user** (primary track executing)

This pivot is now the main focal point. All relevant documentation, planning, and future work will be aligned to it.