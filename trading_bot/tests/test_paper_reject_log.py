"""Measurement-only paper reject JSONL writer."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from trading_bot.models import Signal
from trading_bot.paper_reject_log import emit, emit_from_signal, is_enabled


class _Cfg:
    PAPER_REJECT_JSONL = {"enabled": True, "arm": "test_reject_arm"}
    PAPER_SOAK_ARM = "test_reject_arm"


def test_emit_writes_jsonl(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_REJECT_JSONL_DIR", str(tmp_path))
    monkeypatch.setenv("PAPER_REJECT_JSONL", "1")
    assert is_enabled()
    path = emit(
        reason="short_trading_disabled",
        symbol="BTC/USDT",
        side="short",
        strategy="Weighted_Vote(short=1.0)",
        regime="bear_trend",
        confidence=0.9,
        filter_name="short_trading_disabled",
        source="test",
    )
    assert path is not None and path.exists()
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    assert len(rows) == 1
    assert rows[0]["reason"] == "short_trading_disabled"
    assert rows[0]["symbol"] == "BTC/USDT"
    assert rows[0]["side"] == "short"


def test_disabled_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("PAPER_REJECT_JSONL", raising=False)
    monkeypatch.delenv("PAPER_REJECT_JSONL_DIR", raising=False)
    monkeypatch.setenv("PAPER_REJECT_JSONL", "0")
    path = emit(reason="stale_signal", symbol="BTC/USDT", side="long")
    assert path is None
    assert list(tmp_path.glob("*.jsonl")) == []


def test_emit_from_signal(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_REJECT_JSONL_DIR", str(tmp_path))
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        timestamp=datetime(2026, 7, 23, tzinfo=timezone.utc),
        confidence=0.95,
        strategy_name="Weighted_Vote(long=1.0)",
    )
    path = emit_from_signal(sig, "regime_max_open_bear_trend", config=_Cfg())
    assert path is not None
    row = json.loads(path.read_text().splitlines()[0])
    assert row["reason"] == "regime_max_open_bear_trend"
    assert row["strategy"] == "Weighted_Vote(long=1.0)"
