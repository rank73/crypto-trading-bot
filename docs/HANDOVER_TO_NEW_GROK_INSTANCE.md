# Handover to a Fresh Grok Instance (Tight)

**Date**: June 2026 (updated for current campaign)  
**Project**: Crypto Trading Bot – Volume-First + Soft Empirical IL + Architectural Unification (Paper/Live Parity)

**SUPERSEDED / HISTORICAL NOTE**: The "Two Active Threads" (probability IL layer + PnL Magnification) and references to STRATEGY_REFINEMENT_WORKTREE_PLAN.md describe an earlier phase. The active campaign is now **Architectural Unification / Retire Legacy for Richer Work** (decoupling modern vectorized core for seamless richer configs test→paper→live; Phase 4 paper validation complete; Phase 5 Live Rollout next). 

**Current onboarding for new sessions**:
1. Read the refreshed `docs/NEW_INSTANCE_STARTUP_PROMPT.md` (primary crisp current-state + Phase status + commands + pickup instructions).
2. `tasks/paper-live-integration-todo.md` (living campaign artifact + unification section + Phase 4/5).
3. `docs/handover/INTEGRATION_LIVE_PAPER_PARITY_2026-06.md` (detailed log, latest Entry 016 for p4 close + Phase 5 prep).
4. `docs/paper-live-integration-roadmap.md` (status + unification thread).

This file kept for historical thread context only. All active work follows the docs above + AGENTS.md + PRODUCTION.md (volume sacred, soft IL only).

---

**Original (historical) content below** (for reference; the "Two Active Threads" framing has been superseded by the unification campaign):

**Date (original)**: June 2026  
**Project (original)**: Crypto Trading Bot – Volume-First + Soft Empirical IL / Probability Layer + Positive PnL Magnification

This is a minimal package. A new instance gets its real state from the pasted prompt + live files.

## Bootstrap (Do This First)
1. Paste the **entire contents** of `docs/NEW_INSTANCE_STARTUP_PROMPT.md`.
2. Give it `docs/AGENT_TEAM_DESIGN.md` and `docs/METHODOLOGY_STRATEGY_IMPROVEMENT.md`.
3. Point it to `STRATEGY_REFINEMENT_WORKTREE_PLAN.md`, latest file in `docs/handover/`, and this file.

## Two Active Threads
There are now two parallel threads. Both follow the core philosophy but use different process intensity.

**Thread 1: Self-referential probability / empirical IL layer**  
P(success) from volume baseline outcomes + rich features. Soft application (size_mult, dyn/table_rich, refinements like mtf:counter_bias_20c_soft, has_ref) on low-P trouble cells (e.g. stoch/stochrsi in poor + bad regimes).  
Always compare to independent `max_volume.yaml`. Require calibration on OOS data + retention ≥93% + explicit trouble-cell slices before promotion. Use heavier process (PLAN updates, skills, Guardian on philosophy questions).

**Thread 2: Positive PnL Magnification (StochRSI is the first pilot)**  
For naturally resilient strategies. Dual levers: (a) selective soft size increases on higher-conviction/favorable setups, (b) light increases in successful trade count.  
Accept modestly higher SL or drawdown **only while net PnL stays positive and is growing**. Use the lighter 5-section format for experiments: Hypothesis → Test Design → Results (successful trade volume & net PnL) → Overfitting note → Decision & Lessons.  
Always compare to plain `max_volume.yaml`. 5-year data for natural behavior; recent high-attach windows for IL visibility.

Advance **both** threads. Use heavier process for Thread 1; lighter format for Thread 2.

## Core Philosophy (Memorize)
- Volume baseline (`max_volume.yaml`) is sacred and independent — always runnable side-by-side.
- IL is 100% soft/advisory only (multipliers, reasons, tags, dyn allocation). No hard gates without soft A/B proof + slices.
- Rich state is intelligence for selection and management, never a pre-trade bouncer.
- Evidence first + OOS discipline. Every material claim needs fresh volume baseline comparison + calibration where P is involved.
- Full audit. Every trade carries its reasons and multipliers.

## How to Operate
- `todo_write` as the live task bus.
- `enter_plan_mode` for significant campaigns or architecture.
- Use the three project skills for verifies and diagnosis.
- For Thread 1: full slices + PLAN updates + Guardian on philosophy risks.
- For Thread 2: lighter 5-section logs + short decision records.
- Invoke Philosophy Guardian only on real risks (hard gates, volume baseline damage, P promotion without calibration + retention).

## Initial Directive (Give This After the Reads)
"Read METHODOLOGY_STRATEGY_IMPROVEMENT.md, the pasted startup prompt, the current PLAN, and the latest 180d bells-vs-plain enriched artifacts.

Produce: (1) Crisp assessment of both threads (Thread 1: retention, calibration/OOS status, gaps; Thread 2: StochRSI pilot results on successful trade volume & net PnL). (2) Immediate response to any open Guardian items. (3) Proposed short 2–4 week campaign (use plan mode) that advances both threads.

Maintain volume sacred + IL soft. Use lighter process for magnification work. Drive measurable progress on the volume of successful trades via soft means."

## Success Looks Like
- Measurable advance on both threads with clean evidence (retention numbers, PnL deltas on successful trades, calibration, overfitting notes).
- Never introduces hard gates without soft A/B proof.
- Uses todo_write, plan mode, and skills appropriately.
- No philosophy regression.

## Recent Snapshot (as of last update)
- Thread 1: 93.5–96.6% retention on recent 60d/180d bells-vs-plain using post-iter1 tables + refinements. Conservative sizing on low-P stoch bad+poor. See PLAN for artifacts and table dirs.
- Thread 2: StochRSI Positive PnL Magnification pilot. Used 2024 full as multi-regime anchor + 180d for IL visibility. Demonstrated PnL uplift via selective size on favorable winning setups. See the pilot's 5-section log in the PLAN.

Keep the philosophy front and center: volume sacred, IL 100% soft/advisory, evidence first, lighter process where it fits the work.
## 2026-06-14 git+per-cell (user "you can always use git history")
Harness+enrich+analyzer driven (117t PnL+181; custom enriched; phaseC_custom_20260614 report). Runners: stoch high_vol wild custom (local prior p25 data + rap 0.76 tag), macd chop boost guard, tail clean. Rap sym+comments (511cf83 + enriched mq=0.5/-0.00178 etc) in ensemble. See paper-live todo for tables/deltas (bear_chop macd d_pnl+10 good reach; high_vol stoch still no hasr on 10t). Low_vol strong. All per rigorous original method.

