"""
Lightweight paper/live status snapshots for soak monitoring (Phase A).

Writes JSON status files on a fixed interval from TradeEngine.
Use scripts/paper_soak_watchdog.py for halt/alert rules.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

DEFAULT_STATUS_DIR = Path("logs/paper_status")
DEFAULT_CHAMPION_STATUS = DEFAULT_STATUS_DIR / "champion_status.json"
DEFAULT_SACRED_STATUS = DEFAULT_STATUS_DIR / "sacred_status.json"
DEFAULT_STATUS_FILE = DEFAULT_STATUS_DIR / "status.json"
DEFAULT_EVENTS_FILE = DEFAULT_STATUS_DIR / "soak_events.jsonl"
DEFAULT_INTERVAL_S = 60


def resolve_status_path(config: Any) -> Path:
    """Config yaml, Config attr, or env PAPER_STATUS_FILE."""
    override = (
        os.environ.get("PAPER_STATUS_FILE")
        or getattr(config, "PAPER_STATUS_FILE", None)
        or getattr(config, "paper_status_file", None)
    )
    if override:
        return Path(override)
    arm = (
        os.environ.get("PAPER_SOAK_ARM")
        or getattr(config, "PAPER_SOAK_ARM", None)
        or getattr(config, "paper_soak_arm", None)
    )
    if arm == "sacred":
        return DEFAULT_SACRED_STATUS
    if arm == "champion":
        return DEFAULT_CHAMPION_STATUS
    config_path = str(getattr(config, "config_path", "") or getattr(config, "_config_path", "") or "")
    if "max_volume" in config_path:
        return DEFAULT_SACRED_STATUS
    if "paper_stoch_minimal" in config_path or "minimal" in config_path:
        return DEFAULT_CHAMPION_STATUS
    return DEFAULT_STATUS_FILE


def resolve_events_path(status_path: Path) -> Path:
    return status_path.parent / "soak_events.jsonl"


def _sync_arm_pidfile(status_path: Path, pid: int) -> None:
    """Keep logs/paper_status/{arm}.pid aligned with process_pid in the snapshot."""
    arm = status_path.stem.removesuffix("_status")
    if arm not in ("champion", "sacred"):
        return
    pid_path = status_path.parent / f"{arm}.pid"
    try:
        current = pid_path.read_text().strip() if pid_path.exists() else None
        if current != str(pid):
            pid_path.write_text(f"{pid}\n")
    except OSError:
        pass


def append_soak_event(
    event_type: str,
    message: str,
    *,
    status_path: Optional[Path] = None,
    extra: Optional[dict] = None,
) -> None:
    """Append one JSON line to soak_events.jsonl (non-fatal)."""
    try:
        path = resolve_events_path(status_path or DEFAULT_STATUS_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "type": event_type,
            "message": message,
        }
        if extra:
            record.update(extra)
        with path.open("a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as err:
        logger.debug(f"[StatusSnapshot] event append failed: {err}")


def _hold_policy_from_config(config: Any) -> Dict[str, Any]:
    """Resolved max-hold policy from champion config (global + per-regime map)."""
    default_hours = float(getattr(config, "MAX_HOLD_HOURS", 0) or 0)
    raw_map = getattr(config, "REGIME_MAX_HOLD_HOURS", None) or {}
    regime_map: Dict[str, float] = {}
    if isinstance(raw_map, dict):
        for key, val in raw_map.items():
            try:
                regime_map[str(key).lower().replace(" ", "_").strip()] = float(val)
            except (TypeError, ValueError):
                continue
    return {
        "max_hold_hours": default_hours,
        "regime_max_hold_hours": regime_map,
    }


def _open_position_details(engine: Any, config: Any = None) -> Dict[str, Any]:
    """Best-effort open position age, regime rollup, and resolved max-hold."""
    details: List[dict] = []
    by_regime: Dict[str, int] = {}
    max_age_h = 0.0
    now = datetime.now(timezone.utc)
    hold_policy = _hold_policy_from_config(config) if config is not None else {}
    default_hold = float(hold_policy.get("max_hold_hours") or 0)
    regime_hold_map = hold_policy.get("regime_max_hold_hours") or {}

    try:
        from trading_bot.execution_helpers import resolve_max_hold_hours_for_trade
    except Exception:
        resolve_max_hold_hours_for_trade = None  # type: ignore[assignment]

    execution = getattr(engine, "execution", None)
    if execution is None:
        return {"open_positions_detail": [], "open_by_regime": {}, "max_open_position_age_hours": 0.0}

    for entry in getattr(execution, "_open_positions", []) or []:
        trade = entry.get("trade", {})
        position = entry.get("position")
        regime_raw = trade.get("regime", {})
        if isinstance(regime_raw, dict):
            regime = regime_raw.get("regime", "unknown")
        else:
            regime = str(regime_raw or "unknown")
        by_regime[regime] = by_regime.get(regime, 0) + 1

        entry_ts = trade.get("entry_timestamp") or trade.get("timestamp")
        age_h = 0.0
        if entry_ts is not None:
            try:
                if hasattr(entry_ts, "to_pydatetime"):
                    entry_dt = entry_ts.to_pydatetime()
                elif isinstance(entry_ts, datetime):
                    entry_dt = entry_ts
                else:
                    entry_dt = datetime.fromisoformat(str(entry_ts).replace("Z", "+00:00"))
                if entry_dt.tzinfo is None:
                    entry_dt = entry_dt.replace(tzinfo=timezone.utc)
                age_h = (now - entry_dt).total_seconds() / 3600.0
                max_age_h = max(max_age_h, age_h)
            except (TypeError, ValueError):
                pass

        entry_px = float(getattr(position, "entry_price", 0) or trade.get("entry_price") or 0)
        size = float(getattr(position, "size", 0) or trade.get("size") or 0)
        mark_px = float(getattr(position, "current_price", 0) or entry_px or 0)
        unrealized = float(getattr(position, "unrealized_pnl", 0) or 0)
        deployed_entry = round(abs(size) * entry_px, 4) if entry_px and size else None

        resolved_hold = None
        hold_remaining = None
        if resolve_max_hold_hours_for_trade is not None and default_hold > 0:
            resolved_hold = resolve_max_hold_hours_for_trade(
                trade, default_hold, regime_hold_map
            )
            if resolved_hold and resolved_hold > 0:
                hold_remaining = round(max(0.0, float(resolved_hold) - age_h), 2)

        sl = float(
            getattr(position, "stop_loss", 0)
            or trade.get("stop_loss")
            or 0
        )
        tp = float(
            getattr(position, "take_profit", 0)
            or trade.get("take_profit")
            or 0
        )
        row = {
            "position_id": entry.get("id"),
            "symbol": getattr(position, "symbol", trade.get("symbol")),
            "side": getattr(position, "side", trade.get("side")),
            "entry_price": round(entry_px, 4) if entry_px else None,
            "current_price": round(mark_px, 4) if mark_px else None,
            "size": size if size else None,
            "unrealized_pnl": round(unrealized, 4),
            "deployed_notional": deployed_entry,
            "stop_loss": round(sl, 4) if sl else None,
            "take_profit": round(tp, 4) if tp else None,
            "strategy": trade.get("strategy"),
            "confidence": trade.get("confidence"),
            "entry_timestamp": str(entry_ts) if entry_ts is not None else None,
            "regime": regime,
            "age_hours": round(age_h, 2),
        }
        if resolved_hold is not None:
            row["max_hold_hours"] = round(float(resolved_hold), 2)
        if hold_remaining is not None:
            row["hold_hours_remaining"] = hold_remaining
        details.append(row)

    return {
        "open_positions_detail": details,
        "open_by_regime": by_regime,
        "max_open_position_age_hours": round(max_age_h, 2),
    }


def _balance_fields(pnl: Dict[str, Any], config: Any) -> Dict[str, float]:
    """Normalize PnL keys and derive total_balance when engine snapshot is stale."""
    realized = float(
        pnl.get("realized_pnl", pnl.get("total_realized_pnl", 0)) or 0
    )
    unrealized = float(
        pnl.get("unrealized_pnl", pnl.get("total_unrealized_pnl", 0)) or 0
    )
    total_balance = float(pnl.get("total_balance", 0) or 0)
    initial_balance = float(
        getattr(config, "BALANCE", None)
        or getattr(config, "balance", None)
        or getattr(config, "INITIAL_BALANCE", None)
        or getattr(config, "initial_balance", 10000)
        or 10000
    )
    if abs(total_balance - initial_balance) < 0.01 and abs(realized) > 0.01:
        total_balance = round(initial_balance + realized + unrealized, 4)
    return {
        "realized": realized,
        "unrealized": unrealized,
        "total_balance": total_balance,
        "initial_balance": initial_balance,
    }


def _harness_equity_path(execution: Any) -> bool:
    """True when harness sizing/execution is active (bridge may not exist until first entry)."""
    if execution is None:
        return False
    if getattr(execution, "_harness_bridge", None) is not None:
        return True
    use_harness = getattr(execution, "_use_harness_execution_path", None)
    return bool(use_harness()) if callable(use_harness) else False


def _equity_source(execution: Any) -> str:
    if _harness_equity_path(execution):
        return "harness_economic_equity"
    if getattr(execution, "_open_positions", None):
        return "cash_plus_deployed_mark"
    if getattr(execution, "_pnl_history", None):
        return "cash_plus_unrealized"
    return "cash_plus_realized_only"


def _deployed_entry_notional(execution: Any) -> float:
    if execution is None:
        return 0.0
    if hasattr(execution, "_sum_open_entry_notional"):
        return float(execution._sum_open_entry_notional())
    total = 0.0
    for entry in getattr(execution, "_open_positions", []) or []:
        position = entry.get("position")
        trade = entry.get("trade", {})
        entry_px = float(
            getattr(position, "entry_price", 0) or trade.get("entry_price") or 0
        )
        size = float(getattr(position, "size", 0) or trade.get("size") or 0)
        total += abs(size) * entry_px
    return round(total, 4)


def _expected_equity(
    *,
    initial_balance: float,
    realized: float,
    unrealized: float,
    equity_source: str,
    deployed_entry: float,
    deployed_mark: float = 0.0,
) -> float:
    """
    Equity identity matched to how total_balance is computed per execution path.

    Harness: economic equity = initial + realized + unrealized (matches execution._total_equity).
    Non-harness: cash is not reduced on open → equity = (initial+realized) + marked deploy.
    """
    if equity_source in ("harness_economic_equity", "harness_cash_plus_open_notional"):
        return round(initial_balance + realized + unrealized, 4)
    if equity_source == "cash_plus_deployed_mark":
        mark = deployed_mark if deployed_mark > 0 else deployed_entry + unrealized
        return round(initial_balance + realized + mark, 4)
    return round(initial_balance + realized + unrealized, 4)


def _parse_trade_timestamp(ts: Any) -> Optional[datetime]:
    if ts is None:
        return None
    try:
        if hasattr(ts, "to_pydatetime"):
            trade_dt = ts.to_pydatetime()
        elif isinstance(ts, datetime):
            trade_dt = ts
        else:
            trade_dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if trade_dt.tzinfo is None:
            trade_dt = trade_dt.replace(tzinfo=timezone.utc)
        return trade_dt
    except (TypeError, ValueError):
        return None


def _session_realized_pnl(
    closed: List[dict],
    session_started_at: Optional[str],
    *,
    harness_realized: Optional[float] = None,
) -> float:
    """Sum closed-trade PnL since session start, else harness session realized."""
    if session_started_at and closed:
        start_dt = _parse_trade_timestamp(session_started_at)
        if start_dt is not None:
            total = 0.0
            saw_timestamp = False
            for trade in closed:
                trade_dt = _parse_trade_timestamp(
                    trade.get("closed_at") or trade.get("exit_timestamp")
                )
                if trade_dt is None:
                    continue
                saw_timestamp = True
                if trade_dt >= start_dt:
                    total += float(trade.get("pnl") or 0)
            if saw_timestamp:
                return round(total, 4)
    if harness_realized is not None:
        return round(float(harness_realized), 4)
    return 0.0


def _closed_regime_pnl(closed: List[dict]) -> Dict[str, dict]:
    rollup: Dict[str, dict] = {}
    for t in closed:
        regime = t.get("regime", "unknown")
        if regime not in rollup:
            rollup[regime] = {"trades": 0, "pnl": 0.0, "wins": 0}
        rollup[regime]["trades"] += 1
        pnl = float(t.get("pnl", 0))
        rollup[regime]["pnl"] = round(rollup[regime]["pnl"] + pnl, 4)
        if pnl > 0:
            rollup[regime]["wins"] += 1
    for cell in rollup.values():
        n = cell["trades"]
        cell["win_rate_pct"] = round(100 * cell["wins"] / n, 1) if n else 0.0
        cell["pnl"] = round(cell["pnl"], 4)
    return rollup


def write_status_snapshot(
    engine: Any,
    *,
    extra: Optional[dict] = None,
) -> None:
    """Persist a non-fatal JSON status snapshot. Never raises to the trading loop."""
    try:
        config = engine.config
        out_path = resolve_status_path(config)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        pnl = engine.get_pnl()
        balances = _balance_fields(pnl, config)
        realized = balances["realized"]
        unrealized = balances["unrealized"]
        total_balance = balances["total_balance"]
        initial_balance = balances["initial_balance"]

        closed: List[dict] = []
        open_count = 0
        metrics_dict: Dict[str, Any] = {}
        if hasattr(engine, "execution") and engine.execution is not None:
            closed = engine.execution.get_closed_trades()
            open_count = len(getattr(engine.execution, "_open_positions", []) or [])
            soak = getattr(engine.execution, "soak_metrics", None)
            if soak is not None:
                metrics_dict = soak.to_dict()
            fee_rate = float(getattr(engine.config, "FEE_RATE", 0.001) or 0.001)
            from trading_bot.fee_math import round_trip_fee_pct_display

            metrics_dict["fee_rate"] = fee_rate
            metrics_dict["break_even_move_pct"] = round_trip_fee_pct_display(fee_rate)

        drawdown_pct = getattr(engine.risk_manager, "_current_drawdown_pct", None)
        kill_limit = getattr(engine.risk_manager, "max_drawdown_pct", None)
        soak_started = getattr(engine, "_soak_started_at", None)
        if soak_started is None:
            ledger = getattr(engine, "_soak_ledger", None)
            if ledger is not None and ledger.session_started_at:
                soak_started = ledger.session_started_at
            else:
                soak_started = datetime.now(timezone.utc).isoformat()
            engine._soak_started_at = soak_started

        cumulative_started = getattr(engine, "_cumulative_soak_started_at", None)
        ledger = getattr(engine, "_soak_ledger", None)
        if ledger is not None:
            cumulative_started = cumulative_started or ledger.cumulative_started_at

        harness_realized = None
        if hasattr(engine, "execution") and engine.execution is not None:
            harness_realized = round(
                float(getattr(engine.execution, "_realized_pnl", realized) or 0), 4
            )

        session_realized = _session_realized_pnl(
            closed,
            ledger.session_started_at if ledger is not None else None,
            harness_realized=harness_realized,
        )
        if ledger is not None:
            ledger.sync_runtime_summary(open_count, session_realized)
        ledger_summary = ledger.summary_dict() if ledger is not None else {}

        hold_policy = _hold_policy_from_config(config)
        open_meta = _open_position_details(engine, config=config)
        regime_pnl = _closed_regime_pnl(closed)

        # Wave 1 PR5: exit-reason mix from closed trades (ledger-trusted economics)
        from collections import Counter

        reason_counts = Counter(
            str(t.get("exit_reason") or "unknown") for t in closed
        )
        known_exit_keys = (
            "stop_loss",
            "take_profit",
            "max_hold",
            "trailing_stop",
            "stale_restored_purge",
            "slot_release",
            "manual_close",
        )
        exit_reason_counts = {
            k: int(reason_counts.get(k, 0)) for k in known_exit_keys
        }
        exit_reason_counts["other"] = int(
            sum(v for k, v in reason_counts.items() if k not in known_exit_keys)
        )
        n_closed_mix = max(1, sum(exit_reason_counts.values()))
        exit_mix_canonical_share = round(
            (
                exit_reason_counts["stop_loss"]
                + exit_reason_counts["take_profit"]
                + exit_reason_counts["max_hold"]
            )
            / n_closed_mix,
            4,
        )

        # Wave 1 PR6: honest live signal identity (Decision A — stoch_rsi_ens)
        strategy_preset = (
            getattr(config, "STRATEGY_PRESET", None)
            or getattr(config, "strategy_preset", None)
        )
        if strategy_preset is None:
            # Infer from yaml path / selector for status honesty
            cp = str(
                getattr(config, "config_path", "")
                or getattr(config, "_config_path", "")
                or ""
            )
            if bool(getattr(config, "ENABLE_REGIME_SELECTOR", False)):
                strategy_preset = "stoch_rsi_ens"
            elif "stoch_minimal" in cp or "bc72h" in cp:
                strategy_preset = "stoch_rsi_ens"
            else:
                strategy_preset = "unknown"
        signal_identity = str(strategy_preset)

        funding_closed = round(
            sum(float(t.get("funding_paid", 0) or 0) for t in closed), 4
        )
        funding_open = 0.0
        for entry in getattr(engine.execution, "_open_positions", []) or []:
            funding_open += float(entry.get("trade", {}).get("funding_paid_cumulative", 0) or 0)
        funding_open = round(funding_open, 4)

        ops_payload: Dict[str, Any] = {}
        ops_store = getattr(engine, "_ops_counters_store", None)
        if ops_store is not None and hasattr(engine, "execution") and engine.execution is not None:
            soak = getattr(engine.execution, "soak_metrics", None)
            if soak is not None:
                ops_payload = ops_store.persist(
                    soak,
                    ledger=ledger,
                    risk_manager=engine.risk_manager,
                )

        ledger_realized = (
            float(ledger_summary.get("realized_pnl"))
            if ledger_summary.get("realized_pnl") is not None
            else None
        )
        drift_usd = (
            round(realized - ledger_realized, 4)
            if ledger_realized is not None
            else None
        )
        pnl_source_drift_usd = (
            round(harness_realized - ledger_realized, 4)
            if harness_realized is not None and ledger_realized is not None
            else None
        )
        equity_source = (
            _equity_source(engine.execution)
            if hasattr(engine, "execution") and engine.execution is not None
            else "unknown"
        )
        deployed_entry = _deployed_entry_notional(
            engine.execution if hasattr(engine, "execution") else None
        )
        deployed_mark = 0.0
        if hasattr(engine, "execution") and engine.execution is not None:
            if hasattr(engine.execution, "_open_positions_market_value"):
                deployed_mark = float(engine.execution._open_positions_market_value())
        expected_equity = _expected_equity(
            initial_balance=initial_balance,
            realized=realized,
            unrealized=unrealized,
            equity_source=equity_source,
            deployed_entry=deployed_entry,
            deployed_mark=deployed_mark,
        )
        equity_drift_usd = round(total_balance - expected_equity, 4)
        ledger_drift = (
            drift_usd is not None and abs(drift_usd) > 0.01
        )

        payload = {
            "written_at": datetime.now(timezone.utc).isoformat(),
            "process_pid": os.getpid(),
            "soak_started_at": soak_started,
            "cumulative_soak_started_at": cumulative_started,
            "arm": (
                os.environ.get("PAPER_SOAK_ARM")
                or getattr(config, "PAPER_SOAK_ARM", None)
                or (
                    "sacred"
                    if "max_volume" in str(getattr(config, "config_path", ""))
                    else "champion"
                )
            ),
            "mode": getattr(config, "MODE", getattr(config, "mode", "unknown")),
            "config_path": getattr(config, "config_path", getattr(config, "_config_path", None)),
            "status_file": str(out_path),
            "strategy_preset": strategy_preset,
            "signal_identity": signal_identity,
            "economic_subject": "champion_soak",
            "exit_reason_counts": exit_reason_counts,
            "exit_mix_canonical_share": exit_mix_canonical_share,
            "market_data_interval_s": getattr(engine, "_market_data_interval", None),
            "signal_timeframe": getattr(config, "TIMEFRAME", None),
            "backtest_interval": getattr(config, "BACKTEST_INTERVAL", None),
            "micro_confirmation": (
                engine.micro_confirmation.status_snapshot()
                if getattr(engine, "micro_confirmation", None) is not None
                else {"enabled": False}
            ),
            "iteration_count": getattr(engine, "_iteration_count", 0),
            "open_positions": open_count,
            "closed_trades": len(closed),
            "session_round_trips": int(ops_payload.get("session_round_trips") or 0),
            "session_round_trips_trading": int(
                ops_payload.get("session_round_trips_trading") or 0
            ),
            "realized_pnl": round(realized, 4),
            "funding_paid_cumulative": round(funding_closed + funding_open, 4),
            "funding_paid_closed": funding_closed,
            "funding_paid_open": funding_open,
            "unrealized_pnl": round(unrealized, 4),
            "total_balance": round(total_balance, 4),
            "initial_balance": round(initial_balance, 4),
            "drawdown_pct": round(float(drawdown_pct), 4) if drawdown_pct is not None else None,
            "kill_switch_active": bool(
                drawdown_pct is not None
                and kill_limit is not None
                and float(drawdown_pct) >= float(kill_limit)
            ),
            "kill_switch_drawdown_limit_pct": kill_limit,
            "daily_loss_triggered": bool(
                getattr(engine.risk_manager, "daily_loss_triggered", False)
                or ops_payload.get("daily_loss_triggered")
            ),
            "equity_source": equity_source,
            "deployed_entry_notional": deployed_entry,
            "deployed_mark_notional": round(deployed_mark, 4),
            "ledger_realized_pnl": ledger_realized,
            "harness_realized_pnl": harness_realized,
            "status_realized_pnl": round(realized, 4),
            "ledger_status_drift": ledger_drift,
            "ledger_status_drift_usd": drift_usd,
            "pnl_source_drift_usd": pnl_source_drift_usd,
            "expected_equity": expected_equity,
            "equity_drift_usd": equity_drift_usd,
            "harness_execution_path": bool(
                hasattr(engine, "execution")
                and engine.execution is not None
                and getattr(engine.execution, "_use_harness_execution_path", lambda: False)()
            ),
            "enable_live_execution_model": bool(
                getattr(config, "ENABLE_LIVE_EXECUTION_MODEL", False)
            ),
            "execution_dry_run": bool(getattr(config, "EXECUTION_DRY_RUN", False)),
            "enable_regime_selector": bool(getattr(config, "ENABLE_REGIME_SELECTOR", False)),
            # Honesty fingerprint: live class strategies do NOT wire per-candle HMM
            # into stochastic birth the way vectorized harness runners do. Dual-path
            # claims must not assert parity until this is true.
            "live_signal_birth_per_candle_hmm": False,
            "max_hold_hours": hold_policy.get("max_hold_hours"),
            "regime_max_hold_hours": hold_policy.get("regime_max_hold_hours"),
            "selector_last_config": (
                getattr(engine.strategy, "_last_selector_config", None)
                if getattr(engine, "strategy", None) is not None
                else None
            ),
            "selector_last_regime": (
                getattr(engine.strategy, "_last_selector_regime", None)
                if getattr(engine, "strategy", None) is not None
                else None
            ),
            "selector_enabled_strategies": (
                sorted(getattr(engine.strategy, "_selector_enabled_strategy_names", None) or [])
                if getattr(engine, "strategy", None) is not None
                else []
            ),
            "selector_active_weights": (
                dict(getattr(engine.strategy, "_selector_active_weights", None) or {})
                if getattr(engine, "strategy", None) is not None
                else {}
            ),
            "metrics": metrics_dict,
            "regime_pnl": regime_pnl,
            **open_meta,
        }
        if ops_payload:
            payload["ops_counters"] = {
                "file": str(getattr(ops_store, "_path", "")),
                "signals_in": ops_payload.get("signals_in"),
                "signals_batches": ops_payload.get("signals_batches"),
                "session_closed_trades": ops_payload.get("session_closed_trades"),
                "session_round_trips": ops_payload.get("session_round_trips"),
                "session_round_trips_trading": ops_payload.get(
                    "session_round_trips_trading"
                ),
                "session_signals_in": ops_payload.get("session_signals_in"),
                "session_signals_batches": ops_payload.get("session_signals_batches"),
                "loop_errors": ops_payload.get("loop_errors"),
                "connector_errors": ops_payload.get("connector_errors"),
                "daily_loss_triggered": ops_payload.get("daily_loss_triggered"),
                "last_exit_reason": ops_payload.get("last_exit_reason"),
                "last_round_trip_at": ops_payload.get("last_round_trip_at"),
                "last_round_trip_reason": ops_payload.get("last_round_trip_reason"),
            }
        if ledger_summary:
            payload["ledger"] = {
                "closed_trades": ledger_summary.get("closed_trades"),
                "session_closed_trades": ledger_summary.get("session_closed_trades"),
                "session_realized_pnl": ledger_summary.get("session_realized_pnl"),
                "open_positions": ledger_summary.get("open_positions"),
                "realized_pnl": ledger_summary.get("realized_pnl"),
                "funding_paid_cumulative": ledger_summary.get("funding_paid_cumulative"),
                "ledger_file": str(
                    (ledger.ledger_dir / f"{ledger.arm}_closed_trades.jsonl")
                    if ledger is not None
                    else ""
                ),
            }
        if extra:
            payload.update(extra)

        tmp = out_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2))
        tmp.replace(out_path)
        _sync_arm_pidfile(out_path, payload["process_pid"])
    except Exception as err:
        logger.debug(f"[StatusSnapshot] write failed (non-fatal): {err}")