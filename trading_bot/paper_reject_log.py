"""Structured paper-reject JSONL (measurement only — no strategy effect).

Preferred path: logs/paper_rich/<arm>/paper_rejects_YYYYMMDD.jsonl
Schema: docs aligned with logs/champion_decision_mining/P3_reject_schema.md

Enable via:
  - config.PAPER_REJECT_JSONL = {enabled: true, arm: ...}
  - env PAPER_REJECT_JSONL=1
  - env PAPER_REJECT_JSONL_DIR=/path/to/dir
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_ROOT = Path(__file__).resolve().parents[1]
_active_config: Any = None


def set_active_config(config: Any) -> None:
    """Bind process config so emit() works without threading config through every call."""
    global _active_config
    if config is not None:
        _active_config = config


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cfg_dict(config: Any) -> Dict[str, Any]:
    if config is None:
        config = _active_config
    if config is None:
        return {}
    raw = getattr(config, "PAPER_REJECT_JSONL", None)
    if raw is None:
        raw = getattr(config, "paper_reject_jsonl", None)
    if isinstance(raw, dict):
        return raw
    return {}


def is_enabled(config: Any = None) -> bool:
    env = os.environ.get("PAPER_REJECT_JSONL", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False
    if os.environ.get("PAPER_REJECT_JSONL_DIR"):
        return True
    cfg = _cfg_dict(config)
    if cfg:
        return bool(cfg.get("enabled", False))
    return False


def resolve_dir(config: Any = None) -> Optional[Path]:
    env_dir = os.environ.get("PAPER_REJECT_JSONL_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    cfg = _cfg_dict(config)
    if cfg.get("dir"):
        return Path(str(cfg["dir"]))
    cfg_config = config if config is not None else _active_config
    arm = (
        cfg.get("arm")
        or getattr(cfg_config, "PAPER_SOAK_ARM", None)
        or getattr(cfg_config, "paper_soak_arm", None)
        or os.environ.get("PAPER_SOAK_ARM")
        or "champion_bc72h_progress_dynamic"
    )
    return _ROOT / "logs" / "paper_rich" / str(arm)


def emit(
    *,
    reason: str,
    symbol: str = "",
    side: str = "",
    strategy: str = "",
    regime: Any = None,
    confidence: Any = None,
    filter_step: Optional[int] = None,
    filter_name: str = "",
    source: str = "live_signal_filters",
    config: Any = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Optional[Path]:
    """Append one reject record. Fail-soft (never raises into trading path)."""
    try:
        if config is not None:
            set_active_config(config)
        if not is_enabled(config):
            return None
        out_dir = resolve_dir(config)
        if out_dir is None:
            return None
        out_dir.mkdir(parents=True, exist_ok=True)
        day = datetime.now(timezone.utc).strftime("%Y%m%d")
        path = out_dir / f"paper_rejects_{day}.jsonl"

        if isinstance(regime, dict):
            regime_label = regime.get("regime") or regime.get("hmm_label")
            hmm_label = regime.get("hmm_label")
        else:
            regime_label = regime
            hmm_label = None

        row: Dict[str, Any] = {
            "ts": _now_iso(),
            "symbol": symbol,
            "side": str(side or "").lower(),
            "regime": regime_label,
            "hmm_label": hmm_label,
            "conf": float(confidence) if confidence is not None else None,
            "strategy": strategy or "",
            "filter_step": filter_step,
            "filter_name": filter_name or reason,
            "reason": str(reason).split("(")[0].strip(),
            "source": source,
        }
        if extra:
            row.update(extra)

        line = json.dumps(row, default=str) + "\n"
        with _lock:
            with path.open("a") as f:
                f.write(line)
        return path
    except Exception as exc:  # noqa: BLE001 — measurement must never break trading
        logger.debug("paper_reject_log emit failed: %s", exc)
        return None


def emit_from_signal(
    signal: Any,
    reason: str,
    *,
    config: Any = None,
    filter_step: Optional[int] = None,
    filter_name: str = "",
    source: str = "live_signal_filters",
    extra: Optional[Dict[str, Any]] = None,
) -> Optional[Path]:
    regime = getattr(signal, "regime", None)
    if regime is None and isinstance(signal, dict):
        regime = signal.get("regime")
    return emit(
        reason=reason,
        symbol=str(getattr(signal, "symbol", None) or (signal.get("symbol") if isinstance(signal, dict) else "") or ""),
        side=str(getattr(signal, "side", None) or (signal.get("side") if isinstance(signal, dict) else "") or ""),
        strategy=str(
            getattr(signal, "strategy_name", None)
            or getattr(signal, "strategy", None)
            or (signal.get("strategy_name") if isinstance(signal, dict) else None)
            or (signal.get("strategy") if isinstance(signal, dict) else None)
            or ""
        ),
        regime=regime,
        confidence=getattr(signal, "confidence", None)
        if not isinstance(signal, dict)
        else signal.get("confidence"),
        filter_step=filter_step,
        filter_name=filter_name or reason,
        source=source,
        config=config,
        extra=extra,
    )
