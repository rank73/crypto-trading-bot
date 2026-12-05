"""
Infrastructure hardening unit tests (2026-07).

Scope: startup diagnostics, config schema, structured logging, safe_ops,
prometheus HELP emission. No strategy or edge claims.
"""

from __future__ import annotations

import json
import logging
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from trading_bot.config_schema import (
    CONFIG_SCHEMA_VERSION,
    collect_config_fingerprint_payload,
    config_fingerprint,
    validate_integrity_fields,
    validate_integrity_fields_or_raise,
    write_config_snapshot,
)
from trading_bot.logger import JsonLineFormatter, LoggingConfig
from trading_bot.safe_ops import format_error_context, non_fatal, run_non_fatal
from trading_bot.soak_prometheus import MetricSample, format_prometheus_text
from trading_bot.startup_diagnostics import (
    collect_process_context,
    format_startup_banner,
    write_startup_jsonl,
)


def _minimal_config(**overrides):
    base = dict(
        config_path="config.yaml",
        MODE="paper",
        EXCHANGE_TYPE="mock",
        USE_TESTNET=False,
        USE_PUBLIC_ONLY=True,
        STRATEGY_PRESET=None,
        HYPOTHESIS_ID="H-TEST",
        TRIAL_FAMILY="infra",
        WATCHLIST=["BTC/USDT"],
        TIMEFRAME="15m",
        BACKTEST_INTERVAL="15m",
        FEE_RATE=0.001,
        INITIAL_BALANCE=10000,
        BACKTEST_FILL_MODE="open",
        CLOSED_BAR_SIGNALS_ONLY=True,
        TRAILING_STOP_ENABLED=False,
        TRAILING_STOP_ACTIVATION_THRESHOLD_PCT=1.0,
        TRAILING_STOP_TRAIL_DISTANCE_PCT=0.5,
        ENABLE_FUNDING_ACCRUAL=False,
        MAX_CONCURRENT_POSITIONS=3,
        PAPER_SOAK_ARM="test",
        LOG_DIRECTORY="logs",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


# --- startup diagnostics -----------------------------------------------------


def test_collect_process_context_has_required_keys():
    ctx = collect_process_context(config_path="config.yaml")
    for key in (
        "pid",
        "hostname",
        "python_version",
        "cwd",
        "config_path",
        "timestamp_utc",
        "startup_diagnostics_version",
        "argv",
    ):
        assert key in ctx
    assert ctx["config_path"] == "config.yaml"
    assert isinstance(ctx["pid"], int)


def test_format_startup_banner_includes_git_and_mode():
    ctx = collect_process_context(config_path="x.yaml")
    text = format_startup_banner(ctx, mode="paper")
    assert "[STARTUP DIAGNOSTICS]" in text
    assert "mode: paper" in text
    assert "config_path: x.yaml" in text


def test_write_startup_jsonl(tmp_path: Path):
    ctx = {"pid": 1, "event": "startup"}
    path = write_startup_jsonl(ctx, log_dir=str(tmp_path), filename="s.jsonl")
    assert path is not None
    assert path.exists()
    row = json.loads(path.read_text().strip())
    assert row["pid"] == 1


# --- config schema -----------------------------------------------------------


def test_validate_integrity_fields_ok():
    assert validate_integrity_fields(_minimal_config()) == []


def test_validate_integrity_fields_bad_fill_mode():
    errs = validate_integrity_fields(_minimal_config(BACKTEST_FILL_MODE="mid"))
    assert any("FILL_MODE" in e for e in errs)


def test_validate_integrity_fields_or_raise():
    with pytest.raises(ValueError, match="integrity field"):
        validate_integrity_fields_or_raise(
            _minimal_config(BACKTEST_FILL_MODE="invalid")
        )


def test_config_fingerprint_stable():
    c1 = _minimal_config()
    c2 = _minimal_config()
    assert config_fingerprint(c1) == config_fingerprint(c2)
    assert len(config_fingerprint(c1)) == 12


def test_config_fingerprint_changes_with_fill_mode():
    a = config_fingerprint(_minimal_config(BACKTEST_FILL_MODE="open"))
    b = config_fingerprint(_minimal_config(BACKTEST_FILL_MODE="close"))
    assert a != b


def test_fingerprint_payload_excludes_secrets():
    cfg = _minimal_config()
    cfg.BINANCE_API_KEY = "secret-key-should-not-appear"
    payload = collect_config_fingerprint_payload(cfg)
    blob = json.dumps(payload)
    assert "secret-key" not in blob
    assert payload["config_schema_version"] == CONFIG_SCHEMA_VERSION


def test_write_config_snapshot(tmp_path: Path):
    path = write_config_snapshot(_minimal_config(), log_dir=str(tmp_path))
    assert path is not None
    data = json.loads(path.read_text())
    assert "fingerprint" in data
    assert data["fill_mode"] == "open"


# --- structured logging ------------------------------------------------------


def test_json_line_formatter_emits_valid_json():
    fmt = JsonLineFormatter(static_fields={"git_sha_short": "abc1234"})
    record = logging.LogRecord(
        name="trading_bot.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )
    line = fmt.format(record)
    data = json.loads(line)
    assert data["message"] == "hello world"
    assert data["level"] == "INFO"
    assert data["git_sha_short"] == "abc1234"
    assert data["pid"]


def test_logging_config_writes_text_and_jsonl(tmp_path: Path):
    cfg = LoggingConfig(
        log_dir=str(tmp_path),
        enable_json_log=True,
        console_level=logging.CRITICAL,
        static_fields={"arm": "test"},
    )
    log = cfg.setup()
    log.info("infra_hardening_smoke")
    text_path = tmp_path / "trading_bot.log"
    json_path = tmp_path / "trading_bot.jsonl"
    assert text_path.exists()
    assert "infra_hardening_smoke" in text_path.read_text()
    assert json_path.exists()
    row = json.loads(json_path.read_text().strip().splitlines()[-1])
    assert row["message"] == "infra_hardening_smoke"
    assert row["arm"] == "test"


# --- safe_ops ----------------------------------------------------------------


def test_run_non_fatal_returns_default():
    result = run_non_fatal(
        lambda: 1 / 0,
        label="div0",
        default="fallback",
    )
    assert result == "fallback"


def test_non_fatal_decorator():
    @non_fatal(label="boom", default=42)
    def bad():
        raise RuntimeError("nope")

    assert bad() == 42


def test_format_error_context_strips_secrets():
    try:
        raise ValueError("oops")
    except ValueError as exc:
        ctx = format_error_context(
            exc,
            component="notify",
            operation="send",
            extra={"api_key": "SHOULD_NOT", "symbol": "BTC/USDT"},
        )
    assert ctx["error_type"] == "ValueError"
    assert "api_key" not in ctx
    assert ctx["symbol"] == "BTC/USDT"


# --- prometheus HELP / TYPE --------------------------------------------------


def test_format_prometheus_help_for_ledger_totals():
    samples = [
        MetricSample(
            name="champion_trades_closed_total",
            labels={"arm": "champion"},
            value=12.0,
            metric_type="gauge",
        )
    ]
    text = format_prometheus_text(samples)
    assert "# HELP champion_trades_closed_total" in text
    assert "# TYPE champion_trades_closed_total gauge" in text
    assert "ledger gauge" in text or "not a process counter" in text
    assert 'champion_trades_closed_total{arm="champion"} 12.0' in text


def test_format_prometheus_type_once_per_metric():
    samples = [
        MetricSample("m", {"arm": "a"}, 1.0, "gauge"),
        MetricSample("m", {"arm": "b"}, 2.0, "gauge"),
    ]
    text = format_prometheus_text(samples)
    assert text.count("# TYPE m gauge") == 1
