"""
Configuration management for the trading bot.
Loads settings from config.yaml (with .env overrides via python-dotenv).
"""

import os
from dataclasses import dataclass
from typing import Optional, List

import yaml
from dotenv import load_dotenv

# Load .env file first (overrides config.yaml values)
load_dotenv()

from .logger import get_logger
logger = get_logger(__name__)


@dataclass
class StrategyConfig:
    """Configuration for a trading strategy."""
    # MA Crossover parameters
    short_period: int = 10
    long_period: int = 50
    min_crossover_pct: float = 0.05  # aligned with config.yaml
    timeframe: str = "1m"
    # Warm-up period: number of signals required before allowing trades
    warmup_signals: int = 0  # 0 = disabled, >0 = require this many signals before trading

    # RSI parameters
    rsi_period: int = 14
    oversold_level: float = 30.0
    overbought_level: float = 70.0

    # Stochastic Oscillator parameters
    k_period: int = 14
    d_period: int = 3
    stochastic_oversold_level: float = 20.0
    stochastic_overbought_level: float = 80.0

    # StochRSI parameters
    stochrsi_rsi_period: int = 14
    stochrsi_k_period: int = 9
    stochrsi_d_period: int = 3
    stochrsi_oversold_level: float = 20.0
    stochrsi_overbought_level: float = 80.0

    # MACD parameters
    macd_fast_period: int = 12
    macd_slow_period: int = 26
    macd_signal_period: int = 9

    # Bollinger Bands parameters
    bb_period: int = 20
    bb_std_dev: float = 2.0

    # Retracement parameters
    retracement_lookback: int = 20
    retracement_levels: List[float] = None  # Defaults to [0.382, 0.5, 0.618]
    retracement_tolerance_pct: float = 0.5
    retracement_min_swing_pct: float = 2.0

    # Philosophy Shift advisory layer (confirmation gate conversion; default OFF for BASELINE-003 execution)
    # When True, StateNativeCore/Ranging confirmation hard gates become continuous
    # 0.6-1.4 multipliers (via get_confirmation_multiplier) into base_conf.
    # Zero behavior change when False (bit-identical hard logic + returns).
    use_advisory_confirmation: bool = True


    # Take Profit parameters
    take_profit_pct: float = 10.0

    # Watchlist
    watchlist: List[str] = None

    def __post_init__(self):
        if self.watchlist is None:
            self.watchlist = []
        if self.retracement_levels is None:
            self.retracement_levels = [0.382, 0.5, 0.618]
        self.validate()

    def validate(self) -> bool:
        """Validate strategy configuration with graceful None handling."""
        def check_positive(val, name):
            if val is None:
                raise ValueError(f"{name} is required")
            if not isinstance(val, (int, float)):
                raise ValueError(f"{name} must be numeric, got: {type(val).__name__}")
            if val <= 0:
                raise ValueError(f"{name} must be positive, got: {val}")

        def check_non_negative(val, name):
            if val is None:
                raise ValueError(f"{name} is required")
            if not isinstance(val, (int, float)):
                raise ValueError(f"{name} must be numeric, got: {type(val).__name__}")
            if val < 0:
                raise ValueError(f"{name} must be non-negative, got: {val}")

        def check_range(val, name, min_val, max_val):
            if val is None:
                raise ValueError(f"{name} is required")
            if not isinstance(val, (int, float)):
                raise ValueError(f"{name} must be numeric, got: {type(val).__name__}")
            if val < min_val or val > max_val:
                raise ValueError(f"{name} must be in range [{min_val}, {max_val}], got: {val}")

        def check_order(val1, name1, val2, name2):
            if val1 is None or val2 is None:
                raise ValueError(f"{name1} and {name2} are required")
            if val1 >= val2:
                raise ValueError(f"{name1} ({val1}) must be less than {name2} ({val2})")

        # MA crossover parameters
        check_positive(self.short_period, "short_period")
        check_positive(self.long_period, "long_period")
        check_order(self.short_period, "short_period", self.long_period, "long_period")
        check_non_negative(self.min_crossover_pct, "min_crossover_pct")

        # RSI parameters
        check_positive(self.rsi_period, "rsi_period")
        check_order(self.oversold_level, "oversold_level", self.overbought_level, "overbought_level")
        check_range(self.oversold_level, "oversold_level", 0, 100)
        check_range(self.overbought_level, "overbought_level", 0, 100)

        # Stochastic parameters
        check_positive(self.k_period, "k_period")
        check_positive(self.d_period, "d_period")
        check_order(self.stochastic_oversold_level, "stochastic_oversold_level",
                    self.stochastic_overbought_level, "stochastic_overbought_level")

        # StochRSI parameters
        check_positive(self.stochrsi_rsi_period, "stochrsi_rsi_period")
        check_positive(self.stochrsi_k_period, "stochrsi_k_period")
        check_positive(self.stochrsi_d_period, "stochrsi_d_period")

        # MACD parameters
        check_positive(self.macd_fast_period, "macd_fast_period")
        check_positive(self.macd_slow_period, "macd_slow_period")
        check_positive(self.macd_signal_period, "macd_signal_period")

        # Retracement parameters
        check_positive(self.retracement_lookback, "retracement_lookback")
        check_non_negative(self.retracement_tolerance_pct, "retracement_tolerance_pct")
        check_non_negative(self.retracement_min_swing_pct, "retracement_min_swing_pct")
        if self.retracement_levels:
            for level in self.retracement_levels:
                check_range(level, "retracement_level", 0.0, 1.0)

        return True


class Config:
    """Central configuration class for the trading bot."""

    def __init__(self, config_path: str = 'config.yaml'):
        """
        Initialize Config by loading from YAML file with .env overrides.

        Args:
            config_path: Path to config.yaml file
        """
        self.config_path = config_path
        self._load_yaml_config()

    def _load_yaml_config(self) -> None:
        """Load configuration from YAML file."""
        with open(self.config_path, 'r') as f:
            yaml_config = yaml.safe_load(f)

        # Load from YAML file
        self._set_from_yaml(yaml_config)

    def _set_from_yaml(self, yaml_config: dict) -> None:
        """Set configuration values from YAML dict."""
        self._yaml_config = yaml_config
        # Exchange configuration
        self.MODE = yaml_config.get('mode', 'paper')  # test | paper | live
        # EXCHANGE_TYPE: mock | binance (ccxt-based)
        self.EXCHANGE_TYPE = yaml_config.get('exchange_type', 'mock')
        self.USE_MOCK_CONNECTOR = yaml_config.get('use_mock_connector', True)
        self.USE_PUBLIC_ONLY = yaml_config.get('use_public_only', True)
        self.USE_TESTNET = yaml_config.get('use_testnet', False)
        self.ENABLE_LIVE_EXECUTION_MODEL = yaml_config.get(
            'enable_live_execution_model', False
        )
        self.EXECUTION_DRY_RUN = yaml_config.get('execution_dry_run', False)
        # Live soak: default TTL 0 (always fetch fresh). Backtests/dev may set >0.
        _ohlcv_ttl = yaml_config.get('ohlcv_cache_ttl_seconds')
        if _ohlcv_ttl is None:
            _ohlcv_ttl = 0 if (
                self.ENABLE_LIVE_EXECUTION_MODEL or self.EXCHANGE_TYPE == 'binance'
            ) else 300
        self.OHLCV_CACHE_TTL_SECONDS = max(0.0, float(_ohlcv_ttl))
        self.OHLCV_FETCH_TIMEOUT_SECONDS = max(
            5.0, float(yaml_config.get('ohlcv_fetch_timeout_seconds', 30))
        )
        self.ENABLE_REGIME_SELECTOR = yaml_config.get('enable_regime_selector', False)
        self.STRATEGY_PRESET = yaml_config.get('strategy_preset')
        self.USE_WEBSOCKET = yaml_config.get('use_websocket', False)
        self.BINANCE_API_KEY = yaml_config.get('binance_api_key')
        self.INITIAL_BALANCE = yaml_config.get('initial_balance', 10000)
        self.FEE_RATE = yaml_config.get('fee_rate', 0.0006)
        self.BINANCE_SECRET_KEY = yaml_config.get('binance_secret_key')
        self.BINANCE_TESTNET_API_KEY = yaml_config.get('binance_testnet_api_key')
        self.BINANCE_TESTNET_API_SECRET = yaml_config.get('binance_testnet_api_secret')

        # Risk management
        self.MAX_TOTAL_EXPOSURE = yaml_config.get('max_total_exposure', 50000)
        self.BALANCE = yaml_config.get('balance', 10000)
        self.RISK_PERCENTAGE = yaml_config.get('risk_percentage', 1.0)
        self.MAX_POSITION_VALUE_USDT = yaml_config.get('max_position_value_usdt', 5000.0)
        self.MAX_CONCURRENT_POSITIONS = yaml_config.get('max_concurrent_positions', 10)
        self.VOLATILITY_THRESHOLD = yaml_config.get('volatility_threshold', 0.015)
        self.MAX_DRAWDOWN_PCT = yaml_config.get('max_drawdown_pct', 20.0)

        # Strategy parameters - use StrategyConfig field names directly
        self.SHORT_PERIOD = yaml_config.get('short_period', 10)
        self.LONG_PERIOD = yaml_config.get('long_period', 50)
        self.MIN_CROSSOVER_PCT = yaml_config.get('min_crossover_pct', 0.2)

        # RSI parameters
        self.RSI_PERIOD = yaml_config.get('rsi_period', 14)
        self.RSI_OVERSOLD = yaml_config.get('oversold_level', 30)
        self.RSI_OVERBOUGHT = yaml_config.get('overbought_level', 70)

        # Stochastic parameters
        self.STOCH_K_PERIOD = yaml_config.get('k_period', 14)
        self.STOCH_D_PERIOD = yaml_config.get('d_period', 3)
        self.STOCH_OVERSOLD = yaml_config.get('stochastic_oversold_level', 20)
        self.STOCH_OVERBOUGHT = yaml_config.get('stochastic_overbought_level', 80)

        # StochRSI parameters
        self.STOCHRSI_RSI_PERIOD = yaml_config.get('stochrsi_rsi_period', 14)
        self.STOCHRSI_K_PERIOD = yaml_config.get('stochrsi_k_period', 9)
        self.STOCHRSI_D_PERIOD = yaml_config.get('stochrsi_d_period', 3)
        self.STOCHRSI_OVERSOLD = yaml_config.get('stochrsi_oversold_level', 20)
        self.STOCHRSI_OVERBOUGHT = yaml_config.get('stochrsi_overbought_level', 80)

        # MACD parameters
        self.MACD_FAST_PERIOD = yaml_config.get('macd_fast_period', 12)
        self.MACD_SLOW_PERIOD = yaml_config.get('macd_slow_period', 26)
        self.MACD_SIGNAL_PERIOD = yaml_config.get('macd_signal_period', 9)

        # Take Profit parameters
        self.TAKE_PROFIT_PCT = yaml_config.get('take_profit_pct', 10.0)
        self.MIN_SL_PCT = yaml_config.get('min_sl_pct', 5.0)
        self.MIN_TP_PCT = yaml_config.get('min_tp_pct', 2.0)

        # Watchlist symbols
        if 'watchlist' in yaml_config and yaml_config['watchlist']:
            self.WATCHLIST = yaml_config['watchlist']
        else:
            self.WATCHLIST = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT']

        # Default timeframe (can be overridden by mode-specific logic)
        self.TIMEFRAME = yaml_config.get('timeframe', '1m')

        # Backtest settings
        self.BACKTEST_START_DAYS_AGO = yaml_config.get('backtest_start_days_ago', 30)
        self.BACKTEST_INTERVAL = yaml_config.get('backtest_interval', '1h')

        # Backtest realism and observability settings
        self.EXIT_ON_OPPOSITE_SIGNAL = yaml_config.get('exit_on_opposite_signal', True)
        self.USE_REGIME_ADAPTATION = yaml_config.get('use_regime_adaptation', True)
        self.SLIPPAGE_BASIS_PCT = yaml_config.get('slippage_basis_pct', 0.08)  # Default 0.08%
        self.SLIPPAGE_HIGH_VOL_MULTIPLIER = yaml_config.get('slippage_high_vol_multiplier', 1.5)  # 1.5x in high vol
        self.SLIPPAGE_EXTREME_VOL_MULTIPLIER = yaml_config.get('slippage_extreme_vol_multiplier', 2.0)  # 2x in extreme vol
        self.CHECK_PROTECTIVE_STOPS_PER_CANDLE = yaml_config.get('check_protective_stops_per_candle', True)
        # Live-parity: SL/TP exits from check_exits_for_signal run before new entries every signal.
        self.EXECUTE_EXITS_BEFORE_ENTRY = yaml_config.get('execute_exits_before_entry', True)
        self.ENABLE_BEFORE_AFTER_COMPARISON = yaml_config.get('enable_before_after_comparison', False)  # default flipped during frequency campaign for speed; revert after closeout

        # Detailed export for research / entry-quality diagnostics (gated)
        self.BACKTEST_DETAILED_EXPORT = yaml_config.get('backtest_detailed_export', False)

        # Phase 0 Paper/Live Integration: Rich observability + shadow mode
        # When enabled, the paper path produces structured artifacts usable by
        # the project's analysis skills (/analyze-export, etc.). Safe by default.
        self.ENABLE_RICH_OBSERVABILITY = yaml_config.get('enable_rich_observability', False)

        # Shadow mode (MVP spike approved 2026-05-29 after plan mode review).
        # Runs advanced validated logic (HMM regime + entry context + filters from
        # execution_helpers / regime_hmm) in parallel on the same data feed, read-only.
        # Feeds richer events to the observability hook for side-by-side diagnosis.
        # Default: False. Zero impact on real order flow / risk when disabled.
        self.ENABLE_SHADOW_MODE = yaml_config.get('enable_shadow_mode', False)

        # Paper/live execution parity: Kelly sizing, regime SL/TP, filters, anti-mart (default off).
        self.ENABLE_EXECUTION_HELPERS_PARITY = yaml_config.get(
            'enable_execution_helpers_parity', False
        )
        self.HARNESS_POLL_REGIMES = yaml_config.get('harness_poll_regimes')
        # Route ExecutionEngine through harness helpers (check_exits_for_signal + create_new_position_from_signal).
        self.USE_HARNESS_EXECUTION_PATH = yaml_config.get(
            'use_harness_execution_path', False
        )
        self.MICRO_CONFIRMATION = yaml_config.get('micro_confirmation') or {}
        self.LIVE_ENTRY_GUARDS = yaml_config.get('live_entry_guards') or {}
        self.ENTRY_ANTI_CHASE = yaml_config.get('entry_anti_chase') or {}
        self.GRC_RESEARCH = yaml_config.get('grc_research') or {}
        # TP may not sit above last N completed daily highest closes (hybrid clamp/block).
        self.STRUCTURE_TP = yaml_config.get('structure_tp') or {}
        # Live/paper entry policy: when false, short signals may still be generated/logged
        # but will not open new short positions (default true for backtest parity).
        self.ALLOW_SHORT_TRADING = yaml_config.get('allow_short_trading', True)
        self.ENABLE_BACKTESTER_PARITY_MODE = yaml_config.get(
            'enable_backtester_parity_mode', False
        )
        self.SIGNAL_FILTERING = yaml_config.get('signal_filtering', {})
        self.ANTI_MARTINGALE_LITE = yaml_config.get('anti_martingale_lite', {'enabled': False})

        # Paper-only diagnostic experiments (post-Batch 2 transition, 2026-05-29)
        # These are strictly for paper mode and have zero effect when disabled.
        self.PAPER_SHADOW_EXIT_DIAGNOSTICS = yaml_config.get('paper_shadow_exit_diagnostics', False)
        self.PAPER_SHADOW_CONVICTION_FILTER = yaml_config.get('paper_shadow_conviction_filter', False)
        self.PAPER_SHADOW_CONVICTION_THRESHOLD = yaml_config.get('paper_shadow_conviction_threshold', 0.45)

        # Regime-specific strategy blacklist (entry-quality pivot, minimal impact)
        self.REGIME_STRATEGY_BLACKLIST = yaml_config.get('regime_strategy_blacklist', {})

        # Regime × side blacklist (micro entry research playbook lever)
        self.REGIME_SIDE_BLACKLIST = yaml_config.get('regime_side_blacklist', {})

        # Experiment control: whether to apply the hard regime strategy blacklist.
        # For the Hybrid Intelligence Layer excursion, we often want this false
        # so the legacy core can generate natural volume, then let the intelligence
        # layer make softer decisions.
        self.APPLY_HARD_REGIME_BLACKLISTS = yaml_config.get('apply_hard_regime_blacklists', True)

        # Regime strategy blacklist softening is not enabled in production (see experiments May 2026).
        # Hard blacklist (above) is the recommended setting.
        self.REGIME_STRATEGY_CONFIDENCE_PENALTY = yaml_config.get('regime_strategy_confidence_penalty', {})

        # Regime performance tracking settings
        self.ENABLE_REGIME_PERFORMANCE_TRACKING = yaml_config.get('enable_regime_performance_tracking', True)
        self.REGIME_PERFORMANCE_MIN_TRADES = yaml_config.get('regime_performance_min_trades', 10)
        self.OPTIMIZE_STRATEGY_WEIGHTS = yaml_config.get('optimize_strategy_weights', True)

        # Trading intervals
        self.MARKET_DATA_INTERVAL = yaml_config.get('market_data_interval', 60)
        self.STRATEGY_SIGNAL_INTERVAL = yaml_config.get('strategy_signal_interval', 10)
        self.SIGNAL_COOLDOWN_MINUTES = yaml_config.get('signal_cooldown_minutes', 30)

        # Regime detection thresholds (annualized volatility/trend strength)
        self.REGIME_VOLATILITY_LOW = yaml_config.get('regime_volatility_low', 0.20)
        self.REGIME_VOLATILITY_HIGH = yaml_config.get('regime_volatility_high', 0.40)
        self.REGIME_TREND_RANGING = yaml_config.get('regime_trend_ranging', 0.05)
        self.REGIME_TREND_MODERATE = yaml_config.get('regime_trend_moderate', 0.10)
        self.REGIME_TREND_STRONG = yaml_config.get('regime_trend_strong', 0.20)

        # Rolling window for regime detection
        self.REGIME_ROLLING_WINDOW = yaml_config.get('regime_detection', {}).get('rolling_window', 300)

        # Live HMM regime service (canonical 4-state labels; default off)
        self.ENABLE_LIVE_HMM_REGIME = yaml_config.get('enable_live_hmm_regime', False)
        self.LIVE_HMM_REFRESH_BARS = yaml_config.get('live_hmm_refresh_bars', 8000)
        self.LIVE_HMM_STABILITY_BARS = yaml_config.get('live_hmm_stability_bars', 1)
        self.LIVE_HMM_CIRCUIT_FAILURE_THRESHOLD = yaml_config.get(
            'live_hmm_circuit_failure_threshold', 5
        )
        self.LIVE_HMM_CIRCUIT_COOLDOWN_SEC = yaml_config.get(
            'live_hmm_circuit_cooldown_sec', 300
        )
        self.HMM_MODEL_PATH = yaml_config.get('hmm_model_path', 'models/hmm_regime_model.pkl')
        self.HMM_SCALER_PATH = yaml_config.get('hmm_scaler_path', 'models/hmm_regime_scaler.pkl')

        # Confidence thresholds per regime (minimum signal confidence to trade)
        # Use signal_filtering.confidence_thresholds section (matches config.yaml structure)
        self.REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('trending_high_vol', 0.35)
        self.REGIME_CONFIDENCE_HIGH_VOL_RANGING = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('high_ranging', 0.35)
        self.REGIME_CONFIDENCE_LOW_VOL = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('low_ranging', 0.35)
        self.REGIME_CONFIDENCE_MEAN_REVERTING = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('high_weak_trend', 0.35)

        # Regime-aware confidence thresholds from config.yaml signal_filtering.confidence_thresholds section
        self.REGIME_CONFIDENCE_TRENDING_HIGH_VOL = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('trending_high_vol', 0.35)
        self.REGIME_CONFIDENCE_HIGH_VOL_RANGING_ALT = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('high_ranging', 0.35)
        self.REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('high_weak_trend', 0.35)
        _conf = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {})
        self.REGIME_CONFIDENCE_LOW_VOL_RANGING = _conf.get(
            'low_ranging', _conf.get('low_vol_ranging', 0.35)
        )
        self.REGIME_CONFIDENCE_DEFAULT = yaml_config.get('signal_filtering', {}).get('confidence_thresholds', {}).get('default', 0.35)

        # Regime-aware cooldowns (from config.yaml regime_cooldowns section)
        self.REGIME_COOLDOWN_HIGH_VOL_STRONG_TREND = yaml_config.get('regime_cooldowns', {}).get('high_vol_strong_trend', 15)
        self.REGIME_COOLDOWN_HIGH_VOL_RANGING = yaml_config.get('regime_cooldowns', {}).get('high_vol_ranging', 45)
        self.REGIME_COOLDOWN_HIGH_VOL_WEAK_TREND = yaml_config.get('regime_cooldowns', {}).get('high_vol_weak_trend', 30)
        self.REGIME_COOLDOWN_LOW_VOL_RANGING = yaml_config.get('regime_cooldowns', {}).get('low_vol_ranging', 60)
        self.REGIME_COOLDOWN_MEDIUM_RANGING = yaml_config.get('regime_cooldowns', {}).get('medium_ranging', 15)
        self.REGIME_COOLDOWN_DEFAULT = yaml_config.get('regime_cooldowns', {}).get('default', 15)

        # Regime-aware cooldowns from config.yaml signal_filtering.cooldowns section
        self.REGIME_COOLDOWN_TRENDING_HIGH_VOL = yaml_config.get('signal_filtering', {}).get('cooldowns', {}).get('trending_high_vol', 15)
        self.REGIME_COOLDOWN_HIGH_VOL_RANGING_ALT = yaml_config.get('signal_filtering', {}).get('cooldowns', {}).get('high_ranging', 45)
        self.REGIME_COOLDOWN_HIGH_VOL_WEAK_TREND_ALT = yaml_config.get('signal_filtering', {}).get('cooldowns', {}).get('high_weak_trend', 30)
        self.REGIME_COOLDOWN_LOW_VOL_RANGING_ALT = yaml_config.get('signal_filtering', {}).get('cooldowns', {}).get('low_ranging', 60)
        self.REGIME_COOLDOWN_DEFAULT_ALT = yaml_config.get('signal_filtering', {}).get('cooldowns', {}).get('default', 30)

         # SMC proxy filters (Phase 3) — Production recommended defensive defaults
        self.SMC_FILTERS = yaml_config.get('smc_filters', {
            'enabled': True,
            'liquidity_sweep_filter': True,      # Production: keep enabled
            'market_structure_filter': True,     # Production: keep enabled
            'order_block_filter': False,
        })

        # Short bias for prolonged bear HMM states (Phase 2)
        self.SHORT_BIAS = yaml_config.get('short_bias', {'enabled': False})

        # DCA Ladder configuration (Phase 1 bear market strategy)
        self.DCA_LADDER = yaml_config.get('dca_ladder', {'enabled': False})

        # Safety Rails configuration (Phase 4 bear market strategy)
        self.SAFETY_RAILS = yaml_config.get('safety_rails', {'enabled': False})

        # ATR trailing stops configuration
        self.ATR_TRAILING = yaml_config.get('ATR_TRAILING', {'enabled': False})

        # ATR-based dynamic exits configuration
        self.ATR_EXITS = yaml_config.get('atr_exits', {'enabled': False})
        exit_config = yaml_config.get('exit_strategy', {})
        self.EXIT_LONG_CONFIG = exit_config.get('long', {})
        self.EXIT_SHORT_CONFIG = exit_config.get('short', {})

        # Long position SL/TP
        long = self.EXIT_LONG_CONFIG
        self.EXIT_LONG_HIGH_STRONG_TREND_SL = long.get('high_strong_trend', {}).get('stop_loss_pct', 0.025)
        self.EXIT_LONG_HIGH_STRONG_TREND_TP = long.get('high_strong_trend', {}).get('take_profit_pct', 0.08)
        self.EXIT_LONG_HIGH_WEAK_TREND_SL = long.get('high_weak_trend', {}).get('stop_loss_pct', 0.035)
        self.EXIT_LONG_HIGH_WEAK_TREND_TP = long.get('high_weak_trend', {}).get('take_profit_pct', 0.07)
        self.EXIT_LONG_HIGH_RANGING_SL = long.get('high_ranging', {}).get('stop_loss_pct', 0.03)
        self.EXIT_LONG_HIGH_RANGING_TP = long.get('high_ranging', {}).get('take_profit_pct', 0.06)
        self.EXIT_LONG_MEDIUM_STRONG_TREND_SL = long.get('medium_strong_trend', {}).get('stop_loss_pct', 0.02)
        self.EXIT_LONG_MEDIUM_STRONG_TREND_TP = long.get('medium_strong_trend', {}).get('take_profit_pct', 0.1083)
        self.EXIT_LONG_MEDIUM_WEAK_TREND_SL = long.get('medium_weak_trend', {}).get('stop_loss_pct', 0.025)
        self.EXIT_LONG_MEDIUM_WEAK_TREND_TP = long.get('medium_weak_trend', {}).get('take_profit_pct', 0.06)
        self.EXIT_LONG_MEDIUM_RANGING_SL = long.get('medium_ranging', {}).get('stop_loss_pct', 0.02)
        self.EXIT_LONG_MEDIUM_RANGING_TP = long.get('medium_ranging', {}).get('take_profit_pct', 0.04)
        self.EXIT_LONG_LOW_RANGING_SL = long.get('low_ranging', {}).get('stop_loss_pct', 0.1500)  # H1 2026-05-27: synced to widened bear_chop (was 0.12)
        self.EXIT_LONG_LOW_RANGING_TP = long.get('low_ranging', {}).get('take_profit_pct', 0.2000)  # H1: synced to widened bear_chop (was 0.18)
        self.EXIT_LONG_LOW_WEAK_TREND_SL = long.get('low_weak_trend', {}).get('stop_loss_pct', 0.03)
        self.EXIT_LONG_LOW_WEAK_TREND_TP = long.get('low_weak_trend', {}).get('take_profit_pct', 0.06)
        self.EXIT_LONG_LOW_STRONG_TREND_SL = long.get('low_strong_trend', {}).get('stop_loss_pct', 0.025)
        self.EXIT_LONG_LOW_STRONG_TREND_TP = long.get('low_strong_trend', {}).get('take_profit_pct', 0.08)
        self.EXIT_LONG_MEAN_REVERTING_SL = long.get('mean_reverting', {}).get('stop_loss_pct', 0.0469)
        self.EXIT_LONG_MEAN_REVERTING_TP = long.get('mean_reverting', {}).get('take_profit_pct', 0.0632)
        self.EXIT_LONG_DEFAULT_SL = long.get('default', {}).get('stop_loss_pct', 0.025)
        self.EXIT_LONG_DEFAULT_TP = long.get('default', {}).get('take_profit_pct', 0.05)

        # Short position SL/TP
        short = self.EXIT_SHORT_CONFIG
        self.EXIT_SHORT_HIGH_STRONG_TREND_SL = short.get('high_strong_trend', {}).get('stop_loss_pct', 0.025)
        self.EXIT_SHORT_HIGH_STRONG_TREND_TP = short.get('high_strong_trend', {}).get('take_profit_pct', 0.08)
        self.EXIT_SHORT_HIGH_WEAK_TREND_SL = short.get('high_weak_trend', {}).get('stop_loss_pct', 0.035)
        self.EXIT_SHORT_HIGH_WEAK_TREND_TP = short.get('high_weak_trend', {}).get('take_profit_pct', 0.07)
        self.EXIT_SHORT_HIGH_RANGING_SL = short.get('high_ranging', {}).get('stop_loss_pct', 0.03)
        self.EXIT_SHORT_HIGH_RANGING_TP = short.get('high_ranging', {}).get('take_profit_pct', 0.06)
        self.EXIT_SHORT_MEDIUM_STRONG_TREND_SL = short.get('medium_strong_trend', {}).get('stop_loss_pct', 0.02)
        self.EXIT_SHORT_MEDIUM_STRONG_TREND_TP = short.get('medium_strong_trend', {}).get('take_profit_pct', 0.1083)
        self.EXIT_SHORT_MEDIUM_WEAK_TREND_SL = short.get('medium_weak_trend', {}).get('stop_loss_pct', 0.025)
        self.EXIT_SHORT_MEDIUM_WEAK_TREND_TP = short.get('medium_weak_trend', {}).get('take_profit_pct', 0.06)
        self.EXIT_SHORT_MEDIUM_RANGING_SL = short.get('medium_ranging', {}).get('stop_loss_pct', 0.02)
        self.EXIT_SHORT_MEDIUM_RANGING_TP = short.get('medium_ranging', {}).get('take_profit_pct', 0.04)
        self.EXIT_SHORT_LOW_RANGING_SL = short.get('low_ranging', {}).get('stop_loss_pct', 0.1500)  # H1 2026-05-27: synced to widened bear_chop (was 0.12)
        self.EXIT_SHORT_LOW_RANGING_TP = short.get('low_ranging', {}).get('take_profit_pct', 0.2000)  # H1: synced to widened bear_chop (was 0.18)
        self.EXIT_SHORT_LOW_WEAK_TREND_SL = short.get('low_weak_trend', {}).get('stop_loss_pct', 0.03)
        self.EXIT_SHORT_LOW_WEAK_TREND_TP = short.get('low_weak_trend', {}).get('take_profit_pct', 0.06)
        self.EXIT_SHORT_LOW_STRONG_TREND_SL = short.get('low_strong_trend', {}).get('stop_loss_pct', 0.025)
        self.EXIT_SHORT_LOW_STRONG_TREND_TP = short.get('low_strong_trend', {}).get('take_profit_pct', 0.08)
        self.EXIT_SHORT_MEAN_REVERTING_SL = short.get('mean_reverting', {}).get('stop_loss_pct', 0.0469)
        self.EXIT_SHORT_MEAN_REVERTING_TP = short.get('mean_reverting', {}).get('take_profit_pct', 0.0632)
        self.EXIT_SHORT_DEFAULT_SL = short.get('default', {}).get('stop_loss_pct', 0.025)
        self.EXIT_SHORT_DEFAULT_TP = short.get('default', {}).get('take_profit_pct', 0.05)

        # Exit strategy minimums and volatility multipliers
        self.EXIT_MIN_STOP_LOSS_PCT = exit_config.get('min_stop_loss_pct', 0.01)
        self.EXIT_MIN_TAKE_PROFIT_PCT = exit_config.get('min_take_profit_pct', 0.02)

        vol_mult = exit_config.get('volatility_multiplier', {})
        self.EXIT_VOLATILITY_MULTIPLIER_HIGH = vol_mult.get('high', 1.2)
        self.EXIT_VOLATILITY_MULTIPLIER_MEDIUM = vol_mult.get('medium', 1.0)
        self.EXIT_VOLATILITY_MULTIPLIER_LOW = vol_mult.get('low', 0.8)

        # Position sizing - regime multipliers
        pos_sizing = yaml_config.get('position_sizing', {})
        self.POSITION_REGIME_MULTIPLIERS = pos_sizing.get('regime_multipliers', {})
        self.POSITION_HIGH_VOL_MULTIPLIER = self.POSITION_REGIME_MULTIPLIERS.get('high_volatility', 0.70)
        self.POSITION_MEDIUM_VOL_MULTIPLIER = self.POSITION_REGIME_MULTIPLIERS.get('medium_volatility', 0.90)
        self.POSITION_LOW_VOL_MULTIPLIER = self.POSITION_REGIME_MULTIPLIERS.get('low_volatility', 1.0)
        self.POSITION_STRONG_TREND_MULTIPLIER = self.POSITION_REGIME_MULTIPLIERS.get('strong_trend', 1.20)
        self.POSITION_WEAK_TREND_MULTIPLIER = self.POSITION_REGIME_MULTIPLIERS.get('weak_trend', 1.05)
        self.POSITION_RANGING_MULTIPLIER = self.POSITION_REGIME_MULTIPLIERS.get('ranging', 1.0)

        # Position sizing risk parameters
        self.POSITION_MIN_RISK_PCT = pos_sizing.get('min_risk_pct', 0.01)
        self.POSITION_MAX_RISK_PCT = pos_sizing.get('max_risk_pct', 0.03)
        self.POSITION_KELLY_FRACTION = pos_sizing.get('kelly_fraction', 0.25)
        self.POSITION_MAX_KELLY_FRACTION = pos_sizing.get('max_kelly_fraction', 0.50)
        self.POSITION_MIN_POSITION_VALUE_USDT = pos_sizing.get('min_position_value_usdt', 5.0)

        # Kelly position sizing configuration
        kelly_config = yaml_config.get('kelly_position_sizing', {})
        self.KELLY_FRACTION = kelly_config.get('kelly_fraction', 0.25)
        self.KELLY_MIN_WIN_RATE = kelly_config.get('min_win_rate', 0.45)
        self.KELLY_MIN_SHARPE_RATIO = kelly_config.get('min_sharpe_ratio', 0.5)
        self.KELLY_MIN_POSITION_PCT = kelly_config.get('min_position_pct', 0.01)
        self.KELLY_MAX_POSITION_PCT = kelly_config.get('max_position_pct', 0.20)
        self.KELLY_REGIME_MULTIPLIERS = kelly_config.get('regime_risk_multipliers', {
            'low_ranging': 1.0,
            'medium_ranging': 1.0,
            'high_ranging': 0.8,
            'strong_trend': 0.9,
            'mean_reverting': 1.0,
            'high_volatility': 0.6
        })

        # Trailing stop configuration
        # Integrity freeze (2026-07): default OFF unless explicitly enabled in YAML.
        # Missing key must never silently enable trailing (Wave 1 / A2 / Jul 7–8 incident).
        trailing_stop_config = yaml_config.get('trailing_stop', {})
        self.TRAILING_STOP_ENABLED = trailing_stop_config.get('enabled', False)
        self.TRAILING_STOP_ACTIVATION_THRESHOLD_PCT = trailing_stop_config.get('activation_threshold_pct', 0.01)
        self.TRAILING_STOP_TRAIL_DISTANCE_PCT = trailing_stop_config.get('trail_distance_pct', 0.02)
        self.TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT = trailing_stop_config.get('max_trail_distance_pct', 0.05)
        self.TRAILING_STOP_MIN_PROFIT_PCT = trailing_stop_config.get('min_profit_pct', 0.02)

        # Regime-aware trailing stop adjustments
        trailing_regime_adj = trailing_stop_config.get('regime_adjustments', {})
        # Use correct regime keys from config.yaml: high_strong_trend, high_weak_trend, high_ranging, etc.
        self.trailing_stop_high_vol_activation = trailing_regime_adj.get('high_weak_trend', {}).get('activation_threshold_pct', 0.02)
        self.trailing_stop_high_vol_trail = trailing_regime_adj.get('high_weak_trend', {}).get('trail_distance_pct', 0.03)
        self.trailing_stop_strong_trend_activation = trailing_regime_adj.get('high_strong_trend', {}).get('activation_threshold_pct', 0.01)
        self.trailing_stop_strong_trend_trail = trailing_regime_adj.get('high_strong_trend', {}).get('trail_distance_pct', 0.015)
        self.trailing_stop_ranging_activation = trailing_regime_adj.get('high_ranging', {}).get('activation_threshold_pct', 0.015)
        self.trailing_stop_ranging_trail = trailing_regime_adj.get('high_ranging', {}).get('trail_distance_pct', 0.02)

        # Store regime adjustments as a dictionary for easy lookup
        self.TRAILING_STOP_REGIME_ADJUSTMENTS = trailing_regime_adj
        self.TRAILING_STOP_USE_REGIME_ADJUSTMENTS = trailing_stop_config.get(
            "use_regime_adjustments", False
        )
        self.TRAILING_STOP_FREEZE_AT_ENTRY = trailing_stop_config.get(
            "freeze_at_entry_regime", True
        )

        # Backtest realism settings
        backtest_realism = yaml_config.get('backtest_realism', {})
        self.BACKTEST_BASE_SLIPPAGE_PCT = backtest_realism.get('base_slippage_pct', 0.08)
        self.BACKTEST_SLIPPAGE_HIGH_VOL_MULTIPLIER = backtest_realism.get('high_volatility_multiplier', 1.5)
        self.BACKTEST_SLIPPAGE_EXTREME_VOL_MULTIPLIER = backtest_realism.get('extreme_volatility_multiplier', 2.0)
        # Integrity freeze: default next-open; economic claims require fill_mode=open.
        self.BACKTEST_FILL_MODE = backtest_realism.get('fill_mode', 'open')
        self.BACKTEST_EXIT_PRIORITY = backtest_realism.get('exit_priority', ['protective_stops', 'signal_exit', 'manual_close'])
        self.BACKTEST_CHECK_PROTECTIVE_STOPS_PER_CANDLE = backtest_realism.get('check_protective_stops_per_candle', True)
        self.BACKTEST_EXIT_ON_OPPOSITE_SIGNAL = backtest_realism.get('exit_on_opposite_signal', True)

        # Closed-bar only for economic signal generation (drop incomplete forming bar).
        # Default True — mid-bar evaluation is forbidden for promotion/edge claims.
        self.CLOSED_BAR_SIGNALS_ONLY = bool(
            yaml_config.get('closed_bar_signals_only', True)
        )
        # Optional trial identity (new H-ID family under integrity freeze)
        self.HYPOTHESIS_ID = yaml_config.get('hypothesis_id')
        self.TRIAL_FAMILY = yaml_config.get('trial_family')

        # Strategy warm-up
        self.WARMUP_SIGNALS = yaml_config.get('strategy_warmup_signals', 0)

        # Position persistence
        self.POSITION_PERSISTENCE_ENABLED = yaml_config.get('position_persistence_enabled', True)
        self.POSITION_PERSISTENCE_FILE = yaml_config.get('position_persistence_file', 'positions.json')

        # Phase A paper soak monitoring (optional; env PAPER_STATUS_FILE overrides)
        self.PAPER_STATUS_FILE = yaml_config.get('paper_status_file')
        self.PAPER_SOAK_ARM = yaml_config.get('paper_soak_arm')

        # Measurement-only structured reject jsonl (Champion decision mining P3-C)
        self.PAPER_REJECT_JSONL = yaml_config.get('paper_reject_jsonl') or {}

        # Phase B perpetual funding accrual (default off)
        self.ENABLE_FUNDING_ACCRUAL = yaml_config.get('enable_funding_accrual', False)
        self.FUNDING_SYMBOL = yaml_config.get('funding_symbol', 'BTCUSDT')
        self.FUNDING_CACHE_FILE = yaml_config.get('funding_cache_file')

        # Lane 3 soft policy knobs (default off — ablation via env override)
        self.MAX_HOLD_HOURS = float(yaml_config.get('max_hold_hours', 0) or 0)
        raw_regime_hold = yaml_config.get('regime_max_hold_hours') or {}
        self.REGIME_MAX_HOLD_HOURS = (
            {
                str(k).lower().replace(" ", "_").strip(): float(v)
                for k, v in raw_regime_hold.items()
                if v is not None
            }
            if isinstance(raw_regime_hold, dict)
            else {}
        )
        self.RESEARCH_ENTRY_FILTERS = yaml_config.get('research_entry_filters') or {}
        self.RESEARCH_BEAR_CHOP_SLEEVE = yaml_config.get('research_bear_chop_sleeve') or {}
        self.FUNDING_REGIME_GATE_MAX_RATE = float(
            yaml_config.get('funding_regime_gate_max_rate', 0) or 0
        )

        # Strategy weighting
        self.STRATEGY_WEIGHTS = yaml_config.get('strategy_weights', {
            'MA_Crossover': 2.0,
            'RSI': 1.5,
            'Stochastic': 1.0,
            'StochRSI': 1.0,
            'MACD': 1.5
        })

        # Regime-based strategy allocation
        self.REGIME_STRATEGY_ALLOCATION = yaml_config.get('regime_strategy_allocation', {
            'low_ranging': {
                'enabled_strategies': ['rsi', 'stochastic', 'stochrsi'],
                'weights': {'rsi': 0.4, 'stochastic': 0.35, 'stochrsi': 0.25},
                'confidence_threshold': 0.55
            },
            'strong_trend': {
                'enabled_strategies': ['ma', 'macd'],
                'weights': {'ma': 0.6, 'macd': 0.4},
                'confidence_threshold': 0.60
            },
            'high_ranging': {
                'enabled_strategies': ['ma', 'rsi', 'stochrsi'],
                'weights': {'ma': 0.35, 'rsi': 0.35, 'stochrsi': 0.30},
                'confidence_threshold': 0.50
            },
            'mean_reverting': {
                'enabled_strategies': ['rsi', 'stochastic', 'stochrsi'],
                'weights': {'rsi': 0.4, 'stochastic': 0.35, 'stochrsi': 0.25},
                'confidence_threshold': 0.55
            }
        })

        # Hybrid Intelligence Layer (small experiment / excursion only)
        # When enabled, the rich per-candle state + HMM is used for soft scoring,
        # light filtering, or dynamic risk on top of the legacy multi-strategy core.
        # This is NOT active in production. Use only for controlled Hybrid tests.
        self.USE_HYBRID_INTELLIGENCE_LAYER = yaml_config.get('use_hybrid_intelligence_layer', False)
        self.HYBRID_INTELLIGENCE_LAYER = yaml_config.get('hybrid_intelligence_layer', {
            'enabled': False,
            'mode': 'soft_filter',           # options: 'soft_filter', 'scoring', 'risk_only'
            'min_score_threshold': 0.35,
            'regime_overrides': {
                'bear_chop': {
                    'min_quality': 0.40,
                    'score_multiplier': 0.75   # down-weight but do not hard kill
                },
                'bear_trend': {
                    'min_quality': 0.38,
                    'score_multiplier': 0.65
                }
            }
        })

        # New cleaner Intelligence Layer (2026-06) — preferred for Hybrid Volume work
        # Uses rich state + HMM for soft scoring on top of legacy signals.
        self.INTELLIGENCE_LAYER = yaml_config.get('intelligence_layer', {
            'enabled': False,
            'mode': 'heuristic_v1',
        })

        # Kelly-style position sizing configuration
        self.KELLY_POSITION_SIZING = yaml_config.get('kelly_position_sizing', {
            'kelly_fraction': 0.25,  # Quarter-Kelly for conservative sizing
            'regime_risk_multipliers': {
                # === Canonical 4-state HMM regimes (current source of truth) ===
                'bear_chop': 0.60,          # HMM state 0 - bear chop (conservative)
                'bear_trend': 0.50,         # HMM state 1 - dominant bear (most conservative)
                'high_vol_chaos': 0.65,     # HMM state 2 - volatile chop
                'low_vol_ranging': 1.00,    # HMM state 3 - calm mean-reversion (best for MR)

                # === Legacy 6/9-regime keys (kept for backward compatibility) ===
                'low_ranging': 1.0,
                'medium_ranging': 1.0,
                'high_ranging': 0.8,
                'strong_trend': 0.9,
                'mean_reverting': 1.0,
                'high_volatility': 0.6
            },
            'min_position_pct': 1.0,  # 1% minimum position size
            'max_position_pct': 20.0,  # 20% maximum position size
            'min_win_rate': 0.45,  # Minimum win rate required
            'min_sharpe_ratio': 0.5  # Minimum Sharpe ratio required
        })

        # Performance-based weight optimizer configuration
        self.WEIGHT_OPTIMIZER = yaml_config.get('weight_optimizer', {
            'lookback_periods': 30,  # Number of periods for optimization
            'min_weight': 0.05,  # Minimum weight for any strategy
            'max_weight': 0.50,  # Maximum weight for any strategy
            'rebalance_threshold': 0.10,  # Minimum weight change to trigger rebalance
            'optimization_method': 'score_based',  # 'score_based' or 'kelly_based'
            'performance_weights': {
                'win_rate_weight': 0.30,
                'sharpe_weight': 0.25,
                'profit_factor_weight': 0.20,
                'drawdown_weight': 0.25
            }
        })

        # Apply .env overrides (os.getenv takes precedence over YAML)
        self._apply_env_overrides(yaml_config)

    def _apply_env_overrides(self, yaml_config: dict) -> None:
        """Apply environment variable overrides (from .env file)."""
        # Exchange configuration
        if (val := os.getenv('USE_MOCK_CONNECTOR_OVERRIDE')):
            self.USE_MOCK_CONNECTOR = val.lower() == 'true'
        if (val := os.getenv('USE_PUBLIC_ONLY_OVERRIDE')):
            self.USE_PUBLIC_ONLY = val.lower() == 'true'
        if (val := os.getenv('USE_TESTNET_OVERRIDE')):
            self.USE_TESTNET = val.lower() == 'true'
        if (val := os.getenv('BINANCE_API_KEY_OVERRIDE')):
            self.BINANCE_API_KEY = val
        if (val := os.getenv('INITIAL_BALANCE_OVERRIDE')):
            self.INITIAL_BALANCE = float(val)
        if (val := os.getenv('FEE_RATE_OVERRIDE')):
            self.FEE_RATE = float(val)
        if (val := os.getenv('BINANCE_SECRET_KEY_OVERRIDE')):
            self.BINANCE_SECRET_KEY = val
        if (val := os.getenv('BINANCE_TESTNET_API_KEY_OVERRIDE')):
            self.BINANCE_TESTNET_API_KEY = val
        if (val := os.getenv('BINANCE_TESTNET_API_SECRET_OVERRIDE')):
            self.BINANCE_TESTNET_API_SECRET = val

        # Risk management
        if (val := os.getenv('MAX_TOTAL_EXPOSURE_OVERRIDE')):
            self.MAX_TOTAL_EXPOSURE = float(val)
        if (val := os.getenv('BALANCE_OVERRIDE')):
            self.BALANCE = float(val)
        if (val := os.getenv('RISK_PERCENTAGE_OVERRIDE')):
            self.RISK_PERCENTAGE = float(val)
        if (val := os.getenv('MAX_POSITION_VALUE_USDT_OVERRIDE')):
            self.MAX_POSITION_VALUE_USDT = float(val)

        # Strategy parameters - use StrategyConfig field names
        if (val := os.getenv('SHORT_PERIOD_OVERRIDE')):
            self.SHORT_PERIOD = int(val)
        if (val := os.getenv('LONG_PERIOD_OVERRIDE')):
            self.LONG_PERIOD = int(val)
        if (val := os.getenv('MIN_CROSSOVER_PCT_OVERRIDE')):
            self.MIN_CROSSOVER_PCT = float(val)

        # RSI parameters
        if (val := os.getenv('RSI_PERIOD_OVERRIDE')):
            self.RSI_PERIOD = int(val)
        if (val := os.getenv('OVERSOLD_LEVEL_OVERRIDE')):
            self.RSI_OVERSOLD = float(val)
        if (val := os.getenv('OVERBOUGHT_LEVEL_OVERRIDE')):
            self.RSI_OVERBOUGHT = float(val)

        # Stochastic parameters
        if (val := os.getenv('K_PERIOD_OVERRIDE')):
            self.STOCH_K_PERIOD = int(val)
        if (val := os.getenv('D_PERIOD_OVERRIDE')):
            self.STOCH_D_PERIOD = int(val)
        if (val := os.getenv('STOCH_OVERSOLD_LEVEL_OVERRIDE')):
            self.STOCH_OVERSOLD = float(val)
        if (val := os.getenv('STOCH_OVERBOUGHT_LEVEL_OVERRIDE')):
            self.STOCH_OVERBOUGHT = float(val)

        # StochRSI parameters
        if (val := os.getenv('STOCHRSI_RSI_PERIOD_OVERRIDE')):
            self.STOCHRSI_RSI_PERIOD = int(val)
        if (val := os.getenv('STOCHRSI_K_PERIOD_OVERRIDE')):
            self.STOCHRSI_K_PERIOD = int(val)
        if (val := os.getenv('STOCHRSI_D_PERIOD_OVERRIDE')):
            self.STOCHRSI_D_PERIOD = int(val)
        if (val := os.getenv('STOCHRSI_OVERSOLD_LEVEL_OVERRIDE')):
            self.STOCHRSI_OVERSOLD = float(val)
        if (val := os.getenv('STOCHRSI_OVERBOUGHT_LEVEL_OVERRIDE')):
            self.STOCHRSI_OVERBOUGHT = float(val)

        # MACD parameters
        if (val := os.getenv('MACD_FAST_PERIOD_OVERRIDE')):
            self.MACD_FAST_PERIOD = int(val)
        if (val := os.getenv('MACD_SLOW_PERIOD_OVERRIDE')):
            self.MACD_SLOW_PERIOD = int(val)
        if (val := os.getenv('MACD_SIGNAL_PERIOD_OVERRIDE')):
            self.MACD_SIGNAL_PERIOD = int(val)

        # Take Profit parameters
        if (val := os.getenv('TAKE_PROFIT_PCT_OVERRIDE')):
            self.TAKE_PROFIT_PCT = float(val)

        # Watchlist symbols
        if (val := os.getenv('WATCHLIST_OVERRIDE')):
            self.WATCHLIST = val.split(',')

        # Trading intervals
        if (val := os.getenv('MARKET_DATA_INTERVAL_OVERRIDE')):
            self.MARKET_DATA_INTERVAL = int(val)
        if (val := os.getenv('STRATEGY_SIGNAL_INTERVAL_OVERRIDE')):
            self.STRATEGY_SIGNAL_INTERVAL = int(val)
        if (val := os.getenv('SIGNAL_COOLDOWN_MINUTES_OVERRIDE')):
            self.SIGNAL_COOLDOWN_MINUTES = int(val)

        if (val := os.getenv('PAPER_STATUS_FILE')):
            self.PAPER_STATUS_FILE = val
        if (val := os.getenv('PAPER_SOAK_ARM')):
            self.PAPER_SOAK_ARM = val
        if (val := os.getenv('ENABLE_FUNDING_ACCRUAL_OVERRIDE')):
            self.ENABLE_FUNDING_ACCRUAL = val.lower() in ('1', 'true', 'yes')
        if (val := os.getenv('MAX_HOLD_HOURS_OVERRIDE')):
            self.MAX_HOLD_HOURS = float(val)
        if (val := os.getenv('FUNDING_REGIME_GATE_MAX_RATE_OVERRIDE')):
            self.FUNDING_REGIME_GATE_MAX_RATE = float(val)

        # Strategy weighting
        if (val := os.getenv('STRATEGY_WEIGHTS_OVERRIDE')):
            self.STRATEGY_WEIGHTS = {w.strip().split('=')[0].strip(): float(w.strip().split('=')[1].strip()) for w in val.split(',')}

        # Backtest realism settings
        if (val := os.getenv('EXIT_ON_OPPOSITE_SIGNAL_OVERRIDE')):
            self.EXIT_ON_OPPOSITE_SIGNAL = val.lower() == 'true'
        if (val := os.getenv('SLIPPAGE_BASIS_PCT_OVERRIDE')):
            self.SLIPPAGE_BASIS_PCT = float(val)
        if (val := os.getenv('SLIPPAGE_HIGH_VOL_MULTIPLIER_OVERRIDE')):
            self.SLIPPAGE_HIGH_VOL_MULTIPLIER = float(val)
        if (val := os.getenv('SLIPPAGE_EXTREME_VOL_MULTIPLIER_OVERRIDE')):
            self.SLIPPAGE_EXTREME_VOL_MULTIPLIER = float(val)

        # Kelly position sizing configuration
        if (val := os.getenv('KELLY_FRACTION_OVERRIDE')):
            self.KELLY_FRACTION = float(val)
        if (val := os.getenv('KELLY_MIN_WIN_RATE_OVERRIDE')):
            self.KELLY_MIN_WIN_RATE = float(val)
        if (val := os.getenv('KELLY_MIN_SHARPE_RATIO_OVERRIDE')):
            self.KELLY_MIN_SHARPE_RATIO = float(val)
        if (val := os.getenv('KELLY_MIN_POSITION_PCT_OVERRIDE')):
            self.KELLY_MIN_POSITION_PCT = float(val)
        if (val := os.getenv('KELLY_MAX_POSITION_PCT_OVERRIDE')):
            self.KELLY_MAX_POSITION_PCT = float(val)
        if (val := os.getenv('KELLY_REGIME_MULTIPLIERS_OVERRIDE')):
            # Parse regime multipliers as JSON-like dict string
            import json
            try:
                self.KELLY_REGIME_MULTIPLIERS = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                self.KELLY_REGIME_MULTIPLIERS = {
                    'low_ranging': 1.0,
                    'medium_ranging': 1.0,
                    'high_ranging': 0.8,
                    'strong_trend': 0.9,
                    'mean_reverting': 1.0,
                    'high_volatility': 0.6
                }

        # Logging configuration
        self.LOG_DIRECTORY = yaml_config.get('log_directory', 'logs')
        self.LOG_MAX_BYTES = yaml_config.get('log_max_bytes', 10_000_000)
        self.LOG_BACKUP_COUNT = yaml_config.get('log_backup_count', 5)

        # Validate config after loading
        self.validate()

    def validate(self) -> None:
        """Validate required configuration values."""
        # Mode validation
        valid_modes = ['test', 'paper', 'live']
        if self.MODE not in valid_modes:
            raise ValueError(f"MODE must be one of {valid_modes}, got: {self.MODE}")

        # Integrity measurement fields (schema contract — infra, not strategy knobs)
        valid_fill_modes = ('open', 'close')
        fill_mode = str(getattr(self, 'BACKTEST_FILL_MODE', 'open') or 'open').lower()
        if fill_mode not in valid_fill_modes:
            raise ValueError(
                f"BACKTEST_FILL_MODE must be one of {valid_fill_modes}, got: {self.BACKTEST_FILL_MODE}"
            )
        self.BACKTEST_FILL_MODE = fill_mode
        if not isinstance(getattr(self, 'CLOSED_BAR_SIGNALS_ONLY', True), bool):
            raise ValueError(
                f"CLOSED_BAR_SIGNALS_ONLY must be bool, got: {type(self.CLOSED_BAR_SIGNALS_ONLY).__name__}"
            )
        if not isinstance(getattr(self, 'TRAILING_STOP_ENABLED', False), bool):
            raise ValueError(
                f"TRAILING_STOP_ENABLED must be bool, got: {type(self.TRAILING_STOP_ENABLED).__name__}"
            )
        # Config schema version stamp (for audit grepping; not loaded from YAML)
        self.CONFIG_SCHEMA_VERSION = getattr(
            self, 'CONFIG_SCHEMA_VERSION', None
        ) or '2026.07.infra.1'

        # Exchange type validation
        valid_exchange_types = ['mock', 'binance']
        if self.EXCHANGE_TYPE not in valid_exchange_types:
            raise ValueError(f"EXCHANGE_TYPE must be one of {valid_exchange_types}, got: {self.EXCHANGE_TYPE}")

        # API key validation for production mode
        if not self.USE_PUBLIC_ONLY and not self.USE_TESTNET:
            if not self.BINANCE_API_KEY or not self.BINANCE_SECRET_KEY:
                raise ValueError(
                    "Production mode requires BINANCE_API_KEY and BINANCE_SECRET_KEY"
                )

        # Balance and risk parameters
        if self.INITIAL_BALANCE is None or self.INITIAL_BALANCE <= 0:
            raise ValueError("INITIAL_BALANCE must be positive")
        if self.FEE_RATE is None or self.FEE_RATE < 0:
            raise ValueError("FEE_RATE must be non-negative")
        if self.MAX_TOTAL_EXPOSURE is None or self.MAX_TOTAL_EXPOSURE <= 0:
            raise ValueError("MAX_TOTAL_EXPOSURE must be positive")
        if self.BALANCE is None or self.BALANCE <= 0:
            raise ValueError("BALANCE must be positive")
        if self.RISK_PERCENTAGE is None or self.RISK_PERCENTAGE <= 0:
            raise ValueError("RISK_PERCENTAGE must be positive")

        # Watchlist validation
        if not self.WATCHLIST or len(self.WATCHLIST) == 0:
            raise ValueError("WATCHLIST must contain at least one symbol")

        # Timeframe validation
        valid_timeframes = ['1m', '3m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '12h', '1d']
        if self.TIMEFRAME not in valid_timeframes:
            raise ValueError(f"TIMEFRAME must be one of {valid_timeframes}, got: {self.TIMEFRAME}")
        if self.BACKTEST_INTERVAL not in valid_timeframes:
            raise ValueError(
                f"BACKTEST_INTERVAL must be one of {valid_timeframes}, got: {self.BACKTEST_INTERVAL}"
            )
        parity_timeframe = bool(
            self.ENABLE_EXECUTION_HELPERS_PARITY
            or self.USE_HARNESS_EXECUTION_PATH
            or self.ENABLE_LIVE_EXECUTION_MODEL
        )
        if parity_timeframe and self.TIMEFRAME != self.BACKTEST_INTERVAL:
            raise ValueError(
                f"TIMEFRAME ({self.TIMEFRAME}) must match BACKTEST_INTERVAL "
                f"({self.BACKTEST_INTERVAL}) when execution parity or harness path is enabled"
            )

        # Strategy parameter validations
        if self.SHORT_PERIOD is None or self.SHORT_PERIOD <= 0:
            raise ValueError("SHORT_PERIOD must be positive")
        if self.LONG_PERIOD is None or self.LONG_PERIOD <= 0:
            raise ValueError("LONG_PERIOD must be positive")
        if self.MIN_CROSSOVER_PCT is None or self.MIN_CROSSOVER_PCT < 0:
            raise ValueError("MIN_CROSSOVER_PCT must be non-negative")

        # RSI parameters
        if self.RSI_PERIOD is None or self.RSI_PERIOD <= 0:
            raise ValueError("RSI_PERIOD must be positive")
        if self.RSI_OVERSOLD is None or self.RSI_OVERSOLD < 0 or self.RSI_OVERSOLD >= self.RSI_OVERBOUGHT:
            raise ValueError("RSI_OVERSOLD must be positive and less than RSI_OVERBOUGHT")
        if self.RSI_OVERBOUGHT is None or self.RSI_OVERBOUGHT <= self.RSI_OVERSOLD or self.RSI_OVERBOUGHT > 100:
            raise ValueError("RSI_OVERBOUGHT must be greater than RSI_OVERSOLD and <= 100")

        # Stochastic parameters
        if self.STOCH_K_PERIOD is None or self.STOCH_K_PERIOD <= 0:
            raise ValueError("STOCH_K_PERIOD must be positive")
        if self.STOCH_D_PERIOD is None or self.STOCH_D_PERIOD <= 0:
            raise ValueError("STOCH_D_PERIOD must be positive")
        if self.STOCH_OVERSOLD is None or self.STOCH_OVERSOLD < 0 or self.STOCH_OVERSOLD >= self.STOCH_OVERBOUGHT:
            raise ValueError("STOCH_OVERSOLD must be positive and less than STOCH_OVERBOUGHT")
        if self.STOCH_OVERBOUGHT is None or self.STOCH_OVERBOUGHT <= self.STOCH_OVERSOLD or self.STOCH_OVERBOUGHT > 100:
            raise ValueError("STOCH_OVERBOUGHT must be greater than STOCH_OVERSOLD and <= 100")

        # StochRSI parameters
        if self.STOCHRSI_RSI_PERIOD is None or self.STOCHRSI_RSI_PERIOD <= 0:
            raise ValueError("STOCHRSI_RSI_PERIOD must be positive")
        if self.STOCHRSI_K_PERIOD is None or self.STOCHRSI_K_PERIOD <= 0:
            raise ValueError("STOCHRSI_K_PERIOD must be positive")
        if self.STOCHRSI_D_PERIOD is None or self.STOCHRSI_D_PERIOD <= 0:
            raise ValueError("STOCHRSI_D_PERIOD must be positive")

        # MACD parameters
        if self.MACD_FAST_PERIOD is None or self.MACD_FAST_PERIOD <= 0:
            raise ValueError("MACD_FAST_PERIOD must be positive")
        if self.MACD_SLOW_PERIOD is None or self.MACD_SLOW_PERIOD <= 0:
            raise ValueError("MACD_SLOW_PERIOD must be positive")
        if self.MACD_SIGNAL_PERIOD is None or self.MACD_SIGNAL_PERIOD <= 0:
            raise ValueError("MACD_SIGNAL_PERIOD must be positive")

        # Take profit parameters
        if self.TAKE_PROFIT_PCT is None or self.TAKE_PROFIT_PCT < 0:
            raise ValueError("TAKE_PROFIT_PCT must be non-negative")

        # Max drawdown threshold
        if self.MAX_DRAWDOWN_PCT is None or self.MAX_DRAWDOWN_PCT < 0:
            raise ValueError("MAX_DRAWDOWN_PCT must be non-negative")

        # Kelly position sizing validation
        if self.KELLY_FRACTION is None or self.KELLY_FRACTION <= 0 or self.KELLY_FRACTION > 1:
            raise ValueError("KELLY_FRACTION must be between 0 and 1")
        if self.KELLY_MIN_WIN_RATE is None or self.KELLY_MIN_WIN_RATE < 0 or self.KELLY_MIN_WIN_RATE > 1:
            raise ValueError("KELLY_MIN_WIN_RATE must be between 0 and 1")
        if self.KELLY_MIN_SHARPE_RATIO is None or self.KELLY_MIN_SHARPE_RATIO < 0:
            raise ValueError("KELLY_MIN_SHARPE_RATIO must be non-negative")
        if self.KELLY_MIN_POSITION_PCT is None or self.KELLY_MIN_POSITION_PCT <= 0:
            raise ValueError("KELLY_MIN_POSITION_PCT must be positive")
        if self.KELLY_MAX_POSITION_PCT is None or self.KELLY_MAX_POSITION_PCT <= 0:
            raise ValueError("KELLY_MAX_POSITION_PCT must be positive")
        if self.KELLY_MIN_POSITION_PCT >= self.KELLY_MAX_POSITION_PCT:
            raise ValueError("KELLY_MIN_POSITION_PCT must be less than KELLY_MAX_POSITION_PCT")

        # Strategy weights validation
        if self.STRATEGY_WEIGHTS is None or not isinstance(self.STRATEGY_WEIGHTS, dict):
            raise ValueError("STRATEGY_WEIGHTS must be a dictionary")
        for name, weight in self.STRATEGY_WEIGHTS.items():
            if not isinstance(weight, (int, float)) or weight <= 0:
                raise ValueError(f"STRATEGY_WEIGHTS[{name}] must be positive numeric, got: {weight}")

        # StochRSI overbought/oversold validation
        if self.STOCHRSI_OVERSOLD is None or self.STOCHRSI_OVERSOLD < 0 or self.STOCHRSI_OVERSOLD >= self.STOCHRSI_OVERBOUGHT:
            raise ValueError("STOCHRSI_OVERSOLD must be positive and less than STOCHRSI_OVERBOUGHT")
        if self.STOCHRSI_OVERBOUGHT is None or self.STOCHRSI_OVERBOUGHT <= self.STOCHRSI_OVERSOLD or self.STOCHRSI_OVERBOUGHT > 100:
            raise ValueError("STOCHRSI_OVERBOUGHT must be greater than STOCHRSI_OVERSOLD and <= 100")

        # Strategy warm-up
        if self.WARMUP_SIGNALS is None or self.WARMUP_SIGNALS < 0:
            raise ValueError("WARMUP_SIGNALS must be non-negative")

        # Trading intervals
        if self.MARKET_DATA_INTERVAL is None or self.MARKET_DATA_INTERVAL <= 0:
            raise ValueError("MARKET_DATA_INTERVAL must be positive")
        if self.STRATEGY_SIGNAL_INTERVAL is None or self.STRATEGY_SIGNAL_INTERVAL <= 0:
            raise ValueError("STRATEGY_SIGNAL_INTERVAL must be positive")
        if self.SIGNAL_COOLDOWN_MINUTES is None or self.SIGNAL_COOLDOWN_MINUTES < 0:
            raise ValueError("SIGNAL_COOLDOWN_MINUTES must be non-negative")

        # Backtest realism settings
        if self.EXIT_ON_OPPOSITE_SIGNAL is None:
            raise ValueError("EXIT_ON_OPPOSITE_SIGNAL must be specified")
        if self.SLIPPAGE_BASIS_PCT is None or self.SLIPPAGE_BASIS_PCT < 0:
            raise ValueError("SLIPPAGE_BASIS_PCT must be non-negative")
        if self.SLIPPAGE_HIGH_VOL_MULTIPLIER is None or self.SLIPPAGE_HIGH_VOL_MULTIPLIER <= 1:
            raise ValueError("SLIPPAGE_HIGH_VOL_MULTIPLIER must be > 1")
        if self.SLIPPAGE_EXTREME_VOL_MULTIPLIER is None or self.SLIPPAGE_EXTREME_VOL_MULTIPLIER <= 1:
            raise ValueError("SLIPPAGE_EXTREME_VOL_MULTIPLIER must be > 1")

    def to_dict(self) -> dict:
        """
        Convert Config object to dictionary.

        Returns:
            dict: All configuration values as a dictionary
        """
        import inspect

        config_dict = {}

        # Get all public attributes (not starting with underscore)
        for name, value in self.__dict__.items():
            if not name.startswith('_'):
                config_dict[name] = value

        # Add private config attributes that are used by strategies
        # These are the regime_adaptive_params and other nested configs
        if hasattr(self, 'config_path'):
            # Reload the raw YAML config if available
            try:
                import yaml
                with open(self.config_path, 'r') as f:
                    raw_config = yaml.safe_load(f)
                # Merge raw config with instance attributes
                for key, value in raw_config.items():
                    if key not in config_dict:
                        config_dict[key] = value
            except:
                pass

        return config_dict

    def get_diagnostic_strategy_config(self, **overrides) -> "StrategyConfig":
        """
        Returns a StrategyConfig (with optional diagnostic relaxations for paper shadow collection).

        For normal runs (including BASELINE-003 rich replays) this simply forwards
        overrides to StrategyConfig(**overrides). The relaxation block only activates
        when specific PAPER_SHADOW_* flags are true.
        """
        if not (getattr(self, "PAPER_SHADOW_EXIT_DIAGNOSTICS", False) or
                getattr(self, "PAPER_SHADOW_CONVICTION_FILTER", False) or
                getattr(self, "PAPER_SHADOW_DIAGNOSTIC_BYPASS_PHASE3_SMC", False)):
            # Normal path — used by BASELINE-003 and most diagnostic replays
            return StrategyConfig(**overrides)

        # Diagnostic-only relaxations (reversible, for data collection only)
        diagnostic_defaults = {
            "min_crossover_pct": 0.003,
            "oversold_level": 38,
            "overbought_level": 62,
            "stochastic_oversold_level": 28,
            "stochastic_overbought_level": 72,
            "stochrsi_oversold_level": 28,
            "stochrsi_overbought_level": 72,
        }
        final_kwargs = {**diagnostic_defaults, **overrides}
        return StrategyConfig(**final_kwargs)

