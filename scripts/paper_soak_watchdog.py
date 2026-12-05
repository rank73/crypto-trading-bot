#!/usr/bin/env python3
"""Phase A soak watchdog — halt and alert rules for paper monitoring."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.soak_persistence import archive_status_snapshot  # noqa: E402

DEFAULT_DIR = ROOT / "logs" / "paper_status"
CHAMPION = DEFAULT_DIR / "champion_status.json"
SACRED = DEFAULT_DIR / "sacred_status.json"
CHAMPION_PID = DEFAULT_DIR / "champion.pid"
SACRED_PID = DEFAULT_DIR / "sacred.pid"
CHAMPION_LOG = DEFAULT_DIR / "champion_soak.log"
STATE_FILE = DEFAULT_DIR / "watchdog_state.json"
EVENTS_FILE = DEFAULT_DIR / "soak_events.jsonl"
WINDOW_H = 5.0 / 60.0
LOG_PATTERNS = [
    (
        "daily_loss_cb",
        re.compile(r"DAILY LOSS CIRCUIT BREAKER"),
        "HALT: daily loss circuit breaker in champion log",
    ),
    (
        "flatten_typeerror",
        re.compile(r"TypeError.*not iterable|NoneType.*not iterable"),
        "HALT: flatten TypeError in champion log",
    ),
]
RESTART_COOLDOWN_S = 600
BURN_IN_HOURS = 48.0
BEHAVIOR_AUDIT_INTERVAL_S = 3600.0
LEDGER_AUDIT_FAIL_HALT_CHECKS = frozenset(
    {
        "stale_entry_timestamps",
        "exit_price_plausibility",
        "replay_contamination",
        "ledger_pnl",
        "status_equity",
        "open_ledger_mirror",
    }
)


def _load_json(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def _parse_ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _append_event(event_type: str, message: str, extra: Optional[dict] = None) -> None:
    EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "type": event_type,
        "message": message,
        "source": "paper_soak_watchdog",
    }
    if extra:
        record.update(extra)
    with EVENTS_FILE.open("a") as f:
        f.write(json.dumps(record) + "\n")


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


def _in_startup_grace(data: dict, grace_s: int, now: datetime) -> bool:
    """True during first N seconds after soak_started_at (exclude startup false HALTs)."""
    if grace_s <= 0:
        return False
    started = data.get("soak_started_at")
    if not started:
        return False
    age_s = (now - _parse_ts(started)).total_seconds()
    return 0 <= age_s <= grace_s


def _track_startup_grace(
    arm: str,
    data: dict,
    state: dict,
    grace_s: int,
) -> None:
    started = data.get("soak_started_at")
    if not started or grace_s <= 0:
        return
    grace_until = _parse_ts(started).timestamp() + grace_s
    state[f"{arm}_grace_until"] = datetime.fromtimestamp(
        grace_until, tz=timezone.utc
    ).isoformat()


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _read_pidfile(path: Path) -> Optional[int]:
    if not path.exists():
        return None
    try:
        return int(path.read_text().strip())
    except (ValueError, OSError):
        return None


def _snapshot_fresh(data: dict, max_age_s: int, now: datetime) -> bool:
    written_at = data.get("written_at")
    if not written_at:
        return False
    interval = data.get("market_data_interval_s") or 60
    stale_limit = max(max_age_s, 3 * int(interval))
    age_s = (now - _parse_ts(written_at)).total_seconds()
    return age_s <= stale_limit


def _resolve_trade_counters(data: dict) -> Tuple[int, int, int, int]:
    """Return (session_closed, session_round_trips_trading, cumulative_signals, session_signals)."""
    metrics = data.get("metrics") or {}
    ledger = data.get("ledger") or {}
    ops = data.get("ops_counters") or {}
    # Prefer ledger even when value is 0 (``or`` would treat 0 as missing).
    if ledger.get("session_closed_trades") is not None:
        session_closed = int(ledger.get("session_closed_trades") or 0)
    else:
        session_closed = int(ops.get("session_closed_trades") or 0)

    session_round_trips_trading = int(
        data.get("session_round_trips_trading")
        or ops.get("session_round_trips_trading")
        or 0
    )
    cumulative_signals = int(
        ops.get("signals_in")
        or metrics.get("signals_in")
        or 0
    )
    session_signals = int(
        ops.get("session_signals_in")
        or metrics.get("signals_in")
        or 0
    )
    return session_closed, session_round_trips_trading, cumulative_signals, session_signals


def _check_pid_liveness(
    arm: str,
    data: Optional[dict],
    pid_path: Path,
    *,
    expect_running: bool,
    max_age_s: int,
    now: datetime,
    grace_s: int,
) -> Tuple[List[str], List[str], bool, bool]:
    """Returns halts, alerts, pid_alive, snapshot_fresh."""
    halts: List[str] = []
    alerts: List[str] = []
    if not expect_running:
        pid = _read_pidfile(pid_path)
        return halts, alerts, _pid_alive(pid) if pid else False, False

    pid = _read_pidfile(pid_path)
    if pid is None:
        if data is not None and _in_startup_grace(data, grace_s, now):
            alerts.append(f"ALERT: {arm} pidfile missing during startup grace")
            return halts, alerts, False, _snapshot_fresh(data, max_age_s, now)
        halts.append(f"HALT: expected {arm} pidfile missing ({pid_path.name})")
        return halts, alerts, False, bool(data and _snapshot_fresh(data, max_age_s, now))

    alive = _pid_alive(pid)
    fresh = bool(data and _snapshot_fresh(data, max_age_s, now))
    if alive:
        status_pid = (data or {}).get("process_pid")
        if status_pid is not None and int(status_pid) != pid:
            halts.append(
                f"HALT: {arm} PID mismatch status={status_pid} pidfile={pid}"
            )
        return halts, alerts, True, fresh

    if fresh:
        halts.append(
            f"HALT: zombie snapshot — {arm} PID {pid} dead but status fresh"
        )
    else:
        halts.append(f"HALT: {arm} process dead (pid={pid})")
    return halts, alerts, False, fresh


def _restart_allowed(state: dict, now: datetime) -> bool:
    until = state.get("champion_restart_cooldown_until")
    if not until:
        return True
    return now >= _parse_ts(until)


def _attempt_champion_restart(root: Path, state: dict, now: datetime) -> None:
    if not _restart_allowed(state, now):
        return
    state["champion_last_restart_attempt_at"] = now.isoformat()
    state["champion_restart_cooldown_until"] = datetime.fromtimestamp(
        now.timestamp() + RESTART_COOLDOWN_S, tz=timezone.utc
    ).isoformat()
    subprocess.run(
        ["bash", str(root / "scripts" / "launch_d1_soak.sh"), "--champion-only"],
        check=False,
        timeout=60,
        cwd=str(root),
    )
    _append_event(
        "champion_auto_restart",
        "watchdog triggered champion restart after unplanned death",
    )


def _read_log_tail(path: Path, offset: int) -> Tuple[str, int]:
    if not path.exists():
        return "", offset
    size = path.stat().st_size
    if size < offset:
        offset = 0
    with path.open("r", errors="replace") as f:
        f.seek(offset)
        text = f.read()
        return text, size


def _check_log_patterns(
    state: dict,
    *,
    pid_alive: bool,
    daily_loss_triggered: bool,
    now: datetime,
    log_path: Path = CHAMPION_LOG,
) -> List[str]:
    halts: List[str] = []
    offset = int(state.get("champion_log_offset") or 0)
    text, new_offset = _read_log_tail(log_path, offset)
    state["champion_log_offset"] = new_offset
    if not text:
        return halts

    for _key, pattern, message in LOG_PATTERNS:
        if pattern.search(text):
            halts.append(message)

    if re.search(r"TradeEngine stopped", text):
        state["champion_last_engine_stop_ts"] = now.isoformat()
        if not daily_loss_triggered and not pid_alive:
            halts.append("HALT: TradeEngine stopped without live process (champion)")
    return halts


def _in_burn_in(state: dict, now: datetime) -> bool:
    until = state.get("champion_burn_in_until")
    if not until:
        return False
    return now < _parse_ts(until)


def _burn_in_timer_elapsed(state: dict, now: datetime) -> bool:
    until = state.get("champion_burn_in_until")
    if not until:
        return True
    return now >= _parse_ts(until)


def _load_soak_behavior_audit_module():
    audit_path = ROOT / "scripts" / "soak_behavior_audit.py"
    spec = importlib.util.spec_from_file_location("soak_behavior_audit", audit_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {audit_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT
    mod.STATUS_DIR = DEFAULT_DIR
    mod.LEDGER_DIR = DEFAULT_DIR / "ledger"
    mod.AUDIT_DIR = DEFAULT_DIR / "audit"
    mod.SIGNALS_DIR = ROOT / "logs" / "paper_rich" / "champion"
    return mod


def _sync_behavior_audit_session(state: dict, data: Optional[dict]) -> None:
    """Invalidate cached behavior audit when champion soak session changes."""
    soak_started = (data or {}).get("soak_started_at")
    if not soak_started:
        return
    if state.get("champion_behavior_audit_soak_started") != soak_started:
        state.pop("champion_behavior_audit_cache", None)
        state.pop("champion_behavior_audit_at", None)
        state.pop("champion_behavior_alert_sig", None)
        state.pop("champion_promotion_ready", None)
        state.pop("champion_behavior_advisories", None)
        state.pop("champion_behavior_critical", None)
        state.pop("champion_burn_in_behavior_blocked", None)
        state.pop("champion_burn_in_behavior_reason", None)
        state.pop("champion_burn_in_behavior_event_at", None)
        state["champion_behavior_audit_soak_started"] = soak_started


def _run_champion_behavior_audit(
    state: dict,
    now: datetime,
    *,
    force: bool = False,
    status_data: Optional[dict] = None,
) -> dict:
    """Cached behavior audit (hourly) for promotion gate + Lookout alerts."""
    if status_data is not None:
        _sync_behavior_audit_session(state, status_data)
        force = force or state.get("champion_behavior_audit_cache") is None
    cached = state.get("champion_behavior_audit_cache")
    last_at = state.get("champion_behavior_audit_at")
    if not force and cached and last_at:
        age_s = (now - _parse_ts(last_at)).total_seconds()
        if age_s < BEHAVIOR_AUDIT_INTERVAL_S:
            return cached

    mod = _load_soak_behavior_audit_module()
    report = mod.audit_arm("champion")
    state["champion_behavior_audit_at"] = now.isoformat()
    state["champion_behavior_audit_cache"] = report
    state["champion_promotion_ready"] = bool(report.get("promotion_ready"))
    state["champion_behavior_advisories"] = list(report.get("advisories") or [])
    state["champion_behavior_critical"] = list(report.get("critical_failures") or [])
    return report


def _check_champion_behavior(
    data: dict,
    state: dict,
    now: datetime,
) -> Tuple[List[str], List[str]]:
    """
    Continuous behavior monitoring: concentration, funnel, ledger mirror.

    Alerts on concentration/advisories; HALT on ledger mirror drift (fail-closed).
    """
    halts: List[str] = []
    alerts: List[str] = []

    try:
        report = _run_champion_behavior_audit(state, now, status_data=data)
    except Exception as exc:
        alerts.append(f"ALERT: champion behavior audit failed: {exc}")
        return halts, alerts

    advisories = report.get("advisories") or []
    if advisories:
        summary = ", ".join(str(a) for a in advisories[:6])
        prev_key = "champion_behavior_alert_sig"
        sig = summary
        if state.get(prev_key) != sig:
            state[prev_key] = sig
            alerts.append(f"ALERT: champion behavior advisories — {summary}")

    conc = (report.get("checks") or {}).get("concentration") or {}
    if not conc.get("pass", True):
        flags = conc.get("flags") or []
        alerts.append(
            f"ALERT: champion book concentration "
            f"(open={conc.get('open_count')}, flags={flags})"
        )

    funnel = (report.get("checks") or {}).get("signal_funnel") or {}
    live_funnel = (data.get("metrics") or {}).get("signal_funnel") or {}
    live_unique = int(
        live_funnel.get("signals_unique_15m")
        or (data.get("metrics") or {}).get("signals_unique_15m")
        or (data.get("metrics") or {}).get("signals_in")
        or 0
    )
    live_batches = int(
        live_funnel.get("signals_poll_batches")
        or (data.get("metrics") or {}).get("signals_batches")
        or 0
    )
    # 15m primary with ~60s poll geometry naturally yields high poll/unique ratios.
    # Require a meaningful unique sample before ALERT; never prescribe restart.
    if (
        funnel.get("inflated_poll_counter")
        and live_unique >= 10
        and not (live_unique == 0 and live_batches == 0)
    ):
        alerts.append(
            "ALERT: champion signals_poll_batches inflated vs signals_unique_15m "
            f"(ratio={funnel.get('poll_to_unique_ratio')}, unique={live_unique}) "
            "— diagnostic only (15m/60s poll geometry often elevates this; no process action)"
        )


    mirror = (report.get("checks") or {}).get("ledger_mirror") or {}
    if not mirror.get("pass", True):
        drift = mirror.get("drift", 0)
        msg = (
            f"HALT: champion open ledger mirror drift "
            f"(ledger={mirror.get('ledger_open_net')} "
            f"status={mirror.get('status_open_count')}, drift={drift})"
        )
        halts.append(msg)
        if _in_burn_in(state, now):
            state["champion_burn_in_failed_at"] = now.isoformat()
            state["champion_burn_in_failure_reason"] = msg

    if not report.get("promotion_ready") and _burn_in_timer_elapsed(state, now):
        if not state.get("champion_burn_in_behavior_blocked"):
            state["champion_burn_in_behavior_blocked"] = True
            state["champion_burn_in_behavior_reason"] = advisories
        alerts.append(
            "ALERT: champion burn-in timer elapsed but promotion_ready=false "
            "(integrity may pass; strategy promotion blocked)"
        )

    return halts, alerts


def _maybe_finalize_burn_in_promotion(state: dict, now: datetime) -> None:
    """Full burn-in pass requires promotion_ready, not just uptime."""
    report = _run_champion_behavior_audit(state, now, force=True)
    promotion_ready = bool(report.get("promotion_ready"))
    state["champion_promotion_ready"] = promotion_ready
    advisories = list(report.get("advisories") or [])
    state["champion_behavior_advisories"] = advisories

    if promotion_ready and not state.get("champion_burn_in_passed_at"):
        state["champion_burn_in_passed_at"] = now.isoformat()
        state.pop("champion_burn_in_behavior_blocked", None)
        state.pop("champion_burn_in_behavior_reason", None)
        _append_event(
            "champion_burn_in_passed",
            "Champion burn-in: integrity + behavior promotion_ready",
            extra={"advisories": advisories},
        )
    elif not promotion_ready:
        state["champion_burn_in_behavior_blocked"] = True
        state["champion_burn_in_behavior_reason"] = advisories
        if not state.get("champion_burn_in_behavior_event_at"):
            state["champion_burn_in_behavior_event_at"] = now.isoformat()
            _append_event(
                "champion_burn_in_behavior_blocked",
                "Burn-in timer done; promotion_ready=false",
                extra={"advisories": advisories, "critical": report.get("critical_failures")},
            )


def _burn_in_complete(state: dict, now: datetime) -> bool:
    """
    Gate D uptime may resume after burn-in timer + zero integrity halts.

    champion_burn_in_passed_at (full pass) additionally requires promotion_ready.
    """
    if not _burn_in_timer_elapsed(state, now):
        return False
    if state.get("champion_burn_in_failed_at"):
        return False
    if not state.get("champion_burn_in_integrity_passed_at"):
        state["champion_burn_in_integrity_passed_at"] = now.isoformat()
        _append_event(
            "champion_burn_in_integrity_passed",
            "Champion 48h burn-in integrity window completed (zero HALTs)",
        )
    _maybe_finalize_burn_in_promotion(state, now)
    return True


def _record_effective_uptime(
    data: Optional[dict],
    state: dict,
    *,
    pid_alive: bool,
    snapshot_fresh: bool,
    now: datetime,
) -> None:
    curr_iter = int((data or {}).get("iteration_count") or 0)
    prev_iter = state.get("champion_last_iteration_count")
    iter_advanced = prev_iter is not None and curr_iter > int(prev_iter)
    first_sample = prev_iter is None and curr_iter > 0
    qualified = pid_alive and snapshot_fresh and (iter_advanced or first_sample)
    burn_in_active = _in_burn_in(state, now)
    gate_d_eligible = qualified and not burn_in_active and _burn_in_complete(state, now)

    state["effective_champion_windows_total"] = (
        int(state.get("effective_champion_windows_total") or 0) + 1
    )
    if qualified and burn_in_active:
        state["champion_burn_in_qualified_h"] = round(
            float(state.get("champion_burn_in_qualified_h") or 0) + WINDOW_H, 4
        )
        state["champion_burn_in_last_window_at"] = now.isoformat()
    if gate_d_eligible:
        state["effective_champion_uptime_h"] = round(
            float(state.get("effective_champion_uptime_h") or 0) + WINDOW_H, 4
        )
        state["effective_champion_windows_qualified"] = (
            int(state.get("effective_champion_windows_qualified") or 0) + 1
        )
        state["effective_champion_last_window_at"] = now.isoformat()
    state["champion_last_iteration_count"] = curr_iter


def _in_grace_from_state(arm: str, state: dict, now: datetime) -> bool:
    until = state.get(f"{arm}_grace_until")
    if not until:
        return False
    return now < _parse_ts(until)


def _check_staleness(
    data: Optional[dict],
    path: Path,
    max_age_s: int,
    *,
    grace_s: int = 0,
    now: Optional[datetime] = None,
) -> Tuple[List[str], List[str]]:
    halts: List[str] = []
    alerts: List[str] = []
    now = now or datetime.now(timezone.utc)
    if data is None:
        halts.append(f"HALT: status missing ({path})")
        return halts, alerts

    written_at = data.get("written_at")
    if not written_at:
        if _in_startup_grace(data, grace_s, now):
            alerts.append(f"ALERT: no written_at in {path.name} (startup grace)")
            return halts, alerts
        halts.append(f"HALT: no written_at in {path}")
        return halts, alerts

    age_s = (now - _parse_ts(written_at)).total_seconds()
    interval = data.get("market_data_interval_s") or 60
    stale_limit = max(max_age_s, 3 * int(interval))
    if age_s > stale_limit:
        if _in_startup_grace(data, grace_s, now):
            alerts.append(
                f"ALERT: stale snapshot {path.name} during startup grace "
                f"({age_s:.0f}s > {stale_limit}s)"
            )
            return halts, alerts
        halts.append(
            f"HALT: stale snapshot {path.name} ({age_s:.0f}s > {stale_limit}s)"
        )
    return halts, alerts


def _check_ledger_audit_on_close(
    arm: str,
    data: dict,
    state: dict,
    now: datetime,
) -> Tuple[List[str], List[str]]:
    """Run integrity audit when closed_trades increments (RC-8/RC-9 runtime gate)."""
    if arm != "champion":
        return [], []

    closed = int(data.get("closed_trades") or 0)
    baseline_key = f"{arm}_audit_closed_baseline"
    prev = int(state.get(baseline_key) or 0)
    if closed <= prev:
        return [], []

    state[baseline_key] = closed
    try:
        audit_path = ROOT / "scripts" / "audit_soak_integrity.py"
        spec = importlib.util.spec_from_file_location("audit_soak_integrity", audit_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {audit_path}")
        audit_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit_mod)

        report = audit_mod.audit_arm(
            arm,
            status_dir=DEFAULT_DIR,
            ledger_dir=DEFAULT_DIR / "ledger",
            pre_soak=False,
            soak_started_at=data.get("soak_started_at")
            or data.get("cumulative_soak_started_at"),
        )
    except Exception as exc:
        return [f"HALT: post-close ledger audit error: {exc}"], []

    failures = [
        name
        for name in report.get("failures") or []
        if name in LEDGER_AUDIT_FAIL_HALT_CHECKS
    ]
    if not failures:
        return [], []

    detail = json.dumps(
        {name: report.get("checks", {}).get(name) for name in failures},
        default=str,
    )[:500]
    msg = f"HALT: post-close ledger audit failed ({failures}): {detail}"
    if _in_burn_in(state, now):
        state["champion_burn_in_failed_at"] = now.isoformat()
        state["champion_burn_in_failure_reason"] = msg
    return [msg], []


def _sync_arm_error_counters(
    arm: str,
    data: dict,
    state: dict,
    now: datetime,
) -> Tuple[int, int, int, int, float]:
    """
    Refresh watchdog_state {arm}_errors from status metrics.

    Returns (loop_err, conn_err, d_loop, d_conn, hours_since_prev).
    """
    metrics = data.get("metrics") or {}
    loop_err = int(metrics.get("loop_errors") or 0)
    conn_err = int(metrics.get("connector_errors") or 0)
    err_key = f"{arm}_errors"
    prev = state.get(err_key, {"loop": 0, "conn": 0, "ts": now.isoformat()})
    prev_ts = _parse_ts(prev.get("ts", now.isoformat()))
    hours = max((now - prev_ts).total_seconds() / 3600, 1 / 60)
    d_loop = loop_err - int(prev.get("loop", 0))
    d_conn = conn_err - int(prev.get("conn", 0))
    state[err_key] = {"loop": loop_err, "conn": conn_err, "ts": now.isoformat()}
    return loop_err, conn_err, d_loop, d_conn, hours


def _check_arm_rules(
    arm: str,
    data: dict,
    state: dict,
    now: datetime,
) -> Tuple[List[str], List[str]]:
    halts: List[str] = []
    alerts: List[str] = []
    metrics = data.get("metrics") or {}

    if arm == "champion" and data.get("kill_switch_active"):
        halts.append(
            f"HALT: champion kill-switch active "
            f"(drawdown {data.get('drawdown_pct')}% >= {data.get('kill_switch_drawdown_limit_pct')}%)"
        )

    if arm == "champion" and data.get("daily_loss_triggered"):
        halts.append("HALT: champion daily-loss circuit breaker latched")

    if arm == "champion" and data.get("ledger_status_drift"):
        drift = data.get("ledger_status_drift_usd")
        alerts.append(
            f"ALERT: champion ledger/status PnL drift ${drift}"
        )

    if arm == "champion":
        pnl_drift = data.get("pnl_source_drift_usd")
        if pnl_drift is not None and abs(float(pnl_drift)) > 1.0:
            drift_key = f"{arm}_pnl_source_drift_since"
            if drift_key not in state:
                state[drift_key] = now.isoformat()
            else:
                drift_h = (now - _parse_ts(state[drift_key])).total_seconds() / 3600
                if drift_h >= 1.0:
                    halts.append(
                        f"HALT: champion harness/ledger PnL drift "
                        f"${pnl_drift} for {drift_h:.1f}h (>|$1| for >1h)"
                    )
        else:
            state.pop(f"{arm}_pnl_source_drift_since", None)

        equity_drift = data.get("equity_drift_usd")
        if equity_drift is not None and abs(float(equity_drift)) > 5.0:
            eq_key = f"{arm}_equity_drift_since"
            if eq_key not in state:
                state[eq_key] = now.isoformat()
            else:
                eq_h = (now - _parse_ts(state[eq_key])).total_seconds() / 3600
                if eq_h >= 0.25:
                    halts.append(
                        f"HALT: champion equity drift ${equity_drift} "
                        f"(total_balance vs initial+realized+unrealized) for {eq_h:.1f}h"
                    )
        else:
            state.pop(f"{arm}_equity_drift_since", None)

    session_closed, session_round_trips, cumulative_signals, session_signals = (
        _resolve_trade_counters(data)
    )
    session_exits = max(session_closed, session_round_trips)
    key = f"{arm}_no_trade_since"
    soak_started = data.get("soak_started_at")
    last_started_key = f"{arm}_last_soak_started_at"
    if soak_started and soak_started != state.get(last_started_key):
        state[last_started_key] = soak_started
        state[f"{arm}_signals_at_session_start"] = cumulative_signals
        state.pop(key, None)

    baseline = int(state.get(f"{arm}_signals_at_session_start", cumulative_signals))
    signal_delta = cumulative_signals - baseline
    activity = max(session_signals, signal_delta)
    if activity >= 10 and session_exits == 0:
        if key not in state:
            state[key] = now.isoformat()
        else:
            idle_h = (now - _parse_ts(state[key])).total_seconds() / 3600
            if idle_h >= 72:
                halts.append(
                    f"HALT: {arm} zero session exits for {idle_h:.1f}h "
                    f"(session_closed=0, session_round_trips_trading=0, "
                    f"signal_activity={activity})"
                )
    else:
        state.pop(key, None)

    _, _, d_loop, d_conn, hours = _sync_arm_error_counters(arm, data, state, now)
    if hours <= 1.1 and (d_loop + d_conn) > 5:
        halts.append(
            f"HALT: {arm} error burst ({d_loop} loop + {d_conn} connector in ~{hours:.1f}h)"
        )
    rej_rate = float(metrics.get("rejection_rate_pct") or 0)
    # Prefer unique 15m sample size; fall back to signals_in / batches.
    sig_unique = int(
        metrics.get("signals_unique_15m")
        or (metrics.get("signal_funnel") or {}).get("signals_unique_15m")
        or metrics.get("signals_in")
        or 0
    )
    # Sacred volume baseline intentionally rejects most signals; alert champion only.
    # Require a real unique-signal sample so poll-noise rates cannot false-ALERT.
    if arm == "champion" and sig_unique >= 5 and rej_rate > 50:
        alerts.append(f"ALERT: {arm} rejection_rate {rej_rate:.1f}% (>50%)")

    max_age = float(data.get("max_open_position_age_hours") or 0)
    open_by = data.get("open_by_regime") or {}
    if max_age > 48 and open_by.get("low_vol_ranging", 0) > 0:
        alerts.append(
            f"ALERT: {arm} low_vol open position age {max_age:.1f}h (>48h)"
        )

    if d_conn > 3 and hours <= 1.1:
        alerts.append(f"ALERT: {arm} connector_errors +{d_conn} in last hour")

    if arm == "sacred" and data.get("kill_switch_active"):
        alerts.append("ALERT: sacred kill-switch active (expected on volume arm)")

    if arm == "champion":
        h_audit, a_audit = _check_ledger_audit_on_close(arm, data, state, now)
        halts.extend(h_audit)
        alerts.extend(a_audit)
        if _in_burn_in(state, now):
            until = state.get("champion_burn_in_until")
            remaining_h = max(
                0.0, (_parse_ts(until) - now).total_seconds() / 3600.0
            ) if until else 0.0
            alerts.append(
                f"ALERT: champion burn-in active ({remaining_h:.1f}h remaining; "
                "Gate D uptime frozen)"
            )

    if arm == "champion" and data.get("enable_live_execution_model"):
        partials = int(metrics.get("partial_fills") or 0)
        prev_partials = int(state.get("champion_partial_fills", 0))
        if partials > prev_partials + 2:
            alerts.append(
                f"ALERT: champion partial_fill burst (+{partials - prev_partials} since last check)"
            )
        state["champion_partial_fills"] = partials

        reconcile_halts = _recent_event_halts("live_reconcile", hours=24.0, now=now)
        for msg in reconcile_halts:
            halts.append(f"HALT: {msg}")

        if data.get("open_positions", 0) > 0 and not data.get("execution_dry_run"):
            pending_key = "champion_open_orders_stale"
            if pending_key not in state:
                state[pending_key] = now.isoformat()
            else:
                stale_h = (now - _parse_ts(state[pending_key])).total_seconds() / 3600
                if stale_h >= 6:
                    alerts.append(
                        f"ALERT: champion live-model open positions {stale_h:.1f}h "
                        "(verify exchange brackets / reconcile)"
                    )
        else:
            state.pop("champion_open_orders_stale", None)

    return halts, alerts


def _recent_event_halts(
    event_type: str, *, hours: float, now: datetime
) -> List[str]:
    """Return HALT messages from soak_events.jsonl within the lookback window."""
    if not EVENTS_FILE.exists():
        return []
    cutoff = now.timestamp() - hours * 3600
    halts: List[str] = []
    try:
        lines = EVENTS_FILE.read_text().splitlines()[-200:]
    except OSError:
        return []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("event") != event_type:
            continue
        ts = _parse_ts(rec.get("ts") or rec.get("timestamp") or "")
        if ts.timestamp() < cutoff:
            continue
        extra = rec.get("extra") or {}
        for msg in extra.get("halts") or []:
            halts.append(str(msg))
        detail = str(rec.get("detail") or "")
        if "HALT" in detail.upper():
            halts.append(detail)
    return halts


def evaluate(
    *,
    champion_path: Path,
    sacred_path: Path,
    max_age_s: int,
    expect_running: bool,
    champion_only: bool,
    startup_grace_s: int = 300,
    pid_dir: Optional[Path] = None,
    no_pid_check: bool = False,
    no_log_check: bool = False,
    auto_restart_champion: bool = False,
) -> Tuple[int, List[str], List[str]]:
    now = datetime.now(timezone.utc)
    state = _load_state()
    all_halts: List[str] = []
    all_alerts: List[str] = []
    pid_dir = pid_dir or DEFAULT_DIR
    champion_pid_alive = False
    champion_data: Optional[dict] = None
    champion_fresh = False

    paths = [("champion", champion_path, pid_dir / "champion.pid")]
    if not champion_only:
        paths.append(("sacred", sacred_path, pid_dir / "sacred.pid"))

    for arm, path, pid_path in paths:
        data = _load_json(path)
        if arm == "champion":
            champion_data = data
        if data is None and expect_running:
            if _in_grace_from_state(arm, state, now):
                all_alerts.append(
                    f"ALERT: {path.name} missing during startup grace ({startup_grace_s}s)"
                )
            else:
                all_halts.append(f"HALT: expected running but {path.name} missing")
            if not no_pid_check and expect_running:
                h_pid, a_pid, alive, fresh = _check_pid_liveness(
                    arm,
                    data,
                    pid_path,
                    expect_running=expect_running,
                    max_age_s=max_age_s,
                    now=now,
                    grace_s=startup_grace_s,
                )
                all_halts.extend(h_pid)
                all_alerts.extend(a_pid)
                if arm == "champion":
                    champion_pid_alive = alive
                    champion_fresh = fresh
            continue
        if data is None:
            all_alerts.append(f"ALERT: {path.name} not present (not running?)")
            continue
        _track_startup_grace(arm, data, state, startup_grace_s)
        if not no_pid_check:
            h_pid, a_pid, alive, fresh = _check_pid_liveness(
                arm,
                data,
                pid_path,
                expect_running=expect_running,
                max_age_s=max_age_s,
                now=now,
                grace_s=startup_grace_s,
            )
            all_halts.extend(h_pid)
            all_alerts.extend(a_pid)
            if arm == "champion":
                champion_pid_alive = alive
                champion_fresh = fresh
        h, a = _check_staleness(
            data, path, max_age_s, grace_s=startup_grace_s, now=now
        )
        all_halts.extend(h)
        all_alerts.extend(a)
        if data is not None and not h:
            h2, a2 = _check_arm_rules(arm, data, state, now)
            all_halts.extend(h2)
            all_alerts.extend(a2)

    if not no_log_check and champion_data is not None:
        daily_loss = bool(champion_data.get("daily_loss_triggered"))
        log_halts = _check_log_patterns(
            state,
            pid_alive=champion_pid_alive,
            daily_loss_triggered=daily_loss,
            now=now,
        )
        all_halts.extend(log_halts)
        try:
            from scripts.champion_error_sweep import sweep_errors

            err_summary = sweep_errors(state=state)
            for rec in err_summary.get("records") or []:
                msg = rec.get("line") or ""
                severity = rec.get("severity") or "error"
                if severity == "warning":
                    all_alerts.append(f"ALERT: champion log — {msg[:200]}")
                else:
                    all_alerts.append(f"ALERT: champion log error — {msg[:200]}")
        except Exception as err:
            all_alerts.append(f"ALERT: champion error sweep failed: {err}")

    sacred_data = _load_json(sacred_path)
    if champion_only and sacred_data is not None:
        _sync_arm_error_counters("sacred", sacred_data, state, now)

    if not no_log_check:
        try:
            from scripts.champion_error_sweep import sweep_sacred_errors

            sacred_err_summary = sweep_sacred_errors(state=state)
            for rec in sacred_err_summary.get("records") or []:
                msg = rec.get("line") or ""
                severity = rec.get("severity") or "error"
                if severity == "warning":
                    all_alerts.append(f"ALERT: sacred log — {msg[:200]}")
                else:
                    all_alerts.append(f"ALERT: sacred log error — {msg[:200]}")
        except Exception as err:
            all_alerts.append(f"ALERT: sacred error sweep failed: {err}")

    if champion_data is not None:
        h_beh, a_beh = _check_champion_behavior(champion_data, state, now)
        all_halts.extend(h_beh)
        all_alerts.extend(a_beh)

    _record_effective_uptime(
        champion_data,
        state,
        pid_alive=champion_pid_alive,
        snapshot_fresh=champion_fresh,
        now=now,
    )

    champion_dead_halt = any(
        "process dead" in m or "zombie snapshot" in m for m in all_halts
    )
    if (
        auto_restart_champion
        and champion_dead_halt
        and champion_data is not None
        and not champion_data.get("kill_switch_active")
        and not champion_data.get("daily_loss_triggered")
        and not _in_burn_in(state, now)
    ):
        _attempt_champion_restart(ROOT, state, now)
        _append_event("champion_unplanned_death", "champion PID dead — auto-restart attempted")

    _save_state(state)

    if all_halts and _in_burn_in(state, now):
        state["champion_burn_in_failed_at"] = now.isoformat()
        state["champion_burn_in_failure_reason"] = all_halts[0]

    if all_halts:
        halt_reason = all_halts[0].replace("HALT: ", "")[:64]
        for arm_path in {champion_path, sacred_path}:
            archive_status_snapshot(
                arm_path,
                reason=f"watchdog_halt_{halt_reason}",
                archive_dir=DEFAULT_DIR / "archive",
            )
        for msg in all_halts:
            _append_event("halt", msg)
        return 1, all_halts, all_alerts
    for msg in all_alerts:
        _append_event("alert", msg)
    return 0, all_halts, all_alerts


def main() -> int:
    parser = argparse.ArgumentParser(description="Paper soak watchdog (Phase A)")
    parser.add_argument("--champion-status", default=str(CHAMPION))
    parser.add_argument("--sacred-status", default=str(SACRED))
    parser.add_argument("--max-age-seconds", type=int, default=180)
    parser.add_argument(
        "--expect-running",
        action="store_true",
        help="HALT if expected status files are missing",
    )
    parser.add_argument(
        "--champion-only",
        action="store_true",
        help="Only evaluate champion arm (single-terminal soak)",
    )
    parser.add_argument(
        "--startup-grace-seconds",
        type=int,
        default=300,
        help="Suppress stale/missing HALTs for N seconds after soak_started_at",
    )
    parser.add_argument("--pid-dir", default=str(DEFAULT_DIR))
    parser.add_argument(
        "--no-pid-check",
        action="store_true",
        help="Skip PID liveness checks (tests)",
    )
    parser.add_argument(
        "--no-log-check",
        action="store_true",
        help="Skip champion log pattern HALTs (tests)",
    )
    parser.add_argument(
        "--auto-restart-champion",
        action="store_true",
        help="Restart champion after unplanned death (not kill-switch/daily-loss)",
    )
    parser.add_argument(
        "--dry-run-halt",
        choices=[
            "stale",
            "kill-switch",
            "zero-trades",
            "error-burst",
            "pid-dead",
            "zombie",
        ],
        help="Inject halt condition for Gate A testing (uses champion fixture)",
    )
    args = parser.parse_args()

    if args.dry_run_halt:
        fixture = {
            "written_at": datetime.now(timezone.utc).isoformat(),
            "arm": "champion",
            "market_data_interval_s": 60,
            "closed_trades": 0,
            "metrics": {"signals_in": 10, "signals_batches": 5, "loop_errors": 0, "connector_errors": 0},
            "kill_switch_active": False,
            "drawdown_pct": 5.0,
            "kill_switch_drawdown_limit_pct": 20.0,
            "max_open_position_age_hours": 0,
            "open_by_regime": {},
        }
        state = _load_state()
        now = datetime.now(timezone.utc)
        if args.dry_run_halt == "stale":
            fixture["written_at"] = "2020-01-01T00:00:00+00:00"
            h, a = _check_staleness(fixture, CHAMPION, args.max_age_seconds)
            print("\n".join(h + a) or "no output")
            return 1 if h else 0
        if args.dry_run_halt == "kill-switch":
            fixture["kill_switch_active"] = True
            fixture["drawdown_pct"] = 21.0
        elif args.dry_run_halt == "zero-trades":
            state["champion_no_trade_since"] = "2020-01-01T00:00:00+00:00"
            _save_state(state)
        elif args.dry_run_halt == "error-burst":
            fixture["metrics"]["loop_errors"] = 10
            state["champion_errors"] = {"loop": 0, "conn": 0, "ts": now.isoformat()}
            _save_state(state)
        elif args.dry_run_halt == "pid-dead":
            h, a, _, _ = _check_pid_liveness(
                "champion",
                fixture,
                CHAMPION_PID,
                expect_running=True,
                max_age_s=args.max_age_seconds,
                now=now,
                grace_s=0,
            )
            _save_state(state)
            print("\n".join(h + a) or "OK")
            return 1 if h else 0
        elif args.dry_run_halt == "zombie":
            fixture["written_at"] = now.isoformat()
            h, a, _, _ = _check_pid_liveness(
                "champion",
                fixture,
                CHAMPION_PID,
                expect_running=True,
                max_age_s=args.max_age_seconds,
                now=now,
                grace_s=0,
            )
            _save_state(state)
            print("\n".join(h + a) or "OK")
            return 1 if h else 0
        h, a = _check_arm_rules("champion", fixture, state, now)
        _save_state(state)
        print("\n".join(h + a) or "OK")
        return 1 if h else 0

    code, halts, alerts = evaluate(
        champion_path=Path(args.champion_status),
        sacred_path=Path(args.sacred_status),
        max_age_s=args.max_age_seconds,
        expect_running=args.expect_running,
        champion_only=args.champion_only,
        startup_grace_s=args.startup_grace_seconds,
        pid_dir=Path(args.pid_dir),
        no_pid_check=args.no_pid_check,
        no_log_check=args.no_log_check,
        auto_restart_champion=args.auto_restart_champion,
    )

    for msg in halts:
        print(msg, file=sys.stderr)
    for msg in alerts:
        print(msg)

    if not halts and not alerts:
        champ = _load_json(Path(args.champion_status))
        if champ:
            print(
                f"OK: champion closed={champ.get('closed_trades')} "
                f"open={champ.get('open_positions')} "
                f"pnl=${champ.get('realized_pnl')}"
            )
        else:
            print("OK: no champion status file (soak not started)")
    return code


if __name__ == "__main__":
    sys.exit(main())