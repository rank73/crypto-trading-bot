# Recommended Folder Structure for Experiment Results

This structure keeps results organized, searchable, and easy for future team members (or future you) to navigate.

**Recommended location:** `docs/experiments/`

---

## Proposed Directory Layout

```
docs/experiments/
├── 00_index.md                          # Living index of all experiments (most important file)
├── 2026-06/
│   ├── 2026-06-03_REGIME-001_regime_whitelist_relaxation.md
│   ├── 2026-06-04_FILTERS-002_per_candle_entry_gates_off.md
│   ├── artifacts/
│   │   ├── 2026-06-03_REGIME-001/
│   │   │   ├── bull2021/
│   │   │   ├── bear2022/
│   │   │   └── recent3mo/
│   │   └── 2026-06-04_FILTERS-002/
│   └── raw_replay_outputs/             # Optional: symlink or copy key replay dirs here if needed
│
├── 2026-07/
│   └── ...
│
└── templates/
    ├── EXPERIMENT_WRITEUP_TEMPLATE.md
    └── ...
```

---

## Naming Conventions

### Experiment Write-ups

Format: `YYYY-MM-DD_<SHORT-ID>_<short-description>.md`

Examples:
- `2026-06-03_REGIME-001_regime_whitelist_relaxation.md`
- `2026-06-05_HYBRID-003_state_native_plus_light_legacy.md`
- `2026-06-10_MANAGEMENT-007_lower_entry_bar_stronger_trailing.md`

**SHORT-ID** suggestions:
- `REGIME-###` — Anything related to regime logic or whitelists
- `FILTERS-###` — Turning off or changing specific filters (SMC, conviction, etc.)
- `HYBRID-###` — Experiments involving multiple approaches running together
- `MANAGEMENT-###` — Focus on exit/risk management behavior
- `BASELINE-###` — Pure reproduction or comparison runs

### Artifact Folders

Use the same ID as the write-up:
- `artifacts/2026-06-03_REGIME-001/`

Inside each artifact folder, organize by window:
```
artifacts/2026-06-03_REGIME-001/
├── bull2021_legacy/
├── bull2021_state_native_relaxed/
├── bear2022_...
└── README.md          # One-paragraph summary + links back to the write-up
```

---

## The Living Index (`00_index.md`)

This is the single most important file for long-term navigation.

**Suggested structure:**

```markdown
# Experiment Index

| Date       | ID            | Title                                      | Key Finding                          | Status     | Link |
|------------|---------------|--------------------------------------------|--------------------------------------|------------|------|
| 2026-06-03 | REGIME-001    | Regime Whitelist Relaxation                | Removed 70%+ of the zero-trade problem | In Progress | [link](./2026-06/...) |
| 2026-06-04 | FILTERS-002   | Per-Candle Entry Gates Disabled            | Legacy frequency roughly doubled     | Done       | [link] |
...
```

Update this file after every experiment.

---

## Best Practices

1. **Never delete** old experiment write-ups. Even negative results are valuable.
2. Always link the write-up to the actual replay output directories.
3. Keep raw data and analysis separate from conclusions.
4. When an experiment leads to a code change or config change, note the commit hash or PR in the write-up.
5. Use the same windows across related experiments whenever possible for comparability.

---

## Quick Start for New Experiments

1. Copy the template: `cp templates/EXPERIMENT_WRITEUP_TEMPLATE.md 2026-06-XX_<ID>_<name>.md`
2. Create the artifact folder: `mkdir -p artifacts/2026-06-XX_<ID>/`
3. Add a row to `00_index.md`
4. Run the experiment and fill out the write-up as you go.

This discipline will save the team (and future teams) enormous amounts of time.