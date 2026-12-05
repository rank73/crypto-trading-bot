# Champion Paper Soak — Timeframe Propagation & 1m Migration Map

**Explorer report** · 2026-07-08  
**Project:** `.`  
**Sacred constraint:** Champion soak PID ~3066213 must remain untouched  
**Scope:** Trace how `timeframe` / `TIMEFRAME` propagates through the champion stack; map 15m → 1m migration touchpoints

---

## Executive Summary

The champion soak runs **15m primary** with a **1m micro_confirmation overlay**. Moving to **1m primary** is not a single-config change: `TIMEFRAME` fans out into OHLCV fetch, strategy signal generation, regime HMM context, guard spacing, soak metrics dedup, and exit geometry. Three findings are **P0/P1 blockers** for meaningful 1m soak:

| Finding | Severity | Impact |
|---------|----------|--------|
| `soak_metrics._PRIMARY_BAR_MINUTES = 15` hardcoded | **P1** | `signals_unique_15m` misreports 1m signal frequency; funnel ratios meaningless |
| HMM `live_hmm_refresh_bars: 1000` @ 1m ≈ **17h** context | **P1** | Regime flips faster; ~10.4d @ 15m shrinks to <1 day |
| `micro_confirmation` is **15m-overlay** (not 1m-primary) | **P0 design** | Must **disable** at 1m primary; enabling is undefined behavior |

---

## Config Snapshot — Champion vs Proposed Scalp

| Field | Champion (live) | Scalp experiment (proposed) | Propagation path |
|-------|-----------------|----------------------------|------------------|
| `timeframe` | `15m` | `1m` | `config.TIMEFRAME` → strategies, connector, regime_service |
| `backtest_interval` | `15m` | `1m` | Harness parity; must match `timeframe` when parity mode on |
| `micro_confirmation.enabled` | `true` | **`false`** | `engine.py` init; 15m grid + 1m WS overlay |
| `micro_confirmation.primary_bar_minutes` | `15` | N/A (off) | `micro_confirmation.py` `PRIMARY_BAR_MINUTES` |
| `live_hmm_refresh_bars` | `1000` | `1000` (initial) | `regime_service` / HMM retrain window |
| `market_data_interval` | `60` (sec) | `60` (keep) | Engine poll cadence; independent of bar TF |
| `strategy_signal_interval` | `10` (sec) | `10` (keep) | Signal poll rate; may inflate batches @ 1m |
| `max_hold_hours` | `336` (14d) | `24`–`48` | Exit helper / position aging |
| `live_entry_guards.*.min_spacing_minutes` | `15` | `3` (initial) | Bar-equivalent guard spacing |
| `signal_filtering.cooldowns` | 5–15 min | ÷15 bar-equivalent | Per-regime re-entry cooldown |
| `paper_soak_arm` | `champion_bc72h_progress_dynamic` | `champion_scalp_1m` | Ledger/status/rich paths (see isolation report) |
| `fee_rate` | `0.001` | `0.001` | Fee math unchanged |
| `enable_execution_helpers_parity` | `true` | `true` | SL/TP from `config.yaml` exit_strategy |
| `trailing_stop.enabled` | `false` | `false` | H1 validated: trail off + v0 exits |
| `harness_poll_regimes` | `[bear_chop, bear_trend]` | omit or keep | **Dead config** — loaded, not consumed |

**Champion config path:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`

---

## End-to-End Flow — Timeframe Touchpoints

### 1. Config load

```
yaml timeframe/backtest_interval
    → trading_bot/config.py Config.TIMEFRAME / BACKTEST_INTERVAL
    → validated against valid_timeframes list
    → parity check: TIMEFRAME == BACKTEST_INTERVAL when parity flags set
```

### 2. Engine main loop (`trading_bot/engine.py`)

Each iteration (~1s sleep):

1. **Market data fetch** — `execution._fetch_market_data()` uses connector; WS ticks at `market_data_interval`
2. **Micro confirmation** (champion only) — `micro_confirmation.refresh_intrabar()` on 1m WS data, **floored to 15m grid**
3. **Strategy signals** — `signal_processor.get_strategy_signals(live_regime=...)`
   - `strategy_manager` / `strategy_factory` pass `config.TIMEFRAME` to each strategy
   - OHLCV fetched at `TIMEFRAME` via `connector.fetch_ohlcv(symbol, TIMEFRAME)`
4. **Regime SL/TP** — `apply_regime_sl_tp_to_signal()` reads `config.yaml` `exit_strategy` by HMM regime
5. **Live entry guards** — `apply_live_pre_execution_filters()` uses `TIMEFRAME` for spacing/cooldown context
6. **Soak metrics dedup** — `record_signals_emitted()` buckets by **15m bar open** (hardcoded)
7. **Exit checks** — `check_exits_for_incoming_signals()` before new entries
8. **Execution** — `execute_signals()` with duplicate_side guard
9. **Status snapshot** — writes `signal_timeframe: config.TIMEFRAME` to status JSON

### 3. Regime / HMM

- `enable_live_hmm_regime: true`
- `live_hmm_refresh_bars: 1000` → bars of **primary timeframe** used for HMM context
- @ 15m: 1000 × 15m = **250h ≈ 10.4 days**
- @ 1m: 1000 × 1m = **1000m ≈ 16.7h ≈ 17h**

### 4. Harness / backtest path

- `tests/test_180day_backtest.py --interval 1m` uses `BACKTEST_INTERVAL` from config
- Same strategy stack; bar count ~15× higher for 60d window
- `backtest_detailed_export: true` required for `/analyze-export` slices

---

## Exit Paths Table

| Exit path | Trigger | Timeframe sensitivity | Champion setting | 1m scalp note |
|-----------|---------|----------------------|------------------|---------------|
| `stop_loss` | Price hits SL | SL % from regime; not bar-aware | 5–20% swing scale | Must ablate to 0.35–0.60% grid |
| `take_profit` | Price hits TP | Same | bear_chop 20% TP | Incompatible with 0.2% fee BE |
| `trailing_stop` | Profit threshold + trail | Regime-adjusted | **disabled** | Keep off (H1 regression) |
| `max_hold_hours` | Position age | Wall-clock hours | 336h (14d) | Reduce to 24–48h |
| `no_progress` | MFE < threshold after N hours | Hours-based | Live in helpers | May fire faster @ 1m rotation |
| `stale_rotation` | Cap hygiene; loser exempt | Minutes/hours | enabled | Scale preserve band for scalp |
| `slot_release` | Cap block + fee-positive idle leg | `min_age_hours: 6` | enabled in yaml | Technical win 0.4%; preserve 1% |
| `exit_on_opposite_signal` | Opposing signal | Per poll | **false** | Higher signal rate @ 1m |
| `duplicate_side` | Re-entry same side | Per-position dedup | Live guard | Expect ↑ rejections @ 1m |
| Daily loss limit | Risk manager | Not TF-specific | Live | Unchanged |

Exit evaluation runs in `execution.check_exits_for_incoming_signals()` **before** new entries each poll cycle.

---

## Key Files Map — Timeframe Propagation

| File | Role | 1m migration action |
|------|------|---------------------|
| `trading_bot/config.py` | Loads `timeframe`, `backtest_interval`, `live_hmm_refresh_bars` | Set both to `1m`; validate parity |
| `trading_bot/engine.py` | Main loop; micro_confirmation hook; status snapshot | Disable micro layer in config |
| `trading_bot/micro_confirmation.py` | 15m decision grid + 1m WS overlay | **Do not enable** at 1m primary |
| `trading_bot/strategy_factory.py` | Passes `TIMEFRAME` to strategies | No code change; verify indicator periods |
| `trading_bot/strategy_manager.py` | `generate_all_signals()` orchestration | Monitor poll batch inflation |
| `trading_bot/regime_service.py` | HMM OHLCV fetch at `TIMEFRAME` | Monitor 17h context risk |
| `trading_bot/live_signal_filters.py` | Guards, cooldowns, spacing | Scale `min_spacing_minutes` ÷15 |
| `trading_bot/live_execution_adapter.py` | `apply_regime_sl_tp_to_signal()` | Graft scalp exit grid |
| `trading_bot/soak_metrics.py` | **`_PRIMARY_BAR_MINUTES = 15`** | **PR-2:** config-driven dedup |
| `trading_bot/soak_bar_recorder.py` | 1m bar supplement recording | Already 1m-aware |
| `trading_bot/status_snapshot.py` | Emits `signal_timeframe` | Verify shows `1m` |
| `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | Champion sacred config | **Do not edit** |
| `experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml` | Proposed fork | Create in PR-3 |

---

## Risks at 1m Primary

| Risk | Severity | Detail | Mitigation |
|------|----------|--------|------------|
| **soak_metrics 15m dedup** | High | `signals_unique_15m` key hardcoded; 1m signals bucketed into 15m windows | PR-2: derive bar minutes from config |
| **HMM context shrink** | High | 1000 bars @ 1m = 17h vs 10.4d @ 15m | Monitor regime flip rate; optional `live_hmm_refresh_bars: 15000` ablation |
| **micro_confirmation undefined** | High | Module docstring: "15m decision grid + 1m overlay" | `enabled: false` in scalp config |
| **Swing SL/TP (5–20%)** | High | bear_chop 15% SL / 20% TP from `config.yaml` | Phase 1 scalp exit grid ablation |
| **Poll batch inflation** | Medium | `signals_poll_batches` >> `signals_unique` @ faster polls | Use deduped metric; alert ratio > 5× |
| **Guard cooldown starvation** | Medium | 15m cooldowns block 1m re-entries | Scale cooldowns ÷15 (min 1 bar) |
| **duplicate_side amplification** | Medium | Sacred arm shows ~100% duplicate rejections at volume | Scale spacing; report share; don't weaken dedup |
| **Harness runtime / disk** | Medium | ~15× bars for 60d @ 1m | Run in worktree; adequate disk |
| **harness_poll_regimes dead** | Low | Loaded in config, never consumed | Document; remove from scalp yaml or ignore |
| **Indicator period semantics** | Low | k_period/d_period unchanged | Same bar count = shorter wall-clock lookback @ 1m |

---

## Migration Checklist — 15m Champion → 1m Scalp

### Phase 0 — Design (no runtime)

- [ ] Worktree `experiment/champion-scalp-1m` created
- [ ] Charter on disk (`docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md`)
- [ ] Champion PID 3066213 verified healthy
- [ ] No new soak processes started

### Phase 1 — Config + harness (worktree)

- [ ] Fork yaml: `timeframe: 1m`, `backtest_interval: 1m`
- [ ] `micro_confirmation.enabled: false`
- [ ] `paper_soak_arm: champion_scalp_1m` + explicit `paper_status_file`
- [ ] Scale `min_spacing_minutes`, `same_side_cooldown_minutes`, `signal_filtering.cooldowns`
- [ ] Reduce `max_hold_hours` to 24–48
- [ ] Define scalp SL/TP grid (0.35–0.60%) — **not** champion defaults
- [ ] PR-2: timeframe-aware `soak_metrics` dedup
- [ ] Run 60d harness: 1m experiment vs 15m baseline
- [ ] `/analyze-export` slices: regime × exit_reason × fee-adjusted mean
- [ ] Kill/proceed memo per economics report

### Phase 2 — Paper soak (only if Phase 1 passes)

- [ ] PR-1: `resolve_soak_arm()` passthrough for `champion_scalp_1m`
- [ ] PR-5: `launch_champion_scalp_1m_soak.sh` (never `launch_d1_soak.sh`)
- [ ] Metrics sidecar on `:9103` (do not repoint `:9101`)
- [ ] 7d cumulative soak with daily rollups
- [ ] Verify `signals_unique_1m` in funnel (post PR-2)

---

## ASCII Flow Diagram — Signal → Exit (Timeframe Annotated)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         TradeEngine.run() loop (~1s)                        │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                    ┌─────────────────┴─────────────────┐
                    ▼                                   ▼
         [market_data_interval=60s]            [strategy_signal_interval=10s]
         connector.fetch_ohlcv(                  get_strategy_signals()
           symbol, TIMEFRAME)  ◄── 15m or 1m         │
                    │                                │
                    ▼                                ▼
         ┌──────────────────────┐      ┌──────────────────────────────┐
         │ micro_confirmation   │      │ StrategyManager              │
         │ (15m grid + 1m WS)   │      │ fetch_ohlcv @ TIMEFRAME      │
         │ CHAMPION ONLY        │      │ HMM regime @ TIMEFRAME bars  │
         │ DISABLE @ 1m primary │      │ stoch_minimal signals        │
         └──────────────────────┘      └──────────────────────────────┘
                                                    │
                                                    ▼
                              ┌─────────────────────────────────────────┐
                              │ apply_regime_sl_tp_to_signal()          │
                              │ exit_strategy from config.yaml          │
                              │ (bear_chop 15% SL / 20% TP champion)    │
                              └─────────────────────────────────────────┘
                                                    │
                                                    ▼
                              ┌─────────────────────────────────────────┐
                              │ apply_live_pre_execution_filters()      │
                              │ spacing/cooldowns (minutes → scale @1m) │
                              │ slot_release candidate attach           │
                              └─────────────────────────────────────────┘
                                                    │
                                                    ▼
                              ┌─────────────────────────────────────────┐
                              │ soak_metrics.record_signals_emitted()   │
                              │ dedup bucket: _PRIMARY_BAR_MINUTES=15   │
                              │ ◄── BUG @ 1m: must be config-driven     │
                              └─────────────────────────────────────────┘
                                                    │
                                                    ▼
                              ┌─────────────────────────────────────────┐
                              │ check_exits_for_incoming_signals()      │
                              │ SL / TP / trail / max_hold / opposite   │
                              └─────────────────────────────────────────┘
                                                    │
                                                    ▼
                              ┌─────────────────────────────────────────┐
                              │ execute_signals()                       │
                              │ duplicate_side guard → rejection        │
                              │ slot_release close if attached          │
                              └─────────────────────────────────────────┘
                                                    │
                                                    ▼
                              ┌─────────────────────────────────────────┐
                              │ status_snapshot.write_status_snapshot() │
                              │ signal_timeframe: config.TIMEFRAME      │
                              │ signals_unique_15m (hardcoded key)      │
                              └─────────────────────────────────────────┘
```

---

## Key Findings (Explorer-Verified)

### 1. `soak_metrics` hardcodes 15m dedup

```10:10:trading_bot/soak_metrics.py
_PRIMARY_BAR_MINUTES = 15
```

- `_bar_open_timestamp()` and `record_signals_emitted()` bucket signals into 15-minute windows regardless of `config.TIMEFRAME`.
- `signal_funnel()` always emits key `signals_unique_15m` even if primary is 1m.
- **Fix (PR-2):** Derive `bar_minutes` from `config.TIMEFRAME`; expose `signals_unique_{interval}` alias.

### 2. HMM 1000 bars @ 1m = 17h context

- Champion yaml: `live_hmm_refresh_bars: 1000`
- @ 15m: 1000 × 15 min = 15,000 min ≈ **10.4 days** of price context
- @ 1m: 1000 × 1 min = 1,000 min ≈ **16.7 hours**
- Regime classification may become noisy; monitor `regime flip rate` in rich logs.

### 3. `micro_confirmation` is 15m overlay, not 1m primary

```1:8:trading_bot/micro_confirmation.py
"""
Micro confirmation layer — 1m / WebSocket overlay on fixed 15m decision grid.

Primary signals stay on exchange-aligned 15m bars (TIMEFRAME). Micro data may:
  - veto or resize entries at 15m close (filter_at_close)
  - track intrabar health during the forming 15m bar (no early entry)

Does NOT redefine the 15m window or generate primary signals.
"""
```

- Champion runs: 15m primary + 1m micro overlay (`filter_at_close`, intrabar health).
- At 1m primary, enabling micro_confirmation is **undefined** — disable in experiment config.
- Behavioral shift vs champion is **intentional** and must be documented in ablation memos.

### 4. `harness_poll_regimes` is dead config

- Present in champion yaml: `harness_poll_regimes: [bear_chop, bear_trend]`
- Loaded in `config.py` as `HARNESS_POLL_REGIMES` but **not consumed** by engine or harness.
- Safe to omit in scalp config; no behavioral effect.

---

## References

| Document | Path |
|----------|------|
| Champion soak config (sacred) | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Design document | `docs/plans/CHAMPION_SCALP_1M_DESIGN.md` |
| Isolation explorer report | `docs/handoffs/champion-scalp-1m-explorer-isolation.md` |
| Economics explorer report | `docs/handoffs/champion-scalp-1m-explorer-economics.md` |
| Micro confirmation source | `trading_bot/micro_confirmation.py` |
| Soak metrics source | `trading_bot/soak_metrics.py` |

---

*Explorer session 2026-07-08. Next: PR-2 metrics + PR-3 config scaffold in worktree.*