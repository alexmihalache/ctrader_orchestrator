This is feedback on progress_report_cycles_001_004.md.

Your write-up is solid. It reads like an actual internal research note: clear null, clear cost layer, negative control, walk-forward, and explicit kill criteria. If you ran this in a disciplined shop, the default decision would be exactly what you wrote: stop treating this as an alpha thread.

That said, there are a few places where the conclusion is right but the reasoning can be tightened, and a few “next steps” that are higher-leverage than what you listed.

⸻

What you did well (keep doing)

1) You made the negative control do real work

The control_random @60s quoted ≈ -1.13 bps (n~6524) is a strong anchor. It quantifies the “spread drag floor” on this feed at that horizon. That’s the right kind of baseline to keep you honest.

2) You kept the loop null-first and killed “promising” noise

Cycle_003/004 “improvements” that are horizon-fragile and don’t reject null are exactly the kind of thing most teams would promote by story. You didn’t. Good.

3) You tightened walk-forward beyond intraday

Moving from intraday split to 5-day train / 5-day test is a meaningful step up. It’s not perfect, but it eliminates the most common self-deception.

4) You correctly treat “no trade” as a valid output

This is important: most discovery programs falsely assume the only valuable deliverable is alpha. In practice, “avoid the bad trades” is often more robust.

⸻

Main critique: your experiment is still missing two “Simons-level” controls

A) You don’t have a microstructure-consistent null

Permutation of outcomes is fine for sanity checks, and block bootstrap is better for dependence, but neither preserves the microstructure structure that matters here (spread dynamics, quote staleness, tick clustering).

A better null for this specific setting is:
	•	time-shift / circular shift null: shift the entire future-return series by a random offset per day (or per block), preserving autocorrelation and microstructure distribution but breaking alignment with opportunities.
	•	jitter null for opportunity timestamps: randomly jitter each opportunity time by ±J seconds within the same day (with constraints to avoid crossing session boundaries), preserving time-of-day and local market conditions while breaking exact trigger alignment.

If you add these and still see nothing, your “kill” conclusion becomes even stronger.

B) Your horizon ladder may be mixing different regimes of execution realism

You’re using quoted entry at t_i and quoted exit at t_i+H off a 1s forward-filled grid. That can be OK, but it creates two risks:
	1.	Quote staleness bias: forward-fill can create fake “free” exits or entries if the quote wasn’t actually tradable at that second. You said you added staleness tracking in cycle_002+, which is good—but you didn’t say you enforced a hard rule like:
	•	“if either entry or exit quote is stale beyond X ms/seconds, exclude or mark separately”
	2.	Asymmetric tradability: spreads and tradability are worst exactly when your triggers fire (big move, stress). Quoted-layer is already pessimistic, but forward-fill + staleness can be pessimistic in the wrong way (or optimistic). You need to explicitly segment:
	•	fresh quotes vs stale quotes
	•	stable spreads vs spiky spreads
and compute xEV separately.

If you already did this, make it explicit in the report and treat “stale-quote opportunities” as a separate opportunity family.

⸻

Your “kill as alpha” is directionally correct — but here’s the sharper framing

Right now you’re implicitly concluding:

“This opportunity family doesn’t beat quoted costs.”

That’s true. But the stronger (more transferable) statement is:

On this feed, at these horizons, the dominant signal is microstructure friction.
Any alpha must either (i) operate at longer horizons where friction is small relative to expected move, or (ii) explicitly exploit/avoid friction regimes.

This matters because it tells you what to change.

⸻

Where you might still be anchoring (and how to break it)

You worried about anchoring on regimes/Markov. Ironically, this thread anchored on something else:

You anchored on “frequent opportunity triggers” in tick space

The 5s move threshold-cross family is structurally predisposed to fail under spread-broker microstructure because:
	•	the trigger times correlate with spread widening and quote instability
	•	the expected move over short horizons is often not enough to clear the cost floor

You proved that with control_random. The lesson is: don’t keep polishing triggers in the same high-friction band.

To “think outside memory”, you should force a pivot that changes at least one of:
	•	horizon scale (move to 5m–4h style)
	•	execution model (get executed fills)
	•	opportunity family (events tied to state changes that are not cost-amplifying)

⸻

Concrete improvements I’d make to your next cycle (highest leverage)

1) Add an “edge budget” calculation: required gross edge to overcome cost floor

You have a measured floor: ~-1.13 bps at 60s for random timestamps.

Do this explicitly:
	•	compute cost_floor(H) from control_random for each horizon H
	•	compute best_possible_mid_edge(H) from your best mid-layer pockets
	•	ask: is best_possible_mid_edge(H) even theoretically large enough?

If mid-layer pockets are, say, +0.3 bps at 60s and floor is -1.13 bps, then the thread is mathematically dead without execution edge. That’s a clean kill.

2) Add a “quote quality gate” and report xEV conditional on quote quality

Define:
	•	is_fresh_entry, is_fresh_exit (and optionally continuous staleness)
	•	spread_z or spread_percentile

Then report:
	•	xEV only on “fresh quotes”
	•	xEV only on “top 50% best spreads”
	•	xEV during “normal conditions” vs “stress conditions”

This tells you whether you’re failing because:
	•	no alpha exists, or
	•	alpha exists only when trading is cheap

If it only exists when cheap, that’s not necessarily alpha—could be selection bias—but it becomes a gating deliverable.

3) Add a “non-directional” objective explicitly: tail risk and avoided loss

You’re halfway to Option B already. Make it explicit and measurable:

Define baseline strategy = “trade everything in this opportunity family”.

Then define gating candidate = “do not trade when stress score above threshold”.

Score it as:
	•	reduction in expected loss (delta xEV) net of opportunity count lost
	•	stability across days
	•	robustness to threshold perturbations

That becomes a productizable output even without executed fills.

⸻

About Option A (executed-layer): do it, but be careful what it proves

I agree: if you want to keep any “alpha” budget here, the next step is executed-layer measurement. But note:
	•	executed-layer on a retail spread-bet feed may be worse than quoted, not better.
	•	the only way executed-layer is better is if your execution avoids the worst quotes (limits, timing filters) or your modelling of quoted is overly pessimistic.

So pre-register the expectation:
	•	executed-layer will likely be <= quoted-layer unless your strategy meaningfully changes execution or timing

And define the minimal executing strategy exactly as you described: deterministic entry/exit relative to opportunity time, purely to measure realised costs.

⸻

About Option C (pivot): your best pivot isn’t “different TA on US500”

The best pivot is: change the friction-to-signal ratio.

That usually means:
	1.	Longer horizons (minutes to hours), because spread becomes a smaller fraction of expected move
	2.	Or opportunity families that are not triggered in the worst microstructure moments, e.g.:
	•	post-stress recovery windows
	•	volatility stabilization (vol-of-vol falls)
	•	liquidity normalization (spread compresses after widening)

Those are still “tick-derived”, but they avoid the obvious trap: “trade exactly when it’s most expensive.”

⸻

Final recommendation

Your decision is correct:
	•	Kill as alpha discovery for this opportunity family under quoted-cost evaluation.
	•	Continue only if you choose one of:
	•	A) add executed-layer measurement and run a very narrow, pre-registered retest, OR
	•	B) explicitly reframe as microstructure gating with avoided-loss scoring.

If you do neither, stop spending cycles here.

⸻