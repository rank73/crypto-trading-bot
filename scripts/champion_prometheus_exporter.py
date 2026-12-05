#!/usr/bin/env python3
"""Sidecar Prometheus exporter — reads soak status JSON, exposes /metrics."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.soak_event_scanner import ledger_arm_from_status  # noqa: E402
from trading_bot.lookout_grafana_api import (  # noqa: E402
    build_inconsistencies_recent_rows,
    build_lookout_streams_rows,
    build_signals_recent_rows,
    build_watcher_status_rows,
    extract_lookout_metric_samples,
)
from trading_bot.soak_grafana_api import (  # noqa: E402
    RegimeFlipTracker,
    build_annotations,
    build_closed_trades_rows,
    build_open_book_rows,
    parse_annotation_window,
)
from trading_bot.soak_prometheus import (  # noqa: E402
    MetricSample,
    extract_metric_samples,
    format_prometheus_text,
    position_label_sets,
)

logger = logging.getLogger(__name__)

DEFAULT_STATUS_DIR = ROOT / "logs" / "paper_status"
DEFAULT_CHAMPION = DEFAULT_STATUS_DIR / "champion_status.json"
DEFAULT_SACRED = DEFAULT_STATUS_DIR / "sacred_status.json"
DEFAULT_PORT = 9101
DEFAULT_POLL_S = 15.0

try:
    from prometheus_client import CollectorRegistry, Gauge, generate_latest, start_http_server

    HAS_PROMETHEUS_CLIENT = True
except ImportError:  # pragma: no cover - exercised when dependency missing
    HAS_PROMETHEUS_CLIENT = False
    CollectorRegistry = None  # type: ignore[misc, assignment]
    Gauge = None  # type: ignore[misc, assignment]
    generate_latest = None  # type: ignore[misc, assignment]
    start_http_server = None  # type: ignore[misc, assignment]


class _PrometheusState:
    """Mutable registry backed by prometheus_client gauges."""

    _SINGLE_GAUGES = (
        "champion_status_age_seconds",
        "champion_equity",
        "champion_drawdown_pct",
        "champion_open_positions",
        "champion_closed_trades",
        "champion_unrealized_pnl",
        "champion_realized_pnl",
        "champion_equity_drift_usd",
        "champion_iteration_count",
        "champion_deployed_entry_notional",
        "champion_max_open_position_age_hours",
        "champion_kill_switch_active",
        "champion_daily_loss_triggered",
        "champion_ledger_status_drift",
        "champion_process_up",
        "champion_enable_regime_selector",
        "champion_max_hold_hours",
        "champion_signals_in",
        "champion_signals_batches",
        "champion_entries_attempted",
        "champion_entries_opened",
        "champion_exits_triggered",
        "champion_rejections_total",
        "champion_rejections_risk",
        "champion_rejections_rate_limit",
        "champion_rejections_max_concurrent",
        "champion_rejections_low_confidence",
        "champion_rejections_duplicate_side",
        "champion_rejections_order_size",
        "champion_rejections_other",
        "champion_loop_errors",
        "champion_connector_errors",
        "champion_partial_fills",
        "champion_signals_unique_15m",
        "champion_unique_to_entry_pct",
        "champion_attempt_to_open_pct",
        "champion_rejection_rate_pct",
        "champion_signals_jsonl_total",
        "champion_last_signal_unixtime",
        "champion_last_signal_age_seconds",
        "champion_last_signal_confidence",
        "champion_positions_opened_jsonl_total",
        "champion_trades_closed_jsonl_total",
        "champion_trades_realized_pnl_jsonl_total",
        "champion_session_signals_in",
        "champion_session_signals_batches",
        "champion_session_closed_trades",
        "champion_session_round_trips",
        "champion_session_round_trips_trading",
        "champion_funding_paid_cumulative",
        "champion_funding_paid_open",
        "champion_fee_rate",
        "champion_break_even_move_pct",
        "champion_last_cap_block_atr_pct",
        "champion_slot_releases",
        "champion_signal_watcher_healthy",
        "champion_signal_watcher_signals_recent",
        "champion_signal_watcher_last_signal_age_seconds",
        "champion_cumulative_signals_in",
        "champion_cumulative_signals_batches",
        "champion_cumulative_entries_attempted",
        "champion_cumulative_entries_opened",
        "champion_cumulative_exits_triggered",
        "champion_cumulative_rejections_total",
        "champion_cumulative_rejections_duplicate_side",
        "champion_cumulative_rejections_other",
        "champion_cumulative_slot_releases",
        "lookout_streams_alive",
        "lookout_streams_total",
        # Wave 1 post-fix
        "champion_wave1_live",
        "champion_harness_execution_path",
        "champion_exit_mix_canonical_share",
        "champion_exit_edge_valid_count",
        "champion_exit_edge_valid_share",
        "champion_exit_trailing_stop_count",
        "champion_exit_stop_loss_count",
        "champion_exit_take_profit_count",
        "champion_exit_max_hold_count",
        "champion_exit_purge_count",
        "champion_trailing_config_violations_total",
        # Decision mining measurement (paper_rejects jsonl + edge-valid)
        "champion_paper_rejects_enabled",
        "champion_paper_rejects_lines_total",
        "champion_paper_rejects_lines_today",
        "champion_paper_rejects_file_age_seconds",
    )

    _REASON_GAUGES = (
        "champion_rejections_by_reason",
        "champion_paper_rejects_by_reason",
    )

    _EXIT_REASON_COUNT_GAUGES = ("champion_exit_reason_count",)

    _SIGNAL_IDENTITY_GAUGES = ("champion_signal_identity_info",)

    _STRATEGY_PRESET_GAUGES = ("champion_strategy_preset_info",)

    _BASE_LABEL_GAUGES = (
        "champion_regime_max_hold_hours",
        "champion_open_positions_by_regime",
        "champion_selector_last_regime",
        "champion_regime_realized_pnl",
        "champion_regime_closed_trades",
        "champion_trades_realized_pnl_by_regime",
        "champion_last_signal_regime",
    )

    _REGIME_SIDE_GAUGES = (
        "champion_signals_total",
        "champion_positions_opened_total",
    )

    _TRADE_CLOSE_GAUGES = ("champion_trades_closed_total",)

    _STRATEGY_GAUGES = ("champion_selector_strategy_weight",)

    _SIDE_GAUGES = ("champion_last_signal_side",)

    _POSITION_GAUGES = (
        "champion_position_age_hours",
        "champion_position_hold_remaining_hours",
        "champion_position_unrealized_pnl",
        "champion_position_entry_price",
        "champion_position_mark_price",
        "champion_position_size",
        "champion_position_deployed_notional",
        "champion_position_stop_loss",
        "champion_position_take_profit",
        "champion_position_sl_distance_pct",
        "champion_position_tp_distance_pct",
        "champion_position_confidence",
    )

    _NEAREST_EXIT_GAUGES = ("champion_position_nearest_exit_distance_pct",)

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self._gauges: Dict[str, Gauge] = {}
        self._known_position_labels: Dict[Tuple[str, str], Tuple[str, ...]] = {}
        self._known_sample_labels: Dict[str, Set[Tuple[str, ...]]] = {}
        self._known_selector_regimes: Dict[str, str] = {}
        self._known_one_hot: Dict[str, Dict[str, str]] = {}
        self._init_gauges()

    def _init_gauges(self) -> None:
        for name in self._SINGLE_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path"],
                registry=self.registry,
            )
        for name in self._BASE_LABEL_GAUGES:
            extra = "regime"
            if name == "champion_selector_last_regime":
                self._gauges[name] = Gauge(
                    name,
                    f"Paper soak metric {name}",
                    ["arm", "config_path", "regime"],
                    registry=self.registry,
                )
            else:
                self._gauges[name] = Gauge(
                    name,
                    f"Paper soak metric {name}",
                    ["arm", "config_path", extra],
                    registry=self.registry,
                )
        for name in self._REGIME_SIDE_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "regime", "side"],
                registry=self.registry,
            )
        for name in self._TRADE_CLOSE_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "regime", "exit_reason", "side"],
                registry=self.registry,
            )
        for name in self._STRATEGY_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "strategy"],
                registry=self.registry,
            )
        for name in self._SIDE_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "side"],
                registry=self.registry,
            )
        for name in self._REASON_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "reason"],
                registry=self.registry,
            )
        for name in self._EXIT_REASON_COUNT_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "exit_reason"],
                registry=self.registry,
            )
        for name in self._SIGNAL_IDENTITY_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "signal_identity"],
                registry=self.registry,
            )
        for name in self._STRATEGY_PRESET_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "strategy_preset"],
                registry=self.registry,
            )
        for name in self._POSITION_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                ["arm", "config_path", "position_id", "symbol", "side", "regime"],
                registry=self.registry,
            )
        for name in self._NEAREST_EXIT_GAUGES:
            self._gauges[name] = Gauge(
                name,
                f"Paper soak metric {name}",
                [
                    "arm",
                    "config_path",
                    "position_id",
                    "symbol",
                    "side",
                    "regime",
                    "nearest_exit",
                ],
                registry=self.registry,
            )

    def _label_tuple(self, metric_name: str, labels: Dict[str, str]) -> Tuple[str, ...]:
        arm = labels.get("arm", "unknown")
        config_path = labels.get("config_path", "")
        if metric_name in self._SINGLE_GAUGES:
            return (arm, config_path)
        if metric_name in self._BASE_LABEL_GAUGES:
            return (arm, config_path, labels.get("regime", "unknown"))
        if metric_name in self._REGIME_SIDE_GAUGES:
            return (
                arm,
                config_path,
                labels.get("regime", "unknown"),
                labels.get("side", "unknown"),
            )
        if metric_name in self._TRADE_CLOSE_GAUGES:
            return (
                arm,
                config_path,
                labels.get("regime", "unknown"),
                labels.get("exit_reason", "unknown"),
                labels.get("side", "unknown"),
            )
        if metric_name in self._STRATEGY_GAUGES:
            return (arm, config_path, labels.get("strategy", "unknown"))
        if metric_name in self._SIDE_GAUGES:
            return (arm, config_path, labels.get("side", "unknown"))
        if metric_name in self._REASON_GAUGES:
            return (arm, config_path, labels.get("reason", "unknown"))
        if metric_name in self._EXIT_REASON_COUNT_GAUGES:
            return (arm, config_path, labels.get("exit_reason", "unknown"))
        if metric_name in self._SIGNAL_IDENTITY_GAUGES:
            return (arm, config_path, labels.get("signal_identity", "unknown"))
        if metric_name in self._STRATEGY_PRESET_GAUGES:
            return (arm, config_path, labels.get("strategy_preset", "unknown"))
        if metric_name in self._POSITION_GAUGES:
            return (
                arm,
                config_path,
                labels.get("position_id", "unknown"),
                labels.get("symbol", "unknown"),
                labels.get("side", "unknown"),
                labels.get("regime", "unknown"),
            )
        if metric_name in self._NEAREST_EXIT_GAUGES:
            return (
                arm,
                config_path,
                labels.get("position_id", "unknown"),
                labels.get("symbol", "unknown"),
                labels.get("side", "unknown"),
                labels.get("regime", "unknown"),
                labels.get("nearest_exit", "unknown"),
            )
        return (arm, config_path)

    def _prune_stale_labels(self, current_by_metric: Dict[str, Set[Tuple[str, ...]]]) -> None:
        for metric_name, known in list(self._known_sample_labels.items()):
            gauge = self._gauges.get(metric_name)
            if gauge is None:
                continue
            for stale in known - current_by_metric.get(metric_name, set()):
                try:
                    gauge.remove(*stale)
                except KeyError:
                    pass
        self._known_sample_labels = current_by_metric

    def _clear_one_hot(self, metric_name: str, arm: str, config_path: str, label_key: str, label_val: str) -> None:
        store = self._known_one_hot.setdefault(metric_name, {})
        prev = store.get(arm)
        if prev and prev != label_val:
            gauge = self._gauges.get(metric_name)
            if gauge is not None:
                try:
                    if metric_name in self._SIDE_GAUGES:
                        gauge.labels(arm=arm, config_path=config_path, side=prev).set(0)
                    else:
                        gauge.labels(arm=arm, config_path=config_path, regime=prev).set(0)
                except Exception:
                    pass
        store[arm] = label_val

    def _clear_one_hot_label(
        self,
        metric_name: str,
        arm: str,
        config_path: str,
        label_key: str,
        label_val: str,
    ) -> None:
        """Zero previous one-hot label value for signal_identity / strategy_preset."""
        store = self._known_one_hot.setdefault(metric_name, {})
        prev = store.get(arm)
        if prev and prev != label_val:
            gauge = self._gauges.get(metric_name)
            if gauge is not None:
                try:
                    gauge.labels(**{"arm": arm, "config_path": config_path, label_key: prev}).set(0)
                except Exception:
                    pass
        store[arm] = label_val

    def update(self, samples: List[MetricSample]) -> None:
        current_by_metric: Dict[str, Set[Tuple[str, ...]]] = {}
        current_positions = position_label_sets(samples)
        stale_positions = set(self._known_position_labels) - current_positions
        for key in stale_positions:
            label_tuple = self._known_position_labels.pop(key, None)
            if not label_tuple:
                continue
            for name in self._POSITION_GAUGES:
                try:
                    self._gauges[name].remove(*label_tuple)
                except KeyError:
                    pass
            for name in self._NEAREST_EXIT_GAUGES:
                for exit_kind in ("take_profit", "stop_loss"):
                    try:
                        self._gauges[name].remove(*label_tuple, exit_kind)
                    except KeyError:
                        pass

        for sample in samples:
            gauge = self._gauges.get(sample.name)
            if gauge is None:
                continue
            labels = sample.labels
            label_tuple = self._label_tuple(sample.name, labels)
            current_by_metric.setdefault(sample.name, set()).add(label_tuple)
            arm = labels.get("arm", "unknown")
            config_path = labels.get("config_path", "")
            if sample.name in self._SINGLE_GAUGES:
                gauge.labels(arm=arm, config_path=config_path).set(sample.value)
            elif sample.name in self._BASE_LABEL_GAUGES:
                regime = labels.get("regime", "unknown")
                gauge.labels(arm=arm, config_path=config_path, regime=regime).set(sample.value)
                if sample.name in (
                    "champion_selector_last_regime",
                    "champion_last_signal_regime",
                ):
                    self._clear_one_hot(sample.name, arm, config_path, "regime", regime)
            elif sample.name in self._REGIME_SIDE_GAUGES:
                gauge.labels(
                    arm=arm,
                    config_path=config_path,
                    regime=labels.get("regime", "unknown"),
                    side=labels.get("side", "unknown"),
                ).set(sample.value)
            elif sample.name in self._TRADE_CLOSE_GAUGES:
                gauge.labels(
                    arm=arm,
                    config_path=config_path,
                    regime=labels.get("regime", "unknown"),
                    exit_reason=labels.get("exit_reason", "unknown"),
                    side=labels.get("side", "unknown"),
                ).set(sample.value)
            elif sample.name in self._STRATEGY_GAUGES:
                gauge.labels(
                    arm=arm,
                    config_path=config_path,
                    strategy=labels.get("strategy", "unknown"),
                ).set(sample.value)
            elif sample.name in self._SIDE_GAUGES:
                side = labels.get("side", "unknown")
                gauge.labels(arm=arm, config_path=config_path, side=side).set(sample.value)
                self._clear_one_hot(sample.name, arm, config_path, "side", side)
            elif sample.name in self._REASON_GAUGES:
                gauge.labels(
                    arm=arm,
                    config_path=config_path,
                    reason=labels.get("reason", "unknown"),
                ).set(sample.value)
            elif sample.name in self._EXIT_REASON_COUNT_GAUGES:
                gauge.labels(
                    arm=arm,
                    config_path=config_path,
                    exit_reason=labels.get("exit_reason", "unknown"),
                ).set(sample.value)
            elif sample.name in self._SIGNAL_IDENTITY_GAUGES:
                sid = labels.get("signal_identity", "unknown")
                gauge.labels(
                    arm=arm, config_path=config_path, signal_identity=sid
                ).set(sample.value)
                self._clear_one_hot_label(
                    sample.name, arm, config_path, "signal_identity", sid
                )
            elif sample.name in self._STRATEGY_PRESET_GAUGES:
                sp = labels.get("strategy_preset", "unknown")
                gauge.labels(
                    arm=arm, config_path=config_path, strategy_preset=sp
                ).set(sample.value)
                self._clear_one_hot_label(
                    sample.name, arm, config_path, "strategy_preset", sp
                )
            elif sample.name in self._POSITION_GAUGES:
                gauge.labels(*label_tuple).set(sample.value)
                pos_key = (arm, labels.get("position_id", "unknown"))
                if pos_key not in self._known_position_labels:
                    self._known_position_labels[pos_key] = label_tuple
            elif sample.name in self._NEAREST_EXIT_GAUGES:
                gauge.labels(
                    arm=arm,
                    config_path=config_path,
                    position_id=labels.get("position_id", "unknown"),
                    symbol=labels.get("symbol", "unknown"),
                    side=labels.get("side", "unknown"),
                    regime=labels.get("regime", "unknown"),
                    nearest_exit=labels.get("nearest_exit", "unknown"),
                ).set(sample.value)

        self._prune_stale_labels(current_by_metric)

    def render(self) -> bytes:
        return generate_latest(self.registry)


class ExporterRuntime:
    """Shared exporter state for /metrics and Grafana JSON APIs."""

    def __init__(
        self,
        *,
        status_paths: List[Tuple[Path, Optional[str]]],
        champion_path: Path,
        sacred_path: Path,
        use_prometheus_client: bool,
    ) -> None:
        self.status_paths = status_paths
        self.champion_path = champion_path
        self.sacred_path = sacred_path
        self.use_prometheus_client = use_prometheus_client
        self.state = _PrometheusState() if use_prometheus_client else None
        self.regime_tracker = RegimeFlipTracker()
        self._lock = threading.Lock()
        self._stdlib_body = b""
        self._champion_status: Optional[dict] = None
        self.refresh()

    def refresh(self) -> None:
        with self._lock:
            samples = _collect_samples(self.status_paths, project_root=ROOT)
            champion_status = _load_status(self.champion_path)
            if champion_status:
                samples.extend(
                    extract_lookout_metric_samples(
                        ROOT,
                        arm=str(champion_status.get("arm") or "champion"),
                        config_path=str(
                            champion_status.get("config_path") or "unknown"
                        ),
                    )
                )
            if self.state is not None:
                self.state.update(samples)
            else:
                self._stdlib_body = format_prometheus_text(samples).encode("utf-8")
            self._champion_status = champion_status
            self.regime_tracker.observe_status(self._champion_status)

    def metrics_body(self) -> bytes:
        with self._lock:
            if self.state is not None:
                return self.state.render()
            return self._stdlib_body

    def champion_status(self) -> Optional[dict]:
        with self._lock:
            return self._champion_status

    def status_for_arm(self, arm: str = "champion") -> Optional[dict]:
        arm_key = str(arm or "champion").strip().lower()
        if arm_key == "sacred":
            return _load_status(self.sacred_path)
        with self._lock:
            return self._champion_status

    def json_open_book(self, arm: str = "champion") -> List[dict]:
        status = self.status_for_arm(arm)
        ledger_arm = ledger_arm_from_status(str((status or {}).get("arm") or arm or "champion"))
        return build_open_book_rows(status, project_root=ROOT, ledger_arm=ledger_arm)

    def json_closed_trades(self, limit: int = 200, arm: str = "champion") -> List[dict]:
        status = self.status_for_arm(arm)
        return build_closed_trades_rows(
            project_root=ROOT,
            status=status,
            limit=limit,
        )

    def json_annotations(self, path_query: str) -> List[dict]:
        from_ms, to_ms = parse_annotation_window(path_query)
        parsed = urlparse(path_query)
        params = parse_qs(parsed.query)
        types_raw = (params.get("types") or [None])[0]
        include_types = None
        if types_raw:
            include_types = {t.strip() for t in str(types_raw).split(",") if t.strip()}
        return build_annotations(
            project_root=ROOT,
            status=self.champion_status(),
            regime_tracker=self.regime_tracker,
            from_ms=from_ms,
            to_ms=to_ms,
            include_types=include_types,
        )


def _make_handler(runtime: ExporterRuntime):
    class _SoakHttpHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            route = parsed.path.rstrip("/") or "/"
            try:
                if route in ("/metrics", "/"):
                    payload = runtime.metrics_body()
                    self._send_bytes(payload, "text/plain; version=0.0.4; charset=utf-8")
                    return
                if route == "/api/open_book":
                    params = parse_qs(parsed.query)
                    arm = (params.get("arm") or ["champion"])[0]
                    payload = json.dumps(
                        runtime.json_open_book(arm=arm),
                        default=str,
                    ).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                if route == "/api/closed_trades":
                    params = parse_qs(parsed.query)
                    limit = int((params.get("limit") or ["200"])[0])
                    arm = (params.get("arm") or ["champion"])[0]
                    payload = json.dumps(
                        runtime.json_closed_trades(limit=limit, arm=arm),
                        default=str,
                    ).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                if route == "/api/annotations":
                    payload = json.dumps(
                        runtime.json_annotations(self.path),
                        default=str,
                    ).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                if route == "/api/lookout/watcher":
                    payload = json.dumps(
                        build_watcher_status_rows(ROOT),
                        default=str,
                    ).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                if route == "/api/lookout/streams":
                    payload = json.dumps(
                        build_lookout_streams_rows(ROOT),
                        default=str,
                    ).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                if route == "/api/lookout/signals":
                    params = parse_qs(parsed.query)
                    limit = int((params.get("limit") or ["50"])[0])
                    since_soak = (params.get("since_soak") or ["1"])[0] != "0"
                    payload = json.dumps(
                        build_signals_recent_rows(
                            ROOT,
                            limit=limit,
                            since_soak=since_soak,
                        ),
                        default=str,
                    ).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                if route == "/api/lookout/inconsistencies":
                    params = parse_qs(parsed.query)
                    limit = int((params.get("limit") or ["50"])[0])
                    payload = json.dumps(
                        build_inconsistencies_recent_rows(ROOT, limit=limit),
                        default=str,
                    ).encode("utf-8")
                    self._send_bytes(payload, "application/json; charset=utf-8")
                    return
                self.send_response(404)
                self.end_headers()
            except Exception as exc:
                logger.exception("HTTP handler error for %s: %s", self.path, exc)
                body = json.dumps({"error": str(exc)}).encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def _send_bytes(self, payload: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("HTTP %s", format % args)

    return _SoakHttpHandler


def _poll_loop(runtime: ExporterRuntime, poll_s: float, stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        runtime.refresh()
        stop_event.wait(poll_s)


class _StdlibMetricsHandler(BaseHTTPRequestHandler):
    """Legacy stdlib handler (tests / fallback)."""

    body: bytes = b""

    def do_GET(self) -> None:
        if self.path not in ("/metrics", "/"):
            self.send_response(404)
            self.end_headers()
            return
        payload = self.body
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        logger.debug("HTTP %s", format % args)


def _load_status(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to read %s: %s", path, exc)
        return None


def _resolve_status_paths(
    champion_path: Path,
    sacred_path: Path,
    include_sacred: bool,
) -> List[Tuple[Path, Optional[str]]]:
    paths: List[Tuple[Path, Optional[str]]] = [(champion_path, None)]
    if include_sacred:
        paths.append((sacred_path, "sacred"))
    return paths


def _collect_samples(
    status_paths: List[Tuple[Path, Optional[str]]],
    *,
    project_root: Optional[Path] = None,
) -> List[MetricSample]:
    samples: List[MetricSample] = []
    for path, arm_override in status_paths:
        status = _load_status(path)
        if not status:
            continue
        samples.extend(
            extract_metric_samples(
                status,
                arm=arm_override,
                project_root=project_root or ROOT,
            )
        )
    return samples


def run_exporter(
    *,
    champion_path: Path,
    sacred_path: Path,
    include_sacred: bool,
    port: int,
    poll_s: float,
    once: bool = False,
) -> None:
    status_paths = _resolve_status_paths(champion_path, sacred_path, include_sacred)

    runtime = ExporterRuntime(
        status_paths=status_paths,
        champion_path=champion_path,
        sacred_path=sacred_path,
        use_prometheus_client=HAS_PROMETHEUS_CLIENT,
    )
    if not HAS_PROMETHEUS_CLIENT:
        logger.warning("prometheus_client not installed; using stdlib /metrics rendering")

    if once:
        return

    stop_event = threading.Event()
    poll_thread = threading.Thread(
        target=_poll_loop,
        args=(runtime, poll_s, stop_event),
        name="soak-exporter-poll",
        daemon=True,
    )
    poll_thread.start()

    handler_cls = _make_handler(runtime)
    server = HTTPServer(("", port), handler_cls)
    logger.info(
        "Soak exporter listening on :%s (poll=%.1fs, /metrics + /api/*, champion=%s, sacred=%s)",
        port,
        poll_s,
        champion_path,
        "on" if include_sacred else "off",
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down exporter")
    finally:
        stop_event.set()
        poll_thread.join(timeout=2.0)
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Prometheus sidecar for paper soak status JSON")
    parser.add_argument(
        "--champion-status",
        default=os.environ.get("PAPER_STATUS_FILE", str(DEFAULT_CHAMPION)),
        help="Champion status JSON path (default: logs/paper_status/champion_status.json)",
    )
    parser.add_argument(
        "--sacred-status",
        default=str(DEFAULT_SACRED),
        help="Sacred status JSON path",
    )
    parser.add_argument(
        "--include-sacred",
        action="store_true",
        default=os.environ.get("METRICS_INCLUDE_SACRED", "").lower() in ("1", "true", "yes"),
        help="Also scrape sacred_status.json",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("METRICS_PORT", DEFAULT_PORT)),
        help=f"HTTP port for /metrics (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=float(os.environ.get("METRICS_POLL_SECONDS", DEFAULT_POLL_S)),
        help=f"Refresh interval in seconds (default: {DEFAULT_POLL_S})",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Collect one sample and exit (stdlib mode prints to stdout)",
    )
    parser.add_argument(
        "--print",
        dest="print_metrics",
        action="store_true",
        help="Print exposition text to stdout and exit",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    champion_path = Path(args.champion_status)
    sacred_path = Path(args.sacred_status)
    status_paths = _resolve_status_paths(champion_path, sacred_path, args.include_sacred)
    samples = _collect_samples(status_paths, project_root=ROOT)

    if args.print_metrics or (args.once and not HAS_PROMETHEUS_CLIENT):
        try:
            sys.stdout.write(format_prometheus_text(samples))
        except BrokenPipeError:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        return 0

    if args.once:
        runtime = ExporterRuntime(
            status_paths=status_paths,
            champion_path=champion_path,
            sacred_path=sacred_path,
            use_prometheus_client=HAS_PROMETHEUS_CLIENT,
        )
        if runtime.state is not None:
            sys.stdout.buffer.write(runtime.metrics_body())
        else:
            sys.stdout.buffer.write(runtime._stdlib_body)
        return 0

    run_exporter(
        champion_path=champion_path,
        sacred_path=sacred_path,
        include_sacred=args.include_sacred,
        port=args.port,
        poll_s=args.poll_seconds,
        once=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())