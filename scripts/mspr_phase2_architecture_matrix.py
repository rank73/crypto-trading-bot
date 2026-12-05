#!/usr/bin/env python3
"""Multi-Scale Path Research — P2 frozen architecture matrix (≤5 cells).

Charter appendix: docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md §Appendix A
Mission SOT: root AGENTS.md (P2 Architecture Feasibility Mission)
Vocabulary: upper-bound feasibility only — never expectancy/edge (G4)

Usage:
  PYTHONPATH=. python scripts/mspr_phase2_architecture_matrix.py
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# --- P0/P1 locks (do not change without charter amendment) ---
END_DATE = pd.Timestamp("2026-07-08", tz="UTC")
WINDOW_A_DAYS = 60
WINDOW_B_DAYS = 90
SEALED_HOLDOUT = "2026-01-01 ≤ t < 2026-04-09 — sealed, unused for selection"
BE_PCT = 0.002
TECH_PCT = 0.004
MAE_ADVERSE_PCT = 0.004
STRIDE_N = 4  # fixed from P1 STRIDE_15M_BARS
FEE_RATE_PRIMARY = 0.001
FEE_STRESS = (1.0, 1.5, 2.0)  # multipliers on fee_rate
NOTIONAL_USD = 500.0
SAMPLER_FAMILY = "S-dumb-decision-grid"
MANAGE_FAMILY = "M-dumb-BE_or_MAE_or_horizon"

OHLCV_DEFAULT = PROJECT_ROOT / "data/historical/BTCUSDT_1m.parquet"
OUT_ROOT = PROJECT_ROOT / "logs/multi_scale_path_research"
LABELLED_DIR = OUT_ROOT / "labelled"


@dataclass(frozen=True)
class WindowSpec:
    name: str
    label: str
    start: pd.Timestamp
    end: pd.Timestamp  # exclusive


@dataclass(frozen=True)
class CellSpec:
    cell_id: str
    decision_min: int
    manage_min: Optional[int]  # None = baseline, no manage overlay
    mode: str  # baseline | manage


# Frozen matrix — exactly these 5 (G6)
FROZEN_CELLS: Tuple[CellSpec, ...] = (
    CellSpec("C1", 60, None, "baseline"),
    CellSpec("C2", 240, None, "baseline"),
    CellSpec("C3", 1440, None, "baseline"),
    CellSpec("C4", 60, 5, "manage"),
    CellSpec("C5", 240, 15, "manage"),
)


def locked_windows() -> List[WindowSpec]:
    end_exclusive = END_DATE + pd.Timedelta(days=1)
    a_start = END_DATE - pd.Timedelta(days=WINDOW_A_DAYS - 1)
    b_start = END_DATE - pd.Timedelta(days=WINDOW_B_DAYS - 1)
    return [
        WindowSpec("A", f"{WINDOW_A_DAYS}d", a_start, end_exclusive),
        WindowSpec("B", f"{WINDOW_B_DAYS}d", b_start, end_exclusive),
    ]


def load_ohlcv(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    if not isinstance(df.index, pd.DatetimeIndex):
        for c in ("timestamp", "open_time", "time", "datetime"):
            if c in df.columns:
                df[c] = pd.to_datetime(df[c], utc=True)
                df = df.set_index(c)
                break
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")
    df = df.sort_index()
    for c in ("open", "high", "low", "close"):
        if c not in df.columns:
            raise ValueError(f"OHLCV missing column {c}")
    return df


def _h_tag(h: int) -> str:
    return "1d" if h == 1440 else f"{h}m"


def build_closed_bar_opens(ohlcv_1m: pd.DataFrame, bar_min: int) -> pd.DatetimeIndex:
    """Timestamps = bar open of completed decision bars (closed-bar honesty)."""
    idx = ohlcv_1m.index
    freq = f"{bar_min}min"
    bucket = idx.floor(freq)
    counts = pd.Series(1, index=idx).groupby(bucket).sum()
    complete = counts[counts >= bar_min].index
    return pd.DatetimeIndex(complete).sort_values()


def _path_mfe_mae(
    side: str,
    entry_price: float,
    highs: np.ndarray,
    lows: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Per-bar favorable/adverse and running MFE/MAE (fraction of entry)."""
    if side == "SHORT":
        fav = (entry_price - lows) / entry_price
        adv = (highs - entry_price) / entry_price
    else:
        fav = (highs - entry_price) / entry_price
        adv = (entry_price - lows) / entry_price
    mfe_run = np.maximum.accumulate(fav)
    mae_run = np.maximum.accumulate(adv)
    return fav, adv, mfe_run, mae_run


def _first_hit_min(arr: np.ndarray, thresh: float) -> float:
    hits = np.where(arr >= thresh)[0]
    return float(hits[0] + 1) if len(hits) else float("nan")


def _realized_gross(side: str, entry: float, exit_px: float) -> float:
    if entry <= 0:
        return 0.0
    if side == "LONG":
        return (exit_px - entry) / entry
    return (entry - exit_px) / entry


def run_cell(
    ohlcv: pd.DataFrame,
    window: WindowSpec,
    cell: CellSpec,
) -> pd.DataFrame:
    """Run one frozen architecture cell on one window (entry-locked, max concurrent 1)."""
    bar_opens = build_closed_bar_opens(ohlcv, cell.decision_min)
    mask = (bar_opens >= window.start) & (bar_opens < window.end)
    candidates = bar_opens[mask]
    sampled = candidates[::STRIDE_N]

    idx = ohlcv.index
    opens = ohlcv["open"].to_numpy(dtype=float)
    highs = ohlcv["high"].to_numpy(dtype=float)
    lows = ohlcv["low"].to_numpy(dtype=float)
    closes = ohlcv["close"].to_numpy(dtype=float)

    decision_h = cell.decision_min
    manage_h = cell.manage_min
    rows: List[Dict[str, Any]] = []
    sample_i = 0
    # flat_after_i: earliest path index available for a new entry (entry-lock / max concurrent 1)
    flat_after_i = 0

    for decision_ts in sampled:
        bar_close = decision_ts + pd.Timedelta(minutes=cell.decision_min)
        entry_i = int(idx.searchsorted(bar_close, side="left"))
        if entry_i >= len(idx):
            continue
        if entry_i < flat_after_i:
            continue  # still in prior trade — skip (max concurrent 1 / no re-entry)

        path_start = entry_i + 1
        if path_start + decision_h > len(idx):
            continue  # incomplete decision horizon

        entry_price = float(opens[entry_i])
        if entry_price <= 0:
            continue

        side = "LONG" if (sample_i % 2 == 0) else "SHORT"
        ph = highs[path_start : path_start + decision_h]
        pl = lows[path_start : path_start + decision_h]
        pc = closes[path_start : path_start + decision_h]
        if len(ph) < decision_h:
            continue

        fav, adv, mfe_run, mae_run = _path_mfe_mae(side, entry_price, ph, pl)
        mfe = float(mfe_run[-1])
        mae = float(mae_run[-1])
        time_to_be = _first_hit_min(fav, BE_PCT)
        time_to_tech = _first_hit_min(fav, TECH_PCT)

        exit_reason = "horizon"
        exit_bar_offset = decision_h - 1  # 0-indexed within path
        exit_px = float(pc[exit_bar_offset])

        if manage_h is not None and manage_h > 0:
            # Manage on completed manage bars: offsets manage_h, 2*manage_h, ... ≤ decision_h
            n_manage = decision_h // manage_h
            exited = False
            for k in range(1, n_manage + 1):
                end_off = k * manage_h  # exclusive end of manage window in path bars
                # Running path through manage bar (bars 0..end_off-1)
                mfe_k = float(mfe_run[end_off - 1])
                mae_k = float(mae_run[end_off - 1])
                if mae_k >= MAE_ADVERSE_PCT:
                    exit_reason = "manage_mae_stop"
                    exit_bar_offset = end_off - 1
                    exit_px = float(pc[exit_bar_offset])
                    exited = True
                    break
                if mfe_k >= BE_PCT:
                    exit_reason = "manage_be_capture"
                    exit_bar_offset = end_off - 1
                    exit_px = float(pc[exit_bar_offset])
                    exited = True
                    break
            if not exited:
                exit_reason = "horizon"
                exit_bar_offset = decision_h - 1
                exit_px = float(pc[exit_bar_offset])

        hold_min = int(exit_bar_offset + 1)
        # MFE/MAE over full decision path (upper-bound path geometry)
        # Also MFE/MAE over path to exit (truncated)
        mfe_to_exit = float(mfe_run[exit_bar_offset])
        mae_to_exit = float(mae_run[exit_bar_offset])
        realized_gross = _realized_gross(side, entry_price, exit_px)

        # Next entry only after exit bar fully consumed
        flat_after_i = path_start + exit_bar_offset + 1

        row: Dict[str, Any] = {
            "cell_id": cell.cell_id,
            "mode": cell.mode,
            "decision_min": decision_h,
            "decision_tag": _h_tag(decision_h),
            "manage_min": manage_h if manage_h is not None else 0,
            "manage_tag": _h_tag(manage_h) if manage_h else "none",
            "manage_family": MANAGE_FAMILY if manage_h else "none",
            "sampler_id": f"{SAMPLER_FAMILY}-N{STRIDE_N}-{_h_tag(decision_h)}",
            "window": window.name,
            "window_label": window.label,
            "sample_index": sample_i,
            "decision_ts": decision_ts.isoformat(),
            "entry_ts": idx[entry_i].isoformat(),
            "side": side,
            "entry_price": entry_price,
            "exit_price": exit_px,
            "exit_reason": exit_reason,
            "hold_min": hold_min,
            "notional_usd": NOTIONAL_USD,
            "path_ok": True,
            "MFE_decision": mfe,
            "MAE_decision": mae,
            "MFE_to_exit": mfe_to_exit,
            "MAE_to_exit": mae_to_exit,
            "hit_BE": bool(mfe >= BE_PCT),
            "hit_TECH": bool(mfe >= TECH_PCT),
            "hit_MAE_tech": bool(mae >= MAE_ADVERSE_PCT),
            "hit_BE_to_exit": bool(mfe_to_exit >= BE_PCT),
            "hit_TECH_to_exit": bool(mfe_to_exit >= TECH_PCT),
            "time_to_BE_min": time_to_be,
            "time_to_tech_min": time_to_tech,
            "realized_gross": realized_gross,
            "fee_rate_primary": FEE_RATE_PRIMARY,
        }
        # Fee-floor clearance (path upper bound + realized) under stress multipliers
        for mult in FEE_STRESS:
            fee = FEE_RATE_PRIMARY * mult
            rt = 2.0 * fee
            tag = f"x{mult:g}".replace(".", "p")
            row[f"fee_rt_{tag}"] = rt
            row[f"mfe_clears_fee_{tag}"] = bool(mfe >= rt)
            row[f"realized_clears_fee_{tag}"] = bool(realized_gross >= rt)
            row[f"net_realized_{tag}"] = realized_gross - rt
        rows.append(row)
        sample_i += 1

    return pd.DataFrame(rows)


def cell_metrics(df: pd.DataFrame) -> Dict[str, Any]:
    ok = df[df["path_ok"] == True] if len(df) else df  # noqa: E712
    n = int(len(ok))
    if n == 0:
        return {"n": 0}

    hit_be = ok["hit_BE"].astype(bool)
    hit_tech = ok["hit_TECH"].astype(bool)
    ttb = ok.loc[hit_be, "time_to_BE_min"]
    out: Dict[str, Any] = {
        "n": n,
        "pct_mfe_be": round(100.0 * float(hit_be.mean()), 2),
        "pct_mfe_tech": round(100.0 * float(hit_tech.mean()), 2),
        "pct_mae_tech": round(100.0 * float(ok["hit_MAE_tech"].astype(bool).mean()), 2),
        "median_time_to_BE_min": (
            round(float(ttb.median()), 2) if len(ttb) and ttb.notna().any() else None
        ),
        "median_MFE_pct": round(float(ok["MFE_decision"].median()) * 100, 4),
        "median_MAE_pct": round(float(ok["MAE_decision"].median()) * 100, 4),
        "median_realized_gross_pct": round(float(ok["realized_gross"].median()) * 100, 4),
        "median_hold_min": round(float(ok["hold_min"].median()), 2),
        "exit_reasons": ok["exit_reason"].value_counts().to_dict(),
    }
    for mult in FEE_STRESS:
        tag = f"x{mult:g}".replace(".", "p")
        out[f"pct_mfe_clears_fee_{tag}"] = round(
            100.0 * float(ok[f"mfe_clears_fee_{tag}"].astype(bool).mean()), 2
        )
        out[f"pct_realized_clears_fee_{tag}"] = round(
            100.0 * float(ok[f"realized_clears_fee_{tag}"].astype(bool).mean()), 2
        )
        # Descriptive only — not expectancy (G4)
        out[f"median_net_realized_pct_{tag}"] = round(
            float(ok[f"net_realized_{tag}"].median()) * 100, 4
        )
    return out


def dual_window_row(cell: CellSpec, ma: Dict[str, Any], mb: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "cell_id": cell.cell_id,
        "decision_tag": _h_tag(cell.decision_min),
        "manage_tag": _h_tag(cell.manage_min) if cell.manage_min else "none",
        "mode": cell.mode,
        "A": ma,
        "B": mb,
    }


def write_matrix_results(
    path: Path,
    dual: List[Dict[str, Any]],
    meta: Dict[str, Any],
) -> None:
    lines = [
        "# Multi-Scale Path Research — Phase 2 Architecture Matrix Results",
        "",
        "> **G4 vocabulary:** upper-bound **feasibility** / path geometry only. "
        "Not expectancy, not edge, not “pays after fees,” not a promote.",
        "> Micro Entry soft-trail (E1–E3) remains **CLOSED**. Champion soak **untouched**. Trail **OFF**.",
        "",
        "| Field | Value |",
        "|-------|--------|",
        f"| **Phase** | P2 frozen architecture matrix |",
        f"| **Cells** | exactly 5 (C1–C5) |",
        f"| **Sampler** | `{SAMPLER_FAMILY}` stride N={STRIDE_N} on decision grid |",
        f"| **Manage family** | `{MANAGE_FAMILY}` (not E1–E3) |",
        f"| **End date** | {END_DATE.date()} |",
        f"| **Window A** | {WINDOW_A_DAYS}d ending {END_DATE.date()} |",
        f"| **Window B** | {WINDOW_B_DAYS}d ending {END_DATE.date()} |",
        f"| **Sealed holdout** | {SEALED_HOLDOUT} |",
        f"| **Thresholds** | BE={BE_PCT} · TECH={TECH_PCT} · MAE probe={MAE_ADVERSE_PCT} |",
        f"| **Fee primary** | {FEE_RATE_PRIMARY} (RT floor = 2×fee) |",
        f"| **Fee stress** | {list(FEE_STRESS)}× |",
        f"| **Isolation** | max concurrent=1; manage cells entry-locked |",
        f"| **OHLCV** | `{meta.get('ohlcv')}` |",
        f"| **Generated** | {meta.get('generated_at')} |",
        "",
        "## Frozen matrix",
        "",
        "| ID | Decision | Manage | Mode |",
        "|----|----------|--------|------|",
        "| C1 | 60m | none | dumb baseline |",
        "| C2 | 240m | none | dumb baseline |",
        "| C3 | 1d | none | dumb baseline |",
        "| C4 | 60m | 5m | entry-locked pure manage |",
        "| C5 | 240m | 15m | entry-locked pure manage |",
        "",
        "## Path construction",
        "",
        f"- Decision: completed `decision_TF` bar open; sample every **{STRIDE_N}** bars on that grid.",
        "- Side: alternate LONG/SHORT by accepted-entry index.",
        "- Entry: first 1m open at/after decision bar close (closed-bar).",
        "- Path: first 1m bar strictly after entry; MFE/MAE from high/low.",
        "- Max concurrent = 1: skip decision samples while prior trade still open.",
        "- Baseline: hold full decision horizon; exit at horizon end.",
        f"- Manage (`{MANAGE_FAMILY}`): on each completed manage bar — MAE≥0.40% stop, "
        "else MFE≥0.20% BE capture, else continue; horizon fallback.",
        "- No free re-entry on manage bars (entry-locked isolation).",
        "",
        "## Dual-window primary table (path upper bound)",
        "",
        "| cell | decision | manage | mode | A n | B n | A P(MFE≥0.20%) | B P(MFE≥0.20%) | "
        "A P(MFE≥0.40%) | B P(MFE≥0.40%) | A med t→BE | B med t→BE | A P(MAE≥0.40%) | B P(MAE≥0.40%) |",
        "|------|----------|--------|------|----:|----:|---------------:|---------------:|"
        "---------------:|---------------:|-----------:|-----------:|---------------:|---------------:|",
    ]
    for d in dual:
        a, b = d["A"], d["B"]
        lines.append(
            f"| {d['cell_id']} | {d['decision_tag']} | {d['manage_tag']} | {d['mode']} | "
            f"{a.get('n', 0)} | {b.get('n', 0)} | "
            f"{a.get('pct_mfe_be', '')} | {b.get('pct_mfe_be', '')} | "
            f"{a.get('pct_mfe_tech', '')} | {b.get('pct_mfe_tech', '')} | "
            f"{a.get('median_time_to_BE_min', '—')} | {b.get('median_time_to_BE_min', '—')} | "
            f"{a.get('pct_mae_tech', '')} | {b.get('pct_mae_tech', '')} |"
        )

    lines += [
        "",
        "## Fee-floor path clearance (MFE upper bound × stress)",
        "",
        "> RT fee floor = 2 × fee_rate × stress. Primary fee_rate=0.001 → RT 0.20%. "
        "These are **path clearance rates**, not fee-adj expectancy.",
        "",
        "| cell | A P(MFE≥RT)×1 | B P(MFE≥RT)×1 | A P(MFE≥RT)×1.5 | B P(MFE≥RT)×1.5 | "
        "A P(MFE≥RT)×2 | B P(MFE≥RT)×2 |",
        "|------|--------------:|--------------:|----------------:|----------------:|"
        "--------------:|--------------:|",
    ]
    for d in dual:
        a, b = d["A"], d["B"]
        lines.append(
            f"| {d['cell_id']} | "
            f"{a.get('pct_mfe_clears_fee_x1', '')} | {b.get('pct_mfe_clears_fee_x1', '')} | "
            f"{a.get('pct_mfe_clears_fee_x1p5', '')} | {b.get('pct_mfe_clears_fee_x1p5', '')} | "
            f"{a.get('pct_mfe_clears_fee_x2', '')} | {b.get('pct_mfe_clears_fee_x2', '')} |"
        )

    lines += [
        "",
        "## Realized exit path (descriptive — not expectancy)",
        "",
        "| cell | A med hold (min) | B med hold | A med realized % | B med realized % | "
        "A P(real≥RT)×1 | B P(real≥RT)×1 | A P(real≥RT)×1.5 | B P(real≥RT)×1.5 | "
        "A P(real≥RT)×2 | B P(real≥RT)×2 |",
        "|------|-----------------:|-----------:|-----------------:|-----------------:|"
        "---------------:|---------------:|-----------------:|-----------------:|"
        "---------------:|---------------:|",
    ]
    for d in dual:
        a, b = d["A"], d["B"]
        lines.append(
            f"| {d['cell_id']} | "
            f"{a.get('median_hold_min', '')} | {b.get('median_hold_min', '')} | "
            f"{a.get('median_realized_gross_pct', '')} | {b.get('median_realized_gross_pct', '')} | "
            f"{a.get('pct_realized_clears_fee_x1', '')} | {b.get('pct_realized_clears_fee_x1', '')} | "
            f"{a.get('pct_realized_clears_fee_x1p5', '')} | {b.get('pct_realized_clears_fee_x1p5', '')} | "
            f"{a.get('pct_realized_clears_fee_x2', '')} | {b.get('pct_realized_clears_fee_x2', '')} |"
        )

    lines += [
        "",
        "## Exit reason mix (manage isolation check)",
        "",
        "| cell | window | exit_reasons |",
        "|------|--------|--------------|",
    ]
    for d in dual:
        for wname, block in (("A", d["A"]), ("B", d["B"])):
            reasons = block.get("exit_reasons") or {}
            lines.append(f"| {d['cell_id']} | {wname} | `{reasons}` |")

    lines += [
        "",
        "## Interpretation rules (mandatory)",
        "",
        "1. High dual-window `P(MFE≥0.20%)` is **upper-bound room only** — not harvest proof.",
        "2. Manage cells with high BE-capture share only show that **manage resolution can stop "
        "at fee-floor path hits under entry lock** — not that a product edge exists.",
        "3. Realized fee-clearance rates below MFE clearance illustrate **path-to-exit harvest gap** "
        "(known Micro Entry lesson) without claiming $ expectancy.",
        "4. Fee stress (1.5× / 2×) is required for any later proceed language; stress collapse "
        "is a **fragility flag**, not a rank to optimize mid-flight.",
        "5. Sealed holdout was **not** used. No cell is promoted. No soak. No champion merge.",
        "6. Mechanism E / soft-trail E1–E3 remain **vetoed** (G11).",
        "",
        "## Explicit non-claims",
        "",
        "- No fee-adj multi-era expectancy, no edge, no “best cell.”",
        "- No free-harness re-entry capacity sold as manage edge.",
        "- No P3 hypothesis registration, no paper soak, no yaml promotion.",
        "",
        "## Artifacts",
        "",
        "- Labels: `logs/multi_scale_path_research/labelled/mspr_p2_*`",
        "- Tables JSON: `logs/multi_scale_path_research/phase2_window_tables.json`",
        "- This report: `logs/multi_scale_path_research/phase2_matrix_results.md`",
        "- M5 review: `docs/decisions/MULTI_SCALE_PATH_P2_M5_REVIEW.md`",
        "",
        "## Mission stop line",
        "",
        "**P2 matrix complete — M5 feasibility review ready. Stop. No P3/P4.**",
        "",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ohlcv", type=Path, default=OHLCV_DEFAULT)
    p.add_argument("--out-root", type=Path, default=OUT_ROOT)
    args = p.parse_args(argv)

    out_root = args.out_root
    labelled_dir = out_root / "labelled"
    labelled_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading OHLCV: {args.ohlcv}")
    ohlcv = load_ohlcv(args.ohlcv)
    print(f"  bars={len(ohlcv)}  [{ohlcv.index.min()} .. {ohlcv.index.max()}]")

    windows = locked_windows()
    all_frames: List[pd.DataFrame] = []
    dual: List[Dict[str, Any]] = []
    tables: Dict[str, Any] = {
        "phase": "P2",
        "sampler_family": SAMPLER_FAMILY,
        "stride_n": STRIDE_N,
        "manage_family": MANAGE_FAMILY,
        "end_date": str(END_DATE.date()),
        "be_pct": BE_PCT,
        "tech_pct": TECH_PCT,
        "fee_rate_primary": FEE_RATE_PRIMARY,
        "fee_stress": list(FEE_STRESS),
        "sealed_holdout": SEALED_HOLDOUT,
        "cells": {},
        "g4_note": "Upper-bound feasibility only; not a product claim",
        "mission_stop": "P2 matrix complete — M5 feasibility review ready. Stop. No P3/P4.",
    }

    for cell in FROZEN_CELLS:
        print(
            f"Cell {cell.cell_id}: decision={_h_tag(cell.decision_min)} "
            f"manage={_h_tag(cell.manage_min) if cell.manage_min else 'none'} mode={cell.mode}"
        )
        by_w: Dict[str, Any] = {}
        for w in windows:
            df = run_cell(ohlcv, w, cell)
            print(f"  window {w.name}: n={len(df)}")
            out_pq = labelled_dir / f"mspr_p2_{cell.cell_id}_window_{w.name}_labels.parquet"
            out_csv = labelled_dir / f"mspr_p2_{cell.cell_id}_window_{w.name}_labels.csv"
            df.to_parquet(out_pq, index=False)
            df.to_csv(out_csv, index=False)
            all_frames.append(df)
            m = cell_metrics(df)
            by_w[w.name] = m
        dual.append(dual_window_row(cell, by_w["A"], by_w["B"]))
        tables["cells"][cell.cell_id] = {
            "decision_min": cell.decision_min,
            "manage_min": cell.manage_min,
            "mode": cell.mode,
            "windows": by_w,
        }

    if all_frames:
        all_df = pd.concat(all_frames, ignore_index=True)
    else:
        all_df = pd.DataFrame()
    all_path = labelled_dir / "mspr_p2_all_labels.parquet"
    all_csv = labelled_dir / "mspr_p2_all_labels.csv"
    all_df.to_parquet(all_path, index=False)
    all_df.to_csv(all_csv, index=False)
    print(f"Wrote combined labels n={len(all_df)}")

    tables_path = out_root / "phase2_window_tables.json"
    tables_path.write_text(json.dumps(tables, indent=2, default=str), encoding="utf-8")

    meta = {
        "ohlcv": str(
            args.ohlcv.relative_to(PROJECT_ROOT)
            if args.ohlcv.is_relative_to(PROJECT_ROOT)
            else args.ohlcv
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    map_path = out_root / "phase2_matrix_results.md"
    write_matrix_results(map_path, dual, meta)
    print(f"Wrote {map_path}")
    print(f"Wrote {tables_path}")
    print("P2 matrix complete — M5 feasibility review ready. Stop. No P3/P4.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
