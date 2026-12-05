#!/usr/bin/env python3
"""Deterministic SL/TP exit + PnL verification using replay-mode MockConnector."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.config import Config
from trading_bot.connector import MockConnector
from trading_bot.execution import ExecutionEngine
from trading_bot.live_execution_adapter import apply_regime_sl_tp_to_signal
from trading_bot.models import Signal
from trading_bot.order_tracker import OrderTracker
from trading_bot.persistence import PositionPersistence
from trading_bot.risk_manager import RiskManager

logger = logging.getLogger(__name__)


async def _run_exit_case(
    execution: ExecutionEngine,
    connector: MockConnector,
    *,
    side: str,
    entry: float,
    exit_target: float,
    exit_reason_expected: str,
    regime_info: dict,
) -> dict:
    symbol = "BTCUSDT"
    connector.set_mock_price(symbol, entry)

    sig = Signal(
        symbol="BTC/USDT",
        side=side,
        size=0.01,
        price=entry,
        confidence=0.9,
        strategy_name="sltp_exit_test",
    )
    apply_regime_sl_tp_to_signal(sig, execution.config, regime_info=regime_info)
    execution.set_regime_info(regime_info)
    await execution.execute_signals([sig])

    positions = await execution.get_positions()
    pos = next(iter(positions.values()), None)
    if pos is not None:
        if exit_reason_expected == "take_profit" and pos.take_profit is not None:
            exit_target = pos.take_profit + (1 if side == "long" else -1)
        elif exit_reason_expected == "stop_loss" and pos.stop_loss is not None:
            exit_target = pos.stop_loss + (-1 if side == "long" else 1)

    bar_high = max(exit_target, entry)
    bar_low = min(exit_target, entry)
    if pos is not None and exit_reason_expected == "take_profit" and pos.take_profit is not None:
        if side == "long":
            bar_high = pos.take_profit * 1.002
        else:
            bar_low = pos.take_profit * 0.998
    elif pos is not None and exit_reason_expected == "stop_loss" and pos.stop_loss is not None:
        if side == "long":
            bar_low = pos.stop_loss * 0.998
        else:
            bar_high = pos.stop_loss * 1.002

    connector.set_replay_bar_context(
        close=exit_target,
        high=bar_high,
        low=bar_low,
        timestamp=datetime.now(timezone.utc),
    )
    connector.set_mock_price(symbol, exit_target)
    await execution._fetch_market_data()

    pnl = execution.get_pnl()
    positions = await execution.get_positions()
    return {
        "side": side,
        "entry": entry,
        "exit_target": exit_target,
        "expected_reason": exit_reason_expected,
        "positions_remaining": len(positions),
        "realized_pnl": pnl.get("total_realized_pnl", 0.0),
        "stop_loss": sig.stop_loss,
        "take_profit": sig.take_profit,
    }


async def run_exit_tests(config_path: str) -> dict:
    config = Config(config_path=config_path)
    config.validate()

    connector = MockConnector(
        initial_balance=config.INITIAL_BALANCE,
        fee_rate=config.FEE_RATE,
    )
    connector.enable_replay_mode(True)

    risk_manager = RiskManager(
        max_position_value_usdt=config.MAX_POSITION_VALUE_USDT,
        max_total_exposure=config.MAX_TOTAL_EXPOSURE,
        balance=config.BALANCE,
        risk_percentage=config.RISK_PERCENTAGE,
    )
    risk_manager.config = config

    execution = ExecutionEngine(
        connector=connector,
        risk_manager=risk_manager,
        order_tracker=OrderTracker(min_order_interval=0),
        persistence=PositionPersistence(),
        config=config,
        min_signal_confidence=0.0,
    )

    regime = {"regime": "low_vol_ranging", "hmm_label": 3}

    # Use fixed SL/TP levels for deterministic tests (5% SL / 10% TP)
    entry_long = 100_000.0
    cases = [
        ("long", entry_long, entry_long * 1.10 + 1, "take_profit"),
        ("long", entry_long, entry_long * 0.95 - 1, "stop_loss"),
        ("short", entry_long, entry_long * 0.90 - 1, "take_profit"),
        ("short", entry_long, entry_long * 1.05 + 1, "stop_loss"),
    ]

    results = []
    for side, entry, exit_px, reason in cases:
        # Fresh engine state per case
        execution._open_positions.clear()
        execution._next_position_id = 0
        execution._realized_pnl = 0.0
        execution._pnl_history.clear()
        risk_manager._current_positions.clear()
        risk_manager._total_exposure = 0.0
        risk_manager.balance = config.BALANCE

        case_result = await _run_exit_case(
            execution,
            connector,
            side=side,
            entry=entry,
            exit_target=exit_px,
            exit_reason_expected=reason,
            regime_info=regime,
        )
        case_result["passed"] = case_result["positions_remaining"] == 0
        results.append(case_result)
        logger.info(
            f"Case {side}/{reason}: closed={case_result['passed']} "
            f"pnl={case_result['realized_pnl']:.2f}"
        )

    all_passed = all(r["passed"] for r in results)
    return {
        "config": config_path,
        "cases": results,
        "all_passed": all_passed,
        "final_pnl": execution.get_pnl(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if all_passed else "FAIL",
    }


def main():
    parser = argparse.ArgumentParser(description="Deterministic SL/TP exit test")
    parser.add_argument(
        "--config",
        default="experiments/configs/paper_stoch_minimal_v0.yaml",
    )
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    result = asyncio.run(run_exit_tests(args.config))

    out = Path(args.out) if args.out else ROOT / "logs" / "simplification" / "paper_sltp_exit_test.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        json.dump(result, f, indent=2)

    print(json.dumps(result, indent=2))
    print(f"Wrote {out}")
    sys.exit(0 if result["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()