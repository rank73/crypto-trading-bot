"""
Main entry point for the crypto trading bot.
"""

import asyncio
import logging
import os
import sys

from typing import Optional, Union
from trading_bot.config import Config, StrategyConfig
from trading_bot.connector import BinanceConnector, MockConnector, ExchangeConnector
from trading_bot.strategies.ma_crossover import MovingAverageCrossoverStrategy
from trading_bot.strategies.rsi import RSIStrategy
from trading_bot.strategies.stochastic import StochasticStrategy
from trading_bot.strategies.stochrsi import StochRSIStrategy
from trading_bot.strategies.macd import MACDStrategy
from trading_bot.risk_manager import RiskManager
from trading_bot.strategy_manager import StrategyManager
from trading_bot.engine import run_bot, TradeEngine
# Backtester import is done lazily inside the backtest branch (see below)
# to avoid hard dependency on a module that may have been refactored.

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def main() -> None:
    """Main entry point for the trading bot.

    Entry modes:
      python main.py backtest <symbol> <strategy>             -> Run backtest (uses config.yaml settings)
      python main.py [--config PATH]                          -> Run based on config.MODE (paper/live).
                                                               --config loads a richer yaml (e.g. paper_richer_iter1.yaml)
                                                               for the unified modern path (Phase 5). Sacred max_volume.yaml
                                                               remains independently runnable for baseline comparison.
      python main.py (no args)                                -> Run based on config.MODE (default config.yaml)
    """
    logger.info("main() called - CLI entry point")
    logger.info("sys.argv: %s", sys.argv)

    # Support --config PATH for paper/live (and backtest harness compatibility).
    # This enables "config as master switch": richer yamls auto-select modern_runners_rich + parity stack;
    # max_volume.yaml (or absence of IL/rap) selects sacred legacy_baseline.
    config_path = 'config.yaml'
    if '--config' in sys.argv:
        try:
            idx = sys.argv.index('--config')
            if idx + 1 < len(sys.argv):
                config_path = sys.argv[idx + 1]
        except Exception:
            pass

    # Load configuration (yaml + .env overrides). Richer yamls (paper_richer_*) trigger unified path.
    config = Config(config_path=config_path)
    config.validate()

    # Integrity field shape check (schema version + fill_mode/closed-bar/trail types).
    try:
        from trading_bot.config_schema import (
            log_config_fingerprint,
            validate_integrity_fields_or_raise,
            write_config_snapshot,
        )

        validate_integrity_fields_or_raise(config)
        log_config_fingerprint(config, logger, also_print=True)
        write_config_snapshot(config, log_dir=getattr(config, "LOG_DIRECTORY", "logs"))
    except ValueError:
        raise
    except Exception as e:
        logger.warning("Config schema fingerprint failed (non-fatal): %s", e)

    # Process / git / host identity (infra transparency).
    try:
        from trading_bot.startup_diagnostics import (
            log_startup_diagnostics,
            write_startup_jsonl,
        )

        ctx = log_startup_diagnostics(
            config_path=config_path,
            mode=getattr(config, "MODE", None),
            log=logger,
            also_print=True,
        )
        write_startup_jsonl(
            ctx, log_dir=getattr(config, "LOG_DIRECTORY", "logs")
        )
    except Exception as e:
        logger.warning("Startup diagnostics failed (non-fatal): %s", e)

    # Integrity freeze: always log every effective measurement parameter at startup.
    try:
        from trading_bot.measurement_integrity import log_effective_integrity_params

        log_effective_integrity_params(config, logger)
    except Exception as e:
        logger.warning("Failed to log integrity parameters: %s", e)

    # Check for backtest command line argument
    if len(sys.argv) > 1 and sys.argv[1] == "backtest":
        if len(sys.argv) < 4:
            logger.error("Usage: python main.py backtest <symbol> <strategy> [days_ago]")
            sys.exit(1)

        symbol = sys.argv[2]
        strategy_name = sys.argv[3]
        days_ago = int(sys.argv[4]) if len(sys.argv) > 4 else 30

        # Lazy import — only load the backtester when actually running backtest mode.
        # This avoids hard dependency on trading_bot.backtester (which has been refactored).
        from trading_bot.backtester import Backtester

        run_backtest(config, symbol, strategy_name, backtest_start_days_ago=days_ago)
        return

    # Setup logging after config is loaded (text + structured JSONL).
    from trading_bot.logger import setup_logging
    from trading_bot.startup_diagnostics import collect_process_context

    _ctx = collect_process_context(config_path=config_path)
    setup_logging(
        log_dir=config.LOG_DIRECTORY,
        max_bytes=config.LOG_MAX_BYTES,
        backup_count=config.LOG_BACKUP_COUNT,
        static_fields={
            "git_sha_short": _ctx.get("git_sha_short"),
            "config_path": config_path,
            "mode": getattr(config, "MODE", None),
        },
    )

    logger.info("=" * 60)
    logger.info("CRYPTO TRADING BOT - MODE ROUTING")
    logger.info("=" * 60)
    logger.info("MODE: %s", config.MODE)
    logger.info("Initial Balance: %s USDT", config.INITIAL_BALANCE)
    logger.info("Watchlist: %s", ", ".join(config.WATCHLIST))
    logger.info("=" * 60)

    # ROUTE BASED ON MODE
    if config.MODE == "test":
        # Run pytest test suite
        logger.info("\n[TEST MODE] Running pytest test suite...")
        logger.info("Run individual tests: pytest tests/ -v")
        logger.info("Run specific strategy tests: pytest tests/ -k test_ma_crossover -v")
        logger.info("Run E2E tests: pytest tests/ -k test_e2e -v")
        # Exit with code 0 (tests run via pytest command)
        sys.exit(0)

    elif config.MODE == "paper":
        # Run with MockConnector (paper trading)
        logger.info("\n[PAPER MODE] Running with MockConnector...")
        logger.info("Uses real Binance public API prices for accurate PnL tracking")
        run_paper_trading(config)

    elif config.MODE == "live":
        # Run with real Binance API (testnet or production)
        logger.info("\n[LIVE MODE] Running with real Binance API...")
        run_live_trading(config)

    else:
        logger.error(f"Invalid MODE: {config.MODE}. Use 'test', 'paper', or 'live'.")
        sys.exit(1)


def run_backtest(
    config: Config,
    symbol: str = "BTC/USDT",
    strategy_name: str = "ma_crossover",
    output_file: str = "backtest_results.json"
) -> None:
    """
    Run backtest for a given strategy and symbol.

    Args:
        symbol: Trading pair symbol (e.g., 'BTC/USDT')
        strategy_name: Strategy name to backtest
        backtest_start_days_ago: How far back to backtest (days)
        backtest_interval: Timeframe for backtesting (e.g., '1m', '15m', '1h')
        output_file: Output file for results
    """
    # Create risk manager with exit configuration.
    # Phase 5 follow-up: defensive getattr so richer yamls (which use nested position_sizing,
    # kelly_position_sizing, and often omit old fixed trailing keys because the exec adapter + IL
    # handle modern exits) can be used directly via `python main.py --config paper_richer_....yaml`.
    # Sacred max_volume / legacy path continues to see identical values as before.
    risk_manager = RiskManager(
        max_position_value_usdt=getattr(config, 'MAX_POSITION_VALUE_USDT', 5000.0),
        max_total_exposure=getattr(config, 'MAX_TOTAL_EXPOSURE', 50000),
        balance=getattr(config, 'BALANCE', getattr(config, 'balance', 10000)),
        risk_percentage=getattr(config, 'RISK_PERCENTAGE', None)
            or (getattr(getattr(config, 'position_sizing', None), 'max_risk_pct', None) * 100
                if getattr(getattr(config, 'position_sizing', None), 'max_risk_pct', None) is not None
                else 1.0),
        trailing_stop_pct=getattr(config, 'TRAILING_STOP_PCT', getattr(config, 'trailing_stop_pct', 5.0)),
        trailing_step_pct=getattr(config, 'TRAILING_STEP_PCT', getattr(config, 'trailing_step_pct', 2.0)),
        take_profit_pct=getattr(config, 'TAKE_PROFIT_PCT', 10.0),
        volatility_threshold=getattr(config, 'VOLATILITY_THRESHOLD', 0.015)
    )

    # Create connector with real prices
    connector = MockConnector(
        initial_balance=config.INITIAL_BALANCE,
        fee_rate=config.FEE_RATE
    )

    # Create strategy
    if strategy_name == "ma_crossover":
        strategy = MovingAverageCrossoverStrategy(
            config=StrategyConfig(
                short_period=config.SHORT_PERIOD,
                long_period=config.LONG_PERIOD,
                min_crossover_pct=config.MIN_CROSSOVER_PCT,
                watchlist=[symbol],
                timeframe=backtest_interval
            ),
            risk_manager=risk_manager
        )
    elif strategy_name == "rsi":
        strategy = RSIStrategy(
            config=StrategyConfig(
                rsi_period=config.RSI_PERIOD,
                oversold_level=config.RSI_OVERSOLD,
                overbought_level=config.RSI_OVERBOUGHT,
                watchlist=[symbol],
                timeframe=backtest_interval
            ),
            risk_manager=risk_manager
        )
    elif strategy_name == "stochastic":
        strategy = StochasticStrategy(
            config=StrategyConfig(
                k_period=config.STOCH_K_PERIOD,
                d_period=config.STOCH_D_PERIOD,
                stochastic_oversold_level=config.STOCH_OVERSOLD,
                stochastic_overbought_level=config.STOCH_OVERBOUGHT,
                watchlist=[symbol],
                timeframe=backtest_interval
            ),
            risk_manager=risk_manager
        )
    elif strategy_name == "stochrsi":
        strategy = StochRSIStrategy(
            config=StrategyConfig(
                stochrsi_rsi_period=config.STOCHRSI_RSI_PERIOD,
                stochrsi_k_period=config.STOCHRSI_K_PERIOD,
                stochrsi_d_period=config.STOCHRSI_D_PERIOD,
                stochrsi_oversold_level=config.STOCHRSI_OVERSOLD,
                stochrsi_overbought_level=config.STOCHRSI_OVERBOUGHT,
                watchlist=[symbol],
                timeframe=backtest_interval
            ),
            risk_manager=risk_manager
        )
    elif strategy_name == "macd":
        strategy = MACDStrategy(
            config=StrategyConfig(
                macd_fast_period=config.MACD_FAST_PERIOD,
                macd_slow_period=config.MACD_SLOW_PERIOD,
                macd_signal_period=config.MACD_SIGNAL_PERIOD,
                watchlist=[symbol],
                timeframe=backtest_interval
            ),
            risk_manager=risk_manager
        )
    else:
        raise ValueError(f"Unknown strategy: {strategy_name}. Valid strategies: ma_crossover, rsi, stochastic, stochrsi, macd")

    # Run backtest
    backtester = Backtester(
        strategy=strategy,
        risk_manager=risk_manager,
        data_dir="data/historical/",
        initial_balance=config.INITIAL_BALANCE,
        fee_rate=config.FEE_RATE,
        starting_cash=config.BALANCE,
        leverage=1.0,
        max_position_value_usdt=config.MAX_POSITION_VALUE_USDT,
        backtest_start_days_ago=config.BACKTEST_START_DAYS_AGO,
        backtest_interval=config.BACKTEST_INTERVAL,
        config=config
    )

    result = asyncio.run(backtester.run(symbol))

    # Save results
    import json
    results = {
        "symbol": result.symbol,
        "start_date": str(result.start_date),
        "end_date": str(result.end_date),
        "initial_balance": result.initial_balance,
        "final_balance": result.final_balance,
        "total_trades": result.total_trades,
        "winning_trades": result.winning_trades,
        "losing_trades": result.losing_trades,
        "win_rate": result.win_rate,
        "total_pnl": result.total_pnl,
        "max_drawdown": result.max_drawdown,
        "sharpe_ratio": result.sharpe_ratio,
        "avg_win": result.avg_win,
        "avg_loss": result.avg_loss,
        "profit_factor": result.profit_factor
    }

    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2)

    logger.info(f"Backtest results saved to {output_file}")
    logger.info(f"  Win Rate: {result.win_rate:.1%}")
    logger.info(f"  Total PnL: {result.total_pnl:+.2f} USDT")
    logger.info(f"  Max Drawdown: {result.max_drawdown:.2f} USDT")
    logger.info(f"  Sharpe Ratio: {result.sharpe_ratio:.2f}")

    # Print strategy-specific info
    if strategy_name == "trailing_stop":
        logger.info(f"  Trailing Stop: {result.avg_win:.2f} USDT avg win")
    elif strategy_name == "take_profit":
        logger.info(f"  Take Profit: {result.avg_win:.2f} USDT avg win")


def run_trading(config: Config, connector: Optional[ExchangeConnector] = None) -> None:
    """
    Unified trading function for paper and live modes.

    Args:
        config: Configuration object
        connector: Optional connector to use. If None, TradeEngine selects based on config.MODE
    """
    # Create components using configuration.
    # Phase 5 follow-up: defensive getattr so richer yamls (which use nested position_sizing,
    # kelly_position_sizing, and often omit old fixed trailing keys because the exec adapter + IL
    # handle modern exits) can be used directly via `python main.py --config paper_richer_....yaml`.
    # Sacred max_volume / legacy path continues to see identical values as before.
    risk_manager = RiskManager(
        max_position_value_usdt=getattr(config, 'MAX_POSITION_VALUE_USDT', 5000.0),
        max_total_exposure=getattr(config, 'MAX_TOTAL_EXPOSURE', 50000),
        balance=getattr(config, 'BALANCE', getattr(config, 'balance', 10000)),
        risk_percentage=getattr(config, 'RISK_PERCENTAGE', None)
            or (getattr(getattr(config, 'position_sizing', None), 'max_risk_pct', None) * 100
                if getattr(getattr(config, 'position_sizing', None), 'max_risk_pct', None) is not None
                else 1.0),
        trailing_stop_pct=getattr(config, 'TRAILING_STOP_PCT', getattr(config, 'trailing_stop_pct', 5.0)),
        trailing_step_pct=getattr(config, 'TRAILING_STEP_PCT', getattr(config, 'trailing_step_pct', 2.0)),
        take_profit_pct=getattr(config, 'TAKE_PROFIT_PCT', 10.0),
        volatility_threshold=getattr(config, 'VOLATILITY_THRESHOLD', 0.015)
    )

    # Phase 0+: use the central factory.
    # Auto-select: richer yamls (intelligence_layer.enabled + regime_adaptive_params) → "modern_runners_rich"
    # (native runner birth of refinement_reasons + full IL + exec parity via adapter).
    # Sacred max_volume (or no IL/rap) → "legacy_baseline" (exact 5-oscillator, parity OFF).
    # Phase 5: this is the live "flip the switch" point. Banners + flag hygiene below make the path visible.
    from trading_bot.strategy_factory import (
        get_strategies_for_config,
        _is_stoch_only_allocation,
    )

    strategy_preset = getattr(config, "STRATEGY_PRESET", None)
    strategies = get_strategies_for_config(
        config,
        risk_manager=risk_manager,
        preset=str(strategy_preset) if strategy_preset else None,
    )

    # Phase 5 richer detection (mirrors factory logic for banners + flag hygiene).
    # Sacred path must never see auto-enablement of parity/IL effects.
    il_cfg = getattr(config, "intelligence_layer", None)
    if isinstance(il_cfg, dict):
        il_enabled = il_cfg.get("enabled", False)
    else:
        il_enabled = getattr(il_cfg, "enabled", False) if il_cfg else False
    rap = getattr(config, "regime_adaptive_params", None) or {}
    has_richer_sympathy = bool(rap)
    is_richer = bool(il_enabled and has_richer_sympathy)
    config_path = str(
        getattr(config, "config_path", "") or getattr(config, "_config_path", "") or ""
    )
    selector_enabled = bool(getattr(config, "ENABLE_REGIME_SELECTOR", False))
    is_stoch_champion = (
        _is_stoch_only_allocation(config) and not is_richer and not selector_enabled
    )

    # Loud differentiated banners (visible in logs + stdout for live/paper runs).
    # This makes the "config as master switch" and dual-path reality explicit.
    if is_richer:
        logger.info("=" * 70)
        logger.info("[UNIFIED RICHER PATH] effective_preset=modern_runners_rich + native runner birth (refinement_reasons, has_native_richer_tags, upstream_*/poor_ctx_*/quality etc.)")
        logger.info("  + IL (empirical + dynamic_ensemble) + exec/risk helpers parity (kelly/SL/TP/anti via live_execution_adapter).")
        logger.info("  For richer: native runner + IL + exec parity is primary; Shadow/parity_il = obs/diag only (legacy only for sacred max_volume + legacy_baseline).")
        logger.info("  per_candle_context + live_hmm_regime forwarded. Sacred volume baseline (max_volume.yaml + legacy_baseline) runs independently in parallel for comparison.")
        logger.info("=" * 70)
        # Advisory hygiene for richer: ensure the parity stack is on (reversible; collection scripts already force).
        # Do not force on sacred path.
        for flag_name, flag_val in [
            ("enable_backtester_parity_mode", True),
            ("enable_rich_observability", True),
            ("enable_live_hmm_regime", True),
            ("enable_execution_helpers_parity", True),
            ("enable_shadow_mode", True),  # for pre-signal ctx in parity mode
        ]:
            current = getattr(config, flag_name, None)
            if not current:
                setattr(config, flag_name, flag_val)
                logger.info(f"[Richer] Auto-enabled advisory flag for unified path: {flag_name}=true (was {current})")
    elif selector_enabled and strategy_preset == "stoch_rsi_ens":
        logger.info("=" * 70)
        logger.info("[CHAMPION SELECTOR LIVE] effective_preset=stoch_rsi_ens (Stochastic + RSI)")
        logger.info("  Regime selector ON — per-HMM config/weights/params applied each aggregation.")
        logger.info("  Wave1 identity: NOT pure S4 stoch-only; name 'stoch_minimal' is historical.")
        logger.info("  Economic SOT: this Champion soak only. Sacred=comparator-only (non-gating).")
        logger.info(f"  Config: {config_path or 'unknown'}")
        logger.info("=" * 70)
    elif is_stoch_champion:
        logger.info("=" * 70)
        logger.info("[CHAMPION STOCH-MINIMAL] effective_preset=stoch_minimal (single StochasticStrategy; matches harness/backtest)")
        logger.info("  ABL-004: live paper uses stoch-only allocation — not legacy 5-oscillator path.")
        logger.info(f"  Config: {config_path or 'unknown'}")
        logger.info("=" * 70)
    else:
        logger.info("=" * 70)
        logger.info("[SACRED VOLUME LEGACY BASELINE] effective_preset=legacy_baseline (exact 5-oscillator construction via _build_legacy_baseline)")
        logger.info("  + thin RiskManager. All richer/IL/exec parity OFF. max_volume.yaml is sacred and independently runnable (legacy only for sacred).")
        logger.info("  Never regress this path. Use for continuous volume/N/PnL/WR comparison against richer arms (richer uses native primary).")
        logger.info("=" * 70)

    strategy_manager = StrategyManager(
        watchlist=config.WATCHLIST,
        strategies=strategies,
        signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES
    )
    # Main Config for regime allocation, IL, cooldowns (StrategyConfig = per-strategy params only)
    strategy_manager.config = config

    # Create TradeEngine - connector selection handled internally or passed explicitly
    engine = TradeEngine(
        config=config,
        risk_manager=risk_manager,
        strategy=strategy_manager,
        market_data_interval=config.MARKET_DATA_INTERVAL,
        strategy_signal_interval=config.STRATEGY_SIGNAL_INTERVAL,
        connector=connector  # Pass connector if provided
    )

    # Wire ShadowRunner into StrategyManager and RiskManager for paper-only experiments (A + B)
    # This enables the conviction filter and exit diagnostics when the corresponding flags are enabled.
    # Completely harmless when shadow is disabled or experiments are off.
    if hasattr(engine, 'shadow_runner') and engine.shadow_runner is not None:
        if hasattr(strategy_manager, 'shadow_runner'):
            strategy_manager.shadow_runner = engine.shadow_runner
        if hasattr(risk_manager, 'shadow_runner'):
            risk_manager.shadow_runner = engine.shadow_runner

    try:
        asyncio.run(engine.run())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")


def run_paper_trading(config: Config) -> None:
    """Run paper trading with MockConnector."""
    run_trading(config)  # connector=None, TradeEngine selects MockConnector


def run_live_trading(config: Config) -> None:
    """Run live trading with real Binance API."""
    # Validate API keys before starting live mode
    if config.USE_PUBLIC_ONLY:
        logger.warning("[LIVE MODE] Using public API only (no authentication)")
    elif not config.BINANCE_API_KEY or not config.BINANCE_SECRET_KEY:
        logger.error("[LIVE MODE] ERROR: Binance API credentials not configured")
        logger.error("Set binance_api_key and binance_secret_key in config.yaml or .env file")
        logger.error("Alternatively, set use_public_only: true for public API access")
        sys.exit(1)
    else:
        logger.info(f"[LIVE MODE] Using Binance API (API key: {config.BINANCE_API_KEY[:8]}...)")

    # Phase 5 Inc 2 live hardening (per approved plan):
    # richer configs (IL + regime_adaptive) on actual live require testnet or explicit approval.
    # For richer: native runner + IL + exec parity is primary; Shadow/parity_il = obs/diag only.
    # Parallel sacred volume baseline (max_volume + legacy_baseline, parity OFF) is mandatory for comparison.
    # This guard only affects live + richer; paper and sacred paths are unaffected. No real keys until user directs.
    il_cfg = getattr(config, "intelligence_layer", None)
    if isinstance(il_cfg, dict):
        il_enabled = il_cfg.get("enabled", False)
    else:
        il_enabled = getattr(il_cfg, "enabled", False) if il_cfg else False
    rap = getattr(config, "regime_adaptive_params", None) or {}
    is_richer_live = bool(il_enabled and rap)
    if is_richer_live:
        use_testnet = getattr(config, "USE_TESTNET", False)
        approved = os.environ.get("LIVE_RICHER_APPROVED", "").lower() in ("1", "true", "yes")
        if not (use_testnet or approved):
            logger.error("=" * 70)
            logger.error("[LIVE RICHER BLOCKED] richer unified path detected (native runners + IL + exec parity)")
            logger.error("  Phase 5 rule: MODE=live + richer yaml requires either:")
            logger.error("    - USE_TESTNET: true (in config or yaml), or")
            logger.error("    - env LIVE_RICHER_APPROVED=1")
            logger.error("  You MUST also run a parallel sacred volume baseline (max_volume.yaml + legacy_baseline)")
            logger.error("  in another terminal/process for continuous comparison.")
            logger.error("  Example parallel sacred (separate terminal):")
            logger.error("    PYTHONPATH=. python main.py --config experiments/configs/max_volume.yaml")
            logger.error("  Rollback: restart with --config experiments/configs/max_volume.yaml (or explicit preset=legacy_baseline + exec parity=false).")
            logger.error("=" * 70)
            sys.exit(1)
        else:
            logger.warning("[LIVE RICHER] TESTNET/APPROVED — small sizing + parallel sacred volume control REQUIRED.")
            logger.info("  Effective path = UNIFIED RICHER (see banner below). Monitor native tags + exec meta vs sacred.")

    # Create connector explicitly for live mode
    connector = BinanceConnector(
        use_public_only=config.USE_PUBLIC_ONLY,
        use_testnet=config.USE_TESTNET
    )
    run_trading(config, connector=connector)  # Pass connector explicitly


if __name__ == "__main__":
    main()
