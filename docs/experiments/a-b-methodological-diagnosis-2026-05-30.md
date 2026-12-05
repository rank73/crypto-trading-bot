# A+B Experiment Methodological Diagnosis – 2026-05-30

**Date**: 2026-05-30  
**Context**: Post-completion analysis of the 9k-step Feb high-signal replay (Window 1) following the 12k-step low-vol run.  
**Author**: Grok (synthesis of full day’s events, data, and reflection)

---

## Executive Summary

Over approximately 7+ hours, a significant bet was placed on using a deliberately chosen “high-signal” historical window (Feb 25–28 2026) to generate richer diagnostic data for Experiments A (Shadow Exit Diagnostics) and B (Conviction Filter). 

The run completed successfully and produced substantially more shadow signal volume. However, the **character and quality** of the shadow diagnostics remained remarkably similar to the previous low-vol run — in some dimensions even slightly worse. This outcome exposed several deep, previously under-scrutinized assumptions in how A+B testing is currently being conducted.

The most important finding is not that the Feb window “didn’t work,” but that the current primary methodology (long historical replays producing rich `paper_signals`) has fundamental limitations that make it poorly suited to answering the questions Experiments A and B were designed to address.

---

## Timeline of the Day (High-Level Categorization)

| Phase | Duration (approx) | Primary Activity | Value Delivered | Notes |
|-------|-------------------|------------------|------------------|-------|
| Hypothesis & Window Selection | 1–2 hours (spread) | Reference data analysis + decision to run Feb 9k as Window 1 | Medium | Reasonable data, but leap from reference to collection output was weakly validated |
| Data Collection Execution | 4+ hours wall time | Running the 9k Feb replay in user’s terminal + monitoring | Low–Medium | Clean execution, but highest cost for lowest new insight |
| Analysis & Interpretation | 1–1.5 hours | Full multi-cut analysis on both 12k and 9k datasets | High | Best ROI of the day |
| Documentation & Capture | 45–60 min | Health Checks, cut reports, todo update, git push | High | Prevents knowledge loss |
| Honest Post-Mortem | 30–45 min (ongoing) | Surface assumptions + methodological diagnosis | Very High | The real strategic value emerged here |

**Overall verdict**: High discipline in execution and documentation, but the expensive experimental bet was placed on an under-tested causal chain.

---

## Why February Was Chosen

The decision (documented in `next-collection-windows-decision.md`) rested on:

- Instance 2 reference work showing that Feb 25–28 2026 produced ~2.4× larger median expected moves, higher liquidation risk, and more trending regime samples compared to recent low-vol data (see `historical-regime-contrast-shadow-behavior.md`).
- The explicit goal of creating **contrast** for Experiments A and B after the 12k low-vol run.
- Hope that higher-quality underlying market conditions would produce more interesting behavior from the conviction filter and shadow exit logic.

This was framed as the “highest learning-per-step” window available.

---

## The Core Empirical Observation

The 9k Feb run (22,978 shadow records) and the 12k low-vol run (13,870 shadow records) produced shadow diagnostics with **strikingly similar characteristics**:

- Both exhibited only **three discrete conviction values** (0.49 / 0.54 / 0.57) with very low variance.
- Both were 100% BTC/USDT long and 100% “unknown” regime.
- Both used identical fixed 2.0× SL / 3.5× TP exits and completely static 5% diagnostic sizing.
- The Feb “high-signal” run actually showed a **slightly lower** median expected move 1x (98.1) than the low-vol run (~102) and was *more* dominated by the low-vol bonus conviction value.

This similarity is the central puzzle. It is not what was predicted by the reference data contrast.

---

## Diagnosis: Where the Fundamental Assumptions Broke

### 1. Reference Data vs. Actual Collection Output
**Assumption**: Metrics computed directly on historical bars (the reference parquets) would be predictive of the distribution of *shadow-enriched signals* produced when the full strategy + gate + ShadowRunner pipeline runs on the same period.

**Reality**: The reference data measures opportunity on every bar. The collection runs only measure what survives the current (still heavily filtered) signal generation process. These are not the same thing.

### 2. Calendar Window as the Primary Lever
**Assumption**: Differences in macro market regime (ATR, expected move size, regime labels) would be the dominant factor in the quality and diversity of collected shadow diagnostics.

**Reality**: The strategy set + hard quality gates (MA min_crossover_pct, RSI-Deep thresholds, momentum filter, Phase 3 SMC `market_structure` rejection, etc.) appear to act as an extremely strong homogenizer. Even when fed data from a higher-move period, the output characteristics remained very similar.

### 3. Replay Methodology as a Valid Proxy for A+B Evaluation
**Assumption**: Long historical replays using sliding windows fed into `generate_all_signals(historical_df=...)` would be a good way to generate the data needed to evaluate Experiments A and B.

**Reality**: 
- The slim structured events (`conviction_filter_b` and `exit_diagnostics_a`) that were the original purpose of A+B are almost never emitted in pure replay because they are tied to live position management and actual exits.
- We are primarily collecting the rich `paper_signals` side, which is useful but is a different experiment than originally designed.

### 4. “Richer Market Data = Richer Shadow Diagnostics”
**Assumption**: Higher volatility / larger moves in the raw price series would naturally flow through into higher-quality, more diverse shadow records.

**Reality**: The current pipeline (strategies → gates → regime logic → conviction calculation) is sufficiently restrictive that macro differences are heavily damped in the output.

---

## Evidence Summary (12k vs 9k)

| Dimension                    | 12k Low-Vol (May) | 9k Feb “High-Signal” | Direction vs Expectation |
|-----------------------------|-------------------|----------------------|--------------------------|
| Shadow record count         | 13,870            | 22,978               | Higher volume (good)     |
| Distinct conviction values  | 3                 | 3                    | No improvement           |
| Median exp. move 1x         | ~102              | 98.1                 | Slightly worse           |
| % at low-vol bonus (0.57)   | 6.8%              | 43.7%                | Worse (more low-vol)     |
| Regime diversity            | 100% unknown      | 100% unknown         | None                     |
| Side diversity              | 100% long         | 100% long            | None                     |
| Exit logic                  | Fixed 2.0/3.5     | Fixed 2.0/3.5        | No change                |
| Sizing                      | Static 5%         | Static 5%            | No change                |

---

## Implications

1. **The current A+B testing approach has limited diagnostic power** for the questions it was meant to answer until we can generate meaningful volumes of the slim structured events (which requires real positions and real exits).

2. **Further “pick a better historical window” bets are low-leverage** while the signal generation + gate stack remains the dominant filter.

3. **The rich shadow data (`paper_signals`)** is still valuable for characterizing the current state of the shadow engine and for volume-based analysis, but it is not a full substitute for the original A+B design.

4. **The similarity between the two runs is more likely evidence of pipeline homogeneity** than evidence that the two periods were “actually similar.”

---

## Recommended Next Steps (Immediate)

- Treat today’s result as a **methodological diagnosis**, not just “the window didn’t work.”
- Prioritize investigation into **which layer** (strategies, hard gates, regime detection, conviction formula, or shadow computation) is doing the heaviest filtering.
- Re-evaluate whether long pure-historical replays should remain the primary vehicle for A+B data collection, or whether we need to shift toward live paper with real positions sooner.
- Consider cheaper, faster ways to test assumptions before committing multi-hour replays (e.g., component-level analysis on reference data, targeted shorter slices, or direct inspection of what survives the gates on different periods).

---

**Status**: Logged for future reference. This document should be read alongside:
- `experiment-1-health-check-20260530-12k.md`
- `experiment-1-health-check-feb9k-20260530.md`
- `shadow_12k_cuts_20260530.md`
- `shadow_feb9k_highsignal_cuts_20260530.md`
- The updated `paper-live-integration-todo.md`

This is the clearest articulation we currently have of why the A+B data has been so resistant to the interventions tried so far.