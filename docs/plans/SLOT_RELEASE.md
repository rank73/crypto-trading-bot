# Slot Release — Cap Hygiene (active iteration)

**Date:** 2026-07-07  
**Status:** **ITERATE** — policy + guards + execution wired; champion `enabled: false`
**Venue:** Binance spot (fee math uses `fee_rate` from config)  
**Related (deferred):** [DEFERRED_BNB_SPOT_FEES.md](./DEFERRED_BNB_SPOT_FEES.md) — separate thread, later inclusion only

---

## What it is

**Slot release** frees a cap slot by closing a **fee-positive, economically idle** leg when a **qualified new entry** would otherwise be blocked.

- **Not** a take-profit.
- **Not** a stop-loss.
- **Not** triggered on schedule — only on cap conflict with a passing signal.

---

## Problem (Jul 7 evidence)

4 BTC longs (~$1,085 deployed) blocked recovery adds at 14:45–15:45 UTC (`global_same_side_symbol_cap`). Book earned little per hour while TP remained 4–10% away.

---

## Fee thresholds (spot regular — champion today)

| Concept | Value |
|---------|--------|
| `fee_rate` | 0.10% per leg |
| Break-even (gross) | **0.20%** |
| **Technical win** (2× fees) | **0.40%** |
| Preserve band | **1.0%** (never slot-release) |
| TP target | **4%** bear (unchanged) |

Auto: `technical_win_pct(fee_rate)` in `trading_bot/fee_math.py`.

---

## Policy stack

| Layer | Role | Status |
|-------|------|--------|
| TP / SL / trailing | Economic exit | Live |
| `no_progress` | 24h, MFE &lt; 0.3% | Live |
| `stale_rotation` | Losers exempt from cap count | Live in code/yaml |
| **`slot_release`** | Close idle fee-positive leg → free slot | **Wired** (yaml off) |

### Release rules (all required)

1. Cap blocks a **qualified** incoming entry.
2. `return_pct >= technical_win_pct`.
3. `return_pct < preserve_return_pct` (1%).
4. `age_hours >= min_age_hours` (6).
5. Close **oldest** leg; tie-break **smallest notional**.

---

## Code inventory

| Path | State |
|------|--------|
| `trading_bot/slot_release.py` | Candidate selection + `attempt_slot_release_for_signal()` |
| `trading_bot/fee_math.py` | `technical_win_pct()` |
| `trading_bot/entry_guard_cap_count.py` | `stale_rotation` |
| `trading_bot/live_signal_filters.py` | Cap-block → attach `slot_release_position_id` |
| `trading_bot/execution.py` | `_maybe_execute_slot_release()` before entry |
| `tests/test_slot_release.py`, `test_slot_release_guards.py` | Unit + guard tests |
| Champion yaml `live_entry_guards.global.slot_release` | `enabled: false` |

---

## Iteration backlog (ordered)

1. ~~**Replay parity**~~ — Jul 7 matrix: `cap4_slot_release` opens recovery adds after release (2026-07-07 audit). Fixed: variant yaml → `LIVE_ENTRY_GUARDS` sync; seed trade `size`; close backfill.
2. ~~**Execution wire**~~ — `_maybe_execute_slot_release()` on harness + direct entry paths.
3. ~~**Observability**~~ — `exit_reason: slot_release`; `champion_slot_releases` metric (Grafana panel optional).
4. **Phase E ablation** — 60d + 180d: baseline vs `stale_rotation` vs `slot_release`.
5. **Paper soak** — 7d with `enabled: true` after ablation go.
6. **Champion enable** — flip yaml only after soak pass.

---

## Go / no-go

| Gate | Go | No-go |
|------|-----|-------|
| 180d ablation | PnL ≥ baseline; entries/week ↑ | Churn destroys net PnL |
| Jul 7 replay | Recovery entry opens after release | No cap relief |
| 7d paper soak | No watchdog / ledger regressions | Drift or mirror failures |

---

## Config (champion yaml)

```yaml
live_entry_guards:
  global:
    slot_release:
      enabled: false          # flip after Phase E + soak
      fee_multiplier: 2.0
      preserve_return_pct: 0.01
      min_age_hours: 6
      rotate_only_when_cap_blocked: true
```

---

## References

- `logs/paper_status/champion_soak.log` — 2026-07-07 cap blocks
- `scripts/replay_jul7_recovery_cap_matrix.py`
- `scripts/replay_bear_chop_guard_matrix.py` — Jul 7 window

*Last updated: 2026-07-07*