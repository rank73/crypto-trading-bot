# A5 — Execution, Slippage & Infrastructure Audit (v0.1)


> **Hierarchy amendment (2026-07-14):** Champion Soak is the **single source of truth for live economics** (promotion/edge). Sacred = secondary comparator only (not peer/gold). Other soaks = exploratory. H1 harness = offline gold standard to beat/explain. See `03_STANDING_RULES_FOR_AGENTS.md`.

**Agent:** A5 (Execution, Slippage & Infra)  
**Date:** 2026-07-14  
**Scope:** PRIMARY live-champion soak (`paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`) vs H1 harness baseline; SECONDARY research path noted as **research-only**.  
**Ground truth:** Jul 9 soak diagnostic + ledger re-verify (27 closed rows as of audit).  
**User intuition tested:** WEAK area — exit fidelity vs H1 and costs. **Confirmed weak.**

---

## Top summary (read this first)

| Area | Verdict | Severity |
|------|---------|----------|
| Entry/exit fill model | Paper champion ≡ harness on **close + adverse slip**; **not** next-open; live MTM uses **ticker last** | P1 |
| Fees | `fee_rate=0.001` round-trip wired; break-even ≈ 0.2% | INFO / solid |
| Funding | Gated ON in config; ledger shows **all `funding_paid=0`** on 27 closes; one-way cost only | P1 |
| Slippage | 0.08% basis × vol mult; entry+exit adverse | INFO |
| Dual exit path | Harness path **skips** legacy `check_exits` / non-harness MTM; **engine-only closes** (slot_release / purge / manual) desync harness book | P1 |
| Trailing incident | Jul 7–8 P0 fixed in yaml; **post-fix trailing still possible** via restore/rehydrate default `enabled=True` (seq 27 on Jul 13) | P0/P1 re-verify |
| Restore SL/TP | Open ledger serializes SL/TP on position; **trade strips `trailing_params`**; harness closed rows often null SL/TP | P1 |
| Slot release | Paper-only economics; fee-positive rotation; not in H1 exit mix | P2 |
| Exit mix vs H1 | Structural: continuous MTM + ops exits vs signal-bar-only H1; 0 SL historically | P1 |
| Infra | Rate limit + WS reconnect present; **`execution_dry_run` not enforced in `place_order`**; software-only SL/TP | P1–P2 |

**Bottom line:** Champion paper is **not economically equivalent** to H1 on the exit path, even with `enable_execution_helpers_parity: true`. Shared helpers improve **entry sizing/SL-TP construction**, but **when** exits fire and **how** fill prices are sampled diverge. Contaminated trailing + purge/manual/slot_release dominate the 27-trade ledger; true SL/TP/max_hold path is under-exercised. User’s “weak exit fidelity / costs” intuition is **validated**.

### Ledger exit mix re-verify (27 closes, `champion_closed_trades.jsonl`)

| `exit_reason` | n | Notes |
|---------------|---|--------|
| `trailing_stop` | 14 | 13 during Jul 7–8 incident + **1 on 2026-07-13** (seq 27) after config `enabled: false` |
| `stale_restored_purge` | 5 | Startup ops; not H1 |
| `take_profit` | 3 | Jul 10; 4% bc4 graft — first healthy TP evidence |
| `manual_close` | 3 | Ops |
| `slot_release` | 2 | Paper-only rotation |
| `stop_loss` | **0** | Confirmed |
| `max_hold` | **0** | Confirmed (336h never reached on short soak holds) |

Matches orchestrator brief (14/5/3/3/2). Jul 9 narrative (0 TP at that snapshot) is **partially superseded** — 3 TPs landed after diagnostic date.

---

## 1. Entry/exit fill prices — paper vs harness

### 1.1 Signal / base price source

| Path | Base price | Evidence |
|------|------------|----------|
| H1 harness / vectorized | **Bar close** of signal bar (`df['close'].iloc[i]`) | `strategies/helpers/strategy_runners.py` stoch path `"price": float(df['close'].iloc[i])` |
| Paper champion harness path | Strategy signal price (same close semantics on last closed bar) → `signal_to_helper_dict` → `process_execute_trades_signal` | `execution.py` `_execute_signals_harness`, `live_execution_adapter.signal_to_helper_dict` |
| Paper MTM exits | **Ticker `last`** (not mid, not next open) | `execution.py` `_fetch_market_data` → `ticker.get("last")` |
| Slot release / purge / manual | Signal price or ticker last or entry fallback | `_maybe_execute_slot_release`, `purge_stale_restored_positions` |

**Neither path uses next-open fills.** Research and paper both mark entries off **close + adverse slippage**. Relative to real futures market orders, both are **optimistic on timing** (signal on closed bar, fill at that close ± slip).

### 1.2 Entry fill construction (shared harness core)

```text
base_price = signal["price"]          # close
slippage   = calculate_slippage(regime)  # if use_regime_adaptation
fill_long  = base_price * (1 + slip)
fill_short = base_price * (1 - slip)
```

Source: `vectorized_backtester.process_execute_trades_signal` (~L740–752).  
Paper non-harness path (not champion primary): connector fill then `apply_entry_slippage` (`live_execution_adapter.py`).

Champion: `enable_execution_helpers_parity: true` → `harness_execution_enabled()` true → **harness entry path**.

### 1.3 Exit fill construction

| Exit type | Fill price |
|-----------|------------|
| SL / TP hit | **Exact** `position.stop_loss` / `take_profit` (not market last) when probe hits |
| Trailing | `position.trailing_stop_price` |
| Max hold / signal / no_progress | Mark/signal price ± exit slippage |
| Slot release / purge / manual | Mark/last/signal (no stop snap) |

Exit adverse slip applied first for probes (`check_exit_conditions_for_position`):

- Long exit: `signal_price * (1 - slip)`
- SL/TP probes can use `bar_high`/`bar_low` **only if provided**

**Critical:** `check_exits_for_signal` does **not** pass `bar_high`/`bar_low`. H1 is **close-only** for protective checks (no wick simulation). Paper MTM also does not pass bar extremes (only MockConnector replay does). Paper **does** poll every ~60s with live last → denser sampling than H1’s signal-bar-only loop.

### 1.4 H1 exit cadence vs paper

```text
H1 execute_trades:
  for signal in filtered_signals:   # entry signals only
      process_execute_trades_signal(...)  # exits checked here
  close_final_positions(...)        # EOD force

Paper champion:
  every market_data_interval (~60s):
      _run_harness_mark_to_market(ticker last)  # exits without new signal
  on entry signals:
      process_harness_signal_dict (exits-before-entry + open)
```

**Finding A5-001** below: this is a primary root cause of exit-mix divergence.

---

## 2. Fees, funding, slippage

### 2.1 Fees (`fee_rate: 0.001`)

| Item | Behavior |
|------|----------|
| Config | Champion `fee_rate: 0.001` (0.1%/leg); config default elsewhere 0.0006 |
| Round-trip | `fee_math.round_trip_fee_pct` ≈ `2 * fee_rate` when entry≈exit → **0.2%** price move to break even |
| Technical win (slot release) | `technical_win_pct = 2 × RT fee display` with `fee_multiplier: 2.0` → **0.4%** |
| Accounting | Entry fee deducted in `execute_signal`; exit fees in `exit_position` via `compute_trade_fees` (gross − fees = net) |
| Capital model | Longs lock **full notional + fee** (spot-like), not futures margin |

**Strength:** Fee math is consistent between paper closes and harness `commission=FEE_RATE`.

**Gap:** Real Binance futures VIP/BNB rates differ; no maker/taker split; no live fill fee telemetry.

### 2.2 Slippage

| Param | Default / champion |
|-------|--------------------|
| `SLIPPAGE_BASIS_PCT` | 0.08 (0.08%) |
| High vol mult | 1.5 → 0.12% |
| Extreme mult | 2.0 → 0.16% |
| Application | Adverse both entry and exit when `USE_REGIME_ADAPTATION` |

`vol_state` often missing on live regime dicts → **medium** default → 0.08% only. Research with richer regime tags may apply higher slip (**research-only** nuance).

### 2.3 Funding

| Item | Status |
|------|--------|
| Config | `enable_funding_accrual: true` |
| Store | Binance public `fundingRate` history, 8h events, cache under `data/funding/` |
| Accrual | On each harness signal/MTM tick when enabled; finalized in `execute_exits` → `apply_funding_to_closed_trade` |
| Cashflow | Longs **pay** when rate > 0; **credits (longs receive) are ignored** — only `cf < 0` accumulates as `funding_paid` |
| Ledger fact | **All 27 champion closes have `funding_paid: 0.0`** including multi-day holds (e.g. seq 21 ~44h) |

Hypotheses for zero funding on ledger:

1. Paper funding store not preloaded with live window (MTM passes `df=None` to `maybe_create_funding_store` until first preload path).
2. Timestamp TZ / string issues zeroing `funding_times_between`.
3. Period of negative rates → one-way model records 0 paid and **no credit**.
4. Engine-only closes (`_close_position_by_id`) **never call** `apply_funding_to_closed_trade` — slot_release / purge / manual always 0 funding by construction.

**Edge validity:** H1 baseline claims “funding ON”; paper ledger does not demonstrate net funding drag. Cannot claim paper validated H1 cost stack.

---

## 3. Dual exit path / `check_exits` realism / restore gaps

### 3.1 Path gating (champion)

```text
enable_execution_helpers_parity: true
  → harness_execution_enabled() True
  → check_exits_for_incoming_signals: early return (no dual)
  → _fetch_market_data: harness MTM only (legacy per-position check skipped)
  → execute_signals → _execute_signals_harness
```

Legacy dual-path inflation (harness + `check_exits` both realizing PnL) is **mitigated when harness path is on**. Ledger dedup still important for historical duplicates (seq 3/4 closed multiple times Jul 7).

### 3.2 Residual dual-book problem (P1 — re-verified)

Engine-only closes **do not** remove the position from harness runtime:

| Close API | Engine book | Harness runtime | Funding |
|-----------|-------------|-----------------|---------|
| Harness MTM / process_signal | Updated via `_record_harness_closed_trade` | Updated | Yes (if store works) |
| `slot_release` | `_close_position_by_id` | **Stale until next sync** | No |
| `stale_restored_purge` | `_close_position_by_id` | Stale | No |
| `manual_close` | `_close_position_by_id` | Stale | No |

Next `_run_harness_mark_to_market` calls `sync_open_positions_from_engine`, which rebuilds harness trades from **engine trade dicts**.

### 3.3 Restore / rehydrate strips critical trade fields

`_sync_harness_open_positions` writes a **subset** trade to the engine:

- Includes: symbol, side, size, entry_price, entry_timestamp, strategy, confidence, regime, stop_loss, take_profit  
- **Omits:** `trailing_params`, funding fields, entry_context, mfe, etc.

`OpenPositionsLedger` serializes full trade dict on open — but if opens were recorded via stripped engine trade, **`trailing_params` never hit disk**.

On rehydrate (`trailing_params` missing):

```python
# execution_helpers.trailing_params_from_trade
# frozen missing → enabled defaults to True  (!!)
return TrailingStopParams(enabled=True, ...)
```

**Even with yaml `trailing_stop.enabled: false`**, any position that loses frozen params will trail.

### 3.4 Jul 9 high-severity claims — re-verify status

| Jul 9 ID | Claim | 2026-07-14 re-verify |
|----------|--------|----------------------|
| E-P0 | Trailing decimal-as-percent + trail on restored | **Incident real** (13 ultra-short trailing, null SL/TP, holds 0.05–0.25h). Config now `enabled: false`. Code still multiplies decimals×100 in `resolve_trailing_stop_params`. |
| E-P1 | `trailing_params_from_trade` defaults `enabled=True` | **Still true** (L1772–1773). |
| E-P2 | No SL/TP/trailing backfill on restore | **Partially open:** position SL/TP deserialize; `trailing_params` not frozen from global config on restore; engine↔harness strip worsens. |
| Dual exit inflate realized | Historical risk | **Gated off** for harness path; engine-only closes can still desync books. |
| 0 SL/TP/max_hold | At Jul 9 | **TP now 3** post-fix; SL/max_hold still 0. |
| Trailing post-fix | “No trailing since Jul 8 09:35” | **Falsified by seq 27** (`trailing_stop` 2026-07-13, hold 26.87h, −$2.68). |

### 3.5 `execute_exits` timestamp bug

```python
exit_position(..., exit_timestamp=trade.get('timestamp'))  # entry time, not exit
```

Harness closed rows often show `"exit_timestamp": "None"` while `hold_hours` is set from funding kwargs. Contaminates hold-time analytics and funding finalization inputs.

### 3.6 Intrabar realism

- No OHLC wick checks on paper live or H1 signal loop.  
- Paper 60s last-price sampling can hit TP/SL **between** 15m signals; H1 waits for next **filtered entry signal** (or finalization).  
- SL fill snaps to stop price → **optimistic** if gap through stop (no slippage on stop fill beyond probe slip).

---

## 4. Slot release economics

### 4.1 Rules (champion yaml)

```yaml
slot_release:
  enabled: true
  fee_multiplier: 2.0          # technical_win = 0.4% at fee 0.001
  preserve_return_pct: 0.006   # do not release winners ≥ 0.6%
  min_age_hours: 4
  rotate_only_when_cap_blocked: true
```

Eligibility band: **+0.4% ≤ uPnL < +0.6%**, age ≥ 4h, same symbol/side, only when cap would block new entry. Preference: oldest then smallest notional.

### 4.2 Observed

- Seq 16–17: two `slot_release` closes, ~+$1.78 net (matches Jul 9).  
- Fees recorded (`fees_paid` present).  
- Funding 0; `hold_hours` null (engine-only close path).

### 4.3 vs H1

**Slot release does not exist in H1.** It converts fee-positive idle legs into closed trades and frees stack capacity. That:

- Inflates trade count with small winners  
- Truncates right-tail of holds that H1 might take to TP/max_hold  
- Interacts with cap/dynamic scale-in (bear_chop extended caps)

**Not a TP substitute** by design, but **economically material** for soak vs H1 comparison.

---

## 5. Live vs harness exit mix — code-level root causes

| # | Mechanism | Effect on mix |
|---|-----------|---------------|
| R1 | Paper continuous MTM (60s last) vs H1 signal-bar-only exits | Paper hits TP/SL/trail **earlier and more often**; H1 defers until next entry signal |
| R2 | Trailing incident + default `enabled=True` on missing freeze | Paper: 14 trailing; H1 with trail off: 0 trailing |
| R3 | `stale_restored_purge` / restarts | 5 paper-only exits; can cut winners/losers at arbitrary marks |
| R4 | `slot_release` | 2 paper-only; H1 holds to SL/TP/max_hold |
| R5 | `manual_close` ops | 3 paper-only |
| R6 | Wide SL (5–7%) vs tight TP (4% bc4) + no trail intended | Natural path should be TP-heavy; SL rare until adverse trends — but soak too short / contaminated |
| R7 | `max_hold` 336h | No soak position held 2 weeks |
| R8 | Regime label skew (`bear_trend` soak vs H1 low_vol_ranging dominant) | Different SL/TP tables and signal density (**cross-ref A2/A3**) |
| R9 | Engine/harness desync after engine-only closes | Ghost risk + trailing re-enable on rehydrate |
| R10 | Funding not reflected on paper ledger | Paper net looks better/worse than H1 costed path unpredictably |

**H1 reference mix (from Jul 9 diagnostic):** SL ~51%, TP ~30%, max_hold ~19%, trailing 0%.  
**Paper mix:** trailing 52%, purge 19%, TP 11%, manual 11%, slot_release 7%, SL 0%, max_hold 0%.

Even post-contamination filter (drop trailing incident + purge + manual), remaining sample is tiny (≈5: 3 TP + 2 slot_release) — **not enough to validate H1 economics**.

---

## 6. Infrastructure: rate limits, reconnect, dry_run

### 6.1 Rate limiting

- `WeightedRateLimiter` / token bucket: 1200 req/min, 20/s (`rate_limiter.py`).  
- `BinanceConnector`: ccxt `enableRateLimit: True` + optional weighted limiter on sleep path.  
- `OrderTracker`: min 5s between orders per symbol; duplicate order-id tracking (in-memory only).

### 6.2 Reconnect

- REST: `_reconnect` with retries on uninitialized exchange.  
- WebSocket: exponential backoff, max attempts (`connector.py` WS helper).  
- Circuit breaker on connector errors.  
- Engine: operation timeout / heartbeat warnings (paper soft).

### 6.3 Dry-run / paper mode flags

| Flag | Champion value | Reality |
|------|----------------|---------|
| `mode: paper` | true | Status/soak semantics |
| `execution_dry_run: true` | true | Set on connector **only if attr exists**; **`BinanceConnector.place_order` does not check it** |
| `use_mock_connector` | false (second key wins over earlier true) | Uses `BinanceConnector` public/testnet |
| `use_public_only: true` | true | Public futures market data; no authenticated trading keys required for OHLCV |
| `use_testnet: true` | true | Sandbox options when keys present |
| Harness entries | N/A | **In-memory** — no `place_order` on open |
| Engine-only closes | try `place_order` | Failures logged; local position still removed |

**Finding:** Dry-run is a **status/watchdog signal**, not a hard order gate. Safe today because harness path avoids entry orders and public_only lacks trade auth — **not** because `place_order` is dry-run guarded.

### 6.4 Live readiness gaps (from code + prior Phase E note)

- No exchange-native STOP_MARKET / TAKE_PROFIT_MARKET brackets.  
- SL/TP software-only → process death = naked if ever live.  
- Partial fills logged, not sized.  
- `client_order_id` param not passed to ccxt.  
- No cancel/replace for protective orders.

---

## Findings catalog

### A5-001 — Exit evaluation cadence: continuous paper MTM vs signal-bar H1  
**Severity:** P1  
**Label:** live-champion  
**Component:** `execution.py` `_fetch_market_data` / `_run_harness_mark_to_market` vs `vectorized_backtester.execute_trades`  
**Claim:** Paper evaluates protective exits every ~60s on ticker last; H1 only inside `process_execute_trades_signal` for filtered entry signals (+ finalization).  
**Evidence:** `execution.py` L1277–1321; `vectorized_backtester.py` L1139–1154.  
**Impact on edge validity:** Materially different exit mix and expectancy; blocks “paper ≡ H1” economic claims.  
**Hypothesis / recommendation:** Inject synthetic mark-to-market events on every bar (or every N minutes) into harness replay; or document H1 as signal-event accounting only and re-baseline.  
**Confidence:** high  

### A5-002 — Fill model is close±slip, not next-open; MTM uses last  
**Severity:** P2  
**Label:** live-champion | research-only (shared)  
**Component:** strategy_runners, process_execute_trades_signal, `_fetch_market_data`  
**Claim:** Entries/exits anchored to close (research) or last (live MTM), not next open / mid.  
**Evidence:** strategy_runners price=`close`; MTM uses `ticker.last`.  
**Impact:** Shared optimistic bias; paper vs H1 entry parity OK, both vs live market incomplete.  
**Hypothesis:** Optional next-open fill mode for promotion gate.  
**Confidence:** high  

### A5-003 — Trailing default `enabled=True` when freeze missing (Jul 9 E-P1 still open)  
**Severity:** P1 (P0 if trail re-enabled in config without fix)  
**Label:** live-champion  
**Component:** `execution_helpers.trailing_params_from_trade`  
**Claim:** Missing `trade["trailing_params"]` → trailing ON regardless of global config.  
**Evidence:** `execution_helpers.py` L1772–1773; Jul 7–8 null-SL ultra-short trails; **seq 27 trailing on 2026-07-13 with yaml enabled:false**.  
**Impact:** Contaminates realized PnL; can reintroduce trailing after restarts/engine-only closes.  
**Hypothesis:** Default `enabled` from `TRAILING_STOP_ENABLED`; on restore call `freeze_trailing_params_on_trade`; never default True.  
**Confidence:** high  

### A5-004 — Engine↔harness trade strip loses `trailing_params` (and funding fields)  
**Severity:** P1  
**Label:** live-champion  
**Component:** `execution._sync_harness_open_positions`, `HarnessExecutionBridge.sync_open_positions_from_engine`  
**Claim:** Engine trade subset omits freeze; rehydrate after engine-only close/restore rebuilds without freeze → A5-003 fires.  
**Evidence:** `execution.py` L637–655; bridge L113–132; slot_release/purge/manual use `_close_position_by_id` only.  
**Impact:** Post-incident trailing (seq 27) explainable without config regression.  
**Hypothesis:** Copy full trade dict; on engine-only close, also remove from harness runtime; backfill freeze on restore.  
**Confidence:** high  

### A5-005 — Funding ON in config but ledger shows 0 funding on all closes  
**Severity:** P1  
**Label:** live-champion  
**Component:** `funding.py`, `execute_exits`, `_close_position_by_id`  
**Claim:** Paper closed-trade economics do not demonstrate funding drag/credit; engine-only exits skip funding entirely; receive-side funding never credited.  
**Evidence:** 27/27 `funding_paid=0`; `funding.py` L196–200 only counts `cf < 0`; no funding in `_close_position_by_id`.  
**Impact:** Cannot claim cost parity with H1 “funding ON” baseline.  
**Hypothesis:** Ensure store preload for live window; apply funding on all close paths; account credits.  
**Confidence:** med–high  

### A5-006 — Zero historical `stop_loss` exits (re-verified)  
**Severity:** P1 (validation)  
**Label:** live-champion  
**Component:** exit path + config SL width  
**Claim:** 0/27 SL closes; promotion gate “≥1 SL or TP” only half-met (3 TP, 0 SL).  
**Evidence:** ledger grep; SL 5–7% vs TP 4%; contamination exits first.  
**Impact:** Stop-loss path unvalidated under soak; adverse regime risk unproven.  
**Hypothesis:** Continue soak with trail off + no manual interference; or force synthetic SL unit test in paper path.  
**Confidence:** high  

### A5-007 — Slot release is paper-only economic truncation  
**Severity:** P2  
**Label:** live-champion  
**Component:** `slot_release.py`, live_entry_guards  
**Claim:** Fee-positive rotation (0.4–0.6% band, min 4h) creates exits and frees caps absent from H1.  
**Evidence:** 2 ledger rows; yaml L238–243; module docstring.  
**Impact:** Mild positive bias on small wins; reduces stack congestion vs H1 max-hold path.  
**Hypothesis:** Disable for pure H1-parity soaks; or add equivalent research exit.  
**Confidence:** high  

### A5-008 — `stale_restored_purge` / manual closes pollute economic sample  
**Severity:** P2  
**Label:** live-champion  
**Component:** `purge_stale_restored_positions`, ops scripts  
**Claim:** 5+3 closes are ops artifacts; marks use last/entry; no funding.  
**Evidence:** ledger reasons; `execution.py` L256–325.  
**Impact:** Contaminates expectancy; Jul 9 correctly flags contamination window.  
**Hypothesis:** Exclude from economic KPIs; fix restore age / avoid ghost re-open (Jul 9 L-P1).  
**Confidence:** high  

### A5-009 — Harness close rows drop SL/TP metadata  
**Severity:** P2  
**Label:** live-champion  
**Component:** `models.execute_signal` trade dict; `_record_harness_closed_trade`  
**Claim:** Trade may lack stop_loss/take_profit; harness recorder does not fall back to `position.stop_loss`. Early trailing rows show null SL/TP.  
**Evidence:** ledger seq 7–15 nulls; `_record_harness_closed_trade` L604–605 vs `_close_position_by_id` L1223–1224.  
**Impact:** Observability / restore quality; hard to audit whether levels existed.  
**Hypothesis:** Always stamp SL/TP on trade at create; recorder falls back to position.  
**Confidence:** high  

### A5-010 — `execute_exits` sets exit_timestamp from entry timestamp  
**Severity:** P2  
**Label:** live-champion | research-only  
**Component:** `execution_helpers.execute_exits` L1401–1408  
**Claim:** `exit_timestamp=trade.get('timestamp')` overwrites with entry time / None.  
**Evidence:** many ledger `"exit_timestamp": "None"`.  
**Impact:** Hold-time and funding finalization quality.  
**Hypothesis:** Pass `exit_timestamp` from signal/mark kwargs into `exit_position`.  
**Confidence:** high  

### A5-011 — `execution_dry_run` not enforced in connector `place_order`  
**Severity:** P1 (live safety) / P3 (current public paper)  
**Label:** live-champion  
**Component:** `engine.py` L81–88, `connector.BinanceConnector.place_order`  
**Claim:** Dry-run flag is set/reported but does not gate `create_order`.  
**Evidence:** no `execution_dry_run` reads in connector.py; Phase E gap doc.  
**Impact:** Misconfiguration could send live orders; today mitigated by harness+public_only.  
**Hypothesis:** Hard-guard `if self.execution_dry_run: return simulated fill`.  
**Confidence:** high  

### A5-012 — Software-only protective stops (no exchange brackets)  
**Severity:** P1 for any live promotion; P3 for pure paper  
**Label:** live-champion  
**Component:** connector / execution  
**Claim:** SL/TP/trailing exist only in process memory.  
**Evidence:** Phase E analysis; no STOP_MARKET wiring.  
**Impact:** Process halt = unprotected if live.  
**Hypothesis:** Bracket orders before any real-money flip.  
**Confidence:** high  

### A5-013 — Fees path solid at 10 bps/leg; capital model spot-like  
**Severity:** INFO  
**Label:** live-champion | research-only  
**Component:** `fee_math.py`, `models.exit_position`  
**Claim:** Consistent RT fee accounting; not futures margin/fee base.  
**Evidence:** compute_trade_fees; execute_signal full notional debit.  
**Impact:** Size/fee scale may not match futures production economics.  
**Hypothesis:** Document; optional margin-mode accounting later.  
**Confidence:** high  

### A5-014 — Dual legacy exit path gated for champion; residual risk off-path  
**Severity:** P2  
**Label:** live-champion  
**Component:** `check_exits_for_incoming_signals`, `_fetch_market_data`  
**Claim:** With harness parity on, dual `check_exits`+MTM realize is disabled; non-parity configs still vulnerable.  
**Evidence:** early return L673–674; harness continue L1334–1335.  
**Impact:** Low for current champion; high if parity flag flipped off.  
**Hypothesis:** Delete or hard-assert single exit authority.  
**Confidence:** high  

### A5-015 — Rate limit / reconnect infrastructure present  
**Severity:** INFO  
**Label:** live-champion  
**Component:** `rate_limiter.py`, connector WS/REST reconnect  
**Claim:** Basic production infra exists for public data path.  
**Evidence:** WeightedRateLimiter 1200/min; WS exponential backoff.  
**Impact:** Adequate for paper soak data plane.  
**Confidence:** high  

---

## Re-verify matrix (Jul 9 → this audit)

| Claim | Status |
|-------|--------|
| Trailing incident Jul 7–8 | **Confirmed** (ledger) |
| Trailing off post-fix | **Config true; runtime incomplete** (seq 27) |
| 0 SL | **Confirmed** |
| 0 TP | **Superseded** — 3 TP after Jul 9 |
| 0 max_hold | **Confirmed** |
| Dual exit PnL inflate | **Mostly gated**; book desync remains |
| Restore SL/TP backfill | **Still gap** (trailing_params / trade metadata) |
| Equity identity / ledger PnL | Out of A5 scope (A7) — not re-audited here |
| H1 economic gold standard | Paper has **not** reproduced H1 exit mix or +$316 path |

---

## Recommended fix order (execution domain)

1. **P0/P1:** `trailing_params_from_trade` default `enabled` from global config (never True).  
2. **P1:** On restore / engine sync: `freeze_trailing_params_on_trade` + full trade dict copy.  
3. **P1:** Engine-only closes must update harness runtime (or close via harness).  
4. **P1:** Funding apply on all close paths + verify store preload; credit receive-side.  
5. **P1:** Harness bar-level (or wall-clock) MTM parity for H1 baselines used in promotion.  
6. **P2:** Stamp SL/TP on trade; fix exit_timestamp; dry_run hard gate.  
7. **P2:** Economic KPI filters excluding purge/manual/trailing-incident windows.

---

## Key file map

| File | Role |
|------|------|
| `./trading_bot/execution.py` | Paper engine: harness route, MTM, slot_release, purge, closes |
| `./trading_bot/harness_execution_bridge.py` | Bridge to execute_trades helpers |
| `./trading_bot/vectorized_backtester.py` | H1 `process_execute_trades_signal` / `process_harness_mark_to_market` |
| `./trading_bot/execution_helpers.py` | SL/TP, trailing, exits, fees integration, slippage |
| `./trading_bot/live_execution_adapter.py` | Signal→helper, entry slip, regime SL/TP |
| `./trading_bot/fee_math.py` | RT fee / technical win |
| `./trading_bot/funding.py` | Funding store + accrual |
| `./trading_bot/slot_release.py` | Cap rotation economics |
| `./trading_bot/order_tracker.py` | Duplicate / rate spacing |
| `./trading_bot/connector.py` | Public/testnet REST, place_order, WS reconnect |
| `./trading_bot/rate_limiter.py` | Token bucket |
| `./experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | Champion config |
| `./logs/paper_status/ledger/champion_closed_trades.jsonl` | Ground-truth exits |

---

## Final verdict (A5 v0.1)

**User intuition confirmed:** execution/exit fidelity vs H1 is a **weak** area. Shared helpers create a false sense of parity (`enable_execution_helpers_parity: true`) while **exit timing, trailing freeze, funding, and ops exits** break economic comparability. Fees at 0.1%/leg are implemented cleanly; funding and trailing are not trustworthy on the soak ledger. Do not promote champion on economic grounds until trailing freeze/rehydrate is fixed, funding appears on multi-day holds, and a clean post-fix sample produces SL/TP/max_hold mix directionally consistent with H1 (or a re-baselined harness with continuous MTM).

*Agent A5 v0.1 complete — 2026-07-14.*
