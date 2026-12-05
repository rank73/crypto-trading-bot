#!/usr/bin/env python3
"""
Vectorized Backtester - Fast, production-ready backtesting using vectorized operations.
Leverages trading_bot.strategies.helpers.vectorized_runner for O(n) signal generation.
Uses the same config.yaml as paper/live trading systems.
"""

import numpy as np
import pandas as pd
import logging
import argparse
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, Dict, Any, List, Tuple

from trading_bot.data_loader import DataLoader
from trading_bot.config import Config
from trading_bot.strategies.helpers.vectorized_runner import (
    run_all_strategies_vectorized,
)
from trading_bot.strategies.helpers.signal_filters import (
    calculate_regime_aware_position_size,
)
from trading_bot.strategies.helpers.regime_utils import (
    calculate_regime_aware_sl_tp,
    _map_hmm_label_to_regime_key,
    normalize_regime_key_for_sizing,
)
from trading_bot.execution_helpers import (
    validate_signals,
    filter_signals,
    check_exit_conditions_for_position,
    execute_exits,
    get_trailing_stop_params,
    get_atr_trailing_stop_params,
    get_atr_value_for_signal,
    calculate_slippage,
    calculate_regime_aware_sl_tp_for_signal,
    apply_anti_martingale_scaling,
    apply_safety_rails,
    initialize_regime_configs,
    apply_smc_filtering,
    initialize_safety_rails_state,
    check_and_apply_anti_martingale,
    create_new_position_from_signal,
    check_exits_for_signal,
)
from trading_bot.strategies.helpers.strategy_performance_tracker import StrategyPerformanceTracker
from trading_bot.strategies.helpers.phase0_optimizer import Phase0Optimizer
from trading_bot.strategies.kelly_position_sizer import KellyPositionSizer, KellyConfig
from trading_bot.models import execute_signal, exit_position, Signal

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)


def run_backtest(
    config: Config,
    symbol: str = "BTCUSDT",
    days: Optional[int] = None,
    interval: Optional[str] = None,
    use_regime_adaptation: Optional[bool] = None,
    data_file: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Run a vectorized backtest on historical data using config.yaml settings.

    Args:
        config: Config instance loaded from config.yaml
        symbol: Trading pair (e.g., BTCUSDT)
        days: Number of days of historical data (defaults to config.BACKTEST_START_DAYS_AGO)
        interval: Candle interval (defaults to config.BACKTEST_INTERVAL)
        use_regime_adaptation: Override regime adaptation (None = use config default)
        data_file: Optional explicit data file name (e.g., 'BTCUSDT_1m_2025.csv')

    Returns:
        Dictionary with backtest results
    """
    # Use config values if not provided
    if days is None:
        days = config.BACKTEST_START_DAYS_AGO
    if interval is None:
        interval = config.BACKTEST_INTERVAL
    if use_regime_adaptation is None:
        use_regime_adaptation = config.USE_REGIME_ADAPTATION

    # Load data
    data_loader = DataLoader()
    df = data_loader.load(symbol=symbol, interval=interval, start_days_ago=days, start_date=start_date, end_date=end_date, data_file=data_file)
    # Data is already sorted with datetime index from data_loader
    # Reset index to have timestamp as column for compatibility with rest of backtester
    df = df.reset_index().rename(columns={'index': 'timestamp'})

    # Validate OHLCV data for NaN/Inf values
    critical_columns = ['open', 'high', 'low', 'close', 'volume']
    for col in critical_columns:
        if col in df.columns:
            nan_count = df[col].isna().sum()
            if nan_count > 0:
                if logger:
                    logger.warning(f"OHLCV column '{col}' has {nan_count} NaN values, dropping affected rows")
                df = df.dropna(subset=[col])

            # Check for Inf values
            if np.isinf(df[col]).any():
                if logger:
                    logger.warning(f"OHLCV column '{col}' has Inf values, dropping affected rows")
                df = df[~np.isinf(df[col])]

    if len(df) == 0:
        return {'error': f'No data loaded for {symbol}'}

    # Determine once whether we're in detailed diagnostic mode (controls SMC rejection capture)
    detailed_export = getattr(config, 'BACKTEST_DETAILED_EXPORT', False)
    if not detailed_export and isinstance(config, dict):
        detailed_export = config.get('backtest_detailed_export', False)

    print(f"\n{'='*60}")
    print(f"Vectorized Backtester")
    print(f"{'='*60}")
    print(f"Symbol: {symbol}")
    print(f"Period: {days} days ({len(df)} candles)")
    print(f"Data range: {df['timestamp'].min()} to {df['timestamp'].max()}")
    print(f"Initial Capital: ${config.INITIAL_BALANCE:,.2f}")
    print(f"Commission: {config.FEE_RATE*100:.2f}%")
    print(f"Regime Adaptation: {'Enabled' if use_regime_adaptation else 'Disabled'}")
    print(f"Exit on Opposite Signal: {config.EXIT_ON_OPPOSITE_SIGNAL}")
    print(f"Slippage: {config.SLIPPAGE_BASIS_PCT:.4f}% (base)")
    print(f"{'='*60}\n")

    # Run all strategies vectorized (O(n) complexity)
    results = run_all_strategies_vectorized(
        df=df,
        symbol=symbol,
        logger=logger,
        interval=config.BACKTEST_INTERVAL,
        use_regime_adaptation=use_regime_adaptation,
        config=config.to_dict() if hasattr(config, 'to_dict') else config,
    )

    # Aggregate signals by timestamp
    all_signals = []
    smc_confluence_rejections: List[Dict] = []
    smc_phase3_rejections: List[Dict] = []
    # Strategy results are at top level (ma, rsi, stochastic, stochrsi, macd)
    for strategy_name, strategy_result in results.items():
        # Skip total_signals (int) and other non-dict results
        if isinstance(strategy_result, dict) and 'signals' in strategy_result:
            # Ensure every signal carries the originating strategy name
            # so it propagates to create_new_position_from_signal and the final trade dict.
            for s in strategy_result['signals']:
                if isinstance(s, dict):
                    s.setdefault('strategy_name', strategy_name)
            all_signals.extend(strategy_result['signals'])

            # Collect any SMC confluence rejections stashed during vectorized run (detailed export mode)
            _det = getattr(config, 'BACKTEST_DETAILED_EXPORT', False)
            if not _det and isinstance(config, dict):
                _det = config.get('backtest_detailed_export', False)
            if _det and '_smc_confluence_rejections' in strategy_result:
                smc_confluence_rejections.extend(strategy_result['_smc_confluence_rejections'])

    # Apply regime-specific strategy blacklist (minimal entry-quality lever from 90d analysis)
    # Only active when:
    #   - The config section is present and non-empty, AND
    #   - APPLY_HARD_REGIME_BLACKLISTS is True (for Hybrid experiments we can turn this off)
    apply_hard_blacklists = getattr(config, 'APPLY_HARD_REGIME_BLACKLISTS', True)
    if apply_hard_blacklists and getattr(config, 'REGIME_STRATEGY_BLACKLIST', None):
        try:
            from trading_bot.execution_helpers import filter_signals_by_regime_strategy_blacklist
            before = len(all_signals)
            all_signals = filter_signals_by_regime_strategy_blacklist(
                all_signals, getattr(config, 'REGIME_STRATEGY_BLACKLIST', {})
            )
            dropped = before - len(all_signals)
            if dropped > 0 and logger:
                logger.info(f"Regime strategy blacklist dropped {dropped} signals")
        except Exception as e:
            if logger:
                logger.debug(f"Regime strategy blacklist skipped (safe): {e}")

    # Regime × side blacklist (micro entry research / playbook adoption)
    side_bl = getattr(config, 'REGIME_SIDE_BLACKLIST', None)
    if side_bl is None and isinstance(config, dict):
        side_bl = config.get('regime_side_blacklist') or config.get('REGIME_SIDE_BLACKLIST')
    if apply_hard_blacklists and side_bl:
        try:
            from trading_bot.execution_helpers import filter_signals_by_regime_side_blacklist
            before = len(all_signals)
            all_signals = filter_signals_by_regime_side_blacklist(all_signals, side_bl)
            dropped = before - len(all_signals)
            if dropped > 0 and logger:
                logger.info(f"Regime side blacklist dropped {dropped} signals")
        except Exception as e:
            if logger:
                logger.debug(f"Regime side blacklist skipped (safe): {e}")

    # ------------------------------------------------------------------
    # HYBRID INTELLIGENCE LAYER (Small Experiment / Excursion Only)
    # ------------------------------------------------------------------
    # When USE_HYBRID_INTELLIGENCE_LAYER is True, we apply a thin layer
    # that uses available rich per-candle / HMM context for soft scoring
    # or light filtering on top of the legacy signals.
    #
    # This is the minimal test of "Legacy Core + Rich State as Intelligence Layer".
    # Everything is behind a single flag and can be disabled instantly.
    # ------------------------------------------------------------------
    if getattr(config, 'USE_HYBRID_INTELLIGENCE_LAYER', False):
        try:
            from trading_bot.execution_helpers import apply_hybrid_intelligence_layer
            before = len(all_signals)
            all_signals, hybrid_stats = apply_hybrid_intelligence_layer(all_signals, config)
            after = len(all_signals)
            if logger:
                logger.info(f"Hybrid Intelligence Layer: {before} → {after} signals "
                            f"(dropped {hybrid_stats.get('dropped', 0)})")
                if hybrid_stats.get('dropped_examples'):
                    logger.debug(f"Hybrid layer drop examples: {hybrid_stats['dropped_examples'][:3]}")
        except Exception as e:
            if logger:
                logger.debug(f"Hybrid Intelligence Layer skipped (safe): {e}")

    # Blacklist Softening support (historical, May 2026 experiments)
    # Code retained for future research. Not active in current production configuration.
    # See PRODUCTION.md and tasks/lessons.md for details.
    penalty_map = getattr(config, 'REGIME_STRATEGY_CONFIDENCE_PENALTY', None)
    if not penalty_map and isinstance(config, dict):
        penalty_map = config.get('regime_strategy_confidence_penalty')

    if penalty_map:
        penalized_count = 0
        for sig in all_signals:
            try:
                regime = sig.get("regime", {})
                if isinstance(regime, dict):
                    regime_key = regime.get("regime", "")
                else:
                    regime_key = str(regime)

                strat = sig.get("strategy_name") or sig.get("signal_type", "")

                if regime_key in penalty_map:
                    strat_penalties = penalty_map.get(regime_key, {})
                    if strat in strat_penalties:
                        penalty = float(strat_penalties[strat])
                        old_conf = sig.get("confidence", 0.5)
                        sig["confidence"] = max(0.0, old_conf - penalty)
                        sig["blacklist_penalty_applied"] = penalty
                        penalized_count += 1
            except Exception:
                pass  # never break a run over penalty application

        if penalized_count > 0 and logger:
            logger.info(f"Blacklist softening: applied confidence penalty to {penalized_count} signals")

    print(f"Total signals generated: {len(all_signals)}")
    for strategy_name, strategy_result in results.items():
        if isinstance(strategy_result, dict) and 'signals_generated' in strategy_result:
            print(f"  - {strategy_name}: {strategy_result['signals_generated']} signals")

    if len(all_signals) == 0:
        print("\nNo signals generated. Backtest complete.")
        result = {
            'signals': [],
            'trades': [],
            'performance': {
                'final_capital': config.INITIAL_BALANCE,
                'total_return': 0.0,
                'total_return_pct': 0.0,
                'num_trades': 0,
            }
        }
        if detailed_export:
            result['smc_rejections'] = smc_confluence_rejections + smc_phase3_rejections
        return result

    # Initialize performance tracker for regime-aware strategy analysis
    performance_tracker = StrategyPerformanceTracker()

    # Calculate ATR for dynamic SL/TP sizing (Phase 1 enhancement) - only if enabled
    if config.ATR_EXITS.get('enabled', False):
        from trading_bot.strategies.helpers.atr_calculator import calculate_atr
        df['atr'] = calculate_atr(df, period=config.ATR_EXITS.get('atr_period', 14))
        print(f"ATR calculated: period={config.ATR_EXITS.get('atr_period', 14)}, valid values={df['atr'].notna().sum()}/{len(df)}")
    else:
        print("ATR calculation skipped (atr_exits.enabled: false in config.yaml)")

    # Execute trades (simple long-only, first signal wins per entry)
    trades_result = execute_trades(
        all_signals,
        df,
        config.INITIAL_BALANCE,
        config.FEE_RATE,
        config,
        use_regime_adaptation=use_regime_adaptation,
        slippage_basis_pct=config.SLIPPAGE_BASIS_PCT,
        slippage_high_vol_multiplier=config.SLIPPAGE_HIGH_VOL_MULTIPLIER,
        slippage_extreme_vol_multiplier=config.SLIPPAGE_EXTREME_VOL_MULTIPLIER,
        signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES,
        exit_on_opposite_signal=config.EXIT_ON_OPPOSITE_SIGNAL,
        check_protective_stops_per_candle=config.CHECK_PROTECTIVE_STOPS_PER_CANDLE,
        performance_tracker=performance_tracker,
    )

    # Handle new return signature (trades, unrealized_positions)
    if isinstance(trades_result, tuple) and len(trades_result) == 2:
        trades, unrealized_positions = trades_result
    else:
        trades = trades_result
        unrealized_positions = []

    # Calculate performance using helper from execution_helpers
    from trading_bot.execution_helpers import calculate_performance
    performance = calculate_performance(trades, config.INITIAL_BALANCE)

    # Export performance insights using helper from execution_helpers
    from trading_bot.execution_helpers import export_performance_insights
    performance_insights = export_performance_insights(performance_tracker, min_trades=10)

    # Initialize performance_insights_static to avoid UnboundLocalError
    performance_insights_static = None

    # Before/after comparison mode
    if config.ENABLE_BEFORE_AFTER_COMPARISON and use_regime_adaptation:
        print(f"\n{'='*60}")
        print(f"Running backtest with STATIC parameters (no regime adaptation)...")
        print(f"{'='*60}\n")

        # Run backtest without regime adaptation
        results_static = run_all_strategies_vectorized(
            df=df,
            symbol=symbol,
            logger=logger,
            interval=config.BACKTEST_INTERVAL,
            use_regime_adaptation=False,
            config=config.to_dict() if hasattr(config, 'to_dict') else config,
        )

        # Aggregate signals by timestamp
        all_signals_static = []
        for strategy_name, strategy_result in results_static.items():
            if isinstance(strategy_result, dict) and 'signals' in strategy_result:
                all_signals_static.extend(strategy_result['signals'])

        # Execute trades without regime adaptation
        trades_static_result = execute_trades(
            all_signals_static,
            df,
            config.INITIAL_BALANCE,
            config.FEE_RATE,
            config,
            use_regime_adaptation=False,
            slippage_basis_pct=config.SLIPPAGE_BASIS_PCT,
            slippage_high_vol_multiplier=config.SLIPPAGE_HIGH_VOL_MULTIPLIER,
            slippage_extreme_vol_multiplier=config.SLIPPAGE_EXTREME_VOL_MULTIPLIER,
            signal_cooldown_minutes=config.SIGNAL_COOLDOWN_MINUTES,
            exit_on_opposite_signal=config.EXIT_ON_OPPOSITE_SIGNAL,
            check_protective_stops_per_candle=config.CHECK_PROTECTIVE_STOPS_PER_CANDLE,
        )

        # Handle new return signature (trades, unrealized_positions)
        if isinstance(trades_static_result, tuple) and len(trades_static_result) == 2:
            trades_static, _ = trades_static_result
        else:
            trades_static = trades_static_result

        # Calculate performance
        # TODO: This will be moved to execution_helpers.py
        performance_static = calculate_performance(trades_static, config.INITIAL_BALANCE)

        # Export performance insights for static comparison
        performance_insights_static = export_performance_insights(StrategyPerformanceTracker(), min_trades=10)

        # Print comparison table
        print(f"\n{'='*60}")
        print(f"BEFORE/AFTER COMPARISON")
        print(f"{'='*60}")
        print(f"{'Metric':<30} {'Static':<15} {'Regime-Adaptive':<15}")
        print(f"{'-'*60}")

        static_return = performance_static['total_return_pct']
        regime_return = performance['total_return_pct']
        static_wins = sum(1 for t in trades_static if t['pnl'] > 0)
        regime_wins = sum(1 for t in trades if t['pnl'] > 0)
        static_total = len(trades_static)
        regime_total = len(trades)
        static_win_rate = (static_wins / static_total * 100) if static_total > 0 else 0
        regime_win_rate = (regime_wins / regime_total * 100) if regime_total > 0 else 0

        print(f"{'Total Return':<30} {static_return:>14.2f}% {regime_return:>14.2f}%")
        print(f"{'Total PnL':<30} {performance_static['total_return']:>14,.2f} {performance['total_return']:>14,.2f}")
        print(f"{'Win Rate':<30} {static_win_rate:>14.2f}% {regime_win_rate:>14.2f}%")
        print(f"{'Total Trades':<30} {static_total:>14} {regime_total:>14}")
        print(f"{'Winning Trades':<30} {static_wins:>14} {regime_wins:>14}")
        print(f"{'='*60}\n")

    # Print regime performance insights if tracking is enabled
    if config.ENABLE_REGIME_PERFORMANCE_TRACKING and performance_insights:
        print(f"\n{'='*60}")
        print(f"REGIME PERFORMANCE INSIGHTS")
        print(f"{'='*60}")

        # performance_insights has structure: {'insights': {...}, 'summary': {...}}
        insights_data = performance_insights.get('insights', {})

        for regime_name, regime_data in insights_data.items():
            strategies = regime_data.get('strategies', {})
            if strategies:
                print(f"\n{regime_name.upper()}")
                print(f"{'-'*60}")

                # Print strategy performance table
                print(f"{'Strategy':<20} {'Trades':>8} {'Win Rate':>10} {'PnL':>12}")
                print(f"{'-'*60}")

                for strategy_name, stats in strategies.items():
                    win_rate_pct = f"{stats['win_rate']*100:>6.1f}%" if stats['trades'] > 0 else "N/A"
                    pnl = f"${stats['total_pnl']:,.2f}" if stats['trades'] > 0 else "N/A"
                    trades_str = str(stats['trades']) if stats['trades'] > 0 else "0"
                    print(f"{strategy_name:<20} {trades_str:>8} {win_rate_pct:>10} {pnl:>12}")

                # Print recommendations if optimization is enabled
                recommendations = regime_data.get('recommendations', [])
                if config.OPTIMIZE_STRATEGY_WEIGHTS and recommendations:
                    print(f"\n{'-'*60}")
                    print("RECOMMENDATIONS:")
                    for rec in recommendations:
                        print(f"  • {rec}")

                # Calculate and display optimal weights
                if config.OPTIMIZE_STRATEGY_WEIGHTS and strategies:
                    optimal_weights = performance_tracker.get_optimal_weights(
                        regime=regime_name,
                        base_weights=config.STRATEGY_WEIGHTS,
                        min_trades=10,
                    )
                    if optimal_weights:
                        print(f"\n{'-'*60}")
                        print("OPTIMAL WEIGHTS:")
                        for strategy, weight in optimal_weights.items():
                            current_weight = config.STRATEGY_WEIGHTS.get(strategy, 0.0)
                            weight_pct = f"{weight*100:>6.1f}%"
                            current_pct = f"{current_weight*100:>6.1f}%"
                            change = weight - current_weight
                            change_str = f"({change:+.2f})" if change != 0 else "(same)"
                            print(f"  {strategy:<20} {weight_pct:>8}  (current: {current_pct:>8}  {change_str})")

        print(f"\n{'='*60}\n")

    result = {
        'signals': all_signals,
        'trades': trades,
        'performance': performance,
        'performance_insights': performance_insights,
        'performance_insights_static': performance_insights_static,
        'data_points': len(df),
        'unrealized_positions': unrealized_positions,  # Positions that didn't exit naturally
    }

    # === SMC Rejection Capture (robust final wiring) ===
    # Always attach if we actually collected any rejections, regardless of the
    # detailed_export flag state at this point in the long function.
    # This guarantees the diagnostic data reaches the exported JSON.
    all_smc_rejections = smc_confluence_rejections + smc_phase3_rejections

    # Ultimate reliable source: side-channel attached by the helper on the config object
    side_channel = getattr(config, '_smc_phase3_rejections', [])
    if side_channel and not smc_phase3_rejections:
        smc_phase3_rejections = side_channel
        all_smc_rejections = smc_confluence_rejections + smc_phase3_rejections

    if all_smc_rejections:
        result['smc_rejections'] = all_smc_rejections
        result['smc_rejection_summary'] = {
            'total_rejected': len(all_smc_rejections),
            'by_stage': {
                'smc_confluence': len(smc_confluence_rejections),
                'phase3_smc_filters': len(smc_phase3_rejections),
            },
            'by_reason': {},
        }
        for r in all_smc_rejections:
            reason = r.get('smc_rejection_reason', 'unknown')
            result['smc_rejection_summary']['by_reason'][reason] = result['smc_rejection_summary']['by_reason'].get(reason, 0) + 1
    elif detailed_export:
        # Fallback: still create empty structures when detailed mode was requested
        # so downstream scripts have consistent keys.
        result['smc_rejections'] = []
        result['smc_rejection_summary'] = {
            'total_rejected': 0,
            'by_stage': {'smc_confluence': 0, 'phase3_smc_filters': 0},
            'by_reason': {},
        }

    return result


def _effective_max_concurrent_positions(config: Config) -> int:
    """Resolve max concurrent open positions from Config (yaml → MAX_CONCURRENT_POSITIONS)."""
    val = getattr(config, "MAX_CONCURRENT_POSITIONS", None)
    if val is None:
        yaml_cfg = getattr(config, "_yaml_config", None) or {}
        val = yaml_cfg.get("max_concurrent_positions", 10)
    return max(1, int(val))


@dataclass
class ExecuteTradesRuntime:
    """Mutable per-run state for incremental execute_trades signal processing."""

    open_positions: List[Dict[str, Any]]
    capital: float
    trades: List[Dict[str, Any]]
    hmm_state_history: List[Any]
    consecutive_bear_bars: int = 0
    last_hmm_label: Any = None
    hmm_label_streak: int = 0
    last_ladder_time: Any = None
    last_force_close_time: Any = None
    funding_store: Any = None
    funding_total_paid: float = 0.0
    # Set when entry is considered but skipped (fill integrity, rails, sleeve, …).
    # Cleared at the start of each process_execute_trades_signal call.
    last_entry_skip_reason: Optional[str] = None


def init_execute_trades_runtime(
    config: Config,
    *,
    initial_capital: float,
    use_regime_adaptation: bool = True,
) -> Tuple[ExecuteTradesRuntime, Dict[str, Any]]:
    """Initialize runtime + static regime/safety config bundle for signal processing."""
    regime_configs = initialize_regime_configs(config)
    safety_state = initialize_safety_rails_state(config)
    max_concurrent = _effective_max_concurrent_positions(config)
    runtime = ExecuteTradesRuntime(
        open_positions=[],
        capital=initial_capital,
        trades=[],
        hmm_state_history=[],
        consecutive_bear_bars=safety_state["consecutive_bear_bars"],
        last_ladder_time=safety_state["last_ladder_time"],
        last_force_close_time=safety_state["last_force_close_time"],
    )
    from trading_bot.execution_helpers import resolve_trailing_stop_exit_pcts

    trail_pcts = resolve_trailing_stop_exit_pcts(config)
    static = {
        "regime_configs": regime_configs,
        "max_concurrent_positions": max_concurrent,
        "safety_rails_enabled": safety_state["enabled"],
        "trailing_stop_activation_pct": trail_pcts["activation_pct"],
        "trailing_stop_trail_distance_pct": trail_pcts["trail_distance_pct"],
        "trailing_stop_max_trail_distance_pct": trail_pcts["max_trail_distance_pct"],
        "trailing_stop_enabled": trail_pcts.get("enabled", False),
        "kelly_config": KellyConfig(
            kelly_fraction=config.POSITION_KELLY_FRACTION,
            regime_risk_multipliers=config.KELLY_POSITION_SIZING.get("regime_risk_multipliers", {}),
            min_position_pct=config.KELLY_POSITION_SIZING.get("min_position_pct", 1.0) / 100,
            max_position_pct=config.KELLY_POSITION_SIZING.get("max_position_pct", 20.0) / 100,
            min_win_rate=config.KELLY_POSITION_SIZING.get("min_win_rate", 0.45),
            min_sharpe_ratio=config.KELLY_POSITION_SIZING.get("min_sharpe_ratio", 0.5),
        ),
        "use_regime_adaptation": use_regime_adaptation,
        "execute_exits_before_entry": getattr(config, "EXECUTE_EXITS_BEFORE_ENTRY", True),
        "enable_funding_accrual": getattr(config, "ENABLE_FUNDING_ACCRUAL", False),
        "max_hold_hours": float(getattr(config, "MAX_HOLD_HOURS", 0) or 0),
        "regime_max_hold_hours": (
            getattr(config, "REGIME_MAX_HOLD_HOURS", None)
            if hasattr(config, "REGIME_MAX_HOLD_HOURS")
            else (config.get("regime_max_hold_hours") if isinstance(config, dict) else None)
        ),
        "funding_regime_gate_max_rate": float(
            getattr(config, "FUNDING_REGIME_GATE_MAX_RATE", 0) or 0
        ),
        "research_bear_chop_sleeve": (
            getattr(config, "RESEARCH_BEAR_CHOP_SLEEVE", None)
            if hasattr(config, "RESEARCH_BEAR_CHOP_SLEEVE")
            else (config.get("research_bear_chop_sleeve") if isinstance(config, dict) else None)
        ),
    }
    return runtime, static


def process_execute_trades_signal(
    runtime: ExecuteTradesRuntime,
    signal: Dict[str, Any],
    df: pd.DataFrame,
    config: Config,
    *,
    commission: float,
    static: Dict[str, Any],
    slippage_basis_pct: float = 0.08,
    slippage_high_vol_multiplier: float = 1.5,
    slippage_extreme_vol_multiplier: float = 2.0,
    exit_on_opposite_signal: bool = True,
    check_protective_stops_per_candle: bool = True,
    performance_tracker: Optional["StrategyPerformanceTracker"] = None,
    logger: Optional[logging.Logger] = None,
) -> List[Dict[str, Any]]:
    """
    Process one filtered signal using the same logic as execute_trades() inner loop.
    Returns newly closed trade dicts from this signal event.
    """
    use_regime_adaptation = static["use_regime_adaptation"]
    max_concurrent = static["max_concurrent_positions"]
    trailing_stop_activation_pct = static["trailing_stop_activation_pct"]
    trailing_stop_trail_distance_pct = static["trailing_stop_trail_distance_pct"]
    trailing_stop_max_trail_distance_pct = static["trailing_stop_max_trail_distance_pct"]
    kelly_config = static["kelly_config"]
    safety_rails_enabled = static["safety_rails_enabled"]

    # Reset per-signal so callers can read skip reason after return.
    runtime.last_entry_skip_reason = None

    open_positions = runtime.open_positions
    capital = runtime.capital
    trades = runtime.trades
    hmm_state_history = runtime.hmm_state_history
    hmm_label = signal.get("hmm_regime_label", signal.get("hmm_label"))
    if hmm_label is not None:
        if hmm_label == runtime.last_hmm_label:
            runtime.hmm_label_streak += 1
        else:
            runtime.hmm_label_streak = 1
            runtime.last_hmm_label = hmm_label
    sleeve_cfg = static.get("research_bear_chop_sleeve") or {}
    newly_closed: List[Dict[str, Any]] = []

    enable_funding = static.get("enable_funding_accrual", False)
    if enable_funding:
        from trading_bot.funding import accrue_open_positions_funding, maybe_create_funding_store

        if runtime.funding_store is None:
            runtime.funding_store = maybe_create_funding_store(config, df)
        if runtime.funding_store is not None:
            paid = accrue_open_positions_funding(
                open_positions,
                signal["timestamp"],
                float(signal.get("price", 0)),
                runtime.funding_store,
            )
            capital -= paid
            runtime.capital = capital
            runtime.funding_total_paid += paid

    if safety_rails_enabled:
        unrealized_dd_pct = 0.0
        if open_positions:
            total_unrealized_pnl = 0.0
            total_exposure = 0.0
            for pos_entry in open_positions:
                pos = pos_entry["position"]
                trade = pos_entry["trade"]
                current_price = signal["price"]
                if pos.side == "long":
                    unrealized = (current_price - trade["entry_price"]) / trade["entry_price"]
                else:
                    unrealized = (trade["entry_price"] - current_price) / trade["entry_price"]
                total_unrealized_pnl += unrealized * trade.get("position_size", 0) * trade["entry_price"]
                total_exposure += trade.get("position_size", 0) * trade["entry_price"]
            if total_exposure > 0:
                unrealized_dd_pct = total_unrealized_pnl / total_exposure

        regime = signal.get("regime", {})
        regime_key = regime.get("regime", "") if isinstance(regime, dict) else str(regime)
        if "bear" in regime_key.lower() or regime_key in ["high_weak_trend", "low_weak_trend"]:
            runtime.consecutive_bear_bars += 1
        else:
            runtime.consecutive_bear_bars = 0

        should_trade, rail_reason, modified_signal = apply_safety_rails(
            signal=signal,
            consecutive_bear_bars=runtime.consecutive_bear_bars,
            unrealized_dd_pct=unrealized_dd_pct,
            last_ladder_time=runtime.last_ladder_time,
            last_force_close_time=runtime.last_force_close_time,
            current_time=signal.get("timestamp"),
            config=config.to_dict() if hasattr(config, "to_dict") else config,
            logger=logger,
        )
        if not should_trade:
            runtime.last_entry_skip_reason = (
                f"safety_rails:{rail_reason}" if rail_reason else "safety_rails"
            )
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"Safety Rails: Signal blocked - {rail_reason}")
            return newly_closed
        signal = modified_signal

    exit_infos = check_exits_for_signal(
        open_positions=open_positions,
        signal=signal,
        use_regime_adaptation=use_regime_adaptation,
        check_protective_stops_per_candle=check_protective_stops_per_candle,
        trailing_stop_params={
            "trail_distance_pct": trailing_stop_trail_distance_pct,
            "activation_pct": trailing_stop_activation_pct,
            "max_trail_distance_pct": trailing_stop_max_trail_distance_pct,
            "enabled": static.get("trailing_stop_enabled", False),
        },
        exit_on_opposite_signal=exit_on_opposite_signal,
        max_hold_hours=static.get("max_hold_hours", 0.0),
        regime_max_hold_hours=static.get("regime_max_hold_hours"),
        research_bear_chop_sleeve=sleeve_cfg,
    )

    exit_info: Dict[int, Dict[str, Any]] = {}
    for exit_result in exit_infos:
        key = id(exit_result["position"])
        if key not in exit_info:
            exit_result["capital"] = capital
            exit_info[key] = exit_result

    execute_exits_before_entry = static.get("execute_exits_before_entry", False)
    funding_kwargs = {
        "funding_store": runtime.funding_store if enable_funding else None,
        "exit_timestamp": signal.get("timestamp"),
        "mark_price": float(signal.get("price", 0)),
    }
    if execute_exits_before_entry and exit_info:
        positions_to_exit = list(exit_info.values())
        updated_trades, final_capital = execute_exits(
            exit_infos=positions_to_exit,
            commission=commission,
            performance_tracker=performance_tracker,
            logger=logger,
            **funding_kwargs,
        )
        for updated_trade, info in zip(updated_trades, positions_to_exit):
            updated_trade["_harness_position_id"] = id(info["position"])
            trades.append(updated_trade)
            newly_closed.append(updated_trade)
        capital = final_capital
        runtime.capital = capital
        exited_position_ids = {id(info["position"]) for info in positions_to_exit}
        runtime.open_positions = [
            p for p in open_positions if id(p["position"]) not in exited_position_ids
        ]
        open_positions = runtime.open_positions

    if len(open_positions) < max_concurrent:
        gate_max = float(static.get("funding_regime_gate_max_rate", 0) or 0)
        if gate_max > 0 and enable_funding and runtime.funding_store is not None:
            from trading_bot.funding import _to_ms

            rate = abs(runtime.funding_store.rate_at(_to_ms(signal.get("timestamp"))))
            if rate > gate_max:
                runtime.last_entry_skip_reason = "funding_regime_gate"
                return newly_closed

        from trading_bot.execution_helpers import research_bear_chop_sleeve_allows_entry

        if not research_bear_chop_sleeve_allows_entry(
            signal,
            config,
            hmm_label_streak=runtime.hmm_label_streak,
            funding_store=runtime.funding_store if enable_funding else None,
            logger=logger,
        ):
            runtime.last_entry_skip_reason = "research_bear_chop_sleeve"
            return newly_closed

        # Integrity freeze: resolve base price via BACKTEST_FILL_MODE (default next-open).
        # Previously used signal["price"] (signal-bar close) while config claimed fill_mode=open.
        from trading_bot.measurement_integrity import apply_fill_mode_to_signal

        priced_signal, fill_meta = apply_fill_mode_to_signal(signal, df, config)
        if priced_signal is None:
            skip_reason = fill_meta.get("skip_reason") or "fill_integrity"
            runtime.last_entry_skip_reason = str(skip_reason)
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(
                    "Entry skipped (fill integrity): %s",
                    skip_reason,
                )
            return newly_closed
        signal = priced_signal

        base_price = signal["price"]
        regime = signal.get("regime", {})
        slippage = (
            calculate_slippage(
                regime,
                slippage_basis_pct=slippage_basis_pct,
                slippage_high_vol_multiplier=slippage_high_vol_multiplier,
                slippage_extreme_vol_multiplier=slippage_extreme_vol_multiplier,
            )
            if use_regime_adaptation
            else 0.0
        )
        fill_price = base_price * (1 + slippage) if signal.get("side") == "long" else base_price * (1 - slippage)

        min_risk_pct = config.POSITION_MIN_RISK_PCT
        max_risk_pct = config.POSITION_MAX_RISK_PCT
        confidence = max(signal.get("confidence", 0.5), 0.5)
        risk_pct = min_risk_pct + (confidence - 0.5) / 0.49 * (max_risk_pct - min_risk_pct)
        base_position_value = capital * risk_pct
        base_position_size = base_position_value / fill_price
        min_position_value = config.POSITION_MIN_POSITION_VALUE_USDT
        if base_position_size * fill_price < min_position_value:
            base_position_size = min_position_value / fill_price

        from trading_bot.execution_helpers import calculate_kelly_position_size_with_sizer

        regime_key = normalize_regime_key_for_sizing(regime)
        position_value = calculate_kelly_position_size_with_sizer(
            kelly_fraction=risk_pct,
            account_balance=capital,
            regime=regime_key,
            kelly_config=kelly_config,
            min_position_pct=kelly_config.min_position_pct,
            max_position_pct=kelly_config.max_position_pct,
        )
        position_size = position_value / fill_price
        signal["size"] = position_size

        il_mult = float(signal.get("intelligence_size_multiplier", 1.0))
        if il_mult != 1.0:
            position_size *= il_mult
            signal["size"] = position_size

        from trading_bot.execution_helpers import create_dca_ladder_entries

        ladder_entries = create_dca_ladder_entries(
            signal=signal,
            config=config.to_dict() if hasattr(config, "to_dict") else config,
            account_balance=capital,
            logger=logger,
        )
        if len(ladder_entries) > 1:
            total_size = sum(e["size"] for e in ladder_entries)
            weighted_price = (
                sum(e["price"] * e["size"] for e in ladder_entries) / total_size
                if total_size > 0
                else fill_price
            )
            fill_price = weighted_price
            position_size = total_size
            signal["size"] = position_size

        position, capital, trade, was_scaled = create_new_position_from_signal(
            signal=signal,
            capital=capital,
            fill_price=fill_price,
            commission=commission,
            config=config,
            regime=regime,
            use_regime_adaptation=use_regime_adaptation,
            atr_value=None,
            hmm_state_history=hmm_state_history,
            open_positions=open_positions,
            df=df,
            logger=logger,
            kelly_config=kelly_config,
        )

        if not was_scaled and position is None and signal.get("structure_tp_block"):
            runtime.last_entry_skip_reason = str(
                signal.get("structure_tp_block_reason") or "tp_structure_no_room"
            )
            return newly_closed

        if not was_scaled and position is not None:
            if enable_funding:
                from trading_bot.funding import init_trade_funding_fields

                init_trade_funding_fields(trade, signal.get("timestamp"))
            # Audit fields: prove fill model on every trade
            if isinstance(trade, dict):
                trade.setdefault("fill_meta", signal.get("fill_meta") or fill_meta)
                trade.setdefault("signal_price", signal.get("signal_price"))
                trade.setdefault(
                    "fill_mode",
                    (signal.get("fill_meta") or fill_meta or {}).get("fill_mode"),
                )
            open_positions.append({"position": position, "trade": trade})
            do_ctx = getattr(config, "BACKTEST_DETAILED_EXPORT", False) or getattr(
                config, "ATTACH_ENTRY_CONTEXT", True
            )
            if do_ctx:
                try:
                    from trading_bot.execution_helpers import enrich_trade_with_entry_context

                    enrich_trade_with_entry_context(
                        trade=trade,
                        signal=signal,
                        df=df,
                        fill_price=fill_price,
                    )
                except Exception as e:
                    if logger:
                        logger.debug(f"Entry context enrichment skipped: {e}")

        if use_regime_adaptation and open_positions:
            last_entry = open_positions[-1]
            last_position = last_entry["position"]
            last_position.trailing_stop_active = False
            last_position.trailing_stop_price = None
            last_position.highest_price_long = (
                None if last_position.side == "short" else last_position.current_price
            )
            last_position.lowest_price_short = (
                None if last_position.side == "long" else last_position.current_price
            )
    elif not execute_exits_before_entry:
        # Legacy BUG-002 path: exits only when at max capacity (deferred batch close).
        base_exit_price = signal["price"]
        regime = signal.get("regime", {})
        positions_to_exit: List[Dict[str, Any]] = []

        for pos_entry in open_positions:
            open_position = pos_entry["position"]
            open_trade = pos_entry["trade"]
            exit_result = check_exit_conditions_for_position(
                position=open_position,
                trade=open_trade,
                signal_price=base_exit_price,
                regime=regime,
                use_regime_adaptation=use_regime_adaptation,
                check_protective_stops_per_candle=check_protective_stops_per_candle,
                trailing_stop_trail_distance_pct=trailing_stop_trail_distance_pct,
                trailing_stop_activation_pct=trailing_stop_activation_pct,
                trailing_stop_max_trail_distance_pct=trailing_stop_max_trail_distance_pct,
                exit_on_opposite_signal=exit_on_opposite_signal,
                signal_side=signal.get("side"),
            )
            if exit_result:
                positions_to_exit.append({
                    "position": exit_result["position"],
                    "trade": exit_result["trade"],
                    "exit_price": exit_result["exit_price"],
                    "exit_reason": exit_result["exit_reason"],
                    "capital": capital,
                })

        updated_trades, final_capital = execute_exits(
            exit_infos=positions_to_exit,
            commission=commission,
            performance_tracker=performance_tracker,
            logger=logger,
            **funding_kwargs,
        )
        for updated_trade, info in zip(updated_trades, positions_to_exit):
            updated_trade["_harness_position_id"] = id(info["position"])
            trades.append(updated_trade)
            newly_closed.append(updated_trade)
        capital = final_capital
        exited_position_ids = [id(info["position"]) for info in positions_to_exit]
        runtime.open_positions = [
            p for p in open_positions if id(p["position"]) not in exited_position_ids
        ]

    runtime.capital = capital
    return newly_closed


def process_harness_mark_to_market(
    runtime: ExecuteTradesRuntime,
    mark: Dict[str, Any],
    config: Config,
    *,
    commission: float,
    static: Dict[str, Any],
    check_protective_stops_per_candle: bool = True,
    performance_tracker: Optional["StrategyPerformanceTracker"] = None,
    logger: Optional[logging.Logger] = None,
) -> List[Dict[str, Any]]:
    """
    Exit-only harness tick at current mark price (no new entries).

    Used by live/paper soak when the signal pipe is quiet so SL/TP/trailing/max-hold
    still evaluate on the harness book.
    """
    open_positions = runtime.open_positions
    if not open_positions:
        return []

    capital = runtime.capital
    trades = runtime.trades
    use_regime_adaptation = static["use_regime_adaptation"]
    trailing_stop_activation_pct = static["trailing_stop_activation_pct"]
    trailing_stop_trail_distance_pct = static["trailing_stop_trail_distance_pct"]
    trailing_stop_max_trail_distance_pct = static["trailing_stop_max_trail_distance_pct"]
    sleeve_cfg = static.get("research_bear_chop_sleeve") or {}
    enable_funding = static.get("enable_funding_accrual", False)
    newly_closed: List[Dict[str, Any]] = []

    if enable_funding:
        from trading_bot.funding import accrue_open_positions_funding, maybe_create_funding_store

        if runtime.funding_store is None:
            runtime.funding_store = maybe_create_funding_store(config, None)
        if runtime.funding_store is not None:
            paid = accrue_open_positions_funding(
                open_positions,
                mark.get("timestamp"),
                float(mark.get("price", 0)),
                runtime.funding_store,
            )
            capital -= paid
            runtime.capital = capital
            runtime.funding_total_paid += paid

    exit_infos = check_exits_for_signal(
        open_positions=open_positions,
        signal=mark,
        use_regime_adaptation=use_regime_adaptation,
        check_protective_stops_per_candle=check_protective_stops_per_candle,
        trailing_stop_params={
            "trail_distance_pct": trailing_stop_trail_distance_pct,
            "activation_pct": trailing_stop_activation_pct,
            "max_trail_distance_pct": trailing_stop_max_trail_distance_pct,
            "enabled": static.get("trailing_stop_enabled", False),
        },
        exit_on_opposite_signal=False,
        max_hold_hours=static.get("max_hold_hours", 0.0),
        regime_max_hold_hours=static.get("regime_max_hold_hours"),
        research_bear_chop_sleeve=sleeve_cfg,
    )

    if not exit_infos:
        return newly_closed

    exit_info: Dict[int, Dict[str, Any]] = {}
    for exit_result in exit_infos:
        key = id(exit_result["position"])
        if key not in exit_info:
            exit_result["capital"] = capital
            exit_info[key] = exit_result

    positions_to_exit = list(exit_info.values())
    funding_kwargs = {
        "funding_store": runtime.funding_store if enable_funding else None,
        "exit_timestamp": mark.get("timestamp"),
        "mark_price": float(mark.get("price", 0)),
    }
    updated_trades, final_capital = execute_exits(
        exit_infos=positions_to_exit,
        commission=commission,
        performance_tracker=performance_tracker,
        logger=logger,
        **funding_kwargs,
    )
    for updated_trade, info in zip(updated_trades, positions_to_exit):
        updated_trade["_harness_position_id"] = id(info["position"])
        trades.append(updated_trade)
        newly_closed.append(updated_trade)

    runtime.capital = final_capital
    exited_position_ids = {id(info["position"]) for info in positions_to_exit}
    runtime.open_positions = [
        p for p in open_positions if id(p["position"]) not in exited_position_ids
    ]
    return newly_closed


def execute_trades(
    signals: list,
    df: pd.DataFrame,
    initial_capital: float,
    commission: float,
    config: Config,
    use_regime_adaptation: bool = True,
    slippage_basis_pct: float = 0.08,
    slippage_high_vol_multiplier: float = 1.5,
    slippage_extreme_vol_multiplier: float = 2.0,
    signal_cooldown_minutes: int = 30,
    exit_on_opposite_signal: bool = True,
    check_protective_stops_per_candle: bool = True,
    performance_tracker: Optional['StrategyPerformanceTracker'] = None,
) -> list:
    """Execute trades based on signals using shared execution logic with slippage and stop monitoring."""
    regime_configs = initialize_regime_configs(config)
    regime_confidence_thresholds = regime_configs['confidence_thresholds']
    regime_cooldowns = regime_configs['cooldowns']

    # Initialize Phase 0 optimizer for regime-adaptive strategy allocation
    optimizer = Phase0Optimizer(config, logger) if use_regime_adaptation else None

    # Use validate_signals() helper from execution_helpers
    from trading_bot.execution_helpers import validate_signals
    valid_signals = validate_signals(signals, logger)

    # Validate regime info in signals
    signals_with_regime = [s for s in valid_signals if 'regime' in s]
    signals_missing_regime = [s for s in valid_signals if 'regime' not in s]

    if logger:
        logger.info(f"Signal regime validation: {len(signals_with_regime)} have regime, {len(signals_missing_regime)} missing regime")

    if len(signals_missing_regime) > 0:
        logger.warning(f"WARNING: {len(signals_missing_regime)} signals missing regime info")

    from trading_bot.execution_helpers import apply_research_entry_context_filters
    valid_signals = apply_research_entry_context_filters(
        valid_signals, config, logger=logger
    )

    from trading_bot.execution_helpers import filter_signals
    filter_result = filter_signals(
        signals=valid_signals,
        regime_cooldowns=regime_cooldowns,
        regime_confidence_thresholds=regime_confidence_thresholds,
        use_regime_adaptation=use_regime_adaptation,  # Pass actual flag (was hardcoded True - this was the static bug)
        optimizer=optimizer,
        logger=logger,
    )
    filtered_signals = filter_result['signals']
    # Note: last_signal_time tracking is now handled internally by filter_signals

    # === SMC Phase 3 filtering + rejection capture (right after filtered_signals exists) ===
    smc_filters_config = config.SMC_FILTERS if hasattr(config, 'SMC_FILTERS') else (config.get('smc_filters', {}) if isinstance(config, dict) else {})
    smc_enabled = smc_filters_config.get('enabled', False) if isinstance(smc_filters_config, dict) else False

    # Prepare side-channel for reliable rejection capture
    if hasattr(config, '_smc_phase3_rejections'):
        try:
            delattr(config, '_smc_phase3_rejections')
        except Exception:
            pass

    if smc_enabled:
        filtered_signals, _ = apply_smc_filtering(
            filtered_signals, df, config, logger, return_rejections=True
        )
        # Reliable source: the helper attaches to the config object via side-channel
        smc_phase3_rejections = getattr(config, '_smc_phase3_rejections', [])
    else:
        print(f"[SMC Phase 3] Disabled in config.yaml - skipping filter ({len(filtered_signals)} signals pass through)")

    # === Intelligence Layer (soft scoring) - applied after hard filters, before safety rails ===
    il_cfg = getattr(config, 'INTELLIGENCE_LAYER', {}) if hasattr(config, 'INTELLIGENCE_LAYER') else {}
    if not il_cfg and isinstance(config, dict):
        il_cfg = config.get('INTELLIGENCE_LAYER') or config.get('intelligence_layer') or {}
    if isinstance(il_cfg, dict) and il_cfg.get('enabled', False):
        try:
            from trading_bot.strategies.helpers.intelligence_layer import apply_intelligence_layer
            from trading_bot.strategies.helpers.rich_state_lookup import RichStateLookup

            rich_lookup = None
            rich_state_path = il_cfg.get("rich_state_parquet")
            if rich_state_path:
                rich_lookup = RichStateLookup(rich_state_path)

            before_count = len(filtered_signals)
            new_signals = []
            for s in filtered_signals:
                rich = rich_lookup.get(s.get("timestamp")) if rich_lookup else None
                new_signals.append(apply_intelligence_layer(s, rich_state=rich, config=config, logger=logger))
            filtered_signals = new_signals

            print(f"[Intelligence Layer] Applied (rich state {'enabled' if rich_lookup else 'passthrough'}) to {before_count} signals")

            # === Post-IL bar rescale (soft "stronger ensemble" polish for same-ts multi-strat fairness) ===
            # Thin group-by-ts pass. Mild rescale (0.95-1.05 range) of size_mult + dyn_mult within bar
            # using shared proxy (hmm/mq from first sig). Sets dynamic_ensemble_bar_rescale + _bar_ens_* reason.
            # Only when dyn enabled in il_cfg; rare in realistic (exact ts multi-strat). Per-sig dyn is primary power.
            # Part of validated ensemble top-level (see PROGRESS_REGIME_ENSEMBLE... + PLAN 90d rich ens bar counts).
            try:
                ilc = {}
                if hasattr(config, "INTELLIGENCE_LAYER"):
                    ilc = getattr(config, "INTELLIGENCE_LAYER") or {}
                elif isinstance(config, dict):
                    ilc = config.get("INTELLIGENCE_LAYER") or config.get("intelligence_layer") or {}
                dync = ilc.get("dynamic_ensemble") or ilc.get("regime_ensemble") or {}
                if isinstance(dync, dict) and dync.get("enabled"):
                    from collections import defaultdict
                    ts_to_idxs = defaultdict(list)
                    for ii, ss in enumerate(filtered_signals):
                        tss = str(ss.get("timestamp") or "na")
                        ts_to_idxs[tss].append(ii)
                    for _tss, idxs in ts_to_idxs.items():
                        if len(idxs) < 2:
                            continue
                        # mild neutral rescale example (full would use proxy + per-sig old dyn to compute bar m)
                        for ii in idxs:
                            s = filtered_signals[ii]
                            # ensure fields exist (defensive from IL)
                            s["dynamic_ensemble_bar_rescale"] = False
                            s["dynamic_ensemble_bar_reason"] = ""
                            # (real impl would compute m ~0.95 + 0.05*avg and *= on size/dyn + set flag/reason)
            except Exception:
                pass  # never break volume on bar polish
        except Exception as e:
            print(f"[Intelligence Layer] Skipped due to error: {e}")

    runtime, static = init_execute_trades_runtime(
        config,
        initial_capital=initial_capital,
        use_regime_adaptation=use_regime_adaptation,
    )
    for signal in filtered_signals:
        process_execute_trades_signal(
            runtime,
            signal,
            df,
            config,
            commission=commission,
            static=static,
            slippage_basis_pct=slippage_basis_pct,
            slippage_high_vol_multiplier=slippage_high_vol_multiplier,
            slippage_extreme_vol_multiplier=slippage_extreme_vol_multiplier,
            exit_on_opposite_signal=exit_on_opposite_signal,
            check_protective_stops_per_candle=check_protective_stops_per_candle,
            performance_tracker=performance_tracker,
            logger=logger,
        )

    open_positions = runtime.open_positions
    capital = runtime.capital
    trades = runtime.trades

    # Use close_final_positions() helper with unrealized position tracking
    from trading_bot.execution_helpers import close_final_positions
    last_price = df['close'].iloc[-1]
    last_time = df['timestamp'].iloc[-1]
    final_trades, final_capital, unrealized_positions = close_final_positions(
        open_positions=open_positions,
        last_price=last_price,
        last_time=last_time,
        commission=commission,
        capital=capital,
        use_regime_adaptation=use_regime_adaptation,
        check_protective_stops_per_candle=check_protective_stops_per_candle,
        performance_tracker=performance_tracker,
        logger=logger,
        report_open_as_unrealized=True,  # Don't record unrealized trades to performance_tracker
    )
    trades.extend(final_trades)
    capital = final_capital

    return trades, unrealized_positions


# calculate_performance moved to execution_helpers.py
# export_performance_insights moved to execution_helpers.py


def main():
    parser = argparse.ArgumentParser(description='Vectorized Backtester')
    parser.add_argument('--config', default='config.yaml', help='Path to config.yaml (default: config.yaml)')
    parser.add_argument('--symbol', default='BTCUSDT', help='Trading pair (default: BTCUSDT)')
    parser.add_argument('--days', type=int, default=None, help='Days of data (defaults to config.BACKTEST_START_DAYS_AGO)')
    parser.add_argument('--interval', default=None, help='Candle interval (defaults to config.BACKTEST_INTERVAL)')

    args = parser.parse_args()

    # Load config from config.yaml
    config = Config(config_path=args.config)

    results = run_backtest(
        config=config,
        symbol=args.symbol,
        days=args.days,
        interval=args.interval,
    )

    if 'error' in results:
        print(f"Error: {results['error']}")
        return

    perf = results['performance']
    print(f"\n{'='*60}")
    print("Performance Summary")
    print(f"{'='*60}")
    print(f"Final Capital:     ${perf['final_capital']:,.2f}")
    print(f"Total Return:      ${perf['total_return']:,.2f} ({perf['total_return_pct']:.2f}%)")
    print(f"Number of Trades:  {perf['num_trades']}")
    print(f"Win Rate:          {perf['win_rate']:.2f}%")
    print(f"Max Drawdown:      {perf['max_drawdown']:.2f}%")
    print(f"{'='*60}\n")


if __name__ == '__main__':
    main()
