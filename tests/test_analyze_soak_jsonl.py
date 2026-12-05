"""Tests for soak jsonl health analyzer."""

import json
from pathlib import Path

from scripts.analyze_soak_jsonl import analyze_jsonl

ROOT = Path(__file__).resolve().parents[1]


def test_analyze_jsonl_since_filter(tmp_path):
    path = tmp_path / "sample.jsonl"
    rows = [
        {
            "event_time": "2026-06-24T10:00:00+00:00",
            "strategy_name": "Weighted_Vote(long=14.0, short=3.0)",
            "regime": {"regime": "low_vol_ranging"},
            "side": "long",
            "symbol": "BTC/USDT",
            "confidence": 0.8,
        },
        {
            "event_time": "2026-06-24T14:00:00+00:00",
            "strategy_name": "Weighted_Vote(long=6.0, short=2.0)",
            "regime": {"regime": "high_ranging"},
            "side": "short",
            "symbol": "BTC/USDT",
            "confidence": 0.6,
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    report = analyze_jsonl(path, since="2026-06-24T13:00:00+00:00")
    assert report["records_analyzed"] == 1
    assert report["abl004_proxy"] == "LIKELY_STOCH_ONLY"
    assert report["regimes"] == {"high_ranging": 1}