#!/usr/bin/env python3
"""Phase F+1 — verify exempt_losers + slot_release tune vs promoted A+C baseline."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
os.environ.setdefault("TRADE_NOTIFY_EVENTS", "0")
os.environ.setdefault("TRADE_NOTIFY_CAP_BLOCK", "0")
os.environ.setdefault("SOAK_RECORD_1M_BARS", "0")
os.environ.setdefault("BACKTEST_AUTO_SYNC_DATA", "0")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_phase_f_jul11_13_cap_matrix import run_matrix as run_jul_matrix  # noqa: E402
from scripts.run_phase_f_slot_release_matrix import run_matrix as run_60d_matrix  # noqa: E402

CANDIDATES = [
    ("no_exempt_losers", "experiments/configs/ablation_phase_fplus1_no_exempt_losers.yaml"),
    ("slot_tune", "experiments/configs/ablation_phase_fplus1_slot_tune.yaml"),
    ("bundle", "experiments/configs/ablation_phase_fplus1_bundle.yaml"),
]
BASELINE = ("baseline", "experiments/configs/ablation_phase_fplus1_baseline.yaml")


def _patch_variants(variants: List[Tuple[str, str]]) -> None:
    import scripts.run_phase_f_jul11_13_cap_matrix as jul_mod
    import scripts.run_phase_f_slot_release_matrix as d60_mod

    jul_mod.VARIANTS = variants
    d60_mod.VARIANTS = variants


def _summarize_pair(base: dict, cand: dict) -> dict:
    bj, cj = base["jul"]["summary"], cand["jul"]["summary"]
    bd, cd = base["d60"]["summary"], cand["d60"]["summary"]
    b_pnl_60 = float(bd.get("total_realized_pnl") or bd.get("total_pnl") or 0)
    c_pnl_60 = float(cd.get("total_realized_pnl") or cd.get("total_pnl") or 0)
    return {
        "jul_open_end_delta": cj.get("open_positions_end", 0) - bj.get("open_positions_end", 0),
        "jul_entries_delta": cj.get("entries_opened", 0) - bj.get("entries_opened", 0),
        "jul_pnl_delta": round(float(cj.get("total_pnl", 0)) - float(bj.get("total_pnl", 0)), 4),
        "jul_slot_releases_delta": cj.get("slot_releases_executed", 0)
        - bj.get("slot_releases_executed", 0),
        "60d_pnl_delta": round(c_pnl_60 - b_pnl_60, 4),
        "60d_slot_releases_delta": int(cd.get("slot_releases", 0)) - int(bd.get("slot_releases", 0)),
        "60d_entries_delta": int(cd.get("trades_opened", 0)) - int(bd.get("trades_opened", 0)),
    }


def _verdict(label: str, delta: dict) -> dict:
    """Conservative promotion: Jul stack must not grow; 60d PnL not worse by >$2."""
    stack_ok = delta["jul_open_end_delta"] <= 0
    pnl_60_ok = delta["60d_pnl_delta"] >= -2.0
    jul_pnl_ok = delta["jul_pnl_delta"] >= -1.0
    promote = stack_ok and pnl_60_ok and jul_pnl_ok
    reasons = []
    if not stack_ok:
        reasons.append("jul_stack_increased")
    if not pnl_60_ok:
        reasons.append("60d_pnl_regression")
    if not jul_pnl_ok:
        reasons.append("jul_pnl_regression")
    return {
        "variant": label,
        "promote": promote,
        "reasons": reasons,
        "delta": delta,
    }


async def _run_one(
    label: str,
    cfg: str,
    *,
    days: int,
    sample_every: int,
    window_bars: int,
) -> dict:
    _patch_variants([(label, cfg)])
    jul = await run_jul_matrix(window_bars=window_bars)
    d60 = await run_60d_matrix(
        days=days,
        data_path="data/historical/BTCUSDT_1m.csv",
        window_bars=window_bars,
        sample_every=sample_every,
        max_bars=0,
    )
    return {
        "config": cfg,
        "jul": jul["variants"][label],
        "d60": d60["variants"][label],
    }


async def main_async(*, days: int, sample_every: int, window_bars: int) -> dict:
    base_label, base_cfg = BASELINE
    baseline = await _run_one(
        base_label, base_cfg, days=days, sample_every=sample_every, window_bars=window_bars
    )

    candidates: Dict[str, Any] = {}
    verdicts: List[dict] = []
    for label, cfg in CANDIDATES:
        print(f"\n========== F+1 candidate: {label} ==========")
        cand = await _run_one(
            label, cfg, days=days, sample_every=sample_every, window_bars=window_bars
        )
        candidates[label] = cand
        delta = _summarize_pair(
            {"jul": baseline["jul"], "d60": baseline["d60"]},
            {"jul": cand["jul"], "d60": cand["d60"]},
        )
        verdicts.append(_verdict(label, delta))

    bundle_ok = next((v for v in verdicts if v["variant"] == "bundle" and v["promote"]), None)
    singles_ok = [v for v in verdicts if v["variant"] != "bundle" and v["promote"]]
    if bundle_ok:
        recommendation = "PROMOTE_bundle"
    elif len(singles_ok) == 2:
        recommendation = "PROMOTE_bundle"
    elif singles_ok:
        recommendation = f"PROMOTE_{singles_ok[0]['variant']}"
    else:
        recommendation = "HOLD_baseline"

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "baseline": {
            "config": base_cfg,
            "jul_summary": baseline["jul"]["summary"],
            "d60_summary": baseline["d60"]["summary"],
        },
        "candidates": {
            k: {"jul_summary": v["jul"]["summary"], "d60_summary": v["d60"]["summary"]}
            for k, v in candidates.items()
        },
        "verdicts": verdicts,
        "recommendation": recommendation,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--sample-every", type=int, default=30)
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--out",
        default="logs/paper_status/audit/phase_fplus1_verification.json",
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

    print("\n=== PHASE F+1 VERIFICATION ===")
    print(f"recommendation: {report['recommendation']}")
    for v in report["verdicts"]:
        print(f"  {v['variant']}: promote={v['promote']} delta={v['delta']}")
    print(f"\nWrote {out}")
    return 0 if report["recommendation"].startswith("PROMOTE") else 1


if __name__ == "__main__":
    raise SystemExit(main())