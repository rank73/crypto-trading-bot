"""
Harness-aligned signal pipeline — same data + vectorized signals + filters as test_180day_backtest.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from trading_bot.data_loader import DataLoader
from trading_bot.execution_helpers import (
    apply_smc_filtering,
    filter_signals,
    initialize_regime_configs,
    validate_signals,
)
from trading_bot.strategies.helpers.phase0_optimizer import Phase0Optimizer
from trading_bot.strategies.helpers.vectorized_runner import run_all_strategies_vectorized

logger = logging.getLogger(__name__)


def load_harness_dataframe(
    config: Any,
    *,
    symbol: str = "BTCUSDT",
    interval: str = "15m",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    data_file: Optional[str] = None,
    days: Optional[int] = None,
) -> pd.DataFrame:
    """Load OHLCV the same way as run_backtest / test_180day_backtest (incl. resample)."""
    loader = DataLoader()
    basename = data_file.split("/")[-1] if data_file and "/" in data_file else data_file
    if days is None:
        days = getattr(config, "BACKTEST_START_DAYS_AGO", 180)
    start_ts = pd.Timestamp(start_date) if start_date else None
    end_ts = pd.Timestamp(end_date) if end_date else None
    df = loader.load(
        symbol=symbol,
        interval=interval,
        start_days_ago=days,
        start_date=start_ts,
        end_date=end_ts,
        data_file=basename,
    )
    df = df.reset_index().rename(columns={"index": "timestamp"})
    for col in ("open", "high", "low", "close", "volume"):
        if col in df.columns:
            df = df.dropna(subset=[col])
            if np.isinf(df[col]).any():
                df = df[~np.isinf(df[col])]
    return df


def collect_raw_signals(
    config: Any,
    df: pd.DataFrame,
    *,
    symbol: str = "BTCUSDT",
    use_regime_adaptation: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """Vectorized strategy signals — same aggregation as run_backtest."""
    if use_regime_adaptation is None:
        use_regime_adaptation = getattr(config, "USE_REGIME_ADAPTATION", True)

    results = run_all_strategies_vectorized(
        df=df,
        symbol=symbol,
        logger=logger,
        interval=getattr(config, "BACKTEST_INTERVAL", "15m"),
        use_regime_adaptation=use_regime_adaptation,
        config=config.to_dict() if hasattr(config, "to_dict") else config,
    )

    all_signals: List[Dict[str, Any]] = []
    for strategy_name, strategy_result in results.items():
        if isinstance(strategy_result, dict) and "signals" in strategy_result:
            for s in strategy_result["signals"]:
                if isinstance(s, dict):
                    s.setdefault("strategy_name", strategy_name)
            all_signals.extend(strategy_result["signals"])

    apply_hard = getattr(config, "APPLY_HARD_REGIME_BLACKLISTS", True)
    if apply_hard and getattr(config, "REGIME_STRATEGY_BLACKLIST", None):
        from trading_bot.execution_helpers import filter_signals_by_regime_strategy_blacklist

        all_signals = filter_signals_by_regime_strategy_blacklist(
            all_signals, getattr(config, "REGIME_STRATEGY_BLACKLIST", {})
        )

    return all_signals


def filter_harness_signals(
    config: Any,
    df: pd.DataFrame,
    signals: List[Dict[str, Any]],
    *,
    use_regime_adaptation: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """Apply execute_trades() pre-loop filters (cooldown, confidence, SMC, IL)."""
    if use_regime_adaptation is None:
        use_regime_adaptation = getattr(config, "USE_REGIME_ADAPTATION", True)

    regime_configs = initialize_regime_configs(config)
    optimizer = Phase0Optimizer(config, logger) if use_regime_adaptation else None

    valid_signals = validate_signals(signals, logger)
    from trading_bot.execution_helpers import apply_research_entry_context_filters

    valid_signals = apply_research_entry_context_filters(
        valid_signals, config, logger=logger
    )
    filter_result = filter_signals(
        signals=valid_signals,
        regime_cooldowns=regime_configs["cooldowns"],
        regime_confidence_thresholds=regime_configs["confidence_thresholds"],
        use_regime_adaptation=use_regime_adaptation,
        optimizer=optimizer,
        logger=logger,
    )
    filtered = filter_result["signals"]

    smc_cfg = getattr(config, "SMC_FILTERS", {}) or {}
    if isinstance(smc_cfg, dict) and smc_cfg.get("enabled", False):
        filtered, _ = apply_smc_filtering(filtered, df, config, logger, return_rejections=True)

    il_cfg = getattr(config, "INTELLIGENCE_LAYER", {}) or {}
    if isinstance(il_cfg, dict) and il_cfg.get("enabled", False):
        try:
            from trading_bot.strategies.helpers.intelligence_layer import apply_intelligence_layer
            from trading_bot.strategies.helpers.rich_state_lookup import RichStateLookup

            rich_lookup = None
            rich_state_path = il_cfg.get("rich_state_parquet")
            if rich_state_path:
                rich_lookup = RichStateLookup(rich_state_path)
            filtered = [
                apply_intelligence_layer(s, rich_state=rich_lookup.get(s.get("timestamp")) if rich_lookup else None, config=config, logger=logger)
                for s in filtered
            ]
        except Exception as exc:
            logger.debug("Intelligence layer skipped: %s", exc)

    return sorted(filtered, key=lambda x: x["timestamp"])


def prepare_harness_signal_stream(
    config: Any,
    *,
    symbol: str = "BTCUSDT",
    interval: str = "15m",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    data_file: Optional[str] = None,
) -> Tuple[pd.DataFrame, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (dataframe, raw_signals, filtered_signals) for harness-parity replay."""
    df = load_harness_dataframe(
        config,
        symbol=symbol,
        interval=interval,
        start_date=start_date,
        end_date=end_date,
        data_file=data_file,
    )
    raw = collect_raw_signals(config, df, symbol=symbol)
    filtered = filter_harness_signals(config, df, raw)
    return df, raw, filtered