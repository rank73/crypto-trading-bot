# Champion Program Spine — living economic program

**Read this first** before H-1001 docs, offline kill reports, or new hypothesis theater.  
**Status:** ACTIVE  
**Updated:** 2026-07-16  

---

## One-screen hierarchy

| Priority | Subject | Role |
|---------:|---------|------|
| **1** | **Champion soak** | Sole **live economic source of truth** |
| **2** | Sacred (`max_volume`) | Multi-market **comparator only** — never peer / never promotion gate |
| **3** | H1 / H-1001 offline harness | Historical / measurement gold for **path honesty** — **not** a replacement for Champion |

**H-1001 is CLOSED research** (`docs/decisions/H-1001_CLOSED.md`). Do not treat it as the main plot.

---

## What Champion is

Live paper soak of the **regime-engineering program**:

1. **Phase A — LVR first (known concentration)**  
   `low_vol_ranging` dominated activity. That was the **starting condition**, not a late surprise. Work turned LVR from worst-ish to best-worked regime via backtests + paper soaks.

2. **Phase B — transfer method to bear regimes**  
   Same style of work applied to **bear_trend** and **bear_chop** (filters, exits, guards, caps, grafts such as bear bc4 geometry).

3. **Phase C — Champion as vehicle**  
   Multi-day (12+ day lineage) paper soak as the economic subject under real regime mix and ops load — not a one-shot offline fold.

Champion is **intentionally not a star-or-kill daily scoreboard**. It is realism + transfer evidence + ops integrity under the stack you chose.

---

## Live identity (do not “fix” to H-1001 minimal)

| Item | Value |
|------|--------|
| **Git branch (SOT)** | **`champion/soak`** (remote `origin/champion/soak`) |
| **Freeze tag** | `champion-soak-2026-07-16` |
| **Not Champion** | `research/rthi-batch-corpus` (RTHI only); `origin/integration/transition-post-batch2` tracks RTHI history — do not pull as Champion update |
| **Config** | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| **Arm** | `champion_bc72h_progress_dynamic` |
| **Status** | `logs/paper_status/champion_status.json` |
| **Ledger** | `logs/paper_status/ledger/champion_*` |
| **Economic subject** | `champion_soak` |
| **Primary TF** | **15m** (thesis / geometry / regime) |
| **Micro TF** | **1m** via `micro_confirmation` — **by design** |
| **Trail** | OFF (post-fix discipline; sentinel: no `trailing_stop` while config trail off) |
| **IL / dynamic ensemble** | OFF |
| **Funding** | ON · max_hold 336h · fee 0.001 |

Note: YAML name contains historical “stoch_minimal”; live preset identity has been **`stoch_rsi_ens`** (Wave 1). Do not assume pure S4 stoch-only without reading status + inventory.

Inventory: `tasks/champion-config-inventory.md`

---

## Dual timescale (intentional — not integrity leakage)

Champion **peeks at 1m on purpose** so it does not wait on 15m alone for every action quality judgment.

| Layer | Role |
|-------|------|
| **15m primary** | Structural thesis, regime, SL/TP geometry, hold logic |
| **1m micro** | Confirmation, veto/resize, intrabar health, faster sensing |

**Integrity language that fits Champion:**

- Do not treat unfinished **15m** bars as finished **15m** primary signals.  
- **Do** use finished/fresh **1m** data as the official micro channel.  
- Offline H-1001-style “primary-only closed-bar vessel” is a **partial proxy**, not full Champion parity, unless micro is modeled or the comparison is explicitly labeled primary-only.

Disabling 1m micro “for H-1001 purity” is a **regression**, not a fix.

---

## How to judge Champion (program bars)

Use these — **not** “H-1001 offline LVR &lt; 70% PnL or kill”:

1. **Regime transfer:** Are bear_trend / bear_chop producing real closed activity and readable economics after the LVR playbook was applied?  
2. **Ops integrity:** Equity drift ~0; trail-off sentinel holds; purge/trail contamination windows excluded from edge reads.  
3. **Dual-TF honesty:** Micro layer active as designed; don’t claim pure 15m-only path.  
4. **Sample quality:** Prefer clean post-fix / post-incident windows over all-time contaminated ledgers.  
5. **Iterate when you have a reason** — owner-driven changes, not agent hypothesis churn.

“Not a star performer yet” ≠ program invalid.

---

## What agents must not do

- Restart H-1001 forays or imply research closeout voids Champion history  
- Replace Champion with `H-1001_integrity_frozen_stoch_minimal.yaml`  
- Strip bear `exit_strategy` grafts or dynamic guards for “minimal freeze”  
- Conflate sacred volume baseline with Champion economics  
- Open new H-IDs that re-litigate the same offline vessel without user charter  

---

## Measurement hygiene still in force (shared code)

From integrity freeze / H-1001 plumbing — **kept**, does not reopen H-1001:

- Trail default OFF  
- Offline next-open fill helpers when running harness baselines  
- Startup effective-param dumps  
- Contract unit tests  

Optional future (non-blocking): explicit champion YAML labels for `closed_bar_signals_only` + `backtest_realism.fill_mode` + champion-native trial_family — **without** H-1001 IDs.

---

## Key timeline anchors (non-exhaustive)

| When | What |
|------|------|
| Pre-July soak program | LVR-first hardening; Gate D / soak realism path |
| ~2026-07-04+ | Champion cumulative soak lineage |
| 2026-07-06+ | Dynamic guards / bc72h progress champion path |
| 2026-07-07–08 | Trail incident (ops) — fixed; contaminates some history |
| 2026-07-09 | E2E diagnostic; bear exit graft notes |
| 2026-07-13 | Phase F / F+1 cap + slot_release work |
| 2026-07-14 | Wave 1 post-fix soak identity |
| 2026-07-15 | H-1001 offline validation **KILL** (vessel only) |
| 2026-07-16 | H-1001 **CLOSED**; this spine is canonical |

---

## Links

| Doc | Path |
|-----|------|
| **Agent rules (Champion)** | `AGENTS.md` |
| H-1001 closed | `docs/decisions/H-1001_CLOSED.md` |
| H-1001 validation | `docs/decisions/H-1001_VALIDATION.md` |
| Integrity freeze | `docs/decisions/INTEGRITY_FREEZE.md` |
| Champion config inventory | `tasks/champion-config-inventory.md` |
| Jul 9 diagnostic | `docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md` |
| Paper soak summary | `tasks/paper-soak-summary.md` |
