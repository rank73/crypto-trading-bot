#!/usr/bin/env python3
"""Jul 7 2026 UK recovery window — cap matrix (static / dynamic / stale-rotation)."""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

os.environ.setdefault("PAPER_SOAK_REPLAY", "1")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.config import Config

from scripts.replay_afternoon_dip_counterfactual import (  # noqa: E402
    DYNAMIC_CFG,
    _prepare_replay_df,
    _run_single_path,
)

WINDOW_START = "2026-07-07 12:00:00+00:00"
WINDOW_END = "2026-07-07 17:30:00+00:00"
WARMUP_START = "2026-07-06 00:00:00+00:00"

JUL7_SEEDS = [
    {
        "id": "BTC/USDT:1",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_price": 63149.9396,
        "size": 0.004750598367951567,
        "entry_timestamp": "2026-07-04T22:45:00+00:00",
        "regime": "bear_chop",
    },
    {
        "id": "BTC/USDT:2",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_price": 63087.2898,
        "size": 0.004612513885237475,
        "entry_timestamp": "2026-07-04T23:00:00+00:00",
        "regime": "bear_chop",
    },
    {
        "id": "BTC/USDT:3",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_price": 63984.2716,
        "size": 0.003907210221331957,
        "entry_timestamp": "2026-07-07T00:00:00+00:00",
        "regime": "bear_trend",
    },
    {
        "id": "BTC/USDT:4",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_price": 63956.3939,
        "size": 0.003811092762748435,
        "entry_timestamp": "2026-07-07T00:15:00+00:00",
        "regime": "bear_trend",
    },
]

LIVE_REGIME = {"regime": "bear_trend", "hmm_label": 1, "source": "live_champion_logs"}


def _variant_config(
    path: str,
    *,
    rotation: bool,
    cap4: bool,
    slot_release: bool,
) -> Config:
    cfg = Config(config_path=path)
    cfg.validate()
    guards = copy.deepcopy((cfg._yaml_config or {}).get("live_entry_guards") or {})
    global_rules = guards.setdefault("global", {})
    if cap4:
        global_rules["max_same_side_symbol"] = 4
        bear = guards.setdefault("regimes", {}).setdefault("bear_chop", {})
        dyn = bear.setdefault("dynamic_scale_in", {})
        dyn["enabled"] = True
        dyn["extended_global_same_side_symbol"] = 4
    if rotation:
        global_rules["stale_rotation"] = {
            "enabled": True,
            "preserve_winner_return_pct": 0.003,
            "exempt_losers": True,
        }
    else:
        global_rules.pop("stale_rotation", None)
    slot_rules = global_rules.setdefault("slot_release", {})
    slot_rules["enabled"] = bool(slot_release)
    slot_rules.setdefault("fee_multiplier", 2.0)
    slot_rules.setdefault("preserve_return_pct", 0.01)
    slot_rules.setdefault("min_age_hours", 6)
    slot_rules.setdefault("rotate_only_when_cap_blocked", True)
    cfg._yaml_config["live_entry_guards"] = guards
    cfg.LIVE_ENTRY_GUARDS = guards
    return cfg


async def _run_variant(
    label: str,
    base_path: str,
    df,
    *,
    rotation: bool,
    cap4: bool,
    slot_release: bool,
    window_bars: int,
) -> dict:
    config = _variant_config(
        base_path, rotation=rotation, cap4=cap4, slot_release=slot_release
    )
    symbol = config.WATCHLIST[0]
    start_ts = __import__("pandas").Timestamp(WINDOW_START)
    end_ts = __import__("pandas").Timestamp(WINDOW_END)
    bar_indices = [
        i
        for i in range(window_bars, len(df))
        if start_ts <= df["timestamp"].iloc[i] <= end_ts
    ]
    return await _run_single_path(
        config,
        df,
        bar_indices,
        symbol,
        window_bars=window_bars,
        double_emit_once=False,
        label=label,
        regime_info=LIVE_REGIME,
        seed_positions=JUL7_SEEDS,
    )


async def run_matrix(*, window_bars: int = 120) -> Dict[str, Any]:
    _, df = _prepare_replay_df(DYNAMIC_CFG, WARMUP_START, WINDOW_END)
    variants = [
        ("cap3_static", False, False, False),
        ("cap4_dynamic", True, False, False),
        ("cap4_stale_rotation", True, True, False),
        ("cap4_slot_release", True, True, True),
    ]
    results: Dict[str, Any] = {}
    for label, cap4, rotation, slot_release in variants:
        results[label] = await _run_variant(
            label,
            DYNAMIC_CFG,
            df,
            rotation=rotation,
            cap4=cap4,
            slot_release=slot_release,
            window_bars=window_bars,
        )
    return {
        "window_utc": {"start": WINDOW_START, "end": WINDOW_END},
        "window_uk": "13:00 drop through 18:30 recovery (BST)",
        "seed_positions": JUL7_SEEDS,
        "variants": results,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _slot_release_count(path: dict) -> int:
    return sum(
        1
        for e in path.get("events", [])
        for sig in e.get("filtered", [])
        if sig.get("slot_release_position_id")
    )


def _print_report(result: dict) -> None:
    print("=" * 88)
    print("JUL 7 RECOVERY CAP MATRIX — 12:00–17:30 UTC")
    print("=" * 88)
    print(
        f"{'Variant':<24} {'Entries':>8} {'Releases':>9} {'Open@end':>9} {'PnL':>12}"
    )
    print("-" * 68)
    for label, path in result["variants"].items():
        pnl = (path.get("pnl") or {}).get("total_pnl", 0)
        releases = _slot_release_count(path)
        print(
            f"{label:<24} {path['entries_opened']:>8} "
            f"{releases:>9} {path['open_positions_end']:>9} ${pnl:>10,.2f}"
        )
    print()
    for label, path in result["variants"].items():
        print(f"--- {label} entries ---")
        for e in path.get("entry_events", []):
            for sig in e.get("filtered", []):
                print(
                    f"  {e['bar_time']} ${e['close']:,.0f} "
                    f"{sig['side'].upper()} conf={sig['confidence']}"
                )
        if not path.get("entry_events"):
            print("  (none)")
        print()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--out",
        default=str(ROOT / "logs/paper_status/audit/jul7_recovery_cap_matrix.json"),
    )
    args = parser.parse_args()
    result = asyncio.run(run_matrix(window_bars=args.window_bars))
    _print_report(result)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())