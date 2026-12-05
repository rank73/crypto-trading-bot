# A4 — Risk Management & Position Sizing Audit (v0.1)


> **Hierarchy amendment (2026-07-14):** Champion Soak is the **single source of truth for live economics** (promotion/edge). Sacred = secondary comparator only (not peer/gold). Other soaks = exploratory. H1 harness = offline gold standard to beat/explain. See `03_STANDING_RULES_FOR_AGENTS.md`.

**Agent:** A4  
**Date:** 2026-07-14  
**Primary scope:** Live champion soak — `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Primary code path:** pre-filters → entry guards → harness execution bridge → Kelly sizing → RiskManager kill/daily limits  
**User intuition to test:** risk gates may be a **strength** — **largely confirmed**.

---

## Executive summary

Champion paper risk is a **layered gate stack**, not a single `check_risk_limits` call. Live pre-trade filters (freshness, cooldown, confidence, anti-chase, short ban, regime caps, scale-in, slot-release) do most of the entry discipline; harness sizing + exposure/kill/daily limits sit underneath. Live ops snapshot (2026-07-14) shows **kill switch OFF**, **DD ≈ 0.17%**, **equity_drift $0**, **5 open BTC longs**, **~$1,388 deployed**, **21 `global_same_side_total_cap` rejections** this session slice — gates are **active and binding**.

**Strengths (confirm intuition):** multi-layer pre-trade gates, fixed economic-equity kill switch, anti-chase + dynamic scale-in, short disable, same-side caps that actually fire.

**Gaps:** portfolio concentration (all long BTC), dual-path Kelly/config drift, bare-`KellyConfig()` residual, `$50` floor hardcode vs yaml min, `trailing_params_from_trade` still defaults `enabled=True` on restore, PortfolioDecisionEngine not on live path.

---

## Pre-trade gate order (live champion)

Order when `enable_execution_helpers_parity: true` (champion):

| # | Stage | Module | Champion effect |
|---|--------|--------|-----------------|
| 1 | Regime SL/TP graft | `live_execution_adapter.apply_regime_sl_tp_to_signal` | Always (pre-filter) |
| 2 | Freshness | `apply_live_signal_freshness_filter` | Drop bars older than 1.5× TF |
| 3 | Emit-once | `apply_live_signal_emit_once` | One decision per 15m fingerprint |
| 4 | Research entry context | `apply_research_entry_context_filters` | Usually no-op (research sleeve off) |
| 5 | Regime/strategy blacklist | `filter_signals_by_regime_strategy_blacklist` | Empty blacklist in champion |
| 6 | Signal cooldown | `apply_live_signal_cooldown` | Regime-specific (e.g. bear_trend 15m) |
| 7 | Confidence floor | `apply_live_regime_confidence_filter` | e.g. bear_trend 0.25, low_vol 0.50 |
| 8 | SMC | `apply_smc_filtering` | **Off** (`smc_filters.enabled: false`) |
| 9 | Anti-chase: re-entry ceiling | `apply_reentry_ceiling_filter` | Block long ≥ 0.995 × recent TP |
| 10 | Anti-chase: extension | `apply_extension_guard_filter` | bear_trend near 48h high + RSI≥55 |
| 11 | GRC structure / defensive rotation | `grc_research_filters` | structure_gate off; hybrid rotation on |
| 12 | Micro-confirmation | `micro_confirmation` | 1m filter_at_close (+ size reduce) |
| 13 | Short ban | `apply_allow_short_trading_filter` | `allow_short_trading: false` |
| 14 | Live entry guards | `apply_live_regime_entry_guards` | Caps, scale-in, slot_release, cooldowns |
| 15 | Kelly + SL/TP re-apply | `apply_execution_helpers_to_signal` | Sizing meta (may be re-done in harness) |
| 16 | Opposite-exit check | `check_exits_for_incoming_signals` | Before open |
| 17 | Short ban (again) | engine execute path | Defense in depth |
| 18 | Harness entry | `process_execute_trades_signal` | max_concurrent, safety rails, Kelly, open |
| 19 | Non-harness only | `check_risk_limits` + max_concurrent in `_process_entry_signal` | Harness **skips** this function |

**Sources:** `trading_bot/live_signal_filters.py` (`apply_live_pre_execution_filters`), `trading_bot/engine.py` (loop), `trading_bot/execution.py` (`_execute_signals_harness` vs `_process_entry_signal`), `trading_bot/vectorized_backtester.py` (`process_execute_trades_signal`).

**Champion yaml caps (binding layer 14 + 18):**

```yaml
max_concurrent_positions: 8
max_position_value_usdt: 5000.0
max_total_exposure: 50000
max_drawdown_pct: 20.0
# live_entry_guards.global:
max_same_side_symbol: 3   # extendable to 4 via scale-in
max_same_side_total: 5
# regimes: bear_chop open 3 / same-side 2 (+ dynamic ladder)
#          bear_trend open 2 / same-side 2
```

**Implication:** `max_same_side_total: 5` binds **before** `max_concurrent_positions: 8` on a BTC-only book. Session metrics show **0** `rejections_max_concurrent` vs **21** `global_same_side_total_cap` — evidence that entry guards, not the crude concurrent counter, are the real brake.

---

## Kill switch / DD / daily loss realism

### Equity definition (current)

`ExecutionEngine._total_equity()`:

- **Economic equity** = `initial + realized + unrealized`
- Harness also considers `cash + deployed_notional + unrealized` and takes `max(...)` so free-cash deploy does not look like a loss
- `get_pnl()` feeds this into `reconcile_daily_start_balance` + `reconcile_drawdown_peak`

`RiskManager.update_balance` / kill:

- Peak tracking + DD% with `Decimal`
- Kill when `_current_drawdown_pct >= max_drawdown_pct` (20%)
- `reconcile_drawdown_peak`: if peak >> equity and kill would fire, **reset peak** (soak false-HALT fix)

Daily loss:

- 5% vs `_daily_start_balance` (UTC day reset)
- `reconcile_daily_start_balance` pulls baseline forward when equity is healthy vs inflated cash-only start

### Live evidence (2026-07-14 `champion_status.json`)

| Field | Value |
|-------|-------|
| total_balance | 10011.10 |
| expected_equity | 10011.10 |
| equity_drift_usd | **0.0** |
| drawdown_pct | 0.1684 |
| kill_switch_active | **false** |
| daily_loss_triggered | **false** |
| equity_source | harness_economic_equity |

### Tests

`trading_bot/tests/test_drawdown_kill_switch.py`, `tests/test_harness_equity_drift.py` cover:

- realized included (not stale init)
- inflated peak cleared
- harness deployed margin not counted as daily loss
- stacked positions after close not tripping 5% CB

---

## Kelly floor, bare KellyConfig, sizing paths

### Paths

| Path | Kelly fraction source | Multipliers | Floor |
|------|----------------------|-------------|-------|
| **Harness / BT** (`init_execute_trades_runtime` + `create_new_position_from_signal`) | `POSITION_MAX_RISK_PCT` (champ **0.05**) | `KELLY_POSITION_SIZING` defaults (bear_trend **0.50**, etc.) | Hard **$50** in `calculate_kelly_position_size_with_sizer` |
| **Live adapter** (`apply_execution_helpers_to_signal`) | `RISK_PERCENTAGE/100` (champ **0.01**) | `POSITION_REGIME_MULTIPLIERS` or bare defaults if `KELLY_CONFIG` missing | Same $50 wrapper |
| **RiskManager.calculate_position_size** | synthetic/stats path | from `kelly_config` dict | No $50 hard floor (uses min_pct) |

Champion open notionals (~$227–$443) match **harness** math:  
`risk≈1–5% × free capital × regime mult` (low_vol_ranging ×1.0 → larger leg `:28` ~$443).

### $50 floor

Enforced last in `calculate_kelly_position_size_with_sizer` (hardcoded `50.0`).  
Champion yaml `position_sizing.min_position_value_usdt: 20.0` is **not** read by that wrapper — config and code disagree (floor is stricter than yaml; AGENTS invariant still held).

`calculate_kelly_position_size` (simpler helper) documents a floor but does **not** apply it to the returned value (dead comment / incomplete path).

### Bare `KellyConfig()`

Still present as fallback in `create_new_position_from_signal` when `kelly_config is None`. Harness always passes a real config; **violation risk is residual for alternate call sites**. Live adapter constructs `KellyConfig(kelly_fraction=0.25, regime_risk_multipliers=POSITION_REGIME_MULTIPLIERS)` — if multipliers dict is **empty** `{}`, `__post_init__` does **not** inject defaults (only when `None`), so regime de-risk silently becomes 1.0 on that path.

---

## Caps, scale-in, anti-chase

### Caps (working)

- Global same-side symbol 3 (4 if dynamic scale-in qualifies on bear_chop)
- Global same-side total **5** — **binding** (21 rejections)
- Regime open/same-side (bear_trend 2/2, bear_chop 3/2)
- Slot release can free a fee-positive idle leg before hard reject
- Stale rotation: losers can be exempt from cap count (`exempt_losers: true`) so recovery adds possible while winners occupy slots

### Dynamic scale-in (`entry_guard_scale_in`)

bear_chop only when enabled: `stoch_k ≤ 15`, spacing ≥ 15m, optional ATR% ≥ 0.003 → extend same-side/open/global symbol caps. Documented intent: controlled ladder, not unbounded stack.

### Anti-chase (`entry_anti_chase`, 2026-07-11)

- Re-entry ceiling from ledger TP exits (48h)
- Extension guard in bear_trend near rolling high + RSI  
Unit tests: `trading_bot/tests/test_entry_anti_chase_filters.py`.

### Stress note

With 5 longs open, **all new longs** hit total cap; book is static until TP/max_hold/slot_release/purge. That is intentional risk control but can starve recovery if price continues to move and all slots are mid-drawdown (stale_rotation + slot_release partially mitigate).

---

## Position concentration

| Observation | Evidence |
|-------------|----------|
| Universe BTC-only | `watchlist: [BTC/USDT]` |
| Direction one-way long | `allow_short_trading: false`; open book 5× long; 20 short rejections |
| Regime cluster | open_by_regime: bear_trend 4, low_vol_ranging 1; closed bear_trend 21/27 |
| Deployed | ~$1,388 (~13.9% of $10k equity) vs max_position $5k and max_exposure $50k (loose absolute caps) |
| Correlated risk | No multi-asset hedge; stack = leveraged directional BTC beta via 5 legs |

**Historical Jul 9 note** (“all long BTC, single regime”) **still true** in structure; slight regime mix on open book does not change portfolio correlation.

`PortfolioDecisionEngine` exists (`trading_bot/portfolio/decision_engine.py`) with edge-budget / defense mode sketches but is **not** on the champion pre-trade path — concentration is managed only by same-side / regime counts, not by portfolio VaR or net beta.

---

## Jul 9 risk-related P1 re-verification

| Jul 9 ID | Claim | Status in code (2026-07-14) | Evidence |
|----------|-------|------------------------------|----------|
| **O-P1** false equity HALTs | Harness HALT when uPnL=0 + opens | **FIXED** for equity identity | `_total_equity`, reconcile_*, `_expected_equity`, drift=$0, kill-switch tests |
| **E-P1** trailing default on restore | `trailing_params_from_trade` defaults `enabled=True` | **STILL PRESENT** | `execution_helpers.py` ~1758–1773: missing/empty frozen → `enabled=True` |
| Cap / concentration advisories | one-way long book | **STILL PRESENT** (by design + config) | status open stack + shorts disabled |
| Kill switch health | OFF, low DD | **OK** | status kill_switch_active false |

**Note:** Historical soak_events HALT count is an ops artifact of the pre-fix window; current math path is consistent. Residual risk is **re-enable trailing globally** without restore backfill → restored legs trail again (E-P1).

---

## Findings

### A4-001  
**Severity:** INFO  
**Component:** Pre-trade filter stack / entry guards  
**Claim:** Risk gates are a live-path **strength** — multi-layer, config-driven, observable, and currently binding.  
**Evidence:** Gate order in `live_signal_filters.apply_live_pre_execution_filters`; champion yaml guards; session `rejection_reason_counts`: `global_same_side_total_cap=21`, `short_trading_disabled=20`; kill switch off / low DD.  
**Impact on edge validity:** Positive for capital preservation and stack control; may reduce trade count vs H1 (validation risk, not blow-up risk).  
**Hypothesis / recommendation:** Keep guards; document funnel “cap blocked ≠ signal quality fail” for economic analysis.  
**Confidence:** high  
**Cross-refs:** User intuition; Jul 9 funnel notes  

---

### A4-002  
**Severity:** INFO (resolved P1)  
**Component:** Kill switch / equity mark  
**Claim:** Drawdown kill switch and daily loss now use **economic equity** (initial + realized + unrealized / harness max cash+deployed), with false-peak reconcile.  
**Evidence:** `execution.py` `_total_equity`, `get_pnl`; `risk_manager.reconcile_drawdown_peak` / `reconcile_daily_start_balance`; tests `test_drawdown_kill_switch.py`, `test_harness_equity_drift.py`; live `equity_drift_usd=0`, `drawdown_pct=0.17`.  
**Impact on edge validity:** Removes systematic false HALTs that distorted soak continuity.  
**Hypothesis / recommendation:** Treat Jul 9 O-P1 as code-closed; keep regression tests green.  
**Confidence:** high  
**Cross-refs:** Jul 9 O-P1  

---

### A4-003  
**Severity:** P2  
**Component:** Live Kelly adapter vs harness Kelly  
**Claim:** Dual sizing semantics: harness uses `POSITION_MAX_RISK_PCT` (5%) + full `KELLY_POSITION_SIZING` multipliers; live adapter uses `RISK_PERCENTAGE` (1%) and may build `KellyConfig` with **empty** `POSITION_REGIME_MULTIPLIERS` (no default fill for `{}`).  
**Evidence:** `live_execution_adapter.apply_execution_helpers_to_signal` L184–199; `vectorized_backtester.init_execute_trades_runtime` L540–547; `create_new_position_from_signal` L2714–2723; champion yaml has no `kelly_position_sizing` block (code defaults apply only on BT/harness init).  
**Impact on edge validity:** Harness path (champion) is coherent; non-harness or meta-only adapter sizing mis-reports risk and could under/over-size if paths diverge.  
**Hypothesis / recommendation:** Single factory: build `KellyConfig` from `config.KELLY_POSITION_SIZING` always; use one risk_pct source; unit-test adapter == harness notional for same capital/regime.  
**Confidence:** high  
**Cross-refs:** AGENTS.md bare Kelly / floor; lessons §3  

---

### A4-004  
**Severity:** P2  
**Component:** `create_new_position_from_signal`  
**Claim:** Bare `KellyConfig()` fallback remains — AGENTS.md / invariants forbid bare objects on hot paths.  
**Evidence:** `execution_helpers.py` L2705–2707; AGENTS.md L128; `docs/backtester-invariants.md` §3.  
**Impact on edge validity:** If any caller omits `kelly_config`, regime mults become defaults (legacy keys) and may mis-size vs 4-state HMM.  
**Hypothesis / recommendation:** Raise if `kelly_config is None` on production paths; only allow bare in unit tests.  
**Confidence:** high  
**Cross-refs:** A4-003  

---

### A4-005  
**Severity:** P3  
**Component:** Position floor  
**Claim:** Final floor is hardcoded `$50` in `calculate_kelly_position_size_with_sizer`; champion yaml `min_position_value_usdt: 20` is ignored; simpler `calculate_kelly_position_size` does not apply floor to return.  
**Evidence:** `execution_helpers.py` L888–892 vs L539–544; yaml L115–117.  
**Impact on edge validity:** Low for champion (live sizes ≫ $50); config drift risk if ops lower floor expecting yaml control.  
**Hypothesis / recommendation:** Read `POSITION_MIN_POSITION_VALUE_USDT` (default 50); apply floor in all public size helpers.  
**Confidence:** high  
**Cross-refs:** AGENTS.md $50 floor  

---

### A4-006  
**Severity:** INFO  
**Component:** Cap hierarchy  
**Claim:** Same-side total/symbol caps are the **effective** concurrency control; `max_concurrent_positions: 8` is a soft outer bound rarely hit on BTC-only soak.  
**Evidence:** status metrics max_concurrent rejections 0 vs total_cap 21; open_positions=5 (= total cap).  
**Impact on edge validity:** Correct for concentration control; analysts should not use max_concurrent alone for “capacity” diagnostics.  
**Hypothesis / recommendation:** Align metrics/docs: primary capacity = `max_same_side_total` / regime caps.  
**Confidence:** high  

---

### A4-007  
**Severity:** P2  
**Component:** Portfolio concentration  
**Claim:** Book is systematically **all long BTC** with multi-leg stack; absolute exposure caps ($50k) do not constrain ~$1.4k stacks; no correlation / net-beta budget on live path.  
**Evidence:** watchlist BTC-only; shorts disabled; open_positions_detail 5× long; deployed_entry_notional 1388; PortfolioDecisionEngine not wired.  
**Impact on edge validity:** Tail risk is single-asset crash / correlated SL cascade; edge attribution confounded with BTC beta.  
**Hypothesis / recommendation:** Explicit max portfolio long notional % of equity; optional net exposure limit; consider PortfolioDecisionEngine on live proposals.  
**Confidence:** high  
**Cross-refs:** Jul 9 concentration advisory; Phase 2 risk posture (shorts disabled)  

---

### A4-008  
**Severity:** INFO  
**Component:** Anti-chase + dynamic scale-in + slot_release  
**Claim:** Post–Jul 9 additions improve entry quality under cap pressure without unbounded scale-in.  
**Evidence:** `entry_anti_chase_filters.py`, yaml `entry_anti_chase` / `dynamic_scale_in` / `slot_release`; tests for anti-chase; Jul 9+ SLOT_RELEASE notes.  
**Impact on edge validity:** Positive if filters reduce chase entries after TP; scale-in requires stoch deep + spacing.  
**Hypothesis / recommendation:** Track rejection codes `reentry_above_tp_band`, `extension_guard`, scale-in unqualified in soak_funnel for ablations.  
**Confidence:** med-high  

---

### A4-009  
**Severity:** P1 (open)  
**Component:** Restore / trailing params  
**Claim:** `trailing_params_from_trade` still defaults **`enabled=True`** when `trade.trailing_params` missing/empty — Jul 9 **E-P1** not fixed in code.  
**Evidence:** `execution_helpers.py` L1748–1780; champion yaml trailing global off mitigates **new** opens, not incomplete restored trade dicts if trail re-enabled.  
**Impact on edge validity:** Can reintroduce Jul 7–8-style exit mix distortion.  
**Hypothesis / recommendation:** Default enabled from `TRAILING_STOP_ENABLED` / global config; never True when config off; backfill trailing_params on ledger restore.  
**Confidence:** high  
**Cross-refs:** Jul 9 E-P1, E-P0  

---

### A4-010  
**Severity:** P2  
**Component:** Harness vs RiskManager gate split  
**Claim:** Harness execution path **does not call** `RiskManager.check_risk_limits` (kill/exposure/per-position max) at entry; relies on max_concurrent + pre-filters + economic equity updates on status/pnl loop.  
**Evidence:** `execution._execute_signals_harness` has no `check_risk_limits`; only `_process_entry_signal` L941 does. Kill/daily checked in engine loop via `get_pnl` + `check_daily_loss_limit`.  
**Impact on edge validity:** Entry not blocked mid-cycle by kill switch until next loop check; max_total_exposure on RiskManager may lag if exposure not updated consistently.  
**Hypothesis / recommendation:** Call `check_risk_limits` (or shared gate) before harness open; or document intentional design (kill is loop-level flatten).  
**Confidence:** med  
**Cross-refs:** A4-002  

---

### A4-011  
**Severity:** P3  
**Component:** RiskManager position map  
**Claim:** `RiskManager._current_positions` is **symbol-keyed** and can overwrite multi-leg same-symbol books; multi-leg exposure is tracked via `add_exposure_for_position` on ExecutionEngine list — dual models.  
**Evidence:** `risk_manager.open_position` / `update_position` dict by symbol; execution multi-id list + `add_exposure_for_position`.  
**Impact on edge validity:** Low if only add/remove exposure path used; high if any code path uses RM symbol map for risk decisions on stacked legs.  
**Hypothesis / recommendation:** Deprecate symbol map for multi-leg; single source = execution open list.  
**Confidence:** med  

---

### A4-012  
**Severity:** P2  
**Component:** Sizing “Kelly” label vs true Kelly  
**Claim:** Live/harness sizing is **risk_pct × regime mult × bounds**, not empirical Kelly from win rate/payoff (true Kelly in `KellyPositionSizer.calculate_kelly_fraction` is largely unused on champion path).  
**Evidence:** harness uses `POSITION_MAX_RISK_PCT` / confidence-scaled risk then **re-overwritten** in `create_new_position_from_signal` with max risk; stats-based Kelly requires trade_count≥10 etc.  
**Impact on edge validity:** Naming overstates sophistication; actual risk is fixed-fraction with regime haircut — fine if documented, misleading for research claims.  
**Hypothesis / recommendation:** Rename to “regime-aware fixed-fraction sizing” in ops docs; or wire true Kelly only after N closed trades with floors.  
**Confidence:** high  

---

### A4-013  
**Severity:** INFO  
**Component:** Circuit breakers  
**Claim:** Layered hard stops exist: DD kill 20%, daily loss 5%, consecutive-loss counter (3), safety_rails max_dd_per_trade −20%, shorts off.  
**Evidence:** `risk_manager` kill/daily/consecutive; champion safety_rails + allow_short_trading false; engine flattens on daily loss.  
**Impact on edge validity:** Strong capital backstop; safety_rails −20% is very wide (near portfolio kill).  
**Hypothesis / recommendation:** Review `max_dd_per_trade_pct: -0.2` tightness vs SL (~5–7%); consider tighter trade-series rail for soak.  
**Confidence:** med  

---

### A4-014  
**Severity:** P3  
**Component:** Confidence-scaled size discarded  
**Claim:** `process_execute_trades_signal` computes confidence-scaled `risk_pct` and size, then `create_new_position_from_signal` recalculates from **max** risk pct — first calculation is dead for final size (unless scale-in path).  
**Evidence:** `vectorized_backtester.py` L754–816 vs `execution_helpers.py` L2714.  
**Impact on edge validity:** Minor; reduces intended confidence modulation of size.  
**Hypothesis / recommendation:** Pass `risk_pct` into create_new_position; single size choke point.  
**Confidence:** high  

---

## Gate map (one-page)

```
Signal
  → SL/TP graft
  → freshness → emit-once → research ctx → blacklist
  → cooldown → confidence → [SMC off]
  → anti-chase (TP ceiling, extension)
  → GRC rotation
  → micro-confirm
  → short ban
  → entry guards (caps / scale-in / slot_release / cooldowns)
  → Kelly meta (adapter)
  → exit-before-entry
  → HARVEST: harness process_execute_trades_signal
        → safety rails → max_concurrent → Kelly size → open
  → LOOP: equity mark → daily loss / kill status
```

---

## Severity rollup

| Sev | Count | IDs |
|-----|-------|-----|
| P0 | 0 | — |
| P1 | 1 | A4-009 (trailing restore default) |
| P2 | 6 | A4-003,004,007,010,012,014-related split |
| P3 | 3 | A4-005,011,014 |
| INFO | 5 | A4-001,002,006,008,013 |

**Bottom line:** User intuition holds — **risk gates are a strength** for the live champion. Remaining risk work is **concentration**, **sizing path hygiene**, and **E-P1 trailing restore default**, not “missing kill switch.”

---

## Artifacts consulted

- `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`
- `trading_bot/live_signal_filters.py`, `entry_guard_*.py`, `entry_anti_chase_filters.py`
- `trading_bot/risk_manager.py`, `execution.py`, `execution_helpers.py`, `live_execution_adapter.py`
- `trading_bot/vectorized_backtester.py`, `harness_execution_bridge.py`
- `trading_bot/strategies/kelly_position_sizer.py`
- `docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md`
- `logs/paper_status/champion_status.json` (2026-07-14)
- `AGENTS.md`, `docs/backtester-invariants.md`, `tasks/lessons.md` §2–3
- Tests: `test_drawdown_kill_switch.py`, `test_harness_equity_drift.py`, `test_entry_anti_chase_filters.py`

---

*A4 v0.1 — Risk & Position Sizing — 2026-07-14*
