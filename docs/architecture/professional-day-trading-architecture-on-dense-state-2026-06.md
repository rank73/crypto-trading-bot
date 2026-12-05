# Professional Day Trading Bot Architecture
## Built on the Existing Dense Per-Candle State Foundation

**Date**: 2026-06-02  
**Context**: Post per-candle pivot (May 31) + state-native experiments (June 1). We have excellent dense state infrastructure but the current execution path and decision engine are not production-grade.

**Goal**: Define a realistic, world-class architecture that reuses the dense per-candle state work as a first-class input, rather than making state-native strategies the entire decision engine.

---

## 1. Diagnosis: Current State vs. High-Performing Shop Reality

### What We Have Today (Strengths)
- Excellent **dense per-candle observation layer** (`ShadowRunner._emit_candle_state_record`, `generate_per_candle_state.py`, rich replay).
- Rich `per_candle_context` containing: regime (HMM), market_quality_score, hypothetical_long/short (with RR, SL, TP), quality_components, atr_vol_state, etc.
- `StateNativeCore` + `StateNativeRanging` as sophisticated consumers of that state.
- Very good diagnostic tooling (replay + analyzer with state-conditioned slices).
- Some light consumption in `RiskManager` (soft-risk nudges, drift logging) and `StrategyManager` (USE_PER_CANDLE_STATE_FOR_FILTERING).

### Critical Gaps vs. World-Class Practice

| Area | Current Reality | Typical High-Performing Shop |
|------|-----------------|------------------------------|
| **Decision Engine** | Strategies (legacy + state-native) are the primary decision makers. State is mostly a filter or side input. | Clear separation: Regime/State → Alpha Sources → Conviction/Edge Model → Portfolio Construction + Risk Overlay → Execution |
| **State Usage in Live Path** | `per_candle_context` is **not passed** to `generate_all_signals` in the live TradeEngine loop. Shadow emits after signals. | Dense state (or equivalent) is a primary, first-class input to the decision process on every relevant bar. |
| **Selectivity vs. Opportunity** | State-native components can (and do) produce 0 signals for entire windows. Legacy set over-fires in poor state. | Systems are designed so "bad regime for main alpha" does not equal "zero P&L opportunity." Multiple sleeves + adaptive behavior. |
| **Conviction Calibration** | `market_quality_score` exists but is not rigorously backtested for calibration (does top 10% by score actually deliver 2-3x edge?). | Heavy investment in probability calibration, meta-labeling (Lopez de Prado style), and outcome feedback loops. |
| **Position Sizing** | Mostly Kelly inside strategies or fixed risk %. Conviction multipliers exist in state-native but not fully honored in live path. | Dynamic, multi-factor sizing (edge × conviction × regime capacity × portfolio risk budget) at the risk/portfolio layer. |
| **Live vs Research Fidelity** | Rich replay is the "truth." Live path lags significantly in state consumption. | Simulation and live decision paths are as close as possible; monitoring flags divergence immediately. |
| **What happens when edge is low?** | Implicit hope that strategies will just not fire, or they fire anyway (legacy). | Explicit policy: reduce size, switch sleeves, harvest liquidity, or be systematically flat with rules. |

**Core Problem**: We are building an extremely high-quality **filter** (the dense state + state-native logic) and treating it as the **strategy**. This is common in research but rarely sufficient for production day trading P&L.

---

## 2. Proposed Target Architecture (Layered, Specific)

### Layer 0: Market Data & Observation (Already Strong)
- WebSocket + REST fallback for 1m (and higher TF) bars.
- **Dense Per-Candle State Emitter** (evolve ShadowRunner + live equivalent of `generate_per_candle_state`).
  - Runs on every new 1m bar (or configurable frequency).
  - Produces canonical `per_candle_context` record.
  - Exposes `latest_per_candle_state` + historical buffer for lookback.

This layer stays largely as-is. It is one of our biggest assets.

### Layer 1: Regime / State Representation (Evolve, Don't Replace)
Current HMM + Batch 2 quality components is good raw material.

**Recommended evolution**:
- Keep the dense state as the **single source of truth** for market state.
- Add a small **Regime Service** that consumes the dense state and produces:
  - Primary regime label (current)
  - Regime probabilities (distribution over states)
  - Regime transition probabilities / stability
  - Regime-specific "edge multipliers" or "capacity estimates" (learned or configured)
- This service is **descriptive + probabilistic**, not a hard veto gate.

State-native components can still exist, but they become one (strong) consumer of this layer rather than the decider.

### Layer 2: Alpha / Signal Generation (Multiple Sources)
This is where most current "strategies" live.

**Structure**:
- Multiple **Alpha Generators** (can be the existing MA/RSI/etc. families + StateNativeCore + StateNativeRanging + future ones).
- Each generator produces **candidate signals** with raw features:
  - direction, suggested size (or notional), raw confidence
  - features used (for debugging / meta-labeling)
- Generators are allowed to propose in "bad" regimes. Filtering happens downstream.

**How State-Native fits here**:
- `StateNativeCore` and `StateNativeRanging` become **specialized, high-conviction Alpha Generators**.
- They only fire when the dense state is excellent for their style (this is their current strength).
- They do **not** own regime detection or final sizing. They output high-quality proposals when conditions are right.
- Other generators (e.g., a mean-reversion specialist for chop, a breakout specialist for trends, a liquidity-harvesting engine) can coexist and be active in different regimes.

This solves the "0 signals for weeks" problem without forcing the state-native logic to become permissive.

### Layer 3: Conviction Calibration & Meta-Labeling (New / Missing)
This is one of the biggest gaps.

**Purpose**: Turn raw signals + dense state into calibrated probabilities or expected edge.

Techniques used at top shops:
- Meta-labeling (train a model to predict "will this signal be profitable given the state?")
- Calibration plots / isotonic regression / Platt scaling on historical outcomes.
- Features: dense state at signal time + signal characteristics + recent performance in similar states.

Output: For each candidate signal, a **calibrated edge estimate** (e.g., expected return, probability of profit, or expected Sharpe contribution).

State-native signals would naturally tend to have higher calibrated edge when they fire (because they only fire in excellent state).

### Layer 4: Portfolio Construction + Dynamic Risk Overlay (The Real Decision Engine)
This is the layer that is currently almost entirely missing or implicit inside strategies/risk checks.

Responsibilities:
- Takes all calibrated alpha proposals + current portfolio + latest dense state.
- Decides:
  - Final position sizes (can be zero, reduced, or even opposing hedges).
  - Overall portfolio risk budget for the current regime.
  - Explicit "flat" or "defense mode" when aggregate edge is below threshold.
  - Correlation / crowding adjustments.
- Uses techniques such as:
  - Risk-parity or volatility targeting per regime.
  - Kelly or fractional Kelly with regime capacity multipliers.
  - Drawdown-aware or regime-aware position limits.
  - Explicit "no-edge" policy (e.g., "if aggregate expected edge < X% of risk budget, reduce to 20% size or flat").

This layer is where "the state is bad for our main strategies" turns into intelligent behavior instead of either "trade garbage" or "trade nothing."

### Layer 5: Execution & Order Management (Existing, Can Be Strengthened)
- Smart order routing, slippage control, fill probability models.
- Post-trade analysis feeding back into Layer 3 (calibration) and Layer 4 (risk model updates).

---

## 3. How the Existing Dense State and State-Native Components Fit

**Dense Per-Candle State**:
- Becomes the **canonical market observation layer** (Layer 0/1).
- Fed to every downstream layer.
- In live path: the ShadowRunner (or a dedicated live equivalent) must emit on every relevant bar **before** the decision engine runs, not after.

**StateNativeCore / StateNativeRanging**:
- Move from "the strategy" to **high-conviction Alpha Generators** inside Layer 2.
- They continue to be extremely selective — that's their value.
- They output proposals with very high raw quality when the state is excellent for their regime style.
- They no longer need to carry the full burden of "should we trade at all right now?" — that moves to Layer 4.

This preserves all the good work done on the state-native components while making the overall system robust.

---

## 4. Concrete Next Steps & Prioritization (Pragmatic)

**Phase 1 (High Leverage, Low Risk — 2-4 weeks)**:
1. Wire the existing `latest_per_candle_state` into the live `SignalProcessor` / `StrategyManager.generate_all_signals` call (pass it through on the timer).
2. Make StateNative* + upgraded legacy strategies actually receive the context on every live decision cycle.
3. Move the current light per-candle filtering logic in StrategyManager into a more explicit, testable "State Filter" component.
4. Add basic monitoring: "what % of bars have rich state attached in live vs replay?"

**Phase 2 (Architecture Refactoring)**:
- Introduce a thin **Alpha Proposal** abstraction.
- Build a minimal **Portfolio / Risk Decision Layer** that sits between filtered proposals and `ExecutionEngine`.
- Start with simple rules (e.g., "if no proposals have calibrated edge above threshold in current regime, go to 30% risk budget").

**Phase 3 (Calibration & Sophistication)**:
- Instrument every signal with dense state snapshot at generation time + outcome.
- Build calibration feedback (even simple logistic regression or binning at first).
- Add 1-2 additional alpha generators that are intentionally good in the regimes where StateNative is quiet.

**Phase 4 (Production Hardening)**:
- Make simulation fidelity a first-class metric (live vs replay divergence alerts).
- Explicit "no-edge" policy with measurable triggers.
- Regime-aware allocation across sleeves.

---

## 5. Philosophical Shift Required

The biggest mental model change:

**Stop treating "generating a signal" as the goal of the strategy layer.**

The goal of the alpha layers is to generate **well-calibrated proposals with associated edge estimates**.

The goal of the risk/portfolio layer is to turn those proposals + the current dense state into **intelligent position sizing and activity level**, including the intelligent choice to do very little or nothing.

The dense per-candle state is not a replacement for strategies. It is the highest-quality **context** we have ever had. Using it only as a filter inside strategies (or as the strategy itself) under-utilizes it.

World-class shops win by having better context + better calibration + better portfolio-level decision making on top of that context — not by having one perfect filter that only trades in the top 1% of moments (unless they are running a tiny, high-capacity, high-frequency book).

---

This architecture is deliberately evolutionary. It reuses the dense state work as the foundation rather than throwing it away, while fixing the structural problems that are currently causing the "0 signals vs. low-quality signals" dilemma.

If you want, the next step is to turn this into a phased implementation plan with specific files to change and new modules to introduce. Let me know the direction and priority.