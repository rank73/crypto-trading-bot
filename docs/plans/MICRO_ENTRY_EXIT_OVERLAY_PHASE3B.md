# Micro Entry — Phase 3b Exit Overlay Plan

**Date:** 2026-07-16  
**Parent:** Phase 3 entry-only PARKED (`MICRO_ENTRY_PHASE3_M5_MEMO.md`)  
**Doctrine:** soft 0.40% band · no hard 0.60% TP · trail state explicit · harness before soak

## Thesis

Path atlas shows many entries clear 0.20–0.40% gross within 60m, but champion swing exits (4–7% SL/TP, long hold) do not harvest micro MFE. **One-knob soft trail on C0** may improve fee-adj expectancy without entry filters.

## Cells (entry stack = C0; exit knob only)

| ID | Activation | Trail | Max trail | Intent |
|----|------------|-------|-----------|--------|
| E1 soft_climb | 0.40% | 0.50% | 1.0% | Wide climb after tech band |
| E2 be_lock | 0.20% | 0.15% | 0.40% | Protect fee floor early |
| E3 tight_climb | 0.40% | 0.20% | 0.50% | Less giveback after tech band |

## Locked windows

End date fixed: **2026-07-08** (1m data end).  
60d and 90d via `--days` + `--end-date 2026-07-08`.

## Gates

Same S2: 60d net ≥ 0, mean net/trade ≥ −0.05% notional, pct_tech_win ≥ 30%.  
Require **both 60d and 90d** green to unpark Phase 4.

## Configs

- `experiments/configs/paper_stoch_minimal_v1_micro_entry_exit_e{1,2,3}_*.yaml`
