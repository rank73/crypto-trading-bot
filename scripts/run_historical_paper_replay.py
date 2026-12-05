#!/usr/bin/env python3
"""
Historical paper replay — walks OHLCV bars through the live paper execution path.

Uses the same SL/TP application, exit checks, and PnL realization as TradeEngine
(replay-mode MockConnector, no live API calls).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys

# Replay must never append to live champion/sacred open ledgers or notify jsonl.
os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
os.environ.setdefault("TRADE_NOTIFY_EVENTS", "0")
os.environ.setdefault("TRADE_NOTIFY_CAP_BLOCK", "0")
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.config import Config
from trading_bot.connector import MockConnector
from trading_bot.engine import TradeEngine
from trading_bot.live_execution_adapter import (
    apply_execution_helpers_to_signal,
    apply_regime_sl_tp_to_signal,
    resolve_account_balance,
)
from trading_bot.risk_manager import RiskManager
from trading_bot.strategy_factory import get_strategies_for_config
from trading_bot.live_signal_filters import reset_live_filter_state
from trading_bot.strategy_manager import StrategyManager, prepare_historical_df_for_replay

logger = logging.getLogger(__name__)


def _format_trade_table(trades: List[dict], open_positions: List[dict]) -> str:
    lines = []
    sep = "=" * 100
    lines.append(sep)
    lines.append("TRADE LEDGER — CLOSED TRADES")
    lines.append(sep)
    if not trades:
        lines.append("(no closed trades)")
    else:
        header = (
            f"{'#':>3}  {'ID':<14} {'Side':<5} {'Entry':>10} {'Exit':>10} "
            f"{'SL':>10} {'TP':>10} {'Reason':<14} {'PnL':>10} {'Ret%':>7}  "
            f"{'SL/TP vs entry':<16}"
        )
        lines.append(header)
        lines.append("-" * len(header))
        total_pnl = 0.0
        wins = 0
        for i, t in enumerate(trades, 1):
            pnl = float(t.get("pnl", 0))
            total_pnl += pnl
            if pnl > 0:
                wins += 1
            sl = t.get("stop_loss")
            tp = t.get("take_profit")
            entry = float(t.get("entry_price", 0))
            side = str(t.get("side", "")).lower()
            sl_s = f"{sl:,.2f}" if sl is not None else "—"
            tp_s = f"{tp:,.2f}" if tp is not None else "—"
            if side == "short":
                sl_hint = "SL above" if sl and entry and sl > entry else "SL below?"
                tp_hint = "TP below" if tp and entry and tp < entry else "TP above?"
            else:
                sl_hint = "SL below" if sl and entry and sl < entry else "SL above?"
                tp_hint = "TP above" if tp and entry and tp > entry else "TP below?"
            lines.append(
                f"{i:>3}  {t.get('position_id', ''):<14} {t.get('side', ''):<5} "
                f"{entry:>10,.2f} {t.get('exit_price', 0):>10,.2f} "
                f"{sl_s:>10} {tp_s:>10} {t.get('exit_reason', ''):<14} "
                f"{pnl:>10,.2f} {t.get('return_pct', 0):>6.2f}%  "
                f"{sl_hint}/{tp_hint}"
            )
        n = len(trades)
        lines.append("-" * len(header))
        lines.append(
            f"Closed: {n} | Wins: {wins} | Losses: {n - wins} | "
            f"Win rate: {100 * wins / n:.1f}% | Total realized PnL: ${total_pnl:,.2f}"
        )
        by_reason: Dict[str, int] = {}
        for t in trades:
            r = t.get("exit_reason", "unknown")
            by_reason[r] = by_reason.get(r, 0) + 1
        lines.append(f"Exit breakdown: {dict(sorted(by_reason.items()))}")

    if open_positions:
        lines.append("")
        lines.append(sep)
        lines.append("OPEN POSITIONS (at end of replay)")
        lines.append(sep)
        for entry in open_positions:
            pos = entry["position"]
            trade = entry.get("trade", {})
            sl = trade.get("stop_loss") or pos.stop_loss
            tp = trade.get("take_profit") or pos.take_profit
            lines.append(
                f"  {entry.get('id')} {pos.side} @ {pos.entry_price:,.2f} | "
                f"SL={sl} TP={tp} | unrealized=${pos.unrealized_pnl:,.2f}"
            )
    lines.append(sep)
    return "\n".join(lines)


async def _open_position_snapshots(engine: TradeEngine) -> List[dict]:
    async with engine.execution._positions_lock:
        return [
            {"id": e["id"], "position": e["position"], "trade": dict(e.get("trade", {}))}
            for e in engine.execution._open_positions
        ]


def _load_ohlcv(path: Path, start: Optional[str], end: Optional[str]) -> pd.DataFrame:
    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
    else:
        df = pd.read_csv(path)

    if "timestamp" not in df.columns and "open_time" in df.columns:
        df = df.rename(columns={"open_time": "timestamp"})

    ts = df["timestamp"]
    if pd.api.types.is_numeric_dtype(ts) and ts.max() > 1e12:
        df["timestamp"] = pd.to_datetime(ts, unit="ms", utc=True, errors="coerce")
    else:
        df["timestamp"] = pd.to_datetime(ts, utc=True, errors="coerce")
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp")

    if start:
        df = df[df["timestamp"] >= pd.Timestamp(start, tz="UTC")]
    if end:
        df = df[df["timestamp"] <= pd.Timestamp(end, tz="UTC")]
    return df.reset_index(drop=True)


def _apply_replay_bar_context(connector: MockConnector, row: Any, bar_price: float) -> None:
    """Inject bar OHLC + timestamp so exits use historical time and intrabar SL/TP."""
    cols = getattr(row, "index", ())
    high = float(row["high"]) if "high" in cols else bar_price
    low = float(row["low"]) if "low" in cols else bar_price
    ts = row["timestamp"] if "timestamp" in cols else None
    connector.set_replay_bar_context(
        close=bar_price,
        high=high,
        low=low,
        timestamp=ts,
    )


def _bar_ts_seconds(ts: Any) -> float:
    if isinstance(ts, pd.Series):
        ts = ts.iloc[0]
    if hasattr(ts, "timestamp"):
        return float(ts.timestamp())
    val = float(ts)
    return val / 1000.0 if val > 1e12 else val


def _window_to_ohlcv_rows(window: pd.DataFrame) -> List[list]:
    rows = []
    w = window.reset_index() if "timestamp" not in window.columns else window.copy()
    if "timestamp" not in w.columns and "index" in w.columns:
        w = w.rename(columns={"index": "timestamp"})
    for idx, row in w.iterrows():
        ts = row["timestamp"] if "timestamp" in row.index else idx
        rows.append([
            _bar_ts_seconds(ts),
            float(row["open"]),
            float(row["high"]),
            float(row["low"]),
            float(row["close"]),
            float(row.get("volume", 0.0)),
        ])
    return rows


def build_replay_engine(config: Config) -> TradeEngine:
    risk_manager = RiskManager(
        max_position_value_usdt=config.MAX_POSITION_VALUE_USDT,
        max_total_exposure=config.MAX_TOTAL_EXPOSURE,
        balance=config.BALANCE,
        risk_percentage=config.RISK_PERCENTAGE,
    )
    strategies = get_strategies_for_config(config, risk_manager=risk_manager)
    yaml_cfg = getattr(config, "_yaml_config", None)
    if yaml_cfg:
        for strategy in strategies:
            strategy.full_config = yaml_cfg
    for strategy in strategies:
        strategy._signals_received = strategy.warmup_signals

    strategy_manager = StrategyManager(
        watchlist=config.WATCHLIST,
        strategies=strategies,
        signal_cooldown_minutes=0,
    )
    strategy_manager.config = config

    connector = MockConnector(
        initial_balance=config.INITIAL_BALANCE,
        fee_rate=config.FEE_RATE,
    )
    connector.enable_replay_mode(True)

    return TradeEngine(
        config=config,
        risk_manager=risk_manager,
        strategy=strategy_manager,
        market_data_interval=0,
        strategy_signal_interval=0,
        connector=connector,
    )


async def _process_bar(
    engine: TradeEngine,
    window: pd.DataFrame,
    bar_price: float,
    symbol: str,
) -> Dict[str, Any]:
    """One historical bar through the paper execution path."""
    connector = engine.connector
    norm_symbol = connector._normalize_symbol(symbol)
    bar_row = window.iloc[-1]
    connector.set_mock_price(norm_symbol, bar_price)
    _apply_replay_bar_context(connector, bar_row, bar_price)
    connector.set_replay_ohlcv(norm_symbol, _window_to_ohlcv_rows(window))

    engine.strategy.clear_signal_cache()

    # Harness parity: protective stops checked on signal events only, not every bar.
    current_positions = await engine.execution.get_positions_by_symbol()

    signals = await engine.strategy.generate_all_signals(
        connector=None,
        current_positions=current_positions,
        risk_manager=engine.risk_manager,
        config=engine.config,
        historical_df=window,
    ) or []

    regime_info = getattr(engine.strategy, "current_regime", None)
    engine.execution.set_regime_info(regime_info)

    for sig in signals:
        apply_regime_sl_tp_to_signal(sig, engine.config, regime_info=regime_info)

    if getattr(engine.config, "ENABLE_EXECUTION_HELPERS_PARITY", False):
        from trading_bot.live_signal_filters import apply_live_pre_execution_filters

        bar_ts = bar_row["timestamp"] if "timestamp" in bar_row.index else None
        for sig in signals:
            if getattr(sig, "timestamp", None) is None and bar_ts is not None:
                sig.timestamp = (
                    bar_ts.to_pydatetime() if hasattr(bar_ts, "to_pydatetime") else bar_ts
                )

        bar_now = pd.Timestamp(bar_ts) if bar_ts is not None else None
        if bar_now is not None and bar_now.tzinfo is None:
            bar_now = bar_now.tz_localize("UTC")
        mw = None
        if all(c in window.columns for c in ("open", "high", "low", "close")):
            mw = window[["open", "high", "low", "close"]].copy()
            if "volume" in window.columns:
                mw["volume"] = window["volume"]

        signals = await apply_live_pre_execution_filters(
            signals,
            engine.config,
            connector,
            regime_info,
            open_positions=engine.execution._open_positions,
            now=bar_now,
            market_window=mw,
        )
        balance = resolve_account_balance(engine.config, engine.risk_manager)
        for sig in signals:
            apply_execution_helpers_to_signal(sig, engine.config, balance, regime_info=regime_info)

    if signals:
        await engine.execution.check_exits_for_incoming_signals(signals, regime_info=regime_info)
        await engine.execution.execute_signals(signals)

    return {
        "signals": len(signals),
        "open_positions": len(await engine.execution.get_positions()),
    }


async def run_replay(
    config_path: str,
    data_path: str,
    *,
    start: Optional[str],
    end: Optional[str],
    window_bars: int,
    sample_every: int,
    max_bars: int,
) -> dict:
    config = Config(config_path=config_path)
    config.validate()
    reset_live_filter_state()
    engine = build_replay_engine(config)

    df = _load_ohlcv(Path(data_path), start, end)
    df = prepare_historical_df_for_replay(df, watchlist=config.WATCHLIST)
    if "timestamp" not in df.columns:
        df = df.reset_index()
        if df.columns[0] != "timestamp":
            df = df.rename(columns={df.columns[0]: "timestamp"})
    symbol = config.WATCHLIST[0]

    t0 = datetime.now(timezone.utc)
    bars_processed = 0
    total_signals = 0
    trades_opened = 0
    exits_triggered = 0
    prev_realized = 0.0

    for ptr in range(window_bars, len(df), sample_every):
        if max_bars and bars_processed >= max_bars:
            break

        window = df.iloc[max(0, ptr - window_bars): ptr + 1].copy()
        bar_price = float(window["close"].iloc[-1]) if "close" in window.columns else float(window.iloc[-1]["close"])
        positions_before = len(await engine.execution.get_positions())

        bar_stats = await _process_bar(engine, window, bar_price, symbol)
        total_signals += bar_stats["signals"]
        bars_processed += 1

        positions_after = len(await engine.execution.get_positions())
        if positions_after > positions_before:
            trades_opened += positions_after - positions_before
        realized_now = float(getattr(engine.execution, "_realized_pnl", 0.0))
        if realized_now != prev_realized:
            exits_triggered += 1
            prev_realized = realized_now

        if bars_processed % 500 == 0:
            pnl = engine.get_pnl()
            logger.info(
                f"Bar {bars_processed} @ {window['timestamp'].iloc[-1]} | "
                f"signals={total_signals} | open={bar_stats['open_positions']} | "
                f"pnl={pnl.get('total_pnl', 0):.2f}"
            )

    # Harness leaves end-of-window positions open (unrealized); no bar-by-bar flush.
    flush_bars = 0

    duration = (datetime.now(timezone.utc) - t0).total_seconds()
    pnl = engine.get_pnl()
    open_positions = await engine.execution.get_positions()
    closed_trades = engine.execution.get_closed_trades()
    open_snapshots = await _open_position_snapshots(engine)

    exit_reasons: Dict[str, int] = {}
    for t in closed_trades:
        r = t.get("exit_reason", "unknown")
        exit_reasons[r] = exit_reasons.get(r, 0) + 1

    wins = sum(1 for t in closed_trades if float(t.get("pnl", 0)) > 0)
    closed_n = len(closed_trades)

    return {
        "config": config_path,
        "data": data_path,
        "bars_processed": bars_processed,
        "exit_flush_bars": flush_bars,
        "total_signals": total_signals,
        "trades_opened": trades_opened,
        "trades_closed": closed_n,
        "exits_triggered": exits_triggered,
        "open_positions": len(open_positions),
        "duration_s": round(duration, 1),
        "pnl": pnl,
        "execution_realized_pnl": getattr(engine.execution, "_realized_pnl", 0.0),
        "trade_summary": {
            "closed": closed_n,
            "wins": wins,
            "losses": closed_n - wins,
            "win_rate_pct": round(100 * wins / closed_n, 1) if closed_n else 0.0,
            "exit_reasons": exit_reasons,
            "total_realized_pnl": round(
                sum(float(t.get("pnl", 0)) for t in closed_trades), 4
            ),
        },
        "closed_trades": closed_trades,
        "parity_enabled": getattr(config, "ENABLE_EXECUTION_HELPERS_PARITY", False),
        "timestamp": t0.isoformat(),
        "status": "PASS",
        "_open_snapshots": open_snapshots,
    }


def main():
    parser = argparse.ArgumentParser(description="Historical paper replay harness")
    parser.add_argument("--config", default="experiments/configs/paper_stoch_minimal_v0.yaml")
    parser.add_argument("--data", default="data/historical/BTCUSDT_1m_2026.csv")
    parser.add_argument("--start", default="2026-01-01")
    parser.add_argument("--end", default="2026-06-06")
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--sample-every",
        type=int,
        default=1,
        help="Process every Nth bar (1 = full fidelity exit checks)",
    )
    parser.add_argument(
        "--max-bars",
        type=int,
        default=0,
        help="Cap sampled bars (0 = no cap, full window)",
    )
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    result = asyncio.run(
        run_replay(
            args.config,
            args.data,
            start=args.start,
            end=args.end,
            window_bars=args.window_bars,
            sample_every=args.sample_every,
            max_bars=args.max_bars,
        )
    )

    open_snapshots = result.pop("_open_snapshots", [])
    trade_report = _format_trade_table(result.get("closed_trades", []), open_snapshots)
    print(trade_report)

    out = Path(args.out) if args.out else ROOT / "logs" / "simplification" / "historical_paper_replay.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        json.dump(result, f, indent=2, default=str)

    print(json.dumps({k: v for k, v in result.items() if k != "closed_trades"}, indent=2))
    print(f"\nFull trade ledger ({len(result.get('closed_trades', []))} trades) → {out}")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()