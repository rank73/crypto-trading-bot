"""Unit tests for Multi-Scale Path Research P3 hypothesis matrix harness."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "mspr_phase3_hypothesis_matrix.py"


def _load():
    spec = importlib.util.spec_from_file_location("mspr_phase3_hypothesis_matrix", SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


m = _load()


def _make_ohlcv(n_minutes: int = 60 * 24 * 8, start: str = "2026-06-01", amp: float = 0.01):
    idx = pd.date_range(start, periods=n_minutes, freq="1min", tz="UTC")
    t = np.arange(n_minutes, dtype=float)
    close = 100.0 * (1.0 + amp * np.sin(t / 40.0) + 0.000002 * t)
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) * 1.002
    low = np.minimum(open_, close) * 0.998
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1.0},
        index=idx,
    )


def test_exactly_six_cells():
    assert len(m.FROZEN_CELLS) == 6
    assert [c.cell_id for c in m.FROZEN_CELLS] == ["H1", "H2", "H3", "H4", "H5", "H6"]
    rules = [c.close_rule for c in m.FROZEN_CELLS]
    assert rules.count("fixed_horizon") == 2
    assert rules.count("be_mae_time") == 2
    assert rules.count("soft_trail_040") == 2
    assert m.STRIDE_N == 4


def test_windows_include_holdout():
    wins = m.locked_windows()
    names = [w.name for w in wins]
    assert names == ["A", "B", "H"]
    h = wins[2]
    assert h.start == m.HOLDOUT_START
    assert h.end == m.HOLDOUT_END


def test_fixed_horizon_hold_equals_decision():
    ohlcv = _make_ohlcv()
    w = m.WindowSpec("T", "t", pd.Timestamp("2026-06-01", tz="UTC"), pd.Timestamp("2026-06-06", tz="UTC"))
    df = m.run_cell(ohlcv, w, m.CellSpec("H1", 60, "fixed_horizon", None, False))
    assert len(df) > 0
    assert (df["hold_min"] == 60).all()
    assert set(df["exit_reason"].unique()) == {"horizon"}


def test_entry_lock_no_overlap():
    ohlcv = _make_ohlcv()
    w = m.WindowSpec("T", "t", pd.Timestamp("2026-06-01", tz="UTC"), pd.Timestamp("2026-06-06", tz="UTC"))
    df = m.run_cell(ohlcv, w, m.CellSpec("H3", 60, "soft_trail_040", None, True))
    assert len(df) > 0
    entry_ts = pd.to_datetime(df["entry_ts"], utc=True)
    hold = df["hold_min"].astype(int)
    for i in range(1, len(df)):
        prior_exit = entry_ts.iloc[i - 1] + pd.Timedelta(minutes=int(hold.iloc[i - 1]) + 1)
        assert entry_ts.iloc[i] >= prior_exit - pd.Timedelta(minutes=1)


def test_soft_trail_exit_reasons():
    ohlcv = _make_ohlcv(amp=0.02)
    w = m.WindowSpec("T", "t", pd.Timestamp("2026-06-01", tz="UTC"), pd.Timestamp("2026-06-06", tz="UTC"))
    df = m.run_cell(ohlcv, w, m.CellSpec("H3", 60, "soft_trail_040", None, True))
    allowed = {"horizon", "mae_stop", "trail_stop"}
    assert set(df["exit_reason"].unique()) <= allowed


def test_fee_adj_columns_and_metrics():
    ohlcv = _make_ohlcv()
    w = m.WindowSpec("T", "t", pd.Timestamp("2026-06-01", tz="UTC"), pd.Timestamp("2026-06-05", tz="UTC"))
    df = m.run_cell(ohlcv, w, m.CellSpec("H1", 60, "fixed_horizon", None, False))
    for tag in ("x1", "x1p5", "x2"):
        assert f"net_pnl_usd_{tag}" in df.columns
    metrics = m.cell_metrics(df)
    assert metrics["n"] == len(df)
    assert "net_pnl_usd_x1" in metrics
    assert "max_dd_usd_x1" in metrics
    assert "pct_positive_x1" in metrics


def test_max_drawdown_nonnegative():
    nets = np.array([1.0, -3.0, 0.5, -1.0, 2.0])
    dd = m.max_drawdown_usd(nets)
    assert dd >= 0
    # equity: 1, -2, -1.5, -2.5, -0.5 → peak 1, max trough -2.5 → dd 3.5
    assert abs(dd - 3.5) < 1e-9
