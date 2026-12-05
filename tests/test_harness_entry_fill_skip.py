"""P0 entry-handoff: bridge OHLCV refresh, fill-skip rejections, emit-once unmark."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pandas as pd
import pytest

from trading_bot.execution import ExecutionEngine
from trading_bot.harness_execution_bridge import HarnessExecutionBridge
from trading_bot.live_signal_filters import (
    LiveFilterState,
    apply_live_signal_cooldown,
    apply_live_signal_emit_once,
    get_live_filter_state,
    reset_live_filter_state,
    unmark_live_signal_cooldown,
    unmark_live_signal_emit_once,
)
from trading_bot.ohlcv_time import parse_ohlcv_timestamps
from trading_bot.models import Signal
from trading_bot.vectorized_backtester import (
    init_execute_trades_runtime,
    process_execute_trades_signal,
)


class _HarnessConfig:
    ENABLE_EXECUTION_HELPERS_PARITY = True
    USE_HARNESS_EXECUTION_PATH = True
    USE_REGIME_ADAPTATION = True
    CHECK_PROTECTIVE_STOPS_PER_CANDLE = True
    EXECUTE_EXITS_BEFORE_ENTRY = True
    EXIT_ON_OPPOSITE_SIGNAL = False
    FEE_RATE = 0.001
    MAX_CONCURRENT_POSITIONS = 8
    MAX_HOLD_HOURS = 336
    REGIME_MAX_HOLD_HOURS = {"default": 336}
    POSITION_MIN_RISK_PCT = 0.01
    POSITION_MAX_RISK_PCT = 0.05
    POSITION_MIN_POSITION_VALUE_USDT = 20.0
    POSITION_KELLY_FRACTION = 0.25
    KELLY_POSITION_SIZING = {}
    ENABLE_FUNDING_ACCRUAL = False
    RESEARCH_BEAR_CHOP_SLEEVE = {}
    SLIPPAGE_BASIS_PCT = 0.08
    SLIPPAGE_HIGH_VOL_MULTIPLIER = 1.5
    SLIPPAGE_EXTREME_VOL_MULTIPLIER = 2.0
    INITIAL_BALANCE = 10000.0
    BACKTEST_FILL_MODE = "open"
    SAFETY_RAILS_ENABLED = False

    def to_dict(self):
        return {"safety_rails": {"enabled": False}}


def _ohlcv(n: int = 3, start: str = "2026-07-06T12:00:00+00:00") -> pd.DataFrame:
    start_ts = pd.Timestamp(start)
    rows = []
    for i in range(n):
        ts = start_ts + pd.Timedelta(minutes=15 * i)
        base = 60000.0 + i * 100.0
        rows.append(
            {
                "timestamp": ts,
                "open": base,
                "high": base + 50,
                "low": base - 50,
                "close": base + 25,
                "volume": 1.0,
            }
        )
    return pd.DataFrame(rows)


def _signal_dict(df: pd.DataFrame, bar_index: int = -1) -> dict:
    row = df.iloc[bar_index]
    return {
        "symbol": "BTC/USDT",
        "side": "long",
        "price": float(row["close"]),
        "size": 0.01,
        "confidence": 0.8,
        "strategy_name": "test",
        "timestamp": row["timestamp"],
        "regime": {"regime": "low_vol_ranging"},
    }


def _make_engine(config: _HarnessConfig | None = None) -> ExecutionEngine:
    cfg = config or _HarnessConfig()
    connector = MagicMock()
    connector._normalize_symbol = lambda s: str(s).replace("/", "")
    risk = MagicMock()
    risk.balance = 10000.0
    risk.set_balance = MagicMock()
    risk.update_balance = MagicMock()
    risk.remove_exposure_for_position = MagicMock()
    risk.record_loss = MagicMock()
    risk.record_win = MagicMock()
    return ExecutionEngine(
        connector=connector,
        risk_manager=risk,
        order_tracker=MagicMock(),
        persistence=MagicMock(),
        config=cfg,
    )


def test_ensure_harness_bridge_refreshes_df():
    """Bridge created once must still pick up newly fetched OHLCV bars."""
    engine = _make_engine()
    df1 = _ohlcv(2)
    df2 = _ohlcv(4)

    bridge1 = engine._ensure_harness_bridge(df1)
    assert len(bridge1.df) == 2

    bridge2 = engine._ensure_harness_bridge(df2)
    assert bridge2 is bridge1
    assert len(bridge2.df) == 4
    assert bridge2.df is df2 or len(bridge2.df) == len(df2)
    # Last bar must be the refreshed frame's last open.
    assert float(bridge2.df["open"].iloc[-1]) == pytest.approx(float(df2["open"].iloc[-1]))


def test_process_execute_trades_sets_no_next_bar_skip_reason():
    config = _HarnessConfig()
    df = _ohlcv(2)
    runtime, static = init_execute_trades_runtime(config, initial_capital=10000.0)
    signal = _signal_dict(df, bar_index=-1)  # last bar → no next open

    process_execute_trades_signal(
        runtime,
        signal,
        df,
        config,
        commission=0.001,
        static=static,
    )

    assert runtime.last_entry_skip_reason == "no_next_bar"
    assert runtime.open_positions == []


def test_process_execute_trades_clears_skip_on_success():
    config = _HarnessConfig()
    df = _ohlcv(4)
    runtime, static = init_execute_trades_runtime(config, initial_capital=10000.0)
    runtime.last_entry_skip_reason = "stale_noise"
    signal = _signal_dict(df, bar_index=0)  # has next bar

    process_execute_trades_signal(
        runtime,
        signal,
        df,
        config,
        commission=0.001,
        static=static,
    )

    assert runtime.last_entry_skip_reason is None
    assert len(runtime.open_positions) == 1


@pytest.mark.asyncio
async def test_no_next_bar_records_rejection():
    engine = _make_engine()
    df = _ohlcv(2)
    signal = _signal_dict(df, bar_index=-1)

    await engine.process_harness_signal_dict(signal, df)

    counts = engine.soak_metrics.rejection_reason_counts
    assert (
        counts.get("fill_no_next_bar", 0) >= 1
        or counts.get("fill_skip:no_next_bar", 0) >= 1
    )
    assert engine.soak_metrics.rejections_other >= 1


@pytest.mark.asyncio
async def test_retriable_skip_unmarks_emit_once_fingerprint():
    reset_live_filter_state()
    state = get_live_filter_state()
    bar_ts = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        confidence=0.8,
        timestamp=bar_ts,
        price=60000.0,
        strategy_name="test",
    )

    kept = apply_live_signal_emit_once([sig], state)
    assert len(kept) == 1
    assert len(state.seen_bar_emissions) == 1
    # Same bar would be suppressed without unmark.
    assert apply_live_signal_emit_once([sig], state) == []

    engine = _make_engine()
    df = _ohlcv(1, start="2026-07-06T12:00:00+00:00")  # single bar → no_next_bar
    helper = {
        "symbol": "BTC/USDT",
        "side": "long",
        "price": 60000.0,
        "size": 0.01,
        "confidence": 0.8,
        "strategy_name": "test",
        "timestamp": bar_ts,
        "regime": {"regime": "low_vol_ranging"},
    }

    await engine.process_harness_signal_dict(helper, df, source_signal=sig)

    # Fingerprint unmarked → next poll can retry.
    assert apply_live_signal_emit_once([sig], state) == [sig]


@pytest.mark.asyncio
async def test_retriable_skip_rewinds_cooldown():
    """fill_no_next_bar must rewind cooldown or same-bar retry is dead forever."""
    reset_live_filter_state()
    state = get_live_filter_state()
    bar_ts = datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc)
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        confidence=0.8,
        timestamp=bar_ts,
        price=60000.0,
        strategy_name="test",
    )
    helper = {
        "symbol": "BTC/USDT",
        "side": "long",
        "price": 60000.0,
        "size": 0.01,
        "confidence": 0.8,
        "strategy_name": "test",
        "timestamp": bar_ts,
        "regime": {"regime": "bear_trend"},
    }
    # Simulate filter stack advancing cooldown before harness fill.
    cfg = _HarnessConfig()
    cfg.SIGNAL_FILTERING = {"cooldowns": {"default": 15, "bear_trend": 15}}
    kept = apply_live_signal_cooldown([helper], cfg, state, regime_info={"regime": "bear_trend"})
    assert len(kept) == 1
    assert state.last_signal_time is not None

    engine = _make_engine(cfg)
    df = _ohlcv(1, start="2026-07-06T12:00:00+00:00")
    await engine.process_harness_signal_dict(helper, df, source_signal=sig)

    assert state.last_signal_time is None
    # Same bar may pass cooldown again.
    kept2 = apply_live_signal_cooldown([helper], cfg, state, regime_info={"regime": "bear_trend"})
    assert len(kept2) == 1


def test_parse_ohlcv_timestamps_seconds_not_1970():
    """Connector epoch-seconds must not be parsed as milliseconds (1970)."""
    # 2026-07-20 19:15:00 UTC
    sec = pd.Timestamp("2026-07-20T19:15:00+00:00").timestamp()
    series = pd.Series([sec, sec + 900.0])
    parsed = parse_ohlcv_timestamps(series)
    assert parsed.iloc[0].year == 2026
    assert parsed.iloc[1].year == 2026
    assert int(parsed.iloc[0].minute) == 15


def test_parse_ohlcv_timestamps_milliseconds():
    ms = int(pd.Timestamp("2026-07-20T19:15:00+00:00").timestamp() * 1000)
    parsed = parse_ohlcv_timestamps(pd.Series([ms, ms + 900_000]))
    assert parsed.iloc[0].year == 2026


def test_seconds_ohlcv_enables_next_open_fill():
    """
    Live harness bug: unit=ms on connector seconds → 1970 bars → signal maps
    to last row → no_next_bar. Correct parse yields next open on incomplete bar.
    """
    from trading_bot.measurement_integrity import apply_fill_mode_to_signal

    bar0 = pd.Timestamp("2026-07-20T19:00:00+00:00")
    bar1 = pd.Timestamp("2026-07-20T19:15:00+00:00")
    bar2 = pd.Timestamp("2026-07-20T19:30:00+00:00")  # incomplete / next open
    # Simulate connector: epoch seconds column.
    df_secs = pd.DataFrame(
        {
            "timestamp": [bar0.timestamp(), bar1.timestamp(), bar2.timestamp()],
            "open": [65000.0, 65100.0, 65200.0],
            "high": [65010.0, 65110.0, 65210.0],
            "low": [64990.0, 65090.0, 65190.0],
            "close": [65005.0, 65105.0, 65205.0],
            "volume": [1.0, 1.0, 1.0],
        }
    )
    # Broken path (what execution.py used to do).
    broken = df_secs.copy()
    broken["timestamp"] = pd.to_datetime(broken["timestamp"], unit="ms", utc=True)
    # Fixed path.
    fixed = df_secs.copy()
    fixed["timestamp"] = parse_ohlcv_timestamps(fixed["timestamp"])

    sig = {
        "symbol": "BTC/USDT",
        "side": "long",
        "price": 65105.0,
        "size": 0.01,
        "confidence": 0.9,
        "strategy_name": "test",
        "timestamp": bar1,
    }

    class C:
        BACKTEST_FILL_MODE = "open"

    priced_b, meta_b = apply_fill_mode_to_signal(sig, broken, C())
    assert priced_b is None
    assert meta_b.get("skip_reason") == "no_next_bar"

    priced_f, meta_f = apply_fill_mode_to_signal(sig, fixed, C())
    assert priced_f is not None
    assert priced_f["price"] == pytest.approx(65200.0)
    assert meta_f.get("skip_reason") is None


def test_unmark_live_signal_cooldown_helper():
    state = LiveFilterState()
    bar_ts = datetime(2026, 7, 6, 15, 0, tzinfo=timezone.utc)
    state.last_signal_time = pd.Timestamp(bar_ts)
    sig = Signal(symbol="BTC/USDT", side="long", size=0.01, timestamp=bar_ts)
    assert unmark_live_signal_cooldown(sig, state) is True
    assert state.last_signal_time is None


def test_unmark_live_signal_emit_once_helper():
    state = LiveFilterState()
    bar_ts = datetime(2026, 7, 6, 15, 0, tzinfo=timezone.utc)
    sig = Signal(
        symbol="ETH/USDT",
        side="short",
        size=0.1,
        timestamp=bar_ts,
    )
    assert apply_live_signal_emit_once([sig], state)
    assert state.seen_bar_emissions
    assert unmark_live_signal_emit_once(sig, state) is True
    assert not state.seen_bar_emissions


def test_bridge_last_entry_skip_reason_property():
    config = _HarnessConfig()
    df = _ohlcv(1)
    bridge = HarnessExecutionBridge(
        config,
        df,
        initial_capital=10000.0,
        commission=0.001,
    )
    signal = _signal_dict(df, bar_index=-1)
    bridge.process_signal(signal)
    assert bridge.last_entry_skip_reason == "no_next_bar"


def test_bridge_update_market_df_enables_fill_after_refresh():
    """Stale single-bar df → no_next_bar; after refresh with next bar, fill works."""
    config = _HarnessConfig()
    df_stale = _ohlcv(1)
    bridge = HarnessExecutionBridge(
        config,
        df_stale,
        initial_capital=10000.0,
        commission=0.001,
    )
    signal = _signal_dict(df_stale, bar_index=0)
    bridge.process_signal(signal)
    assert bridge.last_entry_skip_reason == "no_next_bar"
    assert bridge.state.open_positions == []

    df_fresh = _ohlcv(3)
    bridge.update_market_df(df_fresh)
    assert len(bridge.df) == 3

    # Same signal timestamp (bar 0) now has a following open.
    bridge.process_signal(signal)
    assert bridge.last_entry_skip_reason is None
    assert len(bridge.state.open_positions) == 1
