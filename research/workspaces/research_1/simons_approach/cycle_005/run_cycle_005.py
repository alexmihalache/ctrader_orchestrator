from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path
from typing import Any

import duckdb


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _sql_escape_path(p: Path) -> str:
    return str(p).replace("'", "''")


def _load_cfg() -> dict[str, Any]:
    return json.loads((Path(__file__).resolve().parent / "config.json").read_text(encoding="utf-8"))


def _load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    repo = _repo_root()
    cfg = _load_cfg()

    out_dir = Path(__file__).resolve().parent / "out"
    _ensure_dir(out_dir)
    out_db = out_dir / "cycle_005.duckdb"

    src_db = (repo / str(cfg["analysis"]["input_db_path"])).resolve()
    manifest_path = Path(__file__).resolve().parent / "manifests" / f"tick_jobs_cycle_005__{cfg['symbol']}.json"
    manifest = _load_manifest(manifest_path)

    # Use only OK days (status=ok) and back-compat infer ok if ticks_gz_file exists.
    jobs = [j for j in manifest["jobs"] if isinstance(j, dict)]
    ok_jobs = []
    for j in jobs:
        status = str(j.get("status") or "").strip().lower()
        if status == "ok":
            ok_jobs.append(j)
            continue
        if not status and j.get("ticks_gz_file"):
            ok_jobs.append(j)
    if not ok_jobs:
        raise RuntimeError("No OK jobs in manifest.")

    job_ids = [str(j["job_id"]) for j in ok_jobs]
    day_by_job = {str(j["job_id"]): str(j["day"]) for j in ok_jobs if j.get("day")}

    horizons = [int(x) for x in cfg["analysis"]["horizons_seconds"]]
    max_h = max(horizons)

    qfresh_s = int(cfg["analysis"]["quote_quality"]["qfresh_s"])
    spread_ok_pct = int(cfg["analysis"]["quote_quality"]["spread_ok_percentile"])

    wf = cfg["analysis"]["walk_forward"]
    train_days = int(wf["train_days"])
    test_days = int(wf["test_days"])
    step_days = int(wf["step_days"])
    embargo_s = int(wf["embargo_seconds"])

    null_cfg = cfg["analysis"]["null_models"]
    rng = random.Random(int(null_cfg["seed"]))

    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")
    con.execute(f"ATTACH '{_sql_escape_path(src_db)}' AS src (READ_ONLY);")

    # ------------------------------------------------------------------------------------
    # 0) Build job/day table and walk-forward folds
    # ------------------------------------------------------------------------------------
    con.execute("CREATE OR REPLACE TABLE jobs AS SELECT unnest AS job_id FROM UNNEST(?)", [job_ids])
    con.execute(
        """
        CREATE OR REPLACE TABLE job_days AS
        SELECT
          j.job_id,
          min(t.ts) AS min_ts,
          date(min(t.ts)) AS day
        FROM jobs j
        JOIN src.plugin__tickcapture__ticks t ON t.job_id = j.job_id
        GROUP BY 1
        ORDER BY 2
        """.strip()
    )

    # Create fold windows on ordered days.
    days = [r[0] for r in con.execute("SELECT day FROM job_days ORDER BY day").fetchall()]
    if len(days) < (train_days + test_days):
        raise RuntimeError(f"Need at least {train_days+test_days} days, have {len(days)}")

    folds: list[dict[str, Any]] = []
    start_idx = 0
    fold_id = 0
    while start_idx + train_days + test_days <= len(days):
        train = days[start_idx : start_idx + train_days]
        test = days[start_idx + train_days : start_idx + train_days + test_days]
        folds.append({"fold_id": fold_id, "train_days": train, "test_days": test})
        fold_id += 1
        start_idx += step_days

    con.execute("CREATE OR REPLACE TABLE folds(fold_id INTEGER, split VARCHAR, day DATE)")
    for f in folds:
        fid = int(f["fold_id"])
        for d in f["train_days"]:
            con.execute("INSERT INTO folds VALUES (?, 'train', ?)", [fid, d])
        for d in f["test_days"]:
            con.execute("INSERT INTO folds VALUES (?, 'test', ?)", [fid, d])

    # Map each job_id to fold_id, split via day.
    con.execute(
        """
        CREATE OR REPLACE TABLE fold_jobs AS
        SELECT
          f.fold_id,
          f.split,
          jd.day,
          jd.job_id
        FROM folds f
        JOIN job_days jd USING (day)
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 1) Build 1s bars with forward-fill quotes + staleness, and compute spread percentile per day.
    # ------------------------------------------------------------------------------------
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_1s_raw AS
        SELECT
          t.job_id,
          date(t.ts) AS day,
          date_trunc('second', t.ts) AS ts,
          arg_max(t.bid, t.ts) AS bid,
          arg_max(t.ask, t.ts) AS ask,
          arg_max(t.spread, t.ts) AS spread,
          count(*)::INTEGER AS tick_count
        FROM src.plugin__tickcapture__ticks t
        JOIN jobs j ON j.job_id = t.job_id
        GROUP BY 1,2,3
        """.strip()
    )

    # Full 1s grid per day, then forward-fill.
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_1s AS
        WITH bounds AS (
          SELECT job_id, day, min(ts) AS min_ts, max(ts) AS max_ts
          FROM bars_1s_raw
          GROUP BY 1,2
        ),
        grid AS (
          SELECT b.job_id, b.day, gs AS ts
          FROM bounds b
          CROSS JOIN generate_series(b.min_ts, b.max_ts, INTERVAL 1 SECOND) AS t(gs)
        ),
        joined AS (
          SELECT
            g.job_id, g.day, g.ts,
            r.bid, r.ask, r.spread,
            coalesce(r.tick_count, 0)::INTEGER AS tick_count
          FROM grid g
          LEFT JOIN bars_1s_raw r USING (job_id, day, ts)
        )
        SELECT
          job_id, day, ts,
          arg_max(bid, ts) OVER w AS bid,
          arg_max(ask, ts) OVER w AS ask,
          arg_max(spread, ts) OVER w AS spread,
          (arg_max(bid, ts) OVER w + arg_max(ask, ts) OVER w) / 2.0 AS mid,
          tick_count,
          arg_max(CASE WHEN tick_count > 0 THEN ts ELSE NULL END, ts) OVER w AS last_tick_ts,
          epoch(ts) - epoch(arg_max(CASE WHEN tick_count > 0 THEN ts ELSE NULL END, ts) OVER w) AS staleness_s
        FROM joined
        WINDOW w AS (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        ORDER BY job_id, ts
        """.strip()
    )

    # Add spread_bps and within-day spread_percentile (ntile proxy).
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_q AS
        SELECT
          *,
          CASE WHEN mid > 0 THEN (spread / mid) * 10000.0 ELSE NULL END AS spread_bps,
          ntile(100) OVER (PARTITION BY job_id, day ORDER BY spread) AS spread_pct
        FROM bars_1s
        """.strip()
    )

    # Outcomes for horizons + staleness at exits.
    horizon_cols: list[str] = []
    for h in horizons:
        horizon_cols.extend(
            [
                f"lead(mid, {h}) OVER w AS mid_f_{h}",
                f"lead(bid, {h}) OVER w AS bid_f_{h}",
                f"lead(ask, {h}) OVER w AS ask_f_{h}",
                f"lead(staleness_s, {h}) OVER w AS staleness_f_{h}",
                f"lead(spread_pct, {h}) OVER w AS spread_pct_f_{h}",
            ]
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE bars_outcomes AS
        SELECT
          *,
          {", ".join(horizon_cols)}
        FROM bars_q
        WINDOW w AS (PARTITION BY job_id, day ORDER BY ts)
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 2) Features for opportunity families
    # ------------------------------------------------------------------------------------
    # Returns and realized vol proxies.
    # Decision: DuckDB does not allow nested window functions, so we stage returns first (bars_ret),
    # then compute rolling stats on those returns (bars_feat).
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_ret AS
        SELECT
          *,
          (mid / lag(mid, 1) OVER w) - 1.0 AS ret_1s,
          (mid / lag(mid, 5) OVER w) - 1.0 AS ret_5s,
          (mid / lag(mid, 60) OVER w) - 1.0 AS ret_60s,
        FROM bars_outcomes
        WINDOW w AS (PARTITION BY job_id, day ORDER BY ts)
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE bars_feat AS
        SELECT
          *,
          sqrt(avg(pow(ret_1s, 2)) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW)) * 10000.0 AS rv_60s_bps,
          sqrt(avg(pow(ret_1s, 2)) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 599 PRECEDING AND CURRENT ROW)) * 10000.0 AS rv_600s_bps,
          sum(tick_count) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 9 PRECEDING AND CURRENT ROW) AS ticks_10s,
          sum(tick_count) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS ticks_60s
        FROM bars_ret
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 3) Thresholds per fold (train only)
    # ------------------------------------------------------------------------------------
    # move_5s_cross bucket quantiles on abs move5 bps.
    con.execute(
        """
        CREATE OR REPLACE TABLE thresholds_move AS
        SELECT
          fj.fold_id,
          approx_quantile(abs(b.ret_5s) * 10000.0, 0.50) AS q50,
          approx_quantile(abs(b.ret_5s) * 10000.0, 0.80) AS q80,
          approx_quantile(abs(b.ret_5s) * 10000.0, 0.95) AS q95,
          approx_quantile(abs(b.ret_5s) * 10000.0, 0.99) AS q99
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        WHERE fj.split='train' AND b.staleness_s = 0 AND b.mid IS NOT NULL
        GROUP BY 1
        """.strip()
    )

    # vol_spike threshold on vol_ratio = rv_60s / rv_600s
    con.execute(
        """
        CREATE OR REPLACE TABLE thresholds_vol AS
        SELECT
          fj.fold_id,
          approx_quantile(CASE WHEN b.rv_600s_bps > 0 THEN (b.rv_60s_bps / b.rv_600s_bps) ELSE NULL END, 0.95) AS q95_ratio
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        WHERE fj.split='train' AND b.staleness_s = 0 AND b.mid IS NOT NULL
        GROUP BY 1
        """.strip()
    )

    # microstress thresholds: spread_pct high, ticks_10s low, staleness high.
    con.execute(
        """
        CREATE OR REPLACE TABLE thresholds_micro AS
        SELECT
          fj.fold_id,
          approx_quantile(b.spread_pct, 0.95) AS spread_pct_q95,
          approx_quantile(b.ticks_10s, 0.05) AS ticks10_q05,
          approx_quantile(b.ticks_10s, 0.50) AS ticks10_q50
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        WHERE fj.split='train' AND b.mid IS NOT NULL
        GROUP BY 1
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 4) Opportunities (events) — logged regardless of trading
    # ------------------------------------------------------------------------------------
    # Helper: signed move direction.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_move AS
        WITH b AS (
          SELECT
            fj.fold_id,
            fj.split,
            b.job_id,
            b.day,
            b.ts,
            abs(b.ret_5s) * 10000.0 AS move5_bps,
            CASE WHEN b.ret_5s > 0 THEN 1 WHEN b.ret_5s < 0 THEN -1 ELSE 0 END AS move_sign,
            (b.staleness_s <= ?) AS entry_is_fresh,
            (b.spread_pct <= ?) AS entry_spread_ok,
            lag(abs(b.ret_5s) * 10000.0 >= tm.q80) OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_cond,
            (abs(b.ret_5s) * 10000.0 >= tm.q80) AS cond
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_move tm ON tm.fold_id = fj.fold_id
          WHERE b.mid IS NOT NULL AND b.mid_f_{max_h} IS NOT NULL
        )
        SELECT
          fold_id,
          split,
          job_id,
          day,
          ts,
          'move_5s_cross' AS family,
          CASE
            WHEN move5_bps >= (SELECT q99 FROM thresholds_move WHERE fold_id=b.fold_id) THEN 'extreme'
            WHEN move5_bps >= (SELECT q95 FROM thresholds_move WHERE fold_id=b.fold_id) THEN 'high'
            WHEN move5_bps >= (SELECT q80 FROM thresholds_move WHERE fold_id=b.fold_id) THEN 'medium'
            WHEN move5_bps >= (SELECT q50 FROM thresholds_move WHERE fold_id=b.fold_id) THEN 'small'
            ELSE 'none'
          END AS bucket,
          move_sign,
          entry_is_fresh,
          entry_spread_ok
        FROM b
        WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        """.strip(),
        [qfresh_s, spread_ok_pct],
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_vol AS
        WITH b AS (
          SELECT
            fj.fold_id,
            fj.split,
            b.job_id,
            b.day,
            b.ts,
            CASE WHEN b.rv_600s_bps > 0 THEN (b.rv_60s_bps / b.rv_600s_bps) ELSE NULL END AS vol_ratio,
            (b.staleness_s <= ?) AS entry_is_fresh,
            (b.spread_pct <= ?) AS entry_spread_ok,
            lag(CASE WHEN b.rv_600s_bps > 0 THEN (b.rv_60s_bps / b.rv_600s_bps) >= tv.q95_ratio ELSE NULL END)
              OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_cond,
            (CASE WHEN b.rv_600s_bps > 0 THEN (b.rv_60s_bps / b.rv_600s_bps) >= tv.q95_ratio ELSE FALSE END) AS cond
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_vol tv ON tv.fold_id = fj.fold_id
          WHERE b.mid IS NOT NULL AND b.mid_f_{max_h} IS NOT NULL
        )
        SELECT
          fold_id,
          split,
          job_id,
          day,
          ts,
          'vol_spike' AS family,
          'spike' AS bucket,
          NULL::INTEGER AS move_sign,
          entry_is_fresh,
          entry_spread_ok
        FROM b
        WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        """.strip(),
        [qfresh_s, spread_ok_pct],
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_micro AS
        WITH b AS (
          SELECT
            fj.fold_id,
            fj.split,
            b.job_id,
            b.day,
            b.ts,
            (b.spread_pct >= tm.spread_pct_q95 OR b.ticks_10s <= tm.ticks10_q05 OR b.staleness_s > ?) AS stress,
            lag((b.spread_pct >= tm.spread_pct_q95 OR b.ticks_10s <= tm.ticks10_q05 OR b.staleness_s > ?))
              OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_stress,
            (b.staleness_s <= ?) AS entry_is_fresh,
            (b.spread_pct <= ?) AS entry_spread_ok
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_micro tm ON tm.fold_id = fj.fold_id
          WHERE b.mid IS NOT NULL AND b.mid_f_{max_h} IS NOT NULL
        )
        SELECT
          fold_id,
          split,
          job_id,
          day,
          ts,
          'microstress' AS family,
          CASE
            WHEN stress AND (prev_stress IS NULL OR NOT prev_stress) THEN 'stress_on'
            WHEN (NOT stress) AND prev_stress THEN 'stress_off'
            ELSE NULL
          END AS bucket,
          NULL::INTEGER AS move_sign,
          entry_is_fresh,
          entry_spread_ok
        FROM b
        WHERE (stress AND (prev_stress IS NULL OR NOT prev_stress)) OR ((NOT stress) AND prev_stress)
        """.strip(),
        [qfresh_s, qfresh_s, qfresh_s, spread_ok_pct],
    )

    # Combine all opportunities and add long/short directions for non-directional families.
    con.execute(
        """
        CREATE OR REPLACE TABLE opportunities AS
        SELECT
          fold_id, split, job_id, day, ts, family, bucket,
          CASE
            WHEN family='move_5s_cross' THEN (-1 * move_sign)  -- baseline direction for evaluation (fade)
            ELSE 0
          END AS direction,
          entry_is_fresh,
          entry_spread_ok
        FROM opp_move
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 1 AS direction, entry_is_fresh, entry_spread_ok FROM opp_vol
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, -1 AS direction, entry_is_fresh, entry_spread_ok FROM opp_vol
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 1 AS direction, entry_is_fresh, entry_spread_ok FROM opp_micro
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, -1 AS direction, entry_is_fresh, entry_spread_ok FROM opp_micro
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 5) Control stream (quoted cost floor): random timestamps, ± directions, test split only
    # ------------------------------------------------------------------------------------
    con.execute("SELECT setseed(0.12345);")
    con.execute(
        """
        CREATE OR REPLACE TABLE control_random AS
        WITH base AS (
          SELECT fj.fold_id, fj.day, b.job_id, b.ts
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          WHERE fj.split='test' AND b.staleness_s = 0 AND b.mid IS NOT NULL
          ORDER BY random()
        )
        SELECT fold_id, day, job_id, ts, direction
        FROM (
          SELECT *, 1 AS direction FROM base
          UNION ALL
          SELECT *, -1 AS direction FROM base
        ) z
        QUALIFY row_number() OVER (PARTITION BY fold_id, job_id ORDER BY ts) <= 2000
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 6) Outcomes long-form with quote-quality stratification
    # ------------------------------------------------------------------------------------
    unions: list[str] = []
    for h in horizons:
        unions.append(
            f"""
            SELECT
              o.fold_id,
              o.split,
              o.family,
              o.bucket,
              o.direction,
              o.day,
              {h}::INTEGER AS horizon_s,
              'mid' AS cost_layer,
              CASE
                WHEN o.entry_is_fresh AND (b.staleness_f_{h} <= {qfresh_s}) THEN 'fresh_fresh'
                ELSE 'stale_involved'
              END AS quote_quality,
              CASE
                WHEN o.entry_spread_ok AND (b.spread_pct_f_{h} <= {spread_ok_pct}) THEN 'spread_ok'
                ELSE 'spread_wide'
              END AS spread_quality,
              (o.direction * ((b.mid_f_{h} / b.mid) - 1.0) * 10000.0) AS pnl_bps
            FROM opportunities o
            JOIN bars_feat b USING (job_id, day, ts)
            WHERE b.mid_f_{h} IS NOT NULL
            """.strip()
        )
        unions.append(
            f"""
            SELECT
              o.fold_id,
              o.split,
              o.family,
              o.bucket,
              o.direction,
              o.day,
              {h}::INTEGER AS horizon_s,
              'quoted' AS cost_layer,
              CASE
                WHEN o.entry_is_fresh AND (b.staleness_f_{h} <= {qfresh_s}) THEN 'fresh_fresh'
                ELSE 'stale_involved'
              END AS quote_quality,
              CASE
                WHEN o.entry_spread_ok AND (b.spread_pct_f_{h} <= {spread_ok_pct}) THEN 'spread_ok'
                ELSE 'spread_wide'
              END AS spread_quality,
              CASE
                WHEN o.direction = 1 THEN ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0
                WHEN o.direction = -1 THEN ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0
                ELSE NULL
              END AS pnl_bps
            FROM opportunities o
            JOIN bars_feat b USING (job_id, day, ts)
            WHERE b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL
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
        CREATE OR REPLACE TABLE xev_by_fold AS
        SELECT
          fold_id,
          split,
          family,
          bucket,
          cost_layer,
          quote_quality,
          spread_quality,
          horizon_s,
          count(*)::INTEGER AS n,
          avg(pnl_bps) AS xev_bps,
          approx_quantile(pnl_bps, 0.5) AS median_bps
        FROM opp_outcomes_long
        GROUP BY 1,2,3,4,5,6,7,8
        """.strip()
    )

    con.execute(
        f"""
        COPY (SELECT * FROM xev_by_fold ORDER BY fold_id, split, family, bucket, cost_layer, quote_quality, spread_quality, horizon_s)
        TO '{_sql_escape_path(out_dir / "xev_by_fold.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # Cost floor curve from control_random (quoted).
    floor_unions: list[str] = []
    for h in horizons:
        floor_unions.append(
            f"""
            SELECT
              c.fold_id,
              {h}::INTEGER AS horizon_s,
              count(*)::INTEGER AS n,
              avg(
                CASE
                  WHEN c.direction = 1 THEN ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0
                  WHEN c.direction = -1 THEN ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0
                  ELSE NULL
                END
              ) AS cost_floor_bps
            FROM control_random c
            JOIN bars_feat b USING (job_id, day, ts)
            WHERE b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL
            GROUP BY 1,2
            """.strip()
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE cost_floor_by_fold AS
        {" UNION ALL ".join(floor_unions)}
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE cost_floor_by_horizon AS
        SELECT horizon_s, avg(cost_floor_bps) AS cost_floor_bps, sum(n)::INTEGER AS n
        FROM cost_floor_by_fold
        GROUP BY 1
        ORDER BY 1
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM cost_floor_by_horizon ORDER BY horizon_s)
        TO '{_sql_escape_path(out_dir / "cost_floor_by_horizon.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # Edge budget: best mid edge from train (move_5s_cross only) + cost floor.
    con.execute(
        """
        CREATE OR REPLACE TABLE best_mid_edge_by_horizon AS
        WITH train_mid AS (
          SELECT
            horizon_s,
            max(xev_bps) AS best_mid_edge_bps
          FROM xev_by_fold
          WHERE split='train'
            AND family='move_5s_cross'
            AND cost_layer='mid'
          GROUP BY 1
        )
        SELECT horizon_s, best_mid_edge_bps
        FROM train_mid
        ORDER BY 1
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE edge_budget_by_horizon AS
        SELECT
          c.horizon_s,
          b.best_mid_edge_bps,
          c.cost_floor_bps,
          (b.best_mid_edge_bps + c.cost_floor_bps) AS edge_budget_bps
        FROM cost_floor_by_horizon c
        LEFT JOIN best_mid_edge_by_horizon b USING (horizon_s)
        ORDER BY 1
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM best_mid_edge_by_horizon ORDER BY horizon_s)
        TO '{_sql_escape_path(out_dir / "best_mid_edge_by_horizon.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM edge_budget_by_horizon ORDER BY horizon_s)
        TO '{_sql_escape_path(out_dir / "edge_budget_by_horizon.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 7) Microstructure-consistent nulls (time-shift + jitter) — evaluated on a bounded, pre-selected context set
    # ------------------------------------------------------------------------------------
    # Pre-selected contexts: move_5s_cross medium/high, quoted, fresh_fresh, spread_ok, horizons subset.
    null_horizons = [h for h in [60, 180, 900] if h in horizons]
    contexts = [
        ("move_5s_cross", "medium"),
        ("move_5s_cross", "high"),
    ]

    # Prepare per-second pnl series (quoted, long and short) by idx within each (job_id, day).
    # Index is used for circular shifting and jitter mapping.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE bars_idx AS
        SELECT
          job_id,
          day,
          ts,
          row_number() OVER (PARTITION BY job_id, day ORDER BY ts) - 1 AS idx
        FROM bars_feat
        WHERE mid IS NOT NULL AND mid_f_{max_h} IS NOT NULL
        """.strip()
    )

    # For each horizon, compute per-second quoted pnl for long and short (direction applied later).
    for h in null_horizons:
        con.execute(
            f"""
            CREATE OR REPLACE TABLE pnl_by_idx_{h} AS
            SELECT
              i.job_id,
              i.day,
              i.idx,
              ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0 AS pnl_long_bps,
              ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0 AS pnl_short_bps
            FROM bars_idx i
            JOIN bars_feat b USING (job_id, day, ts)
            WHERE b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL AND b.staleness_s = 0 AND b.staleness_f_{h} = 0
            """.strip()
        )

    # Opportunity indices for test split contexts.
    con.execute(
        """
        CREATE OR REPLACE TABLE opp_test_idx AS
        SELECT
          o.fold_id,
          o.job_id,
          o.day,
          o.ts,
          o.family,
          o.bucket,
          o.direction,
          i.idx
        FROM opportunities o
        JOIN bars_idx i USING (job_id, day, ts)
        WHERE o.split='test'
        """.strip()
    )

    # Time-shift offsets per day per iter per fold.
    time_shift_iters = int(null_cfg["time_shift_iters"])
    jitter_iters = int(null_cfg["jitter_iters"])
    jitter_seconds = [int(x) for x in null_cfg["jitter_seconds"]]

    # Store results as JSON for portability.
    null_results: dict[str, Any] = {"time_shift": [], "jitter": [], "contexts": [], "notes": []}
    null_results["contexts"] = [{"family": f, "bucket": b, "horizons": null_horizons} for (f, b) in contexts]
    null_results["notes"].append("Nulls evaluated on bounded context set: quoted, test split, fresh quotes (staleness==0 enforced in pnl_by_idx).")

    # Observed xEV in these contexts (quoted).
    observed = con.execute(
        """
        SELECT
          fold_id, family, bucket, horizon_s,
          avg(pnl_bps) AS xev_bps,
          count(*)::INTEGER AS n
        FROM opp_outcomes_long
        WHERE split='test' AND cost_layer='quoted' AND quote_quality='fresh_fresh' AND spread_quality='spread_ok'
          AND family IN ('move_5s_cross') AND bucket IN ('medium','high')
          AND horizon_s IN (SELECT * FROM UNNEST(?))
        GROUP BY 1,2,3,4
        """.strip(),
        [null_horizons],
    ).fetchall()
    obs_map = {(int(fid), fam, buc, int(h)): {"xev_bps": float(x), "n": int(n)} for (fid, fam, buc, h, x, n) in observed}

    # Helper: percentile of observed relative to null distribution.
    def _percentile(obs: float, null: list[float]) -> float | None:
        if not null:
            return None
        return float(sum(1 for v in null if v <= obs) / len(null))

    # TIME-SHIFT null (circular shift by idx offset within each day).
    # Implementation: for each fold/day, choose random offset in [0, n_idx).
    for h in null_horizons:
        for fam, buc in contexts:
            for fid in range(len(folds)):
                # Fetch per-opportunity idx and direction for this fold/context.
                opp_rows = con.execute(
                    """
                    SELECT day, idx, direction
                    FROM opp_test_idx
                    WHERE fold_id=? AND family=? AND bucket=?
                    """.strip(),
                    [fid, fam, buc],
                ).fetchall()
                if not opp_rows:
                    continue

                # Build per-day max idx + 1 (n_idx).
                day_n = dict(
                    con.execute(
                        f"SELECT day, max(idx)+1 AS n FROM pnl_by_idx_{h} WHERE job_id IN (SELECT job_id FROM fold_jobs WHERE fold_id=? AND split='test') GROUP BY 1",
                        [fid],
                    ).fetchall()
                )

                null_means: list[float] = []
                for _ in range(time_shift_iters):
                    # Per-day random offset.
                    offsets = {d: rng.randrange(0, int(n)) for (d, n) in day_n.items() if int(n) > 0}
                    # Compute shifted pnl for each opportunity.
                    pnl_sum = 0.0
                    pnl_n = 0
                    for d, idx, direction in opp_rows:
                        n = day_n.get(d)
                        if not n:
                            continue
                        off = offsets.get(d)
                        if off is None:
                            continue
                        shifted = (int(idx) + int(off)) % int(n)
                        row = con.execute(
                            f"SELECT pnl_long_bps, pnl_short_bps FROM pnl_by_idx_{h} WHERE day=? AND idx=? LIMIT 1",
                            [d, shifted],
                        ).fetchone()
                        if not row:
                            continue
                        if int(direction) == 1:
                            pnl = float(row[0])
                        else:
                            pnl = float(row[1])
                        pnl_sum += pnl
                        pnl_n += 1
                    if pnl_n > 0:
                        null_means.append(pnl_sum / pnl_n)

                key = (fid, fam, buc, h)
                obs = obs_map.get(key)
                if not obs:
                    continue
                null_results["time_shift"].append(
                    {
                        "fold_id": fid,
                        "family": fam,
                        "bucket": buc,
                        "horizon_s": h,
                        "observed_xev_bps": obs["xev_bps"],
                        "n": obs["n"],
                        "iters": len(null_means),
                        "pctl": _percentile(obs["xev_bps"], null_means),
                        "null_mean": float(sum(null_means) / len(null_means)) if null_means else None,
                        "null_std": float(math.sqrt(sum((x - (sum(null_means) / len(null_means))) ** 2 for x in null_means) / max(1, len(null_means) - 1)))
                        if len(null_means) > 1
                        else None,
                    }
                )

    # JITTER null (±J seconds) — use nearest second grid by shifting idx by ±J (clipped to day bounds).
    for h in null_horizons:
        for J in jitter_seconds:
            for fam, buc in contexts:
                for fid in range(len(folds)):
                    opp_rows = con.execute(
                        """
                        SELECT day, idx, direction
                        FROM opp_test_idx
                        WHERE fold_id=? AND family=? AND bucket=?
                        """.strip(),
                        [fid, fam, buc],
                    ).fetchall()
                    if not opp_rows:
                        continue

                    day_n = dict(
                        con.execute(
                            f"SELECT day, max(idx)+1 AS n FROM pnl_by_idx_{h} WHERE job_id IN (SELECT job_id FROM fold_jobs WHERE fold_id=? AND split='test') GROUP BY 1",
                            [fid],
                        ).fetchall()
                    )
                    null_means: list[float] = []
                    for _ in range(jitter_iters):
                        pnl_sum = 0.0
                        pnl_n = 0
                        for d, idx, direction in opp_rows:
                            n = day_n.get(d)
                            if not n:
                                continue
                            jitter = rng.randint(-J, J)
                            shifted = int(idx) + int(jitter)
                            if shifted < 0:
                                shifted = 0
                            if shifted >= int(n):
                                shifted = int(n) - 1
                            row = con.execute(
                                f"SELECT pnl_long_bps, pnl_short_bps FROM pnl_by_idx_{h} WHERE day=? AND idx=? LIMIT 1",
                                [d, shifted],
                            ).fetchone()
                            if not row:
                                continue
                            pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                            pnl_sum += pnl
                            pnl_n += 1
                        if pnl_n > 0:
                            null_means.append(pnl_sum / pnl_n)

                    key = (fid, fam, buc, h)
                    obs = obs_map.get(key)
                    if not obs:
                        continue
                    null_results["jitter"].append(
                        {
                            "fold_id": fid,
                            "family": fam,
                            "bucket": buc,
                            "horizon_s": h,
                            "jitter_s": J,
                            "observed_xev_bps": obs["xev_bps"],
                            "n": obs["n"],
                            "iters": len(null_means),
                            "pctl": _percentile(obs["xev_bps"], null_means),
                        }
                    )

    (out_dir / "null_tests_microstructure.json").write_text(
        json.dumps(null_results, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    # ------------------------------------------------------------------------------------
    # 8) Reports (head-to-head skeleton; Option A pending until executed probe runs)
    # ------------------------------------------------------------------------------------
    report = []
    report.append("# cycle_005 — Run report (data + common harness)\n\n")
    report.append("## Data\n")
    report.append(f"- manifest: `{manifest_path}`\n")
    report.append(f"- ok days: {len(ok_jobs)}\n")
    report.append(f"- horizons_s: {horizons}\n")
    report.append(f"- quote quality: qfresh_s={qfresh_s}, spread_ok_pct={spread_ok_pct}\n")
    report.append(f"- walk-forward: train={train_days}, test={test_days}, step={step_days}, embargo_s={embargo_s}\n")
    report.append("\n## Outputs\n")
    report.append("- `out/xev_by_fold.csv`\n")
    report.append("- `out/cost_floor_by_horizon.csv`\n")
    report.append("- `out/best_mid_edge_by_horizon.csv`\n")
    report.append("- `out/edge_budget_by_horizon.csv`\n")
    report.append("- `out/null_tests_microstructure.json`\n")
    report.append("\n## Option A (executed-layer)\n")
    report.append("- Pending: requires execution-probe jobs writing to `trades`.\n")
    report.append("\n## Option B (gating)\n")
    report.append("- Pending: avoided-loss scoring requires baseline vs gating policy evaluation tables (next step).\n")
    (out_dir / "report.md").write_text("".join(report), encoding="utf-8")

    decision = []
    decision.append("# cycle_005 — Decision (template)\n\n")
    decision.append("## Option A (executed-layer)\n- Not evaluated yet (no executed probe trades).\n\n")
    decision.append("## Option B (gating)\n- Not evaluated yet (avoided-loss tables not built yet).\n\n")
    decision.append("## Next steps\n")
    decision.append("- Implement gating avoided-loss scoring (baseline vs stress/quote-quality gates).\n")
    decision.append("- Implement execution probe strategy and run executed-layer tests.\n")
    (out_dir / "decision.md").write_text("".join(decision), encoding="utf-8")

    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())

