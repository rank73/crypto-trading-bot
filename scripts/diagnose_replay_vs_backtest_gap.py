#!/usr/bin/env python3
"""
Diagnose trade-frequency gap between historical paper replay and vectorized backtest.

Quantifies root causes: signal volume, filter losses, position blocking, exit semantics.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.config import Config
from trading_bot.connector import MockConnector
from trading_bot.engine import TradeEngine
from trading_bot.execution_helpers import check_exit_conditions_for_position
from trading_bot.live_execution_adapter import (
    apply_execution_helpers_to_signal,
    apply_regime_sl_tp_to_signal,
    resolve_account_balance,
)
from trading_bot.models import Position
from trading_bot.risk_manager import RiskManager
from trading_bot.strategy_factory import get_strategies_for_config
from trading_bot.strategy_manager import StrategyManager, prepare_historical_df_for_replay
from trading_bot.strategies.helpers.strategy_runners import run_stochastic_strategy_vectorized
from trading_bot.vectorized_backtester import run_backtest

from scripts.run_historical_paper_replay import (
    _load_ohlcv,
    _process_bar,
    build_replay_engine,
)


@dataclass
class ReplayDiag:
    bars_sampled: int = 0
    raw_signals: int = 0
    post_strategy_signals: int = 0
    post_parity_signals: int = 0
    blocked_duplicate_position: int = 0
    blocked_risk: int = 0
    blocked_low_confidence: int = 0
    entries_attempted: int = 0
    entries_opened: int = 0
    exits_on_close: int = 0
    exits_on_low_would_hit: int = 0
    exits_on_high_would_hit: int = 0
    first_entry_bar: Optional[int] = None
    first_entry_price: Optional[float] = None
    first_entry_sl: Optional[float] = None
    first_entry_tp: Optional[float] = None
    bars_with_open_position: int = 0
    signal_bars: int = 0


async def _replay_diag(
    config_path: str,
    data_path: str,
    *,
    start: str,
    end: str,
    window_bars: int,
    sample_every: int,
    max_bars: int,
) -> ReplayDiag:
    config = Config(config_path=config_path)
    config.validate()
    engine = build_replay_engine(config)
    diag = ReplayDiag()

    df = _load_ohlcv(Path(data_path), start, end)
    df = prepare_historical_df_for_replay(df, watchlist=config.WATCHLIST)
    if "timestamp" not in df.columns:
        df = df.reset_index()
        if df.columns[0] != "timestamp":
            df = df.rename(columns={df.columns[0]: "timestamp"})
    symbol = config.WATCHLIST[0]

    for ptr in range(window_bars, len(df), sample_every):
        if max_bars and diag.bars_sampled >= max_bars:
            break

        window = df.iloc[max(0, ptr - window_bars): ptr + 1].copy()
        bar_price = float(window["close"].iloc[-1])
        bar_low = float(window["low"].iloc[-1])
        bar_high = float(window["high"].iloc[-1])

        connector = engine.connector
        norm_symbol = connector._normalize_symbol(symbol)
        connector.set_mock_price(norm_symbol, bar_price)

        positions_before = await engine.execution.get_positions()
        if positions_before:
            diag.bars_with_open_position += 1
            pos = positions_before[norm_symbol]
            trade = engine.execution._position_trades.get(norm_symbol, {})
            regime = trade.get("regime", getattr(engine.strategy, "current_regime", None) or {})

            for price, label in (
                (bar_price, "close"),
                (bar_low, "low"),
                (bar_high, "high"),
            ):
                exit_result = check_exit_conditions_for_position(
                    position=pos,
                    trade=trade,
                    signal_price=price,
                    regime=regime if isinstance(regime, dict) else {"regime": regime},
                    use_regime_adaptation=getattr(config, "USE_REGIME_ADAPTATION", True),
                    check_protective_stops_per_candle=True,
                    trailing_stop_trail_distance_pct=2.0,
                    trailing_stop_activation_pct=1.0,
                    exit_on_opposite_signal=False,
                    signal_side=None,
                )
                if exit_result:
                    if label == "close":
                        diag.exits_on_close += 1
                    elif label == "low":
                        diag.exits_on_low_would_hit += 1
                    else:
                        diag.exits_on_high_would_hit += 1

        # Raw stochastic signals (full window vs current bar)
        yaml_cfg = getattr(config, "_yaml_config", None)
        full = run_stochastic_strategy_vectorized(
            window, symbol,
            k_period=config.k_period if hasattr(config, "k_period") else 10,
            d_period=config.d_period if hasattr(config, "d_period") else 3,
            oversold_level=getattr(config, "stochastic_oversold_level", 25),
            overbought_level=getattr(config, "stochastic_overbought_level", 75),
            config=yaml_cfg,
            current_bar_only=False,
        )
        current = run_stochastic_strategy_vectorized(
            window, symbol,
            k_period=config.k_period if hasattr(config, "k_period") else 10,
            d_period=config.d_period if hasattr(config, "d_period") else 3,
            oversold_level=getattr(config, "stochastic_oversold_level", 25),
            overbought_level=getattr(config, "stochastic_overbought_level", 75),
            config=yaml_cfg,
            current_bar_only=True,
        )
        diag.raw_signals += len(full.get("signals", []))
        if current.get("signals"):
            diag.signal_bars += 1

        engine.strategy.clear_signal_cache()
        await engine.execution._fetch_market_data()
        current_positions = {sym: pos for sym, pos in (await engine.execution.get_positions()).items()}

        signals = await engine.strategy.generate_all_signals(
            connector=None,
            current_positions=current_positions,
            risk_manager=engine.risk_manager,
            config=engine.config,
            historical_df=window,
        ) or []
        diag.post_strategy_signals += len(signals)

        regime_info = getattr(engine.strategy, "current_regime", None)
        for sig in signals:
            apply_regime_sl_tp_to_signal(sig, engine.config, regime_info=regime_info)

        pre_parity = len(signals)
        if getattr(config, "ENABLE_EXECUTION_HELPERS_PARITY", False):
            from trading_bot.live_signal_filters import apply_live_pre_execution_filters

            signals = await apply_live_pre_execution_filters(
                signals, engine.config, connector, regime_info
            )
            balance = resolve_account_balance(engine.config, engine.risk_manager)
            for sig in signals:
                apply_execution_helpers_to_signal(sig, engine.config, balance, regime_info=regime_info)
        diag.post_parity_signals += len(signals)
        if pre_parity and not signals:
            pass  # parity filtered

        for sig in signals:
            if sig.confidence < engine.execution.min_signal_confidence:
                diag.blocked_low_confidence += 1
                continue
            nsym = connector._normalize_symbol(sig.symbol)
            if nsym in (await engine.execution.get_positions()):
                existing = (await engine.execution.get_positions())[nsym]
                if existing.side == sig.side:
                    diag.blocked_duplicate_position += 1
                    continue
            is_valid, _ = engine.risk_manager.check_risk_limits(sig.symbol, sig.size, sig.price)
            if not is_valid:
                diag.blocked_risk += 1
                continue
            diag.entries_attempted += 1

        pos_before_n = len(await engine.execution.get_positions())
        if signals:
            await engine.execution.check_exits_for_incoming_signals(signals, regime_info=regime_info)
            await engine.execution.execute_signals(signals)
        pos_after = await engine.execution.get_positions()

        if len(pos_after) > pos_before_n and diag.first_entry_bar is None:
            diag.first_entry_bar = diag.bars_sampled
            p = pos_after[norm_symbol]
            diag.first_entry_price = p.entry_price
            diag.first_entry_sl = p.stop_loss
            diag.first_entry_tp = p.take_profit
            diag.entries_opened += 1
        elif len(pos_after) > pos_before_n:
            diag.entries_opened += len(pos_after) - pos_before_n

        diag.bars_sampled += 1

    return diag


def _backtest_signal_stats(config_path: str, data_path: str, start: str, end: str) -> Dict[str, Any]:
    config = Config(config_path=config_path)
    symbol = config.WATCHLIST[0].replace("/", "")

    result = run_backtest(
        config=config,
        symbol=symbol,
        data_file=Path(data_path).name,
        start_date=pd.Timestamp(start),
        end_date=pd.Timestamp(end),
    )
    trades = result.get("trades", [])
    signals = result.get("signals", [])
    perf = result.get("performance", {})
    exit_reasons = defaultdict(int)
    for t in trades:
        exit_reasons[t.get("exit_reason", "unknown")] += 1

    return {
        "raw_signals": len(signals),
        "trades": len(trades),
        "performance": perf,
        "exit_reasons": dict(exit_reasons),
    }


async def main():
    config_path = "experiments/configs/paper_stoch_minimal_v0.yaml"
    data_path = "data/historical/BTCUSDT_1m_2026.csv"
    start, end = "2026-01-01", "2026-06-06"
    sample_every = 1
    max_bars = 0
    window_bars = 120

    print("=" * 72)
    print("REPLAY vs BACKTEST TRADE FREQUENCY DIAGNOSTIC")
    print("=" * 72)

    bt = _backtest_signal_stats(config_path, data_path, start, end)
    print("\n[BACKTEST] same window")
    print(f"  Signals in pipeline: {bt['raw_signals']}")
    print(f"  Closed trades:       {bt['trades']}")
    print(f"  Exit reasons:        {bt['exit_reasons']}")
    print(f"  Performance:         {bt['performance']}")

    replay = await _replay_diag(
        config_path, data_path,
        start=start, end=end,
        window_bars=window_bars,
        sample_every=sample_every,
        max_bars=max_bars,
    )
    print(f"\n[REPLAY] sample_every={sample_every}, max_bars={max_bars}")
    print(f"  Bars sampled:              {replay.bars_sampled}")
    print(f"  Bars with open position:   {replay.bars_with_open_position}")
    print(f"  Bars with current-bar sig: {replay.signal_bars}")
    print(f"  Stoch signals (full window per bar): {replay.raw_signals}")
    print(f"  Post strategy_manager:     {replay.post_strategy_signals}")
    print(f"  Post parity filters:       {replay.post_parity_signals}")
    print(f"  Blocked (dup position):    {replay.blocked_duplicate_position}")
    print(f"  Blocked (risk):            {replay.blocked_risk}")
    print(f"  Blocked (low confidence):  {replay.blocked_low_confidence}")
    print(f"  Entries attempted:         {replay.entries_attempted}")
    print(f"  Entries opened:            {replay.entries_opened}")
    print(f"  SL would hit on bar LOW:   {replay.exits_on_low_would_hit} bar-checks")
    print(f"  SL would hit on bar CLOSE: {replay.exits_on_close} bar-checks")
    print(f"  TP would hit on bar HIGH:  {replay.exits_on_high_would_hit} bar-checks")
    if replay.first_entry_bar is not None:
        print(f"  First entry @ bar {replay.first_entry_bar}: "
              f"price={replay.first_entry_price:.2f} SL={replay.first_entry_sl} TP={replay.first_entry_tp}")

    out = {
        "backtest": bt,
        "replay": replay.__dict__,
        "config": config_path,
        "window": {"start": start, "end": end, "sample_every": sample_every, "max_bars": max_bars},
    }
    out_path = ROOT / "logs" / "simplification" / "replay_vs_backtest_diagnostic.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    asyncio.run(main())