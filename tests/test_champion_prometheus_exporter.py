"""Tests for soak Prometheus metric extraction."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORTER = ROOT / "scripts" / "champion_prometheus_exporter.py"
FIXTURE = ROOT / "logs" / "paper_status" / "champion_status.json"


def _load_fixture() -> dict:
    if FIXTURE.exists():
        return json.loads(FIXTURE.read_text())
    return {
        "written_at": datetime.now(timezone.utc).isoformat(),
        "arm": "champion_test",
        "config_path": "experiments/configs/test.yaml",
        "total_balance": 10000.0,
        "drawdown_pct": 0.01,
        "open_positions": 1,
        "unrealized_pnl": -1.0,
        "realized_pnl": 0.0,
        "equity_drift_usd": -1.0,
        "iteration_count": 10,
        "kill_switch_active": False,
        "enable_regime_selector": True,
        "max_hold_hours": 336.0,
        "regime_max_hold_hours": {"bear_chop": 72.0, "default": 336.0},
        "selector_last_regime": "bear_chop",
        "metrics": {
            "signals_in": 2,
            "entries_opened": 1,
            "exits_triggered": 0,
            "rejections_total": 0,
            "loop_errors": 0,
            "connector_errors": 0,
        },
        "open_positions_detail": [
            {
                "position_id": "BTC/USDT:1",
                "symbol": "BTC/USDT",
                "side": "long",
                "regime": "bear_chop",
                "entry_price": 63150.0,
                "current_price": 62800.0,
                "size": 0.00475,
                "deployed_notional": 300.0,
                "stop_loss": 59992.0,
                "take_profit": 69465.0,
                "confidence": 0.64,
                "age_hours": 5.0,
                "hold_hours_remaining": 67.0,
                "unrealized_pnl": -1.0,
            }
        ],
        "open_by_regime": {"bear_chop": 1},
    }


def test_extract_metric_samples_core_fields():
    from trading_bot.soak_prometheus import extract_metric_samples

    status = _load_fixture()
    status["selector_active_weights"] = {"Stochastic": 1.0, "RSI": 0.0}
    status["ops_counters"] = {"session_signals_in": 3, "session_closed_trades": 0}
    samples = extract_metric_samples(status, project_root=ROOT)
    by_name = {}
    for sample in samples:
        if sample.name not in by_name:
            by_name[sample.name] = sample

    assert by_name["champion_equity"].value == float(status["total_balance"])
    assert by_name["champion_drawdown_pct"].value == float(status["drawdown_pct"])
    assert by_name["champion_open_positions"].value == float(status["open_positions"])
    assert by_name["champion_max_hold_hours"].value == 336.0
    assert by_name["champion_signals_in"].value == float(status["metrics"]["signals_in"])
    assert by_name["champion_enable_regime_selector"].value == 1.0
    assert by_name["champion_session_signals_in"].value == 3.0
    status["ops_counters"]["signals_in"] = 99
    status["ops_counters"]["entries_opened"] = 42
    samples2 = extract_metric_samples(status, project_root=ROOT)
    by_name2 = {s.name: s for s in samples2}
    assert by_name2["champion_cumulative_signals_in"].value == 99.0
    assert by_name2["champion_cumulative_entries_opened"].value == 42.0
    names = {s.name for s in samples}
    assert "champion_signals_total" in names or "champion_signals_jsonl_total" in names


def test_wave1_exit_reason_and_identity_metrics():
    from trading_bot.soak_prometheus import extract_metric_samples

    status = _load_fixture()
    status["signal_identity"] = "stoch_rsi_ens"
    status["strategy_preset"] = "stoch_rsi_ens"
    status["harness_execution_path"] = True
    status["exit_reason_counts"] = {
        "stop_loss": 0,
        "take_profit": 3,
        "max_hold": 0,
        "trailing_stop": 14,
        "stale_restored_purge": 5,
        "slot_release": 2,
        "manual_close": 3,
        "other": 0,
    }
    status["exit_mix_canonical_share"] = 0.1
    samples = extract_metric_samples(status, project_root=ROOT)
    by_name = {s.name: s for s in samples}
    assert by_name["champion_wave1_live"].value == 1.0
    assert by_name["champion_harness_execution_path"].value == 1.0
    assert by_name["champion_exit_trailing_stop_count"].value == 14.0
    assert by_name["champion_exit_take_profit_count"].value == 3.0
    assert by_name["champion_exit_mix_canonical_share"].value == 0.1
    identity = [
        s for s in samples if s.name == "champion_signal_identity_info"
    ]
    assert identity and identity[0].labels.get("signal_identity") == "stoch_rsi_ens"
    reasons = {
        s.labels.get("exit_reason"): s.value
        for s in samples
        if s.name == "champion_exit_reason_count"
    }
    assert reasons.get("trailing_stop") == 14.0
    assert reasons.get("take_profit") == 3.0


def test_position_sl_tp_and_nearest_exit_metrics():
    from trading_bot.soak_prometheus import extract_metric_samples

    status = _load_fixture()
    status["open_positions"] = 1
    status["open_positions_detail"] = [
        {
            "position_id": "BTC/USDT:1",
            "symbol": "BTC/USDT",
            "side": "long",
            "regime": "bear_chop",
            "entry_price": 63150.0,
            "current_price": 62800.0,
            "size": 0.00475,
            "deployed_notional": 300.0,
            "stop_loss": 59992.0,
            "take_profit": 69465.0,
            "confidence": 0.64,
            "age_hours": 5.0,
            "hold_hours_remaining": 67.0,
            "unrealized_pnl": -1.0,
        }
    ]
    samples = extract_metric_samples(status, project_root=ROOT)
    by_name = {}
    for sample in samples:
        by_name.setdefault(sample.name, []).append(sample)

    sl = next(s for s in by_name["champion_position_sl_distance_pct"])
    tp = next(s for s in by_name["champion_position_tp_distance_pct"])
    nearest = by_name["champion_position_nearest_exit_distance_pct"]

    assert sl.value == pytest.approx((62800.0 - 59992.0) / 62800.0 * 100.0)
    assert tp.value == pytest.approx((69465.0 - 62800.0) / 62800.0 * 100.0)
    assert len(nearest) == 1
    assert nearest[0].labels["nearest_exit"] == "stop_loss"
    assert nearest[0].value == sl.value


def test_format_prometheus_text_contains_expected_lines():
    from trading_bot.soak_prometheus import extract_metric_samples, format_prometheus_text

    status = _load_fixture()
    if not status.get("open_positions_detail"):
        status["open_positions"] = 1
        status["open_positions_detail"] = [
            {
                "position_id": "BTC/USDT:1",
                "symbol": "BTC/USDT",
                "side": "long",
                "regime": "bear_chop",
                "entry_price": 63150.0,
                "current_price": 62800.0,
                "size": 0.00475,
                "deployed_notional": 300.0,
                "stop_loss": 59992.0,
                "take_profit": 69465.0,
                "confidence": 0.64,
                "age_hours": 5.0,
                "hold_hours_remaining": 67.0,
                "unrealized_pnl": -1.0,
            }
        ]
    text = format_prometheus_text(extract_metric_samples(status, project_root=ROOT))
    assert "champion_equity" in text
    assert "champion_regime_max_hold_hours" in text
    assert 'regime="bear_chop"' in text
    assert "champion_position_age_hours" in text
    assert "champion_position_hold_remaining_hours" in text
    assert "champion_position_entry_price" in text
    assert "champion_position_stop_loss" in text
    assert "champion_position_tp_distance_pct" in text
    assert "champion_position_nearest_exit_distance_pct" in text
    assert 'nearest_exit="stop_loss"' in text or 'nearest_exit="take_profit"' in text
    assert "# TYPE champion_equity gauge" in text


def test_prometheus_state_prunes_stale_arm_labels():
    import importlib.util

    from trading_bot.soak_prometheus import MetricSample

    spec = importlib.util.spec_from_file_location("champion_prometheus_exporter", EXPORTER)
    exporter_mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(exporter_mod)
    state = exporter_mod._PrometheusState()
    old_arm = {
        "arm": "champion_old",
        "config_path": "experiments/configs/old.yaml",
    }
    new_arm = {
        "arm": "champion_new",
        "config_path": "experiments/configs/new.yaml",
    }
    state.update(
        [
            MetricSample("champion_open_positions", old_arm, 2.0),
            MetricSample(
                "champion_open_positions_by_regime",
                {**old_arm, "regime": "bear_chop"},
                2.0,
            ),
        ]
    )
    state.update(
        [
            MetricSample("champion_open_positions", new_arm, 0.0),
        ]
    )
    body = state.render().decode("utf-8")
    assert 'arm="champion_old"' not in body
    assert 'arm="champion_new"' in body
    assert 'champion_open_positions_by_regime{arm="champion_old"' not in body
    assert 'champion_open_positions_by_regime{arm="champion_new"' not in body


def test_prometheus_state_prunes_stale_position_labels():
    import importlib.util

    from trading_bot.soak_prometheus import MetricSample

    spec = importlib.util.spec_from_file_location("champion_prometheus_exporter", EXPORTER)
    exporter_mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(exporter_mod)
    state = exporter_mod._PrometheusState()

    base = {
        "arm": "champion_test",
        "config_path": "experiments/configs/test.yaml",
        "position_id": "BTC/USDT:1",
        "symbol": "BTC/USDT",
        "side": "long",
        "regime": "bear_chop",
    }
    position_metrics = (
        "champion_position_sl_distance_pct",
        "champion_position_tp_distance_pct",
        "champion_position_nearest_exit_distance_pct",
    )
    open_samples = [
        MetricSample("champion_position_sl_distance_pct", base, 4.5),
        MetricSample("champion_position_tp_distance_pct", base, 6.0),
        MetricSample(
            "champion_position_nearest_exit_distance_pct",
            {**base, "nearest_exit": "stop_loss"},
            4.5,
        ),
    ]
    state.update(open_samples)
    body_open = state.render().decode("utf-8")
    assert 'position_id="BTC/USDT:1"' in body_open
    assert "champion_position_sl_distance_pct" in body_open

    state.update([])
    body_closed = state.render().decode("utf-8")
    assert 'position_id="BTC/USDT:1"' not in body_closed
    for metric_name in position_metrics:
        assert f'{metric_name}{{arm="champion_test"' not in body_closed


def test_exporter_print_cli():
    result = subprocess.run(
        [sys.executable, str(EXPORTER), "--print"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0
    assert "champion_equity" in result.stdout
    assert "champion_drawdown_pct" in result.stdout
    assert "champion_signals_jsonl_total" in result.stdout