#!/usr/bin/env python3
"""Bounded paper-mode smoke test using the same path as main.py."""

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
from trading_bot.risk_manager import RiskManager
from trading_bot.strategy_manager import StrategyManager
from trading_bot.engine import TradeEngine

logger = logging.getLogger(__name__)


_CIRCUIT_BREAKER_MARKERS = (
    "CIRCUIT BREAKER:",
    "DAILY LOSS CIRCUIT BREAKER:",
)


class _RunMetrics:
    def __init__(self):
        self.errors = 0
        self.warnings = 0
        self.circuit_breaker_events = 0
        self.signals_generated = 0
        self.risk_rejections = 0
        self.trades_executed = 0
        self.signals_with_sl_tp = 0
        self.exits_triggered = 0
        self.realized_pnl_logged = 0.0

    def handler(self) -> logging.Handler:
        metrics = self

        class _H(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                msg = record.getMessage()
                if record.levelno >= logging.ERROR:
                    if any(marker in msg for marker in _CIRCUIT_BREAKER_MARKERS):
                        metrics.circuit_breaker_events += 1
                    else:
                        metrics.errors += 1
                elif record.levelno >= logging.WARNING:
                    metrics.warnings += 1
                    if "Risk limit check failed" in msg:
                        metrics.risk_rejections += 1
                if "Strategy generated" in msg and "signals:" in msg:
                    metrics.signals_generated += 1
                    if "stop_loss=" in msg and "stop_loss=None" not in msg:
                        metrics.signals_with_sl_tp += 1
                if "Order placed" in msg or "Position opened" in msg:
                    metrics.trades_executed += 1
                if "EXIT TRIGGERED" in msg:
                    metrics.exits_triggered += 1
                    if "PnL:" in msg:
                        try:
                            pnl_part = msg.split("PnL:")[1].split("|")[0].strip()
                            metrics.realized_pnl_logged += float(
                                pnl_part.replace("$", "").replace(",", "")
                            )
                        except (IndexError, ValueError):
                            pass

        return _H()


def _is_richer(config: Config) -> bool:
    il_cfg = getattr(config, "intelligence_layer", None)
    if isinstance(il_cfg, dict):
        il_enabled = il_cfg.get("enabled", False)
    else:
        il_enabled = getattr(il_cfg, "enabled", False) if il_cfg else False
    rap = getattr(config, "regime_adaptive_params", None) or {}
    return bool(il_enabled and rap)


def build_engine(config: Config, iterations: int) -> TradeEngine:
    risk_manager = RiskManager(
        max_position_value_usdt=getattr(config, "MAX_POSITION_VALUE_USDT", 5000.0),
        max_total_exposure=getattr(config, "MAX_TOTAL_EXPOSURE", 50000),
        balance=getattr(config, "BALANCE", getattr(config, "balance", 10000)),
        risk_percentage=getattr(config, "RISK_PERCENTAGE", None)
            or (getattr(getattr(config, "position_sizing", None), "max_risk_pct", None) * 100
                if getattr(getattr(config, "position_sizing", None), "max_risk_pct", None) is not None
                else 1.0),
        trailing_stop_pct=getattr(config, "TRAILING_STOP_PCT", getattr(config, "trailing_stop_pct", 5.0)),
        trailing_step_pct=getattr(config, "TRAILING_STEP_PCT", getattr(config, "trailing_step_pct", 2.0)),
        take_profit_pct=getattr(config, "TAKE_PROFIT_PCT", 10.0),
        volatility_threshold=getattr(config, "VOLATILITY_THRESHOLD", 0.015),
    )

    from trading_bot.strategy_factory import get_strategies_for_config

    strategies = get_strategies_for_config(config, risk_manager=risk_manager)
    yaml_cfg = getattr(config, "_yaml_config", None)
    if yaml_cfg:
        for strategy in strategies:
            strategy.full_config = yaml_cfg

    strategy_manager = StrategyManager(
        watchlist=config.WATCHLIST,
        strategies=strategies,
        signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES,
    )
    strategy_manager.config = config

    connector = MockConnector(
        initial_balance=config.INITIAL_BALANCE,
        fee_rate=config.FEE_RATE,
    )

    return TradeEngine(
        config=config,
        risk_manager=risk_manager,
        strategy=strategy_manager,
        market_data_interval=0 if iterations else config.MARKET_DATA_INTERVAL,
        strategy_signal_interval=0 if iterations else config.STRATEGY_SIGNAL_INTERVAL,
        connector=connector,
    )


async def run_smoke(config_path: str, iterations: int, label: str, metrics: _RunMetrics) -> dict:
    config = Config(config_path=config_path)
    config.validate()

    engine = build_engine(config, iterations)
    t0 = datetime.now(timezone.utc)
    error = None
    try:
        await engine.run(max_iterations=iterations)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        duration = (datetime.now(timezone.utc) - t0).total_seconds()

    completed = getattr(engine, "_iteration_count", 0)
    healthy = error is None and metrics.errors == 0

    return {
        "label": label,
        "config": config_path,
        "iterations_requested": iterations,
        "iterations_completed": completed,
        "duration_s": round(duration, 1),
        "path": "modern_runners_rich" if _is_richer(config) else "legacy_baseline",
        "mode": config.MODE,
        "metrics": {
            "errors": metrics.errors,
            "circuit_breaker_events": metrics.circuit_breaker_events,
            "warnings": metrics.warnings,
            "risk_rejections": metrics.risk_rejections,
            "signal_batches": metrics.signals_generated,
            "signals_with_sl_tp": metrics.signals_with_sl_tp,
            "trades_executed": metrics.trades_executed,
            "exits_triggered": metrics.exits_triggered,
            "realized_pnl_logged": round(metrics.realized_pnl_logged, 4),
        },
        "pnl": engine.get_pnl() if hasattr(engine, "get_pnl") else {},
        "error": error,
        "status": "PASS" if healthy else "FAIL",
        "timestamp": t0.isoformat(),
    }


def main():
    parser = argparse.ArgumentParser(description="Bounded paper smoke test (main.py path)")
    parser.add_argument("--config", required=True, help="Config yaml path")
    parser.add_argument("--iterations", type=int, default=50, help="Max engine iterations")
    parser.add_argument("--label", default=None, help="Run label for summary")
    parser.add_argument("--out", default=None, help="JSON summary output path")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    label = args.label or Path(args.config).stem
    metrics = _RunMetrics()
    root = logging.getLogger()
    handler = metrics.handler()
    handler.setLevel(logging.INFO)
    root.addHandler(handler)

    try:
        result = asyncio.run(run_smoke(args.config, args.iterations, label, metrics))
    finally:
        root.removeHandler(handler)

    out = Path(args.out) if args.out else ROOT / "logs" / "simplification" / f"paper_smoke_{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        json.dump(result, f, indent=2)

    print(json.dumps(result, indent=2))
    print(f"Wrote {out}")
    if result["status"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()