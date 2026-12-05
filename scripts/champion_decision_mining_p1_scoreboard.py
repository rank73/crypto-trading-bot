#!/usr/bin/env python3
"""Champion Decision Mining — Phase 1 integrity scoreboard.

Read-only. Builds clean measurement truth for Champion soak:

  - Exit mix (ledger SOT vs status mirror)
  - Canonical vs non-canonical split
  - Contamination windows
  - Trail-off sentinel
  - Chop inconsistency rates (from available jsonl)

Writes under logs/champion_decision_mining/:
  P1_scoreboard.md
  P1_exit_mix.csv
  P1_contamination_windows.json
  P1_scoreboard_summary.json

Usage:
  PYTHONPATH=. python3 scripts/champion_decision_mining_p1_scoreboard.py
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

CANONICAL_EXITS = frozenset({"take_profit", "stop_loss", "max_hold"})
NON_CANONICAL_KNOWN = frozenset(
    {
        "trailing_stop",
        "stale_restored_purge",
        "manual_close",
        "slot_release",
        "voided_structure_tp_overclamp",
        "structure_tp_invalid",
        "voided_structure_tp",
        "other",
    }
)

# Ops / contamination clusters used for window tagging (closed_at ISO).
# Derived from ledger timeline + prior S5 audit; re-verified each run.
WINDOW_SEEDS: List[Dict[str, Any]] = [
    {
        "id": "trail_burst_jul7_8",
        "class": "trailing_stop",
        "label": "Trail incident cluster (Jul 7–8)",
        "start": "2026-07-07T16:42:00+00:00",
        "end": "2026-07-08T09:36:00+00:00",
        "edge_valid": False,
    },
    {
        "id": "trail_regression_jul13",
        "class": "trailing_stop",
        "label": "Trail-off regression close :26",
        "start": "2026-07-13T03:07:00+00:00",
        "end": "2026-07-13T03:08:00+00:00",
        "edge_valid": False,
    },
    {
        "id": "purge_clusters",
        "class": "stale_restored_purge",
        "label": "Restart / age purge clusters (all-time)",
        "start": "2026-07-07T16:39:00+00:00",
        "end": "2026-07-19T13:37:00+00:00",
        "edge_valid": False,
    },
    {
        "id": "manual_batch_jul11",
        "class": "manual_close",
        "label": "Operator manual_close triple",
        "start": "2026-07-11T17:12:00+00:00",
        "end": "2026-07-11T17:13:00+00:00",
        "edge_valid": False,
    },
    {
        "id": "slot_release_policy",
        "class": "slot_release",
        "label": "Capacity slot_release (policy KPI, not edge)",
        "start": "2026-07-09T03:15:00+00:00",
        "end": "2099-01-01T00:00:00+00:00",
        "edge_valid": False,
    },
    {
        "id": "structure_tp_incident_jul21",
        "class": "structure_tp",
        "label": "Structure_tp overclamp + void + restore",
        "start": "2026-07-21T18:38:00+00:00",
        "end": "2026-07-21T19:18:00+00:00",
        "edge_valid": False,
    },
    {
        "id": "canonical_tp_cluster_jul10",
        "class": "canonical",
        "label": "Only true take_profit cluster (3 closes)",
        "start": "2026-07-10T08:24:00+00:00",
        "end": "2026-07-10T09:32:00+00:00",
        "edge_valid": True,
    },
    {
        "id": "post_product_deploy_session",
        "class": "session",
        "label": "Post product deploy session (ad644c4 lineage)",
        "start": "2026-07-22T21:03:01+00:00",
        "end": "2099-01-01T00:00:00+00:00",
        "edge_valid": "pending",  # no new canonical closes yet as of authoring
    },
]

# After this instant, any NEW trailing_stop is a sentinel FAIL while config trail is off.
TRAIL_OFF_SENTINEL_AFTER = "2026-07-14T00:00:00+00:00"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    s = str(value).strip()
    if not s or s.lower() in {"none", "null"}:
        return None
    s = s.replace("Z", "+00:00")
    # Handle "YYYY-MM-DD HH:MM:SS" without tz
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                dt = None
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat()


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


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def _load_yaml_trail_and_structure(path: Path) -> Dict[str, Any]:
    """Minimal YAML pull without requiring PyYAML if unavailable."""
    out: Dict[str, Any] = {
        "trailing_stop_enabled": None,
        "structure_tp_mode": None,
        "structure_tp_enabled": None,
        "config_path": str(path),
    }
    if not path.exists():
        return out
    try:
        import yaml  # type: ignore

        cfg = yaml.safe_load(path.read_text()) or {}
        ts = cfg.get("trailing_stop") or {}
        st = cfg.get("structure_tp") or {}
        out["trailing_stop_enabled"] = bool(ts.get("enabled", False))
        out["structure_tp_enabled"] = bool(st.get("enabled", False))
        out["structure_tp_mode"] = st.get("mode")
        return out
    except Exception:
        text = path.read_text()
        # crude fallback
        out["trailing_stop_enabled"] = "enabled: false" in text.lower() or "enabled:false" in text.lower()
        if "extended_only" in text:
            out["structure_tp_mode"] = "extended_only"
        return out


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


def _exit_class(reason: str) -> str:
    if reason in CANONICAL_EXITS:
        return "canonical"
    return "non_canonical"


def _in_window(closed_at: Optional[datetime], start: str, end: str) -> bool:
    if closed_at is None:
        return False
    s = _parse_ts(start)
    e = _parse_ts(end)
    if s is None or e is None:
        return False
    return s <= closed_at <= e


def build_exit_mix(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_reason: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        reason = str(r.get("exit_reason") or "unknown")
        by_reason[reason].append(r)

    n_total = len(rows) or 1
    out: List[Dict[str, Any]] = []
    for reason, group in sorted(by_reason.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        pnls = [_pnl(r) for r in group]
        wins = sum(1 for p in pnls if p > 0)
        out.append(
            {
                "exit_reason": reason,
                "exit_class": _exit_class(reason),
                "n": len(group),
                "share": round(len(group) / n_total, 6),
                "sum_pnl": round(sum(pnls), 6),
                "avg_pnl": round(statistics.mean(pnls), 6) if pnls else 0.0,
                "win_rate": round(wins / len(group), 6) if group else 0.0,
                "min_pnl": round(min(pnls), 6) if pnls else 0.0,
                "max_pnl": round(max(pnls), 6) if pnls else 0.0,
            }
        )
    return out


def build_contamination_windows(
    rows: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    windows: List[Dict[str, Any]] = []
    for seed in WINDOW_SEEDS:
        matched = [
            r
            for r in rows
            if _in_window(_parse_ts(r.get("closed_at")), seed["start"], seed["end"])
            and (
                seed["class"] == "session"
                or seed["class"] == "canonical"
                or str(r.get("exit_reason") or "") == seed["class"]
                or (
                    seed["class"] == "structure_tp"
                    and str(r.get("exit_reason") or "").startswith(
                        ("structure_tp", "voided_structure")
                    )
                )
            )
        ]
        # For session window, include all closes in range
        if seed["class"] == "session":
            matched = [
                r
                for r in rows
                if _in_window(_parse_ts(r.get("closed_at")), seed["start"], seed["end"])
            ]
        if seed["class"] == "canonical":
            matched = [
                r
                for r in rows
                if _in_window(_parse_ts(r.get("closed_at")), seed["start"], seed["end"])
                and str(r.get("exit_reason") or "") in CANONICAL_EXITS
            ]
        pnls = [_pnl(r) for r in matched]
        reasons = Counter(str(r.get("exit_reason") or "unknown") for r in matched)
        windows.append(
            {
                **seed,
                "n_closes": len(matched),
                "sum_pnl": round(sum(pnls), 6),
                "exit_reason_counts": dict(reasons),
                "position_ids": [r.get("position_id") for r in matched],
                "first_closed_at": min(
                    (r.get("closed_at") for r in matched if r.get("closed_at")),
                    default=None,
                ),
                "last_closed_at": max(
                    (r.get("closed_at") for r in matched if r.get("closed_at")),
                    default=None,
                ),
            }
        )
    return windows


def trail_off_sentinel(
    rows: Sequence[Dict[str, Any]],
    config_info: Dict[str, Any],
    status: Dict[str, Any],
) -> Dict[str, Any]:
    trails = [r for r in rows if str(r.get("exit_reason")) == "trailing_stop"]
    last_trail = None
    if trails:
        last_trail = max(trails, key=lambda r: r.get("closed_at") or "")
    after = _parse_ts(TRAIL_OFF_SENTINEL_AFTER)
    new_trails = [
        r
        for r in trails
        if (dt := _parse_ts(r.get("closed_at"))) is not None and after is not None and dt >= after
    ]
    cfg_off = config_info.get("trailing_stop_enabled") is False
    # open book: trailing disabled on open details / trailing_params
    open_detail = status.get("open_positions_detail") or []
    open_trail_active = []
    for o in open_detail:
        # status detail may not carry trailing flags; check if present
        if o.get("trailing_stop_active") is True:
            open_trail_active.append(o.get("position_id"))

    status_trail_count = (status.get("exit_reason_counts") or {}).get("trailing_stop")
    pass_no_new = len(new_trails) == 0
    verdict = "PASS" if (cfg_off and pass_no_new) else "FAIL"
    if not cfg_off:
        verdict = "FAIL"
        reason = "config trailing_stop.enabled is not false"
    elif not pass_no_new:
        reason = f"{len(new_trails)} trailing_stop close(s) on/after {TRAIL_OFF_SENTINEL_AFTER}"
    else:
        reason = "config trail OFF; no new trailing_stop closes after sentinel date"

    return {
        "verdict": verdict,
        "reason": reason,
        "config_trailing_stop_enabled": config_info.get("trailing_stop_enabled"),
        "sentinel_after": TRAIL_OFF_SENTINEL_AFTER,
        "n_trailing_all_time": len(trails),
        "n_trailing_after_sentinel": len(new_trails),
        "last_trailing_stop": {
            "position_id": last_trail.get("position_id") if last_trail else None,
            "closed_at": last_trail.get("closed_at") if last_trail else None,
            "net_pnl": _pnl(last_trail) if last_trail else None,
        },
        "status_exit_reason_trailing_stop": status_trail_count,
        "open_positions_with_trailing_active": open_trail_active,
        "structure_tp_mode": config_info.get("structure_tp_mode"),
    }


def chop_inconsistency_rates(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {
            "n_total": 0,
            "by_code": {},
            "by_regime": {},
            "by_code_regime": [],
            "by_day": {},
            "file_first_logged_at": None,
            "file_last_logged_at": None,
            "staleness_note": "no inconsistency rows",
        }
    codes = Counter(str(r.get("code") or "unknown") for r in rows)
    regimes = Counter(str(r.get("regime") or "unknown") for r in rows)
    days = Counter()
    code_regime: Counter = Counter()
    code_day: Counter = Counter()
    first_ts = None
    last_ts = None
    for r in rows:
        la = r.get("logged_at") or r.get("signal_ts") or ""
        day = str(la)[:10] if la else "unknown"
        days[day] += 1
        code = str(r.get("code") or "unknown")
        reg = str(r.get("regime") or "unknown")
        code_regime[(code, reg)] += 1
        code_day[(code, day)] += 1
        dt = _parse_ts(r.get("logged_at"))
        if dt is None:
            continue
        if first_ts is None or dt < first_ts:
            first_ts = dt
        if last_ts is None or dt > last_ts:
            last_ts = dt

    by_code_regime = [
        {"code": c, "regime": reg, "n": n}
        for (c, reg), n in sorted(code_regime.items(), key=lambda kv: -kv[1])
    ]
    n = len(rows)
    by_code = {
        c: {"n": n_c, "share": round(n_c / n, 6)}
        for c, n_c in codes.most_common()
    }
    now = _now_utc()
    stale_hours = None
    if last_ts is not None:
        stale_hours = round((now - last_ts).total_seconds() / 3600.0, 2)
    staleness_note = None
    if stale_hours is not None and stale_hours > 48:
        staleness_note = (
            f"inconsistency jsonl last event is {stale_hours}h old "
            f"({_iso(last_ts)}). Rates describe early soak only; not live chop noise."
        )

    return {
        "n_total": n,
        "by_code": by_code,
        "by_regime": dict(regimes.most_common()),
        "by_code_regime": by_code_regime,
        "by_day": dict(sorted(days.items())),
        "file_first_logged_at": _iso(first_ts),
        "file_last_logged_at": _iso(last_ts),
        "staleness_hours": stale_hours,
        "staleness_note": staleness_note,
    }


def status_vs_ledger(
    rows: Sequence[Dict[str, Any]], status: Dict[str, Any]
) -> Dict[str, Any]:
    ledger_counts = Counter(str(r.get("exit_reason") or "unknown") for r in rows)
    status_counts = Counter(status.get("exit_reason_counts") or {})
    # Expand status "other" awareness
    all_reasons = sorted(set(ledger_counts) | set(status_counts))
    mismatches = []
    for reason in all_reasons:
        lc = ledger_counts.get(reason, 0)
        sc = status_counts.get(reason, 0)
        if lc != sc:
            mismatches.append({"exit_reason": reason, "ledger": lc, "status": sc})
    # Status may bucket voided/structure into other
    ledger_otherish = sum(
        ledger_counts[r]
        for r in ledger_counts
        if r not in status_counts and r not in ("take_profit", "stop_loss", "max_hold")
    )
    status_other = status_counts.get("other", 0)

    ledger_canonical_n = sum(ledger_counts[r] for r in CANONICAL_EXITS)
    n = len(rows)
    ledger_canonical_share = round(ledger_canonical_n / n, 6) if n else 0.0
    status_canonical_share = status.get("exit_mix_canonical_share")
    ledger_sum = round(sum(_pnl(r) for r in rows), 6)
    status_realized = status.get("realized_pnl")
    ledger_realized = status.get("ledger_realized_pnl")

    return {
        "ledger_n": n,
        "status_closed_trades": status.get("closed_trades"),
        "ledger_exit_counts": dict(ledger_counts),
        "status_exit_counts": dict(status_counts),
        "mismatches": mismatches,
        "status_other": status_other,
        "ledger_reasons_not_in_status_keys": [
            r for r in ledger_counts if r not in status_counts
        ],
        "ledger_canonical_n": ledger_canonical_n,
        "ledger_canonical_share": ledger_canonical_share,
        "status_exit_mix_canonical_share": status_canonical_share,
        "ledger_sum_pnl": ledger_sum,
        "status_realized_pnl": status_realized,
        "ledger_realized_pnl_field": ledger_realized,
        "equity_drift_usd": status.get("equity_drift_usd")
        if "equity_drift_usd" in status
        else status.get("ledger_status_drift_usd"),
        "ledger_status_drift": status.get("ledger_status_drift"),
    }


def clean_edge_subset(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Edge-valid = canonical exit AND not in voided/structure incident labels."""
    edge = [r for r in rows if str(r.get("exit_reason") or "") in CANONICAL_EXITS]
    # Also exclude voided that might be mislabeled (none if ledger is true)
    n = len(rows)
    pnls = [_pnl(r) for r in edge]
    return {
        "n_edge_valid": len(edge),
        "n_closed_total": n,
        "edge_valid_fraction": round(len(edge) / n, 6) if n else 0.0,
        "sum_pnl_edge": round(sum(pnls), 6),
        "avg_pnl_edge": round(statistics.mean(pnls), 6) if pnls else None,
        "position_ids": [r.get("position_id") for r in edge],
        "closed_ats": [r.get("closed_at") for r in edge],
        "regimes": dict(Counter(str(r.get("regime") or "unknown") for r in edge)),
        "note": (
            "Edge claims use only take_profit / stop_loss / max_hold. "
            "Exclude trail, purge, manual, slot_release, void, structure_tp_invalid."
        ),
    }


def _fmt_pct(x: float) -> str:
    return f"{100.0 * x:.1f}%"


def render_scoreboard_md(payload: Dict[str, Any]) -> str:
    live = payload["live"]
    mix = payload["exit_mix"]
    cmp_ = payload["status_vs_ledger"]
    edge = payload["edge_valid"]
    trail = payload["trail_off_sentinel"]
    chop = payload["chop"]
    windows = payload["contamination_windows"]
    generated = payload["generated_at"]

    lines: List[str] = []
    lines.append("# P1 — Integrity scoreboard (Champion Decision Mining)")
    lines.append("")
    lines.append(f"**Generated:** {generated}")
    lines.append(f"**Branch:** `champion/soak`")
    lines.append(f"**Arm:** `{live.get('arm')}`")
    lines.append(f"**Script:** `scripts/champion_decision_mining_p1_scoreboard.py`")
    lines.append("")
    lines.append("## One-screen answers")
    lines.append("")
    lines.append(
        f"1. **Edge-valid fraction (ledger):** "
        f"**{edge['n_edge_valid']}/{edge['n_closed_total']}** "
        f"({_fmt_pct(edge['edge_valid_fraction'])}) — "
        f"canonical exits only (`take_profit` / `stop_loss` / `max_hold`)."
    )
    lines.append(
        f"2. **Trail-off sentinel:** **{trail['verdict']}** — {trail['reason']}. "
        f"Last `trailing_stop`: `{trail['last_trailing_stop'].get('position_id')}` "
        f"@ `{trail['last_trailing_stop'].get('closed_at')}`."
    )
    lines.append(
        "3. **Contamination:** lifetime sample is ops/policy dominated "
        f"(trail {payload['reason_counts'].get('trailing_stop', 0)}, "
        f"purge {payload['reason_counts'].get('stale_restored_purge', 0)}, "
        f"slot {payload['reason_counts'].get('slot_release', 0)}, "
        f"manual {payload['reason_counts'].get('manual_close', 0)}, "
        f"void/structure "
        f"{payload['reason_counts'].get('voided_structure_tp_overclamp', 0) + payload['reason_counts'].get('structure_tp_invalid', 0)})."
    )
    lines.append(
        f"4. **Chop inconsistency file:** n={chop['n_total']}; "
        f"dominant code `{max(chop['by_code'], key=lambda c: chop['by_code'][c]['n']) if chop['by_code'] else 'n/a'}`. "
        f"{chop.get('staleness_note') or 'File looks fresh enough for rates.'}"
    )
    lines.append(
        "5. **Do not claim edge** from all-time realized PnL or from non-canonical exits."
    )
    lines.append("")
    lines.append("## Live identity (this run)")
    lines.append("")
    lines.append("| Field | Value |")
    lines.append("|-------|-------|")
    for k in [
        "written_at",
        "process_pid",
        "arm",
        "config_path",
        "strategy_preset",
        "soak_started_at",
        "cumulative_soak_started_at",
        "open_positions",
        "closed_trades_status",
        "realized_pnl",
        "ledger_realized_pnl",
        "equity_drift_usd",
        "exit_mix_canonical_share_status",
    ]:
        lines.append(f"| `{k}` | `{live.get(k)}` |")
    lines.append("")
    lines.append("### Open book (status detail)")
    lines.append("")
    opens = live.get("open_positions_detail") or []
    if not opens:
        lines.append("_No open positions in status._")
    else:
        lines.append("| position_id | side | regime | entry | SL | TP | age_h | uPnL |")
        lines.append("|-------------|------|--------|------:|---:|---:|------:|-----:|")
        for o in opens:
            lines.append(
                f"| `{o.get('position_id')}` | {o.get('side')} | {o.get('regime')} | "
                f"{o.get('entry_price')} | {o.get('stop_loss')} | {o.get('take_profit')} | "
                f"{o.get('age_hours')} | {o.get('unrealized_pnl')} |"
            )
    lines.append("")
    lines.append("## Scoreboard rules")
    lines.append("")
    lines.append("| Claim type | Allowed exits | Window |")
    lines.append("|------------|---------------|--------|")
    lines.append(
        "| **Edge** | `take_profit`, `stop_loss`, `max_hold` | Clean only "
        "(exclude trail/purge/manual/void/slot contamination eras for narrative; "
        "counts always use exact exit_reason) |"
    )
    lines.append(
        "| **Ops / policy KPI** | `slot_release`, restarts, restores | Label as ops |"
    )
    lines.append(
        "| **Contamination accounting** | trail, purge, manual, void, structure_tp_invalid | Never call edge |"
    )
    lines.append("")
    lines.append("Ledger closed jsonl is **SOT for exit mix**. Status is a mirror.")
    lines.append("")
    lines.append("## Exit mix (ledger SOT)")
    lines.append("")
    lines.append(
        f"Closed rows: **{edge['n_closed_total']}**. "
        f"Σ ledger `net_pnl`/`pnl`: **{cmp_['ledger_sum_pnl']}**."
    )
    lines.append("")
    lines.append(
        "| exit_reason | class | n | share | Σ pnl | avg pnl | win rate |"
    )
    lines.append("|-------------|-------|--:|------:|------:|--------:|---------:|")
    for row in mix:
        lines.append(
            f"| `{row['exit_reason']}` | {row['exit_class']} | {row['n']} | "
            f"{_fmt_pct(row['share'])} | {row['sum_pnl']:.4f} | {row['avg_pnl']:.4f} | "
            f"{_fmt_pct(row['win_rate'])} |"
        )
    lines.append("")
    lines.append(
        f"**Canonical share (ledger):** {cmp_['ledger_canonical_n']}/"
        f"{cmp_['ledger_n']} = **{_fmt_pct(cmp_['ledger_canonical_share'])}**."
    )
    lines.append(
        f"**Status `exit_mix_canonical_share`:** `{cmp_['status_exit_mix_canonical_share']}`."
    )
    lines.append("")
    lines.append("### Edge-valid subset")
    lines.append("")
    lines.append(
        f"- n = **{edge['n_edge_valid']}** · fraction = **{_fmt_pct(edge['edge_valid_fraction'])}**"
    )
    lines.append(f"- Σ pnl edge = **{edge['sum_pnl_edge']}**")
    lines.append(f"- ids: `{', '.join(str(x) for x in edge['position_ids'])}`")
    lines.append(f"- regimes: `{edge['regimes']}`")
    lines.append(f"- {edge['note']}")
    lines.append("")
    lines.append("## Status vs ledger")
    lines.append("")
    if cmp_["mismatches"]:
        lines.append("| exit_reason | ledger | status |")
        lines.append("|-------------|-------:|-------:|")
        for m in cmp_["mismatches"]:
            lines.append(
                f"| `{m['exit_reason']}` | {m['ledger']} | {m['status']} |"
            )
        lines.append("")
        lines.append(
            f"Ledger reasons absent from status keys: "
            f"`{cmp_['ledger_reasons_not_in_status_keys']}` "
            f"(often folded into status `other`={cmp_['status_other']})."
        )
    else:
        lines.append("Per-reason counts match for shared keys.")
    lines.append("")
    lines.append(
        f"Realized: status=`{cmp_['status_realized_pnl']}` · "
        f"ledger_field=`{cmp_['ledger_realized_pnl_field']}` · "
        f"Σ closed jsonl=`{cmp_['ledger_sum_pnl']}` · "
        f"drift_flag=`{cmp_['ledger_status_drift']}` · "
        f"drift_usd=`{cmp_['equity_drift_usd']}`."
    )
    lines.append("")
    lines.append("## Trail-off sentinel")
    lines.append("")
    lines.append(f"| Field | Value |")
    lines.append(f"|-------|-------|")
    lines.append(f"| Verdict | **{trail['verdict']}** |")
    lines.append(f"| Reason | {trail['reason']} |")
    lines.append(
        f"| Config `trailing_stop.enabled` | `{trail['config_trailing_stop_enabled']}` |"
    )
    lines.append(f"| Sentinel after | `{trail['sentinel_after']}` |")
    lines.append(f"| All-time trailing_stop n | {trail['n_trailing_all_time']} |")
    lines.append(
        f"| Trailing after sentinel n | {trail['n_trailing_after_sentinel']} |"
    )
    lines.append(
        f"| Last trail | `{trail['last_trailing_stop']}` |"
    )
    lines.append(
        f"| structure_tp.mode | `{trail.get('structure_tp_mode')}` |"
    )
    lines.append("")
    lines.append("## Contamination windows")
    lines.append("")
    lines.append(
        "| id | class | edge_valid | n | Σ pnl | first | last |"
    )
    lines.append("|----|-------|------------|--:|------:|-------|------|")
    for w in windows:
        lines.append(
            f"| `{w['id']}` | {w['class']} | {w['edge_valid']} | {w['n_closes']} | "
            f"{w['sum_pnl']:.4f} | {w.get('first_closed_at')} | {w.get('last_closed_at')} |"
        )
    lines.append("")
    lines.append("See `P1_contamination_windows.json` for ids and reason counts.")
    lines.append("")
    lines.append("## Chop inconsistency rates")
    lines.append("")
    lines.append(
        f"Source: `logs/paper_status/champion_inconsistencies.jsonl` · "
        f"n=**{chop['n_total']}** · "
        f"span `{chop.get('file_first_logged_at')}` → `{chop.get('file_last_logged_at')}`."
    )
    if chop.get("staleness_note"):
        lines.append("")
        lines.append(f"**Note:** {chop['staleness_note']}")
    lines.append("")
    lines.append("### By code")
    lines.append("")
    lines.append("| code | n | share |")
    lines.append("|------|--:|------:|")
    for code, info in chop.get("by_code", {}).items():
        lines.append(f"| `{code}` | {info['n']} | {_fmt_pct(info['share'])} |")
    lines.append("")
    lines.append("### By regime")
    lines.append("")
    lines.append("| regime | n |")
    lines.append("|--------|--:|")
    for reg, n in chop.get("by_regime", {}).items():
        lines.append(f"| `{reg}` | {n} |")
    lines.append("")
    lines.append("### Top code × regime")
    lines.append("")
    lines.append("| code | regime | n |")
    lines.append("|------|--------|--:|")
    for row in (chop.get("by_code_regime") or [])[:15]:
        lines.append(f"| `{row['code']}` | `{row['regime']}` | {row['n']} |")
    lines.append("")
    lines.append("P2 joins these codes to next-trade outcomes. P1 does not claim harm.")
    lines.append("")
    lines.append("## Bottom line")
    lines.append("")
    lines.append(
        f"- Edge-valid closes are **{edge['n_edge_valid']}** of **{edge['n_closed_total']}** "
        f"({_fmt_pct(edge['edge_valid_fraction'])})."
    )
    lines.append(f"- Trail-off sentinel: **{trail['verdict']}**.")
    lines.append(
        "- All-time realized PnL is **not** an edge scoreboard; ops exits dominate."
    )
    lines.append(
        "- Post-deploy session has almost no closed sample for edge "
        "(see contamination window `post_product_deploy_session`)."
    )
    lines.append("- Next phase: **P2 chop decision graph** (join inconsistency → trade).")
    lines.append("")
    lines.append("## Reproduce")
    lines.append("")
    lines.append("```bash")
    lines.append("cd .")
    lines.append("PYTHONPATH=. python3 scripts/champion_decision_mining_p1_scoreboard.py")
    lines.append("```")
    lines.append("")
    return "\n".join(lines) + "\n"


def run(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root)
    closed_path = root / "logs/paper_status/ledger/champion_closed_trades.jsonl"
    status_path = root / "logs/paper_status/champion_status.json"
    inc_path = root / "logs/paper_status/champion_inconsistencies.jsonl"
    config_path = root / (
        "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"
    )
    out_dir = root / "logs/champion_decision_mining"
    out_dir.mkdir(parents=True, exist_ok=True)

    closed = _load_jsonl(closed_path)
    status = _load_json(status_path)
    inconsistencies = _load_jsonl(inc_path)
    config_info = _load_yaml_trail_and_structure(config_path)

    exit_mix = build_exit_mix(closed)
    reason_counts = Counter(str(r.get("exit_reason") or "unknown") for r in closed)
    windows = build_contamination_windows(closed)
    trail = trail_off_sentinel(closed, config_info, status)
    chop = chop_inconsistency_rates(inconsistencies)
    cmp_ = status_vs_ledger(closed, status)
    edge = clean_edge_subset(closed)

    live = {
        "written_at": status.get("written_at"),
        "process_pid": status.get("process_pid"),
        "arm": status.get("arm"),
        "config_path": status.get("config_path"),
        "strategy_preset": status.get("strategy_preset") or status.get("signal_identity"),
        "soak_started_at": status.get("soak_started_at"),
        "cumulative_soak_started_at": status.get("cumulative_soak_started_at"),
        "open_positions": status.get("open_positions"),
        "closed_trades_status": status.get("closed_trades"),
        "realized_pnl": status.get("realized_pnl"),
        "ledger_realized_pnl": status.get("ledger_realized_pnl"),
        "equity_drift_usd": status.get("equity_drift_usd")
        if "equity_drift_usd" in status
        else status.get("ledger_status_drift_usd"),
        "exit_mix_canonical_share_status": status.get("exit_mix_canonical_share"),
        "exit_reason_counts_status": status.get("exit_reason_counts"),
        "open_positions_detail": status.get("open_positions_detail") or [],
        "status_file_mtime": (
            datetime.fromtimestamp(status_path.stat().st_mtime, tz=timezone.utc).isoformat()
            if status_path.exists()
            else None
        ),
    }

    generated_at = _iso(_now_utc())
    payload: Dict[str, Any] = {
        "generated_at": generated_at,
        "program": "champion_decision_mining",
        "phase": "P1",
        "sources": {
            "closed_trades": str(closed_path),
            "status": str(status_path),
            "inconsistencies": str(inc_path),
            "config": str(config_path),
        },
        "live": live,
        "reason_counts": dict(reason_counts),
        "exit_mix": exit_mix,
        "status_vs_ledger": cmp_,
        "edge_valid": edge,
        "trail_off_sentinel": trail,
        "chop": chop,
        "contamination_windows": windows,
        "canonical_exits": sorted(CANONICAL_EXITS),
        "config_info": config_info,
    }

    # CSV
    csv_path = out_dir / "P1_exit_mix.csv"
    with csv_path.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "exit_reason",
                "exit_class",
                "n",
                "share",
                "sum_pnl",
                "avg_pnl",
                "win_rate",
                "min_pnl",
                "max_pnl",
            ],
        )
        writer.writeheader()
        for row in exit_mix:
            writer.writerow(row)

    # Contamination JSON
    contam_path = out_dir / "P1_contamination_windows.json"
    contam_path.write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "trail_off_sentinel": trail,
                "windows": windows,
                "edge_valid": edge,
                "status_vs_ledger": cmp_,
            },
            indent=2,
            default=str,
        )
        + "\n"
    )

    # Summary JSON
    summary_path = out_dir / "P1_scoreboard_summary.json"
    summary_path.write_text(json.dumps(payload, indent=2, default=str) + "\n")

    # Markdown
    md_path = out_dir / "P1_scoreboard.md"
    md_path.write_text(render_scoreboard_md(payload))

    payload["artifacts"] = {
        "P1_scoreboard.md": str(md_path),
        "P1_exit_mix.csv": str(csv_path),
        "P1_contamination_windows.json": str(contam_path),
        "P1_scoreboard_summary.json": str(summary_path),
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default=str(ROOT),
        help="Repo root (default: parent of scripts/)",
    )
    args = parser.parse_args()
    payload = run(args)
    art = payload["artifacts"]
    edge = payload["edge_valid"]
    trail = payload["trail_off_sentinel"]
    print("P1 integrity scoreboard complete")
    print(f"  edge_valid: {edge['n_edge_valid']}/{edge['n_closed_total']} "
          f"({edge['edge_valid_fraction']})")
    print(f"  trail_off_sentinel: {trail['verdict']}")
    print(f"  closed_ledger_n: {payload['status_vs_ledger']['ledger_n']}")
    print(f"  chop_n: {payload['chop']['n_total']} "
          f"stale_h={payload['chop'].get('staleness_hours')}")
    for k, v in art.items():
        print(f"  wrote: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
