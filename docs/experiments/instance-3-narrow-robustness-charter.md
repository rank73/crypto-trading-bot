# Instance 3 Charter: Narrow Robustness on Active Batch 2 Methods

**Role**: Parallel support instance (narrow charter) for A+B Paper Diagnostic Phase  
**Date**: 2026-05-30  
**Status**: Completed 2026-05-30 (see tasks/paper-live-integration-todo.md for results)  
**Primary Contact**: Main instance running paper collection + analysis

---

## Objective

Harden and stress-test **only** the three Batch 2 functions that are actively called by the current paper A+B experiments, with special focus on the exact degraded inputs and edge cases that occur during live paper runs.

Goal: Make the diagnostic data produced by Experiments A and B significantly more reliable and complete by eliminating fragile behavior in the methods the experiments actually depend on.

---

## Background

In the current A+B paper experiments:
- Experiment A (`risk_manager.py`) frequently calls `_compute_exit_context` with small synthetic DataFrames (~25 bars) and often `regime="unknown"`.
- Experiment B (`strategy_manager.py`) calls `_compute_exit_context`, `_compute_market_context`, and `_compute_composite_conviction` in similar degraded conditions.

These functions now delegate to canonical implementations in `execution_helpers.py`:
- `compute_batch2_exit_context`
- `compute_batch2_market_context`
- `compute_batch2_composite_conviction`

The paper path regularly hits edge cases (tiny windows, missing regime info, partial/empty context dicts, NaNs, extreme volatility) that the original backtester usage may not have stressed as hard. Hardening these paths will directly improve the quality and coverage of the diagnostic artifacts the main instance is collecting.

---

## Scope (Very Narrow — Read Carefully)

### Strictly Allowed
- Work **only** on these three functions and their immediate private helpers in `execution_helpers.py`:
  - `compute_batch2_exit_context`
  - `compute_batch2_market_context`
  - `compute_batch2_composite_conviction`
- Add robustness, better NaN/edge handling, clearer fallbacks, and defensive behavior for the scenarios paper actually triggers.
- Add or improve unit tests focused on the above edge cases.
- Minor refactoring inside these functions if it improves robustness without changing public behavior or outputs.

### Explicitly Forbidden
- Any changes to `shadow.py` (the wrappers are intentionally thin now).
- Any changes to `strategy_manager.py`, `risk_manager.py`, `main.py`, or `experiment_logger.py`.
- Changes to other functions in `execution_helpers.py` outside the three listed above.
- New features, new experiment types, or behavior changes that would affect backtester results.
- Broad refactoring of the file.

**This is a deliberately narrow charter.** Deviating from it risks interfering with the main paper collection effort.

---

## Specific Tasks

1. **Identify current fragility points**
   - Review calls from paper experiments (see `risk_manager.py:441` and `strategy_manager.py:348-353`).
   - Identify what inputs the paper path actually sends (tiny DFs, unknown regime, empty dicts, etc.).

2. **Harden the three functions**
   - Ensure clean, deterministic outputs even with:
     - Very small DataFrames (15–40 rows)
     - `regime_name="unknown"` or missing regime
     - Empty or partially populated context dicts passed into conviction
     - NaN/Inf values in price/ATR data
     - Extreme volatility or flat markets
   - Improve fallback paths so they still produce usable keys for logging and analysis.

3. **Add targeted tests**
   - Create or expand tests that specifically exercise the paper call patterns (tiny windows, unknown regime, etc.).

4. **Document robustness contract**
   - Add or update docstrings (similar to the existing "ROBUSTNESS CONTRACT" notes in `shadow.py`) describing the guarantees for paper usage.

---

## Deliverables

- Hardened versions of the three `compute_batch2_*` functions with improved edge-case behavior.
- New or expanded tests covering paper experiment usage patterns.
- Updated docstrings / comments documenting the robustness expectations.
- Short `NOTES.md` or section in the function file summarizing what was hardened and why.

---

## Success Criteria

- The three functions no longer produce NaNs, missing keys, or crashes when fed the kinds of inputs the paper experiments regularly send.
- Existing backtester behavior on normal data remains unchanged (or better).
- Clear tests exist that would have caught the previous fragile cases.
- Zero changes outside the approved narrow scope.

---

## Coordination

- Review `docs/experiments/parallel-work-charters.md` for overall rules.
- When you identify specific fragile scenarios, note them in the charters doc or this file so the main instance knows what is being improved.
- Do **not** change logging behavior in ways that would alter the structure of `experiment_ab_*.jsonl` events.

---

## References

- `docs/experiments/parallel-work-charters.md`
- `docs/experiments/experiment-1-combined-exit-conviction-paper.md`
- `trading_bot/execution_helpers.py` (the three Batch 2 functions)
- `trading_bot/risk_manager.py` (Experiment A call site)
- `trading_bot/strategy_manager.py` (Experiment B call sites)
- `trading_bot/shadow.py` (current wrappers and robustness notes)

---

**This is a high-value, low-risk, narrowly scoped task.**  
It directly improves the reliability of the diagnostic data being collected by the main instance without touching any live execution or logging paths.

Start when ready. Stay strictly within the three functions.

---

## Completion Note (2026-05-30)

**Status**: Completed

**Delivered**:
- Hardened the three target functions for paper-degraded inputs (tiny synthetic 15–40 bar windows, unknown regime, empty/partial contexts, flat/noisy data).
- Added `trading_bot/tests/test_batch2_paper_robustness.py` (7 targeted tests).
- All tests pass. Live stress tests with exact paper call patterns produce clean, deterministic, key-complete output with no NaN/Inf.
- Zero scope violations (only `execution_helpers.py` + new test file).

See `tasks/paper-live-integration-todo.md` (Instance 3 section) for full details and verification evidence.
