#!/usr/bin/env python3
"""Amend SL/TP on an open champion paper leg (offline, requires champion stop).

Appends a superseding open row to the open-positions ledger so restore picks up
bc4 (or other exit_strategy) geometry. Used when entry used code fallback (e.g.
low_vol_ranging at 10% TP without hmm_regime_label).
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.execution_helpers import calculate_regime_aware_sl_tp_for_signal
from trading_bot.soak_persistence import (
    OpenPositionsLedger,
    _deserialize_position,
    _deserialize_trade_dict,
    _serialize_position,
    _serialize_trade_dict,
)

STATUS_DIR = ROOT / "logs/paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
PID_FILE = STATUS_DIR / "champion.pid"
CHAMPION_CFG = ROOT / "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"
POSITIONS_FILES = (
    ROOT / "data" / "persistence" / "positions.json",
    ROOT / "data" / "persistence" / "champion_positions.json",
)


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


def _update_persistence_sltp(position_id: str, stop_loss: float, take_profit: float) -> None:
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
        row = positions[position_id]
        row["stop_loss"] = stop_loss
        row["take_profit"] = take_profit
        payload["positions"] = positions
        payload["saved_at"] = time.time()
        path.write_text(json.dumps(payload, indent=2) + "\n")


def amend_leg(
    position_id: str,
    *,
    config_path: Path = CHAMPION_CFG,
    dry_run: bool = False,
    restart: bool = True,
) -> dict:
    open_record = _load_open_record(position_id)
    position = _deserialize_position(open_record["position"])
    trade = _deserialize_trade_dict(open_record.get("trade") or {})
    trade.setdefault("position_id", position_id)

    config = yaml.safe_load(config_path.read_text())
    regime_raw = trade.get("regime")
    if isinstance(regime_raw, dict):
        regime_field = regime_raw
    elif isinstance(regime_raw, str):
        regime_field = {"regime": regime_raw}
    else:
        regime_field = {}

    signal = {
        "price": float(position.entry_price),
        "side": str(position.side).upper(),
        "regime": regime_field,
        "hmm_regime_label": trade.get("hmm_regime_label"),
        "strategy": trade.get("strategy") or trade.get("strategy_name"),
    }
    sl_tp = calculate_regime_aware_sl_tp_for_signal(
        signal=signal,
        use_regime_adaptation=bool(config.get("use_regime_adaptation", True)),
        config=config,
    )

    old_tp_pct = (float(position.take_profit) / float(position.entry_price) - 1) * 100
    old_sl_pct = (float(position.entry_price) - float(position.stop_loss)) / float(position.entry_price) * 100
    new_sl = float(sl_tp["stop_loss"])
    new_tp = float(sl_tp["take_profit"])
    entry_px = float(position.entry_price)
    new_tp_pct = (new_tp / entry_px - 1) * 100
    new_sl_pct = (entry_px - new_sl) / entry_px * 100

    plan = {
        "position_id": position_id,
        "regime": regime_field.get("regime"),
        "entry_price": float(position.entry_price),
        "old": {
            "stop_loss": float(position.stop_loss),
            "take_profit": float(position.take_profit),
            "tp_pct": round(old_tp_pct, 4),
            "sl_pct": round(old_sl_pct, 4),
        },
        "new": {
            "stop_loss": new_sl,
            "take_profit": new_tp,
            "tp_pct": round(new_tp_pct, 4),
            "sl_pct": round(new_sl_pct, 4),
        },
    }

    if dry_run:
        return plan

    if abs(plan["old"]["tp_pct"] - plan["new"]["tp_pct"]) < 0.01 and abs(
        plan["old"]["sl_pct"] - plan["new"]["sl_pct"]
    ) < 0.01:
        print(json.dumps({"status": "unchanged", **plan}, indent=2))
        return plan

    stopped_pid = _stop_champion()
    plan["stopped_pid"] = stopped_pid

    position.set_stop_loss(float(sl_tp["stop_loss"]))
    position.set_take_profit(float(sl_tp["take_profit"]))
    trade["stop_loss"] = float(sl_tp["stop_loss"])
    trade["take_profit"] = float(sl_tp["take_profit"])

    ledger = OpenPositionsLedger(arm="champion", ledger_dir=LEDGER_DIR, enabled=True)
    now = datetime.now(timezone.utc).isoformat()
    deployed = abs(float(position.size)) * float(position.entry_price or 0)
    amend_record = {
        "event": "open",
        "arm": "champion",
        "position_id": position_id,
        "opened_at": open_record.get("opened_at") or now,
        "amended_at": now,
        "amend_reason": "exit_strategy_bc4_restrike",
        "position": _serialize_position(position),
        "trade": _serialize_trade_dict(trade),
        "deployed_notional": round(deployed, 6),
        "harness_free_cash": open_record.get("harness_free_cash"),
    }
    ledger._append_line(amend_record)
    _update_persistence_sltp(position_id, float(sl_tp["stop_loss"]), float(sl_tp["take_profit"]))

    if restart:
        subprocess.run(
            ["bash", str(ROOT / "scripts/restart_champion_soak.sh")],
            cwd=str(ROOT),
            check=True,
        )
        plan["restarted"] = True

    print(json.dumps({"status": "amended", **plan}, indent=2))
    return plan


def main() -> None:
    parser = argparse.ArgumentParser(description="Amend open champion leg SL/TP from exit_strategy yaml")
    parser.add_argument("position_id", help="e.g. BTC/USDT:28")
    parser.add_argument("--config", type=Path, default=CHAMPION_CFG)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-restart", action="store_true")
    args = parser.parse_args()
    amend_leg(
        args.position_id,
        config_path=args.config,
        dry_run=args.dry_run,
        restart=not args.no_restart,
    )


if __name__ == "__main__":
    main()