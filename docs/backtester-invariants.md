# Backtester Correctness Invariants

**Purpose**: This document captures the non-negotiable rules that keep the vectorized backtester producing trustworthy results. These invariants were paid for with weeks of debugging (May 2026). Violating any of them has repeatedly produced misleading PnL, collapsed trade counts, or regime distributions that do not reflect reality.

**Audience**: Anyone touching `vectorized_backtester.py`, `execution_helpers.py`, regime logic, Kelly sizing, or the 180-day test harness.

---

## 1. Entry Timing — Next Candle Open Only (No Lookahead)

**Rule**: Every entry must be filled at the **open price of the next candle** after the signal was generated.

**Why it matters**:
- Using the signal candle's close (or any price inside the signal candle) introduces lookahead bias.
- This was one of the most expensive classes of bugs in the campaign (multiple rounds of "fix entry timing").

**Where it is enforced**:
- `vectorized_backtester.py` → `process_execute_trades_signal` calls `measurement_integrity.apply_fill_mode_to_signal`
- When `BACKTEST_FILL_MODE=open` (default): base fill = **open of bar i+1**; signal-bar close is stored as `signal_price` only
- If no next bar exists, entry is **skipped** (fail closed)
- Trade dict carries `fill_meta` / `fill_mode` for audit

**How to verify**:
- Unit: `tests/test_measurement_integrity.py::test_next_open_fill_uses_following_bar_open`
- Run a 60-day backtest with `--export-csv` and inspect entry vs signal prices (`signal_price` ≠ `entry_price` when next open differs from close)
- Entry fill bar timestamp should be the **next** bar after signal generation

---

## 2. ATR Calculation Order — Before Position Creation

**Rule**: `atr_value` for a signal must be computed **before** the position object is created and appended to `open_positions`.

**Why it matters**:
- Moving the ATR lookup after the position was created caused `NameError` and incorrect SL/TP/position values in multiple iterations (see commits around `a09d030` and its restores).

**Where it is enforced**:
- `get_atr_value_for_signal` helper + the call sequence inside the main trade execution loop (before `create_new_position_from_signal`).

**How to verify**:
- Any refactor of the main loop must keep the ATR extraction visibly before the position creation call.
- Running the full 60d/180d harness with ATR exits enabled should not produce NaN or zero ATR-related fields.

---

## 3. Position Size Floor Is the Absolute Final Operation

**Rule**: The minimum position value (`POSITION_MIN_POSITION_VALUE_USDT`, currently $50) must be applied as the **very last mathematical step** in any public sizing function before it returns.

**Why it matters**:
- Early "ensure minimum size" checks can be defeated by later division, Kelly math, or config drift.
- Near-zero positions (e.g. 0.000002 BTC) made every downstream metric (PnL, regime performance, win rate) meaningless.

**Where it is enforced**:
- `calculate_kelly_position_size_with_sizer` in `execution_helpers.py` (the final `if position_value < min_position_value_usdt` block).
- The primary backtester path must pass a real `kelly_config` (with multipliers) and let the sizer apply the floor last.
- `create_new_position_from_signal` must never create a bare `KellyConfig()`.

**How to verify**:
- Every trade in a 60-day CSV export must have `position_size_usdt >= 50` (tiny floating-point noise at the boundary is acceptable, e.g. 49.99999999999999).
- Regime performance breakdown must show real dollar amounts, not $0.00 or pennies.

---

## 4. Regime Keys Are Always Normalized Before Any Lookup

**Rule**: Any string that will be used as a key into `kelly_position_sizing.regime_risk_multipliers`, `exit_strategy`, or regime-adaptive parameters **must** first pass through `normalize_regime_key_for_sizing` (in `regime_utils.py`).

**Why it matters**:
- HMM produces 0-3. The config uses the 4 canonical names. Legacy names (`low_ranging`, `low_weak_trend`, etc.) still exist in old code and memory.
- A single mismatch causes silent fallback to 1.0 multiplier → the sizing bug that collapsed the entire 2026-05 campaign.

**Where it is enforced**:
- `normalize_regime_key_for_sizing` is the choke point.
- Both the primary path in `vectorized_backtester.py` and the secondary path in `create_new_position_from_signal` must call it.
- Debug logging is present for unknown keys.

**Canonical 4-state names** (the source of truth):
- `bear_chop` (HMM 0)
- `bear_trend` (HMM 1, dominant ~53.8%)
- `high_vol_chaos` (HMM 2)
- `low_vol_ranging` (HMM 3)

**How to verify**:
- Grep for direct use of regime strings in sizing or exit logic — they must go through the normalizer.
- Run the 60d harness; regime performance should be distributed across the 4 names, not the legacy ones.

---

## 5. Single Source of Truth for HMM → Regime Mapping

**Rule**: All conversion from raw HMM labels (0-3 or NaN) to semantic regime names lives in `trading_bot/strategies/helpers/regime_utils.py`.

- `map_hmm_label_to_regime`
- `_map_hmm_label_to_regime_key`
- `normalize_regime_key_for_sizing`

**Why it matters**:
- Duplicates existed in `execution_helpers.py` and `signal_filters.py`. They drifted (different defaults for unknown labels, stale names).
- After deduplication (Phase 1), the only live definition is in `regime_utils.py`.

**How to verify**:
- `grep -r "_map_hmm_label_to_regime_key" --include="*.py"` should return only imports + the one definition in `regime_utils.py`.
- All call sites (DCA logic, SL/TP, strategy allocation, sizing) resolve to the same function object.

---

## 6. End-of-Period Open Positions Are Reported Separately and Excluded from Metrics

**Rule**: Positions that are still open when the backtest period ends are "unrealized".

- They appear in a dedicated "UNREALIZED POSITIONS" section.
- They are **excluded** from total PnL, win rate, trade count, and regime performance numbers.

**Why it matters**:
- Forcing a close at the final price or including them skewed every performance statistic in earlier runs.

**Where it is enforced**:
- The final reporting block in `test_180day_backtest.py` (and the equivalent logic in the main backtester when used directly).

**How to verify**:
- Any 60d+ run that ends with open positions must show them in the unrealized section with a clear note that they are excluded from metrics.

---

## 7. Verification Discipline (The Meta-Invariant)

**Rule**: Any change that can affect trade count, PnL, regime distribution, or position sizing **must** be accompanied by:
1. The exact command: `PYTHONPATH=. python tests/test_180day_backtest.py --days 60 --interval 15m --export-csv --log-file <name>.json`
2. Review of the produced CSV (`position_size_usdt`, regime, exit_reason columns) and JSON summary.
3. Confirmation that unit tests in `trading_bot/tests/test_vectorized_backtester.py` still pass (or the failures are pre-existing and unrelated).

**Why it matters**:
- The backtester has been patched so many times that "it looks right" is not sufficient. The 60-day CSV + regime breakdown is the objective evidence.

---

## Quick Reference — What to Never Do Again

- Never compute ATR after creating/appending a position.
- Never fill an entry using the signal candle's close (or any price from the signal candle).
- Never create a bare `KellyConfig()` in the main backtest path.
- Never bypass `normalize_regime_key_for_sizing` when a regime string will be used for sizing or exits.
- Never include end-of-period open positions in performance metrics without an explicit disclaimer and separate reporting.
- Never claim a sizing or regime change is good without a fresh 60-day CSV showing realistic position sizes and distributed regime PnL.

---

## 8. Trailing Default OFF (Integrity Freeze 2026-07)

**Rule**: `TRAILING_STOP_ENABLED` defaults to **False** when the YAML key is missing. Trailing may only be ON when a trial **explicitly** freezes it ON. Startup must log the effective value.

**Why it matters**: Missing `trailing_stop.enabled` previously defaulted to True, turning documented “trail off” configs into trail-dominated economics.

**Where enforced**: `trading_bot/config.py`, `resolve_trailing_stop_params`, `trailing_params_from_trade` (never bare True).

---

## 9. Closed-Bar Signals Only (Integrity Freeze 2026-07)

**Rule**: Economic signal generation must not use the incomplete forming candle. Live OHLCV last row is dropped when `now < bar_open + timeframe`.

**Where enforced**: `CLOSED_BAR_SIGNALS_ONLY` (default True), `measurement_integrity.drop_incomplete_bars` in `strategy_manager.generate_all_signals`.

---

**Last major update**: 2026-07-15 (Integrity Freeze — next-open enforced, trail default OFF, closed-bar gate)

This document should be updated whenever a new invariant is discovered or an existing one is strengthened. It is the living memory that prevents the next three-week debugging campaign.