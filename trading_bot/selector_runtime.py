"""
Live regime selector runtime — apply per-HMM config + allocation during paper soak.

Loads regime_to_best_cell.yaml picks, merges regime_strategy_allocation weights,
and hot-reloads stochastic parameters from the selected preset yaml.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional, Set

logger = logging.getLogger(__name__)

ALLOC_KEY_TO_STRATEGY_NAME: Dict[str, str] = {
    "stochastic": "Stochastic",
    "rsi": "RSI",
    "rsi_mean_reversion": "RSI",
    "stochrsi": "StochRSI",
    "ma": "MA_Crossover",
    "macd": "MACD",
}

_STOCH_PARAM_KEYS = (
    "k_period",
    "d_period",
    "oversold_level",
    "overbought_level",
    "stochastic_oversold_level",
    "stochastic_overbought_level",
)


@dataclass
class SelectorApplyResult:
    applied: bool = False
    regime: Optional[str] = None
    hmm_label: Optional[int] = None
    config_path: Optional[str] = None
    enabled_strategies: list = field(default_factory=list)
    weights: Dict[str, float] = field(default_factory=dict)
    reason: Optional[str] = None


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def resolve_regime_name(regime: Optional[Dict[str, Any]]) -> Optional[str]:
    if not regime:
        return None
    try:
        from trading_bot.regime_selector import map_hmm_to_regime

        hmm = regime.get("hmm_label")
        if hmm is not None:
            return map_hmm_to_regime(hmm)
    except Exception:
        pass
    name = regime.get("regime")
    return str(name) if name else None


def load_preset_yaml(config_path: str) -> Dict[str, Any]:
    import yaml

    pth = Path(config_path)
    if not pth.is_absolute():
        pth = _project_root() / config_path
    if not pth.exists():
        return {}
    with open(pth) as handle:
        data = yaml.safe_load(handle) or {}
    return data if isinstance(data, dict) else {}


def _manager_strategy_names(manager: Any) -> Set[str]:
    return {s.get_name() for s in getattr(manager, "strategies", []) or []}


def _apply_stochastic_params(strategy: Any, preset: Dict[str, Any], regime_name: str) -> None:
    """Hot-reload stochastic knobs from selected preset yaml."""
    params: Dict[str, Any] = {}
    for key in ("k_period", "d_period", "stochastic_oversold_level", "stochastic_overbought_level"):
        if preset.get(key) is not None:
            params[key] = preset[key]

    rap = preset.get("regime_adaptive_params") or {}
    regime_block = rap.get(regime_name) or {}
    stoch_block = regime_block.get("stochastic") or {}
    params.update(stoch_block)

    if not params:
        return

    mapping = {
        "k_period": "k_period",
        "d_period": "d_period",
        "oversold_level": "oversold_level",
        "overbought_level": "overbought_level",
        "stochastic_oversold_level": "oversold_level",
        "stochastic_overbought_level": "overbought_level",
    }
    changed = []
    for src, attr in mapping.items():
        if src not in params or params[src] is None:
            continue
        val = params[src]
        if getattr(strategy, attr, None) != val:
            setattr(strategy, attr, val)
            cfg = getattr(strategy, "config", None)
            if cfg is not None and hasattr(cfg, attr):
                setattr(cfg, attr, val)
            changed.append(f"{attr}={val}")
    if changed:
        logger.info("[SelectorWiring] stoch params %s: %s", regime_name, ", ".join(changed))


def apply_live_selector(manager: Any, regime: Optional[Dict[str, Any]]) -> SelectorApplyResult:
    """
    Apply regime selector pick to a live StrategyManager.

    Updates weights, enabled strategy set, stochastic params, and observability fields.
    """
    result = SelectorApplyResult()
    cfg = getattr(manager, "config", None)
    if cfg is None or not bool(getattr(cfg, "ENABLE_REGIME_SELECTOR", False)):
        result.reason = "selector_disabled"
        return result
    if regime is None:
        result.reason = "no_regime"
        return result

    try:
        from trading_bot.regime_selector import get_best_for_regime
    except Exception as err:
        result.reason = f"selector_import_failed:{err}"
        return result

    regime_name = resolve_regime_name(regime)
    if not regime_name:
        result.reason = "no_regime_name"
        return result

    hmm_label = regime.get("hmm_label")
    try:
        hmm_label = int(hmm_label) if hmm_label is not None else None
    except (TypeError, ValueError):
        hmm_label = None

    selector_best = get_best_for_regime(regime_name, "stochastic")
    chosen_config_path = str(selector_best.get("config_path") or "")
    result.regime = regime_name
    result.hmm_label = hmm_label
    result.config_path = chosen_config_path

    logger.info(
        "[SelectorWiring] HMM label=%s -> regime=%s config=%s util=%s",
        hmm_label,
        regime_name,
        chosen_config_path,
        selector_best.get("utility"),
    )

    preset = load_preset_yaml(chosen_config_path) if chosen_config_path else {}
    alloc_section = preset.get("regime_strategy_allocation") or {}
    active_alloc = alloc_section.get(regime_name) or alloc_section.get("default") or {}
    if not active_alloc:
        result.reason = "no_allocation_in_preset"
        return result

    enabled_keys = list(active_alloc.get("enabled_strategies") or [])
    weights_cfg = active_alloc.get("weights", {}) or {}
    manager_names = _manager_strategy_names(manager)

    enabled_manager_names: Set[str] = set()
    new_weights: Dict[str, float] = {}
    for key in enabled_keys:
        mname = ALLOC_KEY_TO_STRATEGY_NAME.get(str(key).lower(), str(key))
        if mname in manager_names:
            enabled_manager_names.add(mname)
        w = float(weights_cfg.get(key, weights_cfg.get(str(key).lower(), 1.0)) or 0.0)
        if mname:
            new_weights[mname] = w

    # Zero-out strategies not enabled for this regime; keep bundle intact.
    for strategy in getattr(manager, "strategies", []) or []:
        name = strategy.get_name()
        if name in enabled_manager_names:
            manager.strategy_weights[name] = float(new_weights.get(name, 1.0))
        else:
            manager.strategy_weights[name] = 0.0

    for mname, w in new_weights.items():
        manager.strategy_weights[mname] = w

    manager._regime_strategy_alloc = dict(active_alloc)
    manager._last_selector_config = chosen_config_path
    manager._last_selector_regime = regime_name
    manager._selector_enabled_strategy_names = enabled_manager_names
    manager._selector_active_weights = dict(manager.strategy_weights)

    for strategy in getattr(manager, "strategies", []) or []:
        if strategy.get_name() == "Stochastic":
            _apply_stochastic_params(strategy, preset, regime_name)

    result.applied = True
    result.enabled_strategies = sorted(enabled_manager_names)
    result.weights = {k: manager.strategy_weights.get(k, 0.0) for k in result.enabled_strategies}
    logger.info(
        "[SelectorWiring] live apply regime=%s enabled=%s weights=%s",
        regime_name,
        result.enabled_strategies,
        result.weights,
    )
    return result


def filter_signals_for_selector(signals: list, manager: Any) -> list:
    """Drop signals from strategies disabled by the active selector allocation."""
    enabled: Optional[Set[str]] = getattr(manager, "_selector_enabled_strategy_names", None)
    if not enabled:
        return list(signals or [])
    return [s for s in signals or [] if getattr(s, "strategy_name", None) in enabled]