#!/usr/bin/env python3
"""Multi-Scale Path Research — P1 cross-scale path phenomenology (upper bound only).

Charter: docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md
Namespace: multi_scale_path_research
Sampler: S-dumb-15m-grid (G3)
Vocabulary: MFE/MAE hit rates only — never expectancy/edge (G4)

Usage:
  PYTHONPATH=. python scripts/mspr_phase1_path_phenomenology.py
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# --- P0 locks (do not change without charter amendment) ---
END_DATE = pd.Timestamp("2026-07-08", tz="UTC")
WINDOW_A_DAYS = 60
WINDOW_B_DAYS = 90
HORIZONS_MIN = (1, 5, 15, 60, 240, 1440)
PRIMARY_HORIZONS = (15, 60)
BE_PCT = 0.002
TECH_PCT = 0.004
MAE_ADVERSE_PCT = 0.004
SAMPLER_ID = "S-dumb-15m-grid"
STRIDE_15M_BARS = 4  # one sample per hour on 15m grid
NOTIONAL_USD = 500.0
MIN_N_CELL = 30
FEE_RATE = 0.001  # reference only; no $ harness in P1

OHLCV_DEFAULT = PROJECT_ROOT / "data/historical/BTCUSDT_1m.parquet"
OUT_ROOT = PROJECT_ROOT / "logs/multi_scale_path_research"
LABELLED_DIR = OUT_ROOT / "labelled"


@dataclass(frozen=True)
class WindowSpec:
    name: str
    label: str
    start: pd.Timestamp  # inclusive
    end: pd.Timestamp  # exclusive end-of-day after END_DATE? decision ts in [start, end]


def locked_windows() -> List[WindowSpec]:
    """Windows A/B ending END_DATE (calendar days). Decision timestamps in [start, end_exclusive)."""
    # End date is inclusive calendar day; decisions up to 23:59 on END_DATE if data exists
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


def build_15m_closed_bar_opens(ohlcv_1m: pd.DataFrame) -> pd.DatetimeIndex:
    """Timestamps = bar open of completed 15m bars (closed-bar honesty).

    A 15m bar with open t is complete at t+15m; we only emit opens where the full
    15m of 1m data exists (last 1m bar open = t+14m present).
    """
    # Resample on 1m open times: group into 15m buckets by floor
    idx = ohlcv_1m.index
    # Floor each 1m bar to its 15m bucket open
    bucket = idx.floor("15min")
    # Count 1m bars per bucket; complete closed bar has 15 bars
    counts = pd.Series(1, index=idx).groupby(bucket).sum()
    complete = counts[counts >= 15].index
    return pd.DatetimeIndex(complete).sort_values()


def s_dumb_samples(
    ohlcv: pd.DataFrame,
    window: WindowSpec,
) -> pd.DataFrame:
    """S-dumb-15m-grid: every STRIDE completed 15m bars, alt L/S, entry = next 1m open after decision.

    Decision timestamp = open of completed 15m bar (charter).
    Path starts first 1m bar strictly after entry (entry is next 1m open after decision).
    """
    bar_opens = build_15m_closed_bar_opens(ohlcv)
    # Only decisions whose 15m bar is fully inside the window's calendar and decision open in range
    mask = (bar_opens >= window.start) & (bar_opens < window.end)
    candidates = bar_opens[mask]
    # stride every 4 completed 15m bars among candidates — charter: every 4 on the grid.
    # Apply stride on the global 15m grid (not window-local reindex) for stability:
    # keep bars where (bar_open // 15min) index on full series % 4 == 0 after alignment.
    # Practical: take every 4th among chronologically sorted complete 15m opens in window.
    sampled = candidates[::STRIDE_15M_BARS]

    rows: List[Dict[str, Any]] = []
    idx = ohlcv.index
    opens = ohlcv["open"].to_numpy(dtype=float)
    highs = ohlcv["high"].to_numpy(dtype=float)
    lows = ohlcv["low"].to_numpy(dtype=float)
    closes = ohlcv["close"].to_numpy(dtype=float)

    max_h = max(HORIZONS_MIN)
    sample_i = 0
    for decision_ts in sampled:
        # Entry: next 1m bar open after decision timestamp
        # decision_ts is 15m bar open; closed-bar means bar completed at decision_ts+15m.
        # Charter: "timestamps = bar open of completed bar" and "Entry price = Next 1m bar open after decision timestamp"
        # After the completed 15m bar's open, the bar runs for 15 minutes. Conservative closed-bar:
        # decision available only after bar close = decision_ts + 15m; next 1m open = that close time.
        # Align with micro labeller: entry after decision; use first 1m open strictly after bar close.
        bar_close = decision_ts + pd.Timedelta(minutes=15)
        entry_i = int(idx.searchsorted(bar_close, side="left"))
        # If bar_close lands exactly on a 1m open, that open is the first tradeable open at decision
        if entry_i >= len(idx):
            continue
        entry_ts = idx[entry_i]
        # Require room for longest horizon labels (path starts strictly after entry)
        path_start = entry_i + 1
        if path_start + max_h > len(idx):
            continue  # incomplete max horizon — drop for dual-window honesty

        entry_price = float(opens[entry_i])
        if entry_price <= 0:
            continue

        side = "LONG" if (sample_i % 2 == 0) else "SHORT"
        # Vol feature: 60m realized range on 1m spine ending at last completed bar at decision
        # Use bars with open in (decision_ts - 60m, decision_ts] relative to bar close context:
        # last completed 1m at/before bar_close - 1m
        end_vol_i = entry_i  # inclusive end = entry bar (known at entry)
        start_vol_i = max(0, end_vol_i - 59)
        if end_vol_i - start_vol_i + 1 < 30:
            vol_range_rel = np.nan
        else:
            seg_h = highs[start_vol_i : end_vol_i + 1]
            seg_l = lows[start_vol_i : end_vol_i + 1]
            rh, rl = float(seg_h.max()), float(seg_l.min())
            vol_range_rel = (rh - rl) / entry_price if entry_price > 0 else np.nan

        # Path labels from first bar strictly after entry
        path_end = path_start + max_h
        ph = highs[path_start:path_end]
        pl = lows[path_start:path_end]
        n_path = len(ph)
        if n_path < max_h:
            continue

        if side == "SHORT":
            fav = (entry_price - pl) / entry_price
            adv = (ph - entry_price) / entry_price
        else:
            fav = (ph - entry_price) / entry_price
            adv = (entry_price - pl) / entry_price

        mfe_run = np.maximum.accumulate(fav)
        mae_run = np.maximum.accumulate(adv)

        be_hits = np.where(fav >= BE_PCT)[0]
        tech_hits = np.where(fav >= TECH_PCT)[0]
        time_to_be = float(be_hits[0] + 1) if len(be_hits) else np.nan
        time_to_tech = float(tech_hits[0] + 1) if len(tech_hits) else np.nan

        row: Dict[str, Any] = {
            "sampler_id": SAMPLER_ID,
            "window": window.name,
            "window_label": window.label,
            "sample_index": sample_i,
            "decision_ts": decision_ts.isoformat(),
            "entry_ts": entry_ts.isoformat(),
            "side": side,
            "entry_price": entry_price,
            "notional_usd": NOTIONAL_USD,
            "vol_range_60m_rel": vol_range_rel,
            "path_ok": True,
            "path_bars": int(n_path),
            "time_to_BE_min": time_to_be,
            "time_to_tech_min": time_to_tech,
            "fee_rate_ref": FEE_RATE,
        }
        for h in HORIZONS_MIN:
            tag = _h_tag(h)
            k = h - 1
            mfe = float(mfe_run[k])
            mae = float(mae_run[k])
            row[f"MFE_{tag}"] = mfe
            row[f"MAE_{tag}"] = mae
            row[f"hit_BE_{tag}"] = bool(mfe >= BE_PCT)
            row[f"hit_TECH_{tag}"] = bool(mfe >= TECH_PCT)
            row[f"hit_MAE_tech_{tag}"] = bool(mae >= MAE_ADVERSE_PCT)
            # time-to-BE if first hit within this horizon
            if len(be_hits) and be_hits[0] < h:
                row[f"time_to_BE_within_{tag}"] = float(be_hits[0] + 1)
            else:
                row[f"time_to_BE_within_{tag}"] = np.nan
        rows.append(row)
        sample_i += 1

    return pd.DataFrame(rows)


def _h_tag(h: int) -> str:
    return "1d" if h == 1440 else f"{h}m"


def assign_vol_quartiles(df: pd.DataFrame) -> pd.DataFrame:
    """Vol quartile computed within each evaluation window separately (G5)."""
    out = df.copy()
    out["vol_q"] = pd.Series(pd.NA, index=out.index, dtype="Int64")
    for w, g in out.groupby("window"):
        v = g["vol_range_60m_rel"]
        valid = v.notna()
        if valid.sum() < MIN_N_CELL:
            continue
        # qcut into 4; labels 1..4 (low..high)
        try:
            q = pd.qcut(v[valid], 4, labels=[1, 2, 3, 4], duplicates="drop")
            out.loc[g.index[valid], "vol_q"] = q.astype(int)
        except ValueError:
            # not enough unique bins
            continue
    return out


def horizon_metrics(df: pd.DataFrame, h: int) -> Dict[str, Any]:
    tag = _h_tag(h)
    ok = df[df["path_ok"] == True]  # noqa: E712
    n = int(len(ok))
    if n == 0:
        return {"horizon_min": h, "n": 0}

    mfe = ok[f"MFE_{tag}"]
    hit_be = ok[f"hit_BE_{tag}"].astype(bool)
    hit_tech = ok[f"hit_TECH_{tag}"].astype(bool)
    hit_mae = ok[f"hit_MAE_tech_{tag}"].astype(bool)
    ttb_col = f"time_to_BE_within_{tag}"
    ttb = ok.loc[hit_be, ttb_col] if ttb_col in ok.columns else pd.Series(dtype=float)

    return {
        "horizon_min": h,
        "horizon_tag": tag,
        "n": n,
        "pct_mfe_be": round(100.0 * float(hit_be.mean()), 2),
        "pct_mfe_tech": round(100.0 * float(hit_tech.mean()), 2),
        "pct_mae_tech": round(100.0 * float(hit_mae.mean()), 2),
        "median_time_to_BE_min": round(float(ttb.median()), 2) if len(ttb) and ttb.notna().any() else None,
        "median_MFE": round(float(mfe.median()) * 100, 4),  # percent points
        "p25_MFE": round(float(mfe.quantile(0.25)) * 100, 4),
        "p75_MFE": round(float(mfe.quantile(0.75)) * 100, 4),
        "primary": h in PRIMARY_HORIZONS,
    }


def vol_quartile_table(df: pd.DataFrame, h: int) -> List[Dict[str, Any]]:
    tag = _h_tag(h)
    rows: List[Dict[str, Any]] = []
    for q in (1, 2, 3, 4):
        g = df[df["vol_q"] == q]
        n = int(len(g))
        if n < MIN_N_CELL:
            rows.append(
                {
                    "horizon_min": h,
                    "vol_q": q,
                    "n": n,
                    "suppressed": True,
                    "reason": f"n<{MIN_N_CELL}",
                }
            )
            continue
        rows.append(
            {
                "horizon_min": h,
                "vol_q": q,
                "n": n,
                "suppressed": False,
                "pct_mfe_be": round(100.0 * float(g[f"hit_BE_{tag}"].mean()), 2),
                "pct_mfe_tech": round(100.0 * float(g[f"hit_TECH_{tag}"].mean()), 2),
                "pct_mae_tech": round(100.0 * float(g[f"hit_MAE_tech_{tag}"].mean()), 2),
                "median_MFE_pct": round(float(g[f"MFE_{tag}"].median()) * 100, 4),
            }
        )
    return rows


def rank_inversion_flags(table_a: List[Dict], table_b: List[Dict]) -> List[str]:
    """Flag if primary-horizon ordering of pct_mfe_be inverts A vs B (among all horizons)."""
    flags: List[str] = []
    by_h_a = {r["horizon_min"]: r for r in table_a if r.get("n", 0) > 0}
    by_h_b = {r["horizon_min"]: r for r in table_b if r.get("n", 0) > 0}
    hs = sorted(set(by_h_a) & set(by_h_b))
    if len(hs) < 2:
        return flags
    order_a = sorted(hs, key=lambda h: by_h_a[h]["pct_mfe_be"], reverse=True)
    order_b = sorted(hs, key=lambda h: by_h_b[h]["pct_mfe_be"], reverse=True)
    if order_a != order_b:
        flags.append(
            f"Horizon rank by pct_mfe_be INVERTS: A={order_a} vs B={order_b}"
        )
    # pairwise primary
    for h in PRIMARY_HORIZONS:
        if h in by_h_a and h in by_h_b:
            da = by_h_a[h]["pct_mfe_be"] - by_h_b[h]["pct_mfe_be"]
            if abs(da) >= 5.0:
                flags.append(
                    f"Primary {h}m pct_mfe_be gap A−B = {da:+.2f} pp (≥5 pp)"
                )
    return flags


def candidate_shortlist(
    table_a: List[Dict], table_b: List[Dict], max_n: int = 3
) -> Dict[str, Any]:
    """Upper-bound shortlist only — not a promote / not expectancy (G4).

    Classification (dual-window, both must support):
      - infeasible: both windows P(MFE≥0.20%) < 25%  OR both median_MFE < 0.10%
      - weak: not infeasible but both P(MFE≥0.20%) < 40%  OR both median_MFE < 0.20%
      - candidate: dual-window P(MFE≥0.20%) ≥ 40%  (upper-bound room only)
    Shortlist = up to max_n candidates ordered by min(A,B) P(BE), longest first among ties.
    """
    by_a = {r["horizon_min"]: r for r in table_a if r.get("n", 0) > 0}
    by_b = {r["horizon_min"]: r for r in table_b if r.get("n", 0) > 0}
    infeasible: List[Dict[str, Any]] = []
    weak: List[Dict[str, Any]] = []
    candidates: List[Dict[str, Any]] = []
    for h in HORIZONS_MIN:
        if h not in by_a or h not in by_b:
            continue
        ra, rb = by_a[h], by_b[h]
        pbe_a, pbe_b = float(ra["pct_mfe_be"]), float(rb["pct_mfe_be"])
        med_a, med_b = float(ra["median_MFE"]), float(rb["median_MFE"])
        row = {
            "horizon_min": h,
            "horizon_tag": _h_tag(h),
            "pbe_a": pbe_a,
            "pbe_b": pbe_b,
            "pbe_min": min(pbe_a, pbe_b),
            "med_mfe_a": med_a,
            "med_mfe_b": med_b,
            "mae_a": float(ra["pct_mae_tech"]),
            "mae_b": float(rb["pct_mae_tech"]),
        }
        if (pbe_a < 25.0 and pbe_b < 25.0) or (med_a < 0.10 and med_b < 0.10):
            row["class"] = "infeasible"
            infeasible.append(row)
        elif (pbe_a < 40.0 and pbe_b < 40.0) or (med_a < 0.20 and med_b < 0.20):
            row["class"] = "weak"
            weak.append(row)
        else:
            row["class"] = "candidate"
            candidates.append(row)
    candidates_sorted = sorted(
        candidates, key=lambda r: (r["pbe_min"], r["horizon_min"]), reverse=True
    )
    shortlist = candidates_sorted[:max_n]
    return {
        "infeasible": infeasible,
        "weak": weak,
        "candidates_all": candidates_sorted,
        "shortlist": shortlist,
    }


def fmt_metrics_table(rows: List[Dict[str, Any]]) -> str:
    headers = [
        "horizon",
        "n",
        "P(MFE≥0.20%)",
        "P(MFE≥0.40%)",
        "med t→BE (min)",
        "med MFE %",
        "p25 MFE %",
        "p75 MFE %",
        "P(MAE≥0.40%)",
        "role",
    ]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        role = "primary" if r.get("primary") else "secondary"
        lines.append(
            "| "
            + " | ".join(
                [
                    str(r.get("horizon_tag", r.get("horizon_min"))),
                    str(r.get("n", "")),
                    f"{r.get('pct_mfe_be', '')}",
                    f"{r.get('pct_mfe_tech', '')}",
                    str(r.get("median_time_to_BE_min") if r.get("median_time_to_BE_min") is not None else "—"),
                    f"{r.get('median_MFE', '')}",
                    f"{r.get('p25_MFE', '')}",
                    f"{r.get('p75_MFE', '')}",
                    f"{r.get('pct_mae_tech', '')}",
                    role,
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def write_path_map(
    path: Path,
    by_window: Dict[str, Any],
    flags: List[str],
    meta: Dict[str, Any],
    shortlist_pack: Optional[Dict[str, Any]] = None,
) -> None:
    a = by_window["A"]
    b = by_window["B"]
    lines = [
        "# Multi-Scale Path Research — Phase 1 Path Map (upper bound only)",
        "",
        "> **G4:** These are MFE/MAE distributions and hit rates — **not** expectancy, edge, or “pays after fees.”",
        "> Micro Entry already saw high 60m path hit rates that **failed harvest** — this map is not a re-promote of that atlas.",
        "",
        "| Field | Value |",
        "|-------|--------|",
        f"| **Sampler** | `{SAMPLER_ID}` |",
        f"| **End date** | {END_DATE.date()} |",
        f"| **Window A** | {WINDOW_A_DAYS}d ending {END_DATE.date()} |",
        f"| **Window B** | {WINDOW_B_DAYS}d ending {END_DATE.date()} |",
        f"| **Sealed holdout** | 2026-01-01 ≤ t < 2026-04-09 — **not used for ranking** |",
        f"| **Horizons (min)** | {list(HORIZONS_MIN)} |",
        f"| **Primary reporting** | 15m, 60m |",
        f"| **Thresholds** | BE={BE_PCT} · TECH={TECH_PCT} · MAE probe={MAE_ADVERSE_PCT} |",
        f"| **Secondary cut** | vol quartile (60m range/price); min_n={MIN_N_CELL} |",
        f"| **Fee ref** | fee_rate={FEE_RATE} (no $ harness in P1) |",
        f"| **OHLCV** | `{meta.get('ohlcv')}` |",
        f"| **Data span** | {meta.get('data_min')} .. {meta.get('data_max')} |",
        f"| **Generated** | {meta.get('generated_at')} |",
        "",
        "## Path construction",
        "",
        "- Decision: completed 15m bar open; sample every 4th bar (hourly).",
        "- Side: alternate LONG/SHORT by sample index.",
        "- Entry: first 1m open at/after 15m bar close (closed-bar).",
        "- Path: first 1m bar **strictly after** entry; MFE/MAE from high/low.",
        "- Samples requiring full 1440m forward path retained only.",
        "",
        "## Window A (60d) — primary table",
        "",
        fmt_metrics_table(a["horizon_table"]),
        "",
        f"**n samples (path_ok):** {a['n']}",
        "",
        "### Window A — vol quartile × primary horizons",
        "",
    ]
    for h in PRIMARY_HORIZONS:
        lines.append(f"#### Horizon {h}m")
        lines.append("")
        lines.append("| vol_q | n | P(MFE≥0.20%) | P(MFE≥0.40%) | P(MAE≥0.40%) | med MFE % | suppressed |")
        lines.append("|------:|--:|-------------:|-------------:|-------------:|----------:|:----------:|")
        for r in a["vol_tables"].get(h, []):
            if r.get("suppressed"):
                lines.append(
                    f"| {r['vol_q']} | {r['n']} | — | — | — | — | yes |"
                )
            else:
                lines.append(
                    f"| {r['vol_q']} | {r['n']} | {r['pct_mfe_be']} | {r['pct_mfe_tech']} | {r['pct_mae_tech']} | {r['median_MFE_pct']} | no |"
                )
        lines.append("")

    lines += [
        "## Window B (90d) — primary table",
        "",
        fmt_metrics_table(b["horizon_table"]),
        "",
        f"**n samples (path_ok):** {b['n']}",
        "",
        "### Window B — vol quartile × primary horizons",
        "",
    ]
    for h in PRIMARY_HORIZONS:
        lines.append(f"#### Horizon {h}m")
        lines.append("")
        lines.append("| vol_q | n | P(MFE≥0.20%) | P(MFE≥0.40%) | P(MAE≥0.40%) | med MFE % | suppressed |")
        lines.append("|------:|--:|-------------:|-------------:|-------------:|----------:|:----------:|")
        for r in b["vol_tables"].get(h, []):
            if r.get("suppressed"):
                lines.append(
                    f"| {r['vol_q']} | {r['n']} | — | — | — | — | yes |"
                )
            else:
                lines.append(
                    f"| {r['vol_q']} | {r['n']} | {r['pct_mfe_be']} | {r['pct_mfe_tech']} | {r['pct_mae_tech']} | {r['median_MFE_pct']} | no |"
                )
        lines.append("")

    lines += [
        "## Dual-window honesty (side-by-side)",
        "",
        "| horizon | A P(BE) | B P(BE) | A P(TECH) | B P(TECH) | A P(MAE≥0.40%) | B P(MAE≥0.40%) | A n | B n |",
        "|---------|--------:|--------:|----------:|----------:|---------------:|---------------:|----:|----:|",
    ]
    by_ha = {r["horizon_min"]: r for r in a["horizon_table"]}
    by_hb = {r["horizon_min"]: r for r in b["horizon_table"]}
    for h in HORIZONS_MIN:
        ra, rb = by_ha.get(h, {}), by_hb.get(h, {})
        lines.append(
            f"| {_h_tag(h)} | {ra.get('pct_mfe_be','')} | {rb.get('pct_mfe_be','')} | "
            f"{ra.get('pct_mfe_tech','')} | {rb.get('pct_mfe_tech','')} | "
            f"{ra.get('pct_mae_tech','')} | {rb.get('pct_mae_tech','')} | "
            f"{ra.get('n','')} | {rb.get('n','')} |"
        )

    lines += [
        "",
        "### Rank inversion / gap flags",
        "",
    ]
    if flags:
        for f in flags:
            lines.append(f"- **FLAG:** {f}")
    else:
        lines.append("- No horizon-rank inversion or ≥5 pp primary gap flagged.")

    lines += [
        "",
        "## Interpretation (mandatory)",
        "",
        "1. **Low `P(MFE≥0.20%)`** at a horizon is a **negative control** for product at that scale: even a perfect MFE-exit fantasy cannot clear the fee floor often enough.",
        "2. **High hit rates only suggest candidates** for a *later* pre-registered P2 architecture matrix. They are **not** a promote and must not be read as product readiness.",
        "3. **Micro Entry already observed high 60m path hit rates** under champion-like entries that **failed** fee-adj dual-window harvest under entry filters and soft-trail (see `MICRO_ENTRY_RESEARCH_FINAL.md`). P1 under S-dumb is a **different** upper-bound map — do not re-promote Micro Entry trail/entry knobs.",
        "4. **1m product decision TF** is not assumed. Primary discussion horizons are **15m** and **60m**; others are secondary diagnostics (G5).",
        "5. **Sealed holdout** was not ranked. P2 is **not authorized** until P1b M5 memo freezes a ≤5-cell matrix appendix.",
        "6. **MAE co-moves with MFE** at longer horizons (P(MAE≥0.40%) rises with P(MFE≥0.40%)): upper-bound room is **not** free of adverse path depth.",
        "",
        "## Candidate shortlist (≤3 scales) — upper-bound / infeasibility only",
        "",
        "> **Not authorized for P2.** Shortlist is a descriptive filter on dual-window gross path clearance rates under S-dumb. No architecture cells are frozen here.",
        "",
    ]
    pack = shortlist_pack or candidate_shortlist(a["horizon_table"], b["horizon_table"])
    lines.append("### Infeasible (negative control)")
    lines.append("")
    lines.append("| horizon | A P(BE) | B P(BE) | A med MFE % | B med MFE % | note |")
    lines.append("|---------|--------:|--------:|------------:|------------:|------|")
    for r in pack["infeasible"]:
        lines.append(
            f"| {r['horizon_tag']} | {r['pbe_a']} | {r['pbe_b']} | {r['med_mfe_a']} | {r['med_mfe_b']} | dual-window fee-floor clearance rare |"
        )
    if not pack["infeasible"]:
        lines.append("| — | — | — | — | — | none |")
    lines.append("")
    lines.append("### Weak upper-bound (not shortlisted)")
    lines.append("")
    lines.append("| horizon | A P(BE) | B P(BE) | A med MFE % | B med MFE % | note |")
    lines.append("|---------|--------:|--------:|------------:|------------:|------|")
    for r in pack["weak"]:
        lines.append(
            f"| {r['horizon_tag']} | {r['pbe_a']} | {r['pbe_b']} | {r['med_mfe_a']} | {r['med_mfe_b']} | dual-window med MFE and/or P(BE) below candidate bar |"
        )
    if not pack["weak"]:
        lines.append("| — | — | — | — | — | none |")
    lines.append("")
    lines.append("### Shortlist (≤3) for *future* P1b / possible pre-registered matrix only")
    lines.append("")
    lines.append("| rank | horizon | A P(BE) | B P(BE) | min P(BE) | A/B P(MAE≥0.40%) | status |")
    lines.append("|-----:|---------|--------:|--------:|----------:|-----------------:|--------|")
    for i, r in enumerate(pack["shortlist"], 1):
        lines.append(
            f"| {i} | {r['horizon_tag']} | {r['pbe_a']} | {r['pbe_b']} | {r['pbe_min']} | "
            f"{r['mae_a']} / {r['mae_b']} | **candidate only** — not validated |"
        )
    if not pack["shortlist"]:
        lines.append("| — | — | — | — | — | — | no scale cleared candidate bar |")
    lines += [
        "",
        "**Shortlist rule (frozen for this map):** dual-window `P(MFE≥0.20%) ≥ 40%` and not classified infeasible/weak. "
        "Ordering by min(A,B) P(BE). Cap 3. Holdout unused.",
        "",
        "## Artifacts",
        "",
        f"- Labels A: `logs/multi_scale_path_research/labelled/mspr_p1_window_A_labels.parquet` (+ `.csv`)",
        f"- Labels B: `logs/multi_scale_path_research/labelled/mspr_p1_window_B_labels.parquet` (+ `.csv`)",
        f"- Combined: `logs/multi_scale_path_research/labelled/mspr_p1_all_labels.parquet` (+ `.csv`)",
        f"- Tables JSON: `logs/multi_scale_path_research/phase1_window_tables.json`",
        f"- This map: `logs/multi_scale_path_research/phase1_path_map.md`",
        "",
        "## Explicit non-claims",
        "",
        "- No fee-adj net, no trade-count KPI, no trail overlay, no champion merge.",
        "- No P2 architecture cells selected or frozen in this document.",
        "- No language that any shortlisted scale “wins” or is ready for soak.",
        "",
        "## Mission stop line",
        "",
        "**P1 complete — awaiting M5 authorization for P2.**",
        "",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse
    from datetime import datetime, timezone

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
    frames: List[pd.DataFrame] = []
    by_window: Dict[str, Any] = {}

    for w in windows:
        print(f"Sampling {SAMPLER_ID} window {w.name} ({w.label}): {w.start.date()} .. {w.end.date()}")
        df = s_dumb_samples(ohlcv, w)
        print(f"  raw samples with full {max(HORIZONS_MIN)}m path: {len(df)}")
        df = assign_vol_quartiles(df)
        out_pq = labelled_dir / f"mspr_p1_window_{w.name}_labels.parquet"
        out_csv = labelled_dir / f"mspr_p1_window_{w.name}_labels.csv"
        df.to_parquet(out_pq, index=False)
        df.to_csv(out_csv, index=False)
        print(f"  wrote {out_pq} and {out_csv.name}")
        frames.append(df)

        htable = [horizon_metrics(df, h) for h in HORIZONS_MIN]
        vtables = {h: vol_quartile_table(df, h) for h in PRIMARY_HORIZONS}
        by_window[w.name] = {
            "n": int(len(df)),
            "horizon_table": htable,
            "vol_tables": vtables,
            "window_start": str(w.start.date()),
            "window_end_inclusive": str(END_DATE.date()),
        }

    all_df = pd.concat(frames, ignore_index=True)
    all_path = labelled_dir / "mspr_p1_all_labels.parquet"
    all_csv = labelled_dir / "mspr_p1_all_labels.csv"
    all_df.to_parquet(all_path, index=False)
    all_df.to_csv(all_csv, index=False)

    flags = rank_inversion_flags(
        by_window["A"]["horizon_table"], by_window["B"]["horizon_table"]
    )
    shortlist_pack = candidate_shortlist(
        by_window["A"]["horizon_table"], by_window["B"]["horizon_table"]
    )

    tables = {
        "sampler_id": SAMPLER_ID,
        "end_date": str(END_DATE.date()),
        "be_pct": BE_PCT,
        "tech_pct": TECH_PCT,
        "mae_adverse_pct": MAE_ADVERSE_PCT,
        "horizons_min": list(HORIZONS_MIN),
        "primary_horizons": list(PRIMARY_HORIZONS),
        "min_n_cell": MIN_N_CELL,
        "windows": by_window,
        "rank_flags": flags,
        "shortlist": shortlist_pack,
        "g4_note": "Upper-bound path labels only; not a product claim",
        "sealed_holdout": "2026-01-01..2026-04-09 unused",
        "mission_stop": "P1 complete — awaiting M5 authorization for P2",
    }
    tables_path = out_root / "phase1_window_tables.json"
    tables_path.write_text(json.dumps(tables, indent=2), encoding="utf-8")

    # also a compact markdown tables file
    md_tables = out_root / "phase1_window_tables.md"
    md_tables.write_text(
        "# P1 window tables (machine companion)\n\n"
        f"See `phase1_path_map.md` for full dual-window report.\n\n"
        f"JSON: `{tables_path.name}`\n\n"
        "**P1 complete — awaiting M5 authorization for P2.**\n",
        encoding="utf-8",
    )

    meta = {
        "ohlcv": str(args.ohlcv.relative_to(PROJECT_ROOT) if args.ohlcv.is_relative_to(PROJECT_ROOT) else args.ohlcv),
        "data_min": str(ohlcv.index.min()),
        "data_max": str(ohlcv.index.max()),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    map_path = out_root / "phase1_path_map.md"
    write_path_map(map_path, by_window, flags, meta, shortlist_pack=shortlist_pack)
    print(f"Wrote {map_path}")
    print(f"Wrote {tables_path}")
    print("Flags:", flags or "(none)")
    print(
        "Shortlist:",
        [r["horizon_tag"] for r in shortlist_pack["shortlist"]] or "(none)",
    )
    print("P1 labeling complete (upper bound only).")
    print("P1 complete — awaiting M5 authorization for P2.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
