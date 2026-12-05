"""Lookout Grafana API builders."""

from __future__ import annotations

import json
import os
from pathlib import Path

from trading_bot.lookout_grafana_api import (
    build_lookout_streams_rows,
    build_signals_recent_rows,
    build_watcher_status_rows,
    count_lookout_streams_alive,
    evaluate_signal_watcher_health,
    extract_lookout_metric_samples,
)


def test_build_signals_recent_rows_from_arm_subdir(tmp_path: Path):
    arm = "champion_bc72h_progress_dynamic"
    signals_dir = tmp_path / "logs/paper_rich" / arm
    signals_dir.mkdir(parents=True)
    status_dir = tmp_path / "logs/paper_status"
    status_dir.mkdir(parents=True)
    (status_dir / "champion_status.json").write_text(
        json.dumps(
            {
                "arm": arm,
                "soak_started_at": "2026-07-07T16:39:02+00:00",
            }
        )
    )
    path = signals_dir / "paper_signals_20260708.jsonl"
    path.write_text(
        json.dumps(
            {
                "event_time": "2026-07-08T13:30:11+00:00",
                "side": "long",
                "symbol": "BTC/USDT",
                "price": 61847.0,
                "confidence": 0.68,
                "regime": {"regime": "bear_trend"},
                "strategy_name": "Weighted_Vote",
            }
        )
        + "\n"
    )
    rows = build_signals_recent_rows(tmp_path, limit=10, since_soak=True)
    assert len(rows) == 1
    assert rows[0]["regime"] == "bear_trend"


def test_extract_lookout_metric_samples_includes_signals_recent(tmp_path: Path):
    samples = extract_lookout_metric_samples(
        tmp_path,
        arm="champion_test",
        config_path="cfg.yaml",
    )
    names = {s.name for s in samples}
    assert "champion_signal_watcher_signals_recent" in names


def _write_lookout_index(tmp_path: Path, streams: dict) -> None:
    lookout_dir = tmp_path / "logs/paper_status/lookout"
    lookout_dir.mkdir(parents=True)
    (lookout_dir / "index.json").write_text(
        json.dumps(
            {
                "updated_at": "2026-07-14T12:00:00+00:00",
                "instance": "Lookout",
                "streams": streams,
            }
        )
    )


def test_count_lookout_streams_alive_ignores_stale_index_flag(tmp_path: Path):
    _write_lookout_index(
        tmp_path,
        {
            "champion_status": {"pid": 999999, "alive": True},
            "sacred_status": {"pid": 999998, "alive": True},
        },
    )
    alive, total = count_lookout_streams_alive(tmp_path)
    assert alive == 0
    assert total == 2


def test_count_lookout_streams_alive_counts_live_pid(tmp_path: Path):
    _write_lookout_index(
        tmp_path,
        {
            "champion_status": {"pid": os.getpid(), "alive": True},
            "sacred_status": {"pid": 999998, "alive": True},
        },
    )
    alive, total = count_lookout_streams_alive(tmp_path)
    assert alive == 1
    assert total == 2


def test_build_lookout_streams_rows_verifies_pid(tmp_path: Path):
    _write_lookout_index(
        tmp_path,
        {
            "champion_status": {
                "pid": os.getpid(),
                "alive": True,
                "mode": "json_poll",
                "updated_at": "2026-07-14T12:00:00+00:00",
            },
            "sacred_status": {
                "pid": 999998,
                "alive": True,
                "mode": "json_poll",
                "updated_at": "2026-07-14T12:00:00+00:00",
            },
        },
    )
    rows = build_lookout_streams_rows(tmp_path)
    by_stream = {row["stream"]: row for row in rows}
    assert by_stream["champion_status"]["alive"] == 1
    assert by_stream["sacred_status"]["alive"] == 0


def test_watcher_health_reports_path_mismatch(tmp_path: Path):
    arm = "champion_bc72h_progress_dynamic"
    status_dir = tmp_path / "logs/paper_status"
    status_dir.mkdir(parents=True)
    (status_dir / "champion_status.json").write_text(json.dumps({"arm": arm}))
    (status_dir / "champion_signal_watcher.pid").write_text("999999\n")
    (status_dir / "champion_signal_watcher.meta.json").write_text(
        json.dumps(
            {
                "watched_file": str(
                    tmp_path / "logs/paper_rich/champion/paper_signals_20260704.jsonl"
                )
            }
        )
    )
    health = evaluate_signal_watcher_health(tmp_path)
    assert health["healthy"] is False
    assert any("watched_file_mismatch" in r for r in health["reasons"])
    rows = build_watcher_status_rows(tmp_path)
    assert rows[0]["healthy"] == 0