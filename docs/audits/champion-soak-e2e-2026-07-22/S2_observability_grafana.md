# S2 — Observability (Prometheus / Grafana / Exporters)

**As of:** 2026-07-22T20:33:00Z (approx; Champion `written_at` samples advanced through `20:32:40Z`)  
**Agent:** S2  
**Campaign:** `docs/audits/champion-soak-e2e-2026-07-22/`  
**Verdict:** **degraded**

Monitoring plane (Prometheus, Grafana, dual-arm :9101 exporter, parallel exporters :9102–:9104) is **listening and scrape-capable**. Champion **status JSON is fresh and economically consistent** (drift $0). Degradation is driven by: (1) **udisks mount rename** leaving the :9101 exporter bound to **absolute `data-mount` paths that are no longer mounted** (scrape-truth risk / likely silent freeze-or-empty), (2) **signal watcher process dead** (metric should be UNHEALTHY), (3) **lookout stream PIDs dead** while index still claims `alive:true`, (4) **Sacred equity-drift red** by non-harness accounting (alerts correctly exclude; panel does not explain), (5) **known misleading gauges** (`rejection_rate_pct` ≫100%, trail-dominance `increase()` on ledger gauges), (6) **GRC compare panel** still uses stale `arm="champion"`.

> **Method note:** Agent sandbox cannot HTTP-call `127.0.0.1` (SSRF block). Live truth reconstructed from `/proc/net/tcp` LISTEN, `/proc/<pid>/*`, status/ledger JSON, exporter log, dashboard/alert YAML. Owner **must** reconfirm:
> ```bash
> curl -s http://127.0.0.1:9090/api/v1/targets | python3 -m json.tool | head -200
> curl -s http://127.0.0.1:9101/metrics | rg \
>   'champion_(equity|equity_drift_usd|status_age_seconds|kill_switch|open_positions|signal_watcher_healthy|rejection_rate|exit_mix_canonical)|lookout_streams_'
> ```
> Compare `champion_equity` / `open_positions` / `status_age` to `logs/paper_status/champion_status.json` **right now**.

---

## Infrastructure snapshot (live)

### Ports (`/proc/net/tcp` state `0A` = LISTEN)

| Port | Hex | Component | State |
|-----:|-----|-----------|-------|
| **3000** | `0BB8` | Grafana (`paper_soak_grafana`) | **UP** |
| **9090** | `2382` | Prometheus (`paper_soak_prometheus`) | **UP** |
| **9101** | `238D` | Champion+Sacred exporter + SoakAPI | **UP** (LISTEN + docker↔host scrapes) |
| **9102** | `238E` | RTHI witness exporter | **UP** |
| **9103** | `238F` | Capacity V2 exporter | **UP** |
| **9104** | `2390` | GRC bear spot exporter | **UP** |
| **9105** | `2391` | Breakout dual-TF exporter | **DOWN** (no LISTEN; expected inactive) |
| **9108** | `2394` | Telegram alert webhook | **UP** |

### Scrape jobs (`monitoring/prometheus.yml`)

| Job | Target | Inferred health |
|-----|--------|-----------------|
| `champion_soak` | `host.docker.internal:9101` | **UP** (LISTEN + TIME_WAIT scrapes from docker bridge) |
| `rthi_witness` | `:9102` | **UP** |
| `capacity_v2_soak` | `:9103` | **UP** |
| `grc_bear_spot` | `:9104` | **UP** |
| `breakout_dual_tf_soak` | `:9105` | **DOWN** |

Compose: `monitoring/docker-compose.yml` — both services `extra_hosts: host.docker.internal:host-gateway`; Grafana Infinity plugin + unified alerting enabled; SMTP default off.

### Exporter / process map (observability-relevant)

| PID | Role | Evidence |
|----:|------|----------|
| **14537** | Champion :9101 exporter | `logs/paper_status/metrics_exporter.pid`; `/proc/14537` alive `python3` |
| **14526** | Sacred main (comparator) | `sacred_status.json` `process_pid` |
| **340152** | Champion main (SOT) | `champion_status.json` `process_pid`; status advancing |
| **340243** | Signal watcher (claimed) | `champion_signal_watcher.pid` → **`/proc/340243` missing (DEAD)** |
| **16472** | CapV2 exporter | pidfile; alive; port 9103 |
| **16821** | GRC exporter | pidfile; alive; port 9104 |
| **16617** | RTHI exporter | pidfile; alive; port 9102 |
| **14735** | Telegram webhook | pidfile; alive; port 9108 |
| Lookout 15026/15034/15036/… | Lookout tails | **All sampled PIDs dead** despite `index.json` `alive:true` |

---

## Exporter argv / path truth (udisks)

| Fact | Evidence |
|------|----------|
| Current mount name | `<local-data-dir>` only (`/proc/14537/mountinfo` + `<local-mount>/` listing) |
| `data-mount` | **Not mounted** (path does not exist on host) |
| Last exporter start log | `2026-07-20 07:15:46` — `champion=./logs/paper_status/champion_status.json`, `sacred=on` |
| Stack traces in log | Still reference `<project-root>/.../champion_prometheus_exporter.py` (Jul 21 BrokenPipe from Grafana docker `172.18.0.3`) |
| Readable live status (host) | `./logs/paper_status/champion_status.json` **fresh** |
| `_load_status` behavior | If path **missing** → returns `None` **without log** (`scripts/champion_prometheus_exporter.py` ~738–740) |
| `_poll_loop` | Bare `runtime.refresh()` every 15s — **no exception guard** (poll thread dies on uncaught error; HTTP still serves last registry) |

**Implication:** Absolute status paths baked at start under `data-mount` are **not the current mount name**. This is the primary scrape-truth risk this session (see F-S2-001). Champion main still writes under the current mount (status age low) — economic SOT file is healthy; **exporter→status binding may not be**.

---

## Expected :9101 metric samples (from status if path readable)

Derived via `trading_bot/soak_prometheus.extract_metric_samples` + `lookout_grafana_api.evaluate_signal_watcher_health` mapping. Labels: `arm`, `config_path`.

### Arm `champion_bc72h_progress_dynamic` (SOT)

Source: `logs/paper_status/champion_status.json` (`written_at` ≥ 2026-07-22T20:32:40Z, `iteration_count` advancing).

| Metric | Expected | Notes |
|--------|---------:|-------|
| `champion_equity` | **~10049.77** | `total_balance` |
| `champion_equity_drift_usd` | **0.00** | harness path; ledger-status drift false |
| `champion_status_age_seconds` | **~0–30** if live poll | else grows if exporter frozen |
| `champion_kill_switch_active` | **0** | OFF |
| `champion_open_positions` | **4** | BTC longs ages ~17h–80h |
| `champion_unrealized_pnl` | **~10.2** | MTM |
| `champion_realized_pnl` | **39.5351** | lifetime |
| `champion_harness_execution_path` | **1** | true |
| `champion_wave1_live` | **1** | identity + exit_reason_counts present |
| `champion_exit_mix_canonical_share` | **0.1538** | trail/purge dominated lifetime |
| `champion_exit_trailing_stop_count` | **14** | lifetime |
| `champion_exit_purge_count` | **10** | `stale_restored_purge` |
| `champion_exit_take_profit_count` | **6** | |
| `champion_exit_stop_loss_count` | **0** | |
| `champion_signals_in` / unique | **1** | session funnel thin |
| `champion_entries_opened` | **1** | session |
| `champion_rejections_total` | **988** | mostly `stale_signal` poll noise |
| `champion_rejection_rate_pct` | **2200.0** | **misleading** (economic_rej/signals_in) |
| `champion_funding_paid_cumulative` | **0.0** | multi-day holds; separate integrity question |
| `champion_signal_watcher_healthy` | **0** | pid 340243 **not alive** |
| `lookout_streams_alive` | **~0** | all sampled stream PIDs dead |
| `lookout_streams_total` | **~12** | index stream count |

### Arm `sacred` (same :9101, comparator)

Source: `logs/paper_status/sacred_status.json` (fresh; PID 14526).

| Metric | Expected | Notes |
|--------|---------:|-------|
| `champion_equity{arm="sacred"}` | **~10103.12** | |
| `champion_equity_drift_usd{arm="sacred"}` | **≈ −403.65** | = `deployed_entry_notional`; `equity_source=cash_plus_deployed_mark`, `harness_execution_path=false` |
| `champion_open_positions{arm="sacred"}` | **4** | |
| `champion_kill_switch_active{arm="sacred"}` | **0** | |
| `champion_harness_execution_path{arm="sacred"}` | **0** | accounting model mismatch vs Champion |

### Parallel exporters (status → expected job metrics)

| Soak | Port / job | Status age | Equity / drift | Open |
|------|------------|------------|----------------|------|
| CapV2 | :9103 / `capacity_v2_soak` | fresh ~20:31Z | **10008.85 / 0** | 0 |
| GRC | :9104 / `grc_bear_spot` | fresh ~20:31Z | **10055.40 / 0** | 3 |
| RTHI | :9102 / `rthi_witness` | fresh ~20:31Z | witness (not economic SOT) | 0 entries by design |
| Breakout | :9105 | n/a | **DOWN** | n/a |

---

## Dashboard → port / arm map

| Dashboard | UID | Scrape / API | Arm / filter | Human red/stale likely? |
|-----------|-----|--------------|--------------|-------------------------|
| **Paper Soak Overview** | `paper-soak-overview` | :9101 Prom + SoakAPI | `$champion_arm` default `champion_bc72h_progress_dynamic` | **Watcher RED**; equity/drift green **if** gauges live; exit pie lifetime-contaminated |
| **Champion Lookout** | `champion-lookout` | :9101 + `/api/lookout/*` | champion arm | **Watcher unhealthy**; streams mostly dead; API may  fail/partial if `ROOT=data-mount` |
| **Sacred Soak Overview** | `sacred-soak-overview` | :9101 `arm="sacred"` | sacred | **Equity Drift ≈ −$404** red |
| **Capacity V2** | `capacity-v2-soak-overview` | :9103 | `champion_micro_15m_cap_v2` | Green ops; empty book |
| **GRC Bear Spot** | `grc-bear-spot-overview` | :9104 | `job=grc_bear_spot` | GRC OK; Champion compare **NoData** risk |
| **RTHI Witness** | `rthi-witness-overview` | :9102 | `champion_rthi_witness` | Should render if scrape UP |
| **Breakout Dual-TF** | `breakout-dual-tf-soak-overview` | :9105 | dual_tf | **All NoData** (expected) |

Overview arm picker correctly excludes sacred: `label_values(champion_equity{arm!~"sacred|sacred.*"}, arm)`.

---

## Alert coverage

### Prometheus (`monitoring/alerts.yml`)

| Alert | Covers | Gap? |
|-------|--------|------|
| ChampionExporterDown | `up{job="champion_soak"}==0` | OK — does **not** catch frozen gauges while scrape UP |
| ChampionStatusStale | arm-scoped ages **or bare** `champion_status_age_seconds > 180` | Broad (any arm incl sacred) |
| ChampionKillSwitchActive | any arm | OK |
| ChampionEquityDrift | `abs(drift)>25` **excl** `sacred.*` | Correct for SOT |
| ChampionLoopErrors | `increase(champion_loop_errors[15m])` | gauge/reset smell |
| RTHI* | exporter/stale/entries/parity | Parallel only |
| **Signal watcher** | — | **MISSING in Prom** |
| **Lookout streams dead** | — | **MISSING** |
| **Exporter path / frozen metrics** | — | **MISSING** |

### Grafana unified (`grafana/provisioning/alerting/rules.yml`)

| Rule | Covers | Gap? |
|------|--------|------|
| ChampionSignalWatcherUnhealthy | healthy < 1, arm dynamic, 5m, **noDataState=Alerting** | Present only here |
| ChampionEquityDriftHigh | abs>25 excl sacred | Mirrors Prom |
| ChampionKillSwitchActive | champion arm only | Narrower than Prom |
| ChampionTrailingExitDominance | `increase(champion_trades_closed_total{exit_reason="trailing_stop"}[24h]) / …` | **`increase()` on ledger GAUGE** (HELP A7-002) |
| Status stale | — | **MISSING in Grafana** |

Contact: default policy → soak-telegram webhook `host.docker.internal:9108` (LISTEN confirmed). SMTP disabled by default.

---

## Grafana symptom → root cause map

| Symptom operator sees | Root cause | Truthful? |
|----------------------|------------|-----------|
| Watcher **UNHEALTHY** | `champion_signal_watcher.pid` → 340243 **dead**; meta last update `2026-07-22T03:30:09Z`; watched_file under `data-mount` | **Yes if metric updates** |
| Sacred Equity Drift **red ~−$404** | Non-harness `cash_plus_deployed_mark`; drift ≈ −deployed notional | **Metric true / framing false as P0** |
| Exit mix pie trail/purge heavy | Lifetime `exit_reason_counts` (14 trail / 10 purge / 6 TP / …); canonical share 0.1538 | **Counts true / “current edge” false** (S5) |
| Rejection rate absurd / funnel noise | `rejection_rate_pct = 100 * economic_rej / max(signals_in,1)` → **2200%** with poll `stale_signal` | **Misleading by design** |
| Lookout streams mostly dead | Index PIDs from Jul 2 era; all sampled dead; `alive:true` stale in index | **Metric (PID check) true; index flag lies** |
| GRC “vs Champion” empty | Panel uses `arm="champion"` not `champion_bc72h_progress_dynamic` | **Panel wrong** |
| Breakout all empty | :9105 DOWN | **Expected** |
| Green equity/process while few session signals | Session funnel thin (1 signal / 1 entry); ops health ≠ economic churn | **Mostly honest if gauges live** |
| Possible NoData / frozen equity after remount | Exporter absolute path `data-mount` unmounted; silent `None` loads | **Integrity risk — owner curl** |

---

## Findings

### F-S2-001 — :9101 exporter still bound to unmounted `data-mount` absolute status path

- **Severity:** **P0** (scrape truth / frozen-or-empty gauges while target UP)
- **Claim:** Metrics exporter PID **14537** last started with `--champion-status` under `<project-root>/...`. That mount name **does not exist** now; only `<local-data-dir>` is mounted. `_load_status` returns `None` silently when the path is missing. Poll loop has no exception guard. Scrape job can remain **UP** while gauges are empty, pruned, or frozen at last successful refresh.
- **Evidence:**
  - `logs/paper_status/metrics_exporter.log` line `2026-07-20 07:15:46` sacred=on, path=`.../data-mount/.../champion_status.json`
  - `/proc/14537/mountinfo` → only `data-mount`
  - `<local-mount>/` listing → no `data-mount`
  - Live status only under `data-mount/.../champion_status.json` (fresh)
  - `scripts/champion_prometheus_exporter.py` `_load_status` / `_poll_loop`
- **Impact:** Grafana/Prometheus may **lie by omission or freeze** about Champion equity, drift, open book, watcher health. Status JSON (SOT file) remains correct; **dashboard may not track it**.
- **Recommended action (owner-ordered, not during audit):** Restart exporter only:  
  `ROOT=. && $ROOT/scripts/launch_metrics_exporter.sh --restart`  
  Then `curl` equity vs status. Longer-term: path-normalize `data-mountN` → current mount, or bind-mount stable alias; log missing status path at **error** rate; wrap `_poll_loop` in try/except with metric `exporter_refresh_errors_total`.

### F-S2-002 — Signal watcher process dead; Overview Watcher should be RED

- **Severity:** **P1** (ops signal path; observability correctly *should* surface)
- **Claim:** `champion_signal_watcher_healthy` must be **0**: pidfile `340243` not alive; meta `updated_at` stuck at `2026-07-22T03:30:09Z`; watched_file still names `data-mount` daily jsonl for 20260722.
- **Evidence:**
  - `logs/paper_status/champion_signal_watcher.pid` → 340243
  - `/proc/340243` missing
  - `champion_signal_watcher.meta.json` watched_file + last_line_ts
  - `trading_bot/lookout_grafana_api.py` `evaluate_signal_watcher_health` → `pid_not_alive`
  - Overview panel “Watcher” maps 0 → UNHEALTHY; Grafana rule `champion-watcher-unhealthy`
- **Impact:** Signal lookout path not live; day-file tail stopped ~17h before this audit. Cross-link **S3**.
- **Recommended action:** Owner-ordered restart of `watch_champion_human` / launch script under **current** mount path; add Prom twin of watcher alert; do not restart Champion main for this alone.

### F-S2-003 — Lookout stream index claims alive; PIDs dead → `lookout_streams_alive≈0`

- **Severity:** **P1**
- **Claim:** `logs/paper_status/lookout/index.json` lists ~12 streams with `alive:true` and paths under `data-mount`, last bulk `updated_at` ~20:10Z. Sampled PIDs (15026, 15034, 15036, 15042, 15044, 15046, champion_signals 340243) are **dead**. Metric path uses `_stream_alive` (flag **and** `os.kill`) → alive count ~0.
- **Evidence:** index.json; `/proc/<pid>` missing for listed PIDs; `lookout_grafana_api._stream_alive`.
- **Impact:** Lookout dashboard under-reports living soak; false “everything multi-tail is dead” vs “Champion status/exporter (maybe) live.” Index `alive` flag is stale advertising.
- **Recommended action:** Refresh lookout supervisor under current mount; treat Overview status/exporter as SOT; optional alert `lookout_streams_alive < 1` when soak active.

### F-S2-004 — Sacred equity_drift is truthful but dashboard-alarming without peer-exclusion UX

- **Severity:** **P1** (misread risk) / **info** for Champion SOT integrity
- **Claim:** `champion_equity_drift_usd{arm="sacred"} ≈ -403.65` equals `deployed_entry_notional` with `harness_execution_path=false`. Prom + Grafana drift alerts **exclude** `sacred.*`; Sacred “Equity Drift” panel still paints raw red with no annotation.
- **Evidence:** sacred_status.json; `alerts.yml` / `rules.yml` `arm!~"sacred.*"`; `sacred_soak_overview.json` panel id Equity Drift.
- **Impact:** Operator may page on Sacred “accounting break” that is model mismatch, not Champion contamination.
- **Recommended action:** Annotate panel (“expected non-zero without harness path; not promotion gate”); optional `sacred_accounting_gap_usd` rename.

### F-S2-005 — `champion_rejection_rate_pct` still systematically misleading (2200%)

- **Severity:** **P1** (measurement honesty)
- **Claim:** Status `rejection_rate_pct=2200.0` from `100 * economic_rej / max(signals_in,1)` while `rejections_total=988` is dominated by poll-noise `stale_signal` (966) and only 1 unique session signal. Exporter re-exports as `champion_rejection_rate_pct`. Watchdog historically thresholds >50% → noise.
- **Evidence:** `champion_status.json` metrics; `trading_bot/soak_metrics.py` ~216–218; `soak_prometheus.py` re-export; prior A7-006 / D2-001.
- **Impact:** Any panel or alert using this gauge implies catastrophic rejection; true conversion is better read from `unique_to_entry_pct` / `attempt_to_open_pct` / reason counts.
- **Recommended action:** Demote/hide rate gauge on Overview; prefer reason breakdown + unique funnel; fix watchdog threshold to economic-only or unique-denominator policy.

### F-S2-006 — Trail-dominance alert uses `increase()` on ledger gauges

- **Severity:** **P2**
- **Claim:** `champion_trades_closed_total` is documented as **gauge of ledger scan**, not counter (`soak_prometheus.py` HELP A7-002). Grafana rule `ChampionTrailingExitDominance` uses `increase(...[24h])` — wrong semantics; will not express lifetime trail dominance (14/39) and may false-fire on rewrites.
- **Evidence:** `rules.yml` uid `champion-trailing-dominance`; `_LEDGER_GAUGE_HELP`; exit counts frozen/lifetime.
- **Impact:** Alert silent or wrong about trail policy health.
- **Recommended action:** Alert on `champion_exit_mix_canonical_share` / exit reason gauges, or `delta` only on intentional windows.

### F-S2-007 — Alert coverage split (watcher only Grafana; status-stale only Prom; no freeze detector)

- **Severity:** **P2**
- **Claim:** Critical ops signals are split across Prom vs Grafana unified; no alert for “scrape UP but status_age not decreasing / equity flat while status file advances.”
- **Evidence:** `monitoring/alerts.yml` vs `grafana/provisioning/alerting/rules.yml`.
- **Impact:** Delivery depends on which path is wired to Telegram; frozen exporter (F-S2-001) may not page.
- **Recommended action:** Unify: Prom watcher rule; Grafana status-stale; add `abs(time() - champion_status_written_unixtime)` or scrape-side age vs file mtime check after path fix.

### F-S2-008 — GRC “Equity — GRC vs Champion” uses stale arm label `champion`

- **Severity:** **P2**
- **Claim:** Panel expr `champion_equity{job="champion_soak",arm="champion"}` does not match live arm `champion_bc72h_progress_dynamic` → Champion series **NoData**.
- **Evidence:** `monitoring/grafana/dashboards/grc_bear_spot_overview.json` (~line 146).
- **Impact:** Research compare panel half-blind.
- **Recommended action:** `arm="champion_bc72h_progress_dynamic"` or `arm=~"champion.*"`.

### F-S2-009 — Dual-arm :9101 is by design; label discipline required

- **Severity:** **info**
- **Claim:** Champion + Sacred share job `champion_soak` with `arm` labels; CapV2/GRC/RTHI/breakout isolated ports (prometheus.yml comments + README).
- **Evidence:** exporter sacred=on; README port map; Overview arm picker excludes sacred.
- **Impact:** Wrong arm dropdown dual-counts; CapV2 must never share :9101.
- **Recommended action:** Keep isolation; no change.

### F-S2-010 — Breakout :9105 DOWN → empty dashboard (expected)

- **Severity:** **info**
- **Claim:** No LISTEN on 9105; job `breakout_dual_tf_soak` down; tier-4 dashboard not in Overview nav.
- **Evidence:** `/proc/net/tcp` no `0x2391`; README tier 4.
- **Impact:** Expected inactive experiment noise in Prom targets only.
- **Recommended action:** Optional disable scrape job to silence target-down.

### F-S2-011 — `champion_process_up` is PID-presence in status, not liveness

- **Severity:** **P2**
- **Claim:** Gauge sets 1.0 if `status.process_pid` is non-null, not `os.kill(pid,0)`.
- **Evidence:** `soak_prometheus.py` ~200.
- **Impact:** Brief lie if writer dies; mitigated by status_age when exporter polls correctly.
- **Recommended action:** Live PID check in exporter.

### F-S2-012 — Champion economic gauges *would* be honest if exporter path fixed

- **Severity:** **info** (conditional PASS)
- **Claim:** Status shows equity_drift $0, harness path true, kill OFF, ledger-status drift false, open=4, realized +39.54. Mapping to Prometheus names is correct in code. Truthfulness of **live** series hinges on F-S2-001 verification.
- **Evidence:** champion_status.json fields listed above; extract_metric_samples mapping.
- **Impact:** After exporter restart on current mount, Overview “at a glance” economic integrity panels should match status.
- **Recommended action:** Post-restart curl parity check (equity, open_positions, status_age, drift).

---

## Open questions

1. Owner curl: do live `champion_equity` / `champion_status_age_seconds` match current status file, or are they frozen/empty? (**gates F-S2-001 severity confirmation**)
2. Exact Prometheus `up` / `lastError` / `lastScrape` for all five jobs via `/api/v1/targets`?
3. Is Grafana unified alerting actually delivering to Telegram 9108 right now (webhook process up; delivery not end-to-end tested)?
4. When did udisks rename `data-mount` → `data-mount` relative to exporter start (2026-07-20 07:15Z)?
5. Should CapV2/GRC/RTHI Infinity datasources be health-checked from Grafana container after path fixes?

---

## Cross-links

| Agent | Topic |
|-------|--------|
| **S0** | Inventory / udisks rule / ports seed |
| **S1** | Champion process economics — drift 0, identity, open book |
| **S3** | Signal watcher dead / funnel / rejection taxonomy (F-S2-002, F-S2-005) |
| **S4** | Parallel soaks CapV2/GRC/RTHI/Sacred purpose + host tax |
| **S5** | Exit mix contamination / trail lifetime pie (F-S2-006 narrative) |
| **S6** | Watchdog, telegram webhook 9108, restart discipline |

---

## Reproduction commands (owner)

```bash
ROOT=.
cd "$ROOT"

# Ports
ss -ltnp | grep -E '910[1-5]|9090|3000|9108'

# Prometheus targets
curl -s http://127.0.0.1:9090/api/v1/targets | python3 -m json.tool | head -200

# Key gauges vs status
curl -s http://127.0.0.1:9101/metrics | rg \
  'champion_(equity|equity_drift_usd|status_age_seconds|kill_switch_active|open_positions|signal_watcher_healthy|rejection_rate_pct|exit_mix_canonical_share|harness_execution_path)\{|lookout_streams_'
python3 - <<'PY'
import json,time
from pathlib import Path
p=Path("logs/paper_status/champion_status.json")
s=json.loads(p.read_text())
print("written_at", s["written_at"], "equity", s["total_balance"], "drift", s["equity_drift_usd"], "open", s["open_positions"])
print("file_age_s", time.time()-p.stat().st_mtime)
PY

# Watcher
python scripts/champion_signal_watcher_health.py
cat logs/paper_status/champion_signal_watcher.meta.json
test -d /proc/$(cat logs/paper_status/champion_signal_watcher.pid) && echo alive || echo DEAD

# Parallel exporters HTTP
for p in 9101 9102 9103 9104 9105; do echo -n ":$p "; curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:$p/metrics; done
```

---

**S2 verdict: degraded** — ports 9101–9104 / 9090 / 3000 UP, 9105 DOWN; stack is scrape-capable; Champion **status** economics look clean (drift 0). **Metrics may not fully tell the truth right now** because the dual-arm exporter still references unmounted `data-mount` absolute paths (P0 verify-with-curl). On top: watcher dead (P1), lookout streams dead (P1), Sacred drift UX trap (P1), rejection_rate and trail-alert semantics still misleading (P1/P2).
