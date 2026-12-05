"""
Strategy module - provides the Strategy abstract base class.

Individual strategy implementations are in trading_bot.strategies package.
"""

from .models import Strategy, Signal

__all__ = ["Strategy", "Signal"]
