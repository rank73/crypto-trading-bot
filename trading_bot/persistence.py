"""
Position persistence layer for crash recovery and state management.
"""

import json
import os
from pathlib import Path
from typing import Any, Optional
from .models import Position
from .config import Config


class PositionPersistence:
    """Handles saving and loading positions to/from JSON file."""

    def __init__(self, data_dir: Optional[str] = None, config: Optional[Any] = None):
        """
        Initialize position persistence.

        Args:
            data_dir: Directory to store persistence files. Defaults to data/persistence/
            config: Optional runtime Config (soak yaml); avoids reloading defaults.
        """
        if data_dir is None:
            data_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'persistence')

        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        if config is not None:
            self.config = config
            self.persistence_enabled = bool(
                getattr(config, "POSITION_PERSISTENCE_ENABLED", True)
            )
            self.persistence_file = str(
                getattr(config, "POSITION_PERSISTENCE_FILE", "positions.json")
            )
        else:
            try:
                self.config = Config()
                self.persistence_enabled = self.config.POSITION_PERSISTENCE_ENABLED
                self.persistence_file = self.config.POSITION_PERSISTENCE_FILE
            except Exception:
                self.persistence_enabled = True
                self.persistence_file = "positions.json"

        self._file_path = self.data_dir / self.persistence_file

    def save_positions(self, positions: dict[str, Position]) -> bool:
        """
        Save current positions to file.

        Args:
            positions: Dictionary of symbol -> Position

        Returns:
            True if save successful, False otherwise
        """
        if not self.persistence_enabled:
            return True  # Silent success if persistence is disabled

        try:
            # Convert Position dataclasses to dict for JSON serialization
            positions_dict = {
                symbol: {
                    'symbol': position.symbol,
                    'side': position.side,
                    'size': position.size,
                    'entry_price': position.entry_price,
                    'current_price': position.current_price,
                    'unrealized_pnl': position.unrealized_pnl,
                    'stop_loss': position.stop_loss,
                    'take_profit': position.take_profit,
                    'trailing_stop_active': position.trailing_stop_active,
                    'trailing_stop_price': position.trailing_stop_price,
                }
                for symbol, position in positions.items()
            }

            data = {
                'saved_at': __import__('time').time(),
                'positions': positions_dict
            }

            with open(self._file_path, 'w') as f:
                json.dump(data, f, indent=2)

            return True
        except Exception as e:
            print(f"Error saving positions: {e}")
            return False

    def load_positions(self) -> dict[str, Position]:
        """
        Load positions from file.

        Returns:
            Dictionary of symbol -> Position, or empty dict if not found
        """
        if not self.persistence_enabled:
            return {}

        if not self._file_path.exists():
            return {}

        try:
            with open(self._file_path, 'r') as f:
                data = json.load(f)

            positions = {}
            for symbol, pos_data in data.get('positions', {}).items():
                position = Position(
                    symbol=pos_data['symbol'],
                    side=pos_data['side'],
                    size=pos_data['size'],
                    entry_price=pos_data['entry_price'],
                )
                position.current_price = pos_data.get('current_price', 0.0)
                position.unrealized_pnl = pos_data.get('unrealized_pnl', 0.0)
                if pos_data.get('stop_loss') is not None:
                    position.set_stop_loss(pos_data['stop_loss'])
                if pos_data.get('take_profit') is not None:
                    position.set_take_profit(pos_data['take_profit'])
                position.trailing_stop_active = pos_data.get('trailing_stop_active', False)
                position.trailing_stop_price = pos_data.get(
                    'trailing_stop_price',
                    pos_data.get('trailing_stop_level'),
                )
                positions[symbol] = position

            return positions
        except Exception as e:
            print(f"Error loading positions: {e}")
            return {}

    def clear_positions(self) -> bool:
        """
        Clear all saved positions (for testing or manual cleanup).

        Returns:
            True if successful, False otherwise
        """
        if not self.persistence_enabled:
            return True

        try:
            if self._file_path.exists():
                self._file_path.unlink()
            return True
        except Exception as e:
            print(f"Error clearing positions: {e}")
            return False
