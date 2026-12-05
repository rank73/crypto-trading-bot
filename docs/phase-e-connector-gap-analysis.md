# Phase E Connector Gap Analysis (Day 5)

**Generated**: 2026-06-25  
**Status**: Read-only audit — **no keys required**  
**Prerequisite**: Gate D sign-off before any testnet work  
**Checklist**: `docs/pre-live-execution-checklist.md`  
**Plan**: `tasks/PAPER_SOAK_REALISM_PLAN.md` §9

---

## Executive summary

The champion soak path is **paper-first**: `mode: paper` → `MockConnector` with **real public prices** and **in-memory SL/TP**. `BinanceConnector` exists for market data and a thin `place_order` wrapper, but **Phase E live execution is not wired**. The largest gaps are:

1. **No exchange-native protective orders** — SL/TP live only in process memory; crash = naked exposure.
2. **No cancel/amend/replace** — cannot recover from stuck or partial orders.
3. **Partial fills logged but not reconciled** — position opens on full-fill assumption.
4. **No position mode / leverage / margin** — Binance futures semantics not configured.
5. **Funding accrual is sim-only** — public rate history works; no live account funding ledger sync.

**Recommendation**: Phase E should be implemented as a **thin live execution layer** on top of existing `execution.py` semantics, not a fork. Minimum viable testnet path: bracket entry + `reduceOnly` exit + order reconciliation loop.

---

## Current architecture (as-is)

```
Signal → execution.py → connector.place_order(market)
                      → in-memory Position (SL/TP/trailing)
                      → _fetch_market_data() polls price → software exit
                      → connector.place_order(market) on close
```

| Mode | Connector | Orders | SL/TP |
|------|-----------|--------|-------|
| Paper soak (champion) | `MockConnector` | Instant full fill | Software loop |
| `EXCHANGE_TYPE=binance` | `BinanceConnector` | ccxt `create_order` | Software loop (same) |
| Harness / backtest | N/A (sim) | Simulated | `execution_helpers` |

**Engine selection** (`trading_bot/engine.py`):

- `mode: paper` + default config → `MockConnector`
- `EXCHANGE_TYPE == "binance"` → `BinanceConnector` (testnet or prod keys)

Champion yaml (`paper_stoch_minimal_v0.yaml`) uses `mode: paper` — soak never exercises authenticated order paths.

---

## E.1 Exchange-native protective orders

| Requirement | Status | Evidence |
|-------------|--------|----------|
| Bracket SL/TP on Binance Futures | **MISSING** | `BinanceConnector.place_order` → generic `create_order`; no `STOP_MARKET`, `TAKE_PROFIT_MARKET`, `closePosition`, or OCO |
| SL/TP while process down | **MISSING** | `execution.py` `_fetch_market_data` checks `position.stop_loss` / `take_profit` in memory only |
| `client_order_id` idempotency | **PARTIAL** | Parameter exists on `place_order` but **not passed** to ccxt (`connector.py:567-575`) |
| Cancel / replace protective legs | **MISSING** | No `cancel_order`, `edit_order`, or `fetch_open_orders` on connector |
| Position ↔ order ledger sync | **MISSING** | `OrderTracker` is in-memory; no exchange open-order reconciliation |

### Risk if going live today

If the bot process stalls (heartbeat timeouts observed in soak) or is killed, **open positions have no exchange-side stops**. The Jun 25 overnight champion death is a preview: restart recovers from `positions.json`, but a live account would hold unprotected size.

### Suggested implementation (ordered)

1. `place_bracket_entry(symbol, side, qty, sl_price, tp_price, client_order_id)` — entry market/limit + `STOP_MARKET` + `TAKE_PROFIT_MARKET` with `reduceOnly=true`.
2. `cancel_all_orders(symbol)` + `fetch_open_orders(symbol)` — startup hygiene after crash.
3. `replace_stop(symbol, order_id, new_stop)` — trailing stop updates without naked window.
4. Persist `{position_id → [entry_order_id, sl_order_id, tp_order_id]}` in `data/persistence/` or extend soak ledger pattern.

**Binance Futures API targets**: `POST /fapi/v1/order` with `type=STOP_MARKET|TAKE_PROFIT_MARKET`, `workingType=MARK_PRICE`, `positionSide`, `reduceOnly`.

---

## E.2 Fill realism

| Requirement | Status | Evidence |
|-------------|--------|----------|
| Partial fill handling | **GAP** | `_poll_order_fill` logs partial (`execution.py:596-597`) but only returns success on `status in (closed, filled)`; no position resize |
| Stuck order cleanup | **GAP** | Timeout → `return False, 0.0`; **no cancel** of resting order on exchange |
| Reject / timeout metrics | **PARTIAL** | `soak_metrics` records rejections; no `connector_errors` taxonomy for `InvalidOrder`, partial timeout |
| Slippage calibration | **MISSING** | Mock uses ±0.01% jitter; entry slippage from `apply_entry_slippage` in harness only — no live `fill_price vs mid` log |
| Mock instant fill | **BY DESIGN** | `MockConnector.place_order` always `status: closed`, full `executedQty` |

### Partial-fill gap detail

```python
# execution.py — current behavior
if filled_qty > 0:
    logger.info(f"Order {order_id} partially filled: {filled_qty}/{size}")
# ... continues polling; on timeout → abort, no position, order may still be open on exchange
```

**Needed**: On partial fill past threshold, open position at `filled_qty`, cancel remainder or track residual; on timeout with partial, reconcile before abort.

### Slippage calibration (Phase E)

Add to status snapshot / soak events:

- `order_mid_at_place`, `fill_price`, `slippage_bps`, `latency_ms`
- Daily rollup: median slippage vs `BACKTEST_BASE_SLIPPAGE_PCT` (0.08%)

---

## E.3 Margin / liquidation

| Requirement | Status | Evidence |
|-------------|--------|----------|
| Leverage configuration | **MISSING** | No `set_leverage` / `set_margin_type` in connector |
| Position mode (one-way vs hedge) | **MISSING** | No `positionSide` / dual-side handling; shorts assume one-way semantics |
| Maintenance margin check | **MISSING** | `risk_manager` has drawdown kill switch (20%) — not exchange liquidation distance |
| Liquidation sim (paper) | **MISSING** | No tail-risk doc beyond kill switch |
| Notional / exposure caps | **PARTIAL** | `max_total_exposure`, `max_position_value_usdt` in config — software only |

### Paper tail-risk today

- `kill_switch_drawdown_limit_pct: 20` in champion status — software flatten, not margin call.
- For testnet: add `fetch_position_risk` / `GET /fapi/v2/positionRisk` poll; HALT if margin ratio below floor.

---

## E.4 Testnet soak readiness

| Requirement | Status | Evidence |
|-------------|--------|----------|
| Testnet key plumbing | **PARTIAL** | `BINANCE_TESTNET_API_KEY/SECRET` env vars; `use_testnet=True` sets ccxt sandbox |
| Public data without keys | **WORKS** | `use_public_only=True` — OHLCV, ticker via `fapi.binance.com` |
| Authenticated balance | **PARTIAL** | `get_balance()` via ccxt; falls back to 10k simulated on auth failure in testnet |
| Real fill latency | **UNTESTED** | No connector integration tests; soak uses Mock |
| User data stream (fills) | **MISSING** | `BinanceTickerWebSocket` exists for **ticker only** — no `listenKey` / order fill WS |
| Watchdog extensions | **GAP** | Watchdog checks status JSON staleness; no stale **exchange order** or **fill drift** rules |
| Sacred parallel on testnet | **UNDEFINED** | Sacred stays paper; champion testnet per checklist E.4 |

### Env / guardrails (existing)

From `main.py` / handover docs:

- Richer live requires `USE_TESTNET=true` or `LIVE_RICHER_APPROVED=1`
- Champion S4 yaml is `mode: paper` — switching to live needs explicit config + user sign-off

---

## Component inventory

### `trading_bot/connector.py`

| Class / method | Present | Phase E note |
|----------------|---------|--------------|
| `BinanceConnector.fetch_ticker` | ✓ | Public + auth |
| `BinanceConnector.fetch_ohlcv` | ✓ | Public HTTP fallback |
| `BinanceConnector.place_order` | ✓ | Market/limit only; no bracket params |
| `BinanceConnector.fetch_order_status` | ✓ | Maps ccxt status; swallows errors as `canceled` |
| `BinanceConnector.get_balance` | ✓ | |
| `BinanceConnector.cancel_order` | ✗ | |
| `BinanceConnector.fetch_open_orders` | ✗ | |
| `BinanceConnector.set_leverage` | ✗ | |
| `BinanceConnector.set_position_mode` | ✗ | |
| `MockConnector` | ✓ | Paper soak workhorse |
| `CircuitBreaker` | ✓ | On read paths; order place records failures |
| `BinanceTickerWebSocket` | ✓ | Price stream only |

### `trading_bot/execution.py`

| Behavior | Phase E readiness |
|----------|-------------------|
| Entry: market/limit via `place_order` | Needs bracket follow-up |
| Fill poll 60×2s | Needs partial reconcile + cancel |
| SL/TP/trailing in `_fetch_market_data` | Must duplicate or delegate to exchange orders for live |
| Close: market order on exit | OK with `reduceOnly` flag |
| `persistence.save_positions` | Good crash recovery for paper; live needs order ID map too |

### `trading_bot/funding.py`

| Capability | Status |
|------------|--------|
| Public funding rate history | ✓ `FundingRateStore._fetch_binance` |
| Cached JSON `data/funding/BTCUSDT_funding_rates.json` | ✓ |
| Paper/backtest accrual | ✓ gated by `enable_funding_accrual` |
| Live account funding payments | ✗ no `fetch_income` / position funding sync |

### `trading_bot/order_tracker.py`

| Capability | Status |
|------------|--------|
| Per-symbol rate limit | ✓ |
| Duplicate order ID detection | ✓ |
| Pending order status | ✓ in-memory |
| Exchange reconciliation | ✗ |
| Persistence across restart | ✗ |

---

## Gap priority matrix (for implementation planning)

| Priority | Gap | Effort | Blocks testnet? |
|----------|-----|--------|----------------|
| **P0** | Exchange bracket SL/TP + `reduceOnly` close | Medium | Yes |
| **P0** | `cancel_order` + startup open-order sweep | Low | Yes |
| **P0** | Pass `clientOrderId` for idempotency | Low | Yes |
| **P1** | Partial fill reconcile + residual cancel | Medium | Yes |
| **P1** | Position mode + leverage setup on init | Low | Yes |
| **P1** | Order ID persistence map | Medium | Yes |
| **P2** | User data WebSocket for fills | Medium | No (poll OK for testnet) |
| **P2** | Slippage calibration metrics | Low | No |
| **P2** | Maintenance margin / liquidation HALT | Medium | No (small size testnet) |
| **P3** | Live funding payment reconciliation | Low | No |

---

## Testnet minimum viable checklist (suggested)

Before user provides keys:

- [ ] Unit tests with mocked ccxt for bracket order payload shape
- [ ] `scripts/testnet_smoke.py` — place/cancel 1-contract BTC, no strategy
- [ ] Engine flag `mode: live` + `USE_TESTNET=true` path documented
- [ ] Watchdog rule: exchange order age > N minutes
- [ ] Rollback: `cancel_all` + flatten script

After keys (user sign-off):

- [ ] 24h champion testnet with sacred still on paper
- [ ] Compare fill slippage vs harness assumption (0.08% base)
- [ ] Verify bracket survives controlled `kill -9` on bot process

---

## Non-goals (confirmed)

Per `docs/pre-live-execution-checklist.md`:

- New strategy / IL layers
- Sacred yaml changes
- Prometheus / Grafana
- Production live keys (testnet only until Gate D + user approval)

---

## References

| Artifact | Purpose |
|----------|---------|
| `docs/pre-live-execution-checklist.md` | Phase E gate checklist |
| `trading_bot/connector.py` | BinanceConnector / MockConnector |
| `trading_bot/execution.py` | Order flow, software exits |
| `trading_bot/funding.py` | Funding accrual (sim) |
| `logs/simplification/d2_h1_exit_diagnosis.md` | Hold-336 / SL behavior context |
| `tasks/d2-parallel-work-plan.md` | Day 5 task definition |

---

## Changelog

| Date | Change |
|------|--------|
| 2026-06-25 | Initial read-only audit (Day 5 parallel work) |