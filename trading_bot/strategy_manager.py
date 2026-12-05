"""
Strategy Manager for running multiple strategies in parallel.
"""

import asyncio
import logging
import time
import pandas as pd
import numpy as np
from typing import List, Optional, Dict, Any
from collections import defaultdict
from datetime import datetime
from .models import Position, Signal, RiskError
from .strategy import Strategy
from .logger import get_logger
from .performance_tracker import PerformanceTracker
from .regime import detect_regime
import hashlib
from pathlib import Path as _Path

try:
    from trading_bot.regime_selector import (
        get_best_for_regime,
        get_selector_snapshot,
        map_hmm_to_regime,
    )
    _HAS_REGIME_SELECTOR = True
except Exception:
    _HAS_REGIME_SELECTOR = False
    get_best_for_regime = None  # type: ignore
    get_selector_snapshot = None  # type: ignore
    map_hmm_to_regime = None  # type: ignore


logger = get_logger(__name__)


class StrategyManager:
    """
    Manages multiple trading strategies and aggregates their signals.
    """

    def __init__(
        self,
        strategies: Optional[List[Strategy]] = None,
        watchlist: Optional[List[str]] = None,
        signal_cooldown_minutes: int = 30,
        strategy_weights: Optional[dict] = None,
        performance_tracker: Optional[PerformanceTracker] = None,
        confidence_thresholds: Optional[dict] = None,
    ):
        """
        Initialize the strategy manager.

        Args:
            strategies: List of strategy instances to run
            watchlist: Default watchlist for all strategies
            signal_cooldown_minutes: Minimum minutes between signals for same symbol/side
            performance_tracker: Optional performance tracker instance
            confidence_thresholds: Regime-aware confidence thresholds (min_confidence per regime)
        """
        self.strategies = strategies or []
        self.watchlist = watchlist or []
        self.signal_cooldown_minutes = signal_cooldown_minutes
        self.strategy_weights = strategy_weights or {}
        self.performance_tracker = performance_tracker
        # Default confidence thresholds (mirrors config.yaml defaults)
        self.confidence_thresholds = confidence_thresholds or {
            "high_vol_strong_trend": 0.55,
            "high_vol_ranging": 0.65,
            "high_vol_weak_trend": 0.60,
            "low_vol_ranging": 0.65,
            "default": 0.65
        }
        self._last_signal_time: dict[str, float] = defaultdict(lambda: 0.0)
        self._signal_counts: dict[str, int] = defaultdict(int)
        self._price_history: dict[str, list[float]] = defaultdict(list)
        self._signal_cache: dict[str, tuple[Optional[str], List[Signal]]] = {}

        # Optional ShadowRunner reference for paper-only Experiment B (Conviction Filter)
        self.shadow_runner: Any = None

        # Config reference (defensive, for internal methods that expect self.config)
        self.config: Any = None

        # Phase 0 improvement: Store the most recently computed regime
        # so the observability layer (and TradeEngine) can capture it automatically.
        self.current_regime: Optional[Dict[str, Any]] = None

        self._last_selector_config: Optional[str] = None
        self._last_selector_regime: Optional[str] = None
        self._selector_enabled_strategy_names: Optional[set] = None
        self._selector_active_weights: Optional[Dict[str, float]] = None
        self._regime_strategy_alloc: Optional[Dict[str, Any]] = None

    def add_strategy(self, strategy: Strategy) -> None:
        """Add a strategy to the manager."""
        self.strategies.append(strategy)
        logger.info(f"Added strategy: {strategy.get_name()}")

    def remove_strategy(self, name: str) -> bool:
        """
        Remove a strategy by name.

        Returns:
            True if strategy was removed, False otherwise
        """
        for i, strategy in enumerate(self.strategies):
            if strategy.get_name() == name:
                self.strategies.pop(i)
                logger.info(f"Removed strategy: {name}")
                return True
        return False

    def get_strategy(self, name: str) -> Optional[Strategy]:
        """Get a strategy by name."""
        for strategy in self.strategies:
            if strategy.get_name() == name:
                return strategy
        return None

    def clear_signal_cache(self) -> None:
        """Clear cached strategy signals (e.g. before each historical replay bar)."""
        self._signal_cache.clear()

    def _build_symbol_ohlcv_frames(
        self, all_ohlcv_data: list[tuple[str, list]]
    ) -> dict[str, pd.DataFrame]:
        """Build per-symbol OHLCV DataFrames from (symbol, candle) pairs."""
        by_symbol: dict[str, list] = defaultdict(list)
        for sym, candle in all_ohlcv_data:
            by_symbol[sym].append(candle)

        symbol_dfs: dict[str, pd.DataFrame] = {}
        for sym, candles in by_symbol.items():
            sdf = pd.DataFrame(
                candles,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            sdf["timestamp"] = pd.to_datetime(sdf["timestamp"], unit="s", errors="coerce")
            symbol_dfs[sym] = sdf.sort_values("timestamp").reset_index(drop=True)
        return symbol_dfs

    def _compute_data_hash(
        self,
        symbol_dfs: Optional[dict[str, pd.DataFrame]],
        historical_df: Optional[pd.DataFrame],
        watchlist: List[str],
    ) -> str:
        """
        Compute a hash of the current data to detect changes.

        Includes per-symbol last candle so sliding windows invalidate cache.
        """
        hasher = hashlib.sha256()
        hasher.update(str(sorted(watchlist)).encode())

        if historical_df is not None and len(historical_df) > 0:
            hasher.update(str(historical_df.shape).encode())
            if "symbol" in historical_df.columns:
                hasher.update(str(historical_df["symbol"].unique().tolist()).encode())
            last_close = historical_df["close"].iloc[-1]
            hasher.update(str(last_close).encode())
            if "timestamp" in historical_df.columns:
                hasher.update(str(historical_df["timestamp"].iloc[-1]).encode())
            else:
                hasher.update(str(historical_df.index[-1]).encode())
        elif symbol_dfs:
            for sym in sorted(symbol_dfs.keys()):
                sdf = symbol_dfs[sym]
                hasher.update(sym.encode())
                hasher.update(str(sdf.shape).encode())
                if len(sdf) > 0:
                    hasher.update(str(sdf["close"].iloc[-1]).encode())
                    hasher.update(str(sdf["timestamp"].iloc[-1]).encode())

        return hasher.hexdigest()[:16]

    def _should_invoke_strategy(self, strategy_name: str) -> bool:
        """
        Whether to call generate_signals for this strategy under an active selector.

        When ``_selector_active_weights`` is set and non-empty, only strategies with a
        positive weight are invoked (names match manager ``get_name()`` keys, e.g.
        ``Stochastic`` / ``RSI`` as set by ``selector_runtime.apply_live_selector``).
        When ``_selector_enabled_strategy_names`` is set and non-empty, names outside
        that set are also skipped.

        If neither selector field is populated, all strategies run (pre-selector /
        first-loop / selector-off paths).
        """
        enabled = getattr(self, "_selector_enabled_strategy_names", None)
        weights = getattr(self, "_selector_active_weights", None)

        selector_active = bool(weights) or bool(enabled)
        if not selector_active:
            return True

        if enabled is not None and len(enabled) > 0 and strategy_name not in enabled:
            return False

        if weights is not None and len(weights) > 0:
            try:
                w = float(weights.get(strategy_name, 0.0) or 0.0)
            except (TypeError, ValueError):
                w = 0.0
            if w <= 0.0:
                return False

        return True

    async def generate_all_signals(
        self,
        connector,
        current_positions: dict[str, Position],
        risk_manager,
        config,
        historical_df: Optional[pd.DataFrame] = None,
        per_candle_context: Optional[Dict[str, Any]] = None,
        live_regime: Optional[Dict[str, Any]] = None,
    ) -> List[Signal]:
        """
        Generate signals from all strategies and aggregate them.

        Args:
            connector: Exchange connector for fetching market data
            current_positions: Current open positions
            risk_manager: Risk manager for position sizing
            config: Configuration object

        Returns:
            Aggregated list of signals from all strategies
        """
        import pandas as pd
        all_signals: List[Signal] = []
        all_ohlcv_data: list = []
        symbol_dfs: dict[str, pd.DataFrame] = {}

        # Store config on self for methods that expect it (defensive for accumulated scope issues)
        if config is not None:
            self.config = config

        # Early selector wiring from passed live_regime (log + apply weights before invoke).
        # P1: eliminate one-poll lag — apply_live_selector before strategy loop when we
        # already know the regime (live_regime arg or persisted _last_selector_regime).
        if live_regime and _HAS_REGIME_SELECTOR:
            try:
                hlab = live_regime.get("hmm_label")
                rnm = live_regime.get("regime") or (
                    map_hmm_to_regime(hlab) if hlab is not None and map_hmm_to_regime else None
                )
                if rnm:
                    _b = get_best_for_regime(rnm, "stochastic")
                    _cp = _b.get("config_path")
                    self._last_selector_config = _cp
                    logger.info("[SelectorWiring] (from live_regime) %s -> %s", rnm, _cp)
                    try:
                        _sn = get_selector_snapshot()
                        if _sn and rnm in ("bear_chop", "bear_trend"):
                            logger.info(
                                "[SelectorWiring] snapshot for %s from live_regime: %s",
                                rnm,
                                _sn.get(rnm),
                            )
                    except Exception:
                        pass
            except Exception:
                pass

        # Defensive initializations for variables that may have scope issues from prior refactors
        regime = None

        # Fetch OHLCV once (per-symbol) before strategy loop
        if historical_df is not None:
            if "symbol" in historical_df.columns:
                for symbol in self.watchlist:
                    symbol_df = historical_df[historical_df["symbol"] == symbol]
                    for _, row in symbol_df.iterrows():
                        ts = row["timestamp"]
                        ts_sec = ts.timestamp() if hasattr(ts, "timestamp") else float(ts) / 1e9
                        all_ohlcv_data.append((
                            symbol,
                            [ts_sec, row["open"], row["high"], row["low"], row["close"], row["volume"]],
                        ))
            else:
                primary = self.watchlist[0] if self.watchlist else "BTC/USDT"
                for _, row in historical_df.iterrows():
                    ts = row["timestamp"] if "timestamp" in row.index else row.name
                    ts_sec = ts.timestamp() if hasattr(ts, "timestamp") else float(ts) / 1e9
                    all_ohlcv_data.append((
                        primary,
                        [ts_sec, row["open"], row["high"], row["low"], row["close"], row["volume"]],
                    ))
        elif connector is not None:
            async def fetch_symbol_data(symbol: str) -> list[tuple[str, list]]:
                try:
                    symbol_data = await connector.fetch_ohlcv(symbol, self.strategies[0].timeframe if self.strategies else "1m")
                    return [(symbol, candle) for candle in symbol_data]
                except Exception as e:
                    logger.warning(f"Failed to fetch {symbol}: {e}")
                    return []

            fetch_tasks = [fetch_symbol_data(symbol) for symbol in self.watchlist]
            results = await asyncio.gather(*fetch_tasks)
            for symbol_candles in results:
                all_ohlcv_data.extend(symbol_candles)

        if all_ohlcv_data:
            symbol_dfs = self._build_symbol_ohlcv_frames(all_ohlcv_data)
            # Integrity freeze: drop incomplete forming bar before any signal/regime work.
            closed_only = True
            if config is not None:
                closed_only = bool(
                    getattr(config, "CLOSED_BAR_SIGNALS_ONLY", True)
                )
            if closed_only and symbol_dfs:
                from trading_bot.measurement_integrity import (
                    drop_incomplete_bars,
                    resolve_bar_minutes_from_config,
                )

                bar_min = resolve_bar_minutes_from_config(config)
                for sym in list(symbol_dfs.keys()):
                    filtered, meta = drop_incomplete_bars(
                        symbol_dfs[sym], bar_minutes=bar_min
                    )
                    symbol_dfs[sym] = filtered
                    if meta.get("dropped_incomplete"):
                        logger.debug(
                            "[CLOSED_BAR] dropped incomplete last bar for %s "
                            "(open=%s close=%s now=%s)",
                            sym,
                            meta.get("last_bar_open"),
                            meta.get("last_bar_close"),
                            meta.get("now"),
                        )
                # Rebuild candle list from closed frames for price_history consistency
                all_ohlcv_data = []
                for sym, sdf in symbol_dfs.items():
                    if sdf is None or len(sdf) == 0:
                        continue
                    for _, row in sdf.iterrows():
                        ts = row["timestamp"]
                        ts_sec = (
                            ts.timestamp()
                            if hasattr(ts, "timestamp")
                            else float(ts) / 1e9
                        )
                        all_ohlcv_data.append(
                            (
                                sym,
                                [
                                    ts_sec,
                                    row["open"],
                                    row["high"],
                                    row["low"],
                                    row["close"],
                                    row["volume"],
                                ],
                            )
                        )
            for symbol, candle in all_ohlcv_data:
                close_price = candle[4]
                self._price_history[symbol].append(close_price)
                if len(self._price_history[symbol]) > 40:
                    self._price_history[symbol] = self._price_history[symbol][-40:]

        # Primary symbol df for regime detection (first watchlist entry)
        regime_df: Optional[pd.DataFrame] = None
        if self.watchlist:
            regime_df = symbol_dfs.get(self.watchlist[0])
        if regime_df is None and symbol_dfs:
            regime_df = next(iter(symbol_dfs.values()))
        if regime_df is None and historical_df is not None:
            regime_df = historical_df

        use_live_hmm = bool(
            config is not None
            and (
                getattr(config, "ENABLE_LIVE_HMM_REGIME", False)
                or getattr(config, "enable_live_hmm_regime", False)
            )
        )
        if use_live_hmm and connector is not None and self.watchlist:
            regime_interval = self.strategies[0].timeframe if self.strategies else "15m"
            regime_limit = int(
                getattr(config, "LIVE_HMM_OHLCV_LIMIT", 1000) if config else 1000
            )
            min_regime_bars = int(
                getattr(config, "LIVE_HMM_MIN_BARS", 200) if config else 200
            )
            if regime_df is None or len(regime_df) < min_regime_bars:
                try:
                    symbol = self.watchlist[0]
                    deeper = await connector.fetch_ohlcv(
                        symbol, regime_interval, limit=regime_limit
                    )
                    if deeper:
                        regime_df = pd.DataFrame(
                            deeper,
                            columns=[
                                "timestamp",
                                "open",
                                "high",
                                "low",
                                "close",
                                "volume",
                            ],
                        )
                        regime_df["timestamp"] = pd.to_datetime(
                            regime_df["timestamp"], unit="s"
                        )
                        # Closed-bar integrity for HMM window too
                        if bool(getattr(config, "CLOSED_BAR_SIGNALS_ONLY", True)):
                            from trading_bot.measurement_integrity import (
                                drop_incomplete_bars,
                                timeframe_to_minutes,
                            )

                            regime_df, _ = drop_incomplete_bars(
                                regime_df,
                                bar_minutes=timeframe_to_minutes(regime_interval),
                            )
                        symbol_dfs[symbol] = regime_df
                except Exception as exc:
                    logger.debug(
                        "Live HMM deep OHLCV fetch failed (non-fatal): %s", exc
                    )

        current_data_hash = self._compute_data_hash(symbol_dfs, historical_df, self.watchlist)

        # P1 selector lag fix: apply weights/params BEFORE strategy invoke when we
        # already have a regime (live_regime this poll, or last applied selector).
        # Post-aggregate apply in aggregate_signals_with_weights still runs for
        # regime updates discovered during this poll's HMM refresh.
        if (
            _HAS_REGIME_SELECTOR
            and config is not None
            and bool(getattr(config, "ENABLE_REGIME_SELECTOR", False))
        ):
            pre_regime: Optional[Dict[str, Any]] = None
            if live_regime is not None:
                pre_regime = dict(live_regime)
                if not pre_regime.get("regime"):
                    hlab = pre_regime.get("hmm_label")
                    if hlab is not None and map_hmm_to_regime is not None:
                        try:
                            pre_regime["regime"] = map_hmm_to_regime(hlab)
                        except Exception:
                            pass
            elif getattr(self, "_last_selector_regime", None):
                pre_regime = {
                    "regime": self._last_selector_regime,
                    "source": "last_selector_regime",
                }
            elif isinstance(getattr(self, "current_regime", None), dict):
                pre_regime = dict(self.current_regime)
            if pre_regime is not None and pre_regime.get("regime"):
                try:
                    from trading_bot.selector_runtime import apply_live_selector

                    apply_live_selector(self, pre_regime)
                    logger.debug(
                        "[SelectorWiring] pre-invoke apply regime=%s enabled=%s",
                        pre_regime.get("regime"),
                        getattr(self, "_selector_enabled_strategy_names", None),
                    )
                except Exception as _se:
                    logger.debug(
                        "[SelectorWiring] pre-invoke apply non-fatal: %s", _se
                    )

        raw_signals = 0
        for strategy in self.strategies:
            strategy_name = strategy.get_name()

            # Skip zero-weight / non-enabled strategies when selector has been applied
            # (weights persist from prior aggregate_signals_with_weights → apply_live_selector).
            if not self._should_invoke_strategy(strategy_name):
                logger.debug(
                    "Skipping %s (selector weight=0 or not enabled; weights=%s enabled=%s)",
                    strategy_name,
                    getattr(self, "_selector_active_weights", None),
                    getattr(self, "_selector_enabled_strategy_names", None),
                )
                continue

            logger.info(f"Running {strategy_name}...")

            try:
                # Check if we can use cached signals for this strategy
                use_cache = strategy_name in self._signal_cache
                cached_hash, cached_strategy_signals = self._signal_cache[strategy_name] if use_cache else (None, [])
                cache_valid = (cached_hash == current_data_hash)

                if not cache_valid:
                    symbols_to_analyze = list(dict.fromkeys(
                        list(current_positions.keys()) + list(self.watchlist)
                    ))

                    strategy_signals: List[Signal] = []
                    for symbol in symbols_to_analyze:
                        symbol_df = symbol_dfs.get(symbol)
                        if symbol_df is None or len(symbol_df) < 2:
                            continue
                        signals = await strategy.generate_signals(
                            symbol_df,
                            symbol,
                            current_positions,
                            risk_manager
                        )
                        # Drop zero/undersized signals (soft-fail from calculate_position_size)
                        signals = [
                            s for s in signals
                            if float(getattr(s, "size", 0.0) or 0.0) > 0.0
                        ]
                        # Skip signals during warmup
                        raw_signals += len(signals)
                        if strategy._signals_received < strategy.warmup_signals:
                            signals = []

                        # Log signals to performance tracker
                        if self.performance_tracker:
                            for signal in signals:
                                self.performance_tracker.log_signal(
                                    strategy_name=strategy.get_name(),
                                    symbol=symbol,
                                    side=signal.side,
                                    timestamp=signal.timestamp,
                                    price=signal.price,
                                    confidence=signal.confidence
                                )

                        strategy_signals.extend(signals)

                    # Cache the signals for this strategy
                    self._signal_cache[strategy_name] = (current_data_hash, strategy_signals)
                    logger.debug(f"Cached {len(strategy_signals)} signals for {strategy_name} (hash: {current_data_hash})")
                else:
                    logger.debug(f"Using cached signals for {strategy_name} (hash: {current_data_hash})")
                    # Use cached signals
                    strategy_signals = list(cached_strategy_signals)

                # Add strategy signals to all_signals and mark with strategy name
                for signal in strategy_signals:
                    signal.strategy_name = strategy.get_name()
                    all_signals.append(signal)

                # Mark signal as received to progress warm-up counter (once per strategy invocation)
                # Strategy may not have mark_signal_received, skip if not available
                if hasattr(strategy, 'mark_signal_received'):
                    strategy.mark_signal_received()

                logger.debug(f"{strategy.get_name()}: {len(strategy_signals)} signals (warm-up: {strategy._signals_received}/{strategy.warmup_signals})")

            except RiskError as e:
                # Undersized / risk rejects must not spam ERROR (watchdog ALERT).
                logger.debug("Risk skip in %s: %s", strategy_name, e)
                continue
            except Exception as e:
                logger.error(f"Error in {strategy_name}: {e}")
                continue

        # Apply weighted voting to aggregate signals with regime detection
        interval = self.strategies[0].timeframe if self.strategies else "15m"
        regime = None  # Initialize for safety (previous refactor left this undefined in some paths)
        aggregated_signals = self.aggregate_signals_with_weights(all_signals, regime_df, interval)
        logger.info(f"Aggregated signals after voting: {len(aggregated_signals)}")

        # Cooldown: live parity path applies backtest-style filter in apply_live_pre_execution_filters
        if config is not None and getattr(config, "ENABLE_EXECUTION_HELPERS_PARITY", False):
            filtered_signals = aggregated_signals
            logger.info("Signals after cooldown filter: %d (parity: deferred to live filters)", len(filtered_signals))
        else:
            filtered_signals = self.filter_cooldown_signals(aggregated_signals, regime, config)
            logger.info(f"Signals after cooldown filter: {len(filtered_signals)}")
        logger.info(f"Backtest signal summary - Raw: {raw_signals} | After filters: {len(filtered_signals)}")

        # --- Paper-only Experiment B: Shadow Conviction Filter ---
        if getattr(self.config, "PAPER_SHADOW_CONVICTION_FILTER", False):
            try:
                threshold = getattr(self.config, "PAPER_SHADOW_CONVICTION_THRESHOLD", 0.45)
                kept_signals = []
                dropped = []
                kept_sample = []

                for signal in filtered_signals:
                    conviction_score = 0.5
                    components = {}

                    # Use real shadow conviction if ShadowRunner is attached
                    if self.shadow_runner is not None:
                        try:
                            exit_ctx = {}
                            market_ctx = {}

                            # Try to get richer context from the shadow methods for better conviction quality
                            try:
                                import pandas as pd

                                context_df = None

                                # 1. Prefer the current generation df if it has enough bars
                                context_df = None
                                if regime_df is not None and len(regime_df) >= 25:
                                    context_df = regime_df.tail(25).copy()
                                # 2. Next best: use actual recent price history we maintain
                                elif self._price_history.get(signal.symbol) and len(self._price_history[signal.symbol]) >= 15:
                                    recent_closes = self._price_history[signal.symbol][-25:]
                                    # Build a minimal OHLCV-like DataFrame from closes (high/low approximated)
                                    n = len(recent_closes)
                                    prices = recent_closes
                                    context_df = pd.DataFrame({
                                        'open': prices,
                                        'high': [p * 1.0006 for p in prices],
                                        'low': [p * 0.9994 for p in prices],
                                        'close': prices,
                                        'volume': [1000] * n
                                    })
                                else:
                                    # 3. Last resort: tiny synthetic window
                                    import numpy as np
                                    n = 25
                                    base = signal.price
                                    prices = [base * (1 + np.random.normal(0, 0.0012)) for _ in range(n)]
                                    context_df = pd.DataFrame({
                                        'open': prices,
                                        'high': [p * 1.0006 for p in prices],
                                        'low': [p * 0.9994 for p in prices],
                                        'close': prices,
                                        'volume': [1000] * n
                                    })

                                exit_ctx = self.shadow_runner._compute_exit_context(context_df, getattr(signal, 'regime', 'unknown'))
                                market_ctx = self.shadow_runner._compute_market_context(context_df, getattr(signal, 'regime', 'unknown'))
                            except Exception:
                                pass  # Fall back to empty context if context computation fails

                            conv_result = self.shadow_runner._compute_composite_conviction(
                                exit_ctx=exit_ctx,
                                market_ctx=market_ctx,
                                sizing_ctx={},
                                regime_name=getattr(signal, 'regime', 'unknown')
                            )
                            conviction_score = conv_result.get("composite_conviction", 0.5)
                            components = conv_result.get("conviction_components", {})
                        except Exception as conv_err:
                            logger.debug(f"[Experiment B] Shadow conviction failed for {signal.symbol}: {conv_err}")

                    if conviction_score < threshold:
                        dropped.append({
                            "symbol": signal.symbol,
                            "side": signal.side,
                            "conviction": round(conviction_score, 3),
                            "components": components
                        })
                    else:
                        kept_signals.append(signal)
                        if len(kept_sample) < 5:
                            kept_sample.append({
                                "symbol": signal.symbol,
                                "side": signal.side,
                                "conviction": round(conviction_score, 3)
                            })

                # Emit diagnostic for the filtering decision
                from trading_bot import observability
                if getattr(self.config, "ENABLE_RICH_OBSERVABILITY", False):
                    observability.log_rich_paper_signals(
                        signals=[],
                        signal_metadata={
                            "source": "shadow_experiment",
                            "experiment": "conviction_filter_b",
                            "threshold": threshold,
                            "kept_count": len(kept_signals),
                            "dropped_count": len(dropped),
                            "dropped_signals": dropped[:5],
                            "kept_sample": kept_sample
                        },
                        enabled=True,
                    )

                # Also write to dedicated experiment log
                from trading_bot.experiment_logger import log_experiment_event
                log_experiment_event("conviction_filter_b", {
                    "threshold": threshold,
                    "kept_count": len(kept_signals),
                    "dropped_count": len(dropped),
                    "dropped_signals": dropped[:5],
                    "kept_sample": kept_sample
                })

                logger.info(f"[Experiment B] Conviction filter applied: kept={len(kept_signals)}, dropped={len(dropped)}")
                filtered_signals = kept_signals

            except Exception as _exp_err:
                logger.debug(f"[Experiment B] Conviction filter non-fatal: {_exp_err}")

        return filtered_signals

    def filter_cooldown_signals(self, signals: List[Signal], regime: Optional[Dict[str, Any]] = None, config: Any = None) -> List[Signal]:
        """
        Filter out signals that are within the cooldown period for the same symbol.
        Cooldown is per-symbol (not per-side) to prevent rapid long/short flips.
        Uses regime-aware cooldowns from config.

        Args:
            signals: List of signals to filter
            regime: Optional regime dict for regime-aware cooldown selection

        Returns:
            Filtered list of signals respecting cooldown
        """
        filtered_signals = []

        # Determine cooldown based on regime
        if regime:
            vol_state = regime.get('vol_state', 'unknown')
            trend_state = regime.get('trend_state', 'unknown')

            # Select cooldown based on regime
            if vol_state == 'high' and trend_state == 'strong_trend':
                cooldown_minutes = config.REGIME_COOLDOWN_TRENDING_HIGH_VOL
            elif vol_state == 'high' and trend_state == 'ranging':
                cooldown_minutes = config.REGIME_COOLDOWN_HIGH_VOL_RANGING_ALT
            elif vol_state == 'high' and trend_state == 'weak_trend':
                cooldown_minutes = config.REGIME_COOLDOWN_HIGH_VOL_WEAK_TREND_ALT
            elif vol_state == 'medium' and trend_state == 'ranging':
                cooldown_minutes = config.REGIME_COOLDOWN_MEDIUM_RANGING
            elif vol_state == 'low' and trend_state == 'ranging':
                cooldown_minutes = config.REGIME_COOLDOWN_LOW_VOL_RANGING_ALT
            else:
                cooldown_minutes = (config.REGIME_COOLDOWN_DEFAULT_ALT if config is not None else 30)
        else:
            cooldown_minutes = (config.REGIME_COOLDOWN_DEFAULT_ALT if config is not None else 30)

        for signal in signals:
            # Per-strategy cooldown (not per-symbol) to allow multiple strategies to fire
            cooldown_key = (signal.symbol, signal.side, signal.strategy_name)
            last_signal_time = self._last_signal_time.get(cooldown_key)

            # If no prior signal, this signal is always allowed
            if last_signal_time is None:
                filtered_signals.append(signal)
                self._last_signal_time[cooldown_key] = signal.timestamp.timestamp() if signal.timestamp else time.time()
                continue

            # Check if signal is within cooldown period (per-strategy, not per-symbol)
            signal_time = signal.timestamp.timestamp() if signal.timestamp else time.time()
            time_since_last_signal = (signal_time - last_signal_time) / 60  # in minutes

            if time_since_last_signal >= cooldown_minutes:
                # Signal is outside cooldown, allow it
                filtered_signals.append(signal)
                # Update last signal time to this signal's timestamp
                self._last_signal_time[cooldown_key] = signal_time
            else:
                pass

        return filtered_signals

    def get_signal_summary(self, signals: List[Signal]) -> dict:
        """
        Get a summary of signals by strategy.

        Args:
            signals: List of signals to summarize

        Returns:
            Dict with strategy names and signal counts
        """
        summary = {}
        for signal in signals:
            name = signal.strategy_name
            if name not in summary:
                summary[name] = {"long": 0, "short": 0}
            if signal.side == "long":
                summary[name]["long"] += 1
            else:
                summary[name]["short"] += 1
        return summary

    def aggregate_signals_with_weights(
        self,
        signals: List[Signal],
        ohlc_data: Optional[pd.DataFrame] = None,
        interval: str = "15m"
    ) -> List[Signal]:
        """
        Aggregate signals using weighted voting with regime detection.

        Each strategy's signal is weighted by its configured weight.
        Signals are aggregated by symbol and direction, then the direction
        with the highest weighted vote is selected.

        Args:
            signals: List of raw signals from all strategies
            ohlc_data: Optional OHLC DataFrame for regime detection
            interval: Candle interval for regime detection (default: 15m)

        Returns:
            List of aggregated signals (one per symbol with strongest weighted vote)
        """
        # Detect regime and apply selector BEFORE filtering/grouping so weights
        # and enabled-strategy set match the current HMM label (incl. CB hold).
        regime = None
        cfg = getattr(self, "config", None)
        use_live_hmm = False
        try:
            if cfg is not None:
                use_live_hmm = bool(
                    getattr(cfg, "ENABLE_LIVE_HMM_REGIME", False)
                    or getattr(cfg, "enable_live_hmm_regime", False)
                )
        except Exception:
            pass

        if use_live_hmm and ohlc_data is not None:
            try:
                from .regime_service import get_live_regime_service

                svc = get_live_regime_service(cfg)
                hmm_reg = svc.refresh(ohlc_data, interval=interval)
                if hmm_reg and hmm_reg.get("regime"):
                    regime = dict(hmm_reg)
                    regime.setdefault("source", "live_hmm")
            except Exception as e:
                logger.debug(f"LiveRegimeService failed, falling back to legacy: {e}")

        if regime is None:
            try:
                if ohlc_data is not None:
                    regime = detect_regime(
                        ohlc_data,
                        logger,
                        interval,
                    )
            except Exception as e:
                logger.debug(f"Regime detection in aggregation failed (non-fatal): {e}")

        if regime is not None:
            self.current_regime = regime

        if regime is not None and _HAS_REGIME_SELECTOR:
            try:
                from trading_bot.selector_runtime import apply_live_selector

                apply_live_selector(self, regime)
            except Exception as _se:
                logger.debug("[SelectorWiring] selector non-fatal: %s", _se)

        from trading_bot.selector_runtime import filter_signals_for_selector

        signals = filter_signals_for_selector(signals, self)

        symbol_signals: dict[str, dict] = defaultdict(lambda: {"long": [], "short": []})
        for signal in signals:
            symbol_signals[signal.symbol][signal.side].append(signal)

        aggregated = []
        for symbol, sides in symbol_signals.items():
            # Apply regime-aware filtering
            if regime and regime.get('regime') != 'unknown' and cfg is not None:
                vol_state = regime.get('vol_state', 'medium')
                trend_state = regime.get('trend_state', 'ranging')
                regime_name = regime.get('regime', 'unknown')

                # Regime-aware confidence thresholds and strategy filtering
                min_confidence = cfg.REGIME_CONFIDENCE_DEFAULT
                disabled_strategies = []

                if vol_state == 'high':
                    if trend_state == 'strong_trend':
                        # High volatility + strong trend: only trend-following strategies
                        min_confidence = cfg.REGIME_CONFIDENCE_TRENDING_HIGH_VOL
                        disabled_strategies = ["Stoch", "Stochastic", "Retracement"]  # Disable mean-reversion and retracement
                        logger.debug(f"Regime {regime_name}: min_conf={min_confidence}, disabled mean-reversion")
                    elif trend_state == 'ranging':
                        # High volatility + ranging: only mean-reversion strategies
                        min_confidence = cfg.REGIME_CONFIDENCE_HIGH_VOL_RANGING_ALT
                        disabled_strategies = ["MA", "MACD"]  # Disable trend-following
                        logger.debug(f"Regime {regime_name}: min_conf={min_confidence}, disabled trend-following")
                    else:
                        # High volatility + weak trend: raise confidence threshold
                        min_confidence = cfg.REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND
                        logger.debug(f"Regime {regime_name}: min_conf={min_confidence}")
                elif vol_state == 'low' and trend_state == 'ranging':
                    # Low volatility + ranging: allow all strategies with lower threshold
                    min_confidence = cfg.REGIME_CONFIDENCE_LOW_VOL_RANGING
                    logger.debug(f"Regime {regime_name}: min_conf={min_confidence} (lenient)")
                else:
                    # Medium vol or weak trend: default threshold
                    min_confidence = cfg.REGIME_CONFIDENCE_DEFAULT
                    logger.debug(f"Regime {regime_name}: min_conf={min_confidence}")

                # Apply confidence filter
                symbol_signals[symbol]["long"] = [
                    s for s in symbol_signals[symbol]["long"]
                    if s.confidence >= min_confidence
                ]
                symbol_signals[symbol]["short"] = [
                    s for s in symbol_signals[symbol]["short"]
                    if s.confidence >= min_confidence
                ]

                # Disable specific strategies based on regime
                if disabled_strategies:
                    symbol_signals[symbol]["long"] = [
                        s for s in symbol_signals[symbol]["long"]
                        if not any(ds in s.strategy_name for ds in disabled_strategies)
                    ]
                    symbol_signals[symbol]["short"] = [
                        s for s in symbol_signals[symbol]["short"]
                        if not any(ds in s.strategy_name for ds in disabled_strategies)
                    ]

            long_weight = sum(
                self.strategy_weights.get(s.strategy_name, 1.0)
                for s in symbol_signals[symbol]["long"]
            )
            short_weight = sum(
                self.strategy_weights.get(s.strategy_name, 1.0)
                for s in symbol_signals[symbol]["short"]
            )

            # Only generate signal if weighted vote > 0 (at least one strategy voted)
            if long_weight > 0 and short_weight == 0:
                # Find the signal with highest weight to use as template
                strongest_signal = max(symbol_signals[symbol]["long"], key=lambda s: self.strategy_weights.get(s.strategy_name, 1.0))
                new_signal = Signal(
                    symbol=strongest_signal.symbol,
                    side="long",
                    timestamp=strongest_signal.timestamp,
                    price=strongest_signal.price,
                    size=getattr(strongest_signal, "size", 0.01) or 0.01,
                    confidence=getattr(strongest_signal, "confidence", 0.5),
                    strategy_name="MA_Crossover"  # Placeholder - will show combined
                )
                new_signal.strategy_name = f"Weighted_Vote(long={long_weight:.1f})"
                aggregated.append(new_signal)

            elif short_weight > 0 and long_weight == 0:
                strongest_signal = max(symbol_signals[symbol]["short"], key=lambda s: self.strategy_weights.get(s.strategy_name, 1.0))
                new_signal = Signal(
                    symbol=strongest_signal.symbol,
                    side="short",
                    timestamp=strongest_signal.timestamp,
                    price=strongest_signal.price,
                    size=getattr(strongest_signal, "size", 0.01) or 0.01,
                    confidence=getattr(strongest_signal, "confidence", 0.5),
                    strategy_name="MA_Crossover"
                )
                new_signal.strategy_name = f"Weighted_Vote(short={short_weight:.1f})"
                aggregated.append(new_signal)

            elif long_weight > 0 and short_weight > 0:
                # Both directions have votes - choose the stronger one
                if long_weight > short_weight:
                    strongest_signal = max(symbol_signals[symbol]["long"], key=lambda s: self.strategy_weights.get(s.strategy_name, 1.0))
                    new_signal = Signal(
                        symbol=strongest_signal.symbol,
                        side="long",
                        timestamp=strongest_signal.timestamp,
                        price=strongest_signal.price,
                        size=getattr(strongest_signal, "size", 0.01) or 0.01,
                        confidence=getattr(strongest_signal, "confidence", 0.5),
                        strategy_name="MA_Crossover"
                    )
                    new_signal.strategy_name = f"Weighted_Vote(long={long_weight:.1f}, short={short_weight:.1f})"
                    aggregated.append(new_signal)
                elif short_weight > long_weight:
                    strongest_signal = max(symbol_signals[symbol]["short"], key=lambda s: self.strategy_weights.get(s.strategy_name, 1.0))
                    new_signal = Signal(
                        symbol=strongest_signal.symbol,
                        side="short",
                        timestamp=strongest_signal.timestamp,
                        price=strongest_signal.price,
                        size=getattr(strongest_signal, "size", 0.01) or 0.01,
                        confidence=getattr(strongest_signal, "confidence", 0.5),
                        strategy_name="MA_Crossover"
                    )
                    new_signal.strategy_name = f"Weighted_Vote(long={long_weight:.1f}, short={short_weight:.1f})"
                    aggregated.append(new_signal)
                else:
                    # Tie - long wins by default
                    strongest_signal = max(symbol_signals[symbol]["long"], key=lambda s: self.strategy_weights.get(s.strategy_name, 1.0))
                    new_signal = Signal(
                        symbol=strongest_signal.symbol,
                        side="long",
                        timestamp=strongest_signal.timestamp,
                        price=strongest_signal.price,
                        size=getattr(strongest_signal, "size", 0.01) or 0.01,
                        confidence=getattr(strongest_signal, "confidence", 0.5),
                        strategy_name="MA_Crossover"
                    )
                    new_signal.strategy_name = f"Weighted_Vote(long={long_weight:.1f}, short={short_weight:.1f})"
                    aggregated.append(new_signal)

        return aggregated


def prepare_historical_df_for_replay(df, watchlist=None):
    """Minimal stub to unblock current per_candle_replay on this tree.

    The rich replay path (used by BASELINE-003) calls this early for basic
    column normalization / watchlist filtering / DatetimeIndex setup.
    """
    if watchlist is None:
        watchlist = ["BTC/USDT"]
    # Basic hygiene that the replay expects
    if "timestamp" in df.columns and not isinstance(df.index, pd.DatetimeIndex):
        df = df.set_index("timestamp")
    if not isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index().set_index("timestamp")
    df = df.sort_index()
    # Ensure common columns exist (the generator uses these)
    for col in ["open", "high", "low", "close", "volume"]:
        if col not in df.columns:
            df[col] = 0.0
    return df
