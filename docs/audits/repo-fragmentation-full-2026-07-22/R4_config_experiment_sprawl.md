# R4 — Config and experiment sprawl

**As of:** 2026-07-22 (session audit, `champion/soak`)  
**Verdict:** **fragmented**  
**Scope bar:** Read-only. No YAML edits. No soak restarts.

## Scope

- Count and group YAMLs under `experiments/configs/`
- Confirm claimed live Champion path (exists, git dirty, arm keys)
- Locate Sacred / `max_volume` path
- Flag research-only configs mixed with production-like names
- Measure near-identical families (micro_entry knobs, exit e1/e2/e3, exact MD5 dups)
- Assess root `config.yaml` vs experiment overlay risk
- Propose archive/quarantine taxonomy (examples only; no moves)

**Sources:** `AGENTS.md`, `00_ORCHESTRATOR.md`, `tasks/champion-config-inventory.md`, `experiments/configs/README.md`, `scripts/launch_d1_soak.sh`, `main.py`, `trading_bot/config.py`, live file inventory, `git status` / `git diff`.

---

## Inventory

### A. Count and groups (`experiments/configs/`)

| Metric | Value |
|--------|------:|
| YAML files (recursive) | **108** |
| Tracked by git | **101** |
| Untracked | **8** (all micro_entry family) |
| Git-modified (working tree) | **1** (live Champion) |
| Nested `research/` | **4** |
| Root `README.md` | present (stale — Jun 2026 IL era) |

**Prefix groups** (basename heuristics; one file → one group):

| Count | Group | Role (audit class) |
|------:|-------|--------------------|
| 26 | `test_*` | Closed IL / three-way / holdout research |
| 21 | `ablation_*` | Closed phase E/F/F+1 / upstream / LVR / GRC |
| 15 | `trail_ablation_*` | Closed trail matrix |
| 7 | `paper_stoch_*` micro_entry | Closed micro-entry research (untracked) |
| 6 | `simplification_*` | Closed S1–S6 simplification path |
| 6 | `max_volume*` | Sacred comparator + layer variants |
| 5 | `paper_stoch_minimal` (non-micro) | Live SOT + lineage soaks |
| 5 | misc legacy (`baseline`, `hybrid`, `raw_legacy`, `no_hard_blacklists`, `bad_regime_*`) | Obsolete |
| 4 | `research/` | Closed research snapshots |
| 3 | `broad_*` | Closed multi-period table builds |
| 2 | `regime_adaptive*` | Closed ensemble experiments |
| 2 | `paper_richer*` | Closed richer paper path |
| 2 | `holdout_*` | Closed holdout |
| 2 | `aggressive_*` | Obsolete (exact MD5 twins) |
| 1 | `H-1001_*` | Closed offline vessel |
| 1 | `micro_entry_playbook_v1.yaml` | Closed playbook fragment |
| 1 | other | residual |

**Rough purpose mix:** ~1 live + ~1 comparator + ~100 research/closed/obsolete.

### B. Claimed live Champion

| Item | Value |
|------|--------|
| **Claimed path (AGENTS / spine / launcher)** | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| **File exists** | Yes (`9254` bytes; mtime 2026-07-21 20:16) |
| **`paper_soak_arm`** | `champion_bc72h_progress_dynamic` |
| **`mode`** | `paper` |
| **Launcher default** | `scripts/launch_d1_soak.sh` → `CHAMPION_CFG` (same path) |
| **Git tracked** | Yes |
| **Working tree dirty** | **Yes** — `M experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| **Diff vs HEAD** | +59 / −17 lines (`git diff --stat`) |
| **Last commit touching file** | `fe6b441` 2026-07-14 — *fix(wave1): champion trail/restore/funding/identity…* |
| **Inventory doc** | `tasks/champion-config-inventory.md` last synced **2026-07-10** (stale vs live) |

**Uncommitted live deltas (HEAD → working tree):**

| Area | HEAD | Working tree (runtime risk if process used dirty file) |
|------|------|--------------------------------------------------------|
| `structure_tp` | absent | **enabled**, `mode: extended_only`, 30d close lookback |
| `live_entry_guards.global.max_same_side_symbol` | 3 | **5** |
| `slot_release` | basic preserve 0.6% / min_age 4h | exceptional-incoming, BE victim floor, preserve 1.2%, min_age 6h |
| `bear_trend` caps | max_open 2 | max_open **4** + dynamic_scale_in |
| `rthi_shadow_tags` | absent | **enabled** + worktree path under `../worktrees/...` |

**Header honesty:** YAML name is historical (`stoch_minimal`). File header states Wave 1 live identity is **not** pure S4 stoch-only (`strategy_preset` / ensemble note). Agents must not assume S4 purity from the filename.

### C. Sacred / max_volume

| Item | Value |
|------|--------|
| **Comparator path** | `experiments/configs/max_volume.yaml` |
| **Exists** | Yes (`14264` bytes; 2026-06-19) |
| **Launcher** | `SACRED_CFG` in `launch_d1_soak.sh` |
| **Arm binding** | env `PAPER_SOAK_ARM=sacred` (YAML has **no** `paper_soak_arm` key) |
| **`mode`** | `paper` |
| **Git dirty** | No (clean at audit) |
| **Siblings** | `max_volume_layer.yaml`, `max_volume_layer_rich_60d.yaml`, `max_volume_layer_rich_test.yaml`, `max_volume_pruned.yaml`, `max_volume_pruned_layer_rich_60d.yaml` |

Sacred is volume comparator only. Do not use Sacred PnL as Champion economics.

### D. Research mixed with production-like names

| Pattern | Risk |
|---------|------|
| `paper_stoch_minimal_v1_*` | Looks like live soak family; most are lineage or research forks |
| `paper_stoch_minimal_v1_micro_entry_*` | Explicit **NOT for soak** in headers; still share champion parent text and `paper_stoch_minimal` prefix → status path heuristics may treat as champion |
| `paper_stoch_minimal_v1_testnet.yaml` | Header still says “champion soak config (2026-06-19)” — **stale identity** vs current dynamic_guards SOT |
| `H-1001_integrity_frozen_stoch_minimal.yaml` | Correct closed header; runbooks still cite it for infra health examples |
| `max_volume*` | Sacred live comparator vs five research layer variants in same folder |
| `experiments/configs/README.md` | Promotes Jun 2026 `test_*_fixed` IL configs as “key promoted”; **does not name** live Champion |
| Handoffs `paper_stoch_minimal_v1_scalp_1m.yaml` | Referenced in docs; **file absent** in this tree |

### E. Near-identical / duplicate configs

#### Exact MD5 twins

| MD5 (prefix) | Files |
|--------------|-------|
| `085f1c0c…` | `aggressive_brake_relaxation.yaml` ≡ `aggressive_brakes_full_permissive.yaml` |
| `02be79be…` | `test_2026_previous_pers.yaml` ≡ `test_rich_2026_pers_ctx.yaml` |

#### Micro-entry exit family (e1 / e2 / e3)

Parent: champion C0 copy. Headers mark **NOT for soak**.

| Pair | Value key diffs (flat) |
|------|------------------------:|
| e1 vs e2 | **4** (trail knobs + `paper_soak_arm`) |
| e1 vs e3 | **4** |
| e2 vs e3 | **5** |

Differ only on `trailing_stop.*` thresholds and arm name. Full ~270-line champion clones for 3–5 scalar knobs.

#### Micro-entry playbook knobs (knob1–4)

| Pair | Value diffs | Structural note |
|------|------------:|-----------------|
| knob1 vs knob2/3/4 | ~5 | knob1 keeps arm `micro_entry_v1`; others reuse **`champion_bc72h_progress_dynamic`** |
| knob2 vs knob3 | **0** values | differ by blacklist key shape only |
| knob2 vs knob4 | **0** values | knob4 adds side blacklist |
| knob3 vs knob4 | **0** values | knob4 adds strategy blacklist |

**P1 concern:** knob2–4 set `paper_soak_arm: champion_bc72h_progress_dynamic` while headers say research-only. If launched without status env override, metrics/status may **collide** with live Champion arm.

#### Trail / ablation families

- 15 `trail_ablation_*` and 21 `ablation_*` are intentional matrix snapshots (not byte-identical pairs found in pairwise scan).
- They still sit next to live SOT with no `archive/` boundary.

### F. Root `config.yaml` vs experiment overlay

| Fact | Detail |
|------|--------|
| Root path | `./config.yaml` |
| Size | **47950** bytes; ~95 top-level keys |
| Champion YAML size | **9254** bytes; ~77 top-level keys |
| Load model | **Full replace**, not merge: `Config(config_path=…)` → `yaml.safe_load` that file only (`trading_bot/config.py`) |
| Default without `--config` | `config.yaml` (`main.py`) |
| Soak path | Always should use `--config experiments/configs/…` via launcher |
| Root `paper_soak_arm` | **absent** |
| Root `enable_funding_accrual` / `max_hold_hours` / `live_entry_guards` | **absent** (code defaults apply) |
| Code default `fee_rate` if missing | **0.0006** (Champion and root both set **0.001**) |
| Root git status | Clean in this sample (not modified) |

**Risk:** `python main.py` with no `--config` starts a **different economic identity** (legacy root YAML, missing funding/hold/guard keys). Agents that “quick run paper” from root pollute ops and mental model.

**Not an overlay system:** experiment YAMLs are standalone snapshots. Lineage is copy-paste, not inherit. That drives sprawl (each knob trial clones full Champion).

### G. Adjacent YAML outside `experiments/configs/` (map only)

| Location | Note |
|----------|------|
| Root `config.yaml` | Default / legacy ops config |
| `experiments/tp_phase_viability/**` | Validation grafts (bc4 etc.) |
| `.worktrees/hybrid-wiring-spike/**` | Nested stale config mirror |
| Worktrees under `../worktrees/…` | Parallel soaks may use **other** checkouts’ YAMLs (out of this tree count) |

---

## Findings

### F-R4-001 — Live Champion YAML is dirty vs git HEAD

- **Severity:** **P0**
- **Claim:** The claimed economic SOT file on disk does not match committed `champion/soak` history for capacity, structure TP, and RTHI shadow tags.
- **Evidence:**
  - Path: `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`
  - `git status`: `M` on that path
  - `git diff`: +59/−17; HEAD has no `structure_tp` / `rthi_shadow_tags`; working tree enables both; guards expanded (same-side 3→5, etc.)
  - Launcher binds this path as `CHAMPION_CFG`
- **Impact:** Restart or audit-from-git cannot reconstruct live economics. Inventory doc and freeze tag lag runtime. Measurement claims may mix pre/post dirty knobs.
- **Action:**
  1. Owner decides: commit dirty SOT, or restore HEAD and document intentional live drift.
  2. Sync `tasks/champion-config-inventory.md` to effective knobs after decision.
  3. Fingerprint process `config_path` + file hash in status/exporter (cross-link R1/R7).

### F-R4-002 — Flat archive: ~108 YAMLs, one live, one comparator

- **Severity:** **P1**
- **Claim:** Live, comparator, closed research, and obsolete configs share one directory with no taxonomy boundary.
- **Evidence:** Inventory tables §A; `experiments/configs/README.md` still promotes Jun 2026 IL `test_*_fixed` as “key promoted”; does not list Champion SOT.
- **Impact:** Agents pick wrong config. Research re-launch risk. Onboarding cost high.
- **Action:**
  1. Rewrite `experiments/configs/README.md` SOT table: live | comparator | closed | obsolete.
  2. Add quarantine layout (see §Recommended taxonomy). Do not mass-move without owner order and path-update PR.

### F-R4-003 — Micro-entry research forks use Champion arm name

- **Severity:** **P1**
- **Claim:** Closed micro-entry knob configs reuse `paper_soak_arm: champion_bc72h_progress_dynamic` and the `paper_stoch_minimal` filename prefix.
- **Evidence:**
  - Untracked: `paper_stoch_minimal_v1_micro_entry_playbook_v1_knob{2,3,4}.yaml` (arm value as loaded)
  - Headers: “NOT for soak” / “NOT for live soak”
  - Status routing docs: `paper_stoch_minimal*` → `champion_status.json` (handoffs)
- **Impact:** Accidental launch collides with Champion status, ledger, Grafana arm labels.
- **Action:**
  1. Quarantine micro_entry YAMLs under `experiments/configs/archive/research-closed/micro_entry/`.
  2. Before any re-run, force unique `paper_soak_arm` + `PAPER_STATUS_FILE` (do not share champion paths).
  3. Prefer overlay fragments over full Champion clones for future trials.

### F-R4-004 — Root `config.yaml` is a second full economic identity

- **Severity:** **P1**
- **Claim:** Default `main.py` load uses root `config.yaml` (48 KB), not Champion; load is replace-not-merge; root lacks Champion economics keys.
- **Evidence:** `main.py` default `config_path = 'config.yaml'`; `Config._load_yaml_config` single-file load; root missing `enable_funding_accrual`, `max_hold_hours`, `live_entry_guards`, `paper_soak_arm`.
- **Impact:** Unqualified `python main.py` is not Champion. Silent identity swap in ad-hoc runs and some scripts.
- **Action:**
  1. Treat root YAML as **legacy bootstrap / non-SOT**.
  2. Document fail-closed: soak scripts must require `--config` under `experiments/configs/` live path.
  3. Optional later: refuse paper soak start if path is root `config.yaml` without explicit override flag.

### F-R4-005 — Near-duplicate research clones (micro exit e*, playbook knobs)

- **Severity:** **P2**
- **Claim:** Seven micro_entry playbook/exit YAMLs are near-full Champion copies that differ by a handful of keys; two aggressive_* and two test_* pairs are byte-identical.
- **Evidence:** Flat value-diff counts §E; MD5 twins §E; untracked set of 8 micro files.
- **Impact:** Diff noise; git status pollution; false sense of many active strategies.
- **Action:** Archive closed program YAMLs; keep one MANIFEST that records knob deltas only.

### F-R4-006 — Stale identity labels on lineage configs and docs

- **Severity:** **P2**
- **Claim:** Older `paper_stoch_minimal_v1_testnet.yaml` and configs README still speak as if they are current champion / promoted SOT.
- **Evidence:** testnet header “champion soak config (2026-06-19)”; README “Key promoted configs (as of June 2026)” lists only `test_*_fixed` IL files; `tasks/champion-config-inventory.md` synced 2026-07-10 without structure_tp/RTHI.
- **Impact:** Agent bootstrap error (wrong SOT). Cross-link R3 docs bootstrap.
- **Action:** Add “SUPERSEDED by dynamic_guards” banners; point README at AGENTS live identity table.

### F-R4-007 — H-1001 closed vessel correctly labeled but still co-located

- **Severity:** **info**
- **Claim:** `H-1001_integrity_frozen_stoch_minimal.yaml` header correctly forbids live SOT use; file remains next to live Champion.
- **Evidence:** File header STATUS CLOSED 2026-07-16; AGENTS non-goal; `docs/runbooks/INFRA_HARDENING_OPS.md` still uses H-1001 path in example command.
- **Impact:** Low if headers read; residual mis-pick risk.
- **Action:** Move to `archive/research-closed/H-1001/` when quarantine lands; update runbook example to Champion path for live ops checks.

### F-R4-008 — Sacred lacks in-YAML arm key

- **Severity:** **info**
- **Claim:** Sacred identity depends on launcher env `PAPER_SOAK_ARM=sacred`, not on `max_volume.yaml` content.
- **Evidence:** `max_volume.yaml` has no `paper_soak_arm`; `launch_d1_soak.sh` sets env.
- **Impact:** Manual `main.py --config max_volume.yaml` may mis-label status/metrics.
- **Action:** Prefer launcher; optional add `paper_soak_arm: sacred` in YAML under owner change control (not done in this audit).

---

## Recommended taxonomy (do not move in this audit)

| Class | Meaning | Example current paths |
|-------|---------|----------------------|
| **live** | Sole economic SOT | `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| **comparator** | Parallel volume arm only | `max_volume.yaml` |
| **research-active** | May re-run with new charter | (none required today; optional lineage `*_progress_soak.yaml` if owner keeps) |
| **research-closed** | Finished program, keep for repro | micro_entry*, H-1001, trail_ablation_*, ablation_*, simplification_*, test_*, paper_richer*, research/* |
| **obsolete** | Superseded or byte-dup junk | `aggressive_*` twins, `baseline.yaml`, `raw_legacy.yaml`, `hybrid.yaml` |

### Example quarantine layout (illustrative only)

```text
experiments/configs/
  LIVE.md                          # pointer only: champion path + arm + hash policy
  paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml   # live
  max_volume.yaml                  # comparator (or configs/comparator/)
  archive/
    research-closed/
      micro_entry/                 # 8 untracked micro YAMLs
      h1001/
      trail_ablation/
      ablation_phase_e_f/
      il_test_matrix/              # test_*, broad_*, holdout_*
      simplification/
    obsolete/
      aggressive_brakes/
      raw_legacy/
  research/                        # keep or nest under archive
```

**Move rules (for a later owner PR):**

1. Update every launcher/runbook path in the same PR.
2. Keep git history (`git mv`).
3. Do not change live file contents in the move PR.
4. Resolve F-R4-001 (commit or restore dirty Champion) **before** quarantine.

---

## Cross-links

| Agent | Topic |
|-------|--------|
| **R1** | Confirm running process `config_path` and whether it loaded dirty file |
| **R2** | Dirty tree includes this YAML; untracked micro_entry set |
| **R3** | AGENTS vs README vs inventory staleness; NEW_INSTANCE startup still IL-era |
| **R5** | Status path heuristics on `paper_stoch_minimal*` prefix |
| **R7** | Launcher env Sacred arm; RTHI path on worktree mount |
| **R8** | Closed programs (micro entry, H-1001, trail, simplification) inventory |

---

## Open questions

1. Did the running Champion process start from the dirty working tree or from an older on-disk copy? (R1 process cmdline + hash.)
2. Should uncommitted `structure_tp` / capacity / RTHI shadow tags become committed Wave-N identity, or were they emergency edits?
3. Are any worktree soaks still pointing at this checkout’s `experiments/configs/` vs their own trees?
4. Owner preference: keep full clone YAMLs for repro, or generate matrix rows from a single base + overlay JSON?

---

## Verdict summary

**Fragmented.** One true live path is documented and present, but it is **git-dirty** relative to HEAD, sits among **~100** research/obsolete YAMLs, and competes with a large root `config.yaml` default. Micro-entry closed research reuses Champion naming and arm IDs. Archive taxonomy is missing; configs README still sells the Jun 2026 IL matrix as “promoted.”

### Top findings (priority)

1. **F-R4-001 (P0)** — Live Champion YAML dirty vs git (structure_tp, capacity, RTHI).  
2. **F-R4-002 (P1)** — Flat sprawl + stale README SOT story.  
3. **F-R4-003 (P1)** — Micro-entry forks reuse Champion arm / prefix.  
4. **F-R4-004 (P1)** — Root `config.yaml` default identity trap.  
5. **F-R4-005 (P2)** — Near-dup / exact-dup research clones.

---

*End R4. Write-only deliverable for campaign `docs/audits/repo-fragmentation-full-2026-07-22/`.*
