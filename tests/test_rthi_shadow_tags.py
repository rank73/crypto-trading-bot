"""L1 RTHI shadow co-tag unit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from trading_bot.rthi_shadow_tags import (
    build_trade_shadow_record,
    co_tag_for_timestamp,
    load_opportunity_events,
    maybe_tag_trade_live,
    shadow_tags_enabled,
)


def test_co_tag_detects_nearby_flush():
    t0 = datetime(2026, 7, 20, 12, 0, tzinfo=timezone.utc)
    events = [
        {
            "_event_dt": datetime(2026, 7, 20, 12, 10, tzinfo=timezone.utc),
            "opportunity_type": "intrabar_flush",
            "symbol": "BTC/USDT",
            "meta_edge": 0.55,
            "historical_analog": {"analog_win_rate": 0.55},
        },
        {
            "_event_dt": datetime(2026, 7, 20, 15, 0, tzinfo=timezone.utc),
            "opportunity_type": "rsi_approach_os",
            "symbol": "BTC/USDT",
            "meta_edge": 0.4,
        },
    ]
    tag = co_tag_for_timestamp(t0, events, window_minutes=30, symbol="BTC/USDT")
    assert tag["rthi_co_event"] is True
    assert tag["rthi_events_in_window"] == 1
    assert "intrabar_flush" in tag["rthi_types"]
    assert tag["rthi_nearest_type"] == "intrabar_flush"
    assert tag["rthi_max_meta_edge"] == 0.55


def test_co_tag_empty_window():
    t0 = datetime(2026, 7, 20, 12, 0, tzinfo=timezone.utc)
    events = [
        {
            "_event_dt": datetime(2026, 7, 20, 18, 0, tzinfo=timezone.utc),
            "opportunity_type": "intrabar_flush",
            "symbol": "BTC/USDT",
        }
    ]
    tag = co_tag_for_timestamp(t0, events, window_minutes=15, symbol="BTC/USDT")
    assert tag["rthi_co_event"] is False
    assert tag["rthi_events_in_window"] == 0


def test_build_trade_shadow_record_entry_anchor():
    events = [
        {
            "_event_dt": datetime(2026, 7, 15, 1, 20, tzinfo=timezone.utc),
            "opportunity_type": "stoch_partial_setup",
            "symbol": "BTCUSDT",
            "historical_analog": {"analog_win_rate": 0.5},
        }
    ]
    trade = {
        "position_id": "BTC/USDT:30",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_timestamp": "2026-07-15 01:15:00",
        "exit_timestamp": "2026-07-19 14:36:49",
        "exit_reason": "stale_restored_purge",
        "net_pnl": -1.42,
        "regime": "bear_trend",
        "confidence": 0.72,
    }
    rec = build_trade_shadow_record(
        trade, kind="close", events=events, window_minutes=30, anchor="entry"
    )
    assert rec["kind"] == "close"
    assert rec["rthi_co_event"] is True
    assert rec["rthi_nearest_type"] == "stoch_partial_setup"


def test_load_opportunity_events(tmp_path: Path):
    p = tmp_path / "paper_opportunities_20260720.jsonl"
    p.write_text(
        json_line(
            {
                "event_time": "2026-07-20T12:00:00+00:00",
                "opportunity_type": "intrabar_flush",
                "symbol": "BTC/USDT",
            }
        )
        + "\n"
    )
    events = load_opportunity_events(tmp_path)
    assert len(events) == 1
    assert events[0]["opportunity_type"] == "intrabar_flush"


def test_shadow_tags_enabled_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RTHI_SHADOW_TAGS", "1")
    assert shadow_tags_enabled(None) is True
    monkeypatch.setenv("RTHI_SHADOW_TAGS", "0")
    assert shadow_tags_enabled(None) is False


def test_maybe_tag_trade_live_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RTHI_SHADOW_TAGS", "1")
    opp = tmp_path / "opp"
    opp.mkdir()
    (opp / "paper_opportunities_20260715.jsonl").write_text(
        json_line(
            {
                "event_time": "2026-07-15T01:15:00+00:00",
                "opportunity_type": "intrabar_flush",
                "symbol": "BTC/USDT",
                "meta_edge": 0.5,
            }
        )
        + "\n"
    )
    monkeypatch.setenv("RTHI_OPPORTUNITIES_DIR", str(opp))
    tags = tmp_path / "tags.jsonl"
    trade = {
        "position_id": "BTC/USDT:1",
        "symbol": "BTC/USDT",
        "side": "long",
        "entry_timestamp": "2026-07-15 01:15:00",
        "exit_reason": "take_profit",
        "net_pnl": 5.0,
        "regime": "bear_trend",
    }
    rec = maybe_tag_trade_live(trade, kind="close", tags_path=tags, project_root=tmp_path)
    assert rec is not None
    assert rec["rthi_co_event"] is True
    assert tags.exists()
    lines = tags.read_text().strip().splitlines()
    assert len(lines) == 1


def json_line(obj: dict) -> str:
    import json

    return json.dumps(obj)
