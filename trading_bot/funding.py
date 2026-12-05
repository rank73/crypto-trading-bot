"""
Perpetual futures funding accrual (Phase B).

Uses Binance Futures public funding rate history. Gated by config.ENABLE_FUNDING_ACCRUAL.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

logger = logging.getLogger(__name__)

FUNDING_INTERVAL_MS = 8 * 60 * 60 * 1000
DEFAULT_SYMBOL = "BTCUSDT"
DEFAULT_CACHE_DIR = Path("data/funding")


def funding_cashflow(side: str, notional_usd: float, rate: float) -> float:
    """
    Trader cashflow from one funding event (positive = credit to account).

    Binance: positive rate → longs pay shorts.
    """
    if notional_usd <= 0 or rate == 0:
        return 0.0
    side_norm = str(side).lower()
    if side_norm in ("short", "sell"):
        return notional_usd * rate
    return -notional_usd * rate


def _to_ms(ts: Any) -> int:
    if ts is None:
        return 0
    if isinstance(ts, (int, float)):
        return int(ts if ts > 1e12 else ts * 1000)
    parsed = pd.Timestamp(ts)
    if parsed.tzinfo is None:
        parsed = parsed.tz_localize("UTC")
    else:
        parsed = parsed.tz_convert("UTC")
    return int(parsed.value // 1_000_000)


def _from_ms(ms: int) -> pd.Timestamp:
    return pd.Timestamp(ms, unit="ms", tz="UTC")


def hold_hours(entry_ts: Any, exit_ts: Any) -> float:
    if entry_ts is None or exit_ts is None:
        return 0.0
    start = _to_ms(entry_ts)
    end = _to_ms(exit_ts)
    if end <= start:
        return 0.0
    return (end - start) / (1000 * 3600)


@dataclass
class FundingRateStore:
    """Historical funding rates indexed by funding event time (ms)."""

    symbol: str
    events: List[Tuple[int, float]] = field(default_factory=list)

    def preload(self, start_ms: int, end_ms: int, cache_path: Optional[Path] = None) -> None:
        """Load rates for window from cache file or Binance public API."""
        cache_path = cache_path or (DEFAULT_CACHE_DIR / f"{self.symbol}_funding_rates.json")
        cached = self._load_cache(cache_path)
        if cached:
            self.events = [(t, r) for t, r in cached if start_ms - FUNDING_INTERVAL_MS <= t <= end_ms + FUNDING_INTERVAL_MS]
        if self._covers(start_ms, end_ms):
            return
        fetched = self._fetch_binance(start_ms, end_ms)
        merged = {t: r for t, r in (cached or [])}
        merged.update({t: r for t, r in fetched})
        self.events = sorted(merged.items())
        self._save_cache(cache_path, self.events)
        logger.info(
            "FundingRateStore %s: %d events (%s → %s)",
            self.symbol,
            len(self.events),
            _from_ms(start_ms),
            _from_ms(end_ms),
        )

    def _covers(self, start_ms: int, end_ms: int) -> bool:
        if not self.events:
            return False
        return self.events[0][0] <= start_ms and self.events[-1][0] >= end_ms - FUNDING_INTERVAL_MS

    @staticmethod
    def _load_cache(path: Path) -> List[Tuple[int, float]]:
        if not path.exists():
            return []
        try:
            raw = json.loads(path.read_text())
            return [(int(e["fundingTime"]), float(e["fundingRate"])) for e in raw]
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            return []

    @staticmethod
    def _save_cache(path: Path, events: Sequence[Tuple[int, float]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {"symbol": path.stem.split("_")[0], "fundingTime": t, "fundingRate": r}
            for t, r in events
        ]
        path.write_text(json.dumps(payload, indent=2))

    @staticmethod
    def _fetch_binance(start_ms: int, end_ms: int, symbol: str = DEFAULT_SYMBOL) -> List[Tuple[int, float]]:
        import urllib.parse
        import urllib.request

        out: List[Tuple[int, float]] = []
        cursor = start_ms
        base = "https://fapi.binance.com/fapi/v1/fundingRate"
        while cursor < end_ms:
            qs = urllib.parse.urlencode({
                "symbol": symbol,
                "startTime": cursor,
                "endTime": end_ms,
                "limit": 1000,
            })
            url = f"{base}?{qs}"
            try:
                with urllib.request.urlopen(url, timeout=30) as resp:
                    data = json.loads(resp.read().decode())
            except Exception as e:
                logger.warning("Funding rate fetch failed at %s: %s", cursor, e)
                break
            if not data:
                break
            for row in data:
                out.append((int(row["fundingTime"]), float(row["fundingRate"])))
            last = int(data[-1]["fundingTime"])
            if last <= cursor:
                break
            cursor = last + 1
        return out

    def funding_times_between(self, start_ms: int, end_ms: int) -> List[int]:
        """Funding event timestamps with start < t <= end."""
        return [t for t, _ in self.events if start_ms < t <= end_ms]

    def rate_at(self, funding_time_ms: int) -> float:
        if not self.events:
            return 0.0
        best = 0.0
        for t, r in self.events:
            if t <= funding_time_ms:
                best = r
            else:
                break
        return best


def init_trade_funding_fields(trade: dict, entry_ts: Any) -> None:
    trade.setdefault("entry_timestamp", entry_ts)
    trade.setdefault("last_funding_accrual_ts", entry_ts)
    trade.setdefault("funding_paid_cumulative", 0.0)


def accrue_position_funding(
    trade: dict,
    position: Any,
    *,
    mark_price: float,
    current_ts: Any,
    store: FundingRateStore,
) -> float:
    """
    Accrue funding for one open position from last_accrual to current_ts.
    Returns positive USD amount paid by trader (cost).
    """
    last_ms = _to_ms(trade.get("last_funding_accrual_ts"))
    now_ms = _to_ms(current_ts)
    if now_ms <= last_ms:
        return 0.0

    size = trade.get("position_size") or trade.get("size") or getattr(position, "size", 0)
    entry_px = trade.get("entry_price") or getattr(position, "entry_price", 0)
    mark = mark_price or entry_px
    notional = float(size) * float(mark)
    side = trade.get("side") or getattr(position, "side", "long")

    paid = 0.0
    for ft in store.funding_times_between(last_ms, now_ms):
        rate = store.rate_at(ft)
        cf = funding_cashflow(side, notional, rate)
        if cf < 0:
            paid += -cf

    trade["last_funding_accrual_ts"] = current_ts
    trade["funding_paid_cumulative"] = round(
        float(trade.get("funding_paid_cumulative", 0.0)) + paid, 6
    )
    return paid


def accrue_open_positions_funding(
    open_positions: List[dict],
    current_ts: Any,
    mark_price: float,
    store: Optional[FundingRateStore],
) -> float:
    """Accrue all open positions; returns total USD paid (positive = cost)."""
    if store is None or not open_positions:
        return 0.0
    total_paid = 0.0
    for entry in open_positions:
        trade = entry.get("trade", {})
        position = entry.get("position")
        init_trade_funding_fields(trade, trade.get("entry_timestamp") or trade.get("timestamp"))
        total_paid += accrue_position_funding(
            trade, position, mark_price=mark_price, current_ts=current_ts, store=store,
        )
    return total_paid


def apply_funding_to_closed_trade(
    trade: dict,
    position: Any,
    *,
    exit_ts: Any,
    mark_price: float,
    store: Optional[FundingRateStore],
) -> Dict[str, float]:
    """Final accrual through exit; annotate gross/net PnL and hold_hours."""
    if store is not None:
        accrue_position_funding(
            trade, position, mark_price=mark_price, current_ts=exit_ts, store=store,
        )
    gross = float(trade.get("pnl", 0.0))
    funding_paid = float(trade.get("funding_paid_cumulative", 0.0))
    net = round(gross - funding_paid, 4)
    entry_ts = trade.get("entry_timestamp") or trade.get("timestamp")
    hours = round(hold_hours(entry_ts, exit_ts or trade.get("exit_timestamp")), 2)

    trade["gross_pnl"] = round(gross, 4)
    trade["funding_paid"] = round(funding_paid, 4)
    trade["net_pnl"] = net
    trade["pnl"] = net
    trade["realized_pnl"] = net
    trade["hold_hours"] = hours
    return {"gross_pnl": gross, "funding_paid": funding_paid, "net_pnl": net, "hold_hours": hours}


def _default_live_funding_window_ms() -> Tuple[int, int]:
    """Live paper window: now-14d → now+1d (covers multi-day holds without df)."""
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    start_ms = now_ms - 14 * 24 * 3600 * 1000
    end_ms = now_ms + 1 * 24 * 3600 * 1000
    return start_ms, end_ms


def maybe_create_funding_store(
    config: Any,
    df: Optional[pd.DataFrame] = None,
    *,
    symbol: Optional[str] = None,
) -> Optional[FundingRateStore]:
    """
    Create a FundingRateStore when ENABLE_FUNDING_ACCRUAL is true.

    Always preloads from cache when available — even if ``df is None`` or very
    short (the historical bug left an empty store and all accruals at 0).
    Network fetch is only used when the cache file is missing/empty.
    """
    if not getattr(config, "ENABLE_FUNDING_ACCRUAL", False):
        return None
    sym = symbol or getattr(config, "FUNDING_SYMBOL", DEFAULT_SYMBOL)
    sym = str(sym).replace("/", "").upper()
    cache = getattr(config, "FUNDING_CACHE_FILE", None)
    cache_path = Path(cache) if cache else DEFAULT_CACHE_DIR / f"{sym}_funding_rates.json"

    store = FundingRateStore(symbol=sym)
    live_start, live_end = _default_live_funding_window_ms()
    start_ms, end_ms = live_start, live_end

    if df is not None and len(df) > 0:
        ts_col = df["timestamp"] if "timestamp" in df.columns else df.index
        df_start = _to_ms(ts_col.min())
        df_end = _to_ms(ts_col.max())
        # Expand short df windows so multi-day live holds still hit cache rates.
        start_ms = min(df_start, live_start) if df_start > 0 else live_start
        end_ms = max(df_end, live_end) if df_end > 0 else live_end

    # Prefer local cache for paper/live: never leave an empty store when the
    # funding rates file exists. Avoid network unless cache is missing/empty.
    cached = FundingRateStore._load_cache(cache_path)
    if cached:
        windowed = [
            (t, r)
            for t, r in cached
            if start_ms - FUNDING_INTERVAL_MS <= t <= end_ms + FUNDING_INTERVAL_MS
        ]
        # If window filter is empty (stale cache vs clock) keep full file so
        # rate_at still returns non-zero historical rates.
        store.events = sorted(windowed if windowed else cached)
        logger.info(
            "FundingRateStore %s: %d events from cache %s (windowed=%s)",
            sym,
            len(store.events),
            cache_path,
            bool(windowed),
        )
    else:
        try:
            store.preload(start_ms, end_ms, cache_path=cache_path)
        except Exception as err:
            logger.warning(
                "FundingRateStore %s preload/fetch failed: %s",
                sym,
                err,
            )

    if not store.events:
        logger.warning(
            "FundingRateStore %s empty after preload (cache=%s); funding_paid will stay 0",
            sym,
            cache_path,
        )
    return store