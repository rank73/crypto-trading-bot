# Soak readiness — 2026-07-08

## Harness A/B (60d · 15m)

| Book | n | net | pct≥0.40% | ext p50 | 1m overlay | Verdict |
|------|---|-----|-----------|---------|------------|---------|
| **capacity_v2** | 98 | **+$125.57** | 40.8% | 8.23% | off | **SOAK-READY** |
| climb soft005 | 810 | −$153 | 18.4% | 1.10% | ~85% | reject |
| climb soft006 | 738 | −$110 | 21.3% | 1.31% | ~84% | reject |

14d climb_wide matrix: only soft006 briefly green (+$8); **fails 60d**.

## CODE-2
Paper open-leg protect_climb wired (poll + WS). Unit tests pass.
Does not change capacity_v2 (protect_climb disabled).

## Recommendation
- **Soak only capacity_v2** (open-trade release, no trail/protect_climb).
- Do **not** soak any climb cell until a 60d fee+ cell exists.
- CODE-2 is infrastructure ready for future climb research; keep off by default.
