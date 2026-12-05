"""Tests for regime-aware SL/TP when hmm_regime_label is absent."""

from __future__ import annotations

import yaml
from pathlib import Path

from trading_bot.execution_helpers import calculate_regime_aware_sl_tp_for_signal

ROOT = Path(__file__).resolve().parents[1]
CHAMPION_CFG = ROOT / "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"


def _load_champion_config() -> dict:
    return yaml.safe_load(CHAMPION_CFG.read_text())


def test_low_vol_ranging_string_regime_uses_yaml_bc4_not_10pct_fallback():
    config = _load_champion_config()
    entry = 62966.0868
    signal = {
        "price": entry,
        "side": "LONG",
        "regime": {"regime": "low_vol_ranging"},
    }
    sl_tp = calculate_regime_aware_sl_tp_for_signal(
        signal=signal,
        use_regime_adaptation=True,
        config=config,
    )
    tp_pct = (sl_tp["take_profit"] / entry) - 1
    sl_pct = (entry - sl_tp["stop_loss"]) / entry
    assert abs(tp_pct - 0.04) < 1e-6
    assert abs(sl_pct - 0.07) < 1e-6


def test_bear_trend_hmm_label_still_uses_yaml_bc4():
    config = _load_champion_config()
    entry = 63681.4141
    signal = {
        "price": entry,
        "side": "LONG",
        "hmm_regime_label": 1,
        "regime": {"regime": "bear_trend"},
    }
    sl_tp = calculate_regime_aware_sl_tp_for_signal(
        signal=signal,
        use_regime_adaptation=True,
        config=config,
    )
    tp_pct = (sl_tp["take_profit"] / entry) - 1
    sl_pct = (entry - sl_tp["stop_loss"]) / entry
    assert abs(tp_pct - 0.04) < 1e-6
    assert abs(sl_pct - 0.05) < 1e-6


def test_missing_regime_and_hmm_falls_back_to_defaults():
    config = _load_champion_config()
    entry = 50000.0
    signal = {"price": entry, "side": "LONG"}
    sl_tp = calculate_regime_aware_sl_tp_for_signal(
        signal=signal,
        use_regime_adaptation=True,
        config=config,
    )
    tp_pct = (sl_tp["take_profit"] / entry) - 1
    sl_pct = (entry - sl_tp["stop_loss"]) / entry
    assert abs(tp_pct - 0.10) < 1e-6
    assert abs(sl_pct - 0.05) < 1e-6