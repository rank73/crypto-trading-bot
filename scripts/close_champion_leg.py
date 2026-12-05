#!/usr/bin/env python3
"""Close a single champion paper leg offline and restart the soak process.

Used for stale ledger-restored positions that lack SL/TP and block cap slots.
Stops champion, updates ledgers, removes persistence row, restarts champion.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.models import exit_position
from trading_bot.soak_persistence import (
    OpenPositionsLedger,
    SoakLedger,
    _deserialize_position,
    _deserialize_trade_dict,
    _serialize_position,
)

STATUS_DIR = ROOT / "logs" / "paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
PID_FILE = STATUS_DIR / "champion.pid"
CHAMPION_CFG = "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"
POSITIONS_FILES = (
    ROOT / "data" / "persistence" / "positions.json",
    ROOT / "data" / "persistence" / "champion_positions.json",
)


def _fetch_btc_price() -> float:
    url = "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT"
    with urllib.request.urlopen(url, timeout=15) as resp:
        payload = json.loads(resp.read().decode())
    return float(payload["price"])


def _stop_champion(timeout_s: float = 45.0) -> int | None:
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text().strip())
    except ValueError:
        PID_FILE.unlink(missing_ok=True)
        return None
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        PID_FILE.unlink(missing_ok=True)
        return None
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
            time.sleep(0.5)
        except ProcessLookupError:
            PID_FILE.unlink(missing_ok=True)
            return pid
    os.kill(pid, signal.SIGKILL)
    time.sleep(1)
    PID_FILE.unlink(missing_ok=True)
    return pid


def _load_open_record(position_id: str) -> dict:
    ledger = OpenPositionsLedger(arm="champion", ledger_dir=LEDGER_DIR, enabled=True)
    for record in ledger._iter_open_records():
        if str(record.get("position_id")) == position_id:
            return record
    raise SystemExit(f"Open leg not found in ledger: {position_id}")


def _remove_persistence_row(position_id: str) -> None:
    for path in POSITIONS_FILES:
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        positions = payload.get("positions") or {}
        if position_id not in positions:
            continue
        positions.pop(position_id, None)
        payload["positions"] = positions
        payload["saved_at"] = time.time()
        path.write_text(json.dumps(payload, indent=2) + "\n")


def _update_ops_counters(exit_reason: str) -> None:
    path = LEDGER_DIR / "champion_ops_counters.json"
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return
    now = datetime.now(timezone.utc).isoformat()
    data["last_exit_reason"] = exit_reason
    data["last_exit_at"] = now
    data["last_round_trip_at"] = now
    data["last_round_trip_reason"] = exit_reason
    data["session_round_trips"] = int(data.get("session_round_trips") or 0) + 1
    if exit_reason != "manual_close":
        data["session_round_trips_trading"] = int(
            data.get("session_round_trips_trading") or 0
        ) + 1
    path.write_text(json.dumps(data, indent=2) + "\n")


def close_leg(
    position_id: str,
    *,
    exit_reason: str = "stale_restored_purge",
    dry_run: bool = False,
    restart: bool = True,
) -> dict:
    open_record = _load_open_record(position_id)
    position = _deserialize_position(open_record["position"])
    trade = _deserialize_trade_dict(open_record.get("trade") or {})
    trade.setdefault("position_id", position_id)
    trade.setdefault("symbol", position.symbol)
    trade.setdefault("side", position.side)
    trade.setdefault("size", position.size)
    trade.setdefault("entry_price", position.entry_price)

    exit_price = _fetch_btc_price()
    exit_ts = datetime.now(timezone.utc)
    fee_rate = 0.001

    summary_path = LEDGER_DIR / "champion_ledger_summary.json"
    current_balance = 10000.0
    if summary_path.exists():
        try:
            summary = json.loads(summary_path.read_text())
            current_balance = 10000.0 + float(summary.get("realized_pnl") or 0)
        except (json.JSONDecodeError, OSError, TypeError, ValueError):
            pass

    _, updated_trade = exit_position(
        position=position,
        trade=trade,
        exit_price=exit_price,
        fee_rate=fee_rate,
        current_balance=current_balance,
        exit_timestamp=exit_ts,
    )

    regime_raw = trade.get("regime")
    if isinstance(regime_raw, dict):
        regime = regime_raw.get("regime") or "unknown"
    elif isinstance(regime_raw, str):
        regime = regime_raw
    else:
        regime = "unknown"

    entry_px = float(trade["entry_price"])
    if position.side == "long":
        return_pct = (exit_price - entry_px) / entry_px * 100
    else:
        return_pct = (entry_px - exit_price) / entry_px * 100

    closed_record = {
        "position_id": position_id,
        "symbol": position.symbol,
        "side": position.side,
        "size": position.size,
        "entry_price": entry_px,
        "exit_price": exit_price,
        "stop_loss": trade.get("stop_loss") or position.stop_loss,
        "take_profit": trade.get("take_profit") or position.take_profit,
        "exit_reason": exit_reason,
        "pnl": round(float(updated_trade["pnl"]), 4),
        "gross_pnl": round(float(updated_trade["gross_pnl"]), 4),
        "funding_paid": 0.0,
        "net_pnl": round(float(updated_trade["net_pnl"]), 4),
        "hold_hours": None,
        "return_pct": round(return_pct, 4),
        "strategy": trade.get("strategy"),
        "confidence": trade.get("confidence"),
        "regime": regime,
        "entry_timestamp": str(trade.get("entry_timestamp") or ""),
        "exit_timestamp": exit_ts.strftime("%Y-%m-%d %H:%M:%S"),
        "closed_at": exit_ts.isoformat(),
    }

    plan = {
        "position_id": position_id,
        "exit_reason": exit_reason,
        "exit_price": exit_price,
        "net_pnl": closed_record["net_pnl"],
        "return_pct": closed_record["return_pct"],
        "dry_run": dry_run,
    }
    print(json.dumps(plan, indent=2))

    if dry_run:
        return plan

    stopped_pid = _stop_champion()
    print(f"stopped champion pid={stopped_pid}")

    open_ledger = OpenPositionsLedger(arm="champion", ledger_dir=LEDGER_DIR, enabled=True)
    soak_ledger = SoakLedger(arm="champion", enabled=True)
    open_ledger.append_close(position_id, exit_reason=exit_reason)
    if not soak_ledger.append_closed_trade(closed_record):
        raise SystemExit("Failed to append closed trade (duplicate?)")

    _remove_persistence_row(position_id)
    _update_ops_counters(exit_reason)
    soak_ledger.sync_runtime_summary(
        open_count=len(open_ledger._iter_open_records()),
        session_realized=float(soak_ledger.summary_dict().get("session_realized_pnl") or 0),
    )

    if restart:
        subprocess.run(
            [
                "bash",
                str(ROOT / "scripts" / "launch_d1_soak.sh"),
                "--champion-only",
                "--skip-qualification",
            ],
            cwd=ROOT,
            check=True,
        )

    plan["restarted"] = restart
    plan["open_remaining"] = len(open_ledger._iter_open_records())
    return plan


def main() -> None:
    parser = argparse.ArgumentParser(description="Close one champion paper leg and restart soak")
    parser.add_argument("--position-id", default="BTC/USDT:4")
    parser.add_argument(
        "--exit-reason",
        default="stale_restored_purge",
        help="Ledger exit reason (default: stale_restored_purge)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-restart", action="store_true")
    args = parser.parse_args()
    close_leg(
        args.position_id,
        exit_reason=args.exit_reason,
        dry_run=args.dry_run,
        restart=not args.no_restart,
    )


if __name__ == "__main__":
    main()