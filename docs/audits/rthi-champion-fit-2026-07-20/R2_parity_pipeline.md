# R2 — RTHI Parity Pipeline: `champion_rthi_parity_passed=0`

**Date:** 2026-07-20  
**Worktree:** `../worktrees/opportunity-perception-rthi`  
**Scope:** Trace `parity_passed` / `parity_drift`, explain passed=0 with drift=0.0, define what parity measures, assess Champion-fit severity.  
**Mode:** Read-only investigation + this report.

---

## Executive answer

| Question | Answer |
|---|---|
| Why Grafana shows `champion_rthi_parity_passed=0` with drift `0.0`? | **Not a scored fail.** Latest daily run is `status=skipped` (`no_stoch_anchor`). JSON has `passed: true`, but Prometheus maps **only** `status=="pass"` → `1`; skipped/fail → `0`. Drift is hard-coded `0.0` on skip. |
| What is parity comparing? | **RTHI live witness jsonl stoch K/D vs MUE offline replay** on the same closed 15m bar. **Not** Champion paper/live strategy stoch. |
| Does this block “add RTHI to Champion soak”? | **No.** Observe-only witness can run regardless. Parity is **ops correctness** of the RTHI PR-15 monitor, not an economic gate on Champion PnL. |
| Severity for Champion fit | **Low for integration/block.** **Medium for RTHI ops trust** (skipped often mislabeled; real scored days sometimes fail with large drift). |

**Root cause (Grafana symptom):** semantic mismatch — skip not scored, but gauge treated as binary FAIL.

**Secondary issue (real when scored):** live↔replay stoch can diverge well above 1% (e.g. 2026-07-13, 2026-07-19). That is RTHI internal fidelity, still not Champion trade economics.

---

## 1. Code path that sets `parity_passed` and `parity_drift`

### Pipeline diagram

```
cron / rthi_daily_ops.sh
  └─ scripts/rthi_daily_parity.sh
       └─ scripts/rthi_parity_check.py
            ├─ resolve_parity_as_of()     # last closed 15m bar from candle snapshot
            ├─ compare_live_vs_replay()   # trading_bot/rthi/parity.py
            │    ├─ load live rows from logs/paper_rich/<arm>/paper_opportunities_*.jsonl
            │    ├─ MUE.analyse(..., mode="parity") on witness candle snapshot
            │    └─ ParityReport { status: pass|fail|skipped, drift%, passed bool }
            ├─ JSON → logs/rthi/parity_YYYYMMDD_HHMMSS.json
            └─ PROM → logs/rthi/parity_latest.prom   # champion_rthi_parity_* gauges

scripts/rthi_exporter.py  (:9102 /metrics)
  └─ _parity_metrics(): read newest logs/rthi/parity_*.prom
  └─ re-export champion_rthi_parity_passed + champion_rthi_parity_drift_pct
       (does NOT re-export champion_rthi_parity_skipped)
```

### Writers

**A. Core logic** — `../worktrees/opportunity-perception-rthi/trading_bot/rthi/parity.py`

- `compare_live_vs_replay()` builds a `ParityReport`.
- Eligible live types: `stoch_partial_setup`, `stoch_recovery_cross`, `intrabar_flush`, `intrabar_bounce` **and** at least one of `stoch_k` / `stoch_d` non-null (`is_stoch_parity_eligible`).
- Drift: relative % `|live−replay| / max(|live|,|replay|,1e-9) * 100`.
- Pass if both K and D drift ≤ `drift_threshold_pct` (default **1.0**).
- **Skip paths** (both set `passed=True` in the dataclass, `status="skipped"`, **drifts forced to 0.0**):
  1. `no_stoch_anchor` — no eligible live row for the bar.
  2. `replay_no_matching_event` — live eligible but replay has no matching event **and** no rule fallback stoch.

**B. Prometheus emission** — `../worktrees/opportunity-perception-rthi/scripts/rthi_parity_check.py`

```python
# _prometheus_lines()
champion_rthi_parity_passed{arm=...} {1 if status == "pass" else 0}
champion_rthi_parity_skipped{arm=...} {1 if status == "skipped" else 0}
champion_rthi_parity_drift_pct{...,field="stoch_k|d"} {report drifts}
```

Critical: **`status == "skipped"` writes `passed=0` even though `ParityReport.passed is True`.**

**C. Sidecar re-export** — `../worktrees/opportunity-perception-rthi/scripts/rthi_exporter.py`

- `_parity_metrics()` globs `logs/rthi/parity_*.prom` (includes `parity_latest.prom`), takes newest mtime.
- Re-publishes only drift + passed — **not** `champion_rthi_parity_skipped`.
- Grafana panel “Parity Check” maps `0 → FAIL (red)`, `1 → PASS (green)` only.

**D. Alerts** — `monitoring/alerts.yml`

- `RthiParityDriftHigh`: `champion_rthi_parity_drift_pct > 1` for 15m (warning).
- **No alert** on `champion_rthi_parity_passed == 0` alone → skipped days do not fire drift alerts.

**E. Cron semantics** — `scripts/rthi_daily_parity.sh`

- Exit 0 for both `pass` and `skipped` → log line **`parity PASS`**.
- Exit 2 for scored `fail` → **`parity DRIFT`**.
- So ops log “PASS” mostly means “check ran without hard fail,” not “stoch matched.”

---

## 2. Why `passed=0` while `drift=0.0`

### Live evidence (2026-07-20)

`logs/rthi/parity_latest.prom`:

```
champion_rthi_parity_drift_pct{arm="champion_rthi_witness",field="stoch_k"} 0.0
champion_rthi_parity_drift_pct{arm="champion_rthi_witness",field="stoch_d"} 0.0
champion_rthi_parity_passed{arm="champion_rthi_witness"} 0
champion_rthi_parity_skipped{arm="champion_rthi_witness"} 1
```

Matching JSON `logs/rthi/parity_20260720_121001.json`:

| Field | Value |
|---|---|
| `status` | `skipped` |
| `passed` (JSON) | **true** |
| `skip_reason` | `no_stoch_anchor` |
| `live_event_count` | **0** |
| `replay_witness_count` | **0** |
| `stoch_k/d_drift_pct` | **0.0** |
| `as_of` / `bar_open` | `2026-07-20T11:45:00+00:00` |
| `as_of_source` | `last_closed_bar` |
| `ohlcv_source` | `witness_snapshot` (120 bars) |

### Why no live events on that bar?

Parity matches **exact** `event_time == bar_open` (then optional exact as_of with 0 tolerance). It does **not** scan “latest stoch opportunity today.”

On 2026-07-20 the witness did emit many stoch rows earlier/later (e.g. `11:30`, `12:45`, `13:30` in `paper_opportunities_20260720.jsonl`), but **none at 11:45**. Intrabar types often have `stoch_k/d: null` and are ineligible even if present.

→ Window not empty for the soak; **empty for the single closed bar the checker chose**.

### Triple state collapse

| True state | JSON `passed` | PROM `passed` | PROM `drift` | Grafana panel |
|---|---|---|---|---|
| Scored pass | true | **1** | real % | green PASS |
| Scored fail | false | **0** | real % (often ≫1) | red FAIL |
| **Skipped / not scored** | true | **0** | **0.0** | **red FAIL (misleading)** |

So **passed=0 + drift=0.0 is the fingerprint of “not scored,” not “perfect match” or “failed with zero drift.”**

### Pattern across recent days

From `logs/rthi/parity_cron.log` + JSON samples:

| Date | Cron log | JSON reality | Notes |
|---|---|---|---|
| 2026-07-10 | DRIFT | fail, K~30% | live stoch, replay fallback mismatch |
| 2026-07-11 | DRIFT | fail | scored fail |
| 2026-07-12 | PASS | **skipped** no_stoch_anchor | false “PASS” in cron |
| 2026-07-13 | DRIFT | fail, K~36% | **matched_type** stoch_partial still drifted |
| 2026-07-14–18 | PASS | mostly **skipped** | cron PASS = skip |
| 2026-07-19 | DRIFT | fail, K~58% | live recovery_cross vs rule fallback |
| 2026-07-20 | PASS | **skipped** no_stoch_anchor | current Grafana state |

**Conclusion:** Grafana red is expected almost every day under current mapping, even when the monitor is healthy-but-idle.

---

## 3. Is parity Champion stoch K/D, or RTHI internal consistency?

### Definition (PR-15)

From `docs/worktrees/OPPORTUNITY_PERCEPTION_PR_PLAN.md` and code:

> Compare **live witness jsonl** vs **MUE replay** on same `as_of`; acceptance: stoch K/D drift < 1% for matched timestamps.

Specifically:

| Side | Source |
|---|---|
| Live | `logs/paper_rich/champion_rthi_witness/paper_opportunities_*.jsonl` (`arm=champion_rthi_witness`) |
| Replay | `MarketUnderstandingEngine.analyse(..., mode="parity")` on witness candle snapshots under `logs/rthi/candle_snapshots/` |
| Fields | `stoch_k`, `stoch_d` on opportunity rows / rule_outcomes |
| Threshold | 1% relative drift |

### Not Champion trading parity

- **Not** comparing Champion paper soak (`main.py` / stochastic strategy signals) to RTHI.
- **Not** harness H1 PnL parity, Kelly, SL/TP, or regime labels used for Champion economics.
- `trading_bot/rthi/champion_export.py` is a **separate** research holdout CSV export for BC-6 baselines — unused by this Prometheus gauge.
- `promotion_guards.py` only freezes Track B / witness observe-only; **does not read parity metrics**.

Name prefix `champion_rthi_*` is an **arm label** for the witness soak (`champion_rthi_witness`), not “Champion strategy parity.”

### When scored fails occur (secondary RC)

Example 2026-07-13 (matched types): live K=24.86 vs replay K=15.82 (~36%).  
Example 2026-07-19: live recovery_cross K=27.7 vs rule fallback K=11.7 (~58%), `replay_opportunity_type=null`.

Likely contributors (not fully isolated in this read-only pass):

1. Replay uses `slice_ohlcv_as_of(..., lookback_hours=6.0)` — short warm-up vs live process history.
2. Fallback to `rule_outcomes.stoch_long` when replay emits no matching witness event type.
3. Single-bar daily sample at ~12:05 UTC is sparse relative to full opportunity stream.

That is **RTHI live↔replay fidelity**, still not Champion entry stoch matching.

---

## 4. Does fixing parity matter for “add RTHI to Champion soak”?

### Separate two decisions

| Concern | Blocks Champion soak + RTHI? | Notes |
|---|---|---|
| **Ops correctness of PR-15 gauge** | No | Cosmetic + monitor reliability. Fix mapping + export `skipped` for Grafana honesty. |
| **Real live↔replay stoch drift when scored** | No for observe-only attach | Matters before trusting RTHI numbers as **decision inputs** (Track B, sizing, vetoes). Witness is already `entries_blocked`. |
| **Economic value of RTHI on Champion** | Orthogonal | Answered by opportunity quality, analogs, buckets, meta_edge, funnel — not this gauge. |
| **Safety** | Unrelated | Entry violation / Track B freeze are the hard guards. |

### Recommendation for Champion fit campaign

1. **Do not treat `champion_rthi_parity_passed=0` as a soak blocker.**
2. **May proceed** with RTHI as parallel observe-only sidecar (already the design: `paper_rthi_witness_soak.yaml`, entries blocked).
3. **Fix later (ops debt, low/medium):**
   - Prometheus: map skipped distinctly (`passed` absent/NaN, or use ternary + Grafana mapping for `skipped`).
   - Exporter: re-emit `champion_rthi_parity_skipped`.
   - Dashboard: show PASS / FAIL / SKIP, not binary.
   - Cron log: print SKIP vs PASS.
   - Optional: pick latest eligible stoch bar in last N hours instead of only last closed bar with zero events.
4. **If/when RTHI influences Champion orders**, then real scored drift (not skip) becomes a **hard gate** — re-run multi-bar parity and fix OHLCV/lookback alignment first.

### Severity summary

| Item | Severity | Champion-fit impact |
|---|---|---|
| Skip → `passed=0` (Grafana false FAIL) | **Low** (display bug) | None on economics; confuses operators |
| Drift default 0.0 on skip | **Low** | Same |
| Skipped metric dropped by exporter | **Low** | Hides true state |
| Cron “PASS” for skip | **Low** | Inflates health narrative |
| Scored K/D drift ≫1% on some days | **Medium** (RTHI fidelity) | Blocks **trust**, not **attach** of observe-only RTHI |
| Missing Champion↔RTHI trade parity | N/A (out of scope of this metric) | Separate workstream if desired |

**Overall Champion-fit severity: LOW (non-blocking).**  
**RTHI monitor maturity severity: MEDIUM (often not scored; occasionally fails hard when scored).**

---

## 5. Artifact index

| Path | Role |
|---|---|
| `trading_bot/rthi/parity.py` | Live vs replay compare; skip/pass/fail |
| `scripts/rthi_parity_check.py` | CLI + PROM mapping bug surface |
| `scripts/rthi_daily_parity.sh` | Daily cron driver → `parity_latest.prom` |
| `scripts/rthi_exporter.py` | :9102 re-export of passed/drift only |
| `logs/rthi/parity_latest.prom` | Current scrape source |
| `logs/rthi/parity_20260720_121001.json` | Current skip evidence |
| `logs/rthi/parity_cron.log` | PASS/DRIFT history (PASS often = skip) |
| `logs/paper_rich/champion_rthi_witness/paper_opportunities_*.jsonl` | Live side |
| `logs/rthi/candle_snapshots/` | Replay OHLCV |
| `monitoring/grafana/dashboards/rthi_witness_overview.json` | Binary PASS/FAIL panel |
| `monitoring/alerts.yml` | Drift>1 only |

---

## 6. Root cause statement (one paragraph)

**Grafana `champion_rthi_parity_passed=0` with `drift=0.0` is produced by a healthy-but-idle skip path: the daily PR-15 checker picks the last closed 15m bar, finds no stoch-eligible live opportunity on that exact bar (`no_stoch_anchor`), writes drifts as 0.0 and JSON `passed=true` / `status=skipped`, then `_prometheus_lines` collapses skipped to `passed=0`. The exporter and Grafana binary panel therefore render FAIL without a scored comparison. This metric is RTHI internal live↔replay stoch consistency (PR-15), not Champion strategy stoch parity, and does not block attaching observe-only RTHI to a Champion soak.**

---

*Report generated 2026-07-20 — R2 parity pipeline audit.*
