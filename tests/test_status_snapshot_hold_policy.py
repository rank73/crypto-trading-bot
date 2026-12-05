"""Status snapshot exports regime max-hold policy and per-position resolved limits."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from trading_bot.status_snapshot import write_status_snapshot


class _FakeRisk:
    def __init__(self) -> None:
        self._current_drawdown_pct = 0.0
        self.max_drawdown_pct = 20.0

    @property
    def daily_loss_triggered(self) -> bool:
        return False


class _FakePosition:
    def __init__(self, *, symbol: str, side: str, entry_price: float, size: float) -> None:
        self.symbol = symbol
        self.side = side
        self.entry_price = entry_price
        self.current_price = entry_price
        self.size = size
        self.unrealized_pnl = 0.0


class _FakeExecution:
    def __init__(self, open_entries: list) -> None:
        self._open_positions = open_entries
        self._harness_bridge = object()
        self.soak_metrics = None
        self._closed_trades = []
        self._realized_pnl = 0.0

    def get_closed_trades(self):
        return self._closed_trades

    def _use_harness_execution_path(self):
        return True


class _FakeEngine:
    def __init__(self, tmp_path: Path) -> None:
        entry_ts = datetime.now(timezone.utc) - timedelta(hours=20)
        self.config = SimpleNamespace(
            MODE="paper",
            PAPER_SOAK_ARM="champion_bc72h",
            paper_soak_arm="champion_bc72h",
            config_path="experiments/configs/paper_stoch_minimal_v1_bc72h_soak.yaml",
            INITIAL_BALANCE=10000.0,
            BALANCE=10000.0,
            PAPER_STATUS_FILE=str(tmp_path / "champion_status.json"),
            MAX_HOLD_HOURS=336.0,
            REGIME_MAX_HOLD_HOURS={"bear_chop": 72.0, "default": 336.0},
            ENABLE_REGIME_SELECTOR=True,
        )
        self.risk_manager = _FakeRisk()
        self.execution = _FakeExecution(
            [
                {
                    "id": "BTC/USDT:1",
                    "position": _FakePosition(
                        symbol="BTC/USDT",
                        side="long",
                        entry_price=63000.0,
                        size=0.005,
                    ),
                    "trade": {
                        "symbol": "BTC/USDT",
                        "side": "long",
                        "entry_price": 63000.0,
                        "size": 0.005,
                        "regime": {"regime": "bear_chop"},
                        "entry_timestamp": entry_ts.isoformat(),
                    },
                }
            ]
        )
        self.strategy = SimpleNamespace(
            _last_selector_config="experiments/configs/research/research_ensemble_bc_bt_v0.yaml",
            _last_selector_regime="bear_chop",
            _selector_enabled_strategy_names=["Stochastic", "RSI"],
            _selector_active_weights={"Stochastic": 0.65, "RSI": 0.35},
        )
        self._market_data_interval = 60
        self._iteration_count = 1
        self._soak_started_at = datetime.now(timezone.utc).isoformat()
        self._soak_ledger = None

    def get_pnl(self):
        return {
            "total_realized_pnl": 0.0,
            "total_unrealized_pnl": 0.0,
            "total_balance": 10000.0,
        }


def test_status_snapshot_exports_regime_max_hold_policy(tmp_path: Path):
    engine = _FakeEngine(tmp_path)
    write_status_snapshot(engine)

    status = json.loads((tmp_path / "champion_status.json").read_text())
    assert status["max_hold_hours"] == 336.0
    assert status["regime_max_hold_hours"] == {"bear_chop": 72.0, "default": 336.0}

    detail = status["open_positions_detail"][0]
    assert detail["regime"] == "bear_chop"
    assert detail["max_hold_hours"] == 72.0
    assert detail["hold_hours_remaining"] == 52.0