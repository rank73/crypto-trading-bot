"""Runtime counters for Phase A paper soak monitoring."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Set

import pandas as pd

_PRIMARY_BAR_MINUTES = 15


CUMULATIVE_COUNTER_KEYS = (
    "signals_batches",
    "signals_in",
    "entries_attempted",
    "entries_opened",
    "exits_triggered",
    "rejections_risk",
    "rejections_rate_limit",
    "rejections_max_concurrent",
    "rejections_low_confidence",
    "rejections_duplicate_side",
    "rejections_order_size",
    "rejections_other",
    "connector_errors",
    "loop_errors",
)

# Poll-noise drops from closed-bar freshness; exclude from economic rejection rate.
_POLL_NOISE_REJECTION_REASONS = frozenset({"stale_signal", "missing_timestamp"})



def _bar_open_timestamp(ts: Any, bar_minutes: int = _PRIMARY_BAR_MINUTES) -> Optional[pd.Timestamp]:
    """Normalize a signal timestamp to UTC bar open."""
    if ts is None:
        return None
    try:
        parsed = pd.Timestamp(ts)
        if parsed.tzinfo is None:
            parsed = parsed.tz_localize("UTC")
        else:
            parsed = parsed.tz_convert("UTC")
        minute_bucket = (parsed.minute // bar_minutes) * bar_minutes
        return parsed.replace(minute=minute_bucket, second=0, microsecond=0, nanosecond=0)
    except Exception:
        return None


def _signal_fingerprint(signal: Any) -> Optional[str]:
    symbol = str(getattr(signal, "symbol", "") or "").strip()
    side = str(getattr(signal, "side", "") or "").strip().lower()
    bar_ts = _bar_open_timestamp(getattr(signal, "timestamp", None))
    if not symbol or not side or bar_ts is None:
        return None
    return f"{symbol}|{side}|{bar_ts.isoformat()}"


@dataclass
class SoakMetrics:
    """Increment-only counters; safe to read from status snapshot."""

    signals_batches: int = 0
    signals_in: int = 0
    entries_attempted: int = 0
    entries_opened: int = 0
    exits_triggered: int = 0
    rejections_risk: int = 0
    rejections_rate_limit: int = 0
    rejections_max_concurrent: int = 0
    rejections_low_confidence: int = 0
    rejections_duplicate_side: int = 0
    rejections_order_size: int = 0
    rejections_other: int = 0
    connector_errors: int = 0
    loop_errors: int = 0
    partial_fills: int = 0
    slot_releases: int = 0
    rejection_reason_counts: Dict[str, int] = field(default_factory=dict)
    last_cap_block_atr_pct: Optional[float] = None

    _hourly_errors: list = field(default_factory=list, repr=False)
    _persisted_base: Dict[str, int] = field(default_factory=dict, repr=False)
    _seen_signal_fps: Set[str] = field(default_factory=set, repr=False)

    def apply_persisted_base(self, data: dict) -> None:
        """Restore cumulative bases from ledger ops_counters after restart."""
        self._persisted_base = {
            key: int(data.get(key) or 0) for key in CUMULATIVE_COUNTER_KEYS
        }

    def cumulative_value(self, key: str) -> int:
        return int(self._persisted_base.get(key, 0)) + int(getattr(self, key, 0))

    def cumulative_dict(self) -> Dict[str, int]:
        return {key: self.cumulative_value(key) for key in CUMULATIVE_COUNTER_KEYS}

    def record_rejection(self, reason: str, *, atr_pct: Optional[float] = None) -> None:
        reason_key = str(reason).split("(")[0].strip()
        self.rejection_reason_counts[reason_key] = (
            int(self.rejection_reason_counts.get(reason_key, 0)) + 1
        )
        if reason_key == "global_same_side_symbol_cap" and atr_pct is not None:
            self.last_cap_block_atr_pct = float(atr_pct)

        key = reason.lower()
        if "risk" in key or "drawdown" in key or "circuit" in key:
            self.rejections_risk += 1
        elif "rate" in key:
            self.rejections_rate_limit += 1
        elif "max concurrent" in key or "concurrent" in key:
            self.rejections_max_concurrent += 1
        elif "confidence" in key:
            self.rejections_low_confidence += 1
        elif "duplicate" in key or "already opened" in key or "re-entry" in key:
            self.rejections_duplicate_side += 1
        elif "order size" in key or "validation" in key:
            self.rejections_order_size += 1
        else:
            self.rejections_other += 1

    def record_loop_error(self) -> None:
        self.loop_errors += 1

    def record_connector_error(self) -> None:
        self.connector_errors += 1

    def record_partial_fill(self) -> None:
        self.partial_fills += 1

    def record_slot_release(self) -> None:
        self.slot_releases += 1

    def record_signals_emitted(self, signals: list) -> int:
        """Count unique actionable signals per bar fingerprint within the session."""
        new_count = 0
        for sig in signals or []:
            fp = _signal_fingerprint(sig)
            if fp is None or fp in self._seen_signal_fps:
                continue
            self._seen_signal_fps.add(fp)
            new_count += 1
        self.signals_in += new_count
        return new_count

    def reset_session_seen_signals(self) -> None:
        """Clear per-session signal fingerprints (for tests)."""
        self._seen_signal_fps.clear()

    def rejection_total(self) -> int:
        return (
            self.rejections_risk
            + self.rejections_rate_limit
            + self.rejections_max_concurrent
            + self.rejections_low_confidence
            + self.rejections_duplicate_side
            + self.rejections_order_size
            + self.rejections_other
        )

    def poll_noise_rejection_total(self) -> int:
        """Rejections attributable to poll/freshness noise only."""
        counts = self.rejection_reason_counts or {}
        return sum(int(counts.get(reason) or 0) for reason in _POLL_NOISE_REJECTION_REASONS)

    def economic_rejection_total(self) -> int:
        """All rejections minus poll-noise reasons (stale_signal, missing_timestamp)."""
        return max(0, self.rejection_total() - self.poll_noise_rejection_total())

    def signal_funnel(self) -> Dict[str, Any]:
        """
        Honest conversion chain for analyst dashboards.

        signals_unique_15m: deduped bar-level decisions (authoritative frequency).
        signals_poll_batches: engine polls that returned a deferred signal (overcounts).
        """
        unique = int(self.signals_in)
        batches = int(self.signals_batches)
        attempted = int(self.entries_attempted)
        opened = int(self.entries_opened)
        return {
            "signals_unique_15m": unique,
            "signals_poll_batches": batches,
            "poll_to_unique_ratio": round(batches / max(unique, 1), 2),
            "entries_attempted": attempted,
            "entries_opened": opened,
            "unique_to_entry_pct": round(100 * opened / max(unique, 1), 2),
            "attempt_to_open_pct": round(100 * opened / max(attempted, 1), 2),
            "rejections_total": self.rejection_total(),
        }

    def to_dict(self) -> Dict[str, Any]:
        total_rej = self.rejection_total()
        economic_rej = self.economic_rejection_total()
        signals = max(self.signals_in, 1)
        attempted = max(self.entries_attempted, 1)
        base = {
            "signals_batches": self.signals_batches,
            "signals_in": self.signals_in,
            "signals_unique_15m": self.signals_in,
            "entries_attempted": self.entries_attempted,
            "entries_opened": self.entries_opened,
            "exits_triggered": self.exits_triggered,
            "rejections_total": total_rej,
            "rejections_economic": economic_rej,
            "rejections_poll_noise": self.poll_noise_rejection_total(),
            "rejections_risk": self.rejections_risk,
            "rejections_rate_limit": self.rejections_rate_limit,
            "rejections_max_concurrent": self.rejections_max_concurrent,
            "rejections_low_confidence": self.rejections_low_confidence,
            "rejections_duplicate_side": self.rejections_duplicate_side,
            "rejections_order_size": self.rejections_order_size,
            "rejections_other": self.rejections_other,
            # Economic rate: exclude poll-noise (stale_signal / missing_timestamp).
            "rejection_rate_pct": round(100 * economic_rej / signals, 2),
            # Full rate including poll-noise (historical / debug).
            "rejection_rate_all_pct": round(100 * total_rej / signals, 2),
            "rejection_rate_vs_attempts_pct": round(
                100 * economic_rej / attempted, 2
            ),
            "connector_errors": self.connector_errors,
            "loop_errors": self.loop_errors,
            "partial_fills": self.partial_fills,
            "slot_releases": self.slot_releases,
            "rejection_reason_counts": dict(self.rejection_reason_counts),
            "last_cap_block_atr_pct": self.last_cap_block_atr_pct,
        }
        base["signal_funnel"] = self.signal_funnel()
        return base
