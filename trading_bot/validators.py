"""
Exchange validation utilities for order size constraints.
"""


class ExchangeValidator:
    """Binance Futures exchange constraints for order validation."""

    # Minimum order notional value in USDT (Binance Futures: 5 USDT)
    MIN_ORDER_NOTIONAL_USDT = 5.0

    # Minimum order quantity in coins (varies by symbol, conservative default)
    MIN_ORDER_QUANTITY = 0.001

    # Maximum order quantity in coins (conservative default)
    MAX_ORDER_QUANTITY = 1000.0

    @classmethod
    def validate_order_size(cls, symbol: str, size: float, price: float) -> tuple[bool, str]:
        """
        Validate order size against exchange constraints.

        Args:
            symbol: Trading pair symbol
            size: Order size in coins
            price: Order price

        Returns:
            Tuple of (is_valid, error_message)
        """
        if price <= 0:
            return False, "Invalid price"

        # Check minimum notional value
        notional = size * price
        if notional < cls.MIN_ORDER_NOTIONAL_USDT:
            return False, f"Notional {notional:.2f} USDT below minimum {cls.MIN_ORDER_NOTIONAL_USDT} USDT"

        # Check minimum quantity
        if size < cls.MIN_ORDER_QUANTITY:
            return False, f"Size {size} below minimum {cls.MIN_ORDER_QUANTITY}"

        # Check maximum quantity
        if size > cls.MAX_ORDER_QUANTITY:
            return False, f"Size {size} exceeds maximum {cls.MAX_ORDER_QUANTITY}"

        return True, ""
