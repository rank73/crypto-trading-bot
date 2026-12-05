# H-1001 — Final Rigorous Validation Report

| Field | Value |
|-------|--------|
| **Date (UTC)** | 2026-07-15 |
| **Foray status (2026-07-16)** | **CLOSED RESEARCH** — see `docs/decisions/H-1001_CLOSED.md` |
| **Live program** | **Champion soak** — see `docs/decisions/CHAMPION_PROGRAM_SPINE.md` (do not treat this kill as voiding Champion) |
| **Mission** | AGENTS.md — H-1001 Rigorous Validation Mission (Integrity-Frozen) |
| **Protocol** | `VPROTO-2026-07-15-H1001` (`crypto-trading-research/docs/validation/METRICS.md`) |
| **Hypothesis** | **H-1001** — integrity-frozen stoch minimal |
| **Config (frozen only)** | `experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml` |
| **Bot SHA** | `666d45ae1c69e42865f8374dc55f530c7421c698` |
| **Harness** | `tests/test_180day_backtest.py` + vectorized backtester |
| **Cost model** | `fee_rate = 0.001` / side (~0.20% RT break-even) |
| **Roles** | Lead Validation Engineer · Backtest Runner · Risk Guardian · Skeptic · Reporter |

---

## Executive decision

### **KILL** — no promotion-grade robust edge
### **CLOSED** — foray finished (2026-07-16); do not reopen this ID

| Outcome | Status |
|---------|--------|
| Full protocol completed on frozen H-1001 | **YES** |
| Integrity contract held on every reported trade | **YES** (100% next-open + trail OFF) |
| Promote to RISK_CLEARED / live capital | **NO** |
| Kill for promotion | **YES** |
| Inconclusive (blocked) | **NO** — protocol finished |

**One-line verdict:** Under honest measurement (trail off, next-open fills, fee 0.001), H-1001 posts **positive net PnL after costs on 3/3 walk-forward windows**, but **fails robustness bars** (regime concentration ≈89%+ in `low_vol_ranging`, median trade PnL negative, WF3 leave-top-3 negative). Risk Guardian + Skeptic: **BLOCK**. No edge claim for implementation.

Success criterion **(a)** met: full protocol + clear kill decision + all required stats.

---

## 1. Integrity contract proof (mandatory)

| Rule | Required | Observed |
|------|----------|----------|
| Trailing | OFF | **OFF** — exit mix has **0** trailing_stop; `trailing_params.enabled=false` on all trades |
| Closed-bar signals | true | Config + startup dump `CLOSED_BAR_SIGNALS_ONLY: True` |
| Entry fills | next open | **100%** trades `fill_mode=open` with `fill_meta`; `fill_bar_index = signal_bar_index + 1` on all 368 closed trades |
| Fees | 0.001 / side | Config + every trade `fee_rate` field |
| Startup param dump | required | Logged via `log_effective_integrity_params` (H-1001 / family `integrity_frozen_stoch_minimal_v1`) |

**Path fidelity vs prior broken re-runs:** Fresh trail-contaminated H-0001 path (≈63% trail, n≈725) is **not** this family. H-1001 restores the intended SL/TP/max_hold economic path.

---

## 2. Spec snapshot (frozen — no silent drift)

- Strategy: **stochastic only** (all regimes); IL / dynamic ensemble **off**
- Symbol: BTC/USDT · TF: **15m**
- Trail: **disabled** · `fill_mode: open` · `closed_bar_signals_only: true`
- Funding accrual: **on** · `max_hold_hours: 336`
- Book: **$10,000** paper · `fee_rate: 0.001`
- Watchlist: `[BTC/USDT]` only

---

## 3. OOS / walk-forward design

| Fold | Window | Role | Independence |
|------|--------|------|--------------|
| **WF1** | 2025-07-01 → 2025-12-31 | OOS vs 2026 narrative | Independent |
| **WF2** | 2026-01-01 → 2026-06-06 | Primary deep window | Independent |
| **WF3** | 2026-04-01 → 2026-06-06 | Thin stability slice | **Nested inside WF2** (disclosed) |

Data: `data/historical/BTCUSDT_1m.csv` resampled to 15m by harness.

Artifacts: `logs/H-1001_validation_20260715/H-1001_WF{1,2,3}.json` + trade CSVs + `H-1001_analysis.json`.

---

## 4. Primary results (net of fees)

| Fold | n | WR | Net PnL | Mean | Median | Leave-top-3 | Max DD (harness %) | Trail share |
|------|--:|---:|--------:|-----:|-------:|------------:|-------------------:|------------:|
| WF1 | 142 | 43.0% | **+$153.24** | +$1.08 | **−$1.00** | **+$29.07** | 0.85% | **0%** |
| WF2 | 171 | 45.0% | **+$316.35** | +$1.85 | **−$2.60** | **+$184.12** | 0.58% | **0%** |
| WF3 | 55 | 38.2% | **+$43.40** | +$0.79 | **−$2.61** | **−$95.24** | 1.08% | **0%** |
| **Pooled WF1+WF2** (indep.) | **313** | — | **+$469.59** | — | −$1.39 | +$334.93 | — | 0% |
| Pooled all (nested) | 368 | — | +$512.98 | — | −$1.66 | +$370.28 | — | 0% |

### Exit mix (intended path)

| Fold | stop_loss | take_profit | max_hold | trailing |
|------|----------:|------------:|---------:|---------:|
| WF1 | 55 | 27 | 60 | **0** |
| WF2 | 87 | 52 | 32 | **0** |
| WF3 | 26 | 13 | 16 | **0** |

### Bootstrap / Monte Carlo (trade resample, B=5000, seed=42)

| Pool | n | Net | P(PnL &lt; 0) | p5 | p50 | p95 |
|------|--:|----:|-------------:|---:|----:|----:|
| WF1+WF2 | 313 | +$469.59 | **0.24%** | +$200.85 | +$465.79 | +$755.29 |
| All nested | 368 | +$512.98 | **0.30%** | +$192.89 | +$516.56 | +$856.31 |

---

## 5. Regime breakdown

| Fold | low_vol_ranging PnL | Other regimes (net) | LVR share of **net** PnL |
|------|--------------------:|--------------------:|-------------------------:|
| WF1 | +$185.48 | −$32.24 | **>100%** (others net negative) |
| WF2 | +$282.90 | +$33.45 | **89.4%** |
| WF3 | +$55.23 | −$11.84 | **>100%** |

**Protocol bar:** if &gt;70% of PnL from one regime → **not robust**.  
**Result: FAIL** on all folds.

---

## 6. Buy-hold residual ($10k long BTC, fees 0.001/side)

| Window | BTC gross return | BH PnL (fees) | Strategy PnL | Residual (strat − BH) |
|--------|-----------------:|--------------:|-------------:|----------------------:|
| WF1 | −18.19% | **−$1,835** | +$153 | **+$1,989** |
| WF2 | −30.54% | **−$3,068** | +$316 | **+$3,385** |
| WF3 | −10.83% | **−$1,101** | +$43 | **+$1,144** |

**Interpretation:** Large positive residual vs crashing BTC is real but consistent with **selective long mean-reversion in ranges + not holding full beta**, not a durable multi-regime alpha engine. Residual alone does **not** clear the robust-edge bar.

---

## 7. Cost / slippage stress

| Fold | Base PnL | Fee ×2 | Fee ×3 | Slip ×2 | Slip ×3 |
|------|---------:|-------:|-------:|--------:|--------:|
| WF1 | +$153.24 | +$126.91 | +$100.58 | +$132.18 | +$111.11 |
| WF2 | +$316.35 | +$286.15 | +$255.95 | +$292.19 | +$268.03 |
| WF3 | +$43.40 | +$25.27 | +$7.15 | +$28.90 | +$14.40 |

Still positive under ×2/×3 fee and slip proxies — **not** the failure mode. Failures are **regime lock + winner concentration + median-negative trades**.

---

## 8. Protocol bar scorecard (promotion = robust edge)

| Bar | Result |
|-----|--------|
| Net PnL &gt; 0 on ≥2 **independent** windows after costs | **PASS** (WF1, WF2) |
| Pooled bootstrap P(PnL &lt; 0) &lt; 5% | **PASS** (0.24%) |
| Leave-top-3 still non-negative **or** clearly disclosed failure | **FAIL** on WF3 (−$95); WF1 only +$29 after leave-3 |
| Max equity DD ≤ 15% on $10k paper | **PASS** (≤1.1%) |
| Regime concentration &lt; 70% for “robust” | **FAIL** (LVR ≈89–100%+) |
| Buy-hold residual documented | **PASS** |
| Trial family + integrity freeze disclosed | **PASS** (H-1001 / 2026-07-15) |
| Exit mix not trail-dominated | **PASS** (0% trail) |
| Fill + closed-bar contract on sample | **PASS** (100%) |
| Median trade PnL ≥ 0 (skill narrative) | **FAIL** (all folds median &lt; 0) |
| n ≥ 100 for promotion claims | **PASS** pooled; WF3 alone thin (n=55) |

**Aggregate: NOT promotion-grade.**

---

## 9. Risk chamber (summary) — full memo: research `docs/risk/R-1001-h1001-no-robust-edge.md`

| Domain | Finding |
|--------|---------|
| Path / DD | Paper DD tiny (~1%); path dependency high (median loss; WF3 leave-top-3 deep red) |
| Tail | Worst trade ≈ −$26; clustered 3-trade ≈ −$61; gap-through stops not fully simulated |
| Regime | **Critical fragility** — edge lives in `low_vol_ranging` |
| Cost stress | Survives ×2–×3 fee/slip proxies |
| Overfit | Lineage from large prior campaign (max_hold 336, RAP, confidence tables); trial family disclosed |
| Operational | Dual path research vs live champion; **no integrity-frozen paper soak** confirmation |
| Beta | Residual vs BH ≠ multi-regime alpha |
| Sizing / ruin | Paper caps only; **no live capital** |

**Risk Guardian verdict: BLOCK** — not `RISK_CLEARED`.

---

## 10. Skeptic / Red Team (mandatory ≥5)

| # | Challenge | Outcome |
|---|-----------|---------|
| 1 | Is “edge” just LVR luck + avoided BTC crash? | **Accepted as blocker for robust label** |
| 2 | Does leave-top-3 kill the thin window? | **Yes** — WF3 −$95 after removing top 3 |
| 3 | Is the typical trade profitable? | **No** — medians −$1.00 / −$2.60 / −$2.61 |
| 4 | Does integrity freeze change the economics vs H1? | **No material change** — WF2 ≈ +$316 / 171t / 0 trail matches prior H1 story; integrity fixed measurement, not magic alpha |
| 5 | Would live regime mix match backtest? | **Unanswered / high transfer risk** — prior soak had 0 LVR closed trades |
| 6 | Multiple-testing debt from pre-H-1001 campaigns? | **Elevated residual** — disclosed family only partially cleans history |
| 7 | Is +3% on $10k over ~5 months economically meaningful after ops cost? | **Weak** — not ship-worthy alone |

---

## 11. Comparison to retired H-0001 / H1

| Metric | Prior H1 (legacy) | H-1001 integrity-frozen |
|--------|-------------------:|------------------------:|
| WF2 n / PnL | 171 / +$316.40 | 171 / **+$316.35** |
| WF2 exit mix | SL/TP/max_hold, 0 trail | SL 87 / TP 52 / max_hold 32, **0 trail** |
| WF2 median | −$2.60 | **−$2.60** |
| WF2 LVR PnL share | 89.5% | **89.4%** |
| Fresh broken re-run (pre-freeze) | trail ~63%, n=327, +$107 | **not this family** |

**Conclusion:** Integrity freeze **reproduces** the prior H1 economic path. That path was already rejected for promotion; H-1001 **does not reverse** that risk decision — it makes it honest and final under the new contract.

---

## 12. Status tags

| Entity | Status |
|--------|--------|
| H-1001 | `DEEP_VALIDATED` → **REJECTED for RISK_CLEARED / promotion** |
| Measurement integrity | **PASS** (contract held) |
| Economic robust edge | **FAIL / KILL** |
| Promotion shortlist | **empty** |

---

## 13. Artifacts

| Path | Contents |
|------|----------|
| `logs/H-1001_validation_20260715/H-1001_WF1.json` | WF1 full export |
| `logs/H-1001_validation_20260715/H-1001_WF2.json` | WF2 full export |
| `logs/H-1001_validation_20260715/H-1001_WF3.json` | WF3 full export |
| `logs/H-1001_validation_20260715/H-1001_analysis.json` | Fold summaries + BH |
| `logs/H-1001_validation_20260715/backtest_trades_*.csv` | Trade CSVs |
| research `docs/validation/V-1001-h1001-walkforward.md` | Deep validation write-up |
| research `docs/risk/R-1001-h1001-no-robust-edge.md` | Risk chamber |
| research `results/deep/V-1001-summary.json` | Machine summary |
| research `RESEARCH_LOG.md` | Session open/close |

---

## 14. What was **not** done (scope discipline)

- No new hypotheses, strategies, or multi-strat expansion  
- No other configs touched  
- No live capital / paper soak re-run required for this mission’s kill decision (absence of soak is a **transfer residual**, not a protocol blocker)  
- No parameter re-optimization  

---

## 15. Final statement

```
H-1001 VPROTO-2026-07-15-H1001 COMPLETE
Integrity: PASS (trail 0%, fill_mode open 100%, fee 0.001)
Economics: WF1 +$153.24 (n=142) | WF2 +$316.35 (n=171) | WF3 +$43.40 (n=55)
Bootstrap P(PnL<0) WF1+WF2 = 0.24%
Robustness: FAIL (LVR concentration, median<0, WF3 leave-top-3 <0)
Risk/Skeptic: BLOCK
Decision: KILL for promotion — no RISK_CLEARED edge
Promotion shortlist: []
```

**Mission status: COMPLETE under success criterion (a).**  
**STOP.**
