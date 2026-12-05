# Regime Detection System - Investigation Plan

**Date:** 2026-05-12  
**Objective:** Thoroughly investigate all components of the regime detection and trading system before implementing improvements.  
**Scope:** HMM regime detection, strategy allocation, SL/TP adaptation, backtest performance analysis, and optimizer integration.

---

## Executive Summary

This investigation plan addresses the core issues identified in the current regime-aware trading system:

1. **4 HMM regimes are insufficient** - need 6+ regimes including explicit bear market detection
2. **4H HMM is too slow** for 15m trading - need multi-timeframe ensemble detection
3. **Bear market strategies are missing** - current 31% win rate in bear market confirms this gap
4. **SL/TP parameters need regime-specific optimization** - current 18-param space needs better constraints

This investigation will thoroughly analyze each component to ensure we understand the current state before implementing improvements.

---

## Investigation Modules

### Module 1: HMM Regime Detection Architecture

**Goal:** Understand current HMM training, regime mapping, and multi-timeframe alignment.

#### Investigation Steps:

1. **Analyze HMM Model Training**
   - [ ] Locate and examine HMM training script
   - [ ] Identify training data source (which BTCUSDT file, date range)
   - [ ] Examine feature engineering (log_return, volatility, ADX, volume_ratio, range)
   - [ ] Check number of states (4) and their interpretation
   - [ ] Review model persistence (where is model saved, how is it loaded)

2. **Analyze Regime Mapping Logic**
   - [ ] Examine `regime_hmm.py` - `map_regime_to_original_timeframe()` function
   - [ ] Check merge_asof implementation (direction='backward')
   - [ ] Verify timestamp alignment between 4h and 15m data
   - [ ] Check for edge cases (NaN handling, missing timestamps)

3. **Analyze Regime Label Interpretation**
   - [ ] Examine `_map_hmm_label_to_regime()` in `vectorized_runner.py`
   - [ ] Check current mapping: 0,1→low_ranging, 2→high_ranging, 3→mean_reverting
   - [ ] Identify missing regimes (no bear_trend, no breakout, no high_vol_chaos)
   - [ ] Check if regime interpretation uses mean features from HMM

4. **Multi-Timeframe Analysis**
   - [ ] Measure regime persistence (how many 15m candles per 4h regime)
   - [ ] Check for regime transitions during 180-day backtest period
   - [ ] Identify time lag between 4h regime change and 15m trading impact
   - [ ] Measure how often 15m trading occurs within same 4h regime

#### Expected Deliverables:
- Diagram of current HMM training pipeline
- Table of regime mappings and their semantic meaning
- Analysis of regime transition frequency at 15m timeframe
- List of missing regime categories

#### Files to Examine:
- `trading_bot/regime_hmm.py`
- `trading_bot/strategies/helpers/vectorized_runner.py`
- Any HMM training scripts in `scripts/` or `optimization/` directories
- Model files (`.pkl`, `.joblib`) in `models/` or `optimization_results/`

---

### Module 2: Strategy Allocation by Regime

**Goal:** Analyze current strategy-regime mapping and identify gaps for bear market strategies.

#### Investigation Steps:

1. **Analyze Regime-Aware Strategy Filtering**
   - [ ] Examine `strategy_manager.py` - `aggregate_signals_with_weights()` function
   - [ ] Check regime-based confidence thresholds (`REGIME_CONFIDENCE_*` config values)
   - [ ] Identify disabled strategies per regime (e.g., mean-reversion disabled in strong_trend)
   - [ ] Check strategy weighting logic

2. **Analyze Current Regime-Strategy Mapping**
   - [ ] List all strategies in the system (MA, RSI, Stochastic, MACD, etc.)
   - [ ] Map each strategy to current regimes (low_ranging, high_ranging, mean_reverting)
   - [ ] Identify which strategies are active in each regime
   - [ ] Check for strategies that are regime-agnostic (always active)

3. **Bear Market Strategy Gap Analysis**
   - [ ] Identify current strategies that could work in bear markets:
     - Mean-reversion RSI (buy oversold in downtrend)
     - Conservative MA (tight stops, quick exits)
     - Range-bound strategies (low_vol_ranging)
   - [ ] Check if any strategies are explicitly disabled in bear conditions
   - [ ] Analyze backtest performance of each strategy during bear market periods
   - [ ] Identify missing strategy types for bear markets

4. **Regime Configuration Analysis**
   - [ ] Examine `config.yaml` - `regime_adaptive_params` section
   - [ ] List all 18 parameters being optimized
   - [ ] Map each parameter to regimes
   - [ ] Check for parameters that are regime-agnostic
   - [ ] Identify parameters that need bear-market-specific values

#### Expected Deliverables:
- Strategy-regime mapping matrix
- List of missing bear market strategies
- Analysis of current strategy performance by regime
- Recommendations for strategy allocation improvements

#### Files to Examine:
- `config.yaml` - regime_adaptive_params section
- `trading_bot/strategy_manager.py`
- `trading_bot/strategies/` directory (all strategy files)
- `trading_bot/strategies/helpers/vectorized_runner.py`

---

### Module 3: SL/TP Regime Adaptation

**Goal:** Analyze current regime-adaptive stop-loss/take-profit implementation and parameter optimization.

#### Investigation Steps:

1. **Analyze SL/TP Calculation Logic**
   - [ ] Locate `calculate_regime_aware_sl_tp()` in `vectorized_runner.py`
   - [ ] Examine how regime parameters are retrieved
   - [ ] Check default SL/TP values when regime params are missing
   - [ ] Identify how regime name is passed to SL/TP calculation

2. **Analyze Current SL/TP Parameter Space**
   - [ ] List all SL/TP parameters in `config.yaml`:
     - `stop_loss_pct`
     - `take_profit_pct`
     - `trailing_stop`
     - `max_exposure_multiplier`
   - [ ] Check which parameters are regime-adaptive
   - [ ] Identify parameters that are static (same across all regimes)
   - [ ] Check for parameter bounds (min/max values)

3. **Bear Market SL/TP Analysis**
   - [ ] Identify current SL/TP values for bear market conditions (if any)
   - [ ] Check if bear market has tighter stops (e.g., 1.0% vs 2.0%)
   - [ ] Check if bear market has shorter take profits (e.g., 2.0% vs 5.0%)
   - [ ] Analyze if bear market has reduced position sizing
   - [ ] Check for trailing stop usage in different regimes

4. **Optuna Integration Analysis**
   - [ ] Locate Optuna optimizer script (`run_optimizer.py` or similar)
   - [ ] Examine search space for SL/TP parameters
   - [ ] Check if bear market parameters are in search space
   - [ ] Identify parameter constraints (min/max bounds)
   - [ ] Check for walk-forward validation implementation
   - [ ] Analyze how overfitting is prevented

#### Expected Deliverables:
- SL/TP parameter mapping by regime
- Analysis of current bear market SL/TP settings
- Optuna search space documentation
- Recommendations for SL/TP parameter improvements

#### Files to Examine:
- `trading_bot/strategies/helpers/vectorized_runner.py`
- `trading_bot/run_optimizer.py`
- `trading_bot/strategies/helpers/phase0_optimizer.py`
- `config.yaml` - regime_adaptive_params section

---

### Module 4: Backtest Performance by Regime

**Goal:** Analyze backtest results segmented by regime to identify underperforming areas.

#### Investigation Steps:

1. **Analyze Current Backtest Performance**
   - [ ] Locate recent backtest results (180-day bear market period)
   - [ ] Extract overall performance metrics:
     - Total return
     - Win rate
     - Sharpe ratio
     - Max drawdown
   - [ ] Identify the 31% win rate mentioned in memory

2. **Regime-Specific Performance Analysis**
   - [ ] Check if backtest tracks performance by regime
   - [ ] Locate `StrategyPerformanceTracker` in `trading_bot/strategies/helpers/`
   - [ ] Examine `export_performance_insights()` function
   - [ ] Check if regime breakdown is available in backtest results
   - [ ] Extract performance metrics per regime:
     - Trades per regime
     - Win rate per regime
     - PnL per regime

3. **Bear Market Performance Deep Dive**
   - [ ] Identify bear market period in backtest data
   - [ ] Extract performance metrics during bear market:
     - Total trades
     - Win rate (confirm 31%)
     - Average win/loss
     - Max drawdown
   - [ ] Identify which strategies performed best/worst
   - [ ] Check if regime-adaptive SL/TP helped or hurt

4. **Regime Transition Analysis**
   - [ ] Identify periods of regime transition
   - [ ] Check performance during transitions vs stable regimes
   - [ ] Identify if regime lag causes missed opportunities
   - [ ] Check if 4h regime changes align with 15m trading opportunities

#### Expected Deliverables:
- Backtest performance summary by regime
- Bear market performance deep dive
- Regime transition impact analysis
- Recommendations for performance improvements

#### Files to Examine:
- `trading_bot/vectorized_backtester.py`
- `trading_bot/strategies/helpers/strategy_performance_tracker.py`
- Recent backtest result files (if any in `optimization_results/`)
- `config.yaml` - backtest settings

---

### Module 5: Optuna Optimizer Integration

**Goal:** Analyze current optimizer search space, constraints, and walk-forward validation implementation.

#### Investigation Steps:

1. **Analyze Optuna Search Space**
   - [ ] Locate Optuna optimizer script
   - [ ] Examine parameter search space:
     - SL/TP parameters
     - Confidence thresholds
     - Strategy weights
     - Cooldown periods
   - [ ] Check if all 18 parameters are in search space
   - [ ] Identify parameter bounds (min/max)
   - [ ] Check for categorical vs continuous parameters

2. **Walk-Forward Validation Analysis**
   - [ ] Locate walk-forward validation implementation
   - [ ] Check training/validation split methodology
   - [ ] Identify walk-forward window size
   - [ ] Check for overfitting prevention mechanisms
   - [ ] Analyze how generalization is measured

3. **Objective Function Analysis**
   - [ ] Examine Optuna objective function
   - [ ] Identify optimization target (Sharpe ratio, return, etc.)
   - [ ] Check for risk-adjusted metrics
   - [ ] Identify any penalties (drawdown, turnover, etc.)
   - [ ] Check for regime-specific objectives

4. **Bear Market Optimization Analysis**
   - [ ] Check if bear market is explicitly optimized
   - [ ] Identify if bear market parameters have separate search space
   - [ ] Check if bear market performance is tracked separately
   - [ ] Identify if walk-forward validation handles regime shifts

#### Expected Deliverables:
- Optuna search space documentation
- Walk-forward validation analysis
- Objective function breakdown
- Recommendations for optimizer improvements

#### Files to Examine:
- `trading_bot/run_optimizer.py`
- `trading_bot/strategies/helpers/phase0_optimizer.py`
- `trading_bot/strategies/helpers/vectorized_runner.py`
- `config.yaml` - optimizer settings

---

## Investigation Timeline

### Week 1: HMM and Strategy Analysis
- **Day 1-2:** Module 1 - HMM Regime Detection Architecture
- **Day 3-4:** Module 2 - Strategy Allocation by Regime
- **Day 5:** Synthesis and initial findings review

### Week 2: SL/TP and Backtest Analysis
- **Day 1-2:** Module 3 - SL/TP Regime Adaptation
- **Day 3-4:** Module 4 - Backtest Performance by Regime
- **Day 5:** Synthesis and initial findings review

### Week 3: Optimizer and Final Analysis
- **Day 1-2:** Module 5 - Optuna Optimizer Integration
- **Day 3:** Cross-module synthesis
- **Day 4:** Final report compilation
- **Day 5:** Review and implementation planning

---

## Risk Mitigation

### Potential Issues and Mitigation Strategies

1. **Incomplete Data**
   - Risk: Backtest results or regime tracking data may be missing
   - Mitigation: Run fresh backtests with regime tracking enabled

2. **Model File Corruption**
   - Risk: HMM model files may be corrupted or incompatible
   - Mitigation: Verify model integrity, retrain if necessary

3. **Configuration Drift**
   - Risk: config.yaml may have drifted from actual implementation
   - Mitigation: Cross-reference config values with code

4. **Dependency Issues**
   - Risk: Required libraries (hmmlearn, optuna) may have version conflicts
   - Mitigation: Verify dependencies, create isolated test environment

---

## Success Criteria

The investigation will be considered successful if:

1. **HMM Architecture Documented**
   - Clear understanding of current HMM training and regime mapping
   - Identified gaps in regime taxonomy (missing bear market, breakout, etc.)

2. **Strategy Allocation Understood**
   - Complete mapping of strategies to regimes
   - Identified missing bear market strategies

3. **SL/TP Adaptation Analyzed**
   - Clear understanding of current SL/TP parameter space
   - Identified opportunities for regime-specific optimization

4. **Backtest Performance Quantified**
   - Performance metrics by regime (especially bear market)
   - Identified underperforming areas

5. **Optimizer Integration Documented**
   - Complete search space documentation
   - Walk-forward validation analysis

---

## Next Steps After Investigation

Upon completion of this investigation, the following will be created:

1. **Implementation Plan**
   - Detailed steps for improving regime detection
  - Multi-timeframe HMM ensemble design
   - Bear market strategy implementation
   - SL/TP parameter optimization

2. **Testing Strategy**
   - Backtest validation plan
   - Walk-forward validation implementation
   - Regime transition testing

3. **Rollout Plan**
   - Phased implementation approach
   - Risk mitigation strategies
   - Monitoring and rollback plan

---

## Appendix: Key Files to Examine

### Core Regime Detection
- `trading_bot/regime_hmm.py` - HMM regime detection
- `trading_bot/strategies/helpers/vectorized_runner.py` - Regime mapping and SL/TP

### Strategy Management
- `trading_bot/strategy_manager.py` - Strategy allocation by regime
- `trading_bot/strategies/` - All strategy implementations

### Backtesting
- `trading_bot/vectorized_backtester.py` - Backtest execution
- `trading_bot/strategies/helpers/strategy_performance_tracker.py` - Performance tracking

### Optimization
- `trading_bot/run_optimizer.py` - Optuna optimizer
- `trading_bot/strategies/helpers/phase0_optimizer.py` - Phase 0 optimizer

### Configuration
- `config.yaml` - All regime and strategy parameters

---

**Document Version:** 1.0  
**Last Updated:** 2026-05-12  
**Author:** Investigation Plan Team  
**Status:** Ready for Execution
