"""Status snapshot equity identity must match harness economic equity."""

from pathlib import Path
from types import SimpleNamespace

from trading_bot.models import Position
from trading_bot.status_snapshot import (
    _equity_source,
    _expected_equity,
    _harness_equity_path,
    _sync_arm_pidfile,
)


def _harness_execution(*, bridge=None, open_positions=None):
    return SimpleNamespace(
        _harness_bridge=bridge,
        _open_positions=open_positions or [],
        _use_harness_execution_path=lambda: True,
    )


def test_harness_equity_path_before_first_entry():
    """Bridge is lazy-init; harness path must still use economic equity accounting."""
    execution = _harness_execution(bridge=None, open_positions=[])
    assert _harness_equity_path(execution) is True
    assert _equity_source(execution) == "harness_economic_equity"


def test_harness_open_position_no_equity_drift():
    """Regression: deployed margin must not inflate expected_equity vs total_balance."""
    position = Position(symbol="BTC/USDT", side="short", size=0.008, entry_price=62500.0)
    position.update_price(62480.0)
    execution = _harness_execution(
        bridge=SimpleNamespace(state=SimpleNamespace(capital=9500.0)),
        open_positions=[{"id": "BTC/USDT:1", "position": position, "trade": {}}],
    )
    assert _equity_source(execution) == "harness_economic_equity"

    initial = 10000.0
    realized = 0.0
    unrealized = float(position.unrealized_pnl)
    deployed_entry = 500.0
    total_balance = round(initial + realized + unrealized, 4)

    expected = _expected_equity(
        initial_balance=initial,
        realized=realized,
        unrealized=unrealized,
        equity_source=_equity_source(execution),
        deployed_entry=deployed_entry,
    )
    assert expected == total_balance
    assert abs(total_balance - expected) < 0.01


def test_sync_arm_pidfile_updates_champion_pid(tmp_path: Path):
    status_path = tmp_path / "champion_status.json"
    pid_path = tmp_path / "champion.pid"
    pid_path.write_text("9999\n")

    _sync_arm_pidfile(status_path, 2106845)

    assert pid_path.read_text().strip() == "2106845"


def test_sync_arm_pidfile_skips_non_soak_status(tmp_path: Path):
    status_path = tmp_path / "status.json"
    pid_path = tmp_path / "champion.pid"

    _sync_arm_pidfile(status_path, 12345)

    assert not pid_path.exists()