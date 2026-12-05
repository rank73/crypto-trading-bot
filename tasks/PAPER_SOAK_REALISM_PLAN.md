# Paper Soak & Perpetual Realism Plan

**Created**: 2026-06-21  
**Status**: Approved direction — Lane 2 (replaces blind multi-day soak)  
**Branch**: `integration/transition-post-batch2`  
**Prerequisite**: Lane 1 complete (parity +$302 / 139t, status snapshot, governance refresh)  
**Champion**: `experiments/configs/paper_stoch_minimal_v0.yaml`  
**Sacred**: `experiments/configs/max_volume.yaml` (always parallel, never modified)

---

## 1. Problem statement

Lane 1 made **measurement trustworthy** (harness ≡ backtest ≡ `--paper`). Lane 2 was scoped as an extended paper soak, but:

1. **Economic model is optimistic** — no funding accrual, instant MockConnector fills, software-only SL/TP, slippage likely too low for taker+impact.
2. **Monitoring is survival-only** — `status.json` proves the process is alive, not that PnL or hold dynamics are realistic.
3. **Blind soak is wasteful** — running 7–14 days without halt rules risks discovering fundamental gaps only after redoing the entire window.

**Goal**: Validate the live paper loop under **gated phases** with **detect → halt → fix → resume**, while making **funding and execution friction** first-class in backtest/harness so we know what the soak is actually proving.

**Non-goals (this plan)**:
- Prometheus / Grafana (shelved)
- Authenticated live / testnet keys
- Exchange-native bracket orders, partial-fill reconciliation, liquidation sim (Phase 4 — pre-live)
- New strategy intelligence or IL layers
- Changing sacred `max_volume.yaml`

---

## 2. Guiding principles

1. **Always-on background soak** — champion + sacred run **continuously** (segmented restarts OK). D1/D2 gates are **audit milestones**, not blockers for other engineering. Do not pause fixes, ablations, or new lanes waiting for soak hours to accumulate.
2. **Halt, don't hope** — every soak phase has auto-halt conditions; fix and resume; cumulative clock continues across planned segments.
3. **Label what each phase proves** — stability ≠ economic survivability; say so explicitly in artifacts.
4. **Measurement before duration** — quantify funding drag and slippage stress on H1/WF **before** trusting long soak interpretation (Phases B/C — done).
5. **Sacred always parallel** — champion and sacred run as independent processes with separate status files; sacred never modified.
6. **One economic knob per ablation** — funding on/off, slippage level, max-hold gate tested in isolation.
7. **Soft-only policy** — any funding or hold gate is advisory/scored first; hard gates only after ablation proves soft insufficient (AGENTS.md).
8. **Reuse harness parity path** — funding/slippage changes must flow through `process_execute_trades_signal` + paper bridge, not a fork.

### 2.1 Always-on posture (2026-06-24)

| Parallel OK while soak runs | Requires soak restart |
|-----------------------------|------------------------|
| Lane 3+ ablations, backtests | Champion config promotion |
| Bug fixes, parity work, ABL-004 | After merge to champion yaml |
| Phase E pre-live prep (deferred) | Sacred yaml changes (forbidden) |
| D1/D2 gate tally accumulation | — |

**Launch / resume**: `bash scripts/launch_d1_soak.sh` — treat as daemon, not a timed experiment you wait on. See `logs/simplification/soak_posture.md`.

---

## 3. Current realism gap (baseline)

| Dimension | Today | Risk in `low_vol_ranging` (~70% PnL) |
|-----------|-------|--------------------------------------|
| Funding | Not accrued; rich state stub `available: false` | Multi-day holds bleed edge silently |
| Slippage | 0.08% base + regime mult; mock ~0.01% jitter | Optimistic vs taker+queue+impact |
| Fills | Instant full fill (MockConnector) | No partial/reject realism |
| SL/TP | In-memory, loop-polled | Not exchange brackets; gap if process stalls |
| Liquidation / margin | Absent | Unknown tail risk |
| Exports | PnL, exit_reason, regime | No funding line, hold_hours, rejection funnel |
| Persistence | `positions.json` on shutdown | No soak ledger / event log |

**Canonical H1 (economic sim as-is)**: 139t, 38.1% WR, +$302.39 — treat as **upper bound** until funding + slippage stress runs complete.

---

## 4. Phase overview

```
Phase A — Soak watchdog & enriched ops     [1–2 sessions]  GATE: halt rules work
Phase B — Funding first-class              [2–3 sessions]  GATE: drag quantified
Phase C — Slippage stress ablation         [1 session]     GATE: sensitivity known
Phase D — Gated paper soak                 [wall-clock]    GATE: 48h cum → 7d cum (segmented OK)
Phase E — (Deferred) Pre-live execution    [pre-keys]      brackets, testnet
```

```mermaid
flowchart TD
  A[Phase A: Watchdog + enriched status] --> B[Phase B: Funding model + H1/WF rerun]
  B --> C[Phase C: Slippage stress]
  C --> D1[Phase D1: 48h cumulative mini-soak]
  D1 -->|HALT| FIX[Fix + re-baseline]
  FIX --> D1
  D1 -->|PASS| D2[Phase D2: 7d soak]
  D2 -->|PASS| L3[Lane 3 ablations]
  B -->|Funding kills expectancy| POL[Funding/hold policy ablation]
  POL --> C
```

---

## 5. Phase A — Soak watchdog & enriched ops

**Proves**: We can stop a broken soak immediately; ops metrics exist for daily review.

### A.1 Deliverables

| Item | Path / action |
|------|----------------|
| Separate status files per arm | `logs/paper_status/champion_status.json`, `sacred_status.json` |
| Config-driven status path | `paper_status_file` in yaml or env override |
| Event log | `logs/paper_status/soak_events.jsonl` (halt, alert, daily rollup) |
| Watchdog script | `scripts/paper_soak_watchdog.py` — exit 1=halt, 2=stale, 0=ok |
| Daily report script | `scripts/paper_soak_daily.py` — regime PnL, rejections, hold ages, vs sacred |
| Extend `status_snapshot.py` | rejections, signals in/out, exits, open age, connector errors |

### A.2 Halt rules (Tier 0 — stop soak)

| Rule | Threshold |
|------|-----------|
| Status stale | > 3 × `market_data_interval` (default 180s) |
| ERROR rate | > 5 non-circuit-breaker ERRORs / hour |
| Zero trades | `closed_trades` flat 72h AND `signals_generated` > 0 |
| Champion kill-switch | drawdown ≥ `max_drawdown_pct` (unexpected on minimal) |
| Process death | status file missing after soak start |

### A.3 Alert rules (Tier 1 — investigate same day)

| Rule | Threshold |
|------|-----------|
| Rejection spike | risk rejections > 50% of signals in 1h window |
| Stale open positions | any open > 48h in `low_vol_ranging` |
| Connector errors | > 3 / hour |
| Sacred kill-switch | expected; log and continue if champion healthy |

### A.4 Gate A

- [ ] Watchdog returns HALT on injected failure (test harness or dry-run flags)
- [ ] Champion + sacred write distinct status files when both running
- [ ] Daily report runs on fixture status files without error

**Commands (soak launch)**:
```bash
# Terminal 1 — champion
PAPER_STATUS_FILE=logs/paper_status/champion_status.json \
  python main.py --config experiments/configs/paper_stoch_minimal_v0.yaml

# Terminal 2 — sacred
PAPER_STATUS_FILE=logs/paper_status/sacred_status.json \
  python main.py --config experiments/configs/max_volume.yaml

# Terminal 3 — watchdog (cron every 5 min)
python3 scripts/paper_soak_watchdog.py --max-age-seconds 180
```

---

## 6. Phase B — Funding first-class

**Proves**: Whether multi-day holds in `low_vol_ranging` survive funding drag.

### B.1 Design

| Component | Spec |
|-----------|------|
| Config flag | `enable_funding_accrual: false` (default off; champion soak yaml may enable) |
| Data source | Binance Futures public `premiumIndex` / funding rate history |
| Accrual | Per open position, every 8h (or interpolated): `funding_paid += notional × rate × side_sign` |
| Hold tracking | `hold_hours` on close; `entry_timestamp` / `exit_timestamp` required |
| Export fields | `funding_paid`, `gross_pnl`, `net_pnl` (= gross − funding − fees) on each trade |
| Status snapshot | `funding_paid_cumulative`, `funding_exposure_notional` |
| Paths | Harness: `process_execute_trades_signal` + `execute_exits`; Paper: harness bridge + native ledger |

### B.2 Module layout

```
trading_bot/funding.py          # rate fetch (cached), accrue, side sign
trading_bot/execution_helpers.py # hook on exit + periodic open-position accrual
trading_bot/status_snapshot.py  # cumulative funding fields
```

### B.3 Re-run windows (funding ON vs OFF)

| Window | Label | Purpose |
|--------|-------|---------|
| 2026-01-01 → 2026-06-06 | H1 canonical | Primary drag estimate |
| 2025-07-01 → 2025-12-31 | WF1 | Thin edge (+$12); funding may flip sign |
| 2026-04-01 → 2026-06-06 | WF3 held-out | Confirm OOS |
| Sacred max_volume H1 | Parallel | Volume arm sensitivity |

**Artifacts**: `logs/simplification/abl_funding_accrual_h1.json`, `walkforward_funding_summary.md`

### B.4 Decision tree (after B.3)

```
funding_drag_pct = funding_paid / gross_pnl

drag < 10%   → Document; proceed to Phase C/D (net PnL in exports)
drag 10–30%  → Soft advisory: funding_exposure score in rich obs / sizing context
drag > 30% OR net_pnl ≤ 0 → Ablation before long soak:
                              - max_hold_hours (e.g. 24/48/72)
                              - funding_regime_gate (skip entry when |rate| > X)
                              - tighter exits in low_vol only
Re-run H1 after chosen soft policy; hard gate only if soft fails ablation.
```

### B.5 Gate B

- [ ] H1 funding-OFF reproduces +$302.39 (±$1) — no regression
- [ ] H1 funding-ON artifact with per-trade `funding_paid` + `hold_hours` distribution
- [ ] Decision memo in `logs/simplification/funding_drag_decision.md`
- [ ] Paper status shows `funding_paid_cumulative` when flag on

---

## 7. Phase C — Slippage stress ablation

**Proves**: Sensitivity of canonical edge to execution friction (not live fills).

### C.1 Variants (one knob)

| Arm | `slippage_basis_pct` |
|-----|----------------------|
| C0 | 0.08 (canonical) |
| C1 | 0.15 |
| C2 | 0.25 |

Run on H1 + WF1 + WF3 minimal; sacred H1 optional for contrast.

**Artifacts**: `logs/simplification/abl_slippage_stress.json`, `slippage_stress_summary.md`

### C.2 Gate C

- [ ] Table: trades, gross PnL, net PnL (if funding on), WR per arm
- [ ] Document breakeven slippage level (interpolate if needed)
- [ ] Label canonical +$302 as “assumes 8 bps base” in `paper_gate_checklist.md`

---

## 8. Phase D — Gated paper soak

**Proves**: Live loop stability at real cadence; plausible activity vs backtest-implied rate.

**Does NOT prove**: Live PnL equals backtest (different signal path, live prices).

### D.1 Preconditions (all required)

- [ ] Gate A passed
- [ ] Gate B passed (funding drag quantified; policy chosen if needed)
- [ ] Gate C passed (slippage sensitivity documented)
- [ ] Lane 1 parity still PASS on H1

### D.2 Sub-phases

| Sub-phase | Duration | Label | On HALT |
|-----------|----------|-------|---------|
| **D1** | **≥48h cumulative** (segmented OK) | Loop stability only | Fix → resume segment |
| **D2** | **≥7d cumulative** (segmented OK) | Ops + activity plausibility | Fix → resume D2 |
| **D3** | 14 days (optional) | Pre-ablation confidence | User-directed |

**Segmented mode** (2026-06-22): D1/D2 do **not** require one uninterrupted run. Planned pauses (user, network, infra) are allowed. Log each segment in `soak_events.jsonl` (`d1_start`, `d1_pause`, `d1_stop`). Tally: `logs/paper_status/d1_segments.json`.

### D.3 D1 success criteria

| Metric | Pass |
|--------|------|
| **≥48h cumulative** champion+sacred uptime across segments | Required |
| Status fresh ≥ 95% of checks (aggregate; exclude startup stale/missing) | Required |
| Champion ≥ 1 signal batch / day while running (market permitting) | Required |
| No champion kill-switch | Required |
| Daily report generated (manual rollup OK when paused) | Required |
| Zero **unplanned** champion HALTs (kill-switch, connector storm) | Required |

### D.4 D2 success criteria

| Metric | Pass |
|--------|------|
| D1 criteria | Required |
| Champion closed trades within **0.3×–3×** implied daily rate from H1 backtest | Desired |
| No unexplained ERROR storms | Required |
| Sacred independent (no config bleed; separate status) | Required |
| Optional: `enable_rich_observability: true` on champion → jsonl for `/analyze-export` | Recommended |

**Implied daily rate (H1)**: 139 trades / 157 days ≈ **0.9 trades/day** → 7d band ≈ **2–19 trades** (wide; regime dependent).

### D.5 Daily reconciliation (Tier 2)

Once per day during D2:
```bash
python3 scripts/paper_soak_daily.py --date today
python3 scripts/run_harness_signal_replay.py --paper \
  --start 2026-01-01 --end 2026-06-06 --interval 15m  # spot-check parity unchanged
```

### D.6 Gate D (Lane 2 exit — non-blocking)

Audit milestones while always-on soak continues. **Do not block other lanes on these.**

- [ ] D1 cumulative ≥48h + D.3 criteria (`d1_segments.json`)
- [ ] D2 cumulative ≥7d + D.4 criteria
- [ ] `paper_soak_summary.md` with daily equity, rejections, funding cumulative, regime rollup
- [ ] User sign-off before pre-live keys (Phase E)

Lane 3 ablations (ABL-001…) **already complete** — ran in parallel with partial D1; no longer gated behind D2.

---

## 9. Phase E — Pre-live execution (deferred)

**Trigger**: User directs authenticated testnet / live keys.

| Item | Scope |
|------|--------|
| Exchange bracket SL/TP | BinanceConnector order types |
| Partial fill reconciliation | Order tracker + position ledger |
| Liquidation / margin floor | Config leverage + maintenance margin stub |
| Testnet soak | Real fills, parallel sacred |
| Slippage calibration | Live fill vs mid at order time |

Not part of Lane 2 gate. Document in `docs/pre-live-execution-checklist.md` when started.

---

## 10. Lightweight monitoring stack (no Grafana)

```
logs/paper_status/
  champion_status.json      # 60s snapshot
  sacred_status.json
  soak_events.jsonl         # halt/alert/daily
  daily/
    soak_YYYYMMDD.json      # rollup from paper_soak_daily.py

scripts/
  check_paper_status.py     # exists — staleness
  paper_soak_watchdog.py    # Phase A
  paper_soak_daily.py       # Phase A
```

**Metrics surfaced** (JSON, not dashboards):

- Equity: realized + unrealized + funding cumulative
- Sacred vs champion: side-by-side in daily rollup
- Regime PnL: from closed trades + rich jsonl if enabled
- Funding line: cumulative + per-trade on export
- Rejection rate: risk / rate / max_concurrent / circuit

---

## 11. File & artifact conventions

```
tasks/
  PAPER_SOAK_REALISM_PLAN.md     # this file
  paper-soak-realism-todo.md     # live checklist (create when Phase A starts)

logs/simplification/
  abl_funding_accrual_h1.json
  funding_drag_decision.md
  abl_slippage_stress.json
  slippage_stress_summary.md
  paper_soak_summary.md          # Phase D output

trading_bot/
  funding.py                     # Phase B
```

---

## 12. Session sequence (recommended)

| Session | Work | Exit artifact |
|---------|------|---------------|
| **S1** | Phase A: watchdog + enriched status + dual status paths | Gate A checklist |
| **S2** | Phase B.1–B.2: funding module + harness integration | Unit tests + H1 OFF parity |
| **S3** | Phase B.3–B.4: funding ON windows + decision memo | `funding_drag_decision.md` |
| **S4** | Phase C: slippage stress + update paper gate | `slippage_stress_summary.md` |
| **S5** | Phase D1: launch 48h soak + daily report | `soak_events.jsonl` |
| **S6+** | Phase D2: 7d soak (mostly monitoring) | `paper_soak_summary.md` |

---

## 13. Success metrics (plan-level)

| Metric | Target |
|--------|--------|
| HALT detection time | < 15 min from failure (5 min cron watchdog) |
| Funding drag documented | 100% of H1 trades have `funding_paid` when flag on |
| H1 net PnL after funding | Decision memo with clear GO / policy / NO-GO |
| Slippage breakeven | Documented bps level |
| D2 soak | 7d, zero unplanned HALTs |
| Sacred invariant | 100% independent runs throughout |

---

## 14. Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Funding API gaps / rate limits | Cache rates; fallback to historical CSV for backtest |
| Watchdog false positives | Tunable thresholds; soak_events.jsonl audit |
| 48h soak “proves nothing” about PnL | Explicit D1 label; economic gates in B/C |
| Funding kills edge → scope creep | Soft max-hold first; ablation before hard gate |
| Paper signal path ≠ harness | Daily parity spot-check; rich obs optional |
| WF1 already thin (+$12) | Funding + slippage may show WF1 non-viable — document, don’t hide |

---

## 15. Immediate next actions

1. **Create** `tasks/paper-soak-realism-todo.md` with Phase A checklist
2. **Implement** Phase A (watchdog + enriched status + dual files)
3. **Do not** start 7-day soak until Gates A + B + C pass

**First command when starting Phase A**:
```bash
mkdir -p logs/paper_status/daily
python3 scripts/check_paper_status.py  # baseline: expect missing/stale before soak
```

---

## 16. References

- Lane 1: `tasks/simplification-trial-todo.md`, `logs/simplification/paper_gate_checklist.md`
- Canonical H1: `logs/simplification/h1_baseline_harness.json`
- Champion yaml: `experiments/configs/paper_stoch_minimal_v0.yaml`
- Funding stub: `trading_bot/strategies/helpers/batch2_rich.py` (`funding_snapshot.available: false`)
- MockConnector fills: `trading_bot/connector.py` (`MockConnector.place_order`)
- Slippage: `config.yaml` `slippage_basis_pct`, `trading_bot/execution_helpers.py` `calculate_slippage`
- AGENTS.md: soft-only gates, sacred parallel, verification culture