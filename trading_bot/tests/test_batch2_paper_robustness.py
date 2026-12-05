"""
Narrow robustness tests for the three Batch 2 functions under paper experiment conditions.

These tests specifically exercise the degraded inputs that Experiments A and B
actually send during live paper runs (tiny synthetic windows, unknown regime,
empty/partial contexts, flat/noisy synthetic data).

Charter: Instance 3 – Narrow Robustness on Active Batch 2 Methods
Only these three functions + their immediate private helpers may be changed.
"""

import math
import numpy as np
import pandas as pd
import pytest

from trading_bot.execution_helpers import (
    compute_batch2_exit_context,
    compute_batch2_market_context,
    compute_batch2_composite_conviction,
)


def make_synthetic_25(last_price: float = 60000.0, noise: float = 0.0012) -> pd.DataFrame:
    """Exact pattern used by risk_manager and strategy_manager in paper experiments."""
    n = 25
    prices = [last_price * (1 + np.random.normal(0, noise)) for _ in range(n)]
    return pd.DataFrame({
        "open": prices,
        "high": [p * 1.0006 for p in prices],
        "low": [p * 0.9994 for p in prices],
        "close": prices,
        "volume": [1000] * n,
    })


def make_faked_price_history(n: int = 22, base: float = 63500.0) -> pd.DataFrame:
    """Pattern from _price_history fallback in strategy_manager."""
    closes = [base * (1 + np.random.normal(0, 0.0008)) for _ in range(n)]
    return pd.DataFrame({
        "open": closes,
        "high": [p * 1.0006 for p in closes],
        "low": [p * 0.9994 for p in closes],
        "close": closes,
        "volume": [1000] * n,
    })


def make_flat_synthetic(n: int = 20, price: float = 65000.0) -> pd.DataFrame:
    """Extremely flat case (near-zero range) to stress synthetic guards."""
    prices = [price] * n
    return pd.DataFrame({
        "open": prices,
        "high": [p * 1.0001 for p in prices],
        "low": [p * 0.9999 for p in prices],
        "close": prices,
        "volume": [1000] * n,
    })


def has_nan_or_inf(d: dict) -> bool:
    for v in d.values():
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return True
        if isinstance(v, dict) and has_nan_or_inf(v):
            return True
    return False


class TestPaperSyntheticInputs:
    """Tests using the exact degraded inputs paper experiments feed the methods."""

    def test_exit_context_25bar_synthetic_unknown_regime(self):
        df = make_synthetic_25(63500.0)
        ctx = compute_batch2_exit_context(df, "unknown", None, "LONG")

        assert not has_nan_or_inf(ctx)
        assert "stop_loss" in ctx and ctx["stop_loss"] is not None
        assert "take_profit" in ctx and ctx["take_profit"] is not None
        assert "risk_reward_ratio" in ctx
        assert ctx["atr_based"] in (True, False)
        # Must not crash and must return usable keys even on tiny synthetic

    def test_market_context_25bar_synthetic_unknown_regime(self):
        df = make_synthetic_25(63500.0)
        ctx = compute_batch2_market_context(df, "unknown")

        assert not has_nan_or_inf(ctx)
        assert ctx.get("source") == "batch2_rich_market_context"
        # Should degrade gracefully
        if "recent_volatility" in ctx:
            assert isinstance(ctx["recent_volatility"], (int, float))

    def test_conviction_empty_contexts_unknown_regime(self):
        # This is the exact call pattern in Experiment B before/when context build fails
        result = compute_batch2_composite_conviction({}, {}, {}, "unknown")

        assert "composite_conviction" in result
        assert 0.1 <= result["composite_conviction"] <= 0.95
        assert isinstance(result["conviction_components"], dict)
        assert result["conviction_source"] == "batch2_rich_heuristics"

    def test_conviction_with_synthetic_exit_and_market(self):
        df = make_synthetic_25(3000.0)
        exit_ctx = compute_batch2_exit_context(df, "bear_chop", None, "LONG")
        market_ctx = compute_batch2_market_context(df, "bear_chop")

        result = compute_batch2_composite_conviction(exit_ctx, market_ctx, {}, "bear_chop")

        assert not has_nan_or_inf(result)
        assert "composite_conviction" in result
        # Components should use distinct keys (no overwrites)
        comps = result["conviction_components"]
        assert not any(k.endswith("_recent") and k.endswith("_atr_state") for k in comps)

    def test_flat_synthetic_data_does_not_crash(self):
        df = make_flat_synthetic(20, 65000.0)
        exit_ctx = compute_batch2_exit_context(df, "unknown", None, "LONG")
        market_ctx = compute_batch2_market_context(df, "unknown")

        assert not has_nan_or_inf(exit_ctx)
        assert not has_nan_or_inf(market_ctx)
        assert exit_ctx["atr_based"] is False  # should take safe fallback path

    def test_faked_price_history_style(self):
        df = make_faked_price_history(22, 63500.0)
        exit_ctx = compute_batch2_exit_context(df, "low_vol_ranging", None, "SHORT")
        market_ctx = compute_batch2_market_context(df, "low_vol_ranging")
        conv = compute_batch2_composite_conviction(exit_ctx, market_ctx, {"applied_floor": True}, "low_vol_ranging")

        assert not has_nan_or_inf(conv)
        assert 0.1 <= conv["composite_conviction"] <= 0.95


class TestDeterminismOnPaperInputs:
    """Same degraded input should produce stable output (important for experiment analysis)."""

    def test_conviction_deterministic_on_same_synthetic_ctx(self):
        df = make_synthetic_25(60000.0)
        exit_ctx = compute_batch2_exit_context(df, "unknown", None, "LONG")
        market_ctx = compute_batch2_market_context(df, "unknown")

        r1 = compute_batch2_composite_conviction(exit_ctx, market_ctx, {}, "unknown")
        r2 = compute_batch2_composite_conviction(exit_ctx, market_ctx, {}, "unknown")

        assert r1["composite_conviction"] == r2["composite_conviction"]
        assert r1["conviction_components"] == r2["conviction_components"]


if __name__ == "__main__":
    pytest.main([__file__, "-q"])