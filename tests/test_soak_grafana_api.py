"""Tests for Grafana JSON API builders."""

from __future__ import annotations

import json
from pathlib import Path

from trading_bot.soak_grafana_api import (
    RegimeFlipTracker,
    build_annotations,
    build_closed_trades_rows,
    build_open_book_rows,
    load_soak_event_annotations,
)


def test_build_open_book_includes_strategy_and_entry_ts(tmp_path: Path):
    ledger = tmp_path / "logs" / "paper_status" / "ledger"
    ledger.mkdir(parents=True)
    (ledger / "champion_open_positions.jsonl").write_text(
        json.dumps(
            {
                "event": "open",
                "position_id": "BTC/USDT:1",
                "trade": {
                    "side": "long",
                    "strategy": "Weighted_Vote(long=1.0)",
                    "entry_timestamp": "2026-07-04T22:45:00",
                    "stop_loss": 59992.0,
                    "take_profit": 69465.0,
                    "regime": {"regime": "bear_chop"},
                },
            }
        )
        + "\n"
    )
    status = {
        "arm": "champion_bc72h",
        "open_positions_detail": [
            {
                "position_id": "BTC/USDT:1",
                "symbol": "BTC/USDT",
                "side": "long",
                "regime": "bear_chop",
                "entry_price": 63150.0,
                "current_price": 62800.0,
                "deployed_notional": 300.0,
                "unrealized_pnl": -1.5,
                "age_hours": 5.0,
            }
        ],
    }
    rows = build_open_book_rows(status, project_root=tmp_path, ledger_arm="champion")
    assert len(rows) == 1
    assert rows[0]["strategy"] == "Weighted_Vote(long=1.0)"
    assert rows[0]["entry_timestamp"] == "2026-07-04T22:45:00"
    assert rows[0]["stop_loss"] == 59992.0


def test_build_closed_trades_rows(tmp_path: Path):
    ledger = tmp_path / "logs" / "paper_status" / "ledger"
    ledger.mkdir(parents=True)
    (ledger / "champion_closed_trades.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "position_id": "BTC/USDT:1",
                        "symbol": "BTC/USDT",
                        "side": "long",
                        "regime": "bear_chop",
                        "exit_reason": "stop_loss",
                        "pnl": -2.5,
                        "closed_at": "2026-07-05T10:00:00+00:00",
                        "strategy": "Weighted_Vote(long=1.0)",
                    }
                ),
                json.dumps(
                    {
                        "position_id": "BTC/USDT:2",
                        "symbol": "BTC/USDT",
                        "side": "long",
                        "regime": "bear_chop",
                        "exit_reason": "take_profit",
                        "pnl": 4.0,
                        "closed_at": "2026-07-05T12:00:00+00:00",
                    }
                ),
            ]
        )
        + "\n"
    )
    rows = build_closed_trades_rows(project_root=tmp_path, ledger_arm="champion")
    assert len(rows) == 2
    assert rows[0]["exit_reason"] == "take_profit"
    assert rows[1]["exit_reason"] == "stop_loss"


def test_regime_flip_tracker():
    tracker = RegimeFlipTracker()
    tracker.observe_status(
        {"arm": "champion", "selector_last_regime": "bear_chop", "written_at": "2026-07-05T10:00:00+00:00"}
    )
    tracker.observe_status(
        {"arm": "champion", "selector_last_regime": "bear_trend", "written_at": "2026-07-05T11:00:00+00:00"}
    )
    flips = tracker.annotations()
    assert len(flips) == 1
    assert "bear_chop" in flips[0]["text"]
    assert "bear_trend" in flips[0]["text"]


def test_load_soak_event_annotations(tmp_path: Path):
    path = tmp_path / "soak_events.jsonl"
    path.write_text(
        json.dumps(
            {
                "ts": "2026-07-05T10:00:00+00:00",
                "type": "halt",
                "message": "HALT: test",
                "source": "watchdog",
            }
        )
        + "\n"
    )
    rows = load_soak_event_annotations(path)
    assert len(rows) == 1
    assert rows[0]["title"] == "HALT"
    assert "HALT: test" in rows[0]["text"]


def test_build_annotations_merges_events_and_flips(tmp_path: Path):
    events = tmp_path / "logs" / "paper_status"
    events.mkdir(parents=True)
    (events / "soak_events.jsonl").write_text(
        json.dumps(
            {
                "ts": "2026-07-05T09:00:00+00:00",
                "type": "alert",
                "message": "ALERT: test",
                "source": "watchdog",
            }
        )
        + "\n"
    )
    tracker = RegimeFlipTracker()
    tracker.observe_status(
        {"arm": "champion", "selector_last_regime": "bear_chop", "written_at": "2026-07-05T08:00:00+00:00"}
    )
    tracker.observe_status(
        {"arm": "champion", "selector_last_regime": "bear_trend", "written_at": "2026-07-05T10:00:00+00:00"}
    )
    rows = build_annotations(project_root=tmp_path, regime_tracker=tracker)
    assert len(rows) >= 2