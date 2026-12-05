# Champion Soak E2E Audit — Consolidated Report (refresh)

**Campaign:** `docs/audits/champion-soak-e2e-2026-07-22/`  
**As of:** 2026-07-22 ~20:28–20:35 UTC  
**Repo:** `.`  
**Branch:** `champion/soak` @ `aade5c1`  
**Method:** Multi-agent S0–S6 (read-only; no soak restarts)  
**Rules:** Root `AGENTS.md` · `docs/decisions/CHAMPION_PROGRAM_SPINE.md`  
**Prior seeds:** Jul 19 soak E2E · Jul 20 deep E2E — re-verified, not copied

---

## Executive verdict

| Layer | Verdict | One-line |
|-------|---------|----------|
| **Champion process / accounting flags** | **healthy** | PID 340152 alive; status fresh; equity_drift $0; kill OFF; harness path true |
| **Champion economic sample** | **broken for edge** | Lifetime ops-contaminated; status TP count inflated by voided structure-TP; n=0 clean closes this session |
| **Signal watcher / lookout** | **broken** | Watcher + lookout + trade notifier **dead** after udisks path collapse |
| **Watchdog / supervision** | **broken** | Bash PID alive but cannot write `data-mount` logs since ~20:09Z — silent supervision loss |
| **Grafana / Prometheus plane** | **degraded** | Ports UP; exporter scrape risk + dead-watcher RED expected; Sacred drift panel noise |
| **Parallel research fleet** | **degraded** | Inventory complete; CapV2 idle tax; Sacred comparator drift; Breakout inactive |
| **udisks mount naming** | **P0 ops debt** | Known unfixed; root cause of today’s supervision blackout |

**Headline for the owner:** Champion **main is still trading and arithmetic-green**, but **ops supervision and signal observability are down** because long-lived absolute paths still point at unmounted **`data-mount`** while the volume is **`data-mount`**. All-time **+$39.54 realized is not edge**. Do **not** promote, redesign, or restart soaks without an explicit order — but owner should plan a **sidecar-only path repair** (watchdog, watcher, notifier, exporters, systemd) soon.

---

## Dual problem statement (do not conflate)

```text
┌──────────────────────────────────────────────────────────────────┐
│  A. udisks path cascade (NEW dominant failure 2026-07-22)       │
│     → watchdog / watcher / notifier / lookout break on new open │
│     → mains with open FDs keep running on the same volume       │
│     → naming fix still outstanding (owner-known)                │
├──────────────────────────────────────────────────────────────────┤
│  B. Economic sample still not edge-valid (chronic)              │
│     → trail/purge/slot/manual + structure-TP incident scars     │
│     → status “canonical ~15%” lies (voided TPs counted)         │
│     → true TP n=3 all-time; 0 SL; 0 max_hold; 0 session closes  │
└──────────────────────────────────────────────────────────────────┘
```

---

## Running soak inventory (purpose × health)

| Arm | Purpose | PID (live) | Observability | Health | Notes |
|-----|---------|-----------:|---------------|--------|-------|
| **Champion** `champion_bc72h_progress_dynamic` | **Sole live economic SOT** | **340152** | :9101 | **degraded** | 4 open / 39 closed; drift $0; sample bad |
| **Sacred** `max_volume` | Comparator only | **14526** | :9101 `arm=sacred` | **degraded** | Drift ≈ −$404 = deployed notional |
| **Capacity V2** | Research | **16474** | :9103 | **degraded** | Empty book; ~12% CPU tax |
| **GRC bear spot** | Research | **16493** | :9104 | **healthy*** | 3 longs; structure path; ~12% CPU |
| **RTHI witness** | Research | **16603** | :9102 | **healthy*** | 0 entries by design |
| **Breakout dual-TF** | Off | dead | :9105 **DOWN** | **inactive** | Expected |

\*Process + purpose-aligned; not Champion peers.

### Sidecars (critical)

| Component | State | Notes |
|-----------|-------|-------|
| Metrics exporter :9101 | Alive (PID 14537) | Argv still `data-mount` — scrape-truth **at risk** |
| Prometheus / Grafana | UP :9090 / :3000 | Docker since Jul20 |
| Telegram webhook :9108 | Alive | |
| Watchdog bash | **Zombie-loop** | Last good tick **20:08:50Z** |
| Signal watcher | **Dead** | Path `PermissionError` |
| Trade notifier | **Dead** | Same |
| Lookout streams | **Dead** | Index still claims alive |

---

## Champion economics (point-in-time ~20:30Z)

| Metric | Value |
|--------|------:|
| Balance / equity | **~$10,049.5** |
| Realized (status = harness flag) | **+$39.5351** |
| Σ ledger `pnl` (jsonl) | **+$36.9965** |
| Gap (voided structure-TP original still in status) | **+$2.5386** |
| Unrealized | **~$+10** |
| Equity / ledger-status drift flags | **$0 / false** |
| Open | **4** BTC longs, all `bear_trend`, ages ~17–80h (at regime cap 4/4) |
| Closed rows | **39** |
| Session round-trips (since 2026-07-21T19:17Z) | **0** |
| Session unique → open | **1 → 1** (`:36`) — silent-entry P0 **not active** |
| Preset | `stoch_rsi_ens` · selector Stochastic · trail OFF · micro 1m ON |
| Funding paid | **$0** all fields |
| Kill switch | OFF |

### Exit mix — status vs ledger-true

| exit_reason | Status counts | Ledger-true | Role |
|-------------|-------------:|------------:|------|
| trailing_stop | 14 | 14 | Contamination |
| stale_restored_purge | 10 | 10 | Ops contamination |
| take_profit | **6** | **3** | **Status inflated** (voided counted) |
| slot_release | 5 | 5 | Capacity policy |
| manual_close | 3 | 3 | Operator |
| voided_structure_tp_overclamp | (as other) | **3** | Incident void; legs open again |
| structure_tp_invalid | (as other) | 1 | Amend path |
| stop_loss / max_hold | 0 / 0 | 0 / 0 | Missing |

| Canonical share | Value |
|-----------------|------:|
| Status claims | **0.1538** (6/39) |
| **Ledger-true** | **0.0769** (3/39) |
| Clean post-session-T0 closes | **0** |

**Trail-off sentinel:** PASS — last true trail close still **2026-07-13** `:26`.

---

## Grafana symptom → root cause map

| What you likely see | Root cause | Agents |
|---------------------|------------|--------|
| Signal watcher **UNHEALTHY** / dead | Process **340243** crashed on `data-mount` mkdir; pidfile stale | S3, S6, S2 |
| Lookout streams dead / 0 | Supervisor + stream PIDs gone; index still `alive:true` | S3, S2 |
| Watchdog “green” by pid but no new events | Loop can’t open log under unmounted `data-mount` since ~20:09Z | S6 |
| Sacred equity drift large red | Non-harness equity model; drift ≈ −deployed notional — **not Champion** | S4, S2 |
| Champion equity / drift green | Correct if status path still loaded; **verify exporter** still reads status after rename | S1, S2 |
| Rejection rate thousands of % | Economic rejections / unique (1 unique → 22 economic) — not “filters exploded” | S3, S2 |
| Lifetime exit pie trail/purge heavy | Historical contamination + structure-TP scars — not trail currently ON | S5, S1 |
| Session closes flat | Real: 0 session RTs; book at cap; sparse uniques | S1, S3 |

---

## Ranked backlog

### P0 — fix / acknowledge first

| ID | Finding | Recommended action (owner-ordered only) | Agents |
|----|---------|------------------------------------------|--------|
| **P0-1** | **udisks absolute-path cascade** — `data-mount` unmounted; watchdog/watcher/notifier/lookout break on new opens; mains keep running | Stabilize mount naming **or** restart sidecars from current `data-mount` root; bind/symlink interim; reinstall systemd with current path. **Do not** restart Champion solely for cosmetics unless full relaunch planned | S6, S2, S3 |
| **P0-2** | **Supervision blackout** — watchdog ticks stopped ~20:09Z while bash PID sleeps | Restart watchdog loop from current mount; confirm `watchdog_loop.log` appends | S6 |
| **P0-3** | **Signal watcher + lookout dead** | Relaunch watcher/lookout after path fix; health script must fail closed on dead PID | S3, S6 |
| **P0-4** | **Structure-TP void/restore dual-book** — status realized keeps +$2.54; TP count 6 vs ledger 3; legs `:32`–`:34` open again | Fix status exit_mix / realized after void; S5 ledger-true for any edge talk | S5, S1 |
| **P0-5** | **All-time PnL not edge-valid** | Edge claims only on filtered clean windows; today usable closed canonical **n=3** (all Jul 10) | S5 |

### P1 — high

| ID | Finding | Agents |
|----|---------|--------|
| **P1-1** | Funding still **$0** despite flag ON + multi-day holds | S1 |
| **P1-2** | :9101 exporter argv bound to `data-mount` — scrape freeze risk; owner must `curl` equity vs status | S2 |
| **P1-3** | Sacred equity_drift red confuses dashboards (comparator only) | S4, S2 |
| **P1-4** | Trade notifier dead (same path crash) | S6 |
| **P1-5** | systemd monitoring unit paths stale (`data-mount` live / `data-mount` template) + incomplete coverage (no main/watcher/watchdog) | S6 |
| **P1-6** | CapV2 + GRC ~12% CPU each (idle CapV2 empty book) | S4 |
| **P1-7** | Funnel `rejection_rate_pct` still absurd on sparse uniques (economic split improved but UX lies) | S3, S2 |
| **P1-8** | Live stoch birth still lacks per-candle HMM (`live_signal_birth_per_candle_hmm=false`) — prior deep-audit parity gap | S1 (seed Jul20 D5) |

### P2 — medium

| ID | Finding | Agents |
|----|---------|--------|
| **P2-1** | Trail-dominance Prom rules on ledger gauges / `increase()` semantics | S2 |
| **P2-2** | GRC panel arm filter may still say `champion` | S2 |
| **P2-3** | Lookout index lies `alive:true` after death | S3 |
| **P2-4** | Historical `champion_errors.jsonl` ~81k size-min spam (session now quiet) | S6 |
| **P2-5** | Git dirty + massive unrelated staged `src/` deletions — never mix into soak commits | S6 |
| **P2-6** | Burn-in `promotion_ready=false` watchdog ALERT is stale narrative | S6 |
| **P2-7** | `deployed_mark_notional=0` while open book exists (mark field honesty) | S1 |

### Info / pass

| Item | Status |
|------|--------|
| Champion PID / config / arm / preset identity | PASS |
| Equity drift $0 flags; harness path | PASS (flags); see void gap for full honesty |
| Kill switch OFF; status age fresh | PASS |
| Trail-off sentinel (no new trail after Jul 13) | PASS |
| Micro confirmation ON (1m) | PASS |
| Silent entry death (Jul 20) this session | **Not reproduced** (1→1 open) |
| Jul 19 watcher day-rollover deadlock (code) | **Fixed**; replaced by path-crash death |
| Breakout :9105 DOWN | Expected inactive |
| Sacred never promotion peer | Reinforced |

---

## Delta vs prior audits

| Theme | Jul 19 | Jul 20 deep | **Jul 22 (this)** |
|-------|--------|------------|-------------------|
| Watcher | Broken (day wait) | Healthy | **Broken (udisks path)** |
| Silent entry | Stall / sparse | **0 opens / 4 uniques** | **Not active** (1→1) |
| Canonical share | ~9% | ~9% | Status 15% **lie** / ledger-true **~8%** |
| Watchdog | Degraded | False ALERT issues | **Functionally dead** post-rename |
| Dominant root cause | Watcher rollover | Silent fill skip + purge | **udisks path cascade** + sample contamination |

---

## Agent deliverables index

| File | Verdict |
|------|---------|
| [00_ORCHESTRATOR.md](./00_ORCHESTRATOR.md) | Inventory seed + udisks rule |
| [S1_champion_process_economics.md](./S1_champion_process_economics.md) | degraded |
| [S2_observability_grafana.md](./S2_observability_grafana.md) | degraded |
| [S3_signal_watcher_funnel.md](./S3_signal_watcher_funnel.md) | broken (watcher) / degraded (funnel) |
| [S4_parallel_soaks.md](./S4_parallel_soaks.md) | degraded (fleet) |
| [S5_ledger_contamination.md](./S5_ledger_contamination.md) | broken for edge sample |
| [S6_ops_resilience.md](./S6_ops_resilience.md) | broken (supervision) |

---

## Explicit non-actions (this campaign)

- No strategy redesign, Sacred promotion, H-1001 reopen  
- No silent soak restarts during audit  
- No force-push / casual RTHI merge into Champion  
- No edge claims from all-time +$39.54  

## Suggested owner next step (single)

**Repair mount naming and relaunch sidecars only** (watchdog, watcher, notifier, :9101 exporter, lookout, systemd paths) from `.`, then re-run health scripts — leave Champion main alone unless a full coordinated restart is intended.
