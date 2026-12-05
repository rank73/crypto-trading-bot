"""
Strategy performance tracking for regime-aware trading.

Tracks win rates, PnL, and trade counts per strategy per regime
to enable data-driven weight optimization.
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from collections import defaultdict
import pandas as pd


@dataclass
class StrategyRegimeStats:
    """Statistics for a single strategy in a single regime."""
    trades: int = 0
    wins: int = 0
    losses: int = 0
    total_pnl: float = 0.0
    avg_pnl: float = 0.0
    win_rate: float = 0.0
    avg_win_pnl: float = 0.0
    avg_loss_pnl: float = 0.0
    best_trade_pnl: float = 0.0
    worst_trade_pnl: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            'trades': self.trades,
            'wins': self.wins,
            'losses': self.losses,
            'win_rate': round(self.win_rate, 4),
            'total_pnl': round(self.total_pnl, 4),
            'avg_pnl': round(self.avg_pnl, 4),
            'avg_win_pnl': round(self.avg_win_pnl, 4),
            'avg_loss_pnl': round(self.avg_loss_pnl, 4),
            'best_trade_pnl': round(self.best_trade_pnl, 4),
            'worst_trade_pnl': round(self.worst_trade_pnl, 4),
        }


@dataclass
class RegimePerformanceStats:
    """Statistics for all strategies in a single regime."""
    strategy_stats: Dict[str, StrategyRegimeStats] = field(default_factory=dict)

    def get_best_strategy(self) -> Optional[str]:
        """Return the strategy with highest win rate (min 10 trades)."""
        if not self.strategy_stats:
            return None

        candidates = [
            (name, stats) for name, stats in self.strategy_stats.items()
            if stats.trades >= 10  # Minimum sample size
        ]

        if not candidates:
            return None

        # Sort by win rate descending, then by trades descending
        candidates.sort(key=lambda x: (x[1].win_rate, x[1].trades), reverse=True)
        return candidates[0][0]

    def to_dict(self) -> Dict[str, Any]:
        return {
            'strategies': {name: stats.to_dict() for name, stats in self.strategy_stats.items()},
            'best_strategy': self.get_best_strategy(),
        }


class StrategyPerformanceTracker:
    """
    Track strategy performance by regime for data-driven optimization.

    Records:
    - Win rate, avg PnL, trade count per strategy per regime
    - Best/worst trades per strategy per regime
    - Recommends optimal weights based on historical performance

    Usage:
        tracker = StrategyPerformanceTracker()

        # Record a trade
        tracker.record_trade(
            strategy='ma',
            regime='strong_trend',
            pnl=150.50,
            is_win=True,
            confidence=0.75
        )

        # Get insights
        insights = tracker.get_regime_insights()
    """

    def __init__(self):
        """Initialize the performance tracker."""
        # Structure: {regime: {strategy: [trade_records]}}
        self._trade_history: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        # Current regime weights (can be optimized)
        self._current_weights: Dict[str, Dict[str, float]] = {}
        # Recommended weights (optimized based on performance)
        self._recommended_weights: Dict[str, Dict[str, float]] = {}

    def record_trade(
        self,
        strategy: str,
        regime: str,
        pnl: float,
        is_win: bool,
        confidence: float = 0.0,
        entry_price: float = 0.0,
        exit_price: float = 0.0,
        timestamp: Any = None,
    ) -> None:
        """
        Record a completed trade for performance tracking.

        Args:
            strategy: Strategy name (e.g., 'ma', 'rsi', 'macd')
            regime: Regime name (e.g., 'strong_trend', 'low_ranging')
            pnl: Trade PnL in USDT
            is_win: True if trade was profitable
            confidence: Signal confidence at entry (0-1)
            entry_price: Entry price
            exit_price: Exit price
            timestamp: Trade timestamp
        """
        trade_record = {
            'strategy': strategy,
            'regime': regime,
            'pnl': pnl,
            'is_win': is_win,
            'confidence': confidence,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'timestamp': timestamp,
        }

        self._trade_history[regime][strategy].append(trade_record)

    def record_batch_trades(
        self,
        trades: List[Dict[str, Any]],
    ) -> None:
        """
        Record a batch of trades for performance tracking.

        Args:
            trades: List of trade dicts with keys:
                - strategy: Strategy name
                - regime: Regime name
                - pnl: Trade PnL
                - is_win: True if profitable
                - confidence: Signal confidence
                - entry_price: Entry price
                - exit_price: Exit price
                - timestamp: Trade timestamp
        """
        for trade in trades:
            self.record_trade(**trade)

    def get_strategy_stats(
        self,
        strategy: str,
        regime: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Get aggregated statistics for a strategy.

        Args:
            strategy: Strategy name
            regime: Optional regime filter (all regimes if None)

        Returns:
            Dict with aggregated stats
        """
        if regime:
            trades = self._trade_history[regime][strategy]
        else:
            # Aggregate across all regimes
            trades = []
            for reg_trades in self._trade_history.values():
                if strategy in reg_trades:
                    trades.extend(reg_trades)

        if not trades:
            return {
                'trades': 0,
                'wins': 0,
                'losses': 0,
                'win_rate': 0.0,
                'total_pnl': 0.0,
                'avg_pnl': 0.0,
                'avg_win_pnl': 0.0,
                'avg_loss_pnl': 0.0,
                'best_trade_pnl': 0.0,
                'worst_trade_pnl': 0.0,
            }

        wins = [t for t in trades if t['is_win']]
        losses = [t for t in trades if not t['is_win']]
        total_pnl = sum(t['pnl'] for t in trades)

        stats = {
            'trades': len(trades),
            'wins': len(wins),
            'losses': len(losses),
            'win_rate': round(len(wins) / len(trades), 4) if trades else 0.0,
            'total_pnl': round(total_pnl, 4),
            'avg_pnl': round(total_pnl / len(trades), 4) if trades else 0.0,
            'avg_win_pnl': round(sum(t['pnl'] for t in wins) / len(wins), 4) if wins else 0.0,
            'avg_loss_pnl': round(sum(t['pnl'] for t in losses) / len(losses), 4) if losses else 0.0,
            'best_trade_pnl': round(max(t['pnl'] for t in trades), 4) if trades else 0.0,
            'worst_trade_pnl': round(min(t['pnl'] for t in trades), 4) if trades else 0.0,
        }

        return stats

    def get_regime_insights(
        self,
        regime: Optional[str] = None,
        min_trades: int = 10,
    ) -> Dict[str, Any]:
        """
        Get insights about strategy performance by regime.

        Args:
            regime: Optional regime filter (all regimes if None)
            min_trades: Minimum trades required for consideration

        Returns:
            Dict with:
                - best_strategy: Strategy with highest win rate
                - win_rate: Best strategy's win rate
                - strategy_stats: All strategy stats for the regime
                - recommendations: Suggested weight adjustments
        """
        if regime:
            strategies = list(self._trade_history[regime].keys())
        else:
            strategies = set()
            for reg_trades in self._trade_history.values():
                strategies.update(reg_trades.keys())

        if not strategies:
            return {
                'regime': regime or 'all',
                'best_strategy': None,
                'win_rate': 0.0,
                'strategy_stats': {},
                'recommendations': [],
            }

        # Find best strategy (min trades filter)
        candidates = []
        for strategy in strategies:
            stats = self.get_strategy_stats(strategy, regime)
            if stats['trades'] >= min_trades:
                candidates.append((strategy, stats))

        if not candidates:
            return {
                'regime': regime or 'all',
                'best_strategy': None,
                'win_rate': 0.0,
                'strategy_stats': {s: self.get_strategy_stats(s, regime) for s in strategies},
                'recommendations': ['Insufficient data - need at least {} trades per strategy'.format(min_trades)],
            }

        # Sort by win rate descending, then trades descending
        candidates.sort(key=lambda x: (x[1]['win_rate'], x[1]['trades']), reverse=True)
        best_strategy, best_stats = candidates[0]

        # Generate recommendations
        recommendations = []
        for strategy, stats in candidates:
            if strategy == best_strategy:
                continue
            win_rate_diff = best_stats['win_rate'] - stats['win_rate']
            if win_rate_diff > 0.1:  # 10%+ worse
                recommendations.append(
                    f"Consider reducing weight for '{strategy}' - "
                    f"{win_rate_diff*100:.1f}% lower win rate than best strategy '{best_strategy}'"
                )

        if not recommendations:
            recommendations.append("All strategies performing similarly - current weights are optimal")

        return {
            'regime': regime or 'all',
            'best_strategy': best_strategy,
            'win_rate': best_stats['win_rate'],
            'strategy_stats': {s: self.get_strategy_stats(s, regime) for s in strategies},
            'recommendations': recommendations,
        }

    def get_all_regime_insights(
        self,
        min_trades: int = 10,
    ) -> Dict[str, Any]:
        """
        Get insights for all regimes.

        Args:
            min_trades: Minimum trades required for consideration

        Returns:
            Dict mapping regime -> insights
        """
        regimes = list(self._trade_history.keys())
        if not regimes:
            return {}

        return {
            regime: self.get_regime_insights(regime, min_trades)
            for regime in regimes
        }

    def get_optimal_weights(
        self,
        regime: str,
        base_weights: Optional[Dict[str, float]] = None,
        min_trades: int = 10,
    ) -> Dict[str, float]:
        """
        Calculate optimal strategy weights based on historical performance.

        Args:
            regime: Regime to optimize for
            base_weights: Current weights (used as baseline)
            min_trades: Minimum trades required for consideration

        Returns:
            Dict mapping strategy -> optimal weight
        """
        insights = self.get_regime_insights(regime, min_trades)
        strategy_stats = insights['strategy_stats']

        if not strategy_stats:
            return base_weights or {}

        # Calculate performance score for each strategy
        # Score = win_rate * 0.6 + (avg_pnl / max_abs_pnl) * 0.4
        scores = {}
        max_abs_pnl = max(
            abs(stats['avg_pnl']) for stats in strategy_stats.values()
        ) if strategy_stats else 1.0

        for strategy, stats in strategy_stats.items():
            if stats['trades'] < min_trades:
                continue

            win_score = stats['win_rate'] * 0.6
            pnl_score = (
                abs(stats['avg_pnl']) / max_abs_pnl * 0.4
                if max_abs_pnl > 0 else 0
            )
            scores[strategy] = win_score + pnl_score

        if not scores:
            return base_weights or {}

        # Normalize scores to weights (sum to 1.0)
        total_score = sum(scores.values())
        optimal_weights = {
            strategy: round(score / total_score, 4)
            for strategy, score in scores.items()
        }

        return optimal_weights

    def get_trade_history(
        self,
        strategy: Optional[str] = None,
        regime: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get raw trade history for analysis.

        Args:
            strategy: Optional strategy filter
            regime: Optional regime filter

        Returns:
            List of trade records
        """
        trades = []

        if regime:
            if strategy:
                trades = list(self._trade_history[regime][strategy])
            else:
                trades = []
                for strategy_trades in self._trade_history[regime].values():
                    trades.extend(strategy_trades)
        else:
            # Aggregate across all regimes
            for reg_trades in self._trade_history.values():
                if strategy:
                    if strategy in reg_trades:
                        trades.extend(reg_trades[strategy])
                else:
                    for strat_trades in reg_trades.values():
                        trades.extend(strat_trades)

        return trades

    def reset(self) -> None:
        """Clear all trade history."""
        self._trade_history.clear()
        self._recommended_weights.clear()

    def export_stats(self) -> Dict[str, Any]:
        """
        Export all performance statistics.

        Returns:
            Dict with complete performance data
        """
        return {
            'regimes': {
                regime: {
                    'strategies': {
                        strategy: self.get_strategy_stats(strategy, regime)
                        for strategy in self._trade_history[regime].keys()
                    }
                }
                for regime in self._trade_history.keys()
            },
            'recommendations': {
                regime: self.get_regime_insights(regime)
                for regime in self._trade_history.keys()
            },
        }
