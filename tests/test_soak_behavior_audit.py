"""Tests for soak behavior audit and signal funnel metrics."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_signal_funnel_metrics_shape():
    from trading_bot.soak_metrics import SoakMetrics
    from trading_bot.models import Signal
    from datetime import datetime, timezone

    metrics = SoakMetrics()
    metrics.signals_batches = 100
    sig = Signal(
        symbol="BTC/USDT",
        side="short",
        size=0.01,
        timestamp=datetime(2026, 7, 3, 10, 5, tzinfo=timezone.utc),
    )
    metrics.record_signals_emitted([sig, sig])
    metrics.entries_attempted = 2
    metrics.entries_opened = 1

    funnel = metrics.signal_funnel()
    assert funnel["signals_unique_15m"] == 1
    assert funnel["signals_poll_batches"] == 100
    assert funnel["poll_to_unique_ratio"] == 100.0
    assert funnel["unique_to_entry_pct"] == 100.0

    exported = metrics.to_dict()
    assert exported["signals_unique_15m"] == 1
    assert "signal_funnel" in exported


def test_funnel_not_inflated_on_fresh_zero_session():
    import scripts.soak_behavior_audit as audit

    status = {
        "metrics": {
            "signals_unique_15m": 0,
            "signals_batches": 0,
            "signal_funnel": {
                "signals_unique_15m": 0,
                "signals_poll_batches": 0,
            },
        }
    }
    report = audit._funnel_report(status, {})
    assert report["inflated_poll_counter"] is False
    assert report["poll_to_unique_ratio"] == 0.0


def test_funnel_uses_session_ops_counters_not_inflated_cumulative():
    import scripts.soak_behavior_audit as audit

    status = {
        "metrics": {
            "signals_unique_15m": 0,
            "signals_batches": 0,
            "signal_funnel": {
                "signals_unique_15m": 0,
                "signals_poll_batches": 0,
            },
        }
    }
    ops = {
        "signals_in": 2,
        "signals_batches": 126,
        "session_signals_in": 0,
        "session_signals_batches": 0,
    }
    report = audit._funnel_report(status, ops)
    assert report["inflated_poll_counter"] is False
    assert report["poll_to_unique_ratio"] == 0.0
    assert report["pass"] is True


def test_concentration_flags_one_way_book(tmp_path, monkeypatch):
    import scripts.soak_behavior_audit as audit

    ledger_dir = tmp_path / "ledger"
    ledger_dir.mkdir()
    status_dir = tmp_path / "status"
    status_dir.mkdir()

    open_path = ledger_dir / "champion_open_positions.jsonl"
    rows = []
    for i in range(5):
        rows.append(
            {
                "event": "open",
                "position_id": f"BTC/USDT:{i}",
                "trade": {
                    "symbol": "BTC/USDT",
                    "side": "short",
                    "regime": {"regime": "bear_chop"},
                },
                "position": {"symbol": "BTC/USDT", "side": "short"},
            }
        )
    open_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    monkeypatch.setattr(audit, "LEDGER_DIR", ledger_dir)
    monkeypatch.setattr(audit, "STATUS_DIR", status_dir)
    monkeypatch.setattr(audit, "SIGNALS_DIR", tmp_path / "signals")

    report = audit._concentration_report(
        [json.loads(line) for line in open_path.read_text().splitlines()]
    )
    assert "one_way_book" in report["flags"]
    assert report["pass"] is False


@pytest.mark.asyncio
async def test_micro_stack_veto_blocks_reduce():
    from datetime import datetime, timezone

    from trading_bot.micro_confirmation import MicroVerdict, apply_micro_confirmation_filters
    from trading_bot.models import Signal

    class _Cfg:
        MICRO_CONFIRMATION = {
            "enabled": True,
            "veto_reduce_when_stack_ge": 3,
            "require_close_alignment": False,
            "veto_on_wide_spread": False,
        }
        LIVE_ENTRY_GUARDS = {"enabled": True, "regimes": {}}

    class _Svc:
        async def evaluate_signal(self, sig, conn):
            return MicroVerdict(
                action="reduce",
                size_multiplier=0.5,
                reasons=["micro_momentum_against_short"],
            )

    opens = []
    for _ in range(3):
        opens.append(
            {
                "position": type("P", (), {"symbol": "BTC/USDT", "side": "short"})(),
                "trade": {
                    "side": "short",
                    "regime": {"regime": "bear_chop"},
                    "entry_timestamp": "2026-07-03T10:00:00+00:00",
                },
            }
        )

    sig = Signal(
        symbol="BTC/USDT",
        side="short",
        size=0.01,
        timestamp=datetime(2026, 7, 3, 12, 0, tzinfo=timezone.utc),
    )

    class _Conn:
        async def fetch_ohlcv(self, *a, **k):
            return []

    kept = await apply_micro_confirmation_filters(
        [sig],
        _Cfg(),
        _Conn(),
        _Svc(),
        open_positions=opens,
        regime_info={"regime": "bear_chop"},
    )
    assert kept == []