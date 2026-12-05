#!/usr/bin/env python3
"""Archive spoiled champion soak state and reset to fresh $10k session (no ledger restore)."""

from __future__ import annotations

import json
import os
import shutil
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.cache import reset_cache
from trading_bot.soak_persistence import OpenPositionsLedger, archive_arm_if_present

STATUS_DIR = ROOT / "logs/paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
CHAMPION_POSITIONS = ROOT / "data" / "persistence" / "champion_positions.json"
POSITIONS_FILE = ROOT / "data" / "persistence" / "positions.json"
WATCHDOG_STATE = STATUS_DIR / "watchdog_state.json"
SOAK_EVENTS = STATUS_DIR / "soak_events.jsonl"
PID_FILE = STATUS_DIR / "champion.pid"
CONFIG = "experiments/configs/paper_stoch_minimal_v1_testnet.yaml"


def _kill_champion() -> None:
    if not PID_FILE.exists():
        return
    try:
        pid = int(PID_FILE.read_text().strip())
    except ValueError:
        return
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(20):
            try:
                os.kill(pid, 0)
                time.sleep(0.5)
            except ProcessLookupError:
                break
        else:
            os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    PID_FILE.unlink(missing_ok=True)


def _close_open_ledger_rows() -> int:
    ledger = OpenPositionsLedger(arm="champion", ledger_dir=LEDGER_DIR, enabled=True)
    return ledger.close_all_opens(exit_reason="pre_restart_cleanup")


def _remove_champion_ledger_files() -> None:
    for pattern in (
        "champion_closed_trades.jsonl",
        "champion_ledger_summary.json",
        "champion_dedup_keys.json",
        "champion_ops_counters.json",
        "champion_open_positions.jsonl",
    ):
        path = LEDGER_DIR / pattern
        if path.exists():
            path.unlink()


def _reset_positions_json(archive_dir: Path) -> None:
    empty = json.dumps({"saved_at": time.time(), "positions": {}}, indent=2)
    POSITIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    for path in (POSITIONS_FILE, CHAMPION_POSITIONS):
        if path.exists():
            shutil.copy2(path, archive_dir / path.name)
        path.write_text(empty)


def _reset_watchdog_champion_session(now_iso: str) -> None:
    if not WATCHDOG_STATE.exists():
        return
    state = json.loads(WATCHDOG_STATE.read_text())
    state["champion_last_soak_started_at"] = now_iso
    state["champion_signals_at_session_start"] = 0
    state["champion_errors"] = {"loop": 0, "conn": 0, "ts": now_iso}
    state["champion_grace_until"] = now_iso
    state.pop("champion_pnl_source_drift_since", None)
    state.pop("champion_ledger_contamination_since", None)
    state.pop("champion_equity_drift_since", None)
    state.pop("champion_behavior_audit_cache", None)
    state.pop("champion_behavior_audit_at", None)
    state.pop("champion_behavior_audit_soak_started", None)
    state.pop("champion_behavior_alert_sig", None)
    state.pop("champion_promotion_ready", None)
    state.pop("champion_behavior_advisories", None)
    state.pop("champion_behavior_critical", None)
    state.pop("champion_burn_in_behavior_blocked", None)
    state.pop("champion_burn_in_behavior_reason", None)
    state.pop("champion_burn_in_behavior_event_at", None)
    WATCHDOG_STATE.write_text(json.dumps(state, indent=2))


def _log_event(now_iso: str, archive_dir: Path) -> None:
    SOAK_EVENTS.parent.mkdir(parents=True, exist_ok=True)
    event = {
        "ts": now_iso,
        "type": "champion_fresh_reset",
        "message": "Champion arm archived and reset to fresh $10k (spoiled ledger discarded)",
        "source": "reset_champion_soak_fresh",
        "archive": str(archive_dir),
    }
    with SOAK_EVENTS.open("a") as f:
        f.write(json.dumps(event) + "\n")


def main() -> int:
    _kill_champion()
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    closed_opens = _close_open_ledger_rows()
    if closed_opens:
        print(f"Closed {closed_opens} open ledger row(s) before archive")

    archive_dir = archive_arm_if_present(
        "champion", reason="fresh_reset_10k_discard_ledger", status_dir=STATUS_DIR
    )
    if archive_dir is None:
        archive_dir = (
            STATUS_DIR / "archive" / f"{now.strftime('%Y-%m-%dT%H%M%SZ')}_champion_fresh_reset_10k"
        )
        archive_dir.mkdir(parents=True, exist_ok=True)

    status_path = STATUS_DIR / "champion_status.json"
    if status_path.exists():
        shutil.copy2(status_path, archive_dir / status_path.name)
        status_path.unlink()

    ledger_archive = archive_dir / "ledger"
    ledger_archive.mkdir(exist_ok=True)
    for pattern in (
        "champion_closed_trades.jsonl",
        "champion_ledger_summary.json",
        "champion_dedup_keys.json",
        "champion_ops_counters.json",
        "champion_open_positions.jsonl",
    ):
        src = LEDGER_DIR / pattern
        if src.exists():
            shutil.copy2(src, ledger_archive / pattern)

    _remove_champion_ledger_files()
    _reset_positions_json(archive_dir)
    _reset_watchdog_champion_session(now_iso)
    reset_cache()
    try:
        from trading_bot.regime_service import reset_live_regime_service

        reset_live_regime_service()
    except Exception:
        pass
    try:
        from trading_bot.live_signal_filters import reset_live_filter_state

        reset_live_filter_state()
    except Exception:
        pass
    _log_event(now_iso, archive_dir)

    print(
        json.dumps(
            {
                "status": "champion_fresh_reset",
                "initial_balance": 10000,
                "config": CONFIG,
                "archive": str(archive_dir),
                "started_at": now_iso,
                "open_ledger_rows_closed": closed_opens,
                "note": "Ledger wiped — run scripts/run_soak_qualification.sh before starting soak",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())