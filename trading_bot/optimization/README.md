# Automated Training Pipeline

This document describes the automated training pipeline for the crypto trading bot.

## Overview

The training pipeline automates the process of:
1. **Training HMM regime detection** - Machine learning model to identify market regimes
2. **Optimizing SL/TP parameters** - Bayesian optimization for stop-loss/take-profit settings
3. **Generating optimal configuration** - Produces optimized config.yaml

## Quick Start

### Run Complete Pipeline

```bash
python -m trading_bot.optimization.train_pipeline \
    --data data/BTCUSDT_1m_2025.csv \
    --components 4 \
    --iterations 50 \
    --output training_results
```

### Individual Components

#### 1. Train HMM Model

```python
from trading_bot.optimization import train_hmm_model

results = train_hmm_model(
    data_path="data/BTCUSDT_1m_2025.csv",
    n_components=4,
    n_iter=100,
    save_dir="models",
)

print(f"Model trained with {len(results['regime_analysis'])} regimes:")
for regime in results['regime_analysis']:
    print(f"  Regime {regime['regime_id']}: {regime['type']} ({regime['pct']:.1f}%)")
```

#### 2. Optimize SL/TP Parameters

```python
from trading_bot.optimization import optimize_sl_tp
from trading_bot.config import Config

config = Config()

results = optimize_sl_tp(
    data_path="data/BTCUSDT_1m_2025.csv",
    config=config,
    n_iterations=50,
    save_dir="optimization_results",
)
```

#### 3. Generate Optimized Config

```python
from trading_bot.optimization import generate_optimal_config

config_path = generate_optimal_config(
    hmm_results=hmm_results,
    sl_tp_results=sl_tp_results,
    output_path="config_optimized.yaml",
)

print(f"Optimized config saved to: {config_path}")
```

## Architecture

### HMM Regime Detection

The Hidden Markov Model (HMM) is trained on 5 features:
1. **Log returns** - Price changes
2. **Volatility** - 20-period rolling std (annualized)
3. **ADX** - Trend strength (14-period)
4. **Volume ratio** - Current vs 20-period mean volume
5. **Range** - (high - low) / close

### Regime Classification

After training, each HMM state is classified as:
- **Volatility type**: low (<20%), medium (20-40%), high (>40%)
- **Trend type**: ranging (ADX<20), weak_trend (20-25), strong_trend (>25)

Example output:
```
Regime 0: high_volatility_strong_trend (35% of time)
Regime 1: low_volatility_ranging (45% of time)
Regime 2: medium_volatility_weak_trend (15% of time)
Regime 3: high_volatility_ranging (5% of time)
```

### SL/TP Optimization

The optimizer searches for optimal SL/TP parameters using Bayesian optimization:

**Search Space:**
- `sl_ranging`: 1-5% (stop loss for ranging regime)
- `tp_ranging`: 2-10% (take profit for ranging regime)
- `sl_high_vol`: 1-5% (stop loss for high volatility)
- `tp_high_vol`: 2-10% (take profit for high volatility)
- `sl_strong_trend`: 1-5% (stop loss for strong trend)
- `tp_strong_trend`: 2-10% (take profit for strong trend)

**Objective Function:**
Maximize Sharpe ratio with penalties for:
- Win rate < 30%
- Max drawdown > 20%

### Optimization Methods

#### 1. CLI Script (Easiest)

Use the CLI script for quick optimization:

```bash
python trading_bot/run_optimizer.py --days 7 --trials 50
```

**Options:**
- `--days N`: Number of days to backtest (default: 180)
- `--trials N`: Number of optimization trials (default: 50)
- `--interval INTERVAL`: Candle interval (default: 15m)
- `--output-dir DIR`: Output directory (default: optimization_results)

**Examples:**
```bash
# Quick test with 7 days, 50 trials
python trading_bot/run_optimizer.py --days 7 --trials 50

# Full optimization with 180 days
python trading_bot/run_optimizer.py --days 180 --trials 100

# Use 1h candles
python trading_bot/run_optimizer.py --interval 1h --trials 50
```

#### 2. Optuna (Recommended - 2026 Standard)

**Why Optuna wins:**
- Much faster than Gaussian Processes at 18+ dimensions
- Native support for `suggest_int` / `suggest_float` / `suggest_categorical`
- Built-in trial storage, nice plots (`plot_optimization_history`, `plot_param_importances`, etc.)
- Easy to add parallel trials later if you want
- Actively maintained and the de-facto standard in 2026 for hyperparameter/backtest optimization

**Usage:**
```python
from trading_bot.optimization import OptunaBacktestOptimizer
from trading_bot.config import Config

config = Config()

optimizer = OptunaBacktestOptimizer(
    config=config,
    data_path="data/BTCUSDT_1m.csv",
    days=180,
    interval="15m",
    n_trials=50,
)

results = optimizer.optimize()
optimizer.save_results()
```

#### 2. Scikit-Optimize (Legacy)

The legacy `BacktestOptimizer` uses scikit-optimize's Gaussian Process optimizer.

**Usage:**
```python
from trading_bot.optimization import BacktestOptimizer
from trading_bot.config import Config

config = Config()

optimizer = BacktestOptimizer(
    config=config,
    data_path="data/BTCUSDT_1m.csv",
    days=180,
    interval="15m",
    n_iterations=50,
)

results = optimizer.optimize()
```

## Usage Examples

### Example 1: Full Pipeline

```python
from trading_bot.optimization import run_training_pipeline

results = run_training_pipeline(
    data_file="data/BTCUSDT_1m_2025.csv",
    n_components=4,
    n_opt_iterations=50,
    output_dir="training_results",
)

# Access results
print(f"HMM Model: {results['hmm']['model_path']}")
print(f"Regime Analysis:")
for regime in results['hmm']['regime_analysis']:
    print(f"  {regime['type']}: {regime['pct']:.1f}%")
```

### Example 2: Incremental Training

```python
# Step 1: Train HMM
from trading_bot.optimization import train_hmm_model

hmm_results = train_hmm_model(
    data_path="data/BTCUSDT_1m_2025.csv",
    n_components=4,
    save_dir="models",
)

# Step 2: Optimize SL/TP
from trading_bot.optimization import optimize_sl_tp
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

### Example 3: Using BacktestOptimizer

```python
from trading_bot.optimization import BacktestOptimizer
from trading_bot.config import Config

config = Config()

optimizer = BacktestOptimizer(
    config=config,
    symbol="BTCUSDT",
    days=180,
    interval="15m",
)

# Run optimization
results = optimizer.optimize(
    n_iterations=30,
    random_state=42,
    save_path="optimization_results.pkl",
)

print(f"Best Sharpe Ratio: {results['best_score']:.3f}")
print("Best Parameters:")
for name, value in results['best_params'].items():
    print(f"  {name}: {value:.4f}")
```

## Configuration

### Environment Variables

No environment variables required. All configuration is in `config.yaml`.

### Required Dependencies

```bash
pip install hmmlearn joblib scikit-learn pandas numpy
pip install scikit-optimize
```

## Output Files

After running the pipeline, you'll get:

```
training_results/
├── models/
│   ├── hmm_model_4_states.pkl      # Trained HMM model
│   └── hmm_scaler.pkl              # Feature scaler
├── optimization/
│   └── sl_tp_results.json          # SL/TP optimization results
├── config_optimized.yaml           # Optimized configuration
└── training_results.json           # Complete results summary
```

## Best Practices

### 1. Data Quality
- Use at least 180 days of 1m or 15m data
- Ensure no missing candles
- Use data from the same exchange as your live trading

### 2. HMM Configuration
- **n_components=4**: Good balance (low_ranging, high_ranging, strong_trend, weak_trend)
- **n_iter=100**: Sufficient for convergence
- **random_state=42**: Reproducible results

### 3. Optimization Iterations
- **50 iterations**: Good starting point
- **100+ iterations**: For fine-tuning
- More iterations = better results but longer runtime

### 4. Regime Analysis
After training, check regime distribution:
- **Balanced**: Each regime 15-35% is ideal
- **Skewed**: If one regime dominates (>60%), consider reducing n_components
- **Too fragmented**: If all regimes <5%, consider increasing n_components

## Troubleshooting

### Issue: HMM doesn't converge
**Solution**: Increase `n_iter` to 200-500

### Issue: Too many regimes
**Solution**: Reduce `n_components` to 3

### Issue: Optimization takes too long
**Solution**: Reduce `n_iterations` to 20-30

### Issue: Regime distribution is skewed
**Solution**: Check data quality - ensure no missing candles

## Next Steps

After training:
1. Review regime analysis in `training_results.json`
2. Check optimized config in `config_optimized.yaml`
3. Run backtest with optimized parameters
4. Compare performance with previous configuration

## References

- [HMMlearn Documentation](https://hmmlearn.readthedocs.io/)
- [Scikit-Optimize Documentation](https://scikit-optimize.github.io/)
- [Trading Bot Configuration](../config.yaml)
