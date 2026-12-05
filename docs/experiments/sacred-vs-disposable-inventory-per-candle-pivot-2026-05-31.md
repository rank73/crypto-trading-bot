# Sacred vs Disposable Inventory – Per-Candle State Pivot (2026-05-31)

**Status**: Initial draft for discussion. Explicitly designed to be updated as decisions are made.  
**Purpose**: Create a clear, honest inventory of what we intend to protect versus what we are willing to change, refactor, or delete as we move to a per-candle / continuous state diagnostic model.  
**Tone**: Ruthless but respectful of sunk cost. No shoe-horning.

---

## 1. Guiding Principles (Agreed in Discussion)

- The vectorized backtester and its helpers were a valuable vehicle to reach our current understanding. They are "sacred to a point," not infinitely sacred.
- Recent signal-tied work (especially around A+B experiments, collection harnesses, and certain logging patterns) can be changed, deleted, or replaced if it does not serve the new model.
- We will not preserve complexity just because it was recently built.
- We **will** protect core reusable computation that enables dense state, regardless of where it currently lives.

---

## 2. Inventory Categories

### Category A: Strongly Protect (High Cost to Lose)

These are foundational capabilities we want to keep or evolve, even if the surrounding code changes.

| Item | Current Location | Why It Is Valuable | Notes / Risk if Lost |
|------|------------------|--------------------|----------------------|
| Canonical Batch 2 functions (`compute_batch2_exit_context`, `market_context`, `composite_conviction`) | `trading_bot/execution_helpers.py` | Single source of truth for rich context. Already used for both dense historical reference and shadow. | Extremely high. This is one of the best pieces of recent architecture. |
| `HMMRegimeDetector` + `predict_regime_per_candle` | `trading_bot/regime_hmm.py` | Produces dense, per-candle regime labels. Already works in backtester and shadow. | Very high. Core to any continuous state model. |
| Ability to generate dense historical reference data | `scripts/generate_batch2_reference.py` + related | Proves we can compute full state on bars, not just signals. | High. Becomes the direct counterpart to live per-candle streams. |
| ShadowRunner core computation methods (`_compute_*_context`) | `trading_bot/shadow.py` | Clean delegation layer over the canonical functions. | Medium-High. The delegation pattern is useful even if `tick()` evolves. |
| `ShadowRunner.tick()` independent observation path | `trading_bot/shadow.py` | Already demonstrates computing full state without requiring a real trading signal. | High. Closest existing artifact to the proposed model. |

### Category B: Protect with Caveats (Valuable but Not Untouchable)

We like these, but they can be modified or partially replaced.

| Item | Current Location | Value | Acceptable Changes |
|------|------------------|-------|--------------------|
| Vectorized backtester core | `trading_bot/vectorized_backtester.py` | Best place we have for rigorous, high-fidelity historical validation. | Can be forked, slimmed, or have large sections deprecated if they fight the new model. |
| Per-candle regime usage inside vectorized runners | `trading_bot/strategies/helpers/vectorized_runner.py` | Already does dense regime application. | Can be kept for backtesting while live/paper moves to a different pattern. |
| Rich entry context enrichment | `trading_bot/execution_helpers.py` + `shadow.py` | High quality prior-candle, momentum, volume features. | Keep the computation; the attachment points can change. |

### Category C: Reconsider / Likely to Change or Retire (Areas With More Friction)

These are the parts most tightly coupled to the old "signals are the primary event" model.

| Item | Current Location | Why It Is Tied to Old Model | Likely Fate |
|------|------------------|-----------------------------|-------------|
| A (Exit Diagnostics) implementation | `trading_bot/risk_manager.py` (inside `check_and_apply_exits`, `_create_exit_signal`) | Only fires on actual position exit checks. | Major rethink or parallel "continuous hypothetical exit" path. Original event type may be generalized or retired. |
| B (Conviction Filter) implementation | `trading_bot/strategy_manager.py` (post-cooldown block) | Operates on real filtered signals. | Conviction can become a continuous score. The "filter on real signals" logic may remain for trading but becomes secondary for diagnostics. |
| Fast thin replay collection loop | `scripts/run_paper_diagnostic_collection.py` (the `generate_all_signals` + `{}` positions loop) | Deliberately avoids full state and position management for speed. | Will need a new "per-candle observation" collection mode. Current fast path may be kept only for specific volume-focused tasks. |
| Primary observability hook call sites | `trading_bot/strategy_manager.py`, `engine.py`, `risk_manager.py` | Most rich logging is triggered by real signals or position events. | Needs evolution or a dedicated per-candle emission path. |
| Current A+B experiment event types (`exit_diagnostics_a`, `conviction_filter_b`) | Various (risk_manager, strategy_manager, experiment_logger) | Defined around discrete signal/position moments. | Likely to be generalized or replaced with continuous state equivalents. |
| Some recent "shadow on signal" enrichment patterns | `trading_bot/strategy_manager.py` (the conviction block) | Assumes a signal is present to enrich. | Can be kept for actual trading decisions while diagnostic stream runs separately. |
| Parts of the current max-visibility / diagnostic collection flags and overrides | Collection script + strategy_manager | Designed to increase signal volume inside the old model. | Many will become less relevant or need re-expression for the new model. |

### Category D: Infrastructure / Plumbing (Neutral – Change as Needed)

- `log_rich_paper_signals` signature and internal structure
- Various `_force_diagnostic_logging`, `_diagnostic_bypass_*` flags
- Experiment logger event types
- Specific collection script command-line options

These should be adapted to serve the new model rather than preserved in their current form.

---

## 3. Special Notes on "Sacred" Areas

### Vectorized Backtester + Helpers
- Acknowledged as the vehicle that got us to deep regime understanding, Batch 2 validation, and many lessons.
- Not treated as infinitely sacred.
- Acceptable to fork, heavily refactor, or deprecate large sections if they create drag on the per-candle model.
- The **computational capabilities** (dense regime, clean feature computation, rigorous backtesting harness) are more important than any specific file structure.

### Recent A+B Experiment Code (2026-05)
- This body of work (the paper_shadow_* flags, conviction filter logic, exit diagnostics in RiskManager, collection instrumentation) is explicitly in scope for change or deletion.
- We will not keep it alive through heroic integration if it doesn't fit the continuous state model.

---

## 4. Questions to Resolve Through Discussion

1. Which items in Category A are truly non-negotiable, and which could we live without if the cost of preservation becomes high?

2. For items in Category C, do we want a clean break (new code paths only) or a transition period with dual implementations?

3. How much of the existing rich paper_signals schema do we want to evolve versus start fresh with a "per-candle state" record format?

4. Are there any pieces currently in Category C that someone feels are more valuable than this table suggests?

5. What is our tolerance for temporarily having two parallel diagnostic systems while we explore the new model?

---

## 5. How to Use This Document

- Update categories as decisions are made during exploration.
- When someone proposes keeping or changing something, reference this table.
- Use it as input when we move from exploration into concrete planning (e.g., "We have decided to protect X, Y, Z and are willing to retire A, B, C").

---

*Created 2026-05-31 during the initial pivot exploration phase. Expected to be one of the primary living artifacts for this architectural shift.*

**Last major update**: Initial draft.