"""Regime selector — maps HMM regime to best validated config preset."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import yaml

logger = logging.getLogger(__name__)

CANONICAL_REGIMES = ["bear_chop", "bear_trend", "high_vol_chaos", "low_vol_ranging"]

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_YAML_PATH = _PROJECT_ROOT / "experiments" / "configs" / "research" / "regime_to_best_cell.yaml"
DEFAULT_YAML_PATH_FALLBACK = _PROJECT_ROOT / "logs" / "research" / "regime_to_best_cell.yaml"


def load_regime_to_best_cell(yaml_path: Optional[Path | str] = None) -> Dict[str, Any]:
    path = Path(yaml_path) if yaml_path else DEFAULT_YAML_PATH
    if not path.exists():
        candidates = [
            DEFAULT_YAML_PATH,
            DEFAULT_YAML_PATH_FALLBACK,
            Path("experiments/configs/research/regime_to_best_cell.yaml"),
            Path("logs/research/regime_to_best_cell.yaml"),
        ]
        for candidate in candidates:
            if candidate.exists():
                path = candidate
                break
        else:
            raise FileNotFoundError(
                f"regime_to_best_cell.yaml not found at {path} or fallbacks"
            )
    with open(path) as handle:
        data = yaml.safe_load(handle)
    if isinstance(data, dict):
        data = {k: v for k, v in data.items() if not str(k).startswith("#")}
    return data


def map_hmm_to_regime(hmm_label: Any) -> str:
    try:
        label = int(hmm_label) if hmm_label is not None else None
    except (TypeError, ValueError):
        label = None
    if label is None or label < 0 or label > 3:
        return "low_vol_ranging"
    return {0: "bear_chop", 1: "bear_trend", 2: "high_vol_chaos", 3: "low_vol_ranging"}[label]


def get_best_for_regime(
    regime: str,
    strat_family: str = "stochastic",
    yaml_path: Optional[Path | str] = None,
) -> Dict[str, Any]:
    data = load_regime_to_best_cell(yaml_path)
    regime = regime.lower().strip()
    if regime not in data:
        logger.warning("Unknown regime %s, falling back to low_vol_ranging", regime)
        regime = "low_vol_ranging"
    family = strat_family.lower()
    entry = data.get(regime, {}).get(family) or data.get(regime, {}).get("stochastic")
    if not entry:
        return {
            "config_path": "experiments/configs/paper_stoch_minimal_v0.yaml",
            "utility": 0.0,
            "status": "fallback",
            "recommendation": "adopt_paper_anchor",
            "non_rigid": 0,
            "LV_status": "unknown",
            "note": "selector fallback",
        }
    cp = entry.get("best_config", entry.get("config_path", "experiments/configs/paper_stoch_minimal_v0.yaml"))
    return {
        "config_path": cp,
        "utility": entry.get("utility", 0.0),
        "status": entry.get("status", "unknown"),
        "recommendation": entry.get("recommendation", "continue_iterating"),
        "non_rigid": entry.get("non_rigid", 0),
        "non_rigid_desc": entry.get("non_rigid_desc", ""),
        "LV_status": entry.get("LV_status", ""),
        "note": entry.get("note", ""),
        "strat": entry.get("strat", family),
    }


def get_selector_snapshot(yaml_path: Optional[Path | str] = None) -> Dict[str, Dict[str, Any]]:
    snap: Dict[str, Dict[str, Any]] = {}
    for reg in CANONICAL_REGIMES:
        snap[reg] = {
            "stochastic": get_best_for_regime(reg, "stochastic", yaml_path),
            "stochrsi": get_best_for_regime(reg, "stochrsi", yaml_path)
            if reg in ("bear_chop", "high_vol_chaos")
            else None,
        }
    return snap


def recommend_for_paper_test(
    hmm_label: Any,
    strat_family: str = "stochastic",
) -> Tuple[str, Dict[str, Any]]:
    regime = map_hmm_to_regime(hmm_label)
    return regime, get_best_for_regime(regime, strat_family)