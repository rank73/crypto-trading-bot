# Champion Soak — End-to-End Diagnostic Report

**Date:** 2026-07-09  
**Arm:** `champion_bc72h_progress_dynamic`  
**Config:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Process:** PID 3392226 (restarted after `:4` purge)  
**Method:** Parallel sub-agent analysis + `audit_soak_integrity.py` + funnel report

---

## Executive Verdict

| Dimension | Grade | Summary |
|-----------|-------|---------|
| **Process health** | A | Running, equity drift $0, ledger mirrors status |
| **Accounting / ledger** | C | PnL reconciles; session counters wrong; duplicate closes |
| **Exit path fidelity** | F | 72% trailing (incident); **0 SL/TP/max_hold** closes |
| **Economic validation** | D | Realized −$0.10; not reproducing H1 +$316 path |
| **Monitoring / ops** | C | False equity HALTs (historical); gauge-as-counter bugs |
| **Config/code alignment** | B− | Trailing off now; restore path gaps remain |

**Bottom line:** Champion soak is **operationally healthy** but **not yet validating** the champion economic hypothesis on closed trades. The Jul 7–8 trailing incident dominates realized PnL. Open-book MTM (+$17) is carry from BTC rally, not closed-loop proof. Post-fix behavior (trailing off, slot releases) looks correct.

---

## 1. What's Working (PASS)

- **Equity identity:** `total_balance` = `expected_equity`, `equity_drift_usd = 0`
- **Ledger PnL:** Σ closed trades = `realized_pnl` (−$0.1018)
- **Open mirror:** 4 ledger opens = 4 status opens (`:14`, `:15`, `:17`, `:18`)
- **Harness path:** `enable_execution_helpers_parity: true`, drift $0
- **Kill switch:** OFF, drawdown 0.03%
- **Trailing post-fix:** No trailing exits since Jul 8 09:35 UTC
- **Slot release (Jul 9):** 2 fee-positive rotations (+$1.78 net)
- **D2 time gate:** Cumulative soak >168h (per `d2_segments.json`)
- **Replay contamination:** 0 rows in audit
- **`:4` purge:** Legacy leg removed; cap slot freed

---

## 2. Critical / High Issues (P0–P1)

### P0 (resolved incident — do not regress)

| ID | Issue | Evidence |
|----|-------|----------|
| **E-P0** | Jul 7–8 trailing activation bug (decimal-as-percent + trail on restored legs) | 13 `trailing_stop` closes, −$4.65 net; fixed in yaml + resolver |

### P1 (open — fix before parallel soaks / promotion)

| ID | Issue | Impact | Fix |
|----|-------|--------|-----|
| **L-P1** | `session_closed_trades` reset to 0 on restore without recompute | Status/ledger/ops disagree (0 vs 2 vs 18) | Recompute from jsonl `closed_at >= session_started_at` |
| **L-P1** | Duplicate closes per position_id (`:3`×3, `:4`×4) | Inflated trade count, ghost restore | Block re-open of recently closed IDs; backfill SL/TP on restore |
| **E-P1** | `trailing_params_from_trade()` defaults `enabled=True` when missing | Restored legs can trail if config re-enabled | Merge global `TRAILING_STOP_ENABLED` into fallback |
| **O-P1** | Harness equity HALT when `unrealized_pnl=0` + open positions | **1,063** false HALT events in `soak_events.jsonl` | Fix expected_equity to include deployed notional / M2M |
| **O-P1** | `champion_trades_closed_total` exported as **gauge** not counter | Trailing dominance alert flaky | Export counters or session deltas |

---

## 3. Medium Issues (P2)

| ID | Issue |
|----|-------|
| **L-P2** | Audit `stale_entry_timestamps` FAIL (4 restart-burst rows) |
| **L-P2** | `exits_triggered (15) < closed_trades (18)` in ops counters |
| **E-P2** | Trade dict / ledger missing SL/TP despite position levels |
| **E-P2** | No SL/TP/trailing_params backfill on ledger restore |
| **O-P2** | `rejection_rate_pct` can exceed 100% (rejections per unique signal) |
| **O-P2** | `poll_to_unique_ratio` 294× is metric artifact, not bug |
| **O-P2** | `soak_funnel_report.py` hardcodes `paper_rich/champion/` not arm dir |
| **O-P2** | Watchdog archives sacred status on champion HALTs |
| **O-P2** | Grafana equity threshold ($25) ≠ watchdog ($5) |

---

## 4. Low / Informational (P3)

- `soak_metrics._PRIMARY_BAR_MINUTES = 15` hardcoded (blocks 1m experiment)
- `resolve_soak_arm()` collapses custom arms → `champion` ledger prefix
- Audit script miscounts dedup keys (JSON vs JSONL loader)
- 22% of closed rows have null/unknown metadata
- Concentration advisories: one-way long book, single regime (`bear_trend`)

---

## 5. Trade & PnL Analysis

### Exit mix (18 closes)

| Reason | n | Net PnL |
|--------|---|---------|
| trailing_stop | 13 | −$4.65 |
| stale_restored_purge | 3 | +$3.16 |
| slot_release | 2 | +$1.78 |
| stop_loss / TP / max_hold | **0** | — |

### vs H1 harness (171 trades, +$316)

| Metric | H1 | Soak |
|--------|-----|------|
| SL exits | 51% | **0%** |
| TP exits | 30% | **0%** |
| max_hold | 19% | **0%** |
| trailing | 0% | 72% (incident) |
| Dominant regime | low_vol_ranging | bear_trend |

### Open stack (4 legs, +$17.43 uPnL)

All `bear_trend` BTC longs, 2%+ in the money, SL ~5% away, TP 4–10% above.

---

## 6. Signal Funnel (not a trading bug)

- **420% rejection rate** = `rejections_total / signals_unique_15m` — rejections count filter attempts, denominator is deduped 15m bars → **>100% expected**
- **294× poll_to_unique** = engine polls every 10s; signals dedupe to 15m bars → ratio naturally high
- **Cap blocks active:** 5/5 stack until `:4` purge; now 4/5 with one slot free
- **Shorts disabled:** 16 `short_trading_disabled` rejections (config)

---

## 7. Promotion Gates (recommended before verdict)

1. ≥1 **SL or TP** close under trailing-off config
2. Trailing <10% of exits in any rolling 24h window
3. No new `unknown` / null `entry_timestamp` ledger rows
4. Session counters match ledger on restart
5. Regime diversity — at least one non-bear_trend closed round-trip
6. Document/explain historical equity-drift HALTs

---

## 8. Fix Priority DAG

```
P0 (done)     trailing off in yaml
    ↓
P1 ledger     session counter recompute on restore
P1 ledger     restore backfill SL/TP + trailing_params
P1 ops        harness expected_equity fix (false HALTs)
P1 metrics    Prometheus counters not gauges
    ↓
P2 tooling    soak_funnel_report arm-aware paths
P2 audit      stale_entry_timestamps exempt for purge
P2 code       trailing_params_from_trade respects global off
```

---

## 9. Artifacts & Commands

```bash
# Integrity audit
python3 scripts/audit_soak_integrity.py --arm champion

# Funnel vs H1
python3 scripts/soak_funnel_report.py --arm champion

# D2 segments refresh
python3 scripts/paper_soak_segments.py

# Manual leg close (ops)
python3 scripts/close_champion_leg.py --position-id 'BTC/USDT:N' --dry-run
```

**Key paths:**
- `logs/paper_status/champion_status.json`
- `logs/paper_status/ledger/champion_closed_trades.jsonl`
- `logs/paper_status/watchdog_state.json`
- `monitoring/grafana/provisioning/alerting/rules.yml`

---

*Generated by Grok Build multi-agent diagnostic session.*