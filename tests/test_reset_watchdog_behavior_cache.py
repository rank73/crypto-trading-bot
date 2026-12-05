"""Fresh champion reset clears stale behavior-audit watchdog cache."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.reset_champion_soak_fresh import _reset_watchdog_champion_session


def test_reset_watchdog_clears_behavior_audit_cache(tmp_path, monkeypatch):
    import scripts.reset_champion_soak_fresh as reset_mod

    watchdog = tmp_path / "watchdog_state.json"
    watchdog.write_text(
        json.dumps(
            {
                "champion_behavior_audit_cache": {"promotion_ready": False},
                "champion_behavior_audit_at": "2026-07-01T00:00:00+00:00",
                "champion_behavior_alert_sig": "stale",
            }
        )
    )
    monkeypatch.setattr(reset_mod, "WATCHDOG_STATE", watchdog)

    _reset_watchdog_champion_session("2026-07-04T21:59:26+00:00")
    state = json.loads(watchdog.read_text())
    assert "champion_behavior_audit_cache" not in state
    assert "champion_behavior_alert_sig" not in state
    assert state["champion_last_soak_started_at"] == "2026-07-04T21:59:26+00:00"