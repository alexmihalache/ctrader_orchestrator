# Results

## Executive summary
- What was tested:
  - 3 minimal candidate cBots (A/B/C) on `NAS100_SB` M5, intraday-only with `22:00 UTC` day boundary.
  - Baselines: do-nothing, random-frequency, naive momentum.
  - Time splits: IS \(2024-01-02 → 2024-03-31\), OOS \(2024-04-01 → 2024-06-30\).
  - Costs: low/mid/high (commission = 0/10/20) for C on IS; mid for all bots.
- Verdict (Exploratory / Promising / Robust / Production-grade): Exploratory; C is the only candidate not dominated on IS, but it fails the first quick OOS check at mid cost.

## Metrics vs baselines (after costs where relevant)
- IS (mid cost, scenario `4b41a4140a98`, 2024-01-02 → 2024-03-31):
  - Do nothing: netProfit=0, trades=0
  - Random-frequency (job `fd51e2dd47fa4855`): netProfit=-1739.95, trades=763, maxDD%=18.90
  - Simple heuristic (naive momentum) (job `713b6abf93a87878`): netProfit=-7761.08, trades=4325, maxDD%=77.75
  - A (REx→Carry) (job `da4d15abfe7a0197`): netProfit=-604.24, trades=379, maxDD%=7.87
  - B (FB→MR) (job `efd41d07956aa14a`): netProfit=-871.28, trades=377, maxDD%=9.73
  - C (ToD drift) (job `9b74ea6a831357c1`): netProfit=175.82, trades=63, maxDD%=6.40

- OOS (mid cost, scenario `ef2b699740cb`, 2024-04-01 → 2024-06-30):
  - Do nothing: netProfit=0, trades=0
  - Random-frequency (job `868cf867e344656a`): netProfit=-1002.29, trades=800, maxDD%=11.09
  - Simple heuristic (naive momentum) (job `c6483b6fd782a1a9`): netProfit=-10000.24, trades=4224, maxDD%≈100
  - C (ToD drift) (job `e7913beadad6627f`): netProfit=-225.50, trades=65, maxDD%=5.66

## Cost sensitivity (>=3 levels)
- C (ToD drift), IS:
  - low (commission=0, scenario `449927831dd9`, job `b2f63ad70f827808`): netProfit=198.50, trades=63
  - mid (commission=10, scenario `4b41a4140a98`, job `9b74ea6a831357c1`): netProfit=175.82, trades=63
  - high (commission=20, scenario `42350e074726`, job `b7bdf1d77a01b4ec`): netProfit=151.88, trades=63

## Time splits / quick OOS
- Split 1 (IS): 2024-01-02 → 2024-03-31 (jobs listed above)
- Split 2 (OOS): 2024-04-01 → 2024-06-30 (jobs listed above)

## Notes on intraday flat + boundary enforcement
- Boundary definition: 22:00 UTC (bots enforce `NoTradeMinutesBeforeBoundary=10` and close positions near boundary)
- Any boundary violations observed: not explicitly audited from reports; boundary logic is implemented in each bot and exercised during the runs.

## Evidence pointers (paths only)
- Logs: `tmp/agent/ALPHA_SPRINT_M5_NAS100_SB/last_cmd.log` (most recent command output)
- Artifacts (small): `research/experiments/EXP-20260119-002/artifacts/`

- Per-job raw artifacts (durable):
  - `research/workspaces/research_1/artifacts/jobs/da4d15abfe7a0197/raw/` (A, IS mid)
  - `research/workspaces/research_1/artifacts/jobs/efd41d07956aa14a/raw/` (B, IS mid)
  - `research/workspaces/research_1/artifacts/jobs/9b74ea6a831357c1/raw/` (C, IS mid)
  - `research/workspaces/research_1/artifacts/jobs/b2f63ad70f827808/raw/` (C, IS low)
  - `research/workspaces/research_1/artifacts/jobs/b7bdf1d77a01b4ec/raw/` (C, IS high)
  - `research/workspaces/research_1/artifacts/jobs/e7913beadad6627f/raw/` (C, OOS mid)
  - `research/workspaces/research_1/artifacts/jobs/fd51e2dd47fa4855/raw/` (baseline random, IS mid)
  - `research/workspaces/research_1/artifacts/jobs/713b6abf93a87878/raw/` (baseline naive momentum, IS mid)
  - `research/workspaces/research_1/artifacts/jobs/868cf867e344656a/raw/` (baseline random, OOS mid)
  - `research/workspaces/research_1/artifacts/jobs/c6483b6fd782a1a9/raw/` (baseline naive momentum, OOS mid)

