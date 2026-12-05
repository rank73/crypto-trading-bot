# S4 — Parallel Soaks (Sacred, CapV2, GRC, RTHI, Breakout)

**As of:** 2026-07-22T20:31Z (live `/proc` + status JSON snapshot)  
**Verdict:** **degraded** (inventory complete; no parallel arm blocks Champion SOT; Sacred equity-drift accounting + CapV2/GRC host CPU tax remain the main parallel-fleet issues)  
**Agent:** S4  
**Scope:** Parallel soaks purpose × health only — not Champion economic integrity (→ S1) or Grafana panel truth (→ S2).  
**Method:** Read-only. Seed PIDs from `00_ORCHESTRATOR.md` re-verified against `/proc` + status `process_pid` + pid files.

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

Sources: root `AGENTS.md`, campaign `00_ORCHESTRATOR.md`, program spine.

---

## Process inventory (live)

Evidence bases: `logs/paper_status/*.pid` + worktree pid files; `/proc/<pid>/status|stat`; status `process_pid` / `written_at`; `/proc/net/tcp` LISTEN; cwd resolved via `/proc/<pid>/cwd` directory contents (binary cmdline/environ unreadable in this agent env).

| Role | PID | Alive | CWD (logical) | Config / arm | Port | RSS | Avg CPU* | Soak start (status) |
|------|----:|:-----:|---------------|--------------|-----:|----:|---------:|---------------------|
| **Champion main** | **340152** | yes | SOT repo (`crypto-trading-bot-clean`) | `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` · `champion_bc72h_progress_dynamic` | — | ~0.39 GiB | ~1.3%† | process ~25h (status PID match) |
| **Metrics exporter (Champ+Sacred)** | **14537** | yes | SOT repo | `champion_prometheus_exporter` · log path still `data-mount` | **:9101** LISTEN | ~0.24 GiB | **~16%** | since ~Jul20 (pid file) |
| **Sacred main** | **14526** | yes | SOT repo | `experiments/configs/max_volume.yaml` · `arm=sacred` | (via :9101) | ~0.18 GiB | ~1.7% | `soak_started_at` 2026-07-20T06:15Z (cumul from Jul1) |
| **CapV2 main** | **16474** | yes | `.../worktrees/.../champion-scalp-1m` | `paper_stoch_minimal_v1_micro_15m_capacity_v2.yaml` · `champion_micro_15m_cap_v2` | — | ~0.82 GiB | **~12.2%** | 2026-07-10T16:28Z |
| **CapV2 exporter** | **16472** | yes | CapV2 worktree | capacity_v2 exporter | **:9103** LISTEN | ~0.16 GiB | ~0.03% | last log start 2026-07-20 |
| **GRC main** | **16493** | yes | `.../worktrees/.../grc-bear-spot` | `grc_bear_spot_v0.yaml` · `grc_bear_spot` | — | ~0.82 GiB | **~12.2%** | 2026-07-12T19:11Z |
| **GRC exporter** | **16821** | yes | GRC worktree | soak exporter → GRC status | **:9104** LISTEN | ~0.16 GiB | ~0.01% | last log start 2026-07-20 |
| **RTHI main** | **16603** | yes | `.../worktrees/.../opportunity-perception-rthi` | `paper_rthi_witness_soak.yaml` · `champion_rthi_witness` | — | ~0.26 GiB | ~0.36% | 2026-07-20T06:16Z |
| **RTHI exporter** | **16617** | yes | RTHI worktree | `scripts/rthi_exporter.py` | **:9102** LISTEN | ~0.16 GiB | ~0.03% | pid file; LISTEN verified |
| **Breakout main** | **455493** (stale status) | **no** | worktree present | `breakout_dual_tf_v1` | **:9105** **DOWN** | — | — | status `updated_at` 2026-07-14T14:38Z |

\*Avg CPU ≈ `(utime+stime)/HZ / process_age_seconds` from `/proc/<pid>/stat` + `/proc/uptime` (HZ=100). Snapshot-level lifetime average, not instantaneous `top`.  
†Champion process is younger (~25h wall) than CapV2/GRC (~2.6d) — not directly comparable absolute CPU seconds.

**Ports (`/proc/net/tcp` hex):** `238D`=9101, `238E`=9102, `238F`=9103, `2390`=9104 LISTEN on `0.0.0.0`. **No `2391` (9105).** Established sockets from docker bridge (`172.18.0.x`) → 9101–9104 → scrapes active.

**Host load (parallel-soak context):** `/proc/loadavg` **2.72 9.18 6.38**; MemAvailable ~**50 GiB** / 64 GiB; swap not sampled as pressure. Memory free; **5/15-min load elevated** with CapV2+GRC ~12% each + :9101 exporter ~16% avg.

**udisks note:** exporter log stack traces still cite `./scripts/champion_prometheus_exporter.py`. Same volume as current `data-mount` mount (orchestrator rule). Status files writable under `data-mount`.

---

## Purpose × health matrix

| Arm | Purpose | Process | Status age | Exporter port | Equity drift | Open / closed | Harness | Health | Notes |
|-----|---------|:-------:|:----------:|:-------------:|-------------:|--------------:|:-------:|:------:|-------|
| Champion | **SOT** | 340152 | ~0–1 min | :9101 | **0.00** | **4 / 39** | True | see S1 | Not scored as parallel arm |
| Sacred | Comparator | **14526** | ~0–1 min | :9101 `arm=sacred` | **−403.65** | **4 / 92** | **False** | **degraded** | Drift = deployed notional; trading actively |
| CapV2 | Research | **16474** | ~0–1 min | :9103 UP | **0.00** | **0 / 56** | True | **degraded** | Empty book; last RT 2026-07-21; no 20260722 signal file |
| GRC | Research | **16493** | ~0–1 min | :9104 UP | **0.00** | **3 / 7** | True | **healthy*** | 3 BTC longs ages ~48–54h; structure ready |
| RTHI | Research | **16603** | ~0–1 min | :9102 UP | **0.00** | **0 / 0** | False (witness) | **healthy** | Opportunities live Jul22; entries intentionally 0 |
| Breakout | Research / off | dead | **~8d stale** | :9105 DOWN | n/a | empty | n/a | **inactive** | Expected |

\*GRC “healthy” as research ops (process + drift 0 + structure telemetry), not as an economic edge claim.

---

## Findings

### F-S4-001 — Full parallel inventory matches seed; all expected arms accounted for

- **Severity:** info  
- **Claim:** Seed orchestrator PIDs for Sacred, CapV2, GRC, RTHI, :9101 exporter are **live and PID-matched** to status files; Breakout remains down.  
- **Evidence:**  
  - Sacred: pid file + status `process_pid: 14526` = live `/proc/14526`  
  - CapV2: `champion_micro_15m_cap_v2.pid` / status **16474** live; exporter **16472**  
  - GRC: status `process_pid: 16493` live; exporter **16821**  
  - RTHI: `rthi_witness.pid` / status **16603** live; exporter **16617**  
  - Breakout: status PID **455493** — `/proc/455493` **absent**; no :9105  
- **Impact:** Parallel fleet map is trustworthy for CONS; no mystery arms.  
- **Recommended action:** None (inventory complete).

### F-S4-002 — Sacred equity_drift ≈ −$403.65 equals deployed notional (accounting model, not crash)

- **Severity:** P1 (observability / comparator honesty — **not** Champion P0)  
- **Claim:** Sacred `equity_drift_usd: -403.6527` equals `deployed_entry_notional: 403.6527` because Sacred uses **non-harness** equity model (`harness_execution_path: false`, `equity_source: cash_plus_deployed_mark`, `deployed_mark_notional: 0.0`). Expected equity includes deployed capital; reported balance path does not mark deployed → permanent drift ≈ open-book entry notional.  
- **Evidence (live `logs/paper_status/sacred_status.json` ~2026-07-22T20:30Z):**  
  - `equity_drift_usd: -403.6527`  
  - `deployed_entry_notional: 403.6527`  
  - `deployed_mark_notional: 0.0`  
  - `expected_equity: 10506.7694` vs `total_balance: 10103.1167`  
  - `ledger_status_drift: false`, `ledger_status_drift_usd: 0.0` (realized ledger↔status **agree**)  
  - 4 open legs (BTC long, ETH long, SOL long, SOL short) × ~$100–101 notional each  
  - Prior Jul19 audit saw same pattern at −$603 (then 6 open); magnitude tracks open book, not a progressive accounting bug  
- **Impact:** Grafana Sacred equity-drift panels look “broken” despite a live healthy comparator process; risk of conflating with Champion drift gates or treating Sacred as failed economics.  
- **Recommended action (owner order only):** (a) annotate Sacred dashboard “drift expected under legacy equity model”; (b) optional later fix `deployed_mark_notional` / harness path **without** promoting Sacred to peer economics; (c) **never** use Sacred equity_drift in Champion kill criteria.

### F-S4-003 — Sacred healthy-as-comparator; still volume thrash; **comparator only**

- **Severity:** P2  
- **Claim:** Sacred is **ops-alive and producing multi-market volume** suitable as a max_volume comparator; sample is noisy (duplicate_side thrash, connector noise). **Not** a promotion peer.  
- **Evidence:**  
  - Process alive; status fresh; kill switch OFF  
  - Realized **+$105.41**, balance **$10,103.12**, 4 open, 92 closed  
  - Session: `entries_opened: 10`, `exits_triggered: 11`, last RT `2026-07-22T18:56:05Z` (`take_profit`)  
  - `rejections_duplicate_side: 59414` (≈all session rejections)  
  - Ops cumulative `connector_errors: 953`, session metrics `connector_errors: 0`, `loop_errors: 0`  
  - Micro OFF; `signal_timeframe: 1m` (by design for max_volume)  
  - `harness_execution_path: false` — different execution model than Champion  
  - Note: status field `economic_subject: "champion_soak"` is **mislabeling** for Sacred arm (should not imply Sacred is Champion economic subject) — presentation hygiene only  
- **Impact:** Useful volume comparator; **forbidden** as economic peer / promotion gate.  
- **Recommended action:** Keep purpose labeling strict in Grafana/nav; fix `economic_subject` string if/when Sacred status writer is touched (not during audit).

### F-S4-004 — CapV2 ops-up but research sample idle-tax (empty book, no Jul22 signals)

- **Severity:** P2 (research-only)  
- **Claim:** Capacity V2 is **ops-healthy** (process, status freshness, equity_drift 0, :9103 UP) but **currently non-productive as a trade sample** — empty book, last round-trip yesterday, no 2026-07-22 signal file. Still pays ~12% CPU + ~0.8 GiB RSS.  
- **Evidence:**  
  - PID **16474**; status `written_at` 2026-07-22T20:30Z; `equity_drift_usd: 0.0`; harness **true**  
  - Open **0**, closed **56**, realized **+$8.85**  
  - `last_round_trip_at: 2026-07-21T17:58:01Z` (`stop_loss`)  
  - `paper_rich/.../paper_signals_2026072{0,1}.jsonl` present; **no `20260722`** at snapshot  
  - Session: 17 unique 15m signals, 17 entries opened historically this session; rejections dominated by `short_trading_disabled` (42)  
  - Exporter **16472** :9103 LISTEN; log last start 2026-07-20  
- **Impact:** Grafana CapV2 panels flat/idle; **not** a Champion integrity issue. Host still pays full research process tax.  
- **Recommended action:** Owner decision: leave idle research running, or stop CapV2 to free CPU/RAM for Champion — **do not auto-stop in audit**.

### F-S4-005 — GRC bear spot research ops healthy; long book held; low signal rate

- **Severity:** info  
- **Claim:** GRC research soak is alive with zero equity drift, structure telemetry present, 3 open BTC longs.  
- **Evidence:**  
  - PID **16493**; config `grc_bear_spot_v0.yaml`; status age ~1 min  
  - `grc_structure.ready: true`, `structure_trend: ranging`, support/resistance populated  
  - Open **3** × BTC long, ages **~48–54h**, unrealized ~+$12.15, realized **+$43.06**, drift **0.00**, harness **true**  
  - Session: only **3** unique 15m signals / 3 entries; `last_exit_reason: stale_restored_purge`; no session round-trip timestamp  
  - Ops: `connector_errors: 45`, `loop_errors: 7` (cumulative counters)  
  - Exporter **16821** :9104 LISTEN  
- **Impact:** Fine as structure research; must not enter Champion promotion narrative. Long holds → path-dependent sample.  
- **Recommended action:** None required for audit; optional later sample review only if owner wants GRC research story (out of scope).

### F-S4-006 — RTHI witness healthy as research (no economic book)

- **Severity:** info  
- **Claim:** RTHI witness performs its design role: opportunity perception without entries.  
- **Evidence:**  
  - PID **16603**; config `paper_rthi_witness_soak.yaml`; status fresh  
  - `rthi_witness.enabled: true`; session_total opportunities **202**; last event `2026-07-22T20:00:00` (`rsi_approach_os`)  
  - VSP-014 advisory_only, auto_entry false; paper_rich has **20260722** opportunities + signals files  
  - `entries_attempted/opened: 0`, closed **0**, equity_drift **0**, kill OFF  
  - `harness_execution_path: false` expected for witness  
  - Exporter **16617** :9102 LISTEN; log shows past BrokenPipeError (non-fatal scrape client disconnects)  
- **Impact:** Clean separation from Champion economics; good research telemetry.  
- **Recommended action:** Leave running; BrokenPipe cosmetic unless Prometheus target flaps (S2).

### F-S4-007 — Breakout dual-TF inactive (expected)

- **Severity:** info  
- **Claim:** Breakout soak is down; status file is a **zombie snapshot**, not a live process.  
- **Evidence:**  
  - Status `process_pid: 455493`, `updated_at: 2026-07-14T14:38:10Z`  
  - `/proc/455493` **does not exist**  
  - No LISTEN on **:9105** (`2391` absent from `/proc/net/tcp`)  
  - Worktree `breakout-momentum-v1` present  
- **Impact:** Prometheus job for breakout may show DOWN (expected noise).  
- **Recommended action:** Ignore for Champion; optional silence DOWN alert if it pages (S2/S6).

### F-S4-008 — Resource contention: CapV2 + GRC still Champion-class CPU tax; :9101 exporter heavy

- **Severity:** P1 (ops / host capacity risk to SOT)  
- **Claim:** Two research soaks (CapV2, GRC) each consume ~**0.8 GiB RSS** and ~**12% average CPU**, and the shared Champ+Sacred exporter averages ~**16% CPU**. Combined with 5/15-min loadavg ~6–9, this is material host tax even with free RAM. CapV2 is currently **idle research** (F-S4-004) still paying full process tax.  
- **Evidence:**  
  - RSS: CapV2 16474 ~839 MB; GRC 16493 ~838 MB; Champion 340152 ~397 MB; Sacred ~185 MB; RTHI ~270 MB; exporters ~160–241 MB  
  - Lifetime avg CPU: CapV2 ~12.2%; GRC ~12.2%; exporter 14537 ~16%; Sacred ~1.7%; RTHI ~0.36%  
  - `/proc/loadavg` 2.72 / **9.18** / **6.38** at snapshot  
  - MemAvailable ~50 GiB → **not** OOM-bound; **CPU/scheduling** is the concern  
- **Impact:** May contribute to Champion loop latency / API fairness under load spikes; hard to attribute without S1/S6 correlation.  
- **Recommended action:** Owner prioritization: (1) stop or nice CapV2 if research idle; (2) keep GRC only if actively reviewed; (3) never kill Champion/Sacred without order; (4) consider cgroup/CPU affinity if multi-soak is permanent — **audit does not execute stops**.

### F-S4-009 — Parallel exporters UP (9102–9104); :9105 intentional down

- **Severity:** info  
- **Claim:** Parallel arm metrics endpoints are listening and being scraped; Breakout :9105 is the only intentional down among 9101–9105.  
- **Evidence:**  
  - `/proc/net/tcp` LISTEN 0.0.0.0:**9101–9104**  
  - Established docker→exporter sockets on those ports  
  - Pid files / status match live exporter PIDs  
  - Direct HTTP to localhost blocked in this agent environment; scrape presence substitutes  
- **Impact:** S2 can treat 9102–9104 as UP unless Prometheus target health disagrees.  
- **Recommended action:** S2 confirm `up` series / targets API; no restart from S4.

### F-S4-010 — udisks path alias on long-lived exporter (ops debt, not dual-repo)

- **Severity:** P2  
- **Claim:** Metrics exporter still runs from argv/log path under **`data-mount`** while the live mount is **`data-mount`** — same LUKS volume, different udisks label.  
- **Evidence:**  
  - `metrics_exporter.log` stack: `./scripts/champion_prometheus_exporter.py`  
  - Current mount (Champion mountinfo): `<local-data-dir>`  
  - Status writes succeed under `data-mount` paths  
- **Impact:** Restart-after-remount risk; path confusion in audits. Does not imply two separate Champion trees.  
- **Recommended action:** Owner post-audit restart of exporter (and optionally soaks) under current mount name — **not during audit**.

---

## Sacred comparator verdict (explicit)

| Check | Result |
|-------|--------|
| Process alive | **Yes** PID 14526 |
| Status PID matches live | **Yes** |
| Status freshness | **Yes** (sub-minute) |
| Config | `max_volume.yaml` |
| Trading | **Yes** — 4 open, last RT 2026-07-22T18:56Z TP |
| Ledger↔status realized | **Agree** |
| Equity drift ~0 | **No** (−403.65 = deployed notional by design of equity model) |
| Harness path | **False** |
| Fit as comparator | **Yes, degraded presentation** |
| Fit as economic peer / promotion gate | **No — forbidden** |

**Verdict:** Sacred is **healthy enough as a volume comparator process**, **degraded as a clean Grafana equity story**. Do not treat equity_drift or Sacred PnL as Champion judgment.

---

## Open questions

1. Is CapV2 intentionally left running empty (cost accepted), or should it be stopped until the micro-capacity hypothesis is actively reviewed?  
2. Should Sacred equity model be fixed for dashboard hygiene, or permanently annotated as “drift expected”?  
3. Any owner desire to silence Prometheus `breakout_dual_tf_soak` DOWN alerts?  
4. Correlate 5/15-min loadavg spikes with Champion `loop_errors` / status age (S1 + S6).  
5. Is Sacred status `economic_subject: "champion_soak"` intentional inheritance or a labeling bug? (Presentation only — does not change binding purpose.)

---

## Cross-links

| ID | Topic |
|----|--------|
| **S1** | Champion process & economics (SOT health; drift 0 here is contrast to Sacred) |
| **S2** | Grafana/Prom truth for sacred drift panels, 9102–9105 targets, BrokenPipe noise |
| **S5** | Do not mix Sacred/CapV2/GRC ledgers into Champion sample contamination windows |
| **S6** | Watchdog coverage of worktree soaks; connector_errors on Sacred/GRC; udisks restart plan |
| **S0** | Process map seed validated; RSS/CPU extended |

---

## One-liner inventory (for CONS)

| Arm | One-liner |
|-----|-----------|
| **Champion** | SOT PID 340152 · drift 0 · 4 open / 39 closed · :9101 |
| **Sacred** | Comparator PID 14526 · **drift −$403.65 = notional** · 4 open / 92 closed · trading · **not peer** |
| **CapV2** | Research PID 16474 · drift 0 · **0 open** · last RT Jul21 · **~12% CPU idle tax** · :9103 UP |
| **GRC** | Research PID 16493 · drift 0 · 3 BTC longs · structure OK · **~12% CPU** · :9104 UP |
| **RTHI** | Research witness PID 16603 · 0 entries by design · opportunities live Jul22 · :9102 UP |
| **Breakout** | **Inactive** · status zombie Jul14 · :9105 DOWN (expected) |

**Top issues for CONS:** (1) Sacred equity_drift accounting mismatch (P1 presentation), (2) CapV2+GRC CPU tax vs idle/low-signal research (P1 host), (3) CapV2 empty-book idle research (P2), (4) udisks path debt on exporter (P2).
