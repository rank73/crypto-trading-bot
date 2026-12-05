"""OHLCV epoch timestamp parsing — seconds vs milliseconds detection."""

from __future__ import annotations

import pandas as pd

# Epoch seconds near year 2033; values above this are treated as milliseconds.
_MS_EPOCH_THRESHOLD = 2_000_000_000


def parse_ohlcv_timestamps(raw_ts: pd.Series) -> pd.Series:
    """
    Parse OHLCV timestamps to UTC datetimes.

    Connector paths return **seconds** (float epoch). Binance REST raw is ms.
    Parsing seconds with ``unit="ms"`` silently yields 1970-era timestamps
    (not NaT), which breaks next-open fill alignment (signal bar → last row →
    ``no_next_bar`` forever).
    """
    if raw_ts is None or len(raw_ts) == 0:
        return pd.Series(dtype="datetime64[ns, UTC]")

    if pd.api.types.is_datetime64_any_dtype(raw_ts):
        parsed = pd.to_datetime(raw_ts, utc=True, errors="coerce")
        return parsed

    numeric = pd.to_numeric(raw_ts, errors="coerce")
    if numeric.isna().all():
        parsed = pd.to_datetime(raw_ts, utc=True, errors="coerce")
        return parsed

    sample = float(numeric.dropna().iloc[0])
    if sample > _MS_EPOCH_THRESHOLD:
        return pd.to_datetime(numeric, unit="ms", utc=True, errors="coerce")
    return pd.to_datetime(numeric, unit="s", utc=True, errors="coerce")
