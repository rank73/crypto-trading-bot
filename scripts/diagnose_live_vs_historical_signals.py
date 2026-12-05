#!/usr/bin/env python3
"""
Diagnostic script: Compare raw signal volume between:
- Live data fetched via MockConnector (different lookback lengths)
- Recent slices of historical data (same length)

This helps determine whether the low signal count in live paper trading
is due to:
  A) Not enough history in the default live fetch (120 candles)
  B) Current market conditions
  C) Data quality / formatting differences

Run this before committing to long paper trading sessions.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

import pandas as pd
from trading_bot.config import Config
from trading_bot.connector import MockConnector
from trading_bot.strategy_manager import StrategyManager, prepare_historical_df_for_replay
from trading_bot.strategies.ma_crossover import MovingAverageCrossoverStrategy
from trading_bot.strategies.rsi import RSIStrategy
from trading_bot.strategies.stochastic import StochasticStrategy
from trading_bot.strategies.stochrsi import StochRSIStrategy
from trading_bot.strategies.macd import MACDStrategy
from trading_bot.risk_manager import RiskManager

# Force full diagnostics
import trading_bot.strategy_manager as sm_mod
_original_init = sm_mod.StrategyManager.__init__
def _patched(self, *a, **k):
    _original_init(self, *a, **k)
    self._force_diagnostic_logging = True
sm_mod.StrategyManager.__init__ = _patched

async def fetch_live_data(connector, symbols, timeframe, limit):
    """Fetch recent live data and build the same structure the live path uses."""
    all_ohlcv = []
    for symbol in symbols:
        try:
            candles = await connector.fetch_ohlcv(symbol, timeframe, limit=limit)
            for c in candles:
                all_ohlcv.append((symbol, c))
        except Exception as e:
            print(f"  Error fetching {symbol}: {e}")
    if not all_ohlcv:
        return None

    df = pd.DataFrame([c for _, c in all_ohlcv], columns=['timestamp','open','high','low','close','volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
    df['symbol'] = [s for s, _ in all_ohlcv]
    return df

async def run_strategy_manager_on_df(sm, connector, df, positions):
    """Run generate_all_signals the same way the live path does (no historical_df)."""
    # Temporarily override to use the provided df (hacky but matches live structure)
    # In reality the live path builds df inside generate_all_signals.
    # For fair comparison we call it the normal way after preparing data.
    # Here we use the historical_df path but with freshly fetched data to simulate.
    signals = await sm.generate_all_signals(
        connector,
        positions,
        sm.risk_manager if hasattr(sm, 'risk_manager') else None,
        sm.strategies[0].config if sm.strategies else None,
        historical_df=df
    )
    return signals

async def main():
    print("=" * 70)
    print("LIVE vs HISTORICAL SIGNAL VOLUME DIAGNOSTIC")
    print("=" * 70)
    print(f"Started: {datetime.now().isoformat()}")
    print()

    config = Config()
    symbols = config.WATCHLIST
    timeframe = config.TIMEFRAME or "15m"
    print(f"Symbols: {symbols}")
    print(f"Timeframe: {timeframe}")
    print()

    # Setup minimal StrategyManager (same strategies as live paper)
    risk = RiskManager()
    strategies = [
        MovingAverageCrossoverStrategy(config=config.get_diagnostic_strategy_config(
            short_period=config.SHORT_PERIOD, long_period=config.LONG_PERIOD,
            watchlist=symbols, timeframe=timeframe), risk_manager=risk),
        RSIStrategy(config=config.get_diagnostic_strategy_config(
            rsi_period=config.RSI_PERIOD, watchlist=symbols, timeframe=timeframe), risk_manager=risk),
        StochasticStrategy(config=config.get_diagnostic_strategy_config(
            k_period=config.STOCH_K_PERIOD, d_period=config.STOCH_D_PERIOD,
            watchlist=symbols, timeframe=timeframe), risk_manager=risk),
        StochRSIStrategy(config=config.get_diagnostic_strategy_config(
            stochrsi_rsi_period=config.STOCHRSI_RSI_PERIOD,
            watchlist=symbols, timeframe=timeframe), risk_manager=risk),
        MACDStrategy(config=config.get_diagnostic_strategy_config(
            macd_fast_period=config.MACD_FAST_PERIOD, macd_slow_period=config.MACD_SLOW_PERIOD,
            watchlist=symbols, timeframe=timeframe), risk_manager=risk),
    ]

    sm = StrategyManager(strategies=strategies, signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES)
    sm.risk_manager = risk   # attach for the call

    connector = MockConnector()

    # === Test 1: Live data with default ~120 candle lookback ===
    print("\n--- TEST 1: Live data (default lookback ~120 candles) ---")
    live_df_120 = await fetch_live_data(connector, symbols, timeframe, limit=120)
    if live_df_120 is not None:
        print(f"  Fetched DataFrame shape: {live_df_120.shape}")
        print(f"  Unique symbols: {live_df_120['symbol'].unique().tolist()}")
        live_df_120 = prepare_historical_df_for_replay(live_df_120, watchlist=symbols)
        signals = await sm.generate_all_signals(connector, {}, risk, strategies[0].config, historical_df=live_df_120)
        print(f"  Raw signals returned: {len(signals) if signals else 0}")
    else:
        print("  Failed to fetch live data.")

    # === Test 2: Live data with longer lookback (400 candles) ===
    print("\n--- TEST 2: Live data with longer lookback (400 candles) ---")
    live_df_400 = await fetch_live_data(connector, symbols, timeframe, limit=400)
    if live_df_400 is not None:
        print(f"  Fetched DataFrame shape: {live_df_400.shape}")
        live_df_400 = prepare_historical_df_for_replay(live_df_400, watchlist=symbols)
        signals = await sm.generate_all_signals(connector, {}, risk, strategies[0].config, historical_df=live_df_400)
        print(f"  Raw signals returned: {len(signals) if signals else 0}")
    else:
        print("  Failed to fetch live data.")

    # === Test 3: Recent historical slice (same length as successful replays) ===
    print("\n--- TEST 3: Recent slice from historical parquet (400 candles) ---")
    hist_path = project_root / "data/historical/BTCUSDT_1m.parquet"
    if hist_path.exists():
        hist = pd.read_parquet(hist_path)
        hist = prepare_historical_df_for_replay(hist, watchlist=symbols)
        recent = hist.tail(400 * len(symbols)).copy()  # rough
        print(f"  Historical slice shape: {recent.shape}")
        signals = await sm.generate_all_signals(connector, {}, risk, strategies[0].config, historical_df=recent)
        print(f"  Raw signals returned: {len(signals) if signals else 0}")
    else:
        print("  Historical parquet not found.")

    print("\n" + "=" * 70)
    print("DIAGNOSTIC COMPLETE")
    print("=" * 70)

if __name__ == "__main__":
    asyncio.run(main())
