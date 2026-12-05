# RTHI Handoff — Full Plan + Grok Build Prompt

**Project:** Real-Time Historical Intelligence (RTHI) / Opportunity Perception  
**Codename:** `opportunity-perception-rthi`  
**Date:** 2026-07-05  
**Status:** PR-1 → PR-6 implemented in worktree (uncommitted); PR-7 → PR-18 pending

---

## COPY-PASTE PROMPT (give this entire section to the new Grok instance)

```
You are continuing the RTHI (Real-Time Historical Intelligence) program for a crypto trading bot.

## Mission
Build a perception-first layer that:
1. WITNESSES every near-tradeable intraday moment (especially fast 15m flushes the champion misses)
2. SCORES each moment against historical analogs + empirical buckets
3. Eventually ACTS via a size-capped Track B sleeve — only after ablation PASS
4. Works on ANY supplied OHLCV window (live, replay, CSV) via a unified MarketUnderstandingEngine

North star: never be blind again. Jul-05 2026 incident: BTC flushed to ~62595 at 22:08 UK, bounced to ~63034 by 22:30 — champion had 0 signals; RTHI replay now detects stoch_recovery_cross + intrabar_bounce with missed_capture=true.

## Where to work
PRIMARY (all RTHI code lives here — do NOT edit champion on main until promotion gate):
  ../worktrees/opportunity-perception-rthi
  Branch: worktree/opportunity-perception-rthi
  Base: integration/transition-post-batch2

REFERENCE (champion soak — read only unless merging witness-only):
  .

## Read first (in order)
1. docs/worktrees/RTHI_HANDOFF_PROMPT.md (this file — full plan)
2. docs/worktrees/OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md
3. docs/worktrees/OPPORTUNITY_PERCEPTION_VISION_ADDENDUM.md
4. docs/worktrees/OPPORTUNITY_PERCEPTION_PR_PLAN.md
5. docs/worktrees/RTHI_PRO_GAP_CHECKLIST.md

## Already done (PR-1 → PR-6) — verify, commit, then continue
- trading_bot/rthi/ — witness, stoch/intrabar rules, analog, buckets, features, historical, grafana_api, runtime
- Wired into strategy_manager.generate_all_signals() BEFORE aggregation (observe-only)
- status_snapshot exports rthi_witness block
- Config: experiments/configs/paper_rthi_witness_soak.yaml
- Scripts: rthi_build_analog_index, rthi_snapshot_bucket_tables, rthi_setup_data, rthi_exporter (:9102), rthi_replay_window, rthi_daily_missed_moves, launch_rthi_witness_soak
- data/rthi/analog_index.pkl (124 rows), bucket_tables.json (12 buckets)
- Tests: pytest tests/test_rthi_* -q → 11/11 pass
- Jul-05 replay: witness_events=3, track_a_fired=false, missed_capture=true

FIRST ACTIONS for you:
1. cd ../worktrees/opportunity-perception-rthi
2. git status — commit PR-1..6 work if uncommitted (message: "feat(rthi): witness + M2/M3 + replay + exporter PR-1..6")
3. pytest tests/test_rthi_* -q — must pass
4. ./scripts/rthi_setup_data.sh — rebuild index if needed
5. python scripts/rthi_replay_window.py --start 2026-07-05T21:00:00Z --end 2026-07-05T22:00:00Z — confirm missed_capture=true

## Your implementation queue (in order)

### Phase A — Complete observability (PR-3 finish + soak)
- PR-3b: Add Grafana Infinity datasource + dashboard row pointing at http://127.0.0.1:9102/api/opportunities (or port from main monitoring/ stack)
- Run parallel soak: ./scripts/launch_rthi_witness_soak.sh alongside main champion
- 7d witness soak with zero Track B entries

### Phase B — Understanding engine (PR-7, PR-11 → PR-15)
- PR-7: trading_bot/rthi/local_regime.py — HMM trend + local range → local_chop overlay; status export
- PR-11: trading_bot/rthi/market_understanding.py — MarketUnderstandingEngine.analyse() unified API
- PR-12: path_forecast.py — p_close_above_open, expected_mfe/mae, edge_net_bps
- PR-13: rule_shadow.py — per-strategy would_fire + block_reason on UnderstandingResult
- PR-14: scripts/rthi_analyse_window.py — --csv-15m --as-of for any window
- PR-15: scripts/rthi_parity_check.py — live jsonl vs replay feature drift

### Phase C — Sized action (PR-8 → PR-10) — ABLATION REQUIRED
- PR-8: track_b.py + relaxed stoch gate + paper_rthi_track_b_soak.yaml (0.5× size, analog_n≥30 gate)
- PR-9: micro_confirmation entry_assist mode
- PR-10: meta-label shadow (rthi_train_meta_label.py, purged CV)

### Phase D — Institutional gates (PR-16 → PR-18)
- PR-16: portfolio.py — PortfolioDecisionEngine (Layer 4)
- PR-17: walk_forward + purged CV + leakage audit + deflated Sharpe
- PR-18: StateNative + microstructure features as generator #3

## Hard rules (binding)
- Champion on main UNTOUCHED until promotion gate (RTHI_PRO_GAP_CHECKLIST.md P0 items)
- Witness before trade: every Track B entry must have prior witness + historical score in jsonl
- analog_n ≥ 30 before sizing influence
- 60d + 90d ablation before merging Track B to champion
- Worktree isolation for all trading_bot/ edits
- pytest tests/test_rthi_* must pass after every PR

## Verification commands
cd ../worktrees/opportunity-perception-rthi
pytest tests/test_rthi_* -q
./scripts/rthi_setup_data.sh
python scripts/rthi_replay_window.py --start 2026-07-05T21:00:00Z --end 2026-07-05T22:00:00Z
python scripts/rthi_exporter.py --port 9102  # /api/opportunities

## Promotion gates
Witness-only merge to main: PR-1..6 + 7d soak (zero trading risk)
Track B to champion: ALL P0 items in RTHI_PRO_GAP_CHECKLIST.md

Execute autonomously. Commit per PR. Report evidence paths after each phase.
```

---

## 1. Executive summary

The champion bot optimizes for **closed-bar textbook stoch entries**. Standard intraday structure (fast flush + V-recovery inside a 15m candle) is **invisible** — no signal, no jsonl, no learning.

RTHI adds a parallel stack:

```
Observe (M1) → Score vs history (M2/M3) → Understand (MUE) → Act selectively (Track B) → Prove (ablation)
```

**Two merge bars:**
| Bar | What merges | Requirement |
|-----|-------------|-------------|
| Witness-only | jsonl + status + exporter | PR-1..6, 7d soak, zero entries |
| Track B → champion | Opportunistic sleeve | All P0 in pro gap checklist + 60d/90d ablation |

---

## 2. Incident anchor (Jul-05 2026)

| Time (UK) | Price | Champion | RTHI (replay) |
|-----------|-------|----------|---------------|
| 22:08 | Low ~62595 | Silent | `intrabar_bounce` from 62609.5 |
| 22:00 bar close | K=46, D=35 | Silent | `stoch_recovery_cross` (dual OS gate failed) |
| 22:30 | Peak ~63034 | Silent | Witness logged, `missed_capture=true` |

Root causes: dual-line stoch gate (K and D must both be ≤25); 15m close-only; HMM bear_trend → stoch-only selector; micro layer is gate-only not sensor.

---

## 3. Repository map

| Path | Role |
|------|------|
| `../worktrees/opportunity-perception-rthi` | **All RTHI implementation** |
| Branch `worktree/opportunity-perception-rthi` | Stack branch |
| `.` | Champion main — parallel soak only |
| `docs/worktrees/*.md` | Charter, PR plan, vision, pro checklist, this handoff |
| `trading_bot/rthi/` | Core package |
| `data/rthi/` | analog_index.pkl, bucket_tables.json, manifest.json |
| `logs/paper_rich/champion_rthi_witness/` | paper_opportunities_*.jsonl |
| `logs/paper_status/rthi_witness_status.json` | Soak status |
| `logs/rthi/` | Replay reports |

---

## 4. Architecture (target end state)

```
Layer 0 — Market data (15m + 1m WS)
Layer 1 — Opportunity Witness (M1)          ✅ PR-2
Layer 2 — Historical Intelligence (M2/M3)   ✅ PR-4/5
Layer 3 — MarketUnderstandingEngine (MUE)   ⬜ PR-11..15
Layer 4 — Portfolio decision engine         ⬜ PR-16
Layer 5 — Dual-track: Track A (champion) + Track B (opportunistic)  ⬜ PR-8..9
Layer 6 — Feedback (replay, walk-forward)   ✅ PR-6, ⬜ PR-17
```

---

## 5. Methods catalogue

| ID | Method | Status | PR |
|----|--------|--------|-----|
| M1 | Rule witness (partial_setup, recovery_cross, intrabar_flush/bounce, regime_mismatch) | ✅ | PR-2 |
| M2 | Feature-space analog k-NN | ✅ | PR-4 |
| M3 | Empirical bucket lookup | ✅ | PR-5 |
| M4 | Meta-label P(profit\|features) | ⬜ | PR-10 |
| M5 | Local regime overlay (HMM + range → local_chop) | ⬜ | PR-7 |
| M6 | Micro entry_assist (intrabar entry) | ⬜ | PR-9 |
| M7 | Counterfactual replay CLI | ✅ | PR-6 |
| M8 | Contextual sleeve bandit | ⬜ | Future |

---

## 6. Completed work — PR-1 through PR-6

### PR-1: Scaffold
- `trading_bot/rthi/schemas.py` — OpportunityEvent, OpportunityType enum
- `experiments/configs/paper_rthi_witness_soak.yaml`

### PR-2: Witness service + live wiring
- `witness.py`, `stoch_rules.py`, `intrabar_rules.py`, `runtime.py`
- Hook in `strategy_manager.py` before `aggregate_signals_with_weights`
- `config.py` loads `RTHI` yaml section
- `status_snapshot.py` → `rthi_witness` block
- `main.py` → `[RTHI WITNESS LIVE]` banner
- `scripts/launch_rthi_witness_soak.sh`

### PR-3: Grafana / exporter
- `grafana_api.py` — build_opportunities_rows, build_opportunity_annotations
- `scripts/rthi_exporter.py` — :9102, `/metrics`, `/api/opportunities`
- **Remaining:** Grafana dashboard JSON + Infinity datasource wiring (PR-3b)

### PR-4: Analog index
- `features.py`, `analog.py`
- `scripts/rthi_build_analog_index.py`
- Index: 124 labeled trades from latest `backtest_trades_*.csv`

### PR-5: Bucket lookup
- `buckets.py`, `historical.py`
- `scripts/rthi_snapshot_bucket_tables.py`
- Live enrich on witness events when `rthi.historical.enabled: true`

### PR-6: Replay
- `scripts/rthi_replay_window.py` — 6h lookback, eval window filter
- `scripts/rthi_daily_missed_moves.py`
- `scripts/rthi_setup_data.sh`

### Tests (11/11)
```
tests/test_rthi_witness.py
tests/test_rthi_runtime.py
tests/test_rthi_grafana_api.py
tests/test_rthi_analog.py
tests/test_rthi_buckets.py
tests/test_rthi_replay.py
```

---

## 7. Remaining work — PR-7 through PR-18

### Phase B — Understanding (next priority)

| PR | Deliverable | Key files | Acceptance |
|----|-------------|-----------|------------|
| **PR-7** | Local regime overlay | `local_regime.py`, selector hook | Jul-05 window → `local_chop` despite HMM bear_trend |
| **PR-11** | MUE facade | `market_understanding.py`, `UnderstandingResult` | Same output shape live + replay |
| **PR-12** | Path forecast | `path_forecast.py` | p_close_above_open, MFE/MAE, edge_net_bps |
| **PR-13** | Rule shadow | `rule_shadow.py` | stoch would_fire=false, block_reason=prev_d_not_oversold |
| **PR-14** | Analyse window CLI | `rthi_analyse_window.py` | User-supplied CSV → full JSON |
| **PR-15** | Parity monitor | `rthi_parity_check.py` | stoch K/D drift <1% live vs replay |

### Phase C — Track B (ablation-gated)

| PR | Deliverable | Acceptance |
|----|-------------|------------|
| **PR-8** | Relaxed stoch + Track B paper | Jul-05 replay fires long attempt; 60d ablation script clean |
| **PR-9** | Micro entry_assist | Enters before 15m close on flush fixture |
| **PR-10** | Meta-label shadow | Calibration top decile − bottom ≥10pp holdout |

### Phase D — Institutional

| PR | Deliverable | Acceptance |
|----|-------------|------------|
| **PR-16** | Portfolio layer | 3rd same-side ≤25% nominal; defence mode blocks Track B |
| **PR-17** | Walk-forward + purged CV | All P0 checklist items |
| **PR-18** | Alpha diversification | ≥3 generators in rule_outcomes |

---

## 8. Maturity model

| Level | Description | Status |
|-------|-------------|--------|
| L0 | Rules only, blind near-misses | Champion pre-RTHI |
| L1 | Witness + jsonl | **← YOU ARE HERE** |
| L2 | MUE + calibration on any window | After PR-11..15 |
| L3 | Portfolio + walk-forward promotion | After PR-16..17 |
| L4 | Diversified alpha + net-edge execution | After PR-18 |
| L5 | DSR, capacity, live PnL attribution | Future |

---

## 9. Promotion gates

### Witness-only → main (low bar)
- [ ] PR-1..6 committed and tested
- [ ] 7d parallel soak (`champion_rthi_witness` arm)
- [ ] `paper_opportunities_*.jsonl` receiving events
- [ ] Exporter :9102 healthy
- [ ] Champion entry count unchanged

### Track B → champion (P0 checklist — full list in RTHI_PRO_GAP_CHECKLIST.md)
- [ ] Walk-forward ≥2/3 folds PASS
- [ ] Purged CV on meta-label
- [ ] Regime-stratified ablation
- [ ] Leakage audit clean
- [ ] analog_n ≥ 30 enforced
- [ ] Parity monitor green 7d
- [ ] M7 replay ≥40% capture on 10 validation windows

---

## 10. Operational commands

```bash
cd ../worktrees/opportunity-perception-rthi

# Bootstrap
./scripts/setup_opportunity_perception_worktree.sh   # if worktree missing
./scripts/rthi_setup_data.sh                       # analog + buckets

# Test
pytest tests/test_rthi_* -q

# Replay Jul-05 incident
python scripts/rthi_replay_window.py \
  --start 2026-07-05T21:00:00Z --end 2026-07-05T22:00:00Z

# Parallel soak (no trading)
./scripts/launch_rthi_witness_soak.sh

# Exporter (Grafana)
python scripts/rthi_exporter.py --port 9102
curl http://127.0.0.1:9102/api/opportunities
curl http://127.0.0.1:9102/metrics

# Daily missed-move scan
python scripts/rthi_daily_missed_moves.py
```

---

## 11. Config reference

`experiments/configs/paper_rthi_witness_soak.yaml`:

```yaml
rthi:
  witness:
    enabled: true
  track_b:
    enabled: false          # DO NOT enable until PR-8 + ablation
  historical:
    enabled: true
  meta_shadow_only: true
```

---

## 12. Invariants (never violate)

1. Champion on main untouched until promotion gate
2. Witness before trade — Track B requires prior jsonl event
3. Soft scoring default — no hard veto from M4 until proven
4. Audit tags on every RTHI output (`rthi_methods`, `analog_ids`, `bucket_key`)
5. Worktree isolation for `trading_bot/` edits
6. `pytest tests/test_rthi_*` green after every PR

---

## 13. Relationship to main repo assets

| Main repo asset | RTHI use |
|-----------------|----------|
| `logs/backtest_trades_*.csv` | Analog index + bucket build source |
| `scripts/reference_utils.py` | Pattern for time-nearest enrich (extend to feature-space in M2) |
| `monitoring/docker-compose.yml` | Port Grafana Infinity to :9102 |
| `trading_bot/micro_confirmation.py` | Extend with entry_assist (PR-9) |
| `trading_bot/regime_service.py` | HMM input for local overlay (PR-7) |
| 5y empirical tables (next-champion-research) | Upgrade M3 buckets |

---

## 14. Suggested sprint plan for next instance

| Sprint | Days | PRs | Outcome |
|--------|------|-----|---------|
| Sprint 1 | 1–2 | Commit PR-1..6, PR-3b Grafana, 7d witness soak | L1 proven in production |
| Sprint 2 | 3–5 | PR-7, PR-11, PR-13, PR-14 | Any-window understanding |
| Sprint 3 | 5–7 | PR-12, PR-15 | Path forecast + parity |
| Sprint 4 | 7–10 | PR-8, PR-10 | Track B paper + meta shadow |
| Sprint 5 | 10–14 | PR-16, PR-17 | Portfolio + walk-forward |
| Sprint 6 | 14+ | PR-9, PR-18, promotion | Ablation → champion merge decision |

---

## 15. Open questions (resolve in PR-7 design review)

1. Testnet vs spot OHLCV for analog index — document delta
2. Feature normalisation — rolling z vs fixed 5y calibration
3. Track B ledger — separate jsonl vs `sleeve=opportunistic` tag
4. Promotion — single 60d vs walk-forward 3×60d (pro checklist mandates latter)

---

*Handoff v1.0 — 2026-07-05. Implementation in worktree `opportunity-perception-rthi`; docs canonical in main repo `docs/worktrees/`.*