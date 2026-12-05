# Forward-Path Labeller Spec — Micro Entry Research

**Program:** Micro Entry Research (`docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md`)  
**Phase:** 0 exit / Phase 1 entry  
**Status:** ACTIVE  
**Date:** 2026-07-16  

---

## Purpose

Attach **path-quality labels** to each entry (signal) so we can answer:

> After this entry in this regime, how often does price clear fee-floor / tech-win band, how fast, and how deep is adverse?

These labels are **independent of the exit policy used to produce the trade** (swing SL/TP, micro TP, max_hold). They measure **what the market path offered** after entry.

---

## Economic constants

| Name | Value | Role |
|------|-------|------|
| `BE_PCT` | 0.002 (0.20%) | Round-trip fee floor @ fee_rate 0.001 |
| `TECH_PCT` | 0.004 (0.40%) | Soft technical-win band (not hard TP) |
| `ADVERSE_SOFT` | 0.005 (0.50%) | Soft adverse probe for “hit BE before soft-SL” |
| `ADVERSE_HARD` | 0.010 (1.00%) | Hard adverse probe |

---

## Inputs

| Input | Format | Notes |
|-------|--------|-------|
| Entries | Harness JSON (`trades[]`) or rich trades CSV | Need entry time, side, entry price, regime, strategy, entry_context fields when present |
| Path OHLCV | `data/historical/BTCUSDT_1m.parquet` | Index: UTC timestamp; cols open/high/low/close/volume |
| Control path | Resample 1m → 5m OHLCV | Same labels with `_*_5m` suffix for control horizon |

**Entry timestamp convention:** treat `entry_time` / `entry_timestamp` as the bar open of the decision bar. Forward path starts at the **next 1m bar** after entry (closed-bar honesty: do not use the decision bar’s future path).

---

## Outputs (per entry row)

### Path metrics (primary)

| Field | Definition |
|-------|------------|
| `MFE_1m` | Max favorable excursion (fraction) over first 1 completed 1m bar |
| `MFE_5m` | MFE over first 5 minutes |
| `MFE_15m` | MFE over first 15 minutes |
| `MFE_60m` | MFE over first 60 minutes |
| `MFE_240m` | MFE over first 240 minutes |
| `MFE_1d` | MFE over first 1440 minutes |
| `MAE_*` | Max adverse excursion at same horizons |
| `time_to_BE_min` | Minutes until favorable excursion first ≥ `BE_PCT`; null if never in window |
| `time_to_tech_win_min` | Minutes until first ≥ `TECH_PCT` |
| `hit_BE_before_soft_sl` | True if BE hit before MAE reaches `ADVERSE_SOFT` within label window |
| `hit_BE_before_hard_sl` | Same vs `ADVERSE_HARD` |
| `first_touch_BE_price` | Price level at first BE touch (optional audit) |
| `label_horizon_min` | Horizon used for time_to_* search (default 1440) |
| `path_bars_available` | Count of 1m bars used; low → truncated data |

### Favorable / adverse definition

For **LONG**:  
- favorable_at_t = (high_t − entry) / entry  
- adverse_at_t = (entry − low_t) / entry  

For **SHORT**:  
- favorable = (entry − low_t) / entry  
- adverse = (high_t − entry) / entry  

Running MFE/MAE = max of favorable/adverse over bars in the window.

### Entry-context features (computed if missing)

| Field | Definition |
|-------|------------|
| `dist_from_rolling_high_60` | (entry − roll_high_60m) / entry (long-negative when extended) |
| `dist_from_rolling_low_60` | (entry − roll_low_60m) / entry |
| `prior_1m_return` | Prior completed 1m close-to-close return |
| `prior_5m_return` | Prior 5m return (from resample) |
| `atr_1m_14` | 14-bar ATR on 1m / entry (relative) |

Retain harness fields when present: `regime`, `strategy`, `prior_candle_return`, `adverse_momentum`, `entry_atr`, `signal_confidence`, `side`.

---

## Canonical regimes

Bucket keys **must** use harness `regime` (string), normalized to:

- `low_vol_ranging`
- `bear_trend`
- `bear_chop`
- `high_vol_chaos`

Unknown / null → `regime_unknown` (excluded from S1 atlas completeness but kept in parquet).

---

## Artifact layout

```
logs/micro_entry_research/
  labelled/
    <source_tag>_forward_path.parquet
    <source_tag>_forward_path.csv   # optional small samples
  buckets/
    regime_entry_buckets.parquet
    regime_entry_atlas.md
  PHASE_STATUS.md
```

Script: `scripts/label_forward_path_micro.py`  
Bucket script: `scripts/build_micro_entry_buckets.py`

---

## Verification checklist

1. On known LONG entry, manually check first-hour high vs `MFE_60m`.  
2. `time_to_BE_min` null rate documented; not silently zero.  
3. Champion baseline 60d (n≈51) labels without crash; path bars available for May–Jul 2026 window.  
4. Dense cells (release / climb_wide / tp060) provide multi-regime n for Phase 2.  
5. No write to champion soak ledger/status/PID.

---

## Non-goals

- Not a backtest of exits.  
- Not paper soak.  
- Not replacing harness `mfe_pct` (exit-path MFE under policy); this is **entry-forward path quality**.

---

## Phase gate

| Gate | Evidence |
|------|----------|
| Phase 0 complete | This spec + charter + empty output dirs |
| Phase 1 complete | ≥1 multi-regime labelled parquet under `logs/micro_entry_research/labelled/` with required columns |
| Phase 2 start | `build_micro_entry_buckets.py` produces atlas md with all 4 regimes having `n>0` when dense corpus used |
