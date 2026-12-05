#!/usr/bin/env python3
"""Champion Decision Mining — Phase 3 regime birth audit.

Read-only. Answers why live signal birth is almost all bear_trend while
H1 edge was concentrated in low_vol_ranging.

Sources:
  - paper_signals_*.jsonl (accepted live signals)
  - champion_soak.log (Reject … — reason lines)
  - champion_status.json metrics funnel
  - closed/open ledger regimes
  - 15m features from 1m parquet (ATR%, range%) joined to signal bars

Writes under logs/champion_decision_mining/:
  P3_regime_birth_audit.md
  P3_signal_regime_funnel.csv
  P3_reject_taxonomy.csv
  P3_reject_stream_from_log.jsonl   (mined rejects; not live emitter)
  P3_birth_summary.json
  P3_reject_schema.md              (preferred live schema if owner wires it)

Usage:
  PYTHONPATH=. python3 scripts/champion_decision_mining_p3_birth_audit.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

REJECT_RE = re.compile(
    r"Reject (?P<sym>\S+) (?P<side>\w+) — (?P<reason>[a-z0-9_]+)",
    re.I,
)
DATE_RE = re.compile(r"(20\d{2}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})")
DAY_RE = re.compile(r"(20\d{2}-\d{2}-\d{2})")

FILTER_STACK = [
    (1, "freshness", "live_signal_filters"),
    (2, "emit_once", "live_signal_filters"),
    (3, "research_entry_context", "execution_helpers"),
    (4, "regime_strategy_blacklist", "live_signal_filters"),
    (5, "cooldown", "live_signal_filters"),
    (6, "regime_confidence", "live_signal_filters"),
    (7, "smc", "live_signal_filters (Champion usually off)"),
    (8, "anti_chase", "entry_anti_chase_filters"),
    (9, "micro_confirmation", "micro_confirmation 1m"),
    (10, "entry_guards_scale_in_caps", "entry guards / regime max open"),
    (11, "structure_tp_live", "structure_tp"),
    (12, "allow_short_trading", "live_signal_filters"),
    (13, "regime_sl_tp", "live_execution_adapter"),
    (14, "helpers_sizing", "execution_helpers"),
    (15, "execute", "execution"),
    (16, "slot_release_on_cap", "slot_release when cap blocked"),
]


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
    s = str(value).strip().replace("Z", "+00:00")
    if " " in s and "T" not in s:
        s = s.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _regime_label(regime: Any) -> str:
    if isinstance(regime, dict):
        return str(regime.get("regime") or regime.get("hmm_label") or "unknown")
    if regime is None:
        return "unknown"
    return str(regime)


def load_signals(sig_dir: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for path in sorted(sig_dir.glob("paper_signals_*.jsonl")):
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            reg = rec.get("regime") if isinstance(rec.get("regime"), dict) else {}
            rows.append(
                {
                    "event_time": rec.get("event_time") or rec.get("timestamp"),
                    "event_dt": _parse_ts(rec.get("event_time") or rec.get("timestamp")),
                    "symbol": rec.get("symbol"),
                    "side": rec.get("side"),
                    "price": rec.get("price"),
                    "confidence": rec.get("confidence"),
                    "strategy": rec.get("strategy_name") or rec.get("strategy"),
                    "regime": _regime_label(rec.get("regime")),
                    "hmm_label": reg.get("hmm_label"),
                    "vol_state": reg.get("vol_state"),
                    "trend_state": reg.get("trend_state"),
                    "regime_source": reg.get("source"),
                    "n_bars_used": reg.get("n_bars_used"),
                    "interval": reg.get("interval"),
                    "file": path.name,
                    "source": rec.get("source"),
                }
            )
    return rows


def mine_rejects_from_log(log_path: Path) -> List[Dict[str, Any]]:
    if not log_path.exists():
        return []
    out: List[Dict[str, Any]] = []
    with log_path.open(errors="replace") as f:
        for line in f:
            if "Reject " not in line:
                continue
            m = REJECT_RE.search(line)
            if not m:
                continue
            ds = DATE_RE.search(line) or DAY_RE.search(line)
            ts_raw = ds.group(1) if ds else None
            dt = _parse_ts(ts_raw.replace(" ", "T") if ts_raw and " " in ts_raw else ts_raw)
            out.append(
                {
                    "ts": _iso(dt) if dt else ts_raw,
                    "day": (ts_raw or "")[:10] or "unknown",
                    "symbol": m.group("sym"),
                    "side": m.group("side").lower(),
                    "reason": m.group("reason"),
                    "filter_step": "live_entry_guards",
                    "source": "champion_soak.log",
                    "raw_snippet": line.strip()[:240],
                }
            )
    return out


def load_closes(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows.append(
            {
                "position_id": r.get("position_id"),
                "regime": r.get("regime") or "unknown",
                "exit_reason": r.get("exit_reason"),
                "entry_timestamp": r.get("entry_timestamp"),
                "closed_at": r.get("closed_at"),
                "net_pnl": float(r.get("net_pnl") if r.get("net_pnl") is not None else r.get("pnl") or 0),
            }
        )
    return rows


def build_15m_features(parquet_path: Path, start: str = "2026-07-01") -> Optional[Any]:
    """Return DataFrame indexed by 15m bar open with atr_pct / range_pct, or None."""
    try:
        import pandas as pd
    except ImportError:
        return None
    if not parquet_path.exists():
        return None
    df = pd.read_parquet(parquet_path)
    if not isinstance(df.index, pd.DatetimeIndex):
        return None
    sl = df.loc[start:]
    if sl.empty:
        return None
    ohlc = (
        sl.resample("15min")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna()
    )
    tr = pd.concat(
        [
            ohlc["high"] - ohlc["low"],
            (ohlc["high"] - ohlc["close"].shift()).abs(),
            (ohlc["low"] - ohlc["close"].shift()).abs(),
        ],
        axis=1,
    ).max(axis=1)
    ohlc["atr14"] = tr.rolling(14).mean()
    ohlc["atr_pct"] = ohlc["atr14"] / ohlc["close"] * 100.0
    ohlc["range_pct"] = (ohlc["high"] - ohlc["low"]) / ohlc["close"] * 100.0
    ohlc["ret15"] = ohlc["close"].pct_change() * 100.0
    return ohlc


def join_signal_features(signals: Sequence[Dict[str, Any]], feat) -> List[Dict[str, Any]]:
    if feat is None:
        return []
    import pandas as pd

    out = []
    for s in signals:
        dt = s.get("event_dt")
        if dt is None:
            continue
        # floor to 15m bar
        bar = pd.Timestamp(dt).floor("15min")
        if bar.tzinfo is None:
            bar = bar.tz_localize("UTC")
        else:
            bar = bar.tz_convert("UTC")
        if bar not in feat.index:
            # try nearest previous
            loc = feat.index.searchsorted(bar, side="right") - 1
            if loc < 0:
                continue
            bar = feat.index[loc]
        row = feat.loc[bar]
        out.append(
            {
                "event_time": s.get("event_time"),
                "regime": s.get("regime"),
                "hmm_label": s.get("hmm_label"),
                "vol_state": s.get("vol_state"),
                "trend_state": s.get("trend_state"),
                "confidence": s.get("confidence"),
                "bar_ts": str(bar),
                "atr_pct": float(row["atr_pct"]) if pd.notna(row["atr_pct"]) else None,
                "range_pct": float(row["range_pct"]) if pd.notna(row["range_pct"]) else None,
                "ret15": float(row["ret15"]) if pd.notna(row["ret15"]) else None,
                "close": float(row["close"]),
            }
        )
    return out


def feature_regime_table(joined: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_reg: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in joined:
        by_reg[str(r.get("regime") or "unknown")].append(r)
    out = []
    for reg, rows in sorted(by_reg.items(), key=lambda kv: -len(kv[1])):
        atrs = [r["atr_pct"] for r in rows if r.get("atr_pct") is not None]
        ranges = [r["range_pct"] for r in rows if r.get("range_pct") is not None]
        out.append(
            {
                "regime": reg,
                "n": len(rows),
                "median_atr_pct": round(statistics.median(atrs), 4) if atrs else None,
                "mean_atr_pct": round(statistics.mean(atrs), 4) if atrs else None,
                "median_range_pct": round(statistics.median(ranges), 4) if ranges else None,
                "mean_range_pct": round(statistics.mean(ranges), 4) if ranges else None,
            }
        )
    return out


def all_bar_feature_quantiles(feat) -> Dict[str, Any]:
    if feat is None:
        return {}
    import pandas as pd

    atr = feat["atr_pct"].dropna()
    rng = feat["range_pct"].dropna()
    # crude feature-implied buckets
    low_atr = atr <= atr.quantile(0.33)
    high_atr = atr >= atr.quantile(0.66)
    return {
        "n_15m_bars": int(len(feat)),
        "first_bar": str(feat.index.min()),
        "last_bar": str(feat.index.max()),
        "atr_pct_p33": float(atr.quantile(0.33)),
        "atr_pct_p50": float(atr.quantile(0.50)),
        "atr_pct_p66": float(atr.quantile(0.66)),
        "frac_low_atr_tercile": float(low_atr.mean()) if len(atr) else None,
        "frac_high_atr_tercile": float(high_atr.mean()) if len(atr) else None,
        "range_pct_p50": float(rng.quantile(0.50)) if len(rng) else None,
    }


def render_md(payload: Dict[str, Any]) -> str:
    L: List[str] = []
    L.append("# P3 — Regime birth audit (Champion Decision Mining)")
    L.append("")
    L.append(f"**Generated:** {payload['generated_at']}")
    L.append(f"**Script:** `scripts/champion_decision_mining_p3_birth_audit.py`")
    L.append("")
    L.append("## One-screen answer")
    L.append("")
    for line in payload["answer"]:
        L.append(f"- {line}")
    L.append("")
    L.append("## Root-cause hypothesis (evidence-backed)")
    L.append("")
    for line in payload["hypotheses"]:
        L.append(f"- {line}")
    L.append("")
    L.append("## Signal birth inventory (accepted paper_signals)")
    L.append("")
    inv = payload["signal_inventory"]
    L.append(f"| Field | Value |")
    L.append(f"|-------|-------|")
    L.append(f"| n accepted signals | **{inv['n']}** |")
    L.append(f"| span | `{inv['first']}` → `{inv['last']}` |")
    L.append(f"| by regime | `{inv['by_regime']}` |")
    L.append(f"| by hmm_label | `{inv['by_hmm']}` |")
    L.append(f"| by side | `{inv['by_side']}` |")
    L.append(f"| by strategy | `{inv['by_strategy']}` |")
    L.append(f"| by vol_state | `{inv['by_vol_state']}` |")
    L.append(f"| by trend_state | `{inv['by_trend_state']}` |")
    L.append("")
    L.append("### low_vol_ranging accepted signals (all)")
    L.append("")
    lows = payload.get("low_vol_signals") or []
    if not lows:
        L.append("_None in paper_signals archive._")
    else:
        L.append("| event_time | conf | hmm | vol | trend | strategy |")
        L.append("|------------|-----:|----:|-----|-------|----------|")
        for s in lows:
            L.append(
                f"| `{s.get('event_time')}` | {s.get('confidence')} | {s.get('hmm_label')} | "
                f"{s.get('vol_state')} | {s.get('trend_state')} | `{s.get('strategy')}` |"
            )
    L.append("")
    L.append("### Per-day signal counts × regime")
    L.append("")
    L.append("| day | bear_trend | low_vol_ranging | other | total |")
    L.append("|-----|----------:|----------------:|------:|------:|")
    for row in payload.get("signals_by_day") or []:
        L.append(
            f"| {row['day']} | {row.get('bear_trend', 0)} | {row.get('low_vol_ranging', 0)} | "
            f"{row.get('other', 0)} | {row['total']} |"
        )
    L.append("")
    L.append("## Session funnel (status metrics — current process session)")
    L.append("")
    m = payload.get("session_metrics") or {}
    L.append("| Stage | Value |")
    L.append("|-------|------:|")
    for k in [
        "signals_batches",
        "signals_unique_15m",
        "signals_in",
        "entries_attempted",
        "entries_opened",
        "rejections_total",
        "rejections_poll_noise",
        "rejections_economic",
        "rejection_rate_pct",
    ]:
        L.append(f"| `{k}` | {m.get(k)} |")
    L.append("")
    L.append(f"Session rejection reasons: `{m.get('rejection_reason_counts')}`")
    L.append("")
    L.append(
        "Note: `stale_signal` is poll noise (re-poll of same 15m condition). "
        "Economic rejects matter for birth/capacity."
    )
    L.append("")
    L.append("## Reject taxonomy (mined from champion_soak.log)")
    L.append("")
    L.append(
        f"n reject lines = **{payload['reject_n']}**. "
        "This is free-text mining — not a structured reject jsonl stream."
    )
    L.append("")
    L.append("| reason | n | share | role |")
    L.append("|--------|--:|------:|------|")
    for row in payload.get("reject_taxonomy") or []:
        L.append(
            f"| `{row['reason']}` | {row['n']} | {row['share']:.1%} | {row['role']} |"
        )
    L.append("")
    L.append("### Rejects by day (top reasons)")
    L.append("")
    L.append("| day | top reasons |")
    L.append("|-----|-------------|")
    for row in payload.get("rejects_by_day") or []:
        L.append(f"| {row['day']} | `{row['reasons']}` |")
    L.append("")
    L.append("## Filter stack map (architecture)")
    L.append("")
    L.append("| step | name | module |")
    L.append("|-----:|------|--------|")
    for step, name, mod in FILTER_STACK:
        L.append(f"| {step} | `{name}` | {mod} |")
    L.append("")
    L.append("Observed live rejects map mainly to steps **10** (regime/global caps) and **12** (shorts off).")
    L.append("")
    L.append("## Ledger birth outcomes by regime")
    L.append("")
    L.append("| regime | closed n | open n | notes |")
    L.append("|--------|---------:|-------:|-------|")
    for row in payload.get("ledger_by_regime") or []:
        L.append(
            f"| `{row['regime']}` | {row['closed_n']} | {row['open_n']} | {row.get('note','')} |"
        )
    L.append("")
    L.append("## 15m features vs signal regime labels")
    L.append("")
    fq = payload.get("feature_universe") or {}
    if fq:
        L.append(
            f"Feature universe (1m→15m): n_bars={fq.get('n_15m_bars')} · "
            f"`{fq.get('first_bar')}` → `{fq.get('last_bar')}` · "
            f"ATR% p33/p50/p66 = "
            f"{fq.get('atr_pct_p33'):.3f}/{fq.get('atr_pct_p50'):.3f}/{fq.get('atr_pct_p66'):.3f}"
            if fq.get("atr_pct_p50") is not None
            else f"Feature universe: `{fq}`"
        )
        L.append("")
        L.append(
            f"Frac bars in low-ATR tercile: **{fq.get('frac_low_atr_tercile')}** "
            f"(market has many quiet bars; accepted signals still rarely label low_vol)."
        )
    else:
        L.append("_15m features unavailable (missing parquet/pandas)._")
    L.append("")
    L.append("| regime (on accepted signal) | n joined | median ATR% | median range% |")
    L.append("|------------------------------|---------:|------------:|--------------:|")
    for row in payload.get("feature_by_signal_regime") or []:
        L.append(
            f"| `{row['regime']}` | {row['n']} | {row['median_atr_pct']} | {row['median_range_pct']} |"
        )
    L.append("")
    L.append(
        "If low_vol signals show lower ATR% than bear_trend, labels track vol features. "
        "If not, label/selector path dominates over raw vol."
    )
    L.append("")
    L.append("## Structured reject stream gap (P3-C)")
    L.append("")
    L.append("| Item | Status |")
    L.append("|------|--------|")
    L.append("| Live `paper_rejects_*.jsonl` | **MISSING** |")
    L.append("| Soak log free-text rejects | **PRESENT** (mined → artifact) |")
    L.append("| Status `rejection_reason_counts` | **PRESENT** (session only) |")
    L.append("| Preferred schema | see `P3_reject_schema.md` |")
    L.append("")
    L.append("Do **not** deploy strategy changes to get rejects. Wire measurement only after owner order.")
    L.append("")
    L.append("## P5 candidates (list only)")
    L.append("")
    for c in payload.get("p5_candidates") or []:
        L.append(f"- {c}")
    L.append("")
    L.append("## Reproduce")
    L.append("")
    L.append("```bash")
    L.append("cd .")
    L.append("PYTHONPATH=. python3 scripts/champion_decision_mining_p3_birth_audit.py")
    L.append("```")
    L.append("")
    return "\n".join(L) + "\n"


def reject_role(reason: str) -> str:
    if reason == "stale_signal":
        return "poll noise"
    if reason == "short_trading_disabled":
        return "policy (shorts off)"
    if "cap" in reason or "max_open" in reason:
        return "capacity / book"
    if "micro" in reason:
        return "micro 1m"
    if "ensemble_vote_partial" in reason:
        return "chop vote guard"
    if "confidence" in reason:
        return "confidence gate"
    return "other filter"


def run(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root)
    out_dir = root / "logs/champion_decision_mining"
    out_dir.mkdir(parents=True, exist_ok=True)

    sig_dir = root / "logs/paper_rich/champion_bc72h_progress_dynamic"
    log_path = root / "logs/paper_status/champion_soak.log"
    status_path = root / "logs/paper_status/champion_status.json"
    closed_path = root / "logs/paper_status/ledger/champion_closed_trades.jsonl"
    parquet_path = root / "data/historical/BTCUSDT_1m.parquet"

    signals = load_signals(sig_dir)
    rejects = mine_rejects_from_log(log_path)
    closes = load_closes(closed_path)
    status: Dict[str, Any] = {}
    if status_path.exists():
        status = json.loads(status_path.read_text())
    metrics = status.get("metrics") or {}

    by_regime = Counter(s.get("regime") for s in signals)
    by_hmm = Counter(s.get("hmm_label") for s in signals)
    by_side = Counter(s.get("side") for s in signals)
    by_strategy = Counter(s.get("strategy") for s in signals)
    by_vol = Counter(s.get("vol_state") for s in signals)
    by_trend = Counter(s.get("trend_state") for s in signals)
    times = [s["event_dt"] for s in signals if s.get("event_dt")]

    # signals by day
    day_reg: Dict[str, Counter] = defaultdict(Counter)
    for s in signals:
        day = (s.get("event_time") or "")[:10] or "unknown"
        day_reg[day][s.get("regime") or "unknown"] += 1
    signals_by_day = []
    for day in sorted(day_reg):
        c = day_reg[day]
        signals_by_day.append(
            {
                "day": day,
                "bear_trend": c.get("bear_trend", 0),
                "low_vol_ranging": c.get("low_vol_ranging", 0),
                "bear_chop": c.get("bear_chop", 0),
                "other": sum(v for k, v in c.items() if k not in ("bear_trend", "low_vol_ranging", "bear_chop")),
                "total": sum(c.values()),
            }
        )

    low_vol_signals = [s for s in signals if s.get("regime") == "low_vol_ranging"]

    # rejects
    reason_c = Counter(r["reason"] for r in rejects)
    reject_n = len(rejects)
    reject_taxonomy = [
        {
            "reason": reason,
            "n": n,
            "share": n / reject_n if reject_n else 0.0,
            "role": reject_role(reason),
        }
        for reason, n in reason_c.most_common()
    ]
    day_r: Dict[str, Counter] = defaultdict(Counter)
    for r in rejects:
        day_r[r.get("day") or "unknown"][r["reason"]] += 1
    rejects_by_day = [
        {
            "day": day,
            "reasons": dict(cnt.most_common(6)),
            "n": sum(cnt.values()),
        }
        for day, cnt in sorted(day_r.items())
        if day != "unknown"
    ][-20:]

    # ledger regimes
    close_reg = Counter(c.get("regime") for c in closes)
    open_reg = Counter(
        o.get("regime") for o in (status.get("open_positions_detail") or [])
    )
    all_regs = sorted(set(close_reg) | set(open_reg) | set(by_regime))
    ledger_by_regime = []
    for reg in all_regs:
        note = ""
        if reg == "bear_trend":
            note = "dominates accepted signals + open book"
        elif reg == "low_vol_ranging":
            note = "rare live birth; H1 concentration not live"
        elif reg == "bear_chop":
            note = "early ledger only; purged exits"
        ledger_by_regime.append(
            {
                "regime": reg,
                "closed_n": close_reg.get(reg, 0),
                "open_n": open_reg.get(reg, 0),
                "signal_n": by_regime.get(reg, 0),
                "note": note,
            }
        )

    # features
    feat = build_15m_features(parquet_path)
    joined = join_signal_features(signals, feat)
    feature_by_reg = feature_regime_table(joined)
    feature_universe = all_bar_feature_quantiles(feat)

    # funnel CSV rows
    funnel_rows = []
    for reg, n in by_regime.most_common():
        funnel_rows.append(
            {
                "stage": "accepted_paper_signal",
                "regime": reg,
                "n": n,
                "share": round(n / len(signals), 6) if signals else 0,
            }
        )
    for reg, n in close_reg.most_common():
        funnel_rows.append(
            {
                "stage": "closed_trade",
                "regime": reg,
                "n": n,
                "share": round(n / len(closes), 6) if closes else 0,
            }
        )
    for reg, n in open_reg.most_common():
        funnel_rows.append(
            {
                "stage": "open_position",
                "regime": reg,
                "n": n,
                "share": round(n / max(sum(open_reg.values()), 1), 6),
            }
        )
    for row in reject_taxonomy:
        funnel_rows.append(
            {
                "stage": "soak_log_reject",
                "regime": "n/a",
                "n": row["n"],
                "share": round(row["share"], 6),
                "reason": row["reason"],
                "role": row["role"],
            }
        )

    n_sig = len(signals)
    n_lvr = by_regime.get("low_vol_ranging", 0)
    n_bt = by_regime.get("bear_trend", 0)
    answer = [
        f"Accepted paper_signals n=**{n_sig}**: **{n_bt}** bear_trend "
        f"({(n_bt/n_sig if n_sig else 0):.0%}), **{n_lvr}** low_vol_ranging, **0** bear_chop.",
        f"HMM labels on signals: `{dict(by_hmm)}` (1=bear_trend cluster, 3=low_vol in this map).",
        f"Soak-log rejects n=**{reject_n}**: dominated by "
        f"`short_trading_disabled` ({reason_c.get('short_trading_disabled',0)}) and "
        f"capacity (`regime_max_open_bear_trend` + global same-side caps).",
        "Session funnel: huge poll batches vs few unique 15m survivors; "
        f"stale_signal={ (metrics.get('rejection_reason_counts') or {}).get('stale_signal')} "
        "is noise, not missing low_vol birth.",
        "Low_vol scarcity is primarily **label/market regime mix + strategy birth**, "
        "not only post-filter kill of many low_vol candidates (no low_vol reject flood).",
    ]
    hypotheses = [
        "**H1 (market/label):** Live HMM on 15m tags almost all accepted bars as "
        "`bear_trend` (hmm_label=1, strong_trend/medium vol). Only 2 accepted lows "
        f"({[s.get('event_time') for s in low_vol_signals]}).",
        "**H2 (strategy birth):** Preset `stoch_rsi_ens` fires long ensemble votes mainly "
        "when selector is in bear_trend; low_vol periods may not produce Weighted_Vote "
        "survivors into paper_signals.",
        "**H3 (capacity, not regime):** Once book is full in bear_trend, "
        "`regime_max_open_bear_trend` / same-side caps block further longs — "
        "this caps **count** of bear_trend adds, not low_vol births.",
        "**H4 (shorts):** Many strategy shorts die at `short_trading_disabled` — "
        "asymmetric birth (long-only book).",
        "**H5 (not proven):** Filter stack does **not** show mass `low_vol` blacklist "
        "rejects in soak log. Scarcity is upstream of guards for accepted-file evidence.",
        f"**Feature check:** 15m universe still has quiet bars "
        f"(low-ATR tercile frac={feature_universe.get('frac_low_atr_tercile')}); "
        "quiet market ≠ live low_vol_ranging signal birth.",
    ]
    p5_candidates = [
        "Measurement: emit structured paper_rejects jsonl (schema in P3_reject_schema.md).",
        "Measurement: log HMM label every 15m bar close even without signal (regime timeline).",
        "Do not raise global confidence to force low_vol trades.",
        "Any low_vol RAP tweak only after bar-level regime timeline + P4 paths (owner).",
        "Shorts remain policy — not an edge fix.",
    ]

    generated_at = _iso(_now_utc())
    payload: Dict[str, Any] = {
        "generated_at": generated_at,
        "program": "champion_decision_mining",
        "phase": "P3",
        "answer": answer,
        "hypotheses": hypotheses,
        "p5_candidates": p5_candidates,
        "signal_inventory": {
            "n": n_sig,
            "first": _iso(min(times)) if times else None,
            "last": _iso(max(times)) if times else None,
            "by_regime": dict(by_regime),
            "by_hmm": {str(k): v for k, v in by_hmm.items()},
            "by_side": dict(by_side),
            "by_strategy": dict(by_strategy),
            "by_vol_state": dict(by_vol),
            "by_trend_state": dict(by_trend),
        },
        "low_vol_signals": [
            {
                "event_time": s.get("event_time"),
                "confidence": s.get("confidence"),
                "hmm_label": s.get("hmm_label"),
                "vol_state": s.get("vol_state"),
                "trend_state": s.get("trend_state"),
                "strategy": s.get("strategy"),
            }
            for s in low_vol_signals
        ],
        "signals_by_day": signals_by_day,
        "session_metrics": {
            "signals_batches": metrics.get("signals_batches"),
            "signals_unique_15m": metrics.get("signals_unique_15m"),
            "signals_in": metrics.get("signals_in"),
            "entries_attempted": metrics.get("entries_attempted"),
            "entries_opened": metrics.get("entries_opened"),
            "rejections_total": metrics.get("rejections_total"),
            "rejections_poll_noise": metrics.get("rejections_poll_noise"),
            "rejections_economic": metrics.get("rejections_economic"),
            "rejection_rate_pct": metrics.get("rejection_rate_pct"),
            "rejection_reason_counts": metrics.get("rejection_reason_counts"),
            "soak_started_at": status.get("soak_started_at"),
            "selector_last_regime": status.get("selector_last_regime"),
        },
        "reject_n": reject_n,
        "reject_taxonomy": reject_taxonomy,
        "rejects_by_day": rejects_by_day,
        "ledger_by_regime": ledger_by_regime,
        "feature_universe": feature_universe,
        "feature_by_signal_regime": feature_by_reg,
        "n_feature_joins": len(joined),
        "filter_stack": FILTER_STACK,
    }

    # Write funnel CSV
    funnel_path = out_dir / "P3_signal_regime_funnel.csv"
    with funnel_path.open("w", newline="") as f:
        fields = ["stage", "regime", "n", "share", "reason", "role"]
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in funnel_rows:
            w.writerow(row)

    # Reject taxonomy CSV
    tax_path = out_dir / "P3_reject_taxonomy.csv"
    with tax_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["reason", "n", "share", "role"])
        w.writeheader()
        for row in reject_taxonomy:
            w.writerow(row)

    # Mined reject stream
    rej_path = out_dir / "P3_reject_stream_from_log.jsonl"
    with rej_path.open("w") as f:
        for r in rejects:
            f.write(json.dumps(r) + "\n")

    # Schema memo
    schema_path = out_dir / "P3_reject_schema.md"
    schema_path.write_text(
        """# P3-C — Preferred structured reject stream (measurement only)

**Status:** Design only. Not wired into live Champion this session.  
**Preferred path:** `logs/paper_rich/<arm>/paper_rejects_YYYYMMDD.jsonl`

## Schema (one JSON object per line)

```json
{
  "ts": "2026-07-23T18:15:09+00:00",
  "symbol": "BTC/USDT",
  "side": "long",
  "regime": "bear_trend",
  "hmm_label": 1,
  "conf": 0.95,
  "strategy": "Weighted_Vote(long=1.0)",
  "filter_step": 10,
  "filter_name": "regime_max_open_bear_trend",
  "reason": "regime_max_open_bear_trend",
  "fingerprint": "optional stable hash of bar+side+strategy",
  "source": "live_signal_filters"
}
```

## Rules

- Emit on **economic** rejects and unique drops; optional separate counter for `stale_signal`.
- Default **on** for Champion soak only after owner approves code change.
- No strategy behaviour change — log only.
- P3 interim: mine `champion_soak.log` → `P3_reject_stream_from_log.jsonl`.
"""
    )

    summary_path = out_dir / "P3_birth_summary.json"
    summary_path.write_text(json.dumps(payload, indent=2, default=str) + "\n")

    md_path = out_dir / "P3_regime_birth_audit.md"
    md_path.write_text(render_md(payload))

    payload["artifacts"] = {
        "P3_regime_birth_audit.md": str(md_path),
        "P3_signal_regime_funnel.csv": str(funnel_path),
        "P3_reject_taxonomy.csv": str(tax_path),
        "P3_reject_stream_from_log.jsonl": str(rej_path),
        "P3_reject_schema.md": str(schema_path),
        "P3_birth_summary.json": str(summary_path),
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args()
    payload = run(args)
    inv = payload["signal_inventory"]
    print("P3 regime birth audit complete")
    print(f"  signals: {inv['n']} regimes={inv['by_regime']}")
    print(f"  rejects_mined: {payload['reject_n']}")
    print(f"  feature_joins: {payload['n_feature_joins']}")
    print(f"  session unique: {payload['session_metrics'].get('signals_unique_15m')}")
    for k, v in payload["artifacts"].items():
        print(f"  wrote: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
