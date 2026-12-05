#!/usr/bin/env python3
"""
Build Empirical Intelligence Tables

Takes one or more enriched volume baselines (trades + rich per-candle state from
per_candle_replay / enrich script) and produces lookup tables the Intelligence Layer
can use for data-driven soft scoring.

Supports multi-period aggregation (e.g. 60d + 180d 2026, or future 2025 H1/H2 when
volume baselines + enrichment run on the rich states).

Current version: (hmm_label, strategy) -> win_rate, mean_pnl, suggested_size_mult etc.
Aggregates across all provided enriched inputs for cross-period robustness.

This replaces hand-tuned heuristics with tables derived from actual rich + outcome data.
"""

import argparse
import json
from pathlib import Path
import pandas as pd
import numpy as np


def build_tables(enriched_paths: list, output_dir: Path, quality_bucket: bool = False, entry_ctx_bucket: bool = False, drop_atr: bool = False, coarse_persistence: bool = False, min_n: int = 0, recency_weight: bool = False) -> dict:
    """Build tables from one or more enriched parquets (multi-period support).
    If quality_bucket=True, also bucket by rich_market_quality_score for richer (hmm, strategy, quality) tables.
    If entry_ctx_bucket=True, further bucket using now-always-attached prior_candle_return, adverse_momentum, entry_atr
    (prior_sign, adverse_flag, [atr], [persistence_bucket]) for finer empirical similar-trade matching in trouble regimes.
    Persistence (regime_persistence from updated generator) = consecutive 1m bars current HMM state active (binned very_short<30b etc).
    Regularisation options: --drop-atr (omit atr_level for fewer dims, less sparsity/_nan), --coarse-persistence (wider bins).
    --min-n (filter buckets with n_trades < min_n for reliability), --recency-weight (boost 2025/2026 data).
    This lets the smart layer condition on entry context (e.g. bad prior + adverse + pers_long in hmm0 stoch -> stronger soft).
    Buckets are designed to be sparse-safe (fallback to coarser keys in scorer).
    """
    dfs = []
    for p in enriched_paths:
        print(f"Loading enriched data from {p}")
        d = pd.read_parquet(p)
        print(f"  {len(d)} trades")
        dfs.append(d)
    df = pd.concat(dfs, ignore_index=True) if len(dfs) > 1 else dfs[0]
    print(f"  Total combined trades for aggregation: {len(df)}")

    # Source traceability (5-year expansion): detect and report for non-stationarity analysis
    source_col = None
    if "source_period" in df.columns:
        source_col = "source_period"
    elif "source_year" in df.columns:
        source_col = "source_year"
    if source_col:
        src_counts = df[source_col].value_counts().to_dict()
        print(f"  Source traceability enabled (column: {source_col}): {src_counts}")
    else:
        print("  No source_period/source_year in enriched (legacy data); tables will lack per-source breakdown.")

    # Ensure we have the necessary columns
    if "rich_hmm_label" not in df.columns:
        raise ValueError("Enriched data must contain 'rich_hmm_label'")

    overall_mean_pnl = df["pnl"].mean()
    print(f"  Overall mean PnL per trade (across periods): {overall_mean_pnl:.2f}")

    # Optional quality bucketing using real Batch2 features
    group_cols = ["rich_hmm_label", "strategy"]
    if quality_bucket and "rich_market_quality_score" in df.columns:
        def qbucket(v):
            if pd.isna(v):
                return "qnan"
            if v < 0.45:
                return "qlow"
            elif v > 0.55:
                return "qhigh"
            else:
                return "qmed"
        df["quality_bucket"] = df["rich_market_quality_score"].apply(qbucket)
        group_cols = ["rich_hmm_label", "strategy", "quality_bucket"]
        print("  Quality bucketing enabled on rich_market_quality_score (qlow<0.45, qmed, qhigh>0.55)")

    # Optional entry context bucketing (new prior/adverse/ATR from always-attached enrich + rich_state fallbacks)
    if entry_ctx_bucket:
        def prior_sign(v):
            if pd.isna(v):
                return "prior_nan"
            try:
                fv = float(v)
            except:
                return "prior_nan"
            if fv > 0.002: return "prior_pos"
            if fv < -0.002: return "prior_neg"
            return "prior_flat"
        def adverse_flag(v):
            if pd.isna(v):
                return "adv_nan"
            try:
                if bool(v) or float(v) > 0.003:
                    return "adv_yes"
            except:
                pass
            return "adv_no"
        # atr_level: simple relative to median if present, else nan (future: vs recent rolling or regime vol)
        def atr_level(v, med_atr):
            if pd.isna(v) or med_atr is None or med_atr <= 0:
                return "atr_nan"
            try:
                r = float(v) / float(med_atr)
                if r > 1.5: return "atr_high"
                if r < 0.6: return "atr_low"
                return "atr_med"
            except:
                return "atr_nan"
        def persistence_bucket(v):
            """Bin regime persistence (consec bars current HMM active) for table keys.
            very_short: just flipped (<30m), short, med, long: stuck regime (data may show diff expectancy).
            """
            if pd.isna(v):
                return "pers_nan"
            try:
                p = int(v)
                if p < 30: return "pers_very_short"
                if p < 120: return "pers_short"
                if p < 480: return "pers_med"
                return "pers_long"
            except:
                return "pers_nan"

        df["prior_sign"] = df.get("prior_candle_return", pd.Series([float("nan")]*len(df))).apply(prior_sign)
        df["adverse_flag"] = df.get("adverse_momentum", pd.Series([float("nan")]*len(df))).apply(adverse_flag)
        include_atr = not drop_atr
        if include_atr:
            med_atr = df.get("entry_atr").median() if "entry_atr" in df.columns else None
            df["atr_level"] = df.get("entry_atr", pd.Series([float("nan")]*len(df))).apply(lambda v: atr_level(v, med_atr))
        else:
            med_atr = None
            print("  ATR dropped from ctx bucketing (regularisation)")

        # Persistence (new richer ctx): from rich_regime_persistence (updated generator+enrich); graceful for old enriched
        pers_col = None
        for c in ["rich_regime_persistence", "regime_persistence"]:
            if c in df.columns:
                pers_col = c
                break
        if pers_col:
            if coarse_persistence:
                def persistence_bucket(v):  # coarser for regularisation / more n per bucket
                    if pd.isna(v):
                        return "pers_nan"
                    try:
                        p = int(v)
                        if p < 60: return "pers_short"   # <1h
                        if p < 360: return "pers_med"    # 1h-6h
                        return "pers_long"               # >6h
                    except:
                        return "pers_nan"
                print("  Using COARSE persistence bins (short<1h, med<6h, long) for regularisation")
            df["persistence_bucket"] = df.get(pers_col, pd.Series([float("nan")]*len(df))).apply(persistence_bucket)
            group_cols = group_cols + ["persistence_bucket"]
            print("  Persistence bucketing enabled (pers_very_short<30b, short<2h, med<8h, long>8h) from rich regime_persistence")
        else:
            print("  (no pers col in this enriched; pers_nan rows for legacy data)")

        group_cols = group_cols + ["prior_sign", "adverse_flag"]
        # atr_level optional (can be noisy); include if useful
        if include_atr and med_atr is not None:
            group_cols = group_cols + ["atr_level"]
        print("  Entry-ctx bucketing enabled (prior_sign, adverse_flag, [atr_level], [persistence_bucket]) using prior_candle_return / adverse_momentum / entry_atr / rich_regime_persistence")

    # Recency weighting (optional): boost recent periods (2025/2026) by duplicating to give higher influence
    if recency_weight and source_col:
        def is_recent(val):
            try:
                s = str(val)
                if '2025' in s or '2026' in s:
                    return True
                y = int(float(val))
                return y >= 2025
            except:
                return False
        recent_mask = df[source_col].apply(is_recent) | df.get('source_year', pd.Series([0]*len(df))).apply(is_recent)
        if recent_mask.any():
            recent_df = df[recent_mask]
            df = pd.concat([df, recent_df, recent_df], ignore_index=True)  # x3 weight for recent
            print(f"  Recency weighting applied: recent data (2025/2026) duplicated x3 for higher weight. New total trades: {len(df)}")

    # Build main table: (hmm_label, strategy, [quality]) -> stats
    grouped = df.groupby(group_cols).agg(
        n_trades=("pnl", "count"),
        win_rate=("pnl", lambda x: (x > 0).mean()),
        mean_pnl=("pnl", "mean"),
        median_pnl=("pnl", "median"),
    ).reset_index()

    # Suggested soft size multiplier (clipped for safety)
    grouped["suggested_size_mult"] = (
        (grouped["mean_pnl"] / overall_mean_pnl).clip(0.4, 1.6).round(2)
    )

    # Min-n filter for reliability (regularisation): drop buckets with too few trades
    if min_n > 0:
        before = len(grouped)
        grouped = grouped[grouped['n_trades'] >= min_n]
        print(f"  Min-n={min_n} filter: kept {len(grouped)} / {before} buckets (removed {before-len(grouped)} low-sample)")

    # Compute source breakdown for traceability in tables (5y expansion, non-stat diagnosis)
    source_breakdown = {}
    if source_col:
        src_grouped = df.groupby(group_cols + [source_col]).size().reset_index(name="n")
        for _, r in src_grouped.iterrows():
            hmmv = int(r["rich_hmm_label"]) if pd.notna(r["rich_hmm_label"]) else -1
            stratv = str(r["strategy"])
            parts = [f"hmm_{hmmv}", stratv]
            if "quality_bucket" in group_cols and pd.notna(r.get("quality_bucket")):
                parts.append(str(r["quality_bucket"]))
            if "prior_sign" in group_cols and pd.notna(r.get("prior_sign")):
                parts.append(str(r["prior_sign"]))
            if "adverse_flag" in group_cols and pd.notna(r.get("adverse_flag")):
                parts.append(str(r["adverse_flag"]))
            if "atr_level" in group_cols and pd.notna(r.get("atr_level")):
                parts.append(str(r["atr_level"]))
            if "persistence_bucket" in group_cols and pd.notna(r.get("persistence_bucket")):
                parts.append(str(r["persistence_bucket"]))
            key = "__".join(parts)
            if key not in source_breakdown:
                source_breakdown[key] = {}
            source_breakdown[key][str(r[source_col])] = int(r["n"])

    # Convert to nested dict for easy JSON loading
    tables = {}
    for _, row in grouped.iterrows():
        hmm = int(row["rich_hmm_label"]) if pd.notna(row["rich_hmm_label"]) else -1
        strat = str(row["strategy"])
        if "quality_bucket" in row and pd.notna(row.get("quality_bucket")):
            q = str(row["quality_bucket"])
            key = f"hmm_{hmm}__{strat}__{q}"
            entry = {
                "hmm_label": hmm,
                "strategy": strat,
                "quality_bucket": q,
                "n_trades": int(row["n_trades"]),
                "win_rate": round(float(row["win_rate"]), 4),
                "mean_pnl": round(float(row["mean_pnl"]), 2),
                "median_pnl": round(float(row["median_pnl"]), 2),
                "suggested_size_mult": float(row["suggested_size_mult"]),
            }
            if "prior_sign" in row and pd.notna(row.get("prior_sign")):
                ps = str(row["prior_sign"])
                entry["prior_sign"] = ps
                key += f"__{ps}"
            if "adverse_flag" in row and pd.notna(row.get("adverse_flag")):
                af = str(row["adverse_flag"])
                entry["adverse_flag"] = af
                key += f"__{af}"
            if "atr_level" in row and pd.notna(row.get("atr_level")):
                al = str(row["atr_level"])
                entry["atr_level"] = al
                key += f"__{al}"
            if "persistence_bucket" in row and pd.notna(row.get("persistence_bucket")):
                pb = str(row["persistence_bucket"])
                entry["persistence_bucket"] = pb
                key += f"__{pb}"
            if key in source_breakdown:
                entry["n_by_source"] = source_breakdown.get(key, source_breakdown.get(key.split("__prior")[0] if "__prior" in key else key, {}))
            tables[key] = entry
        else:
            key = f"hmm_{hmm}__{strat}"
            entry = {
                "hmm_label": hmm,
                "strategy": strat,
                "n_trades": int(row["n_trades"]),
                "win_rate": round(float(row["win_rate"]), 4),
                "mean_pnl": round(float(row["mean_pnl"]), 2),
                "median_pnl": round(float(row["median_pnl"]), 2),
                "suggested_size_mult": float(row["suggested_size_mult"]),
            }
            if "prior_sign" in row and pd.notna(row.get("prior_sign")):
                ps = str(row["prior_sign"])
                entry["prior_sign"] = ps
                key += f"__{ps}"
            if "adverse_flag" in row and pd.notna(row.get("adverse_flag")):
                af = str(row["adverse_flag"])
                entry["adverse_flag"] = af
                key += f"__{af}"
            if "atr_level" in row and pd.notna(row.get("atr_level")):
                al = str(row["atr_level"])
                entry["atr_level"] = al
                key += f"__{al}"
            if "persistence_bucket" in row and pd.notna(row.get("persistence_bucket")):
                pb = str(row["persistence_bucket"])
                entry["persistence_bucket"] = pb
                key += f"__{pb}"
            if key in source_breakdown:
                entry["n_by_source"] = source_breakdown[key]
            tables[key] = entry

    output_dir.mkdir(parents=True, exist_ok=True)
    tables_path = output_dir / "empirical_intelligence_tables.json"
    with open(tables_path, "w") as f:
        json.dump(tables, f, indent=2)

    print(f"\nSaved empirical tables to {tables_path}")
    label = "(hmm_label, strategy, quality_bucket)" if any(isinstance(e, dict) and "quality_bucket" in e for e in tables.values()) else "(hmm_label, strategy) combinations"
    print(f"  {len(tables)} {label}")

    # Also save a simple summary CSV for humans
    summary_path = output_dir / "empirical_intelligence_tables.csv"
    grouped.to_csv(summary_path, index=False)
    print(f"  Also saved human-readable CSV to {summary_path}")

    return tables


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--enriched",
        action="append",
        nargs="+",
        required=True,
        help="One or more paths to enriched parquets (e.g. 60d + 180d for multi-period). Aggregates across all for cross-period tables. Supports repeated --enriched flags or single flag with multiple paths.",
    )
    parser.add_argument(
        "--output-dir",
        default="logs/empirical_intelligence_tables",
        help="Where to write the generated tables",
    )
    parser.add_argument(
        "--quality-bucket",
        action="store_true",
        help="Bucket by rich_market_quality_score (low<0.45, med 0.45-0.55, high>0.55) in addition to (hmm, strategy) for richer tables using real Batch2 features.",
    )
    parser.add_argument(
        "--entry-ctx-bucket",
        action="store_true",
        help="Further bucket by prior_sign (pos/neg/flat), adverse_flag (yes/no), [atr_level], [persistence_bucket from regime_persistence] (very_short/short/med/long = consec HMM bars). Richer ctx for trouble stoch etc in bad regimes. Rebuild after generator/enrich with pers support.",
    )
    parser.add_argument(
        "--drop-atr",
        action="store_true",
        help="Regularisation: omit atr_level from entry-ctx bucketing and keys (reduces sparsity and _nan issues; IL hierarchical will still work).",
    )
    parser.add_argument(
        "--coarse-persistence",
        action="store_true",
        help="Regularisation: use coarser persistence bins (short<1h, med<6h, long) for larger n per bucket and higher OOS hit rate.",
    )
    parser.add_argument(
        "--min-n",
        type=int,
        default=0,
        help="Minimum n_trades required for a bucket to be kept in tables (e.g. 8). Low-n buckets trigger stronger conservative pruning in layer for reliability.",
    )
    parser.add_argument(
        "--recency-weight",
        action="store_true",
        help="Optional recency weighting: duplicate recent (2025/2026 source) data x3 so tables reflect current market behavior more.",
    )
    args = parser.parse_args()

    # Flatten support for both " --enriched p1 p2 p3 " and repeated " --enriched p1 --enriched p2 "
    enriched_list = []
    for item in (args.enriched or []):
        if isinstance(item, (list, tuple)):
            enriched_list.extend(str(x) for x in item)
        else:
            enriched_list.append(str(item))
    if not enriched_list:
        parser.error("At least one --enriched path is required")

    build_tables([Path(p) for p in enriched_list], Path(args.output_dir), 
                 quality_bucket=getattr(args, "quality_bucket", False), 
                 entry_ctx_bucket=getattr(args, "entry_ctx_bucket", False),
                 drop_atr=getattr(args, "drop_atr", False),
                 coarse_persistence=getattr(args, "coarse_persistence", False),
                 min_n=getattr(args, "min_n", 0),
                 recency_weight=getattr(args, "recency_weight", False))