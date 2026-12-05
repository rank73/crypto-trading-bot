"""
Basic tests for vectorized backtester execution helpers.
"""

import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from unittest.mock import Mock, MagicMock

from trading_bot.execution_helpers import (
    filter_signals,
    check_exit_conditions_for_position,
    execute_exits,
    validate_signals,
    apply_signal_cooldown,
    apply_regime_confidence_filter,
)
from trading_bot.models import Signal, Position
from trading_bot.config import Config
from trading_bot.strategies.helpers.regime_utils import (
    normalize_regime_key_for_sizing,
    _map_hmm_label_to_regime_key,
    map_hmm_label_to_regime,
)


class TestValidateSignals:
    """Tests for validate_signals helper function."""

    def test_valid_signals_passed(self):
        """Test that valid signals pass through unchanged."""
        signals = [
            {'price': 100.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': datetime.now()},
            {'price': 200.0, 'confidence': 0.7, 'side': 'SHORT', 'timestamp': datetime.now()},
        ]
        logger = MagicMock()

        result = validate_signals(signals, logger)

        assert len(result) == 2
        assert result[0]['price'] == 100.0
        assert result[1]['price'] == 200.0

    def test_nan_price_filtered(self):
        """Test that signals with NaN price are filtered out."""
        signals = [
            {'price': np.nan, 'confidence': 0.8, 'side': 'LONG', 'timestamp': datetime.now()},
            {'price': 100.0, 'confidence': 0.7, 'side': 'LONG', 'timestamp': datetime.now()},
        ]
        logger = MagicMock()

        result = validate_signals(signals, logger)

        assert len(result) == 1
        assert result[0]['price'] == 100.0
        logger.warning.assert_called()

    def test_inf_price_filtered(self):
        """Test that signals with Inf price are filtered out."""
        signals = [
            {'price': np.inf, 'confidence': 0.8, 'side': 'LONG', 'timestamp': datetime.now()},
            {'price': 100.0, 'confidence': 0.7, 'side': 'LONG', 'timestamp': datetime.now()},
        ]
        logger = MagicMock()

        result = validate_signals(signals, logger)

        assert len(result) == 1
        assert result[0]['price'] == 100.0

    def test_nan_confidence_filtered(self):
        """Test that signals with NaN confidence are filtered out."""
        signals = [
            {'price': 100.0, 'confidence': np.nan, 'side': 'LONG', 'timestamp': datetime.now()},
            {'price': 100.0, 'confidence': 0.7, 'side': 'LONG', 'timestamp': datetime.now()},
        ]
        logger = MagicMock()

        result = validate_signals(signals, logger)

        assert len(result) == 1
        assert result[0]['confidence'] == 0.7


class TestApplySignalCooldown:
    """Tests for apply_signal_cooldown helper function."""

    def test_no_cooldown_needed(self):
        """Test signals with sufficient time between them."""
        base_time = datetime.now()
        signals = [
            {'price': 100.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': base_time},
            {'price': 101.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': base_time + timedelta(minutes=60)},
        ]
        logger = MagicMock()

        regime_cooldowns = {'default': 30}
        result = apply_signal_cooldown(signals, regime_cooldowns, logger)

        assert len(result) == 2

    def test_cooldown_rejects_signal(self):
        """Test that signals within cooldown period are rejected."""
        base_time = datetime.now()
        signals = [
            {'price': 100.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': base_time},
            {'price': 101.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': base_time + timedelta(minutes=5)},
        ]
        logger = MagicMock()

        regime_cooldowns = {'default': 30}
        result = apply_signal_cooldown(signals, regime_cooldowns, logger)

        assert len(result) == 1
        assert result[0]['price'] == 100.0

    def test_regime_specific_cooldown(self):
        """Test that different regimes have different cooldown periods."""
        base_time = datetime.now()
        signals = [
            {'price': 100.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': base_time, 'regime': 'low_ranging'},
            {'price': 101.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': base_time + timedelta(minutes=10), 'regime': 'low_ranging'},
        ]
        logger = MagicMock()

        # low_ranging has 15 min cooldown
        regime_cooldowns = {'low_ranging': 15, 'default': 30}
        result = apply_signal_cooldown(signals, regime_cooldowns, logger)

        assert len(result) == 1


class TestApplyRegimeConfidenceFilter:
    """Tests for apply_regime_confidence_filter helper function."""

    def test_high_confidence_passed(self):
        """Test that signals with high confidence pass through."""
        signals = [
            {'price': 100.0, 'confidence': 0.9, 'side': 'LONG', 'timestamp': datetime.now()},
            {'price': 101.0, 'confidence': 0.85, 'side': 'LONG', 'timestamp': datetime.now()},
        ]
        logger = MagicMock()

        regime_confidence_thresholds = {'default': 0.7}
        result = apply_regime_confidence_filter(signals, regime_confidence_thresholds, logger=logger)

        assert len(result) == 2

    def test_low_confidence_rejected(self):
        """Test that signals with low confidence are rejected."""
        signals = [
            {'price': 100.0, 'confidence': 0.5, 'side': 'LONG', 'timestamp': datetime.now()},
            {'price': 101.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': datetime.now()},
        ]
        logger = MagicMock()

        regime_confidence_thresholds = {'default': 0.7}
        result = apply_regime_confidence_filter(signals, regime_confidence_thresholds, logger=logger)

        assert len(result) == 1
        assert result[0]['confidence'] == 0.8

    def test_regime_specific_threshold(self):
        """Test that different regimes have different confidence thresholds."""
        signals = [
            {'price': 100.0, 'confidence': 0.6, 'side': 'LONG', 'timestamp': datetime.now(), 'regime': 'low_ranging'},
            {'price': 101.0, 'confidence': 0.8, 'side': 'LONG', 'timestamp': datetime.now(), 'regime': 'low_ranging'},
        ]
        logger = MagicMock()

        # low_ranging requires 0.75 confidence
        regime_confidence_thresholds = {'low_ranging': 0.75, 'default': 0.7}
        result = apply_regime_confidence_filter(signals, regime_confidence_thresholds, logger=logger)

        assert len(result) == 1
        assert result[0]['confidence'] == 0.8


class TestFilterSignals:
    """Tests for filter_signals main entry point."""

    def test_full_filtering_pipeline(self):
        """Test complete signal filtering with validation, cooldown, and confidence."""
        base_time = datetime.now()
        signals = [
            {'price': 100.0, 'confidence': 0.9, 'side': 'LONG', 'timestamp': base_time, 'regime': 'low_ranging'},
            {'price': 101.0, 'confidence': 0.85, 'side': 'LONG', 'timestamp': base_time + timedelta(minutes=5), 'regime': 'low_ranging'},
            {'price': 102.0, 'confidence': 0.9, 'side': 'LONG', 'timestamp': base_time + timedelta(minutes=60), 'regime': 'low_ranging'},
        ]
        logger = MagicMock()

        regime_cooldowns = {'low_ranging': 30, 'default': 30}
        regime_confidence_thresholds = {'low_ranging': 0.75, 'default': 0.7}

        result = filter_signals(
            signals=signals,
            regime_cooldowns=regime_cooldowns,
            regime_confidence_thresholds=regime_confidence_thresholds,
            use_regime_adaptation=True,
            logger=logger,
        )

        # First signal passes, second rejected by cooldown (5 min < 30 min), third passes
        assert len(result['signals']) == 2
        assert result['stats']['total_signals'] == 3
        assert result['stats']['final_count'] == 2

    def test_nan_signal_filtered(self):
        """Test that signals with NaN values are filtered out."""
        signals = [
            {'price': np.nan, 'confidence': 0.9, 'side': 'LONG', 'timestamp': datetime.now()},
            {'price': 100.0, 'confidence': 0.9, 'side': 'LONG', 'timestamp': datetime.now()},
        ]
        logger = MagicMock()

        regime_cooldowns = {'default': 30}
        regime_confidence_thresholds = {'default': 0.7}

        result = filter_signals(
            signals=signals,
            regime_cooldowns=regime_cooldowns,
            regime_confidence_thresholds=regime_confidence_thresholds,
            use_regime_adaptation=False,
            logger=logger,
        )

        assert len(result['signals']) == 1
        assert result['stats']['rejected_invalid'] == 1


class TestCheckExitConditions:
    """Tests for check_exit_conditions_for_position helper function."""

    def _create_position(self, side='long', entry_price=100.0, size=1.0):
        """Helper to create a position with stop loss and take profit set."""
        position = Position(
            symbol='BTCUSDT',
            side=side,
            size=size,
            entry_price=entry_price,
        )
        position.current_price = entry_price
        position.stop_loss = entry_price * 0.95  # 5% stop loss
        position.take_profit = entry_price * 1.10  # 10% take profit
        position.trailing_stop_active = False
        return position

    def test_stop_loss_triggered(self):
        """Test that stop loss exit is detected."""
        position = self._create_position()
        trade = {
            'entry_price': 100.0,
            'timestamp': datetime.now(),
            'strategy': 'test',
            'confidence': 0.8,
        }

        regime = {'regime': 'low_ranging'}

        # Price at stop loss
        result = check_exit_conditions_for_position(
            position=position,
            trade=trade,
            signal_price=95.0,  # At stop loss
            regime=regime,
            use_regime_adaptation=False,
            check_protective_stops_per_candle=True,
            trailing_stop_trail_distance_pct=0.02,
            exit_on_opposite_signal=True,
            signal_side='LONG',
        )

        assert result is not None
        assert result['exit_reason'] == 'stop_loss'

    def test_take_profit_triggered(self):
        """Test that take profit exit is detected."""
        position = self._create_position()
        trade = {
            'entry_price': 100.0,
            'timestamp': datetime.now(),
            'strategy': 'test',
            'confidence': 0.8,
        }

        regime = {'regime': 'low_ranging'}

        # Price above take profit (accounting for floating point precision)
        # take_profit = 100.0 * 1.10 = 110.00000000000001 due to floating point
        result = check_exit_conditions_for_position(
            position=position,
            trade=trade,
            signal_price=110.01,  # Above take profit
            regime=regime,
            use_regime_adaptation=False,
            check_protective_stops_per_candle=True,
            trailing_stop_trail_distance_pct=0.02,
            exit_on_opposite_signal=True,
            signal_side='long',  # Same direction (lowercase)
        )

        assert result is not None
        assert result['exit_reason'] == 'take_profit'

    def test_opposite_signal_exit(self):
        """Test that opposite signal triggers exit."""
        position = self._create_position()
        trade = {
            'entry_price': 100.0,
            'timestamp': datetime.now(),
            'strategy': 'test',
            'confidence': 0.8,
        }

        regime = {'regime': 'low_ranging'}

        # Opposite signal (SHORT for LONG position)
        result = check_exit_conditions_for_position(
            position=position,
            trade=trade,
            signal_price=100.0,
            regime=regime,
            use_regime_adaptation=False,
            check_protective_stops_per_candle=True,
            trailing_stop_trail_distance_pct=0.02,
            exit_on_opposite_signal=True,
            signal_side='SHORT',  # Opposite direction
        )

        assert result is not None
        assert result['exit_reason'] == 'signal'

    def test_no_exit_when_holding(self):
        """Test that no exit is triggered when position is holding."""
        position = self._create_position()
        trade = {
            'entry_price': 100.0,
            'timestamp': datetime.now(),
            'strategy': 'test',
            'confidence': 0.8,
        }

        regime = {'regime': 'low_ranging'}

        # Price within range, same direction signal (lowercase)
        result = check_exit_conditions_for_position(
            position=position,
            trade=trade,
            signal_price=102.0,  # Within range
            regime=regime,
            use_regime_adaptation=False,
            check_protective_stops_per_candle=True,
            trailing_stop_trail_distance_pct=0.02,
            exit_on_opposite_signal=True,
            signal_side='long',  # Same direction (lowercase)
        )

        assert result is None


class TestExecuteExits:
    """Tests for execute_exits helper function."""

    def _create_position(self, side='long', entry_price=100.0, size=1.0):
        """Helper to create a position with stop loss and take profit set."""
        position = Position(
            symbol='BTCUSDT',
            side=side,
            size=size,
            entry_price=entry_price,
        )
        position.current_price = entry_price
        position.stop_loss = entry_price * 0.95
        position.take_profit = entry_price * 1.10
        position.trailing_stop_active = False
        return position

    def test_exit_execution(self):
        """Test that exits are executed correctly."""
        position = self._create_position()
        trade = {
            'entry_price': 100.0,
            'timestamp': datetime.now(),
            'strategy': 'test',
            'confidence': 0.8,
            'entry_balance': 1000.0,
            'size': 1.0,  # Required by exit_position
        }

        exit_info = {
            'position': position,
            'trade': trade,
            'exit_price': 105.0,
            'exit_reason': 'take_profit',
            'capital': 1000.0,
        }

        logger = MagicMock()

        result = execute_exits(
            exit_infos=[exit_info],
            commission=0.001,
            performance_tracker=None,
            logger=logger,
        )

        assert len(result) == 1
        assert result[0]['exit_reason'] == 'take_profit'
        assert result[0]['pnl'] > 0

    def test_multiple_exits(self):
        """Test execution of multiple exits in sequence."""
        all_trades = []
        for i in range(3):
            position = self._create_position(entry_price=100.0 + i * 10)
            trade = {
                'entry_price': 100.0 + i * 10,
                'timestamp': datetime.now(),
                'strategy': 'test',
                'confidence': 0.8,
                'entry_balance': 1000.0,
                'size': 1.0,  # Required by exit_position
            }

            exit_info = {
                'position': position,
                'trade': trade,
                'exit_price': 105.0,
                'exit_reason': 'take_profit',
                'capital': 1000.0,
            }

            trades = execute_exits(
                exit_infos=[exit_info],
                commission=0.001,
                performance_tracker=None,
                logger=MagicMock(),
            )
            all_trades.extend(trades)

        assert len(all_trades) == 3


class TestRegimeKeyNormalization:
    """Tests for centralized regime key normalization and HMM mapping (single source of truth in regime_utils)."""

    def test_normalize_canonical_names_passthrough(self):
        for name in ['bear_chop', 'bear_trend', 'high_vol_chaos', 'low_vol_ranging']:
            assert normalize_regime_key_for_sizing(name) == name
            assert normalize_regime_key_for_sizing({'regime': name}) == name

    def test_normalize_legacy_aliases(self):
        assert normalize_regime_key_for_sizing('low_ranging') == 'low_vol_ranging'
        assert normalize_regime_key_for_sizing('low_weak_trend') == 'bear_trend'
        assert normalize_regime_key_for_sizing('high_ranging') == 'high_vol_chaos'
        assert normalize_regime_key_for_sizing('medium_ranging') == 'low_vol_ranging'

    def test_normalize_unknown_and_empty(self):
        # Unknown keys pass through (will cause 1.0 multiplier fallback)
        assert normalize_regime_key_for_sizing('some_future_regime') == 'some_future_regime'
        # Empty / falsy inputs fall back to the safest default
        assert normalize_regime_key_for_sizing('') == 'low_vol_ranging'
        assert normalize_regime_key_for_sizing(None) == 'low_vol_ranging'
        assert normalize_regime_key_for_sizing({}) == 'low_vol_ranging'

    def test_map_hmm_label_to_regime_key(self):
        assert _map_hmm_label_to_regime_key(0) == 'bear_chop'
        assert _map_hmm_label_to_regime_key(1) == 'bear_trend'
        assert _map_hmm_label_to_regime_key(2) == 'high_vol_chaos'
        assert _map_hmm_label_to_regime_key(3) == 'low_vol_ranging'
        assert _map_hmm_label_to_regime_key(None) == 'bear_trend'  # dominant regime default
        assert _map_hmm_label_to_regime_key(99) == 'bear_trend'

    def test_map_hmm_label_to_regime(self):
        assert map_hmm_label_to_regime(0) == 'bear_chop'
        assert map_hmm_label_to_regime(1) == 'bear_trend'
        assert map_hmm_label_to_regime(2) == 'high_vol_chaos'
        assert map_hmm_label_to_regime(3) == 'low_vol_ranging'
        assert map_hmm_label_to_regime(None) == 'low_vol_ranging'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
