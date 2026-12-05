"""
Observability / Shadow Mode module for Paper & Live Integration.

This module provides safe, decoupled hooks to capture rich signal, regime,
and context data from the live/paper execution path without affecting
order flow or risk management.

The goal is to produce artifacts from paper trading that are structured
enough to be consumed by the project's analysis skills
(`/analyze-export`, `/backtest`, `/ablation-study`).

Design principles:
- Always non-fatal (never breaks the trading loop)
- Gated behind config.ENABLE_RICH_OBSERVABILITY
- Hybrid API: important fields are explicit; everything else goes into
  `signal_metadata` for easy future extension.

See docs/paper-live-integration-roadmap.md for the broader integration plan.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Dict, Any

from .models import Signal

logger = logging.getLogger(__name__)


def _resolve_soak_arm(
    extra_context: Optional[Dict[str, Any]] = None,
    signal_metadata: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Best-effort arm name for per-arm rich jsonl paths."""
    import os

    for ctx in (extra_context, signal_metadata):
        if not ctx:
            continue
        for key in ("paper_soak_arm", "soak_arm", "arm"):
            val = ctx.get(key)
            if val:
                return str(val).strip().lower()
    env_arm = os.environ.get("PAPER_SOAK_ARM", "").strip().lower()
    return env_arm or None


def _get_rich_logs_dir(*, arm: Optional[str] = None) -> Path:
    """Ensure the output directory for rich paper/live artifacts exists."""
    base = Path("logs/paper_rich")
    logs_dir = base / arm if arm else base
    logs_dir.mkdir(parents=True, exist_ok=True)
    return logs_dir


def log_rich_paper_signals(
    signals: List[Signal],
    regime_info: Optional[Dict[str, Any]] = None,
    entry_context: Optional[Dict[str, Any]] = None,
    signal_timestamp: Optional[str] = None,
    recent_ohlcv: Optional[List[Dict[str, Any]]] = None,
    raw_votes: Optional[Dict[str, float]] = None,
    rejection_details: Optional[List[Dict[str, Any]]] = None,
    indicator_values: Optional[Dict[str, Any]] = None,
    sizing_context: Optional[Dict[str, Any]] = None,
    extra_context: Optional[Dict[str, Any]] = None,
    # Flexible container for additional / future diagnostic fields.
    # This is the preferred way to add new data going forward.
    signal_metadata: Optional[Dict[str, Any]] = None,
    enabled: bool = False,
) -> None:
    """
    Primary Phase 0 hook for rich observability from the paper/live path.

    This function is intentionally defensive: it will never raise an
    exception that affects trading. All work happens inside a try/except.

    Args:
        signals: List of Signal objects coming out of StrategyManager / SignalProcessor.

        # Core high-value fields (kept explicit for clarity and common usage)
        regime_info: Optional regime dictionary.
        entry_context: Structured entry context (prior candle, ATR, momentum, volume, etc.).
        signal_timestamp: When the signal was originally generated.
        recent_ohlcv: Recent OHLCV bars at signal time (for true prior-candle calculations).
        raw_votes: Per-strategy vote weights before aggregation.
        rejection_details: Detailed rejections with reasons and context.
        indicator_values: Raw indicator values at signal time.
        sizing_context: Position sizing information (Kelly math, risk before/after floors, etc.).

        extra_context: General free-form metadata.
        signal_metadata: Flexible dictionary for additional or future diagnostic fields.
                         This is now the preferred way to extend the artifact without
                         changing the function signature.
        enabled: Master kill switch. Normally driven by
                 config.ENABLE_RICH_OBSERVABILITY.

    Side effects:
        Appends one JSON record per signal to a daily file under
        logs/paper_rich[/ARM]/paper_signals_YYYYMMDD.jsonl
    """
    if not enabled:
        return

    if not signals:
        return

    try:
        timestamp = datetime.now(timezone.utc).isoformat()

        records = []
        for sig in signals:
            record = {
                "event_time": timestamp,
                "symbol": sig.symbol,
                "side": sig.side,
                "price": sig.price,
                "confidence": getattr(sig, "confidence", 1.0),
                "strategy_name": getattr(sig, "strategy_name", ""),
                "source": "paper_live",
                "regime": regime_info or {},
                # Basic risk fields
                "size": getattr(sig, "size", None),
                "stop_loss": getattr(sig, "stop_loss", None),
                "take_profit": getattr(sig, "take_profit", None),
            }

            # Explicit high-value fields (kept for clarity and common usage)
            if entry_context:
                if isinstance(entry_context, dict):
                    for key in ("prior_candle_return", "adverse_momentum", "entry_atr", "volume_ratio"):
                        if key in entry_context:
                            record[key] = entry_context[key]
                    record["entry_context"] = entry_context

            if signal_timestamp:
                record["signal_timestamp"] = signal_timestamp

            if recent_ohlcv is not None:
                record["recent_ohlcv"] = recent_ohlcv

            if raw_votes is not None:
                record["raw_votes"] = raw_votes

            if rejection_details is not None:
                record["rejection_details"] = rejection_details

            if indicator_values:
                record["indicator_values"] = indicator_values

            if sizing_context:
                record["sizing_context"] = sizing_context

            # Flexible container — this is now the preferred way to add new or less common fields
            if signal_metadata:
                record.update(signal_metadata)

            if extra_context:
                record.update(extra_context)

            records.append(record)

        # One file per day keeps things manageable while still being easy to consume
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        arm = _resolve_soak_arm(extra_context, signal_metadata)
        log_file = _get_rich_logs_dir(arm=arm) / f"paper_signals_{date_str}.jsonl"

        with open(log_file, "a", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, default=str) + "\n")

        logger.info(
            f"[RichObs] Logged {len(records)} signals → {log_file}"
        )

    except Exception as e:
        # Critical: observability must never break the trading loop
        logger.warning(f"[RichObs] Non-fatal error while logging signals: {e}")


def should_enable_rich_observability(config: Any) -> bool:
    """
    Centralized, defensive check for whether rich observability is enabled.

    Supports a few common attribute name variations during the transition
    period so callers don't need to change when we rename the flag.

    Returns False safely if config is None or the attribute is missing.
    """
    if config is None:
        return False

    # Support common name variations while we stabilize the flag name
    for attr in ("ENABLE_RICH_OBSERVABILITY", "SHADOW_MODE", "ENABLE_SHADOW_MODE"):
        if hasattr(config, attr):
            val = getattr(config, attr)
            if isinstance(val, bool):
                return val
            if isinstance(val, str):
                return val.lower() in ("true", "1", "yes", "on")

    return False