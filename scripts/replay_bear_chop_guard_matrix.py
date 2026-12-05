#!/usr/bin/env python3
"""
Replay matrix: static vs dynamic guards on bear_chop cap-block scenarios.

Windows chosen from live champion logs where stacked longs hit regime/global caps.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.replay_afternoon_dip_counterfactual import (  # noqa: E402
    DEFAULT_CFG,
    DYNAMIC_CFG,
    SEED_POSITIONS,
    _prepare_replay_df,
    run_guard_comparison,
)

CHAMPION_TWO_LONGS = SEED_POSITIONS

THREE_LONGS = CHAMPION_TWO_LONGS + [
    {
        "id": "BTC/USDT:3",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_price": 62800.0,
        "size": 0.0045,
        "entry_timestamp": "2026-07-04T02:45:00+00:00",
        "regime": "bear_chop",
    },
]

MATRIX: List[Dict[str, Any]] = [
    {
        "id": "jul6_afternoon_bear_chop",
        "label": "Jul 6 afternoon dip (bear_chop HMM)",
        "start": "2026-07-06 11:00:00+00:00",
        "end": "2026-07-06 17:00:00+00:00",
        "warmup": "2026-07-05 00:00:00+00:00",
        "regime": {"regime": "bear_chop", "hmm_label": 0, "source": "cap_block_scenario"},
        "seeds": CHAMPION_TWO_LONGS,
        "live_evidence": "49 duplicate_side ops; afternoon dip with 2 stacked bear_chop longs",
    },
    {
        "id": "jul6_afternoon_bear_trend",
        "label": "Jul 6 afternoon dip (bear_trend HMM — live)",
        "start": "2026-07-06 11:00:00+00:00",
        "end": "2026-07-06 17:00:00+00:00",
        "warmup": "2026-07-05 00:00:00+00:00",
        "regime": {"regime": "bear_trend", "hmm_label": 1, "source": "live_champion_logs"},
        "seeds": CHAMPION_TWO_LONGS,
        "live_evidence": "Live HMM at dip; static already allowed 3rd long",
    },
    {
        "id": "jul5_overnight_bear_chop",
        "label": "Jul 5 00:00–06:00 (live regime_same_side_cap_bear_chop @ 00:16)",
        "start": "2026-07-04 23:45:00+00:00",
        "end": "2026-07-05 06:00:00+00:00",
        "warmup": "2026-07-04 00:00:00+00:00",
        "regime": {"regime": "bear_chop", "hmm_label": 0, "source": "live_champion_logs"},
        "seeds": CHAMPION_TWO_LONGS,
        "live_evidence": "champion_soak.log 2026-07-05 00:16:54 regime_same_side_cap_bear_chop",
    },
    {
        "id": "jul5_morning_bear_chop",
        "label": "Jul 5 06:00–14:00 (post-overnight chop)",
        "start": "2026-07-05 06:00:00+00:00",
        "end": "2026-07-05 14:00:00+00:00",
        "warmup": "2026-07-04 00:00:00+00:00",
        "regime": {"regime": "bear_chop", "hmm_label": 0, "source": "cap_block_scenario"},
        "seeds": CHAMPION_TWO_LONGS,
        "live_evidence": "Continued bear_chop stack after Jul 4 22:52/23:03 opens",
    },
    {
        "id": "jul7_recovery_bear_trend",
        "label": "Jul 7 12:00–17:30 UTC (live global cap @ 14:45–15:45)",
        "start": "2026-07-07 12:00:00+00:00",
        "end": "2026-07-07 17:30:00+00:00",
        "warmup": "2026-07-06 00:00:00+00:00",
        "regime": {"regime": "bear_trend", "hmm_label": 1, "source": "live_champion_logs"},
        "seeds": [
            *CHAMPION_TWO_LONGS,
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
        ],
        "live_evidence": "champion_soak.log global_same_side_symbol_cap @ 14:45, 15:01, 15:15, 15:45 UTC",
    },
    {
        "id": "jul4_global_cap_bear_chop",
        "label": "Jul 4 02:30–08:00 (live global_same_side_symbol_cap)",
        "start": "2026-07-04 02:30:00+00:00",
        "end": "2026-07-04 08:00:00+00:00",
        "warmup": "2026-07-03 00:00:00+00:00",
        "regime": {"regime": "bear_chop", "hmm_label": 0, "source": "live_champion_logs"},
        "seeds": THREE_LONGS,
        "live_evidence": "champion_soak.log global_same_side_symbol_cap @ 03:00, 03:15, 03:45, 07:05",
    },
]


def _delta_pnl(static: dict, dynamic: dict) -> float:
    sp = (static.get("pnl") or {}).get("total_pnl", 0) or 0
    dp = (dynamic.get("pnl") or {}).get("total_pnl", 0) or 0
    return float(dp) - float(sp)


def _entry_times(path: dict) -> List[str]:
    return [e["bar_time"] for e in path.get("entry_events", [])]


def _print_matrix_table(rows: List[dict]) -> None:
    print("=" * 110)
    print("BEAR_CHOP GUARD MATRIX — static vs dynamic scale-in")
    print("=" * 110)
    hdr = (
        f"{'Window':<36} {'Regime':<12} {'Seeds':>5} "
        f"{'Static':>7} {'Dynamic':>7} {'Δ entries':>10} {'Δ PnL':>10}"
    )
    print(hdr)
    print("-" * 110)
    for r in rows:
        print(
            f"{r['id']:<36} {r['regime']:<12} {r['seed_count']:>5} "
            f"{r['static_entries']:>7} {r['dynamic_entries']:>7} "
            f"{r['delta_entries']:>+10} ${r['delta_pnl']:>8.2f}"
        )
    print()
    helped = [r for r in rows if r["delta_entries"] > 0 or r["delta_pnl"] > 0]
    print(f"Windows where dynamic helped (more entries or PnL): {len(helped)} / {len(rows)}")
    for r in helped:
        print(f"  • {r['id']}: +{r['delta_entries']} entries, ${r['delta_pnl']:+.2f} PnL")
        if r.get("dynamic_entry_times"):
            print(f"    dynamic entries @ {', '.join(r['dynamic_entry_times'])}")
    print()


async def run_matrix(
    *,
    baseline_cfg: str,
    dynamic_cfg: str,
    window_bars: int,
    windows: List[Dict[str, Any]],
) -> dict:
    warmup_min = min(pd.Timestamp(w["warmup"]) for w in windows)
    end_max = max(pd.Timestamp(w["end"]) for w in windows)
    _, shared_df = _prepare_replay_df(
        baseline_cfg,
        warmup_min.isoformat(),
        end_max.isoformat(),
    )

    results: List[dict] = []
    summary_rows: List[dict] = []

    for spec in windows:
        result = await run_guard_comparison(
            baseline_cfg,
            dynamic_cfg,
            window_start=spec["start"],
            window_end=spec["end"],
            warmup_start=spec["warmup"],
            window_bars=window_bars,
            regime_info=spec["regime"],
            seed_positions=spec["seeds"],
            df=shared_df,
        )
        result["matrix_id"] = spec["id"]
        result["matrix_label"] = spec["label"]
        result["live_evidence"] = spec.get("live_evidence", "")
        results.append(result)

        static = result["static"]
        dynamic = result["dynamic"]
        row = {
            "id": spec["id"],
            "label": spec["label"],
            "regime": spec["regime"]["regime"],
            "seed_count": len(spec["seeds"]),
            "static_entries": static["entries_opened"],
            "dynamic_entries": dynamic["entries_opened"],
            "delta_entries": dynamic["entries_opened"] - static["entries_opened"],
            "static_open_end": static["open_positions_end"],
            "dynamic_open_end": dynamic["open_positions_end"],
            "static_pnl": (static.get("pnl") or {}).get("total_pnl", 0),
            "dynamic_pnl": (dynamic.get("pnl") or {}).get("total_pnl", 0),
            "delta_pnl": _delta_pnl(static, dynamic),
            "static_entry_times": _entry_times(static),
            "dynamic_entry_times": _entry_times(dynamic),
            "live_evidence": spec.get("live_evidence", ""),
        }
        summary_rows.append(row)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "baseline_config": baseline_cfg,
        "dynamic_config": dynamic_cfg,
        "window_bars": window_bars,
        "summary": summary_rows,
        "windows": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Bear_chop guard replay matrix")
    parser.add_argument("--baseline", default=DEFAULT_CFG)
    parser.add_argument("--dynamic", default=DYNAMIC_CFG)
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--out",
        default=str(ROOT / "logs/paper_status/audit/bear_chop_guard_matrix.json"),
    )
    args = parser.parse_args()

    report = asyncio.run(
        run_matrix(
            baseline_cfg=args.baseline,
            dynamic_cfg=args.dynamic,
            window_bars=args.window_bars,
            windows=MATRIX,
        )
    )
    _print_matrix_table(report["summary"])

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str))
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())