# D5 — Regime/HMM wiring & dual-path (backtest vs paper)

**Agent:** D5  
**Campaign:** `docs/audits/champion-deep-e2e-2026-07-20/`  
**Mode:** READ-ONLY  
**Date:** 2026-07-20  
**Live seed verified:** `logs/paper_status/champion_status.json` @ `2026-07-20T16:49:41Z`  
PID 14524 · arm `champion_bc72h_progress_dynamic` · selector `bear_trend` → `research_bt_promoted_v1.yaml` · Stochastic only · micro ON · trail historical contamination present (14 trailing_stop exits; config trail OFF)

---

## Dual-path honesty verdict

| Dimension | Verdict | One-line |
|-----------|---------|----------|
| **Overall dual-path honesty** | **DEGRADED — not bit-parity; several silent mismatches** | Live Champion is a **grafted multi-layer program**, not a faithful replay of offline H1 / `research_bt_promoted_v1` |
| **HMM 4-state → name map (0–3)** | **HONEST (aligned)** | `0→bear_chop`, `1→bear_trend`, `2→high_vol_chaos`, `3→low_vol_ranging` shared by selector, service, regime_utils |
| **Live regime service vs harness HMM** | **SAME model, DIFFERENT use** | Both use `models/hmm_regime_model.pkl` + 4h resample; live takes **last label** on a **trailing window** after closed-15m drop; harness labels **every bar** with full-series Viterbi |
| **Selector → strategy knobs** | **PARTIAL graft** | Weights + a few stoch attrs only; exits / conf / RAP deltas / micro / guards stay on Champion base YAML |
| **Signal birth (stoch)** | **DUAL-PATH LIE (P0)** | Live `run_stochastic_strategy_vectorized(..., per_candle_regime=None)` → no territory widen on HMM 0/3; harness/backtest **does** pass per-candle HMM |
| **Closed-bar 15m primary** | **MOSTLY HONEST** | `CLOSED_BAR_SIGNALS_ONLY` default True + `drop_incomplete_bars` on signal & HMM OHLCV; micro is intentional 1m overlay |
| **Offline H-1001 / H1 gold as live proxy** | **FALSE if unlabeled** | Spine already says so; micro + guards + bc4 exits + selector lag make “H1 parity” claims invalid |
| **Docs / stale memory** | **STALE in places** | May-16 memory still shows old `low_weak_trend` keys; code is canonical 4-name |

**Bottom line:** Regime **naming** for live selector is sound and matches the live open book (`bear_trend`). Claiming **offline H1 / research_bt economic parity** with Champion paper is **not honest** without explicit dual-TF + graft deltas. The most actionable integrity defect is **live signal birth without per-candle HMM**, so RAP/territory and birth-time `hmm_regime_label` diverge from harness.

---

## Live wiring map (Champion paper)

```
main.py → factory preset stoch_rsi_ens (selector ON)
  → StrategyManager.generate_all_signals
      1. drop_incomplete_bars (15m) on symbol_dfs          [closed-bar]
      2. optional deeper OHLCV for HMM + drop_incomplete   [closed-bar]
      3. strategy.generate_signals (Stochastic / RSI)
           Stochastic → run_stochastic_strategy_vectorized(
               full_config, current_bar_only=True,
               per_candle_regime=None)                  ← NO per-bar HMM
      4. aggregate_signals_with_weights(regime_df)
           LiveRegimeService.refresh → last HMM label
           apply_live_selector → weights + stoch attrs
           filter_signals_for_selector
           legacy vol_state/trend_state confidence filter
  → engine live_execution_adapter + live_signal_filters
           named signal_filtering conf (bear_trend: 0.25)
           micro_confirmation (1m filter_at_close)
           entry_guards / anti_chase / GRC / slot_release
           SL/TP from Champion exit_strategy + hmm_label
```

**Live evidence (status):**

| Field | Value |
|-------|--------|
| `enable_regime_selector` | true |
| `selector_last_regime` | `bear_trend` |
| `selector_last_config` | `experiments/configs/research/research_bt_promoted_v1.yaml` |
| `selector_enabled_strategies` | `["Stochastic"]` |
| `selector_active_weights` | Stochastic 1.0, RSI 0.0 |
| `micro_confirmation.enabled` | true (`filter_at_close`, 15m primary, 1m micro) |
| Open position regime | `bear_trend` (BTC/USDT:32) |

Matches campaign seed: **bear_trend → research_bt_promoted_v1 · Stochastic**.

---

## Label map (4-state HMM ↔ named regimes)

| HMM label | Canonical name | Share note (docs) | vol_state/trend_state (LiveRegimeService) |
|----------:|----------------|-------------------|-------------------------------------------|
| 0 | `bear_chop` | ~28.6% | low / ranging |
| 1 | `bear_trend` | ~53.8% | medium / strong_trend |
| 2 | `high_vol_chaos` | ~5.4% | high / ranging |
| 3 | `low_vol_ranging` | ~12.1% | low / ranging |

**Sources (aligned for 0–3):**

- `trading_bot/strategies/helpers/regime_utils.py` → `map_hmm_label_to_regime`
- `trading_bot/regime_selector.py` → `map_hmm_to_regime`
- `trading_bot/regime_service.py` → `hmm_label_to_regime_info` (uses `map_hmm_label_to_regime`)

**Default / NaN mismatch (not label 0–3, but real):**

| Function | None / NaN / OOB default |
|----------|--------------------------|
| `map_hmm_label_to_regime` | `low_vol_ranging` |
| `map_hmm_to_regime` | `low_vol_ranging` |
| `hmm_label_to_regime_info` | label 3 + `low_vol_ranging` |
| `_map_hmm_label_to_regime_key` | **`bear_trend`** |
| `live_execution_adapter._resolve_regime_key` (no info) | **`bear_trend`** |

So missing-label **SL/TP / sizing** path prefers **bear_trend**; missing-label **display / service fallback** prefers **low_vol_ranging**. Not the current healthy path (label present), but a landmine under detector failure.

---

## Findings

### F-D5-001 — Live stoch birth omits per-candle HMM (territory / RAP dual-path)

- **Severity:** P0  
- **Class:** dual_path_lie | measurement_lie  
- **Claim:** Paper Champion Stochastic signals are born **without** HMM labels; harness/backtest births **with** `per_candle_regime`. Territory widen (`hmm_label in (0, 3)`) and birth-time RAP/upstream softs do not run live.  
- **Evidence:**
  - Live: `trading_bot/strategies/stochastic.py` calls `run_stochastic_strategy_vectorized(..., config=full_config, current_bar_only=True)` — **no** `per_candle_regime`.
  - Runner: `strategy_runners.py` ~963–974: `hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None else None`; territory only if `hmm_label in (0, 3)`.
  - Harness path: `vectorized_runner.py` / `harness_signal_pipeline.py` compute `predict_regime_per_candle` and pass series into runners.
  - `full_config` is attached by factory (`strategy_factory._attach_full_config`), but RAP lookup uses `cfg.get('regime_adaptive_params')` on a **Config object** (no dict `.get`) → exception swallowed → **hardcoded** upstream defaults even if `full_config` is set.
- **Impact:** Offline “bad regime” polish (wider OS/OB on chop/LVR) is an **offline-only** edge story. Live soak edge claims that assume H1 birth conditions overstate integrity. Current `bear_trend` (label 1) is less affected for territory, but LVR/chop history in the soak is contaminated by this dual path.  
- **Recommended action:** (do not execute) Pass last closed-bar HMM label (or short aligned series) into live `run_stochastic_strategy_vectorized`; normalize `full_config` to dict / `to_dict()` before RAP lookup. Unit-test live vs harness birth flags for labels 0 and 3.

---

### F-D5-002 — Selector grafts are partial; research_bt is not “the live config”

- **Severity:** P1  
- **Class:** design_risk | fallacy  
- **Claim:** `enable_regime_selector` + `regime_to_best_cell.yaml` do **not** swap the live economic identity to the selected YAML. Only allocation weights + a thin stoch param hot-reload apply.  
- **Evidence:**
  - `selector_runtime.apply_live_selector`: loads preset → `regime_strategy_allocation` for active regime → sets `strategy_weights` / enabled set → `_apply_stochastic_params` (k/d/OS/OB only).
  - **Not** applied from selected YAML: `exit_strategy`, `trailing_stop`, `micro_confirmation`, `signal_filtering`, `live_entry_guards`, `entry_anti_chase`, `max_hold`, funding, RAP `bad_regime_*` / `confidence_mult`.
  - Live status: selector config = `research_bt_promoted_v1.yaml` while process still runs Champion YAML `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` (bc4 exits, micro ON, dynamic guards, trail OFF, etc.).
  - `research_bt_promoted_v1.yaml` has **no** `exit_strategy`, **no** micro, **no** trail block; H1 comment claims 15m immediate exits — not Champion live stack.
  - bear_chop pick `research_phaseb_opt_bc_v3_rap.yaml` has `confidence_mult`, `bad_regime_*` RAP — **ignored** by `_apply_stochastic_params` mapping.
- **Impact:** Narrative “selector chose research_bt ⇒ live runs research_bt economics” is false. Correct narrative: **Champion base + selector overlay (weights/params)**.  
- **Recommended action:** Document selector surface area in spine/status fingerprint; optionally stamp `selector_applied_keys` in status. Do not treat H1 PnL of research_bt as Champion forecast.

---

### F-D5-003 — Selector stoch params apply one poll late

- **Severity:** P1  
- **Class:** bug | dual_path  
- **Claim:** `apply_live_selector` / `_apply_stochastic_params` run in `aggregate_signals_with_weights` **after** strategies have already generated signals for the cycle.  
- **Evidence:**
  - `strategy_manager.generate_all_signals`: strategy loop → then `aggregate_signals_with_weights` → selector apply.
  - Prior audit A3-004 (`docs/audits/full-multi-agent-2026-07/A3_strategy_signals.md`) — still true in code.
  - Poll interval ~`strategy_signal_interval: 10` s; on regime flip, first closed bar can use **previous** regime’s k/d/levels.
- **Impact:** Regime transition bars are dual-path vs harness (which applies per-bar regime to each candle before birth).  
- **Recommended action:** Apply selector (or at least stoch attrs + weights) **before** `generate_signals`, using last known regime from prior cycle / service hold.

---

### F-D5-004 — Dual confidence paths (legacy vol/trend vs named thresholds)

- **Severity:** P1  
- **Class:** dual_path | design_risk  
- **Claim:** Aggregation uses synthetic `vol_state`/`trend_state` from HMM name; pre-exec filters use **named** `signal_filtering.confidence_thresholds`. Keys do not always match.  
- **Evidence:**
  - `regime_service._CANONICAL_VOL_TREND`: `high_vol_chaos → (high, ranging)`; `bear_trend → (medium, strong_trend)`.
  - `aggregate_signals_with_weights` branches on vol/trend → `REGIME_CONFIDENCE_*` attributes populated from **legacy** yaml keys (`high_ranging`, `low_ranging`, `default`) — **not** `high_vol_chaos` / `bear_trend`.
  - Champion yaml: `high_vol_chaos: 0.18`, `bear_trend: 0.25`, `default: 0.20`. Aggregate for HVC uses `high_ranging` default **0.35** if key absent; live filter later uses **0.18**.
  - With `enable_execution_helpers_parity: true`, live filter is authoritative for entry, but aggregate can **drop** signals earlier (HVC too strict) or pass then re-filter (bear_trend 0.20 then 0.25).
- **Impact:** Funnel diagnostics can show “missing” HVC signals that never reach pre-exec; offline harness uses named thresholds more directly via `initialize_regime_configs` / filters.  
- **Recommended action:** Drive aggregate confidence off canonical regime name (or skip aggregate conf when parity filters ON).

---

### F-D5-005 — HMM Viterbi + incomplete 4h window (mild look-ahead / non-causal redecode)

- **Severity:** P1  
- **Class:** look_ahead | dual_path  
- **Claim:** Features use causal rolling stats, but (1) `GaussianHMM.predict` is **global Viterbi** on the feature window — past labels can flip when the window grows; (2) live windows include a **partial current 4h** bucket after closed 15m bars.  
- **Evidence:**
  - `regime_hmm.predict_regime` → `self.model.predict(features_normalized)` (hmmlearn Viterbi over full sequence).
  - `predict_regime_per_candle`: resample 15m→4h → features → predict → `merge_asof(..., direction='backward')`.
  - Live: `LiveRegimeService.predict_from_dataframe` uses `iloc[-refresh_bars:]` (Champion: 1000 × 15m ≈ ~10d) and takes **last** label only; still redecodes whole window each call.
  - Closed-bar drops **forming 15m**, not incomplete **4h** OHLC (close = last closed 15m inside open 4h bucket).
  - Offline full-history backtest redecodes entire series with future information relative to each historical bar (classic HMM non-causality unless filtered with online/forward-only decoding).
- **Impact:** Live last-label is closer to causal ops than full offline path labeling, but offline regime buckets used for cell studies can disagree with what live would have labeled at T. Not a mid-bar 15m signal lie; it **is** a regime-history dual-path.  
- **Recommended action:** Document “offline Viterbi labels ≠ online causal labels”; for parity research, use online/forward filtering or freeze label-at-decision. Optionally withhold unfinished 4h from feature matrix until bucket close.

---

### F-D5-006 — Closed-bar honesty for 15m primary is largely correct (with intentional micro)

- **Severity:** info / P2 residual  
- **Class:** design (honest)  
- **Claim:** Primary 15m signals are gated to closed bars by default; 1m micro is by design and does not redefine the 15m grid.  
- **Evidence:**
  - Config default `closed_bar_signals_only: true` (`config.py` CLOSED_BAR_SIGNALS_ONLY).
  - `strategy_manager` drops incomplete bars before signal + HMM deep fetch.
  - `measurement_integrity.drop_incomplete_bars` documents Binance incomplete last candle behavior.
  - `micro_confirmation.is_on_primary_bar_close`: bar_open timestamps + grace after bar_close (A2-003 fix).
  - Spine / H-1001_CLOSED: dual-TF is intentional; disabling micro for “H-1001 purity” is a regression.
- **Impact:** None for integrity freeze of primary bars. Residual: if `CLOSED_BAR_SIGNALS_ONLY` were ever set false, measurement_integrity flags it as violation.  
- **Recommended action:** Keep closed-bar default; surface flag in soak status fingerprint (spine already suggests optional explicit YAML label).

---

### F-D5-007 — Offline H1 / H-1001 parity claims vs live Champion dual-TF micro

- **Severity:** P1  
- **Class:** fallacy | measurement_lie (if claimed)  
- **Claim:** Champion paper is **not** the H-1001 integrity vessel and **not** bit-equal to `research_bt_promoted_v1` H1.  
- **Evidence (Champion live vs research_bt / H1):**

  | Flag / layer | research_bt_promoted_v1 / H1 vessel | Champion live YAML |
  |--------------|-------------------------------------|--------------------|
  | Primary TF | 15m | 15m |
  | micro_confirmation | absent / off | **ON** filter_at_close + intrabar |
  | intelligence_layer | off | off |
  | trailing_stop | absent/off | **explicit OFF** (historical trail exits remain in ledger) |
  | exit_strategy bc4 grafts | **absent** | **present** (bear_chop/trend/LVR) |
  | live_entry_guards / scale-in / slot_release | absent | **ON** |
  | entry_anti_chase | absent | **ON** |
  | grc_research | absent | **ON** (structure_gate off) |
  | enable_regime_selector | n/a in vessel | **ON** |
  | strategy_preset | stoch-only spirit | **stoch_rsi_ens** (RSI weight 0 under bear_trend) |
  | funding / max_hold 336 | ON | ON |

- Spine (`CHAMPION_PROGRAM_SPINE.md`) and `H-1001_CLOSED.md` already forbid treating offline vessel as live SOT or stripping micro.  
- **Impact:** Any dashboard or narrative equating live soak PnL to H1 +$316 is invalid.  
- **Recommended action:** Keep dual-path table in CONSOLIDATION; require “primary-only” label on any offline-only comparison.

---

### F-D5-008 — Missing-label default split (bear_trend vs low_vol_ranging)

- **Severity:** P2  
- **Class:** bug  
- **Claim:** Two mapping helpers disagree on None defaults (`bear_trend` vs `low_vol_ranging`).  
- **Evidence:** `regime_utils._map_hmm_label_to_regime_key(None) → bear_trend`; `map_hmm_label_to_regime(None) → low_vol_ranging`; adapter empty regime_info → bear_trend.  
- **Impact:** Under HMM failure / circuit hold without last_regime, SL/TP and sizing can use **bear_trend geometry** while status may show LVR fallback (or vice versa depending on path). Service prefers hold-last then label 3.  
- **Recommended action:** Single default (prefer hold-last; if cold start, one canonical name) shared by all helpers.

---

### F-D5-009 — Legacy `detect_regime()` still present as non-HMM fallback

- **Severity:** P2  
- **Class:** design_risk  
- **Claim:** If `enable_live_hmm_regime` false or service fails without last_regime, aggregation falls back to vol/trend composite names (`low_strong_trend`, etc.) that **do not** match exit_strategy / selector keys.  
- **Evidence:** `strategy_manager.aggregate_signals_with_weights` legacy `detect_regime()`; Champion has `enable_live_hmm_regime: true` so healthy path avoids this.  
- **Impact:** Silent mis-allocation only on failure path.  
- **Recommended action:** On HMM failure, hold last canonical regime (already partially done) and never invent composite names for selector keys.

---

### F-D5-010 — Stale docs still teach pre-fix HMM key names

- **Severity:** info  
- **Class:** fallacy (doc)  
- **Claim:** `trading_bot/memory/regime-mapping-bypass-fix-2026-05-16.md` still maps 0→`low_ranging`, 1→`low_weak_trend`. Code maps to bear_* canonical names.  
- **Evidence:** memory file “Code Flow After Fix” table vs current `map_hmm_label_to_regime`.  
- **Impact:** Agent confusion only if memory treated as SOT.  
- **Recommended action:** Banner memory as historical; point to regime_utils + this audit.

---

## Champion-relevant dual-path matrix (flags)

| Concern | Paper Champion (live) | Vectorized / harness (typical research) | Match? |
|---------|----------------------|-------------------------------------------|--------|
| HMM model files | yes | yes | yes |
| 4-name map 0–3 | yes | yes | yes |
| Per-bar HMM on **signal birth** | **no** | **yes** | **NO** |
| LiveRegimeService last label | yes | n/a (series) | different shape |
| Closed 15m primary | yes (default) | historical CSV usually closed | yes if CSV honest |
| Micro 1m | **ON** | usually **OFF** | **NO** |
| Trail | OFF (config) | OFF if config says so | config-dependent |
| IL / dynamic ensemble | OFF | OFF on research_bt | yes |
| Selector overlay | yes | often single yaml run | different |
| Exit grafts bc4 | Champion YAML | only if yaml includes them | research_bt **NO** |
| Entry guards / slot / anti-chase | ON | usually OFF offline | **NO** |
| Confidence filter keys | dual (legacy + named) | mostly named / init bundle | partial |

---

## Cross-links

| Related | Note |
|---------|------|
| D2 | Signal funnel, micro, selector lag, ensemble_vote_partial on bear_chop |
| D3 | SL/TP geometry uses hmm map via execution helpers / exit_strategy |
| D6 | Status fields `selector_last_*`, micro block, exit_mix trail contamination |
| Prior A3 | Confirms full_config / per_candle / selector lag (factory now attaches full_config; per_candle still missing live) |

---

## Ranked actions (owner; do not execute in audit)

1. **P0** — Wire closed-bar HMM label into live stoch birth (`F-D5-001`).  
2. **P1** — Apply selector before generate_signals (`F-D5-003`).  
3. **P1** — Unify confidence filter on canonical regime name; skip redundant aggregate conf when parity ON (`F-D5-004`).  
4. **P1** — Document / fingerprint selector **partial graft** vs base YAML; never claim research_bt H1 parity (`F-D5-002`, `F-D5-007`).  
5. **P1** — Document Viterbi non-causality; optional online decode for research (`F-D5-005`).  
6. **P2** — Unify None defaults; harden HMM-failure path (`F-D5-008`, `F-D5-009`).

---

## Verdict summary

**Regime label wiring (0–3 → names) for the live selector path is correct and matches live status (`bear_trend` → `research_bt_promoted_v1`, Stochastic only).**

**Dual-path honesty is DEGRADED:** signal birth without per-candle HMM, partial selector grafts, dual confidence stacks, offline Viterbi vs live trailing-window last-label, and intentional dual-TF micro + Champion guards/exits mean **Champion paper ≠ offline H1 vessel**. Spine claims about dual-TF and H-1001 non-replacement are **code-aligned**; claims of full offline parity would be **false**.

**Critical mismatches (short list):**

1. Live stoch birth: `per_candle_regime=None` (no territory/RAP HMM).  
2. Selector applies weights/params only — not full selected YAML economics.  
3. Selector params lag one poll after signal generation.  
4. Aggregate conf uses legacy vol/trend; named thresholds only later.  
5. Offline full-series Viterbi labels ≠ live decision-time labels.  
6. Micro + guards + bc4 exits on live, absent from research_bt H1 vessel.
