# Post–Wave 1 Status — R0 (unblocked)

**Check time:** 2026-07-14 ~12:59 UTC  
**Mode:** Post-fix monitoring (read-only after restart)  
**Checklist:** `05_POST_WAVE1_MONITORING_CHECKLIST.md`  
**Hierarchy:** Champion = sole live economic SOT · Sacred = comparator-only · H1 = offline gold  

---

## Intake (filled)

| Field | Value |
|-------|--------|
| **Merge SHA** | `fe6b441285d8a74645f7d068e6552da8f8774cde` (`fe6b441`) |
| **Commit time** | 2026-07-14 13:58:52 +0100 |
| **Subject** | `fix(wave1): champion trail/restore/funding/identity for post-fix soak` |
| **Champion restart UTC** | **2026-07-14T12:58:56Z** (script) / process start local 13:58:56 |
| **Controlled soak T0 UTC** | **2026-07-14T12:58:57.748363+00:00** (`soak_started_at`) |
| **Old PID → new PID** | 142845 → **433310** |
| **Config** | trail **false** · `stoch_rsi_ens` · funding **true** · paper · harness on |

Archive on restart: `logs/paper_status/archive/2026-07-14T125857Z_champion_manual_restart`

---

## Immediate health (checklist §1) — PASS overall

| Check | Result | Evidence |
|-------|--------|----------|
| Process running | **PASS** | PID 433310, champion dynamic_guards yaml |
| Mode paper | **PASS** | `mode: paper` |
| Wave 1 identity fields | **PASS** | `strategy_preset=stoch_rsi_ens`, `signal_identity=stoch_rsi_ens`, `economic_subject=champion_soak` |
| Exit mix observability | **PASS** | `exit_reason_counts` populated |
| Equity drift | **PASS** | `equity_drift_usd=0.0` |
| Kill switch | **PASS** | OFF, DD 0.0% |
| Harness path | **PASS** | true |
| Config knobs | **PASS** | yaml trail false / ens / funding true |
| Stoch+RSI running | **PASS** | log: Running Stochastic + RSI; selector → low_vol_ranging |
| Trail-off post-T0 | **PASS so far** | post-T0 closes = **3× stale_restored_purge only** (no trailing_stop) |

### Snapshot (~T0+1 min)

| Metric | Value |
|--------|------:|
| Closed (cumulative ledger) | 30 |
| Realized | +$27.26 |
| Open | 2 |
| uPnL | ~+$7.31 |
| Equity drift | $0 |

### Post-T0 closed trades only (economic validity window)

| exit_reason | n | Notes |
|-------------|--:|-------|
| **stale_restored_purge** | **3** | Startup max-age purge of old legs (expected ops noise) |
| trailing_stop | **0** | Good for trail-off sentinel |
| stop_loss / TP / max_hold | **0** | Too early |

Post-T0 PnL ≈ **−$0.72** (purge-only; not strategy edge).

Pre-T0 trail/TP/manual history remains in cumulative ledger for archaeology — **do not** use all-time exit mix as post-fix evidence.

---

## Residual notes (not R0 hard-fail)

1. **Open ledger `trailing_params` still null on disk** for restored survivors (`:27`, `:28`). PR2 freezes in-memory on restore; JSONL may not be rewritten. **Watch:** new opens should get freeze via `_record_open_in_ledger`; if trail fires with trail off → P1 regression.  
2. **3 purges at restart** — expected; mark as contaminated post-T0 subset (ops, not edge).  
3. **Circuit breaker log** (“3 consecutive losses”) during purge sequence — noise; kill switch remains OFF.  
4. **Rejection_rate alerts** still flaky metric (pre-existing) — ignore for promotion.  
5. **Sacred** still running (PID 10712) — comparator only; not gated.

---

## Verdict

| Question | Answer |
|----------|--------|
| Wave 1 engineering live on Champion? | **YES** |
| Post-fix monitoring active? | **YES** (from T0) |
| Engineering HOLD for early window? | **HOLD** (identity fields live; trail-off OK so far; drift 0) |
| Edge / promotion? | **Still blocked** — n post-T0 too small; purges only |
| Ready for Wave 2 / v0.2 deep dives? | **Not yet** — need clean multi-day / ≥10–15 non-purge closes |

---

## Next monitoring cadence

| Report | When |
|--------|------|
| **R1** | T0 + ~24h (**~2026-07-15 13:00 UTC**) — full post-T0 stats, trail sentinel, freeze on new opens |
| **R2** | T0 + ~72h |
| **R3** | T0 + 7d or n≥30 clean post-T0 closes |

**Sentinel to escalate immediately:** any `exit_reason=trailing_stop` with `closed_at >= T0` while config trail off.

---

## Explicit non-claims

- No Sacred economic ranking  
- No H1 re-baseline  
- No edge claim from +$27 cumulative or post-T0 purge PnL  
