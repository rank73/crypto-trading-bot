#!/usr/bin/env python3
"""Champion Decision Mining — Phase 4 path labels on live ledger.

Builds an entry table from Champion closed trades (+ open book), runs
scripts/label_forward_path_micro.py logic, and writes KPI memo.

Canonical edge exits only for edge KPI claims:
  take_profit, stop_loss, max_hold

Usage:
  PYTHONPATH=. python3 scripts/champion_decision_mining_p4_path_labels.py
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.label_forward_path_micro import (  # noqa: E402
    load_ohlcv,
    label_entries,
    summarize,
    CANONICAL_REGIMES,
)

CANONICAL_EXITS = frozenset({"take_profit", "stop_loss", "max_hold"})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_entries_from_ledger(root: Path) -> pd.DataFrame:
    closed_path = root / "logs/paper_status/ledger/champion_closed_trades.jsonl"
    status_path = root / "logs/paper_status/champion_status.json"
    rows: List[Dict[str, Any]] = []

    if closed_path.exists():
        for i, line in enumerate(closed_path.read_text().splitlines()):
            if not line.strip():
                continue
            t = json.loads(line)
            rows.append(
                {
                    "trade_number": t.get("_seq", i + 1),
                    "position_id": t.get("position_id"),
                    "side": t.get("side") or "long",
                    "entry_time": t.get("entry_timestamp") or t.get("entry_time"),
                    "exit_time": t.get("exit_timestamp") or t.get("closed_at"),
                    "entry_price": t.get("entry_price"),
                    "exit_price": t.get("exit_price"),
                    "quantity": t.get("size"),
                    "pnl": t.get("net_pnl", t.get("pnl")),
                    "net_pnl": t.get("net_pnl", t.get("pnl")),
                    "exit_reason": t.get("exit_reason"),
                    "exit_class": (
                        "canonical"
                        if str(t.get("exit_reason") or "") in CANONICAL_EXITS
                        else "non_canonical"
                    ),
                    "regime": t.get("regime") or "unknown",
                    "strategy": t.get("strategy") or "unknown",
                    "signal_confidence": t.get("confidence"),
                    "hold_hours": t.get("hold_hours"),
                    "return_pct": t.get("return_pct"),
                    "book_state": "closed",
                }
            )

    if status_path.exists():
        st = json.loads(status_path.read_text())
        for o in st.get("open_positions_detail") or []:
            rows.append(
                {
                    "trade_number": f"open:{o.get('position_id')}",
                    "position_id": o.get("position_id"),
                    "side": o.get("side") or "long",
                    "entry_time": o.get("entry_timestamp"),
                    "exit_time": None,
                    "entry_price": o.get("entry_price"),
                    "exit_price": None,
                    "quantity": o.get("size"),
                    "pnl": o.get("unrealized_pnl"),
                    "net_pnl": o.get("unrealized_pnl"),
                    "exit_reason": "still_open",
                    "exit_class": "open",
                    "regime": o.get("regime") or "unknown",
                    "strategy": o.get("strategy") or "unknown",
                    "signal_confidence": o.get("confidence"),
                    "hold_hours": o.get("age_hours"),
                    "return_pct": None,
                    "book_state": "open",
                }
            )

    return pd.DataFrame(rows)


def kpi_slice(df: pd.DataFrame, label: str) -> Dict[str, Any]:
    if df is None or len(df) == 0:
        return {"label": label, "n": 0}
    ok = df[df.get("path_ok", False) == True] if "path_ok" in df.columns else df  # noqa: E712
    n = len(df)
    n_ok = int(ok["path_ok"].sum()) if "path_ok" in df.columns else len(ok)

    def rate(col: str) -> Optional[float]:
        if col not in ok.columns or n_ok == 0:
            return None
        return round(100.0 * float(ok[col].fillna(False).astype(bool).mean()), 1)

    med_be = None
    if "time_to_BE_min" in ok.columns and ok["time_to_BE_min"].notna().any():
        med_be = float(ok["time_to_BE_min"].median())

    med_mfe_60 = None
    if "MFE_60m" in ok.columns and ok["MFE_60m"].notna().any():
        med_mfe_60 = float(ok["MFE_60m"].median())
    med_mfe_1d = None
    if "MFE_1d" in ok.columns and ok["MFE_1d"].notna().any():
        med_mfe_1d = float(ok["MFE_1d"].median())
    med_mae_60 = None
    if "MAE_60m" in ok.columns and ok["MAE_60m"].notna().any():
        med_mae_60 = float(ok["MAE_60m"].median())

    by_reg: Dict[str, Any] = {}
    if "regime" in ok.columns and len(ok):
        for r, g in ok.groupby("regime"):
            by_reg[str(r)] = {
                "n": int(len(g)),
                "pct_be_15m": round(100.0 * g["be_clear_15m"].mean(), 1)
                if "be_clear_15m" in g.columns
                else None,
                "pct_tech_15m": round(100.0 * g["tech_win_15m"].mean(), 1)
                if "tech_win_15m" in g.columns
                else None,
                "pct_be_60m": round(100.0 * g["be_clear_60m"].mean(), 1)
                if "be_clear_60m" in g.columns
                else None,
                "pct_tech_60m": round(100.0 * g["tech_win_60m"].mean(), 1)
                if "tech_win_60m" in g.columns
                else None,
                "pct_be_1d": round(100.0 * g["be_clear_1d"].mean(), 1)
                if "be_clear_1d" in g.columns
                else None,
                "median_time_to_BE": float(g["time_to_BE_min"].median())
                if "time_to_BE_min" in g.columns and g["time_to_BE_min"].notna().any()
                else None,
                "median_MFE_1d": float(g["MFE_1d"].median())
                if "MFE_1d" in g.columns and g["MFE_1d"].notna().any()
                else None,
            }

    return {
        "label": label,
        "n": n,
        "n_path_ok": n_ok,
        "pct_be_clear_15m": rate("be_clear_15m"),
        "pct_tech_win_15m": rate("tech_win_15m"),
        "pct_be_clear_60m": rate("be_clear_60m"),
        "pct_tech_win_60m": rate("tech_win_60m"),
        "pct_be_clear_1d": rate("be_clear_1d"),
        "pct_tech_win_1d": rate("tech_win_1d"),
        "median_time_to_BE_min": med_be,
        "median_MFE_60m": med_mfe_60,
        "median_MFE_1d": med_mfe_1d,
        "median_MAE_60m": med_mae_60,
        "by_regime": by_reg,
    }


def render_md(payload: Dict[str, Any]) -> str:
    L: List[str] = []
    L.append("# P4 — Path labels on live Champion (Decision Mining)")
    L.append("")
    L.append(f"**Generated:** {payload['generated_at']}")
    L.append(f"**Script:** `scripts/champion_decision_mining_p4_path_labels.py`")
    L.append(f"**Labeller:** `scripts/label_forward_path_micro.py`")
    L.append("")
    L.append("## One-screen answer")
    L.append("")
    for a in payload["answer"]:
        L.append(f"- {a}")
    L.append("")
    L.append("## Data coverage")
    L.append("")
    c = payload["coverage"]
    L.append("| Field | Value |")
    L.append("|-------|-------|")
    for k, v in c.items():
        L.append(f"| `{k}` | `{v}` |")
    L.append("")
    L.append("## KPI tables")
    L.append("")
    L.append("BE clear = favorable excursion ≥ 0.2% (fee band). Tech win ≥ 0.4%.")
    L.append("")
    L.append("| slice | n | path_ok | P_BE 15m | P_tech 15m | P_BE 60m | P_tech 60m | P_BE 1d | P_tech 1d | med t→BE (min) | med MFE 1d |")
    L.append("|-------|--:|--------:|---------:|-----------:|---------:|-----------:|--------:|----------:|---------------:|-----------:|")
    for key in ("all", "canonical", "non_canonical", "open"):
        s = payload["kpis"].get(key) or {"label": key, "n": 0}
        L.append(
            f"| {s.get('label', key)} | {s.get('n')} | {s.get('n_path_ok')} | "
            f"{s.get('pct_be_clear_15m')} | {s.get('pct_tech_win_15m')} | "
            f"{s.get('pct_be_clear_60m')} | {s.get('pct_tech_win_60m')} | "
            f"{s.get('pct_be_clear_1d')} | {s.get('pct_tech_win_1d')} | "
            f"{s.get('median_time_to_BE_min')} | {s.get('median_MFE_1d')} |"
        )
    L.append("")
    L.append("### Canonical only — by regime")
    L.append("")
    can = payload["kpis"].get("canonical") or {}
    by_reg = can.get("by_regime") or {}
    if not by_reg:
        L.append("_No path_ok canonical rows (or none labelled)._")
    else:
        L.append("| regime | n | P_BE 15m | P_tech 15m | P_BE 60m | P_BE 1d | med t→BE | med MFE 1d |")
        L.append("|--------|--:|---------:|-----------:|---------:|--------:|---------:|-----------:|")
        for reg, g in by_reg.items():
            L.append(
                f"| `{reg}` | {g.get('n')} | {g.get('pct_be_15m')} | {g.get('pct_tech_15m')} | "
                f"{g.get('pct_be_60m')} | {g.get('pct_be_1d')} | {g.get('median_time_to_BE')} | "
                f"{g.get('median_MFE_1d')} |"
            )
    L.append("")
    L.append("### All path_ok — by exit_class × regime")
    L.append("")
    L.append("| exit_class | regime | n | P_BE 60m | P_tech 60m | P_BE 1d | med MFE 1d |")
    L.append("|------------|--------|--:|---------:|-----------:|--------:|-----------:|")
    for row in payload.get("cross_tabs") or []:
        L.append(
            f"| {row['exit_class']} | `{row['regime']}` | {row['n']} | "
            f"{row.get('pct_be_60m')} | {row.get('pct_tech_60m')} | "
            f"{row.get('pct_be_1d')} | {row.get('median_MFE_1d')} |"
        )
    L.append("")
    L.append("## Multi-day hold statement")
    L.append("")
    for line in payload.get("hold_statement") or []:
        L.append(f"- {line}")
    L.append("")
    L.append("## Limits")
    L.append("")
    for line in payload.get("limits") or []:
        L.append(f"- {line}")
    L.append("")
    L.append("## Reproduce")
    L.append("")
    L.append("```bash")
    L.append("cd .")
    L.append("PYTHONPATH=. python3 scripts/champion_decision_mining_p4_path_labels.py")
    L.append("```")
    L.append("")
    return "\n".join(L) + "\n"


def run(args: argparse.Namespace) -> Dict[str, Any]:
    root = Path(args.root)
    out_dir = root / "logs/champion_decision_mining"
    labelled_dir = out_dir / "labelled"
    labelled_dir.mkdir(parents=True, exist_ok=True)

    entries = build_entries_from_ledger(root)
    entries_path = labelled_dir / "champion_entries_from_ledger.csv"
    entries.to_csv(entries_path, index=False)

    ohlcv_path = Path(args.ohlcv) if args.ohlcv else root / "data/historical/BTCUSDT_1m.parquet"
    ohlcv = load_ohlcv(ohlcv_path)

    labelled = label_entries(
        entries,
        ohlcv,
        source_tag="champion_soak_ledger",
        horizon_min=args.horizon_min,
    )

    # Preserve exit_class if labeller dropped extras — re-merge
    if "exit_class" not in labelled.columns and "exit_class" in entries.columns:
        # align on position_id + entry_time if possible
        labelled = labelled.copy()
        labelled["exit_class"] = entries["exit_class"].values[: len(labelled)]
        if "book_state" in entries.columns:
            labelled["book_state"] = entries["book_state"].values[: len(labelled)]
        if "position_id" in entries.columns and "position_id" not in labelled.columns:
            labelled["position_id"] = entries["position_id"].values[: len(labelled)]
    elif "exit_class" not in labelled.columns and "exit_reason" in labelled.columns:
        labelled["exit_class"] = labelled["exit_reason"].map(
            lambda r: "canonical"
            if str(r) in CANONICAL_EXITS
            else ("open" if str(r) == "still_open" else "non_canonical")
        )

    # Arrow-safe dtypes
    labelled = labelled.copy()
    if "trade_number" in labelled.columns:
        labelled["trade_number"] = labelled["trade_number"].astype(str)
    for col in labelled.columns:
        if labelled[col].dtype == object:
            # leave strings; convert all-null weirdness later if needed
            pass

    parquet_path = labelled_dir / "champion_forward_path.parquet"
    csv_path = labelled_dir / "champion_forward_path.csv"
    try:
        labelled.to_parquet(parquet_path, index=False)
    except Exception as e:
        # Fallback: write CSV only if parquet fails
        print(f"parquet write failed ({e}); CSV only", file=sys.stderr)
        parquet_path = csv_path  # type: ignore
    labelled.to_csv(csv_path, index=False)

    # KPIs
    kpis = {
        "all": kpi_slice(labelled, "all"),
        "canonical": kpi_slice(
            labelled[labelled["exit_class"] == "canonical"]
            if "exit_class" in labelled.columns
            else labelled.iloc[0:0],
            "canonical",
        ),
        "non_canonical": kpi_slice(
            labelled[labelled["exit_class"] == "non_canonical"]
            if "exit_class" in labelled.columns
            else labelled.iloc[0:0],
            "non_canonical",
        ),
        "open": kpi_slice(
            labelled[labelled["exit_class"] == "open"]
            if "exit_class" in labelled.columns
            else labelled.iloc[0:0],
            "open",
        ),
    }

    # cross tab
    cross = []
    if "exit_class" in labelled.columns and "regime" in labelled.columns:
        ok = labelled[labelled["path_ok"] == True]  # noqa: E712
        for (ec, reg), g in ok.groupby(["exit_class", "regime"]):
            cross.append(
                {
                    "exit_class": ec,
                    "regime": reg,
                    "n": int(len(g)),
                    "pct_be_60m": round(100.0 * g["be_clear_60m"].mean(), 1)
                    if "be_clear_60m" in g
                    else None,
                    "pct_tech_60m": round(100.0 * g["tech_win_60m"].mean(), 1)
                    if "tech_win_60m" in g
                    else None,
                    "pct_be_1d": round(100.0 * g["be_clear_1d"].mean(), 1)
                    if "be_clear_1d" in g
                    else None,
                    "median_MFE_1d": float(g["MFE_1d"].median())
                    if "MFE_1d" in g and g["MFE_1d"].notna().any()
                    else None,
                }
            )

    path_ok = labelled[labelled["path_ok"] == True] if "path_ok" in labelled.columns else labelled  # noqa: E712
    n_entries = len(labelled)
    n_ok = int(path_ok["path_ok"].sum()) if "path_ok" in labelled.columns else len(path_ok)
    n_can = int((labelled["exit_class"] == "canonical").sum()) if "exit_class" in labelled.columns else 0
    n_can_ok = (
        int(((labelled["exit_class"] == "canonical") & (labelled["path_ok"] == True)).sum())  # noqa: E712
        if "exit_class" in labelled.columns and "path_ok" in labelled.columns
        else 0
    )

    can_kpi = kpis["canonical"]
    answer = [
        f"Labelled **{n_entries}** ledger rows (closed + open); path_ok **{n_ok}** "
        f"(OHLCV ends `{ohlcv.index.max()}`).",
        f"Canonical exits: **{n_can}** rows, path_ok **{n_can_ok}**. "
        f"Edge KPIs use this slice only.",
        f"Canonical P_BE @15m/60m/1d = "
        f"{can_kpi.get('pct_be_clear_15m')}/"
        f"{can_kpi.get('pct_be_clear_60m')}/"
        f"{can_kpi.get('pct_be_clear_1d')} "
        f"(n_path_ok={can_kpi.get('n_path_ok')}).",
        f"Canonical med t→BE = {can_kpi.get('median_time_to_BE_min')} min; "
        f"med MFE_1d = {can_kpi.get('median_MFE_1d')}.",
    ]

    hold_statement = []
    med_be = can_kpi.get("median_time_to_BE_min")
    p_be_15 = can_kpi.get("pct_be_clear_15m")
    p_be_1d = can_kpi.get("pct_be_clear_1d")
    if n_can_ok == 0:
        hold_statement.append(
            "No path_ok canonical rows — cannot test multi-day hold thesis on edge exits."
        )
    else:
        if p_be_15 is not None and p_be_1d is not None and p_be_1d > p_be_15 + 10:
            hold_statement.append(
                f"BE clearance rises from {p_be_15}% @15m to {p_be_1d}% @1d on canonical "
                "path_ok — longer hold improves BE hit rate on this tiny sample."
            )
        elif p_be_15 is not None and p_be_1d is not None:
            hold_statement.append(
                f"BE clearance 15m={p_be_15}% vs 1d={p_be_1d}% on canonical path_ok "
                f"(n={n_can_ok}). Compare with care — sample is tiny."
            )
        if med_be is not None:
            if med_be >= 240:
                hold_statement.append(
                    f"Median time-to-BE **{med_be:.0f} min** (≥4h) supports multi-hour hold needs."
                )
            elif med_be >= 60:
                hold_statement.append(
                    f"Median time-to-BE **{med_be:.0f} min** — hours, not minutes."
                )
            else:
                hold_statement.append(
                    f"Median time-to-BE **{med_be:.0f} min** — BE often arrives inside first hour "
                    "when it arrives (still n small)."
                )
        hold_statement.append(
            "Do not generalize beyond n; non-canonical paths are ops contamination."
        )

    limits = [
        f"1m OHLCV span `{ohlcv.index.min()}` → `{ohlcv.index.max()}`. "
        "Entries after last bar have path_ok=false or truncated horizon.",
        "Canonical n is 3 closed TP historically — path KPIs are **descriptive, not significant**.",
        "Open legs labelled from current status; unrealized only.",
        "No policy deploy from P4 alone.",
    ]

    coverage = {
        "n_entries": n_entries,
        "n_closed": int((entries["book_state"] == "closed").sum())
        if "book_state" in entries.columns
        else None,
        "n_open": int((entries["book_state"] == "open").sum())
        if "book_state" in entries.columns
        else None,
        "n_path_ok": n_ok,
        "n_canonical": n_can,
        "n_canonical_path_ok": n_can_ok,
        "ohlcv_path": str(ohlcv_path),
        "ohlcv_first": str(ohlcv.index.min()),
        "ohlcv_last": str(ohlcv.index.max()),
        "exit_class_counts": dict(Counter(labelled["exit_class"]))
        if "exit_class" in labelled.columns
        else {},
        "regime_counts": dict(Counter(labelled["regime"]))
        if "regime" in labelled.columns
        else {},
    }

    payload = {
        "generated_at": _now_iso(),
        "program": "champion_decision_mining",
        "phase": "P4",
        "answer": answer,
        "hold_statement": hold_statement,
        "limits": limits,
        "coverage": coverage,
        "kpis": kpis,
        "cross_tabs": cross,
        "labeller_summary_all": summarize(labelled),
    }

    summary_path = out_dir / "P4_path_summary.json"
    summary_path.write_text(json.dumps(payload, indent=2, default=str) + "\n")

    md_path = out_dir / "P4_path_labels.md"
    md_path.write_text(render_md(payload))

    # also write labeller-native summary next to parquet
    native = summarize(labelled)
    (labelled_dir / "champion_forward_path.summary.json").write_text(
        json.dumps(native, indent=2, default=str) + "\n"
    )

    payload["artifacts"] = {
        "P4_path_labels.md": str(md_path),
        "P4_path_summary.json": str(summary_path),
        "entries_csv": str(entries_path),
        "labelled_parquet": str(parquet_path),
        "labelled_csv": str(csv_path),
    }
    return payload


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--ohlcv", default=None)
    p.add_argument("--horizon-min", type=int, default=1440)
    args = p.parse_args()
    payload = run(args)
    print("P4 path labels complete")
    print(f"  coverage: {payload['coverage']}")
    print(f"  canonical KPI: {payload['kpis']['canonical']}")
    for k, v in payload["artifacts"].items():
        print(f"  wrote: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
