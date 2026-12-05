# R1 — Live soaks & economic path

**As of:** 2026-07-22T20:48:00Z  
**Agent:** R1  
**Campaign:** `docs/audits/repo-fragmentation-full-2026-07-22/`  
**Repo cwd:** `.`  
**Branch:** `champion/soak` @ `aade5c1` (dirty tree; not re-audited here)  
**Mode:** Read-only (no restarts, kills, config edits, or commits)  
**Verdict:** **degraded**

| Layer | Verdict | One-line |
|-------|---------|----------|
| Champion process + accounting flags | **healthy** | PID 340152 alive; status age ~5s; `equity_drift_usd=0`; kill OFF |
| Champion economic sample (edge) | **broken** | Lifetime trail/purge/voided contamination; session closes = 0 |
| Sidecars (watchdog / watcher / notifier) | **broken** | Absolute path `data-mount` unmounted; supervision blackout |
| Metrics exporter :9101 | **broken** | HTTP 200 + Prometheus `up`, but **zero sample lines** |
| Parallel research fleet | **degraded** | CapV2/GRC/RTHI alive; Breakout down; Sacred drift noise |

**Headline:** Champion **main still trades and rewrites status**. Ops supervision and signal observability are **down** after udisks remount renamed the volume from `data-mount` to `data-mount`. Do not treat Grafana/Prometheus :9101 gauges as truth until the exporter path is repaired. Do not claim edge from lifetime realized **+$39.54**.

---

## Scope

Checked:

1. Live processes: `main.py`, exporters, watchdog, watchers, notifiers, Prometheus, Grafana.  
2. Status freshness and economic fields for Champion and Sacred.  
3. Live Champion config path vs AGENTS.md identity table.  
4. Ledger files under `logs/paper_status/ledger/champion_*`.  
5. Ports 9101–9105, 9090, 3000.  
6. Read-safe health scripts: `scripts/infra_health_check.py`, `scripts/champion_signal_watcher_health.py`.  
7. Trail-off / sample hygiene from ledger + YAML + status (evidence only).

Seeds re-verified (not copied as fact):  
`docs/audits/champion-soak-e2e-2026-07-22/REPORT_CONSOLIDATED.md`, `S1_champion_process_economics.md`.

---

## Inventory

### Mount / path alias (root of sidecar failure)

| Item | Live fact |
|------|-----------|
| Active mount | `/dev/mapper/luks-a8381ba0-…` → **`<local-data-dir>`** |
| Legacy path | **`<local-data-dir>` does not exist** (`ls` → No such file) |
| Long-lived PWD / argv | Many Champion-repo processes still carry `PWD=…/data-mount/…` and absolute argv under that name |
| cwd inode behavior | Open FDs + cwd dentry still allow **relative** opens from soak mains → status keeps updating |
| Absolute reopen | New opens to `data-mount/...` **fail** → watchdog log stop, watcher death, exporter hollow scrape |

### Process table (live ~20:47Z)

| Role | Class | PID | etime (approx) | cwd / PWD | argv (abbrev) | State |
|------|-------|----:|----------------|-----------|---------------|-------|
| **Champion main** | Champion SOT | **340152** | ~1d 1.5h (start Tue Jul 21 19:17 UTC) | cwd residual; PWD=`…/data-mount/…` | `python3 main.py --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | **alive** · ~1.3% CPU · status writing |
| **Sacred main** | Comparator | **14526** | ~2d 14.5h (Mon Jul 20 06:15 UTC) | same volume residual | `python3 main.py --config experiments/configs/max_volume.yaml` | **alive** · ~1.7% CPU |
| Metrics exporter :9101 | Champion+Sacred obs | **14537** | ~2d 14.5h | argv **hard-coded `data-mount`** | `champion_prometheus_exporter.py --champion-status …/data-mount/…/champion_status.json --port 9101 --include-sacred` | **alive** · ~16% CPU · **metrics body empty** |
| Watchdog bash loop | Ops | **14528** | ~2d 14.5h | absolute log/script under `data-mount` | `paper_soak_watchdog.py --expect-running --max-age-seconds 180` every 300s | **alive PID, dead duty** (last log tick **20:08:50Z**) |
| Telegram webhook | Ops | **14735** | ~2d 14.5h | argv under `data-mount` | `grafana_telegram_webhook.py` | **alive** (not re-proven end-to-end) |
| CapV2 main | Research | **16474** | ~2d 14.5h | `../worktrees/champion-scalp-1m` | `main.py --config …/paper_stoch_minimal_v1_micro_15m_capacity_v2.yaml` | **alive** · ~12% CPU · empty book |
| CapV2 exporter :9103 | Research | **16472** | same | worktree | `capacity_v2_prometheus_exporter.py --port 9103` | **alive** · samples present |
| GRC main | Research | **16493** | same | `../worktrees/grc-bear-spot` | `main.py --config …/grc_bear_spot_v0.yaml` | **alive** · ~12% CPU · 3 open |
| GRC exporter :9104 | Research | **16821** | same | worktree | `champion_prometheus_exporter.py --port 9104` | **alive** · samples present |
| RTHI main | Research | **16603** | same | `../worktrees/opportunity-perception-rthi` | `main.py --config …/paper_rthi_witness_soak.yaml` | **alive** · 0 entries by design |
| RTHI exporter :9102 | Research | **16617** | same | worktree | `rthi_exporter.py --port 9102` | **alive** · samples present |
| Signal watcher | Champion sidecar | pidfile **340243** | started with Champion session | meta watched `data-mount` path | `watch_champion_human` family | **DEAD** (`/proc` gone) |
| Trade notifier | Champion sidecar | pidfile **340349** | session start | — | — | **DEAD** |
| Breakout dual-TF | Experimental | — | — | — | — | **inactive** (:9105 down) |
| Prometheus | Infra | **14275** | ~2d 14.5h | docker | `--config.file=/etc/prometheus/prometheus.yml` | **alive** :9090 |
| Grafana | Infra | **14385** | ~2d 14.5h | docker | grafana server | **alive** :3000 |

### PID files vs reality

| File | Value | Alive? |
|------|------:|:------:|
| `logs/paper_status/champion.pid` | 340152 | yes |
| `logs/paper_status/sacred.pid` | 14526 | yes |
| `logs/paper_status/metrics_exporter.pid` | 14537 | yes |
| `logs/paper_status/watchdog_loop.pid` | 14528 | yes (loop useless) |
| `logs/paper_status/telegram_alert_webhook.pid` | 14735 | yes |
| `logs/paper_status/champion_signal_watcher.pid` | 340243 | **no** |
| `logs/paper_status/champion_trade_notifier.pid` | 340349 | **no** |

### Ports

| Port | HTTP probe | Listener | Prometheus target health |
|-----:|------------|----------|--------------------------|
| 9101 | 200 | exporter PID 14537 | `champion_soak` **up** (hollow body — see findings) |
| 9102 | 404 on `/` (exporter still scrapes `/metrics`) | RTHI exporter 16617 | `rthi_witness` **up** |
| 9103 | 200 | CapV2 exporter 16472 | `capacity_v2_soak` **up** |
| 9104 | 200 | GRC exporter 16821 | `grc_bear_spot` **up** |
| 9105 | fail | none | `breakout_dual_tf_soak` **down** |
| 9090 | 302 | Prometheus | n/a |
| 3000 | 302 | Grafana | n/a |

### Champion identity (live vs AGENTS.md)

| Field | AGENTS / spine claim | Live status / process | Match? |
|-------|----------------------|------------------------|:------:|
| Config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | same in argv + `config_path` | **yes** |
| Arm | `champion_bc72h_progress_dynamic` | same | **yes** |
| Economic subject | `champion_soak` | same | **yes** |
| Status path | `logs/paper_status/champion_status.json` | same; age **~5s** | **yes** |
| Primary TF | 15m | `signal_timeframe=15m`, `backtest_interval=15m` | **yes** |
| Micro 1m | by design ON | `micro_confirmation.enabled=true`, `micro_interval=1m` | **yes** |
| Trail | OFF | YAML `trailing_stop.enabled: false`; no new trail closes | **yes** |
| Funding | ON · max_hold 336h · fee 0.001 | status max_hold 336; YAML fee_rate 0.001; funding fields 0.0 paid | config **yes** / paid **$0** |
| Preset | not pure S4 | `strategy_preset=stoch_rsi_ens` / `signal_identity=stoch_rsi_ens` | documented non-pure |
| Mode | paper | `mode=paper`, `execution_dry_run=true`, harness path true | **yes** |

### Champion status snapshot (~20:46:47Z written_at)

| Metric | Value |
|--------|------:|
| `process_pid` | 340152 |
| Status age | **~5s** (fresh) |
| `iteration_count` | 82031 |
| `soak_started_at` | 2026-07-21T19:17:07.892687+00:00 |
| `cumulative_soak_started_at` | 2026-07-04T21:59:26.398540+00:00 |
| Initial / total balance | 10000.0 / **10049.3234** |
| Realized (status = harness = ledger flag) | **+39.5351** |
| Unrealized | ~+9.79 |
| `equity_drift_usd` | **0.0** |
| `ledger_status_drift` / USD | **false / 0.0** |
| `pnl_source_drift_usd` | **0.0** |
| Kill switch | **OFF** (limit 20%) |
| Daily loss triggered | false |
| Open / closed | **4 / 39** |
| `open_by_regime` | `bear_trend: 4` (at YAML cap) |
| Session round-trips | **0** |
| Session unique 15m → open | **1 → 1** (`entries_opened=1`) |
| Loop / connector errors | **0 / 0** |
| Funding paid (all fields) | **0.0** |
| `exit_mix_canonical_share` (status) | **0.1538** (uses inflated TP count) |
| `deployed_entry_notional` | 935.1563 |
| `deployed_mark_notional` | **0.0** (dishonest vs open book) |
| Selector regime | `bear_trend` |
| Drawdown % | ~0.10 |

### Sacred status snapshot (~age 30–40s)

| Metric | Value |
|--------|------:|
| Arm / config | `sacred` / `experiments/configs/max_volume.yaml` |
| PID | 14526 |
| Open / closed | 4 / 92 |
| Realized | +105.4114 |
| `equity_drift_usd` | **−403.6527** |
| Kill | OFF |
| Note | Comparator only — not peer economics |

### Ledger (`logs/paper_status/ledger/`)

| File | mtime note | Content summary |
|------|------------|-----------------|
| `champion_closed_trades.jsonl` | last write Jul 21 20:18 local | **39** lines |
| `champion_ledger_summary.json` | tracks status (~20:46Z) | closed=39 open=4 realized=39.5351 session_closed=0; `structure_tp_restore` present |
| `champion_open_positions.jsonl` | last event ~session open of `:36` | 118 event lines |
| `champion_ops_counters.json` | fresh with status | present |
| `sacred_*` | active | closed=92 session_closed=11 realized=105.4114 |

**Ledger-true exit mix (jsonl):**

| exit_reason | n |
|-------------|--:|
| trailing_stop | 14 |
| stale_restored_purge | 10 |
| slot_release | 5 |
| take_profit | **3** |
| manual_close | 3 |
| voided_structure_tp_overclamp | 3 |
| structure_tp_invalid | 1 |
| stop_loss / max_hold | 0 / 0 |

| Quantity | Value |
|----------|------:|
| Σ jsonl `pnl` | **+36.9965** |
| Status / summary realized | **+39.5351** |
| Gap | **+2.5386** (= `structure_tp_restore.reversed_pnl`) |
| Status TP count | 6 (inflated; includes voided legs still counted as TP in taxonomy) |
| Ledger-true canonical share (TP+SL+max_hold)/39 | **3/39 = 0.0769** |
| Last true `trailing_stop` | **2026-07-13T03:07:15Z** (trail-off sentinel **PASS**) |
| Session closed since 2026-07-21T19:17Z | **0** |

### Parallel soak status ages (worktrees)

| Arm | Status path | Age | Open / closed | Drift | PID |
|-----|-------------|----:|--------------:|------:|----:|
| CapV2 | `…/champion-scalp-1m/…/champion_micro_15m_cap_v2_status.json` | ~2s | 0 / 56 | 0.0 | 16474 |
| GRC | `…/grc-bear-spot/…/grc_bear_spot_status.json` | ~55s | 3 / 7 | 0.0 | 16493 |
| RTHI | `…/opportunity-perception-rthi/…/rthi_witness_status.json` | ~40s | 0 / 0 | 0.0 | 16603 |

### Health scripts (read-safe)

| Script | Result |
|--------|--------|
| `PYTHONPATH=. python scripts/infra_health_check.py` | **ALL PASS** (static/code integrity; does **not** prove live soak supervision) |
| `python scripts/champion_signal_watcher_health.py` | **`healthy: false`** — `pid_not_alive`; meta path still `data-mount`; expected path is `data-mount` |

### Watchdog evidence

- Last successful `watchdog_loop.log` tick: **`2026-07-22T20:08:50Z`** (then silence).  
- Log age at audit: **~39 minutes** and growing.  
- `watchdog_state.json` last useful window: `effective_champion_last_window_at=2026-07-22T20:08:50.968511+00:00`.  
- Write test to `<project-root>/.../logs/paper_status` → **fails** (path missing).  
- Alerts at last good tick: book concentration (4 BTC longs, single regime); burn-in elapsed with `promotion_ready=false`.

### Exporter :9101 body

- `curl http://127.0.0.1:9101/metrics` returns many `# HELP` / `# TYPE` lines.  
- **No non-comment sample lines** (`awk '!/^#/ && NF'` → empty).  
- Prometheus still marks target **up** (HTTP success ≠ metric truth).  
- Research exporters :9102–:9104 **do** emit samples (path args point at living worktrees).

---

## Findings

### F-R1-001 — Watchdog silent after `data-mount` path collapse

- **Severity:** P0  
- **Claim:** Watchdog bash PID is alive but cannot write or re-run checks on the real mount, so Champion has no live supervision loop.  
- **Evidence:**  
  - argv/log paths use `./...`  
  - That directory **does not exist** on host.  
  - Last log line `=== 2026-07-22T20:08:50Z watchdog ===` then stop; age ~2300s+ at audit.  
  - `write_test_exit=1` against `data-mount` status dir.  
- **Impact:** Restarts, status-age kills, and burn-in/promotion alerts no longer run. A Champion crash would go unsupervised.  
- **Action:** Owner-only: restart **sidecar-only** watchdog with paths under `<project-root>/...` (or symlink `data-mount` → `data-mount` as temporary host fix). Do not restart Champion main without explicit order.

### F-R1-002 — Signal watcher and trade notifier dead; stale pidfiles

- **Severity:** P0  
- **Claim:** Champion signal observability sidecars are dead; pidfiles and meta still advertise old PIDs.  
- **Evidence:**  
  - `champion_signal_watcher.pid` = 340243 → **not alive**.  
  - `champion_trade_notifier.pid` = 340349 → **not alive**.  
  - Meta `updated_at=2026-07-22T03:30:09Z`; `watched_file` under `data-mount`.  
  - `champion_signal_watcher_health.py` → `healthy: false`, reasons `pid_not_alive` + path mismatch.  
  - Today’s signal jsonl `paper_signals_20260722.jsonl` size 514 B, age ~17h (stale vs living soak).  
- **Impact:** Human signal stream, lookout consumers, and alert path on new trades are dark. Agents can misread “watcher configured” as “watcher live”.  
- **Action:** Owner-only: clear stale pidfiles; relaunch watcher/notifier with `data-mount` absolute paths; verify meta `updated_at` advances.

### F-R1-003 — :9101 exporter hollow (Prometheus up, no samples)

- **Severity:** P0  
- **Claim:** Champion/Sacred metrics exporter answers HTTP 200 but publishes **no gauge samples**, so Grafana Champion panels that scrape :9101 are not trustworthy.  
- **Evidence:**  
  - Process 14537 argv: `--champion-status <project-root>/.../champion_status.json` (path missing).  
  - `/metrics` body: HELP/TYPE only; zero sample lines.  
  - Prometheus API: `champion_soak` health **up** at scrape time.  
  - Contrast: :9103/:9104 still emit labeled samples.  
- **Impact:** Scrape-green dashboards can show stale/empty series while Champion status file remains healthy on disk. Measurement honesty fails at the exporter hop.  
- **Action:** Owner-only: restart exporter with status paths under `data-mount` (and sacred path); confirm non-empty samples for `champion_equity`, `champion_status_age_seconds`, `champion_equity_drift_usd`. Cross-check R7.

### F-R1-004 — Lifetime economic sample contaminated (not edge-valid)

- **Severity:** P1  
- **Claim:** Lifetime closed book is dominated by trail, purge, slot, manual, and structure-TP incident rows; clean structural exits are too few for edge claims.  
- **Evidence:**  
  - Ledger-true: trail 14 + purge 10 = **61.5%**; true TP **3**; SL **0**; max_hold **0**.  
  - Status `exit_reason_counts.take_profit=6` vs ledger TP=3 (voided overclamp not removed from status taxonomy).  
  - Status canonical share **0.1538** vs ledger-true **0.0769**.  
  - Session since 2026-07-21T19:17Z: **0** closed, **0** round-trips.  
- **Impact:** Promoting or ranking strategy quality from soak PnL **+$39.54** is false.  
- **Action:** Keep trail-off freeze. Report edge only on a declared clean window (post-trail-off **and** post-structure-TP restore) with ledger-true exit taxonomy. Cross-link prior S5.

### F-R1-005 — Status realized vs raw jsonl sum disagree by structure-TP restore

- **Severity:** P1  
- **Claim:** Internal drift flags are green, but Σ jsonl `pnl` (**36.9965**) ≠ status/summary realized (**39.5351**); gap equals restore `reversed_pnl` **2.5386**.  
- **Evidence:**  
  - `champion_ledger_summary.json` → `structure_tp_restore.at=2026-07-21T19:17:06Z`, `restored_ids` `:32–:34`, `prior_realized=39.5351`.  
  - Three `voided_structure_tp_overclamp` rows with `pnl=0`.  
  - Status: `ledger_status_drift=false`, `equity_drift_usd=0.0` (identity under restore accounting, not raw line sum).  
- **Impact:** Agents who sum jsonl without restore semantics will “prove” dual-accounting that ops flags deny. Documentation must state which realized definition is SOT.  
- **Action:** Document SOT realized = status/harness after restore; exclude voided rows from edge; do not “fix” live numbers in audit. Optional later: export `ledger_jsonl_sum_pnl` metric for honesty.

### F-R1-006 — Sacred comparator equity_drift ~−$404

- **Severity:** P1 (observability noise; not Champion SOT)  
- **Claim:** Sacred shows large negative `equity_drift_usd` while open book exists; panels that mix arms will scare operators.  
- **Evidence:** `sacred_status.json` → `equity_drift_usd=-403.6527`, `equity_source=cash_plus_deployed_mark`, open=4, realized=+105.4114.  
- **Impact:** Comparator drift can be misread as Champion failure if dashboards omit `arm` filters.  
- **Action:** Keep Sacred labeled comparator-only; filter Grafana by `arm`; do not use Sacred PnL for promotion. Defer Sacred accounting fix unless owner charters it.

### F-R1-007 — Champion live identity matches AGENTS (info)

- **Severity:** info  
- **Claim:** Live Champion process, status, and YAML path match the AGENTS live-identity table.  
- **Evidence:** argv + `config_path` + arm + economic_subject + trail OFF + micro 1m + max_hold 336 + fee_rate 0.001 in YAML.  
- **Impact:** No identity fragmentation on the economic SOT config string (dirty git tree is separate R2 concern).  
- **Action:** None for identity; keep SOT table as written.

### F-R1-008 — Book full at bear_trend cap; session funnel thin but honest

- **Severity:** info / P2 for sample progress  
- **Claim:** Champion is not in silent-entry failure this session; unique→open is 1→1; further entries blocked by regime max open.  
- **Evidence:** `signals_unique_15m=1`, `entries_opened=1`, rejections include `regime_max_open_bear_trend=8`, `open_by_regime.bear_trend=4`.  
- **Impact:** Sample will not grow until exits free slots; edge window remains empty.  
- **Action:** Observe only; do not raise caps without owner order.

### F-R1-009 — `deployed_mark_notional=0` with open positions

- **Severity:** P2  
- **Claim:** Status reports zero deployed mark notional while four BTC longs and non-zero entry notional exist.  
- **Evidence:** `deployed_entry_notional=935.1563`, `deployed_mark_notional=0.0`, `open_positions=4`, `unrealized_pnl≈9.79`.  
- **Impact:** Any panel or risk view that uses mark notional understates exposure.  
- **Action:** Track as measurement debt (code change only with owner order). Prefer entry notional + uPnL for exposure until fixed.

### F-R1-010 — Parallel fleet purpose map (info)

- **Severity:** info  
- **Claim:** Five mains classify cleanly; Breakout is intentionally or effectively off.  
- **Evidence:** Process table + worktree cwds + ports above.  
- **Impact:** Prevents peer-economics confusion if inventory stays labeled.  
- **Action:** Keep CapV2/GRC/RTHI research-only; inventory each session (worktrees move).

### F-R1-011 — CapV2 / GRC CPU tax

- **Severity:** P2  
- **Claim:** Research soaks burn ~12% CPU each with limited economic value to Champion program.  
- **Evidence:** `ps` pcpu ≈12.2 (16474), ≈12.1 (16493) vs Champion ≈1.3. CapV2 open=0.  
- **Impact:** Host contention; not an integrity failure.  
- **Action:** Owner may stop CapV2 if idle tax is unwanted; do not stop during this audit.

### F-R1-012 — Trail-off sentinel still holds

- **Severity:** info  
- **Claim:** No new `trailing_stop` closes since trail disabled.  
- **Evidence:** Last trail close **2026-07-13**; YAML `trailing_stop.enabled: false`; session exits_triggered=0.  
- **Impact:** Contaminating trail mechanism is not re-polluting **new** closes.  
- **Action:** Keep freeze; retain sentinel check in future audits.

### F-R1-013 — `infra_health_check` PASS does not mean soaks healthy

- **Severity:** P2  
- **Claim:** Static infra script can ALL PASS while watchdog/watcher/exporter are broken.  
- **Evidence:** Script PASS at 20:47Z vs F-R1-001–003.  
- **Impact:** Agents may stop after green script and miss live ops failure.  
- **Action:** Treat live process/path inventory as required; do not use infra script alone as soak health gate.

---

## Cross-links

| Topic | Agents |
|-------|--------|
| Path / mount resilience, systemd, exporter restart design | **R7** |
| Git dirty tree, worktree sprawl, mount naming in scripts | **R2** |
| Config sprawl vs live SOT YAML | **R4** |
| Watcher funnel / lookout detail | prior S3; live re-check if signal path agent returns |
| Doc/bootstrap still naming `data-mount` | **R3** |
| Closed programs still present on disk | **R8** |

---

## Open questions

1. When did udisks last flip the label `data-mount` → `data-mount` (exact remount event)? Last good watchdog tick pins failure window **after 20:08:50Z** on 2026-07-22.  
2. Will owner prefer **host symlink** `data-mount → data-mount` (minimal blast) vs **sidecar restart** with rewritten paths?  
3. Is :9101 hollow-only a path-open failure, or did the exporter also enter an exception path that unregisters gauges? (Log shows `BrokenPipeError` on scrapes; path existence is already false.)  
4. Should status realized SOT remain post-restore **39.5351**, or should a future code change expose both jsonl-sum and restore-adjusted figures?  
5. CapV2 empty book: intentional pause or stalled research? (Out of Champion SOT scope.)  
6. Human log `champion_signals_human.log` mtime ~21:11 local while watcher PID dead — who wrote it (manual/script)? Confirm before trusting the file as live stream.

---

## Verdict summary

**Overall: degraded.**

- **Keep trusting for ops arithmetic on disk:** Champion status + harness flags (`equity_drift_usd=0`, kill OFF, fresh rewrite).  
- **Do not trust for edge:** lifetime exit mix and status TP count.  
- **Do not trust for supervision/obs:** watchdog, watcher, notifier, :9101 samples.  
- **Identity:** live Champion matches AGENTS SOT table.  
- **Owner first slice (recommended, not executed):** repair path alias or restart **sidecars only** (watchdog, exporter, watcher, notifier) onto `data-mount` paths; leave Champion/Sacred mains untouched unless ordered.
