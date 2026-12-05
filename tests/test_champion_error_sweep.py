"""Champion incremental error sweep."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.champion_error_sweep import sweep_errors, sweep_sacred_errors


def test_sweep_logs_new_error_and_dedupes(tmp_path: Path):
    log_path = tmp_path / "champion_soak.log"
    status_path = tmp_path / "champion_status.json"
    error_log = tmp_path / "champion_errors.jsonl"

    status_path.write_text(
        json.dumps({"soak_started_at": "2026-07-02T20:40:02+00:00"})
    )
    log_path.write_text(
        "2026-07-02 20:41:00 - trading_bot.engine - ERROR - something broke\n"
        "2026-07-02 20:41:00 - trading_bot.engine - ERROR - something broke\n"
    )

    state: dict = {"champion_error_log_offset": 0}
    summary = sweep_errors(
        log_path=log_path,
        status_path=status_path,
        error_log_path=error_log,
        state=state,
        since_soak_start=True,
        append_events=False,
    )

    assert summary["new_errors"] == 1
    assert len(summary["records"]) == 1
    assert state["champion_error_log_offset"] == log_path.stat().st_size

    # Patch ERROR_LOG path by writing through summary records manually checked
    # Re-run with no new bytes — nothing new
    summary2 = sweep_errors(
        log_path=log_path,
        status_path=status_path,
        state=state,
        since_soak_start=True,
    )
    assert summary2["new_errors"] == 0
    assert summary2["new_warnings"] == 0


def test_sweep_skips_lines_before_soak_start(tmp_path: Path):
    log_path = tmp_path / "champion_soak.log"
    status_path = tmp_path / "champion_status.json"
    error_log = tmp_path / "champion_errors.jsonl"
    status_path.write_text(
        json.dumps({"soak_started_at": "2026-07-02T20:40:02+00:00"})
    )
    log_path.write_text(
        "2026-07-02 19:00:00 - trading_bot.engine - ERROR - old session\n"
        "2026-07-02 20:45:00 - trading_bot.engine - CRITICAL - DAILY LOSS CIRCUIT BREAKER\n"
    )

    state: dict = {"champion_error_log_offset": 0}
    summary = sweep_errors(
        log_path=log_path,
        status_path=status_path,
        error_log_path=error_log,
        state=state,
        since_soak_start=True,
        append_events=False,
    )

    assert summary["new_errors"] == 1
    assert summary["records"][0]["rule"] == "critical"


def test_sacred_sweep_logs_new_error_and_dedupes(tmp_path: Path):
    log_path = tmp_path / "sacred_soak.log"
    status_path = tmp_path / "sacred_status.json"
    error_log = tmp_path / "sacred_errors.jsonl"

    status_path.write_text(
        json.dumps({"soak_started_at": "2026-07-02T20:40:02+00:00"})
    )
    log_path.write_text(
        "2026-07-02 20:41:00 - trading_bot.engine - ERROR - sacred connector timeout\n"
        "2026-07-02 20:41:00 - trading_bot.engine - ERROR - sacred connector timeout\n"
    )

    state: dict = {"sacred_error_log_offset": 0}
    summary = sweep_sacred_errors(
        log_path=log_path,
        status_path=status_path,
        error_log_path=error_log,
        state=state,
        since_soak_start=True,
        append_events=False,
    )

    assert summary["new_errors"] == 1
    assert len(summary["records"]) == 1
    assert summary["records"][0]["source"] == "sacred_error_sweep"
    assert state["sacred_error_log_offset"] == log_path.stat().st_size

    summary2 = sweep_sacred_errors(
        log_path=log_path,
        status_path=status_path,
        state=state,
        since_soak_start=True,
    )
    assert summary2["new_errors"] == 0