# Champion Soak E2E Audit — Orchestrator Brief

**Campaign:** End-to-end audit of running paper soaks (purpose + health + Grafana truth)  
**Started:** 2026-07-19  
**Repo:** `.`  
**Branch:** `champion/soak`  
**Rules:** Root `AGENTS.md` (audit campaign edition) + `docs/decisions/CHAMPION_PROGRAM_SPINE.md`

---

## Mission

1. Inventory **every running soak** — purpose, process, config, observability, health.  
2. Full systems + operations audit of **Champion soak** (sole economic SOT).  
3. Explain Grafana-visible problems with root-cause chains and ranked P0/P1/P2 backlog.  
4. Produce consolidated report; **do not** redesign strategy or restart soaks.

## Binding hierarchy

| Priority | Subject | Role |
|---------:|---------|------|
| **1** | Champion soak | Sole live economic SOT |
| **2** | Sacred (`max_volume`) | Comparator only |
| **3** | CapV2 / GRC / RTHI / breakout | Research-only inventory |
| **4** | H1 / H-1001 offline | Measurement gold — not live replacement |

---

## Agent roster

| ID | Domain | Output file |
|----|--------|-------------|
| S0 | Orchestrator / inventory | this file + process map updates |
| S1 | Champion process & economics | `S1_champion_process_economics.md` |
| S2 | Observability Grafana/Prom | `S2_observability_grafana.md` |
| S3 | Signal path / watcher / funnel | `S3_signal_watcher_funnel.md` |
| S4 | Parallel soaks | `S4_parallel_soaks.md` |
| S5 | Ledger / contamination | `S5_ledger_contamination.md` |
| S6 | Ops resilience | `S6_ops_resilience.md` |
| CONS | Consolidation | `REPORT_CONSOLIDATED.md` |

---

## Seed live snapshot (2026-07-19 ~10:28–11:28 UTC) — for agents to verify, not accept blindly

### Process / ports

| Component | Evidence (seed) | Notes |
|-----------|-----------------|-------|
| Champion main | PID **495496**, config `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`, since Jul14 | Status `process_pid` matches |
| Metrics exporter | PID **480605**, :9101 `--include-sacred` | UP |
| Signal watcher | PID **495566** chain | **UNHEALTHY** (file mismatch) |
| Watchdog loop | bash since Jul12, 300s | Active |
| Prometheus / Grafana | Docker since Jul12 | :9090 / :3000 UP |
| Sacred status PID | **10712** | Verify whether main is actually trading vs stale status |
| Cap V2 | worktree + :9103 + main since Jul12 | Research |
| GRC | worktree exporter :9104 | Research |
| RTHI | worktree exporter :9102 + main | Research |
| Breakout :9105 | DOWN | Expected inactive |

### Champion economics (seed)

| Metric | Value |
|--------|------:|
| Equity / balance | ~$10,042 |
| Realized PnL | +$29.02 |
| Unrealized | +$13.09 |
| Open positions | 3 (ages ~64h–151h) |
| Closed trades | 32 |
| Equity drift | **$0.00** |
| Kill switch | OFF |
| Harness path | True |
| Trail config | OFF (measurement integrity collect pass) |
| Exit mix | trail 14 / purge 8 / slot 4 / TP 3 / manual 3 / **SL 0 / max_hold 0** |
| Canonical share | **0.0938** |
| Last round-trip | **2026-07-16T18:00:12Z** (slot_release) |
| Session signals_unique_15m | **3** |
| Session rejections | stale_signal **1742**, regime_max_open_bear_trend 30, … |

### Critical seed red flags

1. **Signal watcher unhealthy** — meta watches `paper_signals_20260716.jsonl`, expected `...20260719.jsonl`; human log stale ~2.4d.  
2. **Economic stall** — no Champion close since Jul 16; only 3 unique 15m signals this session; book held 3 longs.  
3. **Exit mix still trail/purge dominated** — post-fix trail-off does not clean historical ledger sample.  
4. **Sacred equity_drift_usd ≈ −$603.87** (= deployed notional) with `harness_execution_path=False` — accounting model mismatch on comparator.  
5. **RSI min-size errors** every loop: `Size 0.00098… below minimum 0.001` while selector enables Stochastic only.  
6. **81k+ lines** in `champion_errors.jsonl` — volume may drown real incidents.  
7. **Git tree dirty** with large unrelated `src/` deletions staged — do not mix into soak audit commits.

### Infra health scripts (seed)

- `infra_health_check.py`: **ALL PASS**  
- `champion_signal_watcher_health.py`: **healthy=false** (watched_file_mismatch)

---

## Deliverable format (all agents)

```markdown
# Sx — Title
**As of:** ISO-UTC
**Verdict:** healthy | degraded | broken | n/a

## Findings
### F-Sx-001 — short title
- **Severity:** P0 | P1 | P2 | info
- **Claim:** …
- **Evidence:** paths, commands, metric names, timestamps
- **Impact:** …
- **Recommended action:** (do not execute unless owner ordered)

## Open questions
## Cross-links
```

---

## Exit criterion

- [x] All S1–S6 written  
- [x] REPORT_CONSOLIDATED with ranked backlog  
- [x] Champion overall verdict + Grafana symptom map  
- [x] RESEARCH_LOG campaign entry  

**Campaign closed (audit phase):** 2026-07-19 — see `REPORT_CONSOLIDATED.md`.
