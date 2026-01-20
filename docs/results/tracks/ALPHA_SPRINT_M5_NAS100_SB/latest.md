TRK: ALPHA_SPRINT_M5_NAS100_SB
Last updated: 2026-01-19

Last run:
- When: 2026-01-19
- Command(s):
  - `python3 research/methods/build_scorecard.py | tee tmp/agent/ALPHA_SPRINT_M5_NAS100_SB/last_cmd.log`
- Outcome: scorecard regenerated (exit 0)

Artifacts (paths only):
- tmp/agent/ALPHA_SPRINT_M5_NAS100_SB/last_cmd.log
- research/experiments/EXP-20260119-002/{plan.md,sanity.md,results.md,decision.md}

Backtest jobs (job_id → short label):
- da4d15abfe7a0197 → A (REx→Carry) IS mid
- efd41d07956aa14a → B (FB→MR) IS mid
- 9b74ea6a831357c1 → C (ToD drift) IS mid
- b2f63ad70f827808 → C IS low
- b7bdf1d77a01b4ec → C IS high
- e7913beadad6627f → C OOS mid
- fd51e2dd47fa4855 → baseline random IS mid
- 713b6abf93a87878 → baseline naive momentum IS mid
- 868cf867e344656a → baseline random OOS mid
- c6483b6fd782a1a9 → baseline naive momentum OOS mid

Related checkpoint:
- docs/context/tracks/ALPHA_SPRINT_M5_NAS100_SB/checkpoints/ALPHA_SPRINT_M5_NAS100_SB-20260119-001-002.md

