"""Tests for soak vs H1 comparison."""

import json
from pathlib import Path

from scripts.compare_soak_vs_h1 import build_report


def test_build_report_flags_regime_taxonomy_mismatch(tmp_path):
    h1 = tmp_path / "h1.json"
    h1.write_text(
        json.dumps({
            "window": {"start": "2026-01-01", "end": "2026-06-06"},
            "closed_trades": [
                {
                    "regime": "low_vol_ranging",
                    "exit_reason": "take_profit",
                    "pnl": 100.0,
                    "net_pnl": 100.0,
                },
                {
                    "regime": "bear_trend",
                    "exit_reason": "stop_loss",
                    "pnl": -10.0,
                    "net_pnl": -10.0,
                },
            ],
        })
    )
    jsonl = tmp_path / "signals.jsonl"
    jsonl.write_text(
        json.dumps({
            "event_time": "2026-06-24T14:00:00+00:00",
            "regime": {"regime": "high_ranging"},
            "symbol": "BTC/USDT",
            "side": "long",
        })
        + "\n"
    )
    report = build_report(
        h1_path=h1,
        jsonl_path=jsonl,
        since="2026-06-24T13:00:00+00:00",
    )
    assert report["h1"]["low_vol_pnl_share_pct"] > 80
    assert "high_ranging" in report["soak_jsonl"]["by_regime"]
    assert any("taxonomy" in f.lower() for f in report["findings"])