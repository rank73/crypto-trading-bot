# S3 — Signal path, watcher, lookout, funnel

**As of:** 2026-07-19T11:30:00Z (approx; status snapshot ~10:28Z, soak log through ~11:29Z)  
**Verdict:** **broken** (signal watcher + Lookout observability); **degraded** (Champion live signal production / unique-15m starvation)  
**Agent:** S3  
**Scope:** signal path, `watch_champion_human` / inconsistencies, funnel/rejections, micro confirmation, Lookout  
**Rules:** read-only; no soak restarts

---

## Executive verdict

| Layer | Verdict | One-line |
|-------|---------|----------|
| **Signal watcher** | **broken** | PID alive but stuck in day-rollover wait for missing `paper_signals_20260717.jsonl`; meta watches 20260716; expected 20260719 |
| **Live signal funnel (engine)** | **degraded** | Session `signals_unique_15m=3` since Jul 14 restart; last rich emit 2026-07-16T18:00; poll loop healthy with vote→0 |
| **Lookout streams** | **broken** | `index.json` frozen ~2026-07-14; nearly all `alive=false` |
| **Micro confirmation** | **healthy** (idle) | Enabled 1m; BTC pass/veto/reduce = 66/0/0; not the starvation cause |
| **Selector wiring** | **ops-noisy / design-ok** | `bear_trend` → Stochastic only; RSI still runs every loop and ERROR-spams min-size |

**Root cause split (do not conflate):**

1. **Watcher stall** = instrumentation bug (rollover wait + default `--tail 0` seek-to-end miss), **not** market silence.  
2. **Unique-signal starvation** = **real** engine/strategy sparsity under current `bear_trend` + Stochastic-only regime, with secondary **cap/guard** blocks when rares fire — **not** caused by the watcher.

---

## Snapshot tables

### Watcher process chain

| Component | Evidence | State |
|-----------|----------|-------|
| Pidfile | `logs/paper_status/champion_signal_watcher.pid` → **495566** | Present |
| Supervisor bash | `/proc/495566` Name=`bash`, wchan=`do_wait` | Alive (pipeline parent) |
| `watch_champion_human.py` | child **495569** python3, wchan=**`hrtimer_nanosleep`** | Alive, **sleeping in rollover wait** |
| tee | 495570, 495572 | Alive |
| `watch_champion_inconsistencies.py` | 495571 python3, wchan=`anon_pipe_read` | Alive, idle on empty pipe |
| Human log | `logs/paper_status/champion_signals_human.log` last content rolls to `…20260717` | Stale ~2.5d |
| Supervisor log | `logs/paper_status/watcher_supervisor.log` last start **2026-07-14T16:57:58Z** | No restart since soak start |
| Inconsistencies jsonl | last events **2026-07-03** | Frozen long before this session |

### Meta vs expected daily path

| Field | Value |
|-------|-------|
| Meta path | `logs/paper_status/champion_signal_watcher.meta.json` |
| `pid` | 495566 |
| `started_at` | 2026-07-14T16:57:58Z |
| `watched_file` | `…/champion_bc72h_progress_dynamic/paper_signals_20260716.jsonl` |
| `last_line_ts` | **2026-07-14T20:30:05.522202+00:00** (stale; missed later emits) |
| `updated_at` | 2026-07-16T18:00:11.937998+00:00 |
| Expected today (UTC) | `…/champion_bc72h_progress_dynamic/paper_signals_20260719.jsonl` |
| Health script logic | `watched_file_mismatch` → **healthy=false** |

Repro (do not treat as executed fix):

```bash
python scripts/champion_signal_watcher_health.py
# expect: healthy=false, reasons include watched_file_mismatch meta=…20260716 expected=…20260719
```

### paper_rich daily inventory (`champion_bc72h_progress_dynamic`)

| Date (UTC) | File exists? | Notes |
|------------|--------------|-------|
| 2026-07-07 … 2026-07-13 | yes | Historical arm files |
| 2026-07-14 | yes | 1 signal @ 20:30Z (in human log) |
| 2026-07-15 | yes | 1 signal @ 01:15Z (**not** in human log) |
| 2026-07-16 | yes | 1 signal @ 18:00Z (**not** in human log; meta `updated_at` aligns) |
| 2026-07-17 | **no** | Watcher blocked waiting for this name |
| 2026-07-18 | **no** | Never created (no emit) |
| 2026-07-19 | **no** | Expected today; never created (no emit) |

Contrast: `logs/paper_rich/sacred/` has continuous daily files through **20260719** — path/logging works when signals exist.

Rich observability only creates the daily file when `log_rich_paper_signals` receives a non-empty signal list (`trading_bot/observability.py`: `if not signals: return`). Quiet days → no empty placeholder file → watcher wait never ends.

### Engine funnel (`champion_status.json` @ written_at 2026-07-19T10:28:49Z)

| Metric | Value |
|--------|------:|
| Session `signals_batches` / poll batches | 2823 |
| `signals_in` / `signals_unique_15m` | **3** |
| `poll_to_unique_ratio` | **941.0** |
| `entries_attempted` | 3 |
| `entries_opened` | **1** |
| `unique_to_entry_pct` | 33.33 |
| `rejections_total` | 1806 |
| `rejection_rate_pct` (vs unique) | 60200.0 (inflated by poll-level drops) |

**Rejection reason counts:**

| Reason | Count | Interpretation |
|--------|------:|----------------|
| `stale_signal` | **1742** | Live filter drops bars older than ~1.5×15m on re-poll (`live_signal_filters.py`) — **not** 1742 unique opportunities |
| `regime_max_open_bear_trend` | 30 | Cap while book already long in bear_trend |
| `short_trading_disabled` | 27 | Shorts rejected by design |
| `ensemble_vote_partial_bear_chop` | 4 | Partial ensemble vote (earlier/other regime moments) |
| `global_same_side_symbol_cap` | 2 | Same-side BTC stack cap |
| `extension_guard` | 1 | Extension guard |

Ops counters (cumulative/session hybrid): `session_signals_in=3`, `session_signals_batches=2823`, `last_round_trip_at=2026-07-16T18:00:12Z` (`slot_release`).

### Unique signals this session (rich files since soak 2026-07-14T16:57:57Z)

| event_time (UTC) | side | conf | regime | human log? |
|------------------|------|-----:|--------|------------|
| 2026-07-14T20:30:05 | long | 0.950 | bear_trend | yes |
| 2026-07-15T01:15:31 | long | 0.727 | bear_trend | **no** (watcher miss) |
| 2026-07-16T18:00:11 | long | 0.554 | bear_trend | **no** (watcher miss) |

Matches open book: positions entered 2026-07-13 (pre-session), 2026-07-15 01:15, 2026-07-16 18:00.

### Selector + micro + RSI noise

| Item | Live value |
|------|------------|
| `selector_last_regime` | `bear_trend` |
| `selector_enabled_strategies` | `["Stochastic"]` |
| `selector_active_weights` | Stochastic 1.0, RSI **0.0** |
| `selector_last_config` | `experiments/configs/research/research_bt_promoted_v1.yaml` |
| Soak log every ~10s | `[SelectorWiring] live apply … enabled=['Stochastic']` then `Aggregated signals after voting: 0` |
| RSI | Still **Running RSI…** every loop → `ERROR - Error in RSI: Size 0.00098… below minimum 0.001` |
| Micro confirmation | enabled, mode `filter_at_close`, 1m; BTC last_verdict `pass` / `micro_confirmed`; counts pass=66 veto=0 reduce=0 |

### Lookout

| Item | Evidence |
|------|----------|
| Index | `logs/paper_status/lookout/index.json` `updated_at=2026-07-14T16:57:58Z` |
| Streams | Nearly all `alive=false` (status/errors/soak/watchdog/ledger/positions); summaries frozen mid-Jul |
| `champion_signals` | mode `external`, pid 495566, `alive=true` but summary is only “registered / externally managed” — no live freshness |
| API | Exporter PID **480605** alive (`/proc/480605`); route `/api/lookout/watcher` defined in `champion_prometheus_exporter.py` via `build_watcher_status_rows` → would report unhealthy from meta. Direct curl from this agent failed (HTTPS upgrade / local fetch limits); logic is source-readable. |

---

## Findings

### F-S3-001 — Signal watcher stuck on day-rollover wait (missing daily file)
- **Severity:** **P0**
- **Claim:** Watcher process is alive but **not following today’s signals path**. After UTC midnight 2026-07-17 it printed rollover to `paper_signals_20260717.jsonl` and entered `while not expected.exists(): sleep(1.0)` without re-resolving the calendar day. File never created (no engine emits) → permanent nanosleep; meta still points at **20260716**; expected today **20260719**.
- **Evidence:**
  - Human log final lines: `INFO: signal watch rolling …20260716 → …20260717`
  - `/proc/495569` wchan=`hrtimer_nanosleep` (`watch_champion_human.py` child)
  - Code: `scripts/watch_champion_human.py` follow loop ~371–391
  - Meta: `champion_signal_watcher.meta.json` watched `…20260716.jsonl`
  - Dir listing: no `paper_signals_2026071{7,8,9}.jsonl` under arm dir
  - Prior RCA pattern: `logs/paper_status/audit/rc-l1-signal-watcher-rca.md` (midnight stall class)
- **Impact:** Human log / inconsistency pipeline / Lookout signal freshness **blind** for multi-day quiet periods; health check correctly `healthy=false`; operators may misread “PID alive” as “watching live.”
- **Recommended action:** (owner-ordered only) (1) fix follow wait to re-call `_default_signals_path()` each sleep and never hard-block on a past date; (2) optionally touch/create empty daily file or watch directory; (3) restart watcher after fix. **Do not** restart soak for this.

### F-S3-002 — Rollover open seeks EOF with `--tail 0` → silent miss of first (only) daily signal
- **Severity:** **P0** (observability integrity)
- **Claim:** Launcher runs `watch_champion_human.py signals --follow --since soak` with **default `--tail 0`**. On rollover, after waiting for file create, code seeks to end and only re-emits if `tail` truthy → **misses the line that created the file**. Jul 15 and Jul 16 unique signals exist in paper_rich but never appear in human log; `last_line_ts` stuck at Jul 14.
- **Evidence:**
  - `launch_champion_signal_watcher.sh` line 40: no `--tail`
  - `watch_champion_human.py` default `tail=0`; rollover branch `if tail:` skip
  - paper_rich 20260715/16 one-liners vs human log only Jul 14 + roll messages
  - Meta `last_line_ts` Jul 14 while `updated_at` Jul 16 18:00 (meta write on open after wait, without emit)
- **Impact:** Even when rare signals fire, human/inconsistency stream can stay silent; Grafana/Lookout “last signal” lies; RC-L1 “fixed” only partially.
- **Recommended action:** On rollover after create, always replay new file from start (or force `tail>=1` / seek 0 if size was 0 before wait); unit-test quiet-day + first-signal-after-midnight.

### F-S3-003 — Unique 15m signal starvation is real (not a watcher illusion)
- **Severity:** **P1** (program measurement / economic sample rate)
- **Claim:** Champion engine is looping and selector-wiring correctly, but **bar-level unique decisions are extremely sparse**: 3 uniques / ~4.7d session; last emit 2026-07-16T18:00; continuous `Aggregated signals after voting: 0`. This is **strategy/regime/filter reality**, independent of watcher.
- **Evidence:**
  - `champion_status.json` metrics: unique=3, batches=2823, funnel ratio 941
  - Soak log live: Stochastic run + vote 0; occasional `Raw: 8 | After filters: 0`
  - paper_rich arm files stop at 20260716
  - Open book still 3 longs; no new entry since Jul 16
- **Impact:** Soak economics stall (no new round-trips); sample hygiene for edge claims already weak — starvation extends dead window; Grafana unique-signal panels correctly near-zero.
- **Recommended action:** Treat as **descriptive health**, not strategy redesign. Document clean “no unique since Jul 16” window; if owner wants throughput diagnosis later, separate charter (stoch trigger rate under live closed-bar + conf knob vs offline). **Not** a P0 integrity lie.

### F-S3-004 — `stale_signal` flood is poll accounting, not 1742 unique failures
- **Severity:** **P2** (dashboard honesty / alert noise)
- **Claim:** 1742 `stale_signal` rejections dominate `rejections_total` because live filters count every poll drop of aged bar re-emissions; authoritative opportunity rate is `signals_unique_15m`, not rejections_total.
- **Evidence:**
  - `rejection_reason_counts.stale_signal=1742` vs unique=3
  - `trading_bot/live_signal_filters.py` age > 1.5× bar minutes → `stale_signal`
  - `soak_metrics.signal_funnel()` documents poll overcount vs unique
  - `rejection_rate_pct=60200` uses unique denominator → absurd rate
- **Impact:** Naive Grafana panels / alerts on rejection volume look catastrophic; can hide the 30× `regime_max_open_bear_trend` / cap story.
- **Recommended action:** S2: prefer unique + per-reason rates; suppress or rate-limit stale_signal in “alert” severity; keep raw count for debug only.

### F-S3-005 — When uniques do fire, book/guards often block entry
- **Severity:** **P2**
- **Claim:** Of 3 session uniques, only 1 entry opened; rejections include `regime_max_open_bear_trend` (30), `global_same_side_symbol_cap` (2), `extension_guard` (1). Stack of 3 BTC longs + bear_trend regime caps throttle further entries.
- **Evidence:** status rejection_reason_counts + open_positions_detail ages ~64–151h + entries_opened=1.
- **Impact:** Even if Stochastic fires more often, concurrent caps may keep economic sample thin — capacity/stack interaction (cross-link S1/S5).
- **Recommended action:** Document as expected risk posture unless owner re-opens capacity charter; do not loosen caps during audit.

### F-S3-006 — RSI min-size ERROR spam while selector disables RSI
- **Severity:** **P2** (log hygiene / error-channel drowning)
- **Claim:** Every ~10s loop runs RSI, raises `Size 0.00098… below minimum 0.001`, duplicates to `champion_errors.jsonl` / soak log, despite `enabled=['Stochastic']` and RSI weight 0.0. Does **not** explain vote=0 for Stochastic.
- **Evidence:** soak log tail 2026-07-19 ~11:28–11:29; status selector weights; seed 81k+ errors volume.
- **Impact:** Real incidents buried; Lookout/error sweep noise; false sense of strategy failure.
- **Recommended action:** Skip disabled strategies in live apply, or demote min-size to debug, or floor size silently when weight=0. Owner fix; not soak restart.

### F-S3-007 — Lookout stream index dead / stale
- **Severity:** **P1** (ops observability)
- **Claim:** Lookout multi-stream supervisor is not providing live summaries; index last updated at watcher start Jul 14; all non-external streams `alive=false` with mid-July summaries.
- **Evidence:** `logs/paper_status/lookout/index.json`; per-stream state files; champion_signals only “registered”.
- **Impact:** Grafana Lookout panels (streams, inconsistencies, soak tails) are **stale theater**; only exporter re-read of status/meta/jsonl may still work if dashboard queries those APIs.
- **Recommended action:** Inventory Lookout supervisor process (S6); restart Lookout **only** if owner orders (not Champion main). Cross-link S2 for panel truth.

### F-S3-008 — Inconsistency watcher idle since early July content
- **Severity:** **P2**
- **Claim:** Pipeline process alive but no new inconsistency events after watcher misses signals and quiet regime; last `champion_inconsistencies.jsonl` events 2026-07-03 (bear_chop stack/vote taxonomy).
- **Evidence:** jsonl tail; inconsistency process on empty pipe; human log no Jul 15/16 signals to classify.
- **Impact:** No live bear_trend stack / vote-leg telemetry for current 3-long book.
- **Recommended action:** Fixed by F-S3-001/002 repair; optional rules for bear_trend stack.

### F-S3-009 — Micro confirmation path OK; not starvation root
- **Severity:** **info**
- **Claim:** 1m micro confirmation is enabled and recording passes; zero vetos on BTC this session snapshot. Does not suppress unique_15m to near-zero (uniques already rare before micro).
- **Evidence:** `champion_status.json` → `micro_confirmation`.
- **Impact:** None adverse for this audit.
- **Recommended action:** None; keep dual-timescale design as spine requires.

---

## Starvation decision tree (task 7)

```
Unique signals stalled since 2026-07-16?
├─ Watcher broken? YES for human/Lookout visibility
│   └─ but engine paper_rich also has no files after Jul 16
│       → watcher is NOT inventing the stall
├─ Instrumentation of unique counter wrong?
│   └─ NO: unique=3 matches three paper_rich lines + status entries
├─ Filter starvation dominant?
│   ├─ stale_signal: poll re-drops (secondary accounting)
│   ├─ caps/guards: bind when signals exist (secondary)
│   └─ primary: Aggregated vote 0 most polls under Stochastic-only bear_trend
└─ Market / strategy silence (for this vessel)? YES — primary
```

**Conclusion:** dual problem — **(A) watcher observability broken** + **(B) real unique-signal scarcity**. Fix A does not create trades; B is not proven by A.

---

## Health-script expected JSON (reconstructed)

From `scripts/champion_signal_watcher_health.py` + live files/procs:

```json
{
  "healthy": false,
  "checks": {
    "pid": 495566,
    "pid_alive": true,
    "watched_file_match": false,
    "expected_watched_file": ".../paper_signals_20260719.jsonl",
    "meta.watched_file": ".../paper_signals_20260716.jsonl",
    "signals_recent": false,
    "human_log_fresh": null,
    "human_log_check_skipped": true
  },
  "reasons": [
    "watched_file_mismatch: meta=paper_signals_20260716.jsonl expected=paper_signals_20260719.jsonl"
  ]
}
```

Note: human_log freshness check is **skipped** when `signals_recent` is false — so health can greenwash human-log staleness once date mismatch is fixed if expected file still missing. Secondary gap for S2/S6.

---

## Open questions

1. Should quiet days create a **zero-byte daily sentinel** so rollover never blocks?  
2. Is RSI-still-running intentional for diagnostics, or leftover ensemble inventory under Stochastic-only selector?  
3. Exporter `/api/lookout/*` live payload not HTTP-fetched here — S2 should scrape `:9101` and confirm panel wiring.  
4. Are any of the 3 uniques pure re-fires of unfinished 15m bars vs closed-bar honest emits? (path honesty; low urgency if sample remains n=3)

---

## Cross-links

| ID | Domain |
|----|--------|
| **S1** | Economic stall / open book / no round-trip since Jul 16 |
| **S2** | Grafana watcher health + funnel panels; stale_signal noise; Lookout API |
| **S5** | Sample windows: last clean unique window ends 2026-07-16; trail/purge still dominate exit mix historically |
| **S6** | Lookout supervisor death; watcher restart procedure; error volume from RSI spam |
| **RC-L1** | `logs/paper_status/audit/rc-l1-signal-watcher-rca.md` — partial fix incomplete |

---

## Ranked backlog (S3-owned)

| Pri | ID | Action (owner order required to execute) |
|-----|-----|------------------------------------------|
| P0 | F-S3-001 | Fix follow wait: re-resolve daily path each sleep; no hard block on past date |
| P0 | F-S3-002 | After rollover create, read new content (not seek-end + tail=0) |
| P1 | F-S3-003 | Accept unique starvation as real; measure post-fix only after next uniques |
| P1 | F-S3-007 | Revive or decommission Lookout streams; don’t trust index.json |
| P2 | F-S3-004 | Dashboard: unique-centric funnel; demote stale_signal volume alerts |
| P2 | F-S3-006 | Stop RSI min-size ERROR spam when RSI weight=0 / disabled |
| P2 | F-S3-005/008 | Cap/stack documentation; inconsistency rules for current regime |

---

## Reproduction commands (audit)

```bash
# Watcher health
python scripts/champion_signal_watcher_health.py

# Meta + expected
cat logs/paper_status/champion_signal_watcher.meta.json
python3 -c "from pathlib import Path; from trading_bot.champion_signals_paths import expected_signals_path; print(expected_signals_path(Path('.').resolve()))"

# Arm daily files
ls -la logs/paper_rich/champion_bc72h_progress_dynamic/

# Funnel slice
python3 -c "import json; d=json.load(open('logs/paper_status/champion_status.json')); print(json.dumps(d['metrics'], indent=2))"

# Live vote noise / RSI
tail -n 40 logs/paper_status/champion_soak.log

# Process chain
# pidfile 495566 → children python watch_champion_human (nanosleep) + inconsistencies (pipe_read)

# Lookout API (local)
curl -s http://127.0.0.1:9101/api/lookout/watcher | python3 -m json.tool
curl -s http://127.0.0.1:9101/api/lookout/streams | python3 -m json.tool | head
```

---

**S3 complete.** Verdict: **broken watcher/Lookout** + **degraded real unique-signal rate**; starvation primary cause is **live Stochastic-only silence under bear_trend**, not instrumentation inventing a zero count.
