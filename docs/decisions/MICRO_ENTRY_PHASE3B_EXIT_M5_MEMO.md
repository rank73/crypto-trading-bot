# M5 Expectancy Skeptic Memo — Phase 3b Exit Overlay

| Field | Value |
|-------|--------|
| **Date** | 2026-07-16 |
| **Role** | M5 Quant Analyst & Expectancy Skeptic |
| **Program** | Micro Entry Research — Phase 3b (exit-only overlays on C0) |
| **Windows** | 60d / 90d · locked end-date **2026-07-08** |
| **Confidence** | **High** on dual-window fail & re-entry confound · **Medium** on whether *any* trail harvest survives entry-locked isolation |

**Upstream:** Phase 3 entry-only **PARKED** (`docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md`).  
**Evidence:** `logs/micro_entry_research/harness/exit_overlay/M3_EXIT_OVERLAY_REPORT.md` + cell JSON.  
**Isolation:** M4 harness-only **CLEAR** (`M4_ISOLATION_CHECK.md`) — not a promotion argument.

---

## Verdict

### **PARK** exit-overlay adoption and **block Phase 4**

| Decision surface | Call |
|------------------|------|
| Merge E1/E2/E3 to champion soak | **NO** |
| Unpark Phase 4 paper arm | **NO** |
| Claim dual-window fee-adjusted exit edge | **NO** |
| Kill entire exit research track | **NO** (not yet — isolation untested) |
| S2 dual-window (60d net ≥ 0 **and** 90d net ≥ 0) | **FAIL all arms** |

**Kill criteria not fully tripped** (60d nets are small reds, −$1 to −$7; `pct_tech_win` stays ≥30%). Scientific **proceed/unpark requires multi-window green** — veto adoption.

---

## Headline table (verified vs M3)

| Arm | 60d net | 90d net | n 60/90 | trail% | fee_drag 60/90 | mean_hold_h 60/90 | giveback_mean 60/90 | mfe_capture 60/90 |
|-----|--------:|--------:|---------|--------|----------------|-------------------|---------------------|-------------------|
| C0 | **−6.04** | +0.04 | 69 / 106 | 0% | 11.69 / 4.25 | 137 / 153 | 2.82 / 2.94 | **0.58 / 0.54** |
| E1 soft climb | **−1.25** | +12.83 | 316 / 482 | ~80% | **37.1** / 4.00 | 34 / 34 | 1.23 / 1.16 | 0.27 / 0.26 |
| E2 BE lock | **−6.96** | +19.01 | 494 / 783 | ~90% | n/a (gross≤0) / 4.31 | 20 / 19 | **0.57 / 0.54** | 0.35 / 0.32 |
| E3 tight climb | **−7.28** | **+37.57** | 389 / 615 | ~85% | n/a (gross≤0) / **1.85** | 25 / 26 | 0.90 / 0.78 | 0.43 / 0.42 |

All overlays **fail 60d net ≥ 0**. All beat C0 on 90d. That is a **window split**, not a dual-window pass.

---

## 1. Is the trail “edge” real — or re-entry / fee churn?

### 1.1 Capacity confound (dominant)

Overlays are **not** exit-only on a fixed trade set. Shorter holds free the single slot and multiply serial entries:

| Arm | 90d n vs C0 | 90d fees vs C0 | mean hold vs C0 |
|-----|------------:|---------------:|-----------------|
| E1 | **4.6×** (482 vs 106) | **2.7×** ($62 vs $23) | ~34h vs 153h |
| E2 | **7.4×** (783) | **4.0×** ($92) | ~19h |
| E3 | **5.8×** (615) | **3.2×** ($75) | ~26h |

Max concurrent ≈ 1 on C0 and overlays → mechanism is **serial re-entry after early trail exit**, not parallel capacity. Median inter-entry gap collapses (C0 mean gap ~18h → E2/E3 ~3h; gap &lt;6h: 71% → 86–92%).

**Conclusion:** 90d $ improvement cannot be attributed to “better exits on the same entries.” Most of the mass is **new trades that C0 never took** because C0 was still in a multi-day swing.

### 1.2 Fee load vs harvest quality

- Round-trip fee ≈ **0.20% of notional** (fee_rate 0.001 × 2); matches `fees_paid` aggregates.
- **60d fee_drag_ratio:** E1 **37×** gross (fees $44 on gross $1.2); E2/E3 **gross ≤ 0** so ratio undefined — fees monetize a non-positive gross book.
- **90d fee_drag_ratio:** E3 best at **1.85** (fees still &gt; reported gross in KPI definition); E1/E2 ~4.0–4.3, similar to C0’s 4.25 — but absolute fee **dollars** are 3–4× C0.
- Trail exits are **small $ winners**: E3 trail mean net ≈ **+$0.35**/trade; SL mean ≈ **−$3.0**. High WR (E3 87–89%) is **asymmetric scrap collection**, not improved payoff symmetry.

Giveback falls under trail (good path control) but **mfe_capture_ratio falls hard** vs C0 (0.54–0.58 → 0.26–0.43). Overlays cut extension left-tail giveback **and** abandon the fat right tail that funded C0 TP mass (+$221 TP on C0 60d vs trail +$132 on E3 60d, while SL still −$144).

### 1.3 Window decomposition (the skeptic’s knife)

Split 90d book at locked 60d start ≈ **2026-05-09** (same end **2026-07-08**):

| Arm | Early (&lt; May 9) net | Late (≥ May 9) net | Note |
|-----|---------------------:|-------------------:|------|
| C0 | **+7.22** | **−7.18** | Flat 90d is early wash + late red |
| E1 | **+26.14** | **−13.31** | 90d green = early only |
| E2 | **+39.10** | **−20.09** | same pattern, larger |
| E3 | **+53.73** | **−16.16** | best 90d still **late red** |

Implied “early-only” expectancy (90d − 60d trade-count delta) is strongly positive; **recent 60d expectancy is negative for every overlay**. Promoting E3 on +$37.57 / 90d without stating late-window **−$16** is the same cherry-pick pattern Phase 3 entry failed for (F3 90d +$184 / 60d −$181).

### 1.4 Trail PnL vs residual SL (exit mix)

On **60d**, trail book is profitable in isolation for all E-arms, but **SL + max_hold wipe trail harvest**:

| Arm 60d | Trail net | SL net | Total net |
|---------|----------:|-------:|----------:|
| E1 | +73.6 | −110.3 | **−1.3** |
| E2 | +114.1 | −127.3 | **−7.0** |
| E3 | +131.6 | −143.8 | **−7.3** |

Trail fires (80–91%) and is “working” as a mechanical exit. It does **not** produce dual-window fee-adjusted edge once stop-outs and re-entry churn are included.

### 1.5 Accounting note (do not over-read fee_drag)

Trade-level `net_pnl` / `gross_pnl` fields are **not** a clean `gross − fees_paid` identity in these exports (e.g. E3 90d: sum net +37.6, sum gross +40.4, sum fees +74.9). KPI `fee_drag_ratio` uses harness-reported gross vs fees as in M3. **Directionally:** fee notional load is real (~20 bps RT); **do not** invent net = gross − fees from these fields without a schema fix. Primary gate remains **fee-adjusted total net** from summary / KPI script.

---

## 2. Multi-testing / selection awareness

| Layer | Looks | Risk |
|-------|-------|------|
| Phase 3 entry | ≥4 families × 2 windows | Already failed multi-window; atlas + blacklists |
| Phase 3b exit | **3 exit cells × 2 windows** on same C0 stack | Max 90d cell (E3) is **argmax over 3** after prior failed program |
| Implicit tuning | Activation / trail / max_trail from path atlas priors | Soft 0.40% band doctrine pre-registered; still **multiple exit geometries** |

Family-wise error rate is elevated. A single +$37.57 on 90d E3 after many prior looks is **hypothesis generation**, not confirmatory evidence. Confirmatory bar remains: **pre-registered single arm, dual-window (or third holdout) green, with entry-locked control.**

---

## 3. What not to merge to champion soak

Do **not**:

1. Enable E1 / E2 / E3 trail overlays on `champion_bc72h_progress_dynamic` or soak yaml.
2. Launch Phase 4 paper soak for `micro_entry_exit_e*` (M4: status/ledger can still collapse onto champion namespace if mis-launched).
3. Cite E3 90d +$37.57 or “trail share ~85%” as validated exit edge without 60d red and re-entry ×5–7 caveat.
4. Treat higher WR (E3 ~88%) or lower giveback as expectancy proof — payoff asymmetry + fee churn dominate.
5. Re-enable trail on live champion by analogy to research arms (trail remains **default OFF** on champion doctrine).
6. Cherry-pick early-April overlay PnL or any single window after multi-cell search.
7. Merge “exit overlay configs” as economic upgrade until S2 dual-window passes **and** pure-exit isolation is green.

**Safe to keep (infra only):** harness cells, E1–E3 experiment yamls under research names, KPI scripts, M3 report — as artifacts, not production policy.

---

## 4. Recommended next scientific step (one action)

### **Entry-locked pure-exit ablation (same entries as C0)**

**Protocol (single pre-registered design):**

1. Fix the **C0 entry schedule** on the same locked windows (60d + 90d, end **2026-07-08**): entry timestamps / sides / sizes from C0 trades only.
2. Replay **only those entries** under one exit policy at a time: C0 swing vs **one** candidate trail (prefer **E1** as least-red 60d, or E3 if pre-registered before looking — do not pick after seeing isolation results).
3. **Forbid re-entry** until that position exits under the tested policy; do not allow the 5–7× serial book.
4. Gate: dual-window fee-adj net ≥ 0 **and** improvement vs C0 on **both** windows on the **matched** set; report Δnet, Δfees, giveback, mfe_capture, exit mix.
5. If entry-locked trail loses or fails dual-window → **KILL** overlay adoption for this champion entry stack (exit harvest was capacity illusion).  
   If it passes → only then consider a **third holdout window** or purged walk-forward before any soak discussion.

**Why this and not “another trail knob”:** M3 already showed trail fires and 90d ranks E3 &gt; E2 &gt; E1; the open scientific question is **identifiability** (exit vs re-entry), not more activation/trail grid search.

---

## 5. Disposition summary

| Item | Status |
|------|--------|
| S2 dual-window | **FAIL** (all arms 60d red) |
| Trail instrumented / fires | Yes (E1–E3 80–91%; C0 0%) |
| Pure exit edge identified | **No** — confounded by re-entry × fees |
| 90d overlay “wins” | **Early-window concentrated**; late window red |
| Phase 4 | **Blocked** |
| Champion soak | **Untouched** (M4 healthy); **do not** attach overlays |
| Next | **Entry-locked C0-entry replay** (one trail arm, dual window) |

---

## One-line north star update

> **Soft trail overlays on C0 unlock serial re-entry and 90d early-window scrap, not dual-window-stable exit edge; fee drag and late-window reds veto soak — park adoption; isolate pure exit next.**

---

## Artifact index

| Item | Path |
|------|------|
| M3 harness report | `logs/micro_entry_research/harness/exit_overlay/M3_EXIT_OVERLAY_REPORT.md` |
| M4 isolation | `logs/micro_entry_research/harness/exit_overlay/M4_ISOLATION_CHECK.md` |
| Cell JSON | `logs/micro_entry_research/harness/exit_overlay/{c0,e1,e2,e3}_*.json` |
| Phase 3 entry park | `docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md` |
| This memo | `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` |
| Charter | `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` |
