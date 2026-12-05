# Proposal: Transition from Shadow Expansion to Controlled Integration

**Date**: 2026-05-29  
**Author**: Titus  
**Status**: Recommendation for user decision

## Context

We have successfully built a rich, safe diagnostic shadow layer (MVP + Waves 1a–1c + Batch 2). This has delivered high-quality observability and proven the value of the vectorized logic in a completely non-disruptive way.

However, the primary activity has remained shadow enrichment for an extended period. Very little of this capability has yet influenced actual paper trading behavior. The user has noted that the current approach — while safe — is generating significant secondary complexity (process overhead, parallel system maintenance, and distance from direct progress on the original goal).

## Diagnosis

- **Strengths of current path**: Excellent diagnostic richness, strong safety culture, no damage to the real system.
- **Costs**: The shadow has become its own substantial system. Progress toward advanced logic actually running in paper trading has been very slow. The meta-process required to operate safely in this mode adds meaningful overhead.
- **Core issue**: The shadow was intended as a *bridge*. It is increasingly functioning as the destination.

## Recommended Direction

Shift the center of gravity from “extensive parallel shadow development” to “controlled, incremental integration experiments inside the real paper system,” using the shadow and backtester as reference tools rather than the main development environment.

This does not mean abandoning safety or lessons from past integration pain. It means accepting that some real (but managed) friction in the paper path is now the highest-leverage way to make progress.

## Proposed Operating Model Changes

- Reduce ceremony: Move away from heavy batch + dedicated worktree + multi-layer review for most work.
- Keep strong human gates only for changes that affect real paper behavior.
- Treat the shadow as a powerful diagnostic and comparison tool, not the primary place where new capability is developed.
- Prioritize experiments that generate real paper trading data (even imperfect) over further theoretical enrichment.

## Concrete Next Steps (if approved)

1. **Close out Batch 2 cleanly**
   - Review the generated artifacts.
   - Merge only what adds clear value.
   - Then largely pause further shadow enrichment as the default activity.

2. **Define and run 1–2 small integration experiments in paper**
   - Example candidates (to be scoped together):
     - Shadow exit recommendations as diagnostic logging only (zero behavior change).
     - Shadow conviction as an optional, conservative paper-only filter.
   - All experiments behind paper-only flags.
   - Heavy use of existing rich observability for analysis.

3. **Establish a lighter rhythm**
   - Faster cycles with lighter review.
   - Regular, short reviews after each experiment to decide: expand, refine, deprecate, or promote.

4. **Re-ground validation in reality**
   - Use real data feeds and actual paper runs for learning.
   - Keep the backtester and shadow as comparison baselines.

## What We Keep

- Strong safety culture and human oversight on anything that touches real behavior.
- The rich observability patterns already built.
- The shadow as a reference and diagnostic tool.
- The lessons from previous sidestreets.

## What Changes

- Primary focus moves from shadow enrichment → controlled integration experiments.
- Reduced meta-process overhead.
- Earlier (but still managed) confrontation with real integration problems.

## Risks & Mitigations

- **Risk**: Integration attempts create new bugs or fragility.  
  **Mitigation**: Start extremely narrow, paper-only, behind flags, with clear kill switches and heavy logging.

- **Risk**: We move too slowly even under the new model.  
  **Mitigation**: Shorter cycles and explicit “what success looks like” definitions before each experiment.

## Decision Requested

Do you approve moving in this direction?

If yes, the immediate next actions would be:
- Review Batch 2 artifacts together.
- Select and scope the first 1–2 paper-only integration experiments.
- Adjust the operating rhythm accordingly.

---
This proposal aims to preserve what has worked while addressing the growing cost of the current approach.
