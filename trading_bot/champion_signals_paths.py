"""Resolve champion rich-signal jsonl paths (arm-specific vs legacy)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


def load_champion_status(project_root: Path) -> Dict[str, Any]:
    path = project_root / "logs/paper_status/champion_status.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}


def load_champion_arm(project_root: Path) -> Optional[str]:
    status = load_champion_status(project_root)
    for key in ("arm", "paper_soak_arm", "PAPER_SOAK_ARM"):
        val = status.get(key)
        if val:
            return str(val).strip()
    return None


def resolve_signals_dir(project_root: Path, arm: Optional[str] = None) -> Path:
    """Prefer arm subdir when present; fall back to legacy logs/paper_rich/champion."""
    base = project_root / "logs/paper_rich"
    if arm is None:
        arm = load_champion_arm(project_root)
    if arm:
        arm_dir = base / arm
        if arm_dir.is_dir():
            return arm_dir
        return arm_dir
    legacy = base / "champion"
    return legacy


def expected_signals_path(
    project_root: Path,
    *,
    date_str: Optional[str] = None,
    arm: Optional[str] = None,
) -> Path:
    if date_str is None:
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    signals_dir = resolve_signals_dir(project_root, arm=arm)
    return signals_dir / f"paper_signals_{date_str}.jsonl"