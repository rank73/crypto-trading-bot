"""Tests for price/structure anti-chase entry filters."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from trading_bot.entry_anti_chase_filters import (
    apply_extension_guard_filter,
    apply_reentry_ceiling_filter,
    resolve_tp_reference_price,
)
from trading_bot.grc_research_filters import apply_grc_defensive_rotation
from trading_bot.models import Signal


class _Cfg:
    ENTRY_ANTI_CHASE = {
        "enabled": True,
        "reentry_ceiling": {
            "enabled": True,
            "lookback_hours": 48,
            "use_max_tp_in_lookback": True,
            "min_below_last_tp_ratio": 0.995,
        },
        "extension_guard": {
            "enabled": True,
            "rolling_high_hours": 48,
            "rolling_high_ratio": 0.98,
            "rsi_min": 55,
            "regimes": ["bear_trend"],
        },
    }
    GRC_RESEARCH = {
        "enabled": True,
        "defensive_rotation": {
            "mode": "hybrid",
            "rsi_min": 50,
            "structure_trends": ["bear_trend", "ranging"],
        },
    }


def _write_closed_trades(path: Path, rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def test_reentry_ceiling_blocks_jul10_style_chase(tmp_path):
    ledger = tmp_path / "champion_closed_trades.jsonl"
    _write_closed_trades(
        ledger,
        [
            {
                "symbol": "BTC/USDT",
                "side": "long",
                "exit_reason": "take_profit",
                "exit_price": 64321.07,
                "closed_at": "2026-07-10T09:31:18+00:00",
            },
            {
                "symbol": "BTC/USDT",
                "side": "long",
                "exit_reason": "take_profit",
                "exit_price": 64257.47,
                "closed_at": "2026-07-10T09:21:11+00:00",
            },
        ],
    )

    cfg = _Cfg()
    cfg._ledger_dir = tmp_path
    cfg.PAPER_SOAK_ARM = "champion"

    ref = resolve_tp_reference_price(
        cfg,
        symbol="BTC/USDT",
        now=pd.Timestamp("2026-07-10T13:15:00", tz="UTC"),
    )
    assert ref == pytest.approx(64321.07)

    drops: list[str] = []

    def record_drop(_metrics, reason, **_kw):
        drops.append(reason)

    sig = Signal(symbol="BTC/USDT", side="long", size=0.01, price=64181.31)
    kept = apply_reentry_ceiling_filter(
        [sig],
        cfg,
        snapshot={"close": 64181.31},
        record_drop=record_drop,
        now=pd.Timestamp("2026-07-10T13:15:00", tz="UTC"),
    )
    assert kept == []
    assert drops == ["reentry_above_tp_band"]


def test_reentry_ceiling_allows_lower_entry(tmp_path):
    ledger = tmp_path / "champion_closed_trades.jsonl"
    _write_closed_trades(
        ledger,
        [
            {
                "symbol": "BTC/USDT",
                "side": "long",
                "exit_reason": "take_profit",
                "exit_price": 64321.07,
                "closed_at": "2026-07-10T09:31:18+00:00",
            },
        ],
    )
    cfg = _Cfg()
    cfg._ledger_dir = tmp_path
    cfg.PAPER_SOAK_ARM = "champion"

    sig = Signal(symbol="BTC/USDT", side="long", size=0.01, price=62845.28)
    kept = apply_reentry_ceiling_filter(
        [sig],
        cfg,
        snapshot={"close": 62845.28},
        now=pd.Timestamp("2026-07-10T13:15:00", tz="UTC"),
    )
    assert len(kept) == 1


def test_extension_guard_blocks_extended_bear_trend():
    cfg = _Cfg()
    n = 200
    highs = [60000 + i * 20 for i in range(n)]
    closes = highs[:]
    df = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-07-01", periods=n, freq="15min", tz="UTC"),
            "open": closes,
            "high": highs,
            "low": [c - 50 for c in closes],
            "close": closes,
            "volume": [1.0] * n,
        }
    )
    snapshot = {"close": closes[-1], "rsi_14": 60.0}
    drops: list[str] = []

    def record_drop(_metrics, reason, **_kw):
        drops.append(reason)

    sig = Signal(symbol="BTC/USDT", side="long", size=0.01, price=closes[-1])
    kept = apply_extension_guard_filter(
        [sig],
        cfg,
        market_window=df,
        snapshot=snapshot,
        regime_info={"regime": "bear_trend"},
        record_drop=record_drop,
    )
    assert kept == []
    assert drops == ["extension_guard"]


def test_defensive_rotation_blocks_resistance_rsi():
    cfg = _Cfg()
    snapshot = {
        "ready": True,
        "structure_trend": "bear_trend",
        "in_resistance_zone": True,
        "rsi_14": 55.0,
        "close": 64000.0,
    }
    drops: list[str] = []

    def record_drop(_metrics, reason, **_kw):
        drops.append(reason)

    sig = Signal(symbol="BTC/USDT", side="long", size=0.01)
    kept = apply_grc_defensive_rotation(
        [sig],
        cfg,
        snapshot,
        record_drop=record_drop,
    )
    assert kept == []
    assert drops == ["grc_defensive_rotation"]