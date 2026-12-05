# S5 — Ledger, Exit Mix, Contamination, Clean Sample Windows

**As of:** 2026-07-22T20:29:38Z (`champion_status.json` `written_at`; ledger summary `updated_at` matches)  
**Agent:** S5  
**Campaign:** `docs/audits/champion-soak-e2e-2026-07-22/`  
**Verdict:** **degraded → broken for edge sample** — ops accounting self-consistent on status fields, but closed sample remains **ops/contamination-dominated**; **status exit mix mislabels voided structure-TP rows as `take_profit`**; **structure_tp overclamp + restore leaves dual-book risk** (realized keeps pre-void PnL while `:32`–`:34` are open again). **No edge-valid clean window.**  
**Scope:** Champion ledger only (Sacred = comparator contrast). **Read-only.**

---

## Executive summary

| Item | Value |
|------|------:|
| Closed ledger rows | **39** |
| Status / summary realized PnL | **+$39.5351** |
| Σ ledger `pnl` field (raw jsonl) | **+$36.9965** |
| Gap (voided original PnL still in status realized) | **+$2.5386** |
| Status `exit_mix_canonical_share` | **0.1538** (claims 6/39 TP) |
| **Ledger-true** canonical share (SL+TP+MH) | **0.0769** (3/39 true `take_profit`) |
| Contaminated / non-canonical (ledger) | trail 14 · purge 10 · slot 5 · manual 3 · voided 3 · structure_tp_invalid 1 |
| Session closes (since `session_started_at` **2026-07-21T19:17:07Z**) | **0** |
| Last **economic** close that is still closed | **2026-07-21** `:35` `structure_tp_invalid` (−$0.75) |
| Open book | **4** longs (`:32`, `:33`, `:34`, `:36`) — matches status |
| Equity / ledger-status drift flags | **$0 / false** (internal; see F-S5-007) |
| Trail-off sentinel (no NEW `trailing_stop` after trail OFF + post Jul-14) | **PASS** (last trail = 2026-07-13 `:26`) |

**Bottom line:** All-time **+$39.54 realized is not usable for edge claims**. Status “canonical share ~15%” is **inflated** by counting three **voided** overclamp closes as `take_profit` while those legs are **open again**. True strategy exits in the closed file = **3× take_profit** (all 2026-07-10) + **0 SL + 0 max_hold**. Treat the ledger as an **ops + measurement integrity** artifact until a post-incident window accumulates non-contaminated natural exits (n≥30 canonical preferred).

---

## 1. Exit-reason histogram (Champion closed ledger)

**Source of truth for mix:**  
`./logs/paper_status/ledger/champion_closed_trades.jsonl` (39 lines, `_seq` 1–39)

**Status mirror (do not trust blindly):**  
`logs/paper_status/champion_status.json` → `exit_reason_counts`, `exit_mix_canonical_share`

### 1.1 Ledger-true exit mix (by `exit_reason` field)

| exit_reason | n | share | Σ `pnl` | Role |
|-------------|--:|------:|--------:|------|
| `trailing_stop` | 14 | 35.9% | **−$7.73** | **Contamination** (config trail OFF) |
| `stale_restored_purge` | 10 | 25.6% | **+$14.81** | **Ops / restart / age** contamination |
| `slot_release` | 5 | 12.8% | **+$4.32** | Capacity policy (non-canonical for edge) |
| `take_profit` | **3** | 7.7% | **+$26.22** | **Canonical** (only cluster: 2026-07-10) |
| `manual_close` | 3 | 7.7% | **+$0.13** | **Operator** contamination |
| `voided_structure_tp_overclamp` | **3** | 7.7% | **$0.00** (orig **+$2.54**) | **Incident void** — legs restored open |
| `structure_tp_invalid` | 1 | 2.6% | **−$0.75** | Structure-TP amend path; **not** SL/TP/MH |
| `stop_loss` | 0 | 0% | — | Canonical (missing) |
| `max_hold` | 0 | 0% | — | Canonical (missing) |
| **Total rows** | **39** | 100% | **+$36.9965** | ≠ status realized **+$39.5351** |

**Canonical definition (status metric code):**  
`exit_mix_canonical_share = (stop_loss + take_profit + max_hold) / total`

| Computation | Numerator | Denominator | Share |
|-------------|----------:|------------:|------:|
| Status field | 6 (claims TP) | 39 | **0.1538** |
| Ledger-true | 3 (true `take_profit`) | 39 | **0.0769** |
| Ledger-true excl. voided rows | 3 | 36 | **0.0833** |

### 1.2 Status vs ledger disagreement (critical)

| Key | Status `exit_reason_counts` | Ledger jsonl | Match? |
|-----|----------------------------:|-------------:|:------:|
| `stop_loss` | 0 | 0 | ✓ |
| `take_profit` | **6** | **3** | **✗** |
| `max_hold` | 0 | 0 | ✓ |
| `trailing_stop` | 14 | 14 | ✓ |
| `stale_restored_purge` | 10 | 10 | ✓ |
| `slot_release` | 5 | 5 | ✓ |
| `manual_close` | 3 | 3 | ✓ |
| `other` | **1** | **4** (3 voided + 1 structure_tp_invalid) | **✗** |
| Sum | 39 | 39 | count only |

**Root cause (evidence chain):**

1. 2026-07-21 ~18:38 — `structure_tp_nday_close` amend clamped TP to **65224.8** on `:32`–`:34`; engine closed them as **`take_profit`** (open-event log still shows `exit_reason: take_profit` at close).  
2. Same window — `:35` closed `structure_tp_invalid` (left closed by design).  
3. 2026-07-21 **19:17:06Z** — `scripts/restore_champion_legs_after_structure_tp_incident.py` re-opened `:32`–`:34` with original geo TP; intended `realized_pnl -= 2.5386`.  
4. Closed rows rewritten to `exit_reason=voided_structure_tp_overclamp`, `pnl=0`, `pnl_original` preserved (`voided_at` ~19:18:18Z).  
5. Live status still reports **`take_profit: 6`** and **`realized_pnl: 39.5351`** (= Σ as if voided original PnL still realized) while open book includes restored legs.

`status_snapshot.py` recomputes mix from the engine’s in-memory `closed` list (`Counter(exit_reason)`). That list still classifies the three incident closes as `take_profit` (or never dropped them after restore), while **disk jsonl** says `voided_structure_tp_overclamp`.

### 1.3 Regime breakdown (status `regime_pnl`; sums to status realized)

| regime | n | Σ pnl | wins |
|--------|--:|------:|-----:|
| `bear_trend` | 32 | +$26.56 | 13 |
| `bear_chop` | 2 | +$6.45 | 2 |
| `low_vol_ranging` | 1 | +$9.38 | 1 |
| `unknown` | 4 | −$2.85 | 1 |
| **Total** | **39** | **+$39.54** | — |

Dominance of `bear_trend` is descriptive only — not regime-transfer proof. Regime totals track **status** realized (includes voided original), not Σ ledger `pnl`.

### 1.4 Timeline of closes (clusters)

| Window (UTC) | Events | Notes |
|--------------|--------|-------|
| **2026-07-07 16:39–19:18** | 2 purge + 5 trail | First trail burst; ghost re-close `:3`/`:4` |
| **2026-07-08 02:30–09:35** | 8 trail | Micro-hold trail incident |
| **2026-07-09 03:15–19:11** | 2 slot + 1 purge | Ops / restore |
| **2026-07-10 08:24–09:31** | **3 TP** | **Only true canonical cluster all-time** |
| **2026-07-11 16:58–17:12** | 1 purge + 3 manual | Operator batch |
| **2026-07-12 19:11** | 1 purge | Restart-age |
| **2026-07-13 03:07** | **1 trail `:26`** | Trail-off regression (config OFF) |
| **2026-07-14 12:59** | 3 purge | Restart purge |
| **2026-07-15 → 07-19** | 3 slot + 2 purge | Post prior T0 ops; Jul-19 restart purges `:28`/`:30` |
| **2026-07-21 18:38** | 1 structure_tp_invalid + 3 false TP | Structure-TP amend incident |
| **2026-07-21 19:17** | restore `:32`–`:34` | **Not new closes** — reverse incident |
| **2026-07-21 19:17 → audit** | **0 session closes** | Session RT counters = 0; open carry only |

---

## 2. Contamination taxonomy

### 2.1 `trailing_stop` (14) — config trail OFF

**Config SOT:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
`trailing_stop.enabled: false` (+ per-regime `enabled: false`).

| Cohort | n | closed_at range | Σ pnl | Classification |
|--------|--:|-----------------|------:|----------------|
| Jul 7–8 incident | 13 | 2026-07-07T16:42 → 2026-07-08T09:35 | −$5.05 | Historical E-P0 |
| Jul 13 regression | 1 | 2026-07-13T03:07:15Z `:26` | −$2.68 | Config-violating trail |

**Trail-off sentinel (this audit):**  
- **No** `trailing_stop` with `closed_at >= 2026-07-14T16:57Z` (prior T0).  
- **No** trail since current session `2026-07-21T19:17Z`.  
- Open `:36` open-event carries `trailing_params.enabled: false`.  
→ **Sentinel PASS** (historical trail remains contamination for all-time sample).

### 2.2 `stale_restored_purge` (10)

| closed_at (UTC) | ids | Σ pnl (approx) |
|-----------------|-----|---------------:|
| 2026-07-07 16:39 | `:1`, `:2` | +$6.45 |
| 2026-07-09 19:11 | `:4` | −$3.29 |
| 2026-07-11 16:58 | `:18` | +$4.01 |
| 2026-07-12 19:11 | `:22` | +$0.41 |
| 2026-07-14 12:59 | `:23`–`:25` | −$0.72 |
| 2026-07-19 13:36 | `:28`, `:30` | +$7.95 |

Ops noise from restarts / max-age purge. **Exclude from edge.**  
Note: early `replay_contamination_cleanup` (2026-07-06) never entered closed jsonl — good filter. Bak: `champion_trade_notify.jsonl.bak_replay_contamination_20260713T091351Z`.

### 2.3 `manual_close` (3)

| id | closed_at | pnl |
|----|-----------|----:|
| `:19` | 2026-07-11T17:12:49Z | −$0.32 |
| `:20` | 2026-07-11T17:12:50Z | −$0.03 |
| `:21` | 2026-07-11T17:12:51Z | +$0.48 |

Simultaneous triple close → operator action.

### 2.4 `slot_release` (5)

| id | closed_at | pnl |
|----|-----------|----:|
| `:16` | 2026-07-09T03:15 | +$0.50 |
| `:3` | 2026-07-09T09:30 | +$1.28 |
| `:29` | 2026-07-15T01:15 | +$0.94 |
| `:27` | 2026-07-16T18:00 | +$0.82 |
| `:31` | 2026-07-19T12:15 | +$0.78 |

Capacity policy (yaml slot_release enabled). Count for **ops health**, not SL/TP/MH thesis.

### 2.5 Structure-TP incident (2026-07-21) — **new since Jul-19 S5**

| id | ledger exit_reason | `pnl` | `pnl_original` | Live state |
|----|--------------------|------:|---------------:|------------|
| `:32` | `voided_structure_tp_overclamp` | 0 | +$2.72 | **OPEN** (restored) |
| `:33` | `voided_structure_tp_overclamp` | 0 | +$0.07 | **OPEN** (restored) |
| `:34` | `voided_structure_tp_overclamp` | 0 | −$0.25 | **OPEN** (restored) |
| `:35` | `structure_tp_invalid` | −$0.75 | — | **CLOSED** (kept) |

**Tools involved:**  
- `scripts/amend_champion_structure_tp.py` (nday-close clamp / invalid close)  
- `scripts/restore_champion_legs_after_structure_tp_incident.py` (restore + intended reverse)

**Summary marker:** `champion_ledger_summary.json` → `structure_tp_restore`:

```json
"structure_tp_restore": {
  "at": "2026-07-21T19:17:06.692416+00:00",
  "reversed_pnl": 2.5386,
  "restored_ids": ["BTC/USDT:32", "BTC/USDT:33", "BTC/USDT:34"],
  "prior_realized": 39.5351
}
```

**Intended post-restore realized** = `39.5351 − 2.5386 = 36.9965` (= current Σ ledger `pnl`).  
**Observed status/summary realized** = still **39.5351** (= prior).  
→ Reverse either never stuck after harness restart or was overwritten by in-memory closed economics that still hold the false TP PnL.

### 2.6 Canonical SL / TP / max_hold

Only **3× genuine `take_profit`** (2026-07-10, ~+4% return, `bear_trend`):

| id | entry | closed_at | pnl | hold_h |
|----|-------|-----------|----:|-------:|
| `:17` | 2026-07-09 03:15 | 2026-07-10T08:24 | +$8.37 | 29.2 |
| `:15` | 2026-07-08 13:30 | 2026-07-10T09:21 | +$8.81 | 43.9 |
| `:14` | 2026-07-08 13:15 | 2026-07-10T09:31 | +$9.03 | 44.3 |

**Still zero `stop_loss` and zero `max_hold` in the entire Champion closed sample.**

---

## 3. Is all-time realized PnL usable for edge claims?

| Filter | n | Σ pnl (basis) | Edge-usable? |
|--------|--:|--------------:|--------------|
| All-time status realized | 39 | +$39.54 | **No** — contamination + void dual-book |
| All-time Σ ledger `pnl` | 39 | +$37.00 | **No** — same mix; voided zeros only partial fix |
| Canonical only (true TP) | 3 | +$26.22 | **No** — n=3, survivor bias, co-book contaminated era |
| Non-trail | 25 | mixed | **No** — purge/manual/slot/void remain |
| Post last trail (`> 2026-07-13T03:07`) | 12 rows | ops-heavy | **No** — 0 true SL/TP/MH |
| Prior T0 (`>= 2026-07-14T16:57`) | 7 closes then incident | slot/purge/structure | **No** |
| **Current session** (`>= 2026-07-21T19:17`) | **0 closes** | $0 session RT | **No sample yet** (open carry only) |

**Claim:** All-time realized is an **ops / integrity accounting figure**, not strategy edge evidence.  
Prove: trail+purge+manual = 27/39 = **69%**; adding slot+void+structure_invalid = 36/39 = **92%** non-canonical. True TP share **7.7%**. Status “15% canonical” is measurement falsehood (F-S5-008).

---

## 4. Open positions vs status open book

### 4.1 Status open book (4)

| position_id | side | entry_ts | regime | age_h (status) | Notes |
|-------------|------|----------|--------|---------------:|-------|
| `BTC/USDT:32` | long | 2026-07-19 12:15 | bear_trend | ~80 | **restored** after void |
| `BTC/USDT:33` | long | 2026-07-20 23:00 | bear_trend | ~45 | **restored** |
| `BTC/USDT:34` | long | 2026-07-20 23:15 | bear_trend | ~45 | **restored** |
| `BTC/USDT:36` | long | 2026-07-22 03:15 | bear_trend | ~17 | new session entry |

Open-event log last events: restore amends (19:17) + open `:36` (2026-07-22) → net **{`:32`, `:33`, `:34`, `:36`} ≡ status** — **PASS** for identity of open set.

### 4.2 Dual-book hazard on restored legs

For `:32`–`:34`:

- Disk closed row still exists (`voided_*`, `pnl=0`) → inflates `closed_trades` count.  
- Same IDs are live open with fresh uPnL (~+$11.28 combined at audit mark).  
- Status realized still embeds **+$2.54** original false-TP PnL.

Net: **equity can mark both a “realized” ghost and live uPnL on the same economic legs** unless consumers filter voided + restore. Status reports `equity_drift_usd: 0` because harness is internally consistent with its **own** (inflated) realized — not because dual-book is absent.

---

## 5. Dedup keys, ops counters, summary

### 5.1 Dedup keys

`logs/paper_status/ledger/champion_dedup_keys.json` — includes keys for `:32`–`:35` and legacy ghosts (`:3|None|None`, `:4|None|None`, symbol-only long keys).  
Duplicate **position_id** history (multi-cycle `:3`/`:4`) still inflates trade count vs unique economic legs.

### 5.2 Ops counters (`champion_ops_counters.json`)

| Field | Value | Check |
|-------|------:|-------|
| `session_started_at` (summary) | 2026-07-21T19:17:07Z | matches status `soak_started_at` |
| `session_closed_trades` | **0** | ✓ no post-session closes |
| `session_round_trips` / `_trading` | **0** | ✓ |
| `session_realized_pnl` | **0.0** | ✓ |
| `last_exit_reason` | **`take_profit`** | **Misleading** — last economic story is voided overclamp / structure_tp_invalid |
| `last_exit_at` | 2026-07-21T18:38:49Z | pre-session; matches incident close wall-clock |
| `last_round_trip_at` | **null** | session has no RT |
| `structure_tp_reversed_pnl` | 2.5386 | noted; **not reflected** in current realized |
| `entries_opened` (cum) | 31 | vs 39 closed rows (multi-close / void / restore) |
| `exits_triggered` (cum) | 25 | under-counts closed rows |

### 5.3 Ledger summary

| Field | Value |
|-------|------:|
| `closed_trades` | 39 |
| `realized_pnl` | **39.5351** |
| `open_positions` | 4 |
| `session_closed_trades` | 0 |
| `funding_paid_cumulative` | 0.0 |

Agrees with status; **disagrees** with honest Σ of non-voided / post-reverse economics (**~36.9965**).

---

## 6. Proposed clean / post-fix windows

| Candidate window | Closes | Canonical | Contam | Verdict |
|------------------|-------:|----------:|--------|---------|
| A. All-time | 39 | 3 true TP | heavy + void dual-book | **Ops-only; not edge-valid** |
| B. Post Jul-8 trail quiet → Jul-12 | many | 3 TP | purge/manual/slot + later trail | **Not clean** |
| C. Post Jul-13 trail (`> 03:07`) | 12 | 0 true TP | purge/slot/structure | **Ops-only** |
| D. Prior session T0 2026-07-14T16:57 | several | 0 | slot/purge then structure incident | **Not clean** |
| E. **Post structure restore T0 = 2026-07-21T19:17:07Z** | **0** | 0 | open carry only | **Best hygiene epoch; zero closed sample** |
| F. Forward from this audit | 0 | — | trail sentinel must hold | **Await n≥30 non-contaminated closes** |

**Recommended measurement epoch for future edge claims:**

1. **T0** = current Champion `session_started_at` **2026-07-21T19:17:07Z** (post structure_tp restore; trail freeze on new opens).  
2. **Exclude from edge set:** `trailing_stop`, `stale_restored_purge`, `manual_close`, `voided_*`, `structure_tp_invalid`, and default-exclude `slot_release`.  
3. **Exclude restored legs’ voided closed rows** from n and PnL forever (annotate only).  
4. **Include for edge:** `stop_loss`, `take_profit`, `max_hold` only (until charter expands).  
5. **Gate:** n≥30 included closes **and** ledger-true canonical share not near zero; zero new post-T0 trail violations; no further amend/restore without explicit sample cut.  
6. **Do not use** status `exit_mix_canonical_share` until voided reasons are first-class in mix (not bucketed as TP).

**As of this audit:** window E has **n=0 closed**; open book = 3 restored + 1 new — **measurement hygiene only**.

---

## 7. Sacred ledger — comparator contamination contrast (brief)

**Not peer economics. Not promotion input.**

| Metric | Champion (this audit) | Sacred (file present; not re-full-scanned) |
|--------|----------------------:|------------------------------------------:|
| Closed rows | 39 | see `sacred_closed_trades.jsonl` |
| True Champion SL / TP / MH | **0 / 3 / 0** | historically SL+TP heavy (prior S5 ~28 SL / 22 TP) |
| Trail / purge | 14 / 10 | still present on Sacred historically |
| Canonical share (ledger-true) | **7.7%** | much higher historically |

**Never blend Sacred PnL into Champion edge.** Sacred remains volume/comparator only.

---

## Findings

### F-S5-001 — Jul 13 trailing_stop under trail-off config (historical)
- **Severity:** P0 historical integrity; **post-T0 sentinel PASS**
- **Claim:** `BTC/USDT:26` closed `trailing_stop` on 2026-07-13 while yaml trail OFF; no new trail since.
- **Evidence:** closed `_seq` 27; yaml `trailing_stop.enabled: false`; no later trail rows.
- **Impact:** All-time trail-off thesis invalid for pre-2026-07-14; sentinel OK for current session.
- **Recommended action:** Keep sentinel; do not rewrite ledger.

### F-S5-002 — All-time PnL not edge-valid
- **Severity:** P1
- **Claim:** +$39.54 (status) / +$37.00 (Σ ledger pnl) do not support strategy edge claims; true canonical n=3.
- **Evidence:** §1 histogram; contamination ≥69% (strict) / ≥92% (broad).
- **Impact:** “Soak profitable ⇒ edge” narratives are false.
- **Recommended action:** Label reports ops-only; gate edge on post-T0 filtered n.

### F-S5-003 — Open book ID set OK; voided closed rows coexist with open IDs
- **Severity:** P1 (sample hygiene) / P2 (ops scrape)
- **Claim:** Status open IDs match open-event reconstruction; closed jsonl still holds voided `:32`–`:34` rows.
- **Evidence:** status `open_positions_detail`; open jsonl restore events; closed `_seq` 37–39.
- **Impact:** Naive closed_trades count and mix overstate finished RTs.
- **Recommended action:** Consumers must filter `voided_*` and restored IDs; document dual presence.

### F-S5-004 — Session counters coherent for current process; last_exit_reason misleading
- **Severity:** P2
- **Claim:** session closed/RT/PnL = 0 correctly; `last_exit_reason=take_profit` misstates voided/structure incident.
- **Evidence:** `champion_ops_counters.json`; incident timeline §2.5.
- **Impact:** Dashboards may show “last exit TP” after a voided false TP.
- **Recommended action:** Prefer ledger last non-voided reason; fix note_exit after void/restore (owner).

### F-S5-005 — Zero SL / zero max_hold still
- **Severity:** P1 (path fidelity / sample)
- **Claim:** 0 stop_loss and 0 max_hold across 39 rows; only 3 true TP.
- **Evidence:** full ledger scan.
- **Impact:** Cannot validate H1-like exit geometry on live soak.
- **Recommended action:** Wait for natural closes under post-T0 epoch; do not force exits.

### F-S5-006 — Post-session closed sample still empty
- **Severity:** P2 (accumulation)
- **Claim:** Since 2026-07-21T19:17, zero Champion closes; open carry only.
- **Evidence:** session counters; last closed wall-clock pre-session.
- **Impact:** Clean sample cannot grow until exits fire.
- **Recommended action:** Continue soak; no restart for cosmetics.

### F-S5-007 — Structure-TP overclamp void/restore dual-book (NEW)
- **Severity:** **P0** (economic measurement integrity)
- **Claim:** Erroneous structure-TP closes on `:32`–`:34` were voided and legs restored, but status/summary **realized_pnl remains 39.5351** (includes **+$2.5386** original) while those legs are open again with live uPnL; Σ ledger `pnl` is **36.9965**.
- **Evidence:** closed `_seq` 37–39 (`voided_*`, `pnl_original`); open restore amends; `structure_tp_restore` block; status realized vs Σ pnl gap **exactly 2.5386**.
- **Impact:** Equity / realized / “TP count” overstate true finished economics; Grafana “profitable soak” panels polluted.
- **Recommended action (owner only):** Reconcile harness realized to post-reverse Σ (exclude voided originals); ensure in-memory closed list drops or marks voided; do **not** silently rewrite history without audit note. S1 cross-check equity composition.

### F-S5-008 — Status exit mix mislabels voided rows as take_profit (NEW)
- **Severity:** **P0** (observability / sample metric honesty)
- **Claim:** Status `take_profit: 6` and `exit_mix_canonical_share: 0.1538` are **false vs ledger**; true TP=3, share≈0.0769; voided go to disk as non-TP but status still counts TP.
- **Evidence:** status vs jsonl table §1.2; `status_snapshot.py` Counter over in-memory closed.
- **Impact:** Orchestrator seed “canonical ~15% improved” is **measurement artifact**, not real edge-mix improvement.
- **Recommended action:** Recompute mix from disk jsonl or void-aware closed list; add `voided_*` to known keys; unit test void+restore.

### F-S5-009 — Funding still $0 on multi-day holds
- **Severity:** P1 (measurement completeness; seed red flag)
- **Claim:** `funding_paid_cumulative/closed/open` all **0.0** with holds up to ~80h open and historical multi-day closed holds.
- **Evidence:** status + closed rows `funding_paid: 0.0` throughout.
- **Impact:** Net edge (if ever clean) would miss funding drag/credit.
- **Recommended action:** S1/S6 verify funding path ON vs zero rates vs bookkeeping bug.

---

## Open questions

1. Did harness restart after restore **reload** closed trades from jsonl (voided) or keep pre-void in-memory TP rows? (Explains F-S5-007/008.)  
2. Should voided rows be **removed from closed_trades count** for status, or kept with a `voided` flag and excluded from mix/PnL?  
3. Is `structure_tp_invalid` on `:35` considered a legitimate policy exit for a future “structure-aware” edge set, or always ops?  
4. Should `slot_release` ever enter ops-adjusted economics? (Default: no for edge.)  
5. Confirm with S1: expected equity formula after restore — does free cash re-deploy match reversed realized?

---

## Cross-links

| Domain | Link |
|--------|------|
| S0 | `00_ORCHESTRATOR.md` seed exit mix / session flags |
| S1 | Equity identity, harness realized, structure restore economics |
| S2 | Grafana panels: realized PnL, `champion_exit_mix_canonical_share`, TP counts |
| S3 | Entry rate → slow closed-sample growth |
| S4 | Sacred comparator only |
| S6 | Restart/purge cadence; amend/restore scripts ops safety |
| Prior S5 | `docs/audits/champion-soak-e2e-2026-07-19/S5_ledger_contamination.md` |
| Restore script | `scripts/restore_champion_legs_after_structure_tp_incident.py` |
| Amend script | `scripts/amend_champion_structure_tp.py` |
| Mix code | `trading_bot/status_snapshot.py` (Wave1 PR5 Counter) |

---

## Reproduction (read-only)

```bash
ROOT=.
cd "$ROOT"

python3 - <<'PY'
import json
from collections import Counter, defaultdict
from pathlib import Path

rows = [json.loads(l) for l in Path("logs/paper_status/ledger/champion_closed_trades.jsonl").read_text().splitlines() if l.strip()]
c, pnl = Counter(), defaultdict(float)
for r in rows:
    er = r.get("exit_reason") or "unknown"
    c[er] += 1
    pnl[er] += float(r.get("pnl") or 0)
print("n", len(rows))
print("counts", dict(c))
print("pnl", {k: round(v, 4) for k, v in sorted(pnl.items())})
print("sum_pnl", round(sum(pnl.values()), 4))
canon = c.get("stop_loss",0)+c.get("take_profit",0)+c.get("max_hold",0)
print("ledger_canonical_share", round(canon/len(rows), 4))
trails = [r for r in rows if r.get("exit_reason")=="trailing_stop"]
print("last_trail", max(r["closed_at"] for r in trails) if trails else None)
voided = [r for r in rows if "voided" in str(r.get("exit_reason"))]
print("voided", [(r["position_id"], r.get("pnl"), r.get("pnl_original")) for r in voided])

st = json.loads(Path("logs/paper_status/champion_status.json").read_text())
print("status_counts", st.get("exit_reason_counts"))
print("status_canonical", st.get("exit_mix_canonical_share"))
print("status_realized", st.get("realized_pnl"))
print("session_started", st.get("soak_started_at"))
print("open_ids", [p["position_id"] for p in st.get("open_positions_detail") or []])
PY

python3 -c "import json; print(json.load(open('logs/paper_status/ledger/champion_ledger_summary.json')).get('structure_tp_restore'))"
```

---

## Short summary (for CONS)

| Metric | Value |
|--------|------:|
| **Canonical share (ledger-true)** | **7.7%** (3/39); status claims **15.4%** (false TP inflation) |
| **Contamination verdict** | **Heavy** — trail/purge/manual/slot/void dominate; structure_tp dual-book P0 |
| **Usable edge sample size** | **n=3 true TP all-time; n=0 post current session T0** |
| **All-time PnL as edge evidence** | **No** |
| **Trail-off sentinel** | **PASS** (last trail 2026-07-13) |
| **Top actions** | Fix void-aware exit mix + realized reverse (F-S5-007/008); treat soak as ops sample until post-2026-07-21 natural exits accumulate |
