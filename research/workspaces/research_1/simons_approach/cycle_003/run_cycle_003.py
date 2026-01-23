from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any, Iterable

import duckdb


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _sql_escape_path(p: Path) -> str:
    return str(p).replace("'", "''")


def _mean(xs: list[float]) -> float:
    return float(sum(xs) / len(xs)) if xs else float("nan")


def _fetch_floats(con: duckdb.DuckDBPyConnection, sql: str, params: Iterable[Any] = ()) -> list[float]:
    rows = con.execute(sql, params).fetchall()
    out: list[float] = []
    for (v,) in rows:
        if v is None:
            continue
        out.append(float(v))
    return out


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


def main() -> int:
    repo_root = _repo_root()
    cfg = json.loads((Path(__file__).resolve().parent / "config.json").read_text(encoding="utf-8"))

    out_dir = Path(__file__).resolve().parent / "out"
    _ensure_dir(out_dir)
    out_db = out_dir / "cycle_003.duckdb"

    src_db = (repo_root / str(cfg["input_db_path"])).resolve()
    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")
    con.execute(f"ATTACH '{_sql_escape_path(src_db)}' AS src (READ_ONLY);")

    manifest = json.loads((repo_root / str(cfg["manifest_path"])).read_text(encoding="utf-8"))
    tick_job_ids = [j["job_id"] for j in manifest["jobs"]]
    if not tick_job_ids:
        raise RuntimeError("No job_ids in manifest.")

    horizons = [int(x) for x in cfg["horizons_seconds"]]
    max_h = max(horizons)
    train_days = int(cfg.get("train_days", 5))

    # Order by min tick timestamp for deterministic day ordering.
    job_order = con.execute(
        """
        SELECT job_id, min(ts) AS min_ts
        FROM src.plugin__tickcapture__ticks
        WHERE job_id IN (SELECT * FROM UNNEST(?))
        GROUP BY 1
        ORDER BY 2
        """.strip(),
        [tick_job_ids],
    ).fetchall()
    tick_job_ids = [r[0] for r in job_order]
    train_job_ids = tick_job_ids[: max(1, min(train_days, len(tick_job_ids) - 1))]
    test_job_ids = tick_job_ids[len(train_job_ids) :]
    if not test_job_ids:
        raise RuntimeError("Need at least 2 days for train/test.")

    # Bars (1s grid + forward-fill) + staleness.
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_1s_raw AS
        SELECT
          job_id,
          date(ts) AS day,
          date_trunc('second', ts) AS ts,
          arg_max(bid, ts) AS bid,
          arg_max(ask, ts) AS ask,
          arg_max(spread, ts) AS spread,
          count(*)::INTEGER AS tick_count
        FROM src.plugin__tickcapture__ticks
        WHERE job_id IN (SELECT * FROM UNNEST(?))
        GROUP BY 1,2,3
        """.strip(),
        [tick_job_ids],
    )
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

    # Returns/features.
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_ret AS
        SELECT
          *,
          (mid / lag(mid, 1) OVER w) - 1.0 AS ret_1s,
          (mid / lag(mid, 5) OVER w) - 1.0 AS ret_5s,
          (mid / lag(mid, 30) OVER w) - 1.0 AS ret_30s,
          (mid / lag(mid, 60) OVER w) - 1.0 AS ret_60s
        FROM bars_1s
        WINDOW w AS (PARTITION BY job_id ORDER BY ts)
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_feat AS
        SELECT
          *,
          stddev_samp(ret_1s) OVER (PARTITION BY job_id ORDER BY ts ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) AS vol_5s,
          stddev_samp(ret_1s) OVER (PARTITION BY job_id ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS vol_60s,
          (
            abs(
              sum(
                CASE
                  WHEN ret_1s > 0 THEN 1
                  WHEN ret_1s < 0 THEN -1
                  ELSE 0
                END
              ) OVER (PARTITION BY job_id ORDER BY ts ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
            ) / 30.0
          ) AS persistence_30s
        FROM bars_ret
        """.strip()
    )

    # Train-derived thresholds (pre-registered).
    con.execute(
        """
        CREATE OR REPLACE TABLE thresholds AS
        SELECT
          approx_quantile(abs(ret_5s) * 10000.0, 0.90) AS move5_q90_bps,
          approx_quantile(abs(ret_5s) * 10000.0, 0.95) AS move5_q95_bps,
          approx_quantile(abs(ret_5s) * 10000.0, 0.99) AS move5_q99_bps
        FROM bars_feat
        WHERE job_id IN (SELECT * FROM UNNEST(?)) AND staleness_s = 0 AND mid IS NOT NULL
        """.strip(),
        [train_job_ids],
    )

    # Outcomes at each horizon.
    horizon_cols: list[str] = []
    for h in horizons:
        horizon_cols.extend(
            [
                f"lead(mid, {h}) OVER w AS mid_f_{h}",
                f"lead(bid, {h}) OVER w AS bid_f_{h}",
                f"lead(ask, {h}) OVER w AS ask_f_{h}",
                f"lead(staleness_s, {h}) OVER w AS staleness_f_{h}",
            ]
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE bars_outcomes AS
        SELECT
          *,
          {", ".join(horizon_cols)}
        FROM bars_feat
        WINDOW w AS (PARTITION BY job_id ORDER BY ts)
        """.strip()
    )

    # Create baseline MR opportunities (fade for all buckets) and variant (medium follows, high/extreme fades).
    con.execute(
        f"""
        CREATE OR REPLACE TABLE opportunities AS
        WITH b AS (
          SELECT
            *,
            abs(ret_5s) * 10000.0 AS move5_bps
          FROM bars_outcomes
          WHERE staleness_s = 0 AND mid IS NOT NULL AND mid_f_{max_h} IS NOT NULL
        ),
        base_events AS (
          SELECT
            job_id, day, ts,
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
              lag((move5_bps >= (SELECT move5_q90_bps FROM thresholds))) OVER (PARTITION BY job_id ORDER BY ts) AS prev_cond
            FROM b
          ) x
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        ),
        var_events AS (
          SELECT
            job_id, day, ts,
            'mean_reversion_medium_continuation' AS skeleton,
            bucket,
            CASE
              WHEN bucket = 'medium' AND ret_5s > 0 THEN 1
              WHEN bucket = 'medium' AND ret_5s < 0 THEN -1
              WHEN bucket IN ('high','extreme') AND ret_5s > 0 THEN -1
              WHEN bucket IN ('high','extreme') AND ret_5s < 0 THEN 1
              ELSE 0
            END AS direction
          FROM (
            SELECT
              job_id, day, ts, ret_5s,
              CASE
                WHEN move5_bps >= (SELECT move5_q99_bps FROM thresholds) THEN 'extreme'
                WHEN move5_bps >= (SELECT move5_q95_bps FROM thresholds) THEN 'high'
                WHEN move5_bps >= (SELECT move5_q90_bps FROM thresholds) THEN 'medium'
                ELSE NULL
              END AS bucket,
              (move5_bps >= (SELECT move5_q90_bps FROM thresholds)) AS cond,
              lag((move5_bps >= (SELECT move5_q90_bps FROM thresholds))) OVER (PARTITION BY job_id ORDER BY ts) AS prev_cond
            FROM b
          ) y
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        )
        SELECT
          concat(job_id,'|',skeleton,'|',bucket,'|',cast(ts AS VARCHAR),'|',cast(direction AS VARCHAR)) AS opp_id,
          job_id, day, ts, skeleton, bucket, direction
        FROM base_events
        UNION ALL
        SELECT
          concat(job_id,'|',skeleton,'|',bucket,'|',cast(ts AS VARCHAR),'|',cast(direction AS VARCHAR)) AS opp_id,
          job_id, day, ts, skeleton, bucket, direction
        FROM var_events
        """.strip()
    )

    # Outcomes long-form for both cost layers (mid + quoted).
    unions: list[str] = []
    for h in horizons:
        unions.append(
            f"""
            SELECT
              o.opp_id, o.job_id, o.day, o.ts, o.skeleton, o.bucket, o.direction,
              {h}::INTEGER AS horizon_s,
              'mid' AS cost_layer,
              (o.direction * ((b.mid_f_{h} / b.mid) - 1.0) * 10000.0) AS pnl_bps
            FROM opportunities o
            JOIN bars_outcomes b USING (job_id, ts)
            WHERE b.staleness_s = 0 AND b.staleness_f_{h} = 0 AND b.mid_f_{h} IS NOT NULL
            """.strip()
        )
        unions.append(
            f"""
            SELECT
              o.opp_id, o.job_id, o.day, o.ts, o.skeleton, o.bucket, o.direction,
              {h}::INTEGER AS horizon_s,
              'quoted' AS cost_layer,
              CASE
                WHEN o.direction = 1 THEN ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0
                WHEN o.direction = -1 THEN ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0
                ELSE NULL
              END AS pnl_bps
            FROM opportunities o
            JOIN bars_outcomes b USING (job_id, ts)
            WHERE b.staleness_s = 0 AND b.staleness_f_{h} = 0 AND b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL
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
          CASE WHEN job_id IN (SELECT * FROM UNNEST(?)) THEN 'train' ELSE 'test' END AS split,
          skeleton,
          bucket,
          cost_layer,
          horizon_s,
          count(*)::INTEGER AS n,
          avg(pnl_bps) AS xev_bps
        FROM opp_outcomes_long
        GROUP BY 1,2,3,4,5
        """.strip(),
        [train_job_ids],
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE xev_by_day AS
        SELECT
          day,
          CASE WHEN job_id IN (SELECT * FROM UNNEST(?)) THEN 'train' ELSE 'test' END AS split,
          skeleton,
          bucket,
          cost_layer,
          horizon_s,
          count(*)::INTEGER AS n,
          avg(pnl_bps) AS xev_bps
        FROM opp_outcomes_long
        GROUP BY 1,2,3,4,5,6
        """.strip(),
        [train_job_ids],
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE stability_test AS
        SELECT
          skeleton,
          bucket,
          cost_layer,
          horizon_s,
          count(*)::INTEGER AS n_days,
          avg(xev_bps) AS mean_xev_bps,
          stddev_samp(xev_bps) AS std_xev_bps,
          avg(CASE WHEN xev_bps > 0 THEN 1 ELSE 0 END) AS frac_pos_days,
          avg(n) AS avg_n_per_day
        FROM xev_by_day
        WHERE split='test'
        GROUP BY 1,2,3,4
        """.strip()
    )

    # Delta table: variant - baseline for the MEDIUM bucket.
    con.execute(
        """
        CREATE OR REPLACE TABLE delta_medium AS
        WITH base AS (
          SELECT split, cost_layer, horizon_s, n, xev_bps
          FROM xev_summary
          WHERE skeleton='mean_reversion_trigger' AND bucket='medium'
        ),
        var AS (
          SELECT split, cost_layer, horizon_s, n, xev_bps
          FROM xev_summary
          WHERE skeleton='mean_reversion_medium_continuation' AND bucket='medium'
        )
        SELECT
          b.split,
          b.cost_layer,
          b.horizon_s,
          b.n AS n_base,
          v.n AS n_var,
          b.xev_bps AS xev_base_bps,
          v.xev_bps AS xev_var_bps,
          (v.xev_bps - b.xev_bps) AS delta_bps
        FROM base b
        JOIN var v USING (split, cost_layer, horizon_s)
        ORDER BY split, cost_layer, horizon_s
        """.strip()
    )

    # Null tests for the medium bucket at 60s quoted (baseline vs variant).
    rng = random.Random(int(cfg["null_models"]["seed"]))
    it_perm = int(cfg["null_models"]["permutation_iters"])
    it_block = int(cfg["null_models"]["block_bootstrap_iters"])
    block_size = int(cfg["null_models"]["block_size"])

    def null_for(skeleton: str, bucket: str, horizon_s: int, cost_layer: str) -> dict[str, Any]:
        y = _fetch_floats(
            con,
            """
            SELECT pnl_bps
            FROM opp_outcomes_long
            WHERE job_id IN (SELECT * FROM UNNEST(?))
              AND skeleton=? AND bucket=? AND horizon_s=? AND cost_layer=?
            ORDER BY job_id, ts
            """.strip(),
            [test_job_ids, skeleton, bucket, int(horizon_s), cost_layer],
        )
        obs = _mean(y)
        perm = _permutation_null_means(y, iters=it_perm, rng=rng)
        block = _block_bootstrap_null_means(y, iters=it_block, block_size=block_size, rng=rng)
        return {
            "skeleton": skeleton,
            "bucket": bucket,
            "horizon_s": int(horizon_s),
            "cost_layer": cost_layer,
            "n": len(y),
            "observed_xev_bps": obs,
            "perm_p_two_sided": _two_sided_p_value(obs, perm),
            "block_p_two_sided": _two_sided_p_value(obs, block),
        }

    nulls = [
        null_for("mean_reversion_trigger", "medium", 60, "quoted"),
        null_for("mean_reversion_medium_continuation", "medium", 60, "quoted"),
        null_for("mean_reversion_trigger", "medium", 900, "quoted"),
        null_for("mean_reversion_medium_continuation", "medium", 900, "quoted"),
        null_for("mean_reversion_trigger", "medium", 3600, "quoted"),
        null_for("mean_reversion_medium_continuation", "medium", 3600, "quoted"),
    ]

    (out_dir / "null_tests.json").write_text(json.dumps({"nulls": nulls}, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Exports
    con.execute(
        f"""
        COPY (SELECT * FROM xev_summary ORDER BY split, skeleton, bucket, cost_layer, horizon_s)
        TO '{_sql_escape_path(out_dir / "xev_summary.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM delta_medium)
        TO '{_sql_escape_path(out_dir / "delta_medium.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM stability_test ORDER BY cost_layer, horizon_s, abs(mean_xev_bps) DESC)
        TO '{_sql_escape_path(out_dir / "stability_test.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # Report
    report_lines: list[str] = []
    report_lines.append(f"# {cfg['run_id']} — Medium continuation variant report\n")
    report_lines.append("\n## Hypothesis\n")
    report_lines.append("- Baseline: mean-reversion fade for all move buckets (medium/high/extreme).\n")
    report_lines.append("- Variant: medium follows the move; high/extreme fade.\n")
    report_lines.append("\n## Data\n")
    report_lines.append(f"- job_ids: `{tick_job_ids}`\n")
    report_lines.append(f"- train_job_ids: `{train_job_ids}`\n")
    report_lines.append(f"- test_job_ids: `{test_job_ids}`\n")
    report_lines.append(f"- horizons_s: {horizons}\n")
    report_lines.append("\n## Key outputs\n")
    report_lines.append("- `out/xev_summary.csv`\n")
    report_lines.append("- `out/delta_medium.csv` (variant - baseline for medium bucket)\n")
    report_lines.append("- `out/stability_test.csv`\n")
    report_lines.append("- `out/null_tests.json`\n")
    report_lines.append("\n## Validation checklist\n")
    report_lines.append("1) Null: no conditional edge after costs.\n")
    report_lines.append("2) Opportunities: threshold-crossing events; logged regardless of trade.\n")
    report_lines.append("3) Representation: direction-rule variant (continuation vs fade by bucket).\n")
    report_lines.append("4) Justification: cycle_002 mid-vs-long evidence suggested fade cancels drift in medium bucket.\n")
    report_lines.append("5) Peak/decay: inspect xEV vs horizon in xev_summary/delta_medium.\n")
    report_lines.append("6) vs null: see null_tests.json (perm + block).\n")
    report_lines.append("7) After costs: quoted layer.\n")
    report_lines.append("8) Walk-forward: day-level split.\n")
    report_lines.append("9) Failure: no quoted improvement, no stability, no null rejection.\n")
    report_lines.append("10) Turn-off: reject if unstable or negative quoted xEV.\n")
    (out_dir / "report.md").write_text("".join(report_lines), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

