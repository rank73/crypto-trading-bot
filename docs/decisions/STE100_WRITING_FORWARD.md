# Decision — Activate ASD-STE100 writing (forward only)

| Field | Value |
|-------|--------|
| **Date** | 2026-07-22 |
| **Status** | **ACCEPTED** |
| **Scope** | All new and amended technical prose in this repo |
| **Retroactive** | **No** |

## Decision

Use **ASD-STE100 Simplified Technical English** writing rules as the project standard for technical prose from **2026-07-22** onward.

Implementation is **forward only**:

- Write new documents in STE-aligned form.
- When you edit an old document, write only the changed sections in STE-aligned form.
- Do **not** rewrite historical text only to meet STE.

## Why

- Clearer audit findings and runbooks
- Faster handoffs between agents and humans
- Less ambiguous ops language (restarts, kills, sample claims)
- Better consistency with evidence-first culture

## Binding reference

Project adaptation (rules + domain terms + scope):

`docs/standards/ASD_STE100_WRITING_STANDARD.md`

Official standard (dictionary + full rule text):

https://www.asd-ste100.org/

## Compliance bar

| Level | Required? |
|-------|-----------|
| L1 writing rules | **Yes** |
| L2 domain technical terms | **Yes** |
| L3 full official dictionary | Optional (formal external docs) |

## Out of scope

- Code identifiers, metric names, config keys, file paths
- Quoted logs and third-party text
- Pure historical archives left unchanged

## Non-goals

- No mass rewrite of `docs/audits/**` history
- No change to economic SOT, soak config, or strategy
- No requirement to buy STE checker software

## Next actions

1. Agents follow `AGENTS.md` → Writing standard section.
2. New `RESEARCH_LOG` / audit / decision prose uses L1+L2.
3. Optional later: owner downloads official STE issue for L3 on selected external docs.
