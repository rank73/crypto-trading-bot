"""
Live/paper execution adapter — bridges Signal objects to execution_helpers parity.

Applies regime-aware SL/TP (always) and optional full parity stack (Kelly, IL mult, anti-mart)
when enable_execution_helpers_parity is true.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from trading_bot.execution_helpers import (
    calculate_kelly_position_size_with_sizer,
    calculate_regime_aware_sl_tp_for_signal,
    calculate_slippage,
    get_trailing_stop_params,
)
from trading_bot.models import Signal
from trading_bot.strategies.helpers.regime_utils import (
    _map_hmm_label_to_regime_key,
    normalize_regime_key_for_sizing,
)

logger = logging.getLogger(__name__)


def resolve_account_balance(
    config: Any,
    risk_manager: Any,
    *,
    execution: Any = None,
) -> float:
    """Resolve account balance for sizing (execution equity > risk manager > config)."""
    if execution is not None:
        try:
            pnl = execution.get_pnl()
            if isinstance(pnl, dict):
                total = pnl.get("total_balance")
                if total is not None:
                    return float(total)
        except Exception:
            pass
        cash_fn = getattr(execution, "_resolve_cash_balance", None)
        if callable(cash_fn):
            try:
                return float(cash_fn())
            except Exception:
                pass
    bal = getattr(risk_manager, "balance", None)
    if bal is not None:
        return float(bal)
    return float(getattr(config, "BALANCE", getattr(config, "INITIAL_BALANCE", 10000)))


def _helpers_config_dict(config: Any) -> Dict[str, Any]:
    """Build dict shape expected by execution_helpers (yaml-style keys)."""
    if hasattr(config, "_yaml_config") and config._yaml_config:
        return config._yaml_config
    return {
        "exit_strategy": {
            "long": getattr(config, "EXIT_LONG_CONFIG", {}),
            "short": getattr(config, "EXIT_SHORT_CONFIG", {}),
            "default": {
                "stop_loss_pct": getattr(config, "EXIT_LONG_DEFAULT_SL", 0.05),
                "take_profit_pct": getattr(config, "EXIT_LONG_DEFAULT_TP", 0.10),
            },
        },
        "atr_exits": getattr(config, "ATR_EXITS", {}),
    }


def _resolve_regime_key(regime_info: Optional[Dict[str, Any]]) -> str:
    if not regime_info:
        return "bear_trend"
    if isinstance(regime_info, dict):
        if regime_info.get("hmm_label") is not None:
            return _map_hmm_label_to_regime_key(regime_info["hmm_label"])
        raw = regime_info.get("regime")
        if raw:
            return normalize_regime_key_for_sizing(raw)
    return "bear_trend"


def signal_to_helper_dict(signal: Signal, regime_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Convert live Signal to execution_helpers signal dict."""
    side = str(signal.side).upper()
    if side == "LONG":
        side = "LONG"
    elif side == "SHORT":
        side = "SHORT"
    else:
        side = "LONG" if side.lower() in ("long", "buy") else "SHORT"

    regime_key = _resolve_regime_key(regime_info)
    d: Dict[str, Any] = {
        "symbol": signal.symbol,
        "side": side,
        "price": signal.price,
        "size": signal.size,
        "confidence": signal.confidence,
        "strategy_name": signal.strategy_name,
        "strategy": signal.strategy_name,
        "timestamp": signal.timestamp,
        "regime": regime_info or {"regime": regime_key},
        "hmm_regime_label": (
            regime_info.get("hmm_label") if isinstance(regime_info, dict) else None
        ),
        "layer_regime": regime_key,
    }
    for attr in (
        "refinement_reasons",
        "native_runner_refinement_reasons",
        "has_native_richer_tags",
        "intelligence_size_multiplier",
        "layer_market_quality_score",
        "rich_market_quality_score",
        "adverse_momentum",
        "prior_candle_return",
        "trajectory_score",
        "structure_max_close",
        "structure_tp",
    ):
        val = getattr(signal, attr, None)
        if val is not None:
            d[attr] = val
    return d


def apply_regime_sl_tp_to_signal(
    signal: Signal,
    config: Any,
    regime_info: Optional[Dict[str, Any]] = None,
    entry_price: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Apply regime-aware stop-loss and take-profit to a live Signal.

    Always safe to call (paper, live, backtest parity). Does not resize.
    """
    price = entry_price or signal.price
    if price is None or price <= 0:
        return {"sl_tp_applied": False, "reason": "no_price"}

    helper = signal_to_helper_dict(signal, regime_info)
    helper["price"] = price
    use_regime = getattr(config, "USE_REGIME_ADAPTATION", True)
    cfg_dict = _helpers_config_dict(config)

    sl_tp = calculate_regime_aware_sl_tp_for_signal(
        signal=helper,
        use_regime_adaptation=use_regime,
        config=cfg_dict,
    )
    signal.stop_loss = sl_tp["stop_loss"]
    signal.take_profit = sl_tp["take_profit"]

    meta = {
        "sl_tp_applied": True,
        "stop_loss": signal.stop_loss,
        "take_profit": signal.take_profit,
        "sl_pct": sl_tp.get("sl_pct"),
        "tp_pct": sl_tp.get("tp_pct"),
        "regime_key": _resolve_regime_key(regime_info),
    }
    if sl_tp.get("exit_intelligence_reason"):
        meta["exit_intelligence_reason"] = sl_tp["exit_intelligence_reason"]
    return meta


def apply_execution_helpers_to_signal(
    signal: Signal,
    config: Any,
    account_balance: float,
    regime_info: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Full execution helpers parity: regime SL/TP + Kelly sizing + IL multiplier.

    Mutates signal in place. Returns audit meta dict.
    """
    meta = apply_regime_sl_tp_to_signal(signal, config, regime_info=regime_info)
    helper = signal_to_helper_dict(signal, regime_info)
    regime_key = meta.get("regime_key", _resolve_regime_key(regime_info))

    kelly_fraction = getattr(config, "RISK_PERCENTAGE", 1.0) / 100.0
    kelly_cfg = getattr(config, "KELLY_CONFIG", None) or getattr(config, "kelly_config", None)
    if kelly_cfg is None:
        from trading_bot.strategies.kelly_position_sizer import KellyConfig

        kelly_cfg = KellyConfig(
            kelly_fraction=0.25,
            regime_risk_multipliers=getattr(config, "POSITION_REGIME_MULTIPLIERS", {}),
        )

    position_value_usdt = calculate_kelly_position_size_with_sizer(
        kelly_fraction=kelly_fraction,
        account_balance=account_balance,
        regime=regime_key,
        kelly_config=kelly_cfg,
    )

    il_mult = getattr(signal, "intelligence_size_multiplier", None)
    if il_mult is not None and getattr(config, "ENABLE_BACKTESTER_PARITY_MODE", False):
        position_value_usdt *= float(il_mult)

    if signal.price and signal.price > 0:
        signal.size = position_value_usdt / signal.price

    meta.update(
        {
            "execution_helpers_applied": True,
            "kelly_position_value_usdt": position_value_usdt,
            "size": signal.size,
            "has_native_richer_tags": getattr(signal, "has_native_richer_tags", False),
        }
    )
    signal.execution_helpers_applied = True  # type: ignore[attr-defined]
    return meta


def evaluate_live_anti_martingale(
    signal: Signal,
    open_positions: Dict[str, Any],
    config: Any,
    fill_price: float,
) -> Optional[Dict[str, Any]]:
    """Evaluate anti-martingale scale-in (parity path). Returns add info or None."""
    am_cfg = getattr(config, "ANTI_MARTINGALE_LITE", {}) or {}
    if not am_cfg.get("enabled", False):
        return None

    from trading_bot.execution_helpers import check_and_apply_anti_martingale

    helper = signal_to_helper_dict(signal)
    helper["price"] = fill_price
    open_list = [
        {"position": pos, "trade": trade}
        for pos, trade in open_positions.items()
        if isinstance(pos, object)
    ]
    if not open_list:
        return None
    return check_and_apply_anti_martingale(
        signal=helper,
        open_positions=open_list,
        fill_price=fill_price,
        config=config,
        logger=logger,
    )


def apply_entry_slippage(
    fill_price: float,
    side: str,
    config: Any,
    regime_info: Optional[Dict[str, Any]] = None,
) -> float:
    """Apply regime-aware adverse slippage to entry fill (backtest parity)."""
    if not getattr(config, "USE_REGIME_ADAPTATION", True):
        return fill_price
    regime = regime_info if isinstance(regime_info, dict) else {}
    slip = calculate_slippage(
        regime,
        slippage_basis_pct=getattr(config, "SLIPPAGE_BASIS_PCT", 0.08),
        slippage_high_vol_multiplier=getattr(config, "SLIPPAGE_HIGH_VOL_MULTIPLIER", 1.5),
        slippage_extreme_vol_multiplier=getattr(config, "SLIPPAGE_EXTREME_VOL_MULTIPLIER", 2.0),
    )
    side_l = str(side).lower()
    if side_l in ("long", "buy"):
        return fill_price * (1 + slip)
    return fill_price * (1 - slip)


def trailing_params_for_regime(config: Any, regime_info: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """Trailing stop activation/trail distance as percentages for Position methods."""
    from trading_bot.execution_helpers import resolve_trailing_stop_exit_pcts

    regime = regime_info if isinstance(regime_info, dict) else {}
    return resolve_trailing_stop_exit_pcts(config, regime)