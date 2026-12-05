# ABL-UPSTREAM-20260704 — Decision Report

**Hypothesis:** Champion signal starvation is caused by overly strict upstream gates (LVR confidence 0.55, stochastic 28/72).

**Verdict:** **Partially rejected.** Execution filters are not the problem. Confidence threshold in champion yaml is **miswired and inactive**. Stochastic band widening shows modest PnL uplift without adding trades.

---

## Results Matrix (60d + 90d)

| Variant | Change | 60d Trades | 60d PnL | 90d Trades | 90d PnL | ΔPnL 60d | ΔPnL 90d |
|---------|--------|------------|---------|------------|---------|----------|----------|
| **baseline** | champion yaml as-is | 47 | **+$91.97** | 86 | −$16.21 | — | — |
| conf048 | `low_vol_ranging` 0.55→0.48 | 47 | +$91.97 | 86 | −$16.21 | $0 | $0 |
| stoch3070 | LVR bands 28/72→30/70 | 47 | **+$100.44** | 86 | −$16.16 | **+$8.47** | +$0.05 |
| combined | conf048 + stoch3070 | 47 | +$100.44 | 86 | −$16.16 | +$8.47 | +$0.05 |
| low_ranging_048 | wired `low_ranging: 0.48` | 47 | +$91.97 | — | — | $0 | — |
| low_ranging_055 | wired `low_ranging: 0.55` (intended) | 47 | +$91.97 | — | — | $0 | — |

**Key observation:** Zero variants changed trade count on either window. Only stochastic widening moved PnL (+9.2% on 60d).

---

## Critical Config Wiring Bug

Champion yaml sets:
```yaml
signal_filtering:
  confidence_thresholds:
    low_vol_ranging: 0.55
```

But `trading_bot/config.py` loads `REGIME_CONFIDENCE_LOW_VOL_RANGING` from key **`low_ranging`**, not `low_vol_ranging`:

```python
self.REGIME_CONFIDENCE_LOW_VOL_RANGING = yaml_config.get('signal_filtering', {})
    .get('confidence_thresholds', {}).get('low_ranging', 0.35)  # default 0.35
```

**Live + harness effective value today: 0.35, not 0.55.**

The ablation that changed `low_vol_ranging: 0.48` had no effect because the loaded constant stayed at 0.35. Even explicitly setting `low_ranging: 0.55` produced identical 47 trades — the harness confidence filter does not bind on this window (regime key mismatch in `filter_signals` when regime is a dict object).

---

## Reconciliation With Soak Diagnostics

| Soak finding | Ablation confirms |
|--------------|-------------------|
| Champion 0% execution rejection | Yes — downstream filters are open |
| 60:1 poll-to-signal ratio | Yes — starvation is **signal generation**, not post-signal filtering |
| `low_vol_ranging` 93% WR soak | Harness 60d: 29 LVR trades, 44.8% WR, +$109 — regime still dominant |
| Sacred 99.8% rejection | Different arm/config — not applicable to champion |

---

## Regime Breakdown (60d baseline)

| Regime | Trades | PnL | WR |
|--------|--------|-----|-----|
| low_vol_ranging | 29 | +$109.58 | 44.8% |
| bear_trend | 13 | −$22.06 | 30.8% |
| high_vol_chaos | 5 | +$4.45 | 40.0% |

**Do not globally loosen filters** — bear_trend is already negative in harness.

---

## Recommendation

### Adopt now (low risk)
1. **Apply stoch3070** — LVR stochastic bands `28/72 → 30/70` in `regime_adaptive_params.low_vol_ranging.stochastic`
   - +$8.47 / 60d (+9.2%) with **same trade count**
   - Improves avg LVR PnL/trade ($3.78 → $4.47)

### Fix before next soak (required)
2. **Wire confidence correctly** — add to champion yaml:
   ```yaml
   signal_filtering:
     confidence_thresholds:
       low_ranging: 0.55      # what Config.py actually reads
       low_vol_ranging: 0.55  # keep for documentation parity
   ```
   Or patch `config.py` to also read `low_vol_ranging`.

3. **Add `low_vol_ranging` to `initialize_regime_configs()`** in `execution_helpers.py` so harness matches canonical regime names.

### Do NOT do (evidence against)
- Loosen SMC filters (already off)
- Loosen execution/stack guards (prevent sacred-style duplicate-side failure)
- Lower confidence without fixing wiring (no measured effect)
- Copy sacred volume approach (99.8% rejection)

### For PnL uplift beyond +9%
Trade count is stuck at 47/60d across all variants. Further uplift requires **signal generation** changes:
- Wider stochastic territory (test 32/68 ablation)
- Second watchlist symbol (ETH) with same guards
- Regime selector audit — are profitable `medium_ranging` signals being excluded upstream?

### 90d caution
All variants negative on 90d (~−$16). 60d improvement does not generalize to longer window yet. **Do not promote stoch3070 to production without 90d re-validation on a fixed-confidence config.**

---

## Proposed Champion Config Patch

```yaml
# regime_adaptive_params.low_vol_ranging.stochastic
overbought_level: 70   # was 72 (stoch3070 winner)
oversold_level: 30     # was 28

# signal_filtering.confidence_thresholds
low_ranging: 0.50      # intentionally active; between dead 0.55 yaml and default 0.35
low_vol_ranging: 0.50  # mirror for clarity
```

Then re-soak 48h and target: ≥2 trades/day, 0% rejection, poll-to-unique ratio < 20:1.

---

**Decision:** **ITERATE** — adopt stoch3070 bands; fix confidence wiring; re-run 90d after config fix before live promotion.