#!/usr/bin/env python3
"""
Counterfactual replay — Jul 6 2026 UK afternoon dip (11:00–17:00 UTC).

Compares fixed filter stack (single emit_once) vs the pre-fix double emit_once bug,
starting from champion's two restored bear_chop longs.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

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
from trading_bot.live_execution_adapter import (
    apply_execution_helpers_to_signal,
    apply_regime_sl_tp_to_signal,
    resolve_account_balance,
)
from trading_bot.live_signal_filters import (
    LiveFilterState,
    apply_live_pre_execution_filters,
    apply_live_signal_emit_once,
    reset_live_filter_state,
)
from trading_bot.models import Position
from trading_bot.strategy_manager import prepare_historical_df_for_replay

from scripts.run_historical_paper_replay import (  # noqa: E402
    _apply_replay_bar_context,
    _window_to_ohlcv_rows,
    build_replay_engine,
)

DEFAULT_CFG = "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak.yaml"
DYNAMIC_CFG = (
    "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"
)
WINDOW_START = "2026-07-06 11:00:00+00:00"
WINDOW_END = "2026-07-06 17:00:00+00:00"
WARMUP_START = "2026-07-05 00:00:00+00:00"

# Live champion HMM at dip time (logs 2026-07-06 13:30 UTC).
LIVE_REGIME_AT_DIP = {
    "regime": "bear_trend",
    "hmm_label": 1,
    "source": "live_champion_logs",
}

SEED_POSITIONS = [
    {
        "id": "BTC/USDT:1",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_price": 63149.9396,
        "size": 0.004750598367951567,
        "entry_timestamp": "2026-07-05T10:30:00+00:00",
        "regime": "bear_chop",
    },
    {
        "id": "BTC/USDT:2",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_price": 63087.2898,
        "size": 0.004612513885237475,
        "entry_timestamp": "2026-07-05T10:15:00+00:00",
        "regime": "bear_chop",
    },
]


def _fetch_15m_ohlcv(start: str, end: str) -> pd.DataFrame:
    import ccxt

    ex = ccxt.binance({"enableRateLimit": True})
    start_ms = int(pd.Timestamp(start).timestamp() * 1000)
    end_ms = int(pd.Timestamp(end).timestamp() * 1000)
    rows: List[list] = []
    cursor = start_ms
    while cursor < end_ms:
        batch = ex.fetch_ohlcv("BTC/USDT", "15m", since=cursor, limit=1000)
        if not batch:
            break
        rows.extend(batch)
        cursor = batch[-1][0] + 1
        if batch[-1][0] >= end_ms:
            break
    df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.drop_duplicates("timestamp").sort_values("timestamp")
    df = df[(df["timestamp"] >= pd.Timestamp(start)) & (df["timestamp"] <= pd.Timestamp(end))]
    return df.reset_index(drop=True)


def _seed_open_positions(
    engine: Any,
    bar_price: float,
    seed_positions: Optional[List[dict]] = None,
) -> None:
    engine.execution._open_positions.clear()
    for row in seed_positions or SEED_POSITIONS:
        pos = Position(
            symbol=row["symbol"],
            side=row["side"],
            size=row["size"],
            entry_price=row["entry_price"],
        )
        pos.update_price(bar_price)
        pos.layer_regime = row["regime"]
        engine.execution._open_positions.append(
            {
                "id": row["id"],
                "position": pos,
                "trade": {
                    "symbol": row["symbol"],
                    "side": row["side"],
                    "size": row["size"],
                    "entry_price": row["entry_price"],
                    "entry_timestamp": row["entry_timestamp"],
                    "regime": {"regime": row["regime"]},
                    "strategy": "Weighted_Vote",
                },
            }
        )


def _signal_brief(sig: Any) -> dict:
    return {
        "symbol": sig.symbol,
        "side": sig.side,
        "price": float(sig.price),
        "confidence": round(float(sig.confidence), 3),
        "strategy": getattr(sig, "strategy_name", ""),
        "timestamp": str(getattr(sig, "timestamp", "")),
        "slot_release_position_id": getattr(sig, "slot_release_position_id", None),
    }


async def _filter_signals(
    engine: Any,
    signals: List[Any],
    connector: Any,
    regime_info: Optional[dict],
    *,
    double_emit_once: bool,
    filter_state: LiveFilterState,
    bar_now: Optional[pd.Timestamp] = None,
    market_window: Optional[pd.DataFrame] = None,
) -> List[Any]:
    """Replay-accurate filter stack — uses bar timestamp as freshness reference (not wall clock)."""
    if not signals:
        return []

    from trading_bot.execution_helpers import (
        apply_research_entry_context_filters,
        filter_signals_by_regime_strategy_blacklist,
    )
    from trading_bot.live_signal_filters import (
        _signals_to_dicts,
        apply_allow_short_trading_filter,
        apply_live_regime_confidence_filter,
        apply_live_regime_entry_guards,
        apply_live_signal_cooldown,
        apply_live_signal_freshness_filter,
    )
    from trading_bot.micro_confirmation import (
        apply_micro_confirmation_filters,
        micro_confirmation_enabled,
    )

    working = list(signals)
    regime_info = regime_info or getattr(engine.strategy, "current_regime", None)
    ref_now = bar_now or pd.Timestamp.now(tz="UTC")
    if ref_now.tzinfo is None:
        ref_now = ref_now.tz_localize("UTC")

    working = apply_live_signal_freshness_filter(
        working, engine.config, now=ref_now, soak_metrics=None
    )
    if double_emit_once:
        working = apply_live_signal_emit_once(working, filter_state)
    working = apply_live_signal_emit_once(working, filter_state)
    if not working:
        return []

    for sig in working:
        apply_regime_sl_tp_to_signal(sig, engine.config, regime_info=regime_info)

    dicts = _signals_to_dicts(working, regime_info)
    dicts = apply_research_entry_context_filters(dicts, engine.config)
    dicts = filter_signals_by_regime_strategy_blacklist(
        dicts, getattr(engine.config, "REGIME_STRATEGY_BLACKLIST", {}) or {}
    )
    dicts = apply_live_signal_cooldown(dicts, engine.config, filter_state, regime_info)
    dicts = apply_live_regime_confidence_filter(dicts, engine.config, regime_info)

    def _side_key(side: str) -> str:
        return "LONG" if str(side).lower() in ("long", "buy") else "SHORT"

    kept = {(d["symbol"], _side_key(d.get("side", ""))) for d in dicts}
    filtered = [s for s in working if (s.symbol, _side_key(s.side)) in kept]

    micro_service = getattr(engine.config, "_micro_confirmation_service", None)
    if micro_confirmation_enabled(engine.config) and micro_service is not None:
        filtered = await apply_micro_confirmation_filters(
            filtered,
            engine.config,
            connector,
            micro_service,
            open_positions=engine.execution._open_positions,
            regime_info=regime_info,
        )

    filtered = apply_allow_short_trading_filter(filtered, engine.config)
    filtered = apply_live_regime_entry_guards(
        filtered,
        engine.config,
        regime_info,
        open_positions=engine.execution._open_positions,
        market_window=market_window,
    )

    if filtered:
        balance = resolve_account_balance(engine.config, engine.risk_manager)
        for sig in filtered:
            apply_execution_helpers_to_signal(sig, engine.config, balance, regime_info=regime_info)
    return filtered


async def _process_bar_variant(
    engine: Any,
    window: pd.DataFrame,
    bar_price: float,
    symbol: str,
    *,
    double_emit_once: bool,
    filter_state: LiveFilterState,
    execute: bool,
    regime_info: Optional[dict] = None,
) -> Dict[str, Any]:
    connector = engine.connector
    norm_symbol = connector._normalize_symbol(symbol)
    bar_row = window.iloc[-1]
    connector.set_mock_price(norm_symbol, bar_price)
    _apply_replay_bar_context(connector, bar_row, bar_price)
    connector.set_replay_ohlcv(norm_symbol, _window_to_ohlcv_rows(window))
    engine.strategy.clear_signal_cache()

    regime_info = regime_info or LIVE_REGIME_AT_DIP
    engine.execution.set_regime_info(regime_info)
    if hasattr(engine.strategy, "current_regime"):
        engine.strategy.current_regime = regime_info

    current_positions = await engine.execution.get_positions_by_symbol()
    raw_signals = await engine.strategy.generate_all_signals(
        connector=None,
        current_positions=current_positions,
        risk_manager=engine.risk_manager,
        config=engine.config,
        historical_df=window,
    ) or []

    bar_ts = bar_row["timestamp"] if "timestamp" in bar_row.index else None
    for sig in raw_signals:
        if bar_ts is not None:
            sig.timestamp = bar_ts.to_pydatetime() if hasattr(bar_ts, "to_pydatetime") else bar_ts

    bar_now = pd.Timestamp(bar_ts) if bar_ts is not None else None
    if bar_now is not None and bar_now.tzinfo is None:
        bar_now = bar_now.tz_localize("UTC")

    positions_before = len(engine.execution._open_positions)
    mw = None
    if all(c in window.columns for c in ("open", "high", "low", "close")):
        mw = window[["open", "high", "low", "close"]].copy()
        if "volume" in window.columns:
            mw["volume"] = window["volume"]

    filtered = await _filter_signals(
        engine,
        raw_signals,
        connector,
        regime_info,
        double_emit_once=double_emit_once,
        filter_state=filter_state,
        bar_now=bar_now,
        market_window=mw,
    )

    entries_opened = 0
    if execute and filtered:
        await engine.execution.check_exits_for_incoming_signals(filtered, regime_info=regime_info)
        await engine.execution.execute_signals(filtered)
        entries_opened = len(engine.execution._open_positions) - positions_before

    return {
        "bar_time": str(bar_ts),
        "close": bar_price,
        "raw_count": len(raw_signals),
        "raw": [_signal_brief(s) for s in raw_signals],
        "filtered_count": len(filtered),
        "filtered": [_signal_brief(s) for s in filtered],
        "entries_opened": max(0, entries_opened),
        "open_positions": len(engine.execution._open_positions),
    }


def _summarize_path(events: List[dict], label: str, *, closed: int, open_end: int, pnl: dict) -> dict:
    entry_bars = [e for e in events if e["entries_opened"] > 0]
    signal_bars = [e for e in events if e["filtered_count"] > 0]
    raw_signal_bars = [e for e in events if e["raw_count"] > 0]
    return {
        "label": label,
        "bars": len(events),
        "bars_with_raw_signals": len(raw_signal_bars),
        "bars_with_filtered_signals": len(signal_bars),
        "bars_with_entries": len(entry_bars),
        "entries_opened": sum(e["entries_opened"] for e in events),
        "entry_events": entry_bars,
        "signal_events": signal_bars,
        "closed_trades": closed,
        "open_positions_end": open_end,
        "pnl": pnl,
        "events": events,
    }


async def _run_single_path(
    config: Config,
    df: pd.DataFrame,
    bar_indices: List[int],
    symbol: str,
    *,
    window_bars: int,
    double_emit_once: bool,
    label: str,
    regime_info: Optional[dict] = None,
    seed_positions: Optional[List[dict]] = None,
) -> dict:
    reset_live_filter_state()
    engine = build_replay_engine(config)
    first_idx = bar_indices[0] if bar_indices else window_bars
    seed_price = float(df["close"].iloc[first_idx - 1])
    _seed_open_positions(engine, seed_price, seed_positions=seed_positions)
    state = LiveFilterState()

    events: List[dict] = []
    for idx in bar_indices:
        window = df.iloc[max(0, idx - window_bars): idx + 1].copy()
        bar_price = float(window["close"].iloc[-1])
        event = await _process_bar_variant(
            engine,
            window,
            bar_price,
            symbol,
            double_emit_once=double_emit_once,
            filter_state=state,
            execute=True,
            regime_info=regime_info,
        )
        events.append(event)

    closed = len(engine.execution.get_closed_trades())
    open_end = len(await engine.execution.get_positions())
    pnl = engine.get_pnl()
    return _summarize_path(
        events,
        label,
        closed=closed,
        open_end=open_end,
        pnl=pnl,
    )


def _prepare_replay_df(config_path: str, warmup_start: str, window_end: str) -> tuple:
    config = Config(config_path=config_path)
    config.validate()
    df = _fetch_15m_ohlcv(warmup_start, window_end)
    df = prepare_historical_df_for_replay(df, watchlist=config.WATCHLIST)
    if "timestamp" not in df.columns:
        df = df.reset_index()
        if df.columns[0] != "timestamp":
            df = df.rename(columns={df.columns[0]: "timestamp"})
    df = df.reset_index(drop=True)
    return config, df


async def run_counterfactual(
    config_path: str,
    *,
    window_start: str,
    window_end: str,
    warmup_start: str,
    window_bars: int,
    include_buggy: bool = True,
) -> dict:
    config, df = _prepare_replay_df(config_path, warmup_start, window_end)
    symbol = config.WATCHLIST[0]

    start_ts = pd.Timestamp(window_start)
    end_ts = pd.Timestamp(window_end)
    bar_indices = [
        i
        for i in range(window_bars, len(df))
        if start_ts <= df["timestamp"].iloc[i] <= end_ts
    ]

    first_idx = bar_indices[0] if bar_indices else window_bars
    seed_price = float(df["close"].iloc[first_idx - 1])

    fixed = await _run_single_path(
        config,
        df,
        bar_indices,
        symbol,
        window_bars=window_bars,
        double_emit_once=False,
        label="fixed_emit_once",
    )

    result: Dict[str, Any] = {
        "window_utc": {"start": window_start, "end": window_end},
        "window_uk": {
            "start": "12:00 BST = 11:00 UTC",
            "dip": "14:30 BST = 13:30 UTC",
            "end": "18:00 BST = 17:00 UTC",
        },
        "config": config_path,
        "seed_positions": SEED_POSITIONS,
        "seed_price_at_window_start": seed_price,
        "live_regime_assumption": LIVE_REGIME_AT_DIP,
        "fixed": fixed,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    if include_buggy:
        buggy = await _run_single_path(
            config,
            df,
            bar_indices,
            symbol,
            window_bars=window_bars,
            double_emit_once=True,
            label="double_emit_once_bug",
        )
        result["buggy"] = buggy

    return result


async def run_guard_comparison(
    baseline_cfg: str,
    dynamic_cfg: str,
    *,
    window_start: str,
    window_end: str,
    warmup_start: str,
    window_bars: int,
    regime_info: Optional[dict] = None,
    seed_positions: Optional[List[dict]] = None,
    df: Optional[pd.DataFrame] = None,
) -> dict:
    if df is None:
        _, df = _prepare_replay_df(baseline_cfg, warmup_start, window_end)
    baseline_config = Config(config_path=baseline_cfg)
    baseline_config.validate()
    dynamic_config = Config(config_path=dynamic_cfg)
    dynamic_config.validate()
    symbol = baseline_config.WATCHLIST[0]
    regime = regime_info or LIVE_REGIME_AT_DIP
    seeds = seed_positions or SEED_POSITIONS

    start_ts = pd.Timestamp(window_start)
    end_ts = pd.Timestamp(window_end)
    bar_indices = [
        i
        for i in range(window_bars, len(df))
        if start_ts <= df["timestamp"].iloc[i] <= end_ts
    ]
    first_idx = bar_indices[0] if bar_indices else window_bars
    seed_price = float(df["close"].iloc[first_idx - 1])

    static_path = await _run_single_path(
        baseline_config,
        df,
        bar_indices,
        symbol,
        window_bars=window_bars,
        double_emit_once=False,
        label="static_guards",
        regime_info=regime,
        seed_positions=seeds,
    )
    dynamic_path = await _run_single_path(
        dynamic_config,
        df,
        bar_indices,
        symbol,
        window_bars=window_bars,
        double_emit_once=False,
        label="dynamic_scale_in_guards",
        regime_info=regime,
        seed_positions=seeds,
    )

    return {
        "window_utc": {"start": window_start, "end": window_end},
        "baseline_config": baseline_cfg,
        "dynamic_config": dynamic_cfg,
        "seed_positions": seeds,
        "seed_price_at_window_start": seed_price,
        "live_regime_assumption": regime,
        "static": static_path,
        "dynamic": dynamic_path,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _print_path_summary(s: dict) -> None:
    print(f"--- {s['label']} ---")
    print(f"  Bars processed:           {s['bars']}")
    print(f"  Bars with raw signals:    {s['bars_with_raw_signals']}")
    print(f"  Bars with filtered sigs:  {s['bars_with_filtered_signals']}")
    print(f"  Bars with entries opened: {s['bars_with_entries']}")
    print(f"  Total new entries:        {s['entries_opened']}")
    print(f"  Open positions at end:    {s['open_positions_end']}")
    pnl = s.get("pnl") or {}
    print(f"  Total PnL (end):          ${pnl.get('total_pnl', 0):,.2f}")
    print()


def _print_entry_events(path: dict, title: str) -> None:
    print(f"--- {title} ---")
    for e in path["entry_events"]:
        for sig in e["filtered"]:
            print(
                f"  {e['bar_time']} close=${e['close']:,.0f} "
                f"→ OPEN {sig['side'].upper()} @ ${sig['price']:,.0f} conf={sig['confidence']}"
            )
    if not path["entry_events"]:
        print("  (none)")
    print()


def _print_signal_timeline(path: dict, title: str) -> None:
    print(f"--- {title} ---")
    for e in path["events"]:
        if e["raw_count"] or e["filtered_count"]:
            status = "ENTRY" if e["entries_opened"] else ("PASS" if e["filtered_count"] else "DROP")
            print(
                f"  {e['bar_time']} ${e['close']:,.0f} "
                f"raw={e['raw_count']} filt={e['filtered_count']} [{status}]"
            )
    print()


def _print_report(result: dict) -> None:
    print("=" * 88)
    print("AFTERNOON DIP COUNTERFACTUAL — 2026-07-06 11:00–17:00 UTC")
    print("=" * 88)
    print(f"Config: {result['config']}")
    print(f"Seeded: {len(result['seed_positions'])} bear_chop longs @ ~${result['seed_price_at_window_start']:,.0f}")
    print()

    for key in ("fixed", "buggy"):
        if key not in result:
            continue
        _print_path_summary(result[key])

    _print_entry_events(result["fixed"], "ENTRY EVENTS (fixed path)")

    if "buggy" in result:
        print("--- FILTERED SIGNALS KILLED BY BUG (buggy path, no entry) ---")
        killed = [
            e
            for e in result["buggy"]["signal_events"]
            if e["filtered_count"] == 0 and e["raw_count"] > 0
        ]
        if not killed:
            killed = [
                e
                for e in result["buggy"]["events"]
                if e["raw_count"] > 0 and e["entries_opened"] == 0
            ]
        for e in killed[:12]:
            raw = e["raw"][0] if e["raw"] else {}
            print(
                f"  {e['bar_time']} close=${e['close']:,.0f} "
                f"raw={raw.get('side','?')} @ ${raw.get('price', 0):,.0f} → dropped (0 filtered)"
            )
        if len(killed) > 12:
            print(f"  ... +{len(killed) - 12} more bars")
        print()

    _print_signal_timeline(result["fixed"], "DIP WINDOW SIGNAL TIMELINE (fixed path)")


def _print_guard_comparison(result: dict) -> None:
    print("=" * 88)
    print("GUARD COMPARISON — static vs dynamic scale-in — 2026-07-06 11:00–17:00 UTC")
    print("=" * 88)
    print(f"Baseline: {result['baseline_config']}")
    print(f"Dynamic:  {result['dynamic_config']}")
    print(f"Seeded:   {len(result['seed_positions'])} bear_chop longs @ ~${result['seed_price_at_window_start']:,.0f}")
    print()

    static = result["static"]
    dynamic = result["dynamic"]
    print(f"{'Metric':<32} {'Static':>12} {'Dynamic':>12} {'Delta':>10}")
    print("-" * 68)
    rows = [
        ("New entries", static["entries_opened"], dynamic["entries_opened"]),
        ("Open positions (end)", static["open_positions_end"], dynamic["open_positions_end"]),
        ("Bars w/ filtered signals", static["bars_with_filtered_signals"], dynamic["bars_with_filtered_signals"]),
        ("Bars w/ entries", static["bars_with_entries"], dynamic["bars_with_entries"]),
    ]
    for label, a, b in rows:
        delta = b - a
        sign = "+" if delta > 0 else ""
        print(f"{label:<32} {a:>12} {b:>12} {sign}{delta:>9}")
    static_pnl = (static.get("pnl") or {}).get("total_pnl", 0)
    dynamic_pnl = (dynamic.get("pnl") or {}).get("total_pnl", 0)
    delta_pnl = dynamic_pnl - static_pnl
    sign = "+" if delta_pnl > 0 else ""
    print(f"{'Est. PnL to 17:00 UTC':<32} ${static_pnl:>10,.2f} ${dynamic_pnl:>10,.2f} {sign}${delta_pnl:>8,.2f}")
    print()

    _print_entry_events(static, "ENTRY EVENTS (static guards)")
    _print_entry_events(dynamic, "ENTRY EVENTS (dynamic scale-in)")
    _print_signal_timeline(static, "SIGNAL TIMELINE (static)")
    _print_signal_timeline(dynamic, "SIGNAL TIMELINE (dynamic)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Jul 6 afternoon dip counterfactual replay")
    parser.add_argument("--config", default=DEFAULT_CFG)
    parser.add_argument("--dynamic-config", default=DYNAMIC_CFG)
    parser.add_argument("--start", default=WINDOW_START)
    parser.add_argument("--end", default=WINDOW_END)
    parser.add_argument("--warmup-start", default=WARMUP_START)
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--compare-dynamic",
        action="store_true",
        help="Run static vs dynamic guard comparison (default mode)",
    )
    parser.add_argument(
        "--emit-once-only",
        action="store_true",
        help="Single-config replay: fixed emit_once only (skip buggy path)",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "logs/paper_status/audit/dip_counterfactual_2026-07-06.json"),
    )
    args = parser.parse_args()

    if args.compare_dynamic or not args.emit_once_only:
        result = asyncio.run(
            run_guard_comparison(
                args.config,
                args.dynamic_config,
                window_start=args.start,
                window_end=args.end,
                warmup_start=args.warmup_start,
                window_bars=args.window_bars,
            )
        )
        _print_guard_comparison(result)
        out = Path(args.out)
        if out.name == "dip_counterfactual_2026-07-06.json":
            out = out.with_name("dip_guard_comparison_2026-07-06.json")
    else:
        result = asyncio.run(
            run_counterfactual(
                args.config,
                window_start=args.start,
                window_end=args.end,
                warmup_start=args.warmup_start,
                window_bars=args.window_bars,
                include_buggy=not args.emit_once_only,
            )
        )
        _print_report(result)
        out = Path(args.out)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str))
    print(f"\nWrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())