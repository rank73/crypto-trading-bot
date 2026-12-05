#!/usr/bin/env python3
"""
One-command infrastructure health check (no trading, no edge claims).

Usage:
  PYTHONPATH=. python scripts/infra_health_check.py
  PYTHONPATH=. python scripts/infra_health_check.py --config config.yaml

Exit codes:
  0 — all checks passed
  1 — one or more checks failed
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Project root on sys.path when run as script
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="Infra health check (non-trading)")
    parser.add_argument("--config", default="config.yaml", help="Path to YAML config")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    args = parser.parse_args()

    checks = []
    failed = 0

    def record(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failed
        checks.append({"name": name, "ok": ok, "detail": detail})
        if not ok:
            failed += 1

    # 1. Config load + validate
    try:
        from trading_bot.config import Config

        config = Config(config_path=args.config)
        config.validate()
        record("config_load_validate", True, f"MODE={config.MODE}")
    except Exception as exc:
        record("config_load_validate", False, f"{type(exc).__name__}: {exc}")
        config = None

    # 2. Integrity field schema
    if config is not None:
        try:
            from trading_bot.config_schema import (
                CONFIG_SCHEMA_VERSION,
                config_fingerprint,
                validate_integrity_fields,
            )

            errs = validate_integrity_fields(config)
            fp = config_fingerprint(config)
            record(
                "config_integrity_schema",
                not errs,
                f"schema={CONFIG_SCHEMA_VERSION} fp={fp} errs={errs}",
            )
        except Exception as exc:
            record("config_integrity_schema", False, str(exc))

    # 3. Measurement integrity params collect
    if config is not None:
        try:
            from trading_bot.measurement_integrity import (
                assert_integrity_contract,
                collect_effective_integrity_params,
            )

            params = collect_effective_integrity_params(config)
            violations = assert_integrity_contract(params)
            record(
                "measurement_integrity_collect",
                True,
                f"fill={params.get('fill_mode')} trail={params.get('trailing_stop', {}).get('enabled')} "
                f"contract_violations={violations}",
            )
        except Exception as exc:
            record("measurement_integrity_collect", False, str(exc))

    # 4. Startup diagnostics
    try:
        from trading_bot.startup_diagnostics import collect_process_context

        ctx = collect_process_context(config_path=args.config)
        record(
            "startup_diagnostics",
            bool(ctx.get("pid")),
            f"pid={ctx.get('pid')} git={ctx.get('git_sha_short')} dirty={ctx.get('git_dirty')}",
        )
    except Exception as exc:
        record("startup_diagnostics", False, str(exc))

    # 5. Logger dual-write smoke
    try:
        import tempfile

        from trading_bot.logger import LoggingConfig

        with tempfile.TemporaryDirectory() as td:
            lc = LoggingConfig(log_dir=td, enable_json_log=True, console_level=50)
            log = lc.setup()
            log.info("health_check_ping")
            text_ok = (Path(td) / "trading_bot.log").exists()
            json_ok = (Path(td) / "trading_bot.jsonl").exists()
            record("structured_logging", text_ok and json_ok, f"text={text_ok} jsonl={json_ok}")
    except Exception as exc:
        record("structured_logging", False, str(exc))

    # 6. safe_ops non-fatal
    try:
        from trading_bot.safe_ops import run_non_fatal

        val = run_non_fatal(lambda: 1 / 0, label="health", default="ok")
        record("safe_ops_non_fatal", val == "ok", f"result={val!r}")
    except Exception as exc:
        record("safe_ops_non_fatal", False, str(exc))

    # 7. Prometheus formatter HELP
    try:
        from trading_bot.soak_prometheus import MetricSample, format_prometheus_text

        text = format_prometheus_text(
            [
                MetricSample(
                    "champion_trades_closed_total",
                    {"arm": "x"},
                    1.0,
                    "gauge",
                )
            ]
        )
        record(
            "prometheus_help_text",
            "# HELP" in text and "# TYPE" in text,
            "HELP+TYPE present for ledger total gauge",
        )
    except Exception as exc:
        record("prometheus_help_text", False, str(exc))

    # Report
    if args.json:
        print(json.dumps({"failed": failed, "checks": checks}, indent=2))
    else:
        print("=" * 60)
        print("INFRA HEALTH CHECK")
        print("=" * 60)
        for c in checks:
            mark = "PASS" if c["ok"] else "FAIL"
            print(f"  [{mark}] {c['name']}: {c['detail']}")
        print("=" * 60)
        print(f"Result: {'ALL PASS' if failed == 0 else f'{failed} FAILED'}")
        print("=" * 60)

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
