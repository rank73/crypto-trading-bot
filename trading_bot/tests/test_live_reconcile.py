"""Startup live reconcile between execution and open ledger."""

from __future__ import annotations

import pytest

from trading_bot.live_reconcile import ReconcileReport, startup_reconcile


class _Ledger:
    def __init__(self, opens):
        self._opens = opens

    @property
    def open_count(self):
        return len(self._opens)

    def _iter_open_records(self):
        return list(self._opens)


@pytest.mark.asyncio
async def test_startup_reconcile_ok_when_aligned():
    opens = [{"id": "BTC/USDT:1", "position": {}, "trade": {}}]
    ledger = _Ledger([{"position_id": "BTC/USDT:1"}])
    report = await startup_reconcile(None, ledger, execution_opens=opens, dry_run=True)
    assert isinstance(report, ReconcileReport)
    assert report.execution_open == 1
    assert report.ledger_open == 1
    assert not report.halts
    assert "execution_open=1" in report.summary()


@pytest.mark.asyncio
async def test_startup_reconcile_alerts_on_drift_dry_run():
    report = await startup_reconcile(
        None,
        _Ledger([{"position_id": "BTC/USDT:1"}]),
        execution_opens=[],
        dry_run=True,
    )
    assert report.alerts
    assert not report.halts


@pytest.mark.asyncio
async def test_startup_reconcile_halts_when_not_dry_run():
    report = await startup_reconcile(
        None,
        _Ledger([{"position_id": "BTC/USDT:1"}]),
        execution_opens=[],
        dry_run=False,
    )
    assert report.halts