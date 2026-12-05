"""ABL-004: champion yaml must use stoch_minimal preset (not legacy 5-oscillator)."""

from pathlib import Path

from trading_bot.config import Config
from trading_bot.status_snapshot import _balance_fields
from trading_bot.strategies.stochastic import StochasticStrategy
from trading_bot.strategy_factory import _is_stoch_only_allocation, get_strategies_for_config

ROOT = Path(__file__).resolve().parents[1]
CHAMPION = ROOT / "experiments/configs/paper_stoch_minimal_v0.yaml"
SACRED = ROOT / "experiments/configs/max_volume.yaml"


def test_champion_yaml_is_stoch_only_allocation():
    config = Config(str(CHAMPION))
    assert _is_stoch_only_allocation(config)


def test_champion_yaml_builds_single_stochastic_strategy():
    config = Config(str(CHAMPION))
    strategies = get_strategies_for_config(config, risk_manager=None)
    assert len(strategies) == 1
    assert isinstance(strategies[0], StochasticStrategy)


def test_sacred_yaml_stays_legacy_five_strategies():
    config = Config(str(SACRED))
    assert not _is_stoch_only_allocation(config)
    strategies = get_strategies_for_config(config, risk_manager=None, preset="legacy_baseline")
    assert len(strategies) == 5


def test_balance_fields_derives_total_when_stale():
    class _Cfg:
        balance = 10000

    out = _balance_fields(
        {"realized_pnl": -24.71, "total_balance": 10000, "unrealized_pnl": 0},
        _Cfg(),
    )
    assert out["realized"] == -24.71
    assert out["total_balance"] == 9975.29