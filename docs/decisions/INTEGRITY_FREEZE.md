# Integrity Freeze Report

**Date:** 2026-07-15 (UTC)  
**Mission:** AGENTS.md — Integrity Freeze & Measurement Integrity  
**Success criterion:** **(a)** Integrity freeze fully implemented and verified; clean frozen config ready for new trial family **H-1001**  
**Roles:** Lead Integrity Engineer · Execution Auditor · Parameter Logger · Skeptic / Red Team · Reporter  
**Bot:** `.`  
**Research home:** `<local-data-dir>/projects/crypto-trading-research`  

**Amendment 2026-07-16:** H-1001 trial family is **CLOSED** (`docs/decisions/H-1001_CLOSED.md`). Measurement **code** from this freeze remains in force for honesty. Live economic program is **Champion soak** (`docs/decisions/CHAMPION_PROGRAM_SPINE.md`), including intentional **1m micro** on a 15m primary — not a pure H-1001 offline vessel.

---

## Executive verdict

The measurement and execution path is now **honest by default**:

| Work item | Status | Proof |
|-----------|--------|-------|
| 1. Trailing default OFF + log | **DONE** | `config.py` default `False`; root + H-1001 YAML `enabled: false`; startup log line `TRAILING_STOP_ENABLED` |
| 2. Closed-bar signals only | **DONE** | `CLOSED_BAR_SIGNALS_ONLY`; `drop_incomplete_bars` in `strategy_manager`; micro close-alignment fixed (A2-003) |
| 3. Proven next-open fills | **DONE** | `apply_fill_mode_to_signal` consumed in `process_execute_trades_signal`; trade `fill_meta` |
| 4. Startup log of every effective param | **DONE** | `log_effective_integrity_params` from `main.py` + harness |
| 5. Freeze new trial family H-ID | **DONE** | **H-1001** + `H-1001_integrity_frozen_stoch_minimal.yaml` |
| 6. METRICS.md bars | **DONE** | `VPROTO-2026-07-15-H1001` in research `docs/validation/METRICS.md` |
| 7. This report + RESEARCH_LOG | **DONE** | this file + research log entry |
| 8. Optional rigorous-backtest cmd | **PREPARED** | see below — **not run** |

No new strategies generated. No multi-strat expansion. No edge claims.

---

## What was broken (pre-freeze)

Evidence from multi-agent audit A2 + research closeout:

1. **`TRAILING_STOP_ENABLED` defaulted to `True`** when YAML omitted `trailing_stop.enabled`.  
   `paper_stoch_minimal_v0` had **no** trailing block → loaded as trail **ON**. Explains trail-dominated fresh re-runs (~63% trail exits) vs documented H1 “trail off” path.

2. **`BACKTEST_FILL_MODE=open` was documentation only.**  
   Fills used `signal["price"]` = signal-bar **close**. Invariant #1 was not enforced in code (A2-001).

3. **Live OHLCV included the forming bar** with no closed-bar gate (A2-002).  
   Micro “bar close” check compared open-to-open and always passed (A2-003).

4. **No single startup dump** of OS/OB, RAP, trail, fill mode, fee, preset for audit grepping.

---

## Code changes (four integrity fixes + plumbing)

| Area | Path | Change |
|------|------|--------|
| Trail default | `trading_bot/config.py` | `enabled` default **False**; `CLOSED_BAR_SIGNALS_ONLY`, `HYPOTHESIS_ID`, `TRIAL_FAMILY` |
| Trail resolver | `trading_bot/execution_helpers.py` | `resolve_trailing_stop_params` getattr default **False** |
| Root YAML | `config.yaml` | `trailing_stop.enabled: false` explicit |
| Next-open fill | `trading_bot/measurement_integrity.py` (new) | `resolve_entry_fill_base`, `apply_fill_mode_to_signal`, closed-bar helpers, startup log |
| Fill consumer | `trading_bot/vectorized_backtester.py` | Entry path uses fill helper; attaches `fill_meta` on trades |
| Closed bars | `trading_bot/strategy_manager.py` | Drop incomplete last bar (signals + HMM deep fetch) |
| Micro align | `trading_bot/micro_confirmation.py` | Wall-clock vs bar close; **veto** when misaligned |
| Startup | `main.py`, `tests/test_180day_backtest.py` | Call `log_effective_integrity_params` |
| Frozen config | `experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml` | New trial family |
| Tests | `tests/test_measurement_integrity.py` (+ micro test fix) | Contract unit tests |

---

## Fill model (document + proof)

**Documented model:** signal on closed bar `i` → entry at **open of bar `i+1`**, then slippage.

**Code path:**

1. Strategies still set `price` = close[i] (signal reference).  
2. `apply_fill_mode_to_signal` rewrites `price` → open[i+1] when `BACKTEST_FILL_MODE=open`.  
3. Slippage applied to that base.  
4. Missing next bar → skip entry.  
5. Trade stores `fill_meta`, `signal_price`, `fill_mode`.

**Unit proof:** `tests/test_measurement_integrity.py::test_next_open_fill_uses_following_bar_open`.

**Live path note:** Paper/live market orders fill at exchange price after a closed-bar decision. That is the real-world analogue of next-open when decisions fire only after bar close. Mid-bar decisions are blocked by closed-bar drop + micro veto.

---

## Frozen configuration — H-1001

| Field | Value |
|-------|--------|
| H-ID | **H-1001** |
| Trial family | `integrity_frozen_stoch_minimal_v1` |
| Config | `experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml` |
| Hypothesis doc | research `docs/hypotheses/H-1001-integrity-frozen-stoch-minimal.md` |
| Trailing | **false** (explicit) |
| Fill mode | **open** (explicit) |
| Closed bars | **true** |
| Fee | **0.001** |
| Strategy | stoch-only, IL off, funding on, max_hold 336 |
| Edge claim | **none** — measurement vessel only |

Prior H-0001 / H1 remains **RETIRED for promotion**. Numbers from H1 are legacy and non-portable under this contract until re-run as labeled comparison.

---

## Skeptic / Red Team attack log

| Attack | Outcome |
|--------|---------|
| “Trail is still on if YAML omits key” | **Fixed** — default False; unit test on bare YAML |
| “fill_mode still unused” | **Fixed** — consumer in execute path; last-bar skip |
| “Closed-bar only on paper, not live” | **Fixed** — strategy_manager drops incomplete bar before signals |
| “Micro still no-ops close alignment” | **Fixed** — now vs bar_close; veto not pass |
| “Startup log incomplete” | **Fixed** — single structured dump with trail + fill + OS/OB + RAP + fee |
| “This is still an edge claim” | **Rejected** — H-1001 is READY_FOR_TRIAL only; no PnL claim |
| “H1 +$316 still gold” | **Rejected for promotion** — path not under this contract |
| “Regime partial 4h bar” | Residual P2 — documented in A2-005; not blocking freeze of 15m entry path |
| “DCA ladder still uses signal price legs” | Residual — ladder path rare on stoch-minimal; note for future audit |

---

## Verification commands run

```bash
# Unit tests (integrity contract)
PYTHONPATH=. pytest tests/test_measurement_integrity.py tests/test_trailing_params_from_trade_defaults.py tests/test_micro_confirmation.py -q

# Effective params smoke
PYTHONPATH=. python -c "from trading_bot.config import Config; from trading_bot.measurement_integrity import log_effective_integrity_params; log_effective_integrity_params(Config('experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml'))"
```

---

## Optional rigorous-backtest command (prepared — do not run unless told)

```bash
cd .

# Smoke 60d under integrity freeze
PYTHONPATH=. python tests/test_180day_backtest.py \
  --config experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml \
  --days 60 --interval 15m --export-csv \
  --log-file logs/H-1001_integrity_smoke_60d.json

# Full VPROTO-H1001 WF folds (example WF2)
PYTHONPATH=. python tests/test_180day_backtest.py \
  --config experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml \
  --start-date 2026-01-01 --end-date 2026-06-06 --interval 15m --export-csv \
  --log-file logs/H-1001_WF2.json
```

Use `/rigorous-backtest` skill for statistical suite only **after** explicit instruction. Do not invent strategies while interpreting results.

---

## Success criteria check

| Criterion | Met? |
|-----------|------|
| (a) Freeze implemented + verified + frozen config for new H-ID | **YES** |
| (b) Blocked with exact blockers | N/A (a achieved) |

**Mission status: COMPLETE under criterion (a).**

---

## Next action

**STOP.** Integrity freeze complete.  
Restart research only with **H-1001** under `VPROTO-2026-07-15-H1001`, without reusing retired H-IDs, and without strategy catalog expansion until a disclosed trial is requested.
