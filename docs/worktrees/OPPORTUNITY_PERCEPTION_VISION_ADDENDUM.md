# RTHI Vision Addendum — Window-Agnostic Probabilistic Understanding

**Parent:** [OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md](./OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md)  
**Date:** 2026-07-05  
**Status:** Design intent — extends RTHI from witness layer to universal market understanding engine

---

## 1. Goal (User Intent, Formalised)

> Given **any** OHLCV window (historical replay, live, or hypothetical), the system should:
> 1. Apply the same rule-sets and strategy logic the bot uses in production
> 2. Fuse **all current datapoints** with **historical analogs** in an understanding layer
> 3. Output **probabilistic foresight** — not a single "direction call," but calibrated beliefs about near-term flow
> 4. Use **1m granularity inside 15m candles** so every regime and strategy has intra-bar context before the 15m close

This is the north star above witness + Track B: a **Market Understanding Engine (MUE)** that makes the bot legible on arbitrary windows and gives every decision sleeve a shared probabilistic situational picture.

---

## 2. What We Have Today (Rules-Only, Window-Fragile)

```
OHLCV window → strategies (fixed rules) → aggregate → guards → trade | nothing
```

| Property | Today |
|----------|-------|
| Window | Live tail + cached history only; offline replay via harness (separate path) |
| Rules | Stoch crossover + OS/OB territory, RSI, regime selector, micro gate |
| Understanding | Implicit in rule thresholds; no explicit probability model |
| 1m role | Veto/resize at 15m close; no foresight feed to strategies |
| Output | Binary: signal or silence |
| Historical reference | Post-hoc enrichment (`reference_utils`); not at decision time |

**Gap:** Supply Jul-05 21:00–22:45 OHLCV to the *same* understanding stack the live bot should use — today you get rule output but no probability surface, no analog bundle, no intra-bar path inference.

---

## 3. Target: Universal Window Processor

A single entry point for live **and** offline:

```python
# Conceptual API (PR-11+ in worktree)
from trading_bot.rthi.market_understanding import MarketUnderstandingEngine

engine = MarketUnderstandingEngine(config)
result = engine.analyse(
    ohlcv_15m=df_15m,
    ohlcv_1m=df_1m,          # optional; improves intra-bar inference
    as_of=timestamp,           # "pretend we are here"
    symbol="BTC/USDT",
)

# result is window-agnostic — same shape for live poll or CSV replay
```

### `UnderstandingResult` (canonical output)

| Field | Meaning |
|-------|---------|
| `as_of` | Decision timestamp (bar close or intra-bar instant) |
| `feature_vector` | Normalised state at `as_of` (M2 input) |
| `rule_outcomes` | Per-strategy: would fire? confidence? why/why not? |
| `witness_events` | M1 opportunity events |
| `analog_bundle` | Top-k historical neighbors + their outcomes (M2) |
| `bucket_prior` | Empirical WR/n/PnL for discrete bucket (M3) |
| `regime_posterior` | P(regime_i \| state) — HMM + local overlay (M5) |
| `path_forecast` | Probabilistic near-term flow (see §4) |
| `sleeve_recommendations` | Per alpha sleeve: edge estimate, size multiplier |
| `audit` | Methods used, data freshness, match quality |

**Key property:** Identical `UnderstandingResult` whether data came from WebSocket, Binance CSV, or backtest parquet. Rules and understanding are **window-invariant**.

---

## 4. Probabilistic Foresight — What It Actually Means

"Predict the flow" in production trading means **conditional distributions**, not certainty.

### 4.1 Path forecast (1m inside 15m)

At any instant *t* inside the forming 15m bar, estimate:

| Output | Definition | Method |
|--------|------------|--------|
| `p_close_above_open` | P(15m close > bar open \| 1m path so far, analogs) | Analog outcome distribution |
| `p_hit_high_before_low` | P(bar high set before bar low \| current path) | 1m path models on historical analog bars |
| `expected_mfe_bps` | E[max favourable excursion before bar close] | Mean from analog set |
| `expected_mae_bps` | E[max adverse excursion before bar close] | Mean from analog set |
| `p_regime_flip_1h` | P(HMM label changes within 4 bars) | Transition matrix + local overlay |

These are **nowcasts** (next minutes to next bar close), not multi-day predictions.

### 4.2 Directional beliefs (15m horizon)

| Output | Definition |
|--------|------------|
| `p_up_15m` | P(next 15m return > 0 \| state) |
| `p_up_1h` | P(4-bar cumulative return > 0 \| state) |
| `edge_long`, `edge_short` | E[return \| side, state] − costs |

Calibrated from:
1. **Analog empirical** — fraction of neighbors that went up (M2)
2. **Bucket tables** — WR and mean PnL for long/short in bucket (M3)
3. **Meta-label** — P(profitable \| entry now, side) (M4)

### 4.3 Strategy-level foresight

Each strategy receives the shared `UnderstandingResult` and exposes:

```
stoch: would_fire=False, block_reason="recovery_cross_outside_os"
       if_relaxed_gate: would_fire=True, analog_wr=0.58, edge_long=+0.12%
rsi:   would_fire=False, p_cross_os_15m=0.31 (approaching)
```

So strategies don't just fire/don't fire — they report **what would happen** and **historical success rate of that setup**.

---

## 5. Multi-Resolution Architecture (1m × 15m)

```
┌─────────────────────────────────────────────────────────────┐
│ 15m context layer                                           │
│   Regime (HMM), stoch/RSI on closed bars, selector weights  │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│ 1m path layer (forming bar)                                 │
│   Bar progress 0–100%, flush depth, bounce recovery,        │
│   volume acceleration, micro momentum, spread               │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│ Historical analog layer (M2 + M3)                           │
│   "What happened in the 50 most similar complete states?"   │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│ Path forecast head                                          │
│   p_up, expected_mfe/mae, p_hit_high_first, regime_flip     │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│ Decision sleeves (Track A rules, Track B opportunistic, flat) │
└─────────────────────────────────────────────────────────────┘
```

**Foresight cadence:**
- **Every 60s** (live poll): full `UnderstandingResult` at current 1m tick
- **Every 1m bar**: update path forecast inside forming 15m
- **Every 15m close**: reset bar-path state; evaluate Track A rules on closed bar

This gives regimes and strategies a **shared probability surface** that updates intra-bar, not only at close.

---

## 6. Window-Agnostic Operation Modes

| Mode | Input | Use |
|------|-------|-----|
| `live` | WS + REST tail | Champion + RTHI soak |
| `replay` | OHLCV CSV/parquet + `as_of` range | Jul-05 post-mortem, ablation |
| `counterfactual` | Window + "what if relaxed gate" | M7 daily missed-move |
| `batch_scan` | Months of 15m data | Opportunity frequency study |
| `harness_parity` | Same window fed to backtester + MUE | Live vs replay divergence |

**Invariant:** `analyse()` code path is identical across modes. Only the data adapter changes.

---

## 7. Mapping to RTHI PR Plan (Extensions)

| New PR | Title | Delivers |
|--------|-------|----------|
| PR-11 | `MarketUnderstandingEngine` facade | Unified `analyse()` API |
| PR-12 | `path_forecast` module | 1m-in-15m nowcasts from analog paths |
| PR-13 | `rule_shadow` — per-strategy would-fire + block_reason | Strategy foresight without firing |
| PR-14 | Window replay CLI: `rthi_analyse_window.py --csv --as-of` | User's "any OHLCV supplied" goal |
| PR-15 | Live↔replay parity monitor | Divergence alerts |

PR-1–10 remain valid. PR-11–15 build the probabilistic layer on top.

---

## 8. Honest Limits

| Expectation | Reality |
|-------------|---------|
| "Know market direction" | Calibrated **probabilities** and **expected paths**, not certainty |
| "Predict any future" | Horizon capped: intra-bar → 1–4 bars (15m–1h). Beyond that, edge decays |
| "One model for all regimes" | Regime-conditional analogs + buckets; pooled model misleads in chop vs trend |
| "Replace rules" | Rules become **generators**; understanding layer scores and sizes proposals |
| "100% capture" | Higher capture ↔ more trades ↔ SL risk; Track B stays size-capped until proven |

The value is **legibility + calibrated bets**, not omniscience.

---

## 9. Success Criteria (Vision-Level)

1. **Window test:** Supply Jul-05 21:00–23:00 OHLCV → `rthi_analyse_window` returns witness events, analog_wr, path_forecast, and per-strategy `would_fire` / `block_reason` matching manual analysis.

2. **Live parity:** Same `as_of` on live tail vs replay CSV → `UnderstandingResult` feature delta < ε.

3. **Calibration:** On holdout 60d, `p_up_15m` bins show monotonic realised returns (reliability diagram).

4. **Foresight utility:** Track B entries where `edge_long > threshold` AND `analog_n ≥ 30` outperform entries below threshold by ≥10pp WR.

---

## 10. One-Sentence Summary

**The bot stops being a rule box that sometimes fires and becomes a window-agnostic understanding engine that scores every moment against history and emits probabilities — with 1m path detail inside each 15m candle — so any regime or strategy can act with foresight instead of hindsight.**

---

*Addendum v1.0 — aligns with user intent 2026-07-05. Implement after PR-6 (replay CLI) in worktree.*