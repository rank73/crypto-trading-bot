#!/usr/bin/env python3
"""Human-readable views of champion paper_signals and closed_trades jsonl."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.champion_signals_paths import expected_signals_path  # noqa: E402

DEFAULT_SIGNALS_DIR = ROOT / "logs" / "paper_rich" / "champion"
DEFAULT_TRADES = ROOT / "logs" / "paper_status" / "ledger" / "champion_closed_trades.jsonl"
CHAMPION_STATUS = ROOT / "logs" / "paper_status" / "champion_status.json"
WATCHER_META = ROOT / "logs" / "paper_status" / "champion_signal_watcher.meta.json"


def _parse_ts(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None


def _fmt_ts(raw: Optional[str]) -> str:
    dt = _parse_ts(raw)
    if not dt:
        return str(raw or "?")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _fmt_price(val: Any) -> str:
    if val is None:
        return "—"
    try:
        return f"{float(val):,.2f}"
    except (TypeError, ValueError):
        return str(val)


def _fmt_money(val: Any, *, signed: bool = False) -> str:
    if val is None:
        return "—"
    try:
        n = float(val)
    except (TypeError, ValueError):
        return str(val)
    if signed:
        return f"{n:+,.2f}"
    return f"{n:,.2f}"


def _regime_label(regime: Any) -> str:
    if isinstance(regime, dict):
        return str(regime.get("regime") or regime.get("hmm_label") or "unknown")
    return str(regime or "unknown")


def _load_since_default() -> Optional[str]:
    if not CHAMPION_STATUS.exists():
        return None
    try:
        data = json.loads(CHAMPION_STATUS.read_text())
    except json.JSONDecodeError:
        return None
    return data.get("soak_started_at")


def _utc_date_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def _default_signals_path() -> Path:
    return expected_signals_path(ROOT, date_str=_utc_date_str())


def _legacy_root_signals_path() -> Path:
    """Pre-arm-subdir soak writes still land here until champion restart."""
    return ROOT / "logs" / "paper_rich" / f"paper_signals_{_utc_date_str()}.jsonl"


def _sync_legacy_root_into_champion(champion_path: Path) -> int:
    """Append champion-arm records from legacy root jsonl into the arm subdir file."""
    root_path = _legacy_root_signals_path()
    if not root_path.exists():
        return 0
    champion_path.parent.mkdir(parents=True, exist_ok=True)
    existing = champion_path.read_text().splitlines() if champion_path.exists() else []
    seen = set(existing)
    added: List[str] = []
    for line in root_path.read_text().splitlines():
        line = line.strip()
        if not line or line in seen:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        arm = rec.get("paper_soak_arm") or rec.get("arm")
        if arm not in (None, "", "champion", "champion_bc72h_progress_dynamic"):
            continue
        added.append(line)
        seen.add(line)
    if not added:
        return 0
    with champion_path.open("a", encoding="utf-8") as f:
        for line in added:
            f.write(line + "\n")
    return len(added)


def _write_watcher_meta(
    *,
    watched_file: Path,
    last_line_ts: Optional[str] = None,
    pid: Optional[int] = None,
) -> None:
    """Update champion signal watcher meta for health checks / Lookout."""
    WATCHER_META.parent.mkdir(parents=True, exist_ok=True)
    existing: Dict[str, Any] = {}
    if WATCHER_META.exists():
        try:
            existing = json.loads(WATCHER_META.read_text())
        except json.JSONDecodeError:
            existing = {}
    meta: Dict[str, Any] = {
        "pid": pid if pid is not None else existing.get("pid") or os.getpid(),
        "started_at": existing.get("started_at") or datetime.now(timezone.utc).isoformat(),
        "watched_file": str(watched_file),
        "last_line_ts": last_line_ts if last_line_ts is not None else existing.get("last_line_ts"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    WATCHER_META.write_text(json.dumps(meta, indent=2) + "\n")


def _signal_ts(rec: Dict[str, Any]) -> Optional[str]:
    raw = rec.get("event_time") or rec.get("timestamp")
    return str(raw) if raw is not None else None


def format_signal(rec: Dict[str, Any]) -> str:
    ts = _fmt_ts(rec.get("event_time") or rec.get("timestamp"))
    side = str(rec.get("side", "?")).upper()
    symbol = rec.get("symbol", "?")
    price = _fmt_price(rec.get("price"))
    conf = rec.get("confidence")
    conf_s = f"{float(conf):.3f}" if conf is not None else "—"
    regime = _regime_label(rec.get("regime"))
    size = rec.get("size")
    size_s = f"{float(size):.6f}" if size is not None else "—"
    sl = _fmt_price(rec.get("stop_loss"))
    tp = _fmt_price(rec.get("take_profit"))
    strategy = rec.get("strategy_name") or rec.get("strategy") or "—"
    source = rec.get("source") or ""
    source_s = f" [{source}]" if source else ""
    return (
        f"{ts} | {side:5} {symbol} @ {price} | conf={conf_s} | {regime} | "
        f"size={size_s} | SL={sl} TP={tp} | {strategy}{source_s}"
    )


def format_trade(rec: Dict[str, Any]) -> str:
    seq = rec.get("_seq", "?")
    pos_id = rec.get("position_id", "?")
    side = str(rec.get("side", "?")).upper()
    symbol = rec.get("symbol", "?")
    entry = _fmt_price(rec.get("entry_price"))
    exit_p = _fmt_price(rec.get("exit_price"))
    reason = rec.get("exit_reason", "?")
    pnl = _fmt_money(rec.get("net_pnl", rec.get("pnl")), signed=True)
    ret = rec.get("return_pct")
    ret_s = f"{float(ret):+.2f}%" if ret is not None else "—"
    regime = _regime_label(rec.get("regime"))
    conf = rec.get("confidence")
    conf_s = f" conf={float(conf):.3f}" if conf is not None else ""
    strategy = rec.get("strategy")
    strat_s = f" | {strategy}" if strategy else ""
    entry_ts = _fmt_ts(rec.get("entry_timestamp"))
    exit_ts = _fmt_ts(rec.get("exit_timestamp") or rec.get("closed_at"))
    return (
        f"#{seq} {pos_id} {side} {symbol} | {reason} | "
        f"entry {entry} → exit {exit_p} | PnL ${pnl} ({ret_s}) | "
        f"{regime}{conf_s} | {entry_ts} → {exit_ts}{strat_s}"
    )


def format_trade_table(trades: List[Dict[str, Any]]) -> str:
    if not trades:
        return "(no closed trades)"
    lines = [
        "=" * 110,
        "CHAMPION CLOSED TRADES",
        "=" * 110,
        (
            f"{'#':>3}  {'ID':<14} {'Side':<5} {'Entry':>10} {'Exit':>10} "
            f"{'Reason':<14} {'PnL':>9} {'Ret%':>7}  {'Regime':<16}  Exit time"
        ),
        "-" * 110,
    ]
    total_pnl = 0.0
    wins = 0
    for t in trades:
        pnl = float(t.get("net_pnl", t.get("pnl", 0)) or 0)
        total_pnl += pnl
        if pnl > 0:
            wins += 1
        ret = t.get("return_pct")
        ret_s = f"{float(ret):+.2f}" if ret is not None else "—"
        lines.append(
            f"{t.get('_seq', '?'):>3}  {t.get('position_id', ''):<14} "
            f"{str(t.get('side', '')):<5} "
            f"{float(t.get('entry_price', 0) or 0):>10,.2f} "
            f"{float(t.get('exit_price', 0) or 0):>10,.2f} "
            f"{str(t.get('exit_reason', '')):<14} "
            f"{pnl:>9,.2f} {ret_s:>7}  "
            f"{_regime_label(t.get('regime')):<16}  "
            f"{_fmt_ts(t.get('exit_timestamp') or t.get('closed_at'))}"
        )
    n = len(trades)
    wr = 100.0 * wins / n if n else 0.0
    lines.extend([
        "-" * 110,
        f"Total: {n} trades | wins={wins} ({wr:.1f}%) | net PnL ${total_pnl:+,.2f}",
    ])
    return "\n".join(lines)


def _iter_jsonl_lines(stream: Iterable[str]) -> Iterator[Dict[str, Any]]:
    for line in stream:
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def _since_ok(rec: Dict[str, Any], since_dt: Optional[datetime], mode: str) -> bool:
    if since_dt is None:
        return True
    if mode == "signals":
        ts = _parse_ts(rec.get("event_time") or rec.get("timestamp"))
    else:
        ts = _parse_ts(
            rec.get("exit_timestamp")
            or rec.get("closed_at")
            or rec.get("entry_timestamp")
        )
    if ts is None:
        return True
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts >= since_dt


def _read_tail_lines(path: Path, tail: int) -> List[str]:
    if tail <= 0:
        return path.read_text().splitlines()
    try:
        with path.open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            block = 8192
            data = b""
            pos = size
            while pos > 0 and data.count(b"\n") <= tail:
                read_size = min(block, pos)
                pos -= read_size
                f.seek(pos)
                data = f.read(read_size) + data
            lines = data.decode("utf-8", errors="replace").splitlines()
            return lines[-tail:] if tail < len(lines) else lines
    except OSError:
        return []


# Poll interval while resolving today's follow target (monkeypatch in tests).
_FOLLOW_RESOLVE_POLL_S = 1.0
# Cooperative stop / generation for unit tests (must stay False / stable in production).
_FOLLOW_STOP = False
_FOLLOW_GENERATION = 0


def _ensure_follow_signals_file(expected: Path) -> Path:
    """Ensure ``expected`` exists: legacy sync, then touch empty if still missing."""
    expected.parent.mkdir(parents=True, exist_ok=True)
    _sync_legacy_root_into_champion(expected)
    if expected.exists():
        return expected
    expected.touch()
    print(
        f"INFO: touched empty daily signals file for follow attach: {expected}",
        file=sys.stderr,
        flush=True,
    )
    return expected


def _resolve_follow_signals_path(current_path: Optional[Path] = None) -> Path:
    """Resolve today's signals path for follow attach; never hang forever.

    Re-resolves ``_default_signals_path()`` each poll so a missing intermediate
    calendar day cannot pin the watcher on a stale date. Syncs legacy root
    records, touches an empty daily file if still absent so follow can attach on
    quiet days (soak only creates the file on emit), then updates watcher meta
    to the ready path.

    ``current_path`` is accepted for call-site clarity (prior file on rollover).
    """
    _ = current_path
    expected = _default_signals_path()
    _sync_legacy_root_into_champion(expected)
    if expected.exists():
        _write_watcher_meta(watched_file=expected)
        return expected
    # Brief poll then re-resolve (UTC date may advance; intermediate quiet days skip).
    time.sleep(_FOLLOW_RESOLVE_POLL_S)
    expected = _default_signals_path()
    _ensure_follow_signals_file(expected)
    _write_watcher_meta(watched_file=expected)
    return expected


def _emit_records(
    records: Iterable[Dict[str, Any]],
    *,
    mode: str,
    since_dt: Optional[datetime],
    table: bool,
    collected: Optional[List[Dict[str, Any]]] = None,
) -> int:
    count = 0
    for rec in records:
        if not _since_ok(rec, since_dt, mode):
            continue
        if collected is not None:
            collected.append(rec)
        elif mode == "signals":
            print(format_signal(rec))
        else:
            print(format_trade(rec))
        count += 1
    if collected is not None and table and mode == "trades":
        print(format_trade_table(collected))
    return count


def run_file(
    path: Path,
    *,
    mode: str,
    since: Optional[str],
    tail: int,
    follow: bool,
    table: bool,
) -> int:
    if not path.exists():
        if follow:
            if mode == "signals":
                print(
                    f"waiting for daily signals file (re-resolve + touch if quiet)...",
                    file=sys.stderr,
                    flush=True,
                )
                path = _resolve_follow_signals_path(path)
            else:
                print(f"waiting for {path}...", file=sys.stderr, flush=True)
                while not path.exists():
                    time.sleep(2.0)
        else:
            print(f"ERROR: file not found: {path}", file=sys.stderr)
            return 1

    since_dt = _parse_ts(since) if since else None
    collected: Optional[List[Dict[str, Any]]] = [] if table and mode == "trades" and not follow else None

    if follow:
        current_path = path
        count = 0
        _write_watcher_meta(watched_file=current_path)

        def _emit_follow_line(rec: Dict[str, Any]) -> None:
            nonlocal count
            if mode == "signals":
                print(format_signal(rec), flush=True)
                if since_dt is None or _since_ok(rec, since_dt, mode):
                    _write_watcher_meta(
                        watched_file=current_path,
                        last_line_ts=_signal_ts(rec),
                    )
            else:
                print(format_trade(rec), flush=True)
            count += 1

        def _drain_existing(target: Path) -> None:
            """Emit existing content (tail=0 => all lines), mirroring initial open."""
            for rec in _iter_jsonl_lines(_read_tail_lines(target, tail)):
                if not _since_ok(rec, since_dt, mode):
                    continue
                _emit_follow_line(rec)

        def _open_follow_handle(target: Path):
            handle = target.open()
            handle.seek(0, 2)
            return handle

        _drain_existing(current_path)
        f = _open_follow_handle(current_path)
        follow_gen = _FOLLOW_GENERATION
        try:
            while not _FOLLOW_STOP and follow_gen == _FOLLOW_GENERATION:
                # Rich observability rotates to a new file at UTC midnight.
                if mode == "signals":
                    expected = _default_signals_path()
                    # Compare by resolved path so equivalent Path objects do not thrash.
                    if expected.resolve() != current_path.resolve():
                        print(
                            f"INFO: signal watch rolling {current_path.name} -> {expected.name}",
                            file=sys.stderr,
                            flush=True,
                        )
                        f.close()
                        # Re-resolve (date may advance), sync legacy, touch empty if
                        # quiet day — never hard-wait forever on a missing date file.
                        current_path = _resolve_follow_signals_path(expected)
                        _write_watcher_meta(watched_file=current_path)
                        # Mirror initial open: drain existing lines first (including
                        # tail=0 / all), then attach follow handle at EOF.
                        _drain_existing(current_path)
                        f = _open_follow_handle(current_path)

                line = f.readline()
                if not line:
                    if mode == "signals":
                        _sync_legacy_root_into_champion(current_path)
                    time.sleep(0.5)
                    continue
                for rec in _iter_jsonl_lines([line]):
                    if not _since_ok(rec, since_dt, mode):
                        continue
                    _emit_follow_line(rec)
        finally:
            f.close()
        return 0

    lines = _read_tail_lines(path, tail) if tail else path.read_text().splitlines()
    count = _emit_records(
        _iter_jsonl_lines(lines),
        mode=mode,
        since_dt=since_dt,
        table=table,
        collected=collected,
    )
    if count == 0:
        print(f"(no {mode} records matched)", file=sys.stderr)
    return 0


def run_stdin(
    *,
    mode: str,
    since: Optional[str],
    table: bool,
) -> int:
    since_dt = _parse_ts(since) if since else None
    collected: Optional[List[Dict[str, Any]]] = [] if table and mode == "trades" else None
    count = _emit_records(
        _iter_jsonl_lines(sys.stdin),
        mode=mode,
        since_dt=since_dt,
        table=table,
        collected=collected,
    )
    if count == 0:
        print(f"(no {mode} records matched)", file=sys.stderr)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pretty-print champion paper_signals or closed_trades jsonl",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Today's signals (one line each)
  python scripts/watch_champion_human.py signals

  # Follow live signals
  python scripts/watch_champion_human.py signals --follow

  # Closed trades as summary table
  python scripts/watch_champion_human.py trades --table

  # Only since current soak start
  python scripts/watch_champion_human.py trades --since soak

  # Pipe from tail -f
  tail -f logs/paper_rich/champion/paper_signals_20260702.jsonl \\
    | python scripts/watch_champion_human.py signals --stdin
""",
    )
    parser.add_argument(
        "mode",
        choices=("signals", "trades"),
        help="Which jsonl stream to format",
    )
    parser.add_argument(
        "--file",
        default=None,
        help="Path to jsonl (default: today's signals or champion_closed_trades.jsonl)",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="ISO timestamp filter; use 'soak' for champion soak_started_at",
    )
    parser.add_argument(
        "--tail",
        type=int,
        default=0,
        help="Only last N lines before follow/print (0 = all)",
    )
    parser.add_argument(
        "--follow",
        "-f",
        action="store_true",
        help="Keep watching the file for new lines",
    )
    parser.add_argument(
        "--table",
        action="store_true",
        help="For trades: render as summary table instead of one line per trade",
    )
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="Read jsonl from stdin instead of a file",
    )
    args = parser.parse_args()

    since = args.since
    if since == "soak":
        since = _load_since_default()

    if args.stdin:
        return run_stdin(mode=args.mode, since=since, table=args.table)

    if args.file:
        path = Path(args.file)
    elif args.mode == "signals":
        path = _default_signals_path()
    else:
        path = DEFAULT_TRADES

    return run_file(
        path,
        mode=args.mode,
        since=since,
        tail=args.tail,
        follow=args.follow,
        table=args.table and not args.follow,
    )


if __name__ == "__main__":
    raise SystemExit(main())