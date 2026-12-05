"""
Live/paper pre-execution signal filters — parity with backtest filter stack.

Gated by enable_execution_helpers_parity. When disabled, signals pass through unchanged.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd

from trading_bot.execution_helpers import (
    apply_smc_filtering,
    filter_signals_by_regime_strategy_blacklist,
    initialize_regime_configs,
)
from trading_bot.live_execution_adapter import signal_to_helper_dict
from trading_bot.models import Signal
from trading_bot.strategies.helpers.regime_utils import normalize_regime_key_for_sizing

logger = logging.getLogger(__name__)


_BAR_MINUTES = {
    "1m": 1,
    "3m": 3,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "2h": 120,
    "4h": 240,
    "6h": 360,
    "12h": 720,
    "1d": 1440,
}


def _resolve_bar_minutes(config: Any) -> int:
    tf = (
        getattr(config, "TIMEFRAME", None)
        or getattr(config, "BACKTEST_INTERVAL", None)
        or "15m"
    )
    return _BAR_MINUTES.get(str(tf).lower(), 15)


def _signal_bar_timestamp(ts: Any) -> Optional[pd.Timestamp]:
    if ts is None:
        return None
    try:
        parsed = pd.Timestamp(ts)
        if parsed.tzinfo is None:
            parsed = parsed.tz_localize("UTC")
        else:
            parsed = parsed.tz_convert("UTC")
        return parsed
    except Exception:
        return None


@dataclass
class LiveFilterState:
    """Persistent filter state across live/replay bars (mirrors backtest sequential cooldown)."""

    last_signal_time: Optional[pd.Timestamp] = None
    seen_bar_emissions: Set[str] = field(default_factory=set)

    def unmark_bar_emission(self, fingerprint: str) -> bool:
        """
        Drop a bar emission fingerprint so a later poll can retry the same decision.

        Used when harness fill integrity skips retriably (e.g. no_next_bar) after
        apply_live_signal_emit_once already marked the fingerprint.
        """
        if not fingerprint:
            return False
        before = len(self.seen_bar_emissions)
        self.seen_bar_emissions.discard(fingerprint)
        return len(self.seen_bar_emissions) < before


# Module-level state reused by replay harness and TradeEngine paper loop.
_live_filter_state = LiveFilterState()


def get_live_filter_state() -> LiveFilterState:
    return _live_filter_state


def reset_live_filter_state() -> None:
    _live_filter_state.last_signal_time = None
    _live_filter_state.seen_bar_emissions.clear()


def unmark_live_signal_emit_once(
    signal: Any,
    state: Optional[LiveFilterState] = None,
) -> bool:
    """Unmark emit-once fingerprint for a Signal (or signal-like object)."""
    from trading_bot.soak_metrics import _signal_fingerprint

    st = state or _live_filter_state
    fp = _signal_fingerprint(signal)
    if fp is None:
        return False
    return st.unmark_bar_emission(fp)


def unmark_live_signal_cooldown(
    signal: Any,
    state: Optional[LiveFilterState] = None,
) -> bool:
    """
    Rewind global cooldown when this signal's bar advanced last_signal_time.

    Live filters set ``last_signal_time`` before harness fill. Retriable fill
    skips (e.g. no_next_bar) must rewind or same-bar retries die on cooldown.
    """
    st = state or _live_filter_state
    if st.last_signal_time is None:
        return False
    raw_ts = getattr(signal, "timestamp", None)
    if raw_ts is None and isinstance(signal, dict):
        raw_ts = signal.get("timestamp")
    sig_ts = _signal_bar_timestamp(raw_ts)
    if sig_ts is None:
        return False
    last = st.last_signal_time
    try:
        last_ts = pd.Timestamp(last)
        if last_ts.tzinfo is None:
            last_ts = last_ts.tz_localize("UTC")
        else:
            last_ts = last_ts.tz_convert("UTC")
    except Exception:
        return False
    # Same bar (within 1s): clear so retry is not permanently blocked.
    if abs((last_ts - sig_ts).total_seconds()) <= 1.0:
        st.last_signal_time = None
        return True
    return False


def apply_live_signal_freshness_filter(
    signals: List[Signal],
    config: Any,
    *,
    now: Optional[pd.Timestamp] = None,
    soak_metrics: Any = None,
) -> List[Signal]:
    """
    Reject signals whose bar timestamp is too far behind wall clock.

    Live soak must not trade on historical replay bars (e.g. 10-day-old RSI crosses).
    """
    if not signals:
        return signals

    try:
        from trading_bot.paper_reject_log import set_active_config

        set_active_config(config)
    except Exception:
        pass

    bar_min = _resolve_bar_minutes(config)
    max_age = pd.Timedelta(minutes=bar_min * 1.5)
    ref = now or pd.Timestamp.now(tz="UTC")

    kept: List[Signal] = []
    for sig in signals:
        sig_ts = _signal_bar_timestamp(getattr(sig, "timestamp", None))
        if sig_ts is None:
            _record_filter_drop(
                soak_metrics,
                "missing_timestamp",
                symbol=sig.symbol,
                side=str(sig.side),
                strategy_name=getattr(sig, "strategy_name", "") or "",
            )
            continue
        age = ref - sig_ts
        if age > max_age:
            _record_filter_drop(
                soak_metrics,
                "stale_signal",
                symbol=sig.symbol,
                side=str(sig.side),
                strategy_name=getattr(sig, "strategy_name", "") or "",
            )
            continue
        kept.append(sig)
    return kept


def apply_live_signal_emit_once(
    signals: List[Signal],
    state: LiveFilterState,
) -> List[Signal]:
    """
    Keep the first emission per (symbol, side, 15m bar); silently skip poll re-emits.

    Live strategy polls re-surface the same bar-level decision until the bar rolls.
    """
    if not signals:
        return signals

    try:
        from trading_bot.paper_reject_log import set_active_config

        set_active_config(config)
    except Exception:
        pass

    from trading_bot.soak_metrics import _signal_fingerprint

    kept: List[Signal] = []
    for sig in signals:
        fp = _signal_fingerprint(sig)
        if fp is None:
            kept.append(sig)
            continue
        if fp in state.seen_bar_emissions:
            continue
        state.seen_bar_emissions.add(fp)
        kept.append(sig)
    return kept


def _signals_to_dicts(signals: List[Signal], regime_info: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [signal_to_helper_dict(s, regime_info) for s in signals]


def _signal_regime_key(signal_dict: Dict[str, Any], regime_info: Optional[Dict[str, Any]]) -> str:
    if signal_dict.get("layer_regime"):
        return normalize_regime_key_for_sizing(signal_dict["layer_regime"])
    raw = signal_dict.get("regime")
    if isinstance(raw, dict) and raw.get("regime"):
        return normalize_regime_key_for_sizing(raw["regime"])
    if isinstance(raw, str) and raw:
        return normalize_regime_key_for_sizing(raw)
    if regime_info:
        from trading_bot.live_execution_adapter import _resolve_regime_key

        return _resolve_regime_key(regime_info)
    return "default"


def _legacy_regime_key(canon: str) -> str:
    """Map canonical regime keys to backtest cooldown/confidence lookup keys."""
    mapping = {
        "low_vol_ranging": "low_ranging",
        "high_vol_chaos": "high_ranging",
        "bear_trend": "high_weak_trend",
        "bear_chop": "medium_ranging",
    }
    return mapping.get(canon, canon)


def apply_live_signal_cooldown(
    signal_dicts: List[Dict[str, Any]],
    config: Any,
    state: LiveFilterState,
    regime_info: Optional[Dict[str, Any]] = None,
    soak_metrics: Any = None,
) -> List[Dict[str, Any]]:
    """Global sequential cooldown — parity with backtest apply_signal_cooldown."""
    sf = getattr(config, "SIGNAL_FILTERING", {}) or {}
    yaml_cooldowns = (sf.get("cooldowns") or {}) if isinstance(sf, dict) else {}
    regime_configs = initialize_regime_configs(config)
    legacy_cooldowns = regime_configs.get("cooldowns") or {}

    kept: List[Dict[str, Any]] = []
    for sig in signal_dicts:
        ts = sig.get("timestamp")
        if ts is None:
            kept.append(sig)
            continue
        signal_time = pd.Timestamp(ts)
        canon = _signal_regime_key(sig, regime_info)
        legacy = _legacy_regime_key(canon)
        cooldown_min = yaml_cooldowns.get(
            canon,
            yaml_cooldowns.get(
                legacy,
                legacy_cooldowns.get(legacy, legacy_cooldowns.get("default", 30)),
            ),
        )
        delta = pd.Timedelta(minutes=float(cooldown_min))
        if state.last_signal_time is not None and signal_time < state.last_signal_time + delta:
            _record_filter_drop(
                soak_metrics,
                "cooldown",
                symbol=str(sig.get("symbol") or ""),
                side=str(sig.get("side") or ""),
                strategy_name=str(sig.get("strategy_name") or ""),
            )
            continue
        kept.append(sig)
        state.last_signal_time = signal_time
    return kept


_ENSEMBLE_VOTE_MIN_LEG = 0.95
_WEIGHTED_VOTE_LEG_RE = re.compile(r"(long|short)=([\d.]+)", re.IGNORECASE)


def _normalize_side_key(side: Any) -> str:
    return "LONG" if str(side).lower() in ("long", "buy") else "SHORT"


def allow_short_trading_enabled(config: Any) -> bool:
    """Whether new short positions may be opened on the live/paper execution path."""
    if config is None:
        return True
    for attr in ("ALLOW_SHORT_TRADING", "allow_short_trading"):
        if hasattr(config, attr):
            val = getattr(config, attr)
            if isinstance(val, bool):
                return val
            if isinstance(val, str):
                return val.lower() in ("true", "1", "yes", "on")
    return True


def _is_short_entry_signal(signal: Signal) -> bool:
    return str(getattr(signal, "side", "")).lower() in ("short", "sell")


def apply_allow_short_trading_filter(
    signals: List[Signal],
    config: Any,
    *,
    soak_metrics: Any = None,
) -> List[Signal]:
    """Drop short entry signals when allow_short_trading is false."""
    if not signals or allow_short_trading_enabled(config):
        return signals

    kept: List[Signal] = []
    for sig in signals:
        if _is_short_entry_signal(sig):
            _record_guard_rejection(soak_metrics, "short_trading_disabled", sig)
            continue
        kept.append(sig)
    return kept


def _resolve_live_entry_guards_config(config: Any) -> Dict[str, Any]:
    raw = getattr(config, "LIVE_ENTRY_GUARDS", None) or getattr(config, "live_entry_guards", None) or {}
    return raw if isinstance(raw, dict) else {}


def _regime_from_open_entry(entry: Dict[str, Any]) -> str:
    trade = entry.get("trade") or {}
    raw = trade.get("regime")
    if isinstance(raw, dict) and raw.get("regime"):
        return normalize_regime_key_for_sizing(raw["regime"])
    if isinstance(raw, str) and raw:
        return normalize_regime_key_for_sizing(raw)
    position = entry.get("position")
    layer = getattr(position, "layer_regime", None) if position is not None else None
    if layer:
        return normalize_regime_key_for_sizing(layer)
    return "default"


def _side_from_open_entry(entry: Dict[str, Any]) -> str:
    trade = entry.get("trade") or {}
    if trade.get("side"):
        return _normalize_side_key(trade["side"])
    position = entry.get("position")
    if position is not None and getattr(position, "side", None):
        return _normalize_side_key(position.side)
    return "LONG"


def _entry_timestamp_from_open_entry(entry: Dict[str, Any]) -> Optional[pd.Timestamp]:
    trade = entry.get("trade") or {}
    ts = trade.get("entry_timestamp") or trade.get("timestamp")
    if ts is None:
        return None
    try:
        parsed = pd.Timestamp(ts)
        if parsed.tzinfo is None:
            parsed = parsed.tz_localize("UTC")
        else:
            parsed = parsed.tz_convert("UTC")
        return parsed
    except Exception:
        return None


def _signal_regime_for_guards(
    signal: Signal,
    regime_info: Optional[Dict[str, Any]],
) -> str:
    layer = getattr(signal, "layer_regime", None)
    if layer:
        return normalize_regime_key_for_sizing(layer)
    if regime_info:
        from trading_bot.live_execution_adapter import _resolve_regime_key

        return _resolve_regime_key(regime_info)
    return "default"


def _parse_weighted_vote_active_leg(strategy_name: str, side: str) -> Optional[float]:
    if not strategy_name or "Weighted_Vote" not in strategy_name:
        return None
    side_key = side.lower()
    if side_key in ("long", "buy"):
        leg = "long"
    else:
        leg = "short"
    for match in _WEIGHTED_VOTE_LEG_RE.finditer(strategy_name):
        if match.group(1).lower() == leg:
            return float(match.group(2))
    return None


def _record_guard_rejection(
    soak_metrics: Any,
    reason: str,
    signal: Signal,
    *,
    atr_pct: Optional[float] = None,
    config: Any = None,
) -> None:
    logger.warning(
        "[LiveEntryGuards] Reject %s %s — %s (strategy=%s)",
        signal.symbol,
        signal.side,
        reason,
        getattr(signal, "strategy_name", ""),
    )
    if soak_metrics is not None and hasattr(soak_metrics, "record_rejection"):
        soak_metrics.record_rejection(reason, atr_pct=atr_pct)
    # Measurement-only structured reject stream (no strategy effect).
    try:
        from trading_bot.paper_reject_log import emit_from_signal

        extra = {"atr_pct": atr_pct} if atr_pct is not None else None
        emit_from_signal(
            signal,
            reason,
            config=config,
            filter_name=str(reason),
            source="live_entry_guards",
            extra=extra,
        )
    except Exception:
        pass
    if "cap" in str(reason).lower():
        try:
            from trading_bot.trade_notify import notify_cap_block

            notify_cap_block(signal, reason, atr_pct=atr_pct)
        except Exception:
            pass


def _record_filter_drop(
    soak_metrics: Any,
    reason: str,
    *,
    symbol: str = "",
    side: str = "",
    strategy_name: str = "",
    config: Any = None,
    regime: Any = None,
    confidence: Any = None,
) -> None:
    logger.info(
        "[LiveFilters] Dropped %s %s — %s (strategy=%s)",
        symbol,
        side,
        reason,
        strategy_name,
    )
    if soak_metrics is not None and hasattr(soak_metrics, "record_rejection"):
        soak_metrics.record_rejection(reason)
    try:
        from trading_bot.paper_reject_log import emit

        emit(
            reason=reason,
            symbol=symbol,
            side=side,
            strategy=strategy_name,
            regime=regime,
            confidence=confidence,
            filter_name=str(reason),
            source="live_filters",
            config=config,
        )
    except Exception:
        pass


def apply_live_regime_entry_guards(
    signals: List[Signal],
    config: Any,
    regime_info: Optional[Dict[str, Any]] = None,
    open_positions: Optional[List] = None,
    soak_metrics: Any = None,
    market_window: Optional[pd.DataFrame] = None,
) -> List[Signal]:
    """
    Per-regime entry caps, ensemble vote requirement, same-side cooldown/stack veto.

    RC-L2 / RC-L3 / RC-L8 — prevents bear_chop same-side stacking and solo-leg entries.
    """
    if not signals:
        return signals

    try:
        from trading_bot.paper_reject_log import set_active_config

        set_active_config(config)
    except Exception:
        pass

    guards_cfg = _resolve_live_entry_guards_config(config)
    if not guards_cfg.get("enabled"):
        return signals

    regime_rules = guards_cfg.get("regimes") or {}
    if not isinstance(regime_rules, dict) or not regime_rules:
        return signals

    from trading_bot.entry_guard_cap_count import count_same_side_symbol_toward_cap
    from trading_bot.entry_guard_scale_in import (
        _count_same_side_position_regime,
        resolve_dynamic_scale_in,
    )

    opens = list(open_positions or [])
    kept: List[Signal] = []

    global_rules = guards_cfg.get("global") or {}
    if not isinstance(global_rules, dict):
        global_rules = {}

    bear_chop_rules = regime_rules.get("bear_chop") or {}
    if not isinstance(bear_chop_rules, dict):
        bear_chop_rules = {}

    for sig in signals:
        regime_key = _signal_regime_for_guards(sig, regime_info)
        rules = regime_rules.get(regime_key)
        if not isinstance(rules, dict):
            rules = {}

        side_key = _normalize_side_key(sig.side)
        rejected = False
        sig_ts = _signal_bar_timestamp(getattr(sig, "timestamp", None)) or pd.Timestamp.now(
            tz="UTC"
        )

        conf = getattr(sig, "confidence", None)
        # Exceptional expand uses the *signal* regime rules (not always bear_chop).
        scale = resolve_dynamic_scale_in(
            rules if rules else bear_chop_rules,
            opens=opens,
            symbol=sig.symbol,
            side_key=side_key,
            signal_ts=sig_ts,
            market_window=market_window,
            config=config,
            signal_confidence=conf,
        )

        rotation_rules = global_rules.get("stale_rotation") or {}
        max_same_side_symbol = global_rules.get("max_same_side_symbol")
        if max_same_side_symbol is not None:
            symbol_cap = int(max_same_side_symbol)
            if scale.get("effective_global_symbol_cap") is not None:
                symbol_cap = int(scale["effective_global_symbol_cap"])
            same_side_symbol = count_same_side_symbol_toward_cap(
                opens,
                symbol=sig.symbol,
                side_key=side_key,
                rotation_rules=rotation_rules,
            )
            if same_side_symbol >= symbol_cap:
                from trading_bot.slot_release import attempt_slot_release_for_signal

                if attempt_slot_release_for_signal(
                    sig,
                    config=config,
                    opens=opens,
                    side_key=side_key,
                    signal_ts=sig_ts,
                    market_window=market_window,
                ):
                    logger.info(
                        "[SlotRelease] Cap block on %s %s — will release %s before entry",
                        sig.symbol,
                        sig.side,
                        sig.slot_release_position_id,
                    )
                else:
                    _record_guard_rejection(
                        soak_metrics,
                        "global_same_side_symbol_cap",
                        sig,
                        atr_pct=scale.get("atr_pct"),
                    )
                    rejected = True
            elif (
                same_side_symbol >= int(max_same_side_symbol)
                and symbol_cap > int(max_same_side_symbol)
                and not scale.get("qualified")
            ):
                _record_guard_rejection(
                    soak_metrics,
                    "global_same_side_symbol_scale_in_unqualified",
                    sig,
                )
                rejected = True

        if not rejected:
            max_same_side_total = global_rules.get("max_same_side_total")
            if max_same_side_total is not None:
                same_side_total = sum(1 for e in opens if _side_from_open_entry(e) == side_key)
                if same_side_total >= int(max_same_side_total):
                    from trading_bot.slot_release import attempt_slot_release_for_signal

                    if attempt_slot_release_for_signal(
                        sig,
                        config=config,
                        opens=opens,
                        side_key=side_key,
                        signal_ts=sig_ts,
                        market_window=market_window,
                    ):
                        logger.info(
                            "[SlotRelease] Total same-side cap — will release %s",
                            sig.slot_release_position_id,
                        )
                    else:
                        _record_guard_rejection(
                            soak_metrics,
                            "global_same_side_total_cap",
                            sig,
                        )
                        rejected = True

        if rejected:
            continue

        if not rules:
            kept.append(sig)
            continue

        open_in_regime = sum(1 for e in opens if _regime_from_open_entry(e) == regime_key)
        same_side_in_regime = sum(
            1
            for e in opens
            if _regime_from_open_entry(e) == regime_key and _side_from_open_entry(e) == side_key
        )

        max_open = rules.get("max_open_in_regime")
        scale_open = scale
        effective_open = (
            scale_open.get("effective_open_cap")
            if max_open is not None
            else None
        )
        if effective_open is not None and open_in_regime >= int(effective_open):
            from trading_bot.slot_release import attempt_slot_release_for_signal

            if attempt_slot_release_for_signal(
                sig,
                config=config,
                opens=opens,
                side_key=side_key,
                signal_ts=sig_ts,
                market_window=market_window,
            ):
                logger.info(
                    "[SlotRelease] Regime open cap %s — will release %s",
                    regime_key,
                    sig.slot_release_position_id,
                )
            else:
                _record_guard_rejection(
                    soak_metrics,
                    f"regime_max_open_{regime_key}",
                    sig,
                )
                rejected = True

        if not rejected:
            max_same_side = rules.get("max_same_side_in_regime")
            # ``scale`` already resolved for this signal's regime + confidence
            effective_same_side = (
                int(scale["effective_same_side_cap"])
                if max_same_side is not None
                else None
            )
            if (
                effective_same_side is not None
                and same_side_in_regime >= effective_same_side
            ):
                from trading_bot.slot_release import attempt_slot_release_for_signal

                if attempt_slot_release_for_signal(
                    sig,
                    config=config,
                    opens=opens,
                    side_key=side_key,
                    signal_ts=sig_ts,
                    market_window=market_window,
                ):
                    logger.info(
                        "[SlotRelease] Regime same-side cap %s — will release %s",
                        regime_key,
                        sig.slot_release_position_id,
                    )
                else:
                    _record_guard_rejection(
                        soak_metrics,
                        f"regime_same_side_cap_{regime_key}",
                        sig,
                    )
                    rejected = True
            elif (
                max_same_side is not None
                and same_side_in_regime >= int(max_same_side)
                and effective_same_side is not None
                and effective_same_side > int(max_same_side)
                and not scale.get("qualified")
            ):
                _record_guard_rejection(
                    soak_metrics,
                    f"regime_scale_in_unqualified_{regime_key}",
                    sig,
                )
                rejected = True

        if not rejected:
            count_by_pos = bool(
                bear_chop_rules.get("count_opens_by_position_regime")
                or (bear_chop_rules.get("dynamic_scale_in") or {}).get(
                    "count_opens_by_position_regime"
                )
            )
            if count_by_pos and regime_key != "bear_chop":
                same_side_bc = _count_same_side_position_regime(
                    opens, "bear_chop", side_key
                )
                scale_bc = resolve_dynamic_scale_in(
                    bear_chop_rules,
                    opens=opens,
                    symbol=sig.symbol,
                    side_key=side_key,
                    signal_ts=sig_ts,
                    market_window=market_window,
                    config=config,
                    signal_confidence=conf,
                )
                bc_cap = int(scale_bc["effective_same_side_cap"])
                base_bc = int(bear_chop_rules.get("max_same_side_in_regime", 2))
                if same_side_bc >= bc_cap:
                    _record_guard_rejection(
                        soak_metrics,
                        "regime_same_side_cap_bear_chop_position_regime",
                        sig,
                    )
                    rejected = True
                elif (
                    same_side_bc >= base_bc
                    and bc_cap > base_bc
                    and not scale_bc.get("qualified")
                ):
                    _record_guard_rejection(
                        soak_metrics,
                        "bear_chop_position_scale_in_unqualified",
                        sig,
                    )
                    rejected = True

        if not rejected and rules.get("require_ensemble_vote"):
            vote_leg = _parse_weighted_vote_active_leg(
                getattr(sig, "strategy_name", "") or "",
                sig.side,
            )
            if vote_leg is not None and vote_leg < _ENSEMBLE_VOTE_MIN_LEG:
                _record_guard_rejection(
                    soak_metrics,
                    f"ensemble_vote_partial_{regime_key}",
                    sig,
                )
                rejected = True

        if not rejected:
            cooldown_min = rules.get("same_side_cooldown_minutes")
            dyn_spacing = (rules.get("dynamic_scale_in") or {}).get("min_spacing_minutes")
            if dyn_spacing is not None and regime_key == "bear_chop":
                same_side_bc = _count_same_side_position_regime(
                    opens, "bear_chop", side_key
                )
                base_bc = int(rules.get("max_same_side_in_regime", 2))
                if same_side_bc >= base_bc:
                    cooldown_min = max(float(cooldown_min or 0), float(dyn_spacing))
            if cooldown_min is not None:
                cooldown = pd.Timedelta(minutes=float(cooldown_min))
                last_entry: Optional[pd.Timestamp] = None
                for entry in opens:
                    if _side_from_open_entry(entry) != side_key:
                        continue
                    if getattr(entry.get("position"), "symbol", None) != sig.symbol:
                        continue
                    entry_ts = _entry_timestamp_from_open_entry(entry)
                    if entry_ts is not None and (last_entry is None or entry_ts > last_entry):
                        last_entry = entry_ts
                if last_entry is not None and sig_ts < last_entry + cooldown:
                    _record_guard_rejection(
                        soak_metrics,
                        f"same_side_cooldown_{regime_key}",
                        sig,
                    )
                    rejected = True

        if not rejected:
            stack_ge = rules.get("block_same_side_when_stack_ge")
            if stack_ge is not None and same_side_in_regime >= int(stack_ge):
                _record_guard_rejection(
                    soak_metrics,
                    f"same_side_stack_block_{regime_key}",
                    sig,
                )
                rejected = True

        if not rejected:
            kept.append(sig)

    return kept


def apply_live_regime_confidence_filter(
    signal_dicts: List[Dict[str, Any]],
    config: Any,
    regime_info: Optional[Dict[str, Any]] = None,
    soak_metrics: Any = None,
) -> List[Dict[str, Any]]:
    """Filter signals below regime confidence thresholds."""
    sf = getattr(config, "SIGNAL_FILTERING", {}) or {}
    yaml_thresholds = (sf.get("confidence_thresholds") or {}) if isinstance(sf, dict) else {}
    regime_configs = initialize_regime_configs(config)
    legacy_thresholds = regime_configs.get("confidence_thresholds") or {}

    filtered = []
    for s in signal_dicts:
        canon = _signal_regime_key(s, regime_info)
        legacy = _legacy_regime_key(canon)
        min_conf = yaml_thresholds.get(
            canon,
            yaml_thresholds.get(
                legacy,
                legacy_thresholds.get(legacy, legacy_thresholds.get("default", 0.0)),
            ),
        )
        if float(s.get("confidence", 0)) >= float(min_conf):
            filtered.append(s)
        else:
            _record_filter_drop(
                soak_metrics,
                "low_confidence",
                symbol=str(s.get("symbol") or ""),
                side=str(s.get("side") or ""),
                strategy_name=str(s.get("strategy_name") or ""),
            )
    return filtered


async def _apply_structure_tp_live_filter(
    signals: List[Signal],
    config: Any,
    connector: Any,
    *,
    soak_metrics: Any = None,
    now: Optional[pd.Timestamp] = None,
) -> List[Signal]:
    """Clamp or block longs whose geo TP sits above last N-day highest close."""
    from trading_bot.structure_tp import (
        apply_structure_tp_to_prices,
        fetch_prior_nday_max_close,
        structure_meta_dict,
        structure_tp_cfg,
    )

    if not signals:
        return signals

    try:
        from trading_bot.paper_reject_log import set_active_config

        set_active_config(config)
    except Exception:
        pass
    cfg = structure_tp_cfg(config)
    if not cfg.enabled:
        return signals

    # Cache one daily structure fetch per symbol for this poll.
    struct_by_symbol: Dict[str, Optional[float]] = {}
    kept: List[Signal] = []
    for sig in signals:
        side = str(getattr(sig, "side", "") or "").lower()
        if side not in ("long", "buy"):
            kept.append(sig)
            continue
        entry = getattr(sig, "price", None)
        geo_tp = getattr(sig, "take_profit", None)
        if entry is None or geo_tp is None:
            kept.append(sig)
            continue
        sym = str(getattr(sig, "symbol", "") or "")
        if sym not in struct_by_symbol:
            try:
                struct_by_symbol[sym] = await fetch_prior_nday_max_close(
                    connector,
                    sym,
                    lookback_days=cfg.lookback_days,
                    asof=now or getattr(sig, "timestamp", None),
                )
            except Exception as exc:
                logger.warning("[StructureTP] fetch failed %s: %s", sym, exc)
                struct_by_symbol[sym] = None
        struct_px = struct_by_symbol[sym]
        # Attach for harness create (re-applies at fill price).
        try:
            setattr(sig, "structure_max_close", struct_px)
        except Exception:
            pass
        res = apply_structure_tp_to_prices(
            config=config,
            side=side,
            entry_price=float(entry),
            take_profit=float(geo_tp),
            structure_max_close=struct_px,
        )
        try:
            setattr(sig, "structure_tp", structure_meta_dict(res))
        except Exception:
            pass
        if res.action == "block":
            _record_filter_drop(
                soak_metrics,
                res.reason or "tp_structure_no_room",
                symbol=sym,
                side=str(getattr(sig, "side", "") or ""),
                strategy_name=str(getattr(sig, "strategy_name", "") or ""),
            )
            logger.info(
                "[StructureTP] block %s entry=%.2f geo_tp=%.2f structure=%s room=%.2f%%",
                sym,
                float(entry),
                float(geo_tp),
                f"{struct_px:.2f}" if struct_px else "n/a",
                100.0 * float(res.room_pct or 0),
            )
            continue
        if res.action == "clamp" and res.take_profit is not None:
            sig.take_profit = float(res.take_profit)
            logger.info(
                "[StructureTP] clamp %s entry=%.2f geo_tp=%.2f -> tp=%.2f structure=%.2f",
                sym,
                float(entry),
                float(geo_tp),
                float(res.take_profit),
                float(struct_px or 0),
            )
        kept.append(sig)
    return kept


async def apply_live_pre_execution_filters(
    signals: List[Signal],
    config: Any,
    connector: Any,
    regime_info: Optional[Dict[str, Any]] = None,
    filter_state: Optional[LiveFilterState] = None,
    open_positions: Optional[List] = None,
    soak_metrics: Any = None,
    now: Optional[pd.Timestamp] = None,
    market_window: Optional[pd.DataFrame] = None,
) -> List[Signal]:
    """
    Pre-execution filter stack: freshness → emit-once → blacklist → cooldown → confidence → SMC.

    emit-once runs here only (not in TradeEngine) so each bar fingerprint is marked once.
    No-op when enable_execution_helpers_parity is false.
    """
    if not getattr(config, "ENABLE_EXECUTION_HELPERS_PARITY", False):
        return signals
    if not signals:
        return signals

    state = filter_state or _live_filter_state
    ref_now = now
    if ref_now is None:
        import os

        if os.environ.get("PAPER_SOAK_REPLAY", "").strip().lower() in {"1", "true", "yes", "on"}:
            for sig in signals:
                sig_ts = _signal_bar_timestamp(getattr(sig, "timestamp", None))
                if sig_ts is not None:
                    ref_now = sig_ts
                    break
    signals = apply_live_signal_freshness_filter(
        signals, config, now=ref_now, soak_metrics=soak_metrics
    )
    signals = apply_live_signal_emit_once(signals, state)
    if not signals:
        return signals

    dicts = _signals_to_dicts(signals, regime_info)

    from trading_bot.execution_helpers import apply_research_entry_context_filters

    before_entry_ctx = list(dicts)
    dicts = apply_research_entry_context_filters(dicts, config, logger=logger)
    if len(dicts) < len(before_entry_ctx):
        kept_keys = {(d.get("symbol"), d.get("side")) for d in dicts}
        for dropped in before_entry_ctx:
            key = (dropped.get("symbol"), dropped.get("side"))
            if key not in kept_keys:
                _record_filter_drop(
                    soak_metrics,
                    "research_entry_context",
                    symbol=str(dropped.get("symbol") or ""),
                    side=str(dropped.get("side") or ""),
                    strategy_name=str(dropped.get("strategy_name") or ""),
                )

    blacklist = getattr(config, "REGIME_STRATEGY_BLACKLIST", {}) or {}
    before_blacklist = list(dicts)
    dicts = filter_signals_by_regime_strategy_blacklist(dicts, blacklist)
    if len(dicts) < len(before_blacklist):
        kept_keys = {(d.get("symbol"), d.get("side")) for d in dicts}
        for dropped in before_blacklist:
            key = (dropped.get("symbol"), dropped.get("side"))
            if key not in kept_keys:
                _record_filter_drop(
                    soak_metrics,
                    "regime_strategy_blacklist",
                    symbol=str(dropped.get("symbol") or ""),
                    side=str(dropped.get("side") or ""),
                    strategy_name=str(dropped.get("strategy_name") or ""),
                )
    dicts = apply_live_signal_cooldown(
        dicts, config, state, regime_info, soak_metrics=soak_metrics
    )
    dicts = apply_live_regime_confidence_filter(
        dicts, config, regime_info, soak_metrics=soak_metrics
    )

    smc_cfg = getattr(config, "SMC_FILTERS", None) or getattr(config, "smc_filters", None) or {}
    if isinstance(smc_cfg, dict) and smc_cfg.get("enabled", False):
        try:
            symbol = signals[0].symbol
            ohlcv = await connector.fetch_ohlcv(symbol, getattr(config, "TIMEFRAME", "1m"))
            df = pd.DataFrame(
                ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"]
            )
            dicts = apply_smc_filtering(dicts, df, config, logger=logger)
        except Exception as exc:
            logger.debug(f"[LiveFilters] SMC skip (non-fatal): {exc}")

    def _side_key(side: str) -> str:
        return "LONG" if str(side).lower() in ("long", "buy") else "SHORT"

    kept = {(d["symbol"], _side_key(d.get("side", ""))) for d in dicts}
    filtered = [s for s in signals if (s.symbol, _side_key(s.side)) in kept]

    from trading_bot.entry_anti_chase_filters import (
        anti_chase_enabled,
        apply_extension_guard_filter,
        apply_reentry_ceiling_filter,
    )
    from trading_bot.grc_research_filters import (
        apply_grc_defensive_rotation,
        apply_grc_structure_gate,
        build_grc_snapshot_from_df,
        fetch_grc_market_window,
        grc_research_enabled,
    )

    resolved_market_window = market_window
    grc_snapshot: Dict[str, Any] = {}
    guards_cfg = getattr(config, "LIVE_ENTRY_GUARDS", None) or {}
    bc_rules = (guards_cfg.get("regimes") or {}).get("bear_chop") or {}
    dyn_enabled = isinstance(bc_rules, dict) and (bc_rules.get("dynamic_scale_in") or {}).get(
        "enabled"
    )
    need_15m_window = (
        grc_research_enabled(config)
        or anti_chase_enabled(config)
        or dyn_enabled
    )
    if (
        need_15m_window
        and resolved_market_window is None
        and connector is not None
        and (filtered or signals)
    ):
        try:
            symbol = filtered[0].symbol if filtered else signals[0].symbol
            resolved_market_window = await fetch_grc_market_window(connector, config, symbol)
        except Exception as exc:
            logger.debug("[LiveFilters] 15m window fetch skip (non-fatal): %s", exc)

    if resolved_market_window is not None:
        grc_snapshot = build_grc_snapshot_from_df(resolved_market_window)
        if grc_snapshot.get("ready"):
            setattr(config, "_grc_last_structure_snapshot", grc_snapshot)

    if anti_chase_enabled(config) and filtered:
        before = list(filtered)
        filtered = apply_reentry_ceiling_filter(
            filtered,
            config,
            market_window=resolved_market_window,
            snapshot=grc_snapshot,
            soak_metrics=soak_metrics,
            record_drop=_record_filter_drop,
            now=ref_now,
        )
        filtered = apply_extension_guard_filter(
            filtered,
            config,
            market_window=resolved_market_window,
            snapshot=grc_snapshot,
            regime_info=regime_info,
            soak_metrics=soak_metrics,
            record_drop=_record_filter_drop,
        )
        if len(filtered) < len(before):
            logger.info(
                "[LiveFilters] anti-chase: %d -> %d signals",
                len(before),
                len(filtered),
            )

    # Structure TP: block/clamp so geo TP does not sit above last N-day highest close.
    filtered = await _apply_structure_tp_live_filter(
        filtered,
        config,
        connector,
        soak_metrics=soak_metrics,
        now=ref_now,
    )

    if grc_snapshot.get("ready") and grc_research_enabled(config):
        before_grc = list(filtered)
        filtered = apply_grc_structure_gate(
            filtered,
            config,
            grc_snapshot,
            soak_metrics=soak_metrics,
            record_drop=_record_filter_drop,
        )
        filtered = apply_grc_defensive_rotation(
            filtered,
            config,
            grc_snapshot,
            soak_metrics=soak_metrics,
            record_drop=_record_filter_drop,
        )
        if len(filtered) < len(before_grc):
            logger.info(
                "[LiveFilters] GRC filters: %d -> %d signals",
                len(before_grc),
                len(filtered),
            )

    from trading_bot.micro_confirmation import (
        apply_micro_confirmation_filters,
        micro_confirmation_enabled,
    )

    micro_service = getattr(config, "_micro_confirmation_service", None)
    if micro_confirmation_enabled(config) and micro_service is not None:
        filtered = await apply_micro_confirmation_filters(
            filtered,
            config,
            connector,
            micro_service,
            open_positions=open_positions,
            regime_info=regime_info,
            soak_metrics=soak_metrics,
        )

    filtered = apply_allow_short_trading_filter(
        filtered,
        config,
        soak_metrics=soak_metrics,
    )

    filtered = apply_live_regime_entry_guards(
        filtered,
        config,
        regime_info,
        open_positions=open_positions,
        soak_metrics=soak_metrics,
        market_window=resolved_market_window,
    )
    return filtered