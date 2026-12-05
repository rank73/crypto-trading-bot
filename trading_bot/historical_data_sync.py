"""
Ensure offline backtest CSVs are fresh before DataLoader reads them.

On backtest start (default on):
  1. Merge any soak 1m supplement gathered during paper trading.
  2. If consolidated data is older than max_staleness_hours, gap-fill via Binance
     USDT-M futures public klines API (same venue as monthly dumps).

Disable: BACKTEST_AUTO_SYNC_DATA=0
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

from trading_bot.soak_bar_recorder import load_supplement, MAIN_COLUMNS

logger = logging.getLogger(__name__)

FUTURES_KLINES_URL = "https://fapi.binance.com/fapi/v1/klines"
DEFAULT_MAX_STALENESS_HOURS = 6.0
CCXT_GAP_MAX_DAYS = 120


@dataclass
class SyncResult:
    symbol: str
    interval: str
    path: Path
    synced: bool
    rows_before: int
    rows_after: int
    end_before: Optional[pd.Timestamp]
    end_after: Optional[pd.Timestamp]
    rows_added: int
    method: str
    message: str


def auto_sync_enabled() -> bool:
    return os.environ.get("BACKTEST_AUTO_SYNC_DATA", "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )


def max_staleness_hours() -> float:
    raw = os.environ.get("BACKTEST_DATA_MAX_STALENESS_HOURS", "")
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return DEFAULT_MAX_STALENESS_HOURS


def consolidated_csv_path(data_dir: Path, symbol: str, interval: str) -> Path:
    sym = symbol.replace("/", "").upper()
    return data_dir / f"{sym}_{interval}.csv"


def read_bounds_ms(path: Path) -> tuple[Optional[int], Optional[int], int]:
    if not path.exists():
        return None, None, 0
    df = pd.read_csv(path, usecols=["timestamp"])
    if df.empty:
        return None, None, 0
    ts = df["timestamp"].astype("int64")
    return int(ts.min()), int(ts.max()), len(df)


def _ts_from_ms(ms: int) -> pd.Timestamp:
    return pd.Timestamp(ms, unit="ms", tz="UTC")


def staleness_hours(end_ms: Optional[int], *, now: Optional[datetime] = None) -> float:
    if end_ms is None:
        return float("inf")
    now = now or datetime.now(timezone.utc)
    end = datetime.fromtimestamp(end_ms / 1000.0, tz=timezone.utc)
    return max(0.0, (now - end).total_seconds() / 3600.0)


def merge_supplement_into_main(
    main_path: Path,
    supplement: pd.DataFrame,
) -> int:
    if supplement.empty:
        return 0
    if main_path.exists():
        main = pd.read_csv(main_path)
    else:
        main = pd.DataFrame(columns=MAIN_COLUMNS)
        main_path.parent.mkdir(parents=True, exist_ok=True)

    before = len(main)
    combined = pd.concat([main, supplement], ignore_index=True)
    combined = combined.drop_duplicates(subset=["timestamp"]).sort_values("timestamp")
    combined.to_csv(main_path, index=False)
    return len(combined) - before


def fetch_futures_1m_gap(
    symbol: str,
    start_ms: int,
    end_ms: int,
) -> pd.DataFrame:
    """Paginated Binance USDT-M futures 1m klines (public, no API key)."""
    import urllib.error
    import urllib.request
    import json

    sym = symbol.replace("/", "").upper()
    rows: list[list] = []
    cursor = start_ms
    while cursor < end_ms:
        url = (
            f"{FUTURES_KLINES_URL}?symbol={sym}&interval=1m"
            f"&startTime={cursor}&endTime={end_ms}&limit=1500"
        )
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                batch = json.loads(resp.read().decode())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            logger.warning("Klines fetch failed at %s: %s", cursor, exc)
            break
        if not batch:
            break
        rows.extend(batch)
        last_open = int(batch[-1][0])
        cursor = last_open + 60_000
        if last_open >= end_ms:
            break
        time.sleep(0.05)

    if not rows:
        return pd.DataFrame(columns=MAIN_COLUMNS)

    df = pd.DataFrame(
        rows,
        columns=[
            "timestamp",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "close_time",
            "quote_volume",
            "trades",
            "taker_base",
            "taker_quote",
            "ignore",
        ],
    )
    out = df[["timestamp", "open", "high", "low", "close", "volume"]].copy()
    for col in ("open", "high", "low", "close", "volume"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out["timestamp"] = out["timestamp"].astype("int64")
    out = out.dropna().drop_duplicates(subset=["timestamp"]).sort_values("timestamp")
    return out


def _refresh_year_slice(data_dir: Path, symbol: str, interval: str) -> None:
    sym = symbol.replace("/", "").upper()
    main = data_dir / f"{sym}_{interval}.csv"
    if not main.exists():
        return
    raw = pd.read_csv(main)
    ts = pd.to_datetime(raw["timestamp"], unit="ms", utc=True)
    year = datetime.now(timezone.utc).year
    ydf = raw[ts.dt.year == year]
    if not ydf.empty:
        ydf.to_csv(data_dir / f"{sym}_{interval}_{year}.csv", index=False)


def refresh_derived_files(data_dir: Path, symbol: str, interval: str) -> None:
    """Update parquet + current-year slice after main CSV changes."""
    sym = symbol.replace("/", "").upper()
    main = data_dir / f"{sym}_{interval}.csv"
    if not main.exists():
        return
    df = pd.read_csv(main)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    pq = data_dir / f"{sym}_{interval}.parquet"
    try:
        df.set_index("timestamp").sort_index().to_parquet(pq)
    except Exception as exc:
        logger.debug("Parquet refresh skipped: %s", exc)
    _refresh_year_slice(data_dir, symbol, interval)


def ensure_symbol_data_fresh(
    symbol: str,
    interval: str,
    data_dir: Path,
    *,
    max_stale_hours: Optional[float] = None,
    force: bool = False,
    explicit_data_file: Optional[str] = None,
) -> SyncResult:
    """
    Bring consolidated CSV up to date if stale.

    Skips when explicit_data_file is set (fixed research window) or interval != 1m
    source file (loader always reads 1m CSV then resamples).
    """
    sym = symbol.replace("/", "").upper()
    if explicit_data_file:
        return SyncResult(
            sym, interval, data_dir / explicit_data_file, False, 0, 0,
            None, None, 0, "skipped", "explicit data_file — no auto-sync",
        )

    if interval != "1m":
        interval = "1m"

    path = consolidated_csv_path(data_dir, sym, "1m")
    stale_h = max_stale_hours if max_stale_hours is not None else max_staleness_hours()
    start_ms, end_ms, rows_before = read_bounds_ms(path)
    end_before = _ts_from_ms(end_ms) if end_ms else None

    if not force and end_ms is not None and staleness_hours(end_ms) <= stale_h:
        return SyncResult(
            sym, "1m", path, False, rows_before, rows_before,
            end_before, end_before, 0, "fresh",
            f"data fresh within {stale_h:.1f}h",
        )

    rows_added = 0
    method = "none"

    supplement = load_supplement(data_dir, sym, "1m")
    if not supplement.empty and end_ms is not None:
        supplement = supplement[supplement["timestamp"] > end_ms]
    if not supplement.empty:
        rows_added += merge_supplement_into_main(path, supplement)
        method = "soak_supplement"
        start_ms, end_ms, rows_before = read_bounds_ms(path)

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if end_ms is None:
        gap_start = now_ms - 7 * 24 * 3600 * 1000
    else:
        gap_start = end_ms + 60_000

    if gap_start < now_ms - 60_000:
        gap_days = (now_ms - gap_start) / (86400 * 1000)
        if gap_days <= CCXT_GAP_MAX_DAYS:
            gap_df = fetch_futures_1m_gap(sym, gap_start, now_ms)
            if not gap_df.empty:
                added = merge_supplement_into_main(path, gap_df)
                rows_added += added
                method = "soak_supplement+fapi" if method == "soak_supplement" else "fapi"
        else:
            logger.warning(
                "Gap %.0f days exceeds %d — run data/download_missing_months.py "
                "and scripts/consolidate_btcusdt_1m.py",
                gap_days,
                CCXT_GAP_MAX_DAYS,
            )

    _, end_ms_after, rows_after = read_bounds_ms(path)
    end_after = _ts_from_ms(end_ms_after) if end_ms_after else None

    if rows_added > 0:
        refresh_derived_files(data_dir, sym, "1m")
        from trading_bot.cache import reset_cache

        reset_cache()
        msg = f"added {rows_added} candles via {method}"
        logger.info("[DataSync] %s %s — %s (end %s)", sym, path.name, msg, end_after)
        return SyncResult(
            sym, "1m", path, True, rows_before, rows_after,
            end_before, end_after, rows_added, method, msg,
        )

    return SyncResult(
        sym, "1m", path, False, rows_before, rows_after,
        end_before, end_after, 0, method,
        "no new candles" if end_ms else "no data file and fetch returned empty",
    )