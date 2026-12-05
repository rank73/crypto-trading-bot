# Remediation complete — Champion deep audit findings

**Date:** 2026-07-20  
**Root:** `.`  
**Tests:** **90 passed** (remediation suite)  
**Deploy:** Champion soak restarted PID **118193**; open leg `:32` **preserved** (age ~29h)

---

## Fixes shipped

| Audit ID | Fix | Key files |
|----------|-----|-----------|
| **P0 entry death** | Bridge OHLCV refresh locked; fill skips → `record_rejection`; retriable `no_next_bar` unmarks emit-once for retry | `execution.py`, `harness_execution_bridge.py`, `vectorized_backtester.py`, `live_signal_filters.py` |
| **P0 purge vs max_hold** | Default restore purge age = **MAX_HOLD_HOURS** (336) when not overridden | `execution.py` |
| **P1 rejection_rate** | Economic rate excludes `stale_signal` / `missing_timestamp`; add `rejection_rate_all_pct` | `soak_metrics.py` |
| **P1 session_closed** | Ledger `0` no longer overwritten by ops `or`-chain | `soak_persistence.py`, watchdog counters |
| **P1 watchdog** | Poll inflation diagnostic only (no “restart”); rej ALERT needs unique≥5 | `paper_soak_watchdog.py` |
| **P1 conf dual floor** | Engine `min_signal_confidence` → `REGIME_CONFIDENCE_DEFAULT` | `engine.py` |
| **P1 funding** | Always preload cache even with empty/short df | `funding.py`, bridge |
| **P1 dry_run** | Hard gate: no exchange `place_order` when dry_run | `execution.py`, `connector.py` |
| **P1 selector lag** | `apply_live_selector` **before** strategy loop when regime known | `strategy_manager.py` |
| **P0 HMM honesty** | Status/integrity fingerprint `live_signal_birth_per_candle_hmm: false` | `status_snapshot.py`, `measurement_integrity.py` |

---

## Tests

```bash
PYTHONPATH=. pytest -q \
  tests/test_harness_entry_fill_skip.py \
  tests/test_live_signal_emit_once.py \
  trading_bot/tests/test_stale_restored_purge.py \
  tests/test_soak_metrics_dedupe.py \
  tests/test_soak_persistence.py \
  tests/test_paper_soak_watchdog.py \
  tests/test_funding.py \
  tests/test_execution_dry_run.py \
  tests/test_selector_strategy_skip.py \
  tests/test_live_hmm_birth_fingerprint.py \
  tests/test_strategy_manager_selector_wiring.py \
  tests/test_selector_runtime.py
# 90 passed
```

---

## Live validation (post-restart)

| Check | Result |
|-------|--------|
| Process | PID 118193 alive |
| Open book | **`:32` kept** (was ~29h; would have purged under old 48h rule) |
| Realized / drift | +$37.75 / **$0** |
| Watcher | healthy |
| Fingerprint | `live_signal_birth_per_candle_hmm: false` |
| session_closed ledger/ops | **0 / 0** (aligned) |
| Watchdog | `OK: champion closed=35 open=1` |

---

## Deferred / residual (honest)

| Item | Status |
|------|--------|
| Full live per-candle HMM on stoch birth | **Deferred** — fingerprint only; dual-path still incomplete |
| Full selector graft (exits/micro from cell YAML) | **Deferred** — order fixed; partial graft remains by design until explicit charter |
| Slot release economics | **Not changed** (owner economic decision) |
| Historical ledger contamination | **Not rewritten** — future sample cleaner under new purge/entry/metrics |
| Fill next-open wait | Retriable now; first successful open after next bar still needs observation |

---

## Owner follow-ups

1. Watch for `fill_no_next_bar` rejections then later opens when next 15m bar appears.  
2. Charter full live HMM birth if H1 parity language is required.  
3. Optionally disable or retune slot_release separately.  
