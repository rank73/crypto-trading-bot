"""Unit tests for side-aware return_pct (BUG-003)."""

from trading_bot.models import compute_return_pct


def test_long_return_pct_decimal():
    assert compute_return_pct("long", 100.0, 105.0) == 0.05


def test_short_return_pct_decimal():
    assert compute_return_pct("short", 100.0, 95.0) == 0.05


def test_short_loss_decimal():
    assert compute_return_pct("short", 100.0, 105.0) == -0.05


def test_as_percentage():
    assert compute_return_pct("long", 100.0, 105.0, as_percentage=True) == 5.0