# Architectural Analysis: Ideal Regime-Aware Trading System

**Date:** 2026-05-12  
**Author:** OpenClaude  
**Context:** Comprehensive analysis of regime detection architecture for crypto trading bot

---

## Current Problems Identified

### 1. Timeframe Mismatch (4h → 15m)
- HMM trained on **4h data** but you trade on **15m**
- A 4h regime persists for **16 consecutive 15m candles**
- **Problem:** You miss intra-regime transitions (e.g., regime shifts from calm → volatile within a single 4h window)
- **Result:** 15m trading decisions are based on stale regime signals

### 2. Insufficient Regime Taxonomy (4 states)
Your current HMM has only **4 regimes** mapped as:
- Regime 0: Bear chop (28.62%)
- Regime 1: Dominant bear market (53.83%) ← **This is the problem**
- Regime 2: Volatile chop (5.44%)
- Regime 3: Calm mean-reversion (12.11%)

**Missing critical regimes:**
- **Bull trend** (no explicit detection)
- **Bear trend** (lumped into "dominant bear market")
- **Breakout/high-vol chaos** (5.44% regime is too vague)
- **Low-vol compression** (pre-breakout signal)

### 3. Strategy-Regime Misalignment
Your `regime_adaptive_params` in config.yaml defines **9 regime keys** (low_ranging, high_ranging, strong_trend, mean_reverting, etc.) but HMM only outputs **4 labels**. The mapping is:
```python
# From vectorized_runner.py
if hmm_regime_label in (0, 1):  # Both mapped to same regime
    regime_name = 'low_ranging'  # WRONG! Regime 1 is 53% "dominant bear"
elif hmm_regime_label == 2:
    regime_name = 'high_ranging'
elif hmm_regime_label == 3:
    regime_name = 'mean_reverting'
```

**This is the core bug:** Bear market (Regime 1) is being treated as "low_ranging" when it's actually a **trending downtrend**.

---

## Ideal Architecture: Multi-Timeframe Hybrid Regime Detection

### Solution 1: **Ensemble Regime Detection** (Recommended)

```
┌─────────────────────────────────────────────────────────────┐
│                    REAL-TIME REGIME DETECTION               │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  HMM (4h)    │  │  Rule-based  │  │  ML Classifier│      │
│  │  Slow regime │  │  15m signals │  │  5m micro-    │      │
│  │  detection   │  │  (vol/trend) │  │  regimes      │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
│         │                 │                 |               │
│         └────────┬────────┴────────┬────────┘               │
│                  ▼                 ▼                        │
│         ┌─────────────────────────────────────┐             │
│         │        WEIGHTED ENSEMBLE            │             │
│         │  HMM(40%) + 15m(35%) + 5m(25%)      │             │
│         └─────────────────────────────────────┘             │
│                        │                                    │
│                        ▼                                    │
│         ┌─────────────────────────────────────┐             │
│         │   FINAL REGIME (9-category)         │             │
│         │  - bull_strong_trend                │             │
│         │  - bull_weak_trend                  │             │
│         │  - bear_strong_trend                │             │
│         │  - bear_weak_trend                  │             │
│         │  - high_vol_chaos                   │             │
│         │  - low_vol_compression              │             │
│         │  - ranging_high_vol                 │             │
│         │  - ranging_low_vol                  │             │
│         │  - breakout_phase                   │             │
│         └─────────────────────────────────────┘             │
└─────────────────────────────────────────────────────────────┘
```

### Solution 2: **Hierarchical Regime Detection**

```python
# Level 1: Macro regime (HMM 4h) - changes every 4h
macro_regime = hmm_predict()  # 0=bear, 1=bull, 2=chop, 3=transition

# Level 2: Micro regime (15m indicators) - changes every 15m
micro_regime = {
    'vol_state': detect_volatility(15m_data),  # low/medium/high
    'trend_state': detect_trend_strength(15m_data),  # ranging/weak_trend/strong_trend
    'phase': detect_market_phase(15m_data)  # accumulation/distribution/breakout
}

# Level 3: Combine into final regime
final_regime = f"{micro_regime['vol_state']}_{micro_regime['trend_state']}"
# e.g., "high_strong_trend", "low_ranging", "medium_weak_trend"
```

### Solution 3: **Regime Confidence Scoring**

Instead of hard regime labels, use **probabilistic regime detection**:

```python
regime_probs = {
    'bull_trend': 0.15,
    'bear_trend': 0.60,  # 60% confidence we're in bear market
    'ranging': 0.20,
    'breakout': 0.05
}

# Use regime probs to weight strategy signals
strategy_weights = {
    'trend_following': regime_probs['bear_trend'] * 0.3 + regime_probs['bull_trend'] * 0.7,
    'mean_reversion': regime_probs['ranging'] * 1.5,
    'breakout': regime_probs['breakout'] * 2.0
}
```

---

## Recommended Implementation Path

### Phase 1: Fix Current Mapping (Immediate)
```python
# In vectorized_runner.py, fix the regime mapping
def get_regime_from_hmm_label(label):
    """Map HMM labels to semantic regimes"""
    mapping = {
        0: 'bear_chop',       # Bear chop (28.62%)
        1: 'bear_trend',      # Bear market (53.83%) ← FIX THIS
        2: 'high_vol_chaos',  # Volatile chop (5.44%)
        3: 'low_vol_ranging', # Calm mean-reversion (12.11%)
    }
    return mapping.get(label, 'bear_trend')  # default to bear
```

### Phase 2: Add Multi-Timeframe HMM (Short-term)
```python
# Train separate HMMs on different timeframes
hmm_4h = HMMRegimeDetector()  # Macro regime (slow)
hmm_1h = HMMRegimeDetector()  # Medium regime (faster)
hmm_15m = RuleBasedRegimeDetector()  # Micro regime (instant)

# Ensemble prediction
def get_ensemble_regime():
    macro = hmm_4h.predict()  # 40% weight
    medium = hmm_1h.predict()  # 30% weight
    micro = rule_based_15m()  # 30% weight
    
    # Weighted voting
    regimes = [macro, medium, micro]
    weights = [0.4, 0.3, 0.3]
    
    from collections import Counter
    weighted_votes = sum(
        [regime for _ in range(int(weight * 10))] 
        for regime, weight in zip(regimes, weights)
    )
    return Counter(weighted_votes).most_common(1)[0][0]
```

### Phase 3: Full 9-Regime Taxonomy (Long-term)
```python
REGIME_TAXONOMY = {
    # Bull regimes
    'bull_strong_trend': {'vol': 'low', 'trend': 'strong', 'direction': 'up'},
    'bull_weak_trend': {'vol': 'medium', 'trend': 'weak', 'direction': 'up'},
    'bull_accumulation': {'vol': 'low', 'trend': 'ranging', 'direction': 'neutral'},
    
    # Bear regimes
    'bear_strong_trend': {'vol': 'low', 'trend': 'strong', 'direction': 'down'},
    'bear_weak_trend': {'vol': 'medium', 'trend': 'weak', 'direction': 'down'},
    'bear_distribution': {'vol': 'low', 'trend': 'ranging', 'direction': 'down'},
    
    # Chaos/transition
    'high_vol_chaos': {'vol': 'high', 'trend': 'ranging', 'direction': 'neutral'},
    'low_vol_compression': {'vol': 'low', 'trend': 'ranging', 'direction': 'neutral'},
}
```

---

## Summary: What You Need to Fix

| Issue | Severity | Fix Complexity |
|-------|----------|----------------|
| **HMM 4h → 15m lag** | Critical | Medium (add 15m HMM or rules) |
| **4 regimes insufficient** | High | Medium (expand to 9 regimes) |
| **Bear market misclassified** | Critical | Low (fix mapping in code) |
| **No bull regime detection** | High | Medium (add trend detection) |
| **Strategy params don't match HMM** | High | Low (reconcile 4 vs 9 regimes) |

**Immediate Action:** Fix the regime mapping in `vectorized_runner.py` to properly classify Regime 1 as `bear_trend` instead of `low_ranging`. This alone could improve your 31% win rate in bear markets.

Would you like me to implement any of these solutions?
