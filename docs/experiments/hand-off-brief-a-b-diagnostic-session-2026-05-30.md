# Hand-off Brief: A+B Experiment Diagnostic Session – 2026-05-30

**Prepared for**: Fresh Grok instance (or human + Grok team)  
**Date of Session**: 2026-05-30  
**Session Length**: ~7–8+ hours (including ~4+ hours of wall-clock replay time)  
**Prepared by**: Grok (primary + analysis tracks)  
**Purpose**: Provide a complete, self-contained briefing so a new instance can continue high-quality work without losing the depth of today's reflection.

---

## 1. Session Context & Strategic Objective

The overarching goal of the broader project is safe, incremental integration of ShadowRunner capabilities (especially Batch 2 diagnostics) into the live paper trading path via controlled experiments:

- **Experiment A**: Shadow Exit Diagnostics (comparing shadow-proposed exits vs real exits on actual positions).
- **Experiment B**: Conviction Filter (measuring how well the composite conviction score filters out low-quality signals).

Today's session was a major data collection + analysis cycle focused on **generating contrast** for these experiments.

**Key background**:
- Earlier (12k-step) low-vol max-visibility run had produced healthy rich shadow volume after quality gate fixes, but very little of the slim structured A+B events.
- Decision was made to run a 9k-step replay on a "high-signal" Feb window (chosen based on prior reference data work) to see if richer market conditions would produce more interesting A+B behavior.

---

## 2. Key Events & Timeline (Categorized)

### Phase 1: Hypothesis Formation & Window Selection
- Reference data (from Instance 2 work) showed Feb 25–28 2026 had significantly larger expected moves (~2.4×) and higher liquidation risk compared to recent low-vol data.
- Decision document (`next-collection-windows-decision.md`) prioritized this as "Window 1" for highest learning-per-step.
- Explicit goal: Generate contrast data that would let Experiments A and B "differentiate."

### Phase 2: Execution – The 9k Feb Replay
- User launched the run in their own terminal/screen (using the fast historical replay path).
- I provided persistent monitoring (tight filtered monitor + 10-minute scheduled polls).
- Run completed cleanly after 5,295 seconds (~1h 28m) at a steady 1.7 steps/s.
- New artifact: 57 MB `paper_signals_20260530.jsonl` containing 22,978 shadow records.

### Phase 3: Analysis
- Full multi-cut analysis performed on the new data (using the reusable `analyze_shadow_rich_cuts.py` script).
- Direct comparison against the prior 12k low-vol run.
- **Major finding**: Higher volume, but almost no improvement in signal quality or diversity. In several dimensions the output was slightly worse or more skewed toward low-vol characteristics.

### Phase 4: Documentation & Capture
- New comparative Health Check memo written.
- Detailed cuts report generated.
- Main integration todo significantly updated.
- All key files committed and pushed.

### Phase 5: Reflection & Diagnosis (Highest Leverage)
- Honest post-mortem on why the expected contrast did not appear.
- Extensive surfacing of assumptions.
- Recognition that the testing methodology itself may be the core issue.

---

## 3. Major Artifacts Created (This Session)

**New documents**:
- `docs/experiments/experiment-1-health-check-feb9k-20260530.md` (comparative Health Check for the 9k run)
- `docs/experiments/shadow_feb9k_highsignal_cuts_20260530.md` (full 15+ cut statistical report)
- `docs/experiments/a-b-methodological-diagnosis-2026-05-30.md` (the key diagnostic log – read this)
- This hand-off brief

**Updated**:
- `tasks/paper-live-integration-todo.md` (substantial new section on the 9k run + diagnosis)

**Data artifacts** (local, under logs/):
- `paper_signals_20260530.jsonl` (57 MB – the raw output of the 9k run)
- `shadow_only_feb9k_20260530.jsonl` (clean extract of 22,978 shadow records)

**Earlier in the same day (for context)**:
- Full analysis + Health Check on the 12k low-vol run (`experiment-1-health-check-20260530-12k.md` + cuts report).

---

## 4. Core Empirical Findings

**12k Low-Vol Run vs 9k "High-Signal" Feb Run** (direct comparison):

- Volume: 13.8k → 23k shadow records (clear improvement).
- Conviction: Still only 3 discrete values in both runs. The Feb run was actually *more* dominated by the low-vol bonus (0.57) value.
- Expected moves: Median 1x slightly *lower* in the Feb run (98.1 vs ~102).
- Homogeneity: Both runs 100% BTC long, 100% "unknown" regime, identical fixed exits, static sizing.
- Slim A+B events: Near-zero in both (as expected in pure replay).

**The central puzzle**: Two runs on different calendar periods with different ATR profiles in the raw data produced shadow diagnostics with extremely similar (sometimes worse) characteristics.

---

## 5. The Failed Assumption (Clearly Stated)

**Core bet**: Selecting a calendar window that looked rich in static Batch 2 reference data would cause the actual collection pipeline (strategies + gates + ShadowRunner on sliding historical windows) to produce richer, more diverse shadow diagnostics useful for evaluating Experiments A and B.

**Result**: The bet failed. We got more quantity but not better quality.

This is not merely "we picked the wrong 9k-step slice." It reveals deeper issues.

---

## 6. Methodological Diagnosis (The Most Important Section)

See the full dedicated document: `a-b-methodological-diagnosis-2026-05-30.md`

Key conclusions (condensed):

1. **Reference data ≠ Collection output**  
   Reference contrasts were computed on every historical bar. Collection runs only see what survives the current strategy + gate stack. These are different populations.

2. **The pipeline is a strong homogenizer**  
   Hard quality gates (MA min_crossover, RSI-Deep, momentum, Phase 3 SMC market_structure, etc.) + current conviction formula appear to collapse output characteristics even when fed richer underlying data.

3. **Mismatch between experiment design and testing method**  
   Experiments A and B were designed around *live positions and real exits*. Pure historical replay almost completely bypasses the slim structured events (`conviction_filter_b`, `exit_diagnostics_a`) that were the original purpose.

4. **"Pick a better window" has limited leverage** while the above issues remain.

The similarity between the 12k and 9k outputs is more likely evidence of pipeline filtering than evidence that the two periods were fundamentally similar.

---

## 7. Categorized List of Assumptions We Made

(Started during the session – this list should be refined and used as the charter for any follow-up investigation.)

### Reference Data Assumptions
- Reference Batch 2 metrics on historical bars would predict the distribution of shadow signals from the full pipeline.
- Larger expected moves in reference data would flow through to collected shadow records.

### Translation Assumptions
- A "high-signal" calendar window would produce meaningfully different shadow output characteristics.
- Macro regime differences would dominate over the filtering effects of strategies + gates.

### Methodology Assumptions
- Long historical replays are a good proxy for evaluating A+B.
- Rich `paper_signals` data is sufficient to assess the experiments (even though slim events require live positions).

### Signal Generation Assumptions
- Relaxed max-visibility settings + current strategies would generate diverse signals in higher-move periods.
- The hard gates would not completely override macro differences.

### Measurement Assumptions
- Success would be visible in richer distributions of expected moves, conviction, regime labels, and liquidation risk in the shadow records.

(Full detailed list with sources is in the conversation history and the diagnosis document.)

---

## 8. Current Open Questions (Highest Priority)

- Which layer(s) of the pipeline (strategies, hard gates, regime detection, conviction formula, or shadow computation) are doing the heaviest homogenizing?
- How much of the observed homogeneity is caused by the current strategy set vs the post-April 2026 quality gates?
- What would "good" contrast data actually look like for Experiments A and B, given that slim events require real positions?
- Is continuing to run long pure-historical replays the best use of time for A+B diagnosis, or should the approach shift (e.g., live paper with positions, component-level analysis on reference data, different symbols/shorts, etc.)?

---

## 9. Recommended Next Steps (As of End of Session)

**Short term (next 1–2 sessions)**:
- Use the assumption list + methodological diagnosis as the charter for a dedicated root-cause investigation (potentially via subagent).
- Determine whether the primary bottleneck is in signal generation/gates or in the testing methodology itself.
- Decide whether the next data collection should be another historical replay or something different (live paper, targeted component analysis, etc.).

**Medium term**:
- Re-evaluate the overall A+B data generation strategy.
- Consider cheaper/faster ways to test assumptions before committing multi-hour replays.

---

## 10. How to Continue Effectively in a Fresh Instance

1. Read these documents first (in this order):
   - `a-b-methodological-diagnosis-2026-05-30.md` (the core diagnosis)
   - `experiment-1-health-check-feb9k-20260530.md` (comparative Health Check)
   - The 12k Health Check (for baseline)
   - The updated section in `paper-live-integration-todo.md`

2. Review the categorized assumption list from today's conversation.

3. Clarify with the user what the immediate goal is:
   - Deep root-cause investigation of the pipeline?
   - Planning the next data collection method?
   - Spawning a subagent with a specific charter?
   - Something else?

4. Do **not** default to "run another replay window" without addressing the methodological issues surfaced today.

---

## Tone & Posture Guidance for Next Instance

The user has just completed a long, expensive day that produced a valuable negative result plus genuine strategic insight. They are in a reflective, diagnostic, slightly frustrated but constructive mode.

Best posture:
- Direct and honest (no sugarcoating the sunk cost or the methodological problems).
- Structured and precise (user likes clear categorization).
- Collaborative on assumption surfacing and diagnosis.
- Action-oriented on what to do differently going forward.

Avoid:
- Immediately proposing "let's try Window 2" without deeper diagnosis.
- Over-optimism about the current A+B data quality.

---

**End of Hand-off Brief**

This document + the linked artifacts should allow a fresh instance to pick up at the current level of understanding without having to reconstruct the day from scattered messages. 

If anything feels missing or needs sharpening, add it before handing over.