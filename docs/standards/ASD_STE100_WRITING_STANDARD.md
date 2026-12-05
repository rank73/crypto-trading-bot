# Writing standard — ASD-STE100 (project adaptation)

| Field | Value |
|-------|--------|
| **Status** | **ACTIVE** from **2026-07-22** (forward only) |
| **Source** | [ASD-STE100 Simplified Technical English](https://www.asd-ste100.org/) (official standard; ASD copyright) |
| **Retroactive rewrite** | **No** — do not rewrite historical docs for STE compliance |
| **Owner decision** | Activate STE-aligned prose for new and amended technical writing |

This document is a **project adaptation** of STE writing rules for this repo.  
It is **not** a copy of the official ASD-STE100 dictionary.  
Get the official standard (free) from [asd-ste100.org](https://www.asd-ste100.org/) or ASD when you need full dictionary compliance.

---

## 1. Purpose

Write technical text that is:

- clear
- short
- consistent
- easy to audit and hand off

STE improves comprehension (including for non-native English readers) and reduces ambiguous ops/research prose.

---

## 2. Scope (what STE applies to)

### In scope (write STE-aligned prose)

| Artifact type | Examples |
|---------------|----------|
| Process / research log | `RESEARCH_LOG.md`, `CHANGELOG.md` (new entries) |
| Decisions and memos | `docs/decisions/*` (new or amended sections) |
| Audits and runbooks | `docs/audits/*`, `docs/runbooks/*` (new reports, remediations) |
| Agent charters and handoffs | `AGENTS.md` edits, `docs/handoffs/*`, campaign briefs |
| Skill / procedure docs | `.grok/skills/*/SKILL.md`, ops procedures |
| Findings and recommendations | Claim → evidence → action text |
| User-facing agent replies that document system state | Status summaries, triage writeups |

### Out of scope (do not force STE)

| Category | Rule |
|----------|------|
| **Code** | Identifiers, comments may stay normal engineer English; prefer clear comments |
| **Config keys / metric names / paths** | Keep exact names (`equity_drift_usd`, `champion_status.json`) |
| **Quotes and evidence** | Keep original log lines, panel labels, error strings |
| **Hypothesis IDs / arm names** | Keep as-is (`H-1001`, `champion_bc72h_progress_dynamic`) |
| **Historical documents** | Leave pre-2026-07-22 text unchanged unless you already edit that section for another reason |
| **External quotes / third-party text** | Do not rewrite |

### Amendment rule (partial edit)

If you change a **section** of an old document after 2026-07-22:

- Write the **new or replaced** paragraphs in STE-aligned form.
- Do **not** rewrite untouched sections only for STE.

---

## 3. Compliance level for this project

| Level | Meaning | When |
|-------|---------|------|
| **L1 — Rules (required)** | Apply writing rules in §4–§6 | All in-scope prose from 2026-07-22 |
| **L2 — Domain technical terms (required)** | Use stable technical nouns/verbs; define new ones once | All in-scope prose |
| **L3 — Full ASD dictionary (optional)** | Use only officially approved general words | When author has official STE dictionary and document is formal external/ops-critical |

**Default for agents:** L1 + L2.  
Do not invent a full ~900-word dictionary here. Prefer simple common words. Prefer one word, one meaning in a document.

---

## 4. Core writing rules (L1)

These track the public STE rule themes (procedures vs descriptions).  
They are the **mandatory** project bar.

### 4.1 Words and meaning

1. Prefer **simple, common words**. Avoid filler and vague intensifiers (`very`, `basically`, `essentially`, `approximately` when a number exists).
2. Use a word with **one meaning** in a document when possible.
3. Do not use a word as a different part of speech without need (e.g. prefer *do the test* over *test the unit* if “test” is the noun in your local glossary — see §5 for domain verbs we allow).
4. Prefer **specific** instructions: who, what, where, when.

### 4.2 Verbs and voice

5. Prefer **active voice**.  
   - Good: `The watchdog restarts the exporter.`  
   - Avoid: `The exporter is restarted by the watchdog.` (ok only if agent unknown)
6. Prefer simple tenses: present, past, future. Avoid stacked auxiliaries when a simple form works.
7. Prefer **imperative** for procedures: `Stop the watcher.` / `Do not restart Champion without owner order.`
8. One **instruction per sentence** in procedures.

### 4.3 Sentence and paragraph structure

9. **Procedures:** aim for ≤ **20** words per sentence.  
10. **Descriptions:** aim for ≤ **25** words per sentence.  
11. One **topic** per paragraph; aim for ≤ **6** sentences per paragraph.  
12. Do not drop articles or verbs only to shorten text.  
13. Use **vertical lists** for steps, conditions, and multi-part findings.  
14. Multi-word nouns: prefer ≤ **3** words (`paper soak status`, not `live paper soak economic status file path`).

### 4.4 Safety / ops emphasis

15. Start critical ops warnings with a clear command or condition:  
    `Do not kill Champion main during audit.`  
    `If equity_drift_usd is not zero, stop and report.`

### 4.5 Procedures vs descriptions

| Type | Use for | Style |
|------|---------|--------|
| **Procedure** | Runbooks, remediation steps, session checklists | Imperative, short, ordered lists |
| **Description** | Architecture, audit claims, economic state | Active voice, short descriptive sentences, evidence links |

---

## 5. Domain technical vocabulary (L2)

STE allows **technical nouns** and **technical verbs** that the domain needs, even if they are not in the general dictionary.

### 5.1 Rules for technical terms

1. Use the **same form** every time (spelling, casing for labels).
2. Prefer project canonical names from spine / `AGENTS.md`.
3. On first use in a long doc, give a short definition if the term is new to this campaign.
4. Do not invent synonyms for the same concept in one document (`Champion soak` vs `champ paper run` — pick one).

### 5.2 Approved project technical nouns (non-exhaustive)

| Term | Meaning (short) |
|------|-----------------|
| **Champion** | Sole live economic source of truth soak |
| **Sacred** | `max_volume` comparator arm only |
| **soak** | Long-running paper (or live) measurement process |
| **ledger** | Closed/open trade record under `logs/paper_status/ledger/` |
| **status file** | JSON status snapshot (e.g. `champion_status.json`) |
| **equity drift** | Mark-to-market vs book inconsistency metric |
| **kill switch** | Safety stop that blocks new risk |
| **trail** | Trailing stop exit path |
| **micro confirmation** | 1m confirmation channel on 15m primary thesis |
| **watcher** | Signal/human watcher process |
| **watchdog** | Process supervisor loop |
| **exporter** | Prometheus metrics exporter |
| **arm** | Named paper configuration instance |
| **contamination** | Sample pollution (purge/trail/manual/restart) |
| **SOT** | Source of truth |

### 5.3 Approved project technical verbs (non-exhaustive)

| Term | Use |
|------|-----|
| **soak** | run a soak / continue soak measurement |
| **scrape** | Prometheus scrape |
| **purge** | remove stale restored positions per policy |
| **promote** | advance a research arm (rare; needs owner order) |
| **veto** | block an idea or entry path |
| **backtest** | run historical simulation |

Identifiers stay exact: `trailing_stop`, `structure_tp`, metric names, YAML keys.

---

## 6. Document patterns (project templates)

### 6.1 Audit finding (procedure-friendly)

```markdown
### Finding: <short title>

| Field | Value |
|-------|--------|
| **Claim** | One clear sentence |
| **Severity** | P0 / P1 / P2 / info |
| **Evidence** | path, PID, metric, timestamp |
| **Impact** | What fails or is untrusted |
| **Action** | Imperative steps for the owner |
```

### 6.2 RESEARCH_LOG entry

Keep the existing table format. Write **Summary**, **Decisions**, and **Next action** in STE-aligned sentences:

- short sentences
- active voice
- specific paths and IDs
- one next action

### 6.3 Procedure (runbook)

```markdown
## Procedure: <name>

### Preconditions
- ...

### Steps
1. Do X.
2. If Y, stop and report Z.
3. Verify with: `command`

### Done when
- ...
```

---

## 7. Before / after examples

### Description

| Avoid | Prefer (STE-aligned) |
|-------|----------------------|
| The exporter was observed to have potentially become unresponsive in a manner that might be related to path issues. | The exporter does not respond. Absolute paths still point at `data-mount`. |
| It would be advisable to consider possibly restarting sidecars at some point. | Restart sidecars only after owner order. Leave Champion main running. |

### Procedure

| Avoid | Prefer |
|-------|--------|
| Watching the status might be good to ensure freshness. | Check status age: `stat -c '%y' logs/paper_status/champion_status.json`. |
| Don't really kill things during audit unless needed. | Do not kill or restart soaks during audit without owner order. |

---

## 8. Agent checklist (new prose)

Before you finish an in-scope document:

1. [ ] Text is **new or amended after 2026-07-22** (not a pure historical rewrite).
2. [ ] Sentences are short (≈20 procedure / ≈25 description).
3. [ ] Active voice and clear agents (who does what).
4. [ ] One instruction per step; lists for multi-step work.
5. [ ] Technical terms match project vocabulary; identifiers unchanged.
6. [ ] Evidence uses exact paths, metrics, and quotes.
7. [ ] Critical ops lines start with a command or condition.

---

## 9. What this standard does not claim

- Full legal certification to ASD-STE100 without the official dictionary and trained authoring process.
- That commercial STE checkers are required (optional aids only; STEMG does not endorse specific tools).
- That old audits or logs must be rewritten.

When formal external delivery needs strict dictionary STE, use the **official ASD-STE100** issue and state L3 compliance in that document header.

---

## 10. References

| Resource | URL / path |
|----------|------------|
| Official STE home | https://www.asd-ste100.org/ |
| About STE | https://www.asd-ste100.org/about_STE.html |
| Project agent rules | `AGENTS.md` |
| Research log | `RESEARCH_LOG.md` |
| Activation decision | `docs/decisions/STE100_WRITING_FORWARD.md` |
