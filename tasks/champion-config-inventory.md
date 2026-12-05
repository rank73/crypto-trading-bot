# Champion Config Inventory — `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`

**Purpose**: Single-page effective runtime map (Simplification plan § gate item)  
**Sacred**: Do not conflate with `max_volume.yaml`  
**Last synced**: 2026-07-10

---

## Strategy path

| Knob | Effective value | Notes |
|------|-----------------|-------|
| Preset (auto) | `stoch_minimal` | ABL-004: single `StochasticStrategy` |
| `regime_strategy_allocation` | stochastic only, all regimes | Matches harness/backtest |
| IL / shadow / parity_il | OFF | S4 winner |
| `enable_backtester_parity_mode` | false | Harness path separate |

---

## Signal generation

| Knob | Value | Regime-specific |
|------|------:|-----------------|
| `k_period` / `d_period` | 10 / 3 | low_vol: 8 / 3 |
| `overbought` / `oversold` | 60 / 40 | low_vol: 72 / 28 |
| `stochastic_overbought/oversold` | 75 / 25 | — |
| Territory widen (bad_regime) | ±5 OB/OS | low_vol_ranging only |
| `use_regime_adaptation` | true | HMM regime |
| `enable_live_hmm_regime` | true | refresh every 1000 bars |
| `signal_cooldown_minutes` | 0 | Per-regime in `signal_filtering.cooldowns` |

---

## Signal filtering (active)

| Regime | Confidence min | Cooldown (min) |
|--------|---------------:|---------------:|
| low_vol_ranging | 0.55 | 10 |
| bear_chop | 0.50 | 10 |
| bear_trend | 0.25 | 15 |
| high_vol_chaos | 0.18 | 10 |
| default | 0.20 | 5 |

**Disabled**: `smc_filters`, `smc_confluence`, IL ensemble

---

## Execution & exits

| Knob | Value | Notes |
|------|------:|-------|
| `enable_execution_helpers_parity` | true | Kelly + regime SL/TP |
| `execute_exits_before_entry` | true | BUG-002 live-parity |
| `check_protective_stops_per_candle` | true | — |
| `exit_on_opposite_signal` | false | — |
| `max_hold_hours` | **336** | Lane 3 ABL-001 winner |
| `regime_max_hold_hours` | default 336 only | No bear_chop override |
| `exit_strategy` (bear) | **bc4 graft** | `bear_trend` 5% SL / 4% TP; `bear_chop` 7% SL / 4% TP |
| `exit_strategy` (non-bear) | code default | 5% SL / 10% TP |
| `trailing_stop` | **off** | All regimes disabled |
| `research_bear_chop_sleeve` | **off** | — |
| `max_concurrent_positions` | **8** | BUG-001 winner |
| `fee_rate` | 0.001 | — |

*2026-07-09: bear-only bc4 re-grafted (validation `experiments/tp_phase_viability/validation_20260709/`). GRC report: worktree `SPRINT_STATUS_20260709.md`.*

---

## Risk & sizing

| Knob | Value |
|------|------:|
| `balance` / `initial_balance` | 10,000 |
| `max_drawdown_pct` | 20% (kill-switch) |
| `max_position_value_usdt` | 5,000 |
| `max_total_exposure` | 50,000 |
| `position_sizing.max_risk_pct` | 5% |
| `position_sizing.min_risk_pct` | 1% |
| `safety_rails.enabled` | true |
| `safety_rails.max_dd_per_trade_pct` | −20% |

---

## Economic realism (Lane 2–3)

| Knob | Value | Notes |
|------|------:|-------|
| `enable_funding_accrual` | **true** | H1 +$316 / 171t |
| `funding_regime_gate_max_rate` | 0 | ABL-002 inert |
| Slippage (harness) | C0 0.08% base | See slippage stress summary |

---

## Paper soak / observability

| Knob | Value |
|------|-------|
| `mode` | paper |
| `paper_soak_arm` | `champion_bc72h_progress_dynamic` |
| `market_data_interval` | 60s |
| `strategy_signal_interval` | 10s |
| `enable_rich_observability` | **true** (D2.3) |
| `use_mock_connector` | true |
| `watchlist` | BTC/USDT only |

---

## Layers explicitly OFF (do not re-enable without ablation)

- `intelligence_layer` + `dynamic_ensemble`
- `enable_shadow_mode`
- `anti_martingale_lite`
- 8 non-stoch strategies (ma, rsi, macd, etc.)
- Upstream proxies / richer sympathy RAP (beyond stoch territory widen)

---

## Measurement commands

```bash
# Parity
python3 scripts/run_harness_signal_replay.py --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml
python3 scripts/run_harness_signal_replay.py --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml --paper

# Policy ablations (already run)
python3 scripts/run_lane3_ablation.py --study abl001
python3 scripts/run_lane3_ablation.py --study abl002
```