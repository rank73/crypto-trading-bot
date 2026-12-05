#!/usr/bin/env python3
"""Phase E — Jul 7 cap-stress ablation with seeded positions (validation gate)."""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
os.environ.setdefault("TRADE_NOTIFY_EVENTS", "0")
os.environ.setdefault("TRADE_NOTIFY_CAP_BLOCK", "0")
os.environ.setdefault("SOAK_RECORD_1M_BARS", "0")
os.environ.setdefault("BACKTEST_AUTO_SYNC_DATA", "0")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from trading_bot.config import Config

from scripts.replay_afternoon_dip_counterfactual import (  # noqa: E402
    _process_bar_variant,
    _summarize_path,
)
from trading_bot.live_signal_filters import LiveFilterState, reset_live_filter_state  # noqa: E402
from scripts.replay_jul7_recovery_cap_matrix import (  # noqa: E402
    JUL7_SEEDS,
    LIVE_REGIME,
    WINDOW_END,
    WINDOW_START,
    WARMUP_START,
)
from scripts.replay_afternoon_dip_counterfactual import _fetch_15m_ohlcv  # noqa: E402
from scripts.run_historical_paper_replay import build_replay_engine  # noqa: E402
from trading_bot.strategy_manager import prepare_historical_df_for_replay

VARIANTS = [
    ("baseline", "experiments/configs/ablation_phase_e_baseline.yaml"),
    ("stale_rotation", "experiments/configs/ablation_phase_e_stale_rotation.yaml"),
    ("slot_release", "experiments/configs/ablation_phase_e_slot_release.yaml"),
]

def _prepare_df(warmup_start: str, window_end: str, watchlist: List[str]) -> pd.DataFrame:
    """Match Jul 7 replay matrix: 15m OHLCV from exchange (parity with live soak bars)."""
    df = _fetch_15m_ohlcv(warmup_start, window_end)
    df = prepare_historical_df_for_replay(df, watchlist=watchlist)
    if "timestamp" not in df.columns:
        df = df.reset_index()
        if df.columns[0] != "timestamp":
            df = df.rename(columns={df.columns[0]: "timestamp"})
    return df.reset_index(drop=True)


def _variant_config(path: str) -> Config:
    """Phase E yaml + cap-4 override (Jul 7 live book had 4 longs at cap)."""
    cfg = Config(config_path=path)
    cfg.validate()
    guards = copy.deepcopy((cfg._yaml_config or {}).get("live_entry_guards") or {})
    global_rules = guards.setdefault("global", {})
    global_rules["max_same_side_symbol"] = 4
    bear = guards.setdefault("regimes", {}).setdefault("bear_chop", {})
    dyn = bear.setdefault("dynamic_scale_in", {})
    dyn["enabled"] = True
    dyn["extended_global_same_side_symbol"] = 4
    dyn["extended_same_side_cap"] = 4
    dyn["extended_open_cap"] = 4
    cfg._yaml_config["live_entry_guards"] = guards
    cfg.LIVE_ENTRY_GUARDS = guards
    return cfg


def _cap_metrics(path: dict) -> dict:
    cap_blocks = 0
    release_attached = 0
    for event in path.get("events", []):
        raw = event.get("raw") or []
        filt = event.get("filtered") or []
        long_raw = [s for s in raw if str(s.get("side", "")).lower() in ("long", "buy")]
        if long_raw and not filt:
            cap_blocks += 1
        for sig in filt:
            if sig.get("slot_release_position_id"):
                release_attached += 1
    closed = path.get("closed_trades_detail") or []
    slot_releases = sum(1 for t in closed if t.get("exit_reason") == "slot_release")
    return {
        "cap_block_bars": cap_blocks,
        "release_attached_signals": release_attached,
        "slot_releases_executed": slot_releases,
    }


def _summarize(path: dict) -> dict:
    metrics = _cap_metrics(path)
    pnl = (path.get("pnl") or {}).get("total_pnl", 0)
    return {
        "bars": path.get("bars"),
        "bars_with_raw_signals": path.get("bars_with_raw_signals"),
        "bars_with_filtered_signals": path.get("bars_with_filtered_signals"),
        "bars_with_entries": path.get("bars_with_entries"),
        "entries_opened": path.get("entries_opened"),
        "closed_trades": path.get("closed_trades"),
        "open_positions_end": path.get("open_positions_end"),
        "total_pnl": pnl,
        **metrics,
    }


async def _run_variant(
    label: str,
    config_path: str,
    df: pd.DataFrame,
    *,
    window_bars: int,
) -> dict:
    from scripts.replay_afternoon_dip_counterfactual import _seed_open_positions

    config = _variant_config(config_path)
    symbol = config.WATCHLIST[0]
    start_ts = pd.Timestamp(WINDOW_START)
    end_ts = pd.Timestamp(WINDOW_END)
    bar_indices = [
        i
        for i in range(window_bars, len(df))
        if start_ts <= df["timestamp"].iloc[i] <= end_ts
    ]

    reset_live_filter_state()
    engine = build_replay_engine(config)
    first_idx = bar_indices[0] if bar_indices else window_bars
    seed_price = float(df["close"].iloc[first_idx - 1])
    _seed_open_positions(engine, seed_price, seed_positions=JUL7_SEEDS)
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
            double_emit_once=False,
            filter_state=state,
            execute=True,
            regime_info=LIVE_REGIME,
        )
        events.append(event)

    closed_trades = engine.execution.get_closed_trades()
    open_end = len(await engine.execution.get_positions())
    pnl = engine.get_pnl()
    result = _summarize_path(
        events,
        label,
        closed=len(closed_trades),
        open_end=open_end,
        pnl=pnl,
    )
    result["closed_trades_detail"] = closed_trades
    return result


async def run_matrix(*, window_bars: int) -> Dict[str, Any]:
    sample_cfg = Config(config_path=VARIANTS[0][1])
    sample_cfg.validate()
    df = _prepare_df(WARMUP_START, WINDOW_END, sample_cfg.WATCHLIST)

    results: Dict[str, Any] = {}
    for label, cfg_path in VARIANTS:
        print(f"\n>>> Running {label} (Jul 7 cap-stress)")
        raw = await _run_variant(label, cfg_path, df, window_bars=window_bars)
        results[label] = {
            "config": cfg_path,
            "raw": raw,
            "summary": _summarize(raw),
        }
    return {
        "phase": "E_jul7_cap_stress",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window_utc": {"start": WINDOW_START, "end": WINDOW_END},
        "seed_positions": JUL7_SEEDS,
        "cap_override": {"max_same_side_symbol": 4},
        "data_source": "ccxt_15m",
        "window_bars": window_bars,
        "variants": results,
    }


def _print_table(matrix: dict) -> None:
    print("\n" + "=" * 100)
    print("PHASE E — JUL 7 CAP-STRESS (seeded 4 longs, cap-4)")
    print("=" * 100)
    hdr = (
        f"{'Variant':<18} {'Entries':>8} {'FiltSig':>8} {'CapBlk':>8} "
        f"{'RelAtt':>8} {'RelExec':>8} {'Open@end':>9} {'PnL':>12}"
    )
    print(hdr)
    print("-" * len(hdr))
    for label, block in matrix["variants"].items():
        s = block["summary"]
        print(
            f"{label:<18} {s.get('entries_opened', 0):>8} "
            f"{s.get('bars_with_filtered_signals', 0):>8} "
            f"{s.get('cap_block_bars', 0):>8} "
            f"{s.get('release_attached_signals', 0):>8} "
            f"{s.get('slot_releases_executed', 0):>8} "
            f"{s.get('open_positions_end', 0):>9} "
            f"${float(s.get('total_pnl', 0)):>10,.2f}"
        )


def _go_no_go(matrix: dict) -> dict:
    base = matrix["variants"]["baseline"]["summary"]
    rot = matrix["variants"]["stale_rotation"]["summary"]
    rel = matrix["variants"]["slot_release"]["summary"]
    differentiated = (
        rot.get("entries_opened") != base.get("entries_opened")
        or rel.get("entries_opened") != base.get("entries_opened")
        or rel.get("release_attached_signals", 0) > 0
    )
    slot_release_works = rel.get("entries_opened", 0) > base.get("entries_opened", 0)
    return {
        "differentiated": differentiated,
        "slot_release_beats_baseline_entries": slot_release_works,
        "recommendation": "GO_paper_soak" if slot_release_works else "NO-GO_iterate",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--out",
        default=str(ROOT / "logs/paper_status/audit/phase_e_jul7_cap_stress_matrix.json"),
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    matrix = asyncio.run(run_matrix(window_bars=args.window_bars))
    matrix["go_no_go"] = _go_no_go(matrix)
    _print_table(matrix)
    print(f"\nGo/no-go: {matrix['go_no_go']}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Strip verbose events from JSON (keep summaries + entry_events)
    slim = copy.deepcopy(matrix)
    for block in slim["variants"].values():
        raw = block.get("raw") or {}
        raw.pop("events", None)
        block["raw"] = {k: v for k, v in raw.items() if k != "events"}
        if "entry_events" in raw:
            block["raw"]["entry_events"] = raw.get("entry_events")
    out.write_text(json.dumps(slim, indent=2, default=str))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())