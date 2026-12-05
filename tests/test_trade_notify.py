"""Tests for champion trade Telegram notification formatting."""

from __future__ import annotations

import json
from pathlib import Path

from trading_bot.trade_notify import (
    enqueue_event,
    format_event,
    notify_cap_block,
    reset_cap_block_notify_dedup,
    resolve_events_path,
)
from trading_bot.models import Signal


def test_format_open_includes_sl_tp_distances():
    text = format_event(
        {
            "kind": "open",
            "ts": "2026-07-10T08:24:32+00:00",
            "payload": {
                "position_id": "BTC/USDT:17",
                "symbol": "BTC/USDT",
                "side": "long",
                "size": 0.00357,
                "entry_price": 61780.0,
                "deployed_notional": 220.55,
                "confidence": 0.694,
                "regime": {"regime": "bear_trend"},
                "strategy": "Weighted_Vote(long=1.0)",
                "stop_loss": 58691.0,
                "take_profit": 64251.2,
                "open_slots": 5,
                "max_slots": 5,
            },
        }
    )
    assert "OPEN" in text
    assert "BTC/USDT:17" in text
    assert "BUY" in text
    assert "SL:" in text
    assert "TP:" in text
    assert "5/5 open" in text


def test_format_close_take_profit():
    text = format_event(
        {
            "kind": "close",
            "ts": "2026-07-10T09:31:18+00:00",
            "payload": {
                "position_id": "BTC/USDT:14",
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_price": 61847.18,
                "exit_price": 64321.07,
                "exit_reason": "take_profit",
                "net_pnl": 9.03,
                "return_pct": 4.0,
                "hold_hours": 44.27,
                "confidence": 0.95,
                "regime": "bear_trend",
                "strategy": "Weighted_Vote(long=1.0)",
                "stop_loss": 58754.82,
                "take_profit": 64321.07,
            },
        }
    )
    assert "CLOSE" in text
    assert "TAKE_PROFIT" in text
    assert "+9.03" in text


def test_format_cap_block():
    text = format_event(
        {
            "kind": "cap_block",
            "ts": "2026-07-10T13:15:00+00:00",
            "payload": {
                "symbol": "BTC/USDT",
                "side": "long",
                "reason": "global_same_side_symbol_cap",
                "confidence": 0.783,
                "regime": {"regime": "bear_trend"},
                "open_slots": 5,
                "max_slots": 5,
                "atr_pct": 0.00225,
            },
        }
    )
    assert "CAP BLOCK" in text
    assert "global_same_side_symbol_cap" in text


def test_notify_cap_block_disabled_by_default(tmp_path, monkeypatch):
    path = tmp_path / "champion_trade_notify.jsonl"
    monkeypatch.setenv("TRADE_NOTIFY_EVENTS_FILE", str(path))
    monkeypatch.delenv("TRADE_NOTIFY_CAP_BLOCK", raising=False)
    signal = Signal(
        symbol="BTC/USDT",
        side="long",
        price=62000.0,
        size=0.01,
        confidence=0.8,
        strategy_name="Weighted_Vote(long=1.0)",
    )
    notify_cap_block(signal, "global_same_side_symbol_cap")
    assert path.exists() is False


def test_notify_cap_block_opt_in(tmp_path, monkeypatch):
    path = tmp_path / "champion_trade_notify.jsonl"
    monkeypatch.setenv("TRADE_NOTIFY_EVENTS_FILE", str(path))
    monkeypatch.setenv("TRADE_NOTIFY_CAP_BLOCK", "1")
    signal = Signal(
        symbol="BTC/USDT",
        side="long",
        price=62000.0,
        size=0.01,
        confidence=0.8,
        strategy_name="Weighted_Vote(long=1.0)",
    )
    notify_cap_block(signal, "global_same_side_symbol_cap")
    assert len(path.read_text().splitlines()) == 1


def test_notify_cap_block_suppressed_in_replay_mode(tmp_path, monkeypatch):
    path = tmp_path / "champion_trade_notify.jsonl"
    monkeypatch.setenv("TRADE_NOTIFY_EVENTS_FILE", str(path))
    monkeypatch.setenv("TRADE_NOTIFY_CAP_BLOCK", "1")
    monkeypatch.setenv("PAPER_SOAK_REPLAY", "1")
    signal = Signal(
        symbol="BTC/USDT",
        side="long",
        price=62000.0,
        size=0.01,
        confidence=0.8,
        strategy_name="Weighted_Vote(long=1.0)",
        timestamp="2026-07-12 06:30:00+00:00",
    )
    notify_cap_block(signal, "global_same_side_total_cap")
    assert path.exists() is False


def test_notify_cap_block_dedupes_within_15m(tmp_path, monkeypatch):
    path = tmp_path / "champion_trade_notify.jsonl"
    monkeypatch.setenv("TRADE_NOTIFY_EVENTS_FILE", str(path))
    monkeypatch.setenv("TRADE_NOTIFY_CAP_BLOCK", "1")
    monkeypatch.delenv("PAPER_SOAK_REPLAY", raising=False)
    reset_cap_block_notify_dedup()
    signal = Signal(
        symbol="BTC/USDT",
        side="long",
        price=62000.0,
        size=0.01,
        confidence=0.8,
        strategy_name="Weighted_Vote(long=1.0)",
        timestamp="2026-07-12 06:30:00+00:00",
    )
    notify_cap_block(signal, "global_same_side_total_cap")
    notify_cap_block(signal, "global_same_side_total_cap")
    assert len(path.read_text().splitlines()) == 1


def test_notifier_relays_cap_block_when_enabled(monkeypatch):
    from scripts import champion_trade_notifier as notifier

    sent = []

    def _fake_send(msg):
        sent.append(msg)

    monkeypatch.setenv("TRADE_NOTIFY_CAP_BLOCK", "1")
    monkeypatch.setattr(notifier, "telegram_configured", lambda: True)
    monkeypatch.setattr(notifier, "send_telegram_message", _fake_send)

    events = tmp_path = None  # noqa: F841 — path set below
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        events_path = Path(td) / "events.jsonl"
        state_path = Path(td) / "state.json"
        events_path.write_text(
            json.dumps(
                {
                    "kind": "cap_block",
                    "ts": "2026-07-13T02:15:11+00:00",
                    "payload": {
                        "symbol": "BTC/USDT",
                        "side": "long",
                        "reason": "global_same_side_total_cap",
                        "confidence": 0.95,
                    },
                }
            )
            + "\n"
        )
        n = notifier._process_new_lines(events_path, state_path)
        assert n == 1
        assert "CAP BLOCK" in sent[0]


def test_notifier_skips_cap_block_when_disabled(monkeypatch):
    from scripts import champion_trade_notifier as notifier

    monkeypatch.setenv("TRADE_NOTIFY_CAP_BLOCK", "0")
    monkeypatch.setattr(notifier, "telegram_configured", lambda: True)
    monkeypatch.setattr(
        notifier,
        "send_telegram_message",
        lambda _msg: (_ for _ in ()).throw(AssertionError("should not send")),
    )

    import tempfile

    with tempfile.TemporaryDirectory() as td:
        events_path = Path(td) / "events.jsonl"
        state_path = Path(td) / "state.json"
        events_path.write_text(
            json.dumps({"kind": "cap_block", "ts": "2026-07-13T02:15:11+00:00", "payload": {}})
            + "\n"
        )
        n = notifier._process_new_lines(events_path, state_path)
        assert n == 0


def test_enqueue_event_writes_jsonl(tmp_path, monkeypatch):
    path = tmp_path / "champion_trade_notify.jsonl"
    monkeypatch.setenv("TRADE_NOTIFY_EVENTS_FILE", str(path))
    enqueue_event("open", {"position_id": "BTC/USDT:1", "symbol": "BTC/USDT"})
    lines = path.read_text().splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["kind"] == "open"
    assert row["payload"]["position_id"] == "BTC/USDT:1"