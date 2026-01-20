# Sanity (Data Window Validity Gate)

## Presence
- Observation count:
  - A (REx→Carry) range-lookback: `n=96` (job `da4d15abfe7a0197`, see `.../jobs/da4d15abfe7a0197/raw/stdout.log`)
  - B (FB→MR) breakout-lookback: `n=48` (job `efd41d07956aa14a`, see `.../jobs/efd41d07956aa14a/raw/stdout.log`)
- % windows with 0 observations: `0%` for both A/B in the sampled gate windows (`nonZeroFrac=1.000`)
- Hard-stop status: pass (gate logged by bots; trades allowed after gate)

## Coverage
- Timestamp span (min/max):
  - A gate window: `tMin=2023-12-29 14:25`, `tMax=2024-01-01 23:55` (UTC)
  - B gate window: `tMin=2024-01-02 17:55`, `tMax=2024-01-02 21:50` (UTC)
- Expected interval: 5 minutes (M5)
- Timezone declared: UTC (cBots `TimeZones.UTC`; scenarios `metadata_json` notes UTC)
- Session boundary notes (if applicable):
  - Boundary enforced in bots at `22:00 UTC` with `NoTradeMinutesBeforeBoundary=10` (intraday flat requirement)

## Non-degeneracy
- % zeros: `0%` in the sampled gate windows (range > tick threshold for all sampled bars)
- # unique values: not explicitly computed (variance used as proxy)
- Variance / IQR:
  - A: `var=62.5584...` (range variance over lookback window)
  - B: `var=51.6927...`
- Constant-by-session flags: none observed in the sampled gate windows

## Notes / follow-ups
- Gate evidence is emitted by the bots as `gate_window ...` lines in job stdout:
  - `research/workspaces/research_1/artifacts/jobs/da4d15abfe7a0197/raw/stdout.log`
  - `research/workspaces/research_1/artifacts/jobs/efd41d07956aa14a/raw/stdout.log`


