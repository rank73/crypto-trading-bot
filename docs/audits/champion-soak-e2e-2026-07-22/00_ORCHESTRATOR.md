# Champion Soak E2E Audit — Orchestrator Brief (refresh)

**Campaign:** `docs/audits/champion-soak-e2e-2026-07-22/`  
**Started:** 2026-07-22 ~20:28 UTC  
**Repo (agent workspace):** `.`  
**Branch:** `champion/soak` @ `aade5c1`  
**Rules:** Root `AGENTS.md` + `docs/decisions/CHAMPION_PROGRAM_SPINE.md`  
**Method:** Multi-agent S1–S6 + CONS · **read-only** (no soak restarts)

---

## Why a refresh

Prior campaigns:

| Date | Path |
|------|------|
| 2026-07-19 | `docs/audits/champion-soak-e2e-2026-07-19/` |
| 2026-07-20 | `docs/audits/champion-deep-e2e-2026-07-20/` |

This session **re-verifies live truth**, does not treat prior reports as current state. Prior P0/P1 items are seeds to re-check.

---

## CRITICAL: udisks mount naming (known, not fixed)

| Fact | Evidence |
|------|----------|
| Current mount name | `<local-data-dir>` (LUKS mapper) |
| `data-mount` | **NOT mounted** right now |
| Long-running processes | Still have `PWD` / argv paths under **`<project-root>/...`** (started under previous udisks name) |
| Live status files | Readable and fresh under **`./logs/...`** |
| Open FDs | Some processes still hold deleted/stale path aliases like `/projects/crypto-trading-bot-clean/...` |

**Agent rule:** Treat `data-mount` and `data-mount` as **the same volume under different udisks labels**. Prefer:

1. Current mount: `.`
2. If a path under `data-mount` fails, rewrite to `data-mount` and re-try.
3. Report naming as **P2/ops debt** (needs owner fix after audit), not as “two repos.”
4. Do **not** restart processes solely to “fix paths” during audit.

---

## Binding hierarchy

| Priority | Subject | Role |
|---------:|---------|------|
| **1** | Champion soak | Sole live economic SOT |
| **2** | Sacred (`max_volume`) | Comparator only |
| **3** | CapV2 / GRC / RTHI / breakout | Research-only inventory |
| **4** | H-1001 offline | Measurement gold — not live replacement |

---

## Agent roster

| ID | Domain | Output file |
|----|--------|-------------|
| S0 | Orchestrator / inventory | this file |
| S1 | Champion process & economics | `S1_champion_process_economics.md` |
| S2 | Observability Grafana/Prom | `S2_observability_grafana.md` |
| S3 | Signal path / watcher / funnel | `S3_signal_watcher_funnel.md` |
| S4 | Parallel soaks | `S4_parallel_soaks.md` |
| S5 | Ledger / contamination | `S5_ledger_contamination.md` |
| S6 | Ops resilience | `S6_ops_resilience.md` |
| CONS | Consolidation | `REPORT_CONSOLIDATED.md` |

### Deliverable format (all agents)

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

## Seed live snapshot (2026-07-22 ~20:28 UTC) — verify, do not accept blindly

### Process / ports

| Component | Evidence (seed) | Notes |
|-----------|-----------------|-------|
| **Champion main** | PID **340152**, config `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`, since Jul21 | Status `process_pid` matches; PWD still `data-mount` |
| **Sacred main** | PID **14526**, `max_volume.yaml`, since Jul20 | Comparator |
| **Metrics exporter** | PID **14537**, :9101 `--include-sacred`, argv still `data-mount` | Port UP |
| **Watchdog loop** | bash PID **14528** since Jul20, 300s; log path `data-mount` in cmdline | Active — verify it can still write |
| **Grafana webhook** | PID **14735** | Active |
| **Prometheus / Grafana** | Docker since Jul20 | :9090 / :3000 UP |
| **Cap V2** | PID 16474 worktree `champion-scalp-1m` + exporter :9103 | Research |
| **GRC** | PID 16493 worktree `grc-bear-spot` + exporter :9104 | Research |
| **RTHI** | PID 16603 worktree `opportunity-perception-rthi` + :9102 | Research |
| **Breakout :9105** | DOWN | Expected inactive |
| **Signal watcher** | **Not visible in `ps` seed** | S3 must confirm dead/missing vs hidden |

### Champion economics (seed from `champion_status.json`)

| Metric | Value |
|--------|------:|
| Arm | `champion_bc72h_progress_dynamic` |
| Balance / expected equity | **$10,049.51** |
| Realized / harness PnL | **+$39.54** |
| Unrealized | **+$9.97** |
| Equity drift | **$0.00** |
| Ledger–status drift | **false / $0** |
| Open positions | **4** longs BTC (bear_trend), ages ~17h–80h |
| Closed trades | **39** |
| Kill switch | OFF |
| Harness path | True |
| Preset / identity | `stoch_rsi_ens` · selector Stochastic only · regime bear_trend |
| Micro confirmation | ON 1m · filter_at_close · BTC reduce/pass counts |
| Live per-candle HMM birth | **false** |
| Canonical exit share | **0.1538** |
| Exit mix (counts) | trail 14 · purge 10 · TP 6 · slot 5 · manual 3 · other 1 · SL 0 · max_hold 0 |
| Funding paid (all) | **$0.00** |
| Session round-trips | **0** |

### Critical seed red flags (for agents)

1. **udisks path split** — long-lived PIDs still reference unmounted `data-mount`; open FDs may use `/projects/...` aliases. Risk: restarts, watchdog logs, exporters bind to stale paths after remount.  
2. **Signal watcher absent** from process list (was broken/unhealthy in Jul 19; “healthy” in Jul 20 deep audit — re-check).  
3. **Exit mix still trail/purge dominated** — canonical share ~15% (improved from ~9% only by more TPs; still not clean edge sample).  
4. **Funding $0** with multi-day holds — prior P1.  
5. **Silent entry / funnel honesty** — prior P0 (Jul 20); re-measure session counters.  
6. **Git dirty** with large unrelated `src/` deletions staged — do not mix into audit commits.

---

## Exit criterion

- [x] All S1–S6 written with live evidence (not copy-paste of Jul 19/20)  
- [x] Full soak inventory purpose × health  
- [x] Champion health verdict explicit  
- [x] Grafana symptom → root cause (or unknown)  
- [x] CONS ranked P0/P1/P2 backlog → `REPORT_CONSOLIDATED.md`  
- [x] RESEARCH_LOG campaign entry  

**Closed:** 2026-07-22 ~20:40 UTC · multi-agent refresh complete.

---

## Quick triage (agents)

```bash
ROOT=.
cd "$ROOT"
git status -sb
stat -c '%y %n' logs/paper_status/champion_status.json logs/paper_status/sacred_status.json
ps -ef | grep -E 'main.py|prometheus_exporter|watch_champion|paper_soak_watchdog' | grep -v grep
ss -ltnp | grep -E '910[1-5]|9090|3000'
PYTHONPATH=. python scripts/infra_health_check.py 2>/dev/null || true
python scripts/champion_signal_watcher_health.py 2>/dev/null || true
curl -s http://127.0.0.1:9101/metrics | head
```
