# Short Diagnostic Spike Results – Phase 3 SMC Market Structure Bypass (2026-05-31)

**Date of Run**: 2026-05-31 00:29–00:32 UTC  
**Duration**: 167 seconds (~2.8 minutes)  
**Parameters**: 400 steps, `--replay-start 3235700` (2026-02-25 00:00:00, start of the high-signal Feb reference window), `--max-visibility`  
**Artifacts**:
- `logs/spike_phase3_smc_20260531_002929.log` (full run log)
- `logs/paper_rich/paper_signals_20260530.jsonl` (appended during spike)
- `logs/paper_rich/shadow_only_spike_phase3_20260531.jsonl` (clean 2,200-record extract, 400 with bypass marker)
- `logs/experiments/experiment_ab_2026-05-30.jsonl` (slim A/B events — minimal new activity)

**Goal of the Spike** (per user request):
Temporarily bypass *only* the Phase 3 SMC `market_structure` rejection to test whether allowing more diverse proposals through would cause Experiments A (shadow exit diagnostics) and B (conviction filter) to produce meaningfully different behavior.

---

## Executive Summary (The Actual Result)

**The bypass marker worked perfectly**, but **diversity did not improve** — and on this particular sub-slice it actually got worse.

- Exactly **400 records** (one per step) carry the new `phase3_smc_bypassed` / `bypassed_by_diagnostic_spike` marker. The instrumentation and bypass logic functioned as designed.
- However, the shadow records produced during the spike were **even more skewed** toward low-vol conditions than the previous full 9k-step Feb run:
  - Previous Feb 9k (22,978 records): **3.8% high-vol**, 43.7% low-vol, conviction median 0.54.
  - This 400-step spike slice (2,000 recent shadow records): **0.0% high-vol**, **80% low-vol**, conviction median 0.57 (heavily dominated by the low-vol bonus).
- Very few (if any) new slim `exit_diagnostics_a` or `conviction_filter_b` structured events were emitted. This run was still primarily exercising the rich `paper_signals` shadow path, not live position management.

**Core takeaway**: Bypassing the Phase 3 `market_structure` gate removed a large filter (we knew it was killing ~99% in the prior run), but the **upstream strategy proposals** themselves (under the current "unknown" regime label + max-visibility relaxed parameters) on this specific 400-step window were overwhelmingly low-vol in character. The gate was a major symptom, not the sole root cause of the homogeneity.

---

## Detailed Numbers

### 1. Bypass Marker Verification
- Records carrying the diagnostic bypass marker: **400** (exact match for `--replay-steps 400`).
- In the recent slice of `paper_signals_20260530.jsonl`, rejection reasons included both legacy `market_structure` (1,859) and the new `bypassed_by_diagnostic_spike` (400). The bypass was selectively applied only to the market_structure leg as intended.

### 2. ATR Vol State Distribution (Direct Comparison)
| Dataset                  | High-vol | Normal | Low-vol | Notes |
|--------------------------|----------|--------|---------|-------|
| Feb 9k full run (baseline) | 3.8% (871) | 52.4% | 43.7% | Already heavily filtered vs reference |
| Spike 400-step slice     | **0.0%** | 20% (400) | **80% (1,600)** | Worse on this sub-slice |

The reference parquet for the broader Feb 25–28 window had ~19% high-vol rows. Even after removing the Phase 3 gate, none of that diversity appeared in the enriched shadow output for the first 400 steps starting at 00:00 on the 25th.

### 3. Conviction Distribution
- Previous Feb 9k: 0.49 (3.8%), 0.54 (52.5%), 0.57 (43.7%). Median 0.54.
- Spike slice: 0.54 (20%), 0.57 (80%). Median **0.57**.
- The output became even more dominated by the low-vol bonus term.

### 4. Slim A+B Events (Experiment A & B Structured Logs)
The `experiment_ab_2026-05-30.jsonl` file contains only a handful of events, all with timestamps from earlier in the day (pre-spike). The 400-step replay with minimal/empty positions did not generate meaningful new `exit_diagnostics_a` or `conviction_filter_b` volume.

This confirms the earlier methodological diagnosis: these slim structured events are tightly coupled to real position open/close cycles in the RiskManager and the post-cooldown conviction filter decision point. Pure signal-generation replay (even with the bypass) does not exercise them.

---

## Interpretation & Implications

1. **The Phase 3 gate was a large but incomplete explanation**. Removing it let 400 additional proposals be richly enriched that would otherwise have been dropped with a rejection marker. However, those additional proposals were still predominantly low-vol in character on this slice.

2. **The strategy set + "unknown" regime + current max-vis parameters** are the next upstream bottleneck to investigate if we want genuine high-vol / high-move diversity in shadow diagnostics. The reference data showed the opportunity existed in the calendar window; the live strategy logic on the replay path did not surface it even when the big SMC gate was removed.

3. **For "good" A+B contrast data**, we are increasingly converging on the conclusion that we need either:
   - Live paper runs with real positions (so A and B paths actually fire on real exits and real keep/drop decisions), **or**
   - Much more aggressive upstream changes (different symbols, shorts, regime labeler fixes, or deeper strategy parameter exploration during collection).

4. **The spike was still high-value**. We now have a clean before/after data point with perfect instrumentation (exactly 400 bypassed records, clear markers, comparable artifacts). This is exactly the kind of cheap, targeted diagnostic the methodological diagnosis recommended instead of another multi-hour replay.

---

## Artifacts Created / Updated

- `logs/paper_rich/shadow_only_spike_phase3_20260531.jsonl` — Clean extract containing the 400 bypassed records + surrounding shadow data. Ready for future comparator tooling.
- This results memo.
- (Pending) Update to `tasks/paper-live-integration-todo.md` with the spike outcome and revised collection strategy options.

---

## Recommended Next Actions (Immediate)

**Short term (next 1–2 sessions)**:
- Revert `paper_shadow_diagnostic_bypass_phase3_smc` to `false` in `config.yaml`.
- Decide whether to invest in one more narrow upstream diagnostic (e.g., why the strategies under "unknown" regime are proposing so few high-vol signals even on a known high-signal calendar slice) or to shift the primary data generation method toward live paper with positions.
- If we want to keep using historical replay for cheap volume, consider adding short-side collection or different symbols as the next lever before another long Feb-style window.

**Do not** run another large historical replay on a "better" sub-slice of the same Feb data without addressing the upstream proposal diversity problem first — this spike gave us reasonably strong evidence that the Phase 3 gate was not the only (or even the dominant) homogenizer once removed.

---

**Sign-off**: Grok (analysis + spike execution) — 2026-05-31

**Status**: Spike executed cleanly. Clear negative result on the narrow hypothesis. Valuable data point captured with perfect instrumentation. Ready for the user to decide the next lever in the A+B data generation strategy.