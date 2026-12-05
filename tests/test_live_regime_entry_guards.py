"""RC-L2 / RC-L3 / RC-L8 — live regime entry guards."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from trading_bot.live_signal_filters import apply_live_regime_entry_guards
from trading_bot.models import Position, Signal
from trading_bot.soak_metrics import SoakMetrics


class _Cfg:
    LIVE_ENTRY_GUARDS = {
        "enabled": True,
        "regimes": {
            "bear_chop": {
                "max_open_in_regime": 3,
                "max_same_side_in_regime": 2,
                "require_ensemble_vote": True,
                "same_side_cooldown_minutes": 10,
                "block_same_side_when_stack_ge": 4,
            },
        },
    }


def _sig(
    *,
    side: str = "short",
    strategy_name: str = "Weighted_Vote(short=1.0)",
    ts: str = "2026-07-03T12:00:00+00:00",
) -> Signal:
    return Signal(
        symbol="BTC/USDT",
        side=side,
        timestamp=pd.Timestamp(ts, tz="UTC"),
        price=60000.0,
        size=0.01,
        confidence=0.8,
        strategy_name=strategy_name,
    )


def _open_entry(
    *,
    side: str = "short",
    regime: str = "bear_chop",
    entry_ts: str = "2026-07-03T11:00:00+00:00",
) -> dict:
    pos = Position(symbol="BTC/USDT", side=side, size=0.01, entry_price=60000.0)
    return {
        "id": f"BTC/USDT:{entry_ts}",
        "position": pos,
        "trade": {
            "symbol": "BTC/USDT",
            "side": side,
            "entry_timestamp": entry_ts,
            "regime": {"regime": regime},
        },
    }


def test_guards_disabled_passes_through():
    cfg = type("Cfg", (), {"LIVE_ENTRY_GUARDS": {"enabled": False}})()
    kept = apply_live_regime_entry_guards(
        [_sig()],
        cfg,
        regime_info={"regime": "bear_chop"},
        open_positions=[_open_entry(), _open_entry(), _open_entry()],
    )
    assert len(kept) == 1


def test_max_same_side_in_regime_blocks_third_short():
    opens = [_open_entry(), _open_entry(entry_ts="2026-07-03T10:00:00+00:00")]
    kept = apply_live_regime_entry_guards(
        [_sig()],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=opens,
    )
    assert kept == []


def test_max_open_in_regime_blocks_when_cap_reached():
    opens = [
        _open_entry(side="short"),
        _open_entry(side="long", entry_ts="2026-07-03T10:30:00+00:00"),
        _open_entry(side="short", entry_ts="2026-07-03T10:45:00+00:00"),
    ]
    kept = apply_live_regime_entry_guards(
        [_sig(side="long", strategy_name="Weighted_Vote(long=1.0)")],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=opens,
    )
    assert kept == []


def test_require_ensemble_vote_rejects_partial_stoch_leg():
    kept = apply_live_regime_entry_guards(
        [_sig(strategy_name="Weighted_Vote(short=0.7)")],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=[],
    )
    assert kept == []


def test_require_ensemble_vote_rejects_partial_rsi_leg():
    kept = apply_live_regime_entry_guards(
        [_sig(strategy_name="Weighted_Vote(short=0.3)")],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=[],
    )
    assert kept == []


def test_require_ensemble_vote_accepts_full_ensemble():
    kept = apply_live_regime_entry_guards(
        [_sig(strategy_name="Weighted_Vote(short=1.0)")],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=[],
    )
    assert len(kept) == 1


def test_same_side_cooldown_blocks_recent_entry():
    recent = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    opens = [_open_entry(entry_ts=recent)]
    kept = apply_live_regime_entry_guards(
        [_sig(ts=datetime.now(timezone.utc).isoformat())],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=opens,
    )
    assert kept == []


def test_block_same_side_when_stack_ge_vetoes_at_threshold():
    opens = [
        _open_entry(entry_ts="2026-07-03T08:00:00+00:00"),
        _open_entry(entry_ts="2026-07-03T09:00:00+00:00"),
        _open_entry(entry_ts="2026-07-03T10:00:00+00:00"),
        _open_entry(entry_ts="2026-07-03T10:30:00+00:00"),
    ]
    kept = apply_live_regime_entry_guards(
        [_sig(ts="2026-07-03T12:00:00+00:00")],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=opens,
    )
    assert kept == []


def test_other_regime_not_subject_to_bear_chop_rules():
    kept = apply_live_regime_entry_guards(
        [_sig(strategy_name="Weighted_Vote(short=0.7)")],
        _Cfg(),
        regime_info={"regime": "low_vol_ranging"},
        open_positions=[],
    )
    assert len(kept) == 1


def test_rejection_recorded_in_soak_metrics():
    metrics = SoakMetrics()
    apply_live_regime_entry_guards(
        [_sig(strategy_name="Weighted_Vote(short=0.7)")],
        _Cfg(),
        regime_info={"regime": "bear_chop"},
        open_positions=[],
        soak_metrics=metrics,
    )
    assert metrics.rejections_other == 1


def _oversold_market_window() -> pd.DataFrame:
    closes = [100.0] * 14 + [45.0]
    return pd.DataFrame(
        {
            "open": closes,
            "high": [100.0] * 15,
            "low": [40.0] * 15,
            "close": closes,
            "volume": [1.0] * 15,
        }
    )


class _DynamicCfg:
    LIVE_ENTRY_GUARDS = {
        "enabled": True,
        "global": {
            "max_same_side_symbol": 3,
            "max_same_side_total": 5,
        },
        "regimes": {
            "bear_chop": {
                "max_open_in_regime": 3,
                "max_same_side_in_regime": 2,
                "count_opens_by_position_regime": True,
                "require_ensemble_vote": True,
                "same_side_cooldown_minutes": 10,
                "block_same_side_when_stack_ge": 5,
                "dynamic_scale_in": {
                    "enabled": True,
                    "extended_same_side_cap": 4,
                    "extended_open_cap": 4,
                    "extended_global_same_side_symbol": 4,
                    "max_stoch_k": 15,
                    "min_spacing_minutes": 15,
                    "min_atr_pct": 0.001,
                    "count_opens_by_position_regime": True,
                },
            },
            "bear_trend": {
                "max_open_in_regime": 3,
                "max_same_side_in_regime": 3,
                "require_ensemble_vote": True,
                "same_side_cooldown_minutes": 15,
            },
        },
    }
    k_period = 10
    d_period = 3


def test_dynamic_scale_in_allows_third_long_in_bear_trend_when_qualified():
    opens = [
        _open_entry(side="long", entry_ts="2026-07-05T10:15:00+00:00"),
        _open_entry(side="long", entry_ts="2026-07-05T10:30:00+00:00"),
    ]
    kept = apply_live_regime_entry_guards(
        [
            _sig(
                side="long",
                strategy_name="Weighted_Vote(long=1.0)",
                ts="2026-07-06T13:00:00+00:00",
            )
        ],
        _DynamicCfg(),
        regime_info={"regime": "bear_trend"},
        open_positions=opens,
        market_window=_oversold_market_window(),
    )
    assert len(kept) == 1


def test_dynamic_scale_in_blocks_third_long_without_qualification():
    opens = [
        _open_entry(side="long", entry_ts="2026-07-05T10:15:00+00:00"),
        _open_entry(side="long", entry_ts="2026-07-05T10:30:00+00:00"),
    ]
    neutral_window = pd.DataFrame(
        {
            "open": [100.0] * 15,
            "high": [100.0] * 15,
            "low": [99.0] * 15,
            "close": [100.0] * 15,
            "volume": [1.0] * 15,
        }
    )
    kept = apply_live_regime_entry_guards(
        [
            _sig(
                side="long",
                strategy_name="Weighted_Vote(long=1.0)",
                ts="2026-07-06T13:30:00+00:00",
            )
        ],
        _DynamicCfg(),
        regime_info={"regime": "bear_trend"},
        open_positions=opens,
        market_window=neutral_window,
    )
    assert kept == []


def test_dynamic_scale_in_blocks_fifth_long_at_extended_cap():
    opens = [
        _open_entry(side="long", entry_ts="2026-07-05T10:15:00+00:00"),
        _open_entry(side="long", entry_ts="2026-07-05T10:30:00+00:00"),
        _open_entry(side="long", entry_ts="2026-07-06T12:45:00+00:00"),
        _open_entry(side="long", entry_ts="2026-07-06T13:00:00+00:00"),
    ]
    kept = apply_live_regime_entry_guards(
        [
            _sig(
                side="long",
                strategy_name="Weighted_Vote(long=1.0)",
                ts="2026-07-06T13:30:00+00:00",
            )
        ],
        _DynamicCfg(),
        regime_info={"regime": "bear_trend"},
        open_positions=opens,
        market_window=_oversold_market_window(),
    )
    assert kept == []