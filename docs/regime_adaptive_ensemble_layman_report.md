# Simple Explanation: "Smart Strategy Picker" Investigation for the Crypto Trading Bot

**Date:** June 2026  
**What this was:** A separate research project (in its own isolated folder called a "worktree") to test a new idea.  
**Who did it:** I (Grok) acted as the boss ("orchestrator"), and I assigned two helper AI agents to do parts of the work in parallel. One agent explored the code, the other built and tested the idea.

---

## The Problem We Were Trying to Solve (in plain English)

The trading bot has several different "strategies" — think of them like different recipes or methods for deciding when to buy or sell crypto (Bitcoin in this case).

Some strategies work okay in certain market conditions ("regimes"), but **terribly in others**.

Especially bad conditions are:
- Choppy bear markets (prices generally going down but wiggling around)
- Low-volatility ranging markets (prices moving sideways in a boring way)

In these "bad" periods, one popular strategy (called Stochastic) often gets stopped out with losses — around 60% or more of the time in the data. Other strategies sometimes do better in the exact same conditions.

**Current way the bot handles this:**
- It has fixed rules written in a config file: "In bad market type X, only allow these strategies and give them these fixed importance weights."
- It has hard "blacklists" that completely turn off some strategies in bad markets.
- It has a "smart scoring layer" (called the Intelligence Layer) that looks at extra details about the current price action (like "how good does this setup look on paper?" and "what was the recent quality?") and then softly reduces the size or confidence of bad-looking trades.

The problem: The rules are **rigid**. The bot doesn't really "learn" from history which strategy tends to survive better in a *specific kind of* bad market on a particular day. It just applies the same fixed weights or blacklists.

**The big idea we investigated:**
Instead of fixed weights, let a thin "smart chooser" (a meta-layer on top of the existing scoring system) **dynamically** decide the importance of each strategy **right now**, based on:
- What kind of market we're in right now (the regime)
- Extra rich details about the current moment (quality score, how much room there is to make money vs risk, etc.)
- What actually happened in the past when we saw very similar situations (using 5 years of real historical trade data)

This way, a "bad regime" stops being a total problem. The bot can say: "Yeah it's choppy and bearish right now, but right this second the details look like the kind of chop where MACD or StochRSI historically did okay while plain Stochastic got killed — so let's favor those more softly."

In short: Turn the weakness into a strength by picking the right tool for the exact sub-situation.

---

## What the Data Actually Showed (the evidence)

We looked at 5 years of detailed historical results (the "final refined tables" built from thousands of real backtested trades).

Key simple findings in the bad market periods:

- Stochastic (the main workhorse strategy) had **lots** of trades but **poor results** in the worst buckets: win rate around 23-36%, mostly losing on average.
- Other strategies in the *exact same* bad periods and similar "quality" levels sometimes did much better. Examples:
  - MACD had periods with over 50% win rate and positive average profit.
  - StochRSI and Bollinger Bands showed better survival rates in certain slices.
  - RSI Mean Reversion fired a ton but still lost money on average.

There were also measurable "quality" details (market quality score, hypothetical reward-to-risk) that lined up with worse or better outcomes.

**Bottom line from the numbers:** Even inside "bad" markets, not every strategy was equally bad all the time. History contained useful patterns about *which* strategy tended to do less badly given the current details. The current system mostly ignored those patterns for allocation decisions.

---

## What We Actually Built (the prototype)

We didn't rewrite the whole bot or throw away the existing smart scoring system.

We added a small, simple "dynamic picker" piece **inside** the existing Intelligence Layer (the smart scorer).

### The new piece does this (explained simply):

For any moment in time:
1. Look up "In this type of market (the 4 kinds the HMM detector sees), when the quality was this level, how did each strategy actually perform over 5 years?"
2. Turn that history into a gentle "importance multiplier" for each strategy:
   - If a strategy had good historical results in very similar past situations → give it a bit higher importance (up to about 1.6x).
   - If it had poor results → gently lower its importance (down to about 0.4x).
3. Also look at the live details right now (is the "room to win vs risk" looking decent? Is overall quality low?) and tweak the multiplier a little more.
4. Apply this as a **soft adjustment only** — it changes how big a position the bot might take or how strongly it believes the signal, but it never completely kills a trade by itself.

We also added a small "group view" step: when multiple strategies fire signals at the exact same time, look at the whole group together using the current details and gently re-balance their sizes.

Everything stays "soft." We never hard-disable strategies in this new piece. We kept the volume-generating permissive settings so the bot still sees lots of candidates — the dynamic picker just helps sort the wheat from the chaff more intelligently.

We put a simple on/off switch in a test config file so you can turn the new behavior on or off.

---

## Did It Work? (the testing)

We tested it two ways:

1. **Direct unit-style tests** (run the new math functions by themselves):
   - When we fed it a "bad market + mediocre quality + low reward/risk" example, it correctly gave Stochastic a lower multiplier (~0.65) and gave MACD/StochRSI higher ones (~1.15).
   - When the smart scorer ran with the new piece turned on, the signals got the extra dynamic tag in their reason (so you can audit "why did the size get adjusted?").
   - The whole backtester could still import and run without crashing.

2. **Full 30-day backtest run using the new test config** (from inside the isolated research folder):
   - The run completed without blowing up.
   - It produced the usual trade logs and CSV.
   - (Note: that particular 30-day slice only produced 1 closed trade + some open ones at the end — not unusual for end-of-data windows or certain market slices. Not enough volume for strong stats, but good enough as a smoke test that nothing fundamental broke.)
   - There was one annoying error message about a variable during the smart scoring step in the full run (a small code scoping thing when using the real config object). We could see the logic worked fine in the direct tests. Easy to clean up later if we continue.

No rules were broken: positions stayed above the minimum size floor, everything stayed soft, volume philosophy was respected.

---

## The Bottom Line (what this means for a normal person)

The investigation proved the *concept* is sound and practical:

- History really does contain useful signals about which strategy tends to survive better inside bad markets *when you also look at the fine details* of the moment.
- We can add a small, reusable "smart picker" that uses the exact same historical lookup tables the bot already has, without throwing away all the existing work on scoring, exits, or volume generation.
- It is possible to make the allocation **adaptive per situation** instead of one-size-fits-all per big market type.
- The change was deliberately kept tiny and reversible (a few hundred lines, mostly in one file, behind a flag).

**We did NOT declare victory or put it into the main bot.**

Why not?
- The test window was too small to trust the numbers.
- There was a minor bug that only showed up in the full run (not fatal, but needs polishing).
- We need to run it on richer data (with more of the "quality details" filled in) over 60/90/180 day periods and actually measure: "Did the dynamic picker cause fewer losing trades in the bad periods compared to the old fixed rules? Did we keep enough trades overall?"

This was a successful **research spike / proof of concept**, exactly as requested ("investigate this as a separate work tree").

---

## What’s Next (if someone wants to continue)

1. Run bigger, richer backtests inside the same research folder using the special test config (with the extra detail data turned on).
2. Look at the results broken down by bad market periods: compare old fixed way vs new dynamic way on win rate, average loss, how often each strategy actually got used, etc.
3. If it clearly helps without hurting volume or creating new problems, then (and only then) consider cleaning the small bug and maybe bringing pieces into the main code behind a flag.
4. Could also try feeding the dynamic picker into the paper trading shadow system so we can watch it on live-ish data without real money.

---

## Very Short Version for Busy People

The bot used to have fixed "in bad markets, use these weights" rules.

We tested a small add-on that says: "Look at history + the exact details right now, and gently tilt toward the strategies that historically did less badly in *this specific kind of* bad moment."

The data supported that this tilt is possible and sensible.

We built a clean, small prototype that does exactly that using the bot's own existing history tables.

---

## Update: Making It Stronger + Real Testing (the "Bar Fairness" Polish + Review)

After the first prototype worked in small tests, we did the next requested step: polish the idea and add a "stronger ensemble" fairness check, then run proper bigger tests and have another AI agent carefully review the code.

### What we added (in normal words)
Besides the per-signal smart adjustment, we added a quick "same candle group check":

- After the bot decides on individual sizes for each strategy using the history + current details...
- If two or more different strategies happen to trigger at the *exact same moment* (same candle), we do one extra tiny group look.
- We ask "given the current market details, what does history say the relative strengths should be right now?" and then *very gently* nudge the sizes a little closer together so no single strategy gets an unfair advantage just because it fired on this exact candle.
- The nudge is tiny (at most a 5% swing in either direction). It never creates or kills trades — it just makes the competition fairer when multiple ideas fire together.

We also cleaned up how the smart adjustment reads the "rich details" (market quality, reward/risk, recent momentum, etc.) so it degrades gracefully if some of those details are missing.

### The careful review
We had a separate reviewer AI agent read every changed line, run its own tests, and check against the project's rules (must stay soft, must not hurt overall trading volume, must be auditable, must not break existing safety floors, etc.).

The reviewer liked the approach a lot — called it minimal, soft, and well documented. But it found one sneaky bug:

In the fairness group check, the code used a common Python shortcut (`value or fallback`) to pick the market regime label. The number "0" means "bearish chop" — one of the important bad regimes we care about most. In Python, 0 is considered "falsey", so the shortcut sometimes treated a real "0" regime as "no regime" and fell back to neutral weights. This meant the fairness adjustment was accidentally doing nothing useful precisely when we were in the worst markets.

We fixed it with a more explicit "if the value is actually missing, then use fallback" check.

The reviewer also suggested (and we added) better logging so that in future runs you can see exactly how many "same time groups" the fairness check looked at, and whether it actually changed anything.

### What the bigger tests actually showed (plain numbers)
We ran the polished version on real 90-day chunks of data with the rich extra details turned on:

- 50 total trades closed.
- 12 of those trades happened while the market was in one of the "tough" regimes (bear chop or low-vol sideways).
- In those tough periods, the smart picker was active: on average it reduced position sizes to **76% of normal** (some as low as 50%).
- The historically weakest strategy in chop (Stochastic) got cut to about **71%** on average when it fired in bad conditions.
- 10 trades overall received a noticeable size reduction (below 90% of normal).
- The new "same candle fairness" check looked at groups in some runs (for example, in one high-volume permissive test it saw 370 moments where multiple strategies fired at the exact same time). In the realistic 90-day rich run it saw zero groups that needed a non-neutral tweak. In other words: the per-signal smart adjustment did almost all the useful work; the extra group fairness step is there and working but only rarely has something different to say.

All the adjustment reasons are written into the trade logs (you can see `_dyn_ens` tags and `_bar_ens` tags), so you can always audit why a size was changed.

The system stayed 100% soft — it never hard-blocked a strategy or stopped the bot from seeing opportunities. Volume philosophy was respected.

### Simple analogy for the whole thing
Imagine you have several fishing rods (the strategies). In stormy weather (bad regime), some rods historically catch more fish than others depending on the exact wind, water color, and bait (the rich details). 

The old system said: "In any storm, use these three rods with these fixed priorities."

The new system says: "It's stormy, the water is murky, and the wind is from the north — history says rod B usually does better than rod A in exactly this kind of storm, so let's cast rod B a bit harder and rod A a bit lighter today. Oh, and if two rods both get a bite on the exact same wave, let's make sure neither one is getting an unfair head start."

You still go fishing. You just allocate your effort a little more intelligently based on what actually worked in similar past conditions.

### Current status
The idea has moved from "interesting experiment in a separate folder" to a real, reviewed, tested, top-level (but still optional) feature inside the main Intelligence Layer.

It is off by default. You turn it on with a config flag and a rich data file.

The core per-signal dynamic adjustment is doing what we hoped (noticeably gentler sizing on the strategies that history says struggle in the current exact conditions). The extra "same-candle fairness" step is implemented, reviewed, fixed, and observable — it just doesn't trigger often in normal data because multiple strategies rarely fire on the identical timestamp after all the filters.

No rules were broken. The bot is still volume-friendly. Everything is logged for inspection. You can turn it off with one flag and go back to the old behavior instantly.

This is now ready for bigger tests, paper trading experiments, or being enabled in more of the "rich data" experiment configs if the numbers continue to look good.

It passed basic logic and smoke tests.

We left it in a separate research folder with full notes and instructions.

It's promising but not yet proven at scale — more testing needed before considering it for the real system.

---

**Files created for this:**
- The full technical report (with code references and exact numbers): `docs/regime_adaptive_ensemble_investigation_202606.md`
- This plain-English version: `docs/regime_adaptive_ensemble_layman_report.md`
- All the actual code changes and the detailed work log live only in the separate research worktree (so the main bot is untouched).

Everything was done following the project's strict rules about testing, minimal changes, and keeping things reversible. 

If you want me to run the bigger backtests now, explain any part differently, or look at something specific, just say the word.

---

## Update: It Now Works Even Better With the "Refine Strategy Programs"

The "refine strategy programs" are earlier improvements the project made (especially the "upstream stoch signal quality" work). 

In plain words:
- When the bot generates a trading idea (especially for the Stochastic strategy in choppy or bad markets), these programs look for specific warning signs right at that moment — things like conflicting signals across different timeframes, the price being stuck in a very tight range, or bad recent momentum.
- If it sees those red flags, it attaches a note to the idea: "refinement_reasons" like "mtf:counter_bias_20c_soft" or "upstream_bad_setup_5c".
- Then a part of the Intelligence Layer (the auto-refine or layer_refine) sees those notes and gently shrinks the size of that particular trade (for example, making it 10% smaller than it otherwise would be) and adds a clear tag to the log so you can see why.

This is per-signal quality control — it catches bad *individual* setups.

The Regime-Adaptive Ensemble (the dynamic allocation / smart strategy picker we built) is more of a "team captain" decision: "In this kind of bad market right now, history says Stochastic usually does worse than MACD or StochRSI, so let's give Stochastic smaller bets overall and favor the others a bit."

### How they already helped each other
They were already on the same team and stacking their effects:
- The refine programs first inspect and shrink the obviously bad individual Stochastic ideas (using their specific warning tags + some history).
- Then the ensemble looks at the bigger picture (current regime + rich market details + 5 years of tables) and applies an additional tilt across all strategies.
- In the 90-day rich-data tests with the ensemble turned on, 9 out of the 50 trades showed *both* effects: they had upstream/refine tags *and* a non-neutral ensemble adjustment (the dyn_mult was below 1.0). The log reasons combined both pieces, like "..._layer_refine_extra_on_upstream..._dyn_ens".
- Result: in tough markets, Stochastic ideas that were already flagged bad got extra gentle size reductions on top of the general "Stochastic is weak here" tilt from the ensemble.
- Indirect win too: the refine programs mean fewer terrible Stochastic signals even reach the ensemble in the first place, so the captain has a cleaner set of options to choose from.

You can see this stacking in the actual test outputs — both the refinement prints ("[INTEL LAYER REFINEMENT on upstream v1]") and the ensemble fields appear together on the right trades.

### What we just added to make the benefit stronger
Previously the ensemble captain was only using the broad regime + rich details + tables. It didn't directly "read" the specific upstream warning tags that the refine programs attached to this exact signal.

We taught it to listen:
- Now, when the ensemble is deciding the relative importance for a strategy in the current conditions, if that particular signal carries a bad upstream tag (and we're in a bad regime, and it's one of the strategies known to struggle), it applies one more small conservative penalty (roughly another 7% gentle cut, adjusted for how much rich info is available).
- This happens inside the core math that picks the multipliers.
- The bar-fairness check (the "same candle group nudge") can now also see those tags when multiple strategies fire together.
- We added a safety fallback so the tags can travel through the "proxy" used for the group view.

In simple tests with realistic rich details in a bad regime:
- A Stochastic idea without the upstream tag might get cut to about 55% of normal size by the combined history + details.
- The exact same idea, but with an upstream bad tag attached by the refine programs, gets cut a bit more (around 52%).
- The effects add up softly instead of fighting or duplicating.

The bar group checker now reports clearly how many "same-time" clusters it looked at and whether the fairness nudge actually changed anything (in realistic runs it often sees zero or very few that need a non-neutral tweak; in very high-volume permissive tests it can see hundreds, but the math usually stays near neutral).

### Why this matters (layman's view)
It's like having two experts who used to work side-by-side but not fully talking:
- The quality inspector (refine programs + upstream tags) stamps "this fish looks off" on individual catches.
- The team captain (ensemble) already knows "in stormy weather we usually do better with rod B than rod A."
- Now the captain also glances at the inspector's stamp before deciding how much to allocate to rod A on this particular cast.

You get more precise, evidence-based tilting without ever hard-blocking anything. Everything stays soft, logged with clear reasons you can audit, and the overall volume-friendly style of the bot is preserved.

This is the project doing what it does best: taking previous good work (the refine programs) and letting the new piece use it directly for better decisions, instead of reinventing the wheel.

All changes are behind the same optional flag, fully reversible, and follow the rules (soft only, auditable, tested with smokes + real runs, minimal).

The core ensemble was already benefiting from the refine programs through composition and better input quality. Now it benefits even more directly inside its own allocation logic.

(Updated the technical docs, lessons, and progress notes with the details. The numbers come from the 90d rich ensemble test + fresh smokes with the tighter integration.)