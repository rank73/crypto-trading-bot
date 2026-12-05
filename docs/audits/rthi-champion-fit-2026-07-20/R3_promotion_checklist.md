# R3 — RTHI Promotion / Champion-Fit Checklist

**Date:** 2026-07-20  
**Audience:** Champion soak owners, RTHI operators, promotion reviewers  
**Worktree (research):** `../worktrees/opportunity-perception-rthi`  
**Champion SOT:** `.` (`champion/soak`)  
**Verdict (one line):** **Soft advisory only** — keep L0 witness; optional L1 log-only sidecar; **do not** unfreeze Track B / capital.

---

## 0. Executive answers

| Question | Answer |
|----------|--------|
| **Is RTHI a great addition to Champion soak right now?** | **Soft advisory only** |
| **Unfreeze Track B?** | **No** — BC-6 FAIL 0/3 robust; H4 negative economics |
| **Capital sleeve (L3)?** | **Blocked** until BC-6 (or equivalent) passes vs real champion baseline |
| **Soft filter / veto on Champion entries (L2)?** | **Not recommended** without a new A/B that proves soft advisory insufficient and then lift |
| **What is live today?** | L0 witness observe: opportunities flowing, `entries_opened=0` |

**One-sentence Champion fit:** RTHI is a healthy research-only perception layer that may sit beside Champion as log-only advisory intelligence, but it is **not** ready to filter, size, or allocate capital on the soak SOT while BC-6 remains 0/3 and Track B is frozen.

---

## 1. Gate board (BC-3..BC-9) — capital implications

**Source of truth (gates):**  
`../worktrees/opportunity-perception-rthi/data/rthi/corpus/holdout_matrix/research_gates/research_gates_summary.json`  
Generated: `2026-07-09T19:09:35+00:00`  
Charter: `all_pass: false` (BC-6 blocks economic promotion).

| Gate | Required? | Result | What it means | Capital implication |
|------|:---------:|--------|---------------|---------------------|
| **BC-3** Corpus / hold-outs / actionable cells | Yes | **PASS** | 4 years span, H2/H3/H4 present, 79 692 events, 4 actionable cells (n≥10, positive fwd edge after costs) | Research corpus is usable; **does not** authorize trading |
| **BC-5** Meta-label hold-out | Yes | **PASS** | Hold-out decile spread **16.41 pp** (`analog_ranker`, train_n=258, holdout_n=2481) | Ranking signal exists in narrow cells; **not** a sleeve gate |
| **BC-6** Counterfactual Track B vs champion | Yes | **FAIL 0/3** | All windows `sharpe_ci_below_champion`; robust_pass_count **0** | **Blocks L3 capital and any Track B unfreeze** |
| **BC-7** Leakage audit | Yes | **PASS** | 79 692 events, **0** violations | Point-in-time honesty OK for research |
| **BC-8** Parquet rollup | Yes | **PASS** | 79 692 events rolled | ML-ready artifact available |
| **BC-9** Walk-forward (informational) | No | **FAIL 1/3** | WF1 fail, WF2 pass, WF3 0 trades; holdout not worst | Temporal instability reinforces BC-6 freeze |

### BC-6 detail (binding freeze reason)

Config: allowlist `intrabar_bounce` / `intrabar_flush`, `analog_n_min=30`, `analog_wr_min=0.36`, size_mult 0.5, cost 6 bps.

| Window | Track B trades | Sharpe (CI) | PnL USDT (CI) | Robust reason |
|--------|---------------:|-------------|---------------|---------------|
| H2_2023 | 114 | 0.066 [−0.12, 0.26] | +14.9 [−27, +57] | `sharpe_ci_below_champion` |
| H3_2024H2 | 582 | 0.009 [−0.07, 0.09] | +12.2 [−101, +126] | `sharpe_ci_below_champion` |
| H4_2025H2 | 675 | **−0.105** [−0.18, −0.03] | **−149.4** [−263, −47] | `sharpe_ci_below_champion` |

Champion baselines in same windows (closure memo / gate detail) dominate Track B risk-adjusted and absolute economics. Post-mortem (`RTHI_RESEARCH_CLOSURE_MEMO.md`) further shows strict missed-capture thesis also 0/3 vs real champion CSVs; pooled `analog_wr` ↔ forward return is near zero / slightly negative.

**Capital rule (do not negotiate away):**

- BC-3/5/7/8 green → **research infrastructure OK**  
- BC-6 red → **no sized action, no Track B live, no Champion capital sleeve**  
- Weeks of live opportunity jsonl **cannot** override BC-6 without a new hold-out matrix that passes robust Sharpe vs champion

### Code enforcement (fail-closed)

| Guard | Location | Behavior |
|-------|----------|----------|
| Track B freeze | `trading_bot/rthi/promotion_guards.py` | `assert_track_b_frozen` / `TrackBFrozenError` if `rthi.track_b.enabled` |
| Witness observe-only | same | `assert_witness_observe_only` requires `rthi.witness.entries_blocked=true` |
| Launch preflight | `scripts/launch_rthi_witness_soak.sh` | Startup fails closed if freeze violated |
| Fix log policy | `RTHI_Fix_Log.md` | Track B / sized action **FROZEN**; never loosen `entries_blocked` |

---

## 2. Live witness ops (L0 reality check)

| Signal | Evidence | Status |
|--------|----------|--------|
| Arm | `champion_rthi_witness` | Research-only (Champion AGENTS hierarchy) |
| Config | `experiments/configs/paper_rthi_witness_soak.yaml` | `entries_blocked: true`, `track_b.enabled: false`, `meta_shadow_only: true` |
| Status file | `logs/paper_status/rthi_witness_status.json` | Written ~2026-07-20T19:07Z |
| Cumulative soak start | 2026-07-08T12:22Z | ~12 days continuous intent |
| **entries_opened** | **0** (session + cumulative ops) | Correct for witness |
| Opportunities flowing | Session counts e.g. stoch_recovery_cross 16, rsi_approach_os 12, …; `session_total` 48 (process window); daily `paper_opportunities_*.jsonl` 2026-07-05 → 2026-07-20 | Healthy perception stream |
| Analog enrichment live | Last events carry `M2_analog`, `M3_bucket`, `meta_edge`, `rthi_index_version` n_rows=9047 | Score path active |
| VSP-014 | `advisory_only: true`, `auto_entry: false`, `capital_sleeve: false` | Aligned with soft-only |
| Integrity audit (2026-07-20) | `witness_zero_entries` PASS; equity drift 0; closed_rows 0 | Ops healthy |
| Parallel soak audit (S4, 2026-07-19) | RTHI classified **research-only**, not economic peer of Champion | Governance aligned |

**Implication:** Live ops prove *perception works*. They do **not** prove *edge investable*. That remains BC-6’s job (currently fail).

---

## 3. Champion hierarchy (binding)

From Champion SOT `AGENTS.md` / parallel-soak audits:

| Role | Arm | Peer economics? |
|------|-----|-----------------|
| **Sole live economic SOT** | Champion (`champion_bc72h_progress_dynamic`) | — |
| Comparator | Sacred / max_volume | No |
| Research | CapV2, GRC, **RTHI witness**, Breakout | **No** |

RTHI may share code paths (integration/worktree) and observability (:9102) but **must not** become a silent promotion gate or capital influencer without explicit charter + BC-6 pass.

**Do not:** merge Track B into `champion/soak`, rewrite Champion yaml for RTHI sizing, or treat witness jsonl volume as ablation success.

---

## 4. Promotion ladder (without live Track B)

Progression is **one-way by evidence**, not calendar. L2/L3 require new research — live jsonl alone is insufficient for capital.

### Ladder summary

| Level | Name | Capital touch? | Track B? | Status **now** |
|-------|------|:--------------:|:--------:|----------------|
| **L0** | Witness observe | None | Frozen | **Current / GO** |
| **L1** | Champion advisory sidecar | None (log-only flags) | Frozen | **Optional GO** if ops-safe |
| **L2** | Soft filter (veto/boost + kill switch) | Indirect (may change Champion trade set) | Still frozen as sleeve | **HOLD** — needs A/B lift proof |
| **L3** | Capital sleeve | Direct | Live only if BC-6 pass | **NO-GO** |

---

### L0 — Witness observe (current)

**Definition:** Parallel process (`champion_rthi_witness`) detects opportunities, enriches with analog/bucket/meta_edge, writes jsonl + Prometheus; **never** opens entries.

| Dimension | Spec |
|-----------|------|
| **Entry criteria** | Config: `rthi.witness.entries_blocked=true`, `track_b.enabled=false`; preflight + `promotion_guards` green; exporter :9102 optional; audit `witness_zero_entries` pass |
| **Allowed actions** | Log opportunities; Grafana annotations; daily parity/ops scripts; research re-label offline |
| **Forbidden** | Any path that opens trades from RTHI scores; Champion yaml change for RTHI; `entries_blocked=false` |
| **Failure modes** | Process death / stale status; silent entry opens (integrity breach); index missing → empty enrichment; CPU contention with Champion host |
| **Measure** | Status age; `entries_opened≡0`; opportunity rate by type; analog coverage %; audit PASS streak; exporter scrape |
| **Are weeks of live opportunity jsonl enough?** | **Yes for L0 sustain** — proves perception + ops reliability. **Not** enough for L2/L3. |

**Exit / stay:** Remain on L0 indefinitely while BC-6 fails. This is a valid terminal state for the program.

---

### L1 — Champion advisory sidecar (log-only)

**Definition:** On **Champion soak process** (or a sidecar that joins Champion bar stream), attach RTHI-derived **flags only** to Champion signal/trade jsonl: e.g. `rthi_meta_edge`, `analog_wr`, `opportunity_type_nearby`, `missed_capture_hint`. **No** veto, boost, size change, or rejection.

| Dimension | Spec |
|-----------|------|
| **Entry criteria** | L0 stable ≥7–14d with zero entries; Champion soak healthy (equity drift ~0, ledger integrity); feature flag default **off** with one-line kill switch; zero change to entry/exit/size code paths; guardian review that “advisory = log fields only” |
| **Allowed actions** | Enrich Champion exports with RTHI context for post-hoc analysis; offline correlation studies (did high `meta_edge` Champion trades do better?) |
| **Forbidden** | `if rthi_score < x: reject`; size mult from analog; separate Track B book |
| **Failure modes** | Sidecar latency bloating Champion loop; field pollution misread as filter; accidental import of `track_b` enable; operator “turns on soft filter” without charter |
| **Measure** | Join rate (Champion trades with non-null RTHI attach %); no delta in N/PnL/WR vs pre-sidecar baseline (invariance: **trade set unchanged**); Champion status age / loop errors not regressed |
| **Are weeks of live opportunity jsonl enough?** | **Necessary but not sufficient.** Need: (1) L0 ops green, (2) attach-rate study design, (3) proof that Champion economics **unchanged** after sidecar deploy. Jsonl alone does not justify wiring into Champion process. |

**Promotion note:** L1 is the **maximum recommended near-term** addition to Champion soak. It creates learning without capital risk.

---

### L2 — Soft filter (optional veto/boost + kill switch)

**Definition:** RTHI scores may **softly** influence Champion selection: confidence mult, optional veto of low-score entries, or boost of high-score — all behind a **hard kill switch** that restores pure Champion within one deploy.

| Dimension | Spec |
|-----------|------|
| **Entry criteria** | L1 running with attach data; **new** offline/counterfactual study showing soft rule improves risk-adjusted Champion metrics on ≥2 hold-out windows **and** recent live join sample (not only DEV); philosophy gate: soft advisory first, hard culls forbidden without guardian proof; kill switch tested in paper; **still** `track_b.enabled=false` (this is Champion-path filter, not Track B sleeve) |
| **Allowed actions** | Bounded size mult (e.g. 0.7–1.1); advisory veto logged with reason codes; auto-disable on drawdown / error rate |
| **Forbidden** | Unbounded veto volume kill; blacklists on rich state without A/B; Track B capital; live enable without kill switch drill |
| **Failure modes** | Volume collapse; worse SL rate; regime-specific bleed; operator reliance without kill; “soft” that is effectively hard |
| **Measure** | Three-way style: Champion baseline vs Champion+soft on same windows; trade N, PnL, WR, SL rate, size dist, kill-rate by reason; live paper A/B if dual-arm available |
| **Are weeks of live opportunity jsonl enough?** | **No.** Need hold-out counterfactual on **Champion trades** (not Track B sim alone) + controlled A/B. Jsonl measures opportunity density, not filter lift. |

**Default 2026-07-20:** **Do not enter L2.** BC-6 and signal validation argue that analog_wr is a weak global ranker; soft filter risk is high.

---

### L3 — Capital sleeve (Track B / sized action)

**Definition:** Separate (or tagged) book that acts on RTHI opportunities at reduced size when champion skips (classic Track B thesis).

| Dimension | Spec |
|-----------|------|
| **Entry criteria (all required)** | **BC-6 PASS** with ≥2/3 hold-outs and **robust** Sharpe CI not below champion; prefer strict thesis (`require_missed_capture` + real champion baseline); BC-9 ≥2/3 folds or documented exception; Phase 0 `rthi_signal_validation.py` go; 60d+90d ablation PASS vs Champion; P0 items in `RTHI_PRO_GAP_CHECKLIST.md` closed; human charter + engine/config approval; freeze lift only by explicit config change after gates re-run |
| **Allowed actions** | Size-capped sleeve; witness-before-trade; separate ledger tags; defence mode / portfolio caps (PR-16 class) |
| **Forbidden** | Enabling Track B to “collect live labels” while BC-6 fails; proxy baselines that greenwash gates; lowering `analog_wr_min` only to recover N |
| **Failure modes** | Negative sleeve Sharpe (as H4 already shows offline); contamination of Champion ops; multi-testing luck |
| **Measure** | Sleeve N, Sharpe, PnL, max DD vs champion; bootstrap CIs; regime-stratified SL; kill switch latency |
| **Are weeks of live opportunity jsonl enough?** | **Absolutely not.** Live jsonl without economic edge is free; capital requires BC-6 (or successor gate) green. |

**Default 2026-07-20:** **NO-GO. Track B remains FROZEN.**

---

## 5. Ladder recommendation (binding)

```
L0 ████████████████████  CURRENT — continue
L1 ░░░░░░░░░░░░░░░░░░░░  OPTIONAL — log-only sidecar only if Champion loop cost ≈0
L2 ░                     BLOCKED — no soft filter until Champion-trade A/B proves lift
L3                       BLOCKED — BC-6 FAIL; do not unfreeze Track B
```

| Priority | Action |
|----------|--------|
| **P0** | Keep `entries_blocked=true`, `track_b.enabled=false`, promotion_guards in launch path |
| **P0** | Do **not** open Track B for “just paper capital” |
| **P1** | Maintain L0: daily audit, opportunity jsonl retention, exporter :9102 truth |
| **P2** | If Champion owners want learning: design L1 attach fields (read-only) with invariance test (N/PnL unchanged) |
| **Research only** | Revisit L3 only after index quality + Phase 0 signal screen + honest BC-6 re-run (see closure memo §4) |

**Do not recommend unfreezing Track B** on current evidence.

---

## 6. Explicit Champion-fit call

### Choices

| Option | When valid |
|--------|------------|
| **No** | If “addition” means any risk to Champion identity or ops noise without learning design |
| **Soft advisory only** | L0 + optional L1 log fields — **recommended** |
| **Yes integrate filters** | L2 — **not now** |
| **Yes capital** | L3 — **not now** (BC-6 FAIL) |

### Selected: **Soft advisory only**

**Reasons:**

1. **BC-6 FAIL 0/3** with robust CIs below champion and H4 net loss — capital and hard influence are unjustified.  
2. **Research infra PASS** (BC-3/5/7/8) — perception and labeling are real assets; discard is not required.  
3. **Live L0 healthy** — opportunities flow, entries stay 0, audits pass, SOT hierarchy labels RTHI research-only.  
4. **Closure memo** deprioritizes analog_wr Track B; soft filter would reintroduce the failed feature into Champion path without new evidence.  
5. **L1** is the only expansion that preserves Champion soak integrity while enabling future offline learning.

---

## 7. Operator checklist (copy/paste)

### Daily / weekly L0

- [ ] `rthi_witness_status.json` age fresh; `entries_opened == 0`  
- [ ] `track_b.enabled` false; `entries_blocked` true  
- [ ] Opportunity jsonl growing (`logs/paper_rich/champion_rthi_witness/paper_opportunities_*.jsonl`)  
- [ ] Audit: `witness_zero_entries` pass  
- [ ] No Champion config edit referencing RTHI size/veto  

### Before any L1 proposal

- [ ] L0 ≥7d green  
- [ ] Diff proves **zero** entry/exit/size path changes  
- [ ] Invariance plan: pre/post N, PnL, WR identical on Champion  
- [ ] Kill switch / feature flag off by default  

### Before any L2/L3 proposal (must all pass)

- [ ] Fresh `research_gates_summary.json` with **BC-6 pass** (L3) or Champion-trade soft A/B pass (L2)  
- [ ] Real champion CSV baseline, not Track A proxy  
- [ ] Bootstrap robust_pass documented  
- [ ] Guardian + human charter  
- [ ] Promotion_guards freeze lift is deliberate, reviewed, and reversible  

---

## 8. Evidence index

| Artifact | Path |
|----------|------|
| Research gates summary | `opportunity-perception-rthi/data/rthi/corpus/holdout_matrix/research_gates/research_gates_summary.json` |
| Fix log / freeze policy | `opportunity-perception-rthi/RTHI_Fix_Log.md` |
| Research closure | `opportunity-perception-rthi/docs/worktrees/RTHI_RESEARCH_CLOSURE_MEMO.md` |
| Promotion guards | `opportunity-perception-rthi/trading_bot/rthi/promotion_guards.py` |
| Research gates code | `opportunity-perception-rthi/trading_bot/rthi/research_gates.py` |
| Witness status (live) | `opportunity-perception-rthi/logs/paper_status/rthi_witness_status.json` |
| Ops counters | `opportunity-perception-rthi/logs/paper_status/ledger/champion_rthi_witness_ops_counters.json` |
| Audit 2026-07-20 | `opportunity-perception-rthi/logs/paper_status/audit/champion_rthi_witness_audit_20260720T121014Z.json` |
| Witness config | `opportunity-perception-rthi/experiments/configs/paper_rthi_witness_soak.yaml` |
| Champion AGENTS (hierarchy) | Champion SOT `AGENTS.md` — RTHI research-only |
| Parallel soak class | Champion SOT `docs/audits/champion-soak-e2e-2026-07-19/S4_parallel_soaks.md` |

---

## 9. Sign-off

| Item | Value |
|------|--------|
| **Ladder recommendation** | **Stay L0; optional L1 log-only; L2/L3 blocked** |
| **Champion fit** | **Soft advisory only** |
| **Track B** | **Remain frozen** — evidence does not support unfreeze |
| **Author role** | R3 promotion / Champion-fit checklist (2026-07-20) |

**One-sentence Champion fit (repeat):** RTHI is a healthy research-only perception layer fit for optional log-only advisory beside Champion soak, not for filters or capital while BC-6 remains a hard fail.
