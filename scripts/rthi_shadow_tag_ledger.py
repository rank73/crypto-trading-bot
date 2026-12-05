#!/usr/bin/env python3
"""
Offline L1 RTHI shadow tags for Champion closed-trade ledger + summary slicer.

Does not change Champion economics. Writes:
  logs/paper_status/ledger/champion_rthi_shadow_tags.jsonl  (append/backfill)
  logs/paper_status/audit/rthi_shadow_slice_<ts>.md

Usage:
  RTHI_SHADOW_TAGS=1 PYTHONPATH=. python scripts/rthi_shadow_tag_ledger.py
  PYTHONPATH=. python scripts/rthi_shadow_tag_ledger.py --backfill --report
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.rthi_shadow_tags import (  # noqa: E402
    DEFAULT_WINDOW_MINUTES,
    build_trade_shadow_record,
    load_opportunity_events,
    resolve_opportunities_dir,
    resolve_window_minutes,
)


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def _is_clean_economic(exit_reason: Optional[str]) -> bool:
    bad = {
        "trailing_stop",
        "stale_restored_purge",
        "slot_release",
        "manual_close",
        "manual",
    }
    return str(exit_reason or "") not in bad


def slice_tags(tags: List[Dict[str, Any]]) -> Dict[str, Any]:
    closes = [t for t in tags if t.get("kind") == "close"]
    if not closes:
        return {"n_closes": 0}

    def stats(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not rows:
            return {"n": 0, "mean_net_pnl": None, "sum_net_pnl": 0.0, "win_rate": None}
        pnls = []
        for r in rows:
            try:
                pnls.append(float(r.get("net_pnl") or 0))
            except (TypeError, ValueError):
                pnls.append(0.0)
        wins = sum(1 for p in pnls if p > 0)
        return {
            "n": len(pnls),
            "mean_net_pnl": round(sum(pnls) / len(pnls), 4),
            "sum_net_pnl": round(sum(pnls), 4),
            "win_rate": round(wins / len(pnls), 4),
        }

    co = [t for t in closes if t.get("rthi_co_event")]
    no = [t for t in closes if not t.get("rthi_co_event")]
    clean = [t for t in closes if _is_clean_economic(t.get("exit_reason"))]
    clean_co = [t for t in clean if t.get("rthi_co_event")]
    clean_no = [t for t in clean if not t.get("rthi_co_event")]

    by_type: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for t in closes:
        for typ in t.get("rthi_types") or []:
            by_type[str(typ)].append(t)
    # also nearest-only slice
    by_nearest: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for t in closes:
        nt = t.get("rthi_nearest_type")
        if nt:
            by_nearest[str(nt)].append(t)

    return {
        "n_closes": len(closes),
        "all": {
            "co_event": stats(co),
            "no_co_event": stats(no),
        },
        "clean_economic_exits": {
            "note": "excludes trailing_stop, stale_restored_purge, slot_release, manual",
            "n_clean": len(clean),
            "co_event": stats(clean_co),
            "no_co_event": stats(clean_no),
        },
        "by_type_any_in_window": {k: stats(v) for k, v in sorted(by_type.items())},
        "by_nearest_type": {k: stats(v) for k, v in sorted(by_nearest.items())},
        "flush_co": stats(
            [t for t in closes if "intrabar_flush" in (t.get("rthi_types") or [])]
        ),
    }


def render_report(slice_data: Dict[str, Any], *, window: float, opp_dir: str) -> str:
    lines = [
        "# RTHI shadow co-tag slice (L1)",
        "",
        f"**Generated:** {datetime.now(timezone.utc).isoformat()}",
        f"**Window:** ±{window} minutes around entry (default)",
        f"**Opportunities dir:** `{opp_dir}`",
        "",
        "Observe-only. Does not change Champion trades.",
        "",
        "## All closes",
        "",
        f"- n closes tagged: **{slice_data.get('n_closes', 0)}**",
        "",
    ]
    all_s = slice_data.get("all") or {}
    for label, key in (("With RTHI co-event", "co_event"), ("No RTHI co-event", "no_co_event")):
        s = all_s.get(key) or {}
        lines.append(
            f"- **{label}**: n={s.get('n')} mean_net=${s.get('mean_net_pnl')} "
            f"sum=${s.get('sum_net_pnl')} WR={s.get('win_rate')}"
        )
    lines.extend(["", "## Clean economic exits only", ""])
    clean = slice_data.get("clean_economic_exits") or {}
    lines.append(f"- {clean.get('note')}")
    lines.append(f"- n_clean={clean.get('n_clean')}")
    for label, key in (("With co-event", "co_event"), ("No co-event", "no_co_event")):
        s = clean.get(key) or {}
        lines.append(
            f"- **{label}**: n={s.get('n')} mean_net=${s.get('mean_net_pnl')} "
            f"sum=${s.get('sum_net_pnl')} WR={s.get('win_rate')}"
        )
    flush = slice_data.get("flush_co") or {}
    lines.extend(
        [
            "",
            "## Co-occurrence with `intrabar_flush` (any in window)",
            "",
            f"- n={flush.get('n')} mean_net=${flush.get('mean_net_pnl')} "
            f"sum=${flush.get('sum_net_pnl')} WR={flush.get('win_rate')}",
            "",
            "## By nearest opportunity type",
            "",
        ]
    )
    for typ, s in (slice_data.get("by_nearest_type") or {}).items():
        lines.append(
            f"- `{typ}`: n={s.get('n')} mean=${s.get('mean_net_pnl')} WR={s.get('win_rate')}"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- If co-event (esp. flush) mean PnL ≫ no-co-event with decent n → candidate for soft boost A/B.",
            "- If no difference or worse → keep witness only; do not filter Champion.",
            "- Small n: do not promote. Need clean post-contamination sample growth.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="RTHI L1 shadow tags for Champion ledger")
    ap.add_argument("--backfill", action="store_true", help="Re-tag all closed trades")
    ap.add_argument("--report", action="store_true", help="Write slice markdown report")
    ap.add_argument(
        "--ledger",
        type=Path,
        default=ROOT / "logs/paper_status/ledger/champion_closed_trades.jsonl",
    )
    ap.add_argument(
        "--tags-out",
        type=Path,
        default=ROOT / "logs/paper_status/ledger/champion_rthi_shadow_tags.jsonl",
    )
    ap.add_argument("--opportunities-dir", type=Path, default=None)
    ap.add_argument("--window-minutes", type=float, default=None)
    ap.add_argument(
        "--anchor",
        choices=("entry", "exit", "both"),
        default="entry",
        help="Timestamp anchor for co-occurrence window",
    )
    args = ap.parse_args()

    opp_dir = args.opportunities_dir or resolve_opportunities_dir(None)
    if opp_dir is None:
        print("ERROR: RTHI opportunities dir not found. Set RTHI_OPPORTUNITIES_DIR.", file=sys.stderr)
        return 2
    window = (
        float(args.window_minutes)
        if args.window_minutes is not None
        else resolve_window_minutes(None)
    )

    events = load_opportunity_events(opp_dir)
    print(f"Loaded {len(events)} opportunity events from {opp_dir}")

    if args.backfill:
        trades = _load_jsonl(args.ledger)
        print(f"Backfilling {len(trades)} closed trades → {args.tags_out}")
        args.tags_out.parent.mkdir(parents=True, exist_ok=True)
        # rewrite file for clean backfill
        with args.tags_out.open("w", encoding="utf-8") as f:
            for tr in trades:
                rec = build_trade_shadow_record(
                    tr,
                    kind="close",
                    events=events,
                    window_minutes=window,
                    anchor=args.anchor,
                )
                f.write(json.dumps(rec, default=str) + "\n")
        print(f"Wrote {args.tags_out}")

    tags = _load_jsonl(args.tags_out)
    if not tags and not args.backfill:
        print("No tags yet. Run with --backfill first.", file=sys.stderr)
        return 1

    slice_data = slice_tags(tags)
    print(json.dumps(slice_data, indent=2))

    if args.report:
        md = render_report(slice_data, window=window, opp_dir=str(opp_dir))
        audit_dir = ROOT / "logs/paper_status/audit"
        audit_dir.mkdir(parents=True, exist_ok=True)
        out = audit_dir / f"rthi_shadow_slice_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.md"
        out.write_text(md + "\n", encoding="utf-8")
        # also stable path
        stable = audit_dir / "rthi_shadow_slice_latest.md"
        stable.write_text(md + "\n", encoding="utf-8")
        print(f"Report: {out}")
        print(f"Report: {stable}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
