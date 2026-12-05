# M5 Expectancy Skeptic Memo — Phase 3b-2 Entry-Locked Pure Exit

| Field | Value |
|-------|--------|
| **Date** | 2026-07-16 |
| **Role** | M5 Quant Analyst & Expectancy Skeptic |
| **Program** | Micro Entry Research — Phase 3b-2 (entry-locked pure-exit ablation) |
| **Windows** | 60d / 90d · locked end **2026-07-08** |
| **Entries** | C0 fixed: n=69 (60d) / n=106 (90d) · **no re-entry** |
| **Confidence** | **High** on KILL pure soft-trail overlay adoption · **High** on re-entry confound · **High** on dual-window fail · **Medium-High** on broader micro-exit track disposition for this stack |

**Upstream:**
- Phase 3 entry-only **PARKED** — `docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md`
- Phase 3b free-harness exit overlay **PARKED** (re-entry confound untested) — `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md`
- Isolation evidence — `logs/micro_entry_research/harness/exit_overlay/entry_locked/M3_ENTRY_LOCKED_REPORT.md`

**Promotion:** **NOT done.** Champion soak / live yaml / paper soak untouched.

---

## Verdict

### **KILL pure soft-trail overlay adoption on the C0 / champion entry stack**

| Decision surface | Call | Confidence |
|------------------|------|------------|
| Merge E1 / E2 / E3 to champion soak | **NO — KILL** | **High** |
| Claim dual-window fee-adjusted pure-exit edge | **NO** | **High** |
| Free-harness 90d overlay “wins” as exit edge | **Rejected** (re-entry confound **confirmed**) | **High** |
| S2 dual-window (60d net ≥ 0 **and** 90d net ≥ 0) on matched entries | **FAIL all arms** | **High** |
| Broader soft-trail / micro-trail exit track on this stack | **KILL** adoption; **PARK** further trail-knob search as primary program | **Medium-High** |
| Phase 4 paper arm / micro_entry soak | **Blocked** | **High** |
| Write program final disposition | **YES** — `MICRO_ENTRY_RESEARCH_FINAL.md` with **PARK / KILL** | **High** |

**Why this upgrades prior PARK → KILL:** Phase 3b M5 correctly refused to kill the exit track until pure-exit isolation. That experiment is done. On the **exact C0 entry set**, trails fire early, convert multi-day TP mass into fee-floor scrap, and **no arm passes dual-window**. The open scientific question (exit vs re-entry) is answered: **it was re-entry capacity, not pure-exit edge.**

---

## Headline table (entry-locked — verified vs M3)

| policy | 60d net | 90d net | n | Δ vs C0 60/90 | Dual-window | vs free-harness claim |
|--------|--------:|--------:|--:|---------------|-------------|----------------------|
| C0 baseline | **−6.04** | **+0.04** | 69 / 106 | 0 / 0 | control | baseline |
| E1 soft_climb | **+5.40** | **−6.91** | **same** | +11.44 / −6.95 | **FAIL** | free-harness 90d green was re-entry |
| E2 be_lock | **−8.03** | **−7.60** | same | −1.99 / −7.65 | **FAIL** | both windows red locked |
| E3 tight_climb | **−17.27** | **−8.84** | same | −11.23 / −8.89 | **FAIL** | free-harness E3 90d **+$37** was re-entry |

**Instrument checks (M3):** n exact lock on all cells; trail fires (E1 60/95 of 69/106; E2/E3 ~93–96%); one-trade manual 1m path matches script.

---

## 1. Reconcile free-harness 90d “wins” — re-entry confound **confirmed**

### 1.1 n collapse is the proof

| Regime | E1 n 90d | E2 n 90d | E3 n 90d | C0 n 90d |
|--------|---------:|---------:|---------:|---------:|
| Free-harness | 482 | 783 | 615 | 106 |
| Entry-locked | **106** | **106** | **106** | 106 |

Free-harness overlay books were **4.6×–7.4×** C0 trade count via serial re-entry after early trail. Entry-locked forces **same n** → free-harness $ mass was mostly **trades C0 never took** while still holding multi-day swings.

### 1.2 Headline “wins” invert or vanish under lock

| Claim (free-harness) | Entry-locked truth |
|----------------------|--------------------|
| E3 90d **+$37.57** | E3 90d **−$8.84** (Δ −$8.89 vs C0) |
| E2 90d **+$19.01** | E2 90d **−$7.60** |
| E1 90d **+$12.83** | E1 90d **−$6.91** |
| E1 least-red 60d free (**−$1.25**) | E1 60d **+$5.40** (only single-window green; **fails 90d**) |

**Conclusion:** Free-harness 90d overlay profits are **not** pure-exit edge. They are **capacity / re-entry expectancy** under a different trade set. Once entries are fixed, soft trails destroy C0 TP mass and leave fee-dominated scrap (manual E3 example: trail net ~+$0.12 vs C0 TP ~+$16).

### 1.3 Mechanism (unchanged, now identified)

- Trail arms fire on **87–96%** of locked trades — instrument is live.
- Mean hold collapses (~22–24h E1 vs C0 ~137–153h).
- Tech-win % drops (~33% E1 vs C0 ~57–59% under script fav% path) — more frequent small closes, not better expectancy.
- Hard SL still hits residual losers; TP almost never (E1: 4 TP / 69–106; E2/E3: 0 TP).

Giveback control without right-tail capture is **not** an edge on this swing-entry geometry.

---

## 2. S2 dual-window — **FAIL** (entry-locked confirmatory gate)

M5 confirmatory gate (Phase 3b memo §4): **dual-window fee-adj net ≥ 0** **and** **improvement vs C0 on both windows** on the matched entry set.

| Arm | 60d net≥0 | 90d net≥0 | 60d Δ>0 | 90d Δ>0 | Pass |
|-----|-----------|-----------|---------|---------|------|
| E1 | YES | **NO** | YES | **NO** | **FAIL** |
| E2 | NO | NO | NO | NO | **FAIL** |
| E3 | NO | NO | NO | NO | **FAIL** |

- **E1 60d green is not a promote:** single window after multi-policy search; fails 90d; fails dual-window rule; selection-aware prior (E1 was “least red” free-harness 60d).
- **E2 / E3** fail **both** windows on absolute net and vs C0.
- Prior free-harness S2 also failed (all 60d red). Isolation did **not** rescue any arm; it **killed** the 90d rescue narrative.

**Kill criteria (scientific):** pre-registered isolation said: *if entry-locked trail loses or fails dual-window → **KILL** overlay adoption for this champion entry stack.* **Tripped.**

---

## 3. What not to merge to champion

Do **not**:

1. Enable E1 / E2 / E3 (or any soft-trail activation/trail/max_trail band tested here) on `champion_bc72h_progress_dynamic` or soak yaml.
2. Treat free-harness E3 90d +$37, E2 +$19, E1 +$13 as validated exit research wins.
3. Treat entry-locked E1 60d +$5.40 as partial success or staged promote.
4. Launch Phase 4 paper soak for `micro_entry_*` / `micro_entry_exit_e*`.
5. Re-enable production trail by analogy (“atlas said MFE clears 0.2–0.4%”).
6. Merge further trail-knob grids on C0 entries hoping a nearby % band dual-windows — **primary hypothesis falsified**; more knobs without a new pre-registered design is multi-testing theater.
7. Cherry-pick any single window (locked 60d E1, free 90d E3, early free-harness subwindow).
8. Cite trail fire-rate or WR as expectancy proof.

**Safe to keep (infra / artifacts only):** `scripts/entry_locked_pure_exit.py`, entry-locked JSON, free-harness cells, research yamls under research names, KPI scripts, M3 reports — **not** production policy.

**Champion doctrine:** trail remains **default OFF**; swing SL/TP geometry remains the soak baseline unless a **new** program with independent thesis and holdout design is opened.

---

## 4. Multi-testing / selection awareness (final)

| Layer | Looks | Status |
|-------|-------|--------|
| Phase 3 entry | ≥4 families × 2 windows | PARK — no dual-window cell |
| Phase 3b free exit | 3 trail arms × 2 windows | PARK — 60d fail; 90d confounded |
| Phase 3b-2 locked | **same 3 arms** × 2 windows, fixed n | **KILL** — dual-window fail; 90d wins gone |

Program has exhausted: (1) regime entry filters on swing exits, (2) soft-trail overlays with free re-entry, (3) pure soft-trail on fixed C0 entries. **No dual-window fee-adj edge** at any layer that is admissible for soak.

E1’s locked 60d green is **argmax-ish residual** after many looks — not confirmatory.

---

## 5. Program-level recommendation

### **Write `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` with PARK/KILL — do not open Phase 4**

| Program thread | Disposition |
|----------------|-------------|
| Entry-only micro filters (knob2/3/4, regime×side blacklists as economic upgrade) | **PARK / do not promote** (Phase 3 M5) |
| Soft-trail exit overlay on C0 / champion stack | **KILL adoption** (this memo) |
| Broader “micro trail harvest” as primary fix for this stack | **KILL** as current research bet; **PARK** indefinite knob search |
| Phase 4 paper / soak | **Blocked** |
| Champion soak | **Untouched; leave alone** |

### Optional next research (only if a **new** charter is opened — not a continuation of “try another trail %”)

These are **out of scope for merging** until a separate pre-registered design with dual-window + holdout:

1. **Different exit family** than soft % trail (e.g. time-stop, structure stop, partial scale) with entry-locked protocol from day one — *not* another 0.15–0.50 trail grid on C0.
2. **Path-conditioned entry** (forward-labeller features at signal time) with purged multi-window CV — Phase 3 already said coarse regime×side is non-stationary.
3. **Accept C0 flat/near-flat** on locked windows as the honest soak baseline; stop spending cycles on micro overlays that fail isolation.

**Recommended immediate action:** finalize the program memo; freeze micro_entry experiment configs as historical; no further soft-trail ablation on this stack without a new written thesis.

---

## 6. Disposition summary

| Item | Status | Confidence |
|------|--------|------------|
| S2 dual-window (entry-locked) | **FAIL** all E1/E2/E3 | **High** |
| Pure soft-trail edge on C0 entries | **Not found** | **High** |
| Free-harness 90d overlay wins | **Re-entry confound** | **High** |
| Trail instrument fires | Yes (87–96% locked) | **High** |
| E1 60d single-window green | **Not promote** | **High** |
| Overlay → champion merge | **KILL** | **High** |
| Entry-only playbook soak | **PARK** (prior) | **High** |
| Phase 4 | **Blocked** | **High** |
| Broader micro-exit track on this stack | **KILL adoption / PARK endless search** | **Medium-High** |
| Next doc | **`MICRO_ENTRY_RESEARCH_FINAL.md`** | **High** |

---

## Caveats (do not weaken the KILL)

1. **Fee convention vs C0 export:** locked sim uses `net = gross − 2×fee_rate×notional`; C0 `net_pnl` accounting can differ (funding, fees separate). Rankings among E-arms and dual-window **sign of simulated sum_net** are primary; absolute Δ vs C0 is directional.
2. **No funding** in pure-exit sim — second-order vs trail-vs-TP gap.
3. **SL/TP from regime yaml**, not frozen trade-level prices — minor path mismatch possible; not enough to reverse E2/E3 dual red or E1 90d red.
4. **BUY = short** in C0 geometry — applied consistently in M3.

None of these caveats restore dual-window pass or resurrect free-harness 90d as pure-exit evidence.

---

## One-line north star (program)

> **Entry-locked isolation killed soft-trail as pure-exit edge: free-harness 90d wins were re-entry capacity; dual-window fails on fixed C0 entries — KILL overlay adoption on this stack; park the micro program and write final disposition — do not soak.**

---

## Artifact index

| Item | Path |
|------|------|
| M3 entry-locked report | `logs/micro_entry_research/harness/exit_overlay/entry_locked/M3_ENTRY_LOCKED_REPORT.md` |
| Entry-locked runner | `scripts/entry_locked_pure_exit.py` |
| Locked cell JSON | `logs/micro_entry_research/harness/exit_overlay/entry_locked/{c0,e1,e2,e3}_*.json` |
| Free-harness M3 | `logs/micro_entry_research/harness/exit_overlay/M3_EXIT_OVERLAY_REPORT.md` |
| Phase 3 entry park | `docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md` |
| Phase 3b exit park | `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` |
| **This memo** | `docs/decisions/MICRO_ENTRY_PHASE3B2_ENTRY_LOCKED_M5_MEMO.md` |
| Recommended next | `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` (**to write**) |
