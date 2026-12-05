"""
Configuration schema helpers — versioning, integrity field checks, fingerprints.

Infrastructure only. Does not alter strategy defaults or risk parameters;
validates that measurement-integrity fields are present and well-formed so
operators cannot silently load an ambiguous economic config.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Bump when the *shape* of required integrity fields changes (not strategy knobs).
CONFIG_SCHEMA_VERSION = "2026.07.infra.1"

VALID_FILL_MODES = frozenset({"open", "close"})
VALID_MODES = frozenset({"test", "paper", "live"})
VALID_TIMEFRAMES = frozenset(
    {"1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "12h", "1d"}
)


def get_schema_version() -> str:
    return CONFIG_SCHEMA_VERSION


def validate_integrity_fields(config: Any) -> List[str]:
    """
    Return list of validation errors for measurement-integrity fields.

    Empty list means OK. Callers may hard-fail or warn depending on mode.
    """
    errors: List[str] = []

    mode = getattr(config, "MODE", None) or getattr(config, "mode", None)
    if mode is not None and str(mode) not in VALID_MODES:
        errors.append(f"MODE must be one of {sorted(VALID_MODES)}, got {mode!r}")

    fill = getattr(config, "BACKTEST_FILL_MODE", None) or getattr(
        config, "backtest_fill_mode", None
    )
    if fill is not None and str(fill).lower() not in VALID_FILL_MODES:
        errors.append(
            f"BACKTEST_FILL_MODE must be one of {sorted(VALID_FILL_MODES)}, got {fill!r}"
        )

    fee = getattr(config, "FEE_RATE", None)
    if fee is not None:
        try:
            if float(fee) < 0:
                errors.append(f"FEE_RATE must be non-negative, got {fee!r}")
        except (TypeError, ValueError):
            errors.append(f"FEE_RATE must be numeric, got {fee!r}")

    for attr, label in (
        ("TIMEFRAME", "TIMEFRAME"),
        ("BACKTEST_INTERVAL", "BACKTEST_INTERVAL"),
    ):
        tf = getattr(config, attr, None)
        if tf is not None and str(tf) not in VALID_TIMEFRAMES:
            errors.append(f"{label} must be one of valid timeframes, got {tf!r}")

    closed = getattr(config, "CLOSED_BAR_SIGNALS_ONLY", None)
    if closed is not None and not isinstance(closed, bool):
        # Coerce-check: bool subclasses int in Python; accept bool only intent.
        if type(closed) is not bool:  # noqa: E721
            errors.append(
                f"CLOSED_BAR_SIGNALS_ONLY must be bool, got {type(closed).__name__}"
            )

    trail_enabled = None
    if hasattr(config, "TRAILING_STOP_ENABLED"):
        trail_enabled = getattr(config, "TRAILING_STOP_ENABLED")
    if trail_enabled is not None and type(trail_enabled) is not bool:  # noqa: E721
        errors.append(
            f"TRAILING_STOP_ENABLED must be bool, got {type(trail_enabled).__name__}"
        )

    return errors


def validate_integrity_fields_or_raise(config: Any) -> None:
    errors = validate_integrity_fields(config)
    if errors:
        raise ValueError(
            "Config integrity field validation failed:\n  - "
            + "\n  - ".join(errors)
        )


def collect_config_fingerprint_payload(config: Any) -> Dict[str, Any]:
    """
    Stable subset of config fields used for fingerprinting and startup dump.

    Intentionally excludes secrets (API keys).
    """
    def g(name: str, default: Any = None) -> Any:
        return getattr(config, name, default)

    trail = {
        "enabled": g("TRAILING_STOP_ENABLED"),
        "activation_threshold_pct": g("TRAILING_STOP_ACTIVATION_THRESHOLD_PCT"),
        "trail_distance_pct": g("TRAILING_STOP_TRAIL_DISTANCE_PCT"),
    }
    payload = {
        "config_schema_version": CONFIG_SCHEMA_VERSION,
        "config_path": g("config_path"),
        "mode": g("MODE"),
        "exchange_type": g("EXCHANGE_TYPE"),
        "use_testnet": g("USE_TESTNET"),
        "use_public_only": g("USE_PUBLIC_ONLY"),
        "strategy_preset": g("STRATEGY_PRESET"),
        "hypothesis_id": g("HYPOTHESIS_ID"),
        "trial_family": g("TRIAL_FAMILY"),
        "watchlist": list(g("WATCHLIST") or []),
        "timeframe": g("TIMEFRAME"),
        "backtest_interval": g("BACKTEST_INTERVAL"),
        "fee_rate": g("FEE_RATE"),
        "initial_balance": g("INITIAL_BALANCE"),
        "fill_mode": g("BACKTEST_FILL_MODE"),
        "closed_bar_signals_only": g("CLOSED_BAR_SIGNALS_ONLY"),
        "trailing_stop": trail,
        "enable_funding_accrual": g("ENABLE_FUNDING_ACCRUAL"),
        "max_concurrent_positions": g("MAX_CONCURRENT_POSITIONS"),
        "paper_soak_arm": g("PAPER_SOAK_ARM"),
        "log_directory": g("LOG_DIRECTORY"),
    }
    return payload


def config_fingerprint(config: Any) -> str:
    """SHA-256 of canonical JSON fingerprint payload (12-char short form)."""
    payload = collect_config_fingerprint_payload(config)
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


def log_config_fingerprint(
    config: Any,
    log: Optional[logging.Logger] = None,
    *,
    also_print: bool = False,
) -> Tuple[str, Dict[str, Any]]:
    """Log schema version + fingerprint + key fields. Returns (fp, payload)."""
    log = log or logger
    payload = collect_config_fingerprint_payload(config)
    fp = config_fingerprint(config)
    lines = [
        "=" * 72,
        "[CONFIG SCHEMA] identity fingerprint",
        f"  config_schema_version: {CONFIG_SCHEMA_VERSION}",
        f"  fingerprint: {fp}",
        f"  config_path: {payload.get('config_path')}",
        f"  mode: {payload.get('mode')}",
        f"  hypothesis_id: {payload.get('hypothesis_id')}",
        f"  trial_family: {payload.get('trial_family')}",
        f"  fill_mode: {payload.get('fill_mode')}",
        f"  closed_bar_signals_only: {payload.get('closed_bar_signals_only')}",
        f"  trailing_stop.enabled: {(payload.get('trailing_stop') or {}).get('enabled')}",
        f"  fee_rate: {payload.get('fee_rate')}",
        f"  timeframe: {payload.get('timeframe')}",
        "=" * 72,
    ]
    text = "\n".join(lines)
    log.info(text)
    if also_print:
        print(text)
    return fp, payload


def write_config_snapshot(
    config: Any,
    *,
    log_dir: str = "logs",
    filename: Optional[str] = None,
) -> Optional[Path]:
    """Write fingerprint payload JSON next to logs for post-hoc audit. Non-fatal."""
    try:
        fp = config_fingerprint(config)
        payload = collect_config_fingerprint_payload(config)
        payload["fingerprint"] = fp
        name = filename or f"config_snapshot_{fp}.json"
        path = Path(log_dir) / "config_snapshots" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, default=str) + "\n")
        return path
    except Exception as exc:
        logger.warning("Failed to write config snapshot: %s", exc)
        return None
