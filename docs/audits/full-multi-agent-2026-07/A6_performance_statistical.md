# A6 — Performance & Statistical Validation

**Agent:** A6 (Performance & Statistical Validation)  
**Campaign:** full-multi-agent-2026-07  
**Audit date:** 2026-07-14  
**Depth:** v0.1 (artifacts + existing artifacts; no offline harness re-run)  
**Primary subject:** Live champion soak ledger vs H1 gold standard (171t / +$316.40 / 45% WR)  
**Secondary:** Sacred `max_volume` ledger; research-stack edge claims  

> **Hierarchy amendment (2026-07-14):** Champion Soak is the **single source of truth for live economics** and the only arm that matters for promotion/edge. H1 harness is the offline gold standard to beat/explain. **Sacred is comparator/reference only** (multi-market, different regimes, known issues) — **never peer or gold standard**. Sacred tables below are contextual only and **do not** affect the promotion verdict. GRC/micro/RTHI = exploratory.  

**Trusted sources:**
- `logs/paper_status/ledger/champion_closed_trades.jsonl` (27 rows, `_seq` 1–27)
- `logs/paper_status/ledger/champion_ledger_summary.json`
- `logs/paper_status/champion_status.json` (snapshot ~2026-07-14T12:10Z)
- `logs/paper_status/ledger/sacred_closed_trades.jsonl` (58 rows)
- H1 / WF: `logs/simplification/wf_wf2_2026h1_minimal.json`, `walkforward_summary.md`, `d2_h1_exit_diagnosis.md`, `monte_carlo_summary.md`, `ablation_decision.md`, `lane3_decision.md`
- Prior narrative: `docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md`

**Method note:** All soak stats recomputed from ledger JSONL (not session counters). H1 numbers taken from canonical WF2 / D2 exit diagnosis (funding ON, max_hold 336h). Offline full re-run deferred to **v0.2**.

---

## Top summary (read this first)

| Verdict | Detail |
|---------|--------|
| **Soak does not validate H1 edge** | n=27 closed, exit mix dominated by trailing/purge (70%), **0 stop_loss / 0 max_hold**; only 3 TP (11%). H1 is SL 51% / TP 30% / max_hold 19%. |
| **Sample size fail** | 27 ≪ edge bar **100–150** trades. Even post-contamination subset is n≈9–12. **Cannot claim skill vs luck.** |
| **PnL is path-concentrated** | Closed +$27.98; **3 TP exits = +$26.22 (93.7% of realized)**. Mean +$1.04/trade looks positive but **median −$0.32** and t≈1.7 (p≈0.10) — not significant. |
| **Contamination material for validity, not for headline sum** | Jul 7–8 trailing incident: 13 closes, **−$5.05**; all purges: 5 closes, **+$7.58**. Net contamination ≈ +$2.5 on sum, but **destroys exit-path fidelity** and inflates n with ghost re-closes. |
| **Regime mismatch vs H1 edge source** | H1: **89.5% PnL in `low_vol_ranging`**. Soak closed: **0 low_vol_ranging**; 21/27 `bear_trend`, 2 `bear_chop`, 4 `unknown`. Live book is long-only BTC in `bear_trend`. |
| **H1 research edge: weak-to-moderate, path-dependent** | WF 3/3 positive after max_hold 336; MC pooled P(PnL&lt;0)=0.5%; but **single-window promotion**, WF3 thin (+$38 / 55t), **89.5% PnL concentration**, max_hold hyperparameter recovered WF1. **Overfit risk: high.** |
| **Research-only claims** | IL ablation **$0 delta** (S0≡S1). Sacred multi-asset hybrid is **not** the live champion economic subject. |
| **Working hypotheses (ordered)** | (H1) **execution/exit distortion masks true path**; (H2) **path-dependent edge** (low_vol_ranging only); (H3) **no durable edge** after costs/regimes once sample is honest. |

**Promotion stance (economic):** **Do not promote** on soak economics. Ops may be healthy; **edge not validated**. Need ≥100 clean SL/TP/max_hold closes under post-fix config, multi-regime coverage, and funding accrual visible on ledger.

---

## 1. Soak ledger stats (champion, trusted JSONL)

**Config arm:** `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Cumulative soak start:** 2026-07-04T21:59Z  
**Session start (current process lineage):** 2026-07-07T16:39Z  
**Snapshot:** 2026-07-14T12:10Z — `closed_trades=27`, `realized_pnl=$27.9825`, `uPnL≈−$16.4`, equity≈$10,011.5, DD 0.16%, kill switch OFF, equity drift $0  
**Fee model (status):** `fee_rate=0.001`, break-even move 0.2% RT  
**Funding on ledger:** all closed rows `funding_paid=0.0`; status `funding_paid_cumulative=0.0` (see A6-007)

### 1.1 Headline closed-trade economics

| Metric | Value |
|--------|------:|
| n (ledger rows) | **27** |
| Wins / losses | 11 / 16 |
| Win rate | **40.7%** |
| Sum net PnL | **+$27.9825** |
| Mean PnL / trade | **+$1.036** |
| Median PnL / trade | **−$0.321** |
| Min / max | −$3.288 / +$9.035 |
| Std (sample, ≈) | **$3.16** |
| SE (mean) | **$0.61** |
| **t-stat (H0: mean=0)** | **≈1.70** (df=26) |
| Two-sided p (approx) | **≈0.10** — **not significant at 5%** |
| Share of PnL from top-3 (all TP) | **+$26.22 / $27.98 = 93.7%** |
| Side mix | **100% long** (0 short; shorts disabled in rejections) |
| Symbols | BTC-only |

**Expectancy (net after recorded fees where present):** +$1.04/trade.  
**Interpretation:** Positive mean is **almost entirely three TP winners**. Median is negative. Distribution is right-skewed; mean expectancy is **not** a robust description of the typical trade.

### 1.2 Exit-reason mix (soak)

| Exit reason | n | % | Sum PnL | Mean PnL |
|-------------|--:|--:|--------:|---------:|
| **trailing_stop** | 14 | 51.9% | **−$7.73** | −$0.55 |
| **stale_restored_purge** | 5 | 18.5% | **+$7.58** | +$1.52 |
| **take_profit** | 3 | 11.1% | **+$26.22** | +$8.74 |
| **manual_close** | 3 | 11.1% | +$0.13 | +$0.04 |
| **slot_release** | 2 | 7.4% | +$1.78 | +$0.89 |
| **stop_loss** | **0** | 0% | — | — |
| **max_hold** | **0** | 0% | — | — |
| **Total** | 27 | 100% | +$27.98 | +$1.04 |

**Canonical H1 exits (SL/TP/max_hold) share of soak closes:** **3/27 = 11.1%** (TP only).  
**Non-economic / ops exits (trailing + purge + manual + slot):** **24/27 = 88.9%**.

### 1.3 Hold hours (where present)

| Subset | n with hold_hours | Range | Notes |
|--------|------------------:|-------|-------|
| Incident trailing (Jul 7–8) | 13 | 0–16.7h | Most **&lt;0.3h** (churn / mis-trail) |
| Post-fix trailing (`:26`) | 1 | 26.87h | Single longer trail loss −$2.68 |
| Take profit | 3 | 29.2–44.3h | Legitimate hold scale vs H1 multi-day |
| Purge / manual / slot | many null | — | Hold not recorded |

H1 mean hold (funding-ON pre–max_hold 139t run): **~212h**; with max_hold 336, max_hold exits average ~354h (D2 diagnosis). Soak holds are **orders of magnitude shorter** except the 3 TPs.

### 1.4 Regime mix (closed ledger / status)

| Regime | n | PnL | WR (status) |
|--------|--:|----:|------------:|
| bear_trend | 21 | +$24.38 | 38.1% |
| bear_chop | 2 | +$6.45 | 100% (both early purges) |
| unknown | 4 | −$2.85 | 25% |
| **low_vol_ranging** | **0** | — | — |
| high_vol_chaos | 0 | — | — |

Open book (5 legs at snapshot): all **long BTC `bear_trend`**, ages ~38–61h, max_hold remaining ~275–298h, aggregate uPnL **negative** (~−$16).

### 1.5 Bootstrap / significance (n allows only rough)

With n=27 and extreme skew:

- Resampling without replacement of ranks: probability of observing mean ≥$1 is driven by whether the three TP legs are drawn.
- Leave-three-out (remove all TPs): remaining 24 trades sum **+$1.77**, mean **+$0.07**, WR **8/24 = 33%**.
- **Conclusion:** result is **not bootstrap-stable**. Formal bootstrap CI deferred to v0.2 script; qualitative conclusion is sufficient for v0.1: **insufficient evidence of edge**.

### 1.6 Trade rate vs H1 plausibility band

| Source | Window | Trades | Rate |
|--------|--------|-------:|-----:|
| H1 harness | ~157d (Jan1–Jun6) | 171 | **~1.09 / day** |
| Soak cumulative | ~9.6d (Jul4–14) | 27 | **~2.8 / day** |

Elevated rate is consistent with **trailing churn + purge/restart artifacts**, not with H1 SL/TP cadence. D2 band (0.3×–3× H1 over 7d) was already stressed early; current rate remains high vs H1.

---

## 2. H1 gold standard (economic target)

**Artifact class:** WF2 2026H1 minimal / champion harness, funding ON, max_hold 336h  
**Window:** 2026-01-01 → 2026-06-06  
**Canonical headline:** **171 trades, 45.0% WR, +$316.40**, max_drawdown field **0.576** (same units as status `drawdown_pct` style — sub-1% equity DD on $10k paper scale)

### 2.1 H1 exit mix & economics

| Exit | n | % | Role |
|------|--:|--:|-----|
| stop_loss | 87 | **50.9%** | Frequent small-to-medium losses |
| take_profit | 52 | **30.4%** | Large winners; dominate PnL |
| max_hold | 32 | **18.7%** | Forced rotation; improved SL% vs uncapped |
| trailing | 0 | 0% | Not part of H1 economic path |

| Metric | H1 | Soak |
|--------|---:|-----:|
| n | 171 | 27 |
| WR | 45.0% | 40.7% |
| Sum PnL | +$316.40 | +$27.98 |
| Expectancy $/trade | **+$1.85** | +$1.04 |
| PnL / calendar day | ~$2.02 | ~$2.91 (short, noisy) |
| Max DD (artifact) | 0.576 | 0.164 (live status; open book not closed-path DD) |
| SL share | 50.9% | **0%** |
| TP share | 30.4% | 11.1% |
| max_hold share | 18.7% | **0%** |
| trailing share | 0% | **51.9%** |
| purge share | 0% | **18.5%** |

### 2.2 H1 regime economics (path dependence)

| Regime | n | PnL | PnL share |
|--------|--:|----:|----------:|
| **low_vol_ranging** | 103 | **+$283.02** | **89.5%** |
| bear_trend | 37 | +$24.41 | 7.7% |
| bear_chop | 16 | +$9.29 | 2.9% |
| high_vol_chaos | 15 | −$0.32 | −0.1% |

**Critical:** Soak has **not sampled the regime that produces ~90% of H1 edge**. Live closed PnL in `bear_trend` (+$24) is coincidentally similar to H1 `bear_trend` (+$24) but **not comparable** (different exit mix, n, and contamination).

### 2.3 Walk-forward / hold-out (research, funding ON + max_hold 336)

| Fold | Window | n | WR | PnL | Comment |
|------|--------|--:|---:|----:|---------|
| WF1 | 2025-07-01→2025-12-31 | 142 | 43.0% | +$153.47 | Recovered vs funding-ON uncapped (−$8) **by max_hold 336** |
| **WF2 / H1** | 2026-01-01→2026-06-06 | 171 | 45.0% | **+$316.40** | Promotion window |
| WF3 held-out | 2026-04-01→2026-06-06 | 55 | 38.2% | **+$38.04** | Thin; **regressed** vs hold-off (+$115) |

Monte Carlo (pooled 368 minimal trades, 2000 bootstraps): median PnL ~$507, 5th pct +$181, **P(PnL&lt;0)=0.5%** — **research-only**; pool stitches folds after policy selection (see §7 overfit).

### 2.4 Cost stack on research path

| Cost layer | Evidence | Impact |
|------------|----------|--------|
| Fees | fee_rate 0.001 RT BE 0.2% | Built into harness PnL |
| Funding ON | H1 139t funding drag ~**$11** (3.6% of gross) pre–max_hold | Material but not lethal on H1 |
| max_hold 336 | H1 **+$316** vs hold_off **+$291**; WF1 flip −$8→+$153 | **Policy choice that defines “champion”** |
| Slippage C0–C2 | H1 stays positive at 0.08–0.25% | Non-monotonic trade sets |

---

## 3. Exit mix & economics: soak vs H1 (head-to-head)

```
H1 economic engine:   frequent SL  +  larger TP  +  timed max_hold rotation
Soak realized path:   trailing churn + restart purges + 3 TPs + ops/manual
```

| Dimension | Match? | Evidence |
|-----------|--------|----------|
| Exit taxonomy | **FAIL** | H1 three-way SL/TP/max_hold vs soak trailing/purge dominant |
| Hold-time distribution | **FAIL** | H1 tens–hundreds of hours vs soak often minutes (incident) |
| Regime sampling | **FAIL** | No `low_vol_ranging` closed PnL on soak |
| Side balance | **FAIL** | H1 has shorts; soak shorts disabled (20 short rejections in status) |
| Fee model | Partial | fee_rate 0.001 present on later rows; early incident rows incomplete fee fields |
| Funding | **FAIL / unknown** | Ledger funding always 0 despite ages that should accrue |
| PnL sign | Weak pass | Both positive, but soak positive is **3-trade artifact** |
| Expectancy magnitude | Weak | Soak $1.04 vs H1 $1.85; **not comparable under different exit laws** |

**Finding:** Paper soak is **not running the H1 economic experiment** on closed trades. Even if process health is A-grade, **closed-path fidelity is F** (consistent with Jul 9 diagnostic).

---

## 4. Sample size vs edge bar (100–150)

| Dataset | n | vs 100–150 bar | Significance stance |
|---------|--:|----------------|---------------------|
| Soak full ledger | 27 | **FAIL** (−73 to −123) | Insufficient |
| Soak post-trailing-fix closes (`closed_at` ≥ 2026-07-08T09:35) | 12 | **FAIL** | Insufficient |
| Soak “H1-like” exits only (TP+would-be SL/max_hold) | 3 | **FAIL** | Toy sample |
| H1 single window | 171 | **PASS count** | Borderline for multi-regime claims; **regime-skewed** |
| WF3 held-out | 55 | **FAIL** | Thin; +$38 not robust |
| Pooled MC 368 | 368 | PASS count | **Selection-contaminated pool** |

**A6-002 (P1):** Live champion **cannot** meet the audit edge bar until **≥100 clean** SL/TP/max_hold round-trips accumulate under trailing-off, no-purge-dominated conditions. Current pace of *legitimate* H1-like exits is ~3 TPs in ~10 days → **months** of soak required if max concurrent stays low and shorts stay off.

---

## 5. Contaminated windows — quantified impact

### 5.1 Jul 7–8 trailing incident (P0 fixed in config; ledger permanent)

| Item | Value |
|------|------:|
| Rows | **13** (`_seq` 3–15), all `trailing_stop` |
| Net PnL | **−$5.047** |
| Fraction of closes | 13/27 = **48.1%** |
| Typical hold | minutes to &lt;1h (plus two ~16h restored trails) |
| Mechanism (Jul 9 diag) | Decimal-as-percent trailing + trail on restored legs |

### 5.2 Purge / restore contamination

| Item | Rows | Net PnL |
|------|-----:|--------:|
| Early purge Jul 7 (`:1`, `:2`) | 2 | +$6.451 |
| Jul 9 legacy purge (`:4`) | 1 | −$3.288 |
| Later purges (`:18`, `:22`) | 2 | +$4.420 |
| **All `stale_restored_purge`** | **5** | **+$7.583** |

Purges are **ops accounting events**, not strategy exits. Positive purge PnL **must not** be counted as edge.

### 5.3 Duplicate / ghost closes (n inflation)

- `BTC/USDT:3` appears **3×** (trailing ×2 + slot_release)
- `BTC/USDT:4` appears **3×** (trailing ×2 + purge)
- Several rows with `entry_timestamp` null/`None`/empty and `regime=unknown`

**Effective unique economic journeys &lt; 27.** Counting 27 as independent trials **overstates** sample size.

### 5.4 Net contamination on sum vs on validity

| Lens | Contaminated PnL contribution | Validity impact |
|------|------------------------------:|-----------------|
| Trailing incident | −$5.05 | High — wrong exit law |
| All purges | +$7.58 | High — non-strategy |
| Net of both | **+$2.53** | Headline sum almost unchanged; **inference destroyed** |
| Pre-fix window (`_seq` 1–15) | **+$1.40** | Churn + purge |
| Post-fix window (`_seq` 16–27) | **+$26.58** | Dominated by **3 TPs (+$26.22)** |

**A6-003 (P1):** Contaminated windows do **not** reverse the sign of total PnL, but they **invalidate** using soak closed stats as a test of H1. Flag, segment, and **do not** pool into edge claims.

### 5.5 Manual + slot_release

| Reason | n | PnL | Note |
|--------|--:|----:|------|
| manual_close | 3 | +$0.13 | Ops intervention; not H1 path |
| slot_release | 2 | +$1.78 | Capacity rotation; fee-aware |

Exclude from pure strategy expectancy in v0.2.

---

## 6. Sacred ledger contrast (secondary)

**Arm:** sacred / `max_volume.yaml`  
**Ledger:** 58 closed, realized **+$47.28** (summary), multi-symbol **BTC/ETH/SOL**, mixed long/short  
**Not BTC-only champion; not S4 stoch-minimal.**

### 6.1 Sacred exit mix (from JSONL tally)

| Exit | n | ≈% |
|------|--:|---:|
| stop_loss | 19 | 32.8% |
| trailing_stop | 18 | 31.0% |
| take_profit | 15 | 25.9% |
| stale_restored_purge | 6 | 10.3% |
| max_hold | 0 | 0% |

### 6.2 Sacred vs champion soak vs H1

| Metric | H1 champion research | Champion soak | Sacred soak |
|--------|---------------------:|--------------:|------------:|
| n | 171 | 27 | 58 |
| PnL | +$316 | +$28 | +$47 |
| Universe | BTC 15m | BTC | Multi-asset |
| SL present | Yes | **No** | Yes |
| TP present | Yes | Sparse | Yes |
| trailing | No | Dominant | Large share |
| purge | No | Yes | Yes |
| Strategy stack | stoch-minimal | stoch-minimal | max_volume hybrid |

**Sacred is a better structural match to “SL/TP exist” than champion soak**, but:

- Different config/universe → **not a substitute validation** of champion H1.
- Still polluted by trailing + purge (~41% of exits).
- Sample 58 still **below** 100–150 bar for multi-asset noise.
- Rough WR ~30–35% (TP-driven wins vs many −5% SL); expectancy ~**+$0.82**/trade on headline sum — **not** comparable to H1 $1.85 BTC path.

**A6-006 (INFO/P2):** Sacred is useful as **ops/multi-strat witness**, not as champion edge proof.

---

## 7. Research-stack edge claims (label: research-only)

### 7.1 Claims with evidence

| Claim | Label | Evidence | Audit stance |
|-------|-------|----------|--------------|
| H1 harness +$316.40 / 171t / 45% WR | **Research gold standard** | WF2 JSON + D2 diagnosis + paper≡harness parity note | Accept as **backtest/harness** truth for that window/config |
| Paper engine ≡ harness on H1 | Research parity | `paper_soak_summary.md` D2.2 | Engineering parity ≠ live soak path fidelity |
| IL **$0** delta | **Research-only** | Ablation S0≡S1 on H1 window | Live champion correctly strips IL; **no live IL edge to claim** |
| Upstream proxies hurt | Research-only | S2 +$18 vs S0 | Justifies strip; not soak-validated |
| Multi-strat no lift post-strip | Research-only | S2≡S4 | Justifies stoch-only |
| RAP territory widen helps | Research-only | S6 −$72 vs S4 | Config inheritance risk if RAP changes |
| Funding ON necessary | Research policy | Lane3 / funding drag | Soak ledger shows **$0 funding** — policy not evidenced live |
| max_hold 336 sweet spot | Research policy | ABL-001 table | **Tuned** to WF1 recovery; WF3 weakened |
| MC P&lt;0 = 0.5% | Research-only | `monte_carlo_summary.md` | Overstates confidence post-selection |

### 7.2 Ablation IL $0 (explicit)

From `logs/simplification/ablation_decision.md`:

- S0 (reference) 124t / $309.50  
- S1 (IL off) 124t / $309.50  
- **Δ = $0.00**

**A6-008 (INFO):** Any narrative that “intelligence layer adds edge” on the **live champion path** is unsupported. IL remains a **research-stack** feature with **null H1 ablation delta** on the simplification path.

### 7.3 Sacred / full hybrid research PnL

WF sacred rows (walkforward_summary): WF1 +$406 / 652t, WF2 +$401 / 768t, WF3 +$316 / 274t — **higher trade count, different system**. Label **research-only / secondary**; do not mix with champion soak economics.

---

## 8. Overfitting risks of H1 promotion (single-window champion)

| Risk factor | Severity | Evidence |
|-------------|----------|----------|
| Champion selected on **same window** used as gold standard (2026H1) | **High** | S4 ablation window = H1; WF2 = H1 |
| **89.5% PnL** in one regime | **High** | low_vol_ranging concentration |
| **max_hold 336** chosen because it **rescues WF1** and lifts H1 | **High** | ABL-001: hold_72/168 destroy PnL; 336 “sweet spot” |
| WF3 **weakens** under promoted hold policy | **Med-High** | +$115→+$38 under hold_336 |
| Strategy tags in trade log multi-name despite stoch-only yaml | **Med** | D2 diagnosis artifact quirk — muddy attribution |
| Slippage non-monotonic (C2 &gt; C0 sometimes) | **Med** | Path dependence / discrete trade-set changes |
| Shorts in H1 research vs shorts **disabled** in soak | **High for transfer** | Live rejects shorts; H1 expectancy includes short legs |
| Live regime labels / detect_regime vs harness 4-state | **Med** | soak_vs_h1_regime_compare |
| No true nested hold-out after final policy freeze | **High** | Policy freeze after seeing WF1/WF3 outcomes |

**A6-005 (P1):** Treat H1 +$316 as **optimistic upper bound on a favorable path**, not as unbiased estimate of live forward edge. Required before economic promotion:

1. Frozen config → **new OOS window** never used in ABL/WF selection.  
2. Regime-stratified expectancy with **minimum n per regime**.  
3. Shorts policy aligned (either re-enable in research parity run with shorts off, or re-enable live).  
4. Exit-law parity (SL/TP/max_hold only) on soak.

---

## 9. Working hypotheses (edge ontology)

### H-A6-1 — Execution / exit distortion masks true path (**primary for soak**)

**Claim:** Live closed trades do not implement H1 exit dynamics; therefore soak cannot falsify or confirm H1 edge.  
**Support:** 0 SL, 0 max_hold, 52% trailing, 19% purge; Jul 7–8 incident; restore/ghost duplicates; funding $0 on ledger; shorts off.  
**Prediction if true:** After durable trailing-off + restore fixes + no purge pollution, exit mix should converge toward SL/TP/max_hold and expectancy toward H1 **conditional on regime**.  
**Severity:** P1 for edge validity.

### H-A6-2 — Path-dependent edge (regime-conditional skill)

**Claim:** Positive expectancy exists mainly in `low_vol_ranging` (H1 89.5% PnL); other regimes ~flat.  
**Support:** H1 regime table; soak currently in bear_trend without low_vol sample; bear_trend H1 only +$24 / 37t.  
**Prediction if true:** Extended soak in non-low_vol regimes stays ~0 expectancy even with perfect exits; edge appears only when live regime distribution matches H1.  
**Severity:** P1 for promotion; implies **regime gate or sizing**, not blanket “champion always on.”

### H-A6-3 — No durable edge after honest costs / selection control

**Claim:** Apparent H1 edge is selection + hyperparameter + single-window artifact; true forward mean ≈ 0 after fees/funding/slippage.  
**Support:** WF3 thin; max_hold tuning; median soak trade negative; t-stat soak ~1.7; concentration of research PnL; MC on selected pool.  
**Prediction if true:** Clean OOS and clean soak both fail edge bar (expectancy ≤0 or insignificant at n≥150).  
**Severity:** P1 strategic — Phase 2 should be designed to **kill** this hypothesis, not assume edge.

**Ranking for v0.1:** **H-A6-1 ≫ H-A6-2 > H-A6-3** as explanation of *current soak vs H1 gap*. H-A6-3 remains open for *true long-run edge* and is the correct **null** for Phase 2.

---

## Findings register

### A6-001 — Soak exit mix incompatible with H1 economic path  
- **Severity:** P1  
- **Component:** Live champion closed-path / exit engine  
- **Claim:** Soak does not reproduce H1 SL/TP/max_hold economics.  
- **Evidence:** Ledger exit mix §1.2 vs H1 §2.1; Jul 9 diagnostic exit fidelity F.  
- **Impact on edge validity:** **Blocks** any claim that paper soak confirms champion edge.  
- **Hypothesis / recommendation:** Prioritize exit-path fidelity (H-A6-1); gate promotion on ≥N SL+TP+max_hold closes with trailing &lt;10%.  
- **Confidence:** high  
- **Cross-refs:** Jul 9 E-P0/E-P1; scope freeze exit-fidelity weakness  

### A6-002 — Sample size inadequate vs 100–150 edge bar  
- **Severity:** P1  
- **Component:** Statistical validation  
- **Claim:** n=27 (effective independent &lt;27) cannot establish edge.  
- **Evidence:** §1, §4; t≈1.7; 93.7% PnL in 3 trades.  
- **Impact:** Any “+ $28 proves edge” narrative is false.  
- **Recommendation:** Continue soak for count + quality; report expectancy only on clean subset; v0.2 power analysis.  
- **Confidence:** high  

### A6-003 — Contamination (trailing Jul 7–8 + purge) invalidates pooled soak inference  
- **Severity:** P1  
- **Component:** Ledger / ops incidents  
- **Claim:** Contaminated rows must be segmented; net PnL impact small (+$2.5) but validity impact large.  
- **Evidence:** §5 quantified tables.  
- **Impact:** Pooled WR/expectancy are **biased estimators** of strategy skill.  
- **Recommendation:** Maintain contamination flags in ledger analytics; exclude from edge tests.  
- **Confidence:** high  
- **Cross-refs:** Jul 9 E-P0; scope freeze contaminated windows  

### A6-004 — H1 edge is regime-concentrated / path-dependent  
- **Severity:** P1  
- **Component:** Research champion economics  
- **Claim:** ~90% of H1 PnL from `low_vol_ranging`; soak has 0 closed trades in that regime.  
- **Evidence:** D2 exit diagnosis; soak regime mix §1.4.  
- **Impact:** Transfer of H1 expectancy to current market regime **unsupported**.  
- **Recommendation:** Regime-conditional reporting; optional size-down outside low_vol; map live labels↔harness labels.  
- **Confidence:** high  
- **Cross-refs:** H-A6-2; soak_vs_h1_regime_compare  

### A6-005 — Overfitting / single-window promotion risk on H1  
- **Severity:** P1  
- **Component:** Research selection process  
- **Claim:** Champion policy (esp. max_hold 336) and S4 selection overfit to windows used for decisions.  
- **Evidence:** §8; ABL-001 WF1 rescue; WF3 regression; same H1 window for ablation + gold standard.  
- **Impact:** H1 +$316 is **not** an unbiased OOS estimate.  
- **Recommendation:** Frozen-config true OOS; pre-registered metrics; no further hold-cap retuning without nested validation.  
- **Confidence:** med-high  

### A6-006 — Sacred ledger is secondary and non-transferable to champion  
- **Severity:** P2 / INFO  
- **Component:** Sacred soak  
- **Claim:** +$47 / 58t multi-asset hybrid does not validate BTC stoch-minimal H1.  
- **Evidence:** §6 exit mix & universe mismatch.  
- **Impact:** Avoid cross-arm PnL aggregation in exec summaries.  
- **Confidence:** high  

### A6-007 — Funding accrual not visible on soak closed ledger  
- **Severity:** P2 (P1 if funding truly off despite config)  
- **Component:** Economic realism / funding  
- **Claim:** All champion closed rows and status cumulative funding = $0 while positions hold multi-day and research assumed funding ON.  
- **Evidence:** JSONL `funding_paid`; status `funding_paid_cumulative`; research funding drag ~$11 on H1 139t.  
- **Impact:** Live expectancy may be **optimistic** vs research cost stack, **or** funding path broken.  
- **Recommendation:** A5/A1 verify funding wiring on paper path; A6 v0.2 recompute with forced funding.  
- **Confidence:** med  

### A6-008 — Research IL edge claim is null on simplification path  
- **Severity:** INFO  
- **Component:** Intelligence layer (research-only)  
- **Claim:** IL contributes $0 on H1 ablation path; live champion correctly omits it.  
- **Evidence:** ablation_decision S0≡S1.  
- **Impact:** Do not cite IL as live edge source.  
- **Confidence:** high  

### A6-009 — Soak mean expectancy statistically fragile  
- **Severity:** P1  
- **Component:** Inference  
- **Claim:** Mean +$1.04 with median −$0.32 and t≈1.7 is not significant; remove 3 TPs → ~flat.  
- **Evidence:** §1.1, leave-three-out.  
- **Impact:** Prevents economic promotion on current data.  
- **Confidence:** high  

### A6-010 — Open-book MTM must not be counted as closed-path edge  
- **Severity:** P2  
- **Component:** Status interpretation  
- **Claim:** uPnL ≈ −$16 partially offsets closed +$28; equity ≈ +$11.5 is mark-to-market, not realized skill.  
- **Evidence:** champion_status equity identity.  
- **Impact:** “We’re green” narratives overstate closed-loop proof (Jul 9 made same point with opposite uPnL sign).  
- **Confidence:** high  

### A6-011 — Shorts disabled changes the economic object vs H1  
- **Severity:** P2  
- **Component:** Policy / parity  
- **Claim:** H1 includes short legs; soak rejects shorts (20 `short_trading_disabled`).  
- **Evidence:** status rejection_reason_counts; H1 trade sides SHORT/LONG.  
- **Impact:** Even perfect long-only soak is a **different strategy** than H1 headline.  
- **Recommendation:** Produce long-only H1 harness baseline for apples-to-apples (v0.2 optional harness).  
- **Confidence:** high  

### A6-012 — Research MC / pooled WF overstates confidence  
- **Severity:** P2  
- **Component:** Statistical methodology  
- **Claim:** P(PnL&lt;0)=0.5% on 368 pooled trades ignores selection and fold dependence.  
- **Evidence:** monte_carlo_summary; policy chosen using WF outcomes.  
- **Impact:** Inflated confidence in Phase-1 research memos.  
- **Recommendation:** Block-bootstrap by fold; report fold-wise; pre-register.  
- **Confidence:** med-high  

---

## 10. Edge bar scorecard (audit criteria)

| Criterion | Bar | Champion soak | H1 research | Pass? |
|-----------|-----|---------------|-------------|-------|
| Net expectancy after costs | &gt;0 with realism | +$1.04 fragile; funding $0 | +$1.85 (fees+funding+hold policy) | Soak **NO**; H1 **conditional** |
| WF / hold-out stability | All folds robust | N/A live | 3/3 &gt;0 but WF3 thin | **Partial** |
| n for significance | ~100–150 | 27 | 171 (one window) | Soak **NO**; H1 count **yes**, OOS **weak** |
| Max DD realism | Credible path | 0.16% status (short life) | 0.58 field | **Insufficient soak history** |
| Exit-path fidelity | Match research law | **Fail** | Self-consistent | Soak **NO** |

**Overall economic validation grade (v0.1):** **D / fail** for live champion soak; **C+ / provisional** for H1 research (positive but overfit- and path-risked).

---

## 11. Recommended v0.2 work (not done)

1. Scripted bootstrap + block-bootstrap on H1 trade CSV and clean soak subset; publish CI.  
2. Long-only H1 harness re-run (shorts forced off) for parity with soak policy.  
3. Funding-on verification on paper path; recompute soak with accrued funding.  
4. Regime-label mapping table live↔harness; re-attribute soak.  
5. Power calculation: days-to-N under current fill rate for SL/TP/max_hold only.  
6. Optional full offline harness re-run of frozen champion yaml on H1 + new OOS (post-2026-06-06 if data exists).

---

## 12. Artifact index

| Path | Role |
|------|------|
| `./logs/paper_status/ledger/champion_closed_trades.jsonl` | Primary soak trades |
| `./logs/paper_status/champion_status.json` | Live snapshot, regime_pnl, fees |
| `./logs/paper_status/ledger/sacred_closed_trades.jsonl` | Secondary sacred |
| `./logs/simplification/wf_wf2_2026h1_minimal.json` | H1 171t gold |
| `./logs/simplification/d2_h1_exit_diagnosis.md` | H1 exit×regime |
| `./logs/simplification/walkforward_summary.md` | WF1/2/3 |
| `./logs/simplification/monte_carlo_summary.md` | Research MC |
| `./logs/simplification/ablation_decision.md` | IL $0, S4 |
| `./logs/simplification/lane3_decision.md` | max_hold 336 |
| `./docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md` | Prior E2E |

---

## 13. Top summary (final)

1. **Live champion soak (n=27, +$27.98, 40.7% WR) does not validate H1 (+$316 / 171t / 45% WR).** Exit laws differ radically; 0 SL and 0 max_hold on soak.  
2. **Sample size fails the 100–150 bar**; mean expectancy is **not statistically significant** (t≈1.7) and **93.7% of PnL is three TP trades**.  
3. **Jul 7–8 trailing (−$5.05) and purges (+$7.58)** are validity-destroying contamination with small net sum impact — flag, don’t pool.  
4. **H1 research edge is real on its window but path-dependent** (89.5% low_vol_ranging) and **promotion-overfit-risky** (max_hold tuned; WF3 thin; same window selection).  
5. **IL = $0** on ablation path (research-only). Sacred multi-asset +$47 is secondary, not champion proof.  
6. **Hypotheses:** (1) execution distortion masks path; (2) regime-conditional edge; (3) no durable edge — Phase 2 must be powered to decide among these.  
7. **Economic promotion: NO.** Ops health ≠ edge validation.

---

*End of A6 v0.1 — Performance & Statistical Validation*
