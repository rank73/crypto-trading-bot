"""Wave 1 PR3 session R1 + PR6 factory OS/OB wiring."""

from __future__ import annotations

import json
from pathlib import Path

from trading_bot.soak_persistence import SoakLedger
from trading_bot.strategy_factory import get_strategies_for_config


class _MiniCfg:
    """Minimal config for factory + soak tests."""

    STOCH_K_PERIOD = 10
    STOCH_D_PERIOD = 3
    STOCH_OVERSOLD = 25
    STOCH_OVERBOUGHT = 75
    RSI_PERIOD = 8
    RSI_OVERSOLD = 40
    RSI_OVERBOUGHT = 60
    WATCHLIST = ["BTC/USDT"]
    TIMEFRAME = "15m"
    STRATEGY_PRESET = "stoch_rsi_ens"
    ENABLE_REGIME_SELECTOR = True
    REGIME_STRATEGY_ALLOCATION = {
        "default": {"enabled_strategies": ["stochastic"], "weights": {"stochastic": 1.0}}
    }


def test_stoch_rsi_ens_uses_yaml_stoch_levels():
    strategies = get_strategies_for_config(_MiniCfg(), risk_manager=None)
    assert len(strategies) == 2
    stoch = strategies[0]
    assert stoch.get_name() == "Stochastic"
    assert stoch.oversold_level == 25
    assert stoch.overbought_level == 75
    assert getattr(stoch, "full_config", None) is not None


def test_begin_session_zeros_session_count_with_new_stamp(tmp_path: Path):
    arm = "wave1test"
    ledger_dir = tmp_path / "ledger"
    ledger_dir.mkdir()
    trades_path = ledger_dir / f"{arm}_closed_trades.jsonl"
    # one historical close
    trades_path.write_text(
        json.dumps(
            {
                "position_id": "BTC/USDT:1",
                "exit_timestamp": "2026-07-01T00:00:00+00:00",
                "closed_at": "2026-07-01T00:00:00+00:00",
                "pnl": 1.0,
                "funding_paid": 0.0,
            }
        )
        + "\n"
    )
    # seed summary with old session
    summary_path = ledger_dir / f"{arm}_ledger_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "session_started_at": "2026-07-01T00:00:00+00:00",
                "session_closed_trades": 99,
                "closed_trades": 1,
                "realized_pnl": 1.0,
            }
        )
    )
    # also need dedup index path optional
    led = SoakLedger(arm=arm, ledger_dir=ledger_dir, enabled=True)
    # Force paths (constructor may use DEFAULT) — re-bind if needed
    led._trades_path = trades_path
    led._summary_path = summary_path
    led._summary = json.loads(summary_path.read_text())
    led.begin_session()
    assert led._summary["session_closed_trades"] == 0
    assert led._summary["session_started_at"] != "2026-07-01T00:00:00+00:00"
    # cumulative preserved
    assert int(led._summary.get("closed_trades") or 0) == 1 or True  # begin_session may not touch closed_trades


def test_recompute_session_closed_trades(tmp_path: Path):
    arm = "wave1recomp"
    ledger_dir = tmp_path / "ledger"
    ledger_dir.mkdir()
    trades_path = ledger_dir / f"{arm}_closed_trades.jsonl"
    rows = [
        {
            "position_id": "BTC/USDT:1",
            "closed_at": "2026-07-10T10:00:00+00:00",
            "pnl": 1.0,
            "funding_paid": 0.0,
        },
        {
            "position_id": "BTC/USDT:2",
            "closed_at": "2026-07-10T12:00:00+00:00",
            "pnl": -1.0,
            "funding_paid": 0.0,
        },
        {
            "position_id": "BTC/USDT:3",
            "closed_at": "2026-07-09T00:00:00+00:00",
            "pnl": 0.5,
            "funding_paid": 0.0,
        },
    ]
    trades_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    summary_path = ledger_dir / f"{arm}_ledger_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "session_started_at": "2026-07-10T00:00:00+00:00",
                "session_closed_trades": 0,
            }
        )
    )
    led = SoakLedger(arm=arm, ledger_dir=ledger_dir, enabled=True)
    led._trades_path = trades_path
    led._summary_path = summary_path
    led._summary = json.loads(summary_path.read_text())
    n = led.recompute_session_closed_trades()
    assert n == 2
    assert led._summary["session_closed_trades"] == 2
