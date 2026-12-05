# Changelog

All notable infrastructure and process changes for this bot are documented here.
Strategy / edge research changes belong in the research project log, not here.

## [2026-07-23] — Grafana Paper Soak Overview v19 (decision mining)

### Added

- Prometheus: `champion_exit_edge_valid_{count,share}`, `champion_paper_rejects_*` metrics (sidecar reads jsonl; no soak restart)
- Dashboard row **Decision mining & measurement** on Paper Soak Overview
- Relabelled Wave1 gate stat to **Edge-valid exit share** (TP+SL+max_hold only)

### Ops

- Regenerated `monitoring/grafana/dashboards/paper_soak_overview.json` (v19, 80 panels)
- Restarted metrics exporter only (Champion soak unchanged)


## [2026-07-23] — paper_reject_jsonl measurement emitter

### Added

- `trading_bot/paper_reject_log.py` — structured reject JSONL (fail-soft)
- Hook in `live_signal_filters` rejection record paths
- Config `paper_reject_jsonl` on Champion soak yaml (enabled)
- Tests: `trading_bot/tests/test_paper_reject_log.py`
- Handoff: `logs/champion_decision_mining/POST_P5_MEASUREMENT_HANDOFF.md`

### Explicit non-changes

- Running soak not restarted; live rejects still log text-only until restart
- No strategy/policy behaviour change when enabled


## [2026-07-23] — Post-P5 measurement O1/O2/O6

### Added

- `scripts/append_btcusdt_1m_from_binance.py` — extend 1m parquet from Binance futures
- `scripts/champion_decision_mining_refresh.sh` — re-run P1–P4 scoreboard stack
- `logs/champion_decision_mining/O1_measurement_health.md`

### Changed

- `data/historical/BTCUSDT_1m.parquet` extended to 2026-07-23 (backup pre_append_decision_mining)
- P4 path labels refreshed (path_ok 40/44)

### Explicit non-changes

- No Champion soak restart; no strategy/policy YAML; trail remains OFF


## [2026-07-23] — Champion Decision Mining P4 paths + P5 options

### Added

- `scripts/champion_decision_mining_p4_path_labels.py`
- `logs/champion_decision_mining/P4_path_labels.md` + `labelled/champion_forward_path.*`
- `docs/decisions/CHAMPION_DECISION_MINING_P5_POLICY_OPTIONS.md`

### Findings

- Canonical path n=3: fast BE (med 2 min); P_BE 60m/1d 100% (descriptive only)
- P5: recommend measurement O1 first; block stoch-only skip and low_vol RAP until re-measure

### Explicit non-changes

- No soak restart; no strategy/policy YAML deploy; no conf raise


## [2026-07-23] — Champion Decision Mining P3 regime birth

### Added

- `scripts/champion_decision_mining_p3_birth_audit.py`
- `logs/champion_decision_mining/P3_regime_birth_audit.md` (+ funnel/reject CSVs, mined reject stream, schema)

### Findings

- Accepted signals 95% bear_trend; only 2 low_vol_ranging
- Rejects: short_trading_disabled + capacity caps (not low_vol blacklist flood)
- Structured paper_rejects jsonl still missing (schema only)

### Explicit non-changes

- No soak restart; no strategy/policy deploy; no conf raise


## [2026-07-23] — Champion Decision Mining P2 chop graph

### Added

- `scripts/champion_decision_mining_p2_chop_graph.py`
- `logs/champion_decision_mining/P2_chop_decision_graph.md` (+ join CSV, summary JSON, derived jsonl)

### Findings (measurement only)

- Primary-window (15–120m) join rate **0%** — inconsistency file does not overlap trade birth
- Live paper_signals: 44 rows, almost all bear_trend ensemble_full; **0** chop vote codes derived
- No clean-window harm claim for stoch-only votes

### Explicit non-changes

- No soak restart; no strategy/policy deploy; no conf raise


## [2026-07-23] — Champion Decision Mining P1 scoreboard

### Added

- `scripts/champion_decision_mining_p1_scoreboard.py` — reproducible integrity scoreboard
- `logs/champion_decision_mining/P1_scoreboard.md` (+ exit mix CSV, contamination windows JSON, summary JSON)

### Findings (measurement only)

- Ledger closed n=40; edge-valid canonical exits **3/40 (7.5%)**
- Trail-off sentinel **PASS**; equity drift $0
- Chop inconsistency jsonl stale (Jul 2–3 only) — gap for P2

### Explicit non-changes

- No soak restart; no strategy/policy deploy; no global conf raise

## [2026-07-23] — Champion Decision Mining program charter

### Added

- `docs/plans/CHAMPION_DECISION_MINING_PLAN.md` — P1–P5 mining plan
- Root `AGENTS.md` — Decision Mining mission (soak-audit charter archived)
- `docs/NEW_INSTANCE_CHAMPION_DECISION_MINING.md` — new Grok instance paste prompt
- `docs/charters/AGENTS_CHAMPION_SOAK_E2E_AUDIT.md` — prior AGENTS archive
- `PHASE_STATUS.md` — phase board
- `logs/champion_decision_mining/README.md` — artifact root

### Explicit non-changes

- No soak restart; no strategy/policy deploy; P5 options only after P1–P4

## [2026-07-22] — Product WIP live: structure_tp + capacity + RTHI shadow

### Shipped (`ad644c4`)

- `structure_tp` **extended_only** on Champion yaml
- Capacity policy: exceptional expand to hard 5; slot_release exceptional + break-even victims
- `rthi_shadow_tags` observe-only co-tags
- Execution/harness/soak/watcher supporting fixes + tests

### Deploy

- `bash scripts/restart_champion_soak.sh`
- Open book restored **4/4** position IDs; equity drift **$0**
- Champion PID **630531** on committed config path

## [2026-07-22] — Repo fragmentation remediation + ops restore

### Ops (restarted)

- Metrics exporter :9101, watchdog, signal watcher, trade notifier, Telegram :9108, lookout
- systemd user unit paths rewritten for current mount (`data-mount`)
- Champion + Sacred **mains left running** (book continuity)

### Docs / config hygiene

- SUPERSEDED banners on both NEW_INSTANCE startup prompts
- Standing `PHASE_STATUS.md`; `experiments/configs/LIVE.md`
- RESEARCH-ONLY banners on micro_entry experiment YAMLs
- Full audit + remediation under `docs/audits/repo-fragmentation-full-2026-07-22/`

### Verification

- `pytest.ini` — bare collect **403** tests
- Bounded soak/ops unit suite **61 passed**
- `infra_health_check.py` ALL PASS; watcher `healthy: true`

### Git

- `38b6055` chore: remove tracked `src/` TUI pollution
- `2873d15` fix: remediation docs/ops/STE/pytest
- Product WIP (`trading_bot/*`, live Champion yaml) still uncommitted

## [2026-07-22] — ASD-STE100 writing standard (forward only)

### Added

- `docs/standards/ASD_STE100_WRITING_STANDARD.md` — project STE adaptation (L1 rules + L2 domain terms)
- `docs/decisions/STE100_WRITING_FORWARD.md` — activation decision
- `.grok/skills/ste-writing/SKILL.md` — agent skill
- `AGENTS.md` — Writing standard section + key links

### Policy

- **Active from 2026-07-22** for new and amended technical prose
- **Not retroactive** — no historical rewrite for STE alone
- Identifiers, metrics, paths, and quotes stay exact

### Explicit non-changes

- No soak, config, strategy, or economic SOT change

## [2026-07-16] — Multi-Scale Path Research P1 phenomenology + M5 review

### Added

- `scripts/mspr_phase1_path_phenomenology.py` — S-dumb-15m-grid labeller + dual-window path map writer (upper bound only)
- `tests/test_mspr_phase1_path_phenomenology.py` — unit tests for windows, sampler, MFE hit rates, shortlist, G4 map discipline
- Labels: `logs/multi_scale_path_research/labelled/mspr_p1_window_{A,B}_labels.{parquet,csv}` + combined
- `logs/multi_scale_path_research/phase1_path_map.md` — dual-window tables, vol-quartile cut, ≤3 shortlist (1d, 240m, 60m)
- `docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md` — P1-results M5 one-pager for Lead
- RESEARCH_LOG session close; `PHASE_STATUS.md` → P1 complete / P2 not authorized

### Declaration

- **P1 complete — awaiting M5 authorization for P2**

### Explicit non-changes

- No champion soak / live yaml / trail / Micro Entry reopen; no P2 matrix compute; no strategy work

## [2026-07-16] — Phase 3b-2 entry-locked pure-exit + M5 KILL + program final skeleton

### Added / documentation

- `scripts/entry_locked_pure_exit.py` — C0 entry-locked pure-exit ablation runner (no re-entry)
- Entry-locked harness: `logs/micro_entry_research/harness/exit_overlay/entry_locked/` (M3 report + cell JSON)
- M5 memo: `docs/decisions/MICRO_ENTRY_PHASE3B2_ENTRY_LOCKED_M5_MEMO.md` — **KILL** soft-trail overlay adoption on C0/champion stack
- Program final skeleton: `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` (PARK entry / KILL trail)
- RESEARCH_LOG 3b-2 session close + `logs/micro_entry_research/PHASE_STATUS.md` → program closed (Phase 5)

### Explicit non-changes

- No champion soak / live yaml / paper soak changes — research docs + harness script only; trail remains default OFF

## [2026-07-16] — Phase 3b exit overlay harness + M5 memo

### Documentation / process

- Phase 3b exit-overlay harness complete (C0/E1/E2/E3 × 60d/90d); M3 report + M4 isolation CLEAR
- M5 memo: `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` — **PARK** exit-overlay adoption; Phase 4 still blocked
- RESEARCH_LOG session close + `logs/micro_entry_research/PHASE_STATUS.md` updated

### Explicit non-changes

- No strategy/soak code changes this note — docs/results only; champion soak untouched

## [2026-07-16] — Multi-Scale Path Research charter (P0)

### Added

- `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` — standalone program AGENTS for namespace `multi_scale_path_research`
- G0–G11 gates; Micro Entry **CLOSED**; first mission **P0 + amended P1 only** (no P2 until P1b M5)
- Artifact root `logs/multi_scale_path_research/`; champion soak untouched / trail OFF
- Root `AGENTS.md` adjacent-programs pointer

### Explicit non-changes

- No champion soak edits; no Micro Entry reopen; no P1 compute in this commit (charter freeze only)

## [2026-07-16] — Micro Entry Phase 3 park + blacklist fixes

### Added / fixed

- HMM-aware `filter_signals_by_regime_strategy_blacklist` (match trade labeling; closes atr_squeeze leak)
- `regime_side_blacklist` + harness filter (`config.py`, `vectorized_backtester.py`, `execution_helpers.py`)
- Playbook harness knobs: `paper_stoch_minimal_v1_micro_entry_playbook_v1_knob{2,3,4}.yaml`
- M5 memo: `docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md` — **PARK entry-only soak**

### Explicit non-changes

- Champion soak untouched; no paper arm; no in-place champion yaml promotion

## [2026-07-16] — Micro Entry Research Phase 0–2 tooling

### Added

- `docs/plans/MICRO_ENTRY_FORWARD_PATH_LABELLER.md` — path-label contract (MFE/MAE/time-to-BE)
- `scripts/label_forward_path_micro.py` — 1m forward-path labeller
- `scripts/build_micro_entry_buckets.py` — regime × entry-context buckets + atlas md
- `scripts/report_micro_be_kpis.py` — micro BE/tech KPI reporter (from worktree)
- `experiments/configs/micro_entry_playbook_v1.yaml` — draft bucket→rule playbook (not soak-ready)
- Research outputs under `logs/micro_entry_research/` (labelled + buckets + atlas)

### Explicit non-changes

- No champion soak restart/reconfig; no live yaml in-place edits; no paper soak arm

## [2026-07-16] — Micro Entry Research charter

### Documentation / process

- Added **`docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md`** — autonomous sub-agent team (M1–M7), phases 0–5, success/kill criteria, harness-before-soak doctrine
- `AGENTS.md` adjacent-programs pointer; `RESEARCH_LOG.md` session open

### Explicit non-changes

- No champion soak or strategy code changes

## [2026-07-16] — Champion AGENTS.md

### Documentation / process

- Root **`AGENTS.md` rewritten as Champion Program** agent rules (mission, live identity, program bars, dual-TF, branch map, verification, forbidden actions)
- Spine remains canonical for program intent; RESEARCH_LOG notes the cutover

### Explicit non-changes

- No strategy or soak economics code changes

## [2026-07-16] — Branch map: champion/soak vs RTHI

### Documentation / process

- **Champion git SOT** = branch `champion/soak` (tag `champion-soak-2026-07-16`)
- **RTHI** = `research/rthi-batch-corpus` only
- Documented that `origin/integration/transition-post-batch2` is RTHI history — not Champion
- `AGENTS.md`, spine, RESEARCH_LOG updated with locked branch map

### Explicit non-changes

- No merge of RTHI into Champion; no rewrite of remote integration tip

## [2026-07-16] — H-1001 closed; Champion program spine

### Documentation / process

- **H-1001 foray CLOSED** — `docs/decisions/H-1001_CLOSED.md` (kill stands; archive only)
- **Champion Program Spine** — `docs/decisions/CHAMPION_PROGRAM_SPINE.md` (live economic SOT; LVR→bear; 1m micro by design)
- `AGENTS.md` — standing hierarchy: Champion → Sacred → offline archive
- H-1001 validation + YAML headers stamped CLOSED / do-not-replace-champion
- RESEARCH_LOG entries (bot + research project)

### Explicit non-changes

- No strategy, signal, risk, or champion YAML economics changes
- Shared integrity **code** retained; H-1001 campaign not reopened

## [2026-07-15] — Infra hardening batch 1 (post H-1001)

### Added

- `trading_bot/startup_diagnostics.py` — process/git/host identity banner + `logs/startup_events.jsonl`
- `trading_bot/config_schema.py` — schema version `2026.07.infra.1`, integrity field validation, config fingerprint + snapshot under `logs/config_snapshots/`
- `trading_bot/safe_ops.py` — non-fatal wrappers and structured error context (no secrets)
- Structured JSONL logging via `JsonLineFormatter` in `trading_bot/logger.py` (`logs/trading_bot.jsonl`)
- `scripts/infra_health_check.py` — one-command non-trading health check
- `tests/test_infra_hardening.py` — unit coverage for the above
- `docs/runbooks/INFRA_HARDENING_OPS.md` — operator runbook

### Changed

- `main.py` — fixed docstring that accidentally contained live `logger.info` lines; wired startup diagnostics, config fingerprint, and JSONL-aware `setup_logging` static fields
- `trading_bot/config.py` — validate fill_mode / closed-bar / trailing bool shapes; stamp `CONFIG_SCHEMA_VERSION`
- `trading_bot/soak_prometheus.py` — emit `# HELP` for ledger-derived `*_total` gauges (A7-002 truthfulness); TYPE once per metric name

### Security / hygiene

- Config fingerprint payload intentionally excludes API keys and secrets

### Security / hygiene (continued)

- `.env.example` — documented optional Telegram, Twilio SMS webhook, soak arm, and live-richer approval env vars

### Mission close

- Final report: `docs/decisions/INFRA_HARDENING_2026-07.md` — **MISSION COMPLETE**

### Out of scope (explicit non-changes)

- No strategy, signal, risk, or H-1001 parameter changes
- No new edge claims or backtests for performance
