# D4 — Execution, Paper Fills, Fees, Funding, Ledger Accounting

**Agent:** D4  
**Campaign:** `docs/audits/champion-deep-e2e-2026-07-20/`  
**Date:** 2026-07-20  
**Mode:** READ-ONLY  
**Scope:** Champion soak economic path — fills, fees, funding, ledger vs status vs harness

---

## Verdict

| Dimension | Grade | Notes |
|-----------|-------|-------|
| **Accounting integrity (cash/realized identity)** | **HEALTHY** | `ledger_realized == harness_realized == status_realized == $37.7498`; `equity_drift_usd ≈ 0`; identity = `harness_economic_equity` |
| **Measurement honesty (fee/funding/gross fields)** | **DEGRADED** | `funding_paid` always `$0` despite config ON; many rows `gross_pnl == pnl` while `fees_paid > 0` |
| **Fill model realism vs live futures** | **DEGRADED** | Adverse slip OK; SL/TP fill at exact level; MTM denser than offline H1; no gap-through |
| **Dual-path / ops contamination risk** | **KNOWN / CONTAINED** | Engine-only exits (purge/slot/manual) still hit ledger once; historical double-close via weak dedup keys |

**Overall accounting integrity verdict: HEALTHY for equity identity; DEGRADED for cost completeness (funding) and fee-field audit trail.**

Do **not** claim edge from raw realized without excluding trail/purge/manual contamination (sample hygiene is S5/D6 territory). Economic **arithmetic** of the surviving books currently agrees.

---

## Live snapshot (re-verified)

| Field | Value | Source |
|-------|-------|--------|
| `written_at` | `2026-07-20T16:47:42Z` | `logs/paper_status/champion_status.json` |
| PID | 14524 | status |
| `harness_execution_path` | `true` | status |
| `enable_live_execution_model` / `execution_dry_run` | `true` / `true` | status + YAML |
| `equity_source` | `harness_economic_equity` | status |
| `realized_pnl` | **37.7498** | status |
| `ledger_realized_pnl` | **37.7498** | status |
| `harness_realized_pnl` | **37.7498** | status |
| `ledger_status_drift` / `pnl_source_drift_usd` | false / 0.0 | status |
| `equity_drift_usd` | **-0.0** | status |
| `expected_equity` / `total_balance` | 10041.691 / 10041.691 | status |
| `funding_paid_cumulative` / closed / open | **0.0 / 0.0 / 0.0** | status + ledger summary |
| Closed trades | 35 | status + ledger |
| Open | 1 (`BTC/USDT:32`, ~28.5h, uPnL ~+$3.8–4.0) | status |
| Fee rate (status metrics) | 0.001 · break-even 0.2% | status `metrics` |
| Config fee / funding | `fee_rate: 0.001`, `enable_funding_accrual: true` | Champion YAML |
| Connector | Binance public_only + testnet flags, **not** MockConnector | YAML + engine |

Ledger summary (`logs/paper_status/ledger/champion_ledger_summary.json`):

```json
"closed_trades": 35,
"realized_pnl": 37.7498,
"funding_paid_cumulative": 0.0,
"session_realized_pnl": 0.0
```

---

## Architecture map (economic path)

```text
Signal (live filters)
  → ExecutionEngine.execute_signals
      → _execute_signals_harness  [ENABLE_EXECUTION_HELPERS_PARITY]
          → HarnessExecutionBridge.process_signal
              → process_execute_trades_signal (vectorized_backtester)
                  · entry: base + adverse slip · capital -= notional + entry fee
                  · exit: execute_exits → exit_position (RT fees) ± apply_funding
          → _record_harness_closed_trade → SoakLedger.append_closed_trade (dedup)
          → _sync_harness_open_positions → OpenPositionsLedger

MTM (~market_data_interval):
  → _run_harness_mark_to_market → process_harness_mark_to_market
      · protective exits on ticker last
      · funding accrue attempt if store non-empty

Engine-only closes (purge / slot_release / manual / risk):
  → _close_position_by_id → exit_position + optional funding
  → place_order (close)  [may auth-fail under public_only; position still removed]
  → harness sync_open_positions_from_engine

Status:
  → get_pnl()._total_equity = initial + realized + unrealized
  → expected_equity matches same identity → equity_drift ≈ 0 by design
```

---

## Findings

### F-D4-001 — Triple-source realized PnL agrees; equity drift zero under harness identity
- **Severity:** info  
- **Class:** ops (healthy measurement)  
- **Claim:** Live Champion books do **not** currently dual-account realized PnL across status, ledger, and harness memory.  
- **Evidence:**  
  - Status: `realized_pnl` = `ledger_realized_pnl` = `harness_realized_pnl` = `37.7498`; drifts 0.  
  - Ledger: `champion_ledger_summary.json` `realized_pnl: 37.7498`, `closed_trades: 35`.  
  - Restore path (`SoakLedger.restore_into_execution`) rebuilds `_realized_pnl` as sum of JSONL `pnl`.  
  - `_total_equity` / `_expected_equity` both use `initial + realized + unrealized` on harness path (`execution.py`, `status_snapshot.py`).  
- **Impact:** Owner can trust **closed-book arithmetic** for this session’s cumulative realized.  
- **Recommended action:** Keep status drift gauges as permanent health; alert if `|ledger_status_drift_usd| > 0.01`.

---

### F-D4-002 — Funding accrual config ON but all closed + open funding is $0
- **Severity:** P1  
- **Class:** bug / measurement_lie  
- **Claim:** `enable_funding_accrual: true` and max_hold 336h imply multi-period funding should appear on multi-day holds; ledger and status show **zero** everywhere.  
- **Evidence:**  
  - YAML: `enable_funding_accrual: true` → `Config.ENABLE_FUNDING_ACCRUAL`.  
  - All 35 closed rows: `funding_paid: 0.0` (sampled full ledger; summary cumulative 0).  
  - Status: `funding_paid_closed/open/cumulative` all 0 with open age **~28.5h** (≈3–4 Binance funding intervals).  
  - Cache exists: `data/funding/BTCUSDT_funding_rates.json` (rates present, e.g. `1.053e-05`).  
  - `maybe_create_funding_store(config, None)` returns an **empty** store with **no preload** (`funding.py` L257–276). Used by MTM fallback and engine `_get_funding_store`.  
  - Bridge init preloads only when `df` non-empty; if funding store init fails or df window fails coverage, events stay empty → all accruals 0.  
  - `accrue_position_funding` only accumulates **negative** cashflow as “paid” (longs pay when rate > 0); **credits never enter** net PnL (`funding.py` L196–200).  
  - `apply_funding_to_closed_trade` treats `trade["pnl"]` (already **fee-net**) as gross and rewrites `gross_pnl` (`funding.py` L242–252).  
- **Impact:** Paper economics systematically **omit funding cost** on long holds; long multi-day winners (e.g. seq 34 hold ~155h, pnl +9.38) are optimistic vs live perps. Status “funding paid often 0” is a real bug, not “rates were free.”  
- **Recommended action (do not execute):**  
  1. Always preload funding store for `[min(entry_ts of opens, now-14d), now+1d]` even when `df is None`.  
  2. Fix `apply_funding` to use pre-fee `gross_pnl` / `fees_paid`, not overwrite gross with net.  
  3. Accrue signed cashflow (credit + debit), not cost-only.  
  4. Add soak metric `champion_funding_store_events` + alert if accrual enabled and events==0.

---

### F-D4-003 — Fee application is economically present but field-level inconsistent
- **Severity:** P1  
- **Class:** measurement_lie / design_risk  
- **Claim:** Round-trip fee_rate 0.001 is wired into `exit_position` / harness commission, but many ledger rows show **misaligned gross/net/fees**.  
- **Evidence:**  
  - Fee helpers (`fee_math.compute_trade_fees`): `net = gross - (entry+exit)*rate*size`.  
  - Correct example (seq 26 purge): `gross≈0.837`, `fees_paid=0.4235`, `pnl≈0.413`.  
  - Broken labeling (seq 27 trail): `pnl=gross_pnl=net_pnl=-2.6784` while `fees_paid=0.4528`.  
  - Early trail rows often lack `fees_paid` and set `gross_pnl == pnl` (seq 3–15 era).  
  - `apply_funding_to_closed_trade` overwrites `gross_pnl` with fee-net `pnl` when funding store is non-null even if `funding_paid=0` (F-D4-002).  
  - Entry path (`execute_signal`) already deducts **entry fee from free capital**; exit then charges **full RT fees** against free cash again without returning notional (capital path; see F-D4-004). **Trade `pnl` field** uses RT fees once — that part is correct.  
- **Impact:** Edge/fee analysis from ledger fields is unreliable without recomputing from prices; break-even 0.2% in status is honest for *intended* fee model.  
- **Recommended action:** After every close, assert `abs(gross_pnl - fees_paid - net_pnl) < 1e-3` (when fees present); stop `apply_funding` from clobbering gross.

---

### F-D4-004 — Dual equity models: economic equity vs harness free-cash
- **Severity:** P1  
- **Class:** design_risk / fallacy  
- **Claim:** Status equity uses **PnL identity**, not harness free cash + mark, so `$0` drift does **not** prove free-cash/margin accounting is correct.  
- **Evidence:**  
  - `_total_equity` comment (`execution.py` L400–414): free cash “omits returned margin”; prefers `max(economic, cash+deployed+uPnL)`.  
  - Open: `execute_signal` → capital `-= notional + entry_fee`.  
  - Close: `exit_position` → capital `+= gross - RT_fees` (**does not add notional back**).  
  - Status: `equity_source=harness_economic_equity` → `initial + realized + unrealized` only (`status_snapshot._expected_equity`).  
  - Live: `deployed_entry_notional=216.8078`, `deployed_mark_notional=0.0` (mark notional not used under harness identity).  
  - Unrealized is **price-only** (no fee on mark) — `Position.update_price`.  
- **Impact:** Drift gauges will not catch free-cash bleed; Kelly sizing via `resolve_account_balance` prefers `get_pnl().total_balance` (economic) so **sizing is mostly on equity**, not broken free cash. Residual risk if callers use `_resolve_cash_balance` / risk_manager cash alone.  
- **Recommended action:** Document identity; optional second gauge `free_cash_identity_drift`; fix exit capital to return notional + charge exit fee only.

---

### F-D4-005 — Fill model: adverse slip yes; perfect SL/TP levels; mid/last MTM
- **Severity:** P1  
- **Class:** design_risk  
- **Claim:** Paper fills are not pure mid fantasy, but still optimistic vs real futures market orders / gaps.  
- **Evidence:**  
  - Entry (harness): `fill = base * (1±slip)` with `SLIPPAGE_BASIS_PCT` default 0.08% × regime mult (`vectorized_backtester` ~L772–782).  
  - Exit probes: long sell slip first; on SL/TP hit, **`actual_exit = stop_loss | take_profit` exact** (`execution_helpers` L1286–1293).  
  - No gap-through / next-open default on protective fills.  
  - Live MTM uses **ticker last** (public futures price), not book mid; status micro shows `spread_bps: 0.0`.  
  - Offline fill integrity can use `next_open` (`measurement_integrity.apply_fill_mode_to_signal`); live harness path uses signal price (closed-bar semantics) + slip.  
  - Intrabar high/low SL only when MockConnector replay sets bar extremes — **live paper does not**.  
- **Impact:** SL/TP economics slightly optimistic; denser 60s MTM vs offline bar-close exit cadence (mix/timing diverge from H1 even with shared helpers).  
- **Recommended action:** Accept as paper model; if promoting, stress-test gap fills; stamp `fill_meta` / `fill_mode` on live closed rows.

---

### F-D4-006 — Dedup keys allow historical double-close / weak keys
- **Severity:** P1 (historical) / P2 (current)  
- **Class:** bug  
- **Claim:** Dedup is not one-key-per-`position_id`; same leg can post twice with different timestamps/None.  
- **Evidence:**  
  - Key = `position_id|entry_ts|exit_ts` or fallback `symbol|side|exit_ts` (`soak_persistence._trade_dedup_key`).  
  - Live dedup index contains both `BTC/USDT:3|2026-07-07 00:00:00|None` and `BTC/USDT:3|None|None`.  
  - JSONL seq 3 and seq 5 both `position_id=BTC/USDT:3` trailing_stop with different prices/pnl (−0.5245 and −0.4796).  
  - Similar for `:4`. Fallback keys `BTC/USDT|long|...` also present.  
  - On duplicate, `append_closed_trade` returns False and `_register_closed_trade` **does not** add to `_realized_pnl` — good for true dual-path same-key races; **bad** for same id different keys.  
- **Impact:** Early-sample realized may be slightly inflated; modern closes with full timestamps less vulnerable.  
- **Recommended action:** Dedup primarily on `position_id` for closed set; refuse second close of same id; recompute realized from unique position_ids for edge claims.

---

### F-D4-007 — `execution_dry_run` not enforced in `place_order`; harness avoids most orders
- **Severity:** P1 (latent live risk) / info (current paper economics)  
- **Class:** bug / ops  
- **Claim:** Dry-run flag is status decoration; Binance `place_order` still attempts authenticated create_order. Champion harness **entries/exits mostly skip** exchange orders.  
- **Evidence:**  
  - Prior A5 audit + reconfirm: no `execution_dry_run` reads in `connector.py`.  
  - Harness entry/exit: no `place_order` in bridge path.  
  - Engine-only `_close_position_by_id` still calls `place_order` for close; exceptions logged, position removed locally (`execution.py` L1226–1236).  
  - Public-only connector has no keys → auth/network errors → `ops_counters.connector_errors: 49` (status).  
  - Economics of ledger closes are local (`exit_position`), so apiKey errors **do not rewrite PnL**, but pollute health metrics and would be dangerous if dry_run were assumed to block live orders.  
- **Recommended action:** Hard-gate `if execution_dry_run: return simulated fill` at top of `place_order`; never call exchange close on paper engine-only exits.

---

### F-D4-008 — Exit timestamp / hold_hours pollution
- **Severity:** P2  
- **Class:** bug  
- **Claim:** Many closed rows have `exit_timestamp` equal to entry, `"None"`, or null `hold_hours`, harming funding windows and age analytics.  
- **Evidence:**  
  - `execute_exits` passes `exit_timestamp=trade.get('timestamp')` into `exit_position` (entry time).  
  - Trail rows Jul 7–8: entry==exit timestamps, hold_hours ~0.05–0.2h.  
  - Purge/slot rows sometimes `hold_hours: null` despite multi-day wall time.  
  - Funding accrual depends on correct entry/exit ms; wrong stamps → zero window.  
- **Impact:** Amplifies F-D4-002; confuses max_hold and age reports.  
- **Recommended action:** Always stamp exit with mark/wall clock; compute hold_hours from entry→exit after close.

---

### F-D4-009 — Open unrealized is gross price PnL (no fee mark)
- **Severity:** info  
- **Class:** design_risk  
- **Claim:** Open equity overstates liquidation equity by ~one exit fee on notional.  
- **Evidence:** `unrealized_pnl = (mark - entry) * size`; fee only on close. Live ~$216 notional → ~$0.22 exit fee missing.  
- **Impact:** Negligible vs $10k book; material only at scale.  
- **Recommended action:** Optional `unrealized_pnl_net_of_exit_fee` field; leave primary as gross for simplicity.

---

### F-D4-010 — Fee rate model is spot-style 10 bps/leg, not futures taker 4 bps
- **Severity:** P2  
- **Class:** design_risk  
- **Claim:** `fee_rate: 0.001` is conservative vs Binance USDT-M taker ~0.04%; paper is **pessimistic on fees**, optimistic on funding (net ambiguous).  
- **Evidence:** YAML + `fee_math` RT ≈ 0.2% break-even; MockConnector default 0.0006 unused (Champion uses BinanceConnector).  
- **Impact:** Relative offline/harness parity OK if same rate; not exchange-true.  
- **Recommended action:** Document as measurement convention; optional futures fee schedule later.

---

## Dual-accounting checklist

| Risk | Present now? | Notes |
|------|--------------|-------|
| Status vs ledger realized | **No** | Both 37.7498 |
| Harness vs ledger realized | **No** | Same |
| Free cash vs economic equity | **Yes (by design)** | Drift uses economic only |
| Double-close same position_id | **Historical yes** | F-D4-006 |
| Mock balance vs RiskManager | **N/A** | Not on MockConnector |
| Connector fee vs exit_position fee | **N/A harness** | Engine dry-run close may compute Mock fees only if Mock used |
| Funding double-subtract | **No** (funding never applies) | Would risk once fixed |

---

## Fee / fill / funding summary table

| Component | Intended | Observed live | Integrity |
|-----------|----------|---------------|-----------|
| Entry slip | Adverse 0.08%×regime | Harness path | OK |
| Exit slip | Adverse then SL/TP snap | Exact level on hit | Optimistic SL/TP |
| Fees RT 0.1%/leg | In `pnl` net | Usually in net; fields messy | PnL OK / labels DEGRADED |
| Funding 8h | Enabled | Always 0 | **Broken** |
| Equity drift | 0 | 0 | OK (economic identity) |
| Dedup | One close / RT | Weak keys historically | Contaminated sample |

---

## Top risks (owner order)

1. **P1 — Funding always zero** while config claims funding-on economics (F-D4-002). Multi-day long soaks are **funding-blind**.  
2. **P1 — Fee/gross field honesty** after funding path (F-D4-003). Recompute from prices for any fee research.  
3. **P1 — Fill optimism on SL/TP exact levels + dense MTM** (F-D4-005). Do not equate paper exit mix to offline H1.  
4. **P1 — dry_run not hard-gated** (F-D4-007). Latent live footgun; currently mostly harness-local.  
5. **P1/P2 — Dedup / free-cash dual models** (F-D4-006, F-D4-004). Historical sample hygiene + sizing footguns.

---

## What is *not* broken

- Cumulative **realized** agreement across ledger / status / harness memory.  
- **Equity drift** under documented `harness_economic_equity` identity.  
- Round-trip **fee rate wiring** into close PnL (when path is `exit_position`).  
- Harness path **avoiding** real exchange fills for normal entries.  
- Adverse **slippage** on entry/exit probes (not pure mid).

---

## Reproduction / verification commands

```bash
# Status vs ledger triple agreement
python3 - <<'PY'
import json
from pathlib import Path
st = json.loads(Path("logs/paper_status/champion_status.json").read_text())
sm = json.loads(Path("logs/paper_status/ledger/champion_ledger_summary.json").read_text())
print("status", st["realized_pnl"], st["equity_drift_usd"], st["funding_paid_cumulative"], st["harness_execution_path"])
print("ledger", sm["realized_pnl"], sm["funding_paid_cumulative"], sm["closed_trades"])
print("drift fields", st.get("ledger_status_drift"), st.get("pnl_source_drift_usd"))
rows = [json.loads(l) for l in Path("logs/paper_status/ledger/champion_closed_trades.jsonl").read_text().splitlines() if l.strip()]
print("jsonl n", len(rows), "sum pnl", round(sum(float(r.get("pnl") or 0) for r in rows), 4))
print("funding nonzero", sum(1 for r in rows if float(r.get("funding_paid") or 0) != 0))
# fee label integrity
bad = 0
for r in rows:
    fees = r.get("fees_paid")
    if fees is None: continue
    g, n = float(r.get("gross_pnl") or 0), float(r.get("pnl") or 0)
    if abs(g - float(fees) - n) > 0.02 and abs(g - n) < 1e-6 and float(fees) > 0:
        bad += 1
print("gross==pnl with fees_paid>0", bad)
# double position_ids
from collections import Counter
c = Counter(r.get("position_id") for r in rows)
dups = {k:v for k,v in c.items() if v>1}
print("dup position_ids", dups)
PY

# Funding store smoke
python3 - <<'PY'
from pathlib import Path
import json
p = Path("data/funding/BTCUSDT_funding_rates.json")
print("cache exists", p.exists(), "bytes", p.stat().st_size if p.exists() else 0)
if p.exists():
    d = json.loads(p.read_text())
    print("events", len(d), "first", d[0], "last", d[-1])
PY
```

---

## Cross-links

- Prior: `docs/audits/full-multi-agent-2026-07/A5_execution_slippage_infra.md` (funding zero, dry_run gate, fill model).  
- Sibling domains: D3 (exits/slots), D5 (dual-path regime), D6 (status freshness), S5 (contamination windows).  
- Code hotspots:  
  - `./trading_bot/execution.py`  
  - `./trading_bot/harness_execution_bridge.py`  
  - `./trading_bot/funding.py`  
  - `./trading_bot/fee_math.py`  
  - `./trading_bot/soak_persistence.py`  
  - `./trading_bot/status_snapshot.py`  
  - `./trading_bot/models.py` (`exit_position` / `execute_signal`)

---

## Finding index

| ID | Severity | Title |
|----|----------|-------|
| F-D4-001 | info | Triple-source realized + zero equity drift |
| F-D4-002 | P1 | Funding always $0 despite enable |
| F-D4-003 | P1 | Fee field gross/net inconsistency |
| F-D4-004 | P1 | Free-cash vs economic equity dual model |
| F-D4-005 | P1 | Fill optimism (exact SL/TP, dense MTM) |
| F-D4-006 | P1/P2 | Dedup allows double-close historically |
| F-D4-007 | P1 | dry_run not enforced in place_order |
| F-D4-008 | P2 | Exit timestamp / hold_hours pollution |
| F-D4-009 | info | Unrealized gross of exit fee |
| F-D4-010 | P2 | 10 bps fee convention vs futures taker |

---

**End D4 — READ-ONLY. No restarts, no ledger edits, no strategy changes.**
