# S1 — Champion process & economics
**As of:** 2026-07-22T20:31:00Z  
**Agent:** S1 (Champion process identity + economic path)  
**Campaign:** `docs/audits/champion-soak-e2e-2026-07-22/`  
**Mode:** Read-only (no restarts / config edits / commits)  
**Verdict:** **degraded**

**Summary:** Process identity, status freshness, kill switch, and equity/ledger arithmetic are **healthy**. Economic sample quality remains **degraded** (lifetime exit mix trail/purge-dominated; funding still $0; structure-TP overclamp incident left voided closes + restored legs; current process session has **0** round-trips; book full at bear_trend cap 4/4). Silent entry stall from Jul 20 deep audit is **not reproduced** on this session’s single unique 15m (1→1 open).

---

## Live snapshot

### Process / identity

| Field | Live value | Source |
|-------|------------|--------|
| PID (file) | **340152** | `logs/paper_status/champion.pid` |
| PID (status) | **340152** | `logs/paper_status/champion_status.json` → `process_pid` |
| PID (OS) | **alive** · `python3` · State **S** · VmRSS ~397 MiB · 35 threads | `/proc/340152/status` |
| Startup PID | **340152** | `champion_soak.log` startup diagnostics @ `2026-07-21T19:17:07Z` |
| argv (startup) | `main.py --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | soak log |
| cwd at start | `.` | soak log (udisks alias — same volume as `data-mount`) |
| git @ start | `champion/soak@aade5c1` dirty | soak log |
| Arm | `champion_bc72h_progress_dynamic` | status |
| Economic subject | `champion_soak` | status |
| Mode | `paper` | status |
| Config path | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | status + soak log + YAML |
| `strategy_preset` / `signal_identity` | **`stoch_rsi_ens`** (not pure S4 stoch-only) | status; YAML L212; soak banner |
| YAML name | historical `stoch_minimal` — documented as non-identity | YAML header L7–10 |
| Primary TF | **15m** (`signal_timeframe` / `backtest_interval`) | status |
| Micro TF | **1m** `micro_confirmation` ON · `filter_at_close` | status + YAML L17–33 |
| Selector | ON · last regime **`bear_trend`** · weights Stochastic=1.0 RSI=0.0 | status |
| Selector config | `experiments/configs/research/research_bt_promoted_v1.yaml` | status |
| Live per-candle HMM birth | **false** | status + freeze banner |
| IL / dynamic ensemble | **OFF** | YAML L112–116 |
| Trail | **OFF** (`trailing_stop.enabled: false`; freeze banner confirms) | YAML L90–91; soak log |
| Funding accrual config | **ON** (`enable_funding_accrual: true`) | YAML L43; soak freeze |
| Max hold | **336h** | status + YAML |
| Fee rate | **0.001** | status metrics + freeze |
| Harness path | **true** · `equity_source=harness_economic_equity` | status |
| Execution model / dry-run | true / true | status |
| Session start | `2026-07-21T19:17:07.892687+00:00` | status |
| Cumulative start | `2026-07-04T21:59:26.398540+00:00` | status |
| Status `written_at` (sample) | `2026-07-22T20:29:38Z` → `20:30:38Z` (~60s rewrite) | status re-read |
| Iteration count | ~81105 | status |

### Economics (point-in-time ~20:30Z)

| Metric | Value |
|--------|------:|
| Initial balance | $10,000.00 |
| Total balance / expected equity | **~$10,049.68** (moves with mark) |
| Realized PnL (status = ledger = harness) | **+$39.5351** |
| Unrealized PnL | **~+$10.15** (mark-dependent) |
| Drawdown % | **~0.097%** |
| Deployed entry notional | **$935.16** |
| Deployed mark notional | **$0.00** (still dishonest — open book exists) |
| Open positions | **4** |
| Closed trades (lifetime ledger lines) | **39** |
| Session round-trips / session closed | **0 / 0** |
| Session realized | **$0.00** |
| Kill switch | **OFF** (limit 20%) |
| Daily loss triggered | **false** |
| `equity_drift_usd` | **0.0** |
| `ledger_status_drift` | **false** |
| `ledger_status_drift_usd` | **0.0** |
| `pnl_source_drift_usd` | **0.0** |
| Funding paid (cum / closed / open) | **$0.00 / $0.00 / $0.00** |

Ledger summary (`logs/paper_status/ledger/champion_ledger_summary.json`, `updated_at` ~`2026-07-22T20:29:38Z`):

| Field | Value |
|-------|------:|
| arm | `champion` |
| closed_trades | 39 |
| open_positions | 4 |
| realized_pnl | 39.5351 |
| session_closed_trades | 0 |
| session_realized_pnl | 0.0 |
| funding_paid_cumulative | 0.0 |
| structure_tp_restore.at | 2026-07-21T19:17:06.692416+00:00 |
| structure_tp_restore.reversed_pnl | 2.5386 |
| structure_tp_restore.restored_ids | `BTC/USDT:32`, `:33`, `:34` |
| structure_tp_restore.prior_realized | 39.5351 |

**Arithmetic integrity bar: PASS** — no dual-accounting on realized equity identity.

### Open book (4 BTC longs, mark ~$65,897)

| ID | Side | Regime | Age h | Entry | uPnL ~ | Deployed | SL | TP | Hold rem. |
|----|------|--------|------:|------:|-------:|---------:|---:|---:|----------:|
| `BTC/USDT:32` | long | bear_trend | ~80.3 | 64289.13 | +5.42 | 216.81 | 61074.67 | 66860.69 | ~255.7h |
| `BTC/USDT:33` | long | bear_trend | ~45.5 | 65076.80 | +3.09 | 245.52 | 61822.96 | 67679.87 | ~290.5h |
| `BTC/USDT:34` | long | bear_trend | ~45.3 | 65161.63 | +2.70 | 239.38 | 61903.55 | 67768.09 | ~290.7h |
| `BTC/USDT:36` | long | bear_trend | ~17.3 | 66199.20 | −1.07 | 233.45 | 62889.24 | 68847.17 | ~318.7h |

- All entry geometries ≈ YAML bear_trend SL **5%** / TP **4%** (bc4 graft).  
- `open_by_regime.bear_trend = 4` = YAML `live_entry_guards.regimes.bear_trend.max_open_in_regime: 4` → **at cap**.  
- Trail params on open events: `trailing_params.enabled: false` (`champion_open_positions.jsonl`).  
- Max age ~80h << 336h max_hold; no SL proximity crisis on mark.

### Exit mix (lifetime closed book — status counts)

| Exit reason | Count | Share |
|-------------|------:|------:|
| trailing_stop | 14 | 35.9% |
| stale_restored_purge | 10 | 25.6% |
| take_profit | 6 | 15.4% |
| slot_release | 5 | 12.8% |
| manual_close | 3 | 7.7% |
| other | 1 | 2.6% |
| stop_loss | 0 | 0% |
| max_hold | 0 | 0% |
| **Canonical share** | | **0.1538** |

Canonical ≈ (TP+SL+max_hold)/closed = 6/39. Trail+purge alone ≈ **61.5%**. Improved vs Jul 20 (~0.086) only by more TPs; still not a clean edge sample.

**Trail-off sentinel:** last true `trailing_stop` close remains **`BTC/USDT:26` @ 2026-07-13T03:07:15Z**. No new trail exits while config trail OFF (PASS for this session).

**Ledger lines beyond status exit taxonomy:**  
- `_seq` 36: `BTC/USDT:35` · `structure_tp_invalid` · pnl **−0.7533** · closed `2026-07-21T18:38:45Z`  
- `_seq` 37–39: `:32`–`:34` · `voided_structure_tp_overclamp` · **pnl forced 0** (originals 2.7187 / 0.0668 / −0.2469) · voided_at restore window  
Status `exit_reason_counts` does not surface `voided_*` / `structure_tp_invalid` as separate buckets (`other=1` likely maps `:35`).

### Session funnel (`status.metrics` — this process)

| Metric | Value |
|--------|------:|
| signals_batches | 1932 |
| signals_unique_15m / signals_in | **1** |
| entries_attempted / opened | **1 / 1** |
| exits_triggered | 0 |
| rejections_total | 988 |
| rejection_rate_pct | **2200.0** (measurement artifact) |
| poll_to_unique_ratio | 1932.0 |
| unique_to_entry_pct | 100% |
| attempt_to_open_pct | 100% |
| session loop/connector errors (ops) | **0 / 0** |

**Rejection taxonomy (session):**

| Reason | Count | Interpretation |
|--------|------:|----------------|
| stale_signal | 966 | poll re-drops (expected noise) |
| short_trading_disabled | 9 | honest |
| regime_max_open_bear_trend | 8 | honest — book at cap 4 |
| micro_stack_veto | 5 | honest micro path |

### Ops / lifetime counters (`champion_ops_counters.json`)

| Metric | Value |
|--------|------:|
| signals_in / batches | 45 / 1976 |
| entries_attempted / opened | 45 / 31 |
| exits_triggered | 25 |
| session_closed_trades | **0** (agrees with ledger) |
| session_signals_in / batches | 1 / 1932 |
| loop_errors / connector_errors (lifetime) | 8 / 49 |
| session loop/connector | 0 / 0 |
| last_exit_reason / last_exit_at | `take_profit` / `2026-07-21T18:38:49Z` (pre-session; voided later) |
| last_round_trip_at | **null** |
| structure_tp_reversed_pnl | 2.5386 |

### Micro confirmation (live)

| Field | Value |
|-------|-------|
| enabled / mode / micro_interval | true / `filter_at_close` / **1m** |
| BTC last_verdict | `reduce` · mult 0.5 · reasons `micro_momentum_against_long`, `reduced_counter_momentum` |
| BTC counts | pass=13 · veto=0 · reduce=10 |
| intrabar_health | 0.85 · label flat |

### Economic activity since Jul 20 deep audit (~16:50Z, closed=35, open=`:32` only)

| Event | When (UTC) | Notes |
|-------|------------|-------|
| Open `:33` | 2026-07-20T23:15Z (bar 23:00) | trail params off |
| Open `:34` | 2026-07-20T23:30Z (bar 23:15) | trail params off |
| Open `:35` | 2026-07-21T17:30Z (bar 17:15) | later invalid |
| structure_tp amend TP→65224.8 on `:32`–`:34` | 2026-07-21T18:38:45Z | `amend_reason=structure_tp_nday_close` |
| Close `:35` `structure_tp_invalid` | 2026-07-21T18:38:45Z | −$0.75 |
| Close `:32`–`:34` as take_profit @ 65224.8 | 2026-07-21T18:38:49Z | overclamp false TPs |
| Restore `:32`–`:34` + reverse +$2.5386 | 2026-07-21T19:17:06Z | `restore_after_structure_tp_overclamp`; void closed rows |
| Process restart / session start PID 340152 | 2026-07-21T19:17:07Z | current SOT process |
| Open `:36` | 2026-07-22T03:30Z (bar 03:15) | **only session unique→entry** |
| Session closes | none | session_round_trips=0 |

**Silent-entry re-check (Jul 20 P0):** this session unique_15m=1, entries_opened=1 → **stall not observed** on the available unique. Residual risk remains (low unique count; bug may still exist when multi-unique + fill rails fail). See S3 for broader funnel.

---

## Findings

### F-S1-001 — Process identity, status freshness, and equity arithmetic healthy
- **Severity:** info  
- **Claim:** Champion SOT process is the live economic vessel: PID triple-match, status rewrites ~60s, kill OFF, harness path ON, realized triple-agree, equity drift $0.  
- **Evidence:**  
  - `champion.pid` = status `process_pid` = `/proc/340152` alive  
  - Startup diagnostics: pid 340152, config path, preset `stoch_rsi_ens`, trail OFF, funding ON, fee 0.001  
  - `written_at` advanced 20:29:38Z → 20:30:38Z; mark/uPnL moving  
  - `realized_pnl` = `ledger_realized_pnl` = `harness_realized_pnl` = **39.5351**; `equity_drift_usd=0`; `ledger_status_drift=false`  
  - Ledger summary open=4 closed=39 matches status  
- **Impact:** Ops integrity bar for Champion process **PASS**. Safe to treat status/ledger as coherent cash identity for realized books.  
- **Recommended action:** None for arithmetic. Continue monitoring status age and drift gauges (S2).

### F-S1-002 — Lifetime closed sample still contamination-dominated (canonical share 15.4%)
- **Severity:** P1 (sample hygiene; not process failure)  
- **Claim:** Full-history realized PnL (+$39.54 / 39 closes) is **not** a clean SL/TP/max_hold edge sample.  
- **Evidence:** `exit_reason_counts`: trail 14 + purge 10 + slot 5 + manual 3 + other 1 + TP 6 → `exit_mix_canonical_share=0.1538`. SL=0, max_hold=0. Last trail 2026-07-13; purges through Jul 19.  
- **Impact:** Any Grafana/owner claim of edge from lifetime WR/PnL mixes restart ops with strategy exits.  
- **Recommended action:** Edge claims only on post trail-off + post-purge windows; exclude voided structure_tp rows and restore scars (S5). Do not restart soak to “clean” mix (worsens purge risk).

### F-S1-003 — Funding accrual still $0 despite config ON + multi-day holds
- **Severity:** P1  
- **Claim:** Cost completeness is incomplete; funding does not appear in closed or open books.  
- **Evidence:**  
  - YAML `enable_funding_accrual: true`; freeze banner same  
  - Status `funding_paid_cumulative|closed|open` all **0.0**; ledger summary 0.0  
  - All 39 closed JSONL rows `funding_paid: 0.0` (grep: no non-zero)  
  - Open legs ages 17–80h → multiple 8h funding intervals should have occurred if accrual ran  
  - Cache files exist: `data/funding/BTCUSDT_funding_rates.json` (non-empty rates)  
  - Prior seed: D4/D6 Jul 20 same finding (P1-5)  
- **Impact:** Realized and uPnL overstate true futures economics for long BTC holds; cost model not trustworthy for promotion/edge.  
- **Recommended action:** Owner-ordered debug of `FundingRateStore` preload + `apply_funding_to_closed_trade` / MTM accrue path on harness (code exists in `trading_bot/funding.py`, `execution_helpers.py`). Do not restart solely for this during audit.

### F-S1-004 — Structure-TP overclamp incident left accounting scars (voided closes + restore)
- **Severity:** P1  
- **Claim:** On 2026-07-21 ~18:38Z, structure_tp path over-clamped TPs on in-range legs `:32`–`:34`, forced near-market TPs, closed them, then an owner/script restore zeroed PnL and re-opened with original geometry; `:35` remains a real `structure_tp_invalid` close (−$0.75).  
- **Evidence:**  
  - Open ledger: amend `structure_tp_nday_close` then `restore_after_structure_tp_overclamp`  
  - Closed JSONL `_seq` 36–39 voided/invalid reasons; `structure_tp_restore` in ledger summary reverse **2.5386**  
  - Script path: `scripts/restore_champion_legs_after_structure_tp_incident.py`  
  - YAML now documents `structure_tp.mode: extended_only` (L77–88) as post-incident fix  
  - Current open `:32`–`:34` show restored original TPs (~4% bc4), not 65224.8 clamp  
- **Impact:** Closed count includes voided rows; exit-mix / last_exit labels can mislead; economic history requires explicit void exclusion. Live open book geometry currently consistent post-restore.  
- **Recommended action:** S5 window definition must exclude voided `_seq` 37–39; treat `:35` as non-canonical. Keep structure_tp extended_only; no further silent restore without ledger audit trail.

### F-S1-005 — Current process session: zero closed sample; book full; low unique throughput
- **Severity:** P2 (economic measurement progress)  
- **Claim:** PID 340152 (~25h uptime) has **no** session round-trips; only one unique 15m → one open (`:36`); further candidates blocked at cap / micro stack. Process is marking-to-market, not generating new closed edge sample.  
- **Evidence:** `session_round_trips=0`, `session_closed_trades=0`, `last_round_trip_at=null`; unique_15m=1; entries_opened=1; open_by_regime bear_trend=4=cap; rejections `regime_max_open_bear_trend=8`, `micro_stack_veto=5`.  
- **Impact:** Session panels showing activity risk overclaim; post-session clean window still empty for closes.  
- **Recommended action:** Accept hold-only measurement until natural TP/SL/slot; do **not** restart to force turnover. S3 should confirm unique-signal undercount vs raw birth.

### F-S1-006 — Silent entry stall (Jul 20 P0) not reproduced this session; residual risk
- **Severity:** P2 (was P0 on multi-unique n=4→0 opens)  
- **Claim:** This session’s single unique filter survivor **did** open (`:36`). Prior silent harness fill death not re-observed under n=1.  
- **Evidence:** session `entries_attempted=1`, `entries_opened=1`, `unique_to_entry_pct=100`; open ledger `:36` @ 2026-07-22T03:30:09Z. Contrast Jul 20 D2/D4: unique 4, opened 0.  
- **Impact:** Cannot declare P0 fixed — sample size 1; instrumentation still recommended.  
- **Recommended action:** Keep harness skip instrumentation on backlog (Jul 20 P0-1); re-evaluate when unique_15m ≥ few with non-cap path.

### F-S1-007 — `rejection_rate_pct=2200` remains a measurement lie
- **Severity:** P1 (observability; reaffirms D6)  
- **Claim:** Rate divides poll rejection events by unique signals (988/1×100… or 22 economic/1), not “% of opportunities blocked.”  
- **Evidence:** status `rejection_rate_pct: 2200.0`, `rejections_poll_noise: 966`, `stale_signal: 966`.  
- **Impact:** Watchdog/Grafana permanent red; false crisis narrative.  
- **Recommended action:** S2/S6 — redefine rate; exclude stale poll noise. Cross-link F-D6-002.

### F-S1-008 — `deployed_mark_notional=0` with four open longs
- **Severity:** P2  
- **Claim:** Field still zero while deployed entry notional $935 and uPnL nonzero.  
- **Evidence:** status fields; equity still coherent via harness identity.  
- **Impact:** Deployment/exposure panels understate mark exposure.  
- **Recommended action:** Fix harness MTM status export (defer; not economic arithmetic).

### F-S1-009 — udisks path alias at process start (ops debt)
- **Severity:** P2  
- **Claim:** Champion started under `data-mount` cwd; volume now mounted as `data-mount`. Not two repos.  
- **Evidence:** soak log startup `cwd` / `project_root` = `.../data-mount/...`; lookout sources still cite `data-mount` paths; live status readable under current mount.  
- **Impact:** Restart risk if tooling hard-codes old path; lookout lag already shows path-era PIDs (positions lookout stuck on Jul 19 window — S6).  
- **Recommended action:** Owner remount hygiene **after** audit; do not restart soak solely to fix argv/cwd during audit.

### F-S1-010 — YAML name `stoch_minimal` vs live preset `stoch_rsi_ens`
- **Severity:** info  
- **Claim:** Filename/historical “stoch_minimal” is **not** pure S4; live identity is `stoch_rsi_ens` + regime selector (bear_trend → Stochastic only).  
- **Evidence:** status `strategy_preset`/`signal_identity`; YAML L7–10, L212; soak banner “Wave1 identity: NOT pure S4”.  
- **Impact:** Prevents wrong H-1001 / pure-stoch comparisons.  
- **Recommended action:** None — document-only awareness.

---

## Open questions

1. Is funding store empty at runtime despite on-disk cache (preload window / symbol key / apply path)? Needs code+runtime log probe (owner-ordered).  
2. Why only **1** unique 15m in ~25h of bear_trend Stochastic — birth silence vs filter absorption (S3)?  
3. Do voided structure_tp rows remain in `closed_trades` count forever, or is a ledger compact planned?  
4. Lookout `champion_positions` `updated_at` lagging / recent stuck at Jul 19 — process dead or offset bug (S6)?  
5. Residual silent-entry risk: will multi-unique non-cap windows still drop at harness without rejection?

---

## Cross-links

| Topic | Agents |
|-------|--------|
| Structure_tp void/restore contamination window | **S5**, CONS |
| Funding $0 root cause | S1 · D4 historical · code `trading_bot/funding.py` |
| Rejection rate / poll inflation / watchdog | **S2**, **S6** |
| Unique signal birth / watcher | **S3** |
| Parallel soak inventory | **S4** |
| Lookout/watchdog path aliases (data-mount) | **S6**, S0 orchestrator |
| Silent entry (prior P0) | S1 F-S1-006 · Jul 20 D2/D4 |
| Trail-off sentinel | S1 · S5 |

---

## Verdict matrix (audit bars)

| Bar | Result |
|-----|--------|
| 1. Ops integrity (process, status age, equity drift, kill) | **PASS** (cwd alias P2 only) |
| 2. Measurement honesty (status↔ledger↔harness) | **PASS** on realized; **FAIL** funding & rejection_rate |
| 3. Sample hygiene | **FAIL** lifetime; session closes empty |
| 4. Signal path (S1 scope: session open path) | **PASS** n=1 open; residual silent-entry risk |
| 5. Purpose clarity | **PASS** — Champion sole SOT identity fields correct |
| 6. Regime transfer / edge claims | **N/A / do not claim** — contaminated lifetime |

**Overall S1 verdict: degraded** — healthy process + accounting identity; degraded economic measurement vessel (funding, exit mix, post-incident ledger scars, empty session closed sample).
)
