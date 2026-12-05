# Post-deploy signal watch — structure_tp + exceptional expand

| Field | Value |
|-------|--------|
| **As of** | 2026-07-22T21:28Z |
| **Deploy** | `ad644c4` · Champion PID **630531** · restart 21:03Z |
| **Push** | `champion/soak` → `origin/champion/soak` (`aade5c1..c75f8d5`) |

---

## Push

```
To <your-git-remote>
   aade5c1..c75f8d5  champion/soak -> champion/soak
```

Five commits on remote. Branch tracks origin.

---

## Watch window 1 (~26 min) + bar 21:30 UTC

| Check | Result |
|-------|--------|
| Process | Alive PID 630531 · status fresh · drift **$0** |
| Open book | **4/4** still `:32 :33 :34 :36` |
| Session signal **batches** | **2** (loop ran; strategy evaluated) |
| Session signals **in** (accepted path) | **0** |
| New paper_signals jsonl lines | **0** (only pre-restart 03:30 line) |
| New ledger open/close | **0** |
| **21:30 UTC bar** | Short rejected: `short_trading_disabled` |
| structure_tp block | **none** (no long entry reached structure_tp) |
| exceptional expand / slot_release | **none** (no long at capacity gate) |

### First post-restart filter event (real)

```
2026-07-22 22:30:05 - trading_bot.live_signal_filters - WARNING -
[LiveEntryGuards] Reject BTC/USDT short — short_trading_disabled
  (strategy=Weighted_Vote(short=1.0))
```

**Interpretation:** New code path is **live** and evaluating 15m bars. First event was a **short** (disabled by policy), not a long.  
`structure_tp` + exceptional expand only matter on **long** (or enabled side) entries that pass earlier gates.

Last accepted signal in day file: **2026-07-22T03:30:08Z** (open `:36`).

---

## How the next signal will exercise the new code

### structure_tp (`extended_only`)

Fires on **new entry** evaluation only:

1. Load 30d completed daily high **close**.
2. If entry price ≤ structure → full geo TP (no clamp).
3. If entry price > structure (extended) → **BLOCK** if geo TP above ceiling (`structure × 1.04`), else full geo.

Look for in soak log / signal path:

- `structure_tp`
- `structure_tp_block`
- rejection reason containing structure

### exceptional expand + slot_release

Current book: **4 BTC long** in `bear_trend` (at base cap for trend).

Next BTC long must either:

- **qualify exceptional** (`conf≥0.80`, stoch K≤12, ATR, spacing) → expand toward hard 5, or
- hit **cap block**, or
- if `require_exceptional_incoming` + cap blocked → **slot_release** may free a BE+ victim (not a loser).

Look for:

- `evaluate_exceptional_entry` / `exceptional` / `qualified`
- `slot_release` exit on ledger
- `cap_block` / max_open / scale_in

---

## Re-check commands

```bash
cd .

# status + session counters
python3 -c "import json; d=json.load(open('logs/paper_status/champion_status.json')); print(d['process_pid'], d['open_positions'], d.get('ops_counters') or d.get('session_signals_in'), d['written_at'])"

# new signals today
wc -l logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_20260722.jsonl
tail -3 logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_20260722.jsonl

# soak log for structure / exceptional
tail -n 2000 logs/paper_status/champion_soak.log | grep -iE 'structure_tp|exceptional|slot_release|cap_block|BLOCK'

# ledger activity
tail -5 logs/paper_status/ledger/champion_open_positions.jsonl
tail -5 logs/paper_status/ledger/champion_closed_trades.jsonl

# metrics
curl -sS http://127.0.0.1:9101/metrics | grep -E 'session_signals|open_positions\{arm="champion|equity_drift_usd\{arm="champion'
```

---

## Verdict (this watch)

| Item | Status |
|------|--------|
| Push | **Done** |
| Deploy health | **Healthy** |
| First post-restart structure_tp / expand sample | **Pending** — no new 15m signal yet |

Re-run watch after the next signal emission or when `session_signals_in > 0`.
