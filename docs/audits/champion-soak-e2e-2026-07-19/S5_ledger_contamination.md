# S5 — Ledger, Exit Mix, Contamination, Clean Sample Windows

**As of:** 2026-07-19T10:28:49Z (status `written_at`; ledger `updated_at` matches)  
**Agent:** S5  
**Verdict:** **degraded** for economic-sample validity — accounting reconciles, but closed sample is **ops/contamination-dominated**; **no edge-valid clean window** yet  
**Scope:** Champion ledger only (Sacred = comparator contrast). Read-only.

---

## Executive summary

| Item | Value |
|------|------:|
| Closed trades (ledger rows) | **32** |
| Realized PnL (Σ ledger = status) | **+$29.0182** |
| `exit_mix_canonical_share` | **0.0938** (3/32) |
| Canonical exits (SL+TP+max_hold) | **3 TP only** · SL **0** · max_hold **0** |
| Contaminated / non-canonical | trail **14** · purge **8** · manual **3** · slot_release **4** |
| Session closes (since 2026-07-14T16:57Z) | **2** (both `slot_release`) |
| Last close | **2026-07-16T18:00:12Z** `slot_release` |
| Open book | **3** longs (`:28`, `:30`, `:31`) — matches status |
| Equity / ledger drift | **$0.00** |

**Bottom line:** All-time +$29 realized is **not usable for edge claims**. ~91% of closes are trail / purge / manual / slot-release. Post-session sample has **zero** SL/TP/max_hold closes. Treat the ledger as an **ops + measurement integrity** artifact until a post-fix window accumulates n≥30 canonical (or at least non-contaminated) closes.

---

## 1. Exit-reason histogram (Champion closed ledger)

**Source:** `./logs/paper_status/ledger/champion_closed_trades.jsonl`  
**Status mirror:** `logs/paper_status/champion_status.json` → `exit_reason_counts`, `exit_mix_canonical_share`

| exit_reason | n | share | Σ pnl (field `pnl`) | Role |
|-------------|--:|------:|--------------------:|------|
| `trailing_stop` | 14 | 43.8% | **−$7.73** | **Contamination** (config trail OFF) |
| `stale_restored_purge` | 8 | 25.0% | **+$6.86** | **Ops / restart** contamination |
| `slot_release` | 4 | 12.5% | **+$3.54** | Policy rotation (not SL/TP thesis) |
| `take_profit` | 3 | 9.4% | **+$26.22** | **Canonical** |
| `manual_close` | 3 | 9.4% | **+$0.13** | **Operator** contamination |
| `stop_loss` | 0 | 0% | — | Canonical (missing) |
| `max_hold` | 0 | 0% | — | Canonical (missing) |
| **Total** | **32** | 100% | **+$29.02** | matches status / summary |

**Canonical definition (status metric):**  
`exit_mix_canonical_share = (stop_loss + take_profit + max_hold) / total`  
→ `(0 + 3 + 0) / 32 = 0.09375` ≈ **0.0938** (status agrees).

### 1.1 Regime breakdown (closed rows)

| regime | n | Σ pnl | wins (pnl>0) |
|--------|--:|------:|-------------:|
| `bear_trend` | 26 | +$25.42 | 10 |
| `bear_chop` | 2 | +$6.45 | 2 |
| `unknown` | 4 | −$2.85 | 1 |

Status `regime_pnl` matches these aggregates. Dominance of `bear_trend` is descriptive, not a regime-transfer proof.

### 1.2 Timeline of closes (chronological clusters)

| Window (UTC) | Events | Notes |
|--------------|--------|-------|
| **2026-07-07 16:39–19:18** | 2 purge + 5 trail | Jul + first trail burst; ghost re-close of `:3`/`:4` |
| **2026-07-08 02:30–09:35** | 8 trail | Micro-hold trail incident (hold often &lt;0.25h) |
| **2026-07-09 03:15–19:11** | 2 slot + 1 purge | Post-first-trail-fix ops; legacy `:4` purge |
| **2026-07-10 08:24–09:31** | **3 TP** | Only canonical cluster all-time |
| **2026-07-11 16:58–17:12** | 1 purge + 3 manual | Operator intervention batch |
| **2026-07-12 19:11** | 1 purge | Restart-age purge `:22` |
| **2026-07-13 03:07** | **1 trail `:26`** | **Post-“trail-off” regression** (−$2.68) |
| **2026-07-14 12:59** | 3 purge | Restart purge `:23`–`:25` |
| **2026-07-15 01:15** | 1 slot (`:29`) | **Session** close #1 |
| **2026-07-16 18:00** | 1 slot (`:27`) | **Session** close #2; **last_round_trip_at** |
| **2026-07-16 → audit** | **0 closes** | ~2.7d economic stall on closed book |

---

## 2. Contamination taxonomy

### 2.1 `trailing_stop` (14) — should not happen under trail-off

**Config SOT:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` → `trailing_stop.enabled: false`.

| Cohort | n | closed_at range | Σ pnl | Classification |
|--------|--:|-----------------|------:|----------------|
| Jul 7–8 incident | 13 | 2026-07-07T16:42 → 2026-07-08T09:35 | −$5.05 | Known E-P0 (decimal-as-% / restore trail) — historical |
| **Jul 13 regression** | **1** | **2026-07-13T03:07:15Z** `:26` | **−$2.68** | **Config-violating trail while yaml trail OFF** |

**Claim F-S5-001:** One new `trailing_stop` after the Jul 8 “post-fix quiet” period proves historical trail-off was incomplete (restore / `trailing_params_from_trade` default path — Wave1 PR1 target).  
**Severity:** P0 (historical regression evidence; **no new trail closes after session restart 2026-07-14**).  
**Evidence:** closed row `_seq` 27, `position_id=BTC/USDT:26`, `exit_reason=trailing_stop`, `closed_at=2026-07-13T03:07:15.801322+00:00`. Wave1 notes (`docs/audits/full-multi-agent-2026-07/04_WAVE1_IMPLEMENTATION_INSTRUCTIONS.md`) already flagged trail on 2026-07-13.  
**Impact:** That single close is a hard measurement integrity failure for any “trail-off soak” narrative covering pre-2026-07-14.  
**Recommended action:** Sentinel only going forward: zero `trailing_stop` with `closed_at >= session_started_at` (2026-07-14T16:57). Do not rewrite ledger. Owner-only if code trail default re-audit needed (S1/S6).

**Post-session trail check (PASS):** Session opens `:29`, `:30`, `:31` carry `trailing_params.enabled: false` in open ledger. No post-session trail closes.

### 2.2 `stale_restored_purge` (8) — restart / age ops

| closed_at (UTC) | ids | Σ pnl |
|-----------------|-----|------:|
| 2026-07-07 16:39 | `:1`, `:2` | +$6.45 |
| 2026-07-09 19:11 | `:4` | −$3.29 |
| 2026-07-11 16:58 | `:18` | +$4.01 |
| 2026-07-12 19:11 | `:22` | +$0.41 |
| 2026-07-14 12:59 | `:23`, `:24`, `:25` | −$0.72 |

**Severity:** P2 / expected ops noise when max-age purge fires — **must exclude from edge**.  
**Note:** Open-event log also records early `replay_contamination_cleanup` closes (2026-07-06) that **never entered** `champion_closed_trades.jsonl` — good filter; bak path `champion_trade_notify.jsonl.bak_replay_contamination_20260713T091351Z` is archival only.

### 2.3 `manual_close` (3) — operator

| id | closed_at | pnl |
|----|-----------|----:|
| `:19` | 2026-07-11T17:12:49Z | −$0.32 |
| `:20` | 2026-07-11T17:12:50Z | −$0.03 |
| `:21` | 2026-07-11T17:12:51Z | +$0.48 |

Simultaneous triple close → intentional operator action, not strategy exit mix.

### 2.4 `slot_release` (4) — policy, non-canonical

| id | closed_at | pnl | Session? |
|----|-----------|----:|----------|
| `:16` | 2026-07-09T03:15 | +$0.50 | no |
| `:3` | 2026-07-09T09:30 | +$1.28 | no |
| `:29` | 2026-07-15T01:15 | +$0.94 | **yes** |
| `:27` | 2026-07-16T18:00 | +$0.82 | **yes** |

Slot release is an intentional capacity policy. Count it for **ops health**, not SL/TP/max_hold economic thesis.

### 2.5 Canonical SL/TP/max_hold

Only **3× take_profit** (all 2026-07-10, all ~+4% return, all `bear_trend`):

| id | entry | closed_at | pnl | hold_h |
|----|-------|-----------|----:|-------:|
| `:17` | 2026-07-09 03:15 | 2026-07-10T08:24 | +$8.37 | 29.2 |
| `:15` | 2026-07-08 13:30 | 2026-07-10T09:21 | +$8.81 | 43.9 |
| `:14` | 2026-07-08 13:15 | 2026-07-10T09:31 | +$9.03 | 44.3 |

**No stop_loss and no max_hold in the entire Champion closed sample.** That is a structural gap vs H1-style exit mix (historical diagnostic ~51% SL / 30% TP / 19% max_hold).

---

## 3. Is all-time PnL usable for edge claims?

| Filter | n | Σ pnl | Edge-usable? |
|--------|--:|------:|--------------|
| All-time raw | 32 | +$29.02 | **No** — contamination share 78%+ |
| Canonical only (TP) | 3 | +$26.22 | **No** — n=3, survivor bias, co-book contaminated |
| Non-trail | 18 | +$36.74 | **No** — purge/manual/slot remain |
| Post last trail (`closed_at > 2026-07-13T03:07`) | 5 | +$1.04 | **No** — 3 purge + 2 slot; 0 canonical |
| Post session (`>= 2026-07-14T16:57`) | 2 | +$1.76 | **No** — slot only; **ops window** |

**Claim F-S5-002:** All-time realized +$29 is an **accounting truth** (reconciles) but **not an economic edge signal**.  
**Severity:** P1 (interpretation / promotion risk).  
**Evidence:** `exit_mix_canonical_share=0.0938`; trail+purge+manual = 25/32 = 78.1%.  
**Impact:** Any Grafana or narrative that treats Champion soak PnL as strategy validation is false.  
**Recommended action:** Label dashboards/reports: “ops + integrity sample”; gate edge claims on post-T0 canonical (or non-contaminated) n and mix.

---

## 4. Open positions vs status open book

### 4.1 Status open book (3)

From `champion_status.json` `open_positions_detail` (as of audit snapshot):

| position_id | side | entry_ts | regime | age_h | SL / TP present |
|-------------|------|----------|--------|------:|-----------------|
| `BTC/USDT:28` | long | 2026-07-13 03:15 | low_vol_ranging | ~151 | yes (post bc4 restrike) |
| `BTC/USDT:30` | long | 2026-07-15 01:15 | bear_trend | ~105 | yes; trail freeze on open |
| `BTC/USDT:31` | long | 2026-07-16 18:00 | bear_trend | ~64 | yes; trail freeze on open |

### 4.2 Open event-log reconstruction

`champion_open_positions.jsonl` is **append-only** (not a live set). Net open IDs after last events:

- `:28` open + amend `exit_strategy_bc4_restrike` (2026-07-14T16:57) — still open  
- `:29` open → close slot_release  
- `:30` open — still open  
- `:27` close slot_release  
- `:31` open — still open  

**Result: {`:28`, `:30`, `:31`} ≡ status** — **PASS**.

### 4.3 Persistence file note

`data/persistence/champion_positions.json` shows `"positions": {}` at audit time. Under harness path this file may not be the live book; **do not treat empty persistence as flat book**. Live SOT for open book = status + open event-log reconstruction (+ harness internal). Cross-link **S1**.

**Claim F-S5-003:** Open book consistency status ↔ open jsonl **OK**; empty `champion_positions.json` is a secondary identity hazard if anyone scrapes persistence as truth.  
**Severity:** P2  
**Evidence:** paths above; status `open_positions: 3`.  
**Impact:** Mis-scrape → false “flat” ops alerts.  
**Recommended action:** Document harness book source; never use empty persistence alone.

---

## 5. Dedup keys, ops counters, last_round_trip

### 5.1 Dedup keys

**File:** `logs/paper_status/ledger/champion_dedup_keys.json`  
- Array length aligns with closed-row `_dedup_key` set (~32 trade keys + a few ghost/legacy keys).  
- Ghost keys present: `BTC/USDT:3|None|None`, `BTC/USDT:4|None|None`, symbol-only `BTC/USDT|long|…` — consistent with restore/close rows that lacked entry timestamps.  
- Duplicate **position_id** history (e.g. `:3` closed 3×, `:4` multi-cycle) inflates trade count relative to unique economic legs — known L-P1 from Jul 9 diagnostic; still true.

**Severity:** P2 (sample hygiene / count inflation).  
**Impact:** n=32 overstates unique strategy round-trips.

### 5.2 Ops counters

**File:** `logs/paper_status/ledger/champion_ops_counters.json` (mirrored under status `ops_counters`)

| Field | Value | Check |
|-------|------:|-------|
| `session_closed_trades` | 2 | = post-session closes ✓ |
| `session_round_trips` / `_trading` | 2 | ✓ |
| `session_realized_pnl` (summary) | 1.7587 | = 0.9392+0.8195 ✓ |
| `last_exit_reason` | `slot_release` | ✓ |
| `last_exit_at` / `last_round_trip_at` | **2026-07-16T18:00:12.223655+00:00** | ✓ matches last closed row |
| `last_round_trip_reason` | `slot_release` | ✓ |
| Cumulative `entries_opened` | 27 | vs 32 closes: multi-close / restore accounting |
| Cumulative `exits_triggered` | 21 | &lt; closed_trades 32 (counter undercount vs ledger rows) |
| Cumulative `connector_errors` | 49 | ops noise (S6) |
| Cumulative `loop_errors` | 8 | ops noise (S6) |

**Claim F-S5-004:** Session counters and `last_round_trip_*` are **coherent** with ledger (improvement vs Jul 9 L-P1 “session_closed=0” bug). Cumulative `exits_triggered` still under-counts ledger closes.  
**Severity:** info / P2  
**Evidence:** ops_counters + closed jsonl last row `_seq` 32.  
**Impact:** Prefer ledger jsonl for exit mix; treat cumulative exit counters as approximate.

### 5.3 Ledger summary

`champion_ledger_summary.json`: `closed_trades=32`, `realized_pnl=29.0182`, `session_closed_trades=2`, `session_realized_pnl=1.7587`, `open_positions=3` — **full agreement** with status (`ledger_status_drift_usd=0`, `equity_drift_usd=0`).

---

## 6. Proposed clean windows

| Candidate window | Closes | Canonical | Contam | Verdict |
|------------------|-------:|----------:|--------|---------|
| A. All-time | 32 | 3 | heavy | **Ops-only; not edge-valid** |
| B. Post Jul-8 first trail quiet (after 09:35) through Jul-12 | many | 3 TP | purge/manual/slot + later trail | **Not clean** |
| C. Post Jul-13 trail regression (`> 2026-07-13T03:07`) | 5 | 0 | purge + slot | **Ops-only** |
| D. **Post session restart T0 = 2026-07-14T16:57:57Z** | 2 | 0 | 2× slot | **Best ops integrity window; not edge-valid** |
| E. Forward from audit | 0 | — | — | **Await n≥30 non-contaminated closes; trail sentinel must hold** |

**Recommended measurement epoch for future edge claims:**

1. **T0** = `session_started_at` **2026-07-14T16:57:57Z** (current Champion process; trail freeze on new opens).  
2. **Exclude:** `trailing_stop`, `stale_restored_purge`, `manual_close`, and optionally `slot_release` depending on whether capacity policy is part of the thesis (default: treat slot as ops).  
3. **Include for edge:** `stop_loss`, `take_profit`, `max_hold` only until policy charter says otherwise.  
4. **Gate:** n≥30 included closes **and** `exit_mix_canonical_share` not near zero; no new post-T0 trail violations.

**As of this audit:** window D has **n=2 ops closes** and **open carry** (+~$13 uPnL) — **measurement hygiene sample only**.

---

## 7. Sacred ledger — comparator contamination contrast (brief)

**Not peer economics. Not promotion input.**

| Metric | Champion | Sacred |
|--------|---------:|-------:|
| Closed rows | 32 | 79 |
| Realized (summary) | +$29.02 | +$67.76 |
| `stop_loss` | **0** | **28** |
| `take_profit` | **3** | **22** |
| `trailing_stop` | 14 | 23 |
| `stale_restored_purge` | 8 | 6 |
| `manual_close` / `slot_release` | 3 / 4 | 0 / 0 |
| Approx canonical share (SL+TP+MH)/n | **9.4%** | **~63.3%** (50/79) |

**Contrast claim:** Sacred **does** fire SL/TP at volume (multi-market max_volume identity) while Champion’s closed mix is trail/purge-heavy and SL-starved. Sacred still carries substantial trail + purge contamination and known accounting model differences (`equity_drift` on Sacred is an S1/S2 concern). **Never blend Sacred PnL into Champion edge.**

Archive note: `logs/paper_status/ledger/archive/2026-06-29T211107Z_sacred_phantom_repair/` — historical phantom repair only.

---

## Findings index

### F-S5-001 — Jul 13 trailing_stop under trail-off config
- **Severity:** P0 (historical integrity); **post-session sentinel PASS**
- **Claim:** `BTC/USDT:26` closed `trailing_stop` on 2026-07-13 while yaml `trailing_stop.enabled: false`.
- **Evidence:** `champion_closed_trades.jsonl` `_seq` 27; config yaml L77–78; Wave1 notes.
- **Impact:** Pre-2026-07-14 “trail-off sample” is invalid; all-time mix unusable for trail-off thesis.
- **Recommended action:** Keep post-T0 trail-off sentinel; no ledger rewrite; confirm no new trails (already true since session start).

### F-S5-002 — All-time PnL not edge-valid
- **Severity:** P1
- **Claim:** +$29 realized and 9.4% canonical share do not support strategy edge claims.
- **Evidence:** exit histogram §1; status `exit_mix_canonical_share=0.0938`.
- **Impact:** Promotion or “soak profitable ⇒ edge” narratives would be false.
- **Recommended action:** Restrict edge claims to post-T0 filtered window with n bar.

### F-S5-003 — Open book OK; empty persistence hazard
- **Severity:** P2
- **Claim:** Status open IDs match open-event reconstruction; `data/persistence/champion_positions.json` empty.
- **Evidence:** status `open_positions_detail`; open jsonl last events; persistence file.
- **Impact:** Wrong source → false flat-book ops view.
- **Recommended action:** SOT = status/harness; document for ops.

### F-S5-004 — Session counters coherent; cumulative exit counter soft
- **Severity:** info / P2
- **Claim:** `last_round_trip_at` and session closed/PnL match ledger; cumulative `exits_triggered` &lt; closed rows.
- **Evidence:** `champion_ops_counters.json` vs closed jsonl.
- **Impact:** Low if consumers use ledger for mix.
- **Recommended action:** Prefer jsonl for audit metrics.

### F-S5-005 — Zero SL / zero max_hold in Champion sample
- **Severity:** P1 (economic path fidelity)
- **Claim:** 0 stop_loss and 0 max_hold closes across 32 rows; only 3 TP.
- **Evidence:** full ledger scan §1.
- **Impact:** Cannot validate H1-like exit geometry on live soak yet; open book may eventually hit SL/TP/max_hold (max_hold 336h; oldest ~151h).
- **Recommended action:** Wait for natural closes; do not force exits for sample cosmetics.

### F-S5-006 — Economic stall on closed book since Jul 16
- **Severity:** P2 (sample accumulation)
- **Claim:** No Champion close for ~2.7d; last RT slot_release; 3 longs held.
- **Evidence:** `last_round_trip_at`; open ages; closed last `_seq` 32.
- **Impact:** Clean post-T0 sample cannot grow until exits fire.
- **Recommended action:** Continue soak; do not restart for sample; S3 for signal starvation context.

---

## Open questions

1. Should `slot_release` ever enter an “ops-adjusted economic” set, or always exclude? (Charter call — default exclude for edge.)  
2. Is `:28` bc4 restrike (SL/TP amend at session start) considered entry-level contamination for eventual close attribution? (Likely annotate, not discard if SL/TP path is honest thereafter.)  
3. Confirm with S1 whether harness book location fully replaces `data/persistence/champion_positions.json`.

---

## Cross-links

| Domain | Link |
|--------|------|
| S0 | `00_ORCHESTRATOR.md` seed exit mix / stall flags |
| S1 | Equity identity, harness path, persistence book |
| S2 | Grafana panels showing realized PnL without contamination filter |
| S3 | Signal stall → few new entries → slow sample growth |
| S4 | Sacred purpose (comparator only) |
| S6 | Restart/purge cadence driving `stale_restored_purge` |
| Seed diagnostic | `docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md` (trail incident; counters evolved) |
| Wave1 trail fix | `docs/audits/full-multi-agent-2026-07/04_WAVE1_IMPLEMENTATION_INSTRUCTIONS.md` |

---

## Reproduction (read-only)

```bash
# Exit mix + PnL from ledger
python3 - <<'PY'
import json
from collections import Counter, defaultdict
from pathlib import Path
p = Path("logs/paper_status/ledger/champion_closed_trades.jsonl")
rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
c, pnl, by_day = Counter(), defaultdict(float), defaultdict(list)
for r in rows:
    er = r.get("exit_reason") or "other"
    c[er] += 1
    pnl[er] += float(r.get("pnl") or 0)
    by_day[str(r.get("closed_at"))[:10]].append((r.get("position_id"), er, r.get("pnl")))
canon = c.get("stop_loss",0)+c.get("take_profit",0)+c.get("max_hold",0)
print("n", len(rows), "canon_share", round(canon/max(1,len(rows)),4))
print(dict(c))
print({k: round(v,4) for k,v in pnl.items()}, "total", round(sum(pnl.values()),4))
T0 = "2026-07-14T16:57:57"
post = [r for r in rows if (r.get("closed_at") or "") >= T0]
print("post_T0", len(post), Counter(r.get("exit_reason") for r in post))
trail_post = [r for r in rows if r.get("exit_reason")=="trailing_stop" and (r.get("closed_at") or "") >= "2026-07-08T10:00:00"]
print("trail_after_Jul8_10Z", [(r["position_id"], r["closed_at"], r["pnl"]) for r in trail_post])
PY

# Status agreement
python3 -c "import json; s=json.load(open('logs/paper_status/champion_status.json')); print(s['exit_reason_counts'], s['exit_mix_canonical_share'], s['closed_trades'], s['realized_pnl'], s.get('ops_counters',{}).get('last_round_trip_at'))"
```

---

## S5 verdict for CONS

| Question | Answer |
|----------|--------|
| Exit mix healthy for thesis? | **No** — 9.4% canonical; 0 SL; 0 max_hold |
| Accounting integrity? | **Yes** — ledger ↔ status ↔ summary; drift $0 |
| Post-fix trail-off (this session)? | **Pass** (no new trail closes; open freeze present) |
| Clean economic sample exists? | **No** — post-T0 is ops-only (2× slot_release) |
| All-time PnL for edge? | **Do not use** |

**Overall S5:** **degraded** — measurement system honest enough to trust numbers; **sample not edge-valid**.
)
