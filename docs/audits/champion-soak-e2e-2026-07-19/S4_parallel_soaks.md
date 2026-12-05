# S4 — Parallel Soaks (Sacred, CapV2, GRC, RTHI, Breakout)

**As of:** 2026-07-19T10:30Z (live `/proc` + status JSON snapshot)  
**Verdict:** **degraded** (all research/comparator arms inventory-complete; none block Champion SOT; Sacred accounting drift + CapV2 signal stall + multi-soak CPU load are the main parallel-arm issues)  
**Agent:** S4  
**Scope:** Parallel soaks only — not Champion economic integrity (→ S1) or Grafana panel truth (→ S2).

---

## Purpose classification (binding)

| Arm | Purpose | Economic peer of Champion? |
|-----|---------|----------------------------|
| **Champion** (`champion_bc72h_progress_dynamic`) | **Sole live economic SOT** | — |
| **Sacred** (`sacred` / `max_volume`) | **Comparator only** — multi-market volume baseline | **No** — never promotion gate |
| **Capacity V2** (`champion_micro_15m_cap_v2`) | **Research-only** — micro 15m capacity experiment | **No** |
| **GRC bear spot** (`grc_bear_spot`) | **Research-only** — GRC structure sleeve | **No** |
| **RTHI witness** (`champion_rthi_witness`) | **Research-only** — opportunity perception / witness | **No** |
| **Breakout dual-TF** (`breakout_dual_tf_v1`) | **Research-only / inactive** | **No** |

Sources: root `AGENTS.md`, `monitoring/README.md`, `docs/audits/champion-soak-e2e-2026-07-19/00_ORCHESTRATOR.md`.

---

## Process inventory (live)

Evidence bases: `logs/paper_status/*.pid` + worktree pid files, `/proc/<pid>/status|stat|cwd`, status `process_pid` / `written_at`, `/proc/net/tcp` LISTEN on 9101–9104 (9105 absent).

| Role | PID | Alive | CWD | Config / arm | Port | RSS (approx) | Avg CPU* | Soak start (status) |
|------|----:|:-----:|-----|--------------|-----:|-------------:|---------:|---------------------|
| **Champion main** | **495496** | yes | `<project-root>/crypto-trading-bot-clean` | `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` · `champion_bc72h_progress_dynamic` | — | ~1.10 GiB | ~12% | 2026-07-14T16:57Z |
| **Metrics exporter (Champ+Sacred)** | **480605** | yes | same (SOT repo) | `champion_prometheus_exporter` · log: `sacred=on` since 2026-07-14 | **:9101** LISTEN | ~0.24 GiB | ~13%† | exporter log 2026-07-14T16:48Z |
| **Sacred main** | **10712** | yes | SOT repo | `experiments/configs/max_volume.yaml` · `arm=sacred` | (via :9101) | ~0.15 GiB | ~1.4% | 2026-07-01T06:35Z |
| **CapV2 main** | **10865** | yes | `.../worktrees/.../champion-scalp-1m` | `paper_stoch_minimal_v1_micro_15m_capacity_v2.yaml` · `champion_micro_15m_cap_v2` | — | ~1.41 GiB | ~12% | 2026-07-10T16:28Z |
| **CapV2 exporter** | **10862** | yes | CapV2 worktree | `capacity_v2` exporter | **:9103** LISTEN | ~0.11 GiB | low | log last start 2026-07-12 |
| **GRC main** | **10802** | yes | `.../worktrees/.../grc-bear-spot` | `grc_bear_spot_v0.yaml` · `grc_bear_spot` | — | ~1.40 GiB | ~12% | 2026-07-12T19:11Z |
| **GRC exporter** | **10825** | yes | GRC worktree | soak exporter → GRC status | **:9104** LISTEN | ~0.11 GiB | low | log last start 2026-07-12 |
| **RTHI main** | **474253** | yes | `.../worktrees/.../opportunity-perception-rthi` | `paper_rthi_witness_soak.yaml` · `champion_rthi_witness` | — | ~0.19 GiB | ~0.4% | 2026-07-14T15:27Z |
| **RTHI exporter** | **10963** | yes | RTHI worktree | `scripts/rthi_exporter.py` | **:9102** LISTEN | ~0.11 GiB | low | pid file; scrape conns active |
| **Breakout main** | **455493** (status) | **no** | `.../breakout-momentum-v1` (worktree present) | `breakout_dual_tf_v1` | **:9105** **DOWN** | — | — | status stale 2026-07-14T14:38Z |

\*Avg CPU ≈ `(utime+stime)/HZ / wall_seconds` from `/proc/<pid>/stat` + `/proc/uptime` (HZ=100). Snapshot-level estimate, not `top` instantaneous.  
†Exporter 480605 has very high cumulative `utime` and huge `minflt` — scrapes + SoakAPI; material host cost.

**Cmdline note:** `/proc/*/cmdline` is null-separated binary and not readable via text tools here. Identity verified via **status `process_pid` match + alive `/proc` + cwd + config_path + pid files**.

**Prometheus scrape map** (`monitoring/prometheus.yml`): 9101 champion_soak, 9102 rthi_witness, 9103 capacity_v2, 9104 grc_bear_spot, 9105 breakout (expected down). Live `/proc/net/tcp`: LISTEN on **9101–9104**; **no 9105**. Active established connections from docker bridge (`172.18.0.x`) to 9101–9104 → scrapes reaching exporters.

**Host load (parallel-soak context):** `/proc/loadavg` **6.34 3.82 2.52**; MemAvailable ~**31 GiB** / 64 GiB; swap **0**. Memory pressure low; **CPU load elevated** with three ~1.1–1.4 GiB harness mains (Champion + CapV2 + GRC) each ~12% avg CPU.

---

## Purpose × health matrix

| Arm | Purpose | Process | Status age | Exporter port | Equity drift | Open / closed | Harness path | Health | Notes |
|-----|---------|:-------:|:----------:|:-------------:|-------------:|--------------:|:------------:|:------:|-------|
| Champion | **SOT** | 495496 | ~0–1 min | :9101 | 0 (seed/S1) | 3 open / 32 | True | see S1 | Not scored here |
| Sacred | Comparator | **10712** | ~0–1 min | :9101 `arm=sacred` | **−603.87** | **6 / 79** | **False** | **degraded** | Drift = deployed notional; alive & trading |
| CapV2 | Research | **10865** | ~0–1 min | :9103 UP | **0.00** | **0 / 37** | True | **degraded** | Book empty; last RT 2026-07-17; no Jul18–19 signal files |
| GRC | Research | **10802** | ~0–1 min | :9104 UP | **0.00** | **4 / 3** | True | **healthy*** | *holds 4 longs ages 65–156h; low session signal rate |
| RTHI | Research | **474253** | ~0–1 min | :9102 UP | **0.00** | **0 / 0** | False (witness) | **healthy** | Opportunity stream live; entries intentionally 0 |
| Breakout | Research / off | dead | **~5d stale** | :9105 DOWN | n/a | empty | n/a | **inactive** | Expected; zombie status only |

\*GRC “healthy” as research ops (process + drift 0 + structure field present), not as an economic edge claim.

---

## Findings

### F-S4-001 — Sacred process alive; PID 10712 verified; comparator not zombie

- **Severity:** info  
- **Claim:** Sacred is a **live trading process**, not a stale status file. Seed concern “verify whether main is actually trading” is resolved: alive and open book updating.  
- **Evidence:**  
  - `logs/paper_status/sacred.pid` = `10712`  
  - `sacred_status.json`: `process_pid: 10712`, `written_at: 2026-07-19T10:30:35Z`, `arm: sacred`, `config_path: experiments/configs/max_volume.yaml`  
  - `/proc/10712/status` State=S, Name=python3, VmRSS≈157 MB  
  - `/proc/10712/cwd` → SOT repo (`crypto-trading-bot-clean`)  
  - Open 6 legs (BTC/ETH/SOL long+short mix), ages ~6–20h; last round-trip `2026-07-18T16:03:51Z` (`stop_loss`)  
  - Realized PnL **+$67.76**, balance **$10,069.04**, kill switch OFF  
- **Impact:** Comparator volume sample continues; Grafana Sacred dashboard has a real arm to scrape.  
- **Recommended action:** None for process; keep labeled **comparator only**.

### F-S4-002 — Sacred equity_drift ≈ −$603 equals deployed notional (accounting model, not crash)

- **Severity:** P1 (observability / comparator honesty — **not** Champion P0)  
- **Claim:** `equity_drift_usd: -603.8704` equals `deployed_entry_notional: 603.8704` because Sacred runs **non-harness** accounting (`harness_execution_path: false`, `equity_source: cash_plus_deployed_mark`, `deployed_mark_notional: 0.0`). Expected equity counts deployed capital; reported equity does not → permanent drift ≈ open book notional.  
- **Evidence:**  
  - `logs/paper_status/sacred_status.json` fields above  
  - `ledger_status_drift: false`, `ledger_status_drift_usd: -0.0` (ledger↔status realized agree)  
  - Seed orchestrator flag #4 matches live numbers  
  - Exporter `:9101` log line: `sacred=on` (last restart 2026-07-14) — Grafana will show this drift  
- **Impact:** Sacred Overview panels look “broken” (~$600 hole) despite healthy process; risk of misreading comparator as failed economics or conflating with Champion drift gates.  
- **Recommended action (owner order only):** (a) document on Sacred dashboard that drift is expected under legacy equity model; (b) optional later: mark-to-market `deployed_mark_notional` or harness path for sacred **without** making Sacred a peer promotion gate; (c) never use Sacred equity_drift in Champion kill criteria.

### F-S4-003 — Sacred healthy-as-comparator with caveats (volume thrash + connector noise)

- **Severity:** P2  
- **Claim:** As a **max_volume comparator**, Sacred is **ops-alive and producing volume**, but sample quality is noisy (duplicate_side thrash, connector error count).  
- **Evidence:**  
  - Session: `entries_opened: 51`, `exits_triggered: 50`, `signals_unique_15m: 1142`  
  - `rejections_duplicate_side: 148200` (~all rejections)  
  - Ops counters: `connector_errors: 953`, `loop_errors: 2`  
  - Micro confirmation **off**; signal_timeframe **1m** (by design for max_volume)  
  - `harness_execution_path: false` — different execution model than Champion  
- **Impact:** Useful for “how much raw volume does legacy ensemble fire?”; **not** for SL/TP edge comparison to Champion.  
- **Recommended action:** Keep purpose labeling strict; if connector_errors climb, investigate exchange/public API path in S6 — do not restart during audit.

### F-S4-004 — CapV2 process + exporter up; economic/signal activity stalled since ~2026-07-17

- **Severity:** P2 (research-only)  
- **Claim:** Capacity V2 soak is **ops-healthy** (process, status freshness, equity_drift 0, exporter :9103) but **research sample is idle** — empty book, no new signal files after 2026-07-17.  
- **Evidence:**  
  - PID **10865** alive; cwd `champion-scalp-1m`; status `written_at` 2026-07-19T10:30Z  
  - `equity_drift_usd: 0.0`, `harness_execution_path: true`, open **0**, closed **37**, realized **+$4.52**  
  - `ops_counters.last_round_trip_at: 2026-07-17T11:38:04Z` (`take_profit`)  
  - `logs/paper_rich/champion_micro_15m_cap_v2/` has daily files through **20260717** only (no 0718/0719)  
  - Exporter PID **10862**, `:9103` LISTEN, Prometheus job `capacity_v2_soak`  
- **Impact:** Grafana CapV2 panels may look flat/idle; not a Champion integrity issue. Research hypothesis on micro capacity is not accumulating new trades.  
- **Recommended action:** Owner decision whether to leave idle research running (CPU ~12% + 1.4 GiB) or stop CapV2 to free resources for Champion — **do not auto-restart/stop in audit**.

### F-S4-005 — GRC bear spot healthy ops; long book held; research-only

- **Severity:** info  
- **Claim:** GRC research soak is alive with zero equity drift, structure telemetry present, 4 open BTC longs.  
- **Evidence:**  
  - PID **10802**; config `grc_bear_spot_v0.yaml`; status age ~1 min  
  - `grc_structure.ready: true`, `structure_trend: bear_trend`, support/resistance populated  
  - Open 4 × BTC long, ages **~65–156h**, unrealized ~+$18, realized +$28.78, drift **0.00**, harness **true**  
  - Session: only **4** unique 15m signals; last_exit_reason historical `stale_restored_purge`  
  - Exporter **10825** :9104 LISTEN  
- **Impact:** Fine as structure research; must not enter Champion promotion narrative. Long holds mean sample is path-dependent, not high-turnover.  
- **Recommended action:** None required for audit; optional later sample review if owner wants GRC edge story (out of scope).

### F-S4-006 — RTHI witness healthy as research (no economic book)

- **Severity:** info  
- **Claim:** RTHI witness is performing its design role: opportunity perception without entries.  
- **Evidence:**  
  - PID **474253**; config `paper_rthi_witness_soak.yaml`; status fresh  
  - `rthi_witness.enabled: true`; session_total opportunities **380**; last event `2026-07-19T10:15:00`  
  - VSP-014 advisory_only, auto_entry false; paper_rich has **20260719** opportunities + signals files  
  - `entries_attempted/opened: 0`, closed **0**, equity_drift **0**, kill OFF  
  - `harness_execution_path: false` expected for witness  
  - Exporter **10963** :9102 LISTEN; log shows past BrokenPipeError on scrape (non-fatal)  
- **Impact:** Clean separation from Champion economics; good research telemetry.  
- **Recommended action:** Leave running; BrokenPipe on exporter is cosmetic unless Prometheus target flaps (S2).

### F-S4-007 — Breakout dual-TF inactive (expected)

- **Severity:** info  
- **Claim:** Breakout soak is down; status file is a **zombie snapshot**, not a live process.  
- **Evidence:**  
  - Status `process_pid: 455493`, `updated_at: 2026-07-14T14:38:10Z`  
  - `/proc/455493` **does not exist**  
  - No LISTEN on **:9105**  
  - Worktree `breakout-momentum-v1` present; soak log nearly empty  
  - `monitoring/README.md`: often down; removed from overview nav  
- **Impact:** Prometheus job `breakout_dual_tf_soak` may show DOWN (expected noise).  
- **Recommended action:** Ignore for Champion; optional remove scrape job or silence alert if it pages (S2/S6).

### F-S4-008 — Resource contention: CapV2 + GRC ≈ Champion-class CPU/RSS each

- **Severity:** P1 (ops / host capacity risk to SOT)  
- **Claim:** Two research soaks (CapV2, GRC) each consume roughly **Champion-class memory (~1.4 GiB) and ~12% average CPU**, plus Champion itself and a heavy :9101 exporter (~13% avg). Host loadavg ~**6.3** — contention risk for Champion loop latency / API fairness, even with free RAM.  
- **Evidence:**  
  - RSS: CapV2 10865 ~1.41 GiB; GRC 10802 ~1.40 GiB; Champion 495496 ~1.10 GiB; Sacred ~0.15 GiB; RTHI ~0.19 GiB  
  - CPU lifetime averages ~12% each for CapV2, GRC, Champion (see inventory table)  
  - `/proc/loadavg` 6.34 / 3.82 / 2.52 at snapshot  
  - MemAvailable ~31 GiB → **not** OOM-bound; **CPU/scheduling** is the concern  
  - CapV2 currently **idle research** (F-S4-004) still paying full process tax  
- **Impact:** May contribute to Champion loop stalls, elevated connector errors, or delayed status writes under load spikes; hard to attribute without S1/S6 correlation.  
- **Recommended action:** Owner prioritization: (1) stop or nice CapV2 if research idle; (2) keep GRC only if actively reviewed; (3) never kill Champion/Sacred without order; (4) consider cgroup/CPU affinity if multi-soak is permanent — **audit does not execute stops**.

### F-S4-009 — Exporters for parallel arms are UP (9102–9104); metrics sample via scrape path

- **Severity:** info  
- **Claim:** Parallel arm metrics endpoints are listening and being scraped; no dead exporters for CapV2/GRC/RTHI. Breakout :9105 is the only intentional down.  
- **Evidence:**  
  - `/proc/net/tcp` LISTEN 0.0.0.0:**9101–9104**  
  - Established docker→exporter sockets on those ports  
  - Pid files match live PIDs for CapV2/GRC/RTHI exporters  
  - Direct HTTP curl from this agent environment failed (tool TLS upgrade / localhost policy); scrape presence is the live substitute  
- **Impact:** S2 can treat 9102–9104 as UP unless Prometheus target health says otherwise.  
- **Recommended action:** S2 confirm `up` series / target API; no restart needed from S4.

---

## Sacred comparator verdict (explicit)

| Check | Result |
|-------|--------|
| Process alive | **Yes** PID 10712 |
| Status PID matches live | **Yes** |
| Status freshness | **Yes** (sub-minute) |
| Config | `max_volume.yaml` |
| Trading | **Yes** — 6 open, RT on 2026-07-18 |
| Ledger↔status realized | **Agree** |
| Equity drift ~0 | **No** (−603.87 by design of equity model) |
| Harness path | **False** |
| Fit as comparator | **Yes, degraded presentation** |
| Fit as economic peer / promotion gate | **No — forbidden** |

**Verdict:** Sacred is **healthy enough as a volume comparator process**, **degraded as a clean Grafana equity story**. Do not treat equity_drift or Sacred PnL as Champion judgment.

---

## Open questions

1. Is CapV2 intentionally left running empty (cost accepted), or orphaned after Jul 17 last TP?  
2. Should Sacred equity model be fixed for dashboard hygiene, or permanently annotated as “drift expected”?  
3. Any owner desire to silence Prometheus `breakout_dual_tf_soak` DOWN alerts?  
4. Correlate loadavg spikes with Champion `loop_errors` / status age (S1 + S6).

---

## Cross-links

| ID | Topic |
|----|--------|
| **S1** | Champion process & economics (SOT health) |
| **S2** | Grafana/Prom truth for sacred drift panels, 9102–9105 targets |
| **S5** | Do not mix Sacred/CapV2/GRC ledgers into Champion sample contamination windows |
| **S6** | Watchdog coverage of worktree soaks? connector_errors on Sacred/GRC |
| **S0** | Process map seed validated + extended with RSS/CPU |

---

## Ranked backlog (outside Champion)

| Pri | ID | Item | Owner action (not executed) |
|----:|----|------|------------------------------|
| **P1** | F-S4-002 | Sacred equity_drift ≈ −notional confuses comparator dashboards | Annotate dashboard / optional mark-to-market later |
| **P1** | F-S4-008 | CapV2+GRC+Champion each ~1.1–1.4 GiB / ~12% CPU; loadavg ~6 | Consider stopping idle CapV2; triage multi-soak CPU |
| **P2** | F-S4-004 | CapV2 no new signals/files since 2026-07-17 | Decide keep vs stop research arm |
| **P2** | F-S4-003 | Sacred connector_errors 953 + duplicate_side thrash | Ops hygiene only; not SOT |
| info | F-S4-007 | Breakout dead / :9105 DOWN | Expected; optional scrape silence |
| info | F-S4-001/005/006 | Sacred/GRC/RTHI process inventory | No action |

---

## Reproduction commands (owner / later agents)

```bash
# PIDs + soaks
cat logs/paper_status/sacred.pid logs/paper_status/champion.pid logs/paper_status/metrics_exporter.pid
cat ../worktrees/champion-scalp-1m/logs/paper_status/champion_micro_15m_cap_v2.pid
cat ../worktrees/grc-bear-spot/logs/paper_status/grc_bear_spot.pid
cat ../worktrees/opportunity-perception-rthi/logs/paper_status/rthi_witness.pid

# Alive + status age
for p in 10712 495496 10865 10802 474253 480605 10862 10825 10963; do
  test -d /proc/$p && echo "UP $p $(tr '\0' ' ' </proc/$p/cmdline | head -c 200)" || echo "DOWN $p"
done
stat -c '%y %n' \
  logs/paper_status/sacred_status.json \
  ../worktrees/champion-scalp-1m/logs/paper_status/champion_micro_15m_cap_v2_status.json \
  ../worktrees/grc-bear-spot/logs/paper_status/grc_bear_spot_status.json \
  ../worktrees/opportunity-perception-rthi/logs/paper_status/rthi_witness_status.json

# Sacred economics keys
python3 -c "import json;s=json.load(open('logs/paper_status/sacred_status.json'));print({k:s[k] for k in ['process_pid','equity_drift_usd','deployed_entry_notional','harness_execution_path','open_positions','realized_pnl','written_at']})"

# Ports
ss -ltnp | grep -E '910[1-5]' || true
curl -s http://127.0.0.1:9101/metrics | grep -E 'champion_equity_drift|arm="sacred"' | head
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9102/metrics
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9103/metrics
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9104/metrics
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9105/metrics

# Load
cat /proc/loadavg; free -h
```

---

**S4 complete.** No soaks restarted. No configs changed.
