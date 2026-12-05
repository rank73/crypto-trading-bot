#!/usr/bin/env python3
"""Restore :32–:34 after over-tight structure-TP amend force-closed them.

Re-opens legs with **original** entry/SL/TP from first open event.
Reverses realized PnL from the erroneous take_profit closes at artificial 65224.8.
Leaves :35 closed (structure_tp_invalid — correct under extended_only policy).

Does not delete closed-trade history (audit trail); marks reverse note on summary.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.soak_persistence import (  # noqa: E402
    OpenPositionsLedger,
    _deserialize_position,
    _deserialize_trade_dict,
    _serialize_position,
    _serialize_trade_dict,
)

STATUS_DIR = ROOT / "logs/paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
PID_FILE = STATUS_DIR / "champion.pid"
RESTORE_IDS = ("BTC/USDT:32", "BTC/USDT:33", "BTC/USDT:34")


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


def _first_open(position_id: str) -> dict:
    path = LEDGER_DIR / "champion_open_positions.jsonl"
    first = None
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("position_id") != position_id or rec.get("event") != "open":
            continue
        if rec.get("amend_reason"):
            continue
        first = rec
    if first is None:
        raise SystemExit(f"No original open for {position_id}")
    return first


def _erroneous_close_pnl(position_id: str) -> float:
    path = LEDGER_DIR / "champion_closed_trades.jsonl"
    pnl = 0.0
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("position_id") != position_id:
            continue
        # Artificial structure clamp TP exit
        if str(rec.get("exit_reason")) == "take_profit" and abs(
            float(rec.get("exit_price") or 0) - 65224.8
        ) < 1.0:
            pnl += float(rec.get("pnl") or rec.get("net_pnl") or 0)
    return pnl


def main() -> None:
    dry = "--dry-run" in sys.argv
    plans = []
    reverse_pnl = 0.0
    for pid in RESTORE_IDS:
        open_rec = _first_open(pid)
        pos = _deserialize_position(open_rec["position"])
        tr = _deserialize_trade_dict(open_rec.get("trade") or {})
        # Ensure original TP (not amended 65224)
        if pos.take_profit is None or abs(float(pos.take_profit) - 65224.8) < 1:
            # recover from trade if needed
            pass
        ep = float(pos.entry_price)
        # original tp from first open serialization
        raw_pos = open_rec.get("position") or {}
        orig_tp = float(raw_pos.get("take_profit") or tr.get("take_profit") or ep * 1.04)
        orig_sl = float(raw_pos.get("stop_loss") or tr.get("stop_loss") or ep * 0.95)
        if abs(orig_tp - 65224.8) < 1:
            # first open might have been overwritten in serialization — use known originals
            known = {
                "BTC/USDT:32": (66860.6926208, 61074.67114399999),
                "BTC/USDT:33": (67679.8687552, 61822.957036),
                "BTC/USDT:34": (67768.09411840001, 61903.547512),
            }
            orig_tp, orig_sl = known[pid]
        bad_pnl = _erroneous_close_pnl(pid)
        reverse_pnl += bad_pnl
        plans.append(
            {
                "position_id": pid,
                "opened_at": open_rec.get("opened_at"),
                "entry": ep,
                "size": float(pos.size),
                "tp": orig_tp,
                "sl": orig_sl,
                "reverse_pnl": bad_pnl,
            }
        )

    print(json.dumps({"dry_run": dry, "plans": plans, "reverse_pnl_total": reverse_pnl}, indent=2))
    if dry:
        return

    stopped = _stop_champion()
    ledger = OpenPositionsLedger(arm="champion", ledger_dir=LEDGER_DIR, enabled=True)
    now = datetime.now(timezone.utc).isoformat()

    for plan, pid in zip(plans, RESTORE_IDS):
        open_rec = _first_open(pid)
        position = _deserialize_position(open_rec["position"])
        trade = _deserialize_trade_dict(open_rec.get("trade") or {})
        position.set_take_profit(float(plan["tp"]))
        position.set_stop_loss(float(plan["sl"]))
        trade["take_profit"] = float(plan["tp"])
        trade["stop_loss"] = float(plan["sl"])
        trade["structure_tp"] = {
            "restored_after_incident": True,
            "note": "original geo TP restored; structure_tp mode now extended_only",
        }
        amend = {
            "event": "open",
            "arm": "champion",
            "position_id": pid,
            "opened_at": plan["opened_at"] or now,
            "amended_at": now,
            "amend_reason": "restore_after_structure_tp_overclamp",
            "position": _serialize_position(position),
            "trade": _serialize_trade_dict(trade),
            "deployed_notional": abs(float(position.size) * float(position.entry_price)),
            "harness_free_cash": open_rec.get("harness_free_cash"),
        }
        ledger._append_line(amend)

    # Adjust cumulative realized for erroneous closes (keep rows for audit).
    summary_path = LEDGER_DIR / "champion_ledger_summary.json"
    if summary_path.exists():
        summary = json.loads(summary_path.read_text())
        old = float(summary.get("realized_pnl") or 0)
        summary["realized_pnl"] = round(old - reverse_pnl, 4)
        # open count restored
        summary["open_positions"] = len(RESTORE_IDS)
        summary["structure_tp_restore"] = {
            "at": now,
            "reversed_pnl": reverse_pnl,
            "restored_ids": list(RESTORE_IDS),
            "prior_realized": old,
        }
        summary["updated_at"] = now
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")

    # Note void on ops
    ops_path = LEDGER_DIR / "champion_ops_counters.json"
    if ops_path.exists():
        try:
            ops = json.loads(ops_path.read_text())
            ops["structure_tp_restore_at"] = now
            ops["structure_tp_reversed_pnl"] = reverse_pnl
            ops_path.write_text(json.dumps(ops, indent=2) + "\n")
        except (json.JSONDecodeError, OSError):
            pass

    subprocess.run(
        ["bash", str(ROOT / "scripts/restart_champion_soak.sh")],
        cwd=str(ROOT),
        check=True,
    )
    print(
        json.dumps(
            {
                "status": "restored",
                "stopped_pid": stopped,
                "restored": list(RESTORE_IDS),
                "reversed_pnl": reverse_pnl,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
