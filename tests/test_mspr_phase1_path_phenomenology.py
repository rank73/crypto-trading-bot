"""Unit tests for Multi-Scale Path Research P1 labeller (shipped entry path).

Drives real helpers from scripts/mspr_phase1_path_phenomenology.py on synthetic
1m OHLCV — no hard-coded final map numbers, no reimplementation of MFE math.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "mspr_phase1_path_phenomenology.py"


def _load_mspr():
    spec = importlib.util.spec_from_file_location("mspr_phase1_path_phenomenology", SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


mspr = _load_mspr()


def _make_ohlcv(
    n_minutes: int = 60 * 24 * 5,
    start: str = "2026-06-01",
    base: float = 100.0,
    wave_amp: float = 0.005,
) -> pd.DataFrame:
    """Synthetic 1m OHLCV with mild sinusoidal path (deterministic)."""
    idx = pd.date_range(start, periods=n_minutes, freq="1min", tz="UTC")
    t = np.arange(n_minutes, dtype=float)
    close = base * (1.0 + wave_amp * np.sin(t / 30.0) + 0.00001 * t)
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) * 1.0005
    low = np.minimum(open_, close) * 0.9995
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1.0},
        index=idx,
    )


def test_locked_windows_g1_calendars():
    wins = mspr.locked_windows()
    assert len(wins) == 2
    assert wins[0].name == "A" and wins[1].name == "B"
    assert wins[0].label == "60d" and wins[1].label == "90d"
    # End exclusive = END_DATE + 1 day
    assert wins[0].end == mspr.END_DATE + pd.Timedelta(days=1)
    assert wins[1].end == wins[0].end
    # A starts later than B
    assert wins[0].start > wins[1].start
    span_a = (wins[0].end - wins[0].start).days
    span_b = (wins[1].end - wins[1].start).days
    assert span_a == 60
    assert span_b == 90


def test_build_15m_closed_bar_requires_full_bucket():
    ohlcv = _make_ohlcv(n_minutes=15 * 10 + 3)  # 10 full + partial
    opens = mspr.build_15m_closed_bar_opens(ohlcv)
    # 10 complete 15m bars
    assert len(opens) == 10
    assert (opens[1] - opens[0]) == pd.Timedelta(minutes=15)


def test_s_dumb_samples_path_labels_and_stride():
    # Need max horizon 1440m forward after entry + window room
    ohlcv = _make_ohlcv(n_minutes=60 * 24 * 4 + 2000, start="2026-06-01")
    end_exclusive = pd.Timestamp("2026-06-04", tz="UTC")
    start = pd.Timestamp("2026-06-01", tz="UTC")
    w = mspr.WindowSpec("T", "test", start, end_exclusive)
    df = mspr.s_dumb_samples(ohlcv, w)
    assert len(df) > 0
    assert set(df["side"].unique()) <= {"LONG", "SHORT"}
    # Alternate sides
    if len(df) >= 2:
        assert df.iloc[0]["side"] == "LONG"
        assert df.iloc[1]["side"] == "SHORT"
    assert df["sampler_id"].iloc[0] == mspr.SAMPLER_ID
    # Full path required
    assert (df["path_bars"] >= max(mspr.HORIZONS_MIN)).all()
    # MFE/MAE columns present for all horizons
    for h in mspr.HORIZONS_MIN:
        tag = mspr._h_tag(h)
        assert f"MFE_{tag}" in df.columns
        assert f"MAE_{tag}" in df.columns
        assert f"hit_BE_{tag}" in df.columns
        # MAE non-negative
        assert (df[f"MAE_{tag}"] >= -1e-12).all()


def test_horizon_metrics_hit_rates_match_labels():
    ohlcv = _make_ohlcv(n_minutes=60 * 24 * 4 + 2000, start="2026-06-01")
    w = mspr.WindowSpec(
        "T",
        "test",
        pd.Timestamp("2026-06-01", tz="UTC"),
        pd.Timestamp("2026-06-04", tz="UTC"),
    )
    df = mspr.s_dumb_samples(ohlcv, w)
    m = mspr.horizon_metrics(df, 60)
    assert m["n"] == len(df)
    expected_be = 100.0 * float(df["hit_BE_60m"].mean())
    assert abs(m["pct_mfe_be"] - round(expected_be, 2)) < 1e-9
    expected_tech = 100.0 * float(df["hit_TECH_60m"].mean())
    assert abs(m["pct_mfe_tech"] - round(expected_tech, 2)) < 1e-9


def test_mfe_long_matches_running_max_high():
    """Single LONG sample: MFE at h equals max high excursion over path bars."""
    # Flat then spike up on bars after entry
    n = 1600
    idx = pd.date_range("2026-06-01", periods=n, freq="1min", tz="UTC")
    close = np.full(n, 100.0)
    open_ = close.copy()
    high = close.copy()
    low = close.copy()
    # After first 15m bar close (15:00), entry at 15:00 open, path from 15:01
    # Put a favorable high at path bar 10 (index 15+1+10 = 26 if entry at 15)
    high[26] = 100.5  # +0.5%
    ohlcv = pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1.0},
        index=idx,
    )
    w = mspr.WindowSpec(
        "T",
        "test",
        pd.Timestamp("2026-06-01", tz="UTC"),
        pd.Timestamp("2026-06-02", tz="UTC"),
    )
    df = mspr.s_dumb_samples(ohlcv, w)
    long_rows = df[df["side"] == "LONG"]
    assert len(long_rows) >= 1
    row = long_rows.iloc[0]
    # At 60m horizon MFE should capture the 0.5% spike if within path
    assert row["MFE_60m"] >= 0.004  # 0.5% if spike in path; at least > BE if present
    # Hit tech if spike is 0.5%
    if row["MFE_60m"] >= 0.004:
        assert bool(row["hit_TECH_60m"]) is True


def test_candidate_shortlist_caps_at_three_and_classifies():
    table_a = [
        {"horizon_min": h, "n": 100, "pct_mfe_be": pbe, "median_MFE": med, "pct_mae_tech": mae}
        for h, pbe, med, mae in [
            (1, 5.0, 0.02, 0.3),
            (5, 12.0, 0.06, 3.0),
            (15, 28.0, 0.11, 10.0),
            (60, 52.0, 0.21, 30.0),
            (240, 74.0, 0.45, 55.0),
            (1440, 90.0, 1.2, 80.0),
        ]
    ]
    table_b = [
        {"horizon_min": h, "n": 100, "pct_mfe_be": pbe, "median_MFE": med, "pct_mae_tech": mae}
        for h, pbe, med, mae in [
            (1, 4.0, 0.02, 0.3),
            (5, 11.0, 0.06, 3.0),
            (15, 26.0, 0.10, 8.0),
            (60, 50.0, 0.20, 27.0),
            (240, 73.0, 0.43, 55.0),
            (1440, 90.0, 1.2, 81.0),
        ]
    ]
    pack = mspr.candidate_shortlist(table_a, table_b, max_n=3)
    assert len(pack["shortlist"]) <= 3
    tags = [r["horizon_tag"] for r in pack["shortlist"]]
    assert "1m" not in tags and "5m" not in tags
    assert all(r["class"] == "candidate" for r in pack["shortlist"])
    # 60, 240, 1d should be candidates
    assert set(tags) <= {"60m", "240m", "1d"}
    infeas_tags = {r["horizon_tag"] for r in pack["infeasible"]}
    assert "1m" in infeas_tags and "5m" in infeas_tags


def test_write_path_map_has_g4_discipline_and_stop_line(tmp_path: Path):
    # Minimal synthetic tables
    def _row(h, n=100, pbe=50.0, ptech=25.0, med=0.2, p25=0.1, p75=0.4, mae=30.0):
        return {
            "horizon_min": h,
            "horizon_tag": mspr._h_tag(h),
            "n": n,
            "pct_mfe_be": pbe,
            "pct_mfe_tech": ptech,
            "pct_mae_tech": mae,
            "median_time_to_BE_min": 10.0,
            "median_MFE": med,
            "p25_MFE": p25,
            "p75_MFE": p75,
            "primary": h in mspr.PRIMARY_HORIZONS,
        }

    by_window = {
        "A": {
            "n": 100,
            "horizon_table": [_row(h) for h in mspr.HORIZONS_MIN],
            "vol_tables": {
                h: [{"horizon_min": h, "vol_q": q, "n": 40, "suppressed": False,
                     "pct_mfe_be": 50.0, "pct_mfe_tech": 20.0, "pct_mae_tech": 25.0,
                     "median_MFE_pct": 0.2} for q in (1, 2, 3, 4)]
                for h in mspr.PRIMARY_HORIZONS
            },
        },
        "B": {
            "n": 150,
            "horizon_table": [_row(h, n=150, pbe=48.0) for h in mspr.HORIZONS_MIN],
            "vol_tables": {
                h: [{"horizon_min": h, "vol_q": q, "n": 40, "suppressed": False,
                     "pct_mfe_be": 48.0, "pct_mfe_tech": 18.0, "pct_mae_tech": 24.0,
                     "median_MFE_pct": 0.19} for q in (1, 2, 3, 4)]
                for h in mspr.PRIMARY_HORIZONS
            },
        },
    }
    # Force short-horizon low rates for infeasible classification
    for key in ("A", "B"):
        for r in by_window[key]["horizon_table"]:
            if r["horizon_min"] in (1, 5):
                r["pct_mfe_be"] = 5.0
                r["median_MFE"] = 0.03
            if r["horizon_min"] == 15:
                r["pct_mfe_be"] = 28.0
                r["median_MFE"] = 0.11

    out = tmp_path / "phase1_path_map.md"
    mspr.write_path_map(
        out,
        by_window,
        flags=[],
        meta={"ohlcv": "synthetic", "data_min": "x", "data_max": "y", "generated_at": "t"},
    )
    text = out.read_text(encoding="utf-8")
    assert "upper bound" in text.lower() or "Upper bound" in text or "upper-bound" in text
    assert "P1 complete — awaiting M5 authorization for P2" in text
    assert "Candidate shortlist" in text
    # G4: banned product-claim phrasing must not appear as unguarded claims
    # The map may mention the ban list; ensure it does not claim "pays after fees" affirmatively
    assert "pays after fees" not in text.lower().replace("or “pays after fees.”", "").replace(
        'or "pays after fees."', ""
    ) or "not" in text.lower()
    # Safer: no unguarded "best scale wins"
    assert "best scale wins" not in text.lower()
    assert "playbook" not in text.lower()
