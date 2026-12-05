#!/usr/bin/env python3
"""Append recent BTCUSDT 1m futures klines to data/historical/BTCUSDT_1m.parquet.

Measurement helper (P5 O6). Does not touch Champion soak.

Usage:
  python3 scripts/append_btcusdt_1m_from_binance.py
  python3 scripts/append_btcusdt_1m_from_binance.py --backup
"""

from __future__ import annotations

import argparse
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PARQUET = ROOT / "data/historical/BTCUSDT_1m.parquet"
URL = "https://fapi.binance.com/fapi/v1/klines"


def append(parquet_path: Path, *, do_backup: bool = True) -> dict:
    df = pd.read_parquet(parquet_path)
    if not isinstance(df.index, pd.DatetimeIndex):
        raise SystemExit("parquet index must be DatetimeIndex")
    last = df.index.max()
    start_ms = int((last + pd.Timedelta(minutes=1)).timestamp() * 1000)
    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    all_rows = []
    cursor = start_ms
    while cursor < end_ms:
        r = requests.get(
            URL,
            params={
                "symbol": "BTCUSDT",
                "interval": "1m",
                "startTime": cursor,
                "endTime": end_ms,
                "limit": 1500,
            },
            timeout=30,
        )
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        all_rows.extend(batch)
        last_open = batch[-1][0]
        next_cursor = last_open + 60_000
        if len(batch) < 1500 or next_cursor <= cursor:
            break
        cursor = next_cursor
        time.sleep(0.15)

    if not all_rows:
        return {"appended": 0, "last_before": str(last), "last_after": str(last)}

    idx = pd.DatetimeIndex(
        [pd.Timestamp(k[0], unit="ms", tz="UTC") for k in all_rows]
    )
    new = pd.DataFrame(
        {
            "open": [float(k[1]) for k in all_rows],
            "high": [float(k[2]) for k in all_rows],
            "low": [float(k[3]) for k in all_rows],
            "close": [float(k[4]) for k in all_rows],
            "volume": [float(k[5]) for k in all_rows],
        },
        index=idx,
    )
    new = new[~new.index.duplicated(keep="last")].sort_index()
    new = new[new.index > last]
    if len(new) == 0:
        return {"appended": 0, "last_before": str(last), "last_after": str(last)}

    if do_backup:
        bak = parquet_path.with_suffix(
            parquet_path.suffix
            + f".bak.pre_append_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        )
        if not bak.exists():
            shutil.copy2(parquet_path, bak)

    combined = pd.concat([df, new])
    combined = combined[~combined.index.duplicated(keep="last")].sort_index()
    combined = combined[["open", "high", "low", "close", "volume"]]
    combined.to_parquet(parquet_path)
    return {
        "appended": int(len(new)),
        "last_before": str(last),
        "last_after": str(combined.index.max()),
        "n_total": int(len(combined)),
        "path": str(parquet_path),
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parquet", type=Path, default=DEFAULT_PARQUET)
    p.add_argument("--no-backup", action="store_true")
    args = p.parse_args()
    info = append(args.parquet, do_backup=not args.no_backup)
    print(info)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
