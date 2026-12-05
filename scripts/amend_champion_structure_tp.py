#!/usr/bin/env python3
"""Amend open champion legs so TP does not sit above last N-day highest close.

Hybrid (same as live structure_tp):
  - clamp TP to structure when room >= min_take_profit_pct
  - if structure is below entry (would block new entries): set tight TP at
    entry * (1 + min_room) only when we must keep the leg open (already filled)

Requires champion stop for consistent ledger restore.
"""

from __future__ import annotations

import argparse
import asyncio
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

from trading_bot.soak_persistence import (  # noqa: E402
    OpenPositionsLedger,
    _deserialize_position,
    _deserialize_trade_dict,
    _serialize_position,
    _serialize_trade_dict,
)
from trading_bot.structure_tp import (  # noqa: E402
    apply_structure_tp_hybrid,
    fetch_prior_nday_max_close,
    structure_tp_cfg,
)

STATUS_DIR = ROOT / "logs/paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
PID_FILE = STATUS_DIR / "champion.pid"
CHAMPION_CFG = (
    ROOT
    / "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"
)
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


def _current_open_book() -> dict[str, dict]:
    book: dict[str, dict] = {}
    path = LEDGER_DIR / "champion_open_positions.jsonl"
    if not path.exists():
        return book
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        pid = rec.get("position_id")
        if not pid:
            continue
        if rec.get("event") == "open":
            book[str(pid)] = rec
        elif rec.get("event") == "close":
            book.pop(str(pid), None)
    return book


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


async def _structure_for_symbol(symbol: str, lookback_days: int, asof) -> float | None:
    # Lightweight public futures client via connector if available; else direct REST.
    try:
        from trading_bot.config import Config
        from trading_bot.connector import BinanceConnector

        cfg = Config(str(CHAMPION_CFG))
        conn = BinanceConnector(
            api_key="",
            api_secret="",
            testnet=True,
            use_public_only=True,
        )
        if hasattr(conn, "initialize"):
            await conn.initialize()
        return await fetch_prior_nday_max_close(
            conn, symbol, lookback_days=lookback_days, asof=asof
        )
    except Exception:
        pass
    import aiohttp

    n = max(1, int(lookback_days))
    url = "https://fapi.binance.com/fapi/v1/klines"
    params = {"symbol": "BTCUSDT", "interval": "1d", "limit": n + 5}
    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params) as resp:
            data = await resp.json()
    import pandas as pd
    from trading_bot.structure_tp import prior_nday_max_close_from_ohlcv

    df = pd.DataFrame(
        data, columns=["timestamp", "open", "high", "low", "close", "volume", "T", "q", "n", "V", "Q", "x"]
    )
    df = df[["timestamp", "open", "high", "low", "close", "volume"]].copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = df[col].astype(float)
    return prior_nday_max_close_from_ohlcv(df, lookback_days=n, asof=asof)


def _plan_leg(record: dict, structure_px: float | None, st_cfg) -> dict:
    position = _deserialize_position(record["position"])
    trade = _deserialize_trade_dict(record.get("trade") or {})
    entry = float(position.entry_price)
    old_tp = float(position.take_profit) if position.take_profit is not None else None
    old_sl = float(position.stop_loss) if position.stop_loss is not None else None
    min_room = float(st_cfg.min_room_pct or 0.02)
    geo_tp = old_tp if old_tp is not None else entry * 1.04

    plan = {
        "position_id": record.get("position_id"),
        "entry": entry,
        "old_tp": old_tp,
        "old_sl": old_sl,
        "structure_px": structure_px,
        "action": "unchanged",
        "new_tp": old_tp,
    }

    if structure_px is None or structure_px <= 0:
        plan["action"] = "skip_no_structure"
        return plan

    res = apply_structure_tp_hybrid(
        side=str(position.side or "long"),
        entry_price=entry,
        geo_take_profit=float(geo_tp),
        structure_max_close=float(structure_px),
        min_room_pct=min_room,
        clamp_epsilon_pct=float(st_cfg.clamp_epsilon_pct or 0.0),
        mode=st_cfg.mode,
    )
    plan["policy"] = {
        "action": res.action,
        "reason": res.reason,
        "room_pct": res.room_pct,
    }

    if res.action == "full":
        plan["action"] = "unchanged_full"
        return plan

    if res.action == "clamp" and res.take_profit is not None:
        plan["action"] = "clamp"
        plan["new_tp"] = float(res.take_profit)
        return plan

    # block case on open book: still constrain TP as tightly as honesty allows
    if structure_px > entry:
        # Thin room (< min_tp) but structure still above entry — clamp TP to structure.
        plan["action"] = "clamp_thin_open_leg"
        plan["new_tp"] = float(structure_px)
    else:
        # Structure ≤ entry: no valid long TP ≤ highest close. Flag for close; do not
        # invent a 2% fantasy target still above structure.
        plan["action"] = "needs_close_structure_below_entry"
        plan["new_tp"] = old_tp
        plan["recommend_close"] = True
    return plan


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=CHAMPION_CFG)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-restart", action="store_true")
    args = parser.parse_args()

    raw = yaml.safe_load(args.config.read_text())
    st_cfg = structure_tp_cfg(raw)
    if not st_cfg.enabled:
        raise SystemExit("structure_tp.enabled is false in config")

    book = _current_open_book()
    if not book:
        print(json.dumps({"status": "no_open_legs"}))
        return

    asof = datetime.now(timezone.utc)
    plans = []
    for pid, rec in book.items():
        pos = rec.get("position") or {}
        symbol = pos.get("symbol") or (rec.get("trade") or {}).get("symbol") or "BTC/USDT"
        structure_px = asyncio.run(
            _structure_for_symbol(symbol, st_cfg.lookback_days, asof)
        )
        plans.append(_plan_leg(rec, structure_px, st_cfg))

    print(json.dumps({"dry_run": args.dry_run, "plans": plans}, indent=2, default=str))

    to_clamp = [
        p
        for p in plans
        if p["action"] in ("clamp", "clamp_thin_open_leg")
        and p.get("new_tp") is not None
        and p.get("old_tp") is not None
        and abs(float(p["new_tp"]) - float(p["old_tp"])) > 0.5
    ]
    to_close = [
        p for p in plans if p.get("action") == "needs_close_structure_below_entry"
    ]
    if args.dry_run:
        print(
            json.dumps(
                {
                    "would_clamp": len(to_clamp),
                    "would_close": [p["position_id"] for p in to_close],
                }
            )
        )
        return
    if not to_clamp and not to_close:
        print(json.dumps({"status": "nothing_to_amend"}))
        if not args.no_restart:
            subprocess.run(
                ["bash", str(ROOT / "scripts/restart_champion_soak.sh")],
                cwd=str(ROOT),
                check=True,
            )
        return

    stopped = _stop_champion()
    ledger = OpenPositionsLedger(arm="champion", ledger_dir=LEDGER_DIR, enabled=True)
    now = datetime.now(timezone.utc).isoformat()
    book = _current_open_book()
    amended = []
    for plan in to_clamp:
        pid = plan["position_id"]
        rec = book.get(pid)
        if not rec:
            continue
        position = _deserialize_position(rec["position"])
        trade = _deserialize_trade_dict(rec.get("trade") or {})
        new_tp = float(plan["new_tp"])
        position.set_take_profit(new_tp)
        trade["take_profit"] = new_tp
        trade["structure_tp"] = {
            "structure_tp_action": plan["action"],
            "structure_tp_px": plan.get("structure_px"),
            "structure_tp_take_profit": new_tp,
            "amended": True,
        }
        trade["structure_max_close"] = plan.get("structure_px")
        amend_record = {
            "event": "open",
            "arm": "champion",
            "position_id": pid,
            "opened_at": rec.get("opened_at") or now,
            "amended_at": now,
            "amend_reason": "structure_tp_nday_close",
            "position": _serialize_position(position),
            "trade": _serialize_trade_dict(trade),
            "deployed_notional": rec.get("deployed_notional"),
            "harness_free_cash": rec.get("harness_free_cash"),
        }
        ledger._append_line(amend_record)
        sl = float(position.stop_loss) if position.stop_loss is not None else plan.get("old_sl")
        if sl is not None:
            _update_persistence_sltp(pid, float(sl), new_tp)
        amended.append({"position_id": pid, "new_tp": new_tp, "action": plan["action"]})

    closed = []
    if to_close:
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "close_champion_leg", ROOT / "scripts" / "close_champion_leg.py"
        )
        close_mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(close_mod)

        for plan in to_close:
            # champion already stopped; close without nested restart
            out = close_mod.close_leg(
                plan["position_id"],
                exit_reason="structure_tp_invalid",
                dry_run=False,
                restart=False,
            )
            closed.append(out)

    result = {
        "status": "done",
        "stopped_pid": stopped,
        "amended": amended,
        "closed": [
            {
                "position_id": c.get("position_id") or c.get("plan", {}).get("position_id"),
                "exit_reason": "structure_tp_invalid",
            }
            for c in closed
        ],
    }
    if not args.no_restart:
        subprocess.run(
            ["bash", str(ROOT / "scripts/restart_champion_soak.sh")],
            cwd=str(ROOT),
            check=True,
        )
        result["restarted"] = True
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
