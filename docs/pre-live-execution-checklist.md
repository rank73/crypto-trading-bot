# Pre-Live Execution Checklist (Phase E)

**Status**: DEFERRED — start only after Gate D sign-off  
**Plan**: `tasks/PAPER_SOAK_REALISM_PLAN.md` §9  
**Sacred**: `experiments/configs/max_volume.yaml` — never modify for Phase E experiments

---

## Gate before Phase E

- [ ] Gate D complete (`tasks/paper-soak-summary.md` + user sign-off)
- [ ] D2 ≥168h cumulative with trade-rate plausibility documented
- [ ] Harness ≡ paper parity reconfirmed on H1
- [ ] No unexplained champion HALTs during D2

---

## E.1 Exchange-native protective orders

| Item | Scope | Status |
|------|-------|--------|
| Bracket SL/TP via BinanceConnector | Futures order types | [ ] |
| Idempotent place/cancel/replace | Position ledger sync | [ ] |
| Gap if process stalls | Document risk vs in-memory SL/TP | [ ] |

---

## E.2 Fill realism

| Item | Scope | Status |
|------|-------|--------|
| Partial fill reconciliation | Order tracker + position ledger | [ ] |
| Reject / timeout handling | Soak metrics + events | [ ] |
| Slippage calibration | Live fill vs mid at order time | [ ] |

---

## E.3 Margin / liquidation

| Item | Scope | Status |
|------|-------|--------|
| Maintenance margin stub | Config leverage floor | [ ] |
| Liquidation sim (paper) | Tail-risk documentation | [ ] |

---

## E.4 Testnet soak

| Item | Scope | Status |
|------|-------|--------|
| Authenticated testnet keys | User-provided, never committed | [ ] |
| Champion on testnet | Parallel sacred on paper/mock | [ ] |
| Real fill latency + funding | Compare to MockConnector assumptions | [ ] |
| Watchdog rules extended | Stale orders, fill drift | [ ] |

---

## E.5 Verification commands (draft)

```bash
# Reconfirm measurement stack before keys
python3 scripts/run_harness_signal_replay.py --config experiments/configs/paper_stoch_minimal_v0.yaml
python3 scripts/run_harness_signal_replay.py --config experiments/configs/paper_stoch_minimal_v0.yaml --paper

# Soak ops still healthy
python3 scripts/paper_soak_watchdog.py --expect-running --max-age-seconds 180
bash scripts/paper_soak_daily_cron.sh
```

---

## Non-goals (Phase E)

- New strategy intelligence / IL layers
- Sacred yaml or `_build_legacy_baseline` changes
- Prometheus / Grafana

---

## Sign-off

**User approval for testnet keys**: _pending_  
**User approval for live keys**: _pending_