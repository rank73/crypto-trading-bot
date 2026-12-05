"""Per-arm rich observability paths."""

from __future__ import annotations

import json
from pathlib import Path

from trading_bot import observability
from trading_bot.models import Signal


def test_rich_logs_use_arm_subdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PAPER_SOAK_ARM", "champion")

    sig = Signal("BTC/USDT", "long", 0.01, 60000.0, 0.8, "Stoch", None, 58000, 62000)
    observability.log_rich_paper_signals(
        signals=[sig],
        regime_info={"regime": "low_vol_ranging"},
        extra_context={"paper_soak_arm": "champion"},
        enabled=True,
    )

    arm_dir = tmp_path / "logs" / "paper_rich" / "champion"
    files = list(arm_dir.glob("paper_signals_*.jsonl"))
    assert len(files) == 1
    row = json.loads(files[0].read_text().strip())
    assert row["symbol"] == "BTC/USDT"


def test_resolve_arm_from_extra_context():
    assert observability._resolve_soak_arm({"paper_soak_arm": "sacred"}) == "sacred"
    assert observability._resolve_soak_arm({"arm": "champion"}) == "champion"


def test_resolve_arm_from_signal_metadata():
    assert (
        observability._resolve_soak_arm(
            signal_metadata={"paper_soak_arm": "champion"},
        )
        == "champion"
    )