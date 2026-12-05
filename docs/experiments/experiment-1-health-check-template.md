# Experiment 1 Health Check Template

**Run ID / Log**:  
**Date of Analysis**:  
**Analyst**:  
**Dataset Source**: (e.g., `ab_collection_20260530_182328.log` + corresponding `experiment_ab_*.jsonl`)

---

## 1. Data Volume & Coverage

- Total A+B events in the dataset: ___
- Breakdown: Exit Diagnostics (A) = ___, Conviction Filter (B) = ___
- Time span covered: ___ to ___
- Number of distinct regimes with meaningful samples: ___
- % of events with real recent OHLCV context vs synthetic/fallback: ___%

**Observations**:

**Example Table** (copy/paste and fill):

| Metric                          | Value     | Notes |
|--------------------------------|-----------|-------|
| Total A+B events               |           |       |
| Conviction events (B)          |           |       |
| Exit Diagnostics events (A)    |           |       |
| % with real context            |           |       |

---

## 2. Conviction Filter (Experiment B) Summary

- Overall drop rate at current threshold (0.45): ___%
- Conviction distribution:
  - Kept signals – median: ___, mean: ___, 10th–90th: ___
  - Dropped signals – median: ___, mean: ___, 10th–90th: ___
- Drop rate by regime:

| Regime              | Drop Rate | # Dropped | Notes / Interpretation |
|---------------------|-----------|-----------|------------------------|
| low_vol_ranging     |           |           |                        |
| bear_trend          |           |           |                        |
| high_vol_chaos      |           |           |                        |
| ...                 |           |           |                        |

- Early outcome signal (if backtest cross-check done): Do dropped signals show worse results?

**Key Takeaways**:

---

## 3. Shadow Exit Diagnostics (Experiment A) Summary

- % of positions where shadow proposed meaningfully different exits: ___%
- Average / median stop distance difference (shadow vs real):
- Most common directional bias:
- Regime with largest divergence:
- % of events using real vs synthetic context:

**Key Takeaways**:

---

## 4. Interaction & Other Observations

- Correlation between conviction and shadow exit quality?
- Other notable patterns?

---

## 5. Recommendations (Decision-Oriented)

**Primary Recommendation** (select one):

- [ ] Keep current implementation as-is
- [ ] Adjust conviction threshold → Suggested value: ___
- [ ] Improve shadow context passing in paper path (specific change)
- [ ] Expand scope (e.g. enable filtering by default, add sizing diagnostic)
- [ ] Other: _______________________________

**Supporting Recommendations**:

---

## 6. Next Actions

- Immediate (next 24–48h):
- Short term (next collection run):
- Medium term (integration plan impact):

---

**Sign-off**: ___________________________  
**Date**: ___________________________

---
**Usage Note**: Fill this out within ~60 minutes of a major collection run completing. Keep it concise and decision-focused. Update `experiment-1-analysis-plan.md` with any new lessons.