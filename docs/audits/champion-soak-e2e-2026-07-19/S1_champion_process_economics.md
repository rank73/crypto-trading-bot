# S1 — Champion process & economic path

**As of:** 2026-07-19T10:30:00Z (status snapshot `written_at` ~2026-07-19T10:29:49Z; soak log active through ~11:29 local / ~10:29 UTC)  
**Agent:** S1  
**Domain:** Champion process identity + economic path health  
**Verdict:** **degraded**

**Scope note:** Read-only. No restarts, kills, or config changes. Live runtime preferred over prior markdown.

---

## Executive snapshot

| Check | Result |
|-------|--------|
| Process alive & PID consistent | **PASS** — PID `495496` |
| Config / arm identity vs spine | **PASS** — Wave-1 dynamic-guards path |
| Status freshness | **PASS** — rewrites ~every 60s; prices/unrealized moving |
| Equity / ledger / harness alignment | **PASS** — drift `$0.00` |
| Kill switch / daily loss | **PASS** — both false |
| Trail-off sentinel (post Wave-1 session) | **PASS** — no new `trailing_stop` closes after session start |
| Dual-TF micro layer | **PASS** — micro_confirmation ON, last verdict pass |
| Economic activity (closes / new sample) | **FAIL / stalled** — last RT 2026-07-16; session unique 15m = 3 |
| Lifetime sample hygiene | **FAIL** — trail+purge dominate exit mix |
| Error log hygiene | **FAIL** — RSI min-size ERROR every ~10s loop |

Overall: **ops + measurement integrity hold; economic measurement program is degraded by stall + contaminated lifetime sample + error flood.**

---

## Identity verification

### Process triple-check

| Source | Value |
|--------|------:|
| `logs/paper_status/champion.pid` | **495496** |
| `champion_status.json` → `process_pid` | **495496** |
| `/proc/495496` | **alive** — `Name: python3`, State S, VmRSS ~1.1 GiB |
| Soak log (live tail) | Looping ~10 s; selector + Stoch/RSI run; status rewrite ~60 s |

`/proc/495496/cmdline` is not text-readable via the audit reader (NUL-separated binary). Identity is confirmed instead from:

1. Live status `config_path` + `process_pid` match PID file.  
2. Session start banner in `champion_soak.log` (2026-07-14 17:57:57 local ≈ `soak_started_at` 16:57:57Z):

```text
[CHAMPION SELECTOR LIVE] effective_preset=stoch_rsi_ens (Stochastic + RSI)
  Config: experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml
[SoakLedger] restored champion: 30 closes, realized_pnl=$27.2595
[OpenPositionsLedger] restored champion: 2 open positions
```

No other Champion main PID observed under this status path.

### Live identity fields (status)

| Field | Live value | Spine / AGENTS expect |
|-------|------------|------------------------|
| `arm` | `champion_bc72h_progress_dynamic` | match |
| `economic_subject` | `champion_soak` | match |
| `config_path` | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | match |
| `strategy_preset` / `signal_identity` | `stoch_rsi_ens` | match (not pure S4) |
| `mode` | `paper` | match |
| Primary TF | `signal_timeframe` / `backtest_interval` = **15m** | match |
| Micro TF | `micro_confirmation.enabled=true`, interval **1m**, mode `filter_at_close` | match (by design) |
| Trail (YAML) | `trailing_stop.enabled: false` (all regime_adjustments off) | match OFF |
| IL / dynamic ensemble | YAML `intelligence_layer.enabled: false`, `dynamic_ensemble.enabled: false` | match OFF |
| Funding | YAML `enable_funding_accrual: true`; status funding fields **0.0** | ON in config; paid=0 live |
| Max hold | **336h** | match |
| Fee | `metrics.fee_rate` **0.001** | match |
| Harness path | `harness_execution_path: true`, `equity_source: harness_economic_equity` | expected Champion path |
| Execution model | `enable_live_execution_model: true`, `execution_dry_run: true` | paper dry-run |
| Selector | ON; last regime **bear_trend**; enabled **Stochastic** only (RSI weight 0) | live regime-dependent |
| Soak session start | `2026-07-14T16:57:57Z` | Wave-1 post-fix lineage |
| Cumulative lineage | `2026-07-04T21:59:26Z` | multi-day program |

---

## Economics (point-in-time ~10:29Z)

| Metric | Value |
|--------|------:|
| Initial balance | $10,000.00 |
| Total balance / equity | **~$10,042.33** (moves with mark) |
| Realized PnL | **+$29.0182** |
| Unrealized PnL | **~+$13.32** (mark-dependent) |
| Drawdown % | **~0.13%** |
| Deployed entry notional | **$893.20** |
| Deployed mark notional | **$0.00** (see F-S1-008) |
| Open positions | **3** |
| Closed trades (lifetime) | **32** |
| Session round-trips | **2** (both trading) |
| Session realized | **+$1.7587** |
| Kill switch | **OFF** (limit 20%) |
| Daily loss triggered | **false** |

### Drift / dual-accounting

| Check | Value |
|-------|------:|
| `equity_drift_usd` | **0.0** |
| `ledger_status_drift` | **false** |
| `ledger_status_drift_usd` | **0.0** |
| `pnl_source_drift_usd` | **0.0** |
| ledger / harness / status realized | **all 29.0182** |

Ledger summary (`logs/paper_status/ledger/champion_ledger_summary.json`) agrees: 32 closed, 3 open, realized 29.0182, session_realized 1.7587.

**Ops integrity bar (spine): PASS** for equity accounting on Champion.

### Exit mix (lifetime closed book)

| Exit reason | Count | Share |
|-------------|------:|------:|
| trailing_stop | 14 | 43.8% |
| stale_restored_purge | 8 | 25.0% |
| slot_release | 4 | 12.5% |
| take_profit | 3 | 9.4% |
| manual_close | 3 | 9.4% |
| stop_loss | 0 | 0% |
| max_hold | 0 | 0% |
| **Canonical share** (`exit_mix_canonical_share`) | | **0.0938** |

Canonical here ≈ take_profit / closed (3/32). Trail+purge alone are **68.8%** of lifetime exits → sample unusable for edge claims without windowing (S5).

**Trail-off sentinel (post-fix):** last ledger `trailing_stop` close is **2026-07-13T03:07:15Z** (`BTC/USDT:26`). Current session started **2026-07-14T16:57:57Z**. Session exits: two `slot_release` only (Jul 15 + Jul 16). **No new trail exits while trail config OFF.**

### Open book (3 longs, mark ~$64,604)

| ID | Side | Regime (at entry) | Age h | Entry | Mark uPnL | Deployed | SL | TP | Dist entry→SL | Dist entry→TP | Dist mark→TP | Hold remaining |
|----|------|-------------------|------:|------:|----------:|---------:|---:|---:|--------------:|--------------:|-------------:|---------------:|
| `BTC/USDT:28` | long | **low_vol_ranging** | ~151.3 | 62966.09 | ~+$11.5 | $442.75 | 58558.46 | 65484.73 | **7.0%** | **4.0%** | ~1.4% | ~184.7h |
| `BTC/USDT:30` | long | **bear_trend** | ~105.3 | 64701.70 | ~−$0.3 | $228.08 | 61466.61 | 67289.77 | **5.0%** | **4.0%** | ~4.2% | ~230.7h |
| `BTC/USDT:31` | long | **bear_trend** | ~64.5 | 63987.67 | ~+$2.1 | $222.37 | 60788.29 | 66547.18 | **5.0%** | **4.0%** | ~3.0% | ~271.5h |

Geometry matches YAML `exit_strategy.long` (LVR 7/4, bear_trend 5/4). Max hold 336h — oldest leg still has ~7.7 days. No position near max_hold or SL. `:28` is closest to TP (~1.4% mark distance).

`open_by_regime`: low_vol_ranging=1, bear_trend=2.  
YAML `live_entry_guards.regimes.bear_trend.max_open_in_regime: 2` → book is **at bear_trend cap** → explains `regime_max_open_bear_trend` rejections (30).

Global same-side symbol cap: `max_same_side_symbol: 3` → also at ceiling (3 BTC longs).

---

## Session vs lifetime counters

### Session metrics (`champion_status.metrics` — session-scoped funnel)

| Metric | Session |
|--------|--------:|
| signals_batches / poll | 2823 |
| signals_in / unique 15m | **3** |
| entries_attempted | 3 |
| entries_opened | **1** |
| exits_triggered | 2 |
| rejections_total | 1806 |
| slot_releases | 2 |
| connector_errors | 2 |
| loop_errors | 1 |
| poll_to_unique_ratio | **941.0** |
| unique_to_entry_pct | 33.33% |
| attempt_to_open_pct | 33.33% |
| rejection_rate_pct | 60200% (artifact of batch vs unique denom) |

**Rejection taxonomy (session):**

| Reason | Count |
|--------|------:|
| stale_signal | 1742 |
| regime_max_open_bear_trend | 30 |
| short_trading_disabled | 27 |
| ensemble_vote_partial_bear_chop | 4 |
| global_same_side_symbol_cap | 2 |
| extension_guard | 1 |

### Lifetime / ops counters (`champion_ops_counters.json`)

| Metric | Lifetime-ish |
|--------|-------------:|
| signals_in | 31 |
| signals_batches | 2851 |
| entries_attempted | 31 |
| entries_opened | 27 |
| exits_triggered | 21 |
| rejections_duplicate_side | 49 |
| rejections_other | 2765 |
| connector_errors | 49 |
| loop_errors | 8 |
| last_round_trip_at | **2026-07-16T18:00:12Z** |
| last_round_trip_reason | **slot_release** |
| last_exit_reason | slot_release |

Session open: `:30` (Jul 15 slot-replace of `:29`) + `:31` (Jul 16 slot-replace of `:27`); `:28` predates session (restored / carried).

### Regime PnL (closed attribution in status)

| Regime | Trades | PnL | WR |
|--------|-------:|-----:|---:|
| bear_trend | 26 | +25.42 | 38.5% |
| bear_chop | 2 | +6.45 | 100% |
| unknown | 4 | −2.85 | 25% |

Descriptive only — contaminated by trail/purge/manual; not promotion evidence.

---

## Last activity / stall assessment

| Event | When |
|-------|------|
| Last closed trade (ledger `_seq` 32) | **2026-07-16T18:00:12Z** — `:27` slot_release +$0.82 |
| Last new open | **2026-07-16T18:00:12Z** — `:31` |
| Prior session close | **2026-07-15T01:15:31Z** — `:29` slot_release +$0.94 |
| Status / loop activity | **Live now** — mark updates, selector, micro pass |
| Unique 15m signals this session (~4.5d) | **3** |
| Hours since last RT (as of audit) | **~64.5h** |

**Economically stalled for new closed sample:** process is not dead; it marks open book and runs the signal path, but:

1. Book full vs bear_trend + same-side caps.  
2. Very few unique 15m signals this session.  
3. Dominant rejections are `stale_signal` (re-poll of same bar) + cap blocks.  
4. No SL/TP/max_hold resolution on open legs in ~2.7 days.

This is **measurement program degradation**, not process death.

---

## Program bars (spine / AGENTS)

| Bar | Assessment |
|-----|------------|
| 1. Ops integrity | **Mostly PASS** — process, status age, equity_drift 0, kill switch explained, trail-off holds post-session. Degraded by error flood + adjacent watcher (S3). |
| 2. Measurement honesty | **PASS** for status↔ledger↔realized on Champion. Funnel % metrics misleading (batch denom). |
| 3. Sample hygiene | **FAIL** for all-time edge; post-Wave-1 clean window has only **2** slot_release RTs + 3 open — thin. |
| 4. Dual-TF honesty | **PASS** — micro ON; do not claim 15m-only path. |
| 5. Regime transfer | **Descriptive only** — bear_trend dominates closed count but contaminated; live book 2× bear_trend + 1 LVR held. |
| 6. Purpose clarity | **PASS** — Champion sole economic SOT identity intact. |

---

## Findings

### F-S1-001 — Economic sample stalled (no Champion close since 2026-07-16)

- **Severity:** **P1**
- **Claim:** Champion has produced no new closed trades for ~2.7 days; session has only 2 RTs (both slot_release) and 3 unique 15m signals despite continuous looping.
- **Evidence:**
  - `ops_counters.last_round_trip_at` = `2026-07-16T18:00:12.223655+00:00`
  - Ledger last line `_seq` 32 same timestamp
  - `metrics.signals_unique_15m` = 3; `entries_opened` = 1 this session
  - Open ages ~64–151h; iteration_count ~364k and rising
- **Impact:** Live economic SOT is not accumulating clean post-fix closed sample; Grafana “activity” can look alive while edge sample freezes.
- **Recommended action:** Owner decision only — (a) wait for TP/SL/max_hold natural resolution; (b) document clean-window policy for CONS; (c) do **not** restart to “force” trades. Cross-link S5 for window definition, S3 for signal sparsity root cause.

### F-S1-002 — Lifetime exit mix trail/purge-dominated (canonical share 9.4%)

- **Severity:** **P1** (sample hygiene; not current trail leak)
- **Claim:** All-time closed ledger cannot support edge claims; 14 trail + 8 purge vs 3 TP, 0 SL, 0 max_hold.
- **Evidence:** `champion_status.exit_reason_counts`; `exit_mix_canonical_share: 0.0938`; closed trades jsonl trail rows through 2026-07-13.
- **Impact:** Any all-time PnL or WR is contaminated (trail incident Jul 7–8/13, purges, manual closes).
- **Recommended action:** Defer edge math to S5 clean windows only; never promote from all-time mix. Optional future: annotate status with post-trail-off exit mix.

### F-S1-003 — RSI min-size ERROR every loop (noise drowning real faults)

- **Severity:** **P1** (ops signal quality)
- **Claim:** With selector enabling Stochastic only in bear_trend, RSI still runs and throws `Size 0.00098… below minimum 0.001` every ~10s; watchdog ALERT spam; ~81k+ `champion_errors.jsonl` lines.
- **Evidence:**
  - Live soak log: `Error in RSI: Size 0.0009809040488874964 below minimum 0.001` continuous
  - `watchdog_loop.log` ends with repeated RSI ALERTs + ratio alert
  - Status: selector_enabled_strategies `["Stochastic"]`, RSI weight 0.0
  - Errors file line numbers ~81386–81414 at audit
- **Impact:** Real connector/loop faults hidden; false severity in ops; log disk growth.
- **Recommended action:** Owner-approved fix later: skip RSI evaluate when weight=0 / not enabled, or demote min-size to DEBUG when strategy disabled. Do not restart soak solely for this during audit.

### F-S1-004 — Open book at regime + symbol caps (blocks new bear_trend entries)

- **Severity:** **P2** (expected design interacting with stall)
- **Claim:** 2× bear_trend open hits `max_open_in_regime: 2`; 3× BTC long hits `max_same_side_symbol: 3`; session recorded 30 `regime_max_open_bear_trend` + 2 global cap rejections.
- **Evidence:** `open_positions_detail`; YAML `live_entry_guards`; `rejection_reason_counts`.
- **Impact:** New entries require slot_release or natural exit; stall is partly by design of Phase F caps, not only signal drought.
- **Recommended action:** Document as designed; do not relax caps without owner charter. Slot_release already fired twice this session.

### F-S1-005 — Process identity & accounting healthy (positive control)

- **Severity:** **info**
- **Claim:** Champion main is the intended economic SOT process with zero equity/ledger drift.
- **Evidence:** PID file = status process_pid = live `/proc`; config path matches spine; `equity_drift_usd=0`; realized triple-match; kill_switch false; harness path true.
- **Impact:** Process/accounting are not the root of Grafana “bad economics” narratives; look at sample + observability (S2) + watcher (S3).
- **Recommended action:** None for identity; keep Champion as sole economic arm.

### F-S1-006 — Trail-off sentinel holds in Wave-1 session

- **Severity:** **info**
- **Claim:** No trailing_stop exits after 2026-07-14 session start; open legs carry `trailing_params.enabled: false` on post-session opens.
- **Evidence:** closed trades trail last 2026-07-13; open ledger `:30`/`:31` trail enabled false; YAML trail off.
- **Impact:** Current session does not re-contaminate via trail; historical trail still in all-time mix.
- **Recommended action:** Keep trail OFF; S5 should split pre/post trail-off windows.

### F-S1-007 — Micro confirmation active (dual-TF by design)

- **Severity:** **info**
- **Claim:** 1m micro layer is live; last BTCUSDT verdict pass / micro_confirmed; counts pass=66, veto=0, reduce=0.
- **Evidence:** `champion_status.micro_confirmation`; YAML micro_confirmation block.
- **Impact:** Integrity language must acknowledge dual-TF; not a leakage bug.
- **Recommended action:** None; S3 may analyze whether micro suppressed entries (currently no vetoes).

### F-S1-008 — `deployed_mark_notional` stuck at 0 with open book

- **Severity:** **P2**
- **Claim:** Status reports `deployed_entry_notional=893.20` but `deployed_mark_notional=0.0` while 3 positions marked with nonzero uPnL.
- **Evidence:** status fields at 10:29Z alongside open_positions_detail with current_price and unrealized_pnl.
- **Impact:** Exporter/Grafana panels that use mark notional may understate exposure (S2).
- **Recommended action:** Code path audit for mark notional fill on harness paper path (owner-ordered fix only).

### F-S1-009 — Funding accrual ON but cumulative paid always 0

- **Severity:** **P2**
- **Claim:** Config enables funding; all status/ledger funding fields 0; startup log shows FundingRateStore with epoch-1970 timestamps for BTCUSDT events.
- **Evidence:** YAML `enable_funding_accrual: true`; status funding_*=0; soak log `FundingRateStore BTCUSDT: 1115 events (1970-01-21 …)`.
- **Impact:** Possible non-functional funding path → economics miss funding cost on multi-day holds (ages 64–151h).
- **Recommended action:** S5/S6 or code audit of funding store timestamps vs accrual; not an emergency for drift (which is 0 by construction if funding never posts).

### F-S1-010 — Funnel / rejection_rate metrics misleading without unique-signal denominator

- **Severity:** **P2**
- **Claim:** `rejection_rate_pct=60200` and `poll_to_unique_ratio=941` reflect 60s poll vs 15m unique bars, not 60k% true rejection of economic signals. Watchdog even ALERTs “restart required for dedupe.”
- **Evidence:** metrics.funnel; watchdog_loop.log final ALERT; ops rebaseline warning at session start (`signals_batches 1289 -> 28`).
- **Impact:** False P0 appearance in Grafana/alerts (S2/S6); pressure to unnecessary restart.
- **Recommended action:** Fix metric definitions / alert thresholds; do not restart Champion solely for ratio=941.

### F-S1-011 — Adjacent: signal watcher meta stale / wrong daily file (cross-domain)

- **Severity:** **P1** (ops observability of signals; primary owner S3)
- **Claim:** Watcher meta still watches `paper_signals_20260716.jsonl`, `updated_at` 2026-07-16; not economic path death but blinds human/signal audit.
- **Evidence:** `logs/paper_status/champion_signal_watcher.meta.json`
- **Impact:** Human log / watcher health unhealthy while main loop fine → split-brain ops view.
- **Recommended action:** S3 full diagnosis; owner-ordered watcher rollover only (not Champion main restart).

---

## Open questions

1. Is funding store epoch corruption preventing accrual on long holds, or is paper funding intentionally zeroed?  
2. Why only 3 unique 15m signals in ~4.5d session — market regime, filters, or generator? (S3)  
3. Should CONS treat “slot_release-only clean window” as valid economic sample or require SL/TP/max_hold density first?  
4. Does exporter expose `deployed_mark_notional=0` into Grafana exposure panels? (S2)

---

## Cross-links

| ID | Domain |
|----|--------|
| **S2** | Grafana truth of equity/drift/exposure; alert noise from RSI errors & funnel ratio |
| **S3** | Signal watcher file mismatch; unique signal drought; stale_signal dominance |
| **S4** | Parallel soaks — Champion remains sole economic SOT |
| **S5** | Clean vs contaminated windows; exit mix; post-2026-07-14 sample thinness |
| **S6** | Watchdog RSI ALERT flood; lookout streams stale (Jul 12); restart pressure from ratio alert |
| **CONS** | Verdict **degraded**; rank F-S1-001/002/003 as Champion P1s |

---

## Reproduction / artifact paths

```bash
# PID triple-check
cat logs/paper_status/champion.pid
python3 -c "import json;print(json.load(open('logs/paper_status/champion_status.json'))['process_pid'])"
test -d /proc/$(cat logs/paper_status/champion.pid) && echo ALIVE

# Status age + economics
python3 -c "import json;s=json.load(open('logs/paper_status/champion_status.json'));print(s['written_at'],s['equity_drift_usd'],s['closed_trades'],s['ops_counters']['last_round_trip_at'],s['exit_mix_canonical_share'])"

# Ledger last close
tail -n 1 logs/paper_status/ledger/champion_closed_trades.jsonl

# Trail sentinel (should be empty for closes after 2026-07-14)
rg 'trailing_stop' logs/paper_status/ledger/champion_closed_trades.jsonl | tail

# Live RSI noise
tail -n 30 logs/paper_status/champion_soak.log | rg 'Error in RSI|enabled='
```

---

## Verdict

**degraded**

- **Not broken:** process, identity, status freshness, equity/ledger/harness alignment, kill switch, dual-TF micro, trail-off post-session.  
- **Degraded because:** economic closed-sample stalled; lifetime sample contaminated; continuous RSI error flood undermines ops signal; funnel metrics/alerts misleading; open book capped.  

Owner priority (S1-only, no execution): keep process running; fix error logging / metrics denominators when chartered; let S5 define the only windows allowed for any economic claim.
