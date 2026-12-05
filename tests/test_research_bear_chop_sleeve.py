"""Unit tests for research bear_chop sleeve entry/exit gates."""

from types import SimpleNamespace

from trading_bot.execution_helpers import (
    _consecutive_hmm_label_streak,
    research_bear_chop_sleeve_allows_entry,
    check_exit_conditions_for_position,
)


class _Pos:
    side = "long"
    trailing_stop_active = False

    def check_stop_hit(self, _):
        return False

    def check_tp_hit(self, _):
        return False

    def check_trailing_stop_hit(self, _):
        return False

    def activate_trailing_stop(self, *_):
        pass


def _cfg(sleeve: dict):
    return SimpleNamespace(RESEARCH_BEAR_CHOP_SLEEVE=sleeve)


def test_consecutive_hmm_label_streak():
    assert _consecutive_hmm_label_streak([0, 1, 1, 1], 1) == 3
    assert _consecutive_hmm_label_streak([0, 1, 1], 1) == 2


def test_min_bars_in_regime_blocks_fresh_flip():
    sleeve = {"enabled": True, "min_bars_in_regime": {"bear_chop": 4}}
    sig = {"regime": "bear_chop", "hmm_regime_label": 0, "timestamp": "2024-08-01T00:00:00Z"}
    assert research_bear_chop_sleeve_allows_entry(sig, _cfg(sleeve), hmm_label_streak=2) is False
    assert research_bear_chop_sleeve_allows_entry(sig, _cfg(sleeve), hmm_label_streak=4) is True


def test_no_progress_exit_fires_when_mfe_too_low():
    sleeve = {
        "enabled": True,
        "no_progress_exits": {"bear_chop": {"hours": 24, "min_mfe_pct": 0.003}},
    }
    trade = {
        "entry_price": 100.0,
        "entry_timestamp": "2024-08-01T00:00:00Z",
        "regime": {"regime": "bear_chop"},
        "mfe_pct": 0.001,
    }
    result = check_exit_conditions_for_position(
        position=_Pos(),
        trade=trade,
        signal_price=100.2,
        regime={"regime": "bear_chop"},
        use_regime_adaptation=False,
        check_protective_stops_per_candle=False,
        trailing_stop_trail_distance_pct=2.0,
        exit_on_opposite_signal=False,
        max_hold_hours=72.0,
        current_timestamp="2024-08-02T01:00:00Z",
        research_bear_chop_sleeve=sleeve,
    )
    assert result is not None
    assert result["exit_reason"] == "no_progress"