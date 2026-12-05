"""
Strategy Factory / Preset System (Phase 0 of Architectural Unification).

Purpose:
- Provide a single place to choose between "legacy_baseline" (exact current 5-oscillator
  construction for the sacred max_volume.yaml path) and "modern_runners_rich" (the future
  path that will use the decoupled vectorized core + full richer config / per_candle / IL).
- In Phase 0 the modern preset still routes through the legacy construction so there is
  *zero* behavior change for any run.
- This gives us the dual-path mechanism cleanly, with the factory as the only place that
  will later grow the "modern" implementation.

Non-negotiable:
- The "legacy_baseline" preset must reproduce the exact current behavior of the
  build_strategy_manager logic in scripts/run_paper_diagnostic_collection.py (and the
  near-identical variants in per_candle_replay.py / diagnose scripts / main.py).
  This guarantees the sacred max_volume baseline remains bit-for-bit unchanged.

See the approved session plan.md (Phase 0 sub-plan) for full context, verification
requirements, and how this sets up later phases.
"""

from __future__ import annotations

from typing import Any, Optional, List

# We import inside the functions to avoid circular imports at module load time
# and to keep the factory as a thin decision point.

def get_strategies_for_config(
    config: Any,
    risk_manager: Any = None,
    preset: Optional[str] = None,
    max_visibility: bool = False,
) -> List[Any]:
    """
    Return the list of Strategy instances appropriate for the given config.

    preset:
        - None (default): auto-select based on richer config presence
          (intelligence_layer.enabled + regime_adaptive_params sympathy sections).
        - "legacy_baseline": Force the exact current legacy 5-oscillator path.
          This is the sacred path for max_volume.yaml and plain volume baselines.
        - "modern_runners_rich": The new path (in Phase 0 this still returns the
          legacy list for safety; in Phase 2+ it will return runner-based / state-native
          adapters that consume full richer context).

    The caller is still responsible for:
        StrategyManager(strategies=the_list, ...)
        TradeEngine(..., strategy=the_sm, ...)

    This factory only decides *what* strategies to instantiate.
    """
    explicit_preset = preset or getattr(config, "STRATEGY_PRESET", None) or getattr(
        config, "strategy_preset", None
    )
    selector_enabled = bool(getattr(config, "ENABLE_REGIME_SELECTOR", False))

    if preset is None and explicit_preset:
        preset = str(explicit_preset)
    elif preset is None and selector_enabled:
        preset = "stoch_rsi_ens"
    elif preset is None and _is_stoch_only_allocation(config):
        preset = "stoch_minimal"

    if preset is None:
        # Phase 0+ auto-detect
        il_cfg = getattr(config, "intelligence_layer", None)
        if isinstance(il_cfg, dict):
            il_enabled = il_cfg.get("enabled", False)
        else:
            il_enabled = getattr(il_cfg, "enabled", False) if il_cfg else False

        rap = getattr(config, "regime_adaptive_params", None) or {}
        has_richer_sympathy = bool(rap)  # presence of the detailed sympathy sections

        if il_enabled and has_richer_sympathy:
            preset = "modern_runners_rich"
        else:
            preset = "legacy_baseline"

    if preset == "legacy_baseline":
        return _build_legacy_baseline(config, risk_manager, max_visibility=max_visibility)

    if preset == "stoch_minimal":
        return _build_stoch_minimal(config, risk_manager)

    if preset == "stoch_rsi_ens":
        return _build_stoch_rsi_ens(config, risk_manager)

    if preset == "modern_runners_rich":
        # Phase 0: still return the exact legacy list.
        # This guarantees zero behavior change while we build the real modern path
        # in Phase 1 (decoupling) and Phase 2 (swap what this preset returns).
        # Later phases will replace the body below with runner-based construction
        # that passes per_candle_context + full richer config sections.
        return _build_legacy_baseline(config, risk_manager, max_visibility=max_visibility)

    raise ValueError(f"Unknown strategy preset: {preset}")


def _is_stoch_only_allocation(config: Any) -> bool:
    """True when every regime enables only stochastic (ABL-004 / paper_stoch_minimal)."""
    rsa = getattr(config, "REGIME_STRATEGY_ALLOCATION", None) or getattr(
        config, "regime_strategy_allocation", None
    ) or {}
    if not isinstance(rsa, dict) or not rsa:
        return False
    for _regime, alloc in rsa.items():
        if not isinstance(alloc, dict):
            return False
        enabled = alloc.get("enabled_strategies") or []
        if not enabled or set(enabled) != {"stochastic"}:
            return False
    return True


def _stoch_strategy_config(config: Any) -> Any:
    """Wire YAML stoch OS/OB into StrategyConfig fields StochasticStrategy actually reads.

    Wave 1 PR6: StochasticStrategy uses oversold_level/overbought_level (not only
    stochastic_* aliases). Defaults without this were RSI-ish 30/70.
    """
    from trading_bot.config import StrategyConfig as _StrategyConfig

    os_level = float(getattr(config, "STOCH_OVERSOLD", 20))
    ob_level = float(getattr(config, "STOCH_OVERBOUGHT", 80))
    return _StrategyConfig(
        k_period=config.STOCH_K_PERIOD,
        d_period=config.STOCH_D_PERIOD,
        oversold_level=os_level,
        overbought_level=ob_level,
        stochastic_oversold_level=os_level,
        stochastic_overbought_level=ob_level,
        watchlist=config.WATCHLIST,
        timeframe=config.TIMEFRAME,
    )


def _attach_full_config(strategy: Any, config: Any) -> Any:
    """Attach bot Config so runners can read RAP / regime_adaptive_params."""
    strategy.full_config = config
    return strategy


def _build_stoch_minimal(config: Any, risk_manager: Any) -> List[Any]:
    """Champion path: single stochastic strategy (matches harness/backtest)."""
    from trading_bot.strategies.stochastic import StochasticStrategy

    stoch = StochasticStrategy(
        config=_stoch_strategy_config(config),
        risk_manager=risk_manager,
    )
    return [_attach_full_config(stoch, config)]


def _build_stoch_rsi_ens(config: Any, risk_manager: Any) -> List[Any]:
    """Selector champion path: stochastic + RSI ensemble voting at signal aggregation."""
    from trading_bot.strategies.rsi import RSIStrategy
    from trading_bot.strategies.stochastic import StochasticStrategy
    from trading_bot.config import StrategyConfig as _StrategyConfig

    stoch = StochasticStrategy(
        config=_stoch_strategy_config(config),
        risk_manager=risk_manager,
    )
    rsi = RSIStrategy(
        config=_StrategyConfig(
            rsi_period=config.RSI_PERIOD,
            oversold_level=float(getattr(config, "RSI_OVERSOLD", 30)),
            overbought_level=float(getattr(config, "RSI_OVERBOUGHT", 70)),
            watchlist=config.WATCHLIST,
            timeframe=config.TIMEFRAME,
        ),
        risk_manager=risk_manager,
    )
    return [
        _attach_full_config(stoch, config),
        _attach_full_config(rsi, config),
    ]


def _build_legacy_baseline(
    config: Any,
    risk_manager: Any,
    max_visibility: bool = False,
) -> List[Any]:
    """
    Faithful reproduction of the exact legacy construction logic that was previously
    duplicated in:
      - scripts/run_paper_diagnostic_collection.py:build_strategy_manager
      - scripts/per_candle_replay.py:build_strategy_manager
      - main.py (run_trading path)
      - diagnose scripts

    This function must continue to produce bit-identical Strategy instances for any
    given config when called with preset="legacy_baseline".

    If you change the 5 legacy classes or the get_diagnostic_strategy_config behavior,
    you must also update this reproduction (or better: refactor the original builder
    to be the single source and have this delegate to it for the legacy preset).
    """
    # Local import to keep top-level clean and avoid early cycles
    from trading_bot.strategies.ma_crossover import MovingAverageCrossoverStrategy
    from trading_bot.strategies.rsi import RSIStrategy
    from trading_bot.strategies.stochastic import StochasticStrategy
    from trading_bot.strategies.stochrsi import StochRSIStrategy
    from trading_bot.strategies.macd import MACDStrategy
    from trading_bot.config import StrategyConfig as _StrategyConfig  # type: ignore

    StrategyConfig = _StrategyConfig

    ma_overrides: dict[str, Any] = {}
    rsi_overrides: dict[str, Any] = {}
    stoch_overrides: dict[str, Any] = {}
    stochrsi_overrides: dict[str, Any] = {}

    if max_visibility:
        # Same overrides as the original diagnostic builder
        ma_overrides = {"min_crossover_pct": 0.008}
        rsi_overrides = {"oversold_level": 36, "overbought_level": 64}
        stoch_overrides = {"stochastic_oversold_level": 26, "stochastic_overbought_level": 74}
        stochrsi_overrides = {"stochrsi_oversold_level": 26, "stochrsi_overbought_level": 74}

    # Exact reproduction of the list construction from the diagnostic collection script
    # (and the near-identical versions in the other scripts).
    strategies: List[Any] = [
        MovingAverageCrossoverStrategy(
            config=StrategyConfig(
                short_period=config.SHORT_PERIOD,
                long_period=config.LONG_PERIOD,
                watchlist=config.WATCHLIST,
                timeframe=config.TIMEFRAME,
                **ma_overrides
            ),
            risk_manager=risk_manager
        ),
        RSIStrategy(
            config=StrategyConfig(
                rsi_period=config.RSI_PERIOD,
                watchlist=config.WATCHLIST,
                timeframe=config.TIMEFRAME,
                **rsi_overrides
            ),
            risk_manager=risk_manager
        ),
        StochasticStrategy(
            config=StrategyConfig(
                k_period=config.STOCH_K_PERIOD,
                d_period=config.STOCH_D_PERIOD,
                watchlist=config.WATCHLIST,
                timeframe=config.TIMEFRAME,
                **stoch_overrides
            ),
            risk_manager=risk_manager
        ),
        StochRSIStrategy(
            config=StrategyConfig(
                stochrsi_rsi_period=config.STOCHRSI_RSI_PERIOD,
                stochrsi_k_period=config.STOCHRSI_K_PERIOD,
                stochrsi_d_period=config.STOCHRSI_D_PERIOD,
                watchlist=config.WATCHLIST,
                timeframe=config.TIMEFRAME,
                **stochrsi_overrides
            ),
            risk_manager=risk_manager
        ),
        MACDStrategy(
            config=StrategyConfig(
                macd_fast_period=config.MACD_FAST_PERIOD,
                macd_slow_period=config.MACD_SLOW_PERIOD,
                macd_signal_period=config.MACD_SIGNAL_PERIOD,
                watchlist=config.WATCHLIST,
                timeframe=config.TIMEFRAME
            ),
            risk_manager=risk_manager
        ),
    ]

    return strategies


# Convenience for the common case in diagnostic scripts.
def build_strategy_manager(
    config: Any,
    risk_manager: Any = None,
    max_visibility: bool = False,
    preset: Optional[str] = None,
) -> Any:
    """
    Back-compat / convenience wrapper that returns a StrategyManager using the factory.

    This lets the existing call sites in run_paper_diagnostic_collection.py etc.
    be updated with a one-line change while keeping the rest of their logic intact.
    """
    from trading_bot.strategy_manager import StrategyManager

    strategies = get_strategies_for_config(
        config,
        risk_manager=risk_manager,
        preset=preset,
        max_visibility=max_visibility,
    )

    return StrategyManager(
        strategies=strategies,
        signal_cooldown_minutes=getattr(config, "SIGNAL_COOLDOWN_MINUTES", 0),
        watchlist=getattr(config, "WATCHLIST", None),
    )