# R2 — Git / Worktree / Pollution

**As of:** 2026-07-22T20:47:29Z  
**Agent:** R2  
**Verdict:** fragmented  
**Repo:** `.`  
**Branch tip:** `champion/soak` @ `aade5c1` = `origin/champion/soak` (no ahead/behind)  
**Stance:** read-only on history and worktrees; this file is the only write.

---

## Scope

Checks completed:

1. `git status -sb`, branch vs origin, dirty counts by category.
2. Nature of staged `src/` deletions (product vs pollution, size, ignore rules, commit risk).
3. `git worktree list` plus host dir `../worktrees/`.
4. Sibling checkouts under `<local-data-dir>/projects/`.
5. Large on-disk artifacts and tracked near-junk.
6. Dirty economic-related paths (paths only; no secret diffs).
7. Safe cleanup slices for the owner (no destructive git executed).

Seeds re-verified against live state: `docs/audits/FILE_SYSTEM_MAP.md` (2026-07-17), `.gitignore`, campaign `00_ORCHESTRATOR.md`.

---

## Inventory

### 1. Git status summary

| Metric | Value |
|--------|------:|
| Branch | `champion/soak` |
| Upstream | `origin/champion/soak` @ same SHA `aade5c1` |
| Ahead / behind | 0 / 0 |
| Total porcelain lines | **1996** |
| Staged deletions (`D `) | **1903** (all under `src/`) |
| Unstaged modified (` M`) | **39** |
| Untracked (`??`) | **54** |
| Staged modifications | **0** |

**Category counts (all porcelain states):**

| Prefix | Count | Notes |
|--------|------:|-------|
| `src/` | 1903 | Staged delete only |
| `trading_bot/` | 22 | 19 modified + 3 untracked |
| `docs/` | 21+ | Many untracked audit/decision dirs |
| `tests/` | 20+ | Modified + untracked |
| `scripts/` | 14+ | Modified + untracked |
| `experiments/` | 10+ | Modified Champion YAML + untracked micro configs |
| Root / other | few | `AGENTS.md`, `CHANGELOG.md`, `RESEARCH_LOG.md`, `PHASE_STATUS.md`, `monitoring/`, `multi_scale_path_research/` |

**Unstaged product delta (non-`src`):** 39 files, **+3337 / −284** lines (approx. from `git diff --stat`).

**Remotes:**

| Remote | URL |
|--------|-----|
| `origin` | `<your-git-remote>` |
| `github` | same as origin |
| `integration` | **self-loop** → this repo path |

### 2. What is `src/`?

| Fact | Value |
|------|--------|
| Product? | **No** — Grok/Claude-style interactive CLI/TUI (TS/TSX). |
| On disk now | **Missing** (`src/` directory not present) |
| In `HEAD` / `origin/champion/soak` | **1903 paths**, ~**29.1 MB** blob payload |
| Index state | **Staged for deletion** (1903 files, **514 011** lines deleted in index) |
| `.gitignore` | Line 40: `src/` — ignores **new** untracked paths only |
| How it entered history | Bulk add commit `9a759e9` (2026-04-06, message `asdf`); still ancestor of tip |
| FILE_SYSTEM_MAP claim | “~35 M; gitignored for new work, still tracked” — **size ~29 MB in tree; on-disk tree already gone; still in HEAD; staged out of index** |

`.gitignore` comment (project intent):

> The `src/` directory contains the full Grok interactive CLI/TUI source. It is not part of the crypto-trading-bot project…

**Commit / push risk:**

| Action | Effect |
|--------|--------|
| `git commit` **now** (no `-a`) | Commits **only** the 1903 `src/` deletions. Product WIP stays unstaged. This is the **intended** cleanup if done as a single chore commit. |
| `git commit -a` / `git add -A` then commit | Mixes product + economic YAML + tests with the TUI delete. **High confusion risk.** |
| Push of a pure `src/` removal | Shrinks future checkouts; history still holds blobs until optional later GC/filter. Safe for product identity if message is clear. |
| Accidental `git restore --staged src/` + restore | Would re-materialize ~29 MB TUI into the working tree (and re-pollute status if not ignored properly for tracked files). |

**Verdict on `src/`:** pollution, not product. Removal is already prepared in the index. Keep it **isolated** from product commits.

### 3. Worktrees

`git worktree list` → **18** entries (1 main + 17 linked).

| Path | Branch | HEAD (short) | Disk | Notes |
|------|--------|--------------|------|-------|
| `.../crypto-trading-bot-clean` | `champion/soak` | `aade5c1` | **6.2G** tree | Live economic SOT checkout |
| `.../worktrees/.../backtester-rich-state-integration-prep` | `backtester-rich-state-integration-prep` | `33d8cad` | 47M | |
| `.../breakout-momentum-v1` | `research/breakout-momentum-v1` | `5147a22` | 55M | Closed research (per tip message) |
| `.../champion-scalp-1m` | `experiment/champion-scalp-1m` | `198af06` | **456M** | logs ~403M |
| `.../grc-bear-spot` | `research/grc-bear-spot` | `a8df089` | **469M** | logs ~415M; soak research |
| `.../learn-trade-btc` | `experiment/learn-trade-btc` | `cfe253d` | 63M | **BROKEN gitdir** (see F-R2-004) |
| `.../lookout-remediation` | `integration/lookout-remediation` | `e51da6f` | 52M | |
| `.../next-champion-research` | `research/next-champion-discovery` | `949cfd3` | **500M** | logs+data heavy; tip ahead of origin by 7 |
| `.../opportunity-perception-rthi` | `research/rthi-batch-corpus` | `6c4458f` | **339M** | RTHI research |
| `.../phi-shift-confirmation-advisory` | `phi-shift-confirmation-advisory` | `48e5d02` | 47M | Stale prep |
| `.../phi-shift-confirmation-ready` | `phi-shift-confirmation-ready` | `4cc8742` | 47M | Stale prep |
| `.../regime-adaptive-ensemble-dynamic` | `regime-adaptive-ensemble-investigation` | `d192b20` | 53M | |
| `.../stoch-upstream-signal-quality-2026-06` | `stoch-upstream-signal-quality` | `67ca817` | 80M | |
| `.../strategy-quality-gates-review` | `strategy/quality-gates-review` | `9cfa07f` | 47M | |
| `.../trailing-ablation-v2-202607` | `research/trailing_ablation_v2_202607` | `b506e01` | 58M | Tip says campaign CLOSED |
| `.../volume-spike-prediction-v1` | `research/volume-spike-prediction-v1` | `9330893` | 55M | |
| `...-clean/.worktrees/hybrid-wiring-spike` | `spike/hybrid-forward-wiring` | `2ca0621` | ~49M parent | Nested under main repo |
| `.../shadow-batch2-exit-context` | `batch2/exit-and-context` | `d450c46` | 48M | Separate project path; still linked worktree |

**Host dir:** `../worktrees/` — **15** subdirs, all present as named above (plus no bare/orphan dirs without `.git` file). Total worktree disk ≈ **2.4G**.

Local branches in main repo: **23** (includes worktree-attached and unattached: e.g. `main`, `wave1c/sizing-context`, `minimal-core-2026-06`, `reboot/lean-v1-2026-06-15`).

### 4. Other checkouts / name collisions

| Path | Git? | Branch / tip | Size | Role |
|------|------|--------------|------|------|
| `.../projects/crypto-trading-bot-clean` | Yes | `champion/soak` @ `aade5c1` | **6.2G** | **Canonical live repo** |
| `.../projects/crypto-trading-bot` | Yes (unrelated) | `master` @ `888e690` “Initial commit” | **572K** | Old April scaffold; **not** a worktree of clean |
| `.../projects/crypto-trading-research` | Yes, empty history | “No commits yet on master” | **576K** | Empty / unused |
| `.../projects/shadow-batch2-exit-context` | Linked worktree | `batch2/exit-and-context` | 48M | Batch2 shadow research |

**Name risk:** `crypto-trading-bot` vs `crypto-trading-bot-clean` — short name is **not** the living product. Agents that `cd` to the short path hit a dead scaffold.

### 5. Large artifacts (disk vs git)

**On disk (main checkout), re-verify vs FILE_SYSTEM_MAP:**

| Path | Disk | Gitignore | Tracked? |
|------|------|-----------|----------|
| `logs/` | **2.9G** | yes (`logs/`) | no (0 paths) |
| `data/` | **2.2G** | partial | **3 paths** (`ETHUSDT.csv` + 2 download scripts) |
| `data/historical/` | **2.1G** | yes | no |
| `.git/` | **839M** | n/a | n/a |
| `src/` | **0** (absent) | yes for new | still in **HEAD** tree |
| `trading_bot.db` | absent | yes | n/a |
| `.coverage` | 52K | **not ignored** | **yes — tracked** |
| `.env` | present | yes | not tracked (do not commit) |

**Tracked near-junk (examples):**

| Path | ~Size | Issue |
|------|------:|-------|
| `.coverage` | 53 KB | Coverage binary in tree |
| `optimization_results/*.html` | ~4.8 MB ×2 | Regenerable Optuna HTML |
| `data/ETHUSDT.csv` | 558 KB | Sample market CSV in git |
| `tests/OLD/` | **35** tracked files | Dir is gitignored for *new* files; old paths still tracked |
| `STRATEGY_REFINEMENT_WORKTREE_PLAN.md` | ~1.1 MB | Oversized plan markdown |

**Largest worktree local state:** CapV2 / GRC / next-champion / RTHI hold hundreds of MB of **logs/** and some **data/** (gitignored locally; inflate host disk).

### 6. Dirty economic-related paths (paths only)

Unstaged modified (live-identity / ops surface):

- `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`
- `scripts/launch_d1_soak.sh`
- `scripts/paper_soak_watchdog.py`
- `scripts/restart_champion_signal_watcher.sh`
- `scripts/watch_champion_human.py`
- `monitoring/systemd/paper-soak-monitoring.service`
- `AGENTS.md`
- `trading_bot/engine.py`
- `trading_bot/execution.py`
- `trading_bot/execution_helpers.py`
- `trading_bot/live_signal_filters.py`
- `trading_bot/risk_manager.py`
- `trading_bot/soak_metrics.py`
- `trading_bot/soak_persistence.py`
- `trading_bot/status_snapshot.py`
- `tests/test_champion_signal_watcher_health.py`
- `tests/test_paper_soak_watchdog.py`
- `tests/test_soak_metrics_dedupe.py`
- `tests/test_soak_persistence.py`
- `tests/test_watch_champion_human_rollover.py`

Untracked economic-adjacent (not necessarily live SOT):

- `scripts/amend_champion_structure_tp.py`
- `scripts/restore_champion_legs_after_structure_tp_incident.py`
- `trading_bot/structure_tp.py`
- `tests/test_structure_tp.py`
- `docs/audits/champion-soak-e2e-2026-07-19/`
- `docs/audits/champion-soak-e2e-2026-07-22/`
- `docs/audits/champion-deep-e2e-2026-07-20/`
- `docs/audits/CHAMPION_SOAK_CALL_GRAPH.md`
- Multiple `experiments/configs/paper_stoch_minimal_v1_micro_entry_*.yaml` (research overlays)

**Do not treat uncommitted Champion YAML as equal to frozen tag identity without an owner review of the diff.**

---

## Findings

### F-R2-001 — Working tree is a mixed pollution + product war zone

- **Severity:** P1  
- **Claim:** One checkout holds ~1900 staged TUI deletes plus ~93 non-`src` dirty product/docs paths; any broad `git add` risks a toxic commit.  
- **Evidence:** `git status --porcelain` → 1996 lines; 1903 `D  src/...`; 39 ` M`; 54 `??`. Branch equals origin at `aade5c1`.  
- **Impact:** Agents and humans cannot trust “commit the soak fixes” without first triaging index vs worktree. Economic YAML may ship next to TUI deletion or research junk.  
- **Action:**  
  1. Keep index as **src-only** until that chore commits, **or** unstage deliberately if owner wants product first.  
  2. Never run `git add -A` / `git commit -a` on this tree.  
  3. Slice commits: (a) `src/` removal chore, (b) ops/soak measurement, (c) research/docs, separately.

### F-R2-002 — Non-product `src/` still ships on `origin/champion/soak`

- **Severity:** P1  
- **Claim:** ~29 MB / 1903 files of TUI source remain in the published Champion tip tree even though working tree deleted them and `.gitignore` bans re-add.  
- **Evidence:** `git ls-tree -r HEAD --name-only src/ | wc -l` → 1903; blob sum ≈ 30 512 631 bytes; same count on `origin/champion/soak`; introduced in `9a759e9` (`asdf`, 2026-04-06); staged `git diff --cached` → 514 011 deletions.  
- **Impact:** Fresh clones still get TUI noise; code search and mental model stay polluted; FILE_SYSTEM_MAP “on disk ~35M” is stale (disk gone).  
- **Action:** Owner: single chore commit of staged `src/` deletes with message like `chore: remove accidental Grok TUI src/ from Champion tree`. Do not mix with strategy or YAML. Push only after review of `git diff --cached --stat` (expect only `src/`).

### F-R2-003 — Broken worktree `learn-trade-btc` (data-mount alias)

- **Severity:** P1  
- **Claim:** One registered worktree points at a missing mount path and is not a usable git repo.  
- **Evidence:**  
  - File `../worktrees/learn-trade-btc/.git` contains:  
    `gitdir: <local-data-dir>/projects/crypto-trading-bot-clean/.git/worktrees/learn-trade-btc`  
  - That `data-mount` path does not exist.  
  - `git -C .../learn-trade-btc rev-parse` → fatal not a git repository.  
  - Metadata still exists under `.../data-mount/.../.git/worktrees/learn-trade-btc` on the real mount.  
- **Impact:** `git worktree list` lies about health; any script that iterates worktrees can fail; confuses soak inventory (Capacity-related experiment name).  
- **Action:** Owner: repair gitdir to `data-mount` **or** `git worktree remove` / prune after confirming no needed unique commits (`experiment/learn-trade-btc` @ `cfe253d`). Do not delete blindly if branch has unique research.

### F-R2-004 — Dirty Champion economic surface not equal to git tip

- **Severity:** P1  
- **Claim:** Live SOT config and soak ops scripts differ from committed `aade5c1` on disk.  
- **Evidence:** Unstaged `M` on Champion YAML `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`, `launch_d1_soak.sh`, watchdog, watcher scripts, systemd unit, core `trading_bot/*` soak/execution modules (path list in Inventory §6).  
- **Impact:** Audits that quote git tip understate runtime code/config. Disaster recovery from clean clone ≠ current paper soak process.  
- **Action:** Owner: inventory which diffs are intentional live patches vs audit-only. Either commit reviewed slices or document “runtime ahead of git” in spine/ops runbook. Do **not** auto-commit YAML without owner economic review.

### F-R2-005 — Worktree sprawl (~2.4G, many closed programs)

- **Severity:** P2  
- **Claim:** Fifteen host worktrees plus nested spike and shadow-batch2 remain linked; several are closed research with large local logs.  
- **Evidence:** `git worktree list` 18 rows; `du -shc ../worktrees/*/` → 2.4G total; CapV2/GRC/next-champion/RTHI logs 138–415M each; tip messages claim Breakout and TrailForge closed.  
- **Impact:** Disk pressure; wrong-cwd soak launches; agents inventory stale arms as if active product.  
- **Action:**  
  1. Label keep set (Champion main, CapV2 if running, GRC if running, RTHI if running).  
  2. For closed arms: archive branch tip, then `git worktree remove` when idle.  
  3. Optionally prune large `logs/` inside retired worktrees (data loss local only if ignored).

### F-R2-006 — Tracked junk that `.gitignore` does not fully block

- **Severity:** P2  
- **Claim:** Several non-product or regenerable artifacts remain tracked despite ignore rules aimed at their directories.  
- **Evidence:** Tracked `.coverage`; `tests/OLD/*` (35 paths) while `tests/OLD/` is ignored for new files; `optimization_results/*html` ~9.7 MB; `data/ETHUSDT.csv` 558 KB.  
- **Impact:** Clone bloat; false signal that coverage/market dumps belong in SOT history.  
- **Action:** Separate chore: `git rm --cached` on those paths; extend `.gitignore` for `.coverage` and `optimization_results/*.html` if desired. No force-push; normal forward commit.

### F-R2-007 — Confusing sibling project names

- **Severity:** P2  
- **Claim:** `crypto-trading-bot` is a dead April scaffold; living tree is only `crypto-trading-bot-clean`.  
- **Evidence:** Short path: 572K, `master` @ `888e690` Initial commit, few files. Clean: 6.2G, `champion/soak`. Research dir: empty git.  
- **Impact:** Wrong-path agent sessions; “where is the bot?” ambiguity.  
- **Action:** Rename short dir to `crypto-trading-bot-ARCHIVE-2026-04` or move under `Archive_*`; document only `-clean` in AGENTS/spine.

### F-R2-008 — Large runtime dirs correctly ignored (info)

- **Severity:** info  
- **Claim:** `logs/` (2.9G) and most of `data/` (2.2G) are untracked as designed; not a git leak.  
- **Evidence:** `git ls-files logs/` → 0; `data/historical` gitignored; persistence/funding ignored.  
- **Impact:** Disk ops problem, not push risk.  
- **Action:** Ops retention policy for paper_status / simplification dumps; out of git scope.

### F-R2-009 — Self-referential `integration` remote (info)

- **Severity:** info  
- **Claim:** Remote `integration` points at this same filesystem path.  
- **Evidence:** `git remote -v` → `integration` → `.`.  
- **Impact:** Low; can confuse fetch/push scripts.  
- **Action:** Remove remote when convenient: `git remote remove integration`.

---

## Safe cleanup slices (owner actions only)

Execute in this order. **Do not** `reset --hard`, `clean -fd`, or force-push.

### Slice A — Isolate and land `src/` removal (highest git clarity)

1. Confirm staged set is only `src/`:  
   `git diff --cached --name-only | grep -v '^src/' || echo OK_src_only`
2. If OK:  
   `git commit -m "chore: remove accidental Grok TUI src/ pollution from tree"`
3. Push to `origin/champion/soak` only after owner OK.  
4. Leave product WIP unstaged.

### Slice B — Repair or remove broken `learn-trade-btc` worktree

1. Inspect unique commits:  
   `git log --oneline experiment/learn-trade-btc -5`
2. Either fix `.git` gitdir path from `data-mount` → `data-mount`,  
   **or** from main repo:  
   `git worktree remove --force ../worktrees/learn-trade-btc`  
   then `git worktree prune` if needed.
3. Keep branch ref if research still matters.

### Slice C — Retire closed worktrees (disk)

1. Confirm no running soak uses the worktree cwd (cross-check R1/R7).  
2. For closed programs (trail ablation, breakout, phi-shift pair, quality-gates, etc.): remove worktree, keep branch or tag.  
3. Delete or compress local `logs/` in retired trees.

### Slice D — Tracked junk `git rm --cached`

1. `.coverage`, `tests/OLD/` (tracked set), large `optimization_results/*.html`, optional `data/ETHUSDT.csv`.  
2. Commit as `chore: stop tracking regenerable artifacts`.  
3. Add `.coverage` to `.gitignore`.

### Slice E — Economic dirty tree (do not auto-land)

1. Diff Champion YAML and launch scripts with owner present.  
2. Split: measurement integrity / watchdog fixes vs experiment code.  
3. Commit only after soak-risk review; never with Slice A.

### Slice F — Rename dead `crypto-trading-bot` scaffold

1. `mv crypto-trading-bot crypto-trading-bot-ARCHIVE-apr2026` (or archive folder).  
2. Document only `-clean` as SOT path.

---

## Cross-links

| Agent | Why |
|-------|-----|
| **R1** | Dirty Champion YAML / engine may equal runtime economic path ≠ git tip |
| **R3** | AGENTS.md dirty; bootstrap path collisions (`-clean` vs short name) |
| **R4** | Untracked micro_entry YAMLs + dirty Champion config |
| **R5** | Uncommitted `trading_bot/*` product surface |
| **R6** | Dirty/untracked tests; tracked `tests/OLD` |
| **R7** | Worktree path aliases (`data-mount`); large logs; systemd unit dirty |
| **R8** | Closed research worktrees still linked |

---

## Open questions

1. Was the staged `src/` deletion intentional prep by a prior agent/session, or accidental `git rm -r`? (Effect is good either way if committed alone.)  
2. Which dirty Champion YAML lines are live-required vs experimental? (Needs owner diff review; R2 did not open secret-bearing diffs beyond path list.)  
3. Is `experiment/learn-trade-btc` still needed, or fully abandonable?  
4. Should CapV2 / GRC / RTHI worktrees stay permanent or move to ephemeral checkouts?  
5. Does anyone still use remote name `integration` for a real integration lane?

---

## Reproduction commands

```bash
cd .
git status -sb
git status --porcelain | awk '{print substr($0,1,2)}' | sort | uniq -c
git status --porcelain | sed 's/^...//' | awk -F/ '{print $1}' | sort | uniq -c | sort -rn
git ls-tree -r HEAD --name-only src/ | wc -l
git diff --cached --stat | tail -3
git worktree list
cat ../worktrees/learn-trade-btc/.git
du -sh logs data .git ../worktrees
git ls-files .coverage 'tests/OLD/' 'optimization_results/'
```

---

## Verdict (one line)

**Fragmented:** tip matches origin, but the working tree is a staged TUI-exorcism plus a large uncommitted product/economic patch set, seventeen linked worktrees (one broken on `data-mount`), and tracked regenerable junk — clean commits require strict slices, not bulk add.
