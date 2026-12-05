"""Tests for champion_signal_watcher_health.py (RC-L1)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import champion_signal_watcher_health as health


def _write_status(path: Path, *, pid: int) -> None:
    now = datetime.now(timezone.utc).isoformat()
    path.write_text(
        json.dumps(
            {
                "written_at": now,
                "process_pid": pid,
                "soak_started_at": "2026-07-02T20:40:02+00:00",
            }
        )
    )


def test_health_healthy_when_pid_meta_and_log_fresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pid = os.getpid()
    pidfile = tmp_path / "watcher.pid"
    metafile = tmp_path / "watcher.meta.json"
    human_log = tmp_path / "human.log"
    status_file = tmp_path / "champion_status.json"
    signals_dir = tmp_path / "signals"
    signals_dir.mkdir()
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    signals_file = signals_dir / f"paper_signals_{today}.jsonl"

    pidfile.write_text(str(pid))
    signals_file.write_text(
        json.dumps({"event_time": datetime.now(timezone.utc).isoformat(), "side": "long"})
        + "\n"
    )
    metafile.write_text(
        json.dumps({"pid": pid, "watched_file": str(signals_file), "last_line_ts": None})
    )
    human_log.write_text("fresh line\n")
    _write_status(status_file, pid=pid)

    monkeypatch.setattr(health, "PIDFILE", pidfile)
    monkeypatch.setattr(health, "META_PATH", metafile)
    monkeypatch.setattr(health, "HUMAN_LOG", human_log)
    monkeypatch.setattr(health, "CHAMPION_STATUS", status_file)
    monkeypatch.setattr(health, "_expected_signals_path", lambda: signals_file)

    result = health.check_health()
    assert result["healthy"] is True
    assert result["checks"]["watched_file_match"] is True


def test_health_unhealthy_on_watched_file_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pid = os.getpid()
    pidfile = tmp_path / "watcher.pid"
    metafile = tmp_path / "watcher.meta.json"
    human_log = tmp_path / "human.log"
    status_file = tmp_path / "champion_status.json"
    signals_dir = tmp_path / "signals"
    signals_dir.mkdir()
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    expected = signals_dir / f"paper_signals_{today}.jsonl"
    stale = signals_dir / "paper_signals_20260702.jsonl"

    pidfile.write_text(str(pid))
    expected.write_text("{}\n")
    stale.touch()
    metafile.write_text(json.dumps({"pid": pid, "watched_file": str(stale)}))
    human_log.write_text("stale\n")
    _write_status(status_file, pid=pid)

    monkeypatch.setattr(health, "PIDFILE", pidfile)
    monkeypatch.setattr(health, "META_PATH", metafile)
    monkeypatch.setattr(health, "HUMAN_LOG", human_log)
    monkeypatch.setattr(health, "CHAMPION_STATUS", status_file)
    monkeypatch.setattr(health, "_expected_signals_path", lambda: expected)

    result = health.check_health()
    assert result["healthy"] is False
    assert any("watched_file_mismatch" in r for r in result["reasons"])


def test_health_unhealthy_when_human_log_stale_with_recent_signals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pid = os.getpid()
    pidfile = tmp_path / "watcher.pid"
    metafile = tmp_path / "watcher.meta.json"
    human_log = tmp_path / "human.log"
    status_file = tmp_path / "champion_status.json"
    signals_dir = tmp_path / "signals"
    signals_dir.mkdir()
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    signals_file = signals_dir / f"paper_signals_{today}.jsonl"

    pidfile.write_text(str(pid))
    signals_file.write_text(
        json.dumps({"event_time": datetime.now(timezone.utc).isoformat(), "side": "short"})
        + "\n"
    )
    metafile.write_text(json.dumps({"pid": pid, "watched_file": str(signals_file)}))
    human_log.write_text("old output\n")
    old = datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp()
    os.utime(human_log, (old, old))
    _write_status(status_file, pid=pid)

    monkeypatch.setattr(health, "PIDFILE", pidfile)
    monkeypatch.setattr(health, "META_PATH", metafile)
    monkeypatch.setattr(health, "HUMAN_LOG", human_log)
    monkeypatch.setattr(health, "CHAMPION_STATUS", status_file)
    monkeypatch.setattr(health, "_expected_signals_path", lambda: signals_file)

    result = health.check_health()
    assert result["healthy"] is False
    assert any("human_log_stale" in r for r in result["reasons"])