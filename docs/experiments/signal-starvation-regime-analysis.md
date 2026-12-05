# Signal Starvation Regime Analysis (Instance A)

**Instance**: A – Market/Regime Characterization  
**Date**: 2026-05-30  
**Status**: Initial findings (support for primary diagnosis of near-zero raw signals in live paper)

---

## Objective

Characterize the market environment during periods of very low raw signal generation (matching current live paper conditions) versus periods with higher signal output. Answer: "What is structurally different about the current market regime that is starving the strategy suite of opportunities?"

---

## Key Data Sources Used

- Historical BTCUSDT 1m data (2026 files)
- Batch 2 Historical Reference dataset (extended, March–May 2026) with HMM regime labels + ATR/volatility metrics
- Existing backtest runs and baseline reports

---

## Main Finding

**The dominant feature of the current low-signal period is an extremely persistent "low_vol_ranging" regime combined with materially lower volatility and smaller daily ranges than earlier in 2026.**

### Evidence from Batch 2 Reference Data (April 20 – May 17 2026)

From the generated baseline report on the reference dataset:

- **low_vol_ranging**: 99.0% of all records (1,420 / 1,434)
- Other regimes (bear_trend, unknown, medium_weak_trend): < 1% combined

In the most recent portion of the reference (last 100+ records leading into mid-May):
- 100% classified as `low_vol_ranging`

This matches the conditions under which the live paper strategies (as of late May 2026) are generating near-zero raw signals.

### Volatility & Range Compression (BTCUSDT 1m, 2026)

| Period                          | Median Daily Range % | ATR14 Proxy (mean H-L) | Mean Abs 1m Return |
|--------------------------------|----------------------|------------------------|--------------------|
| Early 2026 (Jan–mid Feb)       | 3.50%               | ~40.5                 | 0.000476          |
| Mid March 2026                 | 4.01%               | ~31.8                 | 0.000527          |
| Early April 2026               | 3.04%               | ~18.4                 | 0.000366          |
| Mid–Late April 2026 (reference)| **2.93%**           | **~15.7**             | **0.000354**      |

**Trend**: Clear compression in volatility and typical move size as we move from Q1 into April/May. Daily ranges dropped ~16% from early 2026 levels to late April.

This compression directly reduces the number of strong crossovers, momentum bursts, and range expansions that most of the current strategy suite (MA, RSI, MACD, Stochastic variants) are designed to capture.

---

## Regime Context from HMM

The Batch 2 reference data (which uses the production HMM regime detector) shows that the market has been locked in `low_vol_ranging` for the vast majority of the observable recent window. 

This regime is known from prior project work to be hostile to the existing strategy mix:
- Trend-following elements (MA crossovers, MACD) generate few signals in ranging conditions.
- Oscillators (RSI, Stochastic) produce many false/whipsaw signals that are then heavily filtered by later stages (SMC Phase 3, regime blacklists, conviction, etc.).

The combination of **persistent low_vol_ranging + lower absolute volatility** appears to be the primary market-structure driver of the current signal starvation.

---

## Implications for Primary Diagnosis

1. **This is largely a regime/market issue**, not purely a "the strategies are broken" issue. The same strategy code would likely have generated more raw signals in Jan–March 2026 conditions.

2. **Temporary relaxations** (e.g., softer SMC thresholds, wider regime tolerance, lower conviction floors) may be the appropriate short-term response while the market remains in this regime.

3. **Structural strategy changes** (new ranging-specific strategies, regime-adaptive signal generation, etc.) are likely needed for robustness going forward, but are higher effort.

4. The near-100% dominance of one regime in recent data also explains why many of the Batch 2 conviction heuristics and market context features are currently providing limited differentiation.

---

## Recommended Next Steps for Primary (Instance 1)

- Run targeted vectorized backtests on the four periods above (or finer slices) and report **raw signal counts per strategy** (before any SMC/regime/conviction filtering). This will quantify how much of the starvation is pure market-condition vs. filter stacking.
- Check if the HMM regime detector itself is behaving differently on recent data vs earlier (label stability, transition frequency).
- Consider whether we need a dedicated "low_vol_ranging" strategy module or parameter set that is currently disabled or under-weighted.

---

## Supporting Data

- Reference dataset: `data/shadow_reference/batch2_historical_reference_extended.parquet`
- Baseline stats: `data/shadow_reference/reference_baselines_detailed.json` and `reference_baselines.json`
- Volatility comparison (generated for this analysis): `data/analysis/signal_starvation_volatility_comparison.json`
- Raw price data: `data/historical/BTCUSDT_1m_2026.csv` (and yearly files)

The supporting JSON contains the exact numbers behind the volatility/range compression table above.

---

**Instance A Status**: Initial characterization complete. Can deepen with more granular backtester signal counts or additional metrics (e.g., trend strength via ADX, autocorrelation, liquidity proxies) if requested by the primary track.

*This work was performed strictly as parallel analysis support. No execution code was modified.*