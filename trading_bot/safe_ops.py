"""
Safe operational helpers — non-fatal wrappers and structured error capture.

Use for observability, status, notifications, and other side-channels that
must never break the trading loop. Strategy and risk code must not depend on
these returning success.
"""

from __future__ import annotations

import logging
import traceback
from functools import wraps
from typing import Any, Callable, Optional, TypeVar

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


def non_fatal(
    *,
    label: str,
    log: Optional[logging.Logger] = None,
    default: Any = None,
    level: int = logging.WARNING,
) -> Callable[[F], F]:
    """Decorator: catch all exceptions, log with label, return default."""

    def decorator(fn: F) -> F:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return fn(*args, **kwargs)
            except Exception as exc:
                (log or logger).log(
                    level,
                    "[safe_ops] %s failed: %s: %s",
                    label,
                    type(exc).__name__,
                    exc,
                    exc_info=False,
                )
                return default

        return wrapper  # type: ignore[return-value]

    return decorator


def run_non_fatal(
    fn: Callable[[], Any],
    *,
    label: str,
    log: Optional[logging.Logger] = None,
    default: Any = None,
    level: int = logging.WARNING,
    include_traceback: bool = False,
) -> Any:
    """Call fn(); on any exception log and return default."""
    try:
        return fn()
    except Exception as exc:
        lg = log or logger
        if include_traceback:
            lg.log(
                level,
                "[safe_ops] %s failed: %s: %s\n%s",
                label,
                type(exc).__name__,
                exc,
                traceback.format_exc(),
            )
        else:
            lg.log(
                level,
                "[safe_ops] %s failed: %s: %s",
                label,
                type(exc).__name__,
                exc,
            )
        return default


def format_error_context(
    exc: BaseException,
    *,
    component: str,
    operation: str,
    extra: Optional[dict] = None,
) -> dict:
    """Structured error dict for JSONL / metrics (no secrets)."""
    payload = {
        "component": component,
        "operation": operation,
        "error_type": type(exc).__name__,
        "error_message": str(exc)[:500],
    }
    if extra:
        for k, v in extra.items():
            if k.lower() in ("api_key", "secret", "password", "token"):
                continue
            payload[k] = v
    return payload
