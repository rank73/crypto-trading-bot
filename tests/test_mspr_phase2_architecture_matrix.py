"""Unit tests for Multi-Scale Path Research P2 architecture matrix harness."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "mspr_phase2_architecture_matrix.py"


def _load_mspr2():
    spec = importlib.util.spec_from_file_location("mspr_phase2_architecture_matrix", SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


mspr2 = _load_mspr2()


def _make_ohlcv(
    n_minutes: int = 60 * 24 * 10,
    start: str = "2026-06-01",
    base: float = 100.0,
    wave_amp: float = 0.008,
) -> pd.DataFrame:
    idx = pd.date_range(start, periods=n_minutes, freq="1min", tz="UTC")
    t = np.arange(n_minutes, dtype=float)
    close = base * (1.0 + wave_amp * np.sin(t / 45.0) + 0.000005 * t)
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) * 1.001
    low = np.minimum(open_, close) * 0.999
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1.0},
        index=idx,
    )


def test_frozen_matrix_exactly_five_cells():
    assert len(mspr2.FROZEN_CELLS) == 5
    ids = [c.cell_id for c in mspr2.FROZEN_CELLS]
    assert ids == ["C1", "C2", "C3", "C4", "C5"]
    assert mspr2.FROZEN_CELLS[0].decision_min == 60 and mspr2.FROZEN_CELLS[0].manage_min is None
    assert mspr2.FROZEN_CELLS[3].decision_min == 60 and mspr2.FROZEN_CELLS[3].manage_min == 5
    assert mspr2.FROZEN_CELLS[4].decision_min == 240 and mspr2.FROZEN_CELLS[4].manage_min == 15
    assert mspr2.STRIDE_N == 4


def test_locked_windows_match_p1():
    wins = mspr2.locked_windows()
    assert wins[0].label == "60d" and wins[1].label == "90d"
    assert (wins[0].end - wins[0].start).days == 60
    assert (wins[1].end - wins[1].start).days == 90


def test_build_closed_bar_60m():
    ohlcv = _make_ohlcv(n_minutes=60 * 5 + 10)
    opens = mspr2.build_closed_bar_opens(ohlcv, 60)
    assert len(opens) == 5
    assert (opens[1] - opens[0]) == pd.Timedelta(minutes=60)


def test_max_concurrent_one_no_overlap():
    """Accepted entries must not overlap (entry-lock / max concurrent 1)."""
    ohlcv = _make_ohlcv(n_minutes=60 * 24 * 5 + 500, start="2026-06-01")
    w = mspr2.WindowSpec(
        "T",
        "test",
        pd.Timestamp("2026-06-01", tz="UTC"),
        pd.Timestamp("2026-06-05", tz="UTC"),
    )
    cell = mspr2.CellSpec("C1", 60, None, "baseline")
    df = mspr2.run_cell(ohlcv, w, cell)
    assert len(df) > 0
    # Reconstruct non-overlap: next entry_ts >= prior exit
    entry_ts = pd.to_datetime(df["entry_ts"], utc=True)
    hold = df["hold_min"].astype(int)
    for i in range(1, len(df)):
        prior_exit = entry_ts.iloc[i - 1] + pd.Timedelta(minutes=int(hold.iloc[i - 1]) + 1)
        assert entry_ts.iloc[i] >= prior_exit - pd.Timedelta(minutes=1)


def test_manage_cell_exit_reasons_subset():
    ohlcv = _make_ohlcv(n_minutes=60 * 24 * 5 + 500, start="2026-06-01", wave_amp=0.02)
    w = mspr2.WindowSpec(
        "T",
        "test",
        pd.Timestamp("2026-06-01", tz="UTC"),
        pd.Timestamp("2026-06-05", tz="UTC"),
    )
    cell = mspr2.CellSpec("C4", 60, 5, "manage")
    df = mspr2.run_cell(ohlcv, w, cell)
    assert len(df) > 0
    allowed = {"horizon", "manage_mae_stop", "manage_be_capture"}
    assert set(df["exit_reason"].unique()) <= allowed
    # Hold never exceeds decision horizon
    assert (df["hold_min"] <= 60).all()
    assert (df["hold_min"] >= 1).all()


def test_alternate_sides():
    ohlcv = _make_ohlcv(n_minutes=60 * 24 * 4 + 400, start="2026-06-01")
    w = mspr2.WindowSpec(
        "T",
        "test",
        pd.Timestamp("2026-06-01", tz="UTC"),
        pd.Timestamp("2026-06-04", tz="UTC"),
    )
    df = mspr2.run_cell(ohlcv, w, mspr2.CellSpec("C1", 60, None, "baseline"))
    if len(df) >= 2:
        assert df.iloc[0]["side"] == "LONG"
        assert df.iloc[1]["side"] == "SHORT"


def test_fee_stress_columns_present():
    ohlcv = _make_ohlcv(n_minutes=60 * 24 * 3 + 400, start="2026-06-01")
    w = mspr2.WindowSpec(
        "T",
        "test",
        pd.Timestamp("2026-06-01", tz="UTC"),
        pd.Timestamp("2026-06-03", tz="UTC"),
    )
    df = mspr2.run_cell(ohlcv, w, mspr2.CellSpec("C1", 60, None, "baseline"))
    for mult in (1.0, 1.5, 2.0):
        tag = f"x{mult:g}".replace(".", "p")
        assert f"mfe_clears_fee_{tag}" in df.columns
        assert f"realized_clears_fee_{tag}" in df.columns


def test_cell_metrics_n_matches():
    ohlcv = _make_ohlcv(n_minutes=60 * 24 * 3 + 400, start="2026-06-01")
    w = mspr2.WindowSpec(
        "T",
        "test",
        pd.Timestamp("2026-06-01", tz="UTC"),
        pd.Timestamp("2026-06-03", tz="UTC"),
    )
    df = mspr2.run_cell(ohlcv, w, mspr2.CellSpec("C2", 240, None, "baseline"))
    m = mspr2.cell_metrics(df)
    assert m["n"] == len(df)
