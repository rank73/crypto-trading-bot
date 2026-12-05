# RTHI → Champion fit — consolidated investigation

**Date:** 2026-07-20  
**Question:** With weeks of RTHI witness data, is RTHI a great addition to Champion soak?  
**Agents:** R1 event quality · R2 parity pipeline · R3 promotion ladder  
**Evidence:** Live opportunities Jul 5–20 + offline corpus (~80k events) + research_gates BC-3..BC-8 (2026-07-09)

---

## Executive answer

### **Soft advisory only — not a great *economic* addition today**

| Integration level | Recommendation |
|-------------------|----------------|
| Keep RTHI witness running (parallel) | **Yes** — cheap, healthy, data-rich |
| Wire into Champion **trading** (veto / boost / entries) | **No** (not yet) |
| Log-only co-event tags on Champion | **Optional**, low risk |
| Capital sleeve / Track B | **Blocked** (BC-6 fail) |

RTHI is a solid **opportunity perception** instrument. Weeks of live jsonl prove the sensor works. They do **not** prove that acting on those events (or filtering Champion by them) improves expectancy. Offline Track B sims **underperform Champion** on holdouts (H4 −$149, Sharpe CI below Champion on 3/3 windows).

---

## 1. Event quality (R1) — weeks of data

### Live witness (≈16 days, **1,158** events)

| Type | n | Notes |
|------|--:|-------|
| rsi_approach_os | 356 | High volume; live meta≈analog |
| stoch_recovery_cross | 349 | Dual-OS deliberately incomplete — noise for control |
| stoch_partial_setup | 248 | Borderline offline |
| intrabar_flush | 88 | Best offline type |
| regime_local_mismatch | 45 | Spam re-log risk |
| volume_green_shoot | 39 | Small n |
| intrabar_bounce | 33 | Mild offline |

Live has **zero forward trades** (by design). Analog/bucket WR on the event is a **prior**, not a realized soak outcome.

### Offline corpus (~80k, 4h long mark-to-close)

| Type | WR / mean (summary) | Call |
|------|---------------------|------|
| **intrabar_flush** | WR ~0.52, mean +0.07% | Strongest |
| intrabar_bounce @ trend | ~0.50 / +0.09 | Mild |
| stoch_partial @ trend | ~0.51 / +0.05 | Borderline |
| stoch_recovery_cross | ~0.44 | **Noise for control** |
| regime_local_mismatch | ~0.43, bulk of corpus | **Noise bulk** |

**Critical calibration failure:** high `analog_wr` / `meta_edge` is **anti-calibrated** (top decile worse; Spearman ≈ −0.02).  
→ **Do not** boost Champion confidence from “high analog WR” alone.

### Safe use of event quality

| Do | Don’t |
|----|-------|
| Observe co-occurrence of Champion entry + `intrabar_flush` | Hard-veto Champion on RTHI alone |
| Shadow tags for 60d A/B | Trust stoch_recovery as dual-OS “almost signal” |
| Soft mult only after A/B (flag default off) | Track B from witness without BC-6 |

Full tables: [R1_event_quality.md](./R1_event_quality.md)

---

## 2. Parity pipeline (R2) — why `parity_passed=0`

### Root cause: **mostly “not scored,” not a real FAIL**

| Observation | Explanation |
|-------------|-------------|
| `parity_passed=0` and `drift=0.0` | Skip path hard-codes drift 0; Prometheus maps `status=="pass"` only → **skipped → 0** |
| Cron still says “PASS” | Exit 0 on skip; operator language lies |
| What parity actually is | RTHI live jsonl stoch K/D vs **RTHI MUE replay** on **last closed 15m bar** |
| What it is **not** | Match to Champion soak stoch, or economic go-live |

Example: 2026-07-20 daily check skipped with `no_stoch_anchor` (no opportunity on that exact bar). Grafana shows FAIL.

When scoring *does* run, some days show large K/D drift (RTHI live↔replay fidelity debt) — still **not** a Champion trade gate.

### Severity for “add to Champion”

**Low / non-blocking** for observe-only. Fix later for dashboard honesty (PASS/FAIL/SKIP ternary). Do **not** treat red parity as “RTHI broken for research value.”

Full: [R2_parity_pipeline.md](./R2_parity_pipeline.md)

---

## 3. Promotion checklist (R3) — without unfreezing Track B

### Research gates (capital authority)

| Gate | Result | Meaning |
|------|--------|---------|
| BC-3 corpus | **PASS** | Multi-year events exist |
| BC-5 meta-label | **PASS** | Research feature ok |
| BC-7 leakage | **PASS** | Audit clean |
| BC-8 parquet | **PASS** | Packaging ok |
| **BC-6 Track B vs Champion** | **FAIL 0/3** | **Blocks capital** |
| BC-9 (info) | FAIL 1/3 | Temporal instability |

BC-6 detail: all three holdouts fail robust pass (`sharpe_ci_below_champion`); H4 total PnL **−149 USDT** on 675 Track B trades.

### Ladder (do not skip steps)

| Level | Name | Status now | Needs |
|-------|------|------------|-------|
| **L0** | Witness observe | **GO** (current) | Keep entries_blocked + Track B frozen |
| **L1** | Champion **log-only** co-tags | Optional | Trade set **identical**; tags for analysis only |
| **L2** | Soft filter (veto/boost) | **Blocked** | 60d A/B on Champion trades + lift; kill switch |
| **L3** | Capital sleeve / Track B | **Blocked** | BC-6 pass or equivalent robust OOS |

Weeks of live opportunity jsonl **sustain L0** and can feed L1 tagging. They are **not enough** for L2/L3.

Full: [R3_promotion_checklist.md](./R3_promotion_checklist.md)

---

## Direct answer: “Great addition to Champion soak?”

### What “addition” means matters

| Meaning | Verdict |
|---------|---------|
| Keep running RTHI **beside** Champion (current) | **Yes — good** |
| Feed RTHI **into Champion decision path** now | **No — not great yet** |
| Use RTHI as **equity / second arm** | **No — BC-6 fails** |
| Optional **shadow flags** on Champion logs | **Reasonable next step** if cheap |

### Why not “great economic add” yet

1. **No live realized edge** — witness has zero trades by design; weeks of events ≠ weeks of PnL.  
2. **Offline Track B loses to Champion** on holdouts (BC-6).  
3. **Analog/meta scores mis-calibrated** — high analog WR is not a green light.  
4. Best offline type (`intrabar_flush`) is a **conditional co-occurrence** candidate, not a standalone strategy proven on Champion’s path.  
5. Champion already has dual-TF micro, capacity policy, selector — RTHI must beat that bar as *incremental* information.

### Why keep RTHI running

- Cheap continuous **market understanding** stream  
- Corpus + analog index already built  
- Safety rails work (zero entries, daily audit PASS)  
- Can support future L1 tagging and offline hypothesis work without touching Champion PnL  

---

## Recommended plan (owner)

1. **Do nothing to Champion economics.**  
2. **Keep RTHI witness + exporter** as today.  
3. **Optional L1:** write co-event tags when Champion emits a signal and RTHI has recent `intrabar_flush` (or other types) within ±N minutes — **logs only**.  
4. After ≥60d of tagged Champion trades, A/B:  
   - baseline Champion  
   - counterfactual with soft mult / veto  
   Promote only if lift is real.  
5. **Do not** unfreeze Track B until BC-6 (or a re-spec’d gate) passes.  
6. **Optional ops fix:** Grafana parity ternary SKIP (R2) — independent of Champion.

---

## One-line summary

**RTHI is a healthy research sensor with weeks of useful *perception* data; it is not yet a proven *control* layer for Champion soak, and capital integration remains correctly frozen.**
