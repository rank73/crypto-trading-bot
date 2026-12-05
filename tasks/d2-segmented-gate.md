# D2 Segmented Gate — Tracker (git-tracked)

**Tally**: `logs/paper_status/d2_segments.json` (local, gitignored)  
**Plan**: `tasks/PAPER_SOAK_REALISM_PLAN.md` §D.4–D.5  
**Prerequisite**: D1 CONDITIONAL PASS (`tasks/d1-segmented-gate.md`)

## Gate mode

D2 passes on **≥168h (7d) cumulative** across sessions — not one uninterrupted run.

## D2 — IN PROGRESS (2026-06-25)

| Metric | Target | Status |
|--------|-------:|--------|
| Cumulative runtime | ≥168h | **44.0h** (~124h remaining) |
| Champion trade rate | 0.3×–3× H1 (~0.9/day) | **6.55/day** (12 closes) — above band; burst post-restart |
| Connector / ERROR storms | None unexplained | Watchdog |
| Sacred independence | Separate status, no bleed | PASS |
| Daily report | `paper_soak_daily.py` | Run `scripts/paper_soak_daily_cron.sh` |

**H1 implied rate**: 139 trades / 157 days ≈ **0.9 trades/day** → 7d band ≈ **2–19 closes**.

## Commands

```bash
# Refresh tallies + today's report
bash scripts/paper_soak_daily_cron.sh

# Watchdog (no sacred rejection spam)
python3 scripts/paper_soak_watchdog.py --expect-running --max-age-seconds 180
```

## D2.2 harness spot-check (2026-06-24)

| Path | Trades | PnL | Status |
|------|-------:|----:|--------|
| Harness | 171 | +$316.40 | PASS |
| Paper engine | 171 | +$316.40 | PASS |

## Notes

- **Launcher**: `bash scripts/launch_d1_soak.sh` only — agent background shells die at 10h `max_runtime`.
- **Persistence** (2026-06-25): `trading_bot/soak_persistence.py` — ledger JSONL + archive on halt/restart. D2 trade stats prefer ledger over live status.
- Prior 10h-kill session (63 closes / +$1,064) was bookkeeping anomaly (dual exit path); reconcile from `champion_soak.log` (~33 exits / +$79).
- **2026-06-25 fix**: harness path + `_fetch_market_data` double-close — fixed; ledger reset before restart.
- **2026-06-25 fix**: HMM label mismatch — `LiveRegimeService` wired in `strategy_manager` when `enable_live_hmm_regime: true` (champion yaml already has flag); soak jsonl/ledger now use canonical 4-state labels (`low_vol_ranging`, etc.) aligned with H1 harness.
- ABL-004 restart (2026-06-24): champion trade counters reset; D2 rate uses post-restart closes.
- `enable_rich_observability: true` on champion (2026-06-24) — jsonl for `/analyze-export`.
- Living summary: `tasks/paper-soak-summary.md`
- JSONL health: `scripts/analyze_soak_jsonl.py` (ABL-004 proxy PASS post-restart)

## Next (Gate D)

- [ ] D2 cumulative ≥168h + D.4 criteria (~ETA 2026-06-30 if uptime holds)
- [x] `logs/simplification/paper_soak_summary.md` (Day 6 pre-flight)
- [x] Daily cron installed (`scripts/install_soak_crontab.sh`)
- [ ] User sign-off before Phase E keys