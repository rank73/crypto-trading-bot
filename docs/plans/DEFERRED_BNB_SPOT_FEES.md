# Deferred: BNB Spot Fee Discount

**Date:** 2026-07-07  
**Status:** **DEFERRED** — save for later inclusion at live transition; no implementation now  
**Venue:** Binance **SPOT only** (not futures)  
**Unrelated active track:** [SLOT_RELEASE.md](./SLOT_RELEASE.md) — iterate separately

---

## Purpose

Reduce spot trading fees via Binance “pay fees with BNB” (25% discount on regular tier). **Operational hygiene only** — not alpha, not a second strategy.

---

## Economics (2026-07-07 analysis)

| Item | Value |
|------|--------|
| Regular taker | 0.10% / leg → 0.20% round trip |
| With BNB discount | 0.075% / leg → 0.15% round trip |
| Savings per RT @ $275 notional | ~$0.14 |
| Savings @ ~27 RT/month | **~$3.7/month** |
| Recommended float | **$30–40** (~2 months fee burn) |

### BNB market notes

- BNB/USDT ~$583; **0.85 correlation with BTC**
- 180d: −35% from peak — float MTM risk can exceed annual savings if float is too large
- Liquidity ample for $30–40 top-ups

---

## Integration options (ranked)

1. **Static small float** — $30–40 BNB + “pay with BNB”. **Recommended at live.**
2. **Auto top-up on depletion** — Phase 3 if volume scales.
3. **Opportunistic dip-buy** — **Not recommended**
4. **Active BNB sleeve** — **Not recommended**
5. **USDT-only** — **Correct for paper now** (`fee_rate: 0.001`)

---

## Phased plan (when reactivated)

| Phase | Action |
|-------|--------|
| 0 | Confirm Binance “pay with BNB” toggle; log closes/month |
| 1 | Harness BNB-1: `fee_rate: 0.001` vs `0.00075` on 60d/180d |
| 2 | Live: fund $30–40 BNB only |
| 3 | Optional: auto top-up + `bnb_float` in status snapshot |

---

## Future config sketch (not wired)

```yaml
bnb_fee_integration:
  enabled: false
  pay_fees_with_bnb: true
  target_buffer_days: 45
  min_topup_usdt: 25
  max_float_pct_of_balance: 0.01
  auto_topup_enabled: false
  include_bnb_mtm_in_pnl: true
```

---

## Go / no-go

| Gate | Go | No-go |
|------|-----|-------|
| BNB-1 backtest | Net PnL ↑ ≥ 0.3% on 180d | &lt; 0.1% improvement |
| Cadence | ≥ 20 closes/month | &lt; 15 RT/month |
| Live fees | Statements show 0.075% taker | Still 0.10% |

---

## Explicit non-goals

- BNB/USDT on `watchlist`
- BNB trading strategy or dip-buy sleeve
- Coupling BNB float to slot release logic

---

## Reactivation

1. Approaching live keys.
2. Run BNB-1 harness experiment.
3. Phase 2 small float only if go criteria met.

*Last updated: 2026-07-07 — deferred for later inclusion.*