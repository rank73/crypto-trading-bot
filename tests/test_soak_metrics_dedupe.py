"""Tests for soak metrics signal fingerprint deduplication (RC-L5)."""

from __future__ import annotations

from datetime import datetime, timezone

from trading_bot.models import Signal
from trading_bot.soak_metrics import SoakMetrics, _signal_fingerprint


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


def test_signal_fingerprint_floors_to_bar_open():
    sig = _signal(timestamp=datetime(2026, 7, 3, 10, 12, 30, tzinfo=timezone.utc))
    assert _signal_fingerprint(sig) == "BTC/USDT|long|2026-07-03T10:00:00+00:00"


def test_record_signals_emitted_dedupes_cache_reemit():
    metrics = SoakMetrics()
    batch = [_signal(), _signal(symbol="ETH/USDT", side="short")]

    assert metrics.record_signals_emitted(batch) == 2
    assert metrics.signals_in == 2

    assert metrics.record_signals_emitted(batch) == 0
    assert metrics.signals_in == 2


def test_record_signals_emitted_distinct_symbol_side_bar():
    metrics = SoakMetrics()
    bar_a = datetime(2026, 7, 3, 10, 1, tzinfo=timezone.utc)
    bar_b = datetime(2026, 7, 3, 10, 16, tzinfo=timezone.utc)

    signals = [
        _signal(symbol="BTC/USDT", side="long", timestamp=bar_a),
        _signal(symbol="BTC/USDT", side="short", timestamp=bar_a),
        _signal(symbol="ETH/USDT", side="long", timestamp=bar_a),
        _signal(symbol="BTC/USDT", side="long", timestamp=bar_b),
    ]

    assert metrics.record_signals_emitted(signals) == 4
    assert metrics.signals_in == 4


def test_record_signals_emitted_same_bar_different_intra_bar_times_dedupe():
    metrics = SoakMetrics()
    signals = [
        _signal(timestamp=datetime(2026, 7, 3, 10, 2, tzinfo=timezone.utc)),
        _signal(timestamp=datetime(2026, 7, 3, 10, 13, tzinfo=timezone.utc)),
    ]

    assert metrics.record_signals_emitted(signals) == 1
    assert metrics.signals_in == 1


def test_record_signals_emitted_skips_invalid_signals():
    metrics = SoakMetrics()
    invalid = [
        Signal(symbol="", side="long", size=0.01, timestamp=datetime.now(timezone.utc)),
        Signal(symbol="BTC/USDT", side="", size=0.01, timestamp=datetime.now(timezone.utc)),
        Signal(symbol="BTC/USDT", side="long", size=0.01, timestamp=None),
    ]

    assert metrics.record_signals_emitted(invalid) == 0
    assert metrics.signals_in == 0


def test_reset_session_seen_signals_allows_recount():
    metrics = SoakMetrics()
    batch = [_signal()]

    assert metrics.record_signals_emitted(batch) == 1
    metrics.reset_session_seen_signals()
    assert metrics.record_signals_emitted(batch) == 1
    assert metrics.signals_in == 2


def test_signals_batches_not_touched_by_record():
    metrics = SoakMetrics()
    metrics.signals_batches = 7
    metrics.record_signals_emitted([_signal()])
    assert metrics.signals_batches == 7


def test_rejection_rate_pct_excludes_poll_noise():
    """Economic rejection_rate_pct excludes stale_signal / missing_timestamp."""
    metrics = SoakMetrics()
    metrics.signals_in = 10
    metrics.entries_attempted = 4
    # Economic rejections
    metrics.record_rejection("low_confidence")
    metrics.record_rejection("risk_limit")
    # Poll noise (should not inflate economic rate)
    for _ in range(50):
        metrics.record_rejection("stale_signal")
    metrics.record_rejection("missing_timestamp")

    d = metrics.to_dict()
    assert d["rejections_total"] == 53
    assert d["rejections_poll_noise"] == 51
    assert d["rejections_economic"] == 2
    # economic: 2 / 10 * 100
    assert d["rejection_rate_pct"] == 20.0
    # all: 53 / 10 * 100
    assert d["rejection_rate_all_pct"] == 530.0
    # vs attempts: 2 / 4 * 100
    assert d["rejection_rate_vs_attempts_pct"] == 50.0
