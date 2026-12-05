"""Kill-switch drawdown must use cash+unrealized, not stale init balance."""

from types import SimpleNamespace

from trading_bot.execution import ExecutionEngine
from trading_bot.risk_manager import RiskManager


def _minimal_execution(*, realized: float = 32.67, unrealized: float = 0.0) -> ExecutionEngine:
    rm = RiskManager(balance=10000.0, max_drawdown_pct=20.0)
    engine = ExecutionEngine.__new__(ExecutionEngine)
    engine.config = SimpleNamespace(
        INITIAL_BALANCE=10000.0,
        ENABLE_EXECUTION_HELPERS_PARITY=True,
        USE_HARNESS_EXECUTION_PATH=False,
    )
    engine.connector = None
    engine.risk_manager = rm
    engine._realized_pnl = realized
    engine._harness_bridge = None
    engine._pnl_history = [
        {
            "unrealized_pnl": unrealized,
            "realized_pnl": realized,
            "total_pnl": realized + unrealized,
        }
    ]
    return engine


def test_get_pnl_uses_realized_not_stale_init_balance():
    engine = _minimal_execution(realized=32.67, unrealized=0.0)
    pnl = engine.get_pnl()
    assert pnl["total_balance"] == 10032.67
    assert engine.risk_manager._current_drawdown_pct == 0.0
    assert engine.risk_manager.balance == 10032.67


def test_reconcile_clears_false_kill_switch_from_inflated_peak():
    engine = _minimal_execution(realized=32.67, unrealized=0.0)
    engine.risk_manager._peak_balance = 19550.0
    engine.risk_manager._current_drawdown_pct = 48.7

    engine.get_pnl()

    assert engine.risk_manager._current_drawdown_pct == 0.0
    assert engine.risk_manager._peak_balance == 10032.67


def test_unrealized_added_to_cash_base_not_init():
    engine = _minimal_execution(realized=32.67, unrealized=5.0)
    pnl = engine.get_pnl()
    assert pnl["total_balance"] == 10037.67
    assert engine.risk_manager._current_drawdown_pct == 0.0


def test_harness_deployed_margin_not_counted_as_daily_loss():
    """Free cash drops on entry; equity must include deployed notional."""
    from trading_bot.models import Position

    rm = RiskManager(balance=10000.0, max_drawdown_pct=20.0, daily_loss_limit_pct=5.0)
    engine = ExecutionEngine.__new__(ExecutionEngine)
    engine.config = SimpleNamespace(
        INITIAL_BALANCE=10000.0,
        ENABLE_EXECUTION_HELPERS_PARITY=True,
        USE_HARNESS_EXECUTION_PATH=True,
    )
    engine.connector = None
    engine.risk_manager = rm
    engine._realized_pnl = 0.0
    engine._pnl_history = []
    bridge = SimpleNamespace(state=SimpleNamespace(capital=9500.0))
    engine._harness_bridge = bridge
    engine._open_positions = [
        {
            "id": "BTC/USDT:1",
            "position": Position(
                symbol="BTC/USDT",
                side="short",
                size=0.008,
                entry_price=62500.0,
            ),
            "trade": {},
        }
    ]
    engine._open_positions[0]["position"].update_price(62500.0)

    rm.check_daily_loss_limit(10000.0)
    pnl = engine.get_pnl()
    assert pnl["total_balance"] == 10000.0
    assert rm.check_daily_loss_limit(pnl["total_balance"]) is False


def test_harness_stacked_positions_after_close_not_daily_loss():
    """Regression: margin not returned to cash after close must not trip 5% CB."""
    from trading_bot.models import Position

    rm = RiskManager(balance=10000.0, max_drawdown_pct=20.0, daily_loss_limit_pct=5.0)
    engine = ExecutionEngine.__new__(ExecutionEngine)
    engine.config = SimpleNamespace(
        INITIAL_BALANCE=10000.0,
        ENABLE_EXECUTION_HELPERS_PARITY=True,
        USE_HARNESS_EXECUTION_PATH=True,
    )
    engine.connector = None
    engine.risk_manager = rm
    engine._realized_pnl = -0.47
    engine._pnl_history = []
    bridge = SimpleNamespace(state=SimpleNamespace(capital=8572.90))
    engine._harness_bridge = bridge
    long2 = Position(symbol="BTC/USDT", side="long", size=0.0076, entry_price=62376.66)
    long2.update_price(62466.5)
    long3 = Position(symbol="BTC/USDT", side="long", size=0.0072, entry_price=62416.03)
    long3.update_price(62466.5)
    engine._open_positions = [
        {"id": "BTC/USDT:2", "position": long2, "trade": {}},
        {"id": "BTC/USDT:3", "position": long3, "trade": {}},
    ]

    rm.check_daily_loss_limit(10000.0)
    pnl = engine.get_pnl()
    assert pnl["total_balance"] > 9990.0
    assert rm.check_daily_loss_limit(pnl["total_balance"]) is False