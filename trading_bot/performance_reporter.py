"""Performance reporter for generating reports and visualizations."""

from datetime import datetime
from typing import Optional

import matplotlib.pyplot as plt
import pandas as pd

from trading_bot.performance_models import StrategyPerformance, SymbolPerformance
from trading_bot.performance_tracker import PerformanceTracker


class PerformanceReporter:
    """Generates performance reports and visualizations."""

    def __init__(self, tracker: PerformanceTracker):
        """
        Initialize the reporter.

        Args:
            tracker: PerformanceTracker instance.
        """
        self.tracker = tracker

    def get_strategy_dashboard(self) -> dict:
        """
        Generate performance dashboard for all strategies.

        Returns:
            Dictionary with performance metrics for each strategy.
        """
        dashboard = {}
        for strategy_name in self.tracker._performance:
            perf = self.tracker.get_strategy_performance(strategy_name)
            dashboard[strategy_name] = {
                "signal_count": perf.signal_count,
                "trades": perf.trades_executed,
                "winning_trades": perf.winning_trades,
                "losing_trades": perf.losing_trades,
                "win_rate": f"{perf.winning_trades / max(1, perf.trades_executed):.1%}",
                "total_pnl": f"${perf.total_pnl:.2f}",
                "realized_pnl": f"${perf.realized_pnl:.2f}",
                "avg_pnl_per_trade": f"${perf.avg_pnl_per_trade:.2f}",
                "sharpe_ratio": f"{perf.sharpe_ratio:.2f}",
                "max_drawdown": f"${perf.max_drawdown:.2f}",
                "avg_confidence": f"{perf.avg_confidence:.2%}",
            }
        return dashboard

    def get_ranked_strategies(self) -> list[tuple[str, float]]:
        """
        Get strategies ranked by win rate.

        Returns:
            List of (strategy_name, win_rate) tuples, sorted by win rate descending.
        """
        ranked = []
        for strategy_name in self.tracker._performance:
            perf = self.tracker.get_strategy_performance(strategy_name)
            win_rate = perf.winning_trades / max(1, perf.trades_executed)
            ranked.append((strategy_name, win_rate))
        return sorted(ranked, key=lambda x: x[1], reverse=True)

    def get_pnl_ranked_strategies(self) -> list[tuple[str, float]]:
        """
        Get strategies ranked by total PnL.

        Returns:
            List of (strategy_name, total_pnl) tuples, sorted by PnL descending.
        """
        ranked = []
        for strategy_name in self.tracker._performance:
            perf = self.tracker.get_strategy_performance(strategy_name)
            ranked.append((strategy_name, perf.total_pnl))
        return sorted(ranked, key=lambda x: x[1], reverse=True)

    def get_symbol_dashboard(self) -> dict:
        """
        Generate performance dashboard for all symbols.

        Returns:
            Dictionary with performance metrics for each symbol.
        """
        dashboard = {}
        for symbol, perf in self.tracker.get_all_symbol_performance().items():
            dashboard[symbol] = {
                "total_trades": perf.total_trades,
                "winning_trades": perf.winning_trades,
                "losing_trades": perf.losing_trades,
                "win_rate": f"{perf.win_rate():.1%}",
                "total_pnl": f"${perf.total_pnl:.2f}",
            }
        return dashboard

    def generate_text_report(self, include_symbols: bool = True) -> str:
        """
        Generate a text-based performance report.

        Args:
            include_symbols: Whether to include symbol-level breakdown.

        Returns:
            Formatted text report.
        """
        lines = []
        lines.append("=" * 60)
        lines.append("STRATEGY PERFORMANCE REPORT")
        lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("=" * 60)
        lines.append("")

        # Overall summary
        summary = self.tracker.get_performance_summary()
        lines.append("OVERALL SUMMARY")
        lines.append("-" * 40)
        lines.append(f"Total Signals: {summary.total_signals}")
        lines.append(f"Total Trades: {summary.total_trades}")
        lines.append(f"Total PnL: ${summary.total_pnl:.2f}")
        lines.append(f"Overall Win Rate: {summary.overall_win_rate:.1%}")
        lines.append("")

        # Strategy rankings
        lines.append("STRATEGY RANKINGS (by Win Rate)")
        lines.append("-" * 40)
        ranked = self.get_ranked_strategies()
        for rank, (name, win_rate) in enumerate(ranked, 1):
            perf = self.tracker.get_strategy_performance(name)
            lines.append(f"  {rank:2d}. {name:20s} | Win: {win_rate:.1%} | Trades: {perf.trades_executed} | PnL: ${perf.total_pnl:.2f}")
        lines.append("")

        # PnL rankings
        lines.append("STRATEGY RANKINGS (by PnL)")
        lines.append("-" * 40)
        pnl_ranked = self.get_pnl_ranked_strategies()
        for rank, (name, pnl) in enumerate(pnl_ranked, 1):
            perf = self.tracker.get_strategy_performance(name)
            lines.append(f"  {rank:2d}. {name:20s} | PnL: ${pnl:.2f} | Trades: {perf.trades_executed} | Win Rate: {perf.winning_trades / max(1, perf.trades_executed):.1%}")
        lines.append("")

        # Symbol breakdown
        if include_symbols:
            lines.append("SYMBOL PERFORMANCE")
            lines.append("-" * 40)
            symbol_perf = self.tracker.get_all_symbol_performance()
            for symbol, perf in sorted(symbol_perf.items(), key=lambda x: x[1].total_pnl, reverse=True):
                lines.append(f"  {symbol:15s} | Trades: {perf.total_trades} | Win Rate: {perf.win_rate():.1%} | PnL: ${perf.total_pnl:.2f}")
            lines.append("")

        return "\n".join(lines)

    def generate_markdown_report(self, include_symbols: bool = True) -> str:
        """
        Generate a Markdown-formatted performance report.

        Args:
            include_symbols: Whether to include symbol-level breakdown.

        Returns:
            Formatted Markdown report.
        """
        md = []
        md.append("# Strategy Performance Report")
        md.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        md.append("")

        # Overall summary
        summary = self.tracker.get_performance_summary()
        md.append("## Overall Summary")
        md.append(f"| Metric | Value |")
        md.append(f"|--------|-------|")
        md.append(f"| Total Signals | {summary.total_signals} |")
        md.append(f"| Total Trades | {summary.total_trades} |")
        md.append(f"| Total PnL | ${summary.total_pnl:.2f} |")
        md.append(f"| Overall Win Rate | {summary.overall_win_rate:.1%} |")
        md.append("")

        # Strategy rankings
        md.append("## Strategy Rankings (by Win Rate)")
        md.append("| Rank | Strategy | Win Rate | Trades | PnL |")
        md.append("|------|----------|----------|--------|-----|")
        for rank, (name, win_rate) in enumerate(self.get_ranked_strategies(), 1):
            perf = self.tracker.get_strategy_performance(name)
            md.append(f"| {rank} | {name} | {win_rate:.1%} | {perf.trades_executed} | ${perf.total_pnl:.2f} |")
        md.append("")

        # PnL rankings
        md.append("## Strategy Rankings (by PnL)")
        md.append("| Rank | Strategy | PnL | Trades | Win Rate |")
        md.append("|------|----------|-----|--------|----------|")
        for rank, (name, pnl) in enumerate(self.get_pnl_ranked_strategies(), 1):
            perf = self.tracker.get_strategy_performance(name)
            md.append(f"| {rank} | {name} | ${pnl:.2f} | {perf.trades_executed} | {perf.winning_trades / max(1, perf.trades_executed):.1%} |")
        md.append("")

        # Symbol breakdown
        if include_symbols:
            md.append("## Symbol Performance")
            md.append("| Symbol | Trades | Win Rate | PnL |")
            md.append("|--------|--------|----------|-----|")
            for symbol, perf in sorted(self.tracker.get_all_symbol_performance().items(), key=lambda x: x[1].total_pnl, reverse=True):
                md.append(f"| {symbol} | {perf.total_trades} | {perf.win_rate():.1%} | ${perf.total_pnl:.2f} |")
            md.append("")

        return "\n".join(md)

    def plot_strategy_comparison(self, save_path: Optional[str] = None) -> Optional[plt.Figure]:
        """
        Generate a comparison chart of strategy performance.

        Args:
            save_path: Optional path to save the figure.

        Returns:
            matplotlib Figure object, or None if save_path is None.
        """
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        fig.suptitle("Strategy Performance Comparison", fontsize=14)

        strategies = list(self.tracker._performance.keys())
        if not strategies:
            plt.text(0.5, 0.5, "No data available", ha='center', va='center', transform=fig.transFigure)
            return None

        # Win rate bar chart
        ax = axes[0, 0]
        win_rates = [self.tracker.get_strategy_performance(s).winning_trades / max(1, self.tracker.get_strategy_performance(s).trades_executed) for s in strategies]
        bars = ax.bar(strategies, win_rates)
        ax.set_ylabel("Win Rate")
        ax.set_title("Win Rate by Strategy")
        for bar, rate in zip(bars, win_rates):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.01, f"{rate:.1%}", ha='center')

        # PnL bar chart
        ax = axes[0, 1]
        pnls = [self.tracker.get_strategy_performance(s).total_pnl for s in strategies]
        colors = ['green' if p >= 0 else 'red' for p in pnls]
        bars = ax.bar(strategies, pnls, color=colors)
        ax.set_ylabel("PnL ($)")
        ax.set_title("Total PnL by Strategy")
        for bar, pnl in zip(bars, pnls):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1, f"${pnl:.2f}", ha='center')

        # Sharpe ratio
        ax = axes[1, 0]
        sharpe_ratios = [self.tracker.get_strategy_performance(s).sharpe_ratio for s in strategies]
        bars = ax.bar(strategies, sharpe_ratios)
        ax.set_ylabel("Sharpe Ratio")
        ax.set_title("Sharpe Ratio by Strategy")
        for bar, sr in zip(bars, sharpe_ratios):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.05, f"{sr:.2f}", ha='center')

        # Win/Loss ratio
        ax = axes[1, 1]
        win_loss_ratios = [
            self.tracker.get_strategy_performance(s).winning_trades / max(1, self.tracker.get_strategy_performance(s).losing_trades)
            for s in strategies
        ]
        bars = ax.bar(strategies, win_loss_ratios)
        ax.set_ylabel("Win/Loss Ratio")
        ax.set_title("Win/Loss Ratio by Strategy")
        for bar, ratio in zip(bars, win_loss_ratios):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.05, f"{ratio:.2f}", ha='center')

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            plt.close()
            return None
        else:
            return fig

    def plot_symbol_performance(self, save_path: Optional[str] = None) -> Optional[plt.Figure]:
        """
        Generate a comparison chart of symbol performance.

        Args:
            save_path: Optional path to save the figure.

        Returns:
            matplotlib Figure object, or None if save_path is None.
        """
        symbols = list(self.tracker.get_all_symbol_performance().keys())
        if not symbols:
            return None

        fig, ax = plt.subplots(figsize=(12, 6))
        symbol_data = self.tracker.get_all_symbol_performance()

        win_rates = [symbol_data[s].win_rate() for s in symbols]
        pnls = [symbol_data[s].total_pnl for s in symbols]

        bars = ax.barh(symbols, win_rates)
        ax.set_xlabel("Win Rate")
        ax.set_title("Symbol Performance by Win Rate")
        for bar, rate in zip(bars, win_rates):
            ax.text(bar.get_width() + 0.01, bar.get_y() + bar.get_height()/2, f"{rate:.1%}", va='center')

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            plt.close()
            return None
        else:
            return fig

    def get_json_report(self) -> dict:
        """
        Generate a JSON-serializable report.

        Returns:
            Dictionary with all performance data.
        """
        return {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_signals": self.tracker.get_performance_summary().total_signals,
                "total_trades": self.tracker.get_performance_summary().total_trades,
                "total_pnl": self.tracker.get_performance_summary().total_pnl,
                "overall_win_rate": self.tracker.get_performance_summary().overall_win_rate,
            },
            "strategies": {
                name: perf.to_dict()
                for name, perf in self.tracker.get_all_performance().items()
            },
            "symbols": {
                symbol: perf.to_dict()
                for symbol, perf in self.tracker.get_all_symbol_performance().items()
            },
        }
