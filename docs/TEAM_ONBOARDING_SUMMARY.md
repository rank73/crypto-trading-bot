# Team Onboarding Summary – Design Philosophy Shift

**Project:** Crypto Trading Bot  
**Date:** June 2026  
**Purpose:** Get new team members productive and aligned on the major philosophy shift within the first 1–2 weeks.

---

## The Core Problem (Read This First)

After years of development and a major quality campaign in May 2026, the trading system produces **extremely low trade frequency** — often near zero trades in multi-month windows — even after significant relaxation of filters.

This is **not primarily a tuning problem**. It is a **design philosophy problem**.

**Old Philosophy (current code):**
> Only enter a trade when the full per-candle state is "excellent" according to a long list of sophisticated criteria. Most market conditions are treated as hostile.

**New Philosophy (the shift we are making):**
> Use the rich per-candle state as high-quality information to make reasonable entry decisions, then actively manage the trade (trailing, scaling, early exits, etc.). Filters should be advisory and risk-adjusting, not hard vetoes.

The rich infrastructure we built (per-candle state, hypothetical exits, entry/exit context, observability) is powerful. We have mostly been using it as an extremely strict bouncer rather than as intelligence for decision-making and management.

---

## Top Priorities for Your First 10 Days

### Days 1–2: Context
- Read the full [Handover Document](./HANDOVER_DESIGN_PHILOSOPHY_SHIFT_2026-06.md)
- Read `PRODUCTION.md` and `tasks/lessons.md`
- Run `git log --oneline -30` and read the commit messages from May–June 2026

### Days 3–6: Deep Exploration (Do Not Skip)
- Read and understand:
  - `trading_bot/strategies/state_native.py` and `state_native_ranging.py`
  - `trading_bot/shadow.py`
  - `trading_bot/risk_manager.py` (per-candle sections)
  - `scripts/per_candle_replay.py` (this is your most important tool)
- Reproduce baseline frequency results on at least two windows using the replay tool.

### Days 7–10: Diagnosis + First Experiments
- Map which gates are doing the most damage to frequency.
- Run the first two high-signal experiments:
  1. Heavy regime whitelist relaxation
  2. Legacy path with per-candle entry filters disabled
- Write up results using the experiment template.

---

## Critical Warnings

- **Do not add new sophisticated filters** until you have proven you can generate usable frequency with the existing rich context.
- The current system was deliberately made very cautious. Many of the "obvious" tradable setups you will see on charts are exactly what the model was designed to reject.
- Frequency and quality are in tension. Do not optimize only for one.
- The per-candle state is one of our best assets. The mistake was mostly in *how* we used it.

---

## Key Files & Tools

| Purpose                        | Location                                      |
|--------------------------------|-----------------------------------------------|
| Main philosophy shift context  | `docs/HANDOVER_DESIGN_PHILOSOPHY_SHIFT_2026-06.md` |
| Controlled experiments         | `scripts/per_candle_replay.py`                |
| Rich state + trade analysis    | `scripts/analyze_per_candle_pivot_value.py`   |
| Core state-native logic        | `trading_bot/strategies/state_native*.py`     |
| Per-candle emission & state    | `trading_bot/shadow.py`                       |
| Management logic               | `trading_bot/risk_manager.py`                 |
| Configuration                  | `trading_bot/config.py` + `config.yaml`       |

---

## Success in the First Month

By the end of your first month, the team should have:

- A clear, shared understanding of why the current system is so quiet.
- Quantitative evidence from controlled experiments showing the impact of the major gates.
- At least 2–3 concrete proposals for moving filters from hard gates to advisory mechanisms.
- A working definition of what "success" looks like under the new philosophy (target frequency, acceptable risk metrics, etc.).

---

**This document is intentionally short.** The full context lives in the main handover document and the key files listed above. Use this as your daily reference for the first 1–2 weeks.