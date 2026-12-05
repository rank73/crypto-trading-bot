"""Map paper soak status JSON snapshots to Prometheus metric samples."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from trading_bot.soak_event_scanner import (
    SoakEventScan,
    ledger_arm_from_status,
    open_positions_detail_from_ledger,
    scan_soak_events,
)


@dataclass(frozen=True)
class MetricSample:
    name: str
    labels: Dict[str, str]
    value: float
    metric_type: str = "gauge"


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _bool_gauge(value: Any) -> float:
    return 1.0 if bool(value) else 0.0


def parse_written_at_age_seconds(written_at: Optional[str], now: Optional[datetime] = None) -> Optional[float]:
    if not written_at:
        return None
    ts = datetime.fromisoformat(str(written_at).replace("Z", "+00:00"))
    ref = now or datetime.now(timezone.utc)
    return max(0.0, (ref - ts).total_seconds())


def _base_labels(status: Dict[str, Any], arm: Optional[str] = None) -> Dict[str, str]:
    labels: Dict[str, str] = {
        "arm": str(arm or status.get("arm") or "unknown"),
    }
    config_path = status.get("config_path")
    if config_path:
        labels["config_path"] = str(config_path)
    return labels


def extract_event_metric_samples(
    status: Dict[str, Any],
    event_scan: SoakEventScan,
    *,
    arm: Optional[str] = None,
    now: Optional[datetime] = None,
) -> List[MetricSample]:
    """Prometheus samples from jsonl signal/trade ledgers."""
    if not status:
        return []

    base = _base_labels(status, arm=arm)
    samples: List[MetricSample] = []
    ref = now or datetime.now(timezone.utc)

    def gauge(name: str, value: float, extra_labels: Optional[Dict[str, str]] = None) -> None:
        labels = dict(base)
        if extra_labels:
            labels.update(extra_labels)
        samples.append(MetricSample(name=name, labels=labels, value=value, metric_type="gauge"))

    for (regime, side), count in event_scan.signals_by_regime_side.items():
        gauge(
            "champion_signals_total",
            float(count),
            extra_labels={"regime": regime, "side": side},
        )
    gauge("champion_signals_jsonl_total", float(event_scan.signals_total))

    if event_scan.last_signal_unix > 0:
        gauge("champion_last_signal_unixtime", event_scan.last_signal_unix)
        gauge(
            "champion_last_signal_age_seconds",
            max(0.0, ref.timestamp() - event_scan.last_signal_unix),
        )
        gauge("champion_last_signal_confidence", event_scan.last_signal_confidence)
        if event_scan.last_signal_regime:
            gauge(
                "champion_last_signal_regime",
                1.0,
                extra_labels={"regime": event_scan.last_signal_regime},
            )
        if event_scan.last_signal_side:
            gauge(
                "champion_last_signal_side",
                1.0,
                extra_labels={"side": event_scan.last_signal_side},
            )

    for (regime, side), count in event_scan.opens_by_regime_side.items():
        gauge(
            "champion_positions_opened_total",
            float(count),
            extra_labels={"regime": regime, "side": side},
        )
    gauge("champion_positions_opened_jsonl_total", float(event_scan.opens_total))

    for (regime, exit_reason, side), count in event_scan.closes_by_regime_exit_side.items():
        gauge(
            "champion_trades_closed_total",
            float(count),
            extra_labels={"regime": regime, "exit_reason": exit_reason, "side": side},
        )
    gauge("champion_trades_closed_jsonl_total", float(event_scan.closes_total))
    gauge("champion_trades_realized_pnl_jsonl_total", event_scan.closed_pnl_total)

    for regime, pnl in event_scan.closed_pnl_by_regime.items():
        gauge(
            "champion_trades_realized_pnl_by_regime",
            float(pnl),
            extra_labels={"regime": regime},
        )

    return samples


def _resolve_ops_counters(
    status: Dict[str, Any],
    project_root: Optional[Path],
) -> Dict[str, Any]:
    """Merge embedded ops_counters with persisted ledger file (full cumulative fields)."""
    embedded = dict(status.get("ops_counters") or {})
    file_hint = embedded.get("file")
    candidates: List[Path] = []
    if file_hint and project_root is not None:
        candidates.append(project_root / str(file_hint))
    if project_root is not None:
        candidates.append(project_root / "logs/paper_status/ledger/champion_ops_counters.json")
    for path in candidates:
        if not path.exists():
            continue
        try:
            persisted = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if isinstance(persisted, dict):
            merged = dict(persisted)
            merged.update(embedded)
            return merged
    return embedded


def _emit_paper_reject_metrics(
    gauge,
    *,
    project_root: Path,
    status: Dict[str, Any],
    arm: str,
    now: datetime,
) -> None:
    """Scan paper_rejects_*.jsonl for decision-mining measurement gauges."""
    # Resolve arm directory under paper_rich
    arm_name = (
        str(status.get("arm") or arm or "champion_bc72h_progress_dynamic")
        .strip()
        or "champion_bc72h_progress_dynamic"
    )
    # Status arm may be champion_bc72h_progress_dynamic already
    reject_dir = project_root / "logs" / "paper_rich" / arm_name
    if not reject_dir.is_dir():
        # fallback historical arm name
        alt = project_root / "logs" / "paper_rich" / "champion_bc72h_progress_dynamic"
        reject_dir = alt if alt.is_dir() else reject_dir

    files = sorted(reject_dir.glob("paper_rejects_*.jsonl")) if reject_dir.is_dir() else []
    day = now.strftime("%Y%m%d")
    today_path = reject_dir / f"paper_rejects_{day}.jsonl" if reject_dir else None

    lines_total = 0
    lines_today = 0
    by_reason: Dict[str, int] = {}
    latest_mtime: Optional[float] = None

    for path in files:
        try:
            st = path.stat()
            mtime = st.st_mtime
            if latest_mtime is None or mtime > latest_mtime:
                latest_mtime = mtime
            with path.open() as f:
                for line in f:
                    if not line.strip():
                        continue
                    lines_total += 1
                    is_today = path.name == f"paper_rejects_{day}.jsonl"
                    if is_today:
                        lines_today += 1
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    reason = str(rec.get("reason") or "unknown")
                    if is_today:
                        by_reason[reason] = by_reason.get(reason, 0) + 1
        except OSError:
            continue

    # enabled if any file exists or today's path parent is champion rich dir
    enabled = 1.0 if files or (reject_dir.is_dir() and arm_name.startswith("champion")) else 0.0
    # Prefer explicit: config on disk has paper_reject_jsonl — still show file metrics
    if files:
        enabled = 1.0

    gauge("champion_paper_rejects_enabled", enabled)
    gauge("champion_paper_rejects_lines_total", float(lines_total))
    gauge("champion_paper_rejects_lines_today", float(lines_today))
    if latest_mtime is not None:
        age = max(0.0, now.timestamp() - latest_mtime)
        gauge("champion_paper_rejects_file_age_seconds", age)
    else:
        # No file yet after enable — use large age sentinel only if we claim enabled
        gauge("champion_paper_rejects_file_age_seconds", -1.0 if not files else 0.0)

    for reason, count in by_reason.items():
        gauge(
            "champion_paper_rejects_by_reason",
            float(count),
            extra_labels={"reason": reason},
        )


def extract_metric_samples(
    status: Dict[str, Any],
    *,
    arm: Optional[str] = None,
    now: Optional[datetime] = None,
    project_root: Optional[Path] = None,
    event_scan: Optional[SoakEventScan] = None,
) -> List[MetricSample]:
    """Extract Prometheus samples from one status snapshot."""
    if not status:
        return []

    base = _base_labels(status, arm=arm)
    metrics = status.get("metrics") or {}
    ops = _resolve_ops_counters(status, project_root)
    samples: List[MetricSample] = []

    def gauge(name: str, value: float, extra_labels: Optional[Dict[str, str]] = None) -> None:
        labels = dict(base)
        if extra_labels:
            labels.update(extra_labels)
        samples.append(MetricSample(name=name, labels=labels, value=value, metric_type="gauge"))

    age_s = parse_written_at_age_seconds(status.get("written_at"), now=now)
    if age_s is not None:
        gauge("champion_status_age_seconds", age_s)

    gauge("champion_equity", _safe_float(status.get("total_balance")))
    gauge("champion_drawdown_pct", _safe_float(status.get("drawdown_pct")))
    gauge("champion_open_positions", _safe_float(status.get("open_positions")))
    gauge("champion_closed_trades", _safe_float(status.get("closed_trades")))
    gauge("champion_unrealized_pnl", _safe_float(status.get("unrealized_pnl")))
    gauge("champion_realized_pnl", _safe_float(status.get("realized_pnl")))
    gauge("champion_equity_drift_usd", _safe_float(status.get("equity_drift_usd")))
    gauge("champion_iteration_count", _safe_float(status.get("iteration_count")))
    gauge("champion_deployed_entry_notional", _safe_float(status.get("deployed_entry_notional")))
    gauge("champion_max_open_position_age_hours", _safe_float(status.get("max_open_position_age_hours")))
    gauge("champion_kill_switch_active", _bool_gauge(status.get("kill_switch_active")))
    gauge("champion_daily_loss_triggered", _bool_gauge(status.get("daily_loss_triggered")))
    gauge("champion_ledger_status_drift", _bool_gauge(status.get("ledger_status_drift")))
    gauge("champion_process_up", 1.0 if status.get("process_pid") else 0.0)

    gauge("champion_enable_regime_selector", _bool_gauge(status.get("enable_regime_selector")))
    gauge("champion_max_hold_hours", _safe_float(status.get("max_hold_hours")))
    gauge(
        "champion_harness_execution_path",
        _bool_gauge(status.get("harness_execution_path")),
    )

    # --- Wave 1 post-fix observability (status fields from PR5/PR6) ---
    signal_identity = status.get("signal_identity")
    strategy_preset = status.get("strategy_preset")
    exit_counts = status.get("exit_reason_counts")
    wave1_ok = bool(signal_identity) and isinstance(exit_counts, dict)
    gauge("champion_wave1_live", 1.0 if wave1_ok else 0.0)
    if signal_identity:
        gauge(
            "champion_signal_identity_info",
            1.0,
            extra_labels={"signal_identity": str(signal_identity)},
        )
    if strategy_preset:
        gauge(
            "champion_strategy_preset_info",
            1.0,
            extra_labels={"strategy_preset": str(strategy_preset)},
        )
    if isinstance(exit_counts, dict):
        for reason, count in exit_counts.items():
            gauge(
                "champion_exit_reason_count",
                _safe_float(count),
                extra_labels={"exit_reason": str(reason)},
            )
        # Convenience scalars for trail-off sentinel + H1-like share
        gauge(
            "champion_exit_trailing_stop_count",
            _safe_float(exit_counts.get("trailing_stop")),
        )
        gauge(
            "champion_exit_stop_loss_count",
            _safe_float(exit_counts.get("stop_loss")),
        )
        gauge(
            "champion_exit_take_profit_count",
            _safe_float(exit_counts.get("take_profit")),
        )
        gauge(
            "champion_exit_max_hold_count",
            _safe_float(exit_counts.get("max_hold")),
        )
        gauge(
            "champion_exit_purge_count",
            _safe_float(exit_counts.get("stale_restored_purge")),
        )
    if status.get("exit_mix_canonical_share") is not None:
        gauge(
            "champion_exit_mix_canonical_share",
            _safe_float(status.get("exit_mix_canonical_share")),
        )
    # Edge-valid count (canonical exits only) — decision mining scoreboard helper
    if isinstance(exit_counts, dict) and exit_counts:
        edge_n = (
            int(exit_counts.get("take_profit") or 0)
            + int(exit_counts.get("stop_loss") or 0)
            + int(exit_counts.get("max_hold") or 0)
        )
        closed_n = int(_safe_float(status.get("closed_trades")))
        if closed_n <= 0:
            closed_n = sum(int(v or 0) for v in exit_counts.values())
        gauge("champion_exit_edge_valid_count", float(edge_n))
        gauge(
            "champion_exit_edge_valid_share",
            (float(edge_n) / float(closed_n)) if closed_n > 0 else 0.0,
        )

    # Trail-off config violations from soak_events.jsonl (Wave 1 PR5)
    if project_root is not None:
        events_path = project_root / "logs" / "paper_status" / "soak_events.jsonl"
        trail_viol = 0
        if events_path.exists():
            try:
                for line in events_path.read_text().splitlines():
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    et = str(rec.get("type") or rec.get("event_type") or "")
                    if et == "trailing_config_violation":
                        trail_viol += 1
            except OSError:
                pass
        gauge("champion_trailing_config_violations_total", float(trail_viol))

        # Decision mining: structured paper_rejects_*.jsonl (measurement only)
        _emit_paper_reject_metrics(
            gauge,
            project_root=project_root,
            status=status,
            arm=str(base.get("arm") or arm or ""),
            now=now or datetime.now(timezone.utc),
        )

    regime_holds = status.get("regime_max_hold_hours") or {}
    if isinstance(regime_holds, dict):
        for regime, hours in regime_holds.items():
            gauge(
                "champion_regime_max_hold_hours",
                _safe_float(hours),
                extra_labels={"regime": str(regime)},
            )

    selector_regime = status.get("selector_last_regime")
    if selector_regime:
        gauge(
            "champion_selector_last_regime",
            1.0,
            extra_labels={"regime": str(selector_regime)},
        )

    selector_weights = status.get("selector_active_weights") or {}
    if isinstance(selector_weights, dict):
        for strategy, weight in selector_weights.items():
            gauge(
                "champion_selector_strategy_weight",
                _safe_float(weight),
                extra_labels={"strategy": str(strategy)},
            )

    gauge("champion_session_signals_in", _safe_float(ops.get("session_signals_in")))
    gauge("champion_session_signals_batches", _safe_float(ops.get("session_signals_batches")))
    gauge("champion_session_closed_trades", _safe_float(ops.get("session_closed_trades")))
    gauge("champion_session_round_trips", _safe_float(ops.get("session_round_trips")))
    gauge(
        "champion_session_round_trips_trading",
        _safe_float(ops.get("session_round_trips_trading")),
    )
    gauge("champion_funding_paid_cumulative", _safe_float(status.get("funding_paid_cumulative")))
    gauge("champion_funding_paid_open", _safe_float(status.get("funding_paid_open")))

    regime_pnl = status.get("regime_pnl") or {}
    if isinstance(regime_pnl, dict):
        for regime, cell in regime_pnl.items():
            if not isinstance(cell, dict):
                continue
            gauge(
                "champion_regime_realized_pnl",
                _safe_float(cell.get("pnl")),
                extra_labels={"regime": str(regime)},
            )
            gauge(
                "champion_regime_closed_trades",
                _safe_float(cell.get("trades")),
                extra_labels={"regime": str(regime)},
            )

    funnel = metrics.get("signal_funnel") or {}

    def _session_or_ops(field: str) -> float:
        """Session counters from metrics; fall back to ops only when field absent."""
        if field in metrics and metrics.get(field) is not None:
            return _safe_float(metrics.get(field))
        return _safe_float(ops.get(field))

    session_fields = {
        "champion_signals_in": _session_or_ops("signals_in"),
        "champion_signals_batches": _session_or_ops("signals_batches"),
        "champion_entries_attempted": _session_or_ops("entries_attempted"),
        "champion_entries_opened": _session_or_ops("entries_opened"),
        "champion_exits_triggered": _session_or_ops("exits_triggered"),
        "champion_rejections_total": _session_or_ops("rejections_total"),
        "champion_rejections_risk": _session_or_ops("rejections_risk"),
        "champion_rejections_rate_limit": _session_or_ops("rejections_rate_limit"),
        "champion_rejections_max_concurrent": _session_or_ops("rejections_max_concurrent"),
        "champion_rejections_low_confidence": _session_or_ops("rejections_low_confidence"),
        "champion_rejections_duplicate_side": _session_or_ops("rejections_duplicate_side"),
        "champion_rejections_order_size": _session_or_ops("rejections_order_size"),
        "champion_rejections_other": _session_or_ops("rejections_other"),
        "champion_loop_errors": _session_or_ops("loop_errors"),
        "champion_connector_errors": _session_or_ops("connector_errors"),
        "champion_partial_fills": _session_or_ops("partial_fills"),
        "champion_slot_releases": _session_or_ops("slot_releases"),
        "champion_signals_unique_15m": _safe_float(
            metrics.get("signals_unique_15m", funnel.get("signals_unique_15m"))
        ),
    }
    for name, value in session_fields.items():
        gauge(name, value)

    cumulative_fields = {
        "champion_cumulative_signals_in": "signals_in",
        "champion_cumulative_signals_batches": "signals_batches",
        "champion_cumulative_entries_attempted": "entries_attempted",
        "champion_cumulative_entries_opened": "entries_opened",
        "champion_cumulative_exits_triggered": "exits_triggered",
        "champion_cumulative_rejections_total": "rejections_total",
        "champion_cumulative_rejections_duplicate_side": "rejections_duplicate_side",
        "champion_cumulative_rejections_other": "rejections_other",
        "champion_cumulative_slot_releases": "slot_releases",
    }
    for metric_name, ops_field in cumulative_fields.items():
        gauge(metric_name, _safe_float(ops.get(ops_field)))

    if funnel:
        gauge("champion_unique_to_entry_pct", _safe_float(funnel.get("unique_to_entry_pct")))
        gauge("champion_attempt_to_open_pct", _safe_float(funnel.get("attempt_to_open_pct")))
    if metrics.get("rejection_rate_pct") is not None:
        gauge("champion_rejection_rate_pct", _safe_float(metrics.get("rejection_rate_pct")))

    gauge("champion_fee_rate", _safe_float(metrics.get("fee_rate")))
    gauge("champion_break_even_move_pct", _safe_float(metrics.get("break_even_move_pct")))
    gauge("champion_last_cap_block_atr_pct", _safe_float(metrics.get("last_cap_block_atr_pct")))

    rejection_reasons = dict(metrics.get("rejection_reason_counts") or {})
    if not rejection_reasons:
        for reason, field in (
            ("duplicate_side", "rejections_duplicate_side"),
            ("risk", "rejections_risk"),
            ("rate_limit", "rejections_rate_limit"),
            ("max_concurrent", "rejections_max_concurrent"),
            ("low_confidence", "rejections_low_confidence"),
            ("order_size", "rejections_order_size"),
            ("other", "rejections_other"),
        ):
            count = metrics.get(field)
            if count:
                rejection_reasons[reason] = count
    if isinstance(rejection_reasons, dict):
        for reason, count in rejection_reasons.items():
            gauge(
                "champion_rejections_by_reason",
                _safe_float(count),
                extra_labels={"reason": str(reason)},
            )

    open_by_regime = status.get("open_by_regime") or {}
    if isinstance(open_by_regime, dict):
        for regime, count in open_by_regime.items():
            gauge(
                "champion_open_positions_by_regime",
                _safe_float(count),
                extra_labels={"regime": str(regime)},
            )

    ledger_arm = ledger_arm_from_status(str(base.get("arm") or arm or "champion"))
    ledger_dir = (project_root / "logs" / "paper_status" / "ledger") if project_root else None
    ledger_opens: Dict[str, Dict[str, Any]] = {}
    if ledger_dir is not None:
        ledger_opens = open_positions_detail_from_ledger(
            ledger_dir / f"{ledger_arm}_open_positions.jsonl"
        )

    for pos in status.get("open_positions_detail") or []:
        if not isinstance(pos, dict):
            continue
        position_id = str(pos.get("position_id") or "unknown")
        ledger_row = ledger_opens.get(position_id) or {}
        pos = {
            **pos,
            "stop_loss": pos.get("stop_loss") or ledger_row.get("stop_loss"),
            "take_profit": pos.get("take_profit") or ledger_row.get("take_profit"),
            "confidence": pos.get("confidence") if pos.get("confidence") is not None else ledger_row.get("confidence"),
            "strategy": pos.get("strategy") or ledger_row.get("strategy"),
        }
        pos_labels = {
            **base,
            "position_id": position_id,
            "symbol": str(pos.get("symbol") or "unknown"),
            "side": str(pos.get("side") or "unknown"),
            "regime": str(pos.get("regime") or "unknown"),
        }
        entry_px = _safe_float(pos.get("entry_price"))
        mark_px = _safe_float(pos.get("current_price"))
        sl_px = _safe_float(pos.get("stop_loss"))
        tp_px = _safe_float(pos.get("take_profit"))
        side = str(pos.get("side") or "unknown").lower()

        sl_dist_pct = 0.0
        tp_dist_pct = 0.0
        if mark_px > 0 and sl_px > 0:
            if side == "short":
                sl_dist_pct = max(0.0, (sl_px - mark_px) / mark_px * 100.0)
            else:
                sl_dist_pct = max(0.0, (mark_px - sl_px) / mark_px * 100.0)
        if mark_px > 0 and tp_px > 0:
            if side == "short":
                tp_dist_pct = max(0.0, (mark_px - tp_px) / mark_px * 100.0)
            else:
                tp_dist_pct = max(0.0, (tp_px - mark_px) / mark_px * 100.0)

        tp_closer = tp_dist_pct <= sl_dist_pct if (tp_dist_pct > 0 or sl_dist_pct > 0) else False
        nearest_exit = "take_profit" if tp_closer else "stop_loss"
        nearest_dist_pct = min(
            v for v in (sl_dist_pct, tp_dist_pct) if v > 0
        ) if (sl_dist_pct > 0 or tp_dist_pct > 0) else 0.0

        position_metrics = {
            "champion_position_age_hours": _safe_float(pos.get("age_hours")),
            "champion_position_hold_remaining_hours": _safe_float(pos.get("hold_hours_remaining")),
            "champion_position_unrealized_pnl": _safe_float(pos.get("unrealized_pnl")),
            "champion_position_entry_price": entry_px,
            "champion_position_mark_price": mark_px,
            "champion_position_size": _safe_float(pos.get("size")),
            "champion_position_deployed_notional": _safe_float(pos.get("deployed_notional")),
            "champion_position_stop_loss": sl_px,
            "champion_position_take_profit": tp_px,
            "champion_position_sl_distance_pct": sl_dist_pct,
            "champion_position_tp_distance_pct": tp_dist_pct,
            "champion_position_nearest_exit_distance_pct": nearest_dist_pct,
            "champion_position_confidence": _safe_float(pos.get("confidence")),
        }
        for metric_name, metric_value in position_metrics.items():
            labels = pos_labels
            if metric_name == "champion_position_nearest_exit_distance_pct":
                labels = {**pos_labels, "nearest_exit": nearest_exit}
            samples.append(
                MetricSample(
                    name=metric_name,
                    labels=labels,
                    value=metric_value,
                )
            )

    scan = event_scan
    if scan is None and project_root is not None:
        soak_arm = str(base.get("arm") or arm or "")
        ledger_arm = ledger_arm_from_status(soak_arm or "champion")
        scan = scan_soak_events(
            project_root,
            ledger_arm=ledger_arm,
            soak_arm=soak_arm or None,
        )
    if scan is not None:
        samples.extend(
            extract_event_metric_samples(status, scan, arm=arm, now=now)
        )

    return samples


# HELP text for ledger-derived absolute totals (gauges of file state, not process counters).
# A7-002: names ending in _total are often misread as Prometheus counters; they are
# absolute counts re-scanned from JSONL each scrape, so TYPE remains gauge.
_LEDGER_GAUGE_HELP: Dict[str, str] = {
    "champion_signals_total": (
        "Absolute signal count from jsonl scan by regime/side (gauge of ledger state; "
        "not a process counter — use last_over_time, not rate())"
    ),
    "champion_signals_jsonl_total": (
        "Absolute signal count from jsonl scan (ledger gauge, not process counter)"
    ),
    "champion_positions_opened_total": (
        "Absolute opens from jsonl scan (ledger gauge, not process counter)"
    ),
    "champion_positions_opened_jsonl_total": (
        "Absolute opens from jsonl scan (ledger gauge, not process counter)"
    ),
    "champion_trades_closed_total": (
        "Absolute closes from jsonl scan (ledger gauge, not process counter)"
    ),
    "champion_trades_closed_jsonl_total": (
        "Absolute closes from jsonl scan (ledger gauge, not process counter)"
    ),
    "champion_rejections_total": (
        "Session/ops rejection count snapshot (gauge; may reset on process restart)"
    ),
}


def format_prometheus_text(samples: Iterable[MetricSample]) -> str:
    """Render metric samples as Prometheus exposition format (stdlib fallback)."""
    grouped: Dict[Tuple[str, Tuple[Tuple[str, str], ...], str], List[float]] = {}
    for sample in samples:
        label_items = tuple(sorted(sample.labels.items()))
        key = (sample.name, label_items, sample.metric_type)
        grouped.setdefault(key, []).append(sample.value)

    lines: List[str] = []
    seen_type: set = set()
    for (name, label_items, metric_type), values in sorted(grouped.items()):
        if name not in seen_type:
            help_text = _LEDGER_GAUGE_HELP.get(name)
            if help_text:
                lines.append(f"# HELP {name} {help_text}")
            if metric_type == "gauge":
                lines.append(f"# TYPE {name} gauge")
            elif metric_type == "counter":
                lines.append(f"# TYPE {name} counter")
            else:
                lines.append(f"# TYPE {name} untyped")
            seen_type.add(name)
        if label_items:
            label_str = ",".join(f'{k}="{_escape_label(v)}"' for k, v in label_items)
            metric_id = f"{name}{{{label_str}}}"
        else:
            metric_id = name
        value = values[-1]
        lines.append(f"{metric_id} {value}")
    return "\n".join(lines) + "\n"


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def position_label_sets(samples: Iterable[MetricSample]) -> Set[Tuple[str, str]]:
    """Return (arm, position_id) pairs present in position metrics."""
    out: Set[Tuple[str, str]] = set()
    for sample in samples:
        if sample.name.startswith("champion_position_"):
            arm = sample.labels.get("arm", "unknown")
            position_id = sample.labels.get("position_id", "unknown")
            out.add((arm, position_id))
    return out