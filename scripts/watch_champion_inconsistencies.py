#!/usr/bin/env python3
"""Watch champion signal stream and log inconsistencies.

Reads either:
  - raw jsonl (--jsonl / default: today's paper_signals file), or
  - human lines from stdin (pipe from watch_champion_human.py signals --follow)

Writes findings to logs/paper_status/champion_inconsistencies.jsonl and stderr.

Vote weight display (:.1f rounding):
  0.7 = stoch-only  (0.65)
  0.3 = RSI-only    (0.35 banker's round)
  1.0 = full ens    (0.65 + 0.35)
  >1.5 = weight map leak (default 1.0 per unmatched strategy name)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SIGNALS_DIR = ROOT / "logs" / "paper_rich" / "champion"
CHAMPION_STATUS = ROOT / "logs" / "paper_status" / "champion_status.json"
DEFAULT_LOG = ROOT / "logs" / "paper_status" / "champion_inconsistencies.jsonl"
AUDIT_REPORT = ROOT / "logs" / "paper_status" / "champion_signal_audit.md"

HUMAN_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC) \| "
    r"(\w+)\s+(\S+) @ ([\d,.]+) \| conf=([\d.]+|—) \| (\S+) \| "
    r"size=([\d.]+|—) \| SL=([\d,.]+) TP=([\d,.]+) \| (.+?)(?:\s+\[(.+)\])?$"
)

VOTE_RE = re.compile(
    r"Weighted_Vote\("
    r"(?:long=([\d.]+))?"
    r"(?:,\s*short=([\d.]+))?"
    r"|"
    r"(?:short=([\d.]+))?"
    r"(?:,\s*long=([\d.]+))?"
    r"\)"
)

BEAR_CHOP_CONF_MIN = 0.50
BEAR_CHOP_COOLDOWN_MIN = 10


def _parse_ts(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        s = str(raw).replace(" UTC", "+00:00")
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _regime_label(regime: Any) -> str:
    if isinstance(regime, dict):
        if not regime:
            return "unknown"
        return str(regime.get("regime") or regime.get("hmm_label") or "unknown")
    if regime is None:
        return "unknown"
    return str(regime)


def _parse_vote(strategy: str) -> Dict[str, Any]:
    s = strategy or ""
    long_w = 0.0
    short_w = 0.0
    m = re.search(r"long=([\d.]+)", s)
    if m:
        long_w = float(m.group(1))
    m = re.search(r"short=([\d.]+)", s)
    if m:
        short_w = float(m.group(1))
    dual = long_w > 0 and short_w > 0
    return {
        "long_w": long_w,
        "short_w": short_w,
        "dual_side": dual,
        "max_w": max(long_w, short_w),
    }


def _vote_leg_label(weight: float) -> str:
    if abs(weight - 1.0) < 0.05:
        return "ensemble_full"
    if abs(weight - 0.7) < 0.05 or abs(weight - 0.65) < 0.05:
        return "stoch_only"
    if abs(weight - 0.3) < 0.05 or abs(weight - 0.35) < 0.05:
        return "rsi_only"
    if weight > 1.5:
        return "inflated"
    return "other"


def _active_vote_weight(record: Dict[str, Any]) -> float:
    side = str(record.get("side", "")).lower()
    vote = record.get("vote") or {}
    if side == "long":
        return float(vote.get("long_w") or 0)
    if side == "short":
        return float(vote.get("short_w") or 0)
    return float(vote.get("max_w") or 0)


def _load_status() -> Dict[str, Any]:
    if not CHAMPION_STATUS.exists():
        return {}
    try:
        return json.loads(CHAMPION_STATUS.read_text())
    except json.JSONDecodeError:
        return {}


def _default_signals_path() -> Path:
    date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    return DEFAULT_SIGNALS_DIR / f"paper_signals_{date_str}.jsonl"


def _record_from_json(rec: Dict[str, Any]) -> Dict[str, Any]:
    strategy = str(rec.get("strategy_name") or rec.get("strategy") or "")
    vote = _parse_vote(strategy)
    conf_raw = rec.get("confidence")
    conf = float(conf_raw) if conf_raw is not None else None
    side = str(rec.get("side", "")).lower()
    return {
        "ts": rec.get("event_time") or rec.get("timestamp"),
        "side": side,
        "symbol": rec.get("symbol"),
        "price": rec.get("price"),
        "confidence": conf,
        "regime": _regime_label(rec.get("regime")),
        "regime_raw": rec.get("regime"),
        "strategy": strategy,
        "source": rec.get("source"),
        "vote": vote,
        "vote_leg": _vote_leg_label(
            vote["long_w"] if side == "long" else vote["short_w"] if side == "short" else vote["max_w"]
        ),
    }


def _record_from_human(line: str) -> Optional[Dict[str, Any]]:
    m = HUMAN_RE.match(line.strip())
    if not m:
        return None
    ts_s, side, symbol, price, conf_s, regime, _size, _sl, _tp, strategy, source = m.groups()
    conf = float(conf_s) if conf_s != "—" else None
    vote = _parse_vote(strategy)
    side_l = side.lower()
    return {
        "ts": ts_s.replace(" UTC", "+00:00"),
        "side": side_l,
        "symbol": symbol,
        "price": float(price.replace(",", "")),
        "confidence": conf,
        "regime": regime,
        "regime_raw": None,
        "strategy": strategy,
        "source": source,
        "vote": vote,
        "vote_leg": _vote_leg_label(
            vote["long_w"] if side_l == "long" else vote["short_w"] if side_l == "short" else vote["max_w"]
        ),
    }


class InconsistencyWatcher:
    def __init__(self, *, log_path: Path, cooldown_min: float = BEAR_CHOP_COOLDOWN_MIN) -> None:
        self.log_path = log_path
        self.cooldown_min = cooldown_min
        self.recent: Deque[Dict[str, Any]] = deque(maxlen=80)
        self.counts: Counter[str] = Counter()
        self.vote_legs: Counter[str] = Counter()
        self._last_status_hedge_check = 0.0
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def _emit(
        self,
        code: str,
        severity: str,
        message: str,
        record: Dict[str, Any],
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.counts[code] += 1
        entry: Dict[str, Any] = {
            "logged_at": datetime.now(timezone.utc).isoformat(),
            "code": code,
            "severity": severity,
            "message": message,
            "signal_ts": record.get("ts"),
            "side": record.get("side"),
            "regime": record.get("regime"),
            "strategy": record.get("strategy"),
            "confidence": record.get("confidence"),
            "vote_leg": record.get("vote_leg"),
        }
        if extra:
            entry.update(extra)
        with self.log_path.open("a") as f:
            f.write(json.dumps(entry) + "\n")
        tag = {"warn": "WARN", "info": "INFO", "error": "ERROR"}.get(severity, "NOTE")
        print(f"[{tag}] {code}: {message}", file=sys.stderr, flush=True)

    def check_status_book(self) -> None:
        st = _load_status()
        if not st:
            return
        details = st.get("open_positions_detail") or []
        longs = [p for p in details if str(p.get("side", "")).lower() == "long"]
        shorts = [p for p in details if str(p.get("side", "")).lower() == "short"]
        if longs and shorts:
            self._emit(
                "hedged_open_book",
                "warn",
                f"Hedged book: {len(longs)} long + {len(shorts)} short open "
                f"(unrealized L={sum(p.get('unrealized_pnl',0) for p in longs):+.2f} "
                f"S={sum(p.get('unrealized_pnl',0) for p in shorts):+.2f})",
                {"ts": st.get("written_at"), "side": "mixed", "regime": "status", "strategy": "—"},
                extra={
                    "open_longs": len(longs),
                    "open_shorts": len(shorts),
                    "by_regime": st.get("open_by_regime"),
                },
            )
        bc = int((st.get("open_by_regime") or {}).get("bear_chop", 0))
        if bc >= 6:
            self._emit(
                "bear_chop_position_stack",
                "warn",
                f"{bc} open positions tagged bear_chop (max_concurrent=8)",
                {"ts": st.get("written_at"), "side": "—", "regime": "bear_chop", "strategy": "—"},
                extra={"open_by_regime": st.get("open_by_regime")},
            )

    def maybe_poll_status(self, interval_s: float = 60.0) -> None:
        now = time.time()
        if now - self._last_status_hedge_check < interval_s:
            return
        self._last_status_hedge_check = now
        self.check_status_book()

    def check(self, record: Dict[str, Any]) -> List[str]:
        codes: List[str] = []
        regime = record.get("regime") or "unknown"
        strategy = record.get("strategy") or ""
        conf = record.get("confidence")
        side = record.get("side")
        ts = _parse_ts(record.get("ts"))
        vote = record.get("vote") or {}
        active_w = _active_vote_weight(record)
        leg = record.get("vote_leg") or _vote_leg_label(active_w)
        self.vote_legs[leg] += 1

        st = _load_status()
        selector_on = bool(st.get("enable_regime_selector"))

        if selector_on and (regime == "unknown" or record.get("regime_raw") == {}):
            self._emit(
                "missing_regime",
                "warn",
                "Selector enabled but signal has empty/unknown regime",
                record,
            )
            codes.append("missing_regime")

        if vote.get("dual_side"):
            self._emit(
                "dual_side_vote_contention",
                "warn",
                f"Both long and short weights in vote: {strategy}",
                record,
                extra={"long_w": vote.get("long_w"), "short_w": vote.get("short_w")},
            )
            codes.append("dual_side_vote_contention")

        if active_w > 1.5:
            self._emit(
                "vote_weight_inflated",
                "error",
                f"Vote weight {active_w:.1f} >> 1.0 — selector weights likely not applied "
                f"(default 1.0 per strategy name leak)",
                record,
            )
            codes.append("vote_weight_inflated")

        if regime == "bear_chop" and selector_on:
            if leg == "stoch_only":
                self._emit(
                    "bear_chop_stoch_only_vote",
                    "warn",
                    f"bear_chop stoch-only vote ({active_w:.1f}); RSI leg not co-firing",
                    record,
                )
                codes.append("bear_chop_stoch_only_vote")
            elif leg == "rsi_only":
                self._emit(
                    "bear_chop_rsi_only_vote",
                    "info",
                    f"bear_chop RSI-only vote ({active_w:.1f}); stoch leg not co-firing",
                    record,
                )
                codes.append("bear_chop_rsi_only_vote")
            elif leg == "ensemble_full":
                pass  # expected
            elif leg == "inflated":
                pass  # already flagged
            elif leg == "other":
                self._emit(
                    "bear_chop_vote_weight_anomaly",
                    "warn",
                    f"bear_chop unexpected vote weight {active_w:.1f}",
                    record,
                )
                codes.append("bear_chop_vote_weight_anomaly")

            if conf is not None and conf < BEAR_CHOP_CONF_MIN:
                self._emit(
                    "bear_chop_low_confidence",
                    "warn",
                    f"bear_chop confidence {conf:.3f} below gate {BEAR_CHOP_CONF_MIN}",
                    record,
                )
                codes.append("bear_chop_low_confidence")

        if not strategy.startswith("Weighted_Vote"):
            self._emit(
                "non_weighted_vote_strategy",
                "info",
                f"Unexpected strategy_name: {strategy}",
                record,
            )
            codes.append("non_weighted_vote_strategy")

        if ts is not None:
            for prev in reversed(self.recent):
                prev_ts = _parse_ts(prev.get("ts"))
                if prev_ts is None:
                    continue
                delta_min = (ts - prev_ts).total_seconds() / 60.0
                if delta_min > self.cooldown_min * 3:
                    break
                if prev.get("side") and side and prev.get("side") != side:
                    if delta_min < self.cooldown_min:
                        self._emit(
                            "rapid_side_flip",
                            "warn",
                            f"Side flip {prev.get('side')}->{side} within {delta_min:.1f}m "
                            f"(cooldown={self.cooldown_min}m)",
                            record,
                        )
                        codes.append("rapid_side_flip")
                    elif regime == "bear_chop" and prev.get("regime") == "bear_chop":
                        self._emit(
                            "bear_chop_opposite_signal",
                            "info",
                            f"Opposite-side signal within {delta_min:.1f}m in bear_chop",
                            record,
                        )
                        codes.append("bear_chop_opposite_signal")
                    break

        self.recent.append(record)
        self.maybe_poll_status()
        return codes

    def summary_line(self) -> str:
        parts = ", ".join(f"{k}={v}" for k, v in sorted(self.counts.items()))
        legs = ", ".join(f"{k}={v}" for k, v in sorted(self.vote_legs.items()))
        return f"issues=[{parts or 'none'}] vote_legs=[{legs or 'none'}]"


def _iter_all_signal_files() -> Iterable[Path]:
    if not DEFAULT_SIGNALS_DIR.exists():
        return
    for p in sorted(DEFAULT_SIGNALS_DIR.glob("paper_signals_*.jsonl")):
        yield p


def run_audit(watcher: InconsistencyWatcher) -> None:
    total = 0
    vote_counter: Counter[str] = Counter()
    regime_counter: Counter[str] = Counter()
    for path in _iter_all_signal_files():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            record = _record_from_json(rec)
            watcher.check(record)
            total += 1
            vote_counter[record.get("strategy", "?")] += 1
            regime_counter[record.get("regime", "?")] += 1

    watcher.check_status_book()
    lines = [
        "# Champion Signal Audit",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        f"Total signals scanned: **{total}**",
        "",
        "## Vote distribution",
        "",
        "| Count | strategy_name |",
        "|------:|---------------|",
    ]
    for strat, n in vote_counter.most_common():
        lines.append(f"| {n} | `{strat}` |")
    lines.extend(["", "## Regime distribution", "", "| Count | regime |", "|------:|--------|"])
    for reg, n in regime_counter.most_common():
        lines.append(f"| {n} | `{reg}` |")
    lines.extend([
        "",
        "## Vote leg breakdown (bear_chop diagnostic)",
        "",
        "| Count | leg |",
        "|------:|-----|",
    ])
    for leg, n in watcher.vote_legs.most_common():
        lines.append(f"| {n} | `{leg}` |")
    lines.extend([
        "",
        "## Inconsistency counts",
        "",
        "| Count | code |",
        "|------:|------|",
    ])
    for code, n in watcher.counts.most_common():
        lines.append(f"| {n} | `{code}` |")
    lines.extend([
        "",
        "## Interpretation",
        "",
        "- `0.7` = stoch-only (0.65 rounded)",
        "- `0.3` = RSI-only (0.35 rounded)",
        "- `1.0` = full ensemble (0.65+0.35)",
        "- `>1.5` = weight map leak before selector wiring fix",
        "",
    ])
    AUDIT_REPORT.write_text("\n".join(lines))
    print(f"audit written to {AUDIT_REPORT}", file=sys.stderr)
    print(watcher.summary_line(), file=sys.stderr)


def _follow_stdin(watcher: InconsistencyWatcher) -> None:
    for line in sys.stdin:
        line = line.rstrip("\n")
        if not line or line.startswith(("=", "-", "ERROR:", "(no ")):
            continue
        rec = _record_from_human(line)
        if rec is None:
            continue
        watcher.check(rec)


def main() -> int:
    parser = argparse.ArgumentParser(description="Log champion signal inconsistencies")
    parser.add_argument("--jsonl", default=None, help="Follow raw signals jsonl")
    parser.add_argument("--stdin", action="store_true", help="Parse human lines from stdin")
    parser.add_argument("--audit", action="store_true", help="Scan all signal files + write audit md")
    parser.add_argument("--log", default=str(DEFAULT_LOG))
    parser.add_argument("--tail", type=int, default=20)
    parser.add_argument("--summary-every", type=int, default=25)
    args = parser.parse_args()

    watcher = InconsistencyWatcher(log_path=Path(args.log))
    print(f"logging inconsistencies to {args.log}", file=sys.stderr, flush=True)

    if args.audit:
        run_audit(watcher)
        return 0

    st = _load_status()
    if st:
        print(
            f"context: selector={st.get('enable_regime_selector')} "
            f"config={st.get('selector_last_config')}",
            file=sys.stderr,
            flush=True,
        )
    watcher.check_status_book()

    if args.stdin:
        _follow_stdin(watcher)
        return 0

    path = Path(args.jsonl) if args.jsonl else _default_signals_path()
    while not path.exists():
        print(f"waiting for {path}...", file=sys.stderr, flush=True)
        time.sleep(2)

    checks = 0
    if args.tail > 0:
        try:
            tail_lines = path.read_text().splitlines()[-args.tail :]
        except OSError:
            tail_lines = []
        for line in tail_lines:
            line = line.strip()
            if not line:
                continue
            try:
                watcher.check(_record_from_json(json.loads(line)))
                checks += 1
            except json.JSONDecodeError:
                continue

    with path.open() as f:
        f.seek(0, 2)
        while True:
            line = f.readline()
            if not line:
                time.sleep(0.5)
                continue
            line = line.strip()
            if not line:
                continue
            try:
                watcher.check(_record_from_json(json.loads(line)))
                checks += 1
                if args.summary_every and checks % args.summary_every == 0:
                    print(watcher.summary_line(), file=sys.stderr, flush=True)
            except json.JSONDecodeError:
                continue


if __name__ == "__main__":
    raise SystemExit(main())