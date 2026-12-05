"""
Startup reconciliation between execution open ledger and soak persistence.

Paper/dry-run: advisory only (no halts). Live non-dry-run may halt on mismatch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ReconcileReport:
    execution_open: int = 0
    ledger_open: int = 0
    alerts: List[str] = field(default_factory=list)
    halts: List[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [
            f"execution_open={self.execution_open}",
            f"ledger_open={self.ledger_open}",
        ]
        if self.alerts:
            parts.append(f"alerts={len(self.alerts)}")
        if self.halts:
            parts.append(f"halts={len(self.halts)}")
        return "startup reconcile: " + ", ".join(parts)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "execution_open": self.execution_open,
            "ledger_open": self.ledger_open,
            "alerts": list(self.alerts),
            "halts": list(self.halts),
        }


async def startup_reconcile(
    connector: Any,
    open_ledger: Any,
    *,
    execution_opens: Optional[List] = None,
    dry_run: bool = True,
) -> ReconcileReport:
    """
    Compare execution in-memory opens vs append-only open ledger at startup.

    connector is accepted for API compatibility with TradeEngine; not used in paper.
    """
    _ = connector
    report = ReconcileReport()
    exec_opens = list(execution_opens or [])
    report.execution_open = len(exec_opens)
    report.ledger_open = int(getattr(open_ledger, "open_count", 0) or 0) if open_ledger else 0

    if report.execution_open != report.ledger_open:
        msg = (
            f"open ledger mirror drift "
            f"(execution={report.execution_open} ledger={report.ledger_open})"
        )
        report.alerts.append(msg)
        if not dry_run:
            report.halts.append(f"HALT: {msg}")

    exec_ids = {
        str(entry.get("id") or entry.get("position_id") or "")
        for entry in exec_opens
    }
    exec_ids.discard("")
    if open_ledger is not None and hasattr(open_ledger, "_iter_open_records"):
        ledger_ids = {
            str(rec.get("position_id") or "")
            for rec in open_ledger._iter_open_records()
        }
        ledger_ids.discard("")
        orphan_exec = exec_ids - ledger_ids
        orphan_ledger = ledger_ids - exec_ids
        if orphan_exec:
            report.alerts.append(f"execution-only opens: {sorted(orphan_exec)}")
        if orphan_ledger:
            report.alerts.append(f"ledger-only opens: {sorted(orphan_ledger)}")
        if (orphan_exec or orphan_ledger) and not dry_run:
            report.halts.append("HALT: execution/ledger position_id mismatch")

    return report