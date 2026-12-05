"""Gate A tests for paper soak watchdog."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WATCHDOG = ROOT / "scripts" / "paper_soak_watchdog.py"
FIXTURE_DIR = ROOT / "logs" / "paper_status"


def _run_watchdog(*args: str) -> subprocess.CompletedProcess:
    base = ("--no-pid-check", "--no-log-check")
    return subprocess.run(
        [sys.executable, str(WATCHDOG), *base, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_dry_run_halt_stale():
    result = _run_watchdog("--dry-run-halt", "stale")
    assert result.returncode == 1
    assert "HALT" in result.stdout or "HALT" in result.stderr


def test_dry_run_halt_kill_switch():
    result = _run_watchdog("--dry-run-halt", "kill-switch")
    assert result.returncode == 1
    assert "kill-switch" in (result.stdout + result.stderr).lower()


def test_startup_grace_suppresses_stale_halt():
    now = datetime.now(timezone.utc).isoformat()
    fixture = FIXTURE_DIR / "grace_champion_status.json"
    fixture.write_text(
        json.dumps({
            "written_at": "2020-01-01T00:00:00+00:00",
            "soak_started_at": now,
            "arm": "champion",
            "market_data_interval_s": 60,
            "closed_trades": 0,
            "metrics": {"signals_in": 0, "signals_batches": 0},
            "kill_switch_active": False,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        })
    )
    result = _run_watchdog(
        "--champion-status",
        str(fixture),
        "--sacred-status",
        str(FIXTURE_DIR / "missing_sacred.json"),
        "--champion-only",
        "--startup-grace-seconds",
        "300",
    )
    assert result.returncode == 0
    assert "HALT" not in (result.stdout + result.stderr)
    assert "startup grace" in (result.stdout + result.stderr).lower()


def test_sacred_rejection_alert_suppressed(tmp_path):
    now = datetime.now(timezone.utc).isoformat()
    champ = tmp_path / "champion_status.json"
    sacred = tmp_path / "sacred_status.json"
    champ.write_text(
        json.dumps({
            "written_at": now,
            "soak_started_at": now,
            "arm": "champion",
            "market_data_interval_s": 60,
            "closed_trades": 1,
            "metrics": {
                "signals_in": 10,
                "signals_unique_15m": 10,
                "signals_batches": 5,
                "rejection_rate_pct": 10.0,
            },
            "kill_switch_active": False,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        })
    )
    sacred.write_text(
        json.dumps({
            "written_at": now,
            "soak_started_at": now,
            "arm": "sacred",
            "market_data_interval_s": 60,
            "closed_trades": 5,
            "metrics": {
                "signals_in": 1000,
                "signals_unique_15m": 1000,
                "signals_batches": 10,
                "rejection_rate_pct": 99.9,
            },
            "kill_switch_active": False,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        })
    )
    result = _run_watchdog(
        "--champion-status",
        str(champ),
        "--sacred-status",
        str(sacred),
        "--startup-grace-seconds",
        "0",
    )
    assert result.returncode == 0
    out = result.stdout + result.stderr
    assert "sacred rejection_rate" not in out.lower()


def test_champion_rejection_alert_requires_unique_sample(tmp_path, monkeypatch):
    """High rejection_rate with <5 unique signals must not ALERT."""
    import importlib.util

    wd_path = ROOT / "scripts" / "paper_soak_watchdog.py"
    spec = importlib.util.spec_from_file_location("paper_soak_watchdog", wd_path)
    wd = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(wd)

    state_path = tmp_path / "watchdog_state.json"
    monkeypatch.setattr(wd, "STATE_FILE", state_path)
    monkeypatch.setattr(wd, "EVENTS_FILE", tmp_path / "soak_events.jsonl")
    monkeypatch.setattr(wd, "DEFAULT_DIR", tmp_path)

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    champ = tmp_path / "champion_status.json"
    champ.write_text(
        json.dumps({
            "written_at": now_iso,
            "soak_started_at": now_iso,
            "arm": "champion",
            "market_data_interval_s": 60,
            "closed_trades": 0,
            "metrics": {
                "signals_in": 2,
                "signals_unique_15m": 2,
                "signals_batches": 50,
                "rejection_rate_pct": 99.0,
            },
            "kill_switch_active": False,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        })
    )
    code, halts, alerts = wd.evaluate(
        champion_path=champ,
        sacred_path=tmp_path / "missing_sacred.json",
        max_age_s=180,
        expect_running=False,
        champion_only=True,
        startup_grace_s=0,
        pid_dir=tmp_path,
        no_pid_check=True,
        no_log_check=True,
    )
    assert code == 0
    assert not any("rejection_rate" in a for a in alerts)


def test_champion_rejection_alert_fires_with_unique_sample(tmp_path, monkeypatch):
    """High economic rejection_rate with unique_15m >= 5 should ALERT."""
    import importlib.util

    wd_path = ROOT / "scripts" / "paper_soak_watchdog.py"
    spec = importlib.util.spec_from_file_location("paper_soak_watchdog", wd_path)
    wd = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(wd)

    state_path = tmp_path / "watchdog_state.json"
    monkeypatch.setattr(wd, "STATE_FILE", state_path)
    monkeypatch.setattr(wd, "EVENTS_FILE", tmp_path / "soak_events.jsonl")
    monkeypatch.setattr(wd, "DEFAULT_DIR", tmp_path)

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    champ = tmp_path / "champion_status.json"
    champ.write_text(
        json.dumps({
            "written_at": now_iso,
            "soak_started_at": now_iso,
            "arm": "champion",
            "market_data_interval_s": 60,
            "closed_trades": 0,
            "metrics": {
                "signals_in": 20,
                "signals_unique_15m": 20,
                "signals_batches": 5,
                "rejection_rate_pct": 80.0,
            },
            "kill_switch_active": False,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        })
    )
    code, halts, alerts = wd.evaluate(
        champion_path=champ,
        sacred_path=tmp_path / "missing_sacred.json",
        max_age_s=180,
        expect_running=False,
        champion_only=True,
        startup_grace_s=0,
        pid_dir=tmp_path,
        no_pid_check=True,
        no_log_check=True,
    )
    assert code == 0
    assert any("rejection_rate" in a for a in alerts)


def test_poll_inflation_requires_unique_sample(tmp_path, monkeypatch):
    """Poll inflation ALERT suppressed when unique_15m < 10; never says restart."""
    import importlib.util

    wd_path = ROOT / "scripts" / "paper_soak_watchdog.py"
    spec = importlib.util.spec_from_file_location("paper_soak_watchdog", wd_path)
    wd = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(wd)

    now = datetime.now(timezone.utc)
    state: dict = {}

    def _fake_audit(_state, _now, *, force=False, status_data=None):
        return {
            "promotion_ready": True,
            "advisories": [],
            "critical_failures": [],
            "checks": {
                "concentration": {"pass": True},
                "signal_funnel": {
                    "pass": False,
                    "inflated_poll_counter": True,
                    "poll_to_unique_ratio": 300.0,
                },
                "ledger_mirror": {"pass": True, "drift": 0},
            },
        }

    wd._run_champion_behavior_audit = _fake_audit  # type: ignore

    data_small = {
        "metrics": {
            "signals_in": 3,
            "signals_unique_15m": 3,
            "signals_batches": 900,
            "signal_funnel": {
                "signals_unique_15m": 3,
                "signals_poll_batches": 900,
            },
        }
    }
    _halts, alerts = wd._check_champion_behavior(data_small, state, now)
    assert not any("inflated" in a.lower() for a in alerts)

    data_large = {
        "metrics": {
            "signals_in": 12,
            "signals_unique_15m": 12,
            "signals_batches": 3600,
            "signal_funnel": {
                "signals_unique_15m": 12,
                "signals_poll_batches": 3600,
            },
        }
    }
    _halts2, alerts2 = wd._check_champion_behavior(data_large, state, now)
    inflated = [a for a in alerts2 if "inflated" in a.lower()]
    assert inflated, "expected ALERT once unique_15m >= 10"
    assert all("restart" not in a.lower() for a in inflated)


def test_champion_only_refreshes_sacred_errors(tmp_path, monkeypatch):
    import importlib.util

    wd_path = ROOT / "scripts" / "paper_soak_watchdog.py"
    spec = importlib.util.spec_from_file_location("paper_soak_watchdog", wd_path)
    wd = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(wd)

    state_path = tmp_path / "watchdog_state.json"
    monkeypatch.setattr(wd, "STATE_FILE", state_path)
    monkeypatch.setattr(wd, "EVENTS_FILE", tmp_path / "soak_events.jsonl")
    monkeypatch.setattr(wd, "DEFAULT_DIR", tmp_path)

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    champ = tmp_path / "champion_status.json"
    sacred = tmp_path / "sacred_status.json"
    champ.write_text(
        json.dumps({
            "written_at": now_iso,
            "soak_started_at": now_iso,
            "arm": "champion",
            "market_data_interval_s": 60,
            "closed_trades": 0,
            "metrics": {"signals_in": 0, "signals_batches": 0, "loop_errors": 0, "connector_errors": 0},
            "kill_switch_active": False,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        })
    )
    sacred.write_text(
        json.dumps({
            "written_at": now_iso,
            "soak_started_at": now_iso,
            "arm": "sacred",
            "market_data_interval_s": 60,
            "closed_trades": 0,
            "metrics": {"signals_in": 0, "signals_batches": 0, "loop_errors": 1, "connector_errors": 7},
            "kill_switch_active": False,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        })
    )
    state_path.write_text(
        json.dumps({"sacred_errors": {"loop": 0, "conn": 0, "ts": now_iso}})
    )

    code, halts, alerts = wd.evaluate(
        champion_path=champ,
        sacred_path=sacred,
        max_age_s=180,
        expect_running=False,
        champion_only=True,
        startup_grace_s=0,
        pid_dir=tmp_path,
        no_pid_check=True,
        no_log_check=True,
    )
    assert code == 0
    assert halts == []

    saved = json.loads(state_path.read_text())
    assert saved["sacred_errors"]["loop"] == 1
    assert saved["sacred_errors"]["conn"] == 7


def test_daily_report_on_fixtures(tmp_path):
    champ = tmp_path / "champion_status.json"
    sacred = tmp_path / "sacred_status.json"
    now = datetime.now(timezone.utc).isoformat()
    champ.write_text(
        json.dumps({
            "written_at": now,
            "closed_trades": 3,
            "open_positions": 1,
            "realized_pnl": 12.5,
            "total_balance": 10012.5,
            "drawdown_pct": 2.0,
            "kill_switch_active": False,
            "metrics": {"signals_in": 20, "rejection_rate_pct": 10.0},
            "regime_pnl": {"low_vol_ranging": {"trades": 2, "pnl": 10.0, "wins": 1, "win_rate_pct": 50.0}},
        })
    )
    sacred.write_text(
        json.dumps({
            "written_at": now,
            "closed_trades": 8,
            "realized_pnl": -5.0,
            "kill_switch_active": True,
            "metrics": {"rejection_rate_pct": 80.0},
        })
    )
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "paper_soak_daily.py"),
            "--out-dir",
            str(tmp_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert (tmp_path / f"soak_{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.json").exists()