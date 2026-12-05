#!/usr/bin/env python3
"""
Phase B: Regime Selector from SCRE Wave1 best_cell.yaml

Maps HMM regime label (or canonical name) -> best validated config + one-knob params for stochastic family (and stochrsi where non-rigid approved).

Source of truth: experiments/configs/research/regime_to_best_cell.yaml (committable; fallback logs/research/)
Usage in Phase B:
- Integration: in StrategyManager / TradeEngine, use current HMM label to select preset/config path.
- Paper tests: load best for candidate runs + shadow.
- Constraints: one-knob default; non_rigid only where flagged (via Innovator+Validator); LV gates pre-live.

Supports:
- map_hmm_label_to_regime (re-export from regime_utils for canonical)
- get_best_for_regime(regime_name, strat_family='stochastic')
- get_selector_snapshot() for logging/audit
- recommend_config_path(...) for harness/paper runs

All autonomous per SCRE charter. No live without Phase B gates + hvc re-gate.
"""

from __future__ import annotations
import yaml
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
import logging

logger = logging.getLogger(__name__)

# Canonical regimes from HMM (consistent with regime_utils.map_hmm_label_to_regime)
CANONICAL_REGIMES = ['bear_chop', 'bear_trend', 'high_vol_chaos', 'low_vol_ranging']

_PROJECT_ROOT = Path(__file__).parent.parent.parent
DEFAULT_YAML_PATH = _PROJECT_ROOT / "experiments" / "configs" / "research" / "regime_to_best_cell.yaml"
DEFAULT_YAML_PATH_FALLBACK = _PROJECT_ROOT / "logs" / "research" / "regime_to_best_cell.yaml"

def load_regime_to_best_cell(yaml_path: Optional[Path | str] = None) -> Dict[str, Any]:
    """Load the clean Wave1 final selector source."""
    path = Path(yaml_path) if yaml_path else DEFAULT_YAML_PATH
    if not path.exists():
        # Prefer committable experiments path; fallback to logs/research snapshot
        candidates = [
            DEFAULT_YAML_PATH,
            DEFAULT_YAML_PATH_FALLBACK,
            Path("experiments/configs/research/regime_to_best_cell.yaml"),
            Path("logs/research/regime_to_best_cell.yaml"),
        ]
        for c in candidates:
            if c.exists():
                path = c
                break
        else:
            raise FileNotFoundError(f"regime_to_best_cell.yaml not found at {path} or fallbacks. Run Wave1 synth first.")
    with open(path) as f:
        data = yaml.safe_load(f)
    # Strip comments in header if present as top-level
    if isinstance(data, dict) and any(k.startswith('#') for k in list(data.keys()) if isinstance(k, str)):
        data = {k: v for k, v in data.items() if not str(k).startswith('#')}
    return data

def map_hmm_to_regime(hmm_label: Any) -> str:
    """Lightweight re-map (prefer import from trading_bot.strategies.helpers.regime_utils)."""
    try:
        label = int(hmm_label) if hmm_label is not None else None
    except (ValueError, TypeError):
        label = None
    if label is None or label < 0 or label > 3:
        return 'low_vol_ranging'  # conservative default (matches prior behavior)
    return {
        0: 'bear_chop',
        1: 'bear_trend',
        2: 'high_vol_chaos',
        3: 'low_vol_ranging',
    }[label]

def get_best_for_regime(
    regime: str,
    strat_family: str = 'stochastic',
    yaml_path: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """
    Return best config recommendation for (regime, strat).
    Returns dict with: config_path, utility, status, recommendation, non_rigid, non_rigid_desc, LV_status, note
    """
    data = load_regime_to_best_cell(yaml_path)
    regime = regime.lower().strip()
    if regime not in data:
        logger.warning(f"Unknown regime {regime}, falling back to low_vol_ranging")
        regime = 'low_vol_ranging'
    family = strat_family.lower()
    entry = data.get(regime, {}).get(family) or data.get(regime, {}).get('stochastic')
    if not entry:
        # absolute minimal fallback
        return {
            'config_path': 'experiments/configs/paper_stoch_minimal_v0.yaml',
            'utility': 0.0,
            'status': 'fallback',
            'recommendation': 'adopt_paper_anchor',
            'non_rigid': 0,
            'LV_status': 'unknown',
            'note': 'selector fallback; Wave1 not fully loaded'
        }
    # normalize keys for downstream (paper harness expects relative to experiments/configs often)
    cp = entry.get('best_config', entry.get('config_path', 'experiments/configs/paper_stoch_minimal_v0.yaml'))
    return {
        'config_path': cp,
        'utility': entry.get('utility', 0.0),
        'status': entry.get('status', 'unknown'),
        'recommendation': entry.get('recommendation', 'continue_iterating'),
        'non_rigid': entry.get('non_rigid', 0),
        'non_rigid_desc': entry.get('non_rigid_desc', ''),
        'LV_status': entry.get('LV_status', ''),
        'note': entry.get('note', ''),
        'strat': entry.get('strat', family),
    }

def get_selector_snapshot(yaml_path: Optional[Path | str] = None) -> Dict[str, Dict[str, Any]]:
    """Full snapshot of all regime.best for audit/logging in paper runs."""
    data = load_regime_to_best_cell(yaml_path)
    snap = {}
    for reg in CANONICAL_REGIMES:
        snap[reg] = {
            'stochastic': get_best_for_regime(reg, 'stochastic', yaml_path),
            'stochrsi': get_best_for_regime(reg, 'stochrsi', yaml_path) if reg in ('bear_chop', 'high_vol_chaos') else None,
        }
    return snap

def recommend_for_paper_test(
    hmm_label: Any,
    strat_family: str = 'stochastic',
) -> Tuple[str, Dict[str, Any]]:
    """Convenience: given live/backtest hmm_label, return (regime, best_dict) for candidate paper run."""
    regime = map_hmm_to_regime(hmm_label)
    best = get_best_for_regime(regime, strat_family)
    return regime, best

def main():
    import json
    print("Phase B Regime Selector (Wave1 SCRE source)")
    data = load_regime_to_best_cell()
    print("Loaded regimes:", list(data.keys()))
    snap = get_selector_snapshot()
    print(json.dumps(snap, indent=2, default=str)[:2000])
    print("\nExample: bear_chop.stochastic ->", get_best_for_regime('bear_chop', 'stochastic')['config_path'])
    print("HMM label 1 (bear_trend) ->", recommend_for_paper_test(1))

if __name__ == "__main__":
    main()
