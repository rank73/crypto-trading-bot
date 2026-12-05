# Champion Soak E2E Audit — Consolidated Report

**Campaign:** `docs/audits/champion-soak-e2e-2026-07-19/`  
**As of:** 2026-07-19 (~10:30–11:35 UTC)  
**Branch:** `champion/soak`  
**Repo:** `.`  
**Rules:** Root `AGENTS.md` (audit edition) + `docs/decisions/CHAMPION_PROGRAM_SPINE.md`  
**Method:** Multi-agent team S1–S6 (read-only; no soak restarts)

---

## Overall verdict

| Layer | Verdict | One-line |
|-------|---------|----------|
| **Champion process / accounting** | **healthy** | PID 495496, identity matches spine, equity drift $0, ledger ≡ status |
| **Champion economic program** | **degraded** | Stalled closes since 2026-07-16; lifetime exit mix not edge-valid |
| **Signal watcher / Lookout** | **broken** | Day-rollover wait stuck; meta on Jul 16 file; lookout index frozen |
| **Grafana / Prometheus plane** | **degraded** | Up and mostly truthful; red panels mix real failures + misleading Sacred drift |
| **Parallel research soaks** | **degraded / mixed** | All research arms classified; CapV2 idle tax; Sacred comparator accounting drift |
| **Ops resilience** | **degraded** | Watchdog sees Champion alive; error flood + incomplete supervision |

**Headline for the owner:** Grafana is not lying about watcher health or stall symptoms. The **process is alive and accounting-clean**; **observability of the signal path is broken**; **economic sample is ops-only** (contaminated all-time + almost no clean post-fix canonical exits). Do **not** treat all-time Champion PnL as edge.

---

## Running soak inventory (purpose × health)

| Arm | Purpose | Process (seed) | Observability | Health | Notes |
|-----|---------|----------------|----------------|--------|-------|
| **Champion** `champion_bc72h_progress_dynamic` | **Sole live economic SOT** | PID **495496** since Jul 14 | :9101 | **degraded** | Equity ~$10,042; 3 open; last RT Jul 16 |
| **Sacred** `max_volume` | Comparator only | PID **10712** alive | :9101 `arm=sacred` | **degraded** | Drift ≈ −deployed notional; still trading |
| **Capacity V2** | Research (micro capacity) | PID 10865 (worktree) | :9103 | **degraded** | Empty book / idle research; full CPU tax |
| **GRC bear spot** | Research | PID 10802 (worktree) | :9104 | **healthy*** | Open book ages long; structure path |
| **RTHI witness** | Research | PID 474253 (worktree) | :9102 | **healthy** | 0 entries by design; opportunities active |
| **Breakout dual-TF** | Research / off | dead | :9105 **DOWN** | **inactive** | Expected; zombie status possible |

\*GRC “healthy” = process + drift 0; not a Champion peer.

---

## Grafana symptom → root cause map

| What you likely see in Grafana | Root cause | Agent |
|--------------------------------|------------|-------|
| Signal watcher **UNHEALTHY** | Watcher stuck after midnight rollover waiting for missing daily `paper_signals_YYYYMMDD.jsonl` (file only created on emit); meta still on **20260716**, expected **20260719** | S3, S2 |
| Lookout streams mostly dead | `lookout/index.json` frozen ~Jul 14; streams not refreshed | S3, S2 |
| Session closes flat / max leg age ~150h | Real stall: last close Jul 16; 3 open longs held; sparse unique signals under `bear_trend` + caps | S1, S3, S5 |
| Lifetime exit pie dominated by trail/purge | Historical contamination (Jul 7–8 trail incident + purges + one Jul 13 trail regression); **not** current trail-on | S5, S1 |
| Sacred equity drift large red | Comparator uses non-harness equity model; drift ≈ open notional — **not** Champion SOT failure | S4, S2 |
| Champion equity / drift green | Correct: harness path, drift $0 | S1, S2 |
| Breakout empty / down | Port 9105 inactive by design | S4 |

---

## Ranked backlog

### P0 — fix first (ops truth)

| ID | Finding | Recommended action (owner-ordered only) | Agents |
|----|---------|------------------------------------------|--------|
| **P0-1** | **Signal watcher day-rollover deadlock** — waits forever for non-existent quiet-day file; no calendar re-resolve | Restart watcher **after** fix: re-resolve daily path every wait cycle; create empty daily file OR skip wait when date advances; health already detects mismatch | S3, S6 |
| **P0-2** | **Watcher `--tail 0` seek-to-end** missed Jul 15–16 rich emits in human log | Default to follow with proper start; document rollover in launch script | S3 |

### P1 — high (measurement / noise / misleading dashboards)

| ID | Finding | Recommended action | Agents |
|----|---------|-------------------|--------|
| **P1-1** | **Economic stall** — last RT 2026-07-16; session unique_15m=3; book at regime/same-side caps | Treat as program state (not crash). Decide: hold for regime transfer observation vs owner-driven book management. Do not invent edge from stall. | S1, S3 |
| **P1-2** | **Lifetime exit mix unusable** — trail 14 / purge 8 / TP 3 / SL 0 / max_hold 0; canonical share **9.4%** | Edge claims only on filtered post-T0 windows; current post-T0 has only 2× slot_release | S5 |
| **P1-3** | **RSI (and sometimes Stoch) min-size ERROR every ~10s** → 81k+ `champion_errors.jsonl`; watchdog ALERT spam; **does not** increment `loop_errors` | Skip strategy run when weight=0; raise size floor handling; demote to WARNING or rate-limit | S1, S6 |
| **P1-4** | **Sacred equity_drift ≈ −$603** confuses Grafana | Label sacred dashboards “non-harness comparator”; exclude from drift alerts or fix sacred equity model | S4, S2 |
| **P1-5** | **Lookout index frozen** | Refresh lookout supervisor or retire multi-stream panels until fixed | S3, S2 |
| **P1-6** | **Incomplete supervision** — systemd only exporter/webhook/notifier; not main/watcher/watchdog; auto-restart off | Expand monitoring unit or document intentional manual recovery | S6 |
| **P1-7** | **CapV2 + GRC high CPU/RAM** vs Champion (loadavg ~6+) | Owner: stop idle research soaks if host contention matters | S4 |

### P2 — medium

| ID | Finding | Recommended action | Agents |
|----|---------|-------------------|--------|
| **P2-1** | Alert split: watcher Grafana-only; status-stale Prom-only; no stall/lookout alerts | Unify alert routes | S2 |
| **P2-2** | Trail-dominance Prom rule uses `increase()` on ledger gauges | Fix rule semantics | S2 |
| **P2-3** | GRC dashboard arm filter may NoData vs live labels | Align panel labels | S2 |
| **P2-4** | Funding paid $0 with suspicious store timestamps | Verify funding accrual path on long holds | S1 |
| **P2-5** | Git tree dirty with large unrelated staged `src/` deletions | Do not mix into soak audit/fix commits | S6 |
| **P2-6** | `stale_signal` rejection counts inflate funnel (poll re-drops) | Report unique-based rates in dashboards | S3 |

### Info / pass

| Item | Status |
|------|--------|
| Champion PID / config / arm / preset identity | PASS |
| Equity drift $0; ledger = harness = status realized | PASS |
| Kill switch OFF; status age fresh | PASS |
| Trail-off sentinel post Wave-1 session (no new trail closes after Jul 14 16:57Z) | PASS |
| Micro confirmation ON (1m) | PASS |
| Infra health check script ALL PASS | PASS (does not cover watcher) |
| Prometheus/Grafana/exporters :9101–9104 UP | PASS |
| Breakout :9105 DOWN | Expected inactive |

---

## Champion economics (point-in-time)

| Metric | Value |
|--------|------:|
| Balance / equity | ~**$10,042** |
| Realized PnL | **+$29.02** |
| Unrealized | ~**+$13** |
| Open positions | **3** (ages ~64h–151h; 1 LVR + 2 bear_trend) |
| Closed trades (all-time ledger) | **32** |
| Equity drift | **$0.00** |
| Last round-trip | **2026-07-16T18:00:12Z** (`slot_release`) |
| Session unique 15m signals | **3** |
| Session rejections (top) | stale_signal **1742** (poll accounting), regime_max_open_bear_trend 30 |

### Exit mix (ledger n=32)

| exit_reason | n | Σ PnL (approx) |
|-------------|--:|---------------:|
| trailing_stop | 14 | −$7.73 |
| stale_restored_purge | 8 | +$6.86 |
| slot_release | 4 | +$3.54 |
| take_profit | 3 | +$26.22 |
| manual_close | 3 | +$0.13 |
| stop_loss / max_hold | 0 / 0 | — |

**Canonical share:** 0.0938. **Clean edge sample:** **none** sufficient post-fix.

---

## Dual problem statement (do not conflate)

```text
┌─────────────────────────────────────────────────────────────┐
│  A. Instrumentation broken (watcher / lookout)              │
│     → Grafana red correctly                                  │
│     → Does NOT invent the zero unique-signal rate            │
├─────────────────────────────────────────────────────────────┤
│  B. Live vessel sparse under bear_trend + Stochastic-only    │
│     + open book at caps                                      │
│     → Real stall since Jul 16 emits                          │
│     → paper_rich files also stop Jul 16 (not watcher-only) │
└─────────────────────────────────────────────────────────────┘
```

---

## Agent deliverables index

| File | Domain | Verdict |
|------|--------|---------|
| [00_ORCHESTRATOR.md](./00_ORCHESTRATOR.md) | Campaign brief + seed | — |
| [S1_champion_process_economics.md](./S1_champion_process_economics.md) | Process + economics | degraded |
| [S2_observability_grafana.md](./S2_observability_grafana.md) | Grafana/Prom | degraded |
| [S3_signal_watcher_funnel.md](./S3_signal_watcher_funnel.md) | Signals/watcher | broken + degraded |
| [S4_parallel_soaks.md](./S4_parallel_soaks.md) | Parallel arms | degraded |
| [S5_ledger_contamination.md](./S5_ledger_contamination.md) | Ledger/sample | contaminated / ops-only |
| [S6_ops_resilience.md](./S6_ops_resilience.md) | Watchdog/errors/systemd | degraded |
| This file | Consolidation | overall **degraded** (watcher **broken**) |

---

## Explicit non-actions taken

- No soak restarts  
- No position closes / SLTP amends  
- No strategy redesign  
- No Sacred promotion  
- No H-1001 revival  

---

## Suggested owner next steps (ordered)

1. **Approve watcher fix + restart** (P0-1/P0-2) so Grafana lookout path matches live emits.  
2. **Silence RSI weight=0 min-size spam** (P1-3) so watchdog/errors regain signal.  
3. **Decide on stall** (P1-1): observe hold vs intentional book action — not an agent romance.  
4. **Mark Sacred drift** as comparator artifact (P1-4) so Grafana does not imply Champion break.  
5. **Optional:** stop idle CapV2 if host load is a concern (P1-7).  
6. **Do not** claim edge from all-time +$29 or trail/purge mix (P1-2).

---

## Exit criterion checklist

- [x] Full soak inventory (purpose + health)  
- [x] Champion health verdict with evidence  
- [x] Grafana symptom → root cause map  
- [x] Consolidated P0/P1/P2 backlog  
- [x] RESEARCH_LOG campaign entry (same day)

**Campaign status:** COMPLETE for audit phase. Remediation requires explicit owner charter (new or extended AGENTS mission).
