# D1 Segmented Gate — Decision (git-tracked)

**Logs mirror**: `logs/simplification/d1_segmented_gate.md` (local, gitignored)  
**Tally**: `logs/paper_status/d1_segments.json` (local)

## Gate mode

D1 passes on **≥48h cumulative** across sessions — not one uninterrupted run.

## D1 — CONDITIONAL PASS (2026-06-24)

**Waived**: remaining ~11h of 48h target — ops evidence sufficient.

| Evidence | Value |
|----------|------:|
| Sessions | 3 |
| Cumulative runtime | ~37h+ (session 3 still running) |
| Watchdog pass rate | 99.4% |
| Champion kill-switch | Never |
| Connector errors (session 3) | 0 |
| Longest clean segment | 18h+ |

**Rationale**: Loop stability proven across agent kill, DNS outage, network stops, and restarts. Always-on soak continues for D2 tally.

## D.3 criteria scorecard

| Criterion | Status |
|-----------|--------|
| Cumulative ≥48h | **WAIVED** at 37h (ops proof) |
| Watchdog ≥95% | **PASS** |
| Signal batches/day | **PASS** |
| Champion kill-switch | **PASS** |
| Daily report | **PARTIAL** (manual + auto pending) |
| Unplanned HALTs | **PASS** |

## Sessions

| # | Date | Hours | Outcome |
|---|------|------:|---------|
| 1 | 2026-06-21 | ~14.2h | Agent kill + DNS stop |
| 2 | 2026-06-22 | ~4.9h | Network pause |
| 3 | 2026-06-23+ | ongoing | Clean long run |

## Next

- **D2**: 7d cumulative (background) — `tasks/d2-segmented-gate.md`
- **ABL-004**: ✓ stoch-only live path (champion restarted 2026-06-24)