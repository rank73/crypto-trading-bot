#!/usr/bin/env python3
"""Download missing monthly BTCUSDT 1m klines data from Binance."""
from binance_historical_data import BinanceDataDumper
from datetime import datetime, date
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(message)s')


def get_existing_months(base_path: str) -> set:
    """Get set of existing (year, month) tuples from directory."""
    import os
    existing = set()
    for filename in os.listdir(base_path):
        if filename.startswith("BTCUSDT-1m-") and filename.endswith(".csv"):
            try:
                year = int(filename[12:16])
                month = int(filename[17:19])
                existing.add((year, month))
            except (ValueError, IndexError):
                continue
    return existing


def get_months_to_download(existing: set) -> list[tuple[int, int]]:
    """Calculate which months need to be downloaded."""
    to_download = []
    current = date(2026, 5, 1)  # Start from May 2026
    end = date.today()

    while current <= end:
        if (current.year, current.month) not in existing:
            to_download.append((current.year, current.month))
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)
    return to_download


if __name__ == "__main__":
    base_path = "data/historical/futures/um/monthly/klines/BTCUSDT/1m"

    existing = get_existing_months(base_path)
    logging.info(f"Existing months: {len(existing)} files")
    logging.info(f"Date range: {min(existing)} to {max(existing)}")

    to_download = get_months_to_download(existing)

    if not to_download:
        logging.info("All months already downloaded!")
    else:
        logging.info(f"Months to download: {len(to_download)}")
        for year, month in to_download:
            logging.info(f"  - {year}-{month:02d}")

        dumper = BinanceDataDumper(
            path_dir_where_to_dump="data/historical/",
            asset_class="um",
            data_type="klines",
            data_frequency="1m"
        )

        for year, month in to_download:
            start_dt = date(year, month, 1)
            end_dt = date(year, month, 28)

            logging.info(f"Downloading {year}-{month:02d}...")
            dumper.dump_data(
                tickers="BTCUSDT",
                date_start=start_dt,
                date_end=end_dt
            )
            logging.info(f"Downloaded {year}-{month:02d} complete!")

        logging.info("All missing months downloaded!")
