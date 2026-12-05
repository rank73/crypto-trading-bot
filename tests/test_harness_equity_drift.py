"""Harness equity must match economic identity after ledger restore / restart."""

from __future__ import annotations

from types import SimpleNamespace

from trading_bot.execution import ExecutionEngine
from trading_bot.models import Position
from trading_bot.risk_manager import RiskManager
from trading_bot.status_snapshot import _equity_source, _expected_equity

INITIAL = 10000.0
REALIZED = 1.4039


def _restored_open_positions() -> list[dict]:
    pos1 = Position(symbol="BTC/USDT", side="long", size=0.003806, entry_price=62433.85)
    pos1.update_price(62056.3)
    pos2 = Position(symbol="BTC/USDT", side="long", size=0.003811, entry_price=63956.39)
    pos2.update_price(62056.3)
    return [
        {"id": "BTC/USDT:3", "position": pos1, "trade": {}},
        {"id": "BTC/USDT:4", "position": pos2, "trade": {}},
    ]


def _harness_engine_with_restored_opens(
    *,
    bridge_capital: float,
    stale_history_unrealized: float = 0.0,
) -> ExecutionEngine:
    engine = ExecutionEngine.__new__(ExecutionEngine)
    engine.config = SimpleNamespace(
        INITIAL_BALANCE=INITIAL,
        ENABLE_EXECUTION_HELPERS_PARITY=True,
    )
    engine.connector = None
    engine.risk_manager = RiskManager(balance=INITIAL)
    engine._realized_pnl = REALIZED
    engine._pnl_history = [
        {
            "unrealized_pnl": stale_history_unrealized,
            "realized_pnl": REALIZED,
            "total_pnl": REALIZED + stale_history_unrealized,
        }
    ]
    engine._open_positions = _restored_open_positions()
    engine._harness_bridge = SimpleNamespace(state=SimpleNamespace(capital=bridge_capital))
    return engine


def test_restored_opens_free_cash_bridge_no_equity_drift():
    """Regression: restart with open book must not double-count deployed margin."""
    engine = _harness_engine_with_restored_opens(bridge_capital=9520.0161)

    unrealized = engine._unrealized_pnl_total()
    deployed = engine._deployed_notional()
    pnl = engine.get_pnl()
    expected = _expected_equity(
        initial_balance=INITIAL,
        realized=REALIZED,
        unrealized=unrealized,
        equity_source=_equity_source(engine),
        deployed_entry=deployed,
    )

    assert abs(pnl["total_balance"] - expected) < 0.05
    assert abs(pnl["total_unrealized_pnl"] - unrealized) < 0.05
    assert abs(pnl["total_balance"] - (INITIAL + REALIZED + unrealized)) < 0.05


def test_stale_pnl_history_does_not_zero_unrealized():
    engine = _harness_engine_with_restored_opens(
        bridge_capital=9520.0161,
        stale_history_unrealized=0.0,
    )
    live_unrealized = engine._unrealized_pnl_total()
    assert live_unrealized < -5.0
    pnl = engine.get_pnl()
    assert abs(pnl["total_unrealized_pnl"] - live_unrealized) < 0.01


def test_bridge_init_uses_free_cash_estimate_with_open_positions():
    engine = ExecutionEngine.__new__(ExecutionEngine)
    engine.config = SimpleNamespace(INITIAL_BALANCE=INITIAL)
    engine._realized_pnl = REALIZED
    engine._harness_bridge = None
    engine._open_positions = _restored_open_positions()[:1]

    free_cash = engine._harness_free_cash_estimate()
    assert abs(free_cash - (INITIAL + REALIZED - engine._deployed_notional())) < 0.01