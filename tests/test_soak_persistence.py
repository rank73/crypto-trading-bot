"""Tests for paper soak ledger persistence and status archiving."""

from __future__ import annotations

import json
from pathlib import Path

from trading_bot.soak_metrics import SoakMetrics
from trading_bot.models import Position
from trading_bot.soak_persistence import (
    OpenPositionsLedger,
    OpsCountersStore,
    SoakLedger,
    archive_status_snapshot,
    soak_ledger_enabled,
)


class _FakeExecution:
    def __init__(self) -> None:
        self._closed_trades: list = []
        self._realized_pnl = 0.0

    def _record_pnl(self) -> None:
        pass


def test_ledger_append_restore_and_dedup(tmp_path: Path):
    ledger = SoakLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    ledger.begin_session()

    record = {
        "position_id": "BTC/USDT:1",
        "symbol": "BTC/USDT",
        "side": "long",
        "pnl": 1.5,
        "exit_price": 100.0,
        "entry_timestamp": "2026-06-23T12:00:00+00:00",
        "exit_timestamp": "2026-06-24T12:00:00+00:00",
    }

    from trading_bot.execution import ExecutionEngine

    engine = ExecutionEngine(
        connector=None,  # type: ignore[arg-type]
        risk_manager=None,  # type: ignore[arg-type]
        order_tracker=None,  # type: ignore[arg-type]
        persistence=None,  # type: ignore[arg-type]
    )
    engine.set_soak_ledger(ledger)
    assert engine._register_closed_trade(record) is True
    assert engine._register_closed_trade(record) is False
    assert len(engine._closed_trades) == 1
    assert engine._realized_pnl == 1.5
    assert ledger.closed_trades == 1

    same_pos_diff_entry = {
        **record,
        "entry_timestamp": "2026-06-22T12:00:00+00:00",
        "pnl": 2.5,
    }
    assert engine._register_closed_trade(same_pos_diff_entry) is True
    assert len(engine._closed_trades) == 2
    assert engine._realized_pnl == 4.0
    assert ledger.closed_trades == 2

    dup_exit_time = {**record, "exit_timestamp": "2026-06-24T13:00:00+00:00", "pnl": 99.0}
    assert engine._register_closed_trade(dup_exit_time) is True
    assert len(engine._closed_trades) == 3
    assert engine._realized_pnl == 103.0

    ops = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    engine.set_ops_counters_store(ops)
    engine._record_close_in_ledger("BTC/USDT:1", "trailing_stop")
    assert engine._register_closed_trade(record) is False
    assert len(engine._closed_trades) == 3
    payload = ops.persist(SoakMetrics(), ledger=ledger, risk_manager=None)
    assert payload["session_round_trips_trading"] == 1

    engine2 = ExecutionEngine(
        connector=None,  # type: ignore[arg-type]
        risk_manager=None,  # type: ignore[arg-type]
        order_tracker=None,  # type: ignore[arg-type]
        persistence=None,  # type: ignore[arg-type]
    )
    ledger2 = SoakLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    engine2.set_soak_ledger(ledger2)
    restored = ledger2.restore_into_execution(engine2)
    assert restored == 3
    assert engine2._realized_pnl == 103.0


def test_ops_counters_persist_restore(tmp_path: Path):
    store = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    metrics = SoakMetrics()
    metrics.signals_in = 12
    metrics.signals_batches = 3
    metrics.loop_errors = 1

    payload = store.persist(metrics, ledger=None, risk_manager=None)
    assert payload["signals_in"] == 12
    assert payload["session_signals_in"] == 12

    metrics2 = SoakMetrics()
    store2 = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    store2.restore_session(metrics2, risk_manager=None)
    metrics2.signals_in = 5
    assert metrics2.cumulative_value("signals_in") == 17


def test_session_closed_trades_ledger_zero_not_overwritten_by_ops(tmp_path: Path):
    """Ledger session_closed_trades=0 must not fall through to stale ops value."""
    ledger = SoakLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    ledger.begin_session()
    assert ledger.summary_dict().get("session_closed_trades") == 0

    store = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    # Stale ops value that previously won via ``0 or ops`` chain.
    store._data["session_closed_trades"] = 2

    payload = store.build_payload(SoakMetrics(), ledger=ledger, risk_manager=None)
    assert payload["session_closed_trades"] == 0


def test_ops_counters_persist_restore_with_deduped_signals(tmp_path: Path):
    from datetime import datetime, timezone

    from trading_bot.models import Signal

    store = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    metrics = SoakMetrics()
    sig = Signal(
        symbol="BTC/USDT",
        side="long",
        size=0.01,
        timestamp=datetime(2026, 7, 3, 10, 5, tzinfo=timezone.utc),
    )
    assert metrics.record_signals_emitted([sig, sig]) == 1
    metrics.signals_batches = 4
    store.persist(metrics, ledger=None, risk_manager=None)

    metrics2 = SoakMetrics()
    OpsCountersStore(arm="champion", ledger_dir=tmp_path).restore_session(metrics2, risk_manager=None)
    assert metrics2.signals_in == 0
    assert metrics2.cumulative_value("signals_in") == 1
    assert metrics2.record_signals_emitted([sig]) == 1
    assert metrics2.record_signals_emitted([sig]) == 0
    assert metrics2.cumulative_value("signals_in") == 2


def test_ops_counters_daily_loss_latched(tmp_path: Path):
    class _RM:
        def __init__(self) -> None:
            self._daily_loss_triggered = False

        @property
        def daily_loss_triggered(self) -> bool:
            return self._daily_loss_triggered

        def restore_daily_loss_triggered(self, value: bool) -> None:
            self._daily_loss_triggered = bool(value)

    store = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    rm = _RM()
    store.note_daily_loss_triggered()
    store.persist(SoakMetrics(), ledger=None, risk_manager=rm)

    metrics = SoakMetrics()
    rm2 = _RM()
    OpsCountersStore(arm="champion", ledger_dir=tmp_path).restore_session(metrics, rm2)
    assert rm2.daily_loss_triggered is True


def test_ops_counters_note_exit(tmp_path: Path):
    store = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    store.note_exit("take_profit")
    payload = store.persist(SoakMetrics(), ledger=None, risk_manager=None)
    assert payload["last_exit_reason"] == "take_profit"
    assert payload["last_exit_at"]


def test_ops_counters_note_round_trip(tmp_path: Path):
    store = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    store.note_round_trip("trailing_stop")
    store.note_round_trip("manual_close")
    store.note_round_trip("trailing_stop")
    payload = store.persist(SoakMetrics(), ledger=None, risk_manager=None)
    assert payload["session_round_trips"] == 3
    assert payload["session_round_trips_trading"] == 2
    assert payload["last_round_trip_reason"] == "trailing_stop"
    assert payload["last_exit_reason"] == "trailing_stop"

    store.reset_session_counters()
    payload2 = store.persist(SoakMetrics(), ledger=None, risk_manager=None)
    assert payload2["session_round_trips"] == 0
    assert payload2["session_round_trips_trading"] == 0
    assert payload2["session_signals_in"] == 0
    assert payload2["session_signals_batches"] == 0


def test_ops_counters_rebaseline_inflated_signals_batches(tmp_path: Path):
    store = OpsCountersStore(arm="champion", ledger_dir=tmp_path)
    store._data["signals_batches"] = 126
    store._data["signals_in"] = 2

    metrics = SoakMetrics()
    store.restore_session(metrics, risk_manager=None)
    assert metrics.cumulative_value("signals_batches") == 126

    rebaselined = store.rebaseline_inflated_signals_batches(metrics)
    assert rebaselined is True
    assert metrics.cumulative_value("signals_batches") == 2
    assert store._data["signals_batches"] == 2


def test_position_id_monotonic_after_restore(tmp_path: Path):
    from trading_bot.execution import ExecutionEngine
    from trading_bot.risk_manager import RiskManager

    ledger_dir = tmp_path / "ledger"
    closed = SoakLedger(arm="champion", ledger_dir=ledger_dir, enabled=True)
    closed.begin_session()
    for seq, entry_ts in enumerate(
        ("2026-06-20T10:00:00+00:00", "2026-06-21T10:00:00+00:00", "2026-06-22T10:00:00+00:00"),
        start=1,
    ):
        closed.append_closed_trade(
            {
                "position_id": f"BTC/USDT:{seq}",
                "symbol": "BTC/USDT",
                "side": "long",
                "pnl": 1.0,
                "entry_timestamp": entry_ts,
                "exit_timestamp": f"2026-06-24T{seq:02d}:00:00+00:00",
            }
        )

    open_ledger = OpenPositionsLedger(arm="champion", ledger_dir=ledger_dir, enabled=True)
    position = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=60000.0)
    for seq in (1, 2, 3):
        open_ledger.append_open(
            position_id=f"BTC/USDT:{seq}",
            position=position,
            trade={
                "position_id": f"BTC/USDT:{seq}",
                "symbol": "BTC/USDT",
                "side": "long",
                "entry_timestamp": f"2026-06-25T{seq:02d}:00:00+00:00",
            },
        )

    rm = RiskManager(balance=10000.0, max_drawdown_pct=20.0)
    engine = ExecutionEngine(
        connector=None,  # type: ignore[arg-type]
        risk_manager=rm,
        order_tracker=None,  # type: ignore[arg-type]
        persistence=None,  # type: ignore[arg-type]
    )
    engine.persistence = type("P", (), {"save_positions": lambda *a, **k: True})()
    engine.set_soak_ledger(closed)
    engine.set_open_ledger(open_ledger)
    open_ledger.restore_into_execution(engine)

    next_id = engine._new_position_id("BTC/USDT")
    assert next_id == "BTC/USDT:4"
    assert ":" in next_id
    assert {"BTC/USDT:1", "BTC/USDT:2", "BTC/USDT:3"} <= engine._reserved_position_ids


def test_position_id_respects_dedup_max_suffix(tmp_path: Path):
    from trading_bot.execution import ExecutionEngine

    ledger_dir = tmp_path / "ledger"
    closed = SoakLedger(arm="champion", ledger_dir=ledger_dir, enabled=True)
    closed.begin_session()
    closed.append_closed_trade(
        {
            "position_id": "BTC/USDT:10",
            "symbol": "BTC/USDT",
            "side": "long",
            "pnl": 3.0,
            "entry_timestamp": "2026-06-20T10:00:00+00:00",
            "exit_timestamp": "2026-06-24T10:00:00+00:00",
        }
    )

    engine = ExecutionEngine(
        connector=None,  # type: ignore[arg-type]
        risk_manager=None,  # type: ignore[arg-type]
        order_tracker=None,  # type: ignore[arg-type]
        persistence=None,  # type: ignore[arg-type]
    )
    engine.set_soak_ledger(closed)
    next_id = engine._new_position_id("BTC/USDT")
    assert next_id == "BTC/USDT:11"


def test_open_ledger_normalizes_bare_position_id(tmp_path: Path):
    from trading_bot.execution import ExecutionEngine
    from trading_bot.risk_manager import RiskManager

    ledger = OpenPositionsLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    position = Position(symbol="BTC/USDT", side="long", size=0.01, entry_price=60000.0)
    ledger.append_open(
        position_id="BTC/USDT",
        position=position,
        trade={
            "position_id": "BTC/USDT",
            "symbol": "BTC/USDT",
            "side": "long",
            "entry_timestamp": "2026-06-24T12:00:00+00:00",
        },
    )

    rm = RiskManager(balance=10000.0, max_drawdown_pct=20.0)
    engine = ExecutionEngine(
        connector=None,  # type: ignore[arg-type]
        risk_manager=rm,
        order_tracker=None,  # type: ignore[arg-type]
        persistence=None,  # type: ignore[arg-type]
    )
    engine.persistence = type("P", (), {"save_positions": lambda *a, **k: True})()
    ledger.restore_into_execution(engine)
    restored_id = engine._open_positions[0]["id"]
    assert restored_id.startswith("BTC/USDT:")
    assert restored_id != "BTC/USDT"


def test_harness_close_updates_memory_when_ledger_dedup_skips(tmp_path: Path):
    """F3: in-memory PnL updates even when ledger rejects duplicate payload."""
    from trading_bot.execution import ExecutionEngine

    ledger = SoakLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    ledger.begin_session()
    record = {
        "position_id": "BTC/USDT:1",
        "symbol": "BTC/USDT",
        "side": "long",
        "pnl": 5.0,
        "entry_timestamp": "2026-06-23T12:00:00+00:00",
        "exit_timestamp": "2026-06-24T12:00:00+00:00",
    }

    engine = ExecutionEngine(
        connector=None,  # type: ignore[arg-type]
        risk_manager=None,  # type: ignore[arg-type]
        order_tracker=None,  # type: ignore[arg-type]
        persistence=None,  # type: ignore[arg-type]
    )
    engine.set_soak_ledger(ledger)
    assert engine._register_closed_trade(record) is True

    recycled = {
        **record,
        "entry_timestamp": "2026-06-25T12:00:00+00:00",
        "exit_timestamp": "2026-06-26T12:00:00+00:00",
        "pnl": 7.0,
    }
    assert engine._register_closed_trade(recycled) is True
    assert engine._realized_pnl == 12.0
    assert len(engine._closed_trades) == 2

    duplicate = dict(recycled)
    assert engine._register_closed_trade(duplicate) is False
    assert engine._realized_pnl == 12.0
    assert len(engine._closed_trades) == 2


def test_open_ledger_append_restore_and_close(tmp_path: Path):
    ledger = OpenPositionsLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    position = Position(symbol="BTCUSDT", side="long", size=0.01, entry_price=60000.0)
    position.set_stop_loss(57000.0)
    position.set_take_profit(66000.0)
    trade = {
        "position_id": "BTCUSDT:7",
        "symbol": "BTCUSDT",
        "side": "long",
        "size": 0.01,
        "entry_price": 60000.0,
        "stop_loss": 57000.0,
        "take_profit": 66000.0,
        "regime": {"regime": "low_vol_ranging"},
    }
    ledger.append_open(position_id="BTCUSDT:7", position=position, trade=trade)
    ledger.append_close("BTCUSDT:7", exit_reason="take_profit")
    assert ledger.open_count == 0

    ledger2 = OpenPositionsLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    ledger2.append_open(position_id="BTCUSDT:8", position=position, trade={**trade, "position_id": "BTCUSDT:8"})

    from trading_bot.execution import ExecutionEngine
    from trading_bot.risk_manager import RiskManager

    rm = RiskManager(balance=10000.0, max_drawdown_pct=20.0)
    engine = ExecutionEngine(
        connector=None,  # type: ignore[arg-type]
        risk_manager=rm,
        order_tracker=None,  # type: ignore[arg-type]
        persistence=None,  # type: ignore[arg-type]
    )
    engine.persistence = type("P", (), {"save_positions": lambda *a, **k: True})()
    restored = ledger2.restore_into_execution(engine)
    assert restored == 1
    assert engine._open_positions[0]["id"] == "BTCUSDT:8"
    assert engine._next_position_id >= 8


def test_open_ledger_close_all_opens(tmp_path: Path):
    ledger = OpenPositionsLedger(arm="champion", ledger_dir=tmp_path, enabled=True)
    position = Position(symbol="BTCUSDT", side="long", size=0.01, entry_price=60000.0)
    ledger.append_open(position_id="BTCUSDT:1", position=position, trade={})
    ledger.append_open(position_id="BTCUSDT:2", position=position, trade={})
    assert ledger.open_count == 2
    closed = ledger.close_all_opens(exit_reason="pre_restart_cleanup")
    assert closed == 2
    assert ledger.open_count == 0


def test_open_ledger_import_from_persistence(tmp_path: Path):
    persistence_dir = tmp_path / "persistence"
    persistence_dir.mkdir()
    persistence_path = persistence_dir / "champion_positions.json"
    persistence_path.write_text(
        json.dumps(
            {
                "positions": {
                    "BTCUSDT:3": {
                        "symbol": "BTCUSDT",
                        "side": "long",
                        "size": 0.005,
                        "entry_price": 59000.0,
                        "current_price": 59100.0,
                        "unrealized_pnl": 0.5,
                        "stop_loss": 56000.0,
                        "take_profit": 65000.0,
                        "trailing_stop_active": False,
                        "trailing_stop_price": None,
                    }
                }
            }
        )
    )
    ledger = OpenPositionsLedger(arm="champion", ledger_dir=tmp_path / "ledger", enabled=True)
    imported = ledger.import_from_persistence_file(persistence_path)
    assert imported == 1
    assert ledger.open_count == 1


def test_soak_ledger_disabled_when_connector_in_replay_mode():
    class _Cfg:
        mode = "paper"

    class _ReplayConnector:
        _replay_mode = True

    assert soak_ledger_enabled(_Cfg(), connector=_ReplayConnector()) is False
    assert soak_ledger_enabled(_Cfg(), connector=type("C", (), {})()) is True


def test_archive_status_copies_ledger(tmp_path: Path):
    status_dir = tmp_path / "paper_status"
    ledger_dir = status_dir / "ledger"
    ledger_dir.mkdir(parents=True)
    status_path = status_dir / "champion_status.json"
    status_path.write_text(json.dumps({"closed_trades": 3, "realized_pnl": 9.0}))
    (ledger_dir / "champion_ledger_summary.json").write_text(
        json.dumps({"closed_trades": 3, "realized_pnl": 9.0})
    )
    (ledger_dir / "champion_closed_trades.jsonl").write_text(
        json.dumps({"position_id": "BTC/USDT:1", "pnl": 9.0}) + "\n"
    )

    dest = archive_status_snapshot(
        status_path,
        reason="test_kill",
        archive_dir=status_dir / "archive",
    )
    assert dest is not None
    assert (dest / "champion_status.json").exists()
    assert (dest / "champion_ledger_summary.json").exists()
    assert (dest / "champion_closed_trades.jsonl").exists()
    assert (dest / "archive_meta.json").exists()