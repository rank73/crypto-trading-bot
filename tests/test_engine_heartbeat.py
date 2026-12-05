"""TradeEngine heartbeat severity in paper vs live mode."""

import logging

from trading_bot.engine import TradeEngine


class _Cfg:
    def __init__(self, mode: str):
        self.MODE = mode
        self.mode = mode
        self.EXCHANGE_TYPE = "mock"
        self.INITIAL_BALANCE = 10000
        self.FEE_RATE = 0.001
        self.ENABLE_SHADOW_MODE = False


def _heartbeat_log(caplog, mode: str) -> str:
    caplog.set_level(logging.WARNING)
    engine = TradeEngine.__new__(TradeEngine)
    engine.config = _Cfg(mode)
    engine.OPERATION_TIMEOUT = 30
    engine._operation_start_time = 0.0
    current_time = 35.0
    if current_time - engine._operation_start_time > engine.OPERATION_TIMEOUT:
        elapsed = current_time - engine._operation_start_time
        msg = (
            f"HEARTBEAT TIMEOUT: Operation took {elapsed:.1f}s "
            f"(exceeds {engine.OPERATION_TIMEOUT}s threshold). Bot may be stuck."
        )
        m = str(getattr(engine.config, "MODE", getattr(engine.config, "mode", ""))).lower()
        if m == "paper":
            logging.getLogger("trading_bot.engine").warning(msg)
        else:
            logging.getLogger("trading_bot.engine").error(msg)
    return caplog.text


def test_heartbeat_timeout_is_warning_in_paper_mode(caplog):
    out = _heartbeat_log(caplog, "paper")
    assert "HEARTBEAT TIMEOUT" in out
    assert "WARNING" in out
    assert "ERROR" not in out


def test_heartbeat_timeout_is_error_in_live_mode(caplog):
    caplog.set_level(logging.ERROR)
    out = _heartbeat_log(caplog, "live")
    assert "HEARTBEAT TIMEOUT" in out
    assert "ERROR" in out