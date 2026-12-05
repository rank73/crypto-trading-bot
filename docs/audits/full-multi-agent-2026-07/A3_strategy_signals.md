# A3 — Strategy / Logic & Signal Generation Audit


> **Hierarchy amendment (2026-07-14):** Champion Soak is the **single source of truth for live economics** (promotion/edge). Sacred = secondary comparator only (not peer/gold). Other soaks = exploratory. H1 harness = offline gold standard to beat/explain. See `03_STANDING_RULES_FOR_AGENTS.md`.

**Agent:** A3 (Strategy/Logic & Signal Generation)  
**Campaign:** full-multi-agent-2026-07  
**Date:** 2026-07-14  
**Scope v0.1:** Live champion soak path + H1 lineage context  
**Primary config:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Lineage:** S4 stoch-only ablation → paper_stoch_minimal_v0 → bc72h_progress + dynamic guards (promoted 2026-07-06) + Phase F caps/exits  

**Labels:**  
- **[live-champion]** = paper soak / TradeEngine path for primary YAML  
- **[research-only]** = harness/backtest multi-strat, IL, dyn ensemble, upstream tags  

---

## 1. Exact live champion signal path

### 1.1 End-to-end (paper soak)

```
main.py
  → get_strategies_for_config(preset=stoch_rsi_ens)
       → StochasticStrategy + RSIStrategy
  → StrategyManager.generate_all_signals
       → per-strategy generate_signals (15m OHLCV)
            StochasticStrategy → run_stochastic_strategy_vectorized(..., current_bar_only=True)
            RSIStrategy        → run_rsi_strategy_vectorized
       → aggregate_signals_with_weights
            LiveRegimeService (HMM) if enable_live_hmm_regime
            apply_live_selector (weights + stoch param hot-reload)
            filter_signals_for_selector
            weighted vote → strategy_name "Weighted_Vote(long=…)"
       → (parity on) cooldown deferred
  → engine: apply_regime_sl_tp_to_signal
  → apply_live_pre_execution_filters  [enable_execution_helpers_parity: true]
       freshness → emit-once → blacklist → cooldown → confidence
       → SMC (off) → anti-chase → GRC structure (off) / defensive rotation
       → micro_confirmation → allow_short filter → live_entry_guards
  → apply_execution_helpers_to_signal (Kelly / size)
  → check_exits_for_incoming_signals → execute_signals
```

**Key modules (absolute):**

| Stage | Path |
|-------|------|
| Config | `./experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Factory | `trading_bot/strategy_factory.py` (`_build_stoch_rsi_ens`) |
| Stoch | `trading_bot/strategies/stochastic.py` → `strategies/helpers/strategy_runners.py::run_stochastic_strategy_vectorized` |
| Aggregation | `trading_bot/strategy_manager.py` |
| Selector | `trading_bot/selector_runtime.py` + `experiments/configs/research/regime_to_best_cell.yaml` |
| Live filters | `trading_bot/live_signal_filters.py` |
| Anti-chase | `trading_bot/entry_anti_chase_filters.py` |
| Micro | `trading_bot/micro_confirmation.py` |
| Guards / scale-in | `trading_bot/entry_guard_scale_in.py`, `entry_guard_cap_count.py`, `slot_release.py` |
| Engine loop | `trading_bot/engine.py` |

### 1.2 Champion YAML signal-relevant parameters

| Knob | Value | Notes |
|------|------:|-------|
| timeframe / backtest_interval | 15m | Primary decision grid |
| k_period / d_period | 10 / 3 | Global stoch periods |
| stochastic_oversold / overbought | 25 / 75 | **May not reach live StochasticStrategy** (see A3-002) |
| oversold_level / overbought_level | 40 / 60 | Maps to RSI Config attrs; factory may ignore |
| RAP `low_vol_ranging.stochastic` | k=8, d=3, OS=30, OB=70, deltas +5/−5 | Territory widen intent |
| signal_filtering confidence | bc 0.50, bt 0.25, hvc 0.18, lvr 0.50, default 0.20 | Live filter uses these keys |
| signal_filtering cooldowns (min) | bc 10, bt 15, hvc 10, lvr 10, default 5 | Global sequential in live filters |
| signal_cooldown_minutes | 0 | SM legacy; parity defers to live filters |
| allow_short_trading | **false** | Shorts generated then dropped |
| intelligence_layer | enabled: **false**, dyn ensemble **false** | |
| smc_filters / smc_confluence | enabled: **false** | |
| enable_regime_selector | **true** | |
| strategy_preset | **stoch_rsi_ens** | Stoch + RSI, not pure `stoch_minimal` |
| max_concurrent_positions | 8 | Risk layer (A4) |
| fee_rate | 0.001 (0.1%/leg) | ~0.2% RT base |
| micro_confirmation | **enabled** (filter_at_close, 1m, vetoes) | §5 |
| entry_anti_chase | **enabled** | reentry ceiling + bt extension |
| live_entry_guards | **enabled** | global + bc/bt caps, dynamic scale-in, slot release |
| trailing_stop | **enabled: false** | all regimes off |
| exit SL/TP longs | bc 7/4, bt 5/4, lvr 7/4 (%) | Phase F grafts |

### 1.3 Stochastic signal rule (core)

From `run_stochastic_strategy_vectorized`:

- **LONG:** prev %K and %D ≤ `use_oversold`, and current %K crosses above %D.  
- **SHORT:** prev %K and %D ≥ `use_overbought`, and current %K crosses below %D.  
- Base confidence: `min(0.95, 0.5 + abs((K−D)/D)*100/100)`.  
- Territory widen when `hmm_label in (0, 3)`:  
  `use_oversold = oversold + bad_regime_oversold_delta` (default +5),  
  `use_overbought = overbought + bad_regime_overbought_delta` (default −5).  

Live call site does **not** pass `per_candle_regime` → `hmm_label` is typically `None` on paper birth (A3-003).

### 1.4 Regime allocation (YAML vs live reality)

| Regime | YAML `enabled_strategies` | Weights | Live effective |
|--------|---------------------------|---------|----------------|
| default / low_vol / bear_trend / high_vol | `[stochastic]` | stoch 1.0 | Stoch-only (selector may re-point preset) |
| **bear_chop** | `[stochastic, rsi_mean_reversion]` | 0.65 / 0.35 | Selector + ens path; factory loads **RSI** not `rsi_mean_reversion` class |

**Not pure all-stoch on live champion** — `stoch_rsi_ens` + selector + bc ensemble (A3-006).

H1 harness / S4 ablation used pure stoch allocation (`simplification_s4` / `paper_stoch_minimal_v0`). Live soak has **evolved**.

---

## 2. Findings

### A3-001 — Live champion is stoch+RSI ensemble, not pure S4 stoch-only  
**Severity:** High (narrative / economic identity)  
**Label:** live-champion  

**Evidence:** YAML `strategy_preset: stoch_rsi_ens`, `enable_regime_selector: true`, `bear_chop` allocation includes `rsi_mean_reversion` 0.35.  
Factory `_build_stoch_rsi_ens` instantiates `StochasticStrategy` + `RSIStrategy`.  
Banner path in `main.py`: `[CHAMPION SELECTOR LIVE] effective_preset=stoch_rsi_ens`.  

S4 ablation winner was pure `[stochastic]` all regimes (`logs/simplification/ablation_decision.md`). Current soak is a **post-S4 evolution** (Phase B ens + selector).

**Implication:** Economic claims vs H1 pure-stoch baseline must not assume identical signal birth.

---

### A3-002 — Factory does not wire YAML stoch/RSI levels into StrategyConfig  
**Severity:** High (param fidelity)  
**Label:** live-champion  

**Evidence:**  
- Config loads `STOCH_OVERSOLD` from `stochastic_oversold_level` (YAML 25) and `RSI_OVERSOLD` from `oversold_level` (YAML 40).  
- `_build_stoch_rsi_ens` / `_build_stoch_minimal` only pass `k_period`, `d_period` (and RSI period).  
- `StochasticStrategy` uses `config.oversold_level` / `overbought_level` (**RSI fields**, defaults 30/70), **not** `stochastic_oversold_level`.  
- `RSIStrategy` similarly gets default 30/70 unless selector/overrides set them.

**Effective cold-start live levels (typical):** Stoch OS/OB ≈ **30/70**, k=10, d=3 — not YAML 25/75 and not top-level 40/60.

Selector `_apply_stochastic_params` can later map `stochastic_oversold_level → oversold_level` from **selected preset yaml**, but only after aggregation runs (A3-004).

---

### A3-003 — Live stoch runner lacks `per_candle_regime` and usually lacks `full_config`  
**Severity:** High (RAP / territory / upstream birth parity)  
**Label:** live-champion vs research  

**Evidence:**  
```python
# stochastic.py generate_signals
run_stochastic_strategy_vectorized(..., config=full_config, current_bar_only=True)
# no per_candle_regime=
# full_config = getattr(self, "full_config", None)  — main.py never sets this
```  
`full_config` is only set in smoke/replay scripts.

**Consequence:**  
- `hmm_label is None` → territory widen `if hmm_label in (0, 3)` **does not fire** on live birth.  
- Hardcoded upstream conf softs gated on hmm 0/3 largely **skip** on live.  
- RAP `k_period=8` / levels for `low_vol_ranging` not applied via `get_regime_adaptive_params` (that path is harness `run_all_strategies_vectorized` only).

**H1 harness** uses vectorized runner **with** `per_candle_regime` + RAP → different birth conditions than paper.

---

### A3-004 — Selector param hot-reload runs after signal generation (one-cycle lag)  
**Severity:** Medium  
**Label:** live-champion  

**Evidence:** `generate_all_signals` loop calls `strategy.generate_signals` **before** `aggregate_signals_with_weights` → `apply_live_selector` → `_apply_stochastic_params`.  

Params from `regime_to_best_cell` best configs (e.g. `research_phaseb_opt_bc_v3_rap.yaml` for bear_chop, `research_bt_promoted_v1.yaml` for bear_trend) apply to the **next** strategy poll (~`strategy_signal_interval: 10`s), not the bar that just voted.

---

### A3-005 — bear_chop `require_ensemble_vote` blocks solo stoch (weight 0.65)  
**Severity:** High (entry gate)  
**Label:** live-champion  

**Evidence:**  
- `live_entry_guards.regimes.bear_chop.require_ensemble_vote: true`  
- `_ENSEMBLE_VOTE_MIN_LEG = 0.95`  
- Solo Stochastic vote → `Weighted_Vote(long=0.65)` → **rejected** as `ensemble_vote_partial_bear_chop`  
- Both legs → long≈1.0 → pass  

**Implication:** In bear_chop, champion effectively requires **Stoch + RSI co-fire** (or stoch weight ≥0.95). This is a hard gate, not soft advisory. Volume-starvation risk vs pure stoch H1.

---

### A3-006 — Regime allocation is “stoch-primary,” not “all-stoch” on soak  
**Severity:** Medium (scope accuracy)  
**Label:** live-champion  

YAML `regime_strategy_allocation` is stoch-only for 3/4 regimes; bear_chop is 0.65/0.35 ens.  
Factory maps `rsi_mean_reversion` → class **RSI** (classic cross), not a dedicated mean-reversion strategy module.  

**Handoff A6:** Split performance stoch-only bars vs dual-vote bars in soak ledger / rich signals.

---

### A3-007 — IL and dynamic ensemble are off on champion; code paths support ablation  
**Severity:** Low (confirms memo) / Strength  
**Label:** live-champion  

**Evidence:**  
```yaml
intelligence_layer:
  enabled: false
  dynamic_ensemble:
    enabled: false
```  
- `engine.py` / `live_execution_adapter.py`: **no** `apply_intelligence_layer` calls.  
- `harness_signal_pipeline.filter_harness_signals` / `vectorized_backtester` only apply IL when `intelligence_layer.enabled`.  
- Ablation memo S0≡S1 ($0 IL delta) is **consistent** with IL being soft-mult / passthrough when rich state sparse; on champion IL is simply not invoked.

**[research-only]** IL + dyn ensemble remain substantial code in `strategies/helpers/intelligence_layer.py` and are active only on richer research YAMLs.

---

### A3-008 — “No upstream” is incomplete in code; RAP-stripped but defaults remain (BT path)  
**Severity:** Medium  
**Label:** research / live split  

Ablation S2 “strip upstream” removed RAP proxy keys; champion RAP only keeps territory + periods/levels for `low_vol_ranging`.  

But `run_stochastic_strategy_vectorized` still has **hardcoded** default upstream conf mults / tags (`proxy_conf_mult_*`, mtf bias, exit sympathy) when `hmm_label in (0,3)` (and some high_vol blocks when RAP section exists).  

On **live** (A3-003) those blocks mostly idle → live is accidentally closer to “no upstream.”  
On **H1 harness** they can still soft-scale confidence → filter interaction with confidence thresholds.

**Memo support:** Stripping RAP-tuned multi-proxy stacks can still change behavior vs iter1; remaining code defaults mean “upstream off” is not a hard kill-switch.

---

### A3-009 — Shorts disabled; strategy still emits short crosses  
**Severity:** Low (policy OK; cost of noise)  
**Label:** live-champion  

`allow_short_trading: false` → `apply_allow_short_trading_filter` drops short/sell entries (also re-applied at execute).  
Stoch overbought cross still runs (CPU / log noise). Spot-long-only policy matches Phase 2 risk posture.

---

### A3-010 — Filter stack inventory (what blocks entries)  
**Severity:** Info / map  
**Label:** live-champion  

| Filter | Config gate | Drop reason (examples) |
|--------|-------------|------------------------|
| Signal interval | `strategy_signal_interval: 10` | no batch |
| Freshness | parity on | `stale_signal` (>1.5× bar) |
| Emit-once | parity on | silent re-poll skip |
| Regime blacklist | empty | — |
| Cooldown | signal_filtering | `cooldown` |
| Confidence | signal_filtering | `low_confidence` |
| SMC | off | — |
| Reentry ceiling | anti_chase | `reentry_above_tp_band` |
| Extension guard | anti_chase, bt only | `extension_guard` |
| GRC structure gate | structure_gate off | — |
| GRC defensive rotation | hybrid, rsi≥50 | rotation drop |
| Micro confirmation | on | spread/momentum/intrabar veto/reduce |
| Shorts | allow_short false | `short_trading_disabled` |
| Global same-side symbol | max 3 (scale to 4) | `global_same_side_symbol_cap` |
| Global same-side total | max 5 | `global_same_side_total_cap` |
| Regime open / same-side | bc 3/2, bt 2/2 | `regime_max_open_*`, `regime_same_side_cap_*` |
| Ensemble vote | bc require | `ensemble_vote_partial_bear_chop` |
| Same-side cooldown | bc 10m (+scale spacing 15m) | `same_side_cooldown_*` |
| Slot release | may free cap | not a drop; rotates idle winners |

**Caps summary:**  
- Global: max_same_side_symbol **3** (dyn **4** if scale-in qualifies), max_same_side_total **5**, stack block ≥5.  
- bear_chop: max_open **3**, same_side **2** → dyn **4** when K≤15, spacing≥15m, ATR%≥0.3%.  
- bear_trend: max_open **2**, same_side **2**.  
- `max_concurrent_positions: 8` (risk manager).  
- Slot release: fee×2 technical win, preserve 0.6%, min_age 4h, only when cap blocked.

---

### A3-011 — micro_confirmation present and active on champion  
**Severity:** Medium (can veto/reduce size)  
**Label:** live-champion  

YAML:

```yaml
micro_confirmation:
  enabled: true
  mode: filter_at_close
  micro_interval: 1m
  require_close_alignment: true
  close_grace_seconds: 120
  spread_bps_max: 20
  veto_on_wide_spread: true
  momentum_1m_bars: 3
  veto_on_intrabar_fail: true
  intrabar_health_veto_below: 0.35
  intrabar_health_reduce_below: 0.55
  counter_momentum_size_multiplier: 0.5
  weak_intrabar_size_multiplier: 0.65
  min_size_multiplier: 0.5
  veto_reduce_when_stack_ge: 4
```

Primary grid remains 15m; 1m is overlay. Engine refreshes intrabar each market poll. **Not in original S4/H1 harness** → soak vs H1 entry set can diverge.

---

### A3-012 — Dynamic guards present (bear_chop scale-in ladder)  
**Severity:** Medium  
**Label:** live-champion  

`live_entry_guards.regimes.bear_chop.dynamic_scale_in`:

| Field | Value |
|-------|------:|
| enabled | true |
| extended_same_side_cap / open_cap | 4 |
| extended_global_same_side_symbol | 4 |
| max_stoch_k | 15 |
| min_spacing_minutes | 15 |
| min_atr_pct | 0.003 |
| count_opens_by_position_regime | true |

Qualifies extra BTC longs only when deep oversold stoch + spacing + elevated ATR%. Complements slot_release (preserve 0.6%, min_age 4h).

---

### A3-013 — Dual confidence filters use different regime taxonomies  
**Severity:** Medium  
**Label:** live-champion  

1. **StrategyManager.aggregate** (when regime known): uses `vol_state`/`trend_state` → `REGIME_CONFIDENCE_*` attrs. YAML HMM keys (`bear_chop`, `bear_trend`) are **not** what Config maps into those attrs (loads legacy keys `trending_high_vol`, `high_ranging`, … → mostly defaults 0.35; `low_ranging`/`low_vol_ranging` → 0.50; `default` → 0.20).  
2. **Live pre-exec** `apply_live_regime_confidence_filter`: uses `SIGNAL_FILTERING` with canon HMM names + legacy map (`bear_chop`→`medium_ranging`, etc.).

Risk of double-filtering with inconsistent thresholds; HMM-named YAML intent only fully honored in stage (2).

---

### A3-014 — Logic critique: mean-reversion in all HMM regimes after costs  
**Severity:** High (edge hypothesis — stats to A6)  
**Label:** live-champion + research  

**Mechanism:** Long on stoch oversold bounce in **all** regimes (bear_trend ~dominant HMM state, bear_chop, high_vol_chaos, low_vol_ranging). Shorts blocked → cannot harvest overbought fades; only long mean-reversion.

**Cost stack (logic, not full stats):**  
- Fees: 0.1% × 2 = **0.2%** RT (spot regular; no BNB discount assumed).  
- Funding ON (max_hold up to 336h) can add multi-day drag on longs in positive funding.  
- Slippage + micro reduce (0.5–0.65× size) shrinks winners.  
- Exit geometry: TP **4%** vs SL **5–7%** in bear → break-even WR roughly **~56–64%** before funding/slippage if full SL/TP dominate. H1 narrative **45% WR** with +$316 implies **winners/partial exits** (or asymmetric exit mix) carry expectancy — fragile if soak exit mix is trail/purge-heavy vs H1 SL/TP (known Jul 9 concern).  

**Regime fit:**  
- **low_vol_ranging:** classic MR habitat; RAP territory widen designed here.  
- **bear_chop:** MR plausible but chop stops-out; dual-vote gate reduces n.  
- **bear_trend:** counter-trend longs face trend drift; conf threshold relaxed (0.25) **increases** entries where theory is weakest.  
- **high_vol_chaos:** conf 0.18 very permissive; noise + wide bars → adverse selection.

**Conclusion (logic):** Edge after full costs is **not assured** by structure alone; depends on regime mix, exit fidelity, and filter-induced selection. **A6 must** re-estimate expectancy by regime with fees+funding, and soak vs H1 entry/exit congruence.

---

### A3-015 — [research-only] Multi-strat / IL / dyn ensemble still large surface  
**Severity:** Info  
**Label:** research-only  

- `run_all_strategies_vectorized`: MA, RSI, Stoch, StochRSI, MACD, Retracement, BB, + experimental.  
- `intelligence_layer.apply_intelligence_layer` + `dynamic_ensemble` table-driven rescale.  
- Upstream tags + IL synergy soft size (e.g. 0.90× on tagged bad stoch).  
- Sacred `max_volume.yaml` still multi-oscillator legacy path.  

Champion intentionally left this stack **off** for ops; do not re-enable without ablation-quality proof.

---

## 3. Strengths

1. **IL off on champion is clean** — no accidental live IL application found in engine/adapter (A3-007).  
2. **Explicit filter stack with metrics hooks** — rejections recorded via soak_metrics (`cooldown`, caps, micro, anti-chase).  
3. **Shorts policy enforced at filter + execute** — defense in depth.  
4. **Anti-chase + micro + dynamic scale-in** show deliberate post-ablation risk hygiene (chase after TP, spread, stack density).  
5. **Regime-named exit SL/TP** in YAML (bc/bt/lvr) aligned with HMM semantics.  
6. **Ablation culture** (S0–S6 memo) still the right governance pattern for signal changes.

---

## 4. Handoffs

| To | Item |
|----|------|
| **A1** | Dual path paper vs harness signal birth (A3-002/003); factory wiring of levels; selector order |
| **A2** | Live HMM refresh vs per-candle labels; timestamp freshness vs 15m close alignment |
| **A4** | Caps interaction with Kelly; max_concurrent 8 vs guard 3–5; slot_release preserve vs risk |
| **A5** | Fee 10 bps legs, micro size mults, funding on long holds, anti-chase TP ledger dependency |
| **A6** | Expectancy after costs by regime; dual-vote vs solo; micro veto rate; soak vs H1 171t; WR vs R:R; significance |
| **A7** | Rejection reason coverage in ops metrics; Weighted_Vote naming in logs |

---

## 5. Recommended verification (not executed this pass)

1. Log one cold-start cycle: print `StochasticStrategy.oversold_level/overbought_level/k_period` vs YAML.  
2. Count soak rejections: `ensemble_vote_partial_bear_chop` vs `low_confidence` vs micro.  
3. Diff harness-generated stoch signals vs paper rich `paper_signals_*.jsonl` same window (levels + territory).  
4. A6: bootstrap H1 net expectancy with fee_rate=0.001 + funding; regime-stratified.

---

## 6. Finding ID index

| ID | Title | Severity |
|----|-------|----------|
| A3-001 | Live is stoch+RSI ens, not pure S4 | High |
| A3-002 | Factory level wiring gap | High |
| A3-003 | No per_candle_regime / full_config on live stoch | High |
| A3-004 | Selector param lag | Medium |
| A3-005 | bc ensemble vote hard gate | High |
| A3-006 | Allocation not all-stoch | Medium |
| A3-007 | IL off confirmed | Low / Strength |
| A3-008 | Upstream defaults still in runner (BT) | Medium |
| A3-009 | Shorts disabled | Low |
| A3-010 | Full filter inventory | Info |
| A3-011 | Micro confirmation active | Medium |
| A3-012 | Dynamic guards active | Medium |
| A3-013 | Dual confidence taxonomies | Medium |
| A3-014 | MR-all-regimes cost edge critique | High |
| A3-015 | Research multi-strat/IL surface | Info |

**Finding count:** 15 (within 8–15 target band).

---

*End A3 v0.1 — Strategy/Logic & Signal Generation*
