# Grok-Native Review of Paper & Live Integration Roadmap
**Date**: 2026-05-28  
**Context**: Immediately after establishing Grok-native tooling (AGENTS.md + `/backtest`, `/analyze-export`, `/ablation-study` skills) for the project.

---

## Executive Assessment

The original `paper-live-integration-roadmap.md` (2026-05-27) is still directionally correct and high quality. The core diagnosis — that the sophisticated, heavily validated intelligence lives almost entirely in the backtester path — remains accurate.

However, the roadmap was written under the old (Claude-oriented) workflow. With the shift to Grok Build, several important adaptations are required for how we actually execute this roadmap.

---

## Key Alignments Already Present (Strengths)

- Strong emphasis on **observability parity** (Phase 0) — this maps extremely well to our new `/backtest` + `/analyze-export` skills and the rich export discipline.
- Recognition that paper trading must be treated as the primary validation environment (not just "practice").
- Caution against over-confidence when moving from backtester to live.
- Phased approach with explicit risk calls.

---

## Areas Requiring Grok-Style Adaptation

### 1. Planning & Task Management
**Original roadmap**: Describes phases in prose with rough effort estimates.

**Grok requirement (per AGENTS.md)**:
- Any phase that qualifies as "non-trivial" (3+ steps, architectural decisions, high verification cost) **must** use `enter_plan_mode` before implementation begins.
- Use the native `todo_write` tool as the primary tracking mechanism during active work.
- Keep the hand-written `tasks/todo.md` (or a new integration-specific todo) as the long-term human-readable campaign artifact.

**Recommended update**: Add an explicit "Grok Execution Protocol" section to the roadmap.

### 2. Verification Culture
The roadmap does not yet reference `docs/backtester-invariants.md` or the strict verification protocol that was hard-won in May 2026.

**Risk**: When porting logic from `execution_helpers.py` / `vectorized_backtester.py` into the live path, it will be tempting to "just make it work." This has historically been extremely expensive.

**Required addition**:
- Every significant port or adapter must be validated with side-by-side rich backtests + paper runs using the same observability.
- The three new skills (`/backtest`, `/analyze-export`, `/ablation-study`) should be the default tools for any comparative work during integration.

### 3. Subagent & Parallel Work Patterns
The roadmap is written as if a single agent (or human + agent) will drive the phases sequentially.

**Grok strength**: We can (and should) use structured subagent patterns heavily:
- `researcher` + `explore` subagents for auditing the live vs backtester gap (Phase 0).
- `implementer` (often in worktree) for safe integration spikes.
- `reviewer` subagents to audit every non-trivial change against invariants and the current PRODUCTION.md baseline.

**Recommendation**: Add a "Subagent Playbook for Integration" section.

### 4. Use of Project Skills
The roadmap predates the creation of:
- `/backtest`
- `/analyze-export`
- `/ablation-study`

These are now first-class tools. Future updates to the roadmap should reference them explicitly (e.g., "Use `/ablation-study` when testing any change to filtering or sizing behavior during integration").

### 5. Memory & Governance
The integration effort will generate many lessons (especially around live vs backtest differences in regime inference, execution fidelity, etc.).

Per AGENTS.md, these should flow into:
- Native Grok memory for machine recall.
- `tasks/lessons.md` (with crisp Rules + evidence) for human narrative.
- Updates to `PRODUCTION.md` when defensive posture changes.

---

## Specific Recommendations for Revising the Roadmap

1. **Add a new top-level section** after "Risks & Recommendations":
   - "Grok-Native Execution Protocol (2026-05-28 update)"

2. **Update Phase 0** (Foundation & Visibility) to explicitly call for:
   - Use of plan mode for the initial gap audit.
   - Immediate creation of comparable rich logging in the paper path.
   - Use of `/analyze-export` style diagnosis on paper artifacts from day one.

3. **Strengthen the "Big Decision Point" in Phase 2** with a note that any architectural choice (shared library vs duplication vs new RegimeAwareExecutionEngine) requires a dedicated plan mode session with researcher/implementer/reviewer involvement.

4. **Add success criteria** for each phase that reference the existing Tier 1 / Tier 2 gates from the frequency todo + invariants.

5. **Note the current production baseline** (from PRODUCTION.md) as a hard constraint that the integration work must respect unless explicitly relaxed via the defined process.

---

## Proposed Immediate Next Step (Phase 0 Spike)

Given the user's desire to get started:

**Recommended first concrete action**:
- Use `enter_plan_mode` (or a structured plan in `tasks/`) to define a small, safe Phase 0 spike:
  - "Add minimal regime output + rich logging hooks into the paper trading path so we can begin producing artifacts comparable to backtester rich exports."

This is low-risk, high-visibility, and directly exercises the new observability + skills tooling.

---

**Status of this review**: Initial pass complete 2026-05-28. This document should be folded into (or referenced by) the main roadmap in the next iteration.

Would you like me to:
- Directly edit the original `paper-live-integration-roadmap.md` to incorporate these points?
- Expand this into a full "Grok Execution Plan for Paper/Live Integration" (Phase 0 detailed)?
- Enter plan mode now to design the first safe integration spike?