# Crypto Trading Bot

A Python trading-bot research project for crypto markets (Binance spot/futures data). It was built iteratively with AI coding assistants (Grok and Claude Code) and is **an experimental, work-in-progress research codebase, not a finished product.**

> **Disclaimer — not financial advice.** This software is provided for education and research only. It does not constitute financial, investment or trading advice. Trading cryptocurrency carries a high risk of loss. Past or simulated (backtest / paper) results do not predict live results. Use it at your own risk; the authors accept no liability for any losses.

## What it does

- **Multi-strategy signals** (`trading_bot/strategies/`): moving-average crossover, RSI, Stochastic, Stochastic RSI, MACD, Bollinger Bands and retracement strategies, combined by a weighted strategy manager (`trading_bot/strategy_manager.py`).
- **Market-regime detection** (`trading_bot/regime*.py`): classifies conditions (for example by volatility and trend strength, with an optional HMM-based model) so strategies can be allocated or filtered per regime.
- **Risk management** (`trading_bot/risk_manager.py`, `position_manager.py`): position sizing, trailing stops, take-profit, exposure limits, and a Kelly-style sizer.
- **Paper trading**: a `MockConnector` simulates fills and fees using public Binance prices, so no API keys are needed.
- **Live/testnet connector**: a `BinanceConnector` that reads API keys from environment variables only. Live trading is off by default and has not been proven profitable.
- **Backtesting and optimisation**: a vectorized backtester (`trading_bot/vectorized_backtester.py`) and Optuna-based parameter optimisation (`trading_bot/optimization/`), plus many experiment configs and research notes under `experiments/` and `docs/`.
- **Monitoring** (optional, `monitoring/`): Prometheus + Grafana dashboards for paper "soak" runs, with optional Telegram/Twilio alert relays (`scripts/`).

## Project layout

| Path | Contents |
|------|----------|
| `main.py` | CLI entry point (mode set in `config.yaml`: `test`, `paper` or `live`) |
| `config.yaml`, `.env.example` | Configuration; keys/secrets are empty placeholders |
| `trading_bot/` | Core engine, connectors, strategies, risk, regime, soak tooling |
| `scripts/`, `data/` | Data download/consolidation helpers and training scripts |
| `tests/` | Test suite (`pytest`) |
| `monitoring/` | Docker Compose for Prometheus + Grafana |
| `docs/`, `experiments/`, `RESEARCH_LOG.md` | Design notes, audits and experiment records |

## Getting started (paper trading)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install pandas numpy pyyaml python-dotenv ccxt aiohttp optuna joblib matplotlib pytest   # imported by the code; not yet listed in requirements.txt
cp .env.example .env              # leave API keys empty for paper trading
python main.py                    # runs according to `mode` in config.yaml (default: paper)
```

`requirements.txt` currently lists only the analysis and monitoring extras and nothing is version-pinned, so install any other missing packages reported on first run (for example `scikit-optimize`, imported as `skopt`, and an HMM library for regime detection if you use it).

## Security notes

- **Never commit `.env` or API keys.** Real credentials belong in environment variables or an untracked `.env` file (already git-ignored).
- Binance, Telegram and Twilio settings in this repo are intentionally empty.
- Change `GRAFANA_ADMIN_PASSWORD` (default `changeme`) before running the monitoring stack anywhere reachable from a network.

## Status

Research code with a large amount of experimental history in its docs. Some modules and docs refer to workflows from the author's own environment; expect rough edges. No license has been added yet, so all rights are reserved by default.
