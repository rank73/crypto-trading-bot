"""Honesty fingerprint: live birth is not per-candle HMM until wired."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from trading_bot.measurement_integrity import collect_effective_integrity_params
from trading_bot.status_snapshot import write_status_snapshot


def test_collect_effective_integrity_params_includes_birth_fingerprint():
    cfg = SimpleNamespace(
        ENABLE_LIVE_HMM_REGIME=True,
        enable_funding_accrual=False,
        TRAILING_STOP_ENABLED=False,
        BACKTEST_FILL_MODE="open",
        CLOSED_BAR_SIGNALS_ONLY=True,
    )
    params = collect_effective_integrity_params(cfg)
    assert params["live_signal_birth_per_candle_hmm"] is False
    assert "per_candle" in (params.get("live_signal_birth_per_candle_hmm_note") or "")


class _FakeRisk:
    def __init__(self) -> None:
        self._current_drawdown_pct = 0.0
        self.max_drawdown_pct = 20.0

    @property
    def daily_loss_triggered(self) -> bool:
        return False


class _FakeExecution:
    def __init__(self) -> None:
        self._open_positions = []
        self._harness_bridge = None
        self.soak_metrics = None
        self._closed_trades = []
        self._realized_pnl = 0.0

    def get_closed_trades(self):
        return self._closed_trades

    def _use_harness_execution_path(self):
        return False


class _FakeEngine:
    def __init__(self, tmp_path: Path) -> None:
        self.config = SimpleNamespace(
            MODE="paper",
            PAPER_SOAK_ARM="champion",
            paper_soak_arm="champion",
            config_path="experiments/configs/paper_stoch_minimal_v1_bc72h_soak.yaml",
            INITIAL_BALANCE=10000.0,
            BALANCE=10000.0,
            PAPER_STATUS_FILE=str(tmp_path / "champion_status.json"),
            MAX_HOLD_HOURS=336.0,
            REGIME_MAX_HOLD_HOURS={},
            ENABLE_REGIME_SELECTOR=True,
            EXECUTION_DRY_RUN=True,
            ENABLE_LIVE_EXECUTION_MODEL=True,
            TIMEFRAME="15m",
            BACKTEST_INTERVAL="15m",
            FEE_RATE=0.001,
            STRATEGY_PRESET="stoch_rsi_ens",
        )
        self.risk_manager = _FakeRisk()
        self.execution = _FakeExecution()
        self.strategy = SimpleNamespace(
            _last_selector_config=None,
            _last_selector_regime=None,
            _selector_enabled_strategy_names=None,
            _selector_active_weights=None,
        )
        self.micro_confirmation = None
        self._market_data_interval = 60
        self._iteration_count = 1
        self._soak_started_at = datetime.now(timezone.utc).isoformat()
        self._cumulative_soak_started_at = None
        self._soak_ledger = None

    def get_pnl(self):
        return {
            "total_realized_pnl": 0.0,
            "total_unrealized_pnl": 0.0,
            "total_balance": 10000.0,
            "initial_balance": 10000.0,
        }


def test_status_snapshot_includes_birth_fingerprint(tmp_path: Path):
    engine = _FakeEngine(tmp_path)
    write_status_snapshot(engine)
    payload = json.loads(Path(engine.config.PAPER_STATUS_FILE).read_text())
    assert payload["live_signal_birth_per_candle_hmm"] is False
