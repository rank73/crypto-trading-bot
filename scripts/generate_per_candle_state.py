#!/usr/bin/env python3
"""
Per-Candle State Historical Reference Generator — Pivot Spike (2026-05-31)

First dedicated thin emitter of clean `candle_state` (per-candle continuous state)
records using the existing working Batch 2 functions + HMM per-candle regime detector.

This is the narrow historical runner spike per the 2026-05-31 per-candle pivot charter.
It produces dense bar-level diagnostic state (including explicit hypothetical_long
and hypothetical_short exit proposals) completely independently of any strategy signals.

Usage (example for the Feb high-signal window):
    python scripts/generate_per_candle_state.py \
        --start 2026-02-25 --end 2026-02-28 --sample-every 5 --use-hmm

The script is deliberately small, defensive, and judged only by whether the output
records are useful for continuous-state diagnosis. It can be evolved, replaced, or
parked based on real usage — no sacred status.
"""

import sys
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
import argparse

import pandas as pd

# Ensure project root on path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from trading_bot.data_loader import DataLoader
from trading_bot.execution_helpers import (
    compute_batch2_exit_context,
    compute_batch2_market_context,
    compute_batch2_composite_conviction,
)

# Fallback regime helpers (from the pre-pivot reference generator)
try:
    from trading_bot.regime import detect_regime
except ImportError:
    detect_regime = None

try:
    from trading_bot.strategies.helpers.regime_utils import normalize_regime_key_for_sizing
except ImportError:
    normalize_regime_key_for_sizing = None

# HMM detector loaded lazily (robust pattern matching ShadowRunner)
_hmm_detector = None
_hmm_load_attempted = False


def _get_hmm_detector():
    """Lazy load HMMRegimeDetector with good diagnostics. Matches ShadowRunner behavior."""
    global _hmm_detector, _hmm_load_attempted
    if _hmm_load_attempted:
        return _hmm_detector if _hmm_detector is not None else None
    _hmm_load_attempted = True
    try:
        from trading_bot.regime_hmm import HMMRegimeDetector
        _hmm_detector = HMMRegimeDetector(
            model_path="models/hmm_regime_model.pkl",
            scaler_path="models/hmm_regime_scaler.pkl",
        )
        print("[HMM] Detector loaded successfully for per-candle labels (models/hmm_regime_model.pkl)")
        return _hmm_detector
    except Exception as e:
        print(f"[HMM] Detector load failed (will use fallback regime): {e}")
        _hmm_detector = None
        return None


def _map_hmm_label_to_regime(label: Any) -> str:
    """Minimal HMM label -> canonical regime key (same logic as ShadowRunner)."""
    if pd.isna(label) or label is None:
        return "unknown"
    try:
        l = int(label)
        mapping = {
            0: "bear_chop",
            1: "bear_trend",
            2: "high_vol_chaos",
            3: "low_vol_ranging",
        }
        return mapping.get(l, "unknown")
    except (ValueError, TypeError):
        return "unknown"


def _get_regime_fallback(df_window: pd.DataFrame) -> str:
    """Best-effort fallback using the older detect_regime path."""
    if detect_regime is None:
        return "unknown"
    try:
        regime_input = df_window.tail(100) if len(df_window) > 100 else df_window
        regime = detect_regime(regime_input)
        if isinstance(regime, dict):
            regime_name = regime.get("regime", "unknown")
        else:
            regime_name = str(regime)
        if normalize_regime_key_for_sizing:
            regime_name = normalize_regime_key_for_sizing(regime_name)
        return regime_name
    except Exception:
        return "unknown"


def _compute_regime_persistence(regime_series: pd.Series) -> pd.Series:
    """Compute consecutive bar count (persistence) the current HMM regime label has been active.
    Run length (streak length incl. current) at each timestamp, using the full precomputed series.
    Returns nullable Int64 series aligned to input index. Cheap to compute once on full history.
    """
    if regime_series is None or len(regime_series) == 0:
        return pd.Series(dtype="Int64")
    s = pd.Series(regime_series).ffill().bfill()
    # Detect start of new run (where label differs from previous)
    changed = s.ne(s.shift(1))
    # Cumulative run id
    run_id = changed.cumsum()
    # Position within run (1-based streak length)
    pers = run_id.groupby(run_id).cumcount() + 1
    pers.index = s.index
    return pers.astype("Int64")


def generate_per_candle_records(
    df: pd.DataFrame,
    start_time: pd.Timestamp,
    end_time: pd.Timestamp,
    symbol: str = "BTC/USDT",
    timeframe: str = "1m",
    lookback_bars: int = 300,
    regime_lookback_bars: int = 8000,   # Much larger needed for stable 4h HMM features (20+ 4h periods)
    sample_every: int = 5,
    use_hmm: bool = True,
) -> List[Dict[str, Any]]:
    """
    Core generator: produce one candle_state record per sampled bar.

    Returns list of dicts matching the spirit of the v0.1 per-candle schema draft
    (2026-05-31), with explicit hypothetical_long + hypothetical_short.
    """
    records: List[Dict[str, Any]] = []

    period_df = df[(df.index >= start_time) & (df.index <= end_time)].copy()
    if len(period_df) == 0:
        return records

    print(f"  Processing {len(period_df)} bars from {start_time} to {end_time} (sample every {sample_every})...")

    # Lazy HMM detector (robust, matches ShadowRunner)
    detector = _get_hmm_detector() if use_hmm else None
    hmm_available = detector is not None

    # Pre-compute regime for the *entire loaded df* (not just the period slice!) once.
    # This gives the HMM the maximum possible history for stable 4h resampling + rolling features.
    full_regime_series = None
    if hmm_available and detector is not None:
        print(f"  [HMM] Pre-computing regimes on FULL loaded history ({len(df)} bars) for best 4h feature coverage...")
        try:
            full_regime_series = detector.predict_regime_per_candle(df, target_interval=timeframe)
            non_nan = full_regime_series.notna().sum()
            print(f"  [HMM] Pre-computed {non_nan}/{len(full_regime_series)} valid regime labels on full history.")
        except Exception as e:
            print(f"  [HMM] Full-history pre-compute failed, will fall back to per-window: {e}")
            full_regime_series = None
            hmm_available = False  # force fallback for safety

    # Compute regime persistence (consecutive bars current HMM label active) once on full series.
    # This is the small richer-context addition (P3): "how long has the current regime been going?"
    # Used for entry_ctx bucketing in tables + IL/v2/dyn + upstream soft tags. Binned (very_short/short/med/long).
    pers_series = None
    if full_regime_series is not None:
        try:
            pers_series = _compute_regime_persistence(full_regime_series)
            valid_p = int(pers_series.notna().sum()) if hasattr(pers_series, "notna") else 0
            print(f"  [HMM] Computed regime_persistence (streak) on {valid_p} bars for richer ctx tables.")
        except Exception as e:
            print(f"  [HMM] Persistence compute skipped (non-fatal for rich state): {e}")
            pers_series = None

    for i in range(0, len(period_df), sample_every):
        window_end_idx = i
        window_start_idx = max(0, window_end_idx - lookback_bars + 1)
        df_window = period_df.iloc[window_start_idx : window_end_idx + 1]

        if len(df_window) < 20:
            continue

        ts = period_df.index[window_end_idx]
        last_close = float(df_window["close"].iloc[-1])

        # Regime (HMM preferred for dense per-bar labels)
        hmm_label = None
        regime_name = "unknown"
        regime_source = "fallback"

        if full_regime_series is not None:
            # Best case: use the pre-computed full-history series (guaranteed max context for 4h features)
            try:
                if ts in full_regime_series.index:
                    raw_last = full_regime_series.loc[ts]
                else:
                    # Nearest previous
                    raw_last = full_regime_series.asof(ts)
                hmm_label = raw_last
                regime_name = _map_hmm_label_to_regime(raw_last)
                regime_source = "hmm_per_candle_full_history"

                if regime_name == "unknown":
                    # Light diagnostic (only first few times)
                    if not hasattr(generate_per_candle_records, "_unknown_count"):
                        generate_per_candle_records._unknown_count = 0
                    generate_per_candle_records._unknown_count += 1
                    if generate_per_candle_records._unknown_count <= 3:
                        print(f"    [HMM] Still got unknown at {ts} (raw={raw_last}). This data slice may not produce valid 4h features for the model.")
            except Exception as e:
                print(f"    [HMM] lookup from full series failed at {ts}: {e}")
                regime_name = _get_regime_fallback(df_window)
        elif hmm_available and detector is not None:
            # Fallback: per-window with large lookback (still better than before)
            regime_window_start = max(0, window_end_idx - regime_lookback_bars + 1)
            df_for_regime = period_df.iloc[regime_window_start : window_end_idx + 1]
            try:
                regime_series = detector.predict_regime_per_candle(df_for_regime, target_interval=timeframe)
                if len(regime_series) > 0:
                    raw_last = regime_series.iloc[-1]
                    hmm_label = raw_last
                    regime_name = _map_hmm_label_to_regime(raw_last)
                    regime_source = "hmm_per_candle"
                else:
                    regime_name = _get_regime_fallback(df_window)
            except Exception as e:
                print(f"    [HMM] predict failed at {ts}: {e} (using fallback)")
                regime_name = _get_regime_fallback(df_window)
        else:
            regime_name = _get_regime_fallback(df_window)

        # Lookup persistence (consecutive bars in this exact hmm_label) for richer entry context.
        # Small tweak: enables pers_very_short / pers_short / pers_med / pers_long buckets in empirical tables.
        pers_val = None
        if pers_series is not None:
            try:
                if ts in getattr(pers_series, "index", []):
                    p = pers_series.loc[ts]
                else:
                    p = pers_series.asof(ts)
                if pd.notna(p):
                    pers_val = int(p)
            except Exception:
                pers_val = None

        # Compute prior_candle_return for this bar (from the lookback window) so rich records carry it
        # for IL ctx key construction at runtime (prior_sign + pers for poor-ctx matching).
        prior_val = None
        try:
            if len(df_window) >= 2:
                prevb = df_window.iloc[-2]
                if "close" in df_window.columns and "open" in df_window.columns:
                    po = prevb.get("open") or prevb.get("close")
                    pc = prevb.get("close")
                    if po and pc and float(po) != 0:
                        prior_val = round(float(pc - po) / float(po), 6)
        except Exception:
            prior_val = None

        try:
            # Hypothetical exits for BOTH sides on the exact same bar (the pivot key)
            exit_long = compute_batch2_exit_context(df_window, regime_name, None, side="LONG")
            exit_short = compute_batch2_exit_context(df_window, regime_name, None, side="SHORT")

            market_ctx = compute_batch2_market_context(df_window, regime_name)

            # Neutral sizing context (we are not in a real position)
            sizing_ctx: Dict[str, Any] = {}

            conv = compute_batch2_composite_conviction(exit_long, market_ctx, sizing_ctx, regime_name)

            # Build the clean per-candle record (v0.1-spike shape, close to schema draft)
            record: Dict[str, Any] = {
                "event_type": "candle_state",
                "timestamp": ts,
                "symbol": symbol,
                "timeframe": timeframe,
                "source": "historical_per_candle_v0",
                "price": round(last_close, 2),
                "atr": exit_long.get("atr_value"),
                "atr_vol_state": market_ctx.get("atr_vol_state"),
                "regime": regime_name,
                "hmm_label": int(hmm_label) if hmm_label is not None and not pd.isna(hmm_label) else None,
                "regime_persistence": pers_val,
                "regime_source": regime_source,
                # Attach prior_candle_return so that runtime rich scoring (IL) can build full prior+pers ctx keys
                # (matches what volume baseline trades get via enrich_trade_with_entry_context). Enables hitting
                # the differentiated poor-ctx + pers rows we built in tables.
                "prior_candle_return": prior_val,
                "market_quality_score": conv.get("composite_conviction"),
                "quality_components": conv.get("conviction_components"),
                "expected_move_1x": exit_long.get("expected_move_1x_atr"),
                "expected_move_2x": exit_long.get("expected_move_2x_atr"),
                "liq_risk_proxy": market_ctx.get("liquidation_risk"),
                "hypothetical_long": {
                    "sl": exit_long.get("stop_loss"),
                    "tp": exit_long.get("take_profit"),
                    "rr": exit_long.get("risk_reward_ratio"),
                    "method": exit_long.get("exit_source") or exit_long.get("source"),
                },
                "hypothetical_short": {
                    "sl": exit_short.get("stop_loss"),
                    "tp": exit_short.get("take_profit"),
                    "rr": exit_short.get("risk_reward_ratio"),
                    "method": exit_short.get("exit_source") or exit_short.get("source"),
                },
                "computation_window_bars": int(len(df_window)),
                "model_versions": {
                    "batch2": "canonical_2026-06_unified",
                    "hmm": "v2_2026-05" if regime_source == "hmm_per_candle" else "fallback",
                },
            }
            records.append(record)

        except Exception as e:
            print(f"    Warning: failed at {ts}: {e}")
            continue

    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate per-candle state records (pivot spike)")
    parser.add_argument("--symbol", default="BTC/USDT")
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument("--sample-every", type=int, default=5, help="Process every N bars (1 = per-candle dense)")
    parser.add_argument("--use-hmm", action="store_true", default=True)
    parser.add_argument("--no-hmm", dest="use_hmm", action="store_false")
    parser.add_argument("--lookback", type=int, default=300, help="Lookback for Batch2 computations")
    parser.add_argument("--regime-lookback", type=int, default=8000, help="Larger lookback for stable HMM 4h features (needs ~20+ 4h periods)")
    parser.add_argument("--output-dir", default=str(PROJECT_ROOT / "data" / "per_candle_reference"))
    args = parser.parse_args()

    print("=== Per-Candle State Historical Generator (Pivot Spike 2026-05-31) ===\n")

    # Load data (same pattern as the proven pre-pivot reference generator)
    dl = DataLoader()
    print(f"Loading historical 1m data for {args.symbol}...")
    # Load enough history to cover the requested window + lookback
    df = dl.load("BTCUSDT", "1m", start_days_ago=120)  # generous
    df = df.reset_index().rename(columns={"index": "timestamp"})
    df = df.set_index("timestamp").sort_index()

    start_ts = pd.Timestamp(args.start)
    end_ts = pd.Timestamp(args.end)

    print(f"\nGenerating per-candle state for {args.start} to {args.end}...")
    records = generate_per_candle_records(
        df,
        start_ts,
        end_ts,
        symbol=args.symbol,
        timeframe="1m",
        lookback_bars=args.lookback,
        regime_lookback_bars=args.regime_lookback,
        sample_every=args.sample_every,
        use_hmm=args.use_hmm,
    )

    if not records:
        print("No records generated. Exiting.")
        return

    print(f"\n  → {len(records)} candle_state records generated.")

    # Save
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    ref_df = pd.DataFrame(records)
    ref_df = ref_df.sort_values("timestamp").reset_index(drop=True)

    ts_str = f"{args.start}_to_{args.end}".replace("-", "")
    sample_str = f"every{args.sample_every}" if args.sample_every > 1 else "dense"

    parquet_path = output_dir / f"per_candle_state_{ts_str}_{sample_str}.parquet"
    jsonl_path = output_dir / f"per_candle_state_{ts_str}_{sample_str}.jsonl"

    ref_df.to_parquet(parquet_path, index=False)
    ref_df.to_json(jsonl_path, orient="records", lines=True, date_format="iso")

    print(f"Saved Parquet: {parquet_path}")
    print(f"Saved JSONL:   {jsonl_path}")

    # Minimal README (usefulness-focused)
    readme = f"""# Per-Candle State Reference (Pivot Spike)

**Generated**: {datetime.now().isoformat()}
**Window**: {args.start} to {args.end}
**Symbol / TF**: {args.symbol} { "1m" }
**Records**: {len(ref_df)}
**Sampling**: every {args.sample_every} bar(s)  ({sample_str})
**Regime path**: HMM per-candle (preferred) with graceful fallback
**Purpose**: First thin historical emitter of clean `candle_state` records per the 2026-05-31 per-candle continuous state pivot.

## What this proves
- Every processed bar is a first-class diagnostic event.
- Hypothetical long + short exit proposals are computed on the *same* bar/close (no real position required).
- Dense bar-level state (regime, market_quality/conviction, expected moves, ATR vol state) is now trivial to produce from the working Batch2 + HMM functions.
- This is the direct historical ground-truth counterpart to future live per-candle observation streams.

## Record shape (v0.1-spike)
See the top of the JSONL or the schema draft in docs/experiments/per-candle-event-record-schema-draft-2026-05-31.md.
Key pivot fields present: hypothetical_long, hypothetical_short, market_quality_score, regime + hmm_label, etc.

## How to use
```python
import pandas as pd
df = pd.read_parquet("{parquet_path.name}")
print(df.columns.tolist())
print(df[["timestamp", "regime", "market_quality_score", "hypothetical_long"]].head(3))
```

## Judgment criteria (per pivot posture)
This artifact (and the generator that produced it) will be kept, evolved, or replaced solely based on whether it continues to deliver useful diagnostic power for the continuous per-candle model. No other status applies.

## Next natural steps (after this spike)
- Evolve ShadowRunner.tick() to also emit the same clean shape (live observation).
- Build a small consumer that joins these dense records to actual paper/live outcomes.
- Iterate the exact field shape and naming once we have real usage data.

Generated by scripts/generate_per_candle_state.py (pivot spike, 2026-05-31).
"""

    readme_path = output_dir / f"README_{ts_str}_{sample_str}.md"
    readme_path.write_text(readme)
    print(f"Saved README:  {readme_path}")

    # Built-in dense-vs-sparse value demo (the required consumer for the spike)
    print("\n=== Quick dense-vs-sparse value demo ===")
    print(f"Records produced on this window: {len(ref_df)}")
    print(f"Approximate bars in window (1m): ~{int((end_ts - start_ts).total_seconds() / 60)}")
    print(f"Effective density: 1 record per ~{args.sample_every} bar(s)")

    if "hypothetical_long" in ref_df.columns:
        rr_long = ref_df["hypothetical_long"].apply(lambda x: x.get("rr") if isinstance(x, dict) else None).dropna()
        rr_short = ref_df["hypothetical_short"].apply(lambda x: x.get("rr") if isinstance(x, dict) else None).dropna()
        print(f"\nHypothetical long RR distribution (sample): {rr_long.describe().to_dict()}")
        print(f"Hypothetical short RR distribution (sample): {rr_short.describe().to_dict()}")

    if "market_quality_score" in ref_df.columns:
        print(f"\nMarket quality / conviction distribution:\n{ref_df['market_quality_score'].describe()}")

    if "regime" in ref_df.columns:
        print(f"\nRegime distribution (first real per-candle HMM labels where available):\n{ref_df['regime'].value_counts()}")

    print("\nThis is now dense bar-level state, independent of any strategy signal or open position.")
    print("=== Spike complete ===")


if __name__ == "__main__":
    main()