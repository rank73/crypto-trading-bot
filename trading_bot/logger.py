"""
Centralized logging configuration for the trading bot.

Features:
  - Rotating text log (production audit trail)
  - Optional structured JSONL log for machine grepping
  - Console handler with configurable level
  - Process-context injection via LoggerAdapter fields
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, Optional


class JsonLineFormatter(logging.Formatter):
    """Emit one JSON object per log record (JSONL-friendly)."""

    def __init__(self, static_fields: Optional[Dict[str, Any]] = None):
        super().__init__()
        self.static_fields = dict(static_fields or {})

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "func": record.funcName,
            "line": record.lineno,
            "pid": os.getpid(),
        }
        payload.update(self.static_fields)
        # Optional structured extras (logger.info("msg", extra={"event": "x"}))
        for key in (
            "event",
            "component",
            "arm",
            "symbol",
            "config_path",
            "fingerprint",
            "git_sha_short",
        ):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class LoggingConfig:
    """Configuration for the trading bot logger."""

    def __init__(
        self,
        log_dir: str = "logs",
        max_bytes: int = 10_000_000,
        backup_count: int = 5,
        *,
        console_level: int = logging.WARNING,
        enable_json_log: bool = True,
        json_filename: str = "trading_bot.jsonl",
        text_filename: str = "trading_bot.log",
        static_fields: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize logging configuration.

        Args:
            log_dir: Directory to store log files
            max_bytes: Maximum size of each log file in bytes (default: 10MB)
            backup_count: Number of backup log files to keep (default: 5)
            console_level: Minimum level for stderr console handler
            enable_json_log: When True, also write structured JSONL
            json_filename: JSONL log file name under log_dir
            text_filename: Human-readable rotating log file name
            static_fields: Extra fields attached to every JSON line
        """
        self.log_dir = log_dir
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self.console_level = console_level
        self.enable_json_log = enable_json_log
        self.json_filename = json_filename
        self.text_filename = text_filename
        self.static_fields = dict(static_fields or {})
        self.log_file = os.path.join(log_dir, text_filename)
        self.json_log_file = os.path.join(log_dir, json_filename)
        self._logger: Optional[logging.Logger] = None

    def setup(self) -> logging.Logger:
        """
        Setup logging with RotatingFileHandler (+ optional JSONL).

        Returns:
            Configured logger instance
        """
        os.makedirs(self.log_dir, exist_ok=True)

        self._logger = logging.getLogger("trading_bot")
        self._logger.setLevel(logging.INFO)
        self._logger.handlers.clear()
        # Avoid double-emit if root also has handlers
        self._logger.propagate = False

        text_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = RotatingFileHandler(
            self.log_file,
            maxBytes=self.max_bytes,
            backupCount=self.backup_count,
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(text_formatter)
        self._logger.addHandler(file_handler)

        if self.enable_json_log:
            json_handler = RotatingFileHandler(
                self.json_log_file,
                maxBytes=self.max_bytes,
                backupCount=self.backup_count,
            )
            json_handler.setLevel(logging.INFO)
            json_handler.setFormatter(JsonLineFormatter(self.static_fields))
            self._logger.addHandler(json_handler)

        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(self.console_level)
        console_handler.setFormatter(text_formatter)
        self._logger.addHandler(console_handler)

        return self._logger

    @property
    def logger(self) -> logging.Logger:
        """Get the configured logger."""
        if self._logger is None:
            self._logger = self.setup()
        return self._logger

    def get_logger(self, name: str) -> logging.Logger:
        """
        Get a logger with a custom name.

        Child loggers propagate to trading_bot when they share the hierarchy
        under the trading_bot.* prefix; otherwise attach the same handlers.
        """
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)

        # Prefer hierarchy under trading_bot so one setup serves all children
        if name == "trading_bot" or name.startswith("trading_bot."):
            logger.propagate = True
            # Ensure root trading_bot is configured
            if self._logger is None:
                self.setup()
            return logger

        if not logger.handlers:
            file_handler = RotatingFileHandler(
                self.log_file,
                maxBytes=self.max_bytes,
                backupCount=self.backup_count,
            )
            file_handler.setLevel(logging.INFO)
            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
            if self.enable_json_log:
                json_handler = RotatingFileHandler(
                    self.json_log_file,
                    maxBytes=self.max_bytes,
                    backupCount=self.backup_count,
                )
                json_handler.setLevel(logging.INFO)
                json_handler.setFormatter(JsonLineFormatter(self.static_fields))
                logger.addHandler(json_handler)

        return logger


# Global logging config instance
_logging_config: Optional[LoggingConfig] = None


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger with centralized configuration.

    Args:
        name: Logger name (e.g., 'trading_bot.connector')

    Returns:
        Logger instance
    """
    global _logging_config
    if _logging_config is None:
        _logging_config = LoggingConfig()
        _logging_config.setup()
    return _logging_config.get_logger(name)


def setup_logging(
    log_dir: str = "logs",
    max_bytes: int = 10_000_000,
    backup_count: int = 5,
    *,
    console_level: int = logging.WARNING,
    enable_json_log: bool = True,
    static_fields: Optional[Dict[str, Any]] = None,
) -> LoggingConfig:
    """
    Setup logging configuration.

    Args:
        log_dir: Directory to store log files
        max_bytes: Maximum size of each log file in bytes
        backup_count: Number of backup log files to keep
        console_level: Console handler level (default WARNING)
        enable_json_log: Write structured JSONL alongside text log
        static_fields: Fields injected into every JSON log line

    Returns:
        LoggingConfig instance
    """
    global _logging_config
    _logging_config = LoggingConfig(
        log_dir=log_dir,
        max_bytes=max_bytes,
        backup_count=backup_count,
        console_level=console_level,
        enable_json_log=enable_json_log,
        static_fields=static_fields,
    )
    _logging_config.setup()
    return _logging_config
