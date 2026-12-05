#!/usr/bin/env python3
"""Multi-Scale Path Research — P3 frozen hypothesis matrix (exactly 6 cells).

Mission SOT: root AGENTS.md (P3 Hypothesis Testing Mission)
Vocabulary: feasibility / candidate only — never edge/promote/playbook

Usage:
  PYTHONPATH=. python scripts/mspr_phase3_hypothesis_matrix.py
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

# --- Locks from P0–P2 (do not change without charter amendment) ---
END_DATE = pd.Timestamp("2026-07-08", tz="UTC")
WINDOW_A_DAYS = 60
WINDOW_B_DAYS = 90
HOLDOUT_START = pd.Timestamp("2026-01-01", tz="UTC")
HOLDOUT_END = pd.Timestamp("2026-04-09", tz="UTC")  # exclusive
BE_PCT = 0.002  # 0.20%
TECH_PCT = 0.004  # 0.40%
MAE_ADVERSE_PCT = 0.004  # 0.40%
TRAIL_BAND_PCT = 0.004  # conservative soft-trail 0.40% band
TRAIL_ACTIVATE_PCT = 0.004  # activate at 0.40% favorable
STRIDE_N = 4  # same N as P2
FEE_RATE_PRIMARY = 0.001
FEE_STRESS = (1.0, 1.5, 2.0)
NOTIONAL_USD = 500.0
SAMPLER_FAMILY = "S-dumb-decision-grid"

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
    close_rule: str  # fixed_horizon | be_mae_time | soft_trail_040
    manage_min: Optional[int]  # for be_mae_time only; None otherwise
    entry_locked: bool


# Exactly 6 cells — no additions
FROZEN_CELLS: Tuple[CellSpec, ...] = (
    CellSpec("H1", 60, "fixed_horizon", None, False),
    CellSpec("H2", 60, "be_mae_time", 5, True),
    CellSpec("H3", 60, "soft_trail_040", None, True),
    CellSpec("H4", 240, "fixed_horizon", None, False),
    CellSpec("H5", 240, "be_mae_time", 15, True),
    CellSpec("H6", 240, "soft_trail_040", None, True),
)


def locked_windows() -> List[WindowSpec]:
    """Evaluation windows A/B + sealed holdout H (confirm only)."""
    end_exclusive = END_DATE + pd.Timedelta(days=1)
    a_start = END_DATE - pd.Timedelta(days=WINDOW_A_DAYS - 1)
    b_start = END_DATE - pd.Timedelta(days=WINDOW_B_DAYS - 1)
    return [
        WindowSpec("A", f"{WINDOW_A_DAYS}d", a_start, end_exclusive),
        WindowSpec("B", f"{WINDOW_B_DAYS}d", b_start, end_exclusive),
        WindowSpec("H", "holdout", HOLDOUT_START, HOLDOUT_END),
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


def close_rule_label(rule: str) -> str:
    return {
        "fixed_horizon": "Fixed-horizon baseline",
        "be_mae_time": "BE-or-MAE-or-Time (dumb)",
        "soft_trail_040": "Conservative soft-trail (0.40% band)",
    }.get(rule, rule)


def build_closed_bar_opens(ohlcv_1m: pd.DataFrame, bar_min: int) -> pd.DatetimeIndex:
    idx = ohlcv_1m.index
    freq = f"{bar_min}min"
    bucket = idx.floor(freq)
    counts = pd.Series(1, index=idx).groupby(bucket).sum()
    complete = counts[counts >= bar_min].index
    return pd.DatetimeIndex(complete).sort_values()


def _path_fav_adv(
    side: str, entry: float, highs: np.ndarray, lows: np.ndarray
) -> Tuple[np.ndarray, np.ndarray]:
    if side == "SHORT":
        fav = (entry - lows) / entry
        adv = (highs - entry) / entry
    else:
        fav = (highs - entry) / entry
        adv = (entry - lows) / entry
    return fav, adv


def _realized_gross(side: str, entry: float, exit_px: float) -> float:
    if entry <= 0:
        return 0.0
    if side == "LONG":
        return (exit_px - entry) / entry
    return (entry - exit_px) / entry


def _exit_fixed_horizon(
    side: str,
    entry: float,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
) -> Tuple[int, float, str]:
    """Exit at last bar close of decision horizon."""
    off = len(closes) - 1
    return off, float(closes[off]), "horizon"


def _exit_be_mae_time(
    side: str,
    entry: float,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    manage_min: int,
) -> Tuple[int, float, str]:
    """On each completed manage bar: MAE stop → BE capture → else horizon."""
    n = len(closes)
    fav, adv = _path_fav_adv(side, entry, highs, lows)
    mfe_run = np.maximum.accumulate(fav)
    mae_run = np.maximum.accumulate(adv)
    n_manage = n // manage_min
    for k in range(1, n_manage + 1):
        end_off = k * manage_min
        i = end_off - 1
        if float(mae_run[i]) >= MAE_ADVERSE_PCT:
            return i, float(closes[i]), "manage_mae_stop"
        if float(mfe_run[i]) >= BE_PCT:
            return i, float(closes[i]), "manage_be_capture"
    off = n - 1
    return off, float(closes[off]), "horizon"


def _exit_soft_trail_040(
    side: str,
    entry: float,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
) -> Tuple[int, float, str]:
    """Conservative soft-trail 0.40% band on 1m spine (entry-locked hold).

    Frozen rule (not E1–E3 C0 bands):
    - Pre-activation: exit if running MAE ≥ 0.40% at bar close (adverse stop)
    - Activate when running MFE ≥ 0.40%
    - After activate: trail stop = extreme ± 0.40% band; hit → exit at stop
    - Else exit at decision horizon close
    Path honesty: MAE-first within bar when both could hit (conservative).
    """
    n = len(closes)
    extreme = entry  # best price for side
    trail_active = False
    trail_stop: Optional[float] = None

    for i in range(n):
        h, l, c = float(highs[i]), float(lows[i]), float(closes[i])

        if side == "LONG":
            # Pre-update adverse check at worst of bar if trail not active
            if not trail_active:
                mae = (entry - l) / entry
                mfe = (h - entry) / entry
                # MAE-first if both could trigger in same bar
                if mae >= MAE_ADVERSE_PCT:
                    # exit at adverse stop price
                    stop_px = entry * (1.0 - MAE_ADVERSE_PCT)
                    # if low went through, fill at stop
                    return i, stop_px, "mae_stop"
                if mfe >= TRAIL_ACTIVATE_PCT:
                    trail_active = True
                    extreme = max(extreme, h, entry)
                    trail_stop = extreme * (1.0 - TRAIL_BAND_PCT)
            else:
                # Ratchet extreme first on favorable excursion
                if h > extreme:
                    extreme = h
                    trail_stop = extreme * (1.0 - TRAIL_BAND_PCT)
                assert trail_stop is not None
                if l <= trail_stop:
                    return i, float(trail_stop), "trail_stop"
        else:  # SHORT
            if not trail_active:
                mae = (h - entry) / entry
                mfe = (entry - l) / entry
                if mae >= MAE_ADVERSE_PCT:
                    stop_px = entry * (1.0 + MAE_ADVERSE_PCT)
                    return i, stop_px, "mae_stop"
                if mfe >= TRAIL_ACTIVATE_PCT:
                    trail_active = True
                    extreme = min(extreme, l, entry)
                    trail_stop = extreme * (1.0 + TRAIL_BAND_PCT)
            else:
                if l < extreme:
                    extreme = l
                    trail_stop = extreme * (1.0 + TRAIL_BAND_PCT)
                assert trail_stop is not None
                if h >= trail_stop:
                    return i, float(trail_stop), "trail_stop"

    off = n - 1
    return off, float(closes[off]), "horizon"


def run_cell(
    ohlcv: pd.DataFrame,
    window: WindowSpec,
    cell: CellSpec,
) -> pd.DataFrame:
    """Run one frozen hypothesis cell (max concurrent 1; manage arms entry-locked)."""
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
    rows: List[Dict[str, Any]] = []
    sample_i = 0
    flat_after_i = 0

    for decision_ts in sampled:
        bar_close = decision_ts + pd.Timedelta(minutes=cell.decision_min)
        entry_i = int(idx.searchsorted(bar_close, side="left"))
        if entry_i >= len(idx):
            continue
        if entry_i < flat_after_i:
            continue

        path_start = entry_i + 1
        if path_start + decision_h > len(idx):
            continue

        entry_price = float(opens[entry_i])
        if entry_price <= 0:
            continue

        side = "LONG" if (sample_i % 2 == 0) else "SHORT"
        ph = highs[path_start : path_start + decision_h]
        pl = lows[path_start : path_start + decision_h]
        pc = closes[path_start : path_start + decision_h]
        if len(ph) < decision_h:
            continue

        if cell.close_rule == "fixed_horizon":
            exit_off, exit_px, exit_reason = _exit_fixed_horizon(side, entry_price, ph, pl, pc)
        elif cell.close_rule == "be_mae_time":
            assert cell.manage_min is not None
            exit_off, exit_px, exit_reason = _exit_be_mae_time(
                side, entry_price, ph, pl, pc, cell.manage_min
            )
        elif cell.close_rule == "soft_trail_040":
            exit_off, exit_px, exit_reason = _exit_soft_trail_040(
                side, entry_price, ph, pl, pc
            )
        else:
            raise ValueError(f"Unknown close_rule {cell.close_rule}")

        hold_min = int(exit_off + 1)
        realized_gross = _realized_gross(side, entry_price, exit_px)
        fav, adv = _path_fav_adv(side, entry_price, ph[: hold_min], pl[: hold_min])
        mfe = float(np.maximum.accumulate(fav)[-1]) if hold_min else 0.0
        mae = float(np.maximum.accumulate(adv)[-1]) if hold_min else 0.0

        flat_after_i = path_start + exit_off + 1

        row: Dict[str, Any] = {
            "cell_id": cell.cell_id,
            "close_rule": cell.close_rule,
            "close_rule_label": close_rule_label(cell.close_rule),
            "decision_min": decision_h,
            "decision_tag": _h_tag(decision_h),
            "manage_min": cell.manage_min if cell.manage_min is not None else 0,
            "entry_locked": bool(cell.entry_locked or cell.close_rule != "fixed_horizon"),
            "sampler_id": f"{SAMPLER_FAMILY}-N{STRIDE_N}-{_h_tag(decision_h)}",
            "window": window.name,
            "window_label": window.label,
            "sample_index": sample_i,
            "decision_ts": decision_ts.isoformat(),
            "entry_ts": idx[entry_i].isoformat(),
            "side": side,
            "entry_price": entry_price,
            "exit_price": float(exit_px),
            "exit_reason": exit_reason,
            "hold_min": hold_min,
            "notional_usd": NOTIONAL_USD,
            "path_ok": True,
            "MFE_to_exit": mfe,
            "MAE_to_exit": mae,
            "realized_gross": realized_gross,
            "gross_pnl_usd": realized_gross * NOTIONAL_USD,
            "fee_rate_primary": FEE_RATE_PRIMARY,
        }
        for mult in FEE_STRESS:
            fee = FEE_RATE_PRIMARY * mult
            rt_fee_usd = 2.0 * fee * NOTIONAL_USD
            net = realized_gross * NOTIONAL_USD - rt_fee_usd
            tag = f"x{mult:g}".replace(".", "p")
            row[f"rt_fee_usd_{tag}"] = rt_fee_usd
            row[f"net_pnl_usd_{tag}"] = net
            row[f"net_positive_{tag}"] = bool(net > 0)
        rows.append(row)
        sample_i += 1

    return pd.DataFrame(rows)


def max_drawdown_usd(nets: np.ndarray) -> float:
    """Max peak-to-trough drawdown on cumulative net equity (USD, ≥0)."""
    if len(nets) == 0:
        return 0.0
    equity = np.cumsum(nets)
    peak = np.maximum.accumulate(equity)
    dd = peak - equity
    return float(dd.max()) if len(dd) else 0.0


def cell_metrics(df: pd.DataFrame, fee_tag: str = "x1") -> Dict[str, Any]:
    ok = df[df["path_ok"] == True] if len(df) else df  # noqa: E712
    n = int(len(ok))
    if n == 0:
        return {"n": 0}

    net_col = f"net_pnl_usd_{fee_tag}"
    pos_col = f"net_positive_{fee_tag}"
    nets = ok[net_col].to_numpy(dtype=float)
    out: Dict[str, Any] = {
        "n": n,
        "net_pnl_usd": round(float(nets.sum()), 4),
        "median_trade_pnl_usd": round(float(np.median(nets)), 4),
        "mean_trade_pnl_usd": round(float(nets.mean()), 4),
        "pct_positive": round(100.0 * float(ok[pos_col].astype(bool).mean()), 2),
        "max_dd_usd": round(max_drawdown_usd(nets), 4),
        "median_hold_min": round(float(ok["hold_min"].median()), 2),
        "median_realized_gross_pct": round(float(ok["realized_gross"].median()) * 100, 4),
        "exit_reasons": ok["exit_reason"].value_counts().to_dict(),
    }
    # Stress pack at primary metrics call site uses fee_tag=x1; also embed all stress nets
    for mult in FEE_STRESS:
        tag = f"x{mult:g}".replace(".", "p")
        nts = ok[f"net_pnl_usd_{tag}"].to_numpy(dtype=float)
        out[f"net_pnl_usd_{tag}"] = round(float(nts.sum()), 4)
        out[f"pct_positive_{tag}"] = round(
            100.0 * float(ok[f"net_positive_{tag}"].astype(bool).mean()), 2
        )
        out[f"median_trade_pnl_usd_{tag}"] = round(float(np.median(nts)), 4)
        out[f"max_dd_usd_{tag}"] = round(max_drawdown_usd(nts), 4)
    return out


def dual_window_green(ma: Dict[str, Any], mb: Dict[str, Any], fee_tag: str = "x1") -> bool:
    """Descriptive dual-window feasibility: both windows net_pnl ≥ 0 at fee stress tag."""
    if ma.get("n", 0) == 0 or mb.get("n", 0) == 0:
        return False
    key = f"net_pnl_usd_{fee_tag}" if fee_tag != "x1" else "net_pnl_usd"
    # always use stress keys for consistency
    ka = f"net_pnl_usd_{fee_tag}"
    return float(ma.get(ka, ma.get("net_pnl_usd", -1))) >= 0.0 and float(
        mb.get(ka, mb.get("net_pnl_usd", -1))
    ) >= 0.0


def write_results(
    path: Path,
    dual: List[Dict[str, Any]],
    holdout: List[Dict[str, Any]],
    meta: Dict[str, Any],
) -> None:
    lines = [
        "# Multi-Scale Path Research — Phase 3 Hypothesis Matrix Results",
        "",
        "> **Vocabulary:** feasibility / candidate only. Not edge, not promote, not playbook.",
        "> Micro Entry remains **CLOSED**. Champion soak **untouched**. Trail default **OFF** on champion.",
        "> Soft-trail here is a **pre-registered dumb-entry close rule** (0.40% band), not a reopen of E1–E3 on C0.",
        "",
        "| Field | Value |",
        "|-------|--------|",
        f"| **Phase** | P3 frozen hypothesis matrix (6 cells) |",
        f"| **Sampler** | `{SAMPLER_FAMILY}` stride N={STRIDE_N} |",
        f"| **End date (A/B)** | {END_DATE.date()} |",
        f"| **Window A / B** | {WINDOW_A_DAYS}d / {WINDOW_B_DAYS}d ending {END_DATE.date()} |",
        f"| **Sealed holdout** | {HOLDOUT_START.date()} ≤ t < {HOLDOUT_END.date()} (confirm only) |",
        f"| **Fee primary** | {FEE_RATE_PRIMARY} (RT = 2×fee × notional) |",
        f"| **Fee stress** | {list(FEE_STRESS)}× |",
        f"| **Notional** | ${NOTIONAL_USD:.0f} / trade |",
        f"| **Isolation** | manage/trail arms entry-locked; max concurrent 1 |",
        f"| **OHLCV** | `{meta.get('ohlcv')}` |",
        f"| **Generated** | {meta.get('generated_at')} |",
        "",
        "## Frozen 6-cell matrix",
        "",
        "| ID | Decision | Close-rule family | Manage |",
        "|----|----------|-------------------|--------|",
        "| H1 | 60m | Fixed-horizon baseline | None |",
        "| H2 | 60m | BE-or-MAE-or-Time (dumb) | Entry-locked 5m |",
        "| H3 | 60m | Conservative soft-trail (0.40% band) | Entry-locked |",
        "| H4 | 240m | Fixed-horizon baseline | None |",
        "| H5 | 240m | BE-or-MAE-or-Time (dumb) | Entry-locked 15m |",
        "| H6 | 240m | Conservative soft-trail (0.40% band) | Entry-locked |",
        "",
        "## Close-rule definitions (frozen)",
        "",
        "1. **Fixed-horizon baseline** — hold full decision TF; exit at horizon 1m close.",
        "2. **BE-or-MAE-or-Time (dumb)** — on each completed manage bar: MAE≥0.40% stop, "
        "else MFE≥0.20% BE capture at manage close, else continue to horizon.",
        "3. **Conservative soft-trail (0.40% band)** — on 1m spine: MAE≥0.40% stop pre-activation; "
        "activate at MFE≥0.40%; trail stop = extreme ±0.40%; else horizon. "
        "Entry-locked (no re-entry).",
        "",
        "## Dual-window primary table (fee-adj net, primary fee ×1)",
        "",
        "| cell | decision | rule | A n | B n | A net $ | B net $ | A P(+) | B P(+) | "
        "A med $ | B med $ | A maxDD $ | B maxDD $ | dual green ×1 |",
        "|------|----------|------|----:|----:|--------:|--------:|-------:|-------:|"
        "--------:|--------:|----------:|----------:|:-------------:|",
    ]
    for d in dual:
        a, b = d["A"], d["B"]
        green = "YES" if d.get("dual_green_x1") else "no"
        lines.append(
            f"| {d['cell_id']} | {d['decision_tag']} | {d['close_rule']} | "
            f"{a.get('n', 0)} | {b.get('n', 0)} | "
            f"{a.get('net_pnl_usd_x1', a.get('net_pnl_usd', ''))} | "
            f"{b.get('net_pnl_usd_x1', b.get('net_pnl_usd', ''))} | "
            f"{a.get('pct_positive_x1', a.get('pct_positive', ''))} | "
            f"{b.get('pct_positive_x1', b.get('pct_positive', ''))} | "
            f"{a.get('median_trade_pnl_usd_x1', a.get('median_trade_pnl_usd', ''))} | "
            f"{b.get('median_trade_pnl_usd_x1', b.get('median_trade_pnl_usd', ''))} | "
            f"{a.get('max_dd_usd_x1', a.get('max_dd_usd', ''))} | "
            f"{b.get('max_dd_usd_x1', b.get('max_dd_usd', ''))} | {green} |"
        )

    lines += [
        "",
        "## Fee stress (1.5× and 2×) — dual-window net $",
        "",
        "| cell | A net ×1.5 | B net ×1.5 | dual green ×1.5 | A net ×2 | B net ×2 | dual green ×2 |",
        "|------|-----------:|-----------:|:---------------:|---------:|---------:|:-------------:|",
    ]
    for d in dual:
        a, b = d["A"], d["B"]
        g15 = "YES" if d.get("dual_green_x1p5") else "no"
        g2 = "YES" if d.get("dual_green_x2") else "no"
        lines.append(
            f"| {d['cell_id']} | {a.get('net_pnl_usd_x1p5', '')} | {b.get('net_pnl_usd_x1p5', '')} | {g15} | "
            f"{a.get('net_pnl_usd_x2', '')} | {b.get('net_pnl_usd_x2', '')} | {g2} |"
        )

    lines += [
        "",
        "## Sealed holdout (confirm only — never used for selection)",
        "",
        "| cell | H n | H net ×1 | H P(+) ×1 | H med $ ×1 | H maxDD ×1 | H net ×1.5 | H net ×2 |",
        "|------|----:|---------:|----------:|-----------:|-----------:|-----------:|---------:|",
    ]
    for h in holdout:
        m = h["H"]
        lines.append(
            f"| {h['cell_id']} | {m.get('n', 0)} | {m.get('net_pnl_usd_x1', '')} | "
            f"{m.get('pct_positive_x1', '')} | {m.get('median_trade_pnl_usd_x1', '')} | "
            f"{m.get('max_dd_usd_x1', '')} | {m.get('net_pnl_usd_x1p5', '')} | "
            f"{m.get('net_pnl_usd_x2', '')} |"
        )

    lines += [
        "",
        "## Exit reason mix",
        "",
        "| cell | window | exit_reasons |",
        "|------|--------|--------------|",
    ]
    for d in dual:
        for wname in ("A", "B"):
            reasons = d[wname].get("exit_reasons") or {}
            lines.append(f"| {d['cell_id']} | {wname} | `{reasons}` |")
    for h in holdout:
        reasons = h["H"].get("exit_reasons") or {}
        lines.append(f"| {h['cell_id']} | H | `{reasons}` |")

    lines += [
        "",
        "## Selection vs confirmation discipline",
        "",
        "1. **Selection windows** = A and B only. A cell is dual-window green at fee tag only if "
        "net PnL ≥ 0 on **both** A and B at that fee tag.",
        "2. **Holdout** is reported for all cells but used only as **confirmation** if a cell is "
        "dual-window green at primary fee — never to pick winners among red cells.",
        "3. Fee stress 1.5× / 2× must hold for any later proceed language (G2).",
        "4. No vocabulary of edge / promote / playbook / soak.",
        "",
        "## Explicit non-claims",
        "",
        "- No multi-era expectancy claim beyond dual-window + holdout descriptive nets.",
        "- No champion merge, no soak, no yaml promotion.",
        "- No free-harness re-entry capacity sold as manage edge.",
        "",
        "## Artifacts",
        "",
        "- Labels: `logs/multi_scale_path_research/labelled/mspr_p3_*`",
        "- Tables JSON: `logs/multi_scale_path_research/phase3_window_tables.json`",
        "- This report: `logs/multi_scale_path_research/phase3_hypothesis_results.md`",
        "- M5 review: `docs/decisions/MULTI_SCALE_PATH_P3_M5_REVIEW.md`",
        "",
        "## Mission stop line",
        "",
        "**P3 matrix complete — M5 hypothesis review ready. Stop. No P4/soak.**",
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

    windows = {w.name: w for w in locked_windows()}
    all_frames: List[pd.DataFrame] = []
    dual: List[Dict[str, Any]] = []
    holdout_rows: List[Dict[str, Any]] = []
    tables: Dict[str, Any] = {
        "phase": "P3",
        "sampler_family": SAMPLER_FAMILY,
        "stride_n": STRIDE_N,
        "end_date": str(END_DATE.date()),
        "holdout": f"{HOLDOUT_START.date()}..{HOLDOUT_END.date()}",
        "fee_rate_primary": FEE_RATE_PRIMARY,
        "fee_stress": list(FEE_STRESS),
        "notional_usd": NOTIONAL_USD,
        "cells": {},
        "g4_note": "Feasibility / candidate only; not a product claim",
        "mission_stop": "P3 matrix complete — M5 hypothesis review ready. Stop. No P4/soak.",
    }

    assert len(FROZEN_CELLS) == 6

    for cell in FROZEN_CELLS:
        print(
            f"Cell {cell.cell_id}: decision={_h_tag(cell.decision_min)} "
            f"rule={cell.close_rule} locked={cell.entry_locked}"
        )
        by_w: Dict[str, Any] = {}
        for wname in ("A", "B", "H"):
            w = windows[wname]
            df = run_cell(ohlcv, w, cell)
            print(f"  window {wname}: n={len(df)}")
            out_pq = labelled_dir / f"mspr_p3_{cell.cell_id}_window_{wname}_labels.parquet"
            out_csv = labelled_dir / f"mspr_p3_{cell.cell_id}_window_{wname}_labels.csv"
            df.to_parquet(out_pq, index=False)
            df.to_csv(out_csv, index=False)
            all_frames.append(df)
            by_w[wname] = cell_metrics(df)
        dual.append(
            {
                "cell_id": cell.cell_id,
                "decision_tag": _h_tag(cell.decision_min),
                "close_rule": cell.close_rule,
                "close_rule_label": close_rule_label(cell.close_rule),
                "A": by_w["A"],
                "B": by_w["B"],
                "dual_green_x1": dual_window_green(by_w["A"], by_w["B"], "x1"),
                "dual_green_x1p5": dual_window_green(by_w["A"], by_w["B"], "x1p5"),
                "dual_green_x2": dual_window_green(by_w["A"], by_w["B"], "x2"),
            }
        )
        holdout_rows.append(
            {
                "cell_id": cell.cell_id,
                "decision_tag": _h_tag(cell.decision_min),
                "close_rule": cell.close_rule,
                "H": by_w["H"],
            }
        )
        tables["cells"][cell.cell_id] = {
            "decision_min": cell.decision_min,
            "close_rule": cell.close_rule,
            "manage_min": cell.manage_min,
            "entry_locked": cell.entry_locked,
            "windows": by_w,
            "dual_green_x1": dual[-1]["dual_green_x1"],
            "dual_green_x1p5": dual[-1]["dual_green_x1p5"],
            "dual_green_x2": dual[-1]["dual_green_x2"],
        }

    all_df = pd.concat(all_frames, ignore_index=True) if all_frames else pd.DataFrame()
    all_path = labelled_dir / "mspr_p3_all_labels.parquet"
    all_csv = labelled_dir / "mspr_p3_all_labels.csv"
    all_df.to_parquet(all_path, index=False)
    all_df.to_csv(all_csv, index=False)
    print(f"Wrote combined labels n={len(all_df)}")

    tables_path = out_root / "phase3_window_tables.json"
    tables_path.write_text(json.dumps(tables, indent=2, default=str), encoding="utf-8")

    meta = {
        "ohlcv": str(
            args.ohlcv.relative_to(PROJECT_ROOT)
            if args.ohlcv.is_relative_to(PROJECT_ROOT)
            else args.ohlcv
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    map_path = out_root / "phase3_hypothesis_results.md"
    write_results(map_path, dual, holdout_rows, meta)
    print(f"Wrote {map_path}")
    print(f"Wrote {tables_path}")

    greens = [d["cell_id"] for d in dual if d["dual_green_x1"]]
    print(f"Dual-window green ×1 cells: {greens or '(none)'}")
    print("P3 matrix complete — M5 hypothesis review ready. Stop. No P4/soak.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
