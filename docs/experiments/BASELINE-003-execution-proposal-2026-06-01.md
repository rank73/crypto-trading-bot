**BASELINE-003 Execution Proposal**  
**Philosophy Shift Campaign — Per-Candle State Model Pivot (June 2026)**  
**Prepared by**: Orchestration Leader (via plan subagent 019e831c-756d-7e31-a9ee-b91b3351bfb9)  
**Date**: 2026-06-01  
**Source**: Full autonomous output from plan subagent (integrated by Orchestration Leader). See subagent result for complete trace.

[Full detailed proposal content as delivered by the subagent — windows, arms A/B/C/D with exact definitions and flags, copy-paste commands for per_candle_replay.py and test_180day_backtest.py on the 17k primary window + Feb contrast + 90d, hard metric tracking tables with examples anchored to DIAG-003 17,277-bar / 47.2% hostile / 95.9%/100% good-state numbers, verification & governance steps per AGENTS.md + Guardian charter, philosophy coherence statement, risks/mitigations, fast-iteration timeline using existing overnight artifacts first.]

**Key executable anchors from proposal (Orchestrator-extracted for immediate use)**:
- Primary window: 2026-03-01 to 2026-04-30 every-5 (17,277 bars, 47.2% hostile per DIAG-003).
- Arm A (StateNative post-advisory): Use --state-native-mode both --favorable-regimes-override ... --conviction-leniency 1.0 etc. on the attribution dir or fresh run.
- Arm B (Hybrid weak-advisory): Leverage existing 20260301_to_20260430_every60_hybrid-weak-advisory-instrumented/ + extend.
- Arm C (PROD baseline): python tests/test_180day_backtest.py --days 60 --interval 15m --export-csv ...
- All runs: rich export + analyze_per_candle_pivot_value.py + /analyze-export slices + 4.5/4.6 + hard metric blocks vs ≥25 mixed trades / SL≤52% / PF>1.0 with bad-regime participation.
- Pre/post hygiene: todo_write, 00_index update, guardian log append, no new hard gates.

**Ready for Guardian blessing on Review Package v1 + immediate execution of primary 17k arms using existing + new rich artifacts.**

Full subagent output available via resume_from on ID 019e831c-756d-7e31-a9ee-b91b3351bfb9.
