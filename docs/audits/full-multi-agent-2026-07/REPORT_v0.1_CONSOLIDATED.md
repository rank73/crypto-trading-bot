# Full Multi-Agent Audit — Consolidated Progress Report v0.1

**Date:** 2026-07-14  
**Orchestrator:** Lead auditor (this session)  
**Repo / branch:** `crypto-trading-bot-clean` / `integration/transition-post-batch2`  
**Depth:** Broad map + high-severity findings (v0.1). Deep dives deferred to v0.2.  
**Agents:** A1–A7 complete (independent parallel reviews + orchestrator cross-check)

| Artifact | Path |
|----------|------|
| Scope freeze | `01_SCOPE_FREEZE.md` |
| Per-agent reports | `A1_…` … `A7_…` (~3.2k lines total) |
| This report | `REPORT_v0.1_CONSOLIDATED.md` |

---

## 0. Executive verdict

| Ranked goal | Grade | One-line |
|-------------|-------|----------|
| **1. Engineering / ops robustness** | **C+ / mixed** | Equity identity & multi-layer risk gates are real strengths; **exit/restore fidelity and signal/policy parity with H1 are not**. |
| **2. Edge robustness** | **D / fail for promotion** | Soak **does not** validate H1; n=27 too small; PnL path-concentrated; exit mix ≠ H1; statistical significance absent. |

**Bottom line:** The bot is a serious paper-trading system with genuine infrastructure work, but **what is running live is not the S4 “stoch-minimal” story you may think it is**, and **closed-trade economics are not yet a valid test of the H1 research edge**. User intuition largely holds: **risk gates strong; exit fidelity and post-cost economic validation weak**.

**Promotion stance:** **Do not promote** on current soak economics. Fix P1 engineering issues first; then accumulate ≥100 clean SL/TP/max_hold closes under post-fix config before edge claims.

---

## 1. Scope labels (how to read findings)

### Binding hierarchy (user amendment 2026-07-14)

> **Champion Soak is the single source of truth for live economics.**  
> It is the **only** system that matters for **promotion** and **edge** decisions.

| Rank | System | Role |
|------|--------|------|
| **SOLE PRIMARY** | **Champion Soak** (`paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`) | Live economics SOT; promotion gate |
| **Offline gold** | **H1 harness** (2026-01-01→2026-06-06, 171t / +$316.40 / 45% WR) | Research baseline to beat/explain — not a live process |
| **Secondary comparator** | **Sacred** (`max_volume.yaml`) | Reference only — **not peer, not gold standard** |
| **Exploratory** | GRC bear spot, micro capacity v2, RTHI witness, etc. | Out of promotion scope |
| **Research-only** | Hybrid IL / dyn ensemble / upstream stack | Offline research; never mix into champion promotion |

**Why Sacred is never a peer:** (1) multi-market vs Champion BTC-only 15m, (2) different regimes, (3) its own known issues. Sacred PnL/WR/exit mix must **not** be ranked head-to-head against Champion for promotion.

| Label | Subject |
|-------|---------|
| **live-champion** | Champion soak yaml + champion ledger + (offline) H1 harness baseline |
| **sacred-comparator** | Sacred only — secondary/reference |
| **research-only** | Hybrid IL stack + other exploratory soaks |
| **both** | Shared infrastructure (fixes may help many arms; **success criteria still Champion**) |

**Offline economic gold standard:** H1 harness — **not** Sacred.  
**Trusted live source:** Champion ledger JSONL. **Suspect:** session counters, Grafana gauges, `rejection_rate_pct`.

*Note on v0.1 A6 sacred table:* included for reference only; **does not** affect promotion verdict. Later analyses must not elevate Sacred to peer status.

---

## 2. Live reality snapshot (orchestrator re-measure 2026-07-14)

### Running processes

| Arm | Config | Role |
|-----|--------|------|
| **Champion** | `…bc72h_progress_soak_dynamic_guards.yaml` | **SOLE PRIMARY — live economics SOT** |
| Sacred | `max_volume.yaml` | Secondary comparator only (flawed for direct compare) |
| Other soaks | GRC bear spot, micro capacity v2, RTHI witness | Exploratory only |

### Champion economics (ledger-trusted)

| Metric | Value |
|--------|------:|
| Closed trades (JSONL) | **27** |
| Realized PnL | **+$27.98** |
| WR | **40.7%** (11W / 16L) |
| Mean / median PnL | **+$1.04 / −$0.32** |
| t-stat (mean=0) | **≈1.70** (p≈0.10) — not significant |
| Open positions | 5 (all long BTC) |
| Equity / DD / kill | ~$10,011 / 0.17% / OFF |
| Equity drift | **$0** (status ≡ ledger) |

### Exit mix — soak vs H1 (cross-validated)

| Exit | Soak n | Soak % | H1 (canonical) |
|------|-------:|-------:|----------------|
| trailing_stop | 14 | 52% | ~0% |
| stale_restored_purge | 5 | 19% | n/a (ops) |
| take_profit | 3 | 11% | ~30% |
| manual_close | 3 | 11% | n/a |
| slot_release | 2 | 7% | n/a |
| **stop_loss** | **0** | **0%** | **~51%** |
| **max_hold** | **0** | **0%** | **~19%** |

**PnL concentration:** 3 TP trades = **+$26.22 (93.7% of realized)**. Leave-3-out: remaining 24 trades ≈ **+$1.77** total.

**Trailing dates:** 13 closes Jul 7–8 (incident, −$5.05) + **1 more trailing_stop on 2026-07-13** (−$2.68). Jul 9 claim “no trailing since Jul 8” is **falsified**.

**Regimes (closed):** bear_trend 21, unknown 4, bear_chop 2, **low_vol_ranging 0**. H1 PnL was ~**89.5% low_vol_ranging** — regime universe mismatch.

**Strategies on ledger:** mostly `Weighted_Vote(long=1.0)` — not pure “stochastic” labels.

---

## 3. Architecture map (live-champion primary path)

```
main.py
  → strategy_factory (strategy_preset: stoch_rsi_ens → Stochastic + RSI)
  → StrategyManager (HMM live regime + selector + weighted vote)
  → live pre-execution filters
       freshness → emit-once → cooldown → confidence
       → anti-chase → micro_confirmation → short ban → entry guards (caps/scale-in/slot_release)
  → execution_helpers sizing / regime SL-TP meta
  → harness_execution_bridge (process_execute_trades + mark-to-market)
  → soak ledger + status_snapshot + watchdog
```

**Sacred secondary:** multi-strategy volume baseline, independent process.  
**Research secondary:** `vectorized_backtester` + IL / dyn ensemble / rich tables — largely **not** on live champion path (`intelligence_layer.enabled: false`).

---

## 4. Cross-validated high-severity findings

Findings below were **independent across agents** and **re-checked by the orchestrator** against config/ledger/code where noted. Severity uses shared P0–P3 scale.

### P1 cluster — must fix before trusting soak as economic evidence

| ID | Label | Claim | Evidence | Agents |
|----|-------|-------|----------|--------|
| **X-001** | live-champion | **Champion is not pure S4 stoch-only.** Live preset is **`stoch_rsi_ens`** (stoch+RSI + weighted vote + ensemble vote requirements in bear_chop). Naming (`paper_stoch_minimal_*`) is misleading. | YAML `strategy_preset: stoch_rsi_ens`; ledger strategies `Weighted_Vote`; A3 path map | A3, A1, orch |
| **X-002** | live-champion | **Signal/policy path ≠ H1 harness path.** Execution-helpers parity can be ON while signal birth, live-only filters (micro, ensemble vote, dynamic guards), and continuous MTM still diverge from H1. | A1 dual generators; A3 live filter stack; A5 continuous 60s MTM vs bar exits | A1, A3, A5 |
| **X-003** | both | **`trailing_params_from_trade` defaults `enabled=True` when freeze missing.** Config global trailing OFF is insufficient if trade dict lacks freeze or engine↔harness strips params. | `execution_helpers.py:1748–1773` default `True`; ledger trailing on **2026-07-13** post-fix | A1, A4, A5, A7, orch |
| **X-004** | live-champion | **Restore / engine-only closes drop trailing freeze & SL/TP fidelity.** Opens risk re-enable trail; engine-only closes (slot/purge/manual) desync harness book. | A1-004, A5-003/004; Jul 9 L-P1 still open | A1, A5 |
| **X-005** | live-champion | **Exit mix does not implement H1 economics.** 0 SL, 0 max_hold across 27 closes; 89% non-canonical exits. | Ledger recompute (orch + A6) | A5, A6 |
| **X-006** | live-champion | **Soak sample fails edge bar.** n=27 ≪ 100–150; mean not significant; median negative; 93.7% PnL from 3 TPs. | A6 stats + orch | A6 |
| **X-007** | live-champion | **Regime mismatch vs H1 edge source.** H1 dominated by `low_vol_ranging`; soak closed has **0** such trades. | A6 regime table; ledger | A6 |
| **X-008** | both | **Next-open fill / mid-bar signal integrity risks.** H1 fill mode claimed in docs/config but fill path uses close; live stoch uses **forming** 15m bar (`current_bar_only=True`). | A2-001/002 | A2 |
| **X-009** | live-champion | **Funding ON in config but 0 funding on all 27 ledger rows.** Either holds too short, path skips accrual on many close types, or measurement gap. | Ledger `funding_paid=0`; A5-005 | A5, A6 |
| **X-010** | live-champion | **Ops metrics not promotion-grade.** Session closed counters zeroed on restore; Prometheus `*_total` as gauges; rejection_rate can exceed 100%. | A7; status metrics `rejection_rate_pct=4100` sample | A1, A7 |
| **X-011** | live-champion | **Factory/YAML param wiring gaps.** Stoch OS/OB from YAML may not reach live strategy objects (cold defaults); RAP territory widen needs `per_candle_regime` often missing on live birth → **H1 RAP edge may be idle on paper**. | A3-002/003 | A3 |

### P2 cluster — material quality gaps

| ID | Label | Claim |
|----|-------|-------|
| **X-012** | live-champion | Dual Kelly / sizing paths (adapter vs harness fractions; “Kelly” often fixed-fraction). |
| **X-013** | live-champion | Harness path skips some `RiskManager.check_risk_limits` gates (caps live elsewhere — still a dual-path smell). |
| **X-014** | live-champion | All-long BTC concentration by design (shorts disabled) — regime-tail risk. |
| **X-015** | live-champion | Micro confirmation “close alignment” can pass incorrectly on open-time stamps; incomplete-bar stoch. |
| **X-016** | live-champion | Watchdog may archive sacred status on champion HALT; Grafana vs watchdog equity thresholds disagree. |
| **X-017** | both | Config/name explosion (`stoch_minimal` vs `stoch_rsi_ens`); arm collapse to `champion` ledger prefix. |
| **X-018** | research-only | H1 promotion overfit risk: single primary window, max_hold 336 tuned to rescue WF1, thin WF3, PnL concentrated in one regime. |
| **X-019** | research-only | IL ablation $0 on champion lineage path (S0≡S1) — complex hybrid stack not helping *this* live path. |

### P0

**No active P0 capital-safety failure identified** in paper mode. Historical trailing incident was P0 and is **partially** mitigated by config `trailing_stop.enabled: false`, but **X-003** means residual trail re-activation remains a **latent P0-class bug** if freeze missing.

---

## 5. Strengths (confirmed)

| Strength | Label | Evidence |
|----------|-------|----------|
| Multi-layer pre-trade gates | live-champion | freshness, cooldown, conf, anti-chase, micro, short ban, same-side caps, slot release — binding in practice (A4) |
| Kill-switch equity identity | live-champion | Post-fix harness expected equity; DD from economic equity; live DD tiny, kill OFF; drift $0 (A4, A7) |
| Ledger as source of truth | live-champion | Status realized ≡ ledger; equity drift 0 (orch) |
| Fee model explicit | both | `fee_rate=0.001`, ~0.2% RT break-even documented |
| Crash restore + stale purge | live-champion | Survives restarts; purge contaminates economics but protects slots (A7) |
| Sacred parallel volume baseline | secondary | Independent process still running |
| Soft-IL research discipline | research-only | Ablation culture, invariants docs, three-way harness habit (AGENTS) |
| Shorts disabled / conservative caps | live-champion | Matches stated Phase 2 risk posture |

**User intuition validated:** risk gates + harness equity stability ≈ **strength**; exit fidelity + economic validation ≈ **weakness**.

---

## 6. Research-only vs live-champion (simplification helped or hurt?)

| Topic | Live champion (post-simplification + later grafts) | Research hybrid stack | Verdict |
|-------|-----------------------------------------------------|------------------------|---------|
| Strategy breadth | stoch+RSI ensemble (not pure S4) | Multi-strat + IL optional | Live **re-complexified** via `stoch_rsi_ens` + micro + dynamic guards after S4 |
| IL / dyn ensemble | **OFF** | ON in rich configs | Simplification **helped** clarity; IL added no H1 lift (ablation) |
| Upstream soft tags | Largely idle / stripped | Research path | Upstream **hurt** in ablation — good removed |
| RAP territory widen | **Intended** but may be **idle** without per_candle_regime on live | Active in harness | Possible **silent loss** of S4 edge driver on paper |
| Execution helpers parity | ON | N/A | Partial — sizing/SL-TP closer; **exits still diverge** |
| Observability | Rich jsonl / soak metrics | Export CSV enrich | Live metrics **noisier / less trusted** than BT exports |

**Narrative correction:** Startup docs still describe “S4 stoch-only, no IL.” Live YAML is a **later grafted champion** (bc72h + dynamic guards + stoch_rsi_ens). Audit must treat **YAML+code path**, not the S4 memo, as ground truth for paper.

---

## 7. Cross-agent debates (orchestrator rulings)

| Debate | Positions | Ruling for v0.1 |
|--------|-----------|-----------------|
| Is dual exit path still a crisis? | Jul 9: dual exits inflate PnL. A1: largely **gated off** under harness. A5: engine-only closes still desync. | **Partial fix.** Dual protective loops mitigated; **engine-only close paths remain P1**. |
| Is trailing fixed? | Config OFF. A5: trail on 2026-07-13. Multiple agents: default `enabled=True`. | **Not fixed.** Config mitigates; **code default still dangerous**. |
| Are false equity HALTs fixed? | Jul 9: 1063 HALTs. A4/A7: equity identity fixed + tests. | **Treat as fixed for harness path**; historical event stream contaminated. |
| Does positive soak PnL show edge? | Naive: +$28. A6: not significant, path-concentrated, wrong exits. | **No edge claim.** Accounting ≠ edge. |
| Is H1 a real edge? | A6: provisional weak-moderate, high overfit risk. A3: structural MR + asymmetric SL/TP skeptical. | **H1 is a research hypothesis**, not proven skill. Must WF/hold-out with honest fills/exits. |
| Fill timing next-open | Docs say next-open. A2: close fills + mid-bar live. | **Integrity P1** for any edge claim until re-priced. |

---

## 8. Edge hypotheses (ordered for Phase 2)

1. **(Primary) Execution / exit distortion masks the true path** — continuous MTM, trailing restore, purge/slot/manual closes prevent H1-like SL/TP/max_hold realization.  
2. **Path-dependent / regime-dependent edge** — any H1 edge lives mostly in `low_vol_ranging`; live soak has been `bear_trend`-heavy long-only.  
3. **No durable edge after full costs** once sample is honest and fills are realistic.  
4. **(Research-only) Complexity without lift** — IL/upstream did not improve this lineage; further research should not re-add without ablation proof.

---

## 9. Prioritized recommendations (engineering first)

### Wave 1 — stop invalidating soak economics (P1)

1. **Fix trailing default:** `trailing_params_from_trade` must default `enabled` from global config (`False` on champion), never `True`.  
2. **Full freeze on open/restore/sync:** persist `trailing_params`, SL, TP on every open; backfill on restore.  
3. **Engine-only closes must update harness book** (or forbid engine-only economic closes).  
4. **Document and freeze live signal identity:** either rename configs to `stoch_rsi_ens_*` or revert preset to true stoch-only and re-baseline H1.  
5. **Wire RAP / stoch thresholds into live factory** so paper matches intended OS/OB and territory widen.  
6. **Session counters recompute from ledger** on restore; stop using gauges as counters for alerts.  
7. **Funding path audit:** prove accrual on harness closes and engine-only closes, or turn off “funding ON” claims.

### Wave 2 — make soak comparable to H1

8. Force exit mix telemetry: target non-zero SL/TP/max_hold rates under post-fix config.  
9. Align MTM cadence (bar-close checks vs 60s ticker) with harness baseline or re-baseline H1 under live-like MTM.  
10. Closed-bar-only signals for live 15m (drop incomplete bar).  
11. Accumulate **≥100–150 clean** closed trades; report contaminated vs clean subsets.

### Wave 3 — edge science (only after Wave 1–2)

12. Walk-forward + hold-out with fixed costs (fees + funding + slippage stress).  
13. Regime-conditional expectancy (especially low_vol_ranging vs bear_trend).  
14. Research-only: treat hybrid IL as separate campaign; do not mix into champion without one-knob ablation.

---

## 10. Suggested v0.2 deep-dive targets

| Priority | Topic | Lead agents |
|----------|-------|-------------|
| 1 | Trailing restore + engine/harness book desync (code fix design) | A5, A1, A7 |
| 2 | Live vs H1 signal parity matrix (params, RAP, ensemble vote, micro) | A3, A2, A1 |
| 3 | Fill model re-price of H1 (close vs next-open vs slip) | A2, A5, A6 |
| 4 | Full statistical package (bootstrap, WF artifacts re-run, contamination sensitivity) | A6 |
| 5 | Research stack residual value vs sacred (optional) | A3, A6 research-only |

---

## 11. Agent deliverable index

| Agent | File | Focus grade of domain |
|-------|------|------------------------|
| A1 Architecture | `A1_architecture_code_quality.md` | Dual-path, parity gaps |
| A2 Data/features | `A2_data_pipeline_features.md` | Fills, mid-bar, HMM |
| A3 Strategy | `A3_strategy_signals.md` | stoch_rsi_ens reality |
| A4 Risk | `A4_risk_position_sizing.md` | Gates strength + residual P1s |
| A5 Execution | `A5_execution_slippage_infra.md` | Exit fidelity weakness |
| A6 Performance | `A6_performance_statistical.md` | Edge fail / H1 overfit risk |
| A7 Ops/security | `A7_security_logging_resilience.md` | Metrics, restore, hygiene |

---

## 12. What we deliberately did *not* do in v0.1

- No code changes, no soak restarts, no config edits  
- No full offline H1 harness re-run (recommended v0.2; existing H1 artifacts used)  
- No Phase 2 strategy “improvements”  
- Multi-symbol / multi-TF only noted as extension opportunity  

---

## 13. Orchestrator confidence

| Area | Confidence |
|------|------------|
| Soak exit mix / PnL concentration / sample-size fail | **High** (ledger recomputed) |
| Trailing default bug still in code | **High** (source read) |
| Champion is stoch_rsi_ens not pure S4 | **High** (YAML + ledger) |
| Next-open fill not applied | **Med-high** (A2; no fill_mode hits in vectorized_backtester grep) |
| RAP idle on live | **Med** (call-site analysis; needs runtime signal dump confirm in v0.2) |
| H1 overfit characterization | **Med** (artifact-based; no fresh WF re-run) |

---

**Next step for user:** Review this v0.1. Approve v0.2 deep dives and/or Wave 1 implementation (`02_WAVE1_FIX_PLAN.md` — Champion-only P1 engineering), still before any edge-hunting iteration.

---

## 14. Amendment — soak hierarchy (2026-07-14)

User clarification baked into scope freeze, standing agent rules, and Wave 1 plan:

1. **Champion Soak** = sole primary; only arm for promotion/edge.  
2. **Sacred** = comparator only (multi-market, different regimes, known issues) — never peer/gold.  
3. **Other research arms** = secondary/exploratory.  
4. All future agent output and Wave 1 acceptance criteria restate: **Champion is the single source of truth for live economics.**
