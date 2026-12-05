#!/usr/bin/env python3
"""
Enrich Volume Baseline Trades with Rich Per-Candle State

Takes a trades CSV produced by the vectorized backtester (max_volume runs, etc.)
and a rich per-candle state parquet (from per_candle_replay.py),
and produces an enriched CSV/Parquet with rich features attached at entry time.

This gives us the labeled rich dataset needed for data-driven Intelligence Layer scoring.

Usage example:
    python scripts/enrich_volume_baseline_with_rich_state.py \
        --trades logs/volume_baseline_60d/trades_89_on_60d.csv \
        --rich-state logs/rich_volume_baseline_60d/20260318_to_20260517_every2/per_candle_state.parquet \
        --output logs/enriched_baselines/60d_raw_enriched.parquet
"""

import argparse
import sys
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from trading_bot.strategies.helpers.rich_state_lookup import RichStateLookup


def enrich_trades(
    trades_csv: Path,
    rich_parquet: Path,
    output_path: Path,
    source_period: str = None,
    source_year: str = None,
) -> pd.DataFrame:
    print(f"Loading trades from {trades_csv}")
    trades = pd.read_csv(trades_csv)
    print(f"  {len(trades)} trades loaded")

    print(f"Loading rich state from {rich_parquet}")
    lookup = RichStateLookup(rich_parquet)

    print("Enriching trades with rich per-candle state at entry time...")
    enriched_rows = []
    for _, row in trades.iterrows():
        entry_ts = row.get("entry_time") or row.get("timestamp")
        rich = lookup.get(entry_ts) if entry_ts else None

        enriched = row.to_dict()
        if rich:
            # Attach the most useful rich features for the Intelligence Layer
            enriched["rich_hmm_label"] = rich.get("hmm_label")
            enriched["rich_regime"] = rich.get("regime")
            enriched["rich_market_quality_score"] = rich.get("market_quality_score")
            # Regime persistence (richer ctx tweak): consecutive bars current HMM active at entry ts.
            # Will be used for persistence_bucket in --entry-ctx-bucket tables + IL hierarchical lookup.
            enriched["rich_regime_persistence"] = rich.get("regime_persistence")

            hyp_long = rich.get("hypothetical_long") or {}
            hyp_short = rich.get("hypothetical_short") or {}
            enriched["rich_hyp_rr_long"] = hyp_long.get("rr") if isinstance(hyp_long, dict) else None
            enriched["rich_hyp_rr_short"] = hyp_short.get("rr") if isinstance(hyp_short, dict) else None

            # Quality components (if present as dict)
            qc = rich.get("quality_components") or {}
            if isinstance(qc, dict):
                for k, v in qc.items():
                    enriched[f"rich_qc_{k}"] = v
        else:
            enriched["rich_hmm_label"] = None
            enriched["rich_regime"] = None
            # ... other fields stay None

        # Carry signal-level refinement_reasons (upstream v1 stoch tags + layer refine) from trades CSV for per-candle/rich integration + audit in enriched for Layer/tables (per-candle-rich-integration priority; synergy with upstream tags in bad regimes).
        if "refinement_reasons" not in enriched or pd.isna(enriched.get("refinement_reasons")):
            enriched["refinement_reasons"] = row.get("refinement_reasons", "[]")

        enriched_rows.append(enriched)

    enriched_df = pd.DataFrame(enriched_rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Add source traceability for 5-year expansion (in merged parquets and downstream tables)
    if source_period:
        enriched_df["source_period"] = source_period
    if source_year:
        enriched_df["source_year"] = source_year
    if source_period or source_year:
        print(f"  Attached source tags: period={source_period}, year={source_year}")

    if output_path.suffix == ".parquet":
        enriched_df.to_parquet(output_path, index=False)
    else:
        enriched_df.to_csv(output_path, index=False)

    print(f"\nEnriched dataset saved to {output_path}")
    print(f"  Total rows: {len(enriched_df)}")
    print(f"  Rows with rich state attached: {enriched_df['rich_hmm_label'].notna().sum()}")

    return enriched_df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trades", required=True, help="Path to trades CSV from volume baseline")
    parser.add_argument("--rich-state", required=True, help="Path to per_candle_state.parquet")
    parser.add_argument("--output", required=True, help="Output path (.csv or .parquet)")
    parser.add_argument("--source-period", default=None, help="Source period tag for traceability (e.g. 2025_h1_jun, 2024_q2). Added as column to enriched.")
    parser.add_argument("--source-year", default=None, help="Source year tag (e.g. 2025).")
    args = parser.parse_args()

    enrich_trades(
        Path(args.trades),
        Path(args.rich_state),
        Path(args.output),
        source_period=args.source_period,
        source_year=args.source_year,
    )