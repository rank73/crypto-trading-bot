# Paper & Live Trading Integration Roadmap

> **New session?** Recommended reading order:  
> 1. `tasks/paper-live-integration-todo.md`  
> 2. `docs/paper-live-phase0-status.md`  
> 3. This file (especially the Grok-Native Execution Protocol section)

**Date**: 2026-05-27  
**Status**: Proposed  
**Context**: After extensive backtester development and validation (May 2026 campaign)

---

## Executive Summary

The project currently has two largely separate systems:

1. **Advanced Research & Validation Platform** (`vectorized_backtester.py` + `execution_helpers.py` + regime-aware helpers)
   - Highly tuned regime detection (HMM)
   - Regime-adaptive strategies and parameters
   - Full Kelly sizing with regime multipliers
   - Advanced filtering (SMC Phase 3, blacklist/penalty, regime confidence)
   - Rich observability (entry context, rejection logging, per-regime analytics)

2. **Live/Paper Execution Platform** (`TradeEngine` → `SignalProcessor` → `StrategyManager` → older strategies → `ExecutionEngine`)
   - Basic connector abstraction (good MockConnector for paper)
   - Reasonable orchestration, persistence, risk, and execution scaffolding
   - Only light regime awareness (older `detect_regime`, basic cooldowns)
   - Does **not** use most of the advanced logic developed and validated in the backtester

**The good news**: There is solid, production-oriented scaffolding for paper and live trading.  
**The reality**: The sophisticated, heavily validated intelligence lives almost entirely in the backtester path and is not yet available for paper/live use.

**Important Constraint (2026-05-28)**: All work described in this roadmap starts from the current defensive production baseline documented in [PRODUCTION.md](../PRODUCTION.md). The SMC Phase 3 filters and hard `regime_strategy_blacklist` (stochastic disabled in `bear_chop` and `low_vol_ranging`) are considered the default posture. Any proposal to relax them during or after integration must follow the exact process defined in PRODUCTION.md (full rich multi-window validation + governance updates).

This roadmap outlines what it would take to close the gap responsibly.

---

## Current State Assessment

### What Already Works Well for Paper/Live

- **Connector Layer**: `MockConnector` (paper) and `BinanceConnector` (live) abstraction is clean. MockConnector pulls real public data — a strong foundation.
- **Core Orchestration**: `TradeEngine`, `ExecutionEngine`, `SignalProcessor`, `PositionManager`, `Persistence`, `OrderTracker` form a reasonable live loop.
- **StrategyManager**: Already has hooks for regime detection and weighted signal aggregation.
- **Risk & Position Management**: Basic but functional `RiskManager` + position models.
- **MODE Routing**: `main.py` cleanly routes `paper` vs `live` vs `test`.
- **Some Regime Awareness**: Limited use of regime concepts already exists in the live path.

### Major Gaps (The Real Work)

| Area                          | Backtester (Advanced)                          | Live/Paper (Current)                     | Effort |
|-------------------------------|------------------------------------------------|------------------------------------------|--------|
| Regime Detection              | Full HMM + `regime_utils` + adaptive params   | Light older `detect_regime`             | High |
| Strategy System               | Vectorized + regime-adaptive                   | Older individual strategy classes       | High |
| Signal Filtering              | Full SMC, blacklist/penalty, regime confidence | Partial / basic                         | High |
| Position Sizing               | Regime-aware Kelly + floor + safety rails     | Basic RiskManager sizing                | High |
| Exits                         | Regime-aware SL/TP/ATR/trailing + SMC         | Basic in RiskManager                    | Medium-High |
| Observability                 | Extremely rich (rejections, entry context, per-regime) | Basic logging + PerformanceTracker   | High |
| Live Regime Inference         | Batch-oriented                               | Not designed for continuous HMM         | Medium-High |

The advanced logic in `execution_helpers.py`, `strategies/helpers/`, and `vectorized_backtester.py` is **almost entirely unused** in the live execution path.

---

## Phased Integration Roadmap

**2026-06 update (Inc 2 Closed / Inc 3 Started / Inc 3 Complete — no-keys scope)**: Inc 2 (live hardening + sacred parallel + monitoring, testnet-first) gate closed (paper verification + bounded testnet launch with parallel sacred in safe sim; see handover Entry 019 + INC2_PAPER_VERIFICATION_EVIDENCE.md). Inc 3 (full docs + deprecation + "flip the switch" evidence package) complete in paper + public testnet sim scope (per plan.md Inc 3 bullets; see handover Entry 020 + INC2_EVIDENCE Inc3 append + todo Phase 5 closed note).
- Phases 0-3 of the Architectural Unification campaign (factory/modern_runners_rich preset, per-candle forwarding + native richer birth in runners, engine/SM wiring, exec/risk helpers parity activation + adapter/obs enrichment for native `refinement_reasons`/`has_native_richer_tags`, deprecation notes) complete and verified (mechanism wired, no sacred regression).
- Phase 4 Paper Validation Program complete: three-ways on 2026-05-01..06-06 (sacred max_volume 26t -154.29 34.6% exact prior match / no regression; richer ~30t with soft IL + exec effects; paper richer collection arm with full stack + parity ON; p4_enriched artifacts + slices + reports; N-parity + governance PASS; 400-step richer+parity clean). Artifacts in tests/logs/p4_* + logs/paper_rich/. User: no further validation required.
- Inc 3 deliverables: all living artifacts (handover 020, evidence memo, NEW, todo, roadmap, PRODUCTION) updated with full Inc 1/2 results + exact commands; "flip the switch" sections expanded (richer yaml eligible for live with modern native stack; sacred max_volume + legacy_baseline always independent/parallel/required); reinforcement of "for richer: native runner + IL + exec parity is primary; Shadow/parity_il = obs/diag only (legacy only for sacred)" in yamls + collection script + main banners; final three-way (p4 harness sacred 26t exact + richer effects) + live (public testnet proxy /tmp/real_testnet_launch.py + 1879 richer jsonl sample) + sacred parallel stats; minor wiring audit clean (ctx/connector exercised in public sims).
- **Flip the switch (expanded)**: Same richer yaml (paper_richer_iter1 + successors) now drives unified modern (native runners for refinement_reasons/has_native... + IL + exec parity) from bt → paper (main --config or collection) → live (testnet-first with guard + parallel sacred mandatory). Sacred volume baseline (max_volume.yaml + legacy_baseline, parity OFF) = independent/parallel only for continuous comparison. Deprecation complete for richer (overlays obs/diag only).
- **Directly next per plan (awaiting user)**: User-directed authenticated small testnet (with real keys + live parallel sacred volume baseline + fresh monitoring/evidence) or full Inc 3/Phase 5 close + production eligibility for richer yamls on current package. No real keys yet per clarification ("we shant be doing real keys yet as that is for live trading and it can wait"). All paper + public sim complete. Follow AGENTS (plan mode for arch, verification, sync, sacred baseline, todo/handover updates). See plan.md, todo Phase 5, handover 020, INC2_EVIDENCE, NEW prompt, PRODUCTION flip section.

See `tasks/paper-live-integration-todo.md` (unification campaign + dedicated Phase 4 complete + Phase 5 sections + commands) and `docs/handover/INTEGRATION_LIVE_PAPER_PARITY_2026-06.md` (latest entries + full artifacts + Phase 5 definition) for current state and pickup. Updated NEW prompt provides crisp onboarding for new sessions.

Per session plan.md (Phase 3 verification) + todo/roadmap:
- Side-by-side three-ways (sacred max_volume baseline vs richer + parity ON vs bt ref) on 2026-05-01..06-06 (or similar rich-coverage window).
- 60/90d harness --export-csv + detailed_export + invariants.
- /analyze-export slices (regime x strat x has_native_richer_tags x execution_helpers_applied x size/SL/WR/PnL); focus trouble cells.
- Harness + invariants + sacred controls (diffs identical on vol arm).
- Explicit report + artifact updates.
- Use /backtest + /analyze-export skills.

See todo.md for prepared commands/checklist. Prep complete; execution per direction (user previously noted no further validation).

See handover for Phase 3 details. Campaign status: Phase 4 current gate.

### Phase 0: Foundation & Visibility (1–2 weeks)

**Goal**: Make the gap visible and create safe integration points.

**Grok Execution Notes** (added 2026-05-28):
- This phase should begin with `enter_plan_mode` due to multiple architectural and observability decisions.
- Use `/backtest` and `/analyze-export` skills as the primary tools for establishing comparable rich artifacts.
- All work must respect the current [PRODUCTION.md](../PRODUCTION.md) baseline.

- Create `PRODUCTION.md` (already done) documenting current recommended defensive baseline.
- Add rich logging hooks into the live path (even if using simpler logic initially) so paper trading produces comparable artifacts to backtester exports. Target parity with the rich export format used by the vectorized backtester (including entry context fields where feasible).
- Audit `MockConnector` fidelity (slippage, partial fills, latency simulation).
- Create a "shadow mode" where the advanced backtester logic can run in parallel on live data feeds without executing (for validation). Begin with regime output + basic rejection-style logging.

**Deliverables**:
- Comparable observability between paper and backtester runs (rich JSON/CSV artifacts that can be fed into `/analyze-export`).
- Clear gap analysis document (this roadmap can evolve into it).
- Initial use of project skills and native task tracking for the integration effort.

**Success Criteria (Grok-aligned)**:
- Paper trading runs can produce artifacts that pass basic `/analyze-export` style slicing (regime, signal confidence, basic entry context).
- All work to date has respected the invariants in `docs/backtester-invariants.md`.
- A native `todo_write` trail + human-readable tracking artifact exists for the phase.

### Phase 0 Status (as of 2026-05-28)

**What has actually been shipped:**

- New module `trading_bot/observability.py` created with a safe, non-fatal hook (`log_rich_paper_signals`) and a config gate helper.
- The hook is wired into `TradeEngine.run()` immediately after signals are generated and before any execution occurs (zero risk to order flow).
- Added `enable_rich_observability` flag to both `config.py` and `config.yaml`.
- Created `scripts/test_phase0_observability.py` — a robust test runner that can generate authentic rich artifacts even when full paper component construction is currently fragile.
- Fresh rich JSONL artifacts are now being produced under `logs/paper_rich/`.
- All work tracked in `tasks/paper-live-integration-todo.md` using both native `todo_write` and the human-readable file.
- The Grok-Native Execution Protocol section was added to this roadmap.

**Current limitations (honest assessment):**
- Full end-to-end limited paper runs are still blocked by pre-existing construction friction in `RiskManager`/`KellyPositionSizer` when used outside the normal `main.py` path.
- Regime information is currently best-effort (light `detect_regime` only; not yet automatically captured from `StrategyManager` in the hook).
- Artifacts are still relatively basic (no entry context, no rejection reasons, no advanced filter diagnostics yet).

This is exactly the intended minimal foundation for Phase 0. Real diagnostic power will come in follow-on increments.

### Phase 1: Regime Core Integration (3–5 weeks)

**Goal**: Bring the validated HMM regime system into the live signal generation path.

Key work:
- Integrate `regime_hmm.py` + `regime_utils.py` into `StrategyManager` or a new `RegimeAwareSignalProcessor`.
- Make live regime detection run continuously on streaming candles (with proper state management and stability safeguards).
- Wire regime output into `StrategyManager.aggregate_signals_with_weights` and cooldown logic (expanding what already exists lightly).
- Expose regime to `RiskManager` and `ExecutionEngine`.

**Risks**:
- HMM stability on live noisy data.
- Need for fallback / circuit breakers if regime detection becomes unreliable.

**Success Criteria (Grok-aligned)**:
- Live regime output is stable enough to be used in signal filtering and sizing decisions without frequent fallbacks.
- Side-by-side comparisons (using `/analyze-export` patterns) between backtester and live regime labels on the same data windows show acceptable alignment.
- All changes passed reviewer subagent audit against invariants before promotion.

### Phase 2: Advanced Execution & Risk Layer (4–6 weeks)

**Goal**: Make paper/live use the same high-quality execution logic validated in backtesting.

Key work:
- Refactor or create adapters so the live `ExecutionEngine` can use (or call into) the battle-tested functions from `execution_helpers.py`:
  - `calculate_kelly_position_size_with_sizer` (regime multipliers + floor)
  - `apply_regime_confidence_filter`
  - `filter_signals_by_regime_strategy_blacklist` (or the penalty version)
  - `apply_smc_filters` / `apply_smc_filtering`
  - `calculate_regime_aware_sl_tp_for_signal`
  - Safety rails, anti-martingale, entry context enrichment, etc.
- Decide on architecture: shared library vs duplication vs clean interface.

**Big Decision Point**:
Whether to evolve the existing `RiskManager`/`ExecutionEngine` or build a parallel "RegimeAwareExecutionEngine" that can be toggled.

**Grok Execution Requirement** (2026-05-28):
This is a high-stakes architectural decision. It **must** be preceded by a dedicated `enter_plan_mode` session. Strongly recommended subagent pattern: researcher/explore for gap analysis → multiple implementer options explored in isolated worktrees → reviewer subagents auditing each proposal against invariants, maintainability, and the current PRODUCTION.md baseline before any code is merged.

### Phase 3: Strategy & Signal Generation Parity (3–5 weeks, can overlap Phase 2)

Options (not mutually exclusive):
- **Adapter approach**: Keep current strategy classes but wrap them with regime-adaptive parameter injection and advanced filtering.
- **Vectorized live path**: Adapt pieces of `vectorized_runner.py` for live use (more complex, higher performance).
- **Hybrid**: Use the advanced regime + filtering layer on top of current strategies initially (fastest path to value).

**Grok Execution Notes** (2026-05-28):
- This phase has high risk of scope creep. Any work here should be preceded by a clear plan mode session that defines the exact scope and success criteria.
- Prefer the Hybrid approach initially unless there is a strong case otherwise.
- All changes must be validated with side-by-side rich artifact comparison using the project's observability tools.

### Phase 4: Paper Trading Validation Program (Ongoing, 4–8+ weeks)

This is critical and often underestimated.

- Run the full advanced stack in paper for an extended period (minimum 30–90 days recommended, covering different regimes).
- Build side-by-side comparison dashboards (advanced logic vs legacy logic on the same data feed).
- Replicate the rich rejection + entry context logging so you can debug "why didn't this signal fire?" the same way you do in backtests.
- Define clear success criteria before promoting anything to live (trade count, PnL, SL rate, max DD, regime behavior, etc.).

**Grok Execution Notes** (2026-05-28):
- This phase should use the full power of the new analysis skills (`/analyze-export`, `/ablation-study`) for ongoing diagnosis.
- Every significant validation window should produce updates to `tasks/lessons.md`.
- Strongly prefer structured subagent involvement (researcher for ongoing analysis + reviewer for interpretation) rather than solo long runs.

### Phase 5: Live Rollout (After strong paper validation)

- Start on testnet.
- Tight monitoring and kill switches.
- Gradual position sizing ramp.
- Continuous comparison against paper shadow mode.

**Grok Execution Notes** (2026-05-28):
- Live rollout should only begin after a formal plan mode session that defines exact go/no-go criteria.
- Every step (testnet → small live sizing → larger sizing) should be treated as its own small increment with verification.
- Subagent reviewer involvement is highly recommended before increasing real capital exposure.

---

## Rough Effort Estimate (Total)

- **Minimum viable paper with advanced logic**: 8–12 weeks (focused)
- **High-quality, well-tested, observable integration**: 4–6+ months

This is not a small "wire it up" task. The backtester has become a sophisticated research platform. Bringing that intelligence into a reliable live system is real engineering work.

---

## Risks & Recommendations

**High Risks**:
- Over-confidence from backtester results when moving to live (different data quality, execution, regime inference).
- Complexity explosion if the advanced logic is bolted on without clean architecture.
- Regime detection instability in live conditions.

**Strong Recommendations**:
1. Treat paper trading as the **primary validation environment**, not just "practice live."
2. Prioritize **observability parity** early — you will need the same diagnostic power in paper that you have in backtesting.
3. Consider building a **shadow / parallel execution mode** so you can run the advanced stack alongside a simpler one for direct comparison.
4. Do not relax the current defensive filters (SMC + hard blacklist) in production until you have strong evidence from paper that the new logic is at least as safe.

---

## Grok-Native Execution Protocol (2026-05-28 Update)

This section was added after the project adopted a Grok-native workflow (see `AGENTS.md`). The original phases and diagnosis remain valid. This protocol defines *how* the integration work should be executed going forward.

### Core Rules

- **Plan Mode Default**: Any phase or sub-task involving architectural decisions, non-trivial code changes, or high verification cost **must** begin with `enter_plan_mode`. Do not start implementation work until the plan is reviewed and approved.
- **Task Tracking**: Use the native `todo_write` tool as the primary mechanism during active work. Maintain a human-readable campaign artifact (e.g. `tasks/paper-live-integration-todo.md` or updates to this document) for long-term visibility.
- **Verification Culture**: Every significant change that ports or adapts logic from `vectorized_backtester.py`, `execution_helpers.py`, or the advanced regime/sizing/filtering layers **must** be validated against [docs/backtester-invariants.md](./backtester-invariants.md). Use the project's standard rich 60d/90d verification protocol with `--export-csv` + `backtest_detailed_export: true`.
- **Skills as Default Tools**: Prefer the project skills for repetitive expensive work:
  - `/backtest` for standardized rich verification runs.
  - `/analyze-export` for diagnosis and slicing of rich artifacts.
  - `/ablation-study` when comparing baseline vs variant behavior during integration experiments.
- **Subagent Patterns**: For non-trivial work, use structured subagent flows (researcher/explore → implementer in worktree → reviewer) by default. This is especially important when touching execution, regime, or risk logic.
- **Production Baseline Constraint**: All integration work starts from the defensive configuration documented in [PRODUCTION.md](../PRODUCTION.md). Do not relax SMC Phase 3 filters or the hard `regime_strategy_blacklist` without following the exact process defined in that document (full rich multi-window validation + governance updates).

- **Phase Success Criteria**: Each phase should define clear, measurable exit criteria. These should reference the backtester invariants, the Tier 1/Tier 2 gates from prior frequency work (trade count, SL rate, PnL quality, position sizing integrity), and observable parity with backtester artifacts. Use `/analyze-export` patterns to generate the supporting data.

### Memory & Lessons

Integration work will surface many new lessons (live vs backtest differences in regime inference, execution fidelity, observability gaps, etc.). These must be captured in:
- Native Grok memory tools for machine recall.
- `tasks/lessons.md` with crisp "Rule + Evidence" format for human narrative.

---

## Suggested First Concrete Steps (as of 2026-05-28)

The original list below has been partially superseded by actual work done.

**What has already been delivered:**
- Rich observability foundation (`trading_bot/observability.py` + hook in `TradeEngine`)
- `enable_rich_observability` config flag
- Robust test harness (`scripts/test_phase0_observability.py`)
- Ability to generate structured paper artifacts usable by the new analysis skills
- Honest status tracking in `tasks/paper-live-integration-todo.md`

**Recommended next concrete steps (small, high-leverage):**

1. Improve the observability hook to automatically capture the current regime from `StrategyManager` when available (instead of relying on the caller).
2. Use the improved test script + `/analyze-export` skill on real paper runs to produce the first meaningful gap diagnosis.
3. Decide on the next small increment after the current observability foundation (options: better regime data, first read-only shadow filter pass, or tackling one RiskManager construction issue to enable easier real runs).
4. Keep `tasks/paper-live-integration-todo.md` as the living task list for this effort.

The original older suggestions (MockConnector audit, early HMM spike, etc.) can still be relevant later but are lower priority until we have basic observability and diagnostic capability working reliably.

---

This is a substantial but very worthwhile project. The work done on the backtester is high quality. The opportunity now is to bring that quality into a real trading environment in a disciplined way, following the Grok-Native Execution Protocol defined above.

---

**Document maintained as a living reference.**  
For day-to-day task tracking, see `tasks/paper-live-integration-todo.md` (unification campaign + Phase 4 complete + Phase 5 Live Rollout section).  
For concise current-state + new-session pickup, see the refreshed `docs/NEW_INSTANCE_STARTUP_PROMPT.md` + `docs/handover/INTEGRATION_LIVE_PAPER_PARITY_2026-06.md` (latest entries).

**2026-06 Update — Architectural Unification Campaign (current active thread)**: This roadmap's "Phase 3: Strategy & Signal Generation Parity" and "Grok-Native Execution Protocol" have the major thread of full decoupling of the modern vectorized core (vectorized_runner + strategy_runners + IL + rich per-candle + regime_adaptive_params) from the backtester harness, followed by refashioning paper/live (for richer configs like paper_richer_iter1.yaml) to consume the same core natively via factory modern_runners_rich. Goal: retire legacy strategy classes + old overlays for richer work (keep exact legacy + max_volume.yaml 100% sacred as volume baseline only), stop clunky layers, enable original config-driven "flip the switch" (test → paper → live with identical richer intelligence).

Phases 0-3 (factory, forwarding/native birth, exec parity + deprecation notes): COMPLETE. Phase 4 (paper validation three-ways/harnesses/enriched slices): COMPLETE (sacred 26t exact no regression; richer effects; artifacts + reports). Phase 5 Live Rollout: NEXT (prep + all handover docs synced; implementation on direction). Process strictly follows Grok-Native protocol + detailed approved plan in session plan.md (plan mode per sub-phase, heavy three-way + harness + skills verification, sacred baseline, todo/handover sync, subagents).

See:
- `tasks/paper-live-integration-todo.md` (full unification section + Phase 4/5).
- `docs/handover/INTEGRATION_LIVE_PAPER_PARITY_2026-06.md` (detailed log + Entry 016 close).
- Refreshed NEW_INSTANCE_STARTUP_PROMPT.md (onboarding for new sessions).
- Approved session plan.md (sub-plans + Phase 5 definition).

This campaign is the long-term resolution to the "two systems" problem. Sacred volume baseline preserved; soft IL only; evidence-first. Phase 5 Live Rollout prep complete.