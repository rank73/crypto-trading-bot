# Parallel Work Charters – A+B Paper Diagnostic Phase (2026-05-30+)

**Context**: Primary instance is running sustained paper collection + analysis on the stabilized A+B experiment path (using `get_diagnostic_strategy_config` for volume when needed).

**Goal of parallel work**: Accelerate learning from the A+B experiments without interfering with live paper data collection or modifying core execution paths (`strategy_manager.py`, `risk_manager.py`, `main.py`, `experiment_logger.py`).

---

## Safe Parallel Tracks (Non-Interfering)

### Track A: Historical Reference Dataset Generation (Recommended for 2nd instance)
**Owner**: Instance 2 (or dedicated backtest-focused instance)

**Charter**:
- Using the vectorized backtester + detailed export or direct calls to `compute_batch2_*` functions in `execution_helpers.py`, generate "shadow ground truth" on the exact recent time windows that will be used for paper collection runs.
- Focus on producing comparable artifacts:
  - For each relevant 1-4 hour window: what exit context, market context, and composite conviction the Batch 2 logic would have produced.
  - Regime distribution on those windows.
- Output: Structured reference JSON/Parquet (or extended detailed export) that the primary analysis can later diff against actual paper experiment events.
- **Constraint**: Do not modify any live execution files. Pure historical/backtest work.

**Why high value**: Allows apples-to-apples comparison once real paper data arrives ("what did shadow say historically on this slice" vs "what did it actually recommend during the live paper run").

**Deliverable example**: `data/shadow_reference/<date-range>_batch2_contexts.parquet`

**Phase 2 Extension (Task 1)**: In addition to core reference generation, Instance 2 executed targeted contrast on higher-vol historical windows (e.g., Feb 2026 high-signal slice) and delivered the expanded analysis in `docs/experiments/historical-regime-contrast-shadow-behavior.md`. New asset: `batch2_reference_high_signal_feb2026.parquet`. This quantifies exactly how Batch 2 outputs (expected moves +57%, liq risk +75%) expand when absolute ATR rises, even inside the same regime label that dominates recent data.

---

### Track B: Narrow Robustness on Active Batch 2 Methods (Recommended for 3rd instance)
**Owner**: Instance 3 (narrow charter only)

**Charter**:
- Focus **exclusively** on the three methods actively called by the current A+B experiments:
  - `compute_batch2_exit_context` (and its helpers)
  - `compute_batch2_market_context`
  - `compute_batch2_composite_conviction`
- Stress-test and harden specifically for the scenarios the paper experiments actually trigger:
  - Tiny DataFrames (20-40 bars, often synthetic with noise)
  - `regime_name="unknown"` or missing/partial regime info
  - Empty or partial context dicts passed into conviction
  - NaN/Inf handling, extreme low/high volatility edges
  - Boundary cases around ATR, expected moves, etc.
- Produce unit tests or a small robustness harness.
- **Constraint**: Changes limited to `execution_helpers.py` (and immediate private helpers). No changes to shadow.py wrappers, strategy_manager, risk_manager, or experiment logging.

**Why high value**: The paper path frequently calls these with degraded inputs. Making them bulletproof increases the reliability and cleanliness of the diagnostic data the primary instance is collecting.

---

### Track C: Analysis Tooling for Experiment JSONL (Can be done by any instance)
**Charter**:
- Build or improve lightweight tools specifically for the `experiment_ab_*.jsonl` format:
  - Richer `summarize_experiment_logs` extensions (per-symbol, per-regime breakdowns, time-series views of stop_diff / conviction distributions).
  - Simple exporters or comparison scripts (e.g., "shadow vs real exit quality over time").
  - Visualization helpers (matplotlib/seaborn or even small Streamlit/Gradio views) focused on the two experiment types.
- Can consume both the lightweight paper events and any historical reference data from Track A.
- **Constraint**: Purely additive tooling. Do not change the schema or logging code that the primary collection run depends on.

**Why high value**: When the primary instance finishes a collection window, good tooling dramatically increases how quickly we can extract insights.

---

## Explicitly Out of Scope for Parallel Work (to avoid interference)

- Any modification to `strategy_manager.py`, `risk_manager.py`, `main.py`, or `experiment_logger.py` while paper collection is active.
- Broad changes to `shadow.py`.
- Changes to live strategy sensitivity parameters outside the controlled diagnostic helper path.
- New experiment types or major shadow expansions.

---

## Coordination Notes

- Primary instance will communicate collection windows (date ranges) via this file or TITUS_LOG when known.
- Parallel instances should announce what window(s) or methods they are working on to avoid duplicate effort.
- All output from parallel tracks should be designed to be consumable by the analysis phase the primary instance will run.

---

## Current Targeted Support Tasks (Updated 2026-05-30)

The other two available instances have been given **narrow, high-value, diagnosis-accelerating tasks** (these replace the broader previous charters):

See the dedicated file for full details:
- `docs/experiments/targeted-support-tasks-2026-05-30.md`

**Task 1 (Highest immediate ROI)**: "What Would It Take" Quantification Across the Strategy Suite  
→ Produce the exact parameter levels needed in the current low-vol regime to hit target raw signal counts (20/50/100+). Direct input for the next collection window parameters.

**Task 2**: Regime Contrast + Shadow Behavior Using Instance 2 Reference Data  
→ Compare Batch 2 outputs (expected moves, conviction, exit quality) in the current low-signal regime vs higher-vol historical regimes.

These tasks are deliberately scoped, output-oriented, and designed to feed straight into Instance 1’s primary diagnosis track.

---

## Historical Reference (Instance 2 Original Work)

- Instance 2 previously delivered the Batch 2 historical reference dataset (now ~2,295 records with good documentation and baselines). This data is a key input for Task 2 above.

---

## Previous Charters (for reference only)

The older full charters are still available but are no longer the active tasks:
- `instance-2-historical-reference-charter.md` (original scope – completed)
- `instance-3-narrow-robustness-charter.md` (original scope – completed)
- `instance-4-analysis-tooling-charter.md`

Last updated: 2026-05-30 (evening, Phase 2 Task 1 Instance 2 delivery)
