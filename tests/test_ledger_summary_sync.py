"""Tests for SoakLedger runtime summary sync (RC-L10)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from trading_bot.soak_persistence import SoakLedger
from trading_bot.status_snapshot import write_status_snapshot


class _FakeRisk:
    def __init__(self) -> None:
        self._current_drawdown_pct = 0.0
        self.max_drawdown_pct = 20.0

    @property
    def daily_loss_triggered(self) -> bool:
        return False


class _FakeExecution:
    def __init__(self, closed: list) -> None:
        self._open_positions = [{"id": "BTC/USDT:1"}, {"id": "ETH/USDT:2"}]
        self._harness_bridge = object()
        self.soak_metrics = None
        self._closed_trades = closed
        self._realized_pnl = sum(float(t.get("pnl") or 0) for t in closed)

    def get_closed_trades(self):
        return self._closed_trades

    def _use_harness_execution_path(self):
        return True


class _FakeEngine:
    def __init__(self, tmp_path: Path, closed: list) -> None:
        self.config = SimpleNamespace(
            MODE="paper",
            PAPER_SOAK_ARM="champion",
            paper_soak_arm="champion",
            config_path="experiments/configs/paper_stoch_minimal_v0.yaml",
            INITIAL_BALANCE=10000.0,
            PAPER_STATUS_FILE=str(tmp_path / "champion_status.json"),
        )
        self.risk_manager = _FakeRisk()
        self.execution = _FakeExecution(closed)
        self._market_data_interval = 60
        self._iteration_count = 1
        self._soak_started_at = "2026-07-02T12:00:00+00:00"
        ledger = SoakLedger(arm="champion", ledger_dir=tmp_path / "ledger", enabled=True)
        ledger.begin_session()
        ledger._summary["session_started_at"] = "2026-07-02T12:00:00+00:00"
        self._soak_ledger = ledger

    def get_pnl(self):
        realized = sum(float(t.get("pnl") or 0) for t in self.execution._closed_trades)
        return {
            "total_realized_pnl": realized,
            "total_unrealized_pnl": 0.0,
            "total_balance": 10000.0 + realized,
        }


def test_sync_runtime_summary_persists_fields(tmp_path: Path):
    ledger = SoakLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    ledger.begin_session()
    ledger.sync_runtime_summary(open_count=3, session_realized=12.34)

    summary_path = tmp_path / "champion_ledger_summary.json"
    payload = json.loads(summary_path.read_text())
    assert payload["open_positions"] == 3
    assert payload["session_realized_pnl"] == 12.34


def test_status_snapshot_populates_ledger_summary_runtime_fields(tmp_path: Path):
    session_start = "2026-07-02T12:00:00+00:00"
    closed = [
        {
            "pnl": 5.0,
            "closed_at": "2026-07-02T11:00:00+00:00",
        },
        {
            "pnl": 2.5,
            "exit_timestamp": "2026-07-02T13:00:00+00:00",
        },
        {
            "pnl": 1.0,
            "exit_timestamp": "2026-07-02T14:00:00+00:00",
        },
    ]
    engine = _FakeEngine(tmp_path, closed)
    write_status_snapshot(engine)

    summary = json.loads(
        (tmp_path / "ledger" / "champion_ledger_summary.json").read_text()
    )
    assert summary["open_positions"] == 2
    assert summary["session_realized_pnl"] == 3.5

    status = json.loads((tmp_path / "champion_status.json").read_text())
    assert status["ledger"]["open_positions"] == 2
    assert status["ledger"]["session_realized_pnl"] == 3.5