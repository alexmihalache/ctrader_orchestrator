# Journal — runs + optimization iterations (2024)

## How to use this file

For each market, keep a strict cap of **5 iterations**:

- Iteration 0: baseline params
- Iterations 1–4: small sweeps / refinements

Copy/paste the table section per market and fill it in as you run.

---

## Market: NAS100_SB

Scenario:

- `scenario_id`: f9248b6e9027
- `period`: d1
- `starting_balance`: 1000.0

| Iteration | params_id | job_ids (comma-separated) | Best job_id | LookbackBars | SignalThresholdPct | StopAtrMult | TakeProfitAtrMult | UseTrailingStop | TrailAtrMult | RiskPerTradePct | Notes |
|---:|---|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 0 | ca8d235190f1 | 3f3e818b7bd94671 | 3f3e818b7bd94671 | 60 | 0.0 | 2.5 | 5.0 | true | 3.0 | 1.0 | netProfit=-276.16, maxEqDD%=46.17, trades=24 (build_id=262c7f4ed8e7) |
| 1 | 89d69c02c06d | d35c8fe10998ad59 | d35c8fe10998ad59 | 60 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-251.42, maxEqDD%=44.13, trades=12 (build_id=262c7f4ed8e7) |
| 2 | ba3d539919d4 | 4f3f9ab19ea4a1fe | 4f3f9ab19ea4a1fe | 120 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=+323.19, maxEqDD%=26.49, trades=0 (open PnL likely; build_id=262c7f4ed8e7) |
| 3 | d0c4aad2fb85 | c881742c2ac41144 | c881742c2ac41144 | 120 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=+323.19, maxEqDD%=26.49, trades=0 (open PnL likely; build_id=262c7f4ed8e7) |
| 4 | b45cfeffd5e8 | e34ecae6346301ef | e34ecae6346301ef | 60 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=-339.07, maxEqDD%=51.55, trades=10 (build_id=262c7f4ed8e7) |

---

## Market: XAUUSD_SB

Scenario:

- `scenario_id`: 80f6636fdae3
- `period`: d1
- `starting_balance`: 1000.0

| Iteration | params_id | job_ids (comma-separated) | Best job_id | LookbackBars | SignalThresholdPct | StopAtrMult | TakeProfitAtrMult | UseTrailingStop | TrailAtrMult | RiskPerTradePct | Notes |
|---:|---|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 0 | ca8d235190f1 | 10864b807202f882 | 10864b807202f882 | 60 | 0.0 | 2.5 | 5.0 | true | 3.0 | 1.0 | pnl_sum(trades)=+223.30, n_trades=25 |
| 1 | 89d69c02c06d | 4ae4b95566647e35 | 4ae4b95566647e35 | 60 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | pnl_sum(trades)=+157.85, n_trades=12 |
| 2 | ba3d539919d4 | 2163506a83bf32a4 | 2163506a83bf32a4 | 120 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | pnl_sum(trades)=-61.12, n_trades=1 |
| 3 | d0c4aad2fb85 | 46f41656e37e9512 | 46f41656e37e9512 | 120 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | pnl_sum(trades)=-92.09, n_trades=1 |
| 4 | b45cfeffd5e8 | 8c83e60f16c8c8ed | 8c83e60f16c8c8ed | 60 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | pnl_sum(trades)=+132.05, n_trades=10 |

---

## Market: EURUSD_SB

Scenario:

- `scenario_id`: 2cb0e96a549c
- `period`: d1
- `starting_balance`: 1000.0

| Iteration | params_id | job_ids (comma-separated) | Best job_id | LookbackBars | SignalThresholdPct | StopAtrMult | TakeProfitAtrMult | UseTrailingStop | TrailAtrMult | RiskPerTradePct | Notes |
|---:|---|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 0 | ca8d235190f1 | abea137161d930a2 | abea137161d930a2 | 60 | 0.0 | 2.5 | 5.0 | true | 3.0 | 1.0 | netProfit=-24.67, maxEqDD%=8.94, trades=31 (build_id=262c7f4ed8e7) |
| 1 | 89d69c02c06d | 2308a5606afe768d | 2308a5606afe768d | 60 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-1.57, maxEqDD%=8.24, trades=21 (build_id=262c7f4ed8e7) |
| 2 | ba3d539919d4 | 195a327df59ed5c3 | 195a327df59ed5c3 | 120 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-52.85, maxEqDD%=13.22, trades=16 (build_id=262c7f4ed8e7) |
| 3 | d0c4aad2fb85 | b11dd3e3ede3b5aa | b11dd3e3ede3b5aa | 120 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=-33.09, maxEqDD%=10.69, trades=12 (build_id=262c7f4ed8e7) |
| 4 | b45cfeffd5e8 | 3a39c6f39b721155 | 3a39c6f39b721155 | 60 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=+13.95, maxEqDD%=6.64, trades=15 (build_id=262c7f4ed8e7) |

---

## Market: USDCHF_SB

Scenario:

- `scenario_id`: 6b34d067af8b
- `period`: d1
- `starting_balance`: 1000.0

| Iteration | params_id | job_ids (comma-separated) | Best job_id | LookbackBars | SignalThresholdPct | StopAtrMult | TakeProfitAtrMult | UseTrailingStop | TrailAtrMult | RiskPerTradePct | Notes |
|---:|---|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 0 | ca8d235190f1 | 3076b75cffabe252 | 3076b75cffabe252 | 60 | 0.0 | 2.5 | 5.0 | true | 3.0 | 1.0 | netProfit=-20.01, maxEqDD%=7.16, trades=21 (build_id=262c7f4ed8e7) |
| 1 | 89d69c02c06d | 70ddec19f5f94b40 | 70ddec19f5f94b40 | 60 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-7.43, maxEqDD%=6.28, trades=10 (build_id=262c7f4ed8e7) |
| 2 | ba3d539919d4 | a733e33ca9f5c04f | a733e33ca9f5c04f | 120 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-155.96, maxEqDD%=16.70, trades=18 (build_id=262c7f4ed8e7) |
| 3 | d0c4aad2fb85 | 4cc1ca9ea06ea4b2 | 4cc1ca9ea06ea4b2 | 120 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=-150.80, maxEqDD%=16.22, trades=12 (build_id=262c7f4ed8e7) |
| 4 | b45cfeffd5e8 | 23455dd7451c7b3e | 23455dd7451c7b3e | 60 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=-16.80, maxEqDD%=6.57, trades=10 (build_id=262c7f4ed8e7) |

---

## Market: USDJPY_SB

Scenario:

- `scenario_id`: 6a5913c46914
- `period`: d1
- `starting_balance`: 1000.0

| Iteration | params_id | job_ids (comma-separated) | Best job_id | LookbackBars | SignalThresholdPct | StopAtrMult | TakeProfitAtrMult | UseTrailingStop | TrailAtrMult | RiskPerTradePct | Notes |
|---:|---|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 0 | ca8d235190f1 | 947622b80f56f1d1 | 947622b80f56f1d1 | 60 | 0.0 | 2.5 | 5.0 | true | 3.0 | 1.0 | netProfit=+0.28, maxEqDD%=12.44, trades=23 (build_id=262c7f4ed8e7) |
| 1 | 89d69c02c06d | 9d5f928e539e99b1 | 9d5f928e539e99b1 | 60 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=+21.08, maxEqDD%=14.08, trades=11 (build_id=262c7f4ed8e7) |
| 2 | ba3d539919d4 | ca1d1b7f1ebb4e33 | ca1d1b7f1ebb4e33 | 120 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-78.61, maxEqDD%=21.44, trades=5 (build_id=262c7f4ed8e7) |
| 3 | d0c4aad2fb85 | 474469ebfb8d6a73 | 474469ebfb8d6a73 | 120 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=-74.58, maxEqDD%=20.24, trades=4 (build_id=262c7f4ed8e7) |
| 4 | b45cfeffd5e8 | 981e678b5eaefbd1 | 981e678b5eaefbd1 | 60 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=+24.73, maxEqDD%=15.83, trades=10 (build_id=262c7f4ed8e7) |

---

## Market: CRUDE_SB

Scenario:

- `scenario_id`: fee912f45a74
- `period`: d1
- `starting_balance`: 1000.0

| Iteration | params_id | job_ids (comma-separated) | Best job_id | LookbackBars | SignalThresholdPct | StopAtrMult | TakeProfitAtrMult | UseTrailingStop | TrailAtrMult | RiskPerTradePct | Notes |
|---:|---|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 0 | ca8d235190f1 | 2c120d4a81487006 | 2c120d4a81487006 | 60 | 0.0 | 2.5 | 5.0 | true | 3.0 | 1.0 | netProfit=-35.04, maxEqDD%=4.91, trades=31 (build_id=262c7f4ed8e7, symbol=Crude_SB) |
| 1 | 89d69c02c06d | 49bee53652157784 | 49bee53652157784 | 60 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-35.13, maxEqDD%=4.93, trades=26 (build_id=262c7f4ed8e7, symbol=Crude_SB) |
| 2 | ba3d539919d4 | c31d49d8366fe2b1 | c31d49d8366fe2b1 | 120 | 0.0 | 2.5 | 0.0 | false | 3.0 | 1.0 | netProfit=-33.49, maxEqDD%=4.28, trades=18 (build_id=262c7f4ed8e7, symbol=Crude_SB) |
| 3 | d0c4aad2fb85 | 5698f10aff9f0dd9 | 5698f10aff9f0dd9 | 120 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=-30.20, maxEqDD%=3.80, trades=18 (build_id=262c7f4ed8e7, symbol=Crude_SB) |
| 4 | b45cfeffd5e8 | 672f3910c6ab1c79 | 672f3910c6ab1c79 | 60 | 0.2 | 3.0 | 0.0 | false | 3.0 | 1.0 | netProfit=-43.08, maxEqDD%=5.04, trades=26 (build_id=262c7f4ed8e7, symbol=Crude_SB) |


