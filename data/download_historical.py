#!/usr/bin/env python3
from binance_historical_data import BinanceDataDumper
from datetime import datetime
import asyncio
import logging
import shutil
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(message)s')


async def download_historical_data(symbols: list[str], start_date: str = "2017-01-01"):
    dumper = BinanceDataDumper(
        path_dir_where_to_dump="data/historical/",
        asset_class="um",           # USDT-margined futures
        data_type="klines",
        data_frequency="1m"
    )
    tickers = ",".join(symbols)
    start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
    logging.info(f"Downloading 1m data for {tickers} from {start_dt}...")
    logging.info(f"Estimated files: {len(symbols)} symbols × ~108 months = ~{len(symbols) * 108} files")
    logging.info(f"Estimated time: ~5-6 hours per symbol")
    logging.info(f"Estimated storage: ~320-340MB per symbol")
    dumper.dump_data(tickers=tickers, date_start=start_dt)

    # Consolidate data from nested structure to flat {SYMBOL}_{INTERVAL}.csv format
    base_dir = Path("data/historical/")
    futures_dir = base_dir / "futures" / "um" / "daily" / "klines"

    if futures_dir.exists():
        logging.info("Consolidating downloaded data to flat format...")
        for ticker_dir in futures_dir.iterdir():
            if ticker_dir.is_dir():
                for interval_dir in ticker_dir.iterdir():
                    if interval_dir.is_dir():
                        for csv_file in interval_dir.glob("*.csv"):
                            symbol = csv_file.stem.split("-")[0]
                            interval = csv_file.stem.split("-")[1]
                            new_path = base_dir / f"{symbol}_{interval}.csv"
                            logging.info(f"Moving {csv_file} -> {new_path}")
                            shutil.move(str(csv_file), str(new_path))
                    else:
                        # Handle files directly in interval directory
                        for csv_file in interval_dir.glob("*.csv"):
                            symbol = csv_file.stem.split("-")[0]
                            interval = csv_file.stem.split("-")[1]
                            new_path = base_dir / f"{symbol}_{interval}.csv"
                            logging.info(f"Moving {csv_file} -> {new_path}")
                            shutil.move(str(csv_file), str(new_path))


if __name__ == "__main__":
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    asyncio.run(download_historical_data(symbols))
