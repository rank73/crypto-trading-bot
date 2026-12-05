# Upstream Ablation Matrix — Champion Signal Gates

**Experiment:** ABL-UPSTREAM-20260704
**Baseline:** `paper_stoch_minimal_v1_testnet.yaml`
**Variants:** conf048 (LVR conf 0.48) | stoch3070 (bands 30/70) | combined

## Cross-Window Summary

| Variant | Days | Trades | WR% | Total PnL | SL% | LVR trades | LVR PnL | MR trades | MR PnL |
|---------|------|--------|-----|-----------|-----|------------|---------|-----------|--------|
| baseline | 60 | 47 | None | 91.9652 | 48.9 | 29 | 109.58 | 0 | 0 |
| baseline | 90 | 86 | None | -16.214699999999993 | 52.3 | 50 | 16.12 | 0 | 0 |
| combined | 60 | 47 | None | 100.43719999999999 | 48.9 | 28 | 125.26 | 0 | 0 |
| combined | 90 | 86 | None | -16.1611 | 52.3 | 50 | 16.2 | 0 | 0 |
| conf048 | 60 | 47 | None | 91.9652 | 48.9 | 29 | 109.58 | 0 | 0 |
| conf048 | 90 | 86 | None | -16.214699999999993 | 52.3 | 50 | 16.12 | 0 | 0 |
| stoch3070 | 60 | 47 | None | 100.43719999999999 | 48.9 | 28 | 125.26 | 0 | 0 |
| stoch3070 | 90 | 86 | None | -16.1611 | 52.3 | 50 | 16.2 | 0 | 0 |

## Delta vs Baseline (same window)

### conf048
- **60d:** Δtrades=+0, ΔPnL=$+0.00
- **90d:** Δtrades=+0, ΔPnL=$+0.00

### stoch3070
- **60d:** Δtrades=+0, ΔPnL=$+8.47
- **90d:** Δtrades=+0, ΔPnL=$+0.05

### combined
- **60d:** Δtrades=+0, ΔPnL=$+8.47
- **90d:** Δtrades=+0, ΔPnL=$+0.05

## Decision Gate

