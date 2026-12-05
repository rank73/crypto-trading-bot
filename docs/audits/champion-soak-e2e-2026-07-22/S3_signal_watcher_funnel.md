# S3 — Signal path, watcher, lookout, funnel

**As of:** 2026-07-22 ~20:32 UTC  
**Campaign:** `docs/audits/champion-soak-e2e-2026-07-22/`  
**Mode:** READ-ONLY  
**Repo:** `.`  
**Branch:** `champion/soak`  
**Seed:** `00_ORCHESTRATOR.md` (verify live; prior Jul 19/20 = re-check seeds only)

**Verdict:** **broken** (signal watcher process + Lookout multi-stream supervisor); **degraded** (funnel measurement honesty / unique-signal scarcity); **healthy-this-session** (unique → attempt → open conversion)

| Dimension | Verdict | One-line |
|-----------|---------|----------|
| **Signal watcher process** | **broken** | PID **340243 dead**; pidfile/meta stale; human log ends in `PermissionError` on `data-mount` |
| **Day-rollover logic (code)** | **fixed vs Jul 19** | Re-resolve + touch-empty + drain-on-roll work; death is **path/mount**, not infinite wait |
| **Silent entry death (session)** | **not active** | Session unique=1 → attempted=1 → opened=1 (100%); prior Jul 20 class not reproducing now |
| **Funnel metrics honesty** | **degraded** | Poll `stale_signal` still dominates totals; `rejection_rate_pct` uses economic split (better) but still absurd % on sparse uniques |
| **Lookout streams** | **broken / stale** | Index frozen `2026-07-22T20:10:59Z`; stream PIDs (incl. supervisor **14976**) not in `/proc`; `alive: true` lies |
| **Live signal production** | **sparse / real** | 1 unique post-filter long in ~25h session; book-cap + micro stack are real economic blocks |

---

## Live inventory (evidence)

### Watcher process

| Item | Value | Evidence |
|------|-------|----------|
| Pidfile | `logs/paper_status/champion_signal_watcher.pid` → **340243** | Present |
| Meta | `logs/paper_status/champion_signal_watcher.meta.json` | Present |
| Meta `pid` | **340243** | Matches pidfile |
| Meta `started_at` | `2026-07-21T19:17:08Z` | Co-start with Champion soak restart |
| Meta `watched_file` | `…/data-mount/…/paper_signals_20260722.jsonl` | Correct **date**, stale **mount label** |
| Meta `last_line_ts` | `2026-07-22T03:30:08.972898+00:00` | Matches today's only rich signal |
| Meta `updated_at` | `2026-07-22T03:30:09.472954+00:00` | No meta heartbeat since last emit |
| `/proc/340243` | **missing** | Process **dead** |
| Human log last good line | `2026-07-22 03:30:08 UTC \| LONG BTC/USDT @ 66,252.20 …` | Emitted successfully |
| Human log death | Rollover thrash `20260722 → 20260722` then `PermissionError: '<local-data-dir>'` | Path collapse kills mkdir in `_ensure_follow_signals_file` |
| Supervisor log last start | `2026-07-21T19:17:09Z` | No restart after crash |
| Champion main | PID **340152** alive; status `written_at` **fresh** (~20:31Z) | Engine not dependent on watcher |

**Reconstructed health script** (`scripts/champion_signal_watcher_health.py` — logic reviewed; process dead precludes live healthy=true):

| Check | Result |
|-------|--------|
| `pid_alive` | **false** → reason `pid_not_alive` |
| `watched_file_match` | **false** if resolved: meta under `data-mount`, expected under current `data-mount` root |
| `signals_recent` | **false** (last emit ~03:30Z, age ≫ 30m window) |
| `human_log_fresh` | check **skipped** when signals not recent |
| **Overall** | **`healthy: false`** |

### Daily / rich signal files

Arm dir: `logs/paper_rich/champion_bc72h_progress_dynamic/`

| File | Lines / notes |
|------|----------------|
| `paper_signals_20260719.jsonl` | 1 long @ 12:15 (matches open `:32`) |
| `paper_signals_20260720.jsonl` | **11** longs (morning cluster + evening) |
| `paper_signals_20260721.jsonl` | 1 long @ 17:30 (pre this soak restart 19:17) |
| `paper_signals_20260722.jsonl` | **1** long @ 03:30 → session open `:36` |
| Gaps | No `20260717` / `20260718` under arm (quiet / pre-fix days; engine does not create empty day files) |

### Session funnel (`champion_status.json` metrics, soak started `2026-07-21T19:17:07Z`)

| Stage | Value | Meaning |
|------:|------:|---------|
| `signals_batches` | **1932** | Polls with non-empty **raw** strategy list (pre-filter) |
| `signals_unique_15m` / `signals_in` | **1** | Unique post-filter fingerprints this session |
| `poll_to_unique_ratio` | **1932.0** | Expected under 60s re-poll + staleness |
| `entries_attempted` | **1** | Survivor reached harness attempt |
| `entries_opened` | **1** | **Opened** (`BTC/USDT:36`, entry bar `2026-07-22 03:15`, ledger open ~03:30) |
| `unique_to_entry_pct` | **100.0** | Code: `100 * opened / unique` (not attempted/unique) |
| `attempt_to_open_pct` | **100.0** | Honest open conversion this session |
| `rejections_total` | **988** | Mostly poll noise |
| `rejections_poll_noise` | **966** | `stale_signal` only (taxonomy split present) |
| `rejections_economic` | **22** | Real decision/book blocks |
| `rejection_rate_pct` | **2200.0** | `100 * economic / unique` = 22/1 — still not a “filter broken” score |
| `rejection_rate_all_pct` | **98800.0** | Full poll-noise inclusive |

**Rejection taxonomy (session):**

| Reason | Count | Class |
|--------|------:|-------|
| `stale_signal` | 966 | poll noise |
| `short_trading_disabled` | 9 | economic (spot shorts off) |
| `regime_max_open_bear_trend` | 8 | economic (book / regime cap) |
| `micro_stack_veto` | 5 | economic (1m stack veto) |
| `fill_no_next_bar` / rails skips | **0** | no silent-fill skips recorded this session |

**Honest funnel narrative (this session):**

```
15m Stochastic vote (bear_trend, selector stoch-only)
  → re-emitted ~every 60s while condition holds (batches++)
  → freshness ≤22.5m else stale_signal++ (every late poll)
  → emit-once silent re-drops
  → short ban / GRC / micro / regime max-open …
  → 1 unique survivor → 1 attempt → 1 open
  → subsequent uniques (if any) blocked by regime_max_open_bear_trend + micro_stack_veto
```

**Do not read** `rejections_total / signals_in` as conversion.  
**Do read** unique → attempted → opened.

Ops cumulative (`ledger/champion_ops_counters.json`): lifetime `signals_in=45`, `entries_attempted=45`, `entries_opened=31` (session slice `session_signals_in=1`).

### Lookout

| Item | Evidence | Verdict |
|------|----------|---------|
| Index | `logs/paper_status/lookout/index.json` `updated_at=2026-07-22T20:10:59Z` | **Frozen** (~20+ min; not advancing) |
| Supervisor pidfile | `lookout/supervisor.pid` → **14976** | `/proc/14976` **missing** |
| Stream PIDs (status/soak/errors/…) | e.g. 15026, 15036, 15040, 15046 | `/proc` **missing** |
| Index still claims | `"alive": true` on streams | **False positive** |
| `champion_signals` stream | external register pid **340243**, `updated_at` only start time | Dead with watcher; never heartbeats |
| Sources | All path strings still `data-mount` | Same udisks debt as soak PIDs |
| Contrast Jul 19 | Then index dead since Jul 14 | Briefly revived; **dead again** at audit |

Lookout is **not** a trustworthy live panel right now. Champion engine status/ledger remain authoritative.

### Micro / selector (context, not root of watcher death)

- Micro confirmation ON · `filter_at_close` · 1m · BTC counts pass=13 / reduce=10 / veto=0 (status snapshot).
- Selector: `bear_trend` · enabled `["Stochastic"]` · RSI weight 0 · cell `research_bt_promoted_v1.yaml`.
- Open book: **4** BTC longs (`:32`–`:36` ages), all `bear_trend` — explains `regime_max_open_bear_trend` rejections after first open.

---

## Re-verification of prior P0s

### Jul 19 P0 — day-rollover deadlock (F-S3-001)

| Aspect | Status |
|--------|--------|
| **Old failure mode** | Infinite wait on missing intermediate day file; meta stuck on past date |
| **Code now** | `_resolve_follow_signals_path` re-calls `_default_signals_path()` each poll; `_ensure_follow_signals_file` **touches empty** daily file; never hard-blocks forever (`watch_champion_human.py` ~297–334, ~424–443) |
| **Runtime evidence of fix** | Human log: `rolling …20260720 → …20260721` + `touched empty daily…`; same for `20260721 → 20260722`; then **emitted** 03:30 signal |
| **Current failure** | **Different P0:** process **crashes** when `ROOT`/`Path` still rooted under unmounted **`data-mount`** and rollover path ensure tries `mkdir` → `PermissionError` |
| **Verdict** | Jul 19 **wait-deadlock class fixed in code**; **observability still broken** via mount/path death |

### Jul 19 P0 — rollover seek-EOF / `--tail 0` miss (F-S3-002)

| Aspect | Status |
|--------|--------|
| **Code now** | On roll: `_drain_existing(current_path)` before seek-EOF follow attach |
| **Runtime evidence** | After midnight touch of empty `20260722`, first line was printed to human log and meta `last_line_ts` advanced |
| **Verdict** | **Mitigated / fixed** for this restart generation |

### Jul 20 P0 — silent entry death (4 filter survivors → 0 opens)

| Aspect | Status |
|--------|--------|
| **Prior claim** | Survivors attempted; harness fill/rails skip often without `record_rejection`; stale bridge OHLCV |
| **Code now** | `_ensure_harness_bridge` calls `update_market_df(df)`; entry path `_record_harness_entry_skip` maps `no_next_bar` → `fill_no_next_bar` (`execution.py` ~551–622, ~698–705) |
| **This session** | unique=1, attempted=1, opened=1; **no** fill-skip reasons in `rejection_reason_counts` |
| **Historical note** | Jul 20 rich file had 11 post-filter longs; later positions `:33`/`:34` opened evening Jul 20 — morning cluster may have been the silent gap |
| **Verdict** | **Not active on current session**; instrumentation present. Keep as **latent risk** until a multi-survivor session proves 0 silent gaps under book space |

---

## Findings

### F-S3-001 — Signal watcher process dead (udisks path crash)

- **Severity:** **P0**
- **Claim:** Champion signal watcher is **not running**. Pidfile/meta claim PID 340243; `/proc/340243` absent. Human log ends with traceback: follow path ensure under `<project-root>/...` → `PermissionError` (volume currently mounted as `data-mount` only).
- **Evidence:**
  - `logs/paper_status/champion_signal_watcher.pid` = 340243
  - `logs/paper_status/champion_signal_watcher.meta.json` (watched under `data-mount`, last_line 03:30Z)
  - `logs/paper_status/champion_signals_human.log` final: roll `20260722→20260722` + mkdir PermissionError on `data-mount`
  - `/proc/340243` does not exist; Champion `/proc/340152` does
  - `scripts/watch_champion_human.py`: `ROOT = Path(__file__).resolve().parents[1]` freezes mount label at start
- **Impact:** Human signal log, inconsistency stdin pipeline, and Lookout external “champion_signals” stream are **blind** for any future uniques until owner restart under current mount. Engine trading continues without watcher.
- **Recommended action:** (owner-ordered only) (1) restart watcher via `scripts/launch_champion_signal_watcher.sh` from **current** `<project-root>/...` path; (2) harden path root to realpath/env that survives udisks renames; (3) optionally wrap follow mkdir failures in retry/re-resolve instead of process death. **Do not** restart Champion soak solely for this.

### F-S3-002 — Lookout multi-stream supervisor dead; index lies “alive”

- **Severity:** **P0** (observability) / **P1** if treated only as nice-to-have
- **Claim:** Lookout streams and supervisor are not live processes. Index last write `20:10:59Z` with `alive: true` while `/proc` lacks supervisor **14976** and stream PIDs (15026/…). Sources still hard-coded under `data-mount`.
- **Evidence:**
  - `logs/paper_status/lookout/index.json` frozen timestamp
  - `lookout/supervisor.pid` → 14976 missing from `/proc`
  - Spot-check stream PIDs from index missing
  - `lookout/champion_signals.json` still points at dead watcher pid 340243, `updated_at` = start only
- **Impact:** Any Grafana/API panel fed by Lookout streams is **stale**; operators can believe multi-stream health when it is offline. Champion status JSON remains the SOT for economics.
- **Recommended action:** (owner-ordered) restart Lookout supervisor under current mount **or** decommission and document “status JSON + exporter only”; never trust index `alive` without PID probe.

### F-S3-003 — Jul 19 day-rollover wait-deadlock fixed; replaced by path-collapse death

- **Severity:** **info** (fix confirmed) + see F-S3-001 for residual P0
- **Claim:** Code path that infinite-slept on a missing past-date file is gone; quiet-day touch + re-resolve worked through 20→21→22. Failure mode shifted to crash when mount label disappears under open `ROOT`.
- **Evidence:** Human log touch/roll lines; source `_resolve_follow_signals_path` / `_ensure_follow_signals_file`; subsequent PermissionError crash.
- **Impact:** Prior RC-L1 “stuck waiting” playbook incomplete — need **path resilience** playbook.
- **Recommended action:** Keep re-resolve/touch; add non-fatal path remap (`data-mount`→`data-mount`) or absolute bind-mount stable path.

### F-S3-004 — Jul 20 silent entry death not active this session; code instrumented

- **Severity:** **info** (session) / residual **P1** until multi-signal proof
- **Claim:** Current session conversion is **1/1/1**. Harness now refreshes market df and records fill skips (`fill_no_next_bar`, rails, etc.). No silent gap visible in session rejection taxonomy.
- **Evidence:**
  - Status funnel unique=attempted=opened=1; open `:36` matches rich signal 03:30
  - `execution.py` `update_market_df` + `_record_harness_entry_skip`
  - Rejection counts contain micro/cap/short only — no fill_skip keys
- **Impact:** Jul 20 P0 should **not** be listed as live-broken without new evidence; still validate on next multi-survivor window with free slots.
- **Recommended action:** Dashboard alert: `entries_attempted > entries_opened` and missing skip reasons; unit/regression already partially present — keep.

### F-S3-005 — Unique 15m signal scarcity is real (not watcher invention)

- **Severity:** **P1** (sample rate / program measurement)
- **Claim:** Engine is looping (`iteration_count` ~81k, status fresh) but post-filter unique decisions remain **extremely sparse** (1 this ~25h session). Watcher death does not create the low unique count; rich jsonl only has one line today.
- **Evidence:** `signals_unique_15m=1`, `signals_batches=1932`, rich file single line; selector Stochastic-only under `bear_trend`.
- **Impact:** Economic sample growth slow; ops may blame tooling for strategy silence.
- **Recommended action:** Separate “watcher health” alerts from “unique rate” research metrics; do not restart soak to “get signals.”

### F-S3-006 — `stale_signal` inflation still dominates raw rejections; economic split partially shipped

- **Severity:** **P2** (measurement honesty — improved vs Jul 19/20)
- **Claim:** `stale_signal=966` is per-poll freshness re-drop accounting, not 966 unique opportunities. Metrics now expose `rejections_poll_noise` / `rejections_economic` and economic-only `rejection_rate_pct` (`soak_metrics.py`), which is better — but **2200%** economic rate on n_unique=1 still misleads dashboards that chart the %.
- **Evidence:** Status metrics block; `_POLL_NOISE_REJECTION_REASONS = {stale_signal, missing_timestamp}`.
- **Impact:** Grafana can still panic on rate %; operators should use absolute economic counts + funnel chain.
- **Recommended action:** S2 panels: primary = unique→attempt→open; demote % rates when unique < N; optional emit-once-before-freshness to count first stale once.

### F-S3-007 — Book / micro blocks are the real post-open choke (not silent fill)

- **Severity:** **info** / **P2** for labeling
- **Claim:** After `:36` opened, further actionable path hits `regime_max_open_bear_trend` (8) and `micro_stack_veto` (5). These **are** recorded rejections — funnel honesty holds here.
- **Evidence:** `rejection_reason_counts`; open_positions=4 all bear_trend.
- **Impact:** Correct behavior if max-open design intended; sample stays thin.
- **Recommended action:** Document regime max-open as intentional for this arm; S5 for whether stack ages are clean sample.

### F-S3-008 — `signals_unique_15m` remains post-filter; `unique_to_entry_pct` misnamed

- **Severity:** **P2**
- **Claim:** Unique counter still recorded **after** pre-exec filters (`record_signals_emitted` post-filter). `signal_funnel.unique_to_entry_pct` is `opened/unique`, not `attempted/unique`.
- **Evidence:** Prior D2 + current `soak_metrics.signal_funnel` lines 188–189; session values 100/100 coincide because attempted=opened.
- **Impact:** Understates raw opportunity; mislabels attempted conversion.
- **Recommended action:** Split raw vs actionable unique; rename pct fields.

### F-S3-009 — Inconsistency pipeline idle (expected with dead watcher + quiet regime)

- **Severity:** **info**
- **Claim:** `champion_inconsistencies.jsonl` last events still **2026-07-03** (bear_chop taxonomy). No new rows this session; inconsistency watcher is downstream of dead human signal pipe.
- **Evidence:** jsonl tail; lookout inconsistencies summary last_event Jul 3.
- **Impact:** No live inconsistency coverage for bear_trend stack (4 open).
- **Recommended action:** Fixed only after F-S3-001 restart; optional rules for bear_trend max-open stack.

---

## Causal chain (current)

```
udisks remount: data-mount → data-mount (same volume, new label)
        │
        ├─ long-lived PIDs keep ROOT/argv under data-mount
        │
        ├─ watch_champion_human follow loop tries path ensure/mkdir
        │     → PermissionError → process death (F-S3-001)
        │
        └─ Lookout streams/supervisor also dead; index frozen (F-S3-002)

Independent of watcher:
  Engine live → sparse unique stoch longs under bear_trend (F-S3-005)
  1 survivor this session → opened (silent-entry P0 not active) (F-S3-004)
  Further signals → cap + micro_stack (recorded) (F-S3-007)
  stale_signal poll noise still huge (F-S3-006)
```

**Conclusion:** Dual problem again — **(A) signal observability stack dead** (watcher + Lookout) due to **path/mount debt**, **(B) real unique scarcity + book/micro chokes**. Fix A restores eyes; does not invent trades. B is strategy/regime/design, not a watcher illusion.

---

## Open questions

1. Exact UTC time of watcher crash after 03:30 emit (human log has no timestamp on traceback) — correlate with remount event if S6 has dmesg/udisks history.
2. Did Lookout die in the same remount window as watcher (~post 20:10 index freeze), or earlier with silent pid recycling?
3. Will next free-slot multi-unique cluster still show 100% attempt→open under instrumented fill path?
4. Is watchdog/supervisor expected to auto-restart signal watcher? (No evidence of restart after crash; S6.)
5. Exporter `/api/lookout/watcher` — does it report unhealthy from meta when pid dead? (S2; not exercised this agent.)

---

## Cross-links

| Agent / doc | Topic |
|-------------|--------|
| **S0** | `00_ORCHESTRATOR.md` — seed said watcher “not visible in ps”; **confirmed dead** |
| **S1** | Champion process economics — engine independent of watcher; open `:36` from session signal |
| **S2** | Grafana/Lookout panels, watcher health metric, rejection_rate display |
| **S5** | Exit mix / contamination; open book ages vs signal dates |
| **S6** | udisks path debt, watchdog not restarting watcher, Lookout supervisor |
| **Jul 19 S3** | `docs/audits/champion-soak-e2e-2026-07-19/S3_signal_watcher_funnel.md` — wait-deadlock class |
| **Jul 20 D2** | `docs/audits/champion-deep-e2e-2026-07-20/D2_signals_filters_selector.md` — silent entry P0 |
| **Jul 20 CONS** | P0-1 silent entry — reclassified **not live** this session |
| **Code** | `scripts/watch_champion_human.py`, `scripts/champion_signal_watcher_health.py`, `scripts/launch_champion_signal_watcher.sh`, `trading_bot/soak_metrics.py`, `trading_bot/execution.py` |

---

## Ranked backlog (S3 scope)

| Sev | ID | Action (owner-ordered only) |
|-----|-----|------------------------------|
| **P0** | F-S3-001 | Restart signal watcher under current `data-mount` path; harden ROOT against udisks rename |
| **P0** | F-S3-002 | Restart or decommission Lookout; never trust frozen index `alive` |
| **P1** | F-S3-005 | Accept unique scarcity as real; measure edge only on clean windows with eyes restored |
| **P1** | F-S3-004 residual | Watch next multi-survivor free-slot session for silent attempt→open gaps |
| **P2** | F-S3-006/008 | Dashboard unique-centric funnel; rename/split unique metrics |
| **info** | F-S3-003 | Document RC-L1 wait fix as done; new failure = path collapse |

### Reproduce commands

```bash
ROOT=.
cd "$ROOT"
cat logs/paper_status/champion_signal_watcher.pid
test -d /proc/$(cat logs/paper_status/champion_signal_watcher.pid) && echo ALIVE || echo DEAD
cat logs/paper_status/champion_signal_watcher.meta.json
python scripts/champion_signal_watcher_health.py
tail -n 40 logs/paper_status/champion_signals_human.log
python3 -c "import json; m=json.load(open('logs/paper_status/champion_status.json')); print(json.dumps(m['metrics'], indent=2))"
ls -la logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_2026072{0,1,2}.jsonl
python3 -c "import json; i=json.load(open('logs/paper_status/lookout/index.json')); print(i['updated_at']); print({k:v.get('pid') for k,v in i['streams'].items()})"
# Lookout PIDs
for p in $(cat logs/paper_status/lookout/supervisor.pid); do test -d /proc/$p && echo supervisor ALIVE || echo supervisor DEAD; done
```

---

**S3 complete.**  
**Watcher verdict:** **broken** (process dead; path crash).  
**Funnel verdict:** **degraded measurement / sparse uniques**; **healthy conversion this session** (1→1→1); Jul 20 silent-entry **not active**.  
**Top findings:** F-S3-001 watcher dead · F-S3-002 Lookout dead · F-S3-005 unique scarcity real · F-S3-006 stale_signal noise · F-S3-004 silent-entry recheck pass.
