"""
RichStateLookup

Utility for fast timestamp-based lookup into rich per-candle state artifacts
produced by scripts/per_candle_replay.py (or generate_per_candle_state).

This is the bridge that allows the Intelligence Layer (and future components)
to consume the full rich per-candle state (HMM, market_quality, hypothetical RR,
trajectory, quality_components, etc.) in a data-driven way instead of hand-tuned heuristics.

Usage:
    lookup = RichStateLookup("logs/rich_volume_baseline_60d/.../per_candle_state.parquet")
    rich = lookup.get("2026-04-01 12:30:00")   # or pd.Timestamp
    # rich is a dict with all the per-candle features for the nearest bar
"""

from pathlib import Path
from typing import Any, Dict, Optional, Union
import pandas as pd


class RichStateLookup:
    def __init__(self, parquet_path: Union[str, Path]):
        self.parquet_path = Path(parquet_path)
        if not self.parquet_path.exists():
            raise FileNotFoundError(f"Rich state parquet not found: {self.parquet_path}")

        print(f"[RichStateLookup] Loading {self.parquet_path} ...")
        self.df = pd.read_parquet(self.parquet_path)

        if "timestamp" not in self.df.columns:
            raise ValueError("Rich state parquet must have a 'timestamp' column")

        self.df = self.df.set_index("timestamp").sort_index()
        self.start = self.df.index.min()
        self.end = self.df.index.max()
        print(f"[RichStateLookup] Ready: {len(self.df)} bars from {self.start} to {self.end}")

    def get(self, ts: Union[str, pd.Timestamp, Any]) -> Optional[Dict[str, Any]]:
        """
        Return the rich per-candle state record nearest to the given timestamp.
        Returns None if the lookup is outside the covered range.
        """
        if not isinstance(ts, pd.Timestamp):
            ts = pd.Timestamp(ts)

        if ts < self.start or ts > self.end:
            return None

        # Nearest neighbor lookup (very fast on sorted index)
        idx = self.df.index.get_indexer([ts], method="nearest")[0]
        if idx == -1:
            return None

        row = self.df.iloc[idx]
        return row.to_dict()

    def get_batch(self, timestamps: list) -> list:
        """Batch version of .get()."""
        return [self.get(ts) for ts in timestamps]

    def __len__(self) -> int:
        return len(self.df)

    def __repr__(self) -> str:
        return f"RichStateLookup({self.parquet_path.name}, {len(self)} bars)"


# Convenience factory
def load_rich_state_lookup(parquet_path: Union[str, Path]) -> RichStateLookup:
    return RichStateLookup(parquet_path)