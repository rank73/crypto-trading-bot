# Per-Candle ShadowRunner + StrategyManager Integration — Solidity Audit (2026-05-31)

**Auditor**: Grok (primary track, post user directive)  
**Date**: 2026-05-31  
**Scope**: End-to-end path from ShadowRunner emission through to strategy consumption and RiskManager awareness. Focus on gaps, silent failures, inconsistency, and readiness for brutal long-horizon frequency stress testing.

**Status**: Diagnosis complete. No code changes made yet. This is the factual baseline before defining "Extremely Solid" criteria.

---

## 1. Executive Summary

**Emission side (ShadowRunner)**: Strong. Defensive, rich, dual-path (legacy shadow + clean `candle_state`), exposes `latest_candle_state / latest_regime / latest_market_quality` for consumption. All work inside broad try/except. Zero side effects on real loop. Good.

**Forwarding wiring**: Functional and clean.
- TradeEngine captures `fresh_per_candle_context` from ShadowRunner on every cycle.
- Passes it through SignalProcessor → StrategyManager.generate_all_signals (and single-strategy path).
- Also exposed via `TradeEngine.get_latest_per_candle_state()`.

**Consumption side**: Uneven and not yet "solid".
- **StateNativeCore + StateNativeRanging**: First-principles designs. Treat `per_candle_context` as the primary driver (hard gates on `market_quality_score`, regime whitelist, hypothetical RR, plus trajectory/quality components). Best current citizens.
- **Legacy strategies** (MA, RSI, MACD, Stochastic, StochRSI): Partial bolted-on suppression logic. Veto on low mq / bad regime / weak hyp RR, plus some confidence scaling. Inconsistent depth and thresholds. Defensive (swallow exceptions), but feel like patches.
- **RiskManager**: Light awareness only (drift logging, hypothetical RR surfacing, one flag-gated soft-nudge path using hypotheticals for non-widening trailing adjustments). Plus a reusable `should_exit_on_state_degradation` helper. No hard coupling.
- **Portfolio/decision_engine.py**: Some edge-budget / scaling logic using mq.

**Overall Assessment**:
- The **plumbing works**. Rich state is available on every bar when ShadowRunner is enabled.
- The **integration is not solid yet**. Consumption is inconsistent, contracts are implicit, legacy patches exist alongside proper state-native components, and there is no shared schema or health metric.
- This is exactly the right moment to harden it before investing in 6-12 month frequency characterization. Otherwise the long-horizon results will be noisy and hard to interpret.

**Recommendation**: Do not run the big stress test matrix until the criteria in Section 4 are met (or explicitly waived with rationale).

---

## 2. Detailed Path Audit

### 2.1 Emission (ShadowRunner — trading_bot/shadow.py)

**Strengths**:
- `_emit_candle_state_record` computes true hypothetical long + short exits on every tick using the canonical Batch 2 helpers.
- Emits clean `event_type: "candle_state"` records via the existing observability hook (source="shadow_candle_state").
- Simultaneously populates `self.latest_candle_state`, `latest_regime`, `latest_market_quality`.
- Re-uses every rich context already computed (entry, rejections, sizing, exit, market, conviction).
- Fully defensive; never fatal.

**Weaknesses / Observations**:
- `regime` in the candle_state can be "unknown" or come from a minimal inline `_map_hmm_label_to_regime` (4-regime mapping). This is acceptable for shadow but must be consistent with whatever the strategies see.
- No explicit "state_health" or "computation_success" flag on the record (consumers must inspect fields).
- Two emission paths coexist (legacy "shadow" dummy signals + pure candle_state). Transition is acknowledged in comments but not yet governed by a single flag.

### 2.2 Forwarding (Engine → SignalProcessor → StrategyManager)

**TradeEngine (engine.py)**:
- On each loop: if ShadowRunner exists, captures `fresh_per_candle_context = getattr(shadow_runner, "latest_candle_state", None)`.
- Passes it to `signal_processor.get_strategy_signals(per_candle_context=...)`.
- Also stores on `self.latest_per_candle_state` and exposes `get_latest_per_candle_state()`.
- Passes the same context into portfolio decision engine when present.

**SignalProcessor**:
- Clean forwarding. Single-strategy and StrategyManager paths both thread the context through.

**StrategyManager**:
- `generate_all_signals(..., per_candle_context=None)` accepts it.
- Debug-logs receipt of mq + regime when present.
- Threads it down to every `strategy.generate_signals(..., per_candle_context=per_candle_context)`.
- Has `get_latest_per_candle_state()` that delegates to attached ShadowRunner.
- Legacy Experiment B conviction filter code is explicitly marked "LEGACY / DEPRECATED for per-candle model" (good).

**Verdict**: The plumbing is reliable when ShadowRunner is active. The main risk is consumers receiving `None` or partial dicts and handling them inconsistently.

### 2.3 Consumption

#### State-Native Components (Best Current Practice)

**StateNativeCore**:
- Hard gates: `mq >= effective_min_conviction`, regime in favorable whitelist (avoids bear_chop/low_vol_ranging by default), hyp RR on proposed side >= threshold.
- Uses trajectory (rolling mq history → slope, improving/deteriorating), quality_components weighting, regime-specific sub-logic.
- Only produces signals when the *state itself* is favorable.
- Defensive on missing context (returns []).

**StateNativeRanging**:
- Complementary specialist for "good ranging" regimes.
- More lenient on raw conviction if liquidity/low-vol components are strong.
- Same primary-driver philosophy.

**Assessment**: These are the only components designed for the continuous model. They should be the reference implementation.

#### Legacy Strategies (Partial / Bolted-On)

Example from RSI (similar pattern in MA, MACD, Stoch, StochRSI):
- Inside the vectorized result loop: `if per_candle_context: ...`
- Hard vetoes on `mq < 0.47`, bad regime + weak hyp RR, weak hyp RR alone.
- Softer confidence scaling when keeping.
- All inside `try/except: pass` (never breaks signal gen).

**Problems**:
- Thresholds and logic differ across the five legacy strategies (no shared helper or contract).
- They still run their full traditional indicator logic first, then apply state as a late filter. This is the opposite philosophy of StateNativeCore.
- Easy for future changes in the legacy strategies to accidentally weaken or bypass the state checks.
- When both legacy + StateNative* are loaded in the same manager (current default in replay), the system is effectively running two different state philosophies in parallel.

#### RiskManager

- Light, read-only awareness on every `check_risk` tick when state is present.
- Logs drift between real SL/TP and current hypothetical levels.
- Surfaces hypothetical RR.
- One real (minimal, safe) consumption path: `PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK` flag → `_apply_hypothetical_soft_risk_nudge` (only tightens trailing, never increases risk, conservative step limits).
- Reusable helper `should_exit_on_state_degradation(current_state, entry_state, threshold=0.12)` — good design, used by simulator today.
- Legacy Experiment A wiring still present and marked as such.

**Assessment**: Appropriate caution. The soft-risk path is the first real "action" taken from dense state. Should be documented as the canonical minimal example.

#### Other

- Portfolio/decision_engine.py has some mq-based edge budgeting and scaling. Early but directionally consistent.

---

## 3. Concrete Gaps (Ranked by Risk to Long-Horizon Characterization)

1. **No shared contract / schema for candle_state** — field presence, "unknown" regime semantics, NaN/None handling, units for RR/ATR/etc. Consumers each improvise.
2. **Inconsistent legacy consumption** — different thresholds, different depth, bolted-on after traditional logic. Makes it impossible to say "the per-candle model produced X trades" when half the signals may have come from patched legacy paths.
3. **No state health / presence metric** emitted on every bar. Hard to quantify "what fraction of the 6-month window actually had usable dense state?"
4. **Dual philosophies running together** (legacy + StateNative) without clear governance or isolation. Results will be ambiguous.
5. **Legacy A+B slim-event wiring** still in the code and config (marked legacy but not yet retired or isolated). Diagnostic noise.
6. **Error paths** in consumption mostly swallow silently or log at debug. Hard to debug "why did we get zero signals on this bar?" during long replays.
7. **Replay vs live paper parity** on per-candle consumption not yet demonstrated on identical windows (the replay tool is excellent, but we have not yet used it to certify the integrated path).

---

## 4. Proposed "Extremely Solid" Criteria (Draft — to be finalized before any code)

Before running the big stress matrix, the following should be true (or explicitly waived):

- [ ] Single source-of-truth schema document for candle_state exists and is referenced from ShadowRunner, historical generator, and all consumers.
- [ ] All consumption of per_candle_context goes through one small shared helper (or the StateNative* classes themselves) so thresholds and fallback behavior are identical.
- [ ] Legacy strategies' per-candle blocks are either removed (preferred for the frequency campaign) or reduced to a one-line call to the shared helper with a clear "transitional" comment.
- [ ] When ShadowRunner is enabled, ≥95% of bars in a replay produce a candle_state with non-None `market_quality_score`, `regime != "unknown"`, and both hypothetical sides present (or the % is explicitly reported per run).
- [ ] Every decision that used or ignored per_candle_context is visible at INFO or WARNING level in the replay/paper logs (strategy, bar timestamp or index, reason).
- [ ] Pure state-native manager (`_build_state_native_manager`) and mixed manager produce comparable artifacts on the same window (for A/B in the frequency campaign).
- [ ] RiskManager soft-risk path (when flag enabled) is documented as the canonical first "action from state" and has a one-paragraph contract in the code.
- [ ] A 1-month smoke test via the replay tool with `--run-strategies --simulate-trades` on a known window passes with zero unhandled exceptions in state consumption paths.

These criteria will be finalized (and possibly tightened) in the next step before any implementation work.

---

## 5. Data & Tooling Notes (Supporting Diagnosis 1.2)

- 1m parquet covers 2020-01-01 to 2026-04-30 (3.3M rows). Sufficient.
- per_candle_replay.py already has the right knobs (`--start/--end`, `--sample-every`, `--run-strategies`, `--simulate-trades`, `--state-native-mode` / pure state-native manager builder with leniency overrides).
- Long full-1m 6-12mo runs with full strategy sets will be slow. Recommended: use sampling (every 3-5) for breadth across many windows; do a few high-fidelity (every bar or 5m) deep dives on the most interesting regime sequences.
- 15m and 4h data also exist and may be useful for faster outer loops.

---

## 6. Immediate Next Actions (No Code Yet)

1. Finalize the "Extremely Solid" criteria list (with user input if desired) and commit it.
2. Harvest prior frequency artifacts for any existing dry-spell numbers.
3. Run 2-3 quick 3-6 month baseline slices (mixed vs pure state-native) using the existing replay tool to establish "today's numbers" before the hardening work.
4. Only then begin the contract + consumption cleanup work.

---

**This audit is deliberately unsentimental.** The plumbing is good; the consumption layer is still research-grade and inconsistent. That is the correct observation before we spend the next 2-3 weeks characterizing its real-world frequency behavior.

Next deliverable: Explicit finalized criteria + first baseline runs.