#!/usr/bin/env python3
"""Build regime × entry-context bucket tables from forward-path labelled entries.

Micro Entry Research — Phase 2 (see docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md).

Usage:
  PYTHONPATH=. python scripts/build_micro_entry_buckets.py \\
    --labelled logs/micro_entry_research/labelled/*.parquet \\
    --output-dir logs/micro_entry_research/buckets \\
    --min-n 5
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

CANONICAL_REGIMES = ["low_vol_ranging", "bear_trend", "bear_chop", "high_vol_chaos"]
BE_PCT = 0.002
TECH_PCT = 0.004


def prior_sign(v: Any) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "prior_nan"
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return "prior_nan"
    if fv > 0.002:
        return "prior_pos"
    if fv < -0.002:
        return "prior_neg"
    return "prior_flat"


def adverse_flag(v: Any) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "adv_nan"
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "1", "yes"):
            return "adv_yes"
        if s in ("false", "0", "no"):
            return "adv_no"
    try:
        if bool(v) and not isinstance(v, (int, float)):
            return "adv_yes"
        if float(v) > 0.003:
            return "adv_yes"
        if float(v) == 0.0 or float(v) == 1.0:
            # boolean encoded as 0/1
            return "adv_yes" if float(v) == 1.0 else "adv_no"
    except (TypeError, ValueError):
        pass
    return "adv_no" if not bool(v) else "adv_yes"


def dist_high_bucket(v: Any) -> str:
    """Distance from 60m rolling high (negative = below high)."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "dh_nan"
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return "dh_nan"
    # near high: within 0.15%; extended below: < -0.5%
    if fv > -0.0015:
        return "dh_near_high"
    if fv > -0.005:
        return "dh_mid"
    return "dh_extended_below"


def atr_bucket(v: Any, med: Optional[float]) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)) or med is None or med <= 0:
        return "atr_nan"
    try:
        r = float(v) / float(med)
    except (TypeError, ValueError):
        return "atr_nan"
    if r > 1.5:
        return "atr_high"
    if r < 0.6:
        return "atr_low"
    return "atr_med"


def side_bucket(v: Any) -> str:
    s = str(v or "").upper()
    if s in ("SHORT", "SELL", "S"):
        return "SHORT"
    return "LONG"


def load_labelled(paths: List[Path]) -> pd.DataFrame:
    dfs = []
    for p in paths:
        print(f"Loading {p}")
        if p.suffix == ".csv":
            d = pd.read_csv(p)
        else:
            d = pd.read_parquet(p)
        d["_source_file"] = p.name
        print(f"  {len(d)} rows")
        dfs.append(d)
    df = pd.concat(dfs, ignore_index=True) if len(dfs) > 1 else dfs[0]
    # Cross-source dedupe: same entry can appear in multiple harness cells.
    # Prefer higher-quality source order if source_tag present (baseline first).
    priority = {
        "baseline_60d_champion": 0,
        "capacity_v2_60d": 1,
        "release_60d": 2,
        "climb_wide_60d": 3,
        "tp060_60d": 4,
    }
    if "source_tag" in df.columns:
        df = df.copy()
        df["_prio"] = df["source_tag"].map(lambda s: priority.get(str(s), 50))
        df = df.sort_values("_prio")
    key_cols = [c for c in ("entry_time", "side", "strategy") if c in df.columns]
    if key_cols:
        before = len(df)
        df = df.drop_duplicates(subset=key_cols, keep="first")
        if len(df) < before:
            print(f"  Deduped {before} → {len(df)} on {key_cols} (cross-source)")
    if "_prio" in df.columns:
        df = df.drop(columns=["_prio"])
    return df


def prepare_buckets(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "path_ok" in df.columns:
        df = df[df["path_ok"] == True].copy()  # noqa: E712

    # prior: prefer harness prior_candle_return, else prior_1m_return
    prior = df.get("prior_candle_return")
    if prior is None or prior.isna().all():
        prior = df.get("prior_1m_return")
    df["prior_sign"] = (prior if prior is not None else pd.Series([np.nan] * len(df))).map(prior_sign)

    adv = df.get("adverse_momentum")
    df["adverse_flag"] = (adv if adv is not None else pd.Series([np.nan] * len(df))).map(adverse_flag)

    dh = df.get("dist_from_rolling_high_60")
    df["dh_bucket"] = (dh if dh is not None else pd.Series([np.nan] * len(df))).map(dist_high_bucket)

    atr_col = None
    for c in ("atr_1m_14_rel", "entry_atr"):
        if c in df.columns and df[c].notna().any():
            atr_col = c
            break
    med_atr = float(df[atr_col].median()) if atr_col else None
    if atr_col:
        df["atr_level"] = df[atr_col].map(lambda v: atr_bucket(v, med_atr))
    else:
        df["atr_level"] = "atr_nan"

    df["side_b"] = df.get("side", pd.Series(["LONG"] * len(df))).map(side_bucket)
    if "regime" not in df.columns:
        df["regime"] = "regime_unknown"
    if "strategy" not in df.columns:
        df["strategy"] = "unknown"

    # ensure boolean KPIs
    for col, mfe_col in (
        ("be_clear_15m", "MFE_15m"),
        ("tech_win_15m", "MFE_15m"),
        ("be_clear_60m", "MFE_60m"),
        ("tech_win_60m", "MFE_60m"),
    ):
        if col not in df.columns and mfe_col in df.columns:
            thr = BE_PCT if "be_" in col else TECH_PCT
            df[col] = df[mfe_col] >= thr

    return df


def aggregate(df: pd.DataFrame, group_cols: List[str], min_n: int = 0) -> pd.DataFrame:
    def _agg(g: pd.DataFrame) -> pd.Series:
        n = len(g)
        def pct(col: str) -> float:
            if col not in g.columns:
                return float("nan")
            return float(g[col].fillna(False).astype(bool).mean())

        med_be = float(g["time_to_BE_min"].median()) if "time_to_BE_min" in g.columns and g["time_to_BE_min"].notna().any() else float("nan")
        med_mfe15 = float(g["MFE_15m"].median()) if "MFE_15m" in g.columns and g["MFE_15m"].notna().any() else float("nan")
        med_mfe60 = float(g["MFE_60m"].median()) if "MFE_60m" in g.columns and g["MFE_60m"].notna().any() else float("nan")
        hit_soft = float(g["hit_BE_before_soft_sl"].fillna(False).astype(bool).mean()) if "hit_BE_before_soft_sl" in g.columns else float("nan")
        return pd.Series(
            {
                "n": n,
                "P_BE_clear_15m": pct("be_clear_15m"),
                "P_tech_win_15m": pct("tech_win_15m"),
                "P_BE_clear_60m": pct("be_clear_60m"),
                "P_tech_win_60m": pct("tech_win_60m"),
                "median_time_to_BE": med_be,
                "median_MFE_15m": med_mfe15,
                "median_MFE_60m": med_mfe60,
                "P_hit_BE_before_soft_sl": hit_soft,
            }
        )

    # only group on columns that exist
    cols = [c for c in group_cols if c in df.columns]
    if not cols:
        raise ValueError(f"None of group cols present: {group_cols}")

    rows = []
    for keys, g in df.groupby(cols, dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        rec = dict(zip(cols, keys))
        stats = _agg(g)
        rec.update(stats.to_dict())
        # bucket id
        rec["bucket_id"] = "|".join(f"{k}={rec[k]}" for k in cols)
        rows.append(rec)
    out = pd.DataFrame(rows)
    if min_n > 0 and len(out):
        out = out[out["n"] >= min_n].copy()
    # sort best first by tech then be then n
    if len(out):
        out = out.sort_values(
            ["P_tech_win_60m", "P_BE_clear_60m", "n"],
            ascending=[False, False, False],
        ).reset_index(drop=True)
    return out


def write_atlas(df_prep: pd.DataFrame, fine: pd.DataFrame, coarse: pd.DataFrame, path: Path) -> None:
    lines = [
        "# Regime Entry Atlas — Micro Entry Research",
        "",
        f"**Generated:** {pd.Timestamp.now('UTC').isoformat()}",
        f"**Entries (path_ok):** {len(df_prep)}",
        f"**Sources:** {sorted(df_prep['_source_file'].unique()) if '_source_file' in df_prep.columns else 'n/a'}",
        "",
        "KPIs: `P_BE_clear` = MFE ≥ 0.20%; `P_tech_win` = MFE ≥ 0.40% at horizon.",
        "Primary discovery horizon: **60m** (with 15m shown for speed).",
        "",
        "## Coarse: regime × strategy × side",
        "",
    ]
    # regime summary
    lines.append("### Per-regime summary (all strategies)")
    lines.append("")
    lines.append("| regime | n | P(BE 15m) | P(tech 15m) | P(BE 60m) | P(tech 60m) | med t→BE (min) | med MFE_15m |")
    lines.append("|--------|--:|----------:|------------:|----------:|------------:|---------------:|------------:|")

    for reg in CANONICAL_REGIMES + sorted(set(df_prep["regime"].unique()) - set(CANONICAL_REGIMES)):
        g = df_prep[df_prep["regime"] == reg]
        if len(g) == 0:
            lines.append(f"| `{reg}` | 0 | — | — | — | — | — | — |")
            continue
        def p(col):
            return f"{100.0 * g[col].fillna(False).astype(bool).mean():.1f}%"
        med_be = g["time_to_BE_min"].median() if g["time_to_BE_min"].notna().any() else float("nan")
        med_mfe = g["MFE_15m"].median() if "MFE_15m" in g.columns else float("nan")
        lines.append(
            f"| `{reg}` | {len(g)} | {p('be_clear_15m')} | {p('tech_win_15m')} | "
            f"{p('be_clear_60m')} | {p('tech_win_60m')} | "
            f"{med_be:.0f} | {100.0*med_mfe:.3f}% |"
        )

    lines.append("")
    lines.append("### Coarse table (top by P_tech_win_60m, min_n applied)")
    lines.append("")
    show = coarse.head(40)
    if len(show):
        cols = [c for c in ("bucket_id", "n", "P_BE_clear_15m", "P_tech_win_15m", "P_BE_clear_60m", "P_tech_win_60m", "median_time_to_BE", "median_MFE_15m") if c in show.columns]
        lines.append("| " + " | ".join(cols) + " |")
        lines.append("| " + " | ".join(["---"] * len(cols)) + " |")
        for _, r in show.iterrows():
            cells = []
            for c in cols:
                v = r[c]
                if isinstance(v, float) and c.startswith("P_"):
                    cells.append(f"{100.0*v:.1f}%")
                elif isinstance(v, float) and c.startswith("median_MFE"):
                    cells.append(f"{100.0*v:.3f}%")
                elif isinstance(v, float) and "time" in c:
                    cells.append(f"{v:.0f}" if v == v else "—")
                else:
                    cells.append(str(v))
            lines.append("| " + " | ".join(cells) + " |")
    else:
        lines.append("_No coarse buckets after min_n filter._")

    lines.append("")
    lines.append("## Fine: regime × strategy × side × prior × adverse × dist_high")
    lines.append("")
    lines.append("Top 30 fine buckets (min_n applied):")
    lines.append("")
    show = fine.head(30)
    if len(show):
        lines.append("| bucket_id | n | P(BE 60m) | P(tech 60m) | med t→BE | med MFE_15m |")
        lines.append("|-----------|--:|----------:|------------:|---------:|------------:|")
        for _, r in show.iterrows():
            lines.append(
                f"| `{r['bucket_id']}` | {int(r['n'])} | "
                f"{100.0*r['P_BE_clear_60m']:.1f}% | {100.0*r['P_tech_win_60m']:.1f}% | "
                f"{r['median_time_to_BE']:.0f} | {100.0*r['median_MFE_15m']:.3f}% |"
            )
    else:
        lines.append("_No fine buckets after min_n filter._")

    lines.append("")
    lines.append("## Best bucket per canonical regime (fine, then coarse fallback)")
    lines.append("")
    for reg in CANONICAL_REGIMES:
        sub = fine[fine["regime"] == reg] if "regime" in fine.columns else pd.DataFrame()
        if len(sub) == 0 and "regime" in coarse.columns:
            sub = coarse[coarse["regime"] == reg]
        if len(sub) == 0:
            lines.append(f"- **{reg}**: no buckets with sufficient n")
            continue
        best = sub.iloc[0]
        lines.append(
            f"- **{reg}**: `{best['bucket_id']}` · n={int(best['n'])} · "
            f"P(BE 60m)={100.0*best['P_BE_clear_60m']:.1f}% · "
            f"P(tech 60m)={100.0*best['P_tech_win_60m']:.1f}% · "
            f"med t→BE={best['median_time_to_BE']:.0f}m"
        )

    lines.append("")
    lines.append("---")
    lines.append("Artifacts: `regime_entry_buckets_coarse.parquet`, `regime_entry_buckets_fine.parquet`")
    path.write_text("\n".join(lines) + "\n")
    print(f"Wrote atlas {path}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--labelled", nargs="+", required=True, type=Path)
    p.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "logs/micro_entry_research/buckets")
    p.add_argument("--min-n", type=int, default=5)
    p.add_argument("--min-n-fine", type=int, default=8)
    args = p.parse_args(argv)

    # expand globs
    paths: List[Path] = []
    for raw in args.labelled:
        if any(ch in str(raw) for ch in "*?["):
            paths.extend(sorted(Path().glob(str(raw))))
        else:
            # also allow shell-expanded; handle relative from cwd
            paths.append(raw if raw.is_absolute() else Path(raw))
    paths = [x for x in paths if x.exists() and x.suffix in (".parquet", ".csv")]
    if not paths:
        print("No labelled files found", file=sys.stderr)
        return 2

    df = load_labelled(paths)
    prep = prepare_buckets(df)
    print(f"Prepared {len(prep)} path_ok rows; regimes={prep['regime'].value_counts().to_dict()}")

    coarse = aggregate(
        prep,
        group_cols=["regime", "strategy", "side_b"],
        min_n=args.min_n,
    )
    fine = aggregate(
        prep,
        group_cols=["regime", "strategy", "side_b", "prior_sign", "adverse_flag", "dh_bucket"],
        min_n=args.min_n_fine,
    )

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    coarse_path = out / "regime_entry_buckets_coarse.parquet"
    fine_path = out / "regime_entry_buckets_fine.parquet"
    # also combined name expected by charter
    combined_path = out / "regime_entry_buckets.parquet"

    coarse.to_parquet(coarse_path, index=False)
    fine.to_parquet(fine_path, index=False)
    fine.to_parquet(combined_path, index=False)
    coarse.to_csv(out / "regime_entry_buckets_coarse.csv", index=False)
    fine.to_csv(out / "regime_entry_buckets_fine.csv", index=False)

    atlas = out / "regime_entry_atlas.md"
    # also charter path
    atlas_root = PROJECT_ROOT / "logs/micro_entry_research/regime_entry_atlas.md"
    write_atlas(prep, fine, coarse, atlas)
    write_atlas(prep, fine, coarse, atlas_root)

    meta = {
        "n_entries": len(prep),
        "n_coarse_buckets": len(coarse),
        "n_fine_buckets": len(fine),
        "min_n": args.min_n,
        "min_n_fine": args.min_n_fine,
        "sources": [str(x) for x in paths],
        "regimes": prep["regime"].value_counts().to_dict(),
    }
    (out / "bucket_build_meta.json").write_text(json.dumps(meta, indent=2, default=str))
    print(json.dumps(meta, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
