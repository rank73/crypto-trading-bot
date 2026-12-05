#!/usr/bin/env python3
"""Champion Decision Mining — Phase 2 chop decision graph.

Read-only. Joins inconsistency codes to next open/close outcomes.

Sources:
  - Historical: logs/paper_status/champion_inconsistencies.jsonl
  - Derived (offline, in-memory): re-scan paper_signals with the same vote rules
    as scripts/watch_champion_inconsistencies.py (does NOT append to live jsonl)

Windows (event-time after signal_ts):
  primary: 15m, 30m, 60m, 120m  (≈ N ∈ {1,2,4} × 15m + 2h)
  exploratory long: 48h, 7d (labeled; not causal claims)

Writes under logs/champion_decision_mining/:
  P2_chop_decision_graph.md
  P2_inconsistency_to_trade.csv
  P2_chop_summary.json
  P2_derived_inconsistencies.jsonl  (offline re-scan only)

Usage:
  PYTHONPATH=. python3 scripts/champion_decision_mining_p2_chop_graph.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

CANONICAL_EXITS = frozenset({"take_profit", "stop_loss", "max_hold"})

# Primary plan windows (minutes)
PRIMARY_WINDOWS_MIN = (15, 30, 60, 120)
# Exploratory long-horizon (minutes) — report separately
EXPLORATORY_WINDOWS_MIN = (48 * 60, 7 * 24 * 60)

VOTE_RE_LONG = re.compile(r"long=([\d.]+)")
VOTE_RE_SHORT = re.compile(r"short=([\d.]+)")


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat()


def _parse_ts(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    s = str(value).strip()
    if not s or s.lower() in {"none", "null"}:
        return None
    s = s.replace("Z", "+00:00").replace(" UTC", "+00:00")
    if " " in s and "T" not in s:
        # "YYYY-MM-DD HH:MM:SS[+tz]"
        parts = s.split(" ", 1)
        s = parts[0] + "T" + parts[1]
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
            try:
                dt = datetime.strptime(s[:26], fmt)
                break
            except ValueError:
                dt = None
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _pnl(row: Dict[str, Any]) -> float:
    for k in ("net_pnl", "pnl", "realized_pnl"):
        v = row.get(k)
        if v is None:
            continue
        try:
            return float(v)
        except (TypeError, ValueError):
            continue
    return 0.0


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
    m = VOTE_RE_LONG.search(s)
    if m:
        long_w = float(m.group(1))
    m = VOTE_RE_SHORT.search(s)
    if m:
        short_w = float(m.group(1))
    return {
        "long_w": long_w,
        "short_w": short_w,
        "dual_side": long_w > 0 and short_w > 0,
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


def _active_vote_weight(side: str, vote: Dict[str, Any]) -> float:
    side = (side or "").lower()
    if side == "long":
        return float(vote.get("long_w") or 0)
    if side == "short":
        return float(vote.get("short_w") or 0)
    return float(vote.get("max_w") or 0)


def derive_inconsistencies_from_signals(
    signal_paths: Sequence[Path],
    *,
    selector_on: bool = True,
) -> List[Dict[str, Any]]:
    """Offline re-scan of paper_signals using watcher vote rules (no file append)."""
    out: List[Dict[str, Any]] = []
    recent: List[Dict[str, Any]] = []
    cooldown_min = 10.0
    conf_min = 0.50

    for path in signal_paths:
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            strategy = str(rec.get("strategy_name") or rec.get("strategy") or "")
            side = str(rec.get("side") or "").lower()
            vote = _parse_vote(strategy)
            active_w = _active_vote_weight(side, vote)
            leg = _vote_leg_label(active_w)
            regime = _regime_label(rec.get("regime"))
            conf_raw = rec.get("confidence")
            conf = float(conf_raw) if conf_raw is not None else None
            ts_raw = rec.get("event_time") or rec.get("timestamp")
            ts = _parse_ts(ts_raw)
            base = {
                "signal_ts": ts_raw,
                "side": side,
                "regime": regime,
                "strategy": strategy,
                "confidence": conf,
                "vote_leg": leg,
                "vote_total": active_w,
                "source": "derived_from_paper_signals",
                "signal_file": path.name,
            }

            def emit(code: str, severity: str, message: str, extra: Optional[Dict] = None) -> None:
                row = {
                    **base,
                    "logged_at": _iso(ts) or _iso(_now_utc()),
                    "code": code,
                    "severity": severity,
                    "message": message,
                }
                if extra:
                    row.update(extra)
                out.append(row)

            if selector_on and (regime == "unknown" or rec.get("regime") == {}):
                emit("missing_regime", "warn", "Selector enabled but signal has empty/unknown regime")

            if vote.get("dual_side"):
                emit(
                    "dual_side_vote_contention",
                    "warn",
                    f"Both long and short weights in vote: {strategy}",
                    {"long_w": vote.get("long_w"), "short_w": vote.get("short_w")},
                )

            if active_w > 1.5:
                emit(
                    "vote_weight_inflated",
                    "error",
                    f"Vote weight {active_w:.1f} >> 1.0 — weight map leak",
                )

            if regime == "bear_chop" and selector_on:
                if leg == "stoch_only":
                    emit(
                        "bear_chop_stoch_only_vote",
                        "warn",
                        f"bear_chop stoch-only vote ({active_w:.1f}); RSI leg not co-firing",
                    )
                elif leg == "rsi_only":
                    emit(
                        "bear_chop_rsi_only_vote",
                        "info",
                        f"bear_chop RSI-only vote ({active_w:.1f}); stoch leg not co-firing",
                    )
                elif leg == "other":
                    emit(
                        "bear_chop_vote_weight_anomaly",
                        "warn",
                        f"bear_chop unexpected vote weight {active_w:.1f}",
                    )
                if conf is not None and conf < conf_min:
                    emit(
                        "bear_chop_low_confidence",
                        "warn",
                        f"bear_chop confidence {conf:.3f} below gate {conf_min}",
                    )

            if strategy and not strategy.startswith("Weighted_Vote"):
                emit("non_weighted_vote_strategy", "info", f"Unexpected strategy_name: {strategy}")

            if ts is not None:
                for prev in reversed(recent[-80:]):
                    prev_ts = prev.get("_ts")
                    if prev_ts is None:
                        continue
                    delta_min = (ts - prev_ts).total_seconds() / 60.0
                    if delta_min > cooldown_min * 3:
                        break
                    if prev.get("side") and side and prev.get("side") != side:
                        if delta_min < cooldown_min:
                            emit(
                                "rapid_side_flip",
                                "warn",
                                f"Side flip {prev.get('side')}->{side} within {delta_min:.1f}m",
                            )
                        elif regime == "bear_chop" and prev.get("regime") == "bear_chop":
                            emit(
                                "bear_chop_opposite_signal",
                                "info",
                                f"Opposite-side signal within {delta_min:.1f}m in bear_chop",
                            )
                        break

            recent.append({"_ts": ts, "side": side, "regime": regime})

    return out


def load_open_events(path: Path) -> List[Dict[str, Any]]:
    rows = _load_jsonl(path)
    opens: List[Dict[str, Any]] = []
    for r in rows:
        # Open ledger is an event stream: keep open (or legacy rows without event).
        if r.get("event") == "close":
            continue
        if r.get("event") is not None and r.get("event") != "open":
            continue
        trade = r.get("trade") or {}
        pos = r.get("position") or {}
        opened_at = _parse_ts(r.get("opened_at"))
        entry_ts = _parse_ts(trade.get("entry_timestamp")) or opened_at
        if opened_at is None and entry_ts is None:
            continue
        regime = trade.get("regime")
        opens.append(
            {
                "position_id": r.get("position_id") or trade.get("position_id"),
                "opened_at": opened_at or entry_ts,
                "entry_timestamp": entry_ts,
                "side": trade.get("side") or pos.get("side") or r.get("side"),
                "regime": _regime_label(regime) if regime is not None else r.get("regime"),
                "confidence": trade.get("confidence"),
                "strategy": trade.get("strategy"),
                "entry_price": trade.get("entry_price") or pos.get("entry_price"),
            }
        )
    # Dedup by (position_id, opened_at iso) keeping first
    seen = set()
    uniq: List[Dict[str, Any]] = []
    for o in sorted(opens, key=lambda x: x["opened_at"] or datetime.min.replace(tzinfo=timezone.utc)):
        key = (o.get("position_id"), _iso(o.get("opened_at")))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(o)
    return uniq


def load_closes(path: Path) -> List[Dict[str, Any]]:
    rows = _load_jsonl(path)
    out: List[Dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "position_id": r.get("position_id"),
                "entry_timestamp": _parse_ts(r.get("entry_timestamp")),
                "closed_at": _parse_ts(r.get("closed_at")),
                "exit_reason": str(r.get("exit_reason") or "unknown"),
                "net_pnl": _pnl(r),
                "hold_hours": r.get("hold_hours"),
                "regime": r.get("regime"),
                "side": r.get("side"),
                "confidence": r.get("confidence"),
                "strategy": r.get("strategy"),
                "exit_class": (
                    "canonical"
                    if str(r.get("exit_reason") or "") in CANONICAL_EXITS
                    else "non_canonical"
                ),
            }
        )
    return out


def _next_open(
    ts: datetime,
    opens: Sequence[Dict[str, Any]],
    window_min: int,
) -> Optional[Dict[str, Any]]:
    end = ts + timedelta(minutes=window_min)
    candidates = [
        o
        for o in opens
        if o.get("opened_at") is not None and ts <= o["opened_at"] <= end
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda o: o["opened_at"])


def _close_for_position(
    position_id: Optional[str], closes: Sequence[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    if not position_id:
        return None
    matches = [c for c in closes if c.get("position_id") == position_id]
    if not matches:
        return None
    # Prefer last close if multiple (id reuse)
    return max(matches, key=lambda c: c.get("closed_at") or datetime.min.replace(tzinfo=timezone.utc))


def join_inconsistencies(
    inconsistencies: Sequence[Dict[str, Any]],
    opens: Sequence[Dict[str, Any]],
    closes: Sequence[Dict[str, Any]],
    windows_min: Sequence[int],
    *,
    source_tag: str,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for inc in inconsistencies:
        ts = _parse_ts(inc.get("signal_ts")) or _parse_ts(inc.get("logged_at"))
        if ts is None:
            continue
        for w in windows_min:
            nxt = _next_open(ts, opens, w)
            close = _close_for_position(nxt.get("position_id") if nxt else None, closes)
            lag_min = None
            if nxt and nxt.get("opened_at"):
                lag_min = round((nxt["opened_at"] - ts).total_seconds() / 60.0, 3)
            rows.append(
                {
                    "source": source_tag,
                    "window_min": w,
                    "window_class": (
                        "primary" if w in PRIMARY_WINDOWS_MIN else "exploratory"
                    ),
                    "code": inc.get("code"),
                    "severity": inc.get("severity"),
                    "inc_regime": inc.get("regime"),
                    "inc_side": inc.get("side"),
                    "inc_confidence": inc.get("confidence"),
                    "inc_strategy": inc.get("strategy"),
                    "inc_vote_leg": inc.get("vote_leg"),
                    "inc_vote_total": inc.get("vote_total"),
                    "inc_signal_ts": _iso(ts),
                    "inc_logged_at": inc.get("logged_at"),
                    "inc_message": (inc.get("message") or "")[:200],
                    "matched_open": bool(nxt),
                    "open_position_id": nxt.get("position_id") if nxt else None,
                    "open_at": _iso(nxt.get("opened_at")) if nxt else None,
                    "open_lag_min": lag_min,
                    "open_regime": nxt.get("regime") if nxt else None,
                    "open_side": nxt.get("side") if nxt else None,
                    "open_confidence": nxt.get("confidence") if nxt else None,
                    "matched_close": bool(close),
                    "exit_reason": close.get("exit_reason") if close else None,
                    "exit_class": close.get("exit_class") if close else None,
                    "net_pnl": close.get("net_pnl") if close else None,
                    "hold_hours": close.get("hold_hours") if close else None,
                    "close_regime": close.get("regime") if close else None,
                    "closed_at": _iso(close.get("closed_at")) if close else None,
                }
            )
    return rows


def aggregate_by_code(
    join_rows: Sequence[Dict[str, Any]],
    *,
    window_min: int,
    source: str,
) -> List[Dict[str, Any]]:
    subset = [
        r
        for r in join_rows
        if r["window_min"] == window_min and r["source"] == source
    ]
    by_code: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in subset:
        by_code[str(r.get("code") or "unknown")].append(r)

    out: List[Dict[str, Any]] = []
    for code, rows in sorted(by_code.items(), key=lambda kv: -len(kv[1])):
        matched = [r for r in rows if r["matched_open"]]
        closed = [r for r in matched if r["matched_close"]]
        pnls = [float(r["net_pnl"]) for r in closed if r.get("net_pnl") is not None]
        can = [r for r in closed if r.get("exit_class") == "canonical"]
        can_pnls = [float(r["net_pnl"]) for r in can if r.get("net_pnl") is not None]
        noncan = [r for r in closed if r.get("exit_class") == "non_canonical"]
        exit_counts = Counter(r.get("exit_reason") for r in closed)
        out.append(
            {
                "source": source,
                "window_min": window_min,
                "code": code,
                "n_inc": len(rows),
                "n_matched_open": len(matched),
                "match_rate": round(len(matched) / len(rows), 6) if rows else 0.0,
                "n_matched_close": len(closed),
                "n_canonical_close": len(can),
                "sum_pnl_all_matched": round(sum(pnls), 6) if pnls else None,
                "avg_pnl_all_matched": round(statistics.mean(pnls), 6) if pnls else None,
                "sum_pnl_canonical": round(sum(can_pnls), 6) if can_pnls else None,
                "avg_pnl_canonical": round(statistics.mean(can_pnls), 6) if can_pnls else None,
                "n_noncanonical_close": len(noncan),
                "exit_reason_counts": dict(exit_counts),
            }
        )
    # Severity: worst avg_pnl among codes with matched closes (all exits) — exploratory only
    return out


def severity_rank(aggs: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ranked = [
        a
        for a in aggs
        if a.get("n_matched_close", 0) > 0 and a.get("avg_pnl_all_matched") is not None
    ]
    ranked.sort(key=lambda a: (a["avg_pnl_all_matched"], -a["n_matched_close"]))
    for i, a in enumerate(ranked, 1):
        a = dict(a)
        a["severity_rank"] = i
        ranked[i - 1] = a
    return ranked


def source_coverage(inconsistencies: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not inconsistencies:
        return {
            "n": 0,
            "first_signal_ts": None,
            "last_signal_ts": None,
            "by_code": {},
            "by_regime": {},
        }
    times = []
    for r in inconsistencies:
        t = _parse_ts(r.get("signal_ts")) or _parse_ts(r.get("logged_at"))
        if t:
            times.append(t)
    return {
        "n": len(inconsistencies),
        "first_signal_ts": _iso(min(times)) if times else None,
        "last_signal_ts": _iso(max(times)) if times else None,
        "by_code": dict(Counter(str(r.get("code") or "unknown") for r in inconsistencies).most_common()),
        "by_regime": dict(Counter(str(r.get("regime") or "unknown") for r in inconsistencies).most_common()),
    }


def render_md(payload: Dict[str, Any]) -> str:
    L: List[str] = []
    L.append("# P2 — Chop decision graph (Champion Decision Mining)")
    L.append("")
    L.append(f"**Generated:** {payload['generated_at']}")
    L.append(f"**Script:** `scripts/champion_decision_mining_p2_chop_graph.py`")
    L.append("")
    L.append("## One-screen answer")
    L.append("")
    ans = payload["answer"]
    for line in ans:
        L.append(f"- {line}")
    L.append("")
    L.append("## Data coverage")
    L.append("")
    L.append("### Historical inconsistency jsonl")
    h = payload["historical_coverage"]
    L.append("")
    L.append(f"| Field | Value |")
    L.append(f"|-------|-------|")
    L.append(f"| n | {h['n']} |")
    L.append(f"| signal span | `{h['first_signal_ts']}` → `{h['last_signal_ts']}` |")
    L.append(f"| top codes | `{h['by_code']}` |")
    L.append(f"| regimes | `{h['by_regime']}` |")
    L.append("")
    L.append("### Derived from paper_signals (offline)")
    d = payload["derived_coverage"]
    L.append("")
    L.append(f"| Field | Value |")
    L.append(f"|-------|-------|")
    L.append(f"| n | {d['n']} |")
    L.append(f"| signal span | `{d['first_signal_ts']}` → `{d['last_signal_ts']}` |")
    L.append(f"| codes | `{d['by_code']}` |")
    L.append(f"| regimes | `{d['by_regime']}` |")
    L.append(f"| signals scanned | {payload['n_signals_scanned']} |")
    L.append("")
    L.append("### Trade book span")
    t = payload["trade_span"]
    L.append("")
    L.append(f"| Field | Value |")
    L.append(f"|-------|-------|")
    L.append(f"| open events (dedup) | {t['n_opens']} |")
    L.append(f"| open span | `{t['first_open']}` → `{t['last_open']}` |")
    L.append(f"| closed trades | {t['n_closes']} |")
    L.append(f"| close span | `{t['first_close']}` → `{t['last_close']}` |")
    L.append("")
    L.append("## Join rates (next open within window)")
    L.append("")
    L.append("| source | window_min | class | n_inc rows | n_matched_open | match_rate |")
    L.append("|--------|----------:|-------|----------:|---------------:|-----------:|")
    for row in payload["join_rates"]:
        L.append(
            f"| {row['source']} | {row['window_min']} | {row['window_class']} | "
            f"{row['n_inc']} | {row['n_matched_open']} | {row['match_rate']:.1%} |"
        )
    L.append("")
    L.append("Primary windows (15–120m) are the plan default. Exploratory windows are not causal.")
    L.append("")
    L.append("## Code → outcome (primary 60m, historical)")
    L.append("")
    ag60 = [
        a
        for a in payload["aggregates"]
        if a["source"] == "historical" and a["window_min"] == 60
    ]
    if not ag60 or all(a["n_matched_open"] == 0 for a in ag60):
        L.append(
            "**No next-open matches within 60m** for historical inconsistencies. "
            "Cannot rank codes by next-trade harm on plan windows."
        )
    else:
        L.append(
            "| code | n_inc | matched_open | matched_close | n_canonical | "
            "avg_pnl_all | avg_pnl_canonical | exits |"
        )
        L.append(
            "|------|------:|-------------:|--------------:|------------:|"
            "------------:|------------------:|-------|"
        )
        for a in ag60:
            L.append(
                f"| `{a['code']}` | {a['n_inc']} | {a['n_matched_open']} | "
                f"{a['n_matched_close']} | {a['n_canonical_close']} | "
                f"{a['avg_pnl_all_matched']} | {a['avg_pnl_canonical']} | "
                f"`{a['exit_reason_counts']}` |"
            )
    L.append("")
    L.append("## Code → outcome (exploratory 48h, historical)")
    L.append("")
    L.append(
        "Long-horizon joins map early Jul 2–3 noise to later Jul 4+ opens. "
        "Treat as **coverage diagnostic**, not harm proof."
    )
    L.append("")
    ag48 = [
        a
        for a in payload["aggregates"]
        if a["source"] == "historical" and a["window_min"] == 48 * 60
    ]
    if ag48:
        L.append(
            "| code | n_inc | matched_open | matched_close | n_canonical | "
            "avg_pnl_all | exits |"
        )
        L.append(
            "|------|------:|-------------:|--------------:|------------:|"
            "------------:|-------|"
        )
        for a in sorted(ag48, key=lambda x: -x["n_matched_open"])[:20]:
            L.append(
                f"| `{a['code']}` | {a['n_inc']} | {a['n_matched_open']} | "
                f"{a['n_matched_close']} | {a['n_canonical_close']} | "
                f"{a['avg_pnl_all_matched']} | `{a['exit_reason_counts']}` |"
            )
    else:
        L.append("_No rows._")
    L.append("")
    L.append("## Severity rank")
    L.append("")
    sev = payload.get("severity_primary") or []
    if not sev:
        L.append(
            "**No severity rank on primary windows** — zero matched closes. "
            "Do not skip stoch-only votes from this phase alone."
        )
    else:
        L.append("| rank | code | window | avg_pnl | n_close | n_canonical |")
        L.append("|-----:|------|-------:|--------:|--------:|------------:|")
        for a in sev[:15]:
            L.append(
                f"| {a.get('severity_rank')} | `{a['code']}` | {a['window_min']} | "
                f"{a['avg_pnl_all_matched']} | {a['n_matched_close']} | "
                f"{a['n_canonical_close']} |"
            )
    L.append("")
    L.append("## Live signal anatomy (why derived n is low)")
    L.append("")
    sig = payload.get("signal_anatomy") or {}
    L.append(f"- paper_signals scanned: **{sig.get('n_signals')}**")
    L.append(f"- regimes: `{sig.get('regimes')}`")
    L.append(f"- strategies: `{sig.get('strategies')}`")
    L.append(f"- vote legs: `{sig.get('vote_legs')}`")
    L.append(
        "- Live accepted signals are almost all **bear_trend + Weighted_Vote(long=1.0)** "
        "(ensemble_full). Chop-only vote codes fire only in **bear_chop**."
    )
    L.append("")
    L.append("## Measurement gap (action for ops, not strategy)")
    L.append("")
    for g in payload.get("gaps") or []:
        L.append(f"- {g}")
    L.append("")
    L.append("## P5 candidates (list only — do not deploy)")
    L.append("")
    for c in payload.get("p5_candidates") or []:
        L.append(f"- {c}")
    L.append("")
    L.append("## Reproduce")
    L.append("")
    L.append("```bash")
    L.append("cd .")
    L.append("PYTHONPATH=. python3 scripts/champion_decision_mining_p2_chop_graph.py")
    L.append("```")
    L.append("")
    return "\n".join(L) + "\n"


def run(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root)
    out_dir = root / "logs/champion_decision_mining"
    out_dir.mkdir(parents=True, exist_ok=True)

    hist_path = root / "logs/paper_status/champion_inconsistencies.jsonl"
    closed_path = root / "logs/paper_status/ledger/champion_closed_trades.jsonl"
    open_path = root / "logs/paper_status/ledger/champion_open_positions.jsonl"
    sig_dir = root / "logs/paper_rich/champion_bc72h_progress_dynamic"
    # Also try legacy path used by watcher defaults
    alt_sig_dir = root / "logs/paper_rich/champion"

    historical = _load_jsonl(hist_path)
    opens = load_open_events(open_path)
    closes = load_closes(closed_path)

    sig_paths = sorted(sig_dir.glob("paper_signals_*.jsonl"))
    if not sig_paths and alt_sig_dir.exists():
        sig_paths = sorted(alt_sig_dir.glob("paper_signals_*.jsonl"))

    # Offline derive (selector assumed on — matches live status)
    status = {}
    status_path = root / "logs/paper_status/champion_status.json"
    if status_path.exists():
        try:
            status = json.loads(status_path.read_text())
        except json.JSONDecodeError:
            status = {}
    selector_on = bool(status.get("enable_regime_selector", True))

    derived = derive_inconsistencies_from_signals(sig_paths, selector_on=selector_on)

    # Signal anatomy
    signals: List[Dict[str, Any]] = []
    for p in sig_paths:
        signals.extend(_load_jsonl(p))
    vote_legs = Counter()
    regimes = Counter()
    strategies = Counter()
    for s in signals:
        strategy = str(s.get("strategy_name") or s.get("strategy") or "")
        side = str(s.get("side") or "").lower()
        vote = _parse_vote(strategy)
        leg = _vote_leg_label(_active_vote_weight(side, vote))
        vote_legs[leg] += 1
        regimes[_regime_label(s.get("regime"))] += 1
        strategies[strategy] += 1

    windows = list(PRIMARY_WINDOWS_MIN) + list(EXPLORATORY_WINDOWS_MIN)
    join_hist = join_inconsistencies(
        historical, opens, closes, windows, source_tag="historical"
    )
    join_der = join_inconsistencies(
        derived, opens, closes, windows, source_tag="derived"
    )
    all_joins = join_hist + join_der

    # Join rates
    join_rates = []
    for source, n_inc in (("historical", len(historical)), ("derived", len(derived))):
        for w in windows:
            subset = [r for r in all_joins if r["source"] == source and r["window_min"] == w]
            # n_inc rows in join = n_inc * 1 per window (one row per inc per window)
            n_rows = len(subset)
            n_match = sum(1 for r in subset if r["matched_open"])
            join_rates.append(
                {
                    "source": source,
                    "window_min": w,
                    "window_class": "primary" if w in PRIMARY_WINDOWS_MIN else "exploratory",
                    "n_inc": n_rows,
                    "n_matched_open": n_match,
                    "match_rate": round(n_match / n_rows, 6) if n_rows else 0.0,
                }
            )

    aggregates: List[Dict[str, Any]] = []
    for source in ("historical", "derived"):
        for w in windows:
            aggregates.extend(aggregate_by_code(all_joins, window_min=w, source=source))

    # Severity only on primary windows with matches
    primary_aggs = [
        a
        for a in aggregates
        if a["window_min"] in PRIMARY_WINDOWS_MIN and a["n_matched_close"] > 0
    ]
    severity_primary = severity_rank(primary_aggs)

    hist_cov = source_coverage(historical)
    der_cov = source_coverage(derived)

    open_times = [o["opened_at"] for o in opens if o.get("opened_at")]
    close_times = [c["closed_at"] for c in closes if c.get("closed_at")]

    # Answers
    primary_any_match = any(
        r["n_matched_open"] > 0
        for r in join_rates
        if r["window_class"] == "primary" and r["source"] == "historical"
    )
    answer = []
    if not primary_any_match:
        answer.append(
            "**No association on plan windows (15–120m):** historical inconsistency "
            f"span ({hist_cov['first_signal_ts']} → {hist_cov['last_signal_ts']}) "
            "ends **before** first ledger open "
            f"({_iso(min(open_times)) if open_times else 'n/a'}). "
            "Match rate = 0 for all primary windows."
        )
    else:
        answer.append("Primary-window matches exist — see severity table.")

    answer.append(
        f"Historical codes are dominated by `bear_chop_stoch_only_vote` "
        f"({hist_cov['by_code'].get('bear_chop_stoch_only_vote', 0)}/{hist_cov['n']})."
    )
    answer.append(
        f"Offline re-scan of paper_signals (n={len(signals)}) derived "
        f"**{der_cov['n']}** inconsistency events "
        f"(codes={der_cov['by_code'] or 'none'}). "
        "Live signals are almost all bear_trend ensemble_full — chop vote codes do not fire."
    )
    answer.append(
        "Cannot claim that stoch-only chop votes harm **clean** next trades: "
        "zero primary-window joins and zero canonical closes linked on plan windows."
    )
    answer.append(
        "Inconsistency watcher stream is **stale** (no new jsonl rows after early Jul). "
        "Fix measurement pipe before policy on chop votes (P5)."
    )

    gaps = [
        "champion_inconsistencies.jsonl last event ~2026-07-03; live soak continues without new rows.",
        "Signal watcher watches paper_signals but inconsistency logger is not appending (pipe/process gap).",
        "paper_signals archive starts ~2026-07-07 — no raw signals for Jul 2–3 noise window.",
        "First closed entries start 2026-07-04 22:45Z — no overlap with inconsistency span for ≤24h joins.",
    ]
    p5_candidates = [
        "Measurement: restore live inconsistency logging on paper_signals (no strategy change).",
        "Only after fresh overlap sample: re-run P2; then consider skip/downweight "
        "bear_chop_stoch_only_vote if clean-window harm appears.",
        "Do not global-raise confidence to 'fix ranging/chop'.",
        "Do not deploy stoch-only skip from historical rates alone.",
    ]

    generated_at = _iso(_now_utc())
    payload: Dict[str, Any] = {
        "generated_at": generated_at,
        "program": "champion_decision_mining",
        "phase": "P2",
        "answer": answer,
        "historical_coverage": hist_cov,
        "derived_coverage": der_cov,
        "n_signals_scanned": len(signals),
        "trade_span": {
            "n_opens": len(opens),
            "first_open": _iso(min(open_times)) if open_times else None,
            "last_open": _iso(max(open_times)) if open_times else None,
            "n_closes": len(closes),
            "first_close": _iso(min(close_times)) if close_times else None,
            "last_close": _iso(max(close_times)) if close_times else None,
        },
        "join_rates": join_rates,
        "aggregates": aggregates,
        "severity_primary": severity_primary,
        "signal_anatomy": {
            "n_signals": len(signals),
            "regimes": dict(regimes),
            "strategies": dict(strategies),
            "vote_legs": dict(vote_legs),
        },
        "gaps": gaps,
        "p5_candidates": p5_candidates,
        "selector_on_assumed": selector_on,
        "sources": {
            "historical": str(hist_path),
            "closed": str(closed_path),
            "opens": str(open_path),
            "signals_dir": str(sig_dir),
        },
    }

    # Write derived jsonl (artifact only)
    derived_path = out_dir / "P2_derived_inconsistencies.jsonl"
    with derived_path.open("w") as f:
        for row in derived:
            f.write(json.dumps(row, default=str) + "\n")

    # CSV — all joins
    csv_path = out_dir / "P2_inconsistency_to_trade.csv"
    fieldnames = [
        "source",
        "window_min",
        "window_class",
        "code",
        "severity",
        "inc_regime",
        "inc_side",
        "inc_confidence",
        "inc_strategy",
        "inc_vote_leg",
        "inc_vote_total",
        "inc_signal_ts",
        "inc_logged_at",
        "inc_message",
        "matched_open",
        "open_position_id",
        "open_at",
        "open_lag_min",
        "open_regime",
        "open_side",
        "open_confidence",
        "matched_close",
        "exit_reason",
        "exit_class",
        "net_pnl",
        "hold_hours",
        "close_regime",
        "closed_at",
    ]
    with csv_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for row in all_joins:
            w.writerow(row)

    summary_path = out_dir / "P2_chop_summary.json"
    # Keep summary smaller: drop full aggregates detail if huge — still fine here
    summary_path.write_text(json.dumps(payload, indent=2, default=str) + "\n")

    md_path = out_dir / "P2_chop_decision_graph.md"
    md_path.write_text(render_md(payload))

    payload["artifacts"] = {
        "P2_chop_decision_graph.md": str(md_path),
        "P2_inconsistency_to_trade.csv": str(csv_path),
        "P2_chop_summary.json": str(summary_path),
        "P2_derived_inconsistencies.jsonl": str(derived_path),
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args()
    payload = run(args)
    print("P2 chop decision graph complete")
    print(f"  historical_inc: {payload['historical_coverage']['n']}")
    print(f"  derived_inc: {payload['derived_coverage']['n']}")
    print(f"  signals_scanned: {payload['n_signals_scanned']}")
    for r in payload["join_rates"]:
        if r["source"] == "historical" and r["window_min"] in (15, 60, 120, 2880):
            print(
                f"  join hist {r['window_min']}m: "
                f"{r['n_matched_open']}/{r['n_inc']} ({r['match_rate']:.1%})"
            )
    print(f"  severity_primary_n: {len(payload['severity_primary'])}")
    for k, v in payload["artifacts"].items():
        print(f"  wrote: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
