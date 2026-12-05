# RESEARCH_LOG — Bot process & infrastructure

Bot-local process log. Research-edge hypotheses live in the research project;
this file tracks **infra / measurement / ops** decisions for
`crypto-trading-bot-clean`.

**Standing hierarchy (2026-07-16):** Champion soak = live economic SOT · H-1001 = **CLOSED** research · see `docs/decisions/CHAMPION_PROGRAM_SPINE.md`.

**Git branch map (locked):** `champion/soak` = Champion economic line · `research/rthi-batch-corpus` = RTHI only · do **not** treat `origin/integration/transition-post-batch2` as Champion (it points at RTHI history).  
**Agent rules:** Root `AGENTS.md` is the **Champion Decision Mining** charter (2026-07-23). Prior soak E2E audit charter archived under `docs/charters/`.

---









## 2026-07-23 — Grafana: Paper Soak Overview v19 decision mining panels

| Field | Value |
|-------|--------|
| **Roles** | Monitoring / measurement |
| **Summary** | Added edge-valid + paper_rejects metrics to exporter and a new **Decision mining & measurement** row on Paper Soak Overview (v19). Sidecar-only restart; Champion soak untouched. Live scrape already shows edge_valid n=3 share=0.075 and paper_rejects today=43 (stale_signal + regime_max_open). |
| **Artifacts** | `trading_bot/soak_prometheus.py` · `scripts/champion_prometheus_exporter.py` · `scripts/build_paper_soak_dashboard.py` · `monitoring/grafana/dashboards/paper_soak_overview.json` |
| **Next action** | Open Grafana Paper Soak Overview; confirm new row after provision reload (~30s) |

---

## 2026-07-23 — Owner restart: paper_reject_jsonl live path

| Field | Value |
|-------|--------|
| **Roles** | Owner order: restart |
| **Phase** | Post-P5 measurement activate |
| **Summary** | Restarted Champion via `scripts/restart_champion_soak.sh`. Old PID **630531** → new PID **972898**. Book restored **4/4** (`:32`, `:34`, `:36`, `:37`) same SL/TP. Realized **38.8837**, drift **$0**, closed n **40**, trail OFF, structure_tp extended_only. Config loads `paper_reject_jsonl.enabled: true`. Signal watcher restarted PID **972992** (healthy). Session RTs reset to 0 (expected). Archive: `logs/paper_status/archive/2026-07-23T182527Z_champion_manual_restart`. No strategy policy change beyond measurement emit path. |
| **Decisions** | Owner restart accepted; measurement reject stream armed for next live rejects |
| **Vetoes / overrides** | none |
| **Artifacts** | status · archive · `trading_bot/paper_reject_log.py` |
| **Next action** | On next reject: confirm `logs/paper_rich/champion_bc72h_progress_dynamic/paper_rejects_*.jsonl` grows; else check filter path. Periodic mining refresh still fine. |

---

## 2026-07-23 — Structured reject logger + measurement refresh

| Field | Value |
|-------|--------|
| **Roles** | Measurement follow-through |
| **Phase** | Post-P5 |
| **Summary** | Implemented **measurement-only** `paper_reject_jsonl` writer (`trading_bot/paper_reject_log.py`) hooked from live filter reject paths. Champion yaml flag `paper_reject_jsonl.enabled: true`. Tests green. **Does not affect running PID 630531 until owner restart.** Also re-ran 1m append + full P1–P4 refresh. No strategy/policy deploy. Trail stays OFF. |
| **Decisions** | (1) Reject stream ready; wait owner restart. (2) O3/O4 still blocked. |
| **Artifacts** | `trading_bot/paper_reject_log.py` · tests · yaml flag · `logs/champion_decision_mining/POST_P5_MEASUREMENT_HANDOFF.md` · refreshed P1–P4 |
| **Next action** | Owner: restart only if ready for reject jsonl live; else keep soak and run refresh periodically |

---

## 2026-07-23 — Post-P5 measurement: O1/O2/O6/O7

| Field | Value |
|-------|--------|
| **Roles** | Measurement follow-through (no policy deploy) |
| **Phase** | Post-P5 ops |
| **Summary** | Executed recommended measurement options. **O6:** appended **5769** Binance futures 1m bars; parquet last bar **2026-07-23 17:31Z** (was 2026-07-19). P4 re-run: path_ok **40/44** (was 33); all 4 open legs path_ok. Canonical KPI unchanged (n=3). **O1:** watcher healthy; inconsistency stdin alive; silence = no issue codes on live ensemble_full bear_trend signals (not dead pipe). **O2:** added `scripts/champion_decision_mining_refresh.sh`. **O7:** trail stays OFF. Soak PID 630531 untouched. |
| **Decisions** | (1) Do not restart soak for O1. (2) paper_rejects emitter still owner-gated. (3) O3/O4 remain blocked. |
| **Artifacts** | `scripts/append_btcusdt_1m_from_binance.py` · `scripts/champion_decision_mining_refresh.sh` · `logs/champion_decision_mining/O1_measurement_health.md` · refreshed P4 · P5 memo notes |
| **Next action** | Owner: O3/O4 only with new evidence; optional cron on refresh script |

---

## 2026-07-23 — P4 path labels + P5 policy options COMPLETE

| Field | Value |
|-------|--------|
| **Roles** | M4 paths / M5 options / M0 log |
| **Phase** | **P1–P5 mining stack DONE** (P5 memo only — no deploy) |
| **Summary** | P4 labelled 44 ledger rows (40 closed + 4 open) via `label_forward_path_micro`. path_ok **33** (1m OHLCV ends 2026-07-19). **Canonical n=3** all path_ok: P_BE 15m/60m/1d = 66.7/100/100; med t→BE **2 min**; med MFE_1d ~2.4%. Multi-day-hold thesis **not** required for these three TPs (fast BE). Non-canonical n=29 path_ok for ops context only. P5 memo ranks options: **O1 restore inconsistency/reject measurement** first; O3 stoch-only skip and O4 low_vol RAP **blocked** pending evidence. Soak left running. |
| **Decisions** | (1) No strategy deploy. (2) Edge KPIs only on canonical path_ok. (3) Owner sequence: measurement O1/O2/O6 + keep trail off O7. |
| **Vetoes / overrides** | none |
| **Artifacts** | `scripts/champion_decision_mining_p4_path_labels.py` · `logs/champion_decision_mining/P4_*` · `labelled/*` · `docs/decisions/CHAMPION_DECISION_MINING_P5_POLICY_OPTIONS.md` |
| **Next action** | **Owner** tick adopt/reject on P5 options; agents idle on policy until ordered |

---

## 2026-07-23 — P3 regime birth audit COMPLETE

| Field | Value |
|-------|--------|
| **Roles** | M3 birth / M0 log |
| **Phase** | **P3 DONE** → next **P4** |
| **Summary** | Accepted signals n=**44**: **42 bear_trend (95%)**, **2 low_vol_ranging**, 0 bear_chop. HMM 1→bear_trend, 3→low_vol. Mined 585 soak-log rejects: shorts off 343, capacity caps 232, chop partial-vote 8. Session: batches 1800+ vs unique 1; stale_signal is poll noise. 15m features: quiet bars exist (~33% low-ATR tercile) but do not birth low_vol signals. Scarcity is **label/strategy birth**, not mass low_vol filter kills. Reject jsonl still missing — schema designed; log-mined interim stream written. Soak untouched. |
| **Decisions** | (1) No global conf raise. (2) Structured rejects = measurement-only, owner-gated. (3) Low_vol RAP not justified from P3 alone. |
| **Artifacts** | `scripts/champion_decision_mining_p3_birth_audit.py` · `logs/champion_decision_mining/P3_*` |
| **Next action** | **P4** path labels via `label_forward_path_micro.py` on Champion ledger |

---

## 2026-07-23 — P2 chop decision graph COMPLETE

| Field | Value |
|-------|--------|
| **Roles** | M2 chop graph / M0 log |
| **Phase** | **P2 DONE** → next **P3** |
| **Summary** | Joined 372 historical inconsistencies to next open/close. **Primary windows 15–120m: 0% match.** Inconsistency span ends 2026-07-03; first ledger open 2026-07-04 22:52Z. Dominant code `bear_chop_stoch_only_vote` (244/372) is rate evidence only — **not** next-trade harm. Offline re-scan of 44 paper_signals → **0** derived codes (all bear_trend / ensemble_full). Exploratory 48h joins only hit purged early opens (non-canonical). No severity rank for policy. Soak untouched. |
| **Decisions** | (1) Do not skip stoch-only votes from P2 alone. (2) Measurement gap: restore inconsistency logging before re-claim. (3) P5 list only: fix pipe first. |
| **Vetoes / overrides** | none |
| **Artifacts** | `scripts/champion_decision_mining_p2_chop_graph.py` · `logs/champion_decision_mining/P2_*` |
| **Next action** | **P3** regime birth audit: signal funnel + why live ≈ all `bear_trend` |

**Reproduce:**

```bash
PYTHONPATH=. python3 scripts/champion_decision_mining_p2_chop_graph.py
```

---

## 2026-07-23 — P1 integrity scoreboard COMPLETE

| Field | Value |
|-------|--------|
| **Roles** | M1 integrity / M0 log |
| **Phase** | **P1 DONE** → next **P2** |
| **Summary** | Built reproducible P1 scoreboard from ledger SOT. Closed n=**40**. Edge-valid (TP/SL/MH) = **3/40 (7.5%)**. Trail-off sentinel **PASS** (last trail `:26` @ 2026-07-13). Contamination dominates (trail 14, purge 10, slot 6, manual 3, void/structure 4). Status vs ledger: canonical share now aligns at 0.075; voided/structure still status-bucketed as `other`. Chop inconsistency file n=372 but **stale** (last event 2026-07-03) — early-soak rates only. Soak left running (PID 630531); no policy change. |
| **Decisions** | (1) Ledger closed jsonl is exit-mix SOT. (2) Edge claims only on canonical exits. (3) Do not use all-time realized as edge. (4) P2 must treat inconsistency jsonl staleness as a data gap. |
| **Vetoes / overrides** | none; no soak restart; no conf raise; no deploy |
| **Artifacts** | `scripts/champion_decision_mining_p1_scoreboard.py` · `logs/champion_decision_mining/P1_scoreboard.md` · `P1_exit_mix.csv` · `P1_contamination_windows.json` · `P1_scoreboard_summary.json` · `PHASE_STATUS.md` |
| **Next action** | Execute **P2** chop decision graph: join inconsistency → next open/close within N bars / event windows |

**Reproduce:**

```bash
cd .
PYTHONPATH=. python3 scripts/champion_decision_mining_p1_scoreboard.py
```

**Live snapshot (session):** status age fresh · open **4** (`:32`,`:34`,`:36`,`:37`) all `bear_trend` · equity_drift **$0** · session RT **1** (`slot_release` on `:33` 2026-07-23).

---

## 2026-07-23 — Champion Decision Mining program OPEN (P1–P5)

| Field | Value |
|-------|--------|
| **Roles** | Owner charter · agent rules rewrite |
| **Phase** | **P1 NOT STARTED** (integrity scoreboard next) |
| **Summary** | New mission: systematic mining plan P1 integrity → P2 chop graph → P3 regime birth → P4 path labels → P5 policy options only. Root **AGENTS.md** replaced (prior soak-audit charter archived). New instance prompt + plan + PHASE_STATUS. No strategy deploy; soak unchanged. |
| **Decisions** | (1) Program plan binding: `docs/plans/CHAMPION_DECISION_MINING_PLAN.md`. (2) Archive prior agents: `docs/charters/AGENTS_CHAMPION_SOAK_E2E_AUDIT.md`. (3) Startup: `docs/NEW_INSTANCE_CHAMPION_DECISION_MINING.md`. (4) Artifacts: `logs/champion_decision_mining/`. |
| **Vetoes / overrides** | Global conf raise forbidden as default fix; P5 no auto-deploy |
| **Artifacts** | `AGENTS.md` · plan · `PHASE_STATUS.md` · startup prompt · `logs/champion_decision_mining/README.md` |
| **Next action** | New instance (or this) executes **P1**: scoreboard script + `P1_scoreboard.md` |

---

## 2026-07-22 — Full app architecture map (HTML + JSON)

| Field | Value |
|-------|--------|
| **Roles** | Architecture documentation |
| **Phase** | System map |
| **Summary** | Entire application architecture mapped into one HTML page and one JSON file: layers, Champion SOT identity, boot chain, steady-state loop, 16-step filter stack, module catalog, process topology, dual paths, data stores, scripts taxonomy, known gaps. |
| **Artifacts** | `docs/architecture/APP_ARCHITECTURE.html` · `docs/architecture/APP_ARCHITECTURE.json` |
| **Next action** | Open HTML in a browser; agents load JSON for structured navigation |

---

## 2026-07-22 — Push + post-deploy signal watch

| Field | Value |
|-------|--------|
| **Roles** | Owner: push then watch structure_tp / exceptional expand |
| **Phase** | Deploy verification |
| **Summary** | **Pushed** `champion/soak` `aade5c1..c75f8d5` to origin. Watch ~30m: process healthy, book 4/4, drift 0. First post-restart bar (21:30Z): **short rejected** `short_trading_disabled` — filter path live. **No** structure_tp / exceptional expand sample yet (needs long entry at capacity). session_signals_batches=2, session_signals_in=0. |
| **Decisions** | Continue passive watch; no config change. |
| **Artifacts** | `docs/audits/repo-fragmentation-full-2026-07-22/POST_DEPLOY_SIGNAL_WATCH.md` |
| **Next action** | On next long signal: confirm structure_tp and/or exceptional expand / cap_block in soak log |

---

## 2026-07-22 — Product WIP committed + Champion restarted

| Field | Value |
|-------|--------|
| **Roles** | Owner option 2: commit product WIP + restart Champion |
| **Phase** | Economic spine deploy |
| **Summary** | Committed `ad644c4` (structure_tp extended_only, capacity exceptional expand, slot_release BE victims, RTHI shadow tags, soak/watcher integrity). Restarted Champion via `scripts/restart_champion_soak.sh`. **Book restored 4/4** (`BTC/USDT:32–34,36`) same SL/TP. New PID **630531**. Drift **$0**. Realized status **36.9965** (no longer embeds void +2.54 gap). Metrics + watcher healthy. Pre-tests **138** product suite green. |
| **Decisions** | Live process now matches committed tip for product modules + Champion yaml. Branch **ahead 4** (not pushed). |
| **Vetoes / overrides** | none |
| **Artifacts** | status archive `logs/paper_status/archive/2026-07-22T210301Z_champion_manual_restart` |
| **Next action** | Optional push; monitor first post-restart entries for structure_tp blocks / exceptional expand |

---

## 2026-07-22 — Repo fragmentation REMEDIATION + re-audit

| Field | Value |
|-------|--------|
| **Roles** | Owner order: all fixes + restarts + test + re-audit |
| **Phase** | Defrag execution (post full audit) |
| **Summary** | **Ops restored.** Killed path-stale exporter/watchdog; relaunched exporter (:9101 **370 samples**, Champion drift **0**), watchdog, signal watcher (`healthy: true`), trade notifier, Telegram, lookout. systemd user unit reinstalled with current `data-mount` ROOT. Bootstrap SUPERSEDED banners + standing `PHASE_STATUS.md` + `LIVE.md` + micro_entry RESEARCH-ONLY banners + `pytest.ini` (**403** collect). Commits: `38b6055` remove `src/` TUI · `2873d15` remediation docs/ops. **Champion main left running** (book continuity). Product WIP still dirty uncommitted. Bounded tests **61 passed**; `infra_health_check` ALL PASS. |
| **Decisions** | Do not auto-commit mid-flight `trading_bot/*` / Champion yaml without review. Edge sample contamination remains historical (restart does not clean lifetime mix). |
| **Vetoes / overrides** | none |
| **Artifacts** | `docs/audits/repo-fragmentation-full-2026-07-22/REMEDIATION_COMPLETE.md` |
| **Next action** | Owner: review product WIP commit vs discard; optional `git push`; long-term mount-stable path policy |

---

## 2026-07-22 — Repo fragmentation full audit COMPLETE (R1–R8 + CONS)

| Field | Value |
|-------|--------|
| **Roles** | Orchestrator + R1–R8 + CONS |
| **Phase** | Whole-repo integrity audit (no strategy redesign) |
| **Summary** | Full multi-agent audit of months-old fragmented repo **complete**. Overall **fragmented**: Champion **main healthy** (drift $0); sidecars/:9101 **broken** after `data-mount` remount; docs bootstrap still sells Jun integration + v0 yaml; git has ~1900 staged TUI `src/` deletes + dirty economic spine; 108 experiment YAMLs; no CI; closed programs still look active. |
| **Decisions** | Audit complete. Defrag is **owner-ordered** next. Recommended first slices: **A** sidecar-only ops repair · **B** bootstrap SUPERSEDED banners · **C** src-only git chore (no product commit yet). Do **not** claim edge from lifetime status PnL or hollow Grafana. |
| **Vetoes / overrides** | none (no restarts executed) |
| **Artifacts** | `docs/audits/repo-fragmentation-full-2026-07-22/` — `00_ORCHESTRATOR.md`, `R1`…`R8_*.md`, `REPORT_CONSOLIDATED.md` |
| **Next action** | Owner picks Slice A and/or B; do not `git add -A` |

---

## 2026-07-22 — Repo fragmentation full audit OPEN (R1–R8)

| Field | Value |
|-------|--------|
| **Roles** | Orchestrator + R1 live soaks · R2 git/worktree · R3 docs bootstrap · R4 config sprawl · R5 code arch · R6 tests · R7 ops/monitoring · R8 closed programs · CONS |
| **Phase** | Whole-repo integrity audit (no strategy redesign) |
| **Summary** | Owner ordered a **full audit** of a months-old fragmented repo with specialized subagents. Campaign home: `docs/audits/repo-fragmentation-full-2026-07-22/`. Stance: read-only on runtime; agents write only campaign reports. STE L1+L2 for new prose. |
| **Decisions** | Do not treat soak-only audits as whole-repo truth. Defrag backlog after CONS. |
| **Vetoes / overrides** | none |
| **Artifacts** | `docs/audits/repo-fragmentation-full-2026-07-22/00_ORCHESTRATOR.md` |
| **Next action** | Collect R1–R8; write `REPORT_CONSOLIDATED.md` with ranked P0/P1/P2 and first defrag slice |

---

## 2026-07-22 — Activate ASD-STE100 writing (forward only)

| Field | Value |
|-------|--------|
| **Roles** | Owner decision · agent implementation |
| **Phase** | Process / documentation standard |
| **Summary** | STE-aligned writing is **active from 2026-07-22**. Apply L1 rules + L2 domain terms to **new and amended** technical prose. Do **not** rewrite historical docs for STE alone. Code identifiers, metrics, paths, and quotes stay exact. |
| **Decisions** | Accept project standard `docs/standards/ASD_STE100_WRITING_STANDARD.md`. Bind via `AGENTS.md`. Skill: `.grok/skills/ste-writing/SKILL.md`. Decision memo: `docs/decisions/STE100_WRITING_FORWARD.md`. |
| **Vetoes / overrides** | none |
| **Artifacts** | `docs/standards/ASD_STE100_WRITING_STANDARD.md` · `docs/decisions/STE100_WRITING_FORWARD.md` · `.grok/skills/ste-writing/SKILL.md` · `AGENTS.md` (Writing standard section) |
| **Next action** | Write all new log/audit/runbook/decision prose under STE L1+L2. Optional: owner downloads official ASD-STE100 for L3 on selected external docs. |

---

## 2026-07-22 — Champion soak E2E audit refresh (multi-agent S0–S6)

| Field | Value |
|-------|--------|
| **Roles** | Orchestrator + S1 process/econ · S2 observability · S3 signal/watcher · S4 parallel soaks · S5 ledger · S6 ops |
| **Phase** | Ops / measurement audit (no strategy redesign) |
| **Summary** | Fresh live audit under known **udisks** rename (`data-mount` → `data-mount`, not yet fixed). Champion **main healthy** (PID 340152, drift $0, 4 open / 39 closed, realized +$39.54 flags). **Supervision broken:** watchdog zombie-loop since ~20:09Z; signal watcher, trade notifier, lookout **dead** on absolute `data-mount` opens. Economic sample **not edge-valid**: ledger-true canonical **~7.7%** (3 TP); status claims 15% by counting voided structure-TP as TP; status realized still embeds +$2.54 void gap. Jul 20 silent-entry P0 **not** reproducing (session 1→1 open). Sacred comparator drift ≈ −deployed notional. |
| **Decisions** | None executed (read-only). Recommended owner next: fix mount naming + **sidecar-only** relaunch (watchdog/watcher/notifier/exporter/lookout/systemd); leave Champion main unless full restart intended. |
| **Vetoes / overrides** | none |
| **Artifacts** | `docs/audits/champion-soak-e2e-2026-07-22/` — `00_ORCHESTRATOR.md`, S1–S6, `REPORT_CONSOLIDATED.md` |
| **Next action** | Owner-ordered path/sidecar repair; then re-run `infra_health_check` + `champion_signal_watcher_health` + curl :9101 equity vs status |

---

## 2026-07-20 — RTHI L1 shadow co-tagging shipped

| Field | Value |
|-------|--------|
| **What** | Observe-only co-tags when Champion open/close co-occurs with RTHI opportunities (±30m) |
| **Code** | `trading_bot/rthi_shadow_tags.py` · hooks in `soak_persistence` · `scripts/rthi_shadow_tag_ledger.py` |
| **Enable** | `RTHI_SHADOW_TAGS=1` (default in `launch_d1_soak.sh`) · yaml `rthi_shadow_tags.enabled` |
| **Output** | `logs/paper_status/ledger/champion_rthi_shadow_tags.jsonl` · audit slice `rthi_shadow_slice_latest.md` |
| **Tests** | `tests/test_rthi_shadow_tags.py` 6 passed |
| **Does not** | Change entries, exits, sizing, or Track B |
| **How we measure lift** | Slice Champion real PnL with vs without co-tags; grow clean n; optional later ghost arm |
| **Backfill** | Ran on 35 historical closes for baseline slice |


## 2026-07-20 — RTHI investigation: event quality, parity, promotion vs Champion

| Field | Value |
|-------|--------|
| **Question** | Weeks of RTHI data → great addition to Champion soak? |
| **Agents** | R1 event quality · R2 parity · R3 promotion ladder |
| **Live data** | paper_opportunities Jul 5–20 (~1158 events); witness entries=0 |
| **Offline** | ~80k corpus events; research_gates BC-6 **FAIL 0/3** (H4 −149 USDT Track B) |
| **Event quality** | Best offline type `intrabar_flush`; stoch_recovery / regime_mismatch noise; analog_wr **anti-calibrated** |
| **Parity** | `parity_passed=0` mostly **skip not fail** (no_stoch_anchor); not Champion stoch match; non-blocking |
| **Verdict** | **Soft advisory only** — keep parallel witness; no filter/capital into Champion until A/B + BC-6 |
| **Artifacts** | `docs/audits/rthi-champion-fit-2026-07-20/` REPORT + R1 R2 R3 |


## 2026-07-20 — Capacity policy: base 4/3 + exceptional expand to 5 + slot release rewrite

| Field | Value |
|-------|--------|
| **Decision** | Owner: base **4 trend / 3 chop**; hard ceiling **5**; exceptional conf **0.80** + stoch K≤12; slot_release **only exceptional incoming**; victims **above break-even**, preserve runners at **1.2%** |
| **Code** | `evaluate_exceptional_entry`; scale-in min_confidence; slot_release `require_exceptional_incoming` + `victim_min_return: break_even` |
| **Config** | Champion yaml `live_entry_guards` updated |
| **Tests** | `test_entry_guard_scale_in` + `test_slot_release` **22 passed** |
| **Next** | Restart champion soak to load yaml (preserves book under max_hold purge policy) |


## 2026-07-20 — Champion deep-audit remediation DEPLOYED

| Field | Value |
|-------|--------|
| **Roles** | Multi-agent remediation (entry, purge/metrics, funding/selector) |
| **Tests** | **90 passed** remediation suite |
| **Fixes** | Harness entry skip instrumentation + emit-once retry; purge age→max_hold; economic rejection_rate; session_closed ledger-0; watchdog no-restart ALERT; conf DEFAULT floor; funding cache preload; dry_run hard gate; selector pre-gen; HMM birth fingerprint |
| **Deploy** | `restart_champion_soak.sh` → PID 118193; open **BTC/USDT:32 preserved** (~29h) proving purge no longer 48h-kills; drift $0; watcher healthy |
| **Artifacts** | `docs/audits/champion-deep-e2e-2026-07-20/REMEDIATION_COMPLETE.md` |
| **Deferred** | Full live per-candle HMM wire; full selector graft of exits; slot_release policy |
| **Next action** | Observe fill_no_next_bar→retry opens; optional HMM birth charter |


## 2026-07-20 — Champion deep E2E multi-agent code audit COMPLETE

| Field | Value |
|-------|--------|
| **Roles** | Orchestrator + D1–D6 deep audit team |
| **Root** | `.` · `champion/soak` @ aade5c1 |
| **Summary** | End-to-end dissection of trading_bot under Champion soak. Ops liveness **healthy** (PID, drift $0, watcher). **Entry handoff broken** this session (4 filter survivors → 0 opens, silent harness skips). Exit sample **contaminated** (canonical share ~8.6%; 48h purge vs 336h max_hold). Dual-path **degraded** (live stoch birth without per-candle HMM; partial selector graft). Funnel metrics / watchdog ALERTs **misleading**. Accounting realized **OK**; funding/fees labels **degraded**. |
| **Artifacts** | `docs/audits/champion-deep-e2e-2026-07-20/` · `REPORT_CONSOLIDATED.md` |
| **P0** | Silent entry death · purge vs max_hold · sample not edge-valid · live HMM birth gap |
| **Decisions** | Audit-only; no restarts; no strategy redesign |
| **Next action** | Owner charter: instrument/fix harness entry skips + purge policy before any edge claim |


## 2026-07-20 — Post-reboot soak fleet restore (data-mount)

| Field | Value |
|-------|--------|
| **Root** | `.` (LUKS remount name varies each boot) |
| **Summary** | Unlocked LUKS; restored Champion+Sacred, :9101 exporter, Telegram :9108, trade notifier, watchdog, signal watcher (healthy), lookout 12, CapV2 :9103, GRC :9104, RTHI :9102, Docker Prom/Grafana. systemd unit path rewritten. |
| **Validation** | Ports 9101–9104/9090/3000/9108 UP; champion drift $0; watcher healthy=true. Breakout :9105 left DOWN. |
| **Helper** | `<ops>/restore_paper_soaks.sh` (after unlock) |


## 2026-07-19 — Post-reboot soak fleet restore

| Field | Value |
|-------|--------|
| **Roles** | Ops restore |
| **Root cause** | Host reboot; LUKS volume remounted as **`<local-data-dir>`** (old path `<local-data-dir>` is empty stub). User systemd unit pointed at dead path → status 203/EXEC. |
| **Actions** | Rewrote `~/.config/systemd/user/paper-soak-monitoring.service` → `data-mount` path; `docker compose up` from real `monitoring/`; launched Champion+Sacred, exporter :9101, Telegram :9108, trade notifier, watchdog, signal watcher, lookout; CapV2 :9103, GRC :9104, RTHI soak + exporter :9102. |
| **Validation** | Champion/sacred status age fresh; watcher healthy; ports 9101–9104/9090/3000/9108 UP; lookout 12 alive; drift Champion $0. Breakout :9105 left DOWN (inactive). |
| **Next action** | Prefer working always under `data-mount` until a permanent symlink/bind is made with root; optional: fix udev/mount label so device mounts as `data-mount` again. |


## 2026-07-19 — Champion soak P0/P1 remediation deployed

| Field | Value |
|-------|--------|
| **Roles** | Orchestrator + implement team (watcher, strategy skip, ops runbook) |
| **Branch** | `champion/soak` |
| **Summary** | Implemented + tested + restarted: (1) **watcher day-rollover** re-resolve + touch empty quiet-day file + drain-on-rollover; (2) **selector zero-weight skip** + undersize soft-fail (RSI min-size ERROR spam); (3) hardened `restart_champion_signal_watcher.sh`; restarted **champion soak**, **signal watcher**, **lookout**, trade notifier. |
| **Tests** | `pytest tests/test_watch_champion_human_rollover.py tests/test_selector_strategy_skip.py tests/test_champion_signal_watcher_health.py` → **19 passed** |
| **Post-restart validation** | Watcher **healthy=true**, meta on `paper_signals_20260719.jsonl`; `champion_signal_watcher_healthy=1`; lookout **12/12** alive; equity_drift **$0**; live logs show **Running Stochastic only** (RSI skipped). |
| **Side effect (known)** | Champion restart **stale_restored_purge** closed BTC/USDT:28 and :30 (age >48h policy); open book **1** leg (`:32`); realized **+$37.75** (was ~+$29.8 with 3 open). Documented — not an edge claim window. |
| **Artifacts** | `scripts/watch_champion_human.py` · `trading_bot/strategy_manager.py` · `trading_bot/risk_manager.py` · `tests/test_*` · `docs/audits/champion-soak-e2e-2026-07-19/REMEDIATION_RUNBOOK.md` |
| **Next action** | Monitor Grafana watcher green + RSI error rate; optional: raise stale-restore age threshold or exempt long max_hold book from 48h purge |


## 2026-07-19 — Champion soak E2E multi-agent audit COMPLETE

| Field | Value |
|-------|--------|
| **Roles** | Orchestrator + S1–S6 audit team |
| **Branch** | `champion/soak` |
| **Summary** | Full end-to-end audit of running soaks (purpose + health + Grafana). Champion process/accounting **healthy** (PID 495496, equity drift $0); signal watcher + Lookout **broken** (day-rollover wait stuck on missing quiet-day file; meta on 20260716 vs expected 20260719); economic program **degraded** (last RT 2026-07-16; lifetime exit mix trail/purge dominated, canonical share 9.4%; no clean edge sample). Parallel: Sacred comparator drift ≈ −deployed notional; CapV2/GRC/RTHI inventoried; breakout :9105 down. **No soaks restarted.** |
| **Verdict** | Overall **degraded** (watcher **broken**). Grafana mostly truthful about reds; Sacred drift panels misleading if read as Champion SOT. |
| **Artifacts** | `docs/audits/champion-soak-e2e-2026-07-19/` · `REPORT_CONSOLIDATED.md` · `AGENTS.md` (audit edition) |
| **P0 backlog** | (1) Watcher day-rollover re-resolve + restart after fix (2) human-log tail miss on rollover |
| **P1 backlog** | Stall decision; sample hygiene; RSI min-size ERROR flood; Sacred drift labeling; Lookout freeze; incomplete systemd supervision; research soak CPU tax |
| **Decisions** | Audit-only; no strategy redesign; Sacred not peer; no edge claim from contaminated ledger |
| **Next action** | Owner-ordered remediation charter for P0 watcher fix; optional noise + Sacred dashboard hygiene |


## 2026-07-18 — offline sim F1 wiring + 180d re-run

| Field | Value |
|-------|--------|
| **Worktree** | `../worktrees/learn-trade-btc` |
| **Summary** | `offline_paper_sim.py` now has `--funding-filter none|p75` + bootstrap CIs. 180d base n=17 mean_net +1.02% boot P(μ>0)=97.8%. F1 n=13 (4 skipped) mean_net **+1.26%** win 69% boot P=98.6%. n still ≪40. **Engine launch: NO.** |
| **Artifacts** | `paper/offline_paper_sim.py` · `reports/2026-07-18_OFFLINE_F1_RERUN.md` |
| **Next action** | Accumulate offline toward n≥40; default CLI use `--funding-filter p75` |

---

## 2026-07-18 — dry-run OK + stress/F1 harden (no engine)

| Field | Value |
|-------|--------|
| **Worktree** | `../worktrees/learn-trade-btc` |
| **Summary** | Dry-run isolation/adapter PASS. V1 fee/fill stress: all 8 scenarios mean_net>0 on same 17-trade 180d window (fragility unchanged). Full funding 2020–2026 downloaded; F1 soft filter improves hold net 0.22%→0.31% — ADOPT soft only. **No engine paper launch.** |
| **Artifacts** | `reports/2026-07-18_STATUS_DRYRUN_AND_HARDENING.md` |
| **Next action** | Offline n accumulation; optional F1 flag in offline sim; higher bar before engine |

---

## 2026-07-18 — 180d offline sim PASS → Strategy adapter shipped

| Field | Value |
|-------|--------|
| **Roles** | Lead |
| **Worktree** | `../worktrees/learn-trade-btc` |
| **Summary** | 180d offline sim: n=17, mean_net **+1.02%**, win **64.7%**, maxDD **−0.02%**, pnl **+$17.29** on $10k @1% size. All adapter gates PASS → implemented `LTBFlowClimaxStrategy` + factory preset `ltb_bs2_0001b`, paper yaml, tests (12). Engine launch still dual-flag gated; **not launched**. |
| **Decisions** | (1) Proceed adapter. (2) No auto soak. (3) Offline sim remains canonical performance proof for now. |
| **Artifacts** | `paper/offline_sim_180d_report.md` · `paper/offline_sim_180d_decision.json` · `trading_bot/strategies/ltb_flow_climax.py` |
| **Next action** | Deliberate engine paper only with LTB_LAUNCH=1 LTB_LAUNCH_ENGINE=1; else continue offline monitoring |

---

## 2026-07-17 — LTB paper isolation implemented (worktree)

| Field | Value |
|-------|--------|
| **Roles** | Lead · Isolation eng · Signal eng |
| **Worktree** | `../worktrees/learn-trade-btc` |
| **Summary** | Patched `resolve_soak_arm` (custom arms verbatim; champion_* still → champion ledger). Status path `{arm}_status.json` for non-champion. `ledger_arm_from_status` full custom names. Pure signal `signals/h_bs2_0001b.py` + tests. Paper yaml + dry-run launcher (refuses main tree; LTB_LAUNCH refuses engine without adapter). Offline sim 90d → 8 trades, mean net ~+0.45%, writes only `ledger/ltb_bs2_0001b_v1_*`. Isolation tests 11+6 passed. **No soak launched.** |
| **Decisions** | (1) Isolation code is prerequisite for any future paper. (2) Offline sim is current research runtime. (3) Champion soak untouched. |
| **Next action** | Optional: Strategy adapter OR expand offline sim monitoring; full funding download |

---

## 2026-07-17 — BS3 funding partial + paper-eligible track (worktree)

| Field | Value |
|-------|--------|
| **Roles** | Lead |
| **Worktree** | `../worktrees/learn-trade-btc` |
| **Summary** | BS2.1: V1 maker-limit **PAPER_ELIGIBLE** (not launched). BS3: funding JSON only 2025-07→2026-07; F1 skip high-p75 funding lifts recent net 0.53%→0.71% (n=37) — soft filter only; need full history. Commits `20e5117`, `0680bec`. |
| **Decisions** | Continue quest in worktree; no champion soak; no paper launch this cycle. |
| **Next action** | BS4 portfolio sketch; optional full funding download; paper arm impl when deliberate |

---

## 2026-07-17 — BS2.1 PAPER_ELIGIBLE (V1 maker limit) — worktree only

| Field | Value |
|-------|--------|
| **Roles** | Lead · Execution seat · Skeptic |
| **Phase** | BS2.1 **DONE** · BS3 next |
| **Worktree** | `../worktrees/learn-trade-btc` · `experiment/learn-trade-btc` |
| **Summary** | Pre-registered maker/limit + robustify variants on H-BS2-0001b. **V1** (limit fill at signal close within 4×15m, no chase; maker 2bps + maker TP) clears dual, train_trim>0, annual 4/6, recent OK → **PAPER_ELIGIBLE**. V1b maker-in/taker-out also paper_ok. Taker V0 still train_trim fail. Stricter V3/V4 do not paper_ok. **Not launched.** Isolated design doc only. Champion soak untouched. |
| **Decisions** | (1) Accept V1 as paper-eligible research track. (2) No soak launch this cycle. (3) BS3 funding next. (4) All LTB work stays in worktree. |
| **Artifacts** | worktree `reports/2026-07-17_BS2_1_maker_robust.md` · `paper/ISOLATED_PAPER_DESIGN.md` · `backtests/bs2_1_maker_robust.py` |
| **Next action** | BS3 funding/OI filter pre-register; optional paper arm implementation later |

---

## 2026-07-17 — learn-trade-btc isolated to worktree

| Field | Value |
|-------|--------|
| **Roles** | Lead |
| **Phase** | Infra / isolation |
| **Summary** | Moved LTB + fp-btc-scalp-06 research into dedicated git worktree so `champion/soak` main checkout stays Champion SOT. |
| **Decisions** | (1) Worktree `../worktrees/learn-trade-btc` branch `experiment/learn-trade-btc`. (2) Pointer `experiments/LEARN_TRADE_BTC_WORKTREE.md` on main. (3) Restored main `AGENTS.md` to Champion-first HEAD. (4) Symlink `data/historical` from main into worktree. |
| **Artifacts** | worktree path · `experiments/LEARN_TRADE_BTC_WORKTREE.md` |
| **Next action** | Continue LTB research only inside the worktree |

---

## 2026-07-17 — BS2 complete: H-BS2-0001b FREEZE_PASS (conditional)

| Field | Value |
|-------|--------|
| **Roles** | Lead · Flow desk · Skeptic |
| **Phase** | BS2 **DONE** · BS2.1 next |
| **Summary** | Autonomy rules saved + `grok inspect`. Pre-registered flow slate: **H-BS2-0001b** (volume climax + absorption + uptrend, TP3/SL1.5/~2d) **freeze-pass** — dual net>0, annual 4/6, 2025–26 +0.34%, hold boot P(μ>0)≈92%. Train net only +0.017% and **train trim3 negative** → conditional, **no paper/soak yet**. 0002/0003 fail; 1m flow still gross≈0. Quest continues: robustify train / maker fills / funding. |
| **Decisions** | (1) Autonomy non-negotiable restated. (2) Accept 0001b as research lead. (3) Block paper until train robust or maker dual with train net>0.10%. (4) Iterate BS2.1. (5) Champion untouched. |
| **Artifacts** | `hypotheses/H-BS2_SLATE.md` · `H-BS2-0001b.md` · `reports/2026-07-17_BS2_flow_screen.md` · `reports/2026-07-17_BS2_CYCLE_DECISION.md` · `team/AUTONOMY_RULES.md` |
| **Next action** | BS2.1 maker/limit model + optional sell-vol ∩ climax tighten |

---

## 2026-07-17 — autonomy rules reinforced + BS2 start

| Field | Value |
|-------|--------|
| **Roles** | Lead |
| **Phase** | BS2 started then completed same day |
| **Summary** | Autonomy restated; BS2 executed. |
| **Next action** | Superseded by BS2 complete entry |

---

## 2026-07-17 — learn-trade-btc BLUE SKY reopen + BS1 done

| Field | Value |
|-------|--------|
| **Roles** | Lead |
| **Phase** | BS0–BS1 **DONE** · **BS2 NEXT** (flow) |
| **Summary** | Blue-sky reopen: markets are tradable; we killed a bad seat. BS1: 1m tight reclaim no dual-flip at maker 2bps. 15m pullback dual-positive; maker amplifies. |
| **Decisions** | BS2 flow next. Champion untouched. |
| **Artifacts** | BLUE_SKY map · BS1 report |
| **Next action** | Superseded by BS2 start entry |

---

## 2026-07-17 — learn-trade-btc INTERIM FINAL

| Field | Value |
|-------|--------|
| **Roles** | Lead (final authority) |
| **Phase** | **INTERIM FINAL** (narrow products) — later same day **Blue Sky reopen** |
| **Summary** | Narrow OHLCV Class A/B/C freeze path: no promote. Valid as product kill; superseded as *program* terminal by Blue Sky amendment. |
| **Decisions** | Park promote of 0001–0003. |
| **Artifacts** | `docs/decisions/LEARN_TRADE_BTC_FINAL.md` |
| **Next action** | Superseded by BLUE SKY reopen |

---

## 2026-07-17 — learn-trade-btc H-LTB-0002 FAIL_FREEZE

| Field | Value |
|-------|--------|
| **Roles** | Lead · Skeptic |
| **Phase** | 4 complete · then FINAL same day |
| **Summary** | FAIL_FREEZE on 0002 (3/5 annual years). |
| **Decisions** | No paper/soak. |
| **Artifacts** | walkforward report |
| **Next action** | Superseded by INTERIM FINAL |

---

## 2026-07-17 — learn-trade-btc Phase 4 skeptic: 0001 PARK; 0002 conditional

| Field | Value |
|-------|--------|
| **Roles** | Lead · Skeptic · Backtest |
| **Phase** | 4 skeptic then freeze same day |
| **Summary** | 0001 PARKED; 0002 registered then FAIL_FREEZE (see above). |
| **Decisions** | No soak. |
| **Artifacts** | skeptic + 0001/0002 hyps |
| **Next action** | Superseded by FAIL_FREEZE entry |

---

## 2026-07-17 — learn-trade-btc Phase 2–3 complete; H-LTB-0001 provisional

| Field | Value |
|-------|--------|
| **Roles** | Lead · Atlas · Backtest · Skeptic |
| **Phase** | 2–3 **DONE** · 4 later same day |
| **Summary** | Multi-horizon atlas + Class B/C screens. B fee-negative. PB_soft dual-window provisional → later parked by skeptic. |
| **Decisions** | Stand down Class A/B; Class C focus. |
| **Artifacts** | path atlas · class_bc screen · phase2_3 synthesis |
| **Next action** | Superseded by Phase 4 skeptic entry above |

---

## 2026-07-17 — learn-trade-btc amendment: profitably

| Field | Value |
|-------|--------|
| **Roles** | Lead |
| **Phase** | 1 DONE · 2 NEXT |
| **Summary** | Mission amended to **Learn to Trade BTC/USDT profitably**. Profit = fee-honest positive expectancy (holdout mean net after 0.20% RT fees **> 0**). Curriculum/atlas remain tools; education-only is incomplete. S3 tightened to strict `> 0`. |
| **Decisions** | (1) Amend AGENTS charter, CHARTER, root AGENTS, autonomy, curriculum index, this log. (2) Primary gate unchanged in spirit, stricter wording: net_fee > 0 on holdout. (3) Continue Phase 2 atlas toward profitable product-class screens. |
| **Artifacts** | same namespace; amended mission strings |
| **Next action** | Phase 2 multi-horizon path atlas → Class B/C screens for fee-honest profit |

---

## 2026-07-17 — learn-trade-btc charter ACTIVE (Learn to Trade BTC/USDT)

| Field | Value |
|-------|--------|
| **Roles** | Lead · Market Teacher · Atlas · Hypothesis · Backtest · Skeptic · Playbook |
| **Phase** | **0 DONE** · **1** curriculum then DONE same day |
| **Namespace** | `experiments/learn-trade-btc/` |
| **Summary** | New charter to learn how to trade BTC/USDT (later amended: **profitably**). Not force 0.6% scalps. Inherits fp-btc-scalp-06 FINAL + Champion process lessons. |
| **Decisions** | (1) Open program `learn-trade-btc`. (2) Agent rules: `docs/charters/AGENTS_LEARN_TRADE_BTC.md`. (3) Root `AGENTS.md` points here. (4) fp-btc-scalp-06 remains CLOSED. (5) Success S1–S5; FINAL → `docs/decisions/LEARN_TRADE_BTC_FINAL.md` at close. |
| **Vetoes / overrides** | No soft-continue of locked 0.6% taker-scalp grids; no champion edits; no live capital. |
| **Artifacts** | `docs/charters/AGENTS_LEARN_TRADE_BTC.md` · `experiments/learn-trade-btc/*` |
| **Next action** | Superseded by profitably amendment + Phase 2 |

---

## 2026-07-17 — fp-btc-scalp-06 PROGRAM FINAL (parked)

| Field | Value |
|-------|--------|
| **Roles** | Lead (final authority) · Skeptic |
| **Phase** | **PROGRAM FINAL** |
| **Namespace** | `experiments/fp-btc-scalp-06/` |
| **Summary** | Autonomy rules installed + `grok inspect` reloaded AGENTS. Path atlas: **0** last_180d cells with race≥48%. Entry×product V4 (E1–E4 × tech/ladder/stretch/pyramid) and early-dip E5 all **fee-negative** on 2023–2026 holdout (mean gross ≈0–0.02%). Pyramid worse. Extreme no-SL book not robust OOS. **Verdict:** locked-constraint 0.6%-class OHLCV taker scalp **structurally implausible** for standing book. |
| **Decisions** | (1) **Close/park program** under locks. (2) Write `FP_BTC_SCALP_06_FINAL.md`. (3) No promote / no soak / no champion touch. (4) Reopen only via **new charter** with fee or product or data-class change. (5) Defensive stack B never activated (no positive single-entry base). |
| **Vetoes** | Further TP/SL grids on same locks without new charter. |
| **Artifacts** | `experiments/fp-btc-scalp-06/FP_BTC_SCALP_06_FINAL.md` · phase4 synthesis · path_atlas · v4 screens · AUTONOMY_RULES · AGENTS.md active→closed pointer may be updated |
| **Next action** | **None** inside this program |

---

## 2026-07-17 — fp-btc-scalp-06 program ACTIVE (first-principles scalp)

| Field | Value |
|-------|--------|
| **Roles** | Lead orchestrator · Market Structure · Hypothesis Desk · Backtest · Skeptic |
| **Phase** | Atlas / entry-path (post V1–V3 screens) → closed same day |
| **Namespace** | `experiments/fp-btc-scalp-06/` |
| **Summary** | Autonomous first-principles BTC/USDT long-only scalp research. Target ≥0.6% gross, operator BE 0.4%, fees 0.1%/side, small size, home latency. **Ignore prior strategy ideas.** Soft-killed common dip + TP0.6/SL0.4 (race ~40%, need ~60–80%). Extreme cascade no-SL prints full-sample positive but 2020–21 concentrated / last-180d empty. Stacking/ladders allowed under hard caps only. |
| **Decisions** | (1) **Autonomy rules non-negotiable** — see `experiments/fp-btc-scalp-06/team/AUTONOMY_RULES.md`; no human asks except live-capital safety. (2) Continue with state atlas + path KPIs before more exit grids. (3) Soft 0.4% tech-win band; hard TP0.6/SL0.4 not default product. (4) Stack order: exit ladder C → pyramid A → defensive B last. (5) Champion soak **untouched**. (6) Defaults: 1 concurrent package; BTC-only until atlas done. |
| **Assumptions (Lead)** | Equity $10k; fee 0.001/side; operator BE 0.4% includes slip buffer; position “small” = ladder from min notional; 0.6% is preferred stretch not sole product geometry. |
| **Vetoes** | No live capital; no champion soak edits; no promote of V1/V2 common-dip fixed barriers; no promote of V3 extreme book without holdout. |
| **Artifacts** | `experiments/fp-btc-scalp-06/CHARTER.md` · `team/AUTONOMY_RULES.md` · `reports/*` · `hypotheses/*` · `backtests/screen_*.py` |
| **Next action** | Superseded by PROGRAM FINAL same day. |

---

## 2026-07-16 — Multi-Scale Path Research PROGRAM FINAL (G9 kill)

| Field | Value |
|-------|--------|
| **Roles** | Lead (final authority) · M5 skeptic · Scope Guardian · Reporter |
| **Phase** | **PROGRAM FINAL** · P0–P3 **DONE** · P4/soak **BLOCKED** |
| **Namespace** | `multi_scale_path_research` |
| **Summary** | Lead accepts P3 M5: all six pre-registered cells dual-window red at fee ×1/×1.5/×2. G9 program kill fires. Wrote program FINAL; parked further S-dumb close-rule search at 60m/240m. Path-room → fee-adj harvest not demonstrated. No P4, no soak, no champion merge, no matrix expansion. Micro Entry remains CLOSED. |
| **Decisions** | (1) Accept `MULTI_SCALE_PATH_P3_M5_REVIEW.md`. (2) Write `MULTI_SCALE_PATH_RESEARCH_FINAL.md`. (3) **Close program** under G9. (4) Optional futures only under **new charter**. (5) Champion soak untouched; trail OFF. |
| **Vetoes / overrides** | P4/soak blocked permanently for this program; single-window H6 residual non-promote; G11 Mechanism E still vetoed on C0 |
| **Artifacts** | `docs/decisions/MULTI_SCALE_PATH_RESEARCH_FINAL.md` · updated `AGENTS.md` · `PHASE_STATUS.md` · `logs/multi_scale_path_research/PHASE_STATUS.md` |
| **Next action** | **None** inside this program |

---

## 2026-07-16 — P3 integrity re-execution (M5 gate hold)

| Field | Value |
|-------|--------|
| **Roles** | Lead Path Researcher (orchestrator) · harness verify |
| **Phase** | **P3 DONE** · M5 memo **READY** · **P4/soak BLOCKED** |
| **Summary** | Autonomous re-run of frozen 6-cell P3 matrix + 7 unit tests under mission AGENTS. Results bitwise-stable vs prior: all H1–H6 dual-window red at fee ×1 / ×1.5 / ×2; holdout confirm-only (no dual-green to select). Entry-lock n-match held (60m n=269/449; 240m n=67/112). Champion soak / config.yaml untouched. |
| **Decisions** | (1) Accept existing P3 deliverables as terminal. (2) **Stop at M5 gate** — no P4, no soak, no matrix expansion. |
| **Vetoes / overrides** | P4/soak still blocked; no promote language |
| **Artifacts** | same as P3 complete entry below; re-wrote `phase3_hypothesis_results.md` + `phase3_window_tables.json` + `labelled/mspr_p3_*` |
| **Next action** | Lead may accept `MULTI_SCALE_PATH_P3_M5_REVIEW.md` only — **do not invent P4/soak** |

---

## 2026-07-16 — Multi-Scale Path Research P3 hypothesis matrix complete + M5 block

| Field | Value |
|-------|--------|
| **Roles** | Lead · Hypothesis/Harness · M5 skeptic · Scope Guardian · Reporter |
| **Phase** | **P0–P2 DONE** · **P3 DONE** · M5 P3 memo **READY** · **P4/soak BLOCKED** |
| **Namespace** | `multi_scale_path_research` |
| **Summary** | Replaced mission AGENTS with P3 charter. Froze Appendix B (exactly 6 cells: 60m/240m × fixed-horizon, BE-or-MAE-or-Time, soft-trail 0.40% band). Ran S-dumb N=4, max concurrent 1, dual-window A/B + sealed holdout. Fee-adj net $ at 0.001 + 1.5×/2×. **All 6 cells dual-window red** at primary and stressed fees. Holdout not used for selection (no dual-green to confirm). H6 single-window A near-flat residual rejected (B −$109). Path-room → harvest conversion not demonstrated. Champion soak untouched. |
| **Decisions** | (1) P3 matrix frozen pre-run. (2) Soft-trail is dumb-entry close rule only — not E1–E3 on C0. (3) **P3 complete; program blocked at M5** under G9 spirit. (4) No P4/soak. (5) Micro Entry CLOSED; trail OFF. |
| **Vetoes / overrides** | P4/soak blocked; no single-window promote (H6); no matrix expansion; Mechanism E on C0 still vetoed |
| **Artifacts** | `logs/multi_scale_path_research/phase3_hypothesis_results.md` · `labelled/mspr_p3_*` · `phase3_window_tables.json` · `scripts/mspr_phase3_hypothesis_matrix.py` · `tests/test_mspr_phase3_hypothesis_matrix.py` · `docs/decisions/MULTI_SCALE_PATH_P3_M5_REVIEW.md` · charter Appendix B · `PHASE_STATUS.md` |
| **Next action** | Lead review of P3 M5 memo only — **do not invent P4/soak work** |

### Dual-window snapshot (P3 fee ×1 net $)

| cell | A net | B net | dual |
|------|------:|------:|:----:|
| H1 60m fixed | −243.88 | −411.46 | red |
| H2 60m BE/MAE/time | −274.67 | −451.17 | red |
| H3 60m soft-trail | −274.62 | −450.33 | red |
| H4 240m fixed | −48.95 | −120.03 | red |
| H5 240m BE/MAE/time | −65.04 | −109.97 | red |
| H6 240m soft-trail | −8.61 | −109.39 | red |

---

## 2026-07-16 — Multi-Scale Path Research P2 matrix complete + M5 gate

| Field | Value |
|-------|--------|
| **Roles** | Lead · Harness · M5 skeptic · Scope Guardian · Reporter |
| **Phase** | **P0 DONE** · **P1 DONE** · **P2 DONE** · M5 P2 memo **READY** · **P3/P4 NOT AUTHORIZED** |
| **Namespace** | `multi_scale_path_research` |
| **Summary** | Lead accepted P1 shortlist and froze Appendix A (exactly 5 cells) before compute. Ran S-dumb decision-grid N=4, max concurrent 1, dual-window A/B ending 2026-07-08. Baseline C1–C3 + entry-locked manage C4 (60m/5m) and C5 (240m/15m) under M-dumb-BE_or_MAE_or_horizon (not E1–E3). Dual-window path P(BE) stable for 60m (~56–57%) and 240m (~77–79%); C3 underpowered (n=11/19). Manage isolation held (n matched baselines). Realized fee-floor clearance << MFE clearance; manage arms stress-fragile at 2× fee (~3–6% P(real≥RT)). No promote. Holdout sealed unused. Mission stops at M5. |
| **Decisions** | (1) P2 matrix frozen in charter Appendix A pre-run (G6). (2) Manage family is dumb BE/MAE/horizon — not soft-trail. (3) P2 complete; M5 feasibility memo written. (4) **P3/P4 blocked** until new Lead charter. (5) Micro Entry remains CLOSED; champion soak untouched; trail OFF. |
| **Vetoes / overrides** | P3/P4 blocked; Mechanism E reopen veto; no soak/champion merge; no mid-flight matrix expansion |
| **Artifacts** | `logs/multi_scale_path_research/phase2_matrix_results.md` · `labelled/mspr_p2_*` · `phase2_window_tables.json` · `scripts/mspr_phase2_architecture_matrix.py` · `tests/test_mspr_phase2_architecture_matrix.py` · `docs/decisions/MULTI_SCALE_PATH_P2_M5_REVIEW.md` · charter Appendix A · `PHASE_STATUS.md` |
| **Next action** | Lead review of P2 M5 memo only — **do not invent P3 work** |

### Dual-window snapshot (P2)

| cell | A/B n | A/B P(MFE≥0.20%) | A/B P(real≥RT)×1 | tag |
|------|-------|------------------|------------------|-----|
| C1 60m base | 269/449 | 57.25/56.12 | 29.74/28.73 | candidate path scale |
| C2 240m base | 67/112 | 79.10/76.79 | 44.78/40.18 | candidate path scale |
| C3 1d base | 11/19 | 72.73/89.47 | 45.45/36.84 | underpowered n |
| C4 60m+5m | 269/449 | same as C1 path | 28.62/27.17 (×2: 4.46/3.12) | isolation OK; stress-fragile |
| C5 240m+15m | 67/112 | same as C2 path | 29.85/28.57 (×2: 5.97/5.36) | isolation OK; stress-fragile |

---

## 2026-07-16 — Multi-Scale Path Research P1 complete + M5 review ready

| Field | Value |
|-------|--------|
| **Roles** | Lead · M1 labeller · M2 tables · M5 skeptic · M7 log |
| **Phase** | **P0 DONE** · **P1 DONE** · M5 P1 memo **READY** · **P2 NOT AUTHORIZED** |
| **Namespace** | `multi_scale_path_research` |
| **Summary** | Ran frozen S-dumb-15m-grid on 1m spine for locked Windows A (60d) and B (90d) ending 2026-07-08. Produced dual-window MFE/MAE path map, vol-quartile secondary cut, candidate shortlist ≤3 (1d, 240m, 60m) with infeasible 1m/5m and weak 15m. Holdout sealed unused. No rank inversion. M5 memo prepared; mission stops for P2 authorization. |
| **Decisions** | (1) P1 phenomenology complete under G0–G11. (2) Shortlist is upper-bound only — not a promote. (3) **P1 complete — awaiting M5 authorization for P2.** (4) No P2 matrix compute until frozen ≤5-cell appendix. (5) Micro Entry remains CLOSED; champion soak untouched; trail OFF. |
| **Vetoes / overrides** | P2 blocked; Mechanism E reopen veto; no soak/champion merge |
| **Artifacts** | `logs/multi_scale_path_research/phase1_path_map.md` · `labelled/mspr_p1_*.parquet|csv` · `phase1_window_tables.json` · `scripts/mspr_phase1_path_phenomenology.py` · `tests/test_mspr_phase1_path_phenomenology.py` · `docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md` · `PHASE_STATUS.md` |
| **Next action** | Lead review of M5 memo only — **do not invent P2 work** |

### Dual-window snapshot (P(MFE≥0.20%) / P(MFE≥0.40%))

| horizon | A P(BE)/P(TECH) | B P(BE)/P(TECH) | class |
|---------|-----------------|-----------------|-------|
| 1m | 5.31 / 0.38 | 4.17 / 0.34 | infeasible |
| 5m | 13.84 / 3.6 | 11.77 / 2.99 | infeasible |
| 15m | 29.67 / 10.14 | 26.25 / 8.62 | weak |
| 60m | 52.89 / 28.25 | 50.08 / 25.18 | shortlist |
| 240m | 74.98 / 56.4 | 73.46 / 53.07 | shortlist |
| 1d | 91.0 / 84.27 | 90.42 / 82.76 | shortlist |

n: A=1055 · B=1775 · sampler `S-dumb-15m-grid` · end 2026-07-08

---

## 2026-07-16 — Multi-Scale Path Research charter (P0 freeze)

| Field | Value |
|-------|--------|
| **Roles** | Lead · charter from M5 plan review |
| **Phase** | **P0 DONE** · P1 pending · P2 **not authorized** |
| **Namespace** | `multi_scale_path_research` |
| **Summary** | Standalone program AGENTS incorporating G0–G11. Micro Entry explicitly **CLOSED**. First mission limited to P0 + amended P1 phenomenology; no P2 until fresh M5 review of P1. Champion soak untouched; trail OFF. |
| **Decisions** | (1) Canonical charter `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md`. (2) Artifact root `logs/multi_scale_path_research/`. (3) Calendars: end 2026-07-08; 60d/90d; holdout 2026-01-01..<2026-04-09. (4) Sampler S-dumb-15m-grid. (5) Horizons frozen {1,5,15,60,240,1440}m. |
| **Vetoes / overrides** | P2 blocked until P1b M5; Micro Entry knobs reopened = veto |
| **Artifacts** | `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` · `logs/multi_scale_path_research/AGENTS.md` · `logs/multi_scale_path_research/PHASE_STATUS.md` · `docs/decisions/MULTI_SCALE_PATH_PLAN_M5_REVIEW.md` |
| **Next action** | P1 phenomenology only (M1/M2/M7 → M5 P1b) |

---

## 2026-07-16 — Micro Entry Phase 3b-2 ENTRY-LOCKED pure-exit session close (M5 KILL)

| Field | Value |
|-------|--------|
| **Roles** | M3 harness · M5 skeptic · M7 log |
| **Phase** | **3b-2 entry-locked pure-exit DONE** · soft-trail overlay adoption **KILL** · entry-only Phase 3 still **PARKED** · free-harness 3b still **PARKED** · Phase 4 still **BLOCKED** · program **FINAL** disposition |
| **Summary** | Entry-locked C0 entries only (n=69/106), no re-entry, E1/E2/E3 trails on dual window end **2026-07-08**. Trail fires 87–96%; dual-window **FAIL all arms**. Free-harness 90d overlay “wins” **re-entry confound confirmed** (n collapse 4.6×–7.4× → fixed 106). M5 **KILL** pure soft-trail overlay adoption on C0/champion stack; write program final. |
| **Decisions** | (1) **KILL** merge of E1/E2/E3 (any tested soft-trail band) to champion soak. (2) Do not claim dual-window fee-adjusted pure-exit edge. (3) Free-harness 90d E3/E2/E1 $ wins are **not** pure-exit evidence. (4) Phase 4 remains blocked. (5) Park endless trail-knob search as primary program. (6) Write `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md`. |
| **Vetoes / overrides** | M5 **KILL** overlay adoption (upgrades prior PARK); Phase 4 + champion merge still vetoed |
| **Artifacts** | see table below |
| **Next action** | Finalize program memo; freeze micro_entry experiment configs as historical; champion soak untouched; no further soft-trail ablation on this stack without a **new** written thesis |

### M3 entry-locked dual-window nets ($ fee-adj, end 2026-07-08, n locked)

| Arm | 60d net | 90d net | n 60/90 | Dual-window |
|-----|--------:|--------:|---------|-------------|
| C0 baseline | −6.04 | +0.04 | 69 / 106 | control |
| E1 soft climb | **+5.40** | −6.91 | same | **FAIL** (90d) |
| E2 BE lock | −8.03 | −7.60 | same | **FAIL** |
| E3 tight climb | −17.27 | −8.84 | same | **FAIL** |

**S2 gate (matched entries):** 60d net ≥ 0 **and** 90d net ≥ 0 **and** Δ vs C0 both windows → **none pass**. E1 60d single-window green is **not** a promote.

### M5 verdict

| Item | Status |
|------|--------|
| M5 overlay adoption | **KILL** (pure soft-trail on C0/champion stack) |
| Free-harness 90d overlay wins | **Rejected** — re-entry confound |
| Phase 4 soak | **BLOCKED** |
| Entry-only playbook | **PARK** (prior) |
| Dual-window pure-exit edge claim | **NO** |
| Program final | **YES** — `MICRO_ENTRY_RESEARCH_FINAL.md` with PARK/KILL |

### Artifacts

| Item | Path |
|------|------|
| Entry-locked runner | `scripts/entry_locked_pure_exit.py` |
| M3 entry-locked report | `logs/micro_entry_research/harness/exit_overlay/entry_locked/M3_ENTRY_LOCKED_REPORT.md` |
| Locked cell JSON | `logs/micro_entry_research/harness/exit_overlay/entry_locked/{c0,e1,e2,e3}_*.json` |
| M5 Phase 3b-2 memo | `docs/decisions/MICRO_ENTRY_PHASE3B2_ENTRY_LOCKED_M5_MEMO.md` |
| Program final (skeleton) | `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` |
| Phase status | `logs/micro_entry_research/PHASE_STATUS.md` |
| Prior free-harness M3 | `logs/micro_entry_research/harness/exit_overlay/M3_EXIT_OVERLAY_REPORT.md` |
| Prior M5 3b memo | `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` |

---

## 2026-07-16 — Micro Entry Phase 3b-2 ENTRY-LOCKED pure-exit ablation session open

| Field | Value |
|-------|--------|
| **Roles** | Lead + **M3** (implement/run) + **M5** (gate) + **M7** log |
| **Phase** | **3b-2 entry-locked pure-exit ablation** — IN PROGRESS · free-harness 3b exit overlays remain **PARKED** · entry-only Phase 3 still **PARKED** · Phase 4 still **BLOCKED** |
| **Summary** | Phase 3b free-harness exit overlays **PARKED** (re-entry confound; S2 dual-window FAIL). M5 next step: **fixed C0 entries only**, one trail policy, dual window end **2026-07-08**, **no serial re-entry**. Primary trail candidate: **E3 tight climb** (best 90d free-harness) + optional E1/E2 comparison. No result numbers claimed until M3 report + M5 verdict. |
| **Decisions** | (1) Do not reopen free-harness E1/E2/E3 adoption claims. (2) Isolate exit effect via entry-locked C0 entry set. (3) Dual-window gate still required (end 2026-07-08). (4) Sub-agent roles: M3 implement/run · M5 multi-window gate · M7 log. |
| **Vetoes / overrides** | Prior M5 veto on Phase 4 + champion overlay merge **still stands**; free-harness 3b adoption remains PARKED |
| **Artifacts** | Expected under `logs/micro_entry_research/harness/exit_overlay/entry_locked/` · prior free-harness under `logs/micro_entry_research/harness/exit_overlay/` · plan `docs/plans/MICRO_ENTRY_EXIT_OVERLAY_PHASE3B.md` · M5 3b memo `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` |
| **Next action** | Await **M3** entry-locked harness report; then **M5** verdict. Do not invent or promote numbers until M3/M5 write. |

---

## 2026-07-16 — Micro Entry Phase 3b EXIT OVERLAY session close (M5 PARK)

| Field | Value |
|-------|--------|
| **Roles** | M3 harness · M4 isolation · M5 skeptic · M7 log |
| **Phase** | **3b exit overlay PARKED** (adoption) · entry-only Phase 3 still PARKED · Phase 4 still **BLOCKED** |
| **Summary** | Ran C0 / E1 / E2 / E3 exit overlays on locked end **2026-07-08** (60d+90d). Trail fires 80–91% on E-arms (C0 0%). **S2 dual-window FAIL all arms** (all 60d nets red). 90d overlay “wins” confounded by serial re-entry × fees and early-window concentration. M5 **PARK** adoption; do not kill entire exit track yet — isolation untested. |
| **Decisions** | (1) **PARK** merge of E1/E2/E3 to champion soak. (2) Phase 4 remains blocked. (3) Do not claim dual-window fee-adjusted exit edge. (4) Next science: **entry-locked pure-exit ablation** (C0 entries only, one trail arm, dual window). (5) Keep research yamls/harness as artifacts only. |
| **Vetoes / overrides** | M5 **veto** Phase 4 + champion overlay merge; M4 isolation **CLEAR** for harness-only (not a promotion argument) |
| **Artifacts** | see table below |
| **Next action** | Entry-locked C0-entry replay vs one trail arm (prefer E1 least-red 60d or pre-register E3 before isolation); dual-window fee-adj net ≥ 0 **and** beat C0 on matched set — else KILL overlay adoption for this stack |

### M3 dual-window nets ($ fee-adj, end 2026-07-08)

| Arm | 60d net | 90d net |
|-----|--------:|--------:|
| C0 | −6.04 | +0.04 |
| E1 soft climb | −1.25 | +12.83 |
| E2 BE lock | −6.96 | +19.01 |
| E3 tight climb | −7.28 | +37.57 |

**S2 gate:** 60d net ≥ 0 **and** 90d net ≥ 0 → **none pass**.

### M5 verdict / M4 isolation

| Item | Status |
|------|--------|
| M5 adoption | **PARK** (not kill entire exit track) |
| Phase 4 soak | **BLOCKED** |
| Dual-window edge claim | **NO** |
| M4 harness isolation | **CLEAR** (champion soak healthy; research harness-only) |

### Artifacts

| Item | Path |
|------|------|
| M3 harness report | `logs/micro_entry_research/harness/exit_overlay/M3_EXIT_OVERLAY_REPORT.md` |
| M4 isolation | `logs/micro_entry_research/harness/exit_overlay/M4_ISOLATION_CHECK.md` |
| M5 Phase 3b memo | `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` |
| Cell JSON | `logs/micro_entry_research/harness/exit_overlay/{c0,e1,e2,e3}_*.json` |
| Plan | `docs/plans/MICRO_ENTRY_EXIT_OVERLAY_PHASE3B.md` |
| Phase status | `logs/micro_entry_research/PHASE_STATUS.md` |
| E1–E3 configs | `experiments/configs/paper_stoch_minimal_v1_micro_entry_exit_e{1,2,3}_*.yaml` |

---

## 2026-07-16 — Micro Entry Phase 3b EXIT OVERLAY session open

| Field | Value |
|-------|--------|
| **Roles** | Lead + **M3** harness + **M5** skeptic + **M7** log · process correction: use sub-agents per `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` (not single-agent full-stack) |
| **Phase** | **3b exit overlay on C0** — IN PROGRESS |
| **Summary** | Entry-only Phase 3 **PARKED** (multi-window S2 not met). Track now tests **soft trail exit families E1 / E2 / E3 vs C0** on **locked calendar end-date 2026-07-08** (explicit `--start-date` / `--end-date`). No hard 0.6% TP. Entry playbook not reopened for soak. |
| **Decisions** | (1) Prefer exit-overlay ablation on C0 over more coarse regime entry vetoes. (2) Soft BE / protect / climb only. (3) Multi-window gate still required before any paper arm. (4) Sub-agent roles per charter (M3 runs harness; M5 multi-window gate; M7 logs). |
| **Vetoes / overrides** | Prior M5 veto on Phase 4 **still stands** until 3b multi-window green; champion soak untouched |
| **Artifacts** | `docs/plans/MICRO_ENTRY_EXIT_OVERLAY_PHASE3B.md` · configs `experiments/configs/paper_stoch_minimal_v1_micro_entry_exit_e{1,2,3}_*.yaml` · harness dir `logs/micro_entry_research/harness/exit_overlay/` |
| **Next action** | Await **M3** harness report (E1/E2/E3 vs C0, 60d+90d, end 2026-07-08); then **M5** multi-window gate. Do not invent or promote numbers until M3/M5 write. |

---

## 2026-07-16 — Micro Entry Phase 3 PARKED (M5 multi-window veto)

| Field | Value |
|-------|--------|
| **Roles** | Lead / M3 / M5 skeptic / M7 |
| **Phase** | 3 **PARKED** (entry-only adoption) |
| **Summary** | Fixed HMM blacklist leak (BT n→0). Ran F2–F4 entry families on 60d+90d same end. **No multi-window green.** F3 LV SHORT veto is pure inversion (+$184 / 90d vs −$181 / 60d). Path atlas remains valid as path-quality evidence; realized swing PnL dominated by side non-stationarity. Phase 4 soak **vetoed**. |
| **Decisions** | (1) PARK entry-only playbook for soak. (2) Ship infrastructure: HMM blacklist resolve + `regime_side_blacklist`. (3) Next: exit overlay track (S4) and/or path-conditioned CV — not more coarse regime vetoes. (4) Always lock calendar windows for A/B. |
| **Vetoes / overrides** | M5 **veto Phase 4**; Lead accepts |
| **Artifacts** | `docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md` · harness F2–F4 · `execution_helpers.py` blacklist fixes |
| **Next action** | Choose exit-overlay ablation on C0 vs path-conditioned entry CV; do not launch micro_entry paper arm |

### Multi-window net ($ fee-adj)

| Cell | 60d | 90d |
|------|----:|----:|
| C0 | −6 | +0 |
| F2 BT cut | +1 | −18 |
| F3 LV short veto | −181 | +184 |
| F4 both | −174 | +135 |

---

## 2026-07-16 — Micro Entry Research: Phase 3 knob2 provisional S2 (same-window)

| Field | Value |
|-------|--------|
| **Roles** | Lead / M3 harness / M5 note |
| **Phase** | 3 in progress |
| **Summary** | Same-window 60d C0 is **−$6.04** (not the historical +$207 cell — calendar drift). Knob1 (exposure mult + conf 0.40) **inert**. Knob2 hard-blacklist all listed strategies in `bear_trend` → **+$11.45**, pct_tech_win 47.8%, provisional **S2 pass**. Residual 2 bear_trend trades; bear_chop still −$18. No soak. |
| **Decisions** | (1) Compare on same harness window only. (2) Prefer `regime_strategy_blacklist` over max_exposure for hard entry cuts. (3) Park soak until 90d confirm + residual BT fix. |
| **Vetoes / overrides** | Phase 4 soak **vetoed pending** multi-window |
| **Artifacts** | `harness/c0_champion_60d_same_window.json` · `harness/playbook_v1_knob2_60d.json` · `paper_stoch_minimal_v1_micro_entry_playbook_v1_knob2.yaml` |
| **Next action** | 90d knob2 vs C0; fix BT residual names; optional bear_chop knob3 |

---

## 2026-07-16 — Micro Entry Research: Phase 0–2 complete (labeller + atlas)

| Field | Value |
|-------|--------|
| **Roles** | Lead (orchestrator) / M1 labeller / M2 buckets / M7 log |
| **Phase** | 0→1→2 done · **3 next** (playbook harness adoption) |
| **Summary** | Session executed autonomous Phase 0–2. Forward-path labeller on 1m OHLCV labels MFE/MAE/time-to-BE/tech-win independent of exit policy. Labelled 5 harness corpora (champion baseline, capacity_v2, release, climb_wide, tp060); cross-source dedupe → **n=1140**. All four canonical regimes have bucket tables. Manual MFE_60m check matches OHLCV. Champion soak untouched (PID alive). Draft playbook yaml maps bucket IDs → regime filters; **not harness-gated yet (S2 open)**. |
| **Decisions** | (1) Path labels start at next 1m bar after entry (closed-bar). (2) Primary discovery horizon 60m; 15m for speed. (3) Cross-source dedupe on entry_time×side×strategy, prefer baseline. (4) Dense tp060 churn can still show high path BE rates — entry edge ≠ exit product. (5) bear_trend weakest tech-win (~23% @60m); high_vol_chaos strongest (~70%). (6) Draft playbook only; no soak. |
| **Vetoes / overrides** | none |
| **Artifacts** | `docs/plans/MICRO_ENTRY_FORWARD_PATH_LABELLER.md` · `scripts/label_forward_path_micro.py` · `scripts/build_micro_entry_buckets.py` · `scripts/report_micro_be_kpis.py` · `logs/micro_entry_research/` · `experiments/configs/micro_entry_playbook_v1.yaml` (draft) · `logs/micro_entry_research/regime_entry_atlas.md` |
| **Next action** | Phase 3: wire playbook soft vetoes/size_mult as one-knob config cell; 60d rich harness vs C0/capacity_v2; M5 skeptic before any paper arm. |

### Headline path KPIs (deduped corpus)

| Regime | n | P(BE 60m) | P(tech 60m) |
|--------|--:|----------:|------------:|
| high_vol_chaos | 90 | ~86% | ~70% |
| low_vol_ranging | 352 | ~73% | ~43% |
| bear_chop | 238 | ~76% | ~37% |
| bear_trend | 460 | ~61% | ~23% |

---

## 2026-07-16 — Micro Entry Research program chartered (AGENTS)

**Phase:** Phase 0 — charter  
**Status:** ACTIVE  
**Agent rules:** `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` (autonomous; sub-agent team M1–M7)

### Decisions

1. New research program for **regime × entry-context bucket discovery** at micro horizons (1m primary, 5m control), reusing refinement methodology (volume → enrich → bucket → adopt → ablate).
2. **Micro KPIs:** `P(BE_clear)` @ 0.20% gross, `P(tech_win)` @ 0.40% soft band, `time_to_BE`, MFE paths — not swing hold PnL alone.
3. **Harness before soak**; hard 0.6% TP not default (tp060 failed); live champion soak remains sacred.
4. Implementation home: worktree `champion-scalp-1m`; outputs under `logs/micro_entry_research/`.
5. **Autonomy:** fully autonomous team; no human confirmation unless irreversible safety risk (live capital, champion soak disturbance).

### Artifacts

| Item | Path |
|------|------|
| Charter | `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` |
| Champion pointer | `AGENTS.md` § Adjacent programs |

### Next (autonomous)

Phase 1: forward-path labeller spec + permissive 1m rich harness corpus → regime entry bucket tables.

---

## 2026-07-16 — Champion AGENTS.md rewritten

**Phase:** Process / agent onboarding  
**Status:** Done  

### Decisions

1. Root **`AGENTS.md` is Champion-first** — mission, live identity, program bars, dual-TF, branch map, forbidden actions.  
2. Canonical program intent remains **`docs/decisions/CHAMPION_PROGRAM_SPINE.md`** (spine wins on conflict).  
3. H-1001 / RTHI / Sacred kept as **out-of-scope or comparator** pointers only.

### Artifacts

| Item | Path |
|------|------|
| Agent rules | `AGENTS.md` |
| Spine | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |

### Next

Use Champion AGENTS for all sessions on `champion/soak`. No separate “infra freeze AGENTS” unless owner reopens that mission.

---

## 2026-07-16 — Branch map locked: champion/soak vs RTHI

**Phase:** Process / git hygiene  
**Status:** Done  

### Decisions

1. **Champion remote SOT branch** = `champion/soak` (tip tagged `champion-soak-2026-07-16` @ `8c65eda`).  
2. **RTHI research branch** = `research/rthi-batch-corpus` only.  
3. **`origin/integration/transition-post-batch2`** remains RTHI-aligned history — **not** Champion; do not `pull` it to “catch up” Champion.  
4. Local checkout renamed `integration/transition-post-batch2` → `champion/soak` (tracks `origin/champion/soak`).  
5. WIP working tree cleaned earlier same day (runtime state untracked; intentional work committed).

### Artifacts

| Item | Ref / path |
|------|------------|
| Remote Champion | `origin/champion/soak` |
| Freeze tag | `champion-soak-2026-07-16` |
| RTHI | `origin/research/rthi-batch-corpus` (and misnamed integration tip) |
| Spine | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |

### Next

Leave branch map alone unless owner renames remote integration. Port RTHI → Champion only via intentional cherry-pick/PR.

---

## 2026-07-16 — H-1001 foray CLOSED; Champion spine locked

**Phase:** Narrative / process closeout (docs only — no strategy code changes)  
**Status:** Done  

### Decisions

1. **H-1001 CLOSED** — kill for promotion stands; foray finished; archive vessel only.  
2. **Champion remains the living program** — LVR-first → bear transfer; dual 15m + 1m micro by design; iterate as owner directs.  
3. **AGENTS.md** rewritten to standing hierarchy (not infra-hardening freeze).  
4. H-1001 kill language must **not** be read as voiding Champion history.

### Artifacts

| Item | Path |
|------|------|
| Closeout | `docs/decisions/H-1001_CLOSED.md` |
| Champion spine | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
| Validation stamp | `docs/decisions/H-1001_VALIDATION.md` (CLOSED header) |
| Archive YAML header | `experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml` |
| Standing agents | `AGENTS.md` |
| Research log (mirror) | `crypto-trading-research/RESEARCH_LOG.md` |

### Next

Leave Champion to it. No further H-1001 work unless new H-ID + explicit charter.

---

## 2026-07-15 — Infra hardening mission open (Option B)

**Phase:** Post H-1001 kill — pure infrastructure hardening  
**Status:** In progress  

### Context

- Integrity freeze complete (`docs/decisions/INTEGRITY_FREEZE.md`)
- H-1001 rigorously killed — no robust edge; research closed for promotion
- AGENTS.md switched to process/infra hardening; strategy work forbidden

### Decisions

1. **Start with observability & config transparency** (priority 1–2), not soak metric renames that would break Grafana.
2. **A7-002 handling:** keep ledger `*_total` series as Prometheus **gauges** (they re-scan JSONL absolute state) but emit explicit `# HELP` so dashboards do not misuse `rate()`. Renaming series deferred (Grafana blast radius).
3. **A7-003:** `SoakLedger.begin_session` already uses R1 (fresh `session_started_at` + zero session closes). `recompute_session_closed_trades` exists for keep-stamp paths. No code change this batch.
4. **Config schema version** stamped as `2026.07.infra.1` — integrity field *shapes* only; does not freeze strategy knobs.

### Delivered this session

| Item | Path |
|------|------|
| Startup diagnostics | `trading_bot/startup_diagnostics.py` |
| Config schema / fingerprint | `trading_bot/config_schema.py` |
| Safe ops wrappers | `trading_bot/safe_ops.py` |
| JSONL logging | `trading_bot/logger.py` |
| Health check CLI | `scripts/infra_health_check.py` |
| Tests | `tests/test_infra_hardening.py` |
| Runbook | `docs/runbooks/INFRA_HARDENING_OPS.md` |
| Changelog | `CHANGELOG.md` |

### Veto / scope guard

- Did **not** touch strategy managers, entry filters, SL/TP, or H-1001 YAML economics.
- Did **not** run performance backtests.

### Next (if mission continues)

- Expand connector/status non-fatal logging with `safe_ops` (where silent `except: pass` remains)
- Optional: Grafana note for gauge vs counter on champion totals
- When ≥2 success criteria met → `docs/decisions/INFRA_HARDENING_2026-07.md` and mission complete

---

## 2026-07-15 — Infra hardening mission COMPLETE

**Verdict:** Success criteria met (observability + tools/runbook + final report).  

**Proof:**

- `pytest tests/test_infra_hardening.py -q` → **17 passed**
- `python scripts/infra_health_check.py` → **ALL PASS**
- Report: `docs/decisions/INFRA_HARDENING_2026-07.md`

**Also:** `.env.example` extended with Telegram/Twilio/webhook ops vars (empty defaults).

**Deferred (not blockers):** Grafana series rename; broad `safe_ops` adoption on notify paths; process-local Prometheus counters redesign.

**Mission closed.** New work requires a new AGENTS.md charter.

---
