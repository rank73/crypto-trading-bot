"""Watchdog burn-in behavior gate — promotion_ready required for full pass."""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_watchdog():
    spec = importlib.util.spec_from_file_location(
        "paper_soak_watchdog",
        ROOT / "scripts" / "paper_soak_watchdog.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_burn_in_integrity_passes_before_promotion_ready():
    wd = _load_watchdog()
    now = datetime.now(timezone.utc)
    state = {
        "champion_burn_in_until": (now - timedelta(hours=1)).isoformat(),
    }

    def _fake_audit(_state, _now, *, force=False):
        return {
            "promotion_ready": False,
            "advisories": ["one_way_book", "symbol_side_stack"],
            "critical_failures": ["concentration"],
            "checks": {
                "concentration": {"pass": False, "open_count": 7, "flags": ["one_way_book"]},
                "signal_funnel": {"pass": True, "inflated_poll_counter": False},
                "ledger_mirror": {"pass": True, "drift": 0},
            },
        }

    wd._run_champion_behavior_audit = _fake_audit  # type: ignore

    assert wd._burn_in_complete(state, now) is True
    assert state.get("champion_burn_in_integrity_passed_at")
    assert not state.get("champion_burn_in_passed_at")
    assert state.get("champion_burn_in_behavior_blocked") is True


def test_burn_in_full_pass_when_promotion_ready():
    wd = _load_watchdog()
    now = datetime.now(timezone.utc)
    state = {
        "champion_burn_in_until": (now - timedelta(minutes=5)).isoformat(),
    }

    def _fake_audit(_state, _now, *, force=False):
        return {
            "promotion_ready": True,
            "advisories": [],
            "critical_failures": [],
            "checks": {
                "concentration": {"pass": True, "open_count": 1, "flags": []},
                "signal_funnel": {"pass": True},
                "ledger_mirror": {"pass": True, "drift": 0},
            },
        }

    wd._run_champion_behavior_audit = _fake_audit  # type: ignore

    assert wd._burn_in_complete(state, now) is True
    assert state.get("champion_burn_in_integrity_passed_at")
    assert state.get("champion_burn_in_passed_at")
    assert not state.get("champion_burn_in_behavior_blocked")


def test_ledger_mirror_drift_halts():
    wd = _load_watchdog()
    now = datetime.now(timezone.utc)
    state: dict = {}

    def _fake_audit(_state, _now, *, force=False, status_data=None):
        return {
            "promotion_ready": False,
            "advisories": [],
            "critical_failures": ["ledger_mirror"],
            "checks": {
                "concentration": {"pass": True},
                "signal_funnel": {"pass": True},
                "ledger_mirror": {
                    "pass": False,
                    "ledger_open_net": 7,
                    "status_open_count": 5,
                    "drift": 2,
                },
            },
        }

    wd._run_champion_behavior_audit = _fake_audit  # type: ignore

    halts, alerts = wd._check_champion_behavior({}, state, now)
    assert any("ledger mirror drift" in h for h in halts)