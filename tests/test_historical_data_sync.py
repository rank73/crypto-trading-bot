"""Auto-sync of backtest OHLCV before DataLoader reads."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from trading_bot.historical_data_sync import (
    auto_sync_enabled,
    ensure_symbol_data_fresh,
    merge_supplement_into_main,
    read_bounds_ms,
    staleness_hours,
)


def _write_main(path: Path, end: str, n: int = 5) -> None:
    end_ts = pd.Timestamp(end, tz="UTC")
    rows = []
    for i in range(n):
        ts = end_ts - pd.Timedelta(minutes=n - 1 - i)
        rows.append(
            {
                "timestamp": int(ts.value // 10**6),
                "open": 100.0,
                "high": 101.0,
                "low": 99.0,
                "close": 100.5,
                "volume": 1.0,
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)


def test_auto_sync_enabled_default_on():
    assert auto_sync_enabled() is True


def test_merge_supplement_dedupes(tmp_path: Path):
    main = tmp_path / "BTCUSDT_1m.csv"
    _write_main(main, "2026-07-01 12:00:00")
    _, end_ms, _ = read_bounds_ms(main)
    supplement = pd.DataFrame(
        [
            {
                "timestamp": end_ms,
                "open": 1,
                "high": 1,
                "low": 1,
                "close": 1,
                "volume": 1,
            },
            {
                "timestamp": end_ms + 60_000,
                "open": 2,
                "high": 2,
                "low": 2,
                "close": 2,
                "volume": 2,
            },
        ]
    )
    added = merge_supplement_into_main(main, supplement)
    assert added == 1
    _, new_end, count = read_bounds_ms(main)
    assert count == 6
    assert new_end == end_ms + 60_000


def test_skips_when_explicit_data_file(tmp_path: Path):
    result = ensure_symbol_data_fresh(
        "BTCUSDT",
        "15m",
        tmp_path,
        explicit_data_file="BTCUSDT_1m_2025.csv",
    )
    assert result.synced is False
    assert result.method == "skipped"


def test_fresh_data_not_synced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    main = tmp_path / "BTCUSDT_1m.csv"
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    _write_main(main, now.strftime("%Y-%m-%d %H:%M:%S"))
    monkeypatch.setenv("BACKTEST_DATA_MAX_STALENESS_HOURS", "24")
    result = ensure_symbol_data_fresh("BTCUSDT", "1m", tmp_path)
    assert result.synced is False
    assert result.method == "fresh"


def test_stale_triggers_fapi_gap_fill(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    main = tmp_path / "BTCUSDT_1m.csv"
    _write_main(main, "2026-06-01 12:00:00")
    monkeypatch.setenv("BACKTEST_DATA_MAX_STALENESS_HOURS", "1")

    new_ts = int(pd.Timestamp("2026-06-01 12:01:00", tz="UTC").timestamp() * 1000)
    gap_df = pd.DataFrame(
        [
            {
                "timestamp": new_ts,
                "open": 1.0,
                "high": 2.0,
                "low": 0.5,
                "close": 1.5,
                "volume": 10.0,
            }
        ]
    )

    with patch(
        "trading_bot.historical_data_sync.fetch_futures_1m_gap",
        return_value=gap_df,
    ):
        result = ensure_symbol_data_fresh("BTCUSDT", "1m", tmp_path, force=True)

    assert result.synced is True
    assert result.rows_added >= 1
    _, end_ms, _ = read_bounds_ms(main)
    assert end_ms == new_ts


def test_staleness_hours_old_end():
    old_ms = int(pd.Timestamp("2026-01-01", tz="UTC").value // 10**6)
    assert staleness_hours(old_ms) > 24