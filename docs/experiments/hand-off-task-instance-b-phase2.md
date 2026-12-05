# Hand-off Task for Parallel Instance B – Phase 2

**Role**: Comparison & Enrichment Pipelines (Analysis Acceleration)

**Date assigned**: 2026-05-30

## Objective
Build the practical tools and pipelines that let Instance 1 rapidly turn paper experiment events + the historical Batch 2 reference dataset into analysis-ready insights.

## Why This Matters Now
Instance 1 is about to run a focused Maximum Visibility collection window. When that data arrives, we want to be able to generate meaningful comparisons and insights in hours rather than days. Lightweight, reusable enrichment and comparison utilities are the highest-leverage way to enable that speed.

## Specific Deliverables
- Expand / improve the existing utilities started in `scripts/` (especially anything under `reference_utils.py` or new comparison scripts).
- At minimum, deliver:
  - Robust, easy-to-use enrichment function(s) that join paper A+B events with historical shadow contexts.
  - Simple, runnable example(s) showing end-to-end usage (e.g., a small demo script or notebook).
  - Any quick statistical summary helpers that make the reference data immediately usable for regime-based comparisons.
- A short “How to Use” section or README note.

## Scope & Constraints
- Build on work already started (do not start from scratch).
- Keep everything lightweight and non-intrusive.
- All code must stay in analysis / tooling territory — no changes to live execution or collection paths unless explicitly requested by Instance 1.
- Focus on speed of insight once paper data arrives.

## Success Criteria
- Instance 1 (or any analyst) can take a fresh set of paper A+B events and quickly enrich + compare them against the historical reference data with minimal friction.

**Status**: Ready for hand-off
**Priority**: High (enables fast follow-on analysis after the next collection window)
