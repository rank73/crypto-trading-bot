# How to Enrich Paper Events with Historical Batch 2 Reference Data

This guide shows the recommended lightweight pipeline for quickly turning live paper A+B experiment events into analysis-ready data by joining them with the historical shadow reference dataset.

## Core Utilities

The main entry points live in `scripts/reference_utils.py`:

- `load_reference()` — Load the historical Batch 2 reference dataset.
- `enrich_events_with_reference(events, ...)` — Attach the nearest historical shadow context (conviction, expected moves, liquidation risk, etc.) to each paper event.
- `get_baseline_stats()` — Quick regime and metric baselines from the reference data.
- `compare_paper_to_baseline(enriched_events)` — Lightweight comparison of your paper events against historical distributions.

A more advanced / experimental enrichment script also exists at `scripts/compare_reference_to_paper.py` (better multi-tolerance + regime-aware matching + match quality reporting).

## Quick Start Example

```python
from pathlib import Path
import json
import pandas as pd

from scripts.reference_utils import (
    load_reference,
    enrich_events_with_reference,
    get_baseline_stats,
    compare_paper_to_baseline,
)

# 1. Load the historical reference ("shadow ground truth")
ref_df = load_reference()
print(f"Loaded {len(ref_df)} historical reference records")

# 2. Load your paper experiment events (produced by the collection script)
paper_log = Path("logs/experiments/experiment_ab_2026-05-30.jsonl")
events = [json.loads(line) for line in paper_log.read_text().splitlines() if line.strip()]

# 3. Enrich with historical context (supports regime preference for better matches)
enriched = enrich_events_with_reference(
    events,
    ref_df=ref_df,
    tolerance=pd.Timedelta(minutes=30),
)

# 4. Get quick historical baselines for context
baselines = get_baseline_stats(ref_df)
print("Historical conviction median:", baselines["composite_conviction"]["median"])

# 5. Run lightweight comparisons
comparison = compare_paper_to_baseline(enriched, ref_df=ref_df)
print("Paper events with historical match:", comparison["paper_with_historical_match"])
```

## Recommended Workflow (Maximum Visibility Window)

1. Run the next paper collection using the "Maximum Visibility" parameters (see the companion document).
2. After the run, the latest `experiment_ab_*.jsonl` will appear in `logs/experiments/`.
3. Use the pattern above (or `scripts/example_enrich_and_compare.py`) to enrich the events.
4. Immediately get:
   - Per-event historical shadow context (what the Batch 2 model "would have said" at that time).
   - Regime-aware baseline comparisons.
   - Quick signals on whether paper conviction / exit quality looks normal or unusual for the regime.

## Tips

- Use the `preferred_regime` / regime information from paper events when enriching — it significantly improves match quality in mixed-regime periods.
- The `_match_quality` dict attached to enriched records tells you how good the timestamp + regime alignment was.
- For heavier analysis (more sophisticated matching, event-type aware field selection, etc.), also look at `scripts/compare_reference_to_paper.py`.

This pipeline is designed to let Instance 1 generate useful insights within hours of a collection window completing.
