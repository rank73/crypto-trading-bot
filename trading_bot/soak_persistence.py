"""
Paper soak ledger persistence and status archiving.

- Append-only closed-trade JSONL survives process restarts (Gate D audit).
- Ledger summary holds cumulative counters across sessions.
- Status snapshots archived on halt / pre-restart (watchdog + launcher).
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from trading_bot.execution import ExecutionEngine

logger = logging.getLogger(__name__)

DEFAULT_STATUS_DIR = Path("logs/paper_status")
DEFAULT_LEDGER_DIR = DEFAULT_STATUS_DIR / "ledger"
DEFAULT_ARCHIVE_DIR = DEFAULT_STATUS_DIR / "archive"


def soak_ledger_enabled(config: Any = None, connector: Any = None) -> bool:
    """
    True only for live soak processes — never offline replay/backtest runners.

    Primary guard: connector with ``_replay_mode`` (set by build_replay_engine).
    Secondary: ``PAPER_SOAK_REPLAY=1`` env for scripts that bypass TradeEngine.
    """
    if connector is not None and getattr(connector, "_replay_mode", False):
        return False
    if os.environ.get("PAPER_SOAK_REPLAY", "").strip().lower() in {"1", "true", "yes", "on"}:
        return False
    if os.environ.get("PAPER_SOAK_LEDGER", "").strip().lower() in {"0", "false", "no", "off"}:
        return False
    mode = getattr(config, "MODE", getattr(config, "mode", "")) if config else ""
    if str(mode).lower() == "paper":
        return True
    return os.environ.get("PAPER_SOAK_LEDGER", "").strip().lower() in {"1", "true", "yes", "on"}


def resolve_soak_arm(config: Any = None) -> str:
    arm = (
        os.environ.get("PAPER_SOAK_ARM")
        or (getattr(config, "PAPER_SOAK_ARM", None) if config else None)
        or (getattr(config, "paper_soak_arm", None) if config else None)
    )
    if arm in {"champion", "sacred"}:
        return str(arm)
    config_path = str(
        getattr(config, "config_path", None)
        or getattr(config, "_config_path", None)
        or ""
    )
    if "max_volume" in config_path:
        return "sacred"
    return "champion"


def _normalize_timestamp(ts: Any) -> str:
    """Normalize timestamps to comparable strings for dedup keys."""
    if ts is None:
        return ""
    if hasattr(ts, "isoformat") and callable(ts.isoformat):
        return str(ts.isoformat())
    return str(ts).strip()


def _position_id_suffix(position_id: str) -> Optional[int]:
    """Numeric suffix after the last colon, or None for bare IDs."""
    pid = str(position_id or "").strip()
    if ":" not in pid:
        return None
    try:
        return int(pid.rsplit(":", 1)[-1])
    except ValueError:
        return None


def _dedup_key_position_id(dedup_key: str) -> str:
    """Extract position_id from a dedup key (supports legacy position_id-only keys)."""
    key = str(dedup_key or "").strip()
    if "|" in key:
        return key.split("|", 1)[0]
    return key


def _trade_dedup_key(record: dict) -> str:
    """
    One close per round-trip; dual exit paths with identical payload dedupe.

    Key = position_id|entry_timestamp|exit_timestamp (timestamps as strings).
    """
    position_id = str(record.get("position_id") or "").strip()
    entry_ts = _normalize_timestamp(record.get("entry_timestamp"))
    exit_ts = _normalize_timestamp(
        record.get("exit_timestamp") or record.get("closed_at") or ""
    )
    if position_id and entry_ts and exit_ts:
        return f"{position_id}|{entry_ts}|{exit_ts}"
    symbol = record.get("symbol") or ""
    side = record.get("side") or ""
    return f"{symbol}|{side}|{exit_ts}"


def collect_reserved_position_ids(
    *,
    soak_ledger: Optional["SoakLedger"] = None,
    open_ledger: Optional["OpenPositionsLedger"] = None,
) -> tuple[set[str], int]:
    """Return (reserved position IDs, max numeric suffix) from ledgers."""
    reserved: set[str] = set()
    max_suffix = 0

    if soak_ledger is not None:
        for key in soak_ledger._dedup_keys:
            pid = _dedup_key_position_id(key)
            if pid:
                reserved.add(pid)
                suffix = _position_id_suffix(pid)
                if suffix is not None:
                    max_suffix = max(max_suffix, suffix)

    if open_ledger is not None:
        for pid in open_ledger._open_ids:
            pid_s = str(pid)
            reserved.add(pid_s)
            suffix = _position_id_suffix(pid_s)
            if suffix is not None:
                max_suffix = max(max_suffix, suffix)

    return reserved, max_suffix


def normalize_bare_position_id(position_id: str, symbol: str) -> str:
    """
    Return suffixed position_id; bare symbol-only IDs are assigned on restore.
    """
    pid = str(position_id or "").strip()
    sym = str(symbol or "").strip()
    if not pid:
        return pid
    if ":" in pid:
        return pid
    norm_pid = pid.replace("/", "")
    norm_sym = sym.replace("/", "")
    if pid == sym or norm_pid == norm_sym:
        return pid
    return pid


@dataclass
class SoakLedger:
    """Cumulative closed-trade ledger for one soak arm."""

    arm: str
    ledger_dir: Path = field(default_factory=lambda: DEFAULT_LEDGER_DIR)
    enabled: bool = True

    def __post_init__(self) -> None:
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        self._trades_path = self.ledger_dir / f"{self.arm}_closed_trades.jsonl"
        self._summary_path = self.ledger_dir / f"{self.arm}_ledger_summary.json"
        self._dedup_index_path = self.ledger_dir / f"{self.arm}_dedup_keys.json"
        self._dedup_keys: set[str] = set()
        self._summary: Dict[str, Any] = {}
        self._load_dedup_index()
        self._load_summary()

    @property
    def cumulative_started_at(self) -> Optional[str]:
        return self._summary.get("cumulative_started_at")

    @property
    def session_started_at(self) -> Optional[str]:
        return self._summary.get("session_started_at")

    @property
    def closed_trades(self) -> int:
        return int(self._summary.get("closed_trades") or 0)

    @property
    def realized_pnl(self) -> float:
        return float(self._summary.get("realized_pnl") or 0.0)

    @property
    def funding_paid_cumulative(self) -> float:
        return float(self._summary.get("funding_paid_cumulative") or 0.0)

    def _load_dedup_index(self) -> None:
        if not self._dedup_index_path.exists():
            return
        try:
            keys = json.loads(self._dedup_index_path.read_text())
            if isinstance(keys, list):
                self._dedup_keys = set(str(k) for k in keys)
        except (json.JSONDecodeError, OSError) as err:
            logger.warning("[SoakLedger] dedup index load failed: %s", err)

    def _save_dedup_index(self) -> None:
        tmp = self._dedup_index_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(sorted(self._dedup_keys)))
        tmp.replace(self._dedup_index_path)

    def _load_summary(self) -> None:
        if not self._summary_path.exists():
            self._summary = {}
            return
        try:
            self._summary = json.loads(self._summary_path.read_text())
        except (json.JSONDecodeError, OSError) as err:
            logger.warning("[SoakLedger] summary load failed: %s", err)
            self._summary = {}

    def _save_summary(self) -> None:
        self._summary["updated_at"] = datetime.now(timezone.utc).isoformat()
        tmp = self._summary_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._summary, indent=2))
        tmp.replace(self._summary_path)

    def begin_session(self) -> None:
        """Mark a new process session (R1: session = this process).

        Sets a fresh session_started_at and zeros session_closed_trades.
        Cumulative closed_trades / realized_pnl are left intact.
        """
        if not self.enabled:
            return
        now = datetime.now(timezone.utc).isoformat()
        if not self._summary.get("cumulative_started_at"):
            self._summary["cumulative_started_at"] = now
        self._summary["session_started_at"] = now
        self._summary["session_closed_trades"] = 0
        self._summary.setdefault("arm", self.arm)
        self._save_summary()

    def load_closed_trades(self) -> List[dict]:
        if not self._trades_path.exists():
            return []
        rows: List[dict] = []
        for line in self._trades_path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows

    def _count_session_closes(self, session_started_at: Optional[str]) -> int:
        """Count closed JSONL rows with closed_at/exit_timestamp >= session start."""
        if not session_started_at:
            return 0
        try:
            start = datetime.fromisoformat(
                str(session_started_at).replace("Z", "+00:00")
            )
        except ValueError:
            return 0
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        n = 0
        for row in self.load_closed_trades():
            raw = row.get("closed_at") or row.get("exit_timestamp")
            if not raw:
                continue
            try:
                ts = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            except ValueError:
                continue
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts >= start:
                n += 1
        return n

    def recompute_session_closed_trades(self) -> int:
        """Recompute session_closed_trades from JSONL (never bare-zero with old stamp)."""
        started = self._summary.get("session_started_at")
        n = self._count_session_closes(started)
        self._summary["session_closed_trades"] = n
        self._save_summary()
        return n

    def restore_into_execution(self, execution: "ExecutionEngine") -> int:
        """Reload ledger into ExecutionEngine in-memory state. Returns trade count.

        Wave 1 PR3 (R1): always begin a new process session after restore so
        session_closed_trades starts at 0 with a fresh session_started_at.
        Never zero the counter while keeping a stale session stamp.
        """
        if not self.enabled:
            return 0
        trades = self.load_closed_trades()
        if not trades:
            self.begin_session()
            return 0

        execution._closed_trades = [
            {k: v for k, v in t.items() if not str(k).startswith("_")}
            for t in trades
        ]
        execution._realized_pnl = round(
            sum(float(t.get("pnl") or 0) for t in trades), 4
        )
        self._summary["closed_trades"] = len(trades)
        self._summary["realized_pnl"] = execution._realized_pnl
        self._summary["funding_paid_cumulative"] = round(
            sum(float(t.get("funding_paid") or 0) for t in trades), 4
        )
        # R1: new process session after restore (fresh stamp + session count 0)
        self.begin_session()
        logger.info(
            "[SoakLedger] restored %s: %d closes, realized_pnl=$%.4f",
            self.arm,
            len(trades),
            execution._realized_pnl,
        )
        return len(trades)

    def append_closed_trade(self, record: dict) -> bool:
        """
        Append one closed trade if not duplicate. Returns True when persisted.
        """
        if not self.enabled:
            return False

        now = datetime.now(timezone.utc).isoformat()
        if not self._summary.get("cumulative_started_at"):
            self._summary["cumulative_started_at"] = now
        self._summary.setdefault("arm", self.arm)
        self._summary.setdefault("session_started_at", now)

        payload = dict(record)
        payload.setdefault("closed_at", now)
        dedup = _trade_dedup_key(payload)
        if dedup in self._dedup_keys:
            logger.debug("[SoakLedger] skip duplicate close %s", dedup)
            return False

        pnl = float(payload.get("pnl") or 0)
        funding = float(payload.get("funding_paid") or 0)
        seq = int(self._summary.get("closed_trades") or 0) + 1
        payload["_seq"] = seq
        payload["_dedup_key"] = dedup

        with self._trades_path.open("a") as f:
            f.write(json.dumps(payload) + "\n")

        try:
            from .trade_notify import notify_close

            notify_close(payload, arm=self.arm)
        except Exception:
            pass

        # L1 RTHI shadow co-tags (observe-only; never affects PnL / entries)
        try:
            from .rthi_shadow_tags import maybe_tag_trade_live

            root = self.ledger_dir.parent.parent  # logs/paper_status/ledger -> project root? 
            # ledger_dir is typically <root>/logs/paper_status/ledger
            project_root = self.ledger_dir
            for _ in range(4):
                if (project_root / "main.py").exists() or (project_root / "trading_bot").is_dir():
                    break
                project_root = project_root.parent
            tags_path = self.ledger_dir / f"{self.arm}_rthi_shadow_tags.jsonl"
            maybe_tag_trade_live(
                payload,
                kind="close",
                config=None,
                tags_path=tags_path,
                project_root=project_root,
            )
        except Exception:
            pass

        self._dedup_keys.add(dedup)
        self._save_dedup_index()

        self._summary["closed_trades"] = seq
        self._summary["session_closed_trades"] = int(
            self._summary.get("session_closed_trades") or 0
        ) + 1
        self._summary["realized_pnl"] = round(
            float(self._summary.get("realized_pnl") or 0) + pnl, 4
        )
        self._summary["funding_paid_cumulative"] = round(
            float(self._summary.get("funding_paid_cumulative") or 0) + funding, 4
        )
        self._save_summary()
        return True

    def sync_runtime_summary(self, open_count: int, session_realized: float) -> None:
        """Persist live open count and session realized PnL into ledger summary."""
        if not self.enabled:
            return
        self._summary["open_positions"] = int(open_count)
        self._summary["session_realized_pnl"] = round(float(session_realized), 4)
        self._summary.setdefault("arm", self.arm)
        self._summary.setdefault("last_updated", datetime.now(timezone.utc).isoformat())
        self._save_summary()

    def summary_dict(self) -> Dict[str, Any]:
        return dict(self._summary)


@dataclass
class OpsCountersStore:
    """Persist cumulative soak ops counters across process restarts."""

    arm: str
    ledger_dir: Path = field(default_factory=lambda: DEFAULT_LEDGER_DIR)

    def __post_init__(self) -> None:
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        self._path = self.ledger_dir / f"{self.arm}_ops_counters.json"
        self._data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if not self._path.exists():
            return {}
        try:
            data = json.loads(self._path.read_text())
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError) as err:
            logger.warning("[OpsCounters] load failed: %s", err)
            return {}

    def _save(self, payload: Dict[str, Any]) -> None:
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2))
        tmp.replace(self._path)
        self._data = dict(payload)

    def restore_session(self, metrics: Any, risk_manager: Any) -> None:
        from .soak_metrics import CUMULATIVE_COUNTER_KEYS

        if self._data:
            metrics.apply_persisted_base(self._data)
            if self._data.get("daily_loss_triggered") and risk_manager is not None:
                risk_manager.restore_daily_loss_triggered(True)

    def note_exit(self, exit_reason: str) -> None:
        self._data["last_exit_reason"] = str(exit_reason or "unknown")
        self._data["last_exit_at"] = datetime.now(timezone.utc).isoformat()

    def reset_session_counters(self) -> None:
        """Reset per-process session counters (survives cumulative ops base)."""
        self._data["session_round_trips"] = 0
        self._data["session_round_trips_trading"] = 0
        self._data["session_signals_in"] = 0
        self._data["session_signals_batches"] = 0
        self._data["session_loop_errors"] = 0
        self._data["session_connector_errors"] = 0
        self._data.pop("last_round_trip_at", None)
        self._data.pop("last_round_trip_reason", None)

    def rebaseline_inflated_signals_batches(self, metrics: Any) -> bool:
        """
        Align cumulative signals_batches with signals_in when pre-fix inflation detected.

        Pre-filter batch counting inflated persisted batches vs deduped unique signals.
        """
        cum_batches = int(metrics.cumulative_value("signals_batches"))
        cum_unique = int(metrics.cumulative_value("signals_in"))
        if cum_batches <= 0 or cum_unique <= 0:
            return False
        if (cum_batches / cum_unique) <= 5.0:
            return False

        session_batches = int(getattr(metrics, "signals_batches", 0) or 0)
        target = cum_unique
        self._data["signals_batches"] = target
        metrics._persisted_base["signals_batches"] = target - session_batches
        logger.warning(
            "[OpsCounters] rebaselined inflated signals_batches %d -> %d (unique=%d)",
            cum_batches,
            target,
            cum_unique,
        )
        return True

    def note_round_trip(self, exit_reason: str) -> None:
        """
        Count every close event (incl. dedup-skipped harness exits).

        ``session_round_trips_trading`` excludes restart ``manual_close`` cleanup.
        """
        reason = str(exit_reason or "unknown")
        now = datetime.now(timezone.utc).isoformat()
        self._data["session_round_trips"] = int(self._data.get("session_round_trips") or 0) + 1
        if reason != "manual_close":
            self._data["session_round_trips_trading"] = int(
                self._data.get("session_round_trips_trading") or 0
            ) + 1
            self._data["last_exit_reason"] = reason
            self._data["last_exit_at"] = now
        self._data["last_round_trip_at"] = now
        self._data["last_round_trip_reason"] = reason

    def note_daily_loss_triggered(self) -> None:
        if not self._data.get("daily_loss_triggered"):
            self._data["daily_loss_triggered_at"] = datetime.now(timezone.utc).isoformat()
        self._data["daily_loss_triggered"] = True

    def build_payload(
        self,
        metrics: Any,
        *,
        ledger: Optional["SoakLedger"] = None,
        risk_manager: Any = None,
    ) -> Dict[str, Any]:
        from .soak_metrics import CUMULATIVE_COUNTER_KEYS

        now = datetime.now(timezone.utc).isoformat()
        cumulative = metrics.cumulative_dict()
        session = metrics.to_dict()
        daily_loss = bool(
            getattr(risk_manager, "daily_loss_triggered", False)
            or self._data.get("daily_loss_triggered")
        )
        if daily_loss and not self._data.get("daily_loss_triggered_at"):
            self._data["daily_loss_triggered_at"] = now

        # Prefer ledger even when value is 0 (``or`` would treat 0 as missing).
        ledger_session_closed = (
            ledger.summary_dict().get("session_closed_trades") if ledger else None
        )
        if ledger_session_closed is not None:
            session_closed_trades = int(ledger_session_closed)
        else:
            session_closed_trades = int(self._data.get("session_closed_trades") or 0)

        payload: Dict[str, Any] = {
            "arm": self.arm,
            "updated_at": now,
            "cumulative_started_at": self._data.get("cumulative_started_at") or now,
            **{key: cumulative[key] for key in CUMULATIVE_COUNTER_KEYS},
            "session_closed_trades": session_closed_trades,
            "session_round_trips": int(self._data.get("session_round_trips") or 0),
            "session_round_trips_trading": int(
                self._data.get("session_round_trips_trading") or 0
            ),
            "last_round_trip_at": self._data.get("last_round_trip_at"),
            "last_round_trip_reason": self._data.get("last_round_trip_reason"),
            "daily_loss_triggered": daily_loss,
            "daily_loss_triggered_at": self._data.get("daily_loss_triggered_at"),
            "last_exit_reason": self._data.get("last_exit_reason"),
            "last_exit_at": self._data.get("last_exit_at"),
            "session_signals_in": int(session.get("signals_in") or 0),
            "session_signals_batches": int(session.get("signals_batches") or 0),
            "session_loop_errors": int(session.get("loop_errors") or 0),
            "session_connector_errors": int(session.get("connector_errors") or 0),
        }
        return payload

    def persist(
        self,
        metrics: Any,
        *,
        ledger: Optional["SoakLedger"] = None,
        risk_manager: Any = None,
    ) -> Dict[str, Any]:
        payload = self.build_payload(metrics, ledger=ledger, risk_manager=risk_manager)
        if payload.get("daily_loss_triggered"):
            self._data["daily_loss_triggered"] = True
            if not self._data.get("daily_loss_triggered_at"):
                self._data["daily_loss_triggered_at"] = payload.get("daily_loss_triggered_at")
        self._data.setdefault("cumulative_started_at", payload.get("cumulative_started_at"))
        self._data["last_exit_reason"] = payload.get("last_exit_reason")
        self._data["last_exit_at"] = payload.get("last_exit_at")
        merged = {**self._data, **payload}
        self._save(merged)
        return merged


def _serialize_trade_dict(trade: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in trade.items():
        if isinstance(value, datetime):
            out[key] = value.isoformat()
        elif hasattr(value, "isoformat") and callable(value.isoformat):
            out[key] = value.isoformat()
        else:
            out[key] = value
    return out


def _deserialize_trade_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    trade = dict(data)
    for key in ("entry_timestamp", "timestamp", "exit_timestamp"):
        raw = trade.get(key)
        if isinstance(raw, str) and raw:
            try:
                trade[key] = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                pass
    return trade


def _serialize_position(position: "Position") -> Dict[str, Any]:
    return {
        "symbol": position.symbol,
        "side": position.side,
        "size": float(position.size),
        "entry_price": float(position.entry_price),
        "current_price": float(position.current_price or position.entry_price),
        "unrealized_pnl": float(position.unrealized_pnl or 0),
        "stop_loss": position.stop_loss,
        "take_profit": position.take_profit,
        "trailing_stop_active": bool(position.trailing_stop_active),
        "trailing_stop_price": position.trailing_stop_price,
        "highest_price_long": position.highest_price_long,
        "lowest_price_short": position.lowest_price_short,
    }


def _deserialize_position(data: Dict[str, Any]) -> "Position":
    from .models import Position

    position = Position(
        symbol=str(data["symbol"]),
        side=data["side"],
        size=float(data["size"]),
        entry_price=float(data["entry_price"]),
    )
    position.current_price = float(data.get("current_price") or data["entry_price"])
    position.unrealized_pnl = float(data.get("unrealized_pnl") or 0)
    if data.get("stop_loss") is not None:
        position.set_stop_loss(float(data["stop_loss"]))
    if data.get("take_profit") is not None:
        position.set_take_profit(float(data["take_profit"]))
    position.trailing_stop_active = bool(data.get("trailing_stop_active"))
    position.trailing_stop_price = data.get("trailing_stop_price")
    position.highest_price_long = data.get("highest_price_long")
    position.lowest_price_short = data.get("lowest_price_short")
    return position


@dataclass
class OpenPositionsLedger:
    """Append-only open position ledger for crash-safe execution restore."""

    arm: str
    ledger_dir: Path = field(default_factory=lambda: DEFAULT_LEDGER_DIR)
    enabled: bool = True

    def __post_init__(self) -> None:
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        self._path = self.ledger_dir / f"{self.arm}_open_positions.jsonl"
        self._open_ids: set[str] = set()
        self._refresh_open_index()

    def _refresh_open_index(self) -> None:
        self._open_ids = {rec["position_id"] for rec in self._iter_open_records()}

    def _append_line(self, record: Dict[str, Any]) -> None:
        if not self.enabled:
            return
        with self._path.open("a") as handle:
            handle.write(json.dumps(record, default=str) + "\n")

    def _iter_open_records(self) -> List[Dict[str, Any]]:
        if not self._path.exists():
            return []
        opens: Dict[str, Dict[str, Any]] = {}
        for line in self._path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            event = record.get("event")
            position_id = str(record.get("position_id") or "")
            if not position_id:
                continue
            if event == "open":
                opens[position_id] = record
            elif event == "close":
                opens.pop(position_id, None)
        return list(opens.values())

    def append_open(
        self,
        *,
        position_id: str,
        position: "Position",
        trade: Dict[str, Any],
        harness_free_cash: Optional[float] = None,
        open_slots: Optional[int] = None,
        max_slots: Optional[int] = None,
    ) -> None:
        if not self.enabled or position_id in self._open_ids:
            return
        now = datetime.now(timezone.utc).isoformat()
        deployed = abs(float(position.size)) * float(position.entry_price or 0)
        record = {
            "event": "open",
            "arm": self.arm,
            "position_id": position_id,
            "opened_at": now,
            "position": _serialize_position(position),
            "trade": _serialize_trade_dict(trade),
            "deployed_notional": round(deployed, 6),
            "harness_free_cash": harness_free_cash,
        }
        self._append_line(record)
        self._open_ids.add(position_id)
        try:
            from .trade_notify import notify_open

            notify_open(
                position_id=position_id,
                position=position,
                trade=trade,
                deployed_notional=deployed,
                open_slots=open_slots,
                max_slots=max_slots,
                arm=self.arm,
            )
        except Exception:
            pass

        # L1 RTHI shadow co-tag on open (observe-only)
        try:
            from .rthi_shadow_tags import maybe_tag_trade_live

            project_root = self.ledger_dir
            for _ in range(4):
                if (project_root / "main.py").exists() or (project_root / "trading_bot").is_dir():
                    break
                project_root = project_root.parent
            trade_rec = {
                "position_id": position_id,
                "symbol": getattr(position, "symbol", None) or (trade or {}).get("symbol"),
                "side": getattr(position, "side", None) or (trade or {}).get("side"),
                "entry_timestamp": (trade or {}).get("entry_timestamp")
                or (trade or {}).get("timestamp")
                or now,
                "confidence": (trade or {}).get("confidence"),
                "regime": (trade or {}).get("regime"),
                "strategy": (trade or {}).get("strategy") or (trade or {}).get("strategy_name"),
            }
            tags_path = self.ledger_dir / f"{self.arm}_rthi_shadow_tags.jsonl"
            maybe_tag_trade_live(
                trade_rec,
                kind="open",
                config=None,
                tags_path=tags_path,
                project_root=project_root,
            )
        except Exception:
            pass

    def append_close(self, position_id: str, *, exit_reason: str = "unknown") -> None:
        if not self.enabled or position_id not in self._open_ids:
            return
        record = {
            "event": "close",
            "arm": self.arm,
            "position_id": position_id,
            "closed_at": datetime.now(timezone.utc).isoformat(),
            "exit_reason": str(exit_reason or "unknown"),
        }
        self._append_line(record)
        self._open_ids.discard(position_id)

    def close_all_opens(self, *, exit_reason: str = "pre_restart_cleanup") -> int:
        """Append close events for every open row (pre-restart ledger hygiene)."""
        if not self.enabled:
            return 0
        closed = 0
        for record in self._iter_open_records():
            position_id = str(record.get("position_id") or "")
            if not position_id:
                continue
            self.append_close(position_id, exit_reason=exit_reason)
            closed += 1
        return closed

    def import_from_persistence_file(self, persistence_path: Path) -> int:
        """One-time migration from arm positions.json into the open ledger."""
        if not self.enabled or self._iter_open_records():
            return 0
        if not persistence_path.exists():
            return 0
        try:
            payload = json.loads(persistence_path.read_text())
        except (json.JSONDecodeError, OSError):
            return 0
        imported = 0
        for position_id, pos_data in (payload.get("positions") or {}).items():
            position = _deserialize_position(pos_data)
            trade = {
                "position_id": position_id,
                "symbol": position.symbol,
                "side": position.side,
                "size": position.size,
                "entry_price": position.entry_price,
                "stop_loss": position.stop_loss,
                "take_profit": position.take_profit,
                "regime": {},
            }
            self.append_open(
                position_id=str(position_id),
                position=position,
                trade=trade,
                harness_free_cash=None,
            )
            imported += 1
        return imported

    def restore_into_execution(self, execution: "ExecutionEngine") -> int:
        """Hydrate execution._open_positions from ledger. Returns open count.

        Wave 1 PR2: backfill SL/TP/trailing_params freeze from config so restored
        legs cannot re-enable trailing when global trail is off.
        """
        if not self.enabled:
            return 0
        records = self._iter_open_records()
        if not records:
            return 0

        execution._floor_position_id_counter()
        cfg = getattr(execution, "config", None)
        try:
            from trading_bot.execution_helpers import ensure_trade_exit_freeze
        except Exception:
            ensure_trade_exit_freeze = None  # type: ignore[assignment]

        restored: List[Dict[str, Any]] = []
        for record in records:
            raw_id = str(record["position_id"])
            position = _deserialize_position(record["position"])
            trade = _deserialize_trade_dict(record.get("trade") or {})
            if ":" not in raw_id:
                position_id = execution._new_position_id(position.symbol)
                logger.info(
                    "[OpenPositionsLedger] normalized bare position_id %s -> %s",
                    raw_id,
                    position_id,
                )
            else:
                position_id = raw_id
                execution._bump_position_id_counter(position_id)
            trade["position_id"] = position_id
            if ensure_trade_exit_freeze is not None and cfg is not None:
                trade = ensure_trade_exit_freeze(trade, position, cfg)
            restored.append({"id": position_id, "position": position, "trade": trade})

        execution._open_positions = restored
        for entry in restored:
            execution.risk_manager.add_exposure_for_position(entry["position"])
            if execution._use_harness_execution_path():
                pos_key = id(entry["position"])
                execution._harness_position_ids[pos_key] = entry["id"]

        execution.persistence.save_positions(execution._positions_for_persistence())
        logger.info(
            "[OpenPositionsLedger] restored %s: %d open positions",
            self.arm,
            len(restored),
        )
        return len(restored)

    @property
    def open_count(self) -> int:
        return len(self._open_ids)


def open_ledger_for_config(config: Any) -> OpenPositionsLedger:
    arm = resolve_soak_arm(config)
    return OpenPositionsLedger(arm=arm, enabled=soak_ledger_enabled(config))


def ops_counters_for_config(config: Any) -> OpsCountersStore:
    arm = resolve_soak_arm(config)
    return OpsCountersStore(arm=arm)


def ledger_for_config(config: Any) -> SoakLedger:
    arm = resolve_soak_arm(config)
    return SoakLedger(arm=arm, enabled=soak_ledger_enabled(config))


def archive_status_snapshot(
    status_path: Path,
    *,
    reason: str,
    archive_dir: Path = DEFAULT_ARCHIVE_DIR,
    extra_paths: Optional[List[Path]] = None,
) -> Optional[Path]:
    """
    Copy status (+ optional ledger files) into a timestamped archive folder.
    Returns archive directory path, or None if status missing.
    """
    if not status_path.exists():
        return None

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    arm = "champion" if "champion" in status_path.name else "sacred" if "sacred" in status_path.name else "status"
    safe_reason = "".join(c if c.isalnum() or c in "-_" else "_" for c in reason)[:48]
    dest_dir = archive_dir / f"{ts}_{arm}_{safe_reason}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(status_path, dest_dir / status_path.name)

    paths_to_copy = list(extra_paths or [])
    ledger_dir = status_path.parent / "ledger"
    if ledger_dir.is_dir():
        for name in (
            f"{arm}_ledger_summary.json",
            f"{arm}_closed_trades.jsonl",
            f"{arm}_dedup_keys.json",
            f"{arm}_ops_counters.json",
            f"{arm}_open_positions.jsonl",
        ):
            src = ledger_dir / name
            if src.exists():
                paths_to_copy.append(src)

    for src in paths_to_copy:
        if src.exists():
            shutil.copy2(src, dest_dir / src.name)

    meta = {
        "archived_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
        "arm": arm,
        "source_status": str(status_path),
        "files": sorted(p.name for p in dest_dir.iterdir()),
    }
    (dest_dir / "archive_meta.json").write_text(json.dumps(meta, indent=2))
    logger.info("[SoakArchive] %s -> %s (%s)", status_path.name, dest_dir, reason)
    return dest_dir


def archive_arm_if_present(arm: str, *, reason: str, status_dir: Path = DEFAULT_STATUS_DIR) -> Optional[Path]:
    status_path = status_dir / f"{arm}_status.json"
    return archive_status_snapshot(status_path, reason=reason, archive_dir=status_dir / "archive")