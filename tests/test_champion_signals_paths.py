"""Champion rich-signal path resolution."""

from __future__ import annotations

import json
from pathlib import Path

from trading_bot.champion_signals_paths import (
    expected_signals_path,
    load_champion_arm,
    resolve_signals_dir,
)


def test_resolve_signals_dir_prefers_arm_subdir(tmp_path: Path):
    arm = "champion_bc72h_progress_dynamic"
    (tmp_path / "logs/paper_rich" / arm).mkdir(parents=True)
    (tmp_path / "logs/paper_rich/champion").mkdir(parents=True)
    assert resolve_signals_dir(tmp_path, arm=arm).name == arm


def test_expected_signals_path_reads_arm_from_status(tmp_path: Path):
    arm = "champion_bc72h_progress_dynamic"
    status_dir = tmp_path / "logs/paper_status"
    status_dir.mkdir(parents=True)
    (tmp_path / "logs/paper_rich" / arm).mkdir(parents=True)
    (status_dir / "champion_status.json").write_text(
        json.dumps({"arm": arm}),
    )
    path = expected_signals_path(tmp_path, date_str="20260708")
    assert path.parent.name == arm
    assert path.name == "paper_signals_20260708.jsonl"
    assert load_champion_arm(tmp_path) == arm