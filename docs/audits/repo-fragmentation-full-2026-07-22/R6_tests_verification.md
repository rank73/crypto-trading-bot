# R6 — Tests and verification culture

**As of:** 2026-07-22T20:47Z  
**Branch tip:** `champion/soak` @ `aade5c1` (dirty worktree)  
**Verdict:** **fragmented**

## Scope

- Inventory of `tests/`, `tests/OLD/`, `trading_bot/tests/`, and root-level `test_*.py` junk.
- Git categories for test files (modified / untracked) vs modified product code.
- Pytest configuration and CI presence.
- Bounded sample runs (unit tests only; no multi-hour backtests).
- Gaps for soak-critical modules and ops scripts.
- Harness vs unit vs research-script clarity.
- Trust model: CI vs local-only verification.

Read-only on runtime. No product code changes. No soak restarts.

---

## Inventory

### File counts (workspace)

| Location | `*.py` total | `test_*.py` | Notes |
|----------|-------------:|------------:|-------|
| `tests/` (top-level) | 68 | **65** | Plus 3 analysis scripts (not pytest) |
| `tests/OLD/` | 27 | **24** | Deprecated suite; gitignored but still **tracked** |
| `trading_bot/tests/` | 11 | **11** | Second live tree |
| Repo root | 2 | 2 | `test_optimization.py`, `test_optimization_limitations.py` (syntax-broken junk) |
| `trading_bot/test_hook_syntax.py` | 1 | 1 | Syntax-broken junk next to product |

**Active pytest-facing files (intended):** ~**76** (`65 + 11`).  
**Archaeology / dead:** `tests/OLD` (24 tests + docs/conftest) + 3 root/product junk files.

Non-test Python under `tests/`:

- `tests/analyze_extended_holding.py`
- `tests/analyze_frequency_filters.py`
- `tests/simple_holding_analysis.py`

These are analysis scripts, not unit tests.

### Collect-only sizes

| Command scope | Collected | Errors |
|---------------|----------:|--------|
| Default repo root (`pytest --collect-only -q`) | 652 (interrupted) | **6 collection errors** |
| `tests` + `trading_bot/tests` ignore `tests/OLD` | **403** | 0 |
| `tests` ignore `OLD` only | **334** | 0 |
| `trading_bot/tests` only | **69** | 0 |

Root collect errors (reproduce: `PYTHONPATH=. python -m pytest --collect-only -q`):

1. `test_optimization.py` — SyntaxError  
2. `test_optimization_limitations.py` — SyntaxError  
3. `tests/OLD/test_backtest.py` — `ModuleNotFoundError: trading_bot.backtester`  
4. `tests/OLD/test_diagnostic.py` — ImportError (`detect_regime`)  
5. `tests/OLD/test_regime_dynamic_strategies.py` — ImportError (`RegimeParamAdapter`)  
6. `trading_bot/test_hook_syntax.py` — SyntaxError  

### Pytest / project config

| Artifact | Present? |
|----------|----------|
| `pytest.ini` | **No** |
| `pyproject.toml` | **No** |
| `setup.cfg` / `tox.ini` | **No** |
| Root / `tests/conftest.py` | **No** (only `tests/OLD/conftest.py`) |
| `pytest` in `requirements.txt` | **No** (env has pytest **9.0.2** ad hoc) |
| Markers (`slow`, `integration`) | **No** project config; OLD plan mentioned them historically |

Without `testpaths` / `norecursedirs`, bare `pytest` walks the whole tree and hits junk + OLD.

### CI

| Check | Result |
|-------|--------|
| `.github/workflows` | **Absent** (no `.github/` at all) |
| GitLab / Jenkins / Circle / Azure CI files | **Not found** |
| Documented local pytest | Sparse — e.g. `docs/runbooks/INFRA_HARDENING_OPS.md` cites `pytest tests/test_infra_hardening.py -q` |

**Verification trust:** local developer / agent only. No automated gate on merge or push.

### Git status — tests mid-flight

As of audit (`git status --porcelain -- tests/ trading_bot/tests/`):

| Category | Count | Paths |
|----------|------:|-------|
| Modified (`M`) | **12** | `tests/test_champion_signal_watcher_health.py`, `test_entry_guard_scale_in.py`, `test_funding.py`, `test_harness_mark_to_market.py`, `test_live_signal_emit_once.py`, `test_paper_soak_watchdog.py`, `test_slot_release.py`, `test_soak_metrics_dedupe.py`, `test_soak_persistence.py`, `test_strategy_manager_selector_wiring.py`, `test_watch_champion_human_rollover.py`, `trading_bot/tests/test_stale_restored_purge.py` |
| Untracked (`??`) | **9** | `tests/test_execution_dry_run.py`, `test_harness_entry_fill_skip.py`, `test_live_hmm_birth_fingerprint.py`, `test_mspr_phase{1,2,3}_*.py`, `test_rthi_shadow_tags.py`, `test_selector_strategy_skip.py`, `test_structure_tp.py` |

Parallel dirty product (same session, not exhaustive):  
`trading_bot/{config,connector,engine,entry_guard_scale_in,execution,execution_helpers,funding,harness_execution_bridge,live_execution_adapter,live_signal_filters,measurement_integrity,risk_manager,slot_release,soak_metrics,soak_persistence,status_snapshot,strategy_manager,vectorized_backtester}.py` plus untracked `structure_tp.py`, `rthi_shadow_tags.py`, `ohlcv_time.py`.

**Claim:** verification is mid-flight. Tests and product move together on a dirty tree; green sample does not equal committed SOT.

### `tests/OLD` pollution

- `.gitignore` line 49: `tests/OLD/`
- Still **tracked:** 35 paths under `tests/OLD/` (ignore does not untrack)
- Historical org plan: `tests/OLD/test_organization_plan.txt` (old “12 files / 228 tests” layout — stale)
- Core suite moved to OLD without active replacement for some modules (see gaps)

### Name taxonomy (`tests/test_*.py` only, n=65)

Rough label by filename (overlaps possible; for map only):

| Bucket | Approx count | Examples |
|--------|-------------:|----------|
| Ops / soak / watchdog / grafana / ledger | ~18 | `test_paper_soak_watchdog.py`, `test_soak_persistence.py` |
| Strategy / filters / regime / slot / trail | ~20 | `test_slot_release.py`, `test_micro_confirmation.py` |
| Harness path | 4 | `test_harness_*.py` |
| Research (MSPR / RTHI / GRC / wave) | ~8 | `test_mspr_phase*.py`, `test_rthi_shadow_tags.py` |
| Long backtest **scripts** named `test_*` | 2–3 | `test_180day_backtest.py`, `test_30day_backtest.py` (no `def test_`; not collected as cases) |

### Scripts vs tests

| Metric | Value |
|--------|------:|
| `scripts/*.py` | **105** |
| Scripts with name-matched `tests/test_<name>.py` | **~10** |

Name-matched examples that exist:  
`analyze_soak_jsonl`, `champion_error_sweep`, `champion_prometheus_exporter`, `champion_signal_watcher_health`, `compare_soak_vs_h1`, `mspr_phase{1,2,3}_*`, `paper_soak_watchdog`, `soak_behavior_audit`.

**Critical ops scripts without name-matched tests:**

| Script | Dedicated test? | Partial coverage |
|--------|-----------------|------------------|
| `scripts/paper_soak_daily.py` | No | — |
| `scripts/watch_champion_human.py` | No dedicated full suite | `tests/test_watch_champion_human_rollover.py` (rollover only) |
| `scripts/watch_champion_inconsistencies.py` | No | — |
| `scripts/infra_health_check.py` | No | related: `tests/test_infra_hardening.py` |
| `scripts/start_watchdog_loop.sh` | No | — |
| Launch / amend / restore champion scripts | No | incident-shaped tooling |

### Soak-critical module coverage (name or import)

| Module | Active tests? | Notes |
|--------|---------------|-------|
| `soak_metrics.py` | Yes | `tests/test_soak_metrics_dedupe.py` (dirty) |
| `soak_persistence.py` | Yes | `tests/test_soak_persistence.py` (dirty) |
| `soak_event_scanner.py` | Yes | `tests/test_soak_event_scanner.py` |
| `soak_grafana_api.py` | Yes | `tests/test_soak_grafana_api.py` |
| `soak_prometheus.py` | **No dedicated** | Exporter path partly via `test_champion_prometheus_exporter.py` |
| `soak_bar_recorder.py` | **No** | Gap |
| `measurement_integrity.py` | Yes | `tests/test_measurement_integrity.py` (product dirty; test not) |
| `status_snapshot.py` | Yes | dual: hold_policy + equity |
| `micro_confirmation.py` | Yes | `tests/test_micro_confirmation.py` |
| `slot_release.py` | Yes | guards + main (dirty) |
| `funding.py` | Yes | dirty with product |
| `entry_guard_cap_count.py` | Yes | |
| `live_signal_filters.py` | Partial | Several tests import filters; product dirty; no single full suite |
| `risk_manager.py` | **Weak for active tree** | Full suite only in **`tests/OLD/test_risk_manager.py`** (~472 lines). Active coverage is indirect (drawdown kill switch, harness equity, mocks). Product **modified**. |
| `engine.py` | Thin | `tests/test_engine_heartbeat.py` mainly |
| `harness_execution_bridge.py` | Partial | harness_* tests (some untracked) |
| `vectorized_backtester.py` | Yes | `trading_bot/tests/test_vectorized_backtester.py` |
| `structure_tp.py` / `rthi_shadow_tags.py` | Yes | untracked product + untracked tests |

### Dual trees

| Tree | Role in practice |
|------|------------------|
| `tests/` | Primary accumulation of soak, harness, script, and research unit tests |
| `trading_bot/tests/` | Smaller package-local suite (adapter, kill switch, vectorized filters, equity) |
| `tests/OLD/` | Pre-soak archaeology; broken imports; still collected if not ignored |

Agents and bare `pytest` must know which tree is SOT. There is no single documented “run this suite before soak change” contract beyond AGENTS audit-shaped checks.

### Harness vs unit vs research-script

| Kind | How to recognize | Examples |
|------|------------------|----------|
| **Unit / contract** | Fast, mocks, `def test_*`, no network | `test_fee_math.py`, `test_slot_release.py`, `test_structure_tp.py` |
| **Harness path** | Name `test_harness_*`; bridges `HarnessExecutionBridge` / execution parity | equity drift, mark-to-market, exit path, entry fill skip |
| **Ops script unit** | Imports `scripts.*` with isolation fixtures | watchdog, prometheus exporter, watcher rollover |
| **Research matrix** | MSPR / RTHI / GRC phase files | `test_mspr_phase*.py`, `test_rthi_shadow_tags.py` |
| **Backtest runner scripts** | Named `test_*` but **no** pytest cases; `if __name__` CLI | `test_180day_backtest.py`, `test_30day_backtest.py` |

Split is **name-convention only**. No markers, no folders for unit vs integration vs slow.

### AGENTS verification culture (declared)

AGENTS frames verification as **audit-shaped ops checks**, not as a pytest green build:

- Process / economics / observability / signals / sample quality  
- Keep: trail default OFF, closed-bar honesty, startup fingerprints, **contract unit tests**

Unit tests exist as hygiene for shared code, but the campaign culture prioritizes live status/ledger/exporter agreement over CI greenness.

### Bounded sample runs (this audit)

| Sample | Result | Wall time |
|--------|--------|-----------|
| `pytest tests/test_structure_tp.py tests/test_rthi_shadow_tags.py -q --tb=line` | **14 passed** | ~0.5s |
| `pytest tests/test_harness_mark_to_market.py tests/test_harness_entry_fill_skip.py -q` | **20 passed** | ~0.6s |
| `pytest tests/test_slot_release.py tests/test_funding.py tests/test_soak_persistence.py trading_bot/tests/test_stale_restored_purge.py -q` | **41 passed** | ~0.6s |
| `pytest tests/test_measurement_integrity.py tests/test_micro_confirmation.py trading_bot/tests/test_drawdown_kill_switch.py -q` | **21 passed** | ~0.6s |
| `pytest tests/test_soak_metrics_dedupe.py tests/test_paper_soak_watchdog.py -q` | **17 passed** | ~4.8s |

**Sample verdict: all listed cases PASS** on the dirty tree at audit time.  
Do not read this as “full suite green” or “committed baseline green.” Full bare collect is broken.

Reproduce preferred active collect:

```bash
PYTHONPATH=. python -m pytest tests trading_bot/tests --ignore=tests/OLD -q --collect-only
# expect: 403 tests collected
```

Reproduce bounded sample:

```bash
PYTHONPATH=. python -m pytest tests/test_structure_tp.py tests/test_rthi_shadow_tags.py -q --tb=no
```

---

## Findings

### F-R6-001 — No CI; verification is local-only

- **Severity:** P1  
- **Claim:** The repo has no continuous integration workflow; pytest is not a merge gate.  
- **Evidence:** No `.github/`; no other CI config found; `requirements.txt` omits `pytest` while host has 9.0.2.  
- **Impact:** Agents and humans can ship dirty product + tests without a shared green bar. “Tests pass” is session-local.  
- **Action:** Add minimal CI (or documented pre-push hook) that runs `pytest tests trading_bot/tests --ignore=tests/OLD -q` with `PYTHONPATH=.`. Pin `pytest` in dev requirements.

### F-R6-002 — Bare pytest collect is broken by junk and OLD

- **Severity:** P1  
- **Claim:** Default collection fails before a full suite can run.  
- **Evidence:** 6 collection errors (root optimization scripts, `trading_bot/test_hook_syntax.py`, three `tests/OLD` imports); no `pytest.ini` `testpaths` / `norecursedirs`.  
- **Impact:** Naive `pytest` looks “broken” even when active unit tests are healthy. Blocks trust and automation.  
- **Action:** Add `pytest.ini` (or `pyproject.toml`) with `testpaths = tests trading_bot/tests`, `norecursedirs = OLD logs .*`, and delete or move root/product syntax junk out of discovery.

### F-R6-003 — Dual live test trees without a stated SOT

- **Severity:** P2  
- **Claim:** Tests live in both `tests/` and `trading_bot/tests/` with no layout contract.  
- **Evidence:** 65 vs 11 active `test_*.py`; related topics split (e.g. status snapshot, live signal filters).  
- **Impact:** Incomplete runs if agents only check one tree; discovery order and fixtures differ.  
- **Action:** Document one discovery command. Prefer consolidating new tests under `tests/` (or package tests only for pure unit of `trading_bot` modules). Do not start a third tree.

### F-R6-004 — Mid-flight verification: many dirty tests with dirty product

- **Severity:** P1  
- **Claim:** A large concurrent edit of product and tests means green samples do not prove committed integrity.  
- **Evidence:** 12 modified + 9 untracked test files; many modified `trading_bot/*.py` (engine, risk, filters, soak_*, harness bridge, etc.).  
- **Impact:** Rollback / cherry-pick risk; audit cannot separate “tested fix” from “WIP experiment.” Untracked tests (`structure_tp`, RTHI, MSPR, harness entry fill) can vanish from another checkout.  
- **Action:** Land or park WIP in named commits/branches. Keep Champion economic path tests green and committed before treating them as SOT.

### F-R6-005 — `tests/OLD` still tracked and partially collectable

- **Severity:** P2  
- **Claim:** Deprecated suite is gitignored but still in the index; some modules only exist there.  
- **Evidence:** `.gitignore:49 tests/OLD/`; `git ls-files tests/OLD` → 35 paths; collect errors from OLD; `tests/OLD/test_risk_manager.py` is the only full RiskManager suite.  
- **Impact:** Noise on bare pytest; false sense that risk_manager is fully unit-tested in the active suite.  
- **Action:** `git rm -r --cached tests/OLD` after archive decision, **or** revive critical OLD coverage into active tests (risk_manager first). Keep archaeology outside default discovery.

### F-R6-006 — RiskManager active coverage is thin vs product importance

- **Severity:** P1  
- **Claim:** Core risk path is large and dirty, but the dedicated suite sits in OLD.  
- **Evidence:** `trading_bot/risk_manager.py` ~868 lines, **modified**; full suite only `tests/OLD/test_risk_manager.py`; active touches are partial (e.g. `trading_bot/tests/test_drawdown_kill_switch.py`, harness equity).  
- **Impact:** Regressions in exposure, SL/TP bookkeeping, or kill-switch accounting can miss unit detection.  
- **Action:** Port a minimal active contract suite for RiskManager (init, exposure, kill switch, trail-off defaults) under `tests/` or `trading_bot/tests/`. Do not rely on OLD.

### F-R6-007 — Ops scripts largely untested; audit culture fills the gap

- **Severity:** P2  
- **Claim:** Most soak ops scripts have no dedicated unit tests; AGENTS expects live process checks instead.  
- **Evidence:** ~10/105 scripts name-matched; miss list includes `paper_soak_daily`, `infra_health_check`, full `watch_champion_human`, launch scripts. Watcher has rollover-only unit coverage.  
- **Impact:** Sidecar path bugs surface only in soak e2e audits (ports, path aliases, zombie loops). Unit suite cannot replace that.  
- **Action:** Keep audit-shaped verification as primary for sidecars. Add small pure-function unit tests only where logic is extractable (path resolution, arm labels, status age). Do not invent heavy e2e in pytest for live soaks.

### F-R6-008 — Harness / unit / research / backtest-script kinds are not marked

- **Severity:** P2  
- **Claim:** Mixed test kinds share one flat directory; long backtest scripts look like tests but are not.  
- **Evidence:** No markers; `test_180day_backtest.py` / `test_30day_backtest.py` have no `def test_`; harness and MSPR sit beside fee math; collect of those two backtest files → 0 cases (only `test_abl004_*` collects among that trio).  
- **Impact:** Agents may try to “run all tests” and either skip research or invoke multi-hour scripts by habit.  
- **Action:** Rename backtest runners out of `test_*.py` (e.g. `scripts/run_180day_backtest.py`) or mark/exclude them. Add optional `pytest.mark.research` for MSPR/RTHI if CI appears.

### F-R6-009 — Gaps on soak observability modules

- **Severity:** P2  
- **Claim:** Not all soak observability modules have direct tests.  
- **Evidence:** No dedicated tests for `soak_bar_recorder.py`; `soak_prometheus.py` lacks direct unit file (partial exporter coverage only).  
- **Impact:** Metric emission / bar record regressions may show only in Grafana lag audits (cross-link R7/S2).  
- **Action:** Add thin unit tests for metric name stability and label keys (`arm`, `config_path`) if those modules change often.

### F-R6-010 — Sample unit tests pass on dirty tree (info)

- **Severity:** info  
- **Claim:** Bounded active samples are green right now; full-tree collect is not.  
- **Evidence:** 14+20+41+21+17 passed across listed samples; active collect 403 with `--ignore=tests/OLD`.  
- **Impact:** Local verification of recent harness/structure/RTHI/slot/funding work looks healthy.  
- **Action:** None for product. Use ignore-OLD command as the default verification recipe until `pytest.ini` lands.

### F-R6-011 — Verification culture is ops-first, unit-second

- **Severity:** info  
- **Claim:** AGENTS defines soak verification as process/economics/observability checks; unit tests are supporting measurement hygiene.  
- **Evidence:** AGENTS.md “Verification culture (audit-shaped)” table; no CI.  
- **Impact:** Correct for live soaks (do not unit-test paper money into existence). Incomplete for repo defrag if unit debt blocks safe refactors.  
- **Action:** Keep dual bar: (1) contract unit suite for shared economic code, (2) live audit checklist for soaks. State both in one short “How to verify” blurb when docs are next edited.

### F-R6-012 — Artifact pollution under tests/

- **Severity:** P2  
- **Claim:** Large non-source artifacts live under the test tree.  
- **Evidence:** `tests/logs` ~33M; many json/csv/parquet; `tests/__pycache__` present. Root `.gitignore` covers `logs/` and `*.pyc` but historical artifacts may still clutter workspace.  
- **Impact:** Slows search, confuses “test data” vs “golden fixtures.”  
- **Action:** Keep generated backtest dumps out of git; document fixture location if any must stay.

---

## Cross-links

| Agent | Why |
|-------|-----|
| **R2** | Dirty tree / tracked junk (`tests/OLD`, root test_*, untracked tests) |
| **R5** | Dual product paths (harness bridge vs engine) need matching dual test debt |
| **R7** | Ops scripts untested → monitoring/path failures found only live |
| **R1 / S1** | Economic path changes need contract tests + live equity_drift checks |
| **R8** | Research tests (MSPR, micro entry, RTHI) for closed/side programs |
| **CONS** | Rank CI + pytest.ini + RiskManager port as defrag slice candidates |

---

## Open questions

1. Should untracked structure_tp / RTHI / MSPR tests land on `champion/soak` or a research branch?  
2. Is intentional SOT `tests/` only, with `trading_bot/tests/` frozen for package-local history?  
3. Owner appetite for a minimal GitHub Actions (or local pre-commit) green bar?  
4. Which OLD suites must be revived vs archived permanently (risk_manager vs multi-month backtests)?

---

## Verdict summary

| Question | Answer |
|----------|--------|
| Overall | **fragmented** |
| Active unit sample | **PASS** (all bounded samples above) |
| Full bare `pytest` collect | **BROKEN** (6 errors) |
| Active scoped collect | **403 tests**, clean |
| CI trust | **None** — local only |
| Mid-flight? | **Yes** — 12 modified + 9 untracked tests with dirty product |
| First defrag slice (recommended) | (1) `pytest.ini` + remove discovery junk, (2) ignore/untrack OLD, (3) port RiskManager contracts, (4) optional CI |

**Do not treat sample green as proof that Champion soak economics are correct.** Unit tests support measurement hygiene; live status/ledger/exporter agreement remains the soak bar.
)
