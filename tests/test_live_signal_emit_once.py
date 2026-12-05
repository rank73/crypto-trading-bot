"""Tests for live 15m bar emit-once gate (replaces duplicate_bar rejections)."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from trading_bot.live_signal_filters import (
    LiveFilterState,
    apply_live_signal_emit_once,
    apply_live_signal_freshness_filter,
    reset_live_filter_state,
    unmark_live_signal_emit_once,
)
from trading_bot.models import Signal


def _signal(
    symbol: str = "BTC/USDT",
    side: str = "long",
    timestamp: datetime | None = None,
) -> Signal:
    return Signal(
        symbol=symbol,
        side=side,
        size=0.01,
        timestamp=timestamp or datetime(2026, 7, 3, 10, 5, tzinfo=timezone.utc),
    )


def test_emit_once_passes_first_emission():
    state = LiveFilterState()
    batch = [_signal()]

    assert apply_live_signal_emit_once(batch, state) == batch
    assert len(state.seen_bar_emissions) == 1


def test_emit_once_silently_skips_same_bar_repoll():
    state = LiveFilterState()
    bar_ts = datetime(2026, 7, 3, 10, 2, tzinfo=timezone.utc)
    first = [_signal(timestamp=bar_ts)]
    second = [_signal(timestamp=datetime(2026, 7, 3, 10, 13, tzinfo=timezone.utc))]

    assert apply_live_signal_emit_once(first, state) == first
    assert apply_live_signal_emit_once(second, state) == []


def test_emit_once_allows_new_bar_same_side():
    state = LiveFilterState()
    bar_a = datetime(2026, 7, 3, 10, 1, tzinfo=timezone.utc)
    bar_b = datetime(2026, 7, 3, 10, 16, tzinfo=timezone.utc)

    assert apply_live_signal_emit_once([_signal(timestamp=bar_a)], state)
    assert apply_live_signal_emit_once([_signal(timestamp=bar_b)], state) != []


def test_emit_once_distinct_symbol_side_same_bar():
    state = LiveFilterState()
    bar_ts = datetime(2026, 7, 3, 10, 1, tzinfo=timezone.utc)
    batch = [
        _signal(symbol="BTC/USDT", side="long", timestamp=bar_ts),
        _signal(symbol="BTC/USDT", side="short", timestamp=bar_ts),
        _signal(symbol="ETH/USDT", side="long", timestamp=bar_ts),
    ]

    kept = apply_live_signal_emit_once(batch, state)
    assert len(kept) == 3
    assert len(state.seen_bar_emissions) == 3


class _FreshCfg:
    TIMEFRAME = "15m"


def test_pre_execution_stack_emit_once_runs_after_freshness():
    """TradeEngine must not call emit_once; only this stack path should."""
    state = LiveFilterState()
    bar_ts = datetime(2026, 7, 6, 18, 45, tzinfo=timezone.utc)
    fresh = [_signal(timestamp=bar_ts)]

    kept = apply_live_signal_freshness_filter(fresh, _FreshCfg(), now=pd.Timestamp("2026-07-06 18:46:00+00:00"))
    assert len(kept) == 1
    kept = apply_live_signal_emit_once(kept, state)
    assert len(kept) == 1
    assert apply_live_signal_emit_once(kept, state) == []


def test_double_emit_once_outside_stack_drops_valid_signal():
    """Regression: engine-level emit_once before pre_execution silently zeroed signals."""
    state = LiveFilterState()
    sig = _signal(timestamp=datetime(2026, 7, 6, 19, 0, tzinfo=timezone.utc))

    first_pass = apply_live_signal_emit_once([sig], state)
    assert len(first_pass) == 1
    assert apply_live_signal_emit_once(first_pass, state) == []


def test_reset_live_filter_state_clears_seen():
    reset_live_filter_state()
    from trading_bot.live_signal_filters import get_live_filter_state

    state = get_live_filter_state()
    assert apply_live_signal_emit_once([_signal()], state)
    assert state.seen_bar_emissions

    reset_live_filter_state()
    assert not state.seen_bar_emissions
    assert apply_live_signal_emit_once([_signal()], state)


def test_unmark_bar_emission_allows_retry():
    """Retriable fill skips must unmark so the next poll can re-attempt the same bar."""
    state = LiveFilterState()
    sig = _signal(timestamp=datetime(2026, 7, 6, 20, 0, tzinfo=timezone.utc))

    assert apply_live_signal_emit_once([sig], state) == [sig]
    assert apply_live_signal_emit_once([sig], state) == []

    assert unmark_live_signal_emit_once(sig, state) is True
    assert apply_live_signal_emit_once([sig], state) == [sig]

    # Idempotent unmark of missing fingerprint.
    state2 = LiveFilterState()
    assert unmark_live_signal_emit_once(sig, state2) is False