"""
LiveRegimeService — canonical 4-state HMM labels for paper/live paths.

Replaces legacy detect_regime() vol/trend composite names (medium_ranging,
high_ranging, sideways_down) with harness-aligned HMM taxonomy:
bear_chop, bear_trend, high_vol_chaos, low_vol_ranging.

Gated by enable_live_hmm_regime (default false); legacy path unchanged when off.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from trading_bot.regime_hmm import HMMRegimeDetector
from trading_bot.strategies.helpers.regime_utils import map_hmm_label_to_regime

logger = logging.getLogger(__name__)

DEFAULT_MODEL_PATH = "models/hmm_regime_model.pkl"
DEFAULT_SCALER_PATH = "models/hmm_regime_scaler.pkl"
_CONNECTOR_OHLCV_MAX = 1000
_REGIME_HMM_MIN_BARS = 200
_SOFT_FAILURE_REASONS = frozenset({"insufficient_bars", "nan_label", "warmup"})

_CANONICAL_VOL_TREND: Dict[str, tuple] = {
    "bear_chop": ("low", "ranging"),
    "bear_trend": ("medium", "strong_trend"),
    "high_vol_chaos": ("high", "ranging"),
    "low_vol_ranging": ("low", "ranging"),
}

_SERVICE_SINGLETON: Optional["LiveRegimeService"] = None


def should_enable_live_hmm_regime(config: Any) -> bool:
    if config is None:
        return False
    return bool(
        getattr(config, "ENABLE_LIVE_HMM_REGIME", False)
        or getattr(config, "enable_live_hmm_regime", False)
    )


def hmm_label_to_regime_info(hmm_label: Any) -> Dict[str, Any]:
    """Build a regime dict compatible with StrategyManager / execution helpers."""
    if hmm_label is None or (isinstance(hmm_label, float) and np.isnan(hmm_label)):
        regime_name = "low_vol_ranging"
        label_int = 3
    else:
        try:
            label_int = int(hmm_label)
        except (TypeError, ValueError):
            label_int = 3
        regime_name = map_hmm_label_to_regime(label_int)

    vol_state, trend_state = _CANONICAL_VOL_TREND.get(regime_name, ("medium", "ranging"))
    return {
        "hmm_label": label_int,
        "regime": regime_name,
        "vol_state": vol_state,
        "trend_state": trend_state,
        "source": "hmm_live",
    }


def attach_regime_to_signals(signals: List[Any], regime_info: Optional[Dict[str, Any]]) -> None:
    if not regime_info:
        return
    regime_name = regime_info.get("regime")
    hmm_label = regime_info.get("hmm_label")
    for sig in signals:
        if regime_name is not None:
            sig.regime = regime_name
        if hmm_label is not None:
            sig.hmm_label = hmm_label


class LiveRegimeService:
    """Thin live wrapper around HMMRegimeDetector for paper/live decision cycle."""

    def __init__(self, config: Any = None):
        self.config = config
        self.refresh_bars = int(
            getattr(config, "LIVE_HMM_REFRESH_BARS", 8000) if config else 8000
        )
        self.stability_bars = int(
            getattr(config, "LIVE_HMM_STABILITY_BARS", 1) if config else 1
        )
        self.circuit_failure_threshold = int(
            getattr(config, "LIVE_HMM_CIRCUIT_FAILURE_THRESHOLD", 5) if config else 5
        )
        self.circuit_cooldown_sec = int(
            getattr(config, "LIVE_HMM_CIRCUIT_COOLDOWN_SEC", 300) if config else 300
        )
        model_path = (
            getattr(config, "HMM_MODEL_PATH", DEFAULT_MODEL_PATH) if config else DEFAULT_MODEL_PATH
        )
        scaler_path = (
            getattr(config, "HMM_SCALER_PATH", DEFAULT_SCALER_PATH) if config else DEFAULT_SCALER_PATH
        )

        self.detector: Optional[HMMRegimeDetector] = None
        self._detector_load_attempted = False
        self.last_regime: Optional[Dict[str, Any]] = None
        self._pending_label: Optional[int] = None
        self._pending_count = 0
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

        self._init_detector(model_path, scaler_path)

    def _init_detector(self, model_path: str, scaler_path: str) -> None:
        self._detector_load_attempted = True
        try:
            if not os.path.exists(model_path):
                logger.warning("LiveRegimeService: HMM model not found at %s", model_path)
                return
            self.detector = HMMRegimeDetector(model_path=model_path, scaler_path=scaler_path)
            if self.detector.model is None:
                self.detector.load_model(model_path, scaler_path)
            logger.info("LiveRegimeService: HMM detector ready")
        except Exception as exc:
            logger.warning("LiveRegimeService init failed: %s", exc)
            self.detector = None

    def is_ready(self) -> bool:
        return self.detector is not None and getattr(self.detector, "model", None) is not None

    def is_circuit_open(self) -> bool:
        return time.time() < self._circuit_open_until

    def _record_hmm_failure(self, reason: str) -> None:
        if reason in _SOFT_FAILURE_REASONS or reason.startswith("insufficient_bars"):
            logger.debug("LiveRegimeService warmup (%s)", reason)
            return
        self._consecutive_failures += 1
        logger.warning(
            "LiveRegimeService failure (%s): %d consecutive",
            reason,
            self._consecutive_failures,
        )
        if self._consecutive_failures >= self.circuit_failure_threshold:
            self._circuit_open_until = time.time() + self.circuit_cooldown_sec
            logger.warning(
                "LiveRegimeService circuit breaker open for %ds after %d failures",
                self.circuit_cooldown_sec,
                self._consecutive_failures,
            )

    def _apply_stability(self, raw_label: int) -> int:
        if self.stability_bars <= 1:
            return raw_label
        if self.last_regime is None:
            return raw_label
        current = self.last_regime.get("hmm_label")
        if raw_label == current:
            return raw_label
        if raw_label == self._pending_label:
            self._pending_count += 1
        else:
            self._pending_label = raw_label
            self._pending_count = 1
        if self._pending_count >= self.stability_bars:
            return raw_label
        return int(current) if current is not None else raw_label

    def _normalize_ohlcv(self, df: pd.DataFrame) -> pd.DataFrame:
        if df is None or len(df) == 0:
            return df
        out = df.copy()
        if "timestamp" in out.columns and not isinstance(out.index, pd.DatetimeIndex):
            out = out.set_index("timestamp")
        if not isinstance(out.index, pd.DatetimeIndex):
            out.index = pd.to_datetime(out.index, errors="coerce")
        out = out.sort_index()
        required = ["open", "high", "low", "close", "volume"]
        missing = [c for c in required if c not in out.columns]
        if missing:
            raise ValueError(f"OHLCV missing columns: {missing}")
        return out

    def predict_from_dataframe(
        self,
        df: pd.DataFrame,
        interval: str = "15m",
    ) -> Optional[Dict[str, Any]]:
        if self.is_circuit_open():
            held = dict(self.last_regime or hmm_label_to_regime_info(3))
            held["circuit_breaker_active"] = True
            held["source"] = "circuit_breaker_hold"
            return held

        if not self.is_ready():
            self._record_hmm_failure("detector_unavailable")
            return self._legacy_fallback()

        try:
            norm = self._normalize_ohlcv(df)
            min_bars = int(
                getattr(self.config, "LIVE_HMM_MIN_BARS", _REGIME_HMM_MIN_BARS)
                if self.config
                else _REGIME_HMM_MIN_BARS
            )
            if len(norm) < min_bars:
                self._record_hmm_failure("insufficient_bars")
                return self._legacy_fallback()

            window = norm.iloc[-self.refresh_bars :] if len(norm) > self.refresh_bars else norm
            labels = self.detector.predict_regime_per_candle(window, target_interval=interval)
            raw_label = labels.iloc[-1]
            if pd.isna(raw_label):
                self._record_hmm_failure("nan_label")
                return self._legacy_fallback()

            stable_label = self._apply_stability(int(raw_label))
            info = hmm_label_to_regime_info(stable_label)
            info["n_bars_used"] = len(window)
            info["interval"] = interval
            self.last_regime = info
            self._consecutive_failures = 0
            self._pending_label = None
            self._pending_count = 0
            return info
        except Exception as exc:
            logger.debug("LiveRegimeService.predict_from_dataframe error: %s", exc)
            self._record_hmm_failure(str(exc))
            return self._legacy_fallback()

    def refresh(self, recent_ohlcv: pd.DataFrame, interval: str = "15m") -> Dict[str, Any]:
        result = self.predict_from_dataframe(recent_ohlcv, interval=interval)
        return result or self._legacy_fallback()

    def _legacy_fallback(self) -> Dict[str, Any]:
        if self.last_regime:
            held = dict(self.last_regime)
            held["source"] = "fallback_hold"
            return held
        return hmm_label_to_regime_info(3)

    async def _fetch_ohlcv_capped(
        self,
        connector: Any,
        symbol: str,
        timeframe: str,
        limit: int,
    ) -> list:
        capped = min(int(limit), _CONNECTOR_OHLCV_MAX)
        return await connector.fetch_ohlcv(symbol, timeframe, limit=capped)

    def get_status(self) -> Dict[str, Any]:
        return {
            "ready": self.is_ready(),
            "circuit_open": self.is_circuit_open(),
            "consecutive_failures": self._consecutive_failures,
            "refresh_bars": self.refresh_bars,
            "last_regime": self.last_regime,
        }


def get_live_regime_service(config: Any = None) -> LiveRegimeService:
    global _SERVICE_SINGLETON
    if _SERVICE_SINGLETON is None or (config is not None and _SERVICE_SINGLETON.config is not config):
        _SERVICE_SINGLETON = LiveRegimeService(config)
    return _SERVICE_SINGLETON


def reset_live_regime_service() -> None:
    """Clear singleton and HMM prediction cache (fresh soak / restart)."""
    global _SERVICE_SINGLETON
    _SERVICE_SINGLETON = None
    try:
        HMMRegimeDetector.clear_cache()
    except Exception:
        pass