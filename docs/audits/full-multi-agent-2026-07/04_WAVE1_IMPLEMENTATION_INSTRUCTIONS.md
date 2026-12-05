# Wave 1 — Full Implementation Instructions (Champion-Only)

**Date:** 2026-07-14  
**Status:** Ready for user approval → implementer executes  
**Source plan:** `02_WAVE1_FIX_PLAN.md`  
**Hierarchy:** **Champion Soak is the single source of truth for live economics.** Sacred = comparator-only, non-gating. Other soaks = exploratory.

| Primary config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Primary ledger | `logs/paper_status/ledger/champion_closed_trades.jsonl` |
| Offline gold | H1 harness (not Sacred) |

**Wave 1 is engineering fidelity only — not edge hunting.**

---

## Clarifications needed from you (only one is blocking)

| # | Question | Recommendation | If you say nothing |
|---|----------|----------------|--------------------|
| **1** | **WP4 signal identity:** **A** = keep live `stoch_rsi_ens`, document honesty (banners/comments/status). **B** = revert to pure `stoch_minimal` and re-baseline H1 before edge claims. | **A** for soak continuity and lower risk | **Proceed with A** |
| 2 | Restart Champion after merge? | Yes — controlled restart for fresh evidence soak | You already planned this |
| 3 | Touch Sacred process? | **No** unless it dies on shared import (smoke only) | Leave Sacred running |

No other blockers. Below assumes **WP4 = Decision A** unless you reply **B**.

---

## PR stack (implement in order)

| PR | Title | Files (primary) | Depends |
|----|-------|-----------------|---------|
| **PR1** | Trail default from global config | `execution_helpers.py`, tests | — |
| **PR2** | Freeze SL/TP/trail on open/restore + harness sync | `soak_persistence.py`, `execution.py`, `harness_execution_bridge.py`, tests | PR1 |
| **PR3** | Session counters recompute from Champion ledger | `soak_persistence.py`, tests | parallel OK |
| **PR4** | Funding on all Champion close paths | `execution.py`, optional bridge init, tests | PR2 preferred |
| **PR5** | Champion exit-mix observability + trail-off guard | `status_snapshot.py`, optional script, tests | PR1 |
| **PR6** | Signal identity honesty (A) + factory OS/OB + full_config | `strategy_factory.py`, yaml comments, `status_snapshot.py` | decision A |

Shared library changes are OK; **acceptance tests and soak restart criteria are Champion-only.**

---

# PR1 — Trailing cannot re-enable by default

### Problem (code-true)

`trailing_params_from_trade` (`trading_bot/execution_helpers.py` ~1748–1781):

- Missing / empty freeze → `enabled=True`
- Partial freeze missing `enabled` key → `frozen.get("enabled", True)` → **True**
- Callers pass activation fallbacks only; **do not pass global enabled** even though `trailing_stop_params` / static often has `"enabled": False` for Champion

Champion yaml: `trailing_stop.enabled: false` (all regimes). Ledger still saw trailing on **2026-07-13**.

### Implementation

#### 1. Change signature and defaults

```python
# trading_bot/execution_helpers.py

def trailing_params_from_trade(
    trade: Dict[str, Any],
    *,
    fallback_activation_pct: float,
    fallback_trail_distance_pct: float,
    fallback_max_trail_distance_pct: Optional[float],
    fallback_enabled: bool = False,  # NEW: safe default OFF (was implicit True)
    config: Any = None,              # NEW: optional global resolve
) -> TrailingStopParams:
    """
    Per-trade trailing params.

    Priority for enabled:
      1. trade['trailing_params']['enabled'] if key present
      2. fallback_enabled (caller should pass global/static)
      3. if config provided: resolve_trailing_stop_params(config, trade.get('regime')).enabled
      4. False  (never bare True)
    """
    global_enabled = fallback_enabled
    if config is not None:
        try:
            global_enabled = bool(
                resolve_trailing_stop_params(
                    config, trade.get("regime") if isinstance(trade, dict) else None
                ).enabled
            )
        except Exception:
            global_enabled = bool(getattr(config, "TRAILING_STOP_ENABLED", fallback_enabled))

    frozen = trade.get("trailing_params") if isinstance(trade, dict) else None
    if isinstance(frozen, dict) and frozen:
        if "enabled" in frozen:
            enabled = bool(frozen["enabled"])
        else:
            enabled = bool(global_enabled)
        return TrailingStopParams(
            enabled=enabled,
            activation_pct=float(frozen.get("activation_pct", fallback_activation_pct)),
            trail_distance_pct=float(
                frozen.get("trail_distance_pct", fallback_trail_distance_pct)
            ),
            max_trail_distance_pct=float(
                frozen.get(
                    "max_trail_distance_pct",
                    fallback_max_trail_distance_pct or fallback_trail_distance_pct,
                )
            ),
        )

    # No freeze: use global/fallback — NEVER default enabled=True
    return TrailingStopParams(
        enabled=bool(global_enabled),
        activation_pct=fallback_activation_pct,
        trail_distance_pct=fallback_trail_distance_pct,
        max_trail_distance_pct=(
            fallback_max_trail_distance_pct
            if fallback_max_trail_distance_pct is not None
            else fallback_trail_distance_pct
        ),
    )
```

#### 2. Update call sites (must pass enabled)

**A. `check_exit_conditions_for_position` (~1251)**  
Pass `fallback_enabled=False` if not available, or better: add optional `trailing_stop_enabled: bool = False` param and pass it:

```python
trailing_cfg = trailing_params_from_trade(
    trade,
    fallback_activation_pct=trailing_stop_activation_pct,
    fallback_trail_distance_pct=trailing_stop_trail_distance_pct,
    fallback_max_trail_distance_pct=trailing_stop_max_trail_distance_pct,
    fallback_enabled=trailing_stop_enabled,  # NEW param on check_exit_conditions_for_position
)
```

**B. `check_exits_for_signal` (~2843)**  
`trailing_stop_params` already may include `"enabled"` from static:

```python
per_trade_trailing = trailing_params_from_trade(
    open_trade,
    fallback_activation_pct=trailing_stop_params.get("activation_pct", 1.0),
    fallback_trail_distance_pct=trailing_stop_params.get("trail_distance_pct", 2.0),
    fallback_max_trail_distance_pct=trailing_stop_params.get("max_trail_distance_pct"),
    fallback_enabled=bool(trailing_stop_params.get("enabled", False)),
)
```

Also pass `trailing_stop_enabled=per_trade_trailing.enabled` into `check_exit_conditions_for_position` if you add that kwarg.

**C. Ensure static always carries enabled**  
`init_execute_trades_runtime` already sets `"trailing_stop_enabled": trail_pcts.get("enabled", True)` — change default to **`False`**:

```python
"trailing_stop_enabled": trail_pcts.get("enabled", False),
```

**D. `process_harness_mark_to_market` / signal path** already pass `"enabled": static.get("trailing_stop_enabled", True)` — change default to **`False`**.

#### 3. `freeze_trailing_params_on_trade`  
Already stores full `as_dict()` including `enabled`. No change required if open path always freezes. Keep freeze even when `enabled=False` so restore is explicit:

Optional harden (recommended):

```python
def freeze_trailing_params_on_trade(...):
    # Always freeze when FREEZE_AT_ENTRY, including enabled=False
    if not bool(getattr(config, "TRAILING_STOP_FREEZE_AT_ENTRY", True)):
        # Still write explicit disabled freeze for safety when global off
        if not bool(getattr(config, "TRAILING_STOP_ENABLED", False)):
            trade["trailing_params"] = {
                "enabled": False,
                "activation_pct": 0.0,
                "trail_distance_pct": 0.0,
                "max_trail_distance_pct": 0.0,
            }
        return
    ...
```

(If you prefer minimal diff, skip this optional block — PR1 defaults alone stop re-enable.)

### Tests — add `tests/test_trailing_params_from_trade_defaults.py`

```python
from trading_bot.execution_helpers import trailing_params_from_trade

class Cfg:
    TRAILING_STOP_ENABLED = False
    TRAILING_STOP_ACTIVATION_THRESHOLD_PCT = 0.01
    TRAILING_STOP_TRAIL_DISTANCE_PCT = 0.02
    TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT = 0.05
    TRAILING_STOP_USE_REGIME_ADJUSTMENTS = False

def test_missing_freeze_defaults_disabled():
    p = trailing_params_from_trade(
        {},
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        fallback_enabled=False,
    )
    assert p.enabled is False

def test_partial_freeze_inherits_global_false():
    p = trailing_params_from_trade(
        {"trailing_params": {"activation_pct": 1.0, "trail_distance_pct": 2.0}},
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        fallback_enabled=False,
    )
    assert p.enabled is False

def test_explicit_enabled_true_honored():
    p = trailing_params_from_trade(
        {"trailing_params": {"enabled": True, "activation_pct": 1.0,
                             "trail_distance_pct": 2.0, "max_trail_distance_pct": 5.0}},
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        fallback_enabled=False,
    )
    assert p.enabled is True

def test_config_global_false_when_no_fallback_match():
    p = trailing_params_from_trade(
        {},
        fallback_activation_pct=1.0,
        fallback_trail_distance_pct=2.0,
        fallback_max_trail_distance_pct=5.0,
        config=Cfg(),
    )
    assert p.enabled is False
```

### Verify PR1

```bash
cd .
PYTHONPATH=. pytest -q tests/test_trailing_params_from_trade_defaults.py tests/test_trailing_stop_parity.py tests/test_trailing_stop_regime.py
```

Update any test that assumed missing freeze ⇒ trail on.

### Acceptance PR1

- [ ] No code path defaults trailing `enabled=True` without explicit freeze/config  
- [ ] Champion yaml still `trailing_stop.enabled: false`  
- [ ] Unit tests green  

---

# PR2 — Full freeze on open / restore / harness sync

### Problem

1. Open ledger may restore trades **without** complete `trailing_params` / SL/TP on trade dict.  
2. `sync_open_positions_from_engine` setdefaults SL/TP but **not** `trailing_params`.  
3. Engine-only closes (`_close_position_by_id`: purge, slot_release, manual) do not go through harness `execute_exits` (book can desync).  
4. Persistence import path builds minimal trade without freeze (`soak_persistence.py` ~708–716).

### Implementation

#### 1. Helper: `ensure_trade_exit_freeze(trade, position, config)`

Add to `execution_helpers.py` or `soak_persistence.py`:

```python
def ensure_trade_exit_freeze(
    trade: Dict[str, Any],
    position: Any,
    config: Any,
) -> Dict[str, Any]:
    """Backfill SL/TP/trailing_params on trade from position + global config."""
    trade = dict(trade or {})
    if position is not None:
        if trade.get("stop_loss") is None and getattr(position, "stop_loss", None) is not None:
            trade["stop_loss"] = position.stop_loss
        if trade.get("take_profit") is None and getattr(position, "take_profit", None) is not None:
            trade["take_profit"] = position.take_profit
        # Mirror position levels onto trade always if missing
        trade.setdefault("stop_loss", getattr(position, "stop_loss", None))
        trade.setdefault("take_profit", getattr(position, "take_profit", None))
        trade.setdefault("symbol", getattr(position, "symbol", None))
        trade.setdefault("side", getattr(position, "side", None))
        trade.setdefault("entry_price", getattr(position, "entry_price", None))
        trade.setdefault("size", getattr(position, "size", None))
        trade.setdefault("position_size", trade.get("size"))

    # Trailing freeze: always materialize under Champion trail-off
    if not isinstance(trade.get("trailing_params"), dict) or not trade.get("trailing_params"):
        freeze_trailing_params_on_trade(trade, config, trade.get("regime"))
        if not trade.get("trailing_params"):
            trade["trailing_params"] = {
                "enabled": bool(getattr(config, "TRAILING_STOP_ENABLED", False)),
                "activation_pct": 0.0,
                "trail_distance_pct": 0.0,
                "max_trail_distance_pct": 0.0,
            }
    elif "enabled" not in trade["trailing_params"]:
        trade["trailing_params"]["enabled"] = bool(
            getattr(config, "TRAILING_STOP_ENABLED", False)
        )
    return trade
```

#### 2. Call on every open append

In `OpenPositionsLedger.append_open` — before serialize, if `config` available…  
Easier: call from `ExecutionEngine` wherever open is recorded (search `append_open(` and open position creation).

Minimum required call sites:

| Site | Action |
|------|--------|
| Open after entry (harness + engine) | `trade = ensure_trade_exit_freeze(trade, position, config)` before persist |
| `OpenPositionsLedger.restore_into_execution` | After deserialize, for each entry run ensure with `execution.config` |
| `HarnessExecutionBridge.sync_open_positions_from_engine` | After setdefault SL/TP, call ensure; copy `trailing_params` |
| Persistence import (~708) | After building trade dict, ensure if config known |

#### 3. Engine-only closes must notify harness

In `ExecutionEngine._close_position_by_id`, after removing from `_open_positions`:

```python
if self._use_harness_execution_path() and self._harness_bridge is not None:
    # Drop matching harness open by position object id map or symbol+id
    self._harness_bridge.sync_open_positions_from_engine(
        self._open_positions,  # remaining
        capital=self._resolve_cash_balance(),
    )
```

Ensure `_register_closed_trade` still writes Champion ledger (already does).

Optional stronger design (if time): route purge/slot/manual through one `close_via_harness_if_enabled(...)` that calls `exit_position` with funding (see PR4).

#### 4. On restore: deactivate trailing state if config trail off

```python
if not getattr(execution.config, "TRAILING_STOP_ENABLED", False):
    position.trailing_stop_active = False
    position.trailing_stop_price = None
    # force freeze enabled False
```

### Tests

- `tests/test_restore_trailing_freeze.py`: restore open without freeze → after restore `trade["trailing_params"]["enabled"] is False` under mock Champion config.  
- Extend `trading_bot/tests/test_stale_restored_purge.py`: after purge, harness open count matches engine (if harness mocked).  
- `tests/test_harness_exit_path.py` or new: engine close removes harness open.

### Verify PR2

```bash
PYTHONPATH=. pytest -q tests/test_restore_trailing_freeze.py trading_bot/tests/test_stale_restored_purge.py tests/test_harness_exit_path.py
```

### Acceptance PR2

- [ ] Restored Champion opens have `trailing_params.enabled == False` when config off  
- [ ] SL/TP present on trade after restore when position has levels  
- [ ] Engine-only close leaves harness book consistent  

---

# PR3 — Session counters recompute from Champion ledger

### Problem

`SoakLedger.begin_session` and `restore_into_execution` set:

```python
self._summary["session_closed_trades"] = 0
```

without recounting closes since `session_started_at`.

### Implementation

In `trading_bot/soak_persistence.py`:

```python
def _count_session_closes(self, session_started_at: Optional[str]) -> int:
    if not session_started_at:
        return 0
    try:
        start = datetime.fromisoformat(session_started_at.replace("Z", "+00:00"))
    except ValueError:
        return 0
    n = 0
    for row in self.load_closed_trades():
        raw = row.get("closed_at") or row.get("exit_timestamp")
        if not raw:
            continue
        try:
            ts = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if ts >= start:
            n += 1
    return n

def recompute_session_closed_trades(self) -> int:
    started = self._summary.get("session_started_at")
    n = self._count_session_closes(started)
    self._summary["session_closed_trades"] = n
    self._save_summary()
    return n
```

**Change `begin_session`:**

```python
def begin_session(self) -> None:
    ...
    self._summary["session_started_at"] = now
    self._summary["session_closed_trades"] = 0  # new session: correct zero
    ...
```

**Change `restore_into_execution`:** when session_started_at already exists (process restart mid-session semantics), **recompute** instead of zero:

```python
if not self._summary.get("session_started_at"):
    self.begin_session()
else:
    # Do NOT zero — recount from JSONL for this session
    self.recompute_session_closed_trades()
```

**Policy choice (document in commit):**

- **Option R1 (recommended):** Every process start calls `begin_session()` (new session timestamp) → session count correctly starts at 0 for *this* process; cumulative stays on `closed_trades`.  
- **Option R2:** Keep old `session_started_at` across restarts and recompute — better for “session = wall clock campaign.”

**Recommend R1** for ops clarity: session = process. Cumulative = all-time ledger. Status already exposes both.

If current code already calls `begin_session` on every start, fix is: **never zero without also setting new session_started_at**, and after append always increment (already does). The bug is zeroing on restore **without** new session stamp.

Audit call chain in `engine.py` startup: ensure either:

```
begin_session()  # new stamp + 0
```
or
```
recompute_session_closed_trades()
```
never bare `session_closed_trades = 0` with old stamp.

### Ops counters / Prometheus (light touch)

`soak_prometheus.py` exports gauges for `*_total` — out of scope for full counter migration in Wave 1. Optional comment:

```python
# Wave1: values are point-in-time gauges; do not use rate() for promotion.
```

### Tests

`tests/test_soak_persistence.py` (or new):

- Write 3 closed rows with `closed_at` after session start → recompute == 3  
- begin_session then recompute == 0  

### Acceptance PR3

- [ ] After Champion restart, `session_closed_trades` matches policy R1 or R2 (document which)  
- [ ] Cumulative `closed_trades` still == len(JSONL)  

---

# PR4 — Funding on all Champion close paths

### Problem

- Config: `enable_funding_accrual: true`  
- Harness MTM/signal path can create `funding_store` and pass into `execute_exits`  
- **Engine-only** `_close_position_by_id` uses `exit_position(...)` **without** `funding_store` → ledger `funding_paid` often 0  
- 27/27 Champion closed rows had `funding_paid=0`

### Implementation

#### 1. Lazy funding store on ExecutionEngine

```python
# execution.py __init__ or property
def _get_funding_store(self):
    if not getattr(self.config, "ENABLE_FUNDING_ACCRUAL", False):
        return None
    if getattr(self, "_funding_store", None) is None:
        from trading_bot.funding import maybe_create_funding_store
        self._funding_store = maybe_create_funding_store(self.config, None)
    return self._funding_store
```

#### 2. In `_close_position_by_id` after `exit_position`

```python
from trading_bot.funding import apply_funding_to_closed_trade, init_trade_funding_fields

store = self._get_funding_store()
if store is not None:
    init_trade_funding_fields(updated_trade, updated_trade.get("entry_timestamp"))
    apply_funding_to_closed_trade(
        updated_trade,
        position,
        exit_ts=exit_ts,
        mark_price=float(exit_price),
        store=store,
    )
    # apply_funding overwrites pnl with net; re-sync cash if needed
    pnl = float(updated_trade["pnl"])
    # adjust balance for funding delta if exit_position didn't
```

Populate `closed_record["funding_paid"]` from `updated_trade.get("funding_paid", 0)`.

#### 3. Ensure harness runtime store is created at bridge init (not only first MTM)

In `HarnessExecutionBridge.__init__` after runtime init:

```python
if getattr(config, "ENABLE_FUNDING_ACCRUAL", False):
    from trading_bot.funding import maybe_create_funding_store
    self.state.runtime.funding_store = maybe_create_funding_store(config, df if len(df) else None)
```

#### 4. Open positions: periodic accrue (optional Wave 1)

If MTM already accrues via `accrue_open_positions_funding` when enable_funding — verify paper loop calls `process_mark_to_market`. If not, funding only on close still better than never.

### Tests

Extend `tests/test_funding.py` or new `tests/test_engine_close_funding.py`:

- Mock store with one funding event during hold  
- Close via path equivalent to `_close_position_by_id` logic  
- Assert `funding_paid > 0` and `net_pnl == gross - funding`

### Acceptance PR4

- [ ] Engine-only and harness closes both can non-zero `funding_paid` when rates exist  
- [ ] Champion status `funding_paid_cumulative` can move after multi-day holds  
- [ ] If rates unavailable offline, log once and leave 0 (no crash)  

**Note:** Short holds may still show 0 funding (8h funding interval). Acceptance = path wired, not “every trade has funding.”

---

# PR5 — Champion exit-mix observability + trail-off guard

### Implementation

#### 1. Status snapshot fields (Champion path)

In `status_snapshot.py` when building Champion status, compute from **ledger closed trades** (not session counters):

```python
from collections import Counter
reasons = Counter()
for t in closed_trades:  # from execution or ledger
    reasons[str(t.get("exit_reason") or "unknown")] += 1

exit_mix = {
    "stop_loss": reasons.get("stop_loss", 0),
    "take_profit": reasons.get("take_profit", 0),
    "max_hold": reasons.get("max_hold", 0),
    "trailing_stop": reasons.get("trailing_stop", 0),
    "stale_restored_purge": reasons.get("stale_restored_purge", 0),
    "slot_release": reasons.get("slot_release", 0),
    "manual_close": reasons.get("manual_close", 0),
    "other": sum(v for k,v in reasons.items() if k not in {...}),
}
payload["exit_reason_counts"] = exit_mix
payload["exit_mix_canonical_share"] = (
    (exit_mix["stop_loss"] + exit_mix["take_profit"] + exit_mix["max_hold"])
    / max(1, sum(exit_mix.values()))
)
```

#### 2. Trail-off violation event

If `not config.TRAILING_STOP_ENABLED` and a new close has `exit_reason == "trailing_stop"`:

```python
append_soak_event(
    "trailing_config_violation",
    "trailing_stop exit while TRAILING_STOP_ENABLED=false",
    status_path=champion_status_path,
    extra={"position_id": ...},
)
```

#### 3. Optional one-liner script

`scripts/champion_exit_mix.py` — print Counter from Champion JSONL (for daily soak habit). Non-blocking if skipped.

### Tests

- Snapshot builder with mock closed list → correct counts  
- Event fired on trail violation  

### Acceptance PR5

- [ ] `champion_status.json` includes `exit_reason_counts`  
- [ ] Trail-off violation visible in `soak_events.jsonl` if regression  

---

# PR6 — Signal identity honesty (Decision A) + factory param wire

### Decision A (default) — document live truth, keep `stoch_rsi_ens`

**Do not** change `strategy_preset` in Champion yaml (avoids silent H1 divergence without re-baseline).

#### 1. YAML header comments (Champion config)

At top of `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`:

```yaml
# LIVE IDENTITY (Wave 1): strategy_preset=stoch_rsi_ens (Stochastic + RSI weighted vote).
# Name "stoch_minimal" is historical; this is NOT pure S4 stoch-only.
# H1 gold (+$316) was measured on an earlier champion lineage — re-verify after any preset change.
# IL off. Sacred max_volume is comparator-only (multi-market) — not a peer.
```

#### 2. Status / banner honesty

In `status_snapshot.py` or engine startup log:

```python
payload["strategy_preset"] = getattr(config, "STRATEGY_PRESET", None) or yaml
payload["signal_identity"] = "stoch_rsi_ens"  # explicit
payload["economic_subject"] = "champion_soak"  # single SOT label
```

`main.py` startup banner: print preset + “Champion primary; Sacred non-gating”.

#### 3. Factory: wire OS/OB + full_config

**Bug:** `_build_stoch_rsi_ens` / `_build_stoch_minimal` only pass `k_period`, `d_period`.  
`StochasticStrategy` reads `config.oversold_level` / `overbought_level` (RSI fields), defaults **30/70**, **not** `STOCH_OVERSOLD` (yaml 25/75).

```python
# strategy_factory.py

def _stoch_strategy_config(config: Any) -> "StrategyConfig":
    from trading_bot.config import StrategyConfig as _StrategyConfig
    os_level = float(getattr(config, "STOCH_OVERSOLD", 20))
    ob_level = float(getattr(config, "STOCH_OVERBOUGHT", 80))
    return _StrategyConfig(
        k_period=config.STOCH_K_PERIOD,
        d_period=config.STOCH_D_PERIOD,
        oversold_level=os_level,           # StochasticStrategy uses these
        overbought_level=ob_level,
        stochastic_oversold_level=os_level,
        stochastic_overbought_level=ob_level,
        watchlist=config.WATCHLIST,
        timeframe=config.TIMEFRAME,
    )

def _attach_full_config(strategy: Any, config: Any) -> Any:
    strategy.full_config = config  # enables RAP / regime_adaptive_params in runners
    return strategy

def _build_stoch_rsi_ens(...):
    stoch = StochasticStrategy(config=_stoch_strategy_config(config), risk_manager=risk_manager)
    rsi = RSIStrategy(
        config=_StrategyConfig(
            rsi_period=config.RSI_PERIOD,
            oversold_level=config.RSI_OVERSOLD,
            overbought_level=config.RSI_OVERBOUGHT,
            watchlist=config.WATCHLIST,
            timeframe=config.TIMEFRAME,
        ),
        risk_manager=risk_manager,
    )
    return [_attach_full_config(stoch, config), _attach_full_config(rsi, config)]

def _build_stoch_minimal(...):
    stoch = StochasticStrategy(config=_stoch_strategy_config(config), risk_manager=risk_manager)
    return [_attach_full_config(stoch, config)]
```

#### 4. RAP / per_candle_regime (minimum viable)

`full_config` unlocks RAP deltas when runner receives `hmm_label`. Live `generate_signals` does **not** pass `per_candle_regime`.

**Wave 1 minimum:** attach `full_config` + correct OS/OB (above).  

**Wave 1 optional stretch (if quick):** in `StochasticStrategy.generate_signals`, if `full_config` has live HMM service available via engine — skip if invasive; file as Wave 2 follow-up: “pass last HMM label series into runner.”

Do **not** block Wave 1 on full RAP live parity.

### Decision B (only if you explicitly choose)

1. Set Champion yaml `strategy_preset: stoch_minimal`  
2. Disable ensemble-only guards that require dual vote (`require_ensemble_vote`)  
3. **Re-run H1 harness** and replace gold numbers before any edge claim  
4. Fresh soak  

### Tests PR6

```python
# tests/test_strategy_factory_stoch_levels.py
def test_stoch_rsi_ens_uses_yaml_stoch_levels():
    # load champion yaml into Config
    # strategies = get_strategies_for_config(...)
    # stoch = strategies[0]
    # assert stoch.oversold_level == 25  # from champion yaml
    # assert stoch.overbought_level == 75
    # assert getattr(stoch, "full_config", None) is not None
```

### Acceptance PR6

- [ ] Champion runtime stoch OS/OB match yaml  
- [ ] Status/banner state `stoch_rsi_ens`  
- [ ] Docs/comments no longer claim pure S4 for this yaml  

---

## Shared verification matrix (after all PRs, before fresh soak)

### Automated

```bash
cd .
export PYTHONPATH=.

# Wave 1 core
pytest -q \
  tests/test_trailing_params_from_trade_defaults.py \
  tests/test_trailing_stop_parity.py \
  tests/test_trailing_stop_regime.py \
  tests/test_restore_trailing_freeze.py \
  tests/test_soak_persistence.py \
  tests/test_funding.py \
  tests/test_strategy_factory_stoch_levels.py \
  trading_bot/tests/test_stale_restored_purge.py \
  tests/test_harness_exit_path.py \
  tests/test_harness_equity_drift.py \
  tests/test_status_snapshot_hold_policy.py

# Optional H1 smoke (do NOT use Sacred as gate)
# python tests/test_180day_backtest.py --start-date 2026-01-01 --end-date 2026-06-06 \
#   --data-file data/historical/BTCUSDT_1m_2026.csv \
#   --config experiments/configs/paper_stoch_minimal_v0.yaml \
#   --export-csv --log-file logs/wave1/h1_smoke.json
```

**Pass criteria:** all Wave 1 tests green. H1 smoke optional unless you chose WP4-B.

### Manual pre-soak checklist (Champion only)

1. Diff review: no intentional Sacred-only gates.  
2. Config still: trail off, funding on, harness parity on, IL off.  
3. Plan controlled restart (user ops):  
   - Prefer `bash scripts/launch_d1_soak.sh` patterns / existing soak launcher  
   - **Do not** kill Sacred unless necessary  
   - Archive prior Champion status if your ops playbook does  
4. After restart, within 10 minutes verify:

```bash
python3 - <<'PY'
import json
from pathlib import Path
st = json.load(open("logs/paper_status/champion_status.json"))
print("config", st.get("config_path"))
print("preset/identity", st.get("strategy_preset"), st.get("signal_identity"))
print("trail cfg via path ok")
print("equity_drift", st.get("equity_drift_usd"))
print("exit_reason_counts", st.get("exit_reason_counts"))
print("session_closed", st.get("metrics",{}).get("session_closed_trades") or st.get("session_closed_trades"))
print("kill", st.get("kill_switch_active"), "dd", st.get("drawdown_pct"))
PY
```

5. **Fresh evidence window:** mark soak start time; ignore pre-Wave1 trailing/purge as contaminated for *new* validity (keep history in ledger for archaeology).  
6. **Promotion still blocked** until Wave 2 n/exit-mix bar — Wave 1 only makes data trustworthy.

### Explicit non-gates

| Do not use for Wave 1 pass/fail |
|---------------------------------|
| Sacred realized PnL / WR / exit mix |
| GRC / micro / RTHI metrics |
| Grafana gauges alone |
| “Mean PnL positive on 27 old trades” |

---

## Suggested commit messages

```
fix(wave1): default trailing enabled from global config, never True

fix(wave1): backfill SL/TP/trailing freeze on restore and harness sync

fix(wave1): recompute champion session_closed_trades from ledger policy

fix(wave1): apply funding on engine-only closes when accrual enabled

feat(wave1): champion exit_reason_counts + trail-off violation events

fix(wave1): wire stoch OS/OB + full_config; document stoch_rsi_ens identity
```

---

## Risk / rollback

| Risk | Mitigation |
|------|------------|
| Trail default False breaks intentional trail-on configs | Explicit freeze `enabled: true` or global `TRAILING_STOP_ENABLED` still works |
| Restore backfill changes open SL/TP | Only fills missing fields; logs when backfilling |
| Funding changes net PnL | Matches H1 funding-on semantics; document in soak note |
| Factory OS/OB change alters signal rate | Expected fidelity fix; note in restart soak header |

Rollback: revert PR commits; restart Champion on previous tag.

---

## After you implement + restart

1. Notify orchestrator with merge SHAs + restart timestamp.  
2. Run **≥ several days** clean Champion soak (your controlled evidence collection).  
3. Then: **v0.2 deep dives** and/or **Wave 2** (exit fidelity vs H1, bar-close signals, n≥100 clean closes).  
4. Edge claims only on **post-Wave1 Champion ledger**, never Sacred.

---

## Checklist summary

| WP | PR | Done when |
|----|-----|-----------|
| WP1 Trail default | PR1 | Tests: missing freeze ⇒ enabled False |
| WP2 Freeze/restore | PR2 | Restore has freeze; harness sync |
| WP3 Counters | PR3 | Session count policy documented + correct |
| WP4 Identity | PR6 | A: documented ens + OS/OB wired |
| WP5 Funding | PR4 | Engine close path can accrue |
| WP6 Observability | PR5 | `exit_reason_counts` on champion_status |

**Implementer order:** PR1 → PR2 → PR3 (parallel with PR1 OK) → PR4 → PR5 → PR6.
