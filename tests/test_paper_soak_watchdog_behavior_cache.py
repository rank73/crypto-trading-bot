"""Watchdog invalidates behavior audit cache on soak session change."""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load_watchdog():
    path = ROOT / "scripts" / "paper_soak_watchdog.py"
    spec = importlib.util.spec_from_file_location("paper_soak_watchdog", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sync_behavior_audit_session_clears_cache():
    wd = _load_watchdog()
    state = {
        "champion_behavior_audit_soak_started": "2026-07-03T00:00:00+00:00",
        "champion_behavior_audit_cache": {"promotion_ready": False},
        "champion_behavior_audit_at": "2026-07-03T12:00:00+00:00",
        "champion_behavior_alert_sig": "old",
        "champion_burn_in_behavior_blocked": True,
        "champion_burn_in_behavior_reason": ["signal_funnel"],
        "champion_promotion_ready": False,
    }
    data = {"soak_started_at": "2026-07-04T21:59:26+00:00"}
    wd._sync_behavior_audit_session(state, data)
    assert state["champion_behavior_audit_soak_started"] == data["soak_started_at"]
    assert "champion_behavior_audit_cache" not in state
    assert "champion_behavior_alert_sig" not in state
    assert "champion_burn_in_behavior_blocked" not in state
    assert "champion_promotion_ready" not in state