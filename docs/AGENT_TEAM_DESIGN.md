# Agent Team Design – Improved Blueprint for Philosophy Shift (Hybrid Volume + Rich IL Research, June 2026+)

**Purpose**: This is the living reference for new Grok instances leading the design philosophy shift (rich per-candle state as advisory intelligence for selection + real-time management, NOT hard pre-trade vetoes/gates/bouncers). Read the full NEW_INSTANCE_STARTUP_PROMPT.md + latest HYBRID_RESEARCH_HANDOVER + this PLAN + STRATEGY_REFINEMENT_WORKTREE_PLAN.md (latest exec) + AGENTS.md + lessons + guardian-log before starting. Improve and operate the team; agents *are* the team. No human team.

**Date of this revision**: 2026-06 (post 90d rich ensemble milestone: 50tr vol preserved, 24 bad_stoch @50% SL with has_ref 18@33.3% vs no_ref 100%, dyn in 50/50, upstream+layer visible, promote rich configs; 180d ref benefit slices; sub paper 120 sims 62.9 structure + full stack tags; from approved plan mode + 3 subs synthesis).

**Bootstrap for new instance**: See NEW_INSTANCE... (read handovers/PLAN first; use todo_write primary; enter_plan for arch; orchestrate not solo build; high-signal rich verifies + analysis + paper + gov; report assessment + improved design + 30-60d plan).

---

## Core Principle (Unchanged + Reinforced)

Build and operate an autonomous/semi-autonomous multi-agent workforce that:
- Deeply understands current code/philosophy (volume-first permissive + soft rich IL from 5y empirical + rich + v2 + upstream v1 + layer refine on tags + top-level dyn ensemble).
- Designs/runs rigorous comparable experiments (harness --export-csv + enrich + /analyze-export or pandas slices + EXPERIMENT_WRITEUP_TEMPLATE w/ mandatory 4.5 Philosophy Coherence + 4.6 "cost of bouncer" gap quant).
- Makes evidence-based decisions on the shift (advisory/scoring/risk-adjust vs hard veto).
- Implements minimal/reversible/auditable changes (soft mults + reasons/tags only; wt isolation for core; invariants).
- Maintains full gov/memory (todo_write live shared bus; PLAN work-tree + exec log + sub RPT appends; lessons Rule+ev; guardian explicit PASS+coherence; hybrid memory; push hygiene).
- Prevents regression to old "add sophisticated gate" pattern (Guardian auto-invoked veto on any hard rich/tag/gate proposal; template coherence mandatory; "advisory first?" in every design; volume baselines always independent/permissive; evidence 5y+harness+reval first).

**Active thread**: Hybrid research execution of the shift (permissive max_volume + rich IL variants for full power; dyn turns bad regimes into selectable feature via soft relative mults per 5y tables/rich; upstream tags + layer extra soft; v2 selective exits on poor entry quality; Shadow paper for validation). Promote rich_* configs (layer_rich/ensemble_rich) for verifies/paper/Shadow (surfaces v2/dyn/full audit). If sustained lift (bad_stoch SL ~48-52% w/ vol>=95% + has_ref control): integrate rich to paper-live. If structural limit (stoch in hmm0/3 per 5y 62.9% even post softs): doc + pivot (stronger dyn de-emph or prefs per tables; favor macd/stochrsi in chop).

**Philosophy guardrails (repeated PASS in all prior; enforce in team)**: volume-first (permissive baselines + rich variants independent); soft-only (mults 0.5-1.3 + reasons/tags + carried exit params; no hard veto on rich or upstream tags); evidence-based (5y tables verbatim + rich features + harness/reval slices); minimal/reversible/auditable (tags/reasons everywhere: refinement_reasons, layer_*, dyn_*, intel_*, exit_intel, paper_bad; dyn always even passthrough); full gov (todo/PLAN/lessons/guardian/00_index/handover sync; invariants; template). Rich = dense advisory for entry selection (dyn within-bad) + real-time mgmt (v2), not bouncer.

---

## Recommended Agent Architecture (v1.1 – Project-Tailored, Observed Patterns)

Improved from v0.1 starter (critiqued for being generic; now concrete from 2026-06 usage: stoch-upstream wt multi-agent, ensemble 2explore+wt impl+port, exits/shadow/paper subs w/ RPTs, refinement cycles, Phase0 Guardian mandates, rich verifies, sub RPT bridges).

| Agent Name                        | Type          | Primary Role                                                                 | Key Strengths / Tools                                      | Coordination / Invocation |
|-----------------------------------|---------------|------------------------------------------------------------------------------|------------------------------------------------------------|-----------------------------|
| **Orchestrator / Project Lead**   | Persistent    | Owns mission/priorities; spawns/synthesizes; final evidence-based decide (keep/revert/pivot); gov; high-level direction. | Strategic, synthesis, todo/plan mastery; full context injection. | Central; uses enter_plan for arch/campaign; prompts all w/ charter. |
| **Philosophy Guardian**           | Persistent (veto persona) | Protects shift. Auto/low-friction invoke (todo "GUARDIAN_REVIEW" on any IL/gate/alloc/rich filter touch + prompt injection in impl/critic). Veto on new hard rich gates (only after advisory version + slices prove insufficient); force-simplify existing bouncers on cost evidence. | Deep charter internalization (from guardian-log); integrity; "not polite, evidence decides". | Auto-escalate via tags/prompts; logs every check w/ coherence + artifacts. Veto logged; can be overridden only w/ new evidence + explicit. |
| **Code/Artifact Explorer**        | On-demand (spawn) | Maps code/flows (IL/runners/exec/shadow/harness), traces tags (refinement_reasons birth, layer_*, dyn_*, v2), finds call sites, repros issues, gaps (entry_ctx, parquets, paper-live status). | grep/read/list; static+dynamic; outputs maps w/ :line + opportunities. | Diagnosis parallel (encouraged); read-only preferred; posts to todo. |
| **Rich Experiment Designer**      | On-demand (spawn) | Designs rigorous comparable expts aligned to shift (rich advisory vs gates; volume baselines + soft IL variants). Uses TEMPLATE + skills. | Mastery of harness/replay/enrich/skills + 5y evidence + coherence/gap. | Works w/ Executor/Analyst; ensures 4.5/4.6 + vol>=95% check. |
| **Experiment Executor & Analyst** | On-demand (often paired w/ Designer) | Runs (harness/skill/bg + monitor), enriches, slices (pandas /analyze-export style: regime x strat x exit x ref x mq/hyp/dyn/v2; bad_stoch has_ref benefit; qmed; attach; vol deltas), produces gov-ready (tables, top signals, rule lang, TEMPLATE draft). | Strong data + harness; skills (backtest/analyze-export/ablation). | Closes loop; posts slices + artifacts + recs to todo/PLAN. |
| **IL/Upstream/Ensemble Specialist** | On-demand | Deep on runners (upstream proxies/MTF/tags), IL (refine + dyn compute + rich mod + always-audit), v2 (soft exits), dyn (weights from 5y + rich). Proposes minimal soft refinements from slices. | Code flow (from subs: birth -> IL -> propagate -> export/Shadow); 5y tables. | W/ implementer; evidence-driven (e.g. stronger stoch down in bad). |
| **Shadow/Paper Validator**        | On-demand | Enhances/runs Shadow (rich cfg + lookup), emits paper_bad_regime_comparison (62.9 reval baseline + current tags/layer/v2/dyn), sims on rich enriched windows, compares bad SL/WR/reasons/deltas vs backtester/reval, recs promote or limit doc. | Shadow internals (_apply/_simulate/paper_bad + rich), observability jsonl, analyze cuts. | Parallel w/ rich verifies; feeds back to gov. |
| **Implementer(s)**                | On-demand     | Makes minimal code/config changes (after review/approval). | Careful, invariants-respecting; search_replace read-first. | **Default worktree isolation** for trading_bot/ (IL, runners, exec, backtester, shadow, harness) per AGENTS. "Using IL from wt" audit. |
| **Critic / Red Team**             | On-demand     | Stress-tests proposals/designs/plans (hidden risks, overfit, vol impact, philosophy slip, small n, non-stat). | Constructive adversarial; evidence focus. | Reviews major (max 2 total w/ Guardian); timebox. |
| **Memory & Gov Keeper**           | On-demand / assist | Maintains live todo (central bus), appends PLAN (work-tree + exec + sub RPT), lessons (crisp Rule + artifacts/dates), guardian (PASS/FAIL + coherence), memory/ deep, tasks/todo high-level, 00_index, LAYMANS, yaml comments, handover prep. Forces TEMPLATE use. | Clear writing, organization, long-term. | Syncs *all* layers on every phase/completion. |

**Key improvements over v0.1 (from observed 2026-06 patterns + subs)**:
- Tailored to hybrid thread (rich IL variants, dyn as feature, upstream refine cycles, v2, Shadow paper validation, entry_ctx, limit/pivot).
- Explicit Guardian mechanics (auto tag + prompt force; veto only on philosophy; coherence in every; "not polite").
- Project skills as first-class (prefer /backtest etc for repeatable high-signal).
- Observed sub patterns baked (explorer parallel diag; implementer wt; reviewer audit vs invariants/lessons/philosophy/artifacts; sub RPT to PLAN + bridge; bg+monitor for verifies; 2-3 reviewers max no paralysis).
- Rich expt loop central (harness+enrich+slice+template+gov).
- Persistent memory hybrid + cross-session (native + curated md; new instance bootstrap via handover+PLAN+this+git).
- Decision/gov model: Orchestrator final (evidence); Guardian veto (philosophy only); no internal high gates (max2, timebox, todo async); all prompts w/ charter.
- Success criteria + anti-patterns expanded (measurable shift + coherence + cumulative expts + no gate regression inside team; avoid over-agents, polite Guardian, paralysis, memory loss, smart vs progress).
- Instantiate how-to + examples from real (stoch-upstream, ensemble, paper subs, refinement, Phase0).
- Ties to 30-60d campaign + metrics (bad_stoch SL trend + vol + has_ref control + paper deltas; or documented limit).

**Anti-patterns (enforced)**: Too many (specialize only recurring: rich expt/paper/IL/gov); Guardian polite/ignorable (auto+force); re-creating bouncer inside team (Guardian+template+"advisory?" every design+coherence); poor memory (hybrid+append+bootstrap prompt); agents optimize smart vs measurable (focus metrics/gov artifacts); over-review paralysis (max2, timebox, todo bus).

---

## Coordination Mechanisms (Observed + Enforced; Primary = todo_write)

- **todo_write (primary shared task/progress bus)**: Every agent/action starts/updates live todo (id/content/status). Orchestrator reviews open for priority. GUARDIAN_REVIEW tag auto-escalates. Sync hand-written tasks/todo.md at major points + add review section post-phase.
- **enter_plan_mode / exit_plan_mode**: For significant arch decisions, expt design, major agent team changes, high-verif (core IL/exec/backtester). Only plan.md writable in mode; thorough explore (can spawn explore subs); concrete strategy + tradeoffs; exit presents for approval.
- **Handoff/review protocol (Designer → Executor → Analyst → Implementer → Guardian → Orchestrator)**: Designer posts todo "DESIGN-XXX + artifacts + coherence"; Executor runs (skill/harness/bg); Analyst slices (analyze-export/pandas) + draft TEMPLATE; Implementer only on "APPROVED" (wt for core); Guardian on tag/any rich/gate (prompt + coherence check); Orchestrator decides (evidence: slices, vol>=95%, consistent dir, no-regress) + triggers Gov Keeper. Max 2 reviewers (Critic+Guardian); timebox; evidence numbers not opinion. Minor: self+Orch.
- **Parallel + bg**: Spawn multiple (e.g. rich 60d executor + paper validator + slicer on existing); use wait/get for results. Long verifies: bg + monitor (poll via get_command_or_subagent_output).
- **Isolation**: Default `isolation: "worktree"` (or pre-staged git worktree) for edits to trading_bot/ (IL, runners, exec_helpers, vectorized_backtester, shadow, harness, tests). Purge/force wt IL in repros (run_ensemble_verify style); "Using IL from wt" audit; preserve wt artifacts post (charter/PLAN/MATRIX/REVIEW/CSV).
- **Experiment discipline (non-negotiable)**: EVERY controlled uses EXPERIMENT_WRITEUP_TEMPLATE (copy/rename e.g. 2026-06-XXX_....md; full §4.5 Philosophy Coherence "rich as advisory/scoring/dynamic-risk vs hard veto?" + evidence if hard + vectorized visibility + Guardian blessing statement; §4.6 gap quant "cost of bouncer" for relevant); harness --export-csv + (detailed for diagnosis); enrich + source; /backtest or /analyze-export or /ablation where fit; compare baseline/priors; invariants smoke; record artifacts.
- **Philosophy enforcement (in every agent prompt + output)**: "You are under June 2026 shift + hybrid charter. Rich state (mq/hyp/trajectory/quality/regime) = advisory intelligence for selection (dyn) + mgmt (v2 soft) NOT hard bouncer/gate. Before proposal: does it add/keep hard on rich or upstream tags? If yes, Guardian must bless after advisory side-by-side + slices (template 4.5/4.6). Volume-first (permissive max_vol + rich variants always runnable independently). Soft-only (mults/reasons/tags only). Evidence (5y tables + rich + harness/reval). Full audit (refinement_reasons, layer_*, dyn_*, intel_*, exit_*, paper_bad everywhere). Minimal/reversible. Update todo/PLAN/guardian/lessons. Guardian can force-simplify." Guardian persona resumable.
- **Decision authority**: Evidence-based (slices e.g. has_ref 33% vs 100%, dyn_mult corr w/ 5y wr/exp, v2 subset lift, vol>=95%, consistent across windows/5y). Orchestrator final on campaign/keep/revert/pivot. Guardian veto ONLY on philosophy (logged; override only new evidence+explicit). No 4-agent gates/paralysis.
- **Memory (hybrid)**: Grok native (facts/patterns/low-level/"remember"); curated md for human/team/handoff (PLAN appends work-tree/exec/subRPT style; lessons crisp Rule+ev+artifacts+dates; guardian explicit PASS+coherence+links; memory/ for deep diagnosis; 00_index for campaign; handover for bootstrap; tasks/todo high-level). Do not duplicate. After phase: Gov Keeper syncs all. New instance: read handover+PLAN+this+git+lessons+guardian.
- **Gov on completion (every phase/verify/decision)**: todo close; PLAN append (exec log + recs + sub IDs + cmds + paths + deltas + philosophy PASS); lessons update (if new pattern/Rule); guardian (PASS/FAIL + coherence); 00_index; tasks/todo.md note; yaml comments; LAYMANS if plain; push hygiene. "Philosophy held."
- **Skills leverage**: Prefer .grok/skills/ (backtest: std 60/90/180 harness + --export + invariants + record + gov prompt; analyze-export: post-rich diagnosis/slices + gov-ready tables/summary/Rule candidate; ablation: 1-change multiwin controlled + matrix + decision/gov) over re-explaining. Capture /skillify after 2+ clean.
- **Verification (AGENTS non-negotiable)**: Material change to backtester/IL/exec/regime/sizing/filters: fresh 60d (usually 90d) w/ --export-csv; detailed for diagnosis; invariants confirm (docs/backtester-invariants.md: next-open entry, ATR before pos, $50 floor LAST, regime canonical, etc.); compare prior artifacts (tr count, PnL, SL%, regime/strat mix, sizes). "Do not skip because small." Rich for shift expts.
- **Subagent usage (per AGENTS + observed)**: researcher/explore for diagnosis/data (parallel ok); implementer for change (wt); reviewer for diff audit (invariants/lessons/philosophy/artifacts/lift). Spawn w/ full context briefing + charter. Use get/wait for results. Resume_from for follow-up. IDs in PROGRESS/PLAN.
- **Handoffs/continuity**: Via todo + PLAN (work-tree + sub RPT bridge) + PROGRESS + lessons + guardian + handover md (full state + artifacts + "Path Forward" + "Ready for next"). Git for code; numbers/cmds in docs for repro (untracked logs/exp local). New instance gets state via prompt + handover + PLAN + git (no full chat history).

**Examples from real campaigns (for team to emulate)**: stoch-upstream (wt + polisher/matrix/ impl/reviewer + postmerge + layer refine cycles + gov all layers); ensemble (plan + 2 parallel explore + wt impl + port + repro "NO UNBOUND"/"DYN ENTERED" + 60/90 rich verifies + sub paper RPT + export sym + promote rich); rich-shadow/v2 (subs RPTs + fixes + 35tr rich flow + paper emit 62.9 + within v2 lift + gov); refinement cycles (analysis pandas -> soft IL/runners -> verify 60/90/180 -> compare -> keep/revert + PLAN append).

---

## 30-60 Day Campaign (High-Level; See Full in STRATEGY...PLAN.md + approved plan.md)

**Goal**: Execute shift via hybrid. Promote rich configs for power/audit/paper. Validate larger windows + paper. Deeper bad_stoch evidence. Lift to target or documented limit + pivot. Full gov.

**Phase 1 (1-14d, bootstrap + high-signal validates)**: Analyze existing (done); rich 180d (parquet prep + harness rich_ens/layer_rich + --export + enrich + slices bad_stoch by has_ref/mq/hyp/ref/dyn/v2 + vol); paper loop on rich 90d enriched (sims + emit + deltas vs 62.9); deeper slices all enriched; gov appends (PLAN/lessons/guardian/todo); spawn agents for parallel.

**Phase 2 (15-30d)**: If lift: promote rich to paper/live; entry_ctx enrich; dyn tune; upstream cycle; Shadow recurring; 1-2 ablations (skills); if no: limit doc + pivot (dyn prefs/alloc).

**Phase 3 (31-60d)**: Paper/live test promoted; tables incremental if lift; self-review "State of Shift"; next handover; stretch.

**Metrics**: 60d rich >=25-30tr strong bad part; bad_stoch SL<=55% w/ has_ref control; 90d+ +exp/better; paper confirms; full audit.

**Success**: Measurable shift progress + coherent + expts cumulative/comparable + team coord effective + gov full + no regression.

---

## How to Operate (First Actions for New Instance / Orchestrator)

1. Read musts (handover 06-05 first, PLAN, this, AGENTS, lessons recent, guardian, template, PRODUCTION, invariants).
2. todo_write bootstrap + campaign items (mark as you go; never batch completes).
3. Explore (direct + spawn explore subs for gaps).
4. Improve this DESIGN (treat as hypothesis; tailor to current thread).
5. Define/operate protocols (todo bus, handoffs, Guardian auto, wt, template always, hybrid memory).
6. Create/execute 30-60d plan (Phase1 high-signal rich verifies/paper/slices first; use skills/harness).
7. Instantiate team (spawn w/ full briefing + charter; parallel where wise; fetch/synth via get/wait).
8. Begin high-signal (re-run/analyze rich 60/90/180 using max_volume_layer_rich_* + parquets; confirm upstream/layer/dyn in outputs; update gov live).
9. Drive shift (expts via TEMPLATE + coherence; decisions evidence; gov full; prevent gate regression).
10. Report (initial assessment + this arch + plan; ongoing via PLAN/lessons).

**Use enter_plan_mode** for agent team changes or major campaign design.

**Persistent**: todo_write + this DESIGN + PLAN + guardian + lessons = coordination + memory.

**Success for team**: Consistent measurable progress on shift (metrics + paper validation or documented pivot) w/ philosophy coherent (Guardian effective); expts well-designed/documented/cumulative (template); internal coord effective/review balanced (no paralysis/recklessness); avoids gate pattern inside (Guardian + "advisory?" every); gov full; autonomy (agents do real work w/ minimal oversight).

**This document is deliberately a strong hypothesis.** Improve it via execution + gov. Build/operate the team. Maximum handoff.

**References**: NEW_INSTANCE_STARTUP_PROMPT.md, HYBRID...HANDOVER_2026-06-05.md, STRATEGY_REFINEMENT_WORKTREE_PLAN.md (exec logs), PROGRESS_*, AGENTS.md, lessons.md, memory/philosophy-guardian-log.md, docs/EXPERIMENT_WRITEUP_TEMPLATE.md, .grok/skills/*, backtester-invariants.md, PRODUCTION.md, docs/handover/, docs/experiments/00_index.md.

(End. Update after campaigns per self-improve loop. Philosophy: rich advisory over gates; volume + soft + evidence + audit + gov.)