#!/usr/bin/env python3
"""
Harness signal-stream replay — same signals + execution as test_180day_backtest.

Default mode calls vectorized_backtester.execute_trades() (harness-identical).
Use --paper to route signals through ExecutionEngine for A/B comparison.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.config import Config
from trading_bot.execution_helpers import calculate_performance
from trading_bot.harness_signal_pipeline import prepare_harness_signal_stream
from trading_bot.vectorized_backtester import execute_trades
from scripts.run_historical_paper_replay import (
    _apply_replay_bar_context,
    _format_trade_table,
    build_replay_engine,
)

logger = logging.getLogger(__name__)


def _lookup_bar(df: pd.DataFrame, ts: Any) -> Optional[pd.Series]:
    if ts is None:
        return None
    target = pd.Timestamp(ts)
    col = pd.to_datetime(df["timestamp"], utc=True)
    if target.tzinfo is None:
        target = target.tz_localize("UTC")
    else:
        target = target.tz_convert("UTC")
    matches = df[col == target]
    if matches.empty:
        idx = (col - target).abs().idxmin()
        return df.loc[idx]
    return matches.iloc[0]


def _regime_info_from_signal(d: Dict[str, Any]) -> Dict[str, Any]:
    regime = d.get("regime", {})
    if isinstance(regime, dict):
        return regime
    return {"regime": str(regime)}


def _compute_display_return_pct(trade: dict, side: str) -> float:
    """Return percent (0-100 scale) for trade table display."""
    from trading_bot.models import compute_return_pct

    raw = trade.get("return_pct")
    entry = trade.get("entry_price")
    exit_px = trade.get("exit_price")
    if raw is not None and entry and exit_px:
        # execute_exits stores decimal; ExecutionEngine stores percent.
        if abs(float(raw)) <= 1.0:
            return round(float(raw) * 100, 4)
        return round(float(raw), 4)
    if entry and exit_px:
        return round(
            compute_return_pct(side, float(entry), float(exit_px), as_percentage=True),
            4,
        )
    return 0.0


def _trades_to_closed_records(trades: List[dict]) -> List[dict]:
    records = []
    for i, t in enumerate(trades, 1):
        regime = t.get("regime", {})
        regime_name = regime.get("regime", "unknown") if isinstance(regime, dict) else str(regime)
        side = str(t.get("side", "")).lower()
        if side in ("short", "sell"):
            side = "short"
        elif side:
            side = "long"
        records.append({
            "position_id": f"HARNESS:{i}",
            "symbol": t.get("symbol", "BTCUSDT"),
            "side": side,
            "size": t.get("size"),
            "entry_price": t.get("entry_price"),
            "exit_price": t.get("exit_price"),
            "stop_loss": t.get("sl_price") or t.get("stop_loss"),
            "take_profit": t.get("tp_price") or t.get("take_profit"),
            "exit_reason": t.get("exit_reason", "unknown"),
            "pnl": round(float(t.get("pnl", 0)), 4),
            "return_pct": _compute_display_return_pct(t, side),
            "gross_pnl": t.get("gross_pnl"),
            "funding_paid": t.get("funding_paid"),
            "net_pnl": t.get("net_pnl"),
            "hold_hours": t.get("hold_hours"),
            "strategy": t.get("strategy") or t.get("signal_type"),
            "confidence": t.get("confidence"),
            "regime": regime_name,
            "entry_timestamp": str(t.get("timestamp", "")),
            "exit_timestamp": str(t.get("exit_timestamp", "")),
        })
    return records


def run_execute_trades_replay(
    config: Config,
    df: pd.DataFrame,
    filtered_signals: List[Dict[str, Any]],
    *,
    raw_count: int,
    start: Optional[str],
    end: Optional[str],
    data_file: Optional[str],
    interval: str,
    config_path: str,
) -> dict:
    t0 = datetime.now(timezone.utc)
    trades, unrealized = execute_trades(
        filtered_signals,
        df,
        config.INITIAL_BALANCE,
        config.FEE_RATE,
        config,
        use_regime_adaptation=config.USE_REGIME_ADAPTATION,
        slippage_basis_pct=config.SLIPPAGE_BASIS_PCT,
        slippage_high_vol_multiplier=config.SLIPPAGE_HIGH_VOL_MULTIPLIER,
        slippage_extreme_vol_multiplier=config.SLIPPAGE_EXTREME_VOL_MULTIPLIER,
        signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES,
        exit_on_opposite_signal=config.EXIT_ON_OPPOSITE_SIGNAL,
        check_protective_stops_per_candle=config.CHECK_PROTECTIVE_STOPS_PER_CANDLE,
    )
    perf = calculate_performance(trades, config.INITIAL_BALANCE)
    closed = _trades_to_closed_records(trades)
    exit_reasons = dict(Counter(t.get("exit_reason", "unknown") for t in trades))
    wins = sum(1 for t in trades if float(t.get("pnl", 0)) > 0)
    duration = (datetime.now(timezone.utc) - t0).total_seconds()

    return {
        "mode": "execute_trades",
        "config": config_path,
        "interval": interval,
        "data_file": data_file,
        "window": {"start": start, "end": end},
        "candles": len(df),
        "raw_signals": raw_count,
        "filtered_signals": len(filtered_signals),
        "trades_closed": len(trades),
        "unrealized_positions": len(unrealized),
        "open_positions": len(unrealized),
        "duration_s": round(duration, 1),
        "pnl": {
            "total_realized_pnl": round(perf.get("total_return", 0), 4),
            "total_pnl": round(perf.get("total_return", 0), 4),
            "total_balance": perf.get("final_capital", config.INITIAL_BALANCE),
        },
        "performance": perf,
        "trade_summary": {
            "closed": len(trades),
            "wins": wins,
            "losses": len(trades) - wins,
            "win_rate_pct": round(100 * wins / len(trades), 1) if trades else 0.0,
            "exit_reasons": exit_reasons,
            "total_realized_pnl": round(perf.get("total_return", 0), 4),
        },
        "closed_trades": closed,
        "timestamp": t0.isoformat(),
        "status": "PASS",
    }


async def run_paper_engine_replay(
    config: Config,
    df: pd.DataFrame,
    filtered_signals: List[Dict[str, Any]],
    *,
    raw_count: int,
    start: Optional[str],
    end: Optional[str],
    data_file: Optional[str],
    interval: str,
    config_path: str,
) -> dict:
    os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
    from trading_bot.grc_research_filters import (
        replay_market_window_limit,
        slice_market_window_for_replay,
    )
    from trading_bot.live_signal_filters import (
        apply_live_pre_execution_filters,
        reset_live_filter_state,
    )
    from trading_bot.live_execution_adapter import apply_regime_sl_tp_to_signal
    from trading_bot.models import Signal

    config.ALLOW_CONCURRENT_SAME_SIDE = True
    config.USE_HARNESS_EXECUTION_PATH = True
    engine = build_replay_engine(config)
    engine.execution.min_signal_confidence = 0.0
    connector = engine.connector
    norm_symbol = connector._normalize_symbol(config.WATCHLIST[0].replace("/", ""))
    reset_live_filter_state()
    window_limit = replay_market_window_limit(config)

    t0 = datetime.now(timezone.utc)
    trades_opened = 0
    exits_triggered = 0
    prev_realized = 0.0
    signals_blocked = 0

    for sig_dict in filtered_signals:
        price = float(sig_dict.get("price", 0))
        if price <= 0:
            continue
        bar = _lookup_bar(df, sig_dict.get("timestamp"))
        if bar is not None:
            _apply_replay_bar_context(connector, bar, float(bar["close"]))
        connector.set_mock_price(norm_symbol, price)

        regime_info = _regime_info_from_signal(sig_dict)
        engine.execution.set_regime_info(regime_info)
        engine.strategy.current_regime = regime_info

        sig = Signal.from_dict(sig_dict)
        apply_regime_sl_tp_to_signal(sig, config, regime_info=regime_info)
        bar_ts = sig_dict.get("timestamp")
        bar_now = pd.Timestamp(bar_ts) if bar_ts is not None else None
        if bar_now is not None and bar_now.tzinfo is None:
            bar_now = bar_now.tz_localize("UTC")
        market_window = slice_market_window_for_replay(
            df, bar_ts, limit=window_limit
        )

        kept = await apply_live_pre_execution_filters(
            [sig],
            config,
            connector,
            regime_info,
            open_positions=engine.execution._open_positions,
            now=bar_now,
            market_window=market_window,
        )
        if not kept:
            signals_blocked += 1
            continue

        positions_before = len(await engine.execution.get_positions())
        await engine.execution.process_harness_signal_dict(
            sig_dict, df, regime_info=regime_info
        )
        positions_after = len(await engine.execution.get_positions())
        if positions_after > positions_before:
            trades_opened += positions_after - positions_before
        realized_now = float(getattr(engine.execution, "_realized_pnl", 0.0))
        if realized_now != prev_realized:
            exits_triggered += 1
            prev_realized = realized_now

    duration = (datetime.now(timezone.utc) - t0).total_seconds()
    closed_trades = engine.execution.get_closed_trades()
    pnl = engine.get_pnl()
    exit_reasons = dict(Counter(t.get("exit_reason", "unknown") for t in closed_trades))
    wins = sum(1 for t in closed_trades if float(t.get("pnl", 0)) > 0)

    return {
        "mode": "paper_engine",
        "config": config_path,
        "interval": interval,
        "data_file": data_file,
        "window": {"start": start, "end": end},
        "candles": len(df),
        "raw_signals": raw_count,
        "filtered_signals": len(filtered_signals),
        "signals_blocked_live_filters": signals_blocked,
        "trades_opened": trades_opened,
        "trades_closed": len(closed_trades),
        "exits_triggered": exits_triggered,
        "open_positions": len(await engine.execution.get_positions()),
        "duration_s": round(duration, 1),
        "pnl": pnl,
        "execution_realized_pnl": getattr(engine.execution, "_realized_pnl", 0.0),
        "trade_summary": {
            "closed": len(closed_trades),
            "wins": wins,
            "losses": len(closed_trades) - wins,
            "win_rate_pct": round(100 * wins / len(closed_trades), 1) if closed_trades else 0.0,
            "exit_reasons": exit_reasons,
            "total_realized_pnl": round(sum(float(t.get("pnl", 0)) for t in closed_trades), 4),
        },
        "closed_trades": closed_trades,
        "parity_enabled": getattr(config, "ENABLE_EXECUTION_HELPERS_PARITY", False),
        "harness_execution_path": getattr(config, "USE_HARNESS_EXECUTION_PATH", False),
        "timestamp": t0.isoformat(),
        "status": "PASS",
    }


async def run_harness_replay(
    config_path: str,
    *,
    start: Optional[str],
    end: Optional[str],
    data_file: Optional[str],
    interval: str,
    paper: bool,
) -> dict:
    config = Config(config_path=config_path)
    config.validate()
    symbol = config.WATCHLIST[0].replace("/", "")
    df, raw_signals, filtered_signals = prepare_harness_signal_stream(
        config,
        symbol=symbol,
        interval=interval,
        start_date=start,
        end_date=end,
        data_file=data_file,
    )
    if paper:
        return await run_paper_engine_replay(
            config, df, filtered_signals,
            raw_count=len(raw_signals), start=start, end=end,
            data_file=data_file, interval=interval, config_path=config_path,
        )
    return run_execute_trades_replay(
        config, df, filtered_signals,
        raw_count=len(raw_signals), start=start, end=end,
        data_file=data_file, interval=interval, config_path=config_path,
    )


def main():
    parser = argparse.ArgumentParser(description="Harness signal-stream replay")
    parser.add_argument("--config", default="experiments/configs/paper_stoch_minimal_v0.yaml")
    parser.add_argument("--data-file", default="data/historical/BTCUSDT_1m_2026.csv")
    parser.add_argument("--start", default="2026-01-01")
    parser.add_argument("--end", default="2026-06-06")
    parser.add_argument("--interval", default="15m", help="Match test_180day_backtest (default 15m)")
    parser.add_argument("--paper", action="store_true", help="Use ExecutionEngine instead of execute_trades")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    result = asyncio.run(
        run_harness_replay(
            args.config,
            start=args.start,
            end=args.end,
            data_file=args.data_file,
            interval=args.interval,
            paper=args.paper,
        )
    )

    trade_report = _format_trade_table(result.get("closed_trades", []), [])
    print(trade_report)

    out = Path(args.out) if args.out else ROOT / "logs" / "simplification" / "harness_signal_replay.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        json.dump(result, f, indent=2, default=str)

    summary = {k: v for k, v in result.items() if k != "closed_trades"}
    print(json.dumps(summary, indent=2))
    print(f"\nFull trade ledger ({len(result.get('closed_trades', []))} trades) → {out}")


if __name__ == "__main__":
    main()