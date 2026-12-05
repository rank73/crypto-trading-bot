# Wave 1 Fix Plan — Champion-Only P1 Engineering

**Date:** 2026-07-14  
**Status:** **IMPLEMENTED in working tree** (2026-07-14) — see `07_WAVE1_IMPLEMENTATION_COMPLETE.md`. Awaiting commit + Champion restart for live evidence.  
**Source:** Audit v0.1 consolidated (`REPORT_v0.1_CONSOLIDATED.md`) + scope amendment

---

## Binding rule (every task, PR, and verification)

> **Champion Soak is the single source of truth for live economics.**  
> Config: `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
> Ledger: `logs/paper_status/ledger/champion_closed_trades.jsonl` (+ open/ops as supporting)  
> Status: `logs/paper_status/champion_status.json`  
> Offline gold standard to beat/explain: **H1 harness** (not Sacred).

| In scope for Wave 1 success | Out of scope / non-gating |
|-----------------------------|---------------------------|
| Champion paper path correctness | Sacred PnL, WR, or exit mix |
| Champion ledger exit fidelity vs H1 | GRC / micro / RTHI soaks |
| Champion restore / trail / funding / counters | Research hybrid IL stack wins |
| Shared code fixes **verified on Champion** | Treating Sacred as peer A/B |

**Sacred** runs only as a comparator baseline. It is multi-market, different regimes, and has known issues — **never** a peer or gold standard. Do not gate Wave 1 on Sacred metrics. If a shared-code fix also improves Sacred, note it as a side effect only.

**Other arms** (GRC bear spot, micro capacity v2, RTHI witness, etc.) = exploratory; no Wave 1 acceptance criteria.

---

## Goal of Wave 1

Restore **engineering validity** of Champion closed-trade economics so that later edge claims are not invalidated by:

1. Trail re-activation after restore / engine-only closes  
2. Missing SL/TP/max_hold realization vs H1  
3. Untrusted ops counters  
4. Silent signal/param drift from intended champion policy  
5. Funding “ON” without ledger evidence  

**Wave 1 is not an edge-hunting campaign.** No strategy parameter optimization unless required to fix fidelity bugs.

---

## Work packages (ordered)

### WP1 — Trailing stop cannot re-enable by default  
**Maps:** X-003, A1-002, A4-009, A5-003, A7-005  

| Item | Detail |
|------|--------|
| Change | `trailing_params_from_trade` must default `enabled` from **global config** (`trailing_stop.enabled` / resolve path), **never** bare `True` |
| Also | When freeze dict present, missing `enabled` key should inherit global, not `True` |
| Verify (Champion) | Unit tests: missing freeze → enabled False under champion yaml; restore path no trail; no new trailing exits after soak restart under trail-off config |
| Success | Code + tests green; Champion config still `trailing_stop.enabled: false` |

### WP2 — Full freeze on open / restore / harness sync  
**Maps:** X-004, A1-004, A5-004  

| Item | Detail |
|------|--------|
| Change | Persist and restore: SL, TP, `trailing_params`, max_hold meta, regime at entry |
| Change | Engine↔harness trade dict must not strip freeze fields |
| Change | Engine-only closes (slot_release, stale_restored_purge, manual) must update harness book **or** be routed through one close API |
| Verify (Champion) | Restart soak → open legs retain SL/TP/trail freeze; no ghost re-trail; ledger exit reasons coherent |
| Success | Jul 9 “no SL/TP backfill on restore” closed for Champion path |

### WP3 — Session / ops counters from ledger  
**Maps:** X-010, A1-003, A7-003  

| Item | Detail |
|------|--------|
| Change | On restore, recompute `session_closed_trades` (and related) from Champion JSONL since `session_started_at` |
| Change | Prefer counters that are true counters for Prometheus, or document session deltas only |
| Verify | After restart, status session counts match ledger filter |
| Success | Ops no longer contradict Champion ledger |

### WP4 — Live signal identity honesty (Champion)  
**Maps:** X-001, X-011, A3  

| Item | Detail |
|------|--------|
| Decision A (prefer if H1 must match paper) | Document that live champion is **`stoch_rsi_ens`**, rename/annotate configs + status banners so “stoch_minimal” is not misleading |
| Decision B (prefer if S4 is true intent) | Revert live `strategy_preset` to pure stoch-only and **re-baseline H1** before any edge claim |
| Plus | Wire YAML stoch OS/OB + RAP into live factory so intended levels reach `StochasticStrategy`; pass `per_candle_regime` / full config so territory widen is not idle |
| Verify | Champion signal audit fields show expected strategy names, OS/OB, RAP tags when in low_vol |
| Success | Written decision A or B + Champion runtime matches docs |

**User must choose A vs B before implementation.** Default recommendation: **A (document truth)** if soak continuity matters; **B** only with explicit H1 re-baseline budget.

### WP5 — Funding path proof on Champion  
**Maps:** X-009, A5-005  

| Item | Detail |
|------|--------|
| Change | Accrue funding on **all** Champion close paths (harness + engine-only), or clearly disable funding claims |
| Verify | After multi-day holds, Champion ledger `funding_paid` non-zero when rates non-zero; status cumulative matches |
| Success | Config claim matches ledger evidence |

### WP6 — Exit-fidelity observability (Champion-only)  
**Maps:** X-005, A5, A6  

| Item | Detail |
|------|--------|
| Change | Champion status/ledger summary: counts of SL / TP / max_hold / trailing / purge / slot / manual |
| Change | Alert or daily soak note if trailing > 0 while config trail off |
| Verify | Funnel report points at Champion arm dir (not hardcoded wrong path) |
| Success | Exit mix visible without ad-hoc JSONL scripts |

---

## Explicit non-goals (Wave 1)

- Sacred A/B economic comparison for promotion  
- Tuning GRC / micro / RTHI  
- Re-enabling IL / upstream / dyn ensemble on Champion  
- Optimizing OS/OB/RAP for more PnL (only wire correctly)  
- Declaring edge from post-fix soak until n≥100 clean Champion closes  

---

## Verification protocol (Champion-centric)

For each WP merged:

1. **Unit/integration tests** covering Champion yaml flags.  
2. **No Sacred gate.** Optional: smoke that sacred still starts (regression only).  
3. **Champion ledger check** post-change (read-only or controlled restart only with user approval):  
   - equity drift $0  
   - trailing exits == 0 while trail config off (after change deploy)  
   - session counters == ledger  
   - funding field behavior matches WP5  
4. **H1 offline** only if WP4 chooses B or fill/exit model changes materially — re-run harness gold; do not use Sacred as substitute.

---

## Suggested PR stack (if implemented)

| PR | Title | Depends |
|----|-------|---------|
| PR1 | trail default from global config + tests | — |
| PR2 | freeze SL/TP/trail on open/restore + harness sync | PR1 |
| PR3 | session counters recompute from Champion ledger | — (parallel OK) |
| PR4 | funding on all close paths or config honesty | PR2 preferred |
| PR5 | Champion exit-mix observability + trail-off alert | PR1 |
| PR6 | signal identity (A or B) + factory RAP/OS-OB wire | decision gate |

---

## Acceptance (Wave 1 done)

- [ ] All WP1–WP3 + WP5 code merged with tests  
- [ ] WP4 decision recorded and implemented  
- [ ] WP6 observability live for Champion  
- [ ] Champion soak under post-fix config shows **no config-violating trailing** for a sustained window  
- [ ] Documentation states: Champion SOT; Sacred comparator-only; H1 offline gold  
- [ ] **No** promotion claim based on Sacred or exploratory arms  

Then proceed to Wave 2 (soak comparable to H1) and only later Wave 3 (edge science) — still **Champion-only** for promotion.
