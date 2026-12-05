#!/usr/bin/env python3
"""Phase 0: filter kill-rate report for a given experiment config."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.config import Config
from trading_bot.strategies.helpers.vectorized_runner import run_all_strategies_vectorized
from trading_bot.execution_helpers import (
    validate_signals,
    apply_signal_cooldown,
    apply_regime_confidence_filter,
    initialize_regime_configs,
    filter_signals_by_regime_strategy_blacklist,
)
def load_df():
    data_file = ROOT / "data/historical/BTCUSDT_1m_2026.csv"
    df = pd.read_csv(data_file)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.set_index("timestamp")
    df = df.sort_index()
    start, end = pd.Timestamp("2026-01-01"), pd.Timestamp("2026-06-06")
    df = df.loc[(df.index >= start) & (df.index <= end)]
    # resample 15m like harness
    ohlcv = df.resample("15min").agg({
        "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"
    }).dropna()
    return ohlcv


def main(config_path: str):
    config = Config(config_path=str(ROOT / config_path))
    df = load_df()

    cfg_dict = {
        "regime_adaptive_params": getattr(config, "REGIME_ADAPTIVE_PARAMS", {}),
        "regime_strategy_allocation": getattr(config, "REGIME_STRATEGY_ALLOCATION", {}),
    }

    results = run_all_strategies_vectorized(
        df=df,
        symbol="BTCUSDT",
        interval="15m",
        use_regime_adaptation=True,
        regime_strategy_allocation=config.REGIME_STRATEGY_ALLOCATION,
        config=cfg_dict,
    )

    all_signals = []
    per_strat = {}
    for name, res in results.items():
        if isinstance(res, dict) and "signals" in res:
            n = len(res["signals"])
            per_strat[name] = n
            all_signals.extend(res["signals"])

    n_raw = len(all_signals)

    # Blacklist
    n_bl = n_raw
    if getattr(config, "REGIME_STRATEGY_BLACKLIST", {}):
        before = len(all_signals)
        all_signals = filter_signals_by_regime_strategy_blacklist(
            all_signals, config.REGIME_STRATEGY_BLACKLIST
        )
        n_bl = len(all_signals)
        bl_drop = before - n_bl
    else:
        bl_drop = 0

    valid = validate_signals(all_signals)
    n_valid = len(valid)
    valid_drop = len(all_signals) - n_valid

    regime_configs = initialize_regime_configs(config)
    sorted_sigs = sorted(valid, key=lambda x: x["timestamp"])
    after_cooldown = apply_signal_cooldown(sorted_sigs, regime_configs["cooldowns"])
    n_cool = len(after_cooldown)
    cool_drop = n_valid - n_cool

    after_conf = apply_regime_confidence_filter(after_cooldown, regime_configs["confidence_thresholds"])
    n_conf = len(after_conf)
    conf_drop = n_cool - n_conf

    # IL
    il_cfg = getattr(config, "INTELLIGENCE_LAYER", {}) or {}
    n_il = n_conf
    il_drop = 0
    if il_cfg.get("enabled", False):
        from trading_bot.strategies.helpers.intelligence_layer import apply_intelligence_layer
        from trading_bot.strategies.helpers.rich_state_lookup import RichStateLookup
        rich_lookup = None
        if il_cfg.get("rich_state_parquet"):
            rich_lookup = RichStateLookup(il_cfg["rich_state_parquet"])
        kept = []
        for s in after_conf:
            rich = rich_lookup.get(s.get("timestamp")) if rich_lookup else None
            kept.append(apply_intelligence_layer(s, rich_state=rich, config=config))
        n_il = len(kept)
        il_drop = 0  # IL doesn't drop, only modifies

    print("=" * 60)
    print(f"KILL-RATE REPORT: {config_path}")
    print("=" * 60)
    print(f"Per-strategy raw signals: {per_strat}")
    print(f"1. Raw aggregated:        {n_raw}")
    print(f"2. After blacklist:       {n_bl}  (dropped {bl_drop})")
    print(f"3. After validate:        {n_valid}  (dropped {valid_drop})")
    print(f"4. After cooldown:        {n_cool}  (dropped {cool_drop})")
    print(f"5. After confidence:      {n_conf}  (dropped {conf_drop})")
    print(f"6. After IL (soft only):  {n_il}  (dropped {il_drop})")
    print(f"\nEffective confidence keys (legacy map): {regime_configs['confidence_thresholds']}")
    print(f"IL enabled: {il_cfg.get('enabled', False)}")
    print(f"Blacklist: {getattr(config, 'REGIME_STRATEGY_BLACKLIST', {})}")

    out = ROOT / "logs/simplification/kill_rate_iter1.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        f.write(f"# Kill-rate: {config_path}\n\n")
        for line in [
            f"- Raw: {n_raw}", f"- Blacklist: {n_bl} (-{bl_drop})",
            f"- Valid: {n_valid} (-{valid_drop})", f"- Cooldown: {n_cool} (-{cool_drop})",
            f"- Confidence: {n_conf} (-{conf_drop})", f"- Post-IL: {n_il}",
            f"- Per-strat: {per_strat}",
        ]:
            f.write(line + "\n")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "experiments/configs/paper_richer_iter1.yaml"
    main(path)