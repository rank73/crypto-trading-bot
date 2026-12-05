#!/usr/bin/env python3
"""
Test script to run vectorized backtester on 180 days of BTCUSDT data.
Uses 1m interval data for sufficient trade frequency.

Note: 1m BTCUSDT data now extended to 2026-05-17 via daily appends (see scripts/append_recent_data.py and team memory). Tests can use up to current end of BTCUSDT_1m.csv / yearly files.
# Uses 30 days for quick testing of output.

This test uses ALL configuration variables from config.yaml:
- Regime detection thresholds
- Signal filtering confidence thresholds and cooldowns
- Exit strategy SL/TP percentages per regime
- Position sizing multipliers
- Trailing stop parameters
- Backtest realism settings
"""

import sys
import argparse
import json
import csv
import os
from datetime import datetime
import pandas as pd
sys.path.insert(0, '.')

from trading_bot.config import Config
from trading_bot.vectorized_backtester import run_backtest
from trading_bot.strategies.helpers.regime_utils import (
    normalize_regime_key_for_sizing,
    map_hmm_label_to_regime,
)
from collections import Counter


def export_trades_to_json(trades, unrealized_positions, performance, log_file_path, smc_rejections=None, smc_rejection_summary=None):
    """Export all trades and metadata to a detailed JSON log file.

    When smc_rejections is provided (populated during BACKTEST_DETAILED_EXPORT runs),
    the JSON will also contain the full list of signals rejected by SMC layers,
    including the exact rejection reason and stage. This is the primary diagnostic
    for understanding why the SMC filters are cutting so many candidates.
    """
    log_data = {
        'export_timestamp': datetime.now().isoformat(),
        'performance': performance,
        'trades': trades,
        'unrealized_positions': unrealized_positions,
        'summary': {
            'total_trades': len(trades),
            'winning_trades': sum(1 for t in trades if t['pnl'] > 0),
            'losing_trades': sum(1 for t in trades if t['pnl'] < 0),
            'break_even_trades': sum(1 for t in trades if t['pnl'] == 0),
            'total_pnl': sum(t['pnl'] for t in trades),
            'avg_pnl': sum(t['pnl'] for t in trades) / len(trades) if trades else 0,
            'max_win': max((t['pnl'] for t in trades), default=0),
            'max_loss': min((t['pnl'] for t in trades), default=0),
        }
    }

    # Always include these keys when provided (even if empty) so scripts have
    # consistent structure for analysis of SMC filtering behavior.
    if smc_rejections is not None:
        log_data['smc_rejections'] = smc_rejections
        log_data['smc_rejection_count'] = len(smc_rejections)

    if smc_rejection_summary is not None:
        log_data['smc_rejection_summary'] = smc_rejection_summary

    with open(log_file_path, 'w') as f:
        json.dump(log_data, f, indent=2, default=str)

    return log_data


def export_trades_to_csv(trades, csv_file_path):
    """Export all trades to a detailed CSV file."""
    if not trades:
        return

    # Get all unique keys from trades for flexible schema
    # Core fields + the new entry-context fields (gated by BACKTEST_DETAILED_EXPORT in the backtester)
    fieldnames = ['trade_number', 'side', 'entry_time', 'exit_time', 'entry_price',
                  'exit_price', 'quantity', 'pnl', 'pnl_pct', 'exit_reason',
                  'regime', 'regime_volatility', 'regime_trend', 'strategy', 'signal_type',
                  'signal_confidence', 'position_size_usdt', 'fee', 'sl_price',
                  'tp_price', 'trailing_stop_active', 'mfe_pct', 'max_drawdown_during_trade',
                  'entry_atr', 'prior_candle_return', 'adverse_momentum', 'entry_context',
                  'intelligence_adjusted_confidence', 'intelligence_size_multiplier', 'intelligence_reason',
                  'intelligence_success_prob',  # Phase1 prototype: historical bucket P(win) from empirical tables (for conservative stoch bad+poor selectivity)
                  'intelligence_rich_state_used', 'layer_hmm_label', 'layer_regime', 'layer_market_quality_score', 'layer_mq',
                  'exit_intelligence_reason', 'exit_sl_mult', 'exit_tp_mult',
                  'refinement_reasons',  # from stoch upstream signal quality polish (proxies + MTF + bad-regime softs)
                  'dynamic_ensemble_mult', 'dynamic_ensemble_reason']  # regime-adaptive ensemble / dyn soft selector (IL meta, 5y tables; sub rec for csv symmetry w/ refinement)

    with open(csv_file_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for i, trade in enumerate(trades, 1):
            # Extract regime info
            regime_info = trade.get('regime', {})
            if isinstance(regime_info, dict):
                raw_regime = regime_info.get('regime', '')
                regime_vol = regime_info.get('volatility', '')
                regime_trend = regime_info.get('trend', '')
            else:
                raw_regime = str(regime_info) if regime_info else ''
                regime_vol = ''
                regime_trend = ''

            # Store *canonical* regime name in the 'regime' column for clean reports/CSVs.
            # Raw value (or layer) is still available via layer_regime / layer_hmm_label columns.
            hmm_label = trade.get('layer_hmm_label') or trade.get('hmm_regime_label')
            if hmm_label is not None and not (isinstance(hmm_label, float) and pd.isna(hmm_label)):
                try:
                    regime = map_hmm_label_to_regime(hmm_label)
                except Exception:
                    regime = normalize_regime_key_for_sizing(raw_regime)
            else:
                regime = normalize_regime_key_for_sizing(raw_regime)

            if regime in ('nan', 'NaN', 'unknown') or str(regime).replace('.', '', 1).isdigit():
                regime = 'unknown'

            row = {
                'trade_number': i,
                'side': trade.get('side', ''),
                'entry_time': trade.get('timestamp', ''),
                'exit_time': trade.get('exit_timestamp', ''),
                'entry_price': trade.get('entry_price', 0),
                'exit_price': trade.get('exit_price', 0),
                'quantity': trade.get('size', 0),
                'pnl': trade.get('pnl', 0),
                'pnl_pct': trade.get('return_pct', 0),
                'exit_reason': trade.get('exit_reason', ''),
                'regime': regime,
                'regime_volatility': regime_vol,
                'regime_trend': regime_trend,
                'strategy': trade.get('strategy') or trade.get('signal_type', ''),
                'signal_type': trade.get('signal_type') or trade.get('strategy', ''),
                'signal_confidence': trade.get('confidence', 0),
                'position_size_usdt': trade.get('entry_price', 0) * trade.get('size', 0),
                'fee': trade.get('fee', 0),
                'sl_price': trade.get('sl_price', 0),
                'tp_price': trade.get('tp_price', 0),
                'trailing_stop_active': trade.get('trailing_stop_active', False),
                'mfe_pct': trade.get('mfe_pct', 0),
                'max_drawdown_during_trade': trade.get('max_drawdown_during_trade', 0),
                'intelligence_adjusted_confidence': trade.get('intelligence_adjusted_confidence'),
                'intelligence_size_multiplier': trade.get('intelligence_size_multiplier'),
                'intelligence_reason': trade.get('intelligence_reason'),
                'intelligence_success_prob': trade.get('intelligence_success_prob') or (trade.get('signal') or {}).get('intelligence_success_prob') if isinstance(trade.get('signal'), dict) else trade.get('intelligence_success_prob'),
                'intelligence_rich_state_used': trade.get('intelligence_rich_state_used'),
                'layer_hmm_label': trade.get('layer_hmm_label'),
                'layer_regime': trade.get('layer_regime'),
                'layer_market_quality_score': trade.get('layer_market_quality_score'),
                'layer_mq': trade.get('layer_mq'),
                'exit_intelligence_reason': trade.get('exit_intelligence_reason'),
                'exit_sl_mult': trade.get('exit_sl_mult'),
                'exit_tp_mult': trade.get('exit_tp_mult'),
                'refinement_reasons': trade.get('refinement_reasons') or (trade.get('signal') or {}).get('refinement_reasons') if isinstance(trade.get('signal'), dict) else trade.get('refinement_reasons'),
                'dynamic_ensemble_mult': trade.get('dynamic_ensemble_mult'),
                'dynamic_ensemble_reason': trade.get('dynamic_ensemble_reason'),
                # Entry context (now default-attached for ctx-aware tables)
                'entry_atr': trade.get('entry_atr'),
                'prior_candle_return': trade.get('prior_candle_return'),
                'adverse_momentum': trade.get('adverse_momentum'),
                'entry_context': trade.get('entry_context'),
            }
            writer.writerow(row)


def run_180day_backtest(days=180, interval="15m", show_all_trades=False, log_file=None, export_csv=False, config_path=None, start_date=None, end_date=None, data_file=None):
    """Run backtest on configurable days of BTCUSDT data.

    Args:
        days: Number of days to backtest
        interval: Candle interval (e.g., "15m", "1h")
        show_all_trades: If True, print all trades instead of just first 5
        log_file: Optional custom log file name (default: auto-generated timestamp)
        export_csv: If True, also export trades to CSV
    """
    print("=" * 60)
    print(f"Vectorized Backtester Test - {days} Days")
    print("=" * 60)

    # Load config
    if config_path:
        config = Config(config_path=config_path)
    else:
        config = Config()

    # Parse optional historical date range
    if start_date:
        start_date = pd.to_datetime(start_date)
    if end_date:
        end_date = pd.to_datetime(end_date)
    print(f"\nConfig loaded from: {config.config_path}")

    # Setup logging
    if log_file is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = f"backtest_log_{timestamp}.json"

    # Create log directory if it doesn't exist
    # Robust handling: if caller already passed a path (absolute or containing /), use it directly.
    # This prevents the common "tests/logs/logs/..." duplication when experiment runners pass "logs/xxx.json" or relative names.
    if os.path.isabs(log_file) or os.path.sep in log_file or "/" in log_file:
        log_file_path = log_file
        log_dir = os.path.dirname(log_file_path) or "."
        os.makedirs(log_dir, exist_ok=True)
    else:
        log_dir = os.path.join(os.path.dirname(__file__), "logs")
        os.makedirs(log_dir, exist_ok=True)
        log_file_path = os.path.join(log_dir, log_file)

    # Print all configuration sections
    print("\n" + "=" * 60)
    print("CONFIGURATION VARIABLES")
    print("=" * 60)

    # Basic trading parameters
    print(f"\n[Trading Parameters]")
    print(f"  INITIAL_BALANCE: ${config.INITIAL_BALANCE:,.2f}")
    print(f"  FEE_RATE: {config.FEE_RATE}")
    print(f"  MAX_POSITION_VALUE_USDT: ${config.MAX_POSITION_VALUE_USDT:,.2f}")
    print(f"  MAX_DRAWDOWN_PCT: {config.MAX_DRAWDOWN_PCT}%")

    # Regime detection config
    print(f"\n[Regime Detection]")
    print(f"  REGIME_VOLATILITY_LOW: {config.REGIME_VOLATILITY_LOW} ({config.REGIME_VOLATILITY_LOW*100:.0f}%)")
    print(f"  REGIME_VOLATILITY_HIGH: {config.REGIME_VOLATILITY_HIGH} ({config.REGIME_VOLATILITY_HIGH*100:.0f}%)")
    print(f"  REGIME_TREND_RANGING: {config.REGIME_TREND_RANGING}%")
    print(f"  REGIME_TREND_STRONG: {config.REGIME_TREND_STRONG}%")
    print(f"  REGIME_ROLLING_WINDOW: {config.REGIME_ROLLING_WINDOW} candles")

    # Signal filtering config
    print(f"\n[Signal Filtering]")
    print(f"  REGIME_CONFIDENCE_DEFAULT: {config.REGIME_CONFIDENCE_DEFAULT}")
    print(f"  REGIME_CONFIDENCE_TRENDING_HIGH_VOL: {config.REGIME_CONFIDENCE_TRENDING_HIGH_VOL}")
    print(f"  REGIME_CONFIDENCE_HIGH_VOL_RANGING: {config.REGIME_CONFIDENCE_HIGH_VOL_RANGING_ALT}")
    print(f"  REGIME_CONFIDENCE_LOW_VOL_RANGING: {config.REGIME_CONFIDENCE_LOW_VOL_RANGING}")
    print(f"  REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND: {config.REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND}")
    print(f"\n  Cooldowns:")
    print(f"    REGIME_COOLDOWN_TRENDING_HIGH_VOL: {config.REGIME_COOLDOWN_TRENDING_HIGH_VOL} min")
    print(f"    REGIME_COOLDOWN_HIGH_VOL_RANGING: {config.REGIME_COOLDOWN_HIGH_VOL_RANGING_ALT} min")
    print(f"    REGIME_COOLDOWN_LOW_VOL_RANGING: {config.REGIME_COOLDOWN_LOW_VOL_RANGING_ALT} min")
    print(f"    REGIME_COOLDOWN_DEFAULT: {config.REGIME_COOLDOWN_DEFAULT_ALT} min")

    # Exit strategy config
    print(f"\n[Exit Strategy - SL/TP]")
    print(f"  EXIT_MIN_STOP_LOSS_PCT: {config.EXIT_MIN_STOP_LOSS_PCT} ({config.EXIT_MIN_STOP_LOSS_PCT*100:.0f}%)")
    print(f"  EXIT_MIN_TAKE_PROFIT_PCT: {config.EXIT_MIN_TAKE_PROFIT_PCT} ({config.EXIT_MIN_TAKE_PROFIT_PCT*100:.0f}%)")
    print(f"\n  LONG Position:")
    print(f"    HIGH_STRONG_TREND: SL={config.EXIT_LONG_HIGH_STRONG_TREND_SL*100:.1f}%, TP={config.EXIT_LONG_HIGH_STRONG_TREND_TP*100:.1f}%")
    print(f"    HIGH_WEAK_TREND: SL={config.EXIT_LONG_HIGH_WEAK_TREND_SL*100:.1f}%, TP={config.EXIT_LONG_HIGH_WEAK_TREND_TP*100:.1f}%")
    print(f"    HIGH_RANGING: SL={config.EXIT_LONG_HIGH_RANGING_SL*100:.1f}%, TP={config.EXIT_LONG_HIGH_RANGING_TP*100:.1f}%")
    print(f"    MEDIUM_STRONG_TREND: SL={config.EXIT_LONG_MEDIUM_STRONG_TREND_SL*100:.1f}%, TP={config.EXIT_LONG_MEDIUM_STRONG_TREND_TP*100:.1f}%")
    print(f"    MEDIUM_WEAK_TREND: SL={config.EXIT_LONG_MEDIUM_WEAK_TREND_SL*100:.1f}%, TP={config.EXIT_LONG_MEDIUM_WEAK_TREND_TP*100:.1f}%")
    print(f"    MEDIUM_RANGING: SL={config.EXIT_LONG_MEDIUM_RANGING_SL*100:.1f}%, TP={config.EXIT_LONG_MEDIUM_RANGING_TP*100:.1f}%")
    print(f"    LOW_RANGING: SL={config.EXIT_LONG_LOW_RANGING_SL*100:.1f}%, TP={config.EXIT_LONG_LOW_RANGING_TP*100:.1f}%")
    print(f"    LOW_WEAK_TREND: SL={config.EXIT_LONG_LOW_WEAK_TREND_SL*100:.1f}%, TP={config.EXIT_LONG_LOW_WEAK_TREND_TP*100:.1f}%")
    print(f"    LOW_STRONG_TREND: SL={config.EXIT_LONG_LOW_STRONG_TREND_SL*100:.1f}%, TP={config.EXIT_LONG_LOW_STRONG_TREND_TP*100:.1f}%")
    print(f"    DEFAULT: SL={config.EXIT_LONG_DEFAULT_SL*100:.1f}%, TP={config.EXIT_LONG_DEFAULT_TP*100:.1f}%")
    print(f"\n  SHORT Position:")
    print(f"    HIGH_STRONG_TREND: SL={config.EXIT_SHORT_HIGH_STRONG_TREND_SL*100:.1f}%, TP={config.EXIT_SHORT_HIGH_STRONG_TREND_TP*100:.1f}%")
    print(f"    HIGH_WEAK_TREND: SL={config.EXIT_SHORT_HIGH_WEAK_TREND_SL*100:.1f}%, TP={config.EXIT_SHORT_HIGH_WEAK_TREND_TP*100:.1f}%")
    print(f"    HIGH_RANGING: SL={config.EXIT_SHORT_HIGH_RANGING_SL*100:.1f}%, TP={config.EXIT_SHORT_HIGH_RANGING_TP*100:.1f}%")
    print(f"    MEDIUM_STRONG_TREND: SL={config.EXIT_SHORT_MEDIUM_STRONG_TREND_SL*100:.1f}%, TP={config.EXIT_SHORT_MEDIUM_STRONG_TREND_TP*100:.1f}%")
    print(f"    MEDIUM_WEAK_TREND: SL={config.EXIT_SHORT_MEDIUM_WEAK_TREND_SL*100:.1f}%, TP={config.EXIT_SHORT_MEDIUM_WEAK_TREND_TP*100:.1f}%")
    print(f"    MEDIUM_RANGING: SL={config.EXIT_SHORT_MEDIUM_RANGING_SL*100:.1f}%, TP={config.EXIT_SHORT_MEDIUM_RANGING_TP*100:.1f}%")
    print(f"    LOW_RANGING: SL={config.EXIT_SHORT_LOW_RANGING_SL*100:.1f}%, TP={config.EXIT_SHORT_LOW_RANGING_TP*100:.1f}%")
    print(f"    LOW_WEAK_TREND: SL={config.EXIT_SHORT_LOW_WEAK_TREND_SL*100:.1f}%, TP={config.EXIT_SHORT_LOW_WEAK_TREND_TP*100:.1f}%")
    print(f"    LOW_STRONG_TREND: SL={config.EXIT_SHORT_LOW_STRONG_TREND_SL*100:.1f}%, TP={config.EXIT_SHORT_LOW_STRONG_TREND_TP*100:.1f}%")
    print(f"    DEFAULT: SL={config.EXIT_SHORT_DEFAULT_SL*100:.1f}%, TP={config.EXIT_SHORT_DEFAULT_TP*100:.1f}%")

    # Position sizing config
    print(f"\n[Position Sizing]")
    print(f"  POSITION_MIN_RISK_PCT: {config.POSITION_MIN_RISK_PCT} ({config.POSITION_MIN_RISK_PCT*100:.0f}%)")
    print(f"  POSITION_MAX_RISK_PCT: {config.POSITION_MAX_RISK_PCT} ({config.POSITION_MAX_RISK_PCT*100:.0f}%)")
    print(f"  POSITION_KELLY_FRACTION: {config.POSITION_KELLY_FRACTION}")
    print(f"  POSITION_MIN_POSITION_VALUE_USDT: ${config.POSITION_MIN_POSITION_VALUE_USDT:,.2f}")
    print(f"\n  Regime Multipliers:")
    print(f"    HIGH_VOLATILITY: {config.POSITION_HIGH_VOL_MULTIPLIER}")
    print(f"    MEDIUM_VOLATILITY: {config.POSITION_MEDIUM_VOL_MULTIPLIER}")
    print(f"    LOW_VOLATILITY: {config.POSITION_LOW_VOL_MULTIPLIER}")
    print(f"    STRONG_TREND: {config.POSITION_STRONG_TREND_MULTIPLIER}")
    print(f"    WEAK_TREND: {config.POSITION_WEAK_TREND_MULTIPLIER}")
    print(f"    RANGING: {config.POSITION_RANGING_MULTIPLIER}")

    # Integrity freeze: full effective-parameter dump (trailing, fill, OS/OB, RAP, etc.)
    try:
        from trading_bot.measurement_integrity import log_effective_integrity_params

        log_effective_integrity_params(config, also_print=True)
    except Exception as e:
        print(f"[WARN] integrity param log failed: {e}")

    # Trailing stop config
    print(f"\n[Trailing Stop]")
    print(f"  TRAILING_STOP_ENABLED: {getattr(config, 'TRAILING_STOP_ENABLED', False)}")
    print(f"  TRAILING_STOP_ACTIVATION_THRESHOLD_PCT: {config.TRAILING_STOP_ACTIVATION_THRESHOLD_PCT} ({config.TRAILING_STOP_ACTIVATION_THRESHOLD_PCT*100:.1f}%)")
    print(f"  TRAILING_STOP_TRAIL_DISTANCE_PCT: {config.TRAILING_STOP_TRAIL_DISTANCE_PCT} ({config.TRAILING_STOP_TRAIL_DISTANCE_PCT*100:.1f}%)")
    print(f"  TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT: {config.TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT} ({config.TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT*100:.1f}%)")
    print(f"  TRAILING_STOP_MIN_PROFIT_PCT: {config.TRAILING_STOP_MIN_PROFIT_PCT} ({config.TRAILING_STOP_MIN_PROFIT_PCT*100:.1f}%)")

    # Backtest realism config
    print(f"\n[Backtest Realism]")
    print(f"  BACKTEST_BASE_SLIPPAGE_PCT: {config.BACKTEST_BASE_SLIPPAGE_PCT} ({config.BACKTEST_BASE_SLIPPAGE_PCT*100:.2f}%)")
    print(f"  BACKTEST_FILL_MODE: {config.BACKTEST_FILL_MODE}")
    print(f"  CLOSED_BAR_SIGNALS_ONLY: {getattr(config, 'CLOSED_BAR_SIGNALS_ONLY', True)}")
    print(f"  BACKTEST_CHECK_PROTECTIVE_STOPS_PER_CANDLE: {config.BACKTEST_CHECK_PROTECTIVE_STOPS_PER_CANDLE}")
    print(f"  BACKTEST_EXIT_ON_OPPOSITE_SIGNAL: {config.BACKTEST_EXIT_ON_OPPOSITE_SIGNAL}")

    # Run backtest on specified days with specified interval
    # Uses BTCUSDT_1m.csv data file and resamples to specified interval
    print("\n" + "=" * 60)
    print(f"Running backtest on {days} days of BTCUSDT data ({interval} candles)...")
    print(f"Data source: BTCUSDT_1m.csv (resampled to {interval})")
    print(f"Data range: {days} days from end of data")
    print("=" * 60)

    effective_data_file = data_file
    if effective_data_file and "/" in effective_data_file:
        effective_data_file = effective_data_file.split("/")[-1]  # loader expects basename in historical/
    results = run_backtest(
        config=config,
        symbol="BTCUSDT",
        days=days,
        interval=interval,
        data_file=effective_data_file or "BTCUSDT_1m.csv",
        start_date=start_date,
        end_date=end_date,
    )

    print("\n" + "=" * 60)
    print("BACKTEST RESULTS")
    print("=" * 60)

    # Print summary statistics
    print(f"\nTotal Trades: {results['performance']['num_trades']}")
    print(f"Final Capital: ${results['performance']['final_capital']:,.2f}")
    print(f"Total Return: ${results['performance']['total_return']:,.2f}")
    print(f"Total Return %: {results['performance']['total_return_pct']:.2f}%")

    # Count exit reasons
    exit_reasons = [t['exit_reason'] for t in results['trades']]
    reasons = Counter(exit_reasons)

    print("\n" + "=" * 60)
    print("EXIT REASON BREAKDOWN")
    print("=" * 60)
    for reason, count in reasons.most_common():
        pct = (count / len(results['trades'])) * 100
        print(f"  {reason}: {count} ({pct:.1f}%)")

    # Calculate win/loss
    wins = [t for t in results['trades'] if t['pnl'] > 0]
    losses = [t for t in results['trades'] if t['pnl'] < 0]
    break_even = [t for t in results['trades'] if t['pnl'] == 0]

    print("\n" + "=" * 60)
    print("WIN/LOSS BREAKDOWN")
    print("=" * 60)
    print(f"  Winning Trades: {len(wins)} ({len(wins)/len(results['trades'])*100:.1f}%)")
    print(f"  Losing Trades: {len(losses)} ({len(losses)/len(results['trades'])*100:.1f}%)")
    print(f"  Break Even: {len(break_even)} ({len(break_even)/len(results['trades'])*100:.1f}%)")

    # Show PnL stats
    pnl_values = [t['pnl'] for t in results['trades']]
    print("\n" + "=" * 60)
    print("PnL STATISTICS")
    print("=" * 60)
    print(f"  Total PnL: ${sum(pnl_values):,.2f}")
    print(f"  Average PnL: ${sum(pnl_values)/len(pnl_values):,.2f}")
    print(f"  Max Win: ${max(pnl_values):,.2f}")
    print(f"  Max Loss: ${min(pnl_values):,.2f}")

    # Show trades with regime info
    num_trades_to_show = len(results['trades']) if show_all_trades else 5
    print("\n" + "=" * 60)
    print(f"FIRST {num_trades_to_show} TRADES" if show_all_trades else "FIRST 5 TRADES")
    print("=" * 60)
    for i, trade in enumerate(results['trades'][:num_trades_to_show]):
        print(f"\n  Trade {i+1}:")
        print(f"    Entry: ${trade['entry_price']:.2f}")
        print(f"    Exit: ${trade['exit_price']:.2f}")
        print(f"    PnL: ${trade['pnl']:.2f}")
        print(f"    Exit Reason: {trade['exit_reason']}")
        regime = trade.get('regime', {})
        # Prefer numeric HMM label if present (layer_hmm_label or hmm_regime_label) for clean canonical name
        hmm_label = trade.get('layer_hmm_label') or trade.get('hmm_regime_label')
        if hmm_label is not None and not (isinstance(hmm_label, float) and pd.isna(hmm_label)):
            try:
                display_regime = map_hmm_label_to_regime(hmm_label)
            except Exception:
                display_regime = str(hmm_label)
        elif isinstance(regime, dict):
            raw = regime.get('regime', 'unknown')
            display_regime = normalize_regime_key_for_sizing(raw)
        else:
            display_regime = normalize_regime_key_for_sizing(regime)
        if display_regime in ('nan', 'NaN', 'unknown') or str(display_regime).replace('.', '', 1).isdigit():
            display_regime = 'unknown'
        print(f"    Regime: {display_regime} (raw: {regime})")

    # === REGIME PERFORMANCE BREAKDOWN ===
    print("\n" + "=" * 60)
    print("REGIME PERFORMANCE BREAKDOWN")
    print("=" * 60)

    # Group trades by regime (always normalize to canonical 4-state names for clean reporting)
    # This fixes muddled output that mixed raw HMM numbers (1.0/2.0/3.0), legacy names (low_ranging),
    # and canonical names. See docs/backtester-invariants.md and lessons.md on canonical regimes.
    regime_stats = {}
    for trade in results['trades']:
        regime = trade.get('regime', {})
        # Prefer explicit HMM label if carried on the trade (from layer/rich at decision time)
        hmm_label = trade.get('layer_hmm_label') or trade.get('hmm_regime_label')
        if hmm_label is not None and not (isinstance(hmm_label, float) and pd.isna(hmm_label)):
            try:
                regime_key = map_hmm_label_to_regime(hmm_label)
            except Exception:
                regime_key = normalize_regime_key_for_sizing(regime)
        elif isinstance(regime, dict):
            raw = regime.get('regime', 'unknown')
            regime_key = normalize_regime_key_for_sizing(raw)
        else:
            regime_key = normalize_regime_key_for_sizing(regime)

        # Final cleanup for reporting: collapse numeric leftovers, NaN, etc. to 'unknown'
        if regime_key in ('nan', 'NaN', 'unknown') or regime_key.replace('.', '', 1).isdigit():
            regime_key = 'unknown'

        if regime_key not in regime_stats:
            regime_stats[regime_key] = {
                'trades': [],
                'wins': 0,
                'losses': 0,
                'total_pnl': 0.0,
            }

        pnl = trade['pnl']
        regime_stats[regime_key]['trades'].append(trade)
        regime_stats[regime_key]['total_pnl'] += pnl
        if pnl > 0:
            regime_stats[regime_key]['wins'] += 1
        elif pnl < 0:
            regime_stats[regime_key]['losses'] += 1

    # Print regime breakdown table
    if regime_stats:
        print(f"\n  {'Regime':<25} {'Trades':>8} {'Win Rate':>10} {'Total PnL':>12} {'Avg PnL':>10}")
        print(f"  {'-'*25} {'-'*8} {'-'*10} {'-'*12} {'-'*10}")

        for regime_key, stats in sorted(regime_stats.items(), key=lambda x: x[1]['total_pnl'], reverse=True):
            num_trades = len(stats['trades'])
            win_rate = (stats['wins'] / num_trades * 100) if num_trades > 0 else 0
            total_pnl = stats['total_pnl']
            avg_pnl = total_pnl / num_trades if num_trades > 0 else 0
            print(f"  {regime_key:<25} {num_trades:>8} {win_rate:>9.1f}% {total_pnl:>12.2f} {avg_pnl:>10.2f}")

        # Summary statistics
        print(f"\n  {'='*65}")
        total_trades = sum(len(s['trades']) for s in regime_stats.values())
        total_wins = sum(s['wins'] for s in regime_stats.values())
        total_losses = sum(s['losses'] for s in regime_stats.values())
        overall_win_rate = (total_wins / total_trades * 100) if total_trades > 0 else 0
        print(f"  OVERALL: {total_trades} trades, {overall_win_rate:.1f}% win rate, ${sum(s['total_pnl'] for s in regime_stats.values()):.2f} total PnL")
        print(f"  {'='*65}")
    else:
        print("\n  No trades to display")

    # === REPORT UNREALIZED POSITIONS ===
    print("\n" + "=" * 60)
    print("UNREALIZED POSITIONS (Open at End of Backtest)")
    print("=" * 60)

    unrealized = results.get('unrealized_positions', [])
    if unrealized:
        print(f"\n  {len(unrealized)} positions were open at the end of the backtest period")
        print(f"  These positions are NOT included in performance metrics to avoid skewing")
        print(f"\n  {'Position':<12} {'Side':<8} {'Entry':>12} {'Exit':>12} {'PnL':>12} {'Return':>10}")
        print(f"  {'-'*12} {'-'*8} {'-'*12} {'-'*12} {'-'*12} {'-'*10}")

        for pos in unrealized:
            side = pos.get('side', 'unknown').upper()
            entry = pos.get('entry_price', 0)
            exit_price = pos.get('exit_price', 0)
            pnl = pos.get('unrealized_pnl', 0)
            ret = pos.get('return_pct', 0) * 100
            print(f"  {side:<12} {side:<8} ${entry:>10,.2f} ${exit_price:>10,.2f} ${pnl:>10,.2f} {ret:>9.2f}%")

        print(f"\n  Note: These positions did not exit via SL/TP/trailing_stop/opposite_signal")
        print(f"  They are marked as 'unrealized' and NOT included in performance metrics")
        print(f"  This prevents skewed results from forced manual closes at period end")
    else:
        print("\n  All positions exited naturally during the backtest period")

    print("\n" + "=" * 60)
    print("BACKTEST COMPLETE")
    print("=" * 60)

    # Export trades to JSON log file
    print(f"\n{'=' * 60}")
    print("EXPORTING TRADE DATA")
    print("=" * 60)

    # Export to JSON (include SMC rejections when present for diagnostic runs)
    log_data = export_trades_to_json(
        trades=results['trades'],
        unrealized_positions=results.get('unrealized_positions', []),
        performance=results['performance'],
        log_file_path=log_file_path,
        smc_rejections=results.get('smc_rejections'),
        smc_rejection_summary=results.get('smc_rejection_summary'),
    )

    # Ensure the keys always exist in the final JSON when detailed export was active.
    # Ultimate fallback: pull from the side-channel the helper may have attached to the config.
    if 'smc_rejections' not in log_data or not log_data.get('smc_rejections'):
        side = getattr(config, '_smc_phase3_rejections', None) if 'config' in dir() else None
        log_data['smc_rejections'] = results.get('smc_rejections') or side or []
        log_data['smc_rejection_count'] = len(log_data['smc_rejections'])

    if 'smc_rejection_summary' not in log_data or log_data.get('smc_rejection_count', 0) == 0:
        log_data['smc_rejection_summary'] = results.get('smc_rejection_summary') or {
            'total_rejected': len(log_data.get('smc_rejections', [])),
            'by_stage': {'smc_confluence': 0, 'phase3_smc_filters': len(log_data.get('smc_rejections', []))},
            'by_reason': {},
        }
    print(f"\nJSON log file: {log_file_path}")
    print(f"  Total trades logged: {len(results['trades'])}")
    print(f"  Total PnL: ${log_data['summary']['total_pnl']:,.2f}")

    # Export to CSV if requested
    if export_csv:
        csv_file_path = os.path.join(log_dir, f"backtest_trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
        export_trades_to_csv(results['trades'], csv_file_path)
        print(f"\nCSV export: {csv_file_path}")
        print(f"  Total rows: {len(results['trades'])}")

    print("\n" + "=" * 60)
    print("BACKTEST COMPLETE")
    print("=" * 60)

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run backtest with configurable parameters")
    parser.add_argument(
        "--days",
        type=int,
        default=180,
        help="Number of days to backtest (default: 180)"
    )
    parser.add_argument(
        "--interval",
        type=str,
        default="15m",
        help="Candle interval (default: 15m)"
    )
    parser.add_argument(
        "--all-trades",
        action="store_true",
        help="Print all trades instead of just first 5"
    )
    parser.add_argument(
        "--log-file",
        type=str,
        default=None,
        help="Custom log file name (default: auto-generated timestamp)"
    )
    parser.add_argument(
        "--export-csv",
        action="store_true",
        help="Export trades to CSV file"
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to a custom config.yaml file (for experiments). If not provided, uses the default config.yaml."
    )
    parser.add_argument(
        "--start-date",
        type=str,
        default=None,
        help="Start date for historical backtest (YYYY-MM-DD). Use with --data-file for specific 2025/earlier windows."
    )
    parser.add_argument(
        "--end-date",
        type=str,
        default=None,
        help="End date for historical backtest (YYYY-MM-DD)."
    )
    parser.add_argument(
        "--data-file",
        type=str,
        default=None,
        help="Explicit data file for historical (e.g. data/historical/BTCUSDT_1m_2025.csv)."
    )

    args = parser.parse_args()

    run_180day_backtest(
        days=args.days,
        interval=args.interval,
        show_all_trades=args.all_trades,
        log_file=args.log_file,
        export_csv=args.export_csv,
        config_path=args.config,
        start_date=args.start_date,
        end_date=args.end_date,
        data_file=args.data_file,
    )
