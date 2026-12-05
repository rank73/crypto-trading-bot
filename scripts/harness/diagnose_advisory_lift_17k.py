#!/usr/bin/env python3
"""
Quick Diagnostic: Estimated lift from advisory confirmation + state edge scoring
on the exact 17k post-whitelist attribution data (2026-03-01 to 04-30 every-5).

Uses the scorers from advisory_scoring_examples.py.

Run this after any Guardian blessing on the Review Package to get immediate
quantitative input for BASELINE-003 Arm A design.

It answers: "If we had made confirmation advisory (and the other levers),
how many of the 8,155 good hostile bars would have cleared the old hard gates?"
"""

import pandas as pd
import sys
from pathlib import Path

# Add project root
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.harness.advisory_scoring_examples import (
    confirmation_quality,
    hyp_alignment_score,
    state_edge_score,
)

REPLAY_DIR = Path("data/per_candle_replays/20260301_to_20260430_every5_attribution-state-native-only-every5")
PARQUET = REPLAY_DIR / "per_candle_state.parquet"

def main():
    if not PARQUET.exists():
        print(f"ERROR: Parquet not found at {PARQUET}")
        print("Run from project root or adjust REPLAY_DIR.")
        return

    df = pd.read_parquet(PARQUET)
    print(f"Loaded {len(df):,} bars from {PARQUET.name}")

    # Replicate the "good hostile" filter from DIAG-003 / data subagent
    def get_rr(hyp):
        if isinstance(hyp, dict) and hyp.get("rr") is not None:
            try:
                return float(hyp["rr"])
            except:
                return 0.0
        return 0.0

    df["hyp_long_rr"] = df["hypothetical_long"].apply(get_rr)
    df["hyp_short_rr"] = df["hypothetical_short"].apply(get_rr)
    df["max_hyp_rr"] = df[["hyp_long_rr", "hyp_short_rr"]].max(axis=1)

    good_hostile = df[
        (df["market_quality_score"] >= 0.48)
        & (df["max_hyp_rr"] >= 1.7)
        & (df["regime"].isin(["bear_chop", "low_vol_ranging"]))
    ].copy()

    print(f"Good hostile bars (mq>=0.48 & hyp>=1.7 & hostile regime): {len(good_hostile):,}")

    # Simulate advisory scoring on these bars
    results = []
    for _, row in good_hostile.iterrows():
        mq = row["market_quality_score"]
        hyp = row["max_hyp_rr"]
        regime = row["regime"]
        atr_vol = row.get("atr_vol_state", "normal")
        qc = row.get("quality_components", {}) or {}

        # Simulate fields we would have at decision time
        # (in real advisory StateNative these would come from the same per_candle_context)
        ema = row["price"] * 0.999  # crude proxy for the EMA calculation
        range_pos = 0.3 if "long" in str(row.get("side", "")) else 0.7  # placeholder

        conf_q = confirmation_quality(
            regime=regime,
            mq=mq,
            price=row["price"],
            ema=ema,
            range_position=range_pos,
            atr=row.get("atr"),
        )

        hyp_score = hyp_alignment_score(hyp_rr=hyp, regime_category="ranging" if "ranging" in regime or "chop" in regime else "trending")

        edge = state_edge_score(
            mq=mq,
            hyp_rr=hyp,
            confirmation_q=conf_q,
            ranging_penalty=qc.get("ranging_penalty", -0.06) or 0.0,
            good_risk_reward=qc.get("good_risk_reward", 0.10) or 0.0,
            low_vol_bonus=qc.get("low_vol_bonus_atr_state", 0.0) or 0.0,
            regime=regime,
            is_deteriorating=False,  # we know from data subagent most are stable
        )

        results.append({
            "mq": mq,
            "hyp": hyp,
            "regime": regime,
            "confirmation_q": conf_q,
            "hyp_score": hyp_score,
            "state_edge": edge,
        })

    res_df = pd.DataFrame(results)

    print("\n=== Advisory Scoring Impact on Good Hostile Bars ===")
    print(f"Mean confirmation_quality: {res_df['confirmation_q'].mean():.3f}")
    print(f"Mean hyp_alignment_score:  {res_df['hyp_score'].mean():.3f}")
    print(f"Mean state_edge_score:     {res_df['state_edge'].mean():.3f}")

    # Simple threshold analysis: how many would clear a soft gate?
    for thresh in [0.75, 0.80, 0.85, 0.90]:
        passed = (res_df["state_edge"] >= thresh).sum()
        pct = passed / len(res_df) * 100
        print(f"Bars with state_edge >= {thresh:.2f}: {passed:,} ({pct:.1f}%)")

    print("\nThis gives a first quantitative sense of lift from making confirmation advisory.")
    print("Use these distributions when designing the exact multipliers for BASELINE-003 Arm A.")

if __name__ == "__main__":
    main()
