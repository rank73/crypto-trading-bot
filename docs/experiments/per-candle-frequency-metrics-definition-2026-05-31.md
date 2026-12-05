# Per-Candle Frequency Stress Test — Metrics & Dry-Spell Definition (2026-05-31)

**Purpose**: Explicit, operational definitions so every long-horizon run in the 2-3 week campaign produces comparable numbers. Written *before* any code changes or big runs.

---

## Core Principle

We are no longer optimizing for "more trades in a 60-day window."  
We are characterizing **realistic deployable frequency** under the continuous per-candle state model, including the actual worst-case dry spells a trader would experience.

---

## Primary Metrics (Must Be Produced for Every Run in the Matrix)

### 1. Trade Frequency
- Total trades in window
- Trades per 30 calendar days (normalized)
- Trades per regime (bear_chop, low_vol_ranging, bear_trend, high_vol_chaos, etc.)
- % of bars that were "tradable state" (mq >= threshold AND regime in favorable whitelist AND hyp RR on at least one side >= min)

### 2. Inter-Trade Gap Distribution (The Heart of the Campaign)
For a given run, compute the list of all gaps between consecutive trades (in **calendar days**, not bars).

Report:
- Min gap (days)
- p50 (median)
- p75
- p90
- p95
- p99
- Max gap (the single worst dry spell observed in the window)
- Also report the start and end dates + regime sequence of the single longest dry spell

**Dry Spell Definition (Operational)**:
- Any gap between two actual trades (after all filters: state gate + cooldown + risk + sizing) of **≥ 14 calendar days** with no position opened is a material dry spell.
- The p99 and max gap numbers are the primary "can a human actually live with this?" metrics.

### 3. Regime Dependence of Frequency and Dry Spells
- For each regime: trades per 1000 bars in that regime, average gap while in that regime, longest observed dry spell that was ≥80% spent in that regime.
- This will tell us whether the known problem (bear_chop + low_vol_ranging) is improved, unchanged, or worse under the dense state model.

### 4. State Gate Effectiveness
- % of raw strategy proposals killed by the per-candle state gate (mq / regime / hyp RR) vs other gates (cooldown, risk, etc.).
- This quantifies how much of the frequency problem is now "the state model itself says no" rather than downstream filters.

### 5. Configuration Transparency
Every reported number must be traceable to an exact config snapshot:
- Which strategies were loaded (mixed vs pure StateNativeCore vs pure Ranging vs both)
- Exact conviction / hyp RR / regime whitelist values used
- Whether legacy per-candle suppression blocks were active
- Sampling rate and timeframe used for the run

---

## Secondary / Diagnostic Metrics (Capture When Feasible)

- Distribution of composite_conviction / market_quality_score on bars where trades *did* fire vs bars where they did not.
- Longest streak of consecutive bars where state was "untradable" (even if no gap in trades occurred because we were flat).
- Correlation between mq drops and subsequent dry spells (using the existing `should_exit_on_state_degradation` helper logic).

---

## How These Metrics Will Be Produced

- The replay tool (or a thin wrapper `scripts/long_horizon_frequency_stress.py`) will be extended to emit a standardized JSON "frequency_report" per run.
- A post-processor script will compute the gap distributions from the trade list (with proper calendar-day handling, handling of weekends/holidays if relevant for the trader).
- All reports will be committed (or at least referenced with full paths) alongside this campaign's artifacts.

---

## Outcome-Focused Viability Criteria (Finalized per User Direction — 2026-05-31)

These are the real bars. Code cleanliness is secondary. We are testing whether the sophisticated per-candle state-native model can ever be a deployable trading system.

### Minimum Viable Frequency (Hard Gate for Continuing This Path)
- **p99 gap ≤ 45 calendar days** across the majority of tested 6-12 month regime windows.
- **p90 gap ≤ 25 calendar days** is the "good enough" target for serious consideration.
- At least **40-60 trades per 6-month window** (after all gates) in most regimes for basic statistical confidence. Fewer than ~25-30 trades in a 6-month slice is generally too sparse for reliable expectancy estimation.

### Drawdown / Risk Exposure During Dry Spells
- No single dry spell should produce > 8-12% account drawdown under realistic (conservative) position sizing.
- We must measure not just gap length, but realized risk while flat during that gap (opportunity cost + any small losing trades that do occur).
- If long dry spells coincide with regimes where the model is correctly avoiding large losers, that is a partial mitigation — but it must be quantified.

### Other Outcome Bars
- The system must produce trades in **at least 3 of the 4 major regime types** (bear_chop, low_vol_ranging, bear_trend, high_vol_chaos) over multi-month windows. Complete silence in the dominant regimes (as seen in recent data) is a red flag.
- Hybrid or regime-specific variants must demonstrate **material, reproducible improvement** in the p90/p99 gap numbers (not just +2-3 trades in a 60-day window) without blowing out SL rate or max DD.

**Decision Rule**: After the full matrix (and any hybrid experiments), if the strict state-native path (or modest variants) cannot clear the p99 ≤ 45 day bar in most windows, we treat "continue refining the sophisticated model" as the lower-leverage option and actively explore simplification or hybrid architectures.

---

## Prep Time Discipline (User Directive)

All planning, auditing, and documentation for this campaign must be capped at **2-3 days total**. Highest value is long-horizon data, not more docs. From this point forward, new artifacts are primarily:
- Frequency reports + gap distributions from actual runs
- Minimal "what the data showed" notes
- Updated living todo

Any further schema/contract work or observability polish is deferred until after we have the broad frequency picture.

---

**This document is the contract for all frequency numbers produced in the next 2-3 weeks.** No aspirational language. Only what the long windows actually show.