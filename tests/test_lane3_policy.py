"""Lane 3 soft policy: max_hold_hours and funding regime gate."""

from trading_bot.execution_helpers import check_exit_conditions_for_position
from trading_bot.funding import FundingRateStore, hold_hours


class _Pos:
    side = "long"

    def check_stop_hit(self, _):
        return False

    def check_tp_hit(self, _):
        return False

    def check_trailing_stop_hit(self, _):
        return False

    trailing_stop_active = False

    def update_trailing_stop(self, *_):
        pass

    def activate_trailing_stop(self, *_):
        pass


def test_max_hold_hours_triggers_exit():
    trade = {
        "entry_timestamp": "2026-01-01T00:00:00+00:00",
        "entry_price": 100.0,
        "timestamp": "2026-01-01T00:00:00+00:00",
    }
    result = check_exit_conditions_for_position(
        position=_Pos(),
        trade=trade,
        signal_price=101.0,
        regime={"regime": "low_vol_ranging"},
        use_regime_adaptation=False,
        check_protective_stops_per_candle=True,
        trailing_stop_trail_distance_pct=2.0,
        max_hold_hours=72.0,
        current_timestamp="2026-01-04T12:00:00+00:00",
    )
    assert result is not None
    assert result["exit_reason"] == "max_hold"
    assert hold_hours(trade["entry_timestamp"], "2026-01-04T12:00:00+00:00") == 84.0


def test_max_hold_hours_zero_no_exit():
    trade = {
        "entry_timestamp": "2026-01-01T00:00:00+00:00",
        "entry_price": 100.0,
    }
    result = check_exit_conditions_for_position(
        position=_Pos(),
        trade=trade,
        signal_price=101.0,
        regime={"regime": "low_vol_ranging"},
        use_regime_adaptation=False,
        check_protective_stops_per_candle=False,
        trailing_stop_trail_distance_pct=2.0,
        max_hold_hours=0.0,
        current_timestamp="2026-01-10T00:00:00+00:00",
        exit_on_opposite_signal=False,
    )
    assert result is None


def test_funding_rate_at_timestamp():
    store = FundingRateStore(
        symbol="BTCUSDT",
        events=[(1_700_000_000_000, 0.0001), (1_700_028_800_000, 0.0005)],
    )
    assert store.rate_at(1_700_010_000_000) == 0.0001
    assert store.rate_at(1_700_030_000_000) == 0.0005