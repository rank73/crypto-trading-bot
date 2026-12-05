# D3 — Risk, sizing, slots, caps, exits

**Agent:** D3  
**Campaign:** `docs/audits/champion-deep-e2e-2026-07-20/`  
**Mode:** READ-ONLY  
**As-of live seed:** 2026-07-20 ~16:48 UTC (`logs/paper_status/champion_status.json`)  
**Config:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Arm:** `champion_bc72h_progress_dynamic` · harness path **ON**

---

## Verdict

**Exit-path fidelity is degraded for economic measurement, not for basic SL/TP wiring on the harness book.**

| Layer | Verdict |
|-------|---------|
| Live open SL/TP | **Healthy** — `:32` bear_trend long has SL −5% / TP +4% matching yaml graft |
| Harness MTM SL/TP/max_hold wire | **Present** — `process_harness_mark_to_market` → `check_exits_for_signal` with `MAX_HOLD_HOURS=336` |
| Config trail | **OFF** (global + all regime blocks) |
| Sample fidelity | **Broken** — exit mix trail14 · purge10 · slot5 · TP3 · SL0 · max_hold0 · manual3 → canonical share **8.57%** |
| Max-hold as living policy | **Structurally unreachable under restarts** — 48h startup purge dominates 336h hold |
| SL zero-count | **Mostly structural competition**, not a dead probe on current code path |
| Slot release | **Live and truncating runners** (fee-positive 0.4–0.7% closes vs 4% TP design) |

**Overall D3 grade:** **DEGRADED (measurement / sample hygiene P0–P1; live probe path for protective exits OK on harness).**

---

## Design snapshot (Champion effective)

| Control | Config / code | Live status |
|---------|---------------|-------------|
| `max_hold_hours` | 336 · `regime_max_hold_hours.default: 336` | Status reports 336; remaining on `:32` ~307h |
| SL / TP | bear_trend 5%/4%; bear_chop & LVR 7%/4% | `:32` SL 61074.67 / TP 66860.69 @ entry 64289.13 |
| Trailing | `trailing_stop.enabled: false` all regimes | No new trail expected while freeze holds |
| Stale restore purge | Default **48h** (`ExecutionEngine._max_restored_position_age_hours`) | 10 ledger closes |
| Slot release | **enabled** · preserve 0.6% · min_age 4h · cap-blocked only | 5 ledger closes |
| Caps | global same-side symbol 3 / total 5; bear_trend open/same-side **2**; bear_chop dyn scale-in to 4 | 1 open — not blocking now |
| Sizing | Kelly + `max_risk_pct: 0.05`; min value yaml $20; validator min qty **0.001** | `:32` size ~0.00337 (~$217); session `rejections_order_size: 0` |
| Funding / max concurrent | funding ON · `max_concurrent_positions: 8` | — |

---

## Findings

### F-D3-001 — 48h stale restore purge vs 336h max_hold contradiction
- **Severity:** P0 (sample / policy fidelity)
- **Class:** design_risk · measurement_lie
- **Claim:** Startup purge closes ledger-restored opens older than **48h by default**, so the advertised **336h max_hold** almost never gets a clean chance to fire when the process restarts.
- **Evidence:**
  - `./trading_bot/execution.py` `_max_restored_position_age_hours` → default `48.0` when yaml `soak.max_restored_position_age_hours` unset; Champion yaml has **no** override.
  - `purge_stale_restored_positions` closes with `exit_reason="stale_restored_purge"`.
  - Ledger: 10 purges including holds **62h, 109h, 155h** — all ≪ 336h (`logs/paper_status/ledger/champion_closed_trades.jsonl` seq 28–30, 34–35).
  - Status: `exit_reason_counts.max_hold: 0`, `max_hold_hours: 336`.
  - RESEARCH_LOG already notes restart purge of `:28`/`:30`.
- **Impact:** Max-hold is a **policy fiction** under operational restarts. Economic sample is dominated by purge/ops exits; edge claims using full closed set are contaminated. Runners that would test 14-day hold thesis die at restart.
- **Recommended action (do not execute):** Align purge age with max_hold (e.g. `≥ max_hold_hours` or `0` disable while soak is SOT), **or** document purge as intentional ops hygiene and **exclude** purges from economic windows; set explicit `soak.max_restored_position_age_hours` in Champion yaml so the default is not silent.

---

### F-D3-002 — SL never fires: wide SL + competing exits, not missing harness probe
- **Severity:** P1
- **Class:** design_risk · measurement_lie (if read as “SL broken”)
- **Claim:** Ledger **SL = 0** is explained by (a) SL 5–7% adverse vs TP 4% favorable, (b) trail/purge/slot/manual removing book before deep MAE, (c) live path **does** evaluate SL on harness MTM.
- **Evidence:**
  - Live `:32`: stop_loss 61074.67 ≈ entry×(1−0.05); take_profit 66860.69 ≈ entry×(1.04); age ~28.6h; mark ~+1.75% — nowhere near SL.
  - Closed adverse returns in ledger rarely exceed ~−1.2% (e.g. purge seq 18); trail/slot/purge exit long before −5%.
  - Harness: `process_harness_mark_to_market` → `check_exits_for_signal` → `check_exit_conditions_for_position` checks `check_stop_hit` first when `check_protective_stops_per_candle` true (Champion: true).
  - Early trades used **10% TP** fallback (e.g. seq 3 TP 70382 on entry 63984) — SL still ~5%; still no SL hits.
- **Impact:** Zero SL is not proof SL code is dead. Interpreting SL=0 as integrity failure mis-ranks work. Real risk: **asymmetric exit economics** (easy TP / hard SL) plus ops exits truncate the loss tail in the ledger → optimistic sample shape.
- **Recommended action:** Keep SL probe in soak metrics (distance-to-SL gauges already exist). For clean edge windows, require post-trail-off + post-purge-policy windows; optionally log MTM “nearest exit” hits that almost fired.

---

### F-D3-003 — Trail OFF config; historical trail closes + residual code surfaces
- **Severity:** P1 (sample) / P2 (residual code)
- **Class:** measurement_lie · bug (partial)
- **Claim:** Config trail is OFF and integrity freeze defaults OFF, but ledger has **14 trailing_stop** closes (mostly Jul 7–8 ultra-short holds; one Jul 13). Residual code can still *activate* trail on RiskManager’s single-symbol map without honoring `TRAILING_STOP_ENABLED`.
- **Evidence:**
  - Yaml: `trailing_stop.enabled: false` + every `regime_adjustments.*.enabled: false`.
  - `resolve_trailing_stop_params` / `measurement_integrity.collect_effective_integrity_params` default trail OFF.
  - Restore path: `ensure_trade_exit_freeze` + open-ledger restore force `trailing_stop_active=False` when global OFF (`soak_persistence.restore_into_execution`, `execution_helpers.ensure_trade_exit_freeze`).
  - **Residual:** `engine._on_ticker_update` → `risk_manager.update_trailing_stop` **without** checking `TRAILING_STOP_ENABLED`; activation when `USE_REGIME_ADAPTATION` (`risk_manager.py` ~406–428). Return value is **discarded** (no close), and harness multi-id book is not `RiskManager._current_positions` — so currently a **zombie path**, not the source of harness ledger trails.
  - Historical trail: seq 5–15 holds 0.05–0.25h, many **null SL/TP**, near-zero returns — pre-freeze / trail-on era contamination (Integrity Freeze 2026-07-15 documented missing yaml → trail ON).
  - Spine sentinel: “no new `trailing_stop` while config trail off” — post-freeze new trails should stay 0; Jul 13 seq 27 is boundary contamination.
- **Impact:** Canonical share depressed; any edge narrative including pre-freeze trail is invalid. Residual WS path is technical debt that can confuse future non-harness modes.
- **Recommended action:** Gate `RiskManager.update_trailing_stop` / `check_and_apply_exits` trail arm on `TRAILING_STOP_ENABLED`; assert soak sentinel metric (new trail count while OFF). Economic windows start after last trail close under trail-off config.

---

### F-D3-004 — Slot release economics: fee-positive truncation of designed TP path
- **Severity:** P1
- **Class:** design_risk · edge destruction
- **Claim:** Slot release is **enabled** on Champion and closes legs in the **technical-win band** (≈0.4% floor from 2× fee) **below preserve 0.6%**, i.e. deliberately cuts runners before 4% TP when a new entry is cap-blocked.
- **Evidence:**
  - Yaml: `live_entry_guards.global.slot_release.enabled: true`, `preserve_return_pct: 0.006`, `min_age_hours: 4`, `rotate_only_when_cap_blocked: true`.
  - `slot_release.is_release_eligible` / `attempt_slot_release_for_signal` attach `sig.slot_release_position_id`; `execution._maybe_execute_slot_release` closes with `exit_reason="slot_release"`.
  - Ledger examples: seq 16 ~+0.42%; seq 31 ~+0.60%; seq 32–33 ~+0.55% after multi-day holds (up to **93h**) — released instead of TP.
  - Plan doc `docs/plans/SLOT_RELEASE.md` still says yaml `enabled: false` — **stale vs live** (Champion is ON).
- **Impact:** Five closes (14% of mix) are ops-rotation, not thesis exits. Destroys path to designed TP; can inflate trade count while suppressing MFE. Not dual-accounting (single close reason), but **edge-destructive by design** under tight caps.
- **Recommended action:** Treat slot_release as contaminated for edge claims; ablation baseline vs ON (plan Phase E). Consider raise `preserve_return_pct` toward TP band or disable while measuring 4% TP thesis. Refresh SLOT_RELEASE.md.

---

### F-D3-005 — Engine-only exit poll omits max_hold (dead when harness ON)
- **Severity:** P2
- **Class:** bug (latent)
- **Claim:** Non-harness `_fetch_market_data` and `check_exits_for_incoming_signals` call `check_exit_conditions_for_position` **without** `max_hold_hours` / `current_timestamp`. Champion is harness-on so live max_hold is evaluated via MTM; dual-path drift remains.
- **Evidence:**
  - `execution.py` ~1441–1455: no `max_hold_hours` kwargs; ~733–748 same for incoming signals; harness early-return on `check_exits_for_incoming_signals`.
  - Harness path **does** pass max_hold (`vectorized_backtester.process_harness_mark_to_market` ~989–1003; static from `MAX_HOLD_HOURS`).
- **Impact:** Low while `enable_execution_helpers_parity` / harness remains true. High if someone flips harness off expecting parity.
- **Recommended action:** Pass `resolve_max_hold_hours_for_trade` + wall clock into engine-only exit checks; unit test both paths.

---

### F-D3-006 — Hardcoded 10% TP fallback when regime missing from exit_strategy
- **Severity:** P2
- **Class:** design_risk · historical measurement lie
- **Claim:** `calculate_regime_aware_sl_tp_for_signal` falls back to `take_profit_pct: 0.10` when regime block missing — explains early ledger TPs ~10% and accidental “harness fallback” comments in Champion yaml.
- **Evidence:**
  - `execution_helpers.py` ~961–966: `default_config.get('take_profit_pct', 0.10)`.
  - Yaml comments Phase F: “fixes accidental 10% harness fallback”; grafts only bear_chop / bear_trend / low_vol_ranging.
  - Early closed rows TP ≈ entry×1.10; later bear_trend TP = 4% correctly (seq 19–21).
- **Impact:** Pre-graft sample not comparable to current graft. Unknown/other regimes still get 10% TP if they appear.
- **Recommended action:** Fail closed or use explicit yaml `exit_strategy.default` matching Champion graft; reject silent 10%.

---

### F-D3-007 — Min qty 0.001 / min notional floors not currently zeroing Champion edge
- **Severity:** info
- **Class:** design_risk (latent)
- **Claim:** Exchange min qty 0.001 and notional $5 can return size 0.0 (skip trade) from `RiskManager.calculate_position_size`, but live Champion sizes are ~3× min qty; session order_size rejections = 0.
- **Evidence:**
  - `validators.ExchangeValidator.MIN_ORDER_QUANTITY = 0.001`; risk_manager returns 0.0 on “below minimum”.
  - Live size 0.00337 BTC; notional ~$217; yaml `min_position_value_usdt: 20`; helpers hardcode **$50** floor in `calculate_kelly_position_size_with_sizer` (inconsistent with yaml $20).
  - Status: `rejections_order_size: 0`.
- **Impact:** No current silent wipe of edge. Inconsistency of $20 yaml vs $50 helper floor can surprise sizing audits.
- **Recommended action:** Unify min floor to config; metric for undersized skips.

---

### F-D3-008 — Cap + stale_rotation: losers free slots; winners + caps block entries
- **Severity:** P2
- **Class:** design_risk
- **Claim:** With `stale_rotation.exempt_losers: true`, underwater legs do not count toward same-side symbol cap; winners ≥0.3% do. Combined with bear_trend **max_open_in_regime: 2**, book can block new entries while holding winners; slot_release then kills mild winners (F-D3-004).
- **Evidence:**
  - `entry_guard_cap_count.counts_toward_entry_cap` / yaml `stale_rotation`.
  - Session: 1 open; entries_opened 0 for **stale_signal** (589), not cap rejections — caps idle this session.
  - Historical slot releases prove cap-block path has fired earlier.
- **Impact:** Low right now; structural coupling of caps → slot release is the economic risk.
- **Recommended action:** Observe `global_same_side_*` / `regime_*_cap` rejection counters when book stacks; do not raise caps casually for measurement purity.

---

### F-D3-009 — Exit mix / canonical share: sample hygiene failure for edge claims
- **Severity:** P0 (measurement)
- **Class:** measurement_lie
- **Claim:** Only **SL+TP+max_hold = 3/35 ≈ 8.57%** of closes are “canonical”; 77%+ are trail/purge/slot/manual contamination.
- **Evidence:** `champion_status.json` `exit_reason_counts` + `exit_mix_canonical_share: 0.0857`.
- **Impact:** Full-ledger PnL (+$37.75 realized) is **not** a clean thesis outcome. Any promotion narrative from aggregate soak PnL is invalid without windowing.
- **Recommended action:** Define clean window: trail-off + no restart purge + slot_release OFF or excluded; recompute exit mix and PnL only there (S5 ownership).

---

### F-D3-010 — Live open book probe health (`:32`)
- **Severity:** info
- **Class:** ops
- **Claim:** Sole open long is coherent with design: bear_trend, SL/TP graft, 336h hold remaining, modest size, trail not required for current uPnL.
- **Evidence:** status `open_positions_detail[0]` position_id `BTC/USDT:32`, age_hours 28.56, hold_hours_remaining 307.44, harness_execution_path true, equity_drift_usd 0.
- **Impact:** Good control case for continued MTM; purge risk if process restarts after age >48h (F-D3-001) — **`:32` will be purge-eligible ~20h after this audit snapshot if restarted late.**
- **Recommended action:** If restart needed, either extend purge age first or accept contamination of this runner.

---

## Exit-path fidelity map (top findings)

```
Priority order on harness MTM / signal:
  1. stop_loss (intrabar low when bar extremes available)
  2. take_profit (intrabar high)
  3. trailing_stop (only if trailing_params.enabled / global ON)
  4. max_hold (needs timestamp — harness MTM uses wall clock)
  5. research no_progress (sleeve OFF on Champion)
  6. opposite signal (exit_on_opposite_signal: false)

Ops / non-thesis exits (bypass / precede thesis):
  • stale_restored_purge @ startup (48h)     ← dominates max_hold
  • slot_release @ cap-blocked entry
  • manual_close
```

| Question | Answer |
|----------|--------|
| Why SL never in ledger? | Wide SL; competing exits; markets didn’t print −5% while held |
| Why max_hold never? | Holds die at purge/slot/trail/TP long before 336h; restarts enforce 48h |
| Trail OFF but trail closes? | Historical pre-freeze + early Jul; harness freeze now OFF; residual WS path non-closing |
| Purge vs max_hold? | **Direct contradiction** (F-D3-001) |
| Slot release edge? | Yes — truncates 0.4–0.6% winners (F-D3-004) |
| Min qty zeroing? | Not on current book (F-D3-007) |
| Caps blocking? | Idle this session; historically drove slot_release |

---

## Cross-links

| ID | Domain |
|----|--------|
| S5 / D6 | Clean sample windows, exit mix accounting |
| D4 | Fee/funding on slot_release & purge closes |
| D1 | Harness vs engine dual path |
| D2 | Cap rejections vs stale_signal funnel (entries_opened=0) |

---

## Ranked backlog (D3-owned, owner-actionable)

| Pri | ID | Action |
|-----|-----|--------|
| P0 | F-D3-001 | Explicit purge age policy vs 336h max_hold; yaml override |
| P0 | F-D3-009 | Economic claims only on clean exit-reason window |
| P1 | F-D3-004 | Slot release OFF or excluded for TP thesis measurement; refresh plan doc |
| P1 | F-D3-002/003 | Document SL=0 as structural; freeze trail sentinel monitoring |
| P2 | F-D3-005 | Wire max_hold into engine-only exit poll |
| P2 | F-D3-003 residual | Honor TRAILING_STOP_ENABLED in RiskManager WS path |
| P2 | F-D3-006 | Kill silent 10% TP default |
| info | F-D3-007 | Unify min position floors |

---

## Reproduction / verification (read-only)

```bash
# Live exit mix + open SL/TP
python3 -c "import json; s=json.load(open('logs/paper_status/champion_status.json')); print(s['exit_reason_counts'], s['exit_mix_canonical_share']); print(s['open_positions_detail'])"

# Purge default
rg -n "max_restored_position_age|_max_restored" trading_bot/execution.py

# Trail config + resolver default
rg -n "TRAILING_STOP_ENABLED|enabled: false" experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml trading_bot/execution_helpers.py | head

# Slot release rules
rg -n "slot_release|preserve_return" experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml trading_bot/slot_release.py | head
```

---

**Agent D3 complete.** No restarts, no config changes, no commits of secrets/runtime.
