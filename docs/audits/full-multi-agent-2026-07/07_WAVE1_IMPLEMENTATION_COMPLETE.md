# Wave 1 Implementation Complete

**Date:** 2026-07-14  
**Implementer:** Orchestrator (user delegated “continue”)  
**Hierarchy:** Champion Soak = sole live economic SOT. Sacred = comparator-only / non-gating. H1 = offline gold (no re-baseline; WP4 Decision A).

---

## Delivered

| PR | Status | What landed |
|----|--------|-------------|
| **PR1** Trail default | Done | `trailing_params_from_trade` never defaults `enabled=True`; `fallback_enabled=False`; config resolve; call sites pass enabled; static defaults False |
| **PR2** Freeze / harness sync | Done | `ensure_trade_exit_freeze`; open ledger restore; `_record_open_in_ledger`; harness `sync_open_positions_from_engine`; engine-only close → harness re-sync |
| **PR3** Session R1 | Done | `begin_session` always new stamp + 0; restore always `begin_session()`; `recompute_session_closed_trades` helper available |
| **PR4** Funding engine closes | Done | `_get_funding_store` + `apply_funding_to_closed_trade` in `_close_position_by_id`; bridge funding store at init |
| **PR5** Observability | Done | `exit_reason_counts` + `exit_mix_canonical_share` on status; trail-off → `trailing_config_violation` soak event |
| **PR6** Identity A | Done | Factory OS/OB + `full_config`; yaml header; status `strategy_preset` / `signal_identity` / `economic_subject`; main.py banner |

## Key files touched

- `trading_bot/execution_helpers.py`
- `trading_bot/vectorized_backtester.py`
- `trading_bot/execution.py`
- `trading_bot/soak_persistence.py`
- `trading_bot/harness_execution_bridge.py`
- `trading_bot/strategy_factory.py`
- `trading_bot/status_snapshot.py`
- `main.py`
- `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` (comments only)
- `tests/test_trailing_params_from_trade_defaults.py` (new)
- `tests/test_wave1_session_and_factory.py` (new)
- `tests/test_trailing_stop_parity.py` (updated for opt-in trail)

## Tests run

```text
26 passed — trailing defaults, factory OS/OB, session recompute, trailing parity/regime, funding unit
```

## Not done in this change set

- **Git commit / merge SHAs** — working tree has many pre-existing dirty files; user should commit Wave 1 slice deliberately  
- **Champion restart** — still required for live evidence (process still on pre-Wave1 code until restart)  
- **Post-fix soak monitoring** — starts after restart + T0  

## Config confirm (Champion yaml unchanged knobs)

- `trailing_stop.enabled: false` (still)  
- `strategy_preset: stoch_rsi_ens` (still)  
- `enable_funding_accrual: true` (still)

## Next for user

1. Review / commit Wave 1 files (prefer isolated commits or one `fix(wave1): ...` stack).  
2. Restart Champion soak only (leave Sacred if possible).  
3. Ping orchestrator with: SHAs, restart UTC, controlled soak start UTC, config confirm.  
4. Orchestrator then runs `05_POST_WAVE1_MONITORING_CHECKLIST.md` and first post-fix status report.

**Do not** use Sacred metrics as promotion gates.  
**Do not** treat pre-restart ledger trail/purge mix as post-Wave1 evidence.
