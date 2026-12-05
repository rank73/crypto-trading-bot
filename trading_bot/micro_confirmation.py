"""
Micro confirmation layer — 1m / WebSocket overlay on fixed 15m decision grid.

Primary signals stay on exchange-aligned 15m bars (TIMEFRAME). Micro data may:
  - veto or resize entries at 15m close (filter_at_close)
  - track intrabar health during the forming 15m bar (no early entry)

Does NOT redefine the 15m window or generate primary signals.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from trading_bot.models import Signal

logger = logging.getLogger(__name__)

PRIMARY_BAR_MINUTES = 15
MICRO_INTERVAL = "1m"


def normalize_symbol_key(symbol: str) -> str:
    """Canonical key for WS (BTCUSDT) and watchlist (BTC/USDT) symbols."""
    text = str(symbol or "").upper().strip()
    if ":" in text:
        text = text.split(":", 1)[0]
    return text.replace("/", "")


def micro_confirmation_enabled(config: Any) -> bool:
    mc = getattr(config, "MICRO_CONFIRMATION", None) or {}
    return bool(mc.get("enabled", False))


def _mc_cfg(config: Any) -> Dict[str, Any]:
    return getattr(config, "MICRO_CONFIRMATION", None) or {}


def floor_to_primary_bar(ts: datetime, bar_minutes: int = PRIMARY_BAR_MINUTES) -> datetime:
    """Exchange-style UTC bar floor (15m grid)."""
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    minute_bucket = (ts.minute // bar_minutes) * bar_minutes
    return ts.replace(minute=minute_bucket, second=0, microsecond=0)


def is_on_primary_bar_close(
    signal_ts: Optional[datetime],
    now: Optional[datetime] = None,
    *,
    bar_minutes: int = PRIMARY_BAR_MINUTES,
    grace_seconds: int = 120,
) -> bool:
    """
    True when wall-clock is within grace after the signal bar's close.

    Integrity freeze (A2-003): pipeline timestamps are **bar open times**.
    The previous implementation compared signal_ts to floor(signal_ts) so
    delta≈0 always and the gate was a no-op. Correct rule:

        bar_close = bar_open + bar_minutes
        0 <= (now - bar_close) <= grace_seconds
    """
    if signal_ts is None:
        return False
    now = now or datetime.now(timezone.utc)
    if signal_ts.tzinfo is None:
        signal_ts = signal_ts.replace(tzinfo=timezone.utc)
    else:
        signal_ts = signal_ts.astimezone(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    else:
        now = now.astimezone(timezone.utc)
    bar_open = floor_to_primary_bar(signal_ts, bar_minutes)
    bar_close = bar_open + timedelta(minutes=int(bar_minutes))
    delta_s = (now - bar_close).total_seconds()
    return 0 <= delta_s <= float(grace_seconds)


@dataclass
class MicroVerdict:
    action: str  # pass | veto | reduce
    size_multiplier: float = 1.0
    reasons: List[str] = field(default_factory=list)
    spread_bps: Optional[float] = None
    momentum_ok: Optional[bool] = None
    intrabar_health: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "size_multiplier": round(self.size_multiplier, 4),
            "reasons": self.reasons,
            "spread_bps": self.spread_bps,
            "momentum_ok": self.momentum_ok,
            "intrabar_health": self.intrabar_health,
        }


@dataclass
class SymbolMicroState:
    last_price: float = 0.0
    bid_price: float = 0.0
    ask_price: float = 0.0
    ws_updated_at: Optional[datetime] = None
    primary_bar_open: Optional[datetime] = None
    intrabar_health: float = 1.0
    intrabar_label: str = "unknown"
    last_1m_fetch_at: Optional[datetime] = None
    last_verdict: Optional[Dict[str, Any]] = None
    vetoes: int = 0
    reduces: int = 0
    passes: int = 0


class MicroConfirmationService:
    """Stateful micro overlay; attach one instance per TradeEngine."""

    def __init__(self, config: Any) -> None:
        self.config = config
        self._cfg = _mc_cfg(config)
        self._states: Dict[str, SymbolMicroState] = {}
        self._primary_minutes = int(
            self._cfg.get("primary_bar_minutes", PRIMARY_BAR_MINUTES)
        )

    def _state(self, symbol: str) -> SymbolMicroState:
        key = normalize_symbol_key(symbol)
        if key not in self._states:
            self._states[key] = SymbolMicroState()
        return self._states[key]

    def on_ws_tick(self, payload: Dict[str, Any]) -> None:
        if not payload:
            return
        symbol = normalize_symbol_key(payload.get("symbol", ""))
        st = self._state(symbol)
        st.last_price = float(payload.get("last_price") or st.last_price or 0)
        st.bid_price = float(payload.get("bid_price") or st.bid_price or 0)
        st.ask_price = float(payload.get("ask_price") or st.ask_price or 0)
        st.ws_updated_at = datetime.now(timezone.utc)

    def status_snapshot(self) -> Dict[str, Any]:
        per_symbol = {}
        for sym, st in self._states.items():
            per_symbol[sym] = {
                "intrabar_health": round(st.intrabar_health, 4),
                "intrabar_label": st.intrabar_label,
                "last_price": st.last_price,
                "spread_bps": self._spread_bps(st),
                "last_verdict": st.last_verdict,
                "counts": {
                    "pass": st.passes,
                    "veto": st.vetoes,
                    "reduce": st.reduces,
                },
            }
        return {
            "enabled": True,
            "mode": self._cfg.get("mode", "filter_at_close"),
            "primary_bar_minutes": self._primary_minutes,
            "micro_interval": self._cfg.get("micro_interval", MICRO_INTERVAL),
            "per_symbol": per_symbol,
        }

    def _spread_bps(self, st: SymbolMicroState) -> Optional[float]:
        if st.bid_price > 0 and st.ask_price > 0:
            mid = (st.bid_price + st.ask_price) / 2.0
            if mid > 0:
                return round((st.ask_price - st.bid_price) / mid * 10000, 2)
        if st.last_price > 0:
            return None
        return None

    async def seed_tickers_from_connector(
        self,
        connector: Any,
        symbols: List[str],
    ) -> None:
        """Fallback when WS is down — REST ticker feeds spread/last for micro layer."""
        for symbol in symbols:
            try:
                ticker = await connector.fetch_ticker(symbol)
                last = float(
                    ticker.get("last")
                    or ticker.get("last_price")
                    or ticker.get("close")
                    or 0
                )
                bid = float(ticker.get("bid") or ticker.get("bid_price") or last or 0)
                ask = float(ticker.get("ask") or ticker.get("ask_price") or last or 0)
                if last <= 0:
                    continue
                self.on_ws_tick(
                    {
                        "symbol": normalize_symbol_key(symbol),
                        "last_price": last,
                        "bid_price": bid if bid > 0 else last,
                        "ask_price": ask if ask > 0 else last,
                    }
                )
            except Exception as exc:
                logger.debug("[MicroConfirm] ticker seed %s: %s", symbol, exc)

    async def refresh_intrabar(
        self,
        connector: Any,
        symbols: List[str],
    ) -> None:
        """Lightweight 1m poll during forming primary bar — no entry timing change."""
        await self.seed_tickers_from_connector(connector, symbols)
        if not self._cfg.get("intrabar_monitor", True):
            return
        micro_tf = str(self._cfg.get("micro_interval", MICRO_INTERVAL))
        lookback = int(self._cfg.get("intrabar_1m_lookback", 20))
        now = datetime.now(timezone.utc)
        bar_open = floor_to_primary_bar(now, self._primary_minutes)

        for symbol in symbols:
            st = self._state(symbol)
            st.primary_bar_open = bar_open
            try:
                raw = await connector.fetch_ohlcv(symbol, micro_tf, limit=lookback)
                df = pd.DataFrame(
                    raw, columns=["timestamp", "open", "high", "low", "close", "volume"]
                )
                if df.empty:
                    continue
                from trading_bot.ohlcv_time import parse_ohlcv_timestamps

                df["timestamp"] = parse_ohlcv_timestamps(df["timestamp"])
                df = df.dropna(subset=["timestamp"])
                bar_open_ts = pd.Timestamp(bar_open)
                in_bar = df[df["timestamp"] >= bar_open_ts]
                if len(in_bar) < 2:
                    st.intrabar_health = 1.0
                    st.intrabar_label = "warming"
                    continue
                closes = in_bar["close"].astype(float)
                up = int((closes.diff().dropna() > 0).sum())
                down = int((closes.diff().dropna() < 0).sum())
                total = max(up + down, 1)
                bull_ratio = up / total
                bar_ret = (closes.iloc[-1] - closes.iloc[0]) / closes.iloc[0] if closes.iloc[0] else 0
                if bar_ret > 0.001 and bull_ratio >= 0.55:
                    st.intrabar_health = min(1.0, 0.7 + bull_ratio * 0.3)
                    st.intrabar_label = "building_long"
                elif bar_ret < -0.001 and bull_ratio <= 0.45:
                    st.intrabar_health = min(1.0, 0.7 + (1 - bull_ratio) * 0.3)
                    st.intrabar_label = "building_short"
                elif abs(bar_ret) < 0.0005:
                    st.intrabar_health = 0.85
                    st.intrabar_label = "flat"
                else:
                    st.intrabar_health = 0.55
                    st.intrabar_label = "choppy"
                st.last_1m_fetch_at = now
            except Exception as exc:
                logger.debug("[MicroConfirm] intrabar refresh %s: %s", symbol, exc)

    def _momentum_into_close(
        self,
        df_1m: pd.DataFrame,
        side: str,
        *,
        bars: int,
    ) -> Tuple[bool, List[str]]:
        reasons: List[str] = []
        if df_1m is None or len(df_1m) < bars + 1:
            return True, ["momentum_insufficient_data"]
        closes = df_1m["close"].astype(float).tail(bars + 1)
        rets = closes.diff().dropna()
        if rets.empty:
            return True, ["momentum_flat"]
        side_l = str(side).lower()
        if side_l in ("long", "buy"):
            ok = float(rets.mean()) >= 0
            if not ok:
                reasons.append("micro_momentum_against_long")
            return ok, reasons
        ok = float(rets.mean()) <= 0
        if not ok:
            reasons.append("micro_momentum_against_short")
        return ok, reasons

    async def evaluate_signal(
        self,
        signal: Signal,
        connector: Any,
        now: Optional[datetime] = None,
    ) -> MicroVerdict:
        """At-close micro filter for one 15m signal. Does not shift bar timing."""
        cfg = self._cfg
        symbol = signal.symbol
        st = self._state(symbol)
        side = signal.side
        reasons: List[str] = []
        ref_now = now or datetime.now(timezone.utc)

        if cfg.get("require_close_alignment", True):
            if not is_on_primary_bar_close(
                signal.timestamp,
                now=ref_now,
                bar_minutes=self._primary_minutes,
                grace_seconds=int(cfg.get("close_grace_seconds", 120)),
            ):
                # Integrity freeze (A2-003): fail closed — do not enter mid-bar.
                # Prior behavior passed with not_at_primary_close_skip_micro (no-op gate).
                return MicroVerdict(
                    action="veto",
                    size_multiplier=0.0,
                    reasons=["not_at_primary_close"],
                )

        spread_bps = self._spread_bps(st)
        max_spread = float(cfg.get("spread_bps_max", 25))
        if spread_bps is not None and spread_bps > max_spread:
            reasons.append(f"spread_wide_{spread_bps}bps")
            if cfg.get("veto_on_wide_spread", True):
                return MicroVerdict(
                    action="veto",
                    size_multiplier=0.0,
                    reasons=reasons,
                    spread_bps=spread_bps,
                    intrabar_health=st.intrabar_health,
                )

        micro_tf = str(cfg.get("micro_interval", MICRO_INTERVAL))
        momentum_bars = int(cfg.get("momentum_1m_bars", 3))
        try:
            raw = await connector.fetch_ohlcv(
                symbol, micro_tf, limit=max(momentum_bars + 5, 10)
            )
            df = pd.DataFrame(
                raw, columns=["timestamp", "open", "high", "low", "close", "volume"]
            )
            from trading_bot.ohlcv_time import parse_ohlcv_timestamps

            df["timestamp"] = parse_ohlcv_timestamps(df["timestamp"])
            mom_ok, mom_reasons = self._momentum_into_close(df, side, bars=momentum_bars)
            reasons.extend(mom_reasons)
        except Exception as exc:
            logger.debug("[MicroConfirm] 1m fetch %s: %s", symbol, exc)
            mom_ok = True

        min_health = float(cfg.get("intrabar_health_veto_below", 0.35))
        if (
            cfg.get("veto_on_intrabar_fail", True)
            and st.intrabar_label == "choppy"
            and st.intrabar_health < min_health
        ):
            reasons.append("intrabar_deteriorated")
            verdict = MicroVerdict(
                action="veto",
                size_multiplier=0.0,
                reasons=reasons,
                spread_bps=spread_bps,
                momentum_ok=mom_ok,
                intrabar_health=st.intrabar_health,
            )
            st.last_verdict = verdict.to_dict()
            st.vetoes += 1
            return verdict

        size_mult = 1.0
        if not mom_ok:
            size_mult = float(cfg.get("counter_momentum_size_multiplier", 0.5))
            reasons.append("reduced_counter_momentum")

        health_reduce_below = float(cfg.get("intrabar_health_reduce_below", 0.55))
        if st.intrabar_health < health_reduce_below:
            size_mult = min(
                size_mult,
                float(cfg.get("weak_intrabar_size_multiplier", 0.65)),
            )
            reasons.append("reduced_weak_intrabar")

        min_mult = float(cfg.get("min_size_multiplier", 0.5))
        size_mult = max(min_mult, size_mult) if size_mult < 1.0 else 1.0

        if mom_ok and spread_bps is not None and spread_bps <= max_spread * 0.5:
            if st.intrabar_health >= 0.8:
                reasons.append("micro_confirmed")

        action = "reduce" if size_mult < 1.0 else "pass"
        verdict = MicroVerdict(
            action=action,
            size_multiplier=size_mult,
            reasons=reasons or ["micro_pass"],
            spread_bps=spread_bps,
            momentum_ok=mom_ok,
            intrabar_health=st.intrabar_health,
        )
        st.last_verdict = verdict.to_dict()
        if action == "reduce":
            st.reduces += 1
        else:
            st.passes += 1
        return verdict


def _normalize_side_key(side: Any) -> str:
    return "LONG" if str(side).lower() in ("long", "buy") else "SHORT"


def _micro_veto_stack_threshold(config: Any, regime_key: str) -> Optional[int]:
    """RC-L8: when same-side stack >= N, micro reduce becomes veto."""
    mc = getattr(config, "MICRO_CONFIRMATION", None) or {}
    if mc.get("veto_reduce_when_stack_ge") is not None:
        return int(mc["veto_reduce_when_stack_ge"])
    guards = getattr(config, "LIVE_ENTRY_GUARDS", None) or getattr(config, "live_entry_guards", None) or {}
    if not isinstance(guards, dict):
        return None
    rules = (guards.get("regimes") or {}).get(regime_key) or {}
    if rules.get("block_same_side_when_stack_ge") is not None:
        return int(rules["block_same_side_when_stack_ge"])
    global_rules = guards.get("global") or {}
    if global_rules.get("block_same_side_when_stack_ge") is not None:
        return int(global_rules["block_same_side_when_stack_ge"])
    return None


def _same_side_open_count(
    open_positions: Optional[List],
    *,
    symbol: str,
    side: str,
    regime_key: Optional[str] = None,
) -> int:
    if not open_positions:
        return 0
    from trading_bot.live_signal_filters import (
        _regime_from_open_entry,
        _side_from_open_entry,
    )

    side_key = _normalize_side_key(side)
    count = 0
    for entry in open_positions:
        pos = entry.get("position")
        entry_symbol = getattr(pos, "symbol", None) if pos is not None else None
        if entry_symbol and entry_symbol != symbol:
            continue
        if _side_from_open_entry(entry) != side_key:
            continue
        if regime_key is not None and _regime_from_open_entry(entry) != regime_key:
            continue
        count += 1
    return count


async def apply_micro_confirmation_filters(
    signals: List[Signal],
    config: Any,
    connector: Any,
    service: Optional[MicroConfirmationService],
    *,
    open_positions: Optional[List] = None,
    regime_info: Optional[Dict[str, Any]] = None,
    soak_metrics: Any = None,
) -> List[Signal]:
    """Filter/resize signals after primary 15m stack; no-op when disabled."""
    if not service or not signals:
        return signals
    if not micro_confirmation_enabled(config):
        return signals

    regime_key = "default"
    if regime_info:
        from trading_bot.live_execution_adapter import _resolve_regime_key

        regime_key = _resolve_regime_key(regime_info)

    stack_threshold = _micro_veto_stack_threshold(config, regime_key)

    kept: List[Signal] = []
    for sig in signals:
        verdict = await service.evaluate_signal(sig, connector)
        if verdict.action == "veto":
            logger.info(
                "[MicroConfirm] VETO %s %s — %s",
                sig.symbol,
                sig.side,
                verdict.reasons,
            )
            if soak_metrics is not None and hasattr(soak_metrics, "record_rejection"):
                soak_metrics.record_rejection("micro_veto")
            continue

        if verdict.action == "reduce" or verdict.size_multiplier < 1.0:
            if stack_threshold is not None:
                same_side = _same_side_open_count(
                    open_positions,
                    symbol=sig.symbol,
                    side=sig.side,
                    regime_key=regime_key,
                )
                if same_side >= stack_threshold:
                    logger.warning(
                        "[MicroConfirm] STACK VETO %s %s — reduce blocked "
                        "(stack=%s >= %s, reasons=%s)",
                        sig.symbol,
                        sig.side,
                        same_side,
                        stack_threshold,
                        verdict.reasons,
                    )
                    if soak_metrics is not None and hasattr(soak_metrics, "record_rejection"):
                        soak_metrics.record_rejection("micro_stack_veto")
                    continue

            setattr(sig, "micro_size_multiplier", verdict.size_multiplier)
            logger.info(
                "[MicroConfirm] REDUCE %s %s mult=%.2f — %s",
                sig.symbol,
                sig.side,
                verdict.size_multiplier,
                verdict.reasons,
            )
        else:
            setattr(sig, "micro_size_multiplier", 1.0)
        kept.append(sig)
    return kept