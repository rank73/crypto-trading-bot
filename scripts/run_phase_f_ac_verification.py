#!/usr/bin/env python3
"""Phase F — verify A+C promotion candidate (baseline vs ac) on Jul 11–13 + 60d."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
os.environ.setdefault("TRADE_NOTIFY_EVENTS", "0")
os.environ.setdefault("TRADE_NOTIFY_CAP_BLOCK", "0")
os.environ.setdefault("SOAK_RECORD_1M_BARS", "0")
os.environ.setdefault("BACKTEST_AUTO_SYNC_DATA", "0")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_phase_f_jul11_13_cap_matrix import run_matrix as run_jul_matrix  # noqa: E402
from scripts.run_phase_f_slot_release_matrix import run_matrix as run_60d_matrix  # noqa: E402

AC_VARIANTS = [
    ("baseline", "experiments/configs/ablation_phase_f_baseline.yaml"),
    ("ac", "experiments/configs/ablation_phase_f_ac.yaml"),
]


def _patch_variants(module_path: str, variants: list) -> None:
    import scripts.run_phase_f_jul11_13_cap_matrix as jul_mod
    import scripts.run_phase_f_slot_release_matrix as d60_mod

    jul_mod.VARIANTS = variants
    d60_mod.VARIANTS = variants


def _go_no_go(jul: dict, d60: dict) -> dict:
    base_j = jul["variants"]["baseline"]["summary"]
    ac_j = jul["variants"]["ac"]["summary"]
    base_d = d60["variants"]["baseline"]["summary"]
    ac_d = d60["variants"]["ac"]["summary"]

    jul_stack_ok = ac_j.get("open_positions_end", 99) <= base_j.get("open_positions_end", 0)
    jul_pnl_ok = ac_j.get("total_pnl", -999) >= base_j.get("total_pnl", -999)
    d60_pnl_base = float(base_d.get("total_realized_pnl") or base_d.get("total_pnl") or 0)
    d60_pnl_ac = float(ac_d.get("total_realized_pnl") or ac_d.get("total_pnl") or 0)
    d60_neutral = abs(d60_pnl_ac - d60_pnl_base) < 0.01
    d60_not_worse = d60_pnl_ac >= d60_pnl_base - 0.01

    promote = jul_stack_ok and jul_pnl_ok and d60_not_worse
    return {
        "jul11_13_stack_reduced": jul_stack_ok,
        "jul11_13_pnl_not_worse": jul_pnl_ok,
        "60d_pnl_delta": round(d60_pnl_ac - d60_pnl_base, 4),
        "60d_neutral": d60_neutral,
        "60d_not_worse": d60_not_worse,
        "recommendation": "PROMOTE_ac_to_champion" if promote else "ITERATE",
    }


async def main_async(*, days: int, sample_every: int, window_bars: int) -> dict:
    _patch_variants("jul", AC_VARIANTS)
    jul = await run_jul_matrix(window_bars=window_bars)
    jul["phase"] = "F_ac_jul11_13"

    _patch_variants("60d", AC_VARIANTS)
    d60 = await run_60d_matrix(
        days=days,
        data_path="data/historical/BTCUSDT_1m.csv",
        window_bars=window_bars,
        sample_every=sample_every,
        max_bars=0,
    )
    d60["phase"] = "F_ac_60d"

    gate = _go_no_go(jul, d60)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "jul11_13": jul,
        "window_60d": d60,
        "go_no_go": gate,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--sample-every", type=int, default=30)
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--out",
        default="logs/paper_status/audit/phase_f_ac_verification.json",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    report = asyncio.run(
        main_async(
            days=args.days,
            sample_every=args.sample_every,
            window_bars=args.window_bars,
        )
    )
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str))

    gate = report["go_no_go"]
    print("\n=== PHASE F A+C VERIFICATION ===")
    print(json.dumps(gate, indent=2))
    print(f"\nWrote {out}")
    return 0 if gate.get("recommendation") == "PROMOTE_ac_to_champion" else 1


if __name__ == "__main__":
    raise SystemExit(main())