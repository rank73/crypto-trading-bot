"""Tests for jsonl signal/trade scanning."""

from __future__ import annotations

import json
from pathlib import Path

from trading_bot.soak_event_scanner import (
    ledger_arm_from_status,
    scan_closed_trades_ledger,
    scan_open_positions_ledger,
    scan_paper_signals,
    scan_soak_events,
)


def test_ledger_arm_from_status():
    assert ledger_arm_from_status("champion_bc72h_progress") == "champion"
    assert ledger_arm_from_status("sacred") == "sacred"


def test_scan_paper_signals_counts_regime_side(tmp_path: Path):
    path = tmp_path / "paper_signals_20260705.jsonl"
    rows = [
        {"event_time": "2026-07-05T10:00:00+00:00", "side": "long", "confidence": 0.6, "regime": {"regime": "bear_chop"}},
        {"event_time": "2026-07-05T11:00:00+00:00", "side": "short", "confidence": 0.5, "regime": {"regime": "bear_trend"}},
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    counts, total, last_unix, last_conf, last_regime, last_side = scan_paper_signals([path])

    assert total == 2
    assert counts[("bear_chop", "long")] == 1
    assert counts[("bear_trend", "short")] == 1
    assert last_regime == "bear_trend"
    assert last_side == "short"
    assert last_conf == 0.5
    assert last_unix > 0


def test_scan_ledger_open_and_close(tmp_path: Path):
    opens = tmp_path / "champion_open_positions.jsonl"
    opens.write_text(
        json.dumps(
            {
                "event": "open",
                "trade": {"side": "long", "regime": {"regime": "bear_chop"}},
            }
        )
        + "\n"
    )
    closes = tmp_path / "champion_closed_trades.jsonl"
    closes.write_text(
        json.dumps(
            {
                "side": "long",
                "regime": "bear_chop",
                "exit_reason": "stop_loss",
                "pnl": -2.5,
            }
        )
        + "\n"
    )

    open_counts, open_total = scan_open_positions_ledger(opens)
    close_counts, pnl_by_regime, close_total, pnl_total = scan_closed_trades_ledger(closes)

    assert open_total == 1
    assert open_counts[("bear_chop", "long")] == 1
    assert close_total == 1
    assert close_counts[("bear_chop", "stop_loss", "long")] == 1
    assert pnl_by_regime["bear_chop"] == -2.5
    assert pnl_total == -2.5


def test_signal_jsonl_paths_prefers_arm_subdir(tmp_path: Path):
    legacy = tmp_path / "logs" / "paper_rich" / "champion"
    legacy.mkdir(parents=True)
    arm_dir = tmp_path / "logs" / "paper_rich" / "champion_bc72h_progress_dynamic"
    arm_dir.mkdir(parents=True)
    (legacy / "paper_signals_20260701.jsonl").write_text("{}\n")
    fresh = arm_dir / "paper_signals_20260708.jsonl"
    fresh.write_text(
        json.dumps(
            {
                "event_time": "2026-07-08T15:30:00+00:00",
                "side": "long",
                "confidence": 0.95,
                "regime": {"regime": "bear_trend"},
            }
        )
        + "\n"
    )

    from trading_bot.soak_event_scanner import signal_jsonl_paths

    paths = signal_jsonl_paths(
        tmp_path,
        soak_arm="champion_bc72h_progress_dynamic",
        ledger_arm="champion",
    )
    assert paths == [fresh]


def test_scan_soak_events_integration(tmp_path: Path):
    rich = tmp_path / "logs" / "paper_rich" / "champion"
    rich.mkdir(parents=True)
    ledger = tmp_path / "logs" / "paper_status" / "ledger"
    ledger.mkdir(parents=True)

    (rich / "paper_signals_20260705.jsonl").write_text(
        json.dumps(
            {
                "event_time": "2026-07-05T12:00:00+00:00",
                "side": "long",
                "confidence": 0.7,
                "regime": {"regime": "bear_chop"},
            }
        )
        + "\n"
    )
    (ledger / "champion_open_positions.jsonl").write_text(
        json.dumps({"event": "open", "trade": {"side": "long", "regime": {"regime": "bear_chop"}}}) + "\n"
    )

    result = scan_soak_events(tmp_path, ledger_arm="champion", ledger_dir=ledger)

    assert result.signals_total == 1
    assert result.opens_total == 1
    assert result.signals_by_regime_side[("bear_chop", "long")] == 1