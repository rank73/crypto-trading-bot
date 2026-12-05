# Champion Decision Mining — P5 policy options (owner decision)

| Field | Value |
|-------|--------|
| **Status** | **OPTIONS ONLY** — no auto-deploy |
| **Updated** | 2026-07-23 |
| **Branch** | `champion/soak` |
| **Gates** | P1–P4 complete (artifacts under `logs/champion_decision_mining/`) |
| **Writing** | STE L1+L2 |

**Owner chooses:** adopt / paper A-B / reject each option.  
**Do not** change Champion YAML without owner order.

---

## Evidence index

| Phase | Artifact | Headline |
|------:|----------|----------|
| P1 | `logs/champion_decision_mining/P1_scoreboard.md` | Edge-valid **3/40 (7.5%)**; trail-off **PASS**; contamination dominates |
| P2 | `…/P2_chop_decision_graph.md` | Primary join 15–120m **0%**; no clean harm for stoch-only votes |
| P3 | `…/P3_regime_birth_audit.md` | Signals **95% bear_trend**; 2 low_vol; rejects = shorts off + caps |
| P4 | `…/P4_path_labels.md` | Canonical n=3 path_ok: P_BE 60m/1d **100%**; med t→BE **2 min** |

Canonical edge exits only: `take_profit`, `stop_loss`, `max_hold`.

---

## Forbidden defaults (re-state)

| Action | Why forbidden as default |
|--------|---------------------------|
| Global confidence raise | Not supported; does not fix label mix or contamination |
| Sacred promotion / peer economics | Spine: Sacred = comparator only |
| Trail re-on without ablation | Historical trail contamination |
| Skip stoch-only votes from P2 rates alone | No next-trade join on plan windows |
| Mass strategy redesign / new H-ID | Needs owner charter |

---

## Ranked options

### O1 — Restore inconsistency + reject measurement (RECOMMENDED first)

| Field | Value |
|-------|--------|
| **Class** | Measurement only |
| **What** | Fix live pipe so `champion_inconsistencies.jsonl` appends again; optionally emit `paper_rejects_YYYYMMDD.jsonl` per `P3_reject_schema.md` |
| **Evidence** | P2 stale jsonl (ends ~Jul 3); P3 free-text mine only |
| **Edge impact** | None |
| **Risk** | Low (logging) |
| **Owner choice** | ☑ **agent-executed diagnose 2026-07-23** · ☐ further adopt · ☐ reject |

**Agent note (2026-07-23):** Watcher pipe is **alive**. Jsonl silence = live signals do not trip issue codes. Artifact: `logs/champion_decision_mining/O1_measurement_health.md`.

**Structured rejects (later same day):** code + Champion yaml `paper_reject_jsonl.enabled: true` + tests. Output path after process load: `logs/paper_rich/champion_bc72h_progress_dynamic/paper_rejects_YYYYMMDD.jsonl`. **Running soak has not been restarted** — live emit waits on **owner restart**.

### O2 — Scoreboard export discipline (ops)

| Field | Value |
|-------|--------|
| **Class** | Measurement / reporting |
| **What** | Keep P1 script in ops loop; report edge KPIs only on canonical + clean windows; never all-time realized as edge |
| **Evidence** | P1 contamination mix; status vs ledger history |
| **Edge impact** | None |
| **Risk** | Low |
| **Owner choice** | ☑ **agent-executed 2026-07-23** (`scripts/champion_decision_mining_refresh.sh`) · ☐ reject |

### O3 — Skip / downweight `bear_chop_stoch_only_vote` (BLOCKED for now)

| Field | Value |
|-------|--------|
| **Class** | Policy |
| **What** | Selector change to skip or downweight stoch-only chop votes |
| **Evidence** | P2: rate high historically but **0%** primary-window join to next trade; no clean-window harm proof |
| **Prerequisite** | O1 live + re-run P2 with overlap sample |
| **Owner choice** | ☐ adopt · ☐ paper A-B · ☐ reject · **default: reject until re-measure** |

### O4 — Optional low_vol RAP tweak (BLOCKED for now)

| Field | Value |
|-------|--------|
| **Class** | Policy |
| **What** | Soft RAP to increase low_vol activity |
| **Evidence** | P3: only **2** low_vol accepted signals; scarcity is birth/label, not reject flood of low_vol |
| **P4** | Too few low_vol paths for edge claim |
| **Prerequisite** | Bar-level regime timeline (every 15m HMM) + more low_vol births + path KPIs |
| **Owner choice** | ☐ adopt · ☐ paper A-B · ☐ reject · **default: reject for now** |

### O5 — Structure_tp / capacity documentation only

| Field | Value |
|-------|--------|
| **Class** | Ops docs |
| **What** | Keep `structure_tp.mode: extended_only`; document cap + slot_release as **ops KPIs**, not edge |
| **Evidence** | P1 void window; P3 capacity rejects; slot_release non-canonical |
| **Deploy** | Already live post-incident; no further change required this memo |
| **Owner choice** | ☐ adopt (docs) · ☐ reject |

### O6 — Append 1m history for path labeller

| Field | Value |
|-------|--------|
| **Class** | Measurement |
| **What** | Extend `data/historical/BTCUSDT_1m.parquet` through current soak (ends 2026-07-19) |
| **Evidence** | P4: 11 rows path_ok=false / truncated (recent opens) |
| **Edge impact** | None |
| **Owner choice** | ☑ **agent-executed 2026-07-23** · ☐ reject |

**Agent note (2026-07-23):** Appended **5769** 1m bars via Binance futures API → parquet now through **2026-07-23 17:31Z**. Backup: `data/historical/BTCUSDT_1m.parquet.bak.pre_append_decision_mining`. Helper: `scripts/append_btcusdt_1m_from_binance.py`. P4 re-run: path_ok **40/44** (was 33); all **4 open** path_ok.

### O7 — Trail remains OFF (confirm)

| Field | Value |
|-------|--------|
| **Class** | Policy (status quo) |
| **What** | Keep `trailing_stop.enabled: false` |
| **Evidence** | P1 sentinel PASS; trail was contamination |
| **Owner choice** | ☑ **keep** (confirmed; no change) · ☐ paper trail A-B (only with ablation charter) |

---

## Suggested owner sequence

1. **O1 + O2 + O6 + O7** — measurement and scoreboard honesty.  
2. Re-run P1–P4 after ≥30 **canonical** closes in a clean window (if/when they appear).  
3. Revisit **O3/O4** only with new evidence.  
4. No soak restart unless owner orders it for ops reasons.

---

## What this program did **not** do

- No soak restart or kill  
- No global conf raise  
- No strategy YAML deploy from agents  
- No edge claim from trail/purge/manual/void/slot_release  

---

## Reproduce full mining stack

```bash
cd .
PYTHONPATH=. python3 scripts/champion_decision_mining_p1_scoreboard.py
PYTHONPATH=. python3 scripts/champion_decision_mining_p2_chop_graph.py
PYTHONPATH=. python3 scripts/champion_decision_mining_p3_birth_audit.py
PYTHONPATH=. python3 scripts/champion_decision_mining_p4_path_labels.py
```

Soak remains the economic SOT. Owner decides options above.
