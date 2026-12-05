# S2 — Observability (Prometheus / Grafana / Exporters)

**As of:** 2026-07-19T10:31:00Z (approx; status `written_at` samples 10:30:16–10:30:49Z)  
**Agent:** S2  
**Verdict:** **degraded**

Stack is **up and largely scrape-capable**; Champion **economic gauges tell the truth** relative to status/ledger. Degradation is driven by: (1) correctly-red **signal watcher unhealthy**, (2) **lookout streams nearly all dead**, (3) **activity stall panels correctly flat** while exit-mix pie is **lifetime-contaminated**, (4) **Sacred drift panel red** by accounting model (alerts exclude it; dashboard does not explain), (5) **alert coverage split** Prom vs Grafana with gaps, (6) **gauge-named-`_total` + `increase()`** smell on trail-dominance rule.

> **Method note:** Agent sandbox cannot HTTP-call `127.0.0.1` / private docker IPs. Live truth reconstructed from `/proc/net/tcp` LISTEN + scrape TIME_WAIT, process `/proc/<pid>/status`, status JSON, exporter code, dashboard JSON, `alerts.yml`, Grafana `rules.yml`. Owner should reconfirm `curl -s http://127.0.0.1:9090/api/v1/targets | jq` and `curl -s http://127.0.0.1:9101/metrics | rg 'champion_(equity|equity_drift|status_age|signal_watcher|kill_switch)'`.

---

## Infrastructure snapshot

| Component | Port | Evidence | State |
|-----------|-----:|----------|-------|
| Prometheus | 9090 (`0x2382`) | LISTEN in `/proc/net/tcp`; compose service `paper_soak_prometheus` | **UP** |
| Grafana | 3000 (`0x0BB8`) | LISTEN + many ESTABLISHED local clients | **UP** |
| Champion exporter | 9101 (`0x238D`) | PID **480605** alive; log “sacred=on”; LISTEN; docker→host TIME_WAIT scrapes | **UP** (dual-arm) |
| RTHI exporter | 9102 (`0x238E`) | LISTEN + scrape TIME_WAIT | **UP** |
| CapV2 exporter | 9103 (`0x238F`) | LISTEN + scrape TIME_WAIT | **UP** |
| GRC exporter | 9104 (`0x2390`) | LISTEN + scrape TIME_WAIT | **UP** |
| Breakout exporter | 9105 (`0x2391`) | **No LISTEN** | **DOWN** (expected inactive) |
| Telegram alert webhook | 9108 (`0x2394`) | LISTEN; PID **10512** | **UP** (contact path) |

### Scrape jobs (`monitoring/prometheus.yml`)

| Job | Target | Inferred health |
|-----|--------|-----------------|
| `champion_soak` | host.docker.internal:9101 | **UP** (LISTEN + scrapes) |
| `rthi_witness` | :9102 | **UP** |
| `capacity_v2_soak` | :9103 | **UP** |
| `grc_bear_spot` | :9104 | **UP** |
| `breakout_dual_tf_soak` | :9105 | **DOWN** |

---

## Key metrics (derived = what :9101 should export)

Exporter: PID **480605**, `--include-sacred` / `sacred=on` since 2026-07-14. Metrics re-read status every ~15s via `trading_bot/soak_prometheus.extract_metric_samples` + lookout samples.

### Champion arm `champion_bc72h_progress_dynamic`

Source: `logs/paper_status/champion_status.json` (`written_at` advancing: 10:29:49 → 10:30:49, `iteration_count` 364712 → 364765).

| Metric | Expected value | Notes |
|--------|---------------:|-------|
| `champion_equity` | **10042.33** | `total_balance` |
| `champion_equity_drift_usd` | **0.00** | matches status / ledger |
| `champion_status_age_seconds` | **~0–30** | fresh writes |
| `champion_kill_switch_active` | **0** | OFF |
| `champion_open_positions` | **3** | legs :28/:30/:31 |
| `champion_unrealized_pnl` | **~13.3** | mark-to-market |
| `champion_realized_pnl` | **29.02** | lifetime |
| `champion_harness_execution_path` | **1** | true |
| `champion_wave1_live` | **1** | signal_identity + exit_reason_counts present |
| `champion_exit_mix_canonical_share` | **0.0938** | trail/purge dominated lifetime |
| `champion_exit_trailing_stop_count` | **14** | |
| `champion_exit_purge_count` | **8** | `stale_restored_purge` |
| `champion_exit_stop_loss_count` | **0** | |
| `champion_exit_take_profit_count` | **3** | |
| `champion_max_open_position_age_hours` | **~151.3** | oldest leg Jul 13 |
| `champion_session_closed_trades` | **2** | this process |
| `champion_session_signals_in` / unique | **3** | stall signal |
| `champion_signal_watcher_healthy` | **0** | watched_file day mismatch |
| `champion_signal_watcher_signals_recent` | **0** likely | expected daily file empty/stale |
| `lookout_streams_alive` | **~1** | only `champion_signals` alive flag |
| `lookout_streams_total` | **~11** | index streams |

**Watcher reason (exporter logic):**  
`meta.watched_file` = `…/paper_signals_20260716.jsonl`  
expected (UTC today) = `…/paper_signals_20260719.jsonl`  
→ `watched_file_mismatch` → healthy=0. PID 495566 **alive** (bash supervisor chain).

### Sacred arm `sacred` (same :9101)

Source: `logs/paper_status/sacred_status.json`.

| Metric | Expected value | Notes |
|--------|---------------:|-------|
| `champion_equity{arm="sacred"}` | **~10069.04** | |
| `champion_equity_drift_usd{arm="sacred"}` | **≈ −603.87** | = deployed entry notional; `harness_execution_path=false`, equity_source `cash_plus_deployed_mark` |
| `champion_status_age_seconds{arm="sacred"}` | fresh | writing |
| `champion_kill_switch_active{arm="sacred"}` | **0** | |
| `champion_open_positions{arm="sacred"}` | **6** | |
| `champion_harness_execution_path{arm="sacred"}` | **0** | comparator accounting model |

### Parallel exporters (status → job metrics)

| Soak | Port / job | Status age | Equity / drift | Open |
|------|------------|------------|----------------|------|
| CapV2 | :9103 | fresh ~10:30:28 | ~10004.5 / **0** | 0 |
| GRC | :9104 | fresh ~10:30:32 | ~10046.8 / **0** | 4 |
| RTHI | :9102 | fresh ~10:30:16 | witness (not economic SOT) | witness |
| Breakout | :9105 | n/a | **exporter down** | n/a |

---

## Dashboard → port / arm map

| Dashboard | UID | Scrape / API | Arm / filter | Human red/stale likely? |
|-----------|-----|--------------|--------------|-------------------------|
| **Paper Soak Overview** v18 | `paper-soak-overview` | :9101 Prom + SoakAPI | `$champion_arm` default `champion_bc72h_progress_dynamic` | **Watcher RED**; equity/drift/process **green**; session activity **stalled** |
| **Champion Lookout** | `champion-lookout` | :9101 Prom + `/api/lookout/*` | `$champion_arm` | **Watcher unhealthy**; streams table mostly **dead** |
| **Sacred Soak Overview** | `sacred-soak-overview` | :9101 `arm="sacred"` | sacred | **Equity Drift ~−$604 RED**; process otherwise OK |
| **Capacity V2** | `capacity-v2-soak-overview` | :9103 `micro_soak_*` / champion_* + book | `champion_micro_15m_cap_v2` | Should be green if scrape UP; open=0 |
| **GRC Bear Spot** | `grc-bear-spot-overview` | :9104 + grc-api | `job=grc_bear_spot` | GRC series OK; **Champion compare series may NoData** (arm label mismatch) |
| **RTHI Witness** | `rthi-witness-overview` | :9102 | `champion_rthi_witness` | Should render if scrape UP |
| **Breakout Dual-TF** | `breakout-dual-tf-soak-overview` | :9105 | dual_tf | **All NoData / red up panels** |

Overview nav links: Sacred, Lookout, CapV2, GRC, RTHI (breakout removed from nav by design).

---

## Alert coverage

### Prometheus (`monitoring/alerts.yml`)

| Alert | Covers | Gap? |
|-------|--------|------|
| ChampionExporterDown | `up{job="champion_soak"}==0` | OK |
| ChampionStatusStale | status_age > 180 (includes bare `champion_status_age_seconds > 180` → **any arm incl sacred**) | Broad; fires for sacred too |
| ChampionKillSwitchActive | kill_switch > 0 (all arms) | OK |
| ChampionEquityDrift | `abs(drift) > 25` **excl** `arm=~"sacred.*"` | Correct for SOT; sacred silent |
| ChampionLoopErrors | `increase(champion_loop_errors[15m])>0` | **gauge/reset smell** if session gauge not counter |
| RTHI* | exporter/stale/entries/parity | Parallel only |
| **Signal watcher** | — | **MISSING in Prom** |
| **Lookout streams dead** | — | **MISSING** |
| **Economic stall / no closes** | — | **MISSING** (by design?) |

### Grafana unified (`grafana/provisioning/alerting/rules.yml`)

| Rule | Covers | Gap? |
|------|--------|------|
| ChampionSignalWatcherUnhealthy | healthy < 1, arm=`champion_bc72h_progress_dynamic`, for 5m, **noDataState=Alerting** | **Present only here** |
| ChampionEquityDriftHigh | abs(drift)>25 excl sacred, 10m | Mirrors Prom |
| ChampionKillSwitchActive | champion arm only | Narrower than Prom |
| ChampionTrailingExitDominance | `increase(champion_trades_closed_total{…trailing_stop}[24h]) / …` | **Uses `increase()` on a ledger GAUGE** — semantic bug; with no closes since Jul 16, ratio ~0 so **not firing** despite lifetime trail dominance |
| Status stale | — | **MISSING in Grafana** |

### Contact points

- Default policy → **soak-telegram** webhook `host.docker.internal:9108` (LISTEN confirmed).
- Email contact exists; SMTP default **disabled** in compose (`GF_SMTP_ENABLED=false`).

---

## Grafana symptoms a human sees (seed red flags → panels)

### 1. Watcher fail (seed critical)

| Panel | Expected display | Truthful? |
|-------|------------------|-----------|
| Overview **Watcher** | **UNHEALTHY** red background | **Yes** — metric 0 |
| Lookout **Signal Watcher Health** | 0 / red | **Yes** |
| Lookout **Watcher Path** (Infinity API) | mismatch reasons, expected 20260719 vs watched 20260716 | **Yes** if API works |
| Lookout **streams alive/total** | **1 / ~11** | **Yes** — lookout index mostly `alive:false` since ~Jul 12–14 |
| Grafana alert ChampionSignalWatcherUnhealthy | **Firing** after 5m | Expected if unified alerting healthy |

### 2. Stalled economic activity (seed)

| Panel | Expected display | Truthful? |
|-------|------------------|-----------|
| **Session closes** | 2 | **Yes** |
| **Exits in last 1h** | flat ~0 | **Yes** (no closes since 2026-07-16T18:00:12Z) |
| **Max leg age** | ~151 h | **Yes** |
| **Session signals** | 3 | **Yes** |
| **Signal fresh** / last signal age | STALE / large age | **Mostly yes** (watcher on wrong day file amplifies staleness) |
| **Exit mix (ledger lifetime)** pie | trail 14 + purge 8 dominate | **Yes numbers**, **misleading as “current strategy behavior”** — lifetime contaminated (S5) |
| Equity / process / status age / kill switch | green / ~$10,042 / fresh / OFF | **Yes** — process health ≠ economic churn |

### 3. Sacred drift (seed)

| Panel | Expected display | Truthful? |
|-------|------------------|-----------|
| Sacred **Equity Drift** | **≈ −$603.87** (red) | **True to status field**; **not** Champion accounting failure |
| Sacred alerts for drift | **Not fired** (expr excludes sacred) | Intentional |
| Human risk | Operator may treat Sacred red drift as P0 SOT failure | **Labeling / annotation gap** |

---

## Findings

### F-S2-001 — Signal watcher unhealthy is correctly reflected in metrics + Overview

- **Severity:** P1 (observability correctly surfaces; underlying watcher ops is P0/P1 for S3)
- **Claim:** `champion_signal_watcher_healthy{arm="champion_bc72h_progress_dynamic"} == 0` because meta still points at `paper_signals_20260716.jsonl` while expected is UTC day `20260719`.
- **Evidence:**
  - `logs/paper_status/champion_signal_watcher.meta.json` watched_file …20260716, updated_at 2026-07-16T18:00:11Z
  - `trading_bot/lookout_grafana_api.py` `evaluate_signal_watcher_health` mismatch → healthy false
  - Overview panel “Watcher” maps 0 → UNHEALTHY red
  - Grafana rule `champion-watcher-unhealthy` for 5m
- **Impact:** Ops dashboard correctly red; signal path lookout is not trustworthy for “today.”
- **Recommended action:** Owner-ordered watcher rollover / restart of `watch_champion_human` day file (do **not** during audit). Add Prom alert twin for watcher.

### F-S2-002 — Lookout stream index largely dead; Lookout dashboard under-reports living soak

- **Severity:** P1
- **Claim:** `lookout/index.json` last bulk `updated_at` **2026-07-14**; most streams `alive:false` (dead PIDs 660278…); only `champion_signals` marked alive. Metrics → `lookout_streams_alive ≈ 1`, `total ≈ 11`.
- **Evidence:** `logs/paper_status/lookout/index.json`; `_stream_alive` requires `alive` flag **and** live PID.
- **Impact:** Lookout dashboard streams/errors panels look like a dead multi-tail system even while Champion main + status are live. False sense of total observability collapse vs single-stream failure.
- **Recommended action:** Refresh lookout supervisor / re-register streams post-Jul-14 soak restart; document that Overview status/exporter is SOT, Lookout is optional multi-tail.

### F-S2-003 — Sacred equity_drift gauge is truthful but dashboard-alarming without peer-exclusion UX

- **Severity:** P1 (comparator misread risk) / info for Champion SOT integrity
- **Claim:** `champion_equity_drift_usd{arm="sacred"} ≈ -603.87` equals `deployed_entry_notional` with `harness_execution_path=false`. Alerts exclude `sacred.*`; Sacred dashboard still paints red.
- **Evidence:** sacred_status.json equity_drift_usd / expected_equity / equity_source; `alerts.yml` + Grafana rules `arm!~"sacred.*"`.
- **Impact:** Human may page on Sacred “accounting break” that is model mismatch, not Champion contamination.
- **Recommended action:** Annotate Sacred Equity Drift panel (“expected non-zero without harness path; not promotion gate”); optional separate metric name `sacred_accounting_gap_usd`.

### F-S2-004 — Alert coverage split + missing stall / lookout / Prom-watcher rules

- **Severity:** P2
- **Claim:** Watcher only Grafana; status-stale only Prom (and over-broad bare metric); no alert for lookout streams dead, no alert for multi-day zero closes / session signal stall.
- **Evidence:** `monitoring/alerts.yml` vs `monitoring/grafana/provisioning/alerting/rules.yml`.
- **Impact:** Depending on which path (Alertmanager vs Grafana unified + Telegram) is actually delivering, some failures may only be visual.
- **Recommended action:** Unify: add Prom `ChampionSignalWatcherUnhealthy`; add Grafana status-stale; optional `ChampionNoCloses24h` info-level; drop bare `champion_status_age_seconds > 180` in favor of arm-scoped exprs.

### F-S2-005 — Gauge-as-counter / `increase()` on ledger totals (trail dominance rule)

- **Severity:** P2
- **Claim:** `champion_trades_closed_total` is documented as **gauge of ledger scan**, not process counter (`soak_prometheus.py` HELP A7-002). Grafana rule uses `increase(...[24h])` which is incorrect semantics for gauges (and currently ~0 because no new closes).
- **Evidence:** `trading_bot/soak_prometheus.py` lines ~518–540; `rules.yml` ChampionTrailingExitDominance; exit counts frozen at trail=14 etc.
- **Impact:** Alert fails to express **lifetime trail dominance** operators care about; may false-fire on ledger rewrites or restarts if values jump.
- **Recommended action:** Alert on `champion_exit_mix_canonical_share` / `champion_exit_trailing_stop_count` gauges, or `delta` only when intentional; never `increase()` on ledger gauges.

### F-S2-006 — Dual-arm on single exporter (:9101) is by design; label discipline required

- **Severity:** info
- **Claim:** Champion + Sacred share job `champion_soak` on :9101 with distinct `arm` labels. Capacity/GRC/RTHI/breakout are isolated ports (prometheus.yml comments).
- **Evidence:** exporter log “sacred=on”; README port map; dashboards filter by arm/job.
- **Impact:** Wrong arm dropdown or missing `arm!=` filter dual-counts series. Overview template correctly excludes sacred from arm picker (`arm!~"sacred|sacred.*"`).
- **Recommended action:** Keep dual-arm; never scrape CapV2/GRC onto 9101.

### F-S2-007 — GRC “Equity — GRC vs Champion” uses stale arm label `champion`

- **Severity:** P2
- **Claim:** Panel expr `champion_equity{job="champion_soak",arm="champion"}` does not match live arm `champion_bc72h_progress_dynamic` → Champion series likely **NoData** while GRC series plots.
- **Evidence:** `monitoring/grafana/dashboards/grc_bear_spot_overview.json`; status arm field.
- **Impact:** Comparative panel understates/empties Champion side; research dashboard half-blind.
- **Recommended action:** Change to `arm="champion_bc72h_progress_dynamic"` or `arm=~"champion.*"`.

### F-S2-008 — Breakout :9105 DOWN → Breakout dashboard fully empty

- **Severity:** info
- **Claim:** No listener on 9105; Prom job `breakout_dual_tf_soak` down; dashboard provisioned but not in Overview nav.
- **Evidence:** `/proc/net/tcp` no `0x2391`; README tier 4.
- **Impact:** Expected for inactive experiment; not a Champion regression.
- **Recommended action:** Leave down; optional disable scrape job to silence target-down noise if Prom UI noise matters.

### F-S2-009 — Champion process / equity path gauges are honest green while activity is stalled

- **Severity:** info (truthfulness PASS; product risk elsewhere)
- **Claim:** Grafana correctly shows process up, status age low, equity drift $0, kill switch off, harness path 1, while session closes=2 and last RT Jul 16. Observability does **not** lie about economics health vs ops health — but there is **no single “economic activity healthy” gate**.
- **Evidence:** Overview panels + champion_status.json ops_counters.last_round_trip_at.
- **Impact:** Green Overview “at a glance” may be read as “soak productive” when it is only “soak process alive.”
- **Recommended action:** Add overview stat “Hours since last close” / color session closes when 0 in 24h (P2 UX).

### F-S2-010 — `champion_process_up` is PID-presence, not PID-liveness

- **Severity:** P2
- **Claim:** Gauge sets 1.0 if `status.process_pid` is non-null (`soak_prometheus.py`), not `os.kill(pid,0)`. Stale status with dead process would still show process_up=1 until status age alert fires.
- **Evidence:** `soak_prometheus.py` `gauge("champion_process_up", 1.0 if status.get("process_pid") else 0.0)`.
- **Impact:** Brief lie window if writer dies mid-loop; mitigated by status_age alert.
- **Recommended action:** Set process_up from live PID check (exporter already has lookout helpers).

---

## What Grafana shows wrong vs right (summary)

| Topic | Right? | Notes |
|-------|--------|-------|
| Champion equity / drift $0 / kill OFF / status age | **Right** | Matches status/ledger |
| Watcher unhealthy red | **Right** | Day-file mismatch |
| Lifetime exit mix pie trail/purge heavy | **Right counts / wrong narrative** | Contaminated sample (S5) |
| Exits last 1h flat | **Right** | Economic stall |
| Sacred equity drift −$604 | **Right metric / wrong human framing** | Model gap, not SOT break |
| Lookout multi-stream “alive” | **Right metric / stale subsystem** | Index not refreshed |
| GRC vs Champion equity | **Partially wrong** | Champion arm label stale |
| Breakout overview | **Empty** | Exporter down, expected |
| Trail dominance Grafana alert | **Wrong tool** | `increase` on gauge; silent now |

---

## Open questions

1. Is Grafana unified alerting actually delivering to Telegram (9108 up, but delivery not verified this session)?
2. Exact Prom `up` series / lastError for breakout — confirm via `/api/v1/targets` outside sandbox.
3. Should bare `champion_status_age_seconds > 180` be narrowed so sacred restarts don’t page?
4. Are CapV2/GRC/RTHI Infinity datasources healthy from Grafana container (`host.docker.internal`)?

---

## Cross-links

- **S0** inventory / process map — ports 9101–9105, PIDs
- **S1** Champion economics — drift 0, stall, identity PASS
- **S3** signal watcher / funnel — root cause of F-S2-001 (day file)
- **S4** parallel soaks — CapV2/GRC/RTHI/Sacred purpose
- **S5** exit mix contamination — piechart narrative
- **S6** watchdog / notifier / telegram webhook 9108

---

## Reproduction commands (owner)

```bash
# Targets
curl -s http://127.0.0.1:9090/api/v1/targets | python3 -m json.tool | head -200

# Key gauges
curl -s http://127.0.0.1:9101/metrics | rg \
  'champion_(equity|equity_drift_usd|status_age_seconds|kill_switch_active|open_positions|signal_watcher_healthy|exit_mix_canonical_share|harness_execution_path)|lookout_streams_'

# Watcher health script
python scripts/champion_signal_watcher_health.py

# Parallel
for p in 9101 9102 9103 9104 9105; do echo -n ":$p "; curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:$p/metrics; done
```

---

**S2 verdict: degraded** — monitoring plane is live and mostly honest for Champion SOT economics; red/stale UX correctly flags watcher + activity stall; Sacred drift and Lookout dead-streams create false-severity noise; alert matrix and one GRC panel label need cleanup.
