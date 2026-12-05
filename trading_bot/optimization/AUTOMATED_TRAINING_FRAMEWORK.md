---
name: automated-training-framework
description: Complete automated training pipeline for HMM regime detection and SL/TP optimization
type: project
---

**2026-05-08: Automated Training Framework Created**

**Problem**: Manual trial-and-error parameter tuning was inefficient and suboptimal.

**Solution**: Created complete automated training pipeline in `trading_bot/optimization/`:
- `train_pipeline.py` - Complete training pipeline (HMM + SL/TP optimization)
- `backtest_optimizer.py` - Bayesian optimization framework
- `README.md` - Complete documentation
- `SUMMARY.md` - Quick reference

**Usage**:
```bash
python -m trading_bot.optimization.train_pipeline \
    --data data/BTCUSDT_1m_2025.csv \
    --components 4 \
    --iterations 50 \
    --output training_results
```

**Output**:
- `training_results/models/hmm_model_4_states.pkl` - Trained HMM regime detector
- `training_results/config_optimized.yaml` - Optimized parameters
- `training_results/training_results.json` - Complete summary

**Key Features**:
1. HMM regime detection (4 states: low_ranging, high_ranging, strong_trend, weak_trend)
2. Bayesian optimization for SL/TP parameters (12-dimensional search space)
3. Sharpe ratio maximization with penalties for low win rate (<30%) and high drawdown (>20%)
4. Automated config generation

**Why**: Eliminates manual trial-and-error, provides data-driven optimal parameters.

**How to apply**: Run training pipeline, review results, use `config_optimized.yaml` for backtesting.
