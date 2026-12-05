# Champion Scalp 1m — Explorer Economics Report

**Explorer report** · 2026-07-08  
**Project:** `.`  
**Sacred constraint:** Champion soak PID ~3066213 unchanged  
**Scope:** Fee math, exit geometry, slot_release gates, sacred duplicate_side baseline, harness templates, kill criteria

---

## Executive Summary

The champion stack at 15m is **economically viable as a swing system** (H1: 171 trades / +$316 on 60d with trailing off). At **1m primary**, the same `config.yaml` exit geometry is **incompatible** with scalp economics: bear_chop TP is **20%** vs a **0.2%** round-trip break-even. Phase 1 harness is the kill gate — do not run 7d paper soak until fee-adjusted expectancy is not clearly negative.

**Core economic identity @ `fee_rate: 0.001`:**

| Concept | Gross % | Meaning |
|---------|---------|---------|
| Round-trip break-even | **0.20%** | Minimum move to cover entry + exit fees |
| Technical win (2× fees) | **0.40%** | Fee-positive trade; slot_release eligibility floor |
| Champion bear_chop TP | **20.00%** | 100× fee floor — swing-scale, not scalp |

---

## Fee Math

Source: `trading_bot/fee_math.py`, `docs/plans/SLOT_RELEASE.md`

### Parameters

| Parameter | Champion value | Notes |
|-----------|----------------|-------|
| `fee_rate` | `0.001` (0.1% per leg) | Binance spot regular tier |
| Legs per round-trip | 2 (entry + exit) | Symmetric fee on notional |
| `technical_win` multiplier | `2.0` (default) | Configurable in slot_release rules |

### Formulas

```
round_trip_fee_pct(fee_rate=0.001) ≈ 2 × 0.001 = 0.002 = 0.20% gross
technical_win_pct(fee_rate=0.001, multiplier=2.0) = 0.40% gross
```

**Break-even example ($10,000 notional):**

| Item | Value |
|------|-------|
| Entry fee | $10,000 × 0.001 = **$10** |
| Exit fee (≈ same price) | $10,000 × 0.001 = **$10** |
| Total fees | **$20** |
| Min gross move to BE | **0.20%** = $20 on $10k |

**Technical win example:**

- Gross move ≥ **0.40%** → net profit ≥ total fees paid
- At $10k notional: gross PnL ≥ $40 → net ≥ $0 after $20+20 fees

### Scalp mindset

| KPI | Target @ 1m |
|-----|-------------|
| Median winning trade gross | ≥ **0.20%** (clears fees) |
| Technical win rate | > **40%** of closed trades (proceed threshold) |
| Mean hold time | Minutes–hours (not days) |
| Mean net per trade | ≥ **0%** fee-adjusted (minimum); > **0.05%** stretch |

### Fee-adjusted reporting (mandatory in Phase 1)

From `compute_trade_fees()`:

```
gross_pnl = (exit_price - entry_price) × size
fees_paid = entry_notional × fee_rate + exit_notional × fee_rate
net_pnl = gross_pnl - fees_paid
```

Harness and `/analyze-export` must report:

- Total net PnL (fee-adjusted)
- Mean net per trade (% of notional)
- % trades with net > 0 (technical win rate)
- % trades with gross > 0.20% (break-even clearance rate)

---

## `config.yaml` exit_strategy Table

Champion uses canonical exits from `config.yaml` (not overridden in champion soak yaml — H1 2026-07-08 validated v0 exits).

### Long positions — HMM 4-state regimes

| Regime | Stop Loss % | Take Profit % | Fee BE multiple |
|--------|-------------|---------------|-----------------|
| **bear_chop** | **15.00%** | **20.00%** | TP = 100× BE |
| bear_trend | 8.00% | 12.00% | TP = 60× BE |
| high_vol_chaos | 5.00% | 7.00% | TP = 35× BE |
| low_vol_ranging | 11.00% | 13.00% | TP = 65× BE |
| default | 4.00% | 6.00% | TP = 30× BE |

### Short positions — HMM 4-state regimes

| Regime | Stop Loss % | Take Profit % |
|--------|-------------|---------------|
| **bear_chop** | **15.00%** | **20.00%** |
| bear_trend | 8.00% | 12.00% |
| high_vol_chaos | 5.00% | 7.00% |
| low_vol_ranging | 11.00% | 13.00% |
| default | 4.00% | 6.00% |

### Global floors

| Field | Value |
|-------|-------|
| `min_stop_loss_pct` | 1.00% |
| `min_take_profit_pct` | 2.00% |

### Economic verdict

**Never run 1m scalp with champion default exits.** A 20% TP target implies multi-day holds at typical 1m volatility — this is swing geometry, not scalp rotation. Phase 1 must ablate a scalp grid:

| Regime | Proposed SL (gross %) | Proposed TP (gross %) | Rationale |
|--------|----------------------|------------------------|-----------|
| bear_chop | 0.35 | 0.45 | Slightly asymmetric; clears 0.2% BE |
| bear_trend | 0.50 | 0.60 | Wider but << champion 8%/12% |
| default | 0.40 | 0.50 | Fallback scalp cell |

If all grid cells are fee-negative on 60d → **kill at Phase 1**.

---

## slot_release Gates

Source: `trading_bot/slot_release.py`, champion yaml `live_entry_guards.global.slot_release`

### Purpose

Slot release frees a cap slot by closing a **fee-positive, economically idle** leg when a **qualified new entry** would otherwise be blocked. It is **not** a take-profit.

### Champion config (live)

```yaml
live_entry_guards:
  global:
    slot_release:
      enabled: true
      fee_multiplier: 2.0
      preserve_return_pct: 0.01      # 1.0% — never slot-release above this
      min_age_hours: 6
      rotate_only_when_cap_blocked: true
```

### Gate table (all must pass)

| Gate | Threshold @ fee_rate=0.001 | Code path |
|------|---------------------------|-----------|
| 1. Cap blocks qualified entry | Incoming signal rejected by `global_same_side_symbol_cap` | `live_signal_filters.py` |
| 2. `return_pct >= technical_win_pct` | **≥ 0.40%** gross unrealized | `is_release_eligible()` |
| 3. `return_pct < preserve_return_pct` | **< 1.00%** gross (not a winner) | `is_release_eligible()` |
| 4. `age_hours >= min_age_hours` | **≥ 6 hours** | `is_release_eligible()` |
| 5. Candidate selection | Oldest leg; tie-break smallest notional | `select_slot_release_candidate()` |

### Execution flow

```
cap block on qualified signal
    → attempt_slot_release_for_signal()
    → attach slot_release_position_id to signal
    → execution._maybe_execute_slot_release()
    → close with exit_reason="slot_release"
    → soak_metrics.record_slot_release()
    → retry entry on freed slot
```

### 1m scalp implications

| Factor | @ 15m champion | @ 1m scalp (risk) |
|--------|----------------|-------------------|
| `min_age_hours: 6` | Reasonable for swing legs | May block fast rotation; consider 1–2h ablation |
| `preserve_return_pct: 1%` | 2.5× technical win | May be too wide for scalp — winners stuck in cap |
| `technical_win: 0.4%` | Correct fee floor | Unchanged |
| Cap pressure | Moderate (3–4 BTC longs) | Higher signal rate → more cap blocks |
| Slot releases expected | Low (champion yaml recently enabled) | Monitor `champion_slot_releases` metric |

**Recommendation:** Keep slot_release **enabled** in scalp config for cap hygiene; report `slot_releases` / `rejections_duplicate_side` ratio in daily rollups. Do not disable dedup to "fix" cap pressure.

---

## Sacred `duplicate_side` Implications

### Sacred arm context

The **sacred** volume arm (`max_volume.yaml`, `PAPER_SOAK_ARM=sacred`) runs a high-frequency legacy path without regime selector. Grafana dashboard notes:

> "Expect very high `duplicate_side` rejections — that is normal."

Source: `monitoring/grafana/dashboards/sacred_soak_overview.json`

### Mechanism

```912:912:trading_bot/execution.py
self.soak_metrics.record_rejection("duplicate_side")
```

Triggered when execution detects re-entry on same symbol/side while position already open.

### Sacred baseline (~100% rejection share at volume)

| Metric | Sacred pattern | Champion pattern | 1m scalp expectation |
|--------|----------------|------------------|---------------------|
| `rejections_duplicate_side` | Very high (dominant rejection) | Moderate | **Amplified** vs 15m |
| `signals_unique` → `entries_opened` | Low conversion | Higher | Depends on guard scaling |
| Root cause | High signal poll rate + no regime throttle + cap limits | Guards + cooldowns | Faster bars + same caps |

### Why this matters for 1m scalp

1. **Signal frequency ↑ ~15×** (bar granularity) → more duplicate_side opportunities
2. **Cooldowns in minutes** (10–15 min champion) may be insufficient at 1m without scaling
3. **Do not weaken dedup** without evidence — sacred proves high rejection is survivable but not profitable at volume without regime filtering
4. **Kill criterion:** If `duplicate_side` rejections choke entries_opened to near-zero with fee-negative outcomes → park/kill

### Mitigations (config, not code)

| Guard | Champion | Scalp proposal |
|-------|----------|----------------|
| `same_side_cooldown_minutes` (bear_chop) | 10 | 2–3 (bar-equivalent) |
| `min_spacing_minutes` (dynamic scale-in) | 15 | 3 |
| `signal_filtering.cooldowns` | 5–15 min | ÷15 (min 1 bar) |
| `max_same_side_symbol` | 3 | Keep initially; monitor cap blocks |

### Reporting (Phase 1 + 2)

```
rejection_share_duplicate_side = rejections_duplicate_side / rejections_total
unique_to_entry_pct = entries_opened / signals_unique
```

Alert if `unique_to_entry_pct < 5%` with rising `rejections_duplicate_side`.

---

## Harness Command Templates

Run from worktree after bootstrap (`../worktrees/champion-scalp-1m`).

### Prerequisites

```bash
cd ../worktrees/champion-scalp-1m
# Config must exist: experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml
# backtest_detailed_export: true on experiment config
```

### 15m baseline (champion exits from config.yaml)

```bash
PYTHONPATH=. python tests/test_180day_backtest.py \
  --days 60 --interval 15m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml \
  --log-file tests/logs/champion_60d_15m_baseline.json
```

**Reference (2026-07-08):** 171 trades / +$316 net with trailing off + champion v0 exits.

### 1m experiment (scalp config + ablated exit grid)

```bash
PYTHONPATH=. python tests/test_180day_backtest.py \
  --days 60 --interval 1m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml \
  --log-file tests/logs/champion_60d_1m_scalp.json
```

### Invariant smoke (mandatory before trusting results)

```bash
python -m pytest tests/test_30day_backtest.py -q
# See docs/backtester-invariants.md
```

### Paper-path parity smoke

```bash
PYTHONPATH=. python scripts/run_harness_signal_replay.py --paper \
  --config experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml
```

### Post-run analysis

```bash
# Use /analyze-export skill on CSV + JSON artifacts
# Slices: regime × strategy × exit_reason × fee-adjusted mean
# Compare: trade count, net PnL, SL rate, mean hold time, duplicate_side proxy
```

### Phase 1 wrapper script (PR-4)

```bash
./scripts/run_champion_scalp_1m_phase1.sh
# Runs: 60d 15m baseline + 60d 1m experiment + invariant smoke + decision memo stub
```

---

## Kill Criteria

### Phase 1 → STOP (do not proceed to paper soak)

| Signal | Threshold | Rationale |
|--------|-----------|-----------|
| Fee-adjusted total PnL | **< −$50** on 60d | Clearly negative after fees |
| Mean net per trade | **< −0.05%** of notional | Per-trade expectancy failure |
| Trade count explosion | **> 15× champion** with worse net/trade | Noise churn, not edge |
| Invariant violation | Any lookahead / sizing floor breach | Harness untrustworthy |
| All scalp exit grid cells negative | Every ablation cell fee-negative | No viable exit geometry |

### Phase 1 → PROCEED (Phase 2 paper soak eligible)

| Signal | Threshold |
|--------|-----------|
| Fee-adjusted PnL | **≥ 0** OR within **±$30** of zero |
| Technical win rate | **> 40%** of closed trades |
| Trend | Improving vs coarse 15m-density baseline |
| Isolation PRs | PR-1 + PR-2 merged and tested |
| Invariants | All smoke tests pass |

### Phase 2 → KILL (during 7d soak)

| Signal | Threshold |
|--------|-----------|
| Fee-adjusted 7d PnL | Clearly negative with no recovery trend |
| `duplicate_side` choke | `entries_opened` ≈ 0 with dominant rejections |
| Regime instability | HMM flip rate unusable @ 1m (17h context) |
| Ops failure | Ledger collision, watchdog restart of champion |

### Phase 2 → PROMOTE / PARK

| Outcome | Criteria |
|---------|----------|
| **Promote learnings** | 7d fee-adj PnL > 0; stable ops; insights transferable |
| **Park as research** | Inconclusive economics but valuable telemetry |
| **Kill** | Phase 1 or 2 clearly fee-negative |

---

## Economic Comparison — Champion vs Scalp Target

| Dimension | Champion (15m, live) | Scalp target (1m) |
|-----------|----------------------|-------------------|
| Primary TF | 15m + 1m micro overlay | 1m primary, micro off |
| H1 60d reference | 171t / +$316 | TBD (Phase 1) |
| bear_chop TP | 20% | 0.45% (proposed) |
| bear_chop SL | 15% | 0.35% (proposed) |
| max_hold_hours | 336 (14d) | 24–48 |
| Fee BE | 0.20% RT | 0.20% RT (same) |
| Technical win | 0.40% | 0.40% (same) |
| Trade frequency | ~3 trades/day (60d) | Higher (monitor 15× cap) |
| Mean hold | Days | Minutes–hours |
| duplicate_side | Moderate | Expect elevated |
| slot_release | Enabled | Enabled (monitor) |

---

## Config Economics Checklist (PR-3 / PR-4)

- [ ] `fee_rate: 0.001` unchanged (control variable)
- [ ] `trailing_stop.enabled: false` (H1 validated)
- [ ] `exit_strategy` scalp grid grafted (not champion 15–20%)
- [ ] `max_hold_hours: 24`–`48` (not 336)
- [ ] `micro_confirmation.enabled: false` (no overlay economics)
- [ ] `enable_execution_helpers_parity: true` (Kelly + regime SL/TP path)
- [ ] `backtest_detailed_export: true` (for /analyze-export)
- [ ] `slot_release.enabled: true` with `fee_multiplier: 2.0`
- [ ] Guard cooldowns scaled for 1m bar granularity
- [ ] Kill/proceed memo template in `experiments/champion-scalp-1m/phase1_harness/`

---

## References

| Document | Path |
|----------|------|
| Fee math source | `trading_bot/fee_math.py` |
| Slot release plan | `docs/plans/SLOT_RELEASE.md` |
| Slot release code | `trading_bot/slot_release.py` |
| Canonical exits | `config.yaml` → `exit_strategy` |
| Champion soak config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Sacred dashboard note | `monitoring/grafana/dashboards/sacred_soak_overview.json` |
| Design document | `docs/plans/CHAMPION_SCALP_1M_DESIGN.md` |
| Backtest skill | `.grok/skills/backtest/SKILL.md` |
| Analyze-export skill | `.grok/skills/analyze-export/SKILL.md` |
| Timeframe explorer report | `docs/handoffs/champion-scalp-1m-explorer-timeframe.md` |
| Isolation explorer report | `docs/handoffs/champion-scalp-1m-explorer-isolation.md` |

---

*Explorer session 2026-07-08. Default: harness-first, strict fee math, BTC-only, fee-positive 7d minimum bar for Phase 2.*