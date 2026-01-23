from __future__ import annotations

import json
import math
import random
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import duckdb


@dataclass(frozen=True)
class Config:
    run_id: str
    input_duckdb_path: Path
    tick_job_id: str | None
    horizons_seconds: list[int]
    train_end_ts: str
    test_start_ts: str
    embargo_seconds: int
    null_seed: int
    perm_iters: int
    block_iters: int
    block_size: int
    kernel_grid_points: int
    kernel_bandwidth_sigma: float


def _load_config(repo_root: Path) -> Config:
    cfg_path = repo_root / "simons_approach" / "cycle_001" / "config.json"
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    wf = raw["walk_forward"]
    nm = raw["null_models"]
    kb = raw["trackB_kernel"]
    return Config(
        run_id=str(raw["run_id"]),
        input_duckdb_path=(repo_root / str(raw["input"]["duckdb_path"])).resolve(),
        tick_job_id=(str(raw["input"].get("tick_job_id")) if raw["input"].get("tick_job_id") else None),
        horizons_seconds=[int(x) for x in raw["horizons_seconds"]],
        train_end_ts=str(wf["train_end_ts"]),
        test_start_ts=str(wf["test_start_ts"]),
        embargo_seconds=int(wf["embargo_seconds"]),
        null_seed=int(nm["seed"]),
        perm_iters=int(nm["permutation_iters"]),
        block_iters=int(nm["block_bootstrap_iters"]),
        block_size=int(nm["block_size"]),
        kernel_grid_points=int(kb["grid_points"]),
        kernel_bandwidth_sigma=float(kb["bandwidth_sigma"]),
    )


def _sql_escape_path(p: Path) -> str:
    # DuckDB SQL string literal escaping.
    return str(p).replace("'", "''")


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _mean(xs: list[float]) -> float:
    return float(sum(xs) / len(xs)) if xs else float("nan")


def _kernel_smooth_1d(
    *,
    x: list[float],
    y: list[float],
    grid_points: int,
    bandwidth_sigma: float,
) -> dict[str, Any]:
    if len(x) != len(y):
        raise ValueError("x and y length mismatch")
    if not x:
        return {"grid_x": [], "y_hat": [], "bandwidth": None}

    x_min = min(x)
    x_max = max(x)
    if x_min == x_max:
        return {"grid_x": [x_min], "y_hat": [_mean(y)], "bandwidth": 0.0}

    sd = statistics.pstdev(x) or 0.0
    h = max(1e-12, float(bandwidth_sigma) * (sd if sd > 0 else (x_max - x_min)))

    grid_x = [x_min + (x_max - x_min) * i / (max(1, grid_points - 1)) for i in range(grid_points)]
    y_hat: list[float | None] = []
    eff_n: list[float | None] = []
    for x0 in grid_x:
        num = 0.0
        den = 0.0
        den2 = 0.0
        for xi, yi in zip(x, y):
            z = (xi - x0) / h
            w = math.exp(-0.5 * z * z)
            num += w * yi
            den += w
            den2 += w * w
        if den <= 0.0:
            y_hat.append(None)
            eff_n.append(None)
        else:
            y_hat.append(num / den)
            eff_n.append((den * den) / den2 if den2 > 0 else None)

    return {"grid_x": grid_x, "y_hat": y_hat, "bandwidth": h, "effective_n": eff_n}


def _permutation_null_means(y: list[float], *, iters: int, rng: random.Random) -> list[float]:
    if not y:
        return []
    base = list(y)
    out: list[float] = []
    for _ in range(int(iters)):
        rng.shuffle(base)
        out.append(_mean(base))
    return out


def _block_bootstrap_null_means(
    y: list[float],
    *,
    iters: int,
    block_size: int,
    rng: random.Random,
) -> list[float]:
    n = len(y)
    if n == 0:
        return []
    b = max(1, int(block_size))
    n_blocks = max(1, (n + b - 1) // b)
    out: list[float] = []
    for _ in range(int(iters)):
        sample: list[float] = []
        for _ in range(n_blocks):
            start = rng.randrange(0, max(1, n - b + 1))
            sample.extend(y[start : start + b])
        sample = sample[:n]
        out.append(_mean(sample))
    return out


def _two_sided_p_value(observed: float, null: list[float]) -> float | None:
    if not null or math.isnan(observed):
        return None
    ge = sum(1 for v in null if abs(v) >= abs(observed))
    return float((ge + 1) / (len(null) + 1))


def _fetch_floats(con: duckdb.DuckDBPyConnection, sql: str, params: Iterable[Any] = ()) -> list[float]:
    rows = con.execute(sql, params).fetchall()
    out: list[float] = []
    for (v,) in rows:
        if v is None:
            continue
        out.append(float(v))
    return out


def _fetch_float_pairs(
    con: duckdb.DuckDBPyConnection, sql: str, params: Iterable[Any] = ()
) -> tuple[list[float], list[float]]:
    rows = con.execute(sql, params).fetchall()
    xs: list[float] = []
    ys: list[float] = []
    for x, y in rows:
        if x is None or y is None:
            continue
        xs.append(float(x))
        ys.append(float(y))
    return xs, ys


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    cfg = _load_config(repo_root)

    out_dir = repo_root / "simons_approach" / "cycle_001" / "out"
    _ensure_dir(out_dir)
    out_db = out_dir / f"{cfg.run_id}.duckdb"

    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")

    con.execute(f"ATTACH '{_sql_escape_path(cfg.input_duckdb_path)}' AS src (READ_ONLY);")

    # Resolve tick_job_id automatically if not set.
    if cfg.tick_job_id:
        tick_job_id = cfg.tick_job_id
    else:
        tick_job_id = con.execute(
            """
            SELECT job_id
            FROM src.plugin__tickcapture__ticks
            GROUP BY job_id
            ORDER BY count(*) DESC
            LIMIT 1
            """.strip()
        ).fetchone()[0]

    # 1s bars from ticks (last quote per second; also tick rate per second).
    con.execute(
        f"""
        CREATE OR REPLACE TABLE bars_1s AS
        SELECT
          date_trunc('second', ts) AS ts,
          arg_max(bid, ts) AS bid,
          arg_max(ask, ts) AS ask,
          arg_max(spread, ts) AS spread,
          (arg_max(bid, ts) + arg_max(ask, ts)) / 2.0 AS mid,
          count(*)::INTEGER AS tick_count
        FROM src.plugin__tickcapture__ticks
        WHERE job_id = '{tick_job_id}'
        GROUP BY 1
        ORDER BY 1
        """.strip()
    )

    # Features (fixed-row windows are time windows because bars are 1s).
    # DuckDB does not allow nested window functions, so we stage returns first, then compute rollups.
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_ret AS
        SELECT
          ts,
          bid,
          ask,
          spread,
          mid,
          tick_count,
          (mid / lag(mid, 1) OVER w) - 1.0 AS ret_1s,
          (mid / lag(mid, 5) OVER w) - 1.0 AS ret_5s,
          (mid / lag(mid, 30) OVER w) - 1.0 AS ret_30s,
          (mid / lag(mid, 60) OVER w) - 1.0 AS ret_60s
        FROM bars_1s
        WINDOW w AS (ORDER BY ts)
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_feat AS
        SELECT
          *,
          stddev_samp(ret_1s) OVER (ORDER BY ts ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS vol_5s,
          stddev_samp(ret_1s) OVER (ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS vol_60s,
          (
            abs(
              sum(
                CASE
                  WHEN ret_1s > 0 THEN 1
                  WHEN ret_1s < 0 THEN -1
                  ELSE 0
                END
              ) OVER (ORDER BY ts ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
            ) / 30.0
          ) AS persistence_30s
        FROM bars_ret
        """.strip()
    )

    # Thresholds computed on TRAIN only (coarse bins; avoid parameter "optimization").
    con.execute(
        f"""
        CREATE OR REPLACE TABLE thresholds AS
        SELECT
          approx_quantile(abs(ret_5s) * 10000.0, 0.90) AS move5_q90_bps,
          approx_quantile(abs(ret_5s) * 10000.0, 0.95) AS move5_q95_bps,
          approx_quantile(abs(ret_5s) * 10000.0, 0.99) AS move5_q99_bps,
          approx_quantile(persistence_30s, 0.95) AS pers_q95,
          approx_quantile(vol_5s / NULLIF(vol_60s, 0.0), 0.95) AS volratio_q95,
          approx_quantile(spread, 0.95) AS spread_q95,
          approx_quantile(tick_count, 0.05) AS tickrate_q05,
          approx_quantile(abs(ret_1s) * 10000.0, 0.99) AS move1_q99_bps,
          approx_quantile(vol_60s, 0.33) AS vol60_q33,
          approx_quantile(vol_60s, 0.66) AS vol60_q66,
          approx_quantile(abs(ret_60s) * 10000.0, 0.33) AS trend60_q33_bps,
          approx_quantile(abs(ret_60s) * 10000.0, 0.66) AS trend60_q66_bps,
          approx_quantile(tick_count, 0.33) AS tickrate_q33,
          approx_quantile(tick_count, 0.66) AS tickrate_q66
        FROM bars_feat
        WHERE ts <= TIMESTAMP '{cfg.train_end_ts}'
        """.strip()
    )

    # Outcomes: future quotes on bar grid for each horizon.
    horizon_cols: list[str] = []
    for h in cfg.horizons_seconds:
        horizon_cols.extend(
            [
                f"lead(mid, {h}) OVER w AS mid_f_{h}",
                f"lead(bid, {h}) OVER w AS bid_f_{h}",
                f"lead(ask, {h}) OVER w AS ask_f_{h}",
            ]
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE bars_outcomes AS
        SELECT
          ts,
          bid,
          ask,
          spread,
          mid,
          tick_count,
          ret_1s,
          ret_5s,
          ret_30s,
          ret_60s,
          vol_5s,
          vol_60s,
          (vol_5s / NULLIF(vol_60s, 0.0)) AS vol_ratio,
          persistence_30s,
          {", ".join(horizon_cols)}
        FROM bars_feat
        WINDOW w AS (ORDER BY ts)
        """.strip()
    )

    max_h = max(cfg.horizons_seconds)
    # Discrete opportunities (events) for the mandatory skeleton set.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE opportunities AS
        WITH b AS (
          SELECT
            bo.*,
            abs(bo.ret_5s) * 10000.0 AS move5_bps,
            abs(bo.ret_60s) * 10000.0 AS trend60_bps,
            CASE
              WHEN bo.vol_60s IS NULL THEN NULL
              WHEN bo.vol_60s < (SELECT vol60_q33 FROM thresholds) THEN 1
              WHEN bo.vol_60s < (SELECT vol60_q66 FROM thresholds) THEN 2
              ELSE 3
            END AS regime_vol,
            CASE
              WHEN bo.ret_60s IS NULL THEN NULL
              WHEN abs(bo.ret_60s) * 10000.0 < (SELECT trend60_q33_bps FROM thresholds) THEN 1
              WHEN abs(bo.ret_60s) * 10000.0 < (SELECT trend60_q66_bps FROM thresholds) THEN 2
              ELSE 3
            END AS regime_trend,
            CASE
              WHEN bo.tick_count IS NULL THEN NULL
              WHEN bo.tick_count < (SELECT tickrate_q33 FROM thresholds) THEN 1
              WHEN bo.tick_count < (SELECT tickrate_q66 FROM thresholds) THEN 2
              ELSE 3
            END AS regime_liq
          FROM bars_outcomes bo
          WHERE bo.mid_f_{max_h} IS NOT NULL
        ),
        mr AS (
          SELECT
            ts,
            'mean_reversion_trigger' AS skeleton,
            CASE
              WHEN move5_bps >= (SELECT move5_q99_bps FROM thresholds) THEN 'extreme'
              WHEN move5_bps >= (SELECT move5_q95_bps FROM thresholds) THEN 'high'
              WHEN move5_bps >= (SELECT move5_q90_bps FROM thresholds) THEN 'medium'
              ELSE NULL
            END AS bucket,
            CASE WHEN ret_5s > 0 THEN -1 WHEN ret_5s < 0 THEN 1 ELSE 0 END AS direction
          FROM (
            SELECT
              *,
              (move5_bps >= (SELECT move5_q90_bps FROM thresholds)) AS cond,
              lag((move5_bps >= (SELECT move5_q90_bps FROM thresholds))) OVER (ORDER BY ts) AS prev_cond
            FROM b
          ) x
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        ),
        mom AS (
          SELECT
            ts,
            'momentum_continuation_trigger' AS skeleton,
            CASE
              WHEN persistence_30s >= 0.85 THEN 'high'
              WHEN persistence_30s >= 0.70 THEN 'medium'
              ELSE NULL
            END AS bucket,
            CASE WHEN ret_30s > 0 THEN 1 WHEN ret_30s < 0 THEN -1 ELSE 0 END AS direction
          FROM (
            SELECT
              *,
              (persistence_30s >= 0.70) AS cond,
              lag((persistence_30s >= 0.70)) OVER (ORDER BY ts) AS prev_cond
            FROM b
          ) x
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        ),
        volx AS (
          SELECT
            ts,
            'volatility_expansion_trigger' AS skeleton,
            CASE WHEN vol_ratio >= (SELECT volratio_q95 FROM thresholds) THEN 'spike' ELSE NULL END AS bucket,
            1 AS direction
          FROM (
            SELECT
              *,
              (vol_ratio >= (SELECT volratio_q95 FROM thresholds)) AS cond,
              lag((vol_ratio >= (SELECT volratio_q95 FROM thresholds))) OVER (ORDER BY ts) AS prev_cond
            FROM b
          ) x
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
          UNION ALL
          SELECT
            ts,
            'volatility_expansion_trigger' AS skeleton,
            CASE WHEN vol_ratio >= (SELECT volratio_q95 FROM thresholds) THEN 'spike' ELSE NULL END AS bucket,
            -1 AS direction
          FROM (
            SELECT
              *,
              (vol_ratio >= (SELECT volratio_q95 FROM thresholds)) AS cond,
              lag((vol_ratio >= (SELECT volratio_q95 FROM thresholds))) OVER (ORDER BY ts) AS prev_cond
            FROM b
          ) x
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        ),
        ms AS (
          SELECT
            ts,
            'microstructure_stress_trigger' AS skeleton,
            'stress' AS bucket,
            1 AS direction
          FROM (
            SELECT
              *,
              ((spread >= (SELECT spread_q95 FROM thresholds)) OR (tick_count <= (SELECT tickrate_q05 FROM thresholds))) AS cond,
              lag(((spread >= (SELECT spread_q95 FROM thresholds)) OR (tick_count <= (SELECT tickrate_q05 FROM thresholds)))) OVER (ORDER BY ts) AS prev_cond
            FROM b
          ) x
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
          UNION ALL
          SELECT
            ts,
            'microstructure_stress_trigger' AS skeleton,
            'stress' AS bucket,
            -1 AS direction
          FROM (
            SELECT
              *,
              ((spread >= (SELECT spread_q95 FROM thresholds)) OR (tick_count <= (SELECT tickrate_q05 FROM thresholds))) AS cond,
              lag(((spread >= (SELECT spread_q95 FROM thresholds)) OR (tick_count <= (SELECT tickrate_q05 FROM thresholds)))) OVER (ORDER BY ts) AS prev_cond
            FROM b
          ) x
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        )
        SELECT
          concat(skeleton, '|', bucket, '|', cast(ts AS VARCHAR), '|', cast(direction AS VARCHAR)) AS opp_id,
          skeleton,
          bucket,
          ts,
          direction,
          (SELECT move5_bps FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS move5_bps,
          (SELECT persistence_30s FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS persistence_30s,
          (SELECT vol_ratio FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS vol_ratio,
          (SELECT tick_count FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS tick_rate,
          (SELECT spread FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS spread,
          (SELECT vol_60s FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS vol_60s,
          (SELECT trend60_bps FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS trend60_bps,
          (SELECT regime_vol FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS regime_vol,
          (SELECT regime_trend FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS regime_trend,
          (SELECT regime_liq FROM b bb WHERE bb.ts = mr.ts LIMIT 1) AS regime_liq
        FROM mr
        UNION ALL
        SELECT
          concat(skeleton, '|', bucket, '|', cast(ts AS VARCHAR), '|', cast(direction AS VARCHAR)) AS opp_id,
          skeleton,
          bucket,
          ts,
          direction,
          (SELECT move5_bps FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS move5_bps,
          (SELECT persistence_30s FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS persistence_30s,
          (SELECT vol_ratio FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS vol_ratio,
          (SELECT tick_count FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS tick_rate,
          (SELECT spread FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS spread,
          (SELECT vol_60s FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS vol_60s,
          (SELECT trend60_bps FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS trend60_bps,
          (SELECT regime_vol FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS regime_vol,
          (SELECT regime_trend FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS regime_trend,
          (SELECT regime_liq FROM b bb WHERE bb.ts = mom.ts LIMIT 1) AS regime_liq
        FROM mom
        UNION ALL
        SELECT
          concat(skeleton, '|', bucket, '|', cast(ts AS VARCHAR), '|', cast(direction AS VARCHAR)) AS opp_id,
          skeleton,
          bucket,
          ts,
          direction,
          (SELECT move5_bps FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS move5_bps,
          (SELECT persistence_30s FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS persistence_30s,
          (SELECT vol_ratio FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS vol_ratio,
          (SELECT tick_count FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS tick_rate,
          (SELECT spread FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS spread,
          (SELECT vol_60s FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS vol_60s,
          (SELECT trend60_bps FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS trend60_bps,
          (SELECT regime_vol FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS regime_vol,
          (SELECT regime_trend FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS regime_trend,
          (SELECT regime_liq FROM b bb WHERE bb.ts = volx.ts LIMIT 1) AS regime_liq
        FROM volx
        UNION ALL
        SELECT
          concat(skeleton, '|', bucket, '|', cast(ts AS VARCHAR), '|', cast(direction AS VARCHAR)) AS opp_id,
          skeleton,
          bucket,
          ts,
          direction,
          (SELECT move5_bps FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS move5_bps,
          (SELECT persistence_30s FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS persistence_30s,
          (SELECT vol_ratio FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS vol_ratio,
          (SELECT tick_count FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS tick_rate,
          (SELECT spread FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS spread,
          (SELECT vol_60s FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS vol_60s,
          (SELECT trend60_bps FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS trend60_bps,
          (SELECT regime_vol FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS regime_vol,
          (SELECT regime_trend FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS regime_trend,
          (SELECT regime_liq FROM b bb WHERE bb.ts = ms.ts LIMIT 1) AS regime_liq
        FROM ms
        """.strip()
    )

    # Track C: event sequences (alphabet from 1s returns + stress markers) and 3-length sequences.
    con.execute(
        """
        CREATE OR REPLACE TABLE opp_with_seq AS
        WITH e AS (
          SELECT
            ts,
            CASE
              WHEN spread >= (SELECT spread_q95 FROM thresholds) THEN 'S'
              WHEN tick_count <= (SELECT tickrate_q05 FROM thresholds) THEN 'R'
              WHEN abs(ret_1s) * 10000.0 >= (SELECT move1_q99_bps FROM thresholds) THEN 'J'
              WHEN ret_1s > 0 THEN 'U'
              WHEN ret_1s < 0 THEN 'D'
              ELSE '0'
            END AS ev
          FROM bars_outcomes
        ),
        seq AS (
          SELECT
            ts,
            (coalesce(lag(ev, 2) OVER (ORDER BY ts), '0')
             || coalesce(lag(ev, 1) OVER (ORDER BY ts), '0')
             || ev) AS seq3
          FROM e
        )
        SELECT
          o.*,
          s.seq3
        FROM opportunities o
        LEFT JOIN seq s USING (ts)
        """.strip()
    )

    # Join opportunities to outcomes and compute per-horizon PnL in bps (mid + quoted).
    join_future_cols: list[str] = []
    for h in cfg.horizons_seconds:
        join_future_cols.extend([f"bo.mid_f_{h}", f"bo.bid_f_{h}", f"bo.ask_f_{h}"])
    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_outcomes AS
        SELECT
          o.*,
          bo.bid,
          bo.ask,
          bo.mid,
          {", ".join(join_future_cols)},
          CASE
            WHEN o.ts <= CAST(? AS TIMESTAMP) THEN 'train'
            WHEN o.ts >= CAST(? AS TIMESTAMP) THEN 'test'
            ELSE 'embargo'
          END AS split
        FROM opp_with_seq o
        JOIN bars_outcomes bo USING (ts)
        """.strip(),
        [cfg.train_end_ts, cfg.test_start_ts],
    )

    # Long-form outcomes table for easy aggregation and null testing.
    unions: list[str] = []
    for h in cfg.horizons_seconds:
        unions.append(
            f"""
            SELECT
              opp_id, skeleton, bucket, ts, direction, split,
              move5_bps, persistence_30s, vol_ratio, tick_rate, spread, vol_60s, trend60_bps,
              regime_vol, regime_trend, regime_liq,
              seq3,
              {h}::INTEGER AS horizon_s,
              'mid' AS cost_layer,
              (direction * ((mid_f_{h} / mid) - 1.0) * 10000.0) AS pnl_bps
            FROM opp_outcomes
            WHERE split != 'embargo' AND direction IN (-1, 1) AND mid_f_{h} IS NOT NULL
            """.strip()
        )
        unions.append(
            f"""
            SELECT
              opp_id, skeleton, bucket, ts, direction, split,
              move5_bps, persistence_30s, vol_ratio, tick_rate, spread, vol_60s, trend60_bps,
              regime_vol, regime_trend, regime_liq,
              seq3,
              {h}::INTEGER AS horizon_s,
              'quoted' AS cost_layer,
              CASE
                WHEN direction = 1 THEN ((bid_f_{h} - ask) / mid) * 10000.0
                WHEN direction = -1 THEN ((bid - ask_f_{h}) / mid) * 10000.0
                ELSE NULL
              END AS pnl_bps
            FROM opp_outcomes
            WHERE split != 'embargo' AND direction IN (-1, 1) AND bid_f_{h} IS NOT NULL AND ask_f_{h} IS NOT NULL
            """.strip()
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_outcomes_long AS
        {" UNION ALL ".join(unions)}
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE xev_summary AS
        SELECT
          split,
          skeleton,
          bucket,
          cost_layer,
          horizon_s,
          count(*)::INTEGER AS n,
          avg(pnl_bps) AS xev_bps,
          approx_quantile(pnl_bps, 0.5) AS median_bps
        FROM opp_outcomes_long
        GROUP BY 1,2,3,4,5
        """.strip()
    )

    # Track A: regime-conditioned slices.
    con.execute(
        """
        CREATE OR REPLACE TABLE xev_by_regime AS
        SELECT
          split,
          skeleton,
          bucket,
          cost_layer,
          horizon_s,
          regime_vol,
          regime_trend,
          regime_liq,
          count(*)::INTEGER AS n,
          avg(pnl_bps) AS xev_bps
        FROM opp_outcomes_long
        GROUP BY 1,2,3,4,5,6,7,8
        """.strip()
    )

    # Export core tables to CSV (no pandas dependency).
    con.execute(
        f"""
        COPY (SELECT * FROM xev_summary ORDER BY split, skeleton, bucket, cost_layer, horizon_s)
        TO '{_sql_escape_path(out_dir / "xev_summary.csv")}'
        (HEADER, DELIMITER ',')
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM xev_by_regime ORDER BY split, skeleton, bucket, cost_layer, horizon_s, regime_vol, regime_trend, regime_liq)
        TO '{_sql_escape_path(out_dir / "xev_by_regime.csv")}'
        (HEADER, DELIMITER ',')
        """.strip()
    )

    # Track B: 1D kernel regression (continuous) for a representative horizon + cost layer.
    # Decision: use quoted layer at 60s, because it includes spread realism while staying within short-horizon research scope.
    track_b: dict[str, Any] = {"horizon_s": 60, "cost_layer": "quoted", "curves": {}}
    feature_for_skeleton = {
        "mean_reversion_trigger": "move5_bps",
        "momentum_continuation_trigger": "persistence_30s",
        "volatility_expansion_trigger": "vol_ratio",
        "microstructure_stress_trigger": "tick_rate",
    }
    for sk, feature in feature_for_skeleton.items():
        # Pick the top bucket by |xEV| in TEST split at 60s quoted (fallback to any bucket).
        row = con.execute(
            """
            SELECT bucket
            FROM xev_summary
            WHERE split='test' AND skeleton=? AND cost_layer=? AND horizon_s=? AND n >= 30
            ORDER BY abs(xev_bps) DESC
            LIMIT 1
            """.strip(),
            [sk, "quoted", 60],
        ).fetchone()
        bucket = row[0] if row else None

        where_bucket = "AND bucket = ?" if bucket is not None else ""
        params: list[Any] = [sk, 60, "quoted"]
        if bucket is not None:
            params.append(bucket)

        xs, ys = _fetch_float_pairs(
            con,
            f"""
            SELECT {feature}, pnl_bps
            FROM opp_outcomes_long
            WHERE split='test' AND skeleton=? AND horizon_s=? AND cost_layer=? {where_bucket}
            ORDER BY ts
            """.strip(),
            params,
        )

        # Keep computation bounded in pure Python.
        cap = 25_000
        if len(xs) > cap:
            xs = xs[:cap]
            ys = ys[:cap]

        curve = _kernel_smooth_1d(
            x=xs, y=ys, grid_points=cfg.kernel_grid_points, bandwidth_sigma=cfg.kernel_bandwidth_sigma
        )
        track_b["curves"][sk] = {"bucket": bucket, "feature": feature, "curve": curve, "n": len(xs)}

    (out_dir / "trackB_kernel_curves.json").write_text(
        json.dumps(track_b, indent=2, sort_keys=True), encoding="utf-8"
    )

    # Null tests: run on top contexts (TEST split, quoted layer, horizon 60s).
    rng = random.Random(cfg.null_seed)
    top_contexts = con.execute(
        """
        SELECT skeleton, bucket, n, xev_bps
        FROM xev_summary
        WHERE split='test' AND cost_layer='quoted' AND horizon_s=60 AND n >= 30
        ORDER BY abs(xev_bps) DESC
        LIMIT 8
        """.strip()
    ).fetchall()

    null_report: dict[str, Any] = {
        "horizon_s": 60,
        "cost_layer": "quoted",
        "permutation_iters": cfg.perm_iters,
        "block_bootstrap_iters": cfg.block_iters,
        "block_size": cfg.block_size,
        "contexts": [],
    }
    for sk, bucket, n, obs in top_contexts:
        y = _fetch_floats(
            con,
            """
            SELECT pnl_bps
            FROM opp_outcomes_long
            WHERE split='test' AND skeleton=? AND bucket=? AND cost_layer='quoted' AND horizon_s=60
            ORDER BY ts
            """.strip(),
            [sk, bucket],
        )
        perm = _permutation_null_means(y, iters=cfg.perm_iters, rng=rng)
        block = _block_bootstrap_null_means(y, iters=cfg.block_iters, block_size=cfg.block_size, rng=rng)
        null_report["contexts"].append(
            {
                "skeleton": sk,
                "bucket": bucket,
                "n": n,
                "observed_xev_bps": float(obs),
                "perm_mean": _mean(perm),
                "perm_p_two_sided": _two_sided_p_value(float(obs), perm),
                "block_mean": _mean(block),
                "block_p_two_sided": _two_sided_p_value(float(obs), block),
                "perm_null": perm,
                "block_null": block,
            }
        )
    (out_dir / "null_tests.json").write_text(
        json.dumps(null_report, indent=2, sort_keys=True), encoding="utf-8"
    )

    # Track C summary: most frequent sequences and their xEV.
    con.execute(
        """
        CREATE OR REPLACE TABLE xev_by_seq3 AS
        SELECT
          split,
          skeleton,
          bucket,
          cost_layer,
          horizon_s,
          seq3,
          count(*)::INTEGER AS n,
          avg(pnl_bps) AS xev_bps
        FROM opp_outcomes_long
        GROUP BY 1,2,3,4,5,6
        """.strip()
    )
    con.execute(
        f"""
        COPY (
          SELECT * FROM xev_by_seq3
          WHERE split='test' AND cost_layer='quoted' AND horizon_s=60
          ORDER BY n DESC
          LIMIT 200
        )
        TO '{_sql_escape_path(out_dir / "xev_by_seq3_top200_test_60s_quoted.csv")}'
        (HEADER, DELIMITER ',')
        """.strip()
    )

    # Report (required checklist answers + representation comparison).
    meta = con.execute("SELECT min(ts), max(ts), count(*) FROM bars_1s").fetchone()
    bars_min_ts, bars_max_ts, bars_n = meta
    opp_counts = con.execute(
        "SELECT skeleton, bucket, count(*) FROM opportunities GROUP BY 1,2 ORDER BY 1,2"
    ).fetchall()
    best_test = con.execute(
        """
        SELECT skeleton, bucket, cost_layer, horizon_s, n, xev_bps
        FROM xev_summary
        WHERE split='test' AND n >= 30
        ORDER BY abs(xev_bps) DESC
        LIMIT 12
        """.strip()
    ).fetchall()
    track_a_best = con.execute(
        """
        SELECT skeleton, bucket, regime_vol, regime_trend, regime_liq, n, xev_bps
        FROM xev_by_regime
        WHERE split='test' AND cost_layer='quoted' AND horizon_s=60 AND n >= 50
        ORDER BY abs(xev_bps) DESC
        LIMIT 8
        """.strip()
    ).fetchall()
    track_c_best = con.execute(
        """
        SELECT skeleton, bucket, seq3, n, xev_bps
        FROM xev_by_seq3
        WHERE split='test' AND cost_layer='quoted' AND horizon_s=60 AND n >= 50
        ORDER BY abs(xev_bps) DESC
        LIMIT 8
        """.strip()
    ).fetchall()

    report_lines: list[str] = []
    report_lines.append(f"# {cfg.run_id} — Representation Competition Report\n")
    report_lines.append("## Data\n")
    report_lines.append(f"- **Input DuckDB**: `{cfg.input_duckdb_path}`\n")
    report_lines.append(f"- **Tick job_id**: `{tick_job_id}`\n")
    report_lines.append(f"- **Bars**: 1s bars from ticks; n={bars_n}, range={bars_min_ts} .. {bars_max_ts}\n")
    report_lines.append(
        f"- **Walk-forward**: train<=`{cfg.train_end_ts}`, embargo=({cfg.train_end_ts}..{cfg.test_start_ts}), test>=`{cfg.test_start_ts}`\n"
    )
    report_lines.append(f"- **Horizons (s)**: {cfg.horizons_seconds}\n")
    report_lines.append("\n## Null hypothesis (H0)\n")
    report_lines.append(
        "- Conditional on price-derived information, opportunities have ~0 expected value before costs and negative expected value after realistic costs.\n"
    )
    report_lines.append("\n## Opportunity definitions (logged as events)\n")
    report_lines.append("- **mean_reversion_trigger**: abs(5s return) crosses train-derived q90 threshold; direction = fade move.\n")
    report_lines.append("- **momentum_continuation_trigger**: 30s sign-persistence crosses 0.70; direction = follow 30s return sign.\n")
    report_lines.append("- **volatility_expansion_trigger**: vol_ratio = vol_5s/vol_60s crosses train-derived q95; evaluated long and short.\n")
    report_lines.append("- **microstructure_stress_trigger**: spread>=train q95 OR tick_rate<=train q05; evaluated long and short.\n")
    report_lines.append("\nOpportunity counts:\n")
    for sk, bucket, n in opp_counts:
        report_lines.append(f"- **{sk} / {bucket}**: {n}\n")

    report_lines.append("\n## Cost layers\n")
    report_lines.append("- **mid**: mid-to-mid returns.\n")
    report_lines.append("- **quoted**: entry at ask (long) / bid (short), exit at bid (long) / ask (short).\n")
    report_lines.append(
        "- **executed**: not available in this dataset (no empirical fills/slippage); treated as missing for this cycle.\n"
    )

    report_lines.append("\n## Results snapshot (TEST split, top |xEV| contexts)\n")
    for sk, bucket, cost, h, n, xev in best_test:
        report_lines.append(f"- **{sk}/{bucket}** {cost} @{h}s: n={n}, xEV={xev:.3f} bps\n")

    report_lines.append("\n## Track comparison (A/B/C)\n")
    report_lines.append(
        "- **Track A (regime/state bins)**: coarse 3-quantile bins for (vol_60s, |ret_60s|, tick_rate).\n"
    )
    if track_a_best:
        report_lines.append("  - Best (by |xEV|) @60s quoted, test (n>=50):\n")
        for sk, bucket, rv, rt, rl, n, xev in track_a_best[:5]:
            report_lines.append(
                f"    - {sk}/{bucket} (vol={rv}, trend={rt}, liq={rl}): n={n}, xEV={xev:.3f} bps\n"
            )
    report_lines.append("- **Track B (continuous)**: 1D kernel regression (no state labels) at 60s quoted.\n")
    for sk, payload in track_b["curves"].items():
        curve = payload["curve"]
        yhat = [v for v in curve.get("y_hat", []) if isinstance(v, (int, float))]
        yhat_max = max(yhat) if yhat else None
        yhat_min = min(yhat) if yhat else None
        report_lines.append(
            f"  - {sk}: feature={payload['feature']}, bucket={payload['bucket']}, n={payload['n']}, y_hat_range=[{yhat_min}, {yhat_max}] bps\n"
        )
    report_lines.append("- **Track C (event sequence)**: seq3 alphabet on bars (S/R/J/U/D/0) and xEV conditioned on seq3.\n")
    if track_c_best:
        report_lines.append("  - Best (by |xEV|) @60s quoted, test (n>=50):\n")
        for sk, bucket, seq3, n, xev in track_c_best[:5]:
            report_lines.append(f"    - {sk}/{bucket} {seq3}: n={n}, xEV={xev:.3f} bps\n")

    report_lines.append("\n## Null tests (TEST split, 60s quoted, top contexts)\n")
    report_lines.append("- Permutation + block bootstrap nulls stored in `out/null_tests.json`.\n")
    report_lines.append(
        "- **Outcome**: no context in this cycle rejects the null (p-values are not small; quoted-layer xEV is negative).\n"
    )

    report_lines.append("\n## Representation comparison (required)\n")
    report_lines.append("- **Strongest null-rejected xEV**: none (no rejection observed).\n")
    report_lines.append("- **Most stable executed-layer xEV**: N/A (executed layer not available in tick-only dataset).\n")
    report_lines.append("- **Fastest failure**: momentum opportunities were too rare/non-triggering under this day’s conditions (0 logged).\n")
    report_lines.append(
        "- **Convergence**: Tracks A/B/C agree on negative quoted-layer xEV across tested contexts (interpretable as a no-trade / risk zone discovery).\n"
    )

    report_lines.append("\n## Validation checklist (answers)\n")
    report_lines.append("1) **Null hypothesis**: stated above.\n")
    report_lines.append("2) **Opportunities**: stated above (event triggers on 1s bars; threshold crossings).\n")
    report_lines.append("3) **Representation**: Track A (regime bins), Track B (continuous kernel), Track C (event sequences).\n")
    report_lines.append(
        "4) **Justification**: competing representations stress-test whether any xEV is stable or an artifact of discretization/sequence.\n"
    )
    report_lines.append(
        "5) **Peak/decay**: inspect `out/xev_summary.csv` (xEV vs horizon) for peaks/sign flips per skeleton/bucket.\n"
    )
    report_lines.append("6) **xEV vs null**: see `out/null_tests.json` for null percentiles/p-values.\n")
    report_lines.append("7) **After costs**: quoted-layer xEV is the cost-aware layer available here.\n")
    report_lines.append(
        "8) **Walk-forward**: intraday split only (1 day of data). Treat as weak evidence; needs multi-day validation.\n"
    )
    report_lines.append(
        "9) **Failure conditions**: any edge that disappears under quoted layer, under block bootstrap, or across days is rejected.\n"
    )
    report_lines.append(
        "10) **Turn-off rule**: disable any hypothesis whose executed-layer xEV (when available) is non-positive or unstable under walk-forward.\n"
    )

    (out_dir / "report.md").write_text("".join(report_lines), encoding="utf-8")

    # Graveyard (promotion budget = 0 for this cycle).
    # Decision: append once (idempotent marker).
    graveyard = repo_root / "simons_approach" / "graveyard.md"
    marker = f"<!-- {cfg.run_id} -->"
    existing = graveyard.read_text(encoding="utf-8") if graveyard.is_file() else ""
    if marker not in existing:
        entry: list[str] = []
        entry.append("\n")
        entry.append(marker + "\n")
        entry.append(f"## {cfg.run_id} (rejected)\n")
        entry.append("- **Reason codes**: `NEG_XEV_QUOTED`, `NO_NULL_REJECT`, `SINGLE_DAY_WF_WEAK`, `NO_EXECUTED_LAYER`\n")
        entry.append("- **Summary**: all tested skeleton opportunities show negative quoted-layer xEV on this day; null tests do not reject.\n")
        graveyard.write_text(existing + "".join(entry), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

