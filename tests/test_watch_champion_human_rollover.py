"""Unit tests for watch_champion_human daily file rollover in follow mode."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import List

import pytest

from scripts import watch_champion_human as wch


@pytest.fixture(autouse=True)
def _isolate_follow_loop(monkeypatch: pytest.MonkeyPatch):
    """Prevent follow threads from outliving the test and hitting live paths."""
    wch._FOLLOW_GENERATION += 1
    wch._FOLLOW_STOP = False
    # Never touch real paper_rich during unit tests if a path leak occurs.
    monkeypatch.setattr(wch, "_sync_legacy_root_into_champion", lambda _p: 0)
    yield
    wch._FOLLOW_STOP = True
    wch._FOLLOW_GENERATION += 1  # invalidate any still-running follow loops
    time.sleep(0.2)


def _signal_line(ts: str, *, side: str = "long") -> str:
    rec = {
        "event_time": ts,
        "side": side,
        "symbol": "BTCUSDT",
        "price": 60000.0,
        "confidence": 0.72,
        "regime": {"regime": "bear_chop"},
        "size": 0.01,
        "stop_loss": 59000.0,
        "take_profit": 61000.0,
        "strategy_name": "Weighted_Vote(long=0.3)",
    }
    return json.dumps(rec) + "\n"


def _wait_meta_endswith(meta_path: Path, suffix: str, timeout: float = 3.0) -> dict:
    deadline = time.time() + timeout
    meta: dict = {}
    while time.time() < deadline:
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            if str(meta.get("watched_file", "")).endswith(suffix):
                return meta
        time.sleep(0.05)
    return meta


def _wait_file(path: Path, timeout: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if path.exists():
            return True
        time.sleep(0.05)
    return path.exists()


def test_follow_rolls_to_new_daily_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    day1 = tmp_path / "paper_signals_20260702.jsonl"
    day2 = tmp_path / "paper_signals_20260703.jsonl"
    day1.write_text(_signal_line("2026-07-02T22:00:00+00:00"))
    day2.write_text(_signal_line("2026-07-03T00:15:00+00:00"))

    meta_path = tmp_path / "watcher.meta.json"
    monkeypatch.setattr(wch, "DEFAULT_SIGNALS_DIR", tmp_path)
    monkeypatch.setattr(wch, "WATCHER_META", meta_path)
    monkeypatch.setattr(wch, "_default_signals_path", lambda: day2)
    monkeypatch.setattr(wch, "_FOLLOW_RESOLVE_POLL_S", 0.05)
    monkeypatch.setattr(wch, "_sync_legacy_root_into_champion", lambda _p: 0)

    def _run_follow():
        wch.run_file(
            day1,
            mode="signals",
            since=None,
            tail=0,
            follow=True,
            table=False,
        )

    thread = threading.Thread(target=_run_follow, daemon=True)
    thread.start()

    meta = _wait_meta_endswith(meta_path, "paper_signals_20260703.jsonl")
    assert str(meta.get("watched_file", "")).endswith("paper_signals_20260703.jsonl"), (
        f"rollover did not switch to day2; "
        f"meta={meta_path.read_text() if meta_path.exists() else 'missing'}"
    )


def test_follow_touches_missing_day_file_without_hang(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Quiet-day rollover: missing day2 is touched so follow attaches (no deadlock)."""
    day1 = tmp_path / "paper_signals_20260702.jsonl"
    day2 = tmp_path / "paper_signals_20260703.jsonl"
    day1.write_text(_signal_line("2026-07-02T22:00:00+00:00"))
    assert not day2.exists()

    meta_path = tmp_path / "watcher.meta.json"
    monkeypatch.setattr(wch, "DEFAULT_SIGNALS_DIR", tmp_path)
    monkeypatch.setattr(wch, "WATCHER_META", meta_path)
    monkeypatch.setattr(wch, "_default_signals_path", lambda: day2)
    monkeypatch.setattr(wch, "_FOLLOW_RESOLVE_POLL_S", 0.05)
    monkeypatch.setattr(wch, "_sync_legacy_root_into_champion", lambda _p: 0)

    def _run_follow():
        wch.run_file(
            day1,
            mode="signals",
            since=None,
            tail=0,
            follow=True,
            table=False,
        )

    thread = threading.Thread(target=_run_follow, daemon=True)
    thread.start()

    assert _wait_file(day2, timeout=2.0), "expected missing day file to be touched for follow attach"
    meta = _wait_meta_endswith(meta_path, "paper_signals_20260703.jsonl", timeout=2.0)
    assert str(meta.get("watched_file", "")).endswith("paper_signals_20260703.jsonl"), (
        f"did not switch to day2; meta={meta}"
    )
    # Empty touch — no signal body required for attach.
    assert day2.read_text() == ""


def test_follow_emits_lines_written_during_rollover_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Lines present when the new day file appears must be drained (not seek-end lost)."""
    day1 = tmp_path / "paper_signals_20260702.jsonl"
    day2 = tmp_path / "paper_signals_20260703.jsonl"
    day1.write_text(_signal_line("2026-07-02T22:00:00+00:00", side="short"))
    assert not day2.exists()

    meta_path = tmp_path / "watcher.meta.json"
    poll_entered = threading.Event()
    release_poll = threading.Event()
    real_sleep = time.sleep
    emitted_sides: List[str] = []
    orig_format = wch.format_signal

    def _capture_format(rec: dict) -> str:
        emitted_sides.append(str(rec.get("side", "")))
        return orig_format(rec)

    def _gated_sleep(seconds: float) -> None:
        # Hold the resolve poll open until the writer seeds day2.
        if abs(float(seconds) - 0.05) < 1e-9:
            poll_entered.set()
            release_poll.wait(timeout=2.0)
            return
        real_sleep(seconds)

    monkeypatch.setattr(wch, "DEFAULT_SIGNALS_DIR", tmp_path)
    monkeypatch.setattr(wch, "WATCHER_META", meta_path)
    monkeypatch.setattr(wch, "_default_signals_path", lambda: day2)
    monkeypatch.setattr(wch, "_FOLLOW_RESOLVE_POLL_S", 0.05)
    monkeypatch.setattr(wch, "_sync_legacy_root_into_champion", lambda _p: 0)
    monkeypatch.setattr(wch, "format_signal", _capture_format)
    monkeypatch.setattr(wch.time, "sleep", _gated_sleep)

    def _run_follow():
        wch.run_file(
            day1,
            mode="signals",
            since=None,
            tail=0,
            follow=True,
            table=False,
        )

    thread = threading.Thread(target=_run_follow, daemon=True)
    thread.start()

    assert poll_entered.wait(timeout=2.0), "resolve poll did not start"
    # Write signal while watcher is waiting for day2 to appear.
    day2.write_text(_signal_line("2026-07-03T00:15:00+00:00", side="long"))
    release_poll.set()

    # Wait until meta reflects day2 and last_line_ts advanced to the new signal.
    deadline = time.time() + 2.0
    last_ts = None
    while time.time() < deadline:
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            if str(meta.get("watched_file", "")).endswith("paper_signals_20260703.jsonl"):
                last_ts = meta.get("last_line_ts")
                if last_ts and "2026-07-03" in str(last_ts):
                    break
        real_sleep(0.05)

    assert last_ts is not None and "2026-07-03" in str(last_ts), (
        f"rollover drain missed lines written during wait; "
        f"meta={meta_path.read_text() if meta_path.exists() else 'missing'}"
    )
    assert "long" in emitted_sides, f"expected day2 long signal drained; got {emitted_sides}"


def test_resolve_follow_signals_path_advances_past_missing_intermediate_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Calendar can advance while waiting; resolver must not stick on a stale date."""
    day_a = tmp_path / "paper_signals_20260703.jsonl"
    day_b = tmp_path / "paper_signals_20260704.jsonl"
    assert not day_a.exists()
    assert not day_b.exists()

    meta_path = tmp_path / "watcher.meta.json"
    # First check: stale day A (missing). After poll: calendar advanced to day B.
    dates: List[str] = ["20260703", "20260704"]
    call_i = {"n": 0}

    def _path_for_call() -> Path:
        idx = min(call_i["n"], len(dates) - 1)
        call_i["n"] += 1
        return tmp_path / f"paper_signals_{dates[idx]}.jsonl"

    monkeypatch.setattr(wch, "WATCHER_META", meta_path)
    monkeypatch.setattr(wch, "_default_signals_path", _path_for_call)
    monkeypatch.setattr(wch, "_FOLLOW_RESOLVE_POLL_S", 0.05)
    monkeypatch.setattr(wch, "_sync_legacy_root_into_champion", lambda _p: 0)

    resolved = wch._resolve_follow_signals_path(day_a)
    assert resolved == day_b
    assert day_b.exists()
    assert not day_a.exists()  # never touched stale intermediate date after advance
    meta = json.loads(meta_path.read_text())
    assert str(meta["watched_file"]).endswith("paper_signals_20260704.jsonl")


def test_initial_missing_signals_path_uses_resolve_and_touch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Follow start on a missing path re-resolves today and touches empty (no hard-wait)."""
    missing = tmp_path / "paper_signals_stale_missing.jsonl"
    today = tmp_path / "paper_signals_20260703.jsonl"
    assert not missing.exists()
    assert not today.exists()

    meta_path = tmp_path / "watcher.meta.json"
    monkeypatch.setattr(wch, "WATCHER_META", meta_path)
    monkeypatch.setattr(wch, "_default_signals_path", lambda: today)
    monkeypatch.setattr(wch, "_FOLLOW_RESOLVE_POLL_S", 0.05)
    monkeypatch.setattr(wch, "_sync_legacy_root_into_champion", lambda _p: 0)

    def _run_follow():
        wch.run_file(
            missing,
            mode="signals",
            since=None,
            tail=0,
            follow=True,
            table=False,
        )

    thread = threading.Thread(target=_run_follow, daemon=True)
    thread.start()

    assert _wait_file(today, timeout=2.0)
    meta = _wait_meta_endswith(meta_path, "paper_signals_20260703.jsonl", timeout=2.0)
    assert str(meta.get("watched_file", "")).endswith("paper_signals_20260703.jsonl"), (
        f"initial wait did not attach to today; meta={meta}"
    )
    assert today.exists()
    assert not missing.exists()


def test_default_signals_path_uses_utc_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    arm = "champion_bc72h_progress_dynamic"
    (tmp_path / "logs/paper_status").mkdir(parents=True)
    (tmp_path / "logs/paper_rich" / arm).mkdir(parents=True)
    (tmp_path / "logs/paper_status/champion_status.json").write_text(
        json.dumps({"arm": arm})
    )
    monkeypatch.setattr(wch, "ROOT", tmp_path)
    monkeypatch.setattr(wch, "_utc_date_str", lambda: "20260703")
    path = wch._default_signals_path()
    assert path.name == "paper_signals_20260703.jsonl"
    assert path.parent.name == arm
