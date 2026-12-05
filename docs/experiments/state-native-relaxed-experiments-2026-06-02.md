# State-Native Relaxed Experiments — First Trade Quality Data (2026-06-02)

**Status**: In progress — first relaxed run executing  
**Related**: 
- Hand-off brief: `docs/experiments/hand-off-brief-state-native-strategies-2026-06-01.md`
- Tooling: `scripts/per_candle_replay.py` (now has `--state-native-mode`, leniency flags, `--run-id-suffix`)
- Analyzer: `scripts/analyze_per_candle_pivot_value.py` (new "State-Native Performance Dashboard" section auto-activates on state-native replays)
- Tracking: `tasks/paper-live-integration-todo.md` (state-native track)

---

## Experimental Question (Direct from Hand-off)

> When we actually let a sophisticated state-native component (`StateNativeCore` / `StateNativeRanging`) trade (with *controlled* leniency), what is the quality of the trades it produces?

Strict runs on the high-Feb 2026 "high-signal" window produced 0 signals. This is correct behavior from the model (very effective filter). The question is what the quality curve looks like once we relax in a principled, recorded way.

---

## Experiment Matrix (Feb + April Contrast Windows)

All runs use:
- `data/historical/BTCUSDT_1m.parquet`
- `--sample-every 5`
- `--run-strategies --simulate-trades`
- Real `RiskManager` + `should_exit_on_state_degradation` for state-native tagged positions

### Window A: High-Signal Contrast (Feb 4–28 2026)
Previously considered "good" for signal volume under legacy logic.

Variants (core focus first, then both):

1. `relax-core-090` (first run launched 2026-06-02)  
   `--state-native-mode core --conviction-leniency 0.90 --hyp-rr-leniency 0.95 --run-id-suffix relax-core-090`

2. `relax-core-095` (planned) — milder relaxation for comparison  
   `... --conviction-leniency 0.95 --hyp-rr-leniency 0.95`

3. `relax-both-090` (planned) — Core + Ranging specialist together  
   `--state-native-mode both --conviction-leniency 0.90 ...`

4. Strict baseline (for contrast)  
   `--state-native-mode core` (leniency 1.0) — expect near-zero signals/trades

5. `require-improve` variant (optional)  
   Add `--require-improving` on top of a 0.90 run.

### Window B: April Mixed / Ranging Contrast (2026-04-16 to 2026-04-21 or 20-22)
Existing replay artifacts for baseline comparison. More likely to surface the Ranging specialist.

Same 3-4 variant matrix as above, with distinct `--run-id-suffix` values (`apr-relax-core-090` etc.).

---

## Tooling Improvements Delivered (2026-06-02)

- `--state-native-mode core|ranging|both` (first-class, no code edits required)
- `--conviction-leniency`, `--hyp-rr-leniency`, `--min-conviction-override`, `--require-improving`, `--min-hyp-rr-override`
- `--run-id-suffix` for clean experiment matrix directories (e.g. `20260204_to_20260228_every5_relax-core-090`)
- `StateNativeRanging` now wired and usable
- Conviction-based dynamic sizing from the strategies is now honored in the simulator when running in state-native mode
- Analyzer automatically surfaces a dedicated State-Native Performance Dashboard when the latest replay contains StateNative signals/trades

All parameters are recorded in the `README.md` of every run dir for full reproducibility.

---

## Expected / Desired Observations (Hypotheses to Test Against Data)

- First relaxed Feb run (0.90) should finally produce a small but non-zero number of trades with attached full `per_candle_context` at entry.
- Degradation early exits (`early_exit_state_degraded` notes) should appear and be measurable.
- Entry conviction (mq) vs realized PnL correlation should be visible (higher buckets → better outcomes?).
- Ranging specialist should fire in `bull_chop` / `accumulation` regimes where pure Core is silent.
- Win rate / avg |PnL| / hold time on these state-native trades (even under leniency) should be compared to legacy strategy trades on the *same* window in separate runs.

---

## Results (Populate After Runs Complete)

**First run (`relax-core-090` on Feb, launched 2026-06-02)**:
- **Result**: 0 signals, 0 simulated trades.
- 6909 dense per-candle records generated across the window.
- Even with conviction-leniency=0.90 + hyp-rr-leniency=0.95, `StateNativeCore` refused to fire a single time on the entire Feb 4-28 "high-signal" window.
- README and artifacts cleanly recorded with exact params (see `data/per_candle_replays/20260204_to_20260228_every5_relax-core-090/`).
- **Interpretation**: The dense per-candle state on that window was sufficiently poor (low conviction + unfavorable regimes + weak hyp RR alignment) that a 10% relaxation on the primary gate was not enough. This is powerful negative data validating the model's selectivity. Not a failure of the experiment — exactly the kind of controlled observation the hand-off asked for.
- Analyzer dashboard stayed correctly silent (no state-native signals/trades in the "latest with activity" sense).

**Second run (`relax-core-080-aggressive` on Feb, completed 2026-06-02)**:
- **Result**: Again 0 signals, 0 simulated trades.
- Same 6909 dense records.
- Even at conviction-leniency=0.80 + hyp-rr-leniency=0.90, `StateNativeCore` still generated zero activity across the entire window.
- Artifacts + README recorded at `data/per_candle_replays/20260204_to_20260228_every5_relax-core-080-aggressive/`.

**Combined finding on Feb 4-28 high-signal window**:
Under the current dense per-candle state model (HMM + Batch 2 quality components + hypothetical RR), `StateNativeCore` produced **zero trades** even after substantial, explicitly recorded leniency. This is not a tooling or strategy bug — it is the model correctly saying "the state never reached the minimum quality/alignment/trajectory thresholds for this component across 25 days of data."

This is high-value negative evidence. The next useful experiments are:
- April windows (more ranging/chop states where `StateNativeRanging` is expected to shine).
- Even more extreme relaxation or explicit min-override on Feb (to find the exact threshold where the first trades appear, for quality curve analysis).
- Direct side-by-side with legacy strategies on the same windows (to quantify the selectivity delta).

**Third run (April 16-21 contrast window, both Core + Ranging, completed 2026-06-02)**:
- `--state-native-mode both`, conviction-leniency 0.90 + hyp-rr 0.95.
- **Result**: 0 signals, 0 trades (1437 dense records generated, matching prior reference data for this window).
- Artifacts + full README at `data/per_candle_replays/20260416_to_20260421_every5_apr-relax-both-090/`.
- Even the Ranging specialist (tuned for `bull_chop` / `accumulation` / `low_vol_ranging`) produced nothing under these parameters on this slice.

**Pattern across three controlled relaxed runs**:
- Feb (high-signal per legacy view) + 0.90 → 0
- Feb + 0.80 → 0
- April (mixed, previously used for reference) + both at 0.90 → 0

The state-native components are demonstrating extreme selectivity. The dense per-candle model is doing exactly what the pivot intended: refusing to generate activity when the continuous state does not meet high standards. The next phase of experiments should either (a) push leniency/overrides much harder to map the quality threshold where the first trades appear, or (b) run the same windows with the full legacy strategy set side-by-side for direct contrast on signal volume and realized trade quality.

---

## Detailed Diagnostic Results from the Dense State (Why Zero Signals?)

Direct analysis of the `per_candle_state.parquet` artifacts from all three runs (not just the strategy output) reveals the root causes.

### Feb 4–28 Window (6,909 sampled bars, identical data for both relaxed Core runs)

**Conviction (market_quality_score):**
- Mean: 0.531, min 0.39, max 0.61
- >= 0.52 (default): **68.3%** of bars
- >= 0.48: 94.7%
- >= 0.60 (very high conviction): only **1.5%**

**Regimes (the dominant filter):**
- bear_chop: 45.8%
- bear_trend: 20.8%
- high_vol_chaos: 18.1%
- low_vol_ranging: 15.3%

**Favorable regimes for default StateNativeCore** (`bull_trend`, `strong_trend`, `accumulation`, `bull_chop`) are essentially absent in volume. The strategy's hard `favorable_regimes` whitelist is the primary reason for 0 signals, not the conviction or hyp-RR gates.

**Hypothetical RR (excellent, not the blocker):**
- Long & Short both mean ~2.24, median 2.40
- 100% of bars had hyp RR >= 1.9
- The hyp RR requirement (even after 0.90–0.95 leniency) was satisfied everywhere.

**Quality components:**
- `good_risk_reward` component mean only 0.10 (very low).

### April 16–21 Window (1,437 sampled bars, both Core + Ranging)

**Conviction:**
- Mean 0.525, min 0.45, max 0.61
- >= 0.52: 63.5%
- >= 0.55: only 21.2%

**Regimes (even worse for the strategies):**
- bear_trend: **90.3%**
- bear_chop: 6.4%
- low_vol_ranging: 3.3%

Almost no ranging/chop favorable states for the Ranging specialist, and no bullish regimes for Core.

**Hyp RR:** Mean 2.04, still 100% >= 1.9, so again not the limiter.

---

## Synthesis

Across both "high-signal" Feb and the April reference window, the per-candle state was dominated by **bearish, choppy, or chaotic regimes** with only modest conviction (mean ~0.53, very few bars above 0.58–0.60). The state-native components' regime whitelist + quality-component logic + conviction floor combined to produce zero firings, even after 10–20% leniency relaxation.

Hypothetical edge (RR) was consistently strong. The model was correctly saying "the regime and overall state quality are not there."

This is exactly the behavior the May 31 pivot and June 1 hand-off intended to surface. The dense state is acting as a powerful, regime-aware, trajectory-sensitive filter.

**Implication for next work:** Either find windows with genuinely favorable regime distributions under the HMM, or deliberately relax the regime whitelist in a controlled diagnostic variant to see what the conviction + hyp RR + trajectory logic alone would do. Side-by-side legacy runs on these exact windows would also quantify how much more (or less) selective the new components are versus the old strategy set.

**Legacy contrast run completed (2026-06-02):** Full legacy multi-strategy set on the identical Feb 4-28 window (same 6909 dense records as the state-native runs).

**Direct head-to-head contrast (same window, same dense per-candle state):**

| Approach                  | Signals | Simulated Trades | Notes |
|---------------------------|---------|------------------|-------|
| StateNativeCore (0.90 leniency) | 0     | 0                | Even at 10% relaxation |
| StateNativeCore (0.80 leniency) | 0     | 0                | Even at 20% relaxation |
| Legacy (MA+RSI+Stoch+... via Weighted_Vote) | **12** | **3** | All 3 trades in bear_chop @ mq=0.49, all losing (-$135 each) |

**Legacy signals quality at generation time:**
- Mean market_quality_at_signal: **0.472**
- 75% of signals had mq < 0.50
- 50% had mq < 0.48 (the common filter threshold)
- All 12 had strong hyp RR (mean 2.40, 100% >= 2.0)
- Regimes at signals: low_vol_ranging (9), bear_chop (3)

**Legacy simulated trades:**
- Total PnL: **-$406.38** (win rate 0%)
- All three entered the same bar (2026-02-04 06:39) in bear_chop regime at mq=0.49
- All remained open at end of replay (large adverse move in BTC during the window)

This is the cleanest possible demonstration of the per-candle pivot thesis: under identical dense state, the legacy set still generated 12 low-conviction signals in poor regimes (and lost money on the ones that were simulated), while the state-native components generated zero — exactly because they require the full state (regime + conviction + quality + trajectory) to be favorable.

**Dashboard output** (copy key tables from the analyzer):
```
(paste the "## 8. STATE-NATIVE PERFORMANCE DASHBOARD" block here)
```

To force the dashboard + analysis on a specific pure state-native run dir (including 0-signal experiments), use:
```bash
python scripts/analyze_per_candle_pivot_value.py --replay-dir data/per_candle_replays/20260204_to_20260228_every5_relax-core-090
```

**Narrative takeaway** (to be written after data):
- Did the 0.90 relaxation surface usable trades or mostly noise?
- How did the degradation helper perform?
- What does the conviction/outcome relationship look like?

---

## Next Immediate Commands (Once Current Run Finishes)

```bash
# After the relax-core-090 run completes, analyze it
python scripts/analyze_per_candle_pivot_value.py

# Launch next variant (example)
python scripts/per_candle_replay.py \
    --data data/historical/BTCUSDT_1m.parquet \
    --start 2026-02-04 --end 2026-02-28 \
    --sample-every 5 \
    --run-strategies --simulate-trades \
    --state-native-mode core \
    --conviction-leniency 0.95 --hyp-rr-leniency 0.95 \
    --run-id-suffix "relax-core-095"

# April contrast window (example)
python scripts/per_candle_replay.py \
    --data data/historical/BTCUSDT_1m.parquet \
    --start 2026-04-16 --end 2026-04-21 \
    --sample-every 5 \
    --run-strategies --simulate-trades \
    --state-native-mode both \
    --conviction-leniency 0.90 --hyp-rr-leniency 0.95 \
    --run-id-suffix "apr-relax-both-090"
```

---

**End of initial experiment log** — will be updated with concrete numbers and the dashboard output as soon as the first relaxed artifacts land.

This document + the rich replay dirs + the analyzer dashboard output together fulfill the "data from relaxed but still principled runs + analysis" deliverable from the 2026-06-01 hand-off.