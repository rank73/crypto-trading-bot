# Automated Training Framework - Summary

## Problem Solved

Previously, you were **manually changing variables** (SL/TP, Kelly fractions, confidence thresholds) by trial and error. This framework **automates** the entire optimization process.

## What Was Created

### 1. Training Pipeline (`trading_bot/optimization/train_pipeline.py`)

Complete automated training that:
- **Trains HMM regime detection** - ML model identifies market regimes
- **Optimizes SL/TP parameters** - Bayesian optimization finds best stop-loss/take-profit
- **Generates optimized config** - Produces `config_optimized.yaml`

### 2. Backtest Optimizer (`trading_bot/optimization/backtest_optimizer.py`)

Bayesian optimization framework that:
- Searches 12-dimensional parameter space
- Maximizes Sharpe ratio
- Penalizes low win rate (<30%) and high drawdown (>20%)
- Saves results for analysis

### 3. Documentation (`trading_bot/optimization/README.md`)

Complete guide with:
- Quick start examples
- Architecture explanation
- Usage examples
- Troubleshooting guide

## How to Use

### Option 1: Run Complete Pipeline (Recommended)

```bash
python -m trading_bot.optimization.train_pipeline \
    --data data/BTCUSDT_1m_2025.csv \
    --components 4 \
    --iterations 50 \
    --output training_results
```

**Output:**
```
training_results/
├── models/hmm_model_4_states.pkl    # Trained HMM
├── models/hmm_scaler.pkl            # Feature scaler
├── optimization/sl_tp_results.json  # SL/TP optimization
├── config_optimized.yaml            # Optimized config
└── training_results.json            # Complete summary
```

### Option 2: Python API

```python
from trading_bot.optimization import run_training_pipeline

results = run_training_pipeline(
    data_file="data/BTCUSDT_1m_2025.csv",
    n_components=4,
    n_opt_iterations=50,
    output_dir="training_results",
)

# Access results
print(f"Regime Analysis:")
for regime in results['hmm']['regime_analysis']:
    print(f"  {regime['type']}: {regame['pct']:.1f}%")
```

### Option 3: Individual Components

```python
from trading_bot.optimization import train_hmm_model, optimize_sl_tp, generate_optimal_config

# Step 1: Train HMM
hmm_results = train_hmm_model(
    data_path="data/BTCUSDT_1m_2025.csv",
    n_components=4,
    save_dir="models",
)

# Step 2: Optimize SL/TP
from trading_bot.config import Config
config = Config()

sl_tp_results = optimize_sl_tp(
    data_path="data/BTCUSDT_1m_2025.csv",
    config=config,
    n_iterations=50,
)

# Step 3: Generate config
from trading_bot.optimization import generate_optimal_config

config_path = generate_optimal_config(
    hmm_results=hmm_results,
    sl_tp_results=sl_tp_results,
    output_path="config_optimized.yaml",
)
```

## What Gets Optimized

### HMM Regime Detection
- **Features**: Log returns, volatility, ADX, volume ratio, range
- **States**: 4 regimes (low_ranging, high_ranging, strong_trend, weak_trend)
- **Output**: Trained model + regime classification

### SL/TP Parameters
| Parameter | Search Range | Meaning |
|-----------|--------------|---------|
| `sl_ranging` | 1-5% | Stop loss for ranging regime |
| `tp_ranging` | 2-10% | Take profit for ranging regime |
| `sl_high_vol` | 1-5% | Stop loss for high volatility |
| `tp_high_vol` | 2-10% | Take profit for high volatility |
| `sl_strong_trend` | 1-5% | Stop loss for strong trend |
| `tp_strong_trend` | 2-10% | Take profit for strong trend |

### Objective Function
- **Maximize**: Sharpe ratio
- **Penalize**: Win rate < 30%, Max drawdown > 20%

## Files Created

```
trading_bot/optimization/
├── __init__.py                    # Package exports
├── train_pipeline.py              # Complete training pipeline
├── backtest_optimizer.py          # Bayesian optimization
└── README.md                      # Complete documentation
```

## Next Steps

1. **Run training pipeline**:
   ```bash
   python -m trading_bot.optimization.train_pipeline \
       --data data/BTCUSDT_1m_2025.csv \
       --components 4 \
       --iterations 50 \
       --output training_results
   ```

2. **Review results**:
   - Check `training_results/models/` for HMM model
   - Check `training_results/config_optimized.yaml` for optimized parameters

3. **Run backtest with new config**:
   ```python
   from trading_bot.vectorized_backtester import run_backtest
   from trading_bot.config import Config
   
   config = Config()  # Loads config_optimized.yaml
   result = run_backtest(config, symbol="BTCUSDT", days=180)
   ```

## Key Benefits

| Before | After |
|--------|-------|
| Manual trial-and-error | Automated optimization |
| Guessing SL/TP values | Bayesian optimization |
| No regime analysis | HMM-trained regime detection |
| Static parameters | Optimized per regime |
| Days of manual work | Hours of automated work |

## References

- Full documentation: `trading_bot/optimization/README.md`
- Training pipeline: `trading_bot/optimization/train_pipeline.py`
- Backtest optimizer: `trading_bot/optimization/backtest_optimizer.py`
