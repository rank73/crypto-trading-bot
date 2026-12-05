# RUN-1 Matrix Decision — 2026-07-08

## KPI table (60d · 15m)

| Cell | n | net | fees | pct≥0.20% | pct≥0.40% | ext p50 | giveback | fee_drag | mean hold |
|------|---|-----|------|-----------|-----------|---------|----------|----------|-----------|
| **baseline champion** | 51 | **+$206.68** | 17.63 | 45.1 | 45.1 | **8.31%** | 4.43 | **0.08** | 203h |
| **capacity_v2** | 98 | **+$125.57** | 22.39 | 40.8 | 40.8 | **8.23%** | 4.68 | **0.16** | 209h |
| climb_wide | 612 | +$62.38 | 74.58 | 52.0 | 42.0 | 1.19% | 1.21 | 1.14 | 33h |
| climb_tight | 741 | −$14.03 | 87.56 | 77.2 | 56.1 | 0.84% | 0.79 | n/a (gross&lt;0) | 24h |
| tp060 hard TP | 1137 | −$108.31 | 127.24 | 43.4 | 39.2 | 0.60% | 0.67 | n/a | 5h |

## Ranking (fee-adj net, micro thesis)

1. **capacity_v2** — clear Phase B win (stack OK, hold fixed, still strongly fee+; extension intact).  
2. climb_wide — fee+ but fee_drag &gt;1; trail clips extension.  
3. climb_tight — high ≥0.40% rate but **net red**; over-trading trail noise on 15m.  
4. tp060 — hard clip fails (churn + SL).

## CODE next (recommended)

| ID | Priority | Rationale |
|----|----------|-----------|
| **CODE-3** | **P0** | 15m trail proxy destroys extension; need 1m marks for protect/climb |
| **CODE-1** | **P0** | Config surface for protect_climb |
| **CODE-4** | **P1** | `protect_1m` / trail observability |
| **CODE-2** | **P1** | Paper open-leg path after harness 1m works |
| CODE-5 | hold | partial hybrid |

Base production research config until overlay: **capacity_v2**.
