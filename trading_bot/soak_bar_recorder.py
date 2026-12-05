"""
Append live 1m OHLCV rows gathered during paper soak into a supplement store.

Backtest auto-sync merges this file into the consolidated CSV so soak runtime
gradually closes the gap between backtest runs without a full re-download.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Union

import pandas as pd

logger = logging.getLogger(__name__)

MAIN_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def soak_recording_enabled() -> bool:
    raw = os.environ.get("SOAK_RECORD_1M_BARS", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def supplement_path(data_dir: Path, symbol: str, interval: str = "1m") -> Path:
    sym = symbol.replace("/", "").upper()
    return data_dir / "soak_supplement" / f"{sym}_{interval}.csv"


def _normalize_rows(rows: Iterable[Sequence]) -> pd.DataFrame:
    out: List[dict] = []
    for row in rows:
        if not row or len(row) < 6:
            continue
        ts = row[0]
        if isinstance(ts, float) and ts < 2_000_000_000_000:
            if ts < 2_000_000_000:
                ts_ms = int(ts * 1000)
            else:
                ts_ms = int(ts)
        else:
            ts_ms = int(ts)
        out.append(
            {
                "timestamp": ts_ms,
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
        )
    if not out:
        return pd.DataFrame(columns=MAIN_COLUMNS)
    return pd.DataFrame(out)


def append_rows(
    symbol: str,
    timeframe: str,
    rows: Iterable[Sequence],
    *,
    data_dir: Optional[Path] = None,
) -> int:
    """Persist OHLCV rows when recording is enabled. Returns rows appended."""
    if not soak_recording_enabled():
        return 0
    if timeframe != "1m":
        return 0

    df_new = _normalize_rows(rows)
    if df_new.empty:
        return 0

    if data_dir is None:
        data_dir = Path(__file__).resolve().parent.parent / "data" / "historical"
    path = supplement_path(data_dir, symbol, timeframe)
    path.parent.mkdir(parents=True, exist_ok=True)

    before = 0
    if path.exists():
        existing = pd.read_csv(path)
        before = len(existing)
        combined = pd.concat([existing, df_new], ignore_index=True)
    else:
        combined = df_new

    combined = combined.drop_duplicates(subset=["timestamp"]).sort_values("timestamp")
    combined.to_csv(path, index=False)
    added = len(combined) - before
    logger.debug("Soak recorder: %s now %d rows (+%d)", path.name, len(combined), max(0, added))
    return max(0, added)


def load_supplement(
    data_dir: Path,
    symbol: str,
    interval: str = "1m",
) -> pd.DataFrame:
    path = supplement_path(data_dir, symbol, interval)
    if not path.exists():
        return pd.DataFrame(columns=MAIN_COLUMNS)
    return pd.read_csv(path)