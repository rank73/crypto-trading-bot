"""Unit tests for Phase B regime selector (bear_trend / bear_chop wiring)."""

from pathlib import Path

import pytest

from scripts.research.regime_selector import (
    get_best_for_regime,
    get_selector_snapshot,
    map_hmm_to_regime,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS_YAML = PROJECT_ROOT / "experiments/configs/research/regime_to_best_cell.yaml"
LOGS_YAML = PROJECT_ROOT / "logs/research/regime_to_best_cell.yaml"

BEAR_TREND_CONFIG = "experiments/configs/research/research_bt_promoted_v1.yaml"
BEAR_CHOP_CONFIG = "experiments/configs/research/research_phaseb_opt_bc_v3_rap.yaml"


@pytest.fixture
def yaml_path() -> Path:
    """Prefer experiments yaml; fall back to logs copy."""
    if EXPERIMENTS_YAML.exists():
        return EXPERIMENTS_YAML
    if LOGS_YAML.exists():
        return LOGS_YAML
    pytest.skip("regime_to_best_cell.yaml not found")


def test_get_best_for_regime_bear_trend(yaml_path):
    best = get_best_for_regime("bear_trend", yaml_path=yaml_path)
    assert best["config_path"] == BEAR_TREND_CONFIG


def test_get_best_for_regime_bear_chop(yaml_path):
    best = get_best_for_regime("bear_chop", yaml_path=yaml_path)
    assert best["config_path"] == BEAR_CHOP_CONFIG


def test_map_hmm_to_regime_label_1_is_bear_trend():
    assert map_hmm_to_regime(1) == "bear_trend"


def test_get_selector_snapshot_includes_bear_trend(yaml_path):
    snap = get_selector_snapshot(yaml_path=yaml_path)
    assert "bear_trend" in snap
    assert snap["bear_trend"]["stochastic"]["config_path"] == BEAR_TREND_CONFIG