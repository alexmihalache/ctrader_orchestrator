# Decisions (append-only)

> LEGACY NOTICE:
> - Canonical artifacts now live at repo root: `docs/`, `tasks/`, `tmp/agent/`.
> - This `.cursor/project/docs/DECISIONS.MD` file is legacy; use `docs/DECISIONS.MD` going forward.
>
> Canonical decisions log (track-aware system). Tag entries by track: `[TRK: <TRK>]`.
>
> Legacy decisions are in `docs/DECISIONS.MD` (read-only). Do not update legacy; reference it when needed.

## <YYYY-MM-DD><letter>-D001 [TRK: <TRK>] <title>
Context:
Decision:
Alternatives:
Why:
Consequences:

## 2026-01-07 (cycle_006 outcome)

- Date: 2026-01-07
- Decision: **Do not promote** any cycle_006 alpha hypothesis; proceed (if at all) with an **entry-only gating** iteration.
- Context:
  - cycle_006 produced positive-looking quoted pockets but they failed stability (day-level) and/or lacked null rejection.
  - quote-quality gating showed strong improvements but relied on exit-quote conditions (not implementable at entry).
- Options considered:
  - Promote the best quoted pocket (`move_5s_cross/extreme/follow @ 3600s`)
  - Promote quote-quality gating as a deliverable
  - Promote nothing; iterate by redefining gating to entry-only; then re-evaluate
- Why chosen:
  - Promotion rules require stability (>60% days) and null rejection; these were not met.
  - Gating must be implementable (entry-only information); current gate uses exit conditions.
- Consequences / tradeoffs:
  - No promoted alpha from tick-only quoted analysis in cycle_006.
  - Next iteration is clearly scoped: entry-only gating + re-score avoided-loss/ES5 + stability.
- Revisit trigger: If entry-only gating remains strong and stable, expand null testing to those pockets and/or add executed-layer probe runs.

---

## 2026-01-07 (cycle_007 outcome)

- Date: 2026-01-07
- Decision: Cycle_007 confirms **strong gating value** after removing exit-lookahead, but **do not promote yet** due to remaining implementability + null-conditioning gaps.
- Context:
  - Entry-only gating (`gating_entry_*`) shows stable mean and ES5 improvements on test.
  - However, spread gating uses within-day percentiles (`spread_pct`), which is not past-only, and expanded nulls require matched conditioning.
- Options considered:
  - Promote entry-only gating immediately
  - Promote nothing; iterate to remove within-day spread percentile lookahead and rerun null validation
  - Kill the thread
- Why chosen:
  - Exit-lookahead is fixed, but within-day spread percentiles are still a lookahead surrogate.
  - Candidate null results are not yet apples-to-apples with the observed conditioning, so they cannot be used for promotion.
- Consequences / tradeoffs:
  - Next step is tightly scoped: replace spread percentiles with past-only spread thresholds (train-derived spread_bps or rolling) and rerun gating + matched nulls.
  - Directional alpha remains unpromoted; gating remains the main deliverable track.
- Revisit trigger: If gating remains strong under past-only spread definitions and candidate pockets survive matched nulls, promote gating (and possibly a pocket); otherwise kill tick-only alpha and/or pivot to executed-layer research.

## Cycle_008 — Past-only spread gates + matched nulls (resolved Cycle_007 blockers)

- Date: 2026-01-08
- Decision: **Promote gating conceptually** (it is now past-only/implementable and survives), but **do not promote any directional pocket**.
- What changed:
  - Replaced within-day spread percentiles with **past-only** spread gates:
    - **Abs threshold** (train-derived spread_bps quantile)
    - **Rolling quantile** (past-only within-day, with warmup)
  - Rebuilt candidate nulls as **matched-conditioning** (time-shift + matched-jitter restricted to the same entry-only filter manifold).
- Key findings:
  - **Gating survives strongly** under both past-only definitions:
    - `entry_combo_abs`: test ES5 improvement ≈ **+1.76 bps @ 1800s**, **+2.48 bps @ 3600s** with ~**0.87** retained and day-improvement fractions **0.81** (1800s) / **0.78** (3600s).
    - `entry_combo_roll`: even stronger tail lift (test ES5 ≈ **+6.29 bps @ 1800s**, **+8.74 bps @ 3600s**) but lower retention (~**0.65**) and still acceptable day-improvement fractions **0.80** / **0.71**.
  - **Directional pocket set A** fails matched nulls (e.g. `move_5s_cross/extreme/follow @ 3600s` has low matched-jitter percentiles), so **no pocket promotion**.
  - **Microstress pockets** show some large observed means, but matched null percentiles are not compelling enough for promotion.
- Artifacts:
  - `simons_approach/cycle_008/out/gating_entry_tail.csv`
  - `simons_approach/cycle_008/out/gating_entry_stability.csv`
  - `simons_approach/cycle_008/out/null_tests_matched.json`
- Next step:
  - Choose a default production gate (**abs** for higher retention; **rolling** for more aggressive tail-risk reduction) and implement it as a reusable module for downstream strategies (ALLOW / COOLDOWN / SIZE_DOWN).

## 2026-01-09 (cycle_009 plan + implementation: executed-layer gate validation on <removed_strategy>_composite_v1) [TRK: GATE_EXEC]

- Date: 2026-01-09
- Decision: Validate the cycle_008 tradability gates on **executed-layer** backtests by integrating a past-only gate into `<removed_strategy>_composite_v1` and running a cycle_009 A/B test (no-gate vs abs vs rolling).
- Context:
  - cycle_008 demonstrates robust, past-only, entry-time gating improvements on quoted-layer avoided-loss framing.
  - shipping requires confirming that gating improves **executed** outcomes (PnL, drawdown, tail) for real strategy execution dynamics.
- Options considered:
  - Implement gating as an external pre-trade module only (outside strategy), without re-running executed backtests
  - Modify the strategy to include gate toggles so backtests can isolate gate impact in a controlled A/B setup
  - Defer executed-layer validation and ship gating based only on quoted-layer research
- Why chosen:
  - Backtest harness already supports scenario/params/build/job workflows and produces structured executed trade history (`report.json`).
  - Embedding the gate behind params yields minimal operational friction and clean attribution of differences across variants.
- Consequences / tradeoffs:
  - Adds gate-related parameters/state to the cBot (must be kept minimal and clearly encoded in labels/comments).
  - Calibration is done in-bot (past-only) rather than via external precomputed thresholds; this matches implementability but can vary by scenario window.
- Revisit trigger:
  - If executed-layer results show no improvement or severe “no-trade” behavior, revise gate thresholds or action (e.g., size-down) or kill the gating deployment path for this strategy.
