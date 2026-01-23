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
    out_db = out_dir / "cycle_004.duckdb"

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
    short_only_max_h = int(cfg.get("short_only_max_horizon_s", 900))

    # Order jobs chronologically by min tick timestamp.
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
        raise RuntimeError("Need at least 2 days.")

    # 1s bars (forward-filled) and staleness.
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

    # Returns (need ret_5s and ret_60s for trend regime).
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_ret AS
        SELECT
          *,
          (mid / lag(mid, 1) OVER w) - 1.0 AS ret_1s,
          (mid / lag(mid, 5) OVER w) - 1.0 AS ret_5s,
          (mid / lag(mid, 60) OVER w) - 1.0 AS ret_60s
        FROM bars_1s
        WINDOW w AS (PARTITION BY job_id ORDER BY ts)
        """.strip()
    )

    # Train thresholds for bucket + trend regime boundaries (abs ret_60s quantiles).
    con.execute(
        """
        CREATE OR REPLACE TABLE thresholds AS
        SELECT
          approx_quantile(abs(ret_5s) * 10000.0, 0.90) AS move5_q90_bps,
          approx_quantile(abs(ret_5s) * 10000.0, 0.95) AS move5_q95_bps,
          approx_quantile(abs(ret_5s) * 10000.0, 0.99) AS move5_q99_bps,
          approx_quantile(abs(ret_60s) * 10000.0, 0.33) AS trend60_q33_bps,
          approx_quantile(abs(ret_60s) * 10000.0, 0.66) AS trend60_q66_bps
        FROM bars_ret
        WHERE job_id IN (SELECT * FROM UNNEST(?)) AND staleness_s = 0 AND mid IS NOT NULL
        """.strip(),
        [train_job_ids],
    )

    # Outcomes for horizons.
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
        FROM bars_ret
        WINDOW w AS (PARTITION BY job_id ORDER BY ts)
        """.strip()
    )

    # Opportunity timestamps: abs(ret_5s) crosses q90, bucketed by train quantiles.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_events AS
        WITH b AS (
          SELECT
            *,
            abs(ret_5s) * 10000.0 AS move5_bps,
            abs(ret_60s) * 10000.0 AS trend60_bps,
            CASE
              WHEN abs(ret_60s) * 10000.0 < (SELECT trend60_q33_bps FROM thresholds) THEN 1
              WHEN abs(ret_60s) * 10000.0 < (SELECT trend60_q66_bps FROM thresholds) THEN 2
              ELSE 3
            END AS trend_regime,
            CASE WHEN ret_5s > 0 THEN 1 WHEN ret_5s < 0 THEN -1 ELSE 0 END AS move_sign
          FROM bars_outcomes
          WHERE staleness_s = 0 AND mid IS NOT NULL AND mid_f_{max_h} IS NOT NULL
        ),
        e AS (
          SELECT
            *,
            (move5_bps >= (SELECT move5_q90_bps FROM thresholds)) AS cond,
            lag((move5_bps >= (SELECT move5_q90_bps FROM thresholds))) OVER (PARTITION BY job_id ORDER BY ts) AS prev_cond
          FROM b
        )
        SELECT
          job_id,
          day,
          ts,
          CASE
            WHEN move5_bps >= (SELECT move5_q99_bps FROM thresholds) THEN 'extreme'
            WHEN move5_bps >= (SELECT move5_q95_bps FROM thresholds) THEN 'high'
            WHEN move5_bps >= (SELECT move5_q90_bps FROM thresholds) THEN 'medium'
            ELSE NULL
          END AS bucket,
          move_sign,
          trend_regime
        FROM e
        WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        """.strip()
    )

    # Control: random timestamps on test days, with ±1 directions (direction-symmetric).
    con.execute("SELECT setseed(0.223344);")
    con.execute(
        """
        CREATE OR REPLACE TABLE opp_control AS
        WITH base AS (
          SELECT job_id, day, ts
          FROM bars_outcomes
          WHERE job_id IN (SELECT * FROM UNNEST(?)) AND staleness_s = 0 AND mid IS NOT NULL
          ORDER BY random()
        )
        SELECT
          job_id, day, ts,
          'na' AS bucket,
          direction,
          NULL::INTEGER AS trend_regime
        FROM (
          SELECT *, 1 AS direction FROM base
          UNION ALL
          SELECT *, -1 AS direction FROM base
        ) z
        QUALIFY row_number() OVER (PARTITION BY job_id ORDER BY ts) <= 2000
        """.strip(),
        [test_job_ids],
    )

    # Build policy outcomes long-form.
    # Policies:
    # - baseline_fade: direction = -move_sign
    # - medium_follow_all: medium follows, high/extreme fade
    # - medium_follow_short_only: medium follows for h<=short_only_max_h, else no-trade (direction=0)
    # - medium_follow_if_trend_high: medium follows only if trend_regime==3 else fade; high/extreme fade
    policies = [
        "baseline_fade",
        "medium_follow_all",
        "medium_follow_short_only",
        "medium_follow_if_trend_high",
    ]

    unions: list[str] = []
    for h in horizons:
        # baseline direction expression
        d_base = "(-1 * move_sign)"
        d_follow_all = f"CASE WHEN bucket='medium' THEN move_sign ELSE (-1 * move_sign) END"
        d_short_only = (
            f"CASE WHEN bucket='medium' AND {h} > {short_only_max_h} THEN 0 "
            f"WHEN bucket='medium' THEN move_sign ELSE (-1 * move_sign) END"
        )
        d_cond = (
            "CASE WHEN bucket='medium' AND trend_regime=3 THEN move_sign "
            "WHEN bucket='medium' THEN (-1 * move_sign) "
            "ELSE (-1 * move_sign) END"
        )

        for policy, d_expr in [
            ("baseline_fade", d_base),
            ("medium_follow_all", d_follow_all),
            ("medium_follow_short_only", d_short_only),
            ("medium_follow_if_trend_high", d_cond),
        ]:
            unions.append(
                f"""
                SELECT
                  CASE WHEN e.job_id IN (SELECT * FROM UNNEST(?)) THEN 'train' ELSE 'test' END AS split,
                  '{policy}' AS policy,
                  e.bucket,
                  e.day,
                  {h}::INTEGER AS horizon_s,
                  'mid' AS cost_layer,
                  count(*)::INTEGER AS n,
                  avg( ({d_expr}) * ((b.mid_f_{h} / b.mid) - 1.0) * 10000.0 ) AS xev_bps
                FROM opp_events e
                JOIN bars_outcomes b USING (job_id, ts)
                WHERE b.staleness_s = 0 AND b.staleness_f_{h} = 0 AND b.mid_f_{h} IS NOT NULL
                GROUP BY 1,2,3,4,5,6
                """.strip()
            )
            unions.append(
                f"""
                SELECT
                  CASE WHEN e.job_id IN (SELECT * FROM UNNEST(?)) THEN 'train' ELSE 'test' END AS split,
                  '{policy}' AS policy,
                  e.bucket,
                  e.day,
                  {h}::INTEGER AS horizon_s,
                  'quoted' AS cost_layer,
                  count(*)::INTEGER AS n,
                  avg(
                    CASE
                      WHEN ({d_expr}) = 1 THEN ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0
                      WHEN ({d_expr}) = -1 THEN ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0
                      WHEN ({d_expr}) = 0 THEN 0.0
                      ELSE NULL
                    END
                  ) AS xev_bps
                FROM opp_events e
                JOIN bars_outcomes b USING (job_id, ts)
                WHERE b.staleness_s = 0 AND b.staleness_f_{h} = 0 AND b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL
                GROUP BY 1,2,3,4,5,6
                """.strip()
            )

        # Control xEV (quoted only; direction is symmetric; used for delta-vs-control).
        unions.append(
            f"""
            SELECT
              'test' AS split,
              'control_random' AS policy,
              'na' AS bucket,
              c.day,
              {h}::INTEGER AS horizon_s,
              'quoted' AS cost_layer,
              count(*)::INTEGER AS n,
              avg(
                CASE
                  WHEN c.direction = 1 THEN ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0
                  WHEN c.direction = -1 THEN ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0
                  ELSE NULL
                END
              ) AS xev_bps
            FROM opp_control c
            JOIN bars_outcomes b USING (job_id, ts)
            WHERE b.staleness_s = 0 AND b.staleness_f_{h} = 0 AND b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL
            GROUP BY 1,2,3,4,5,6
            """.strip()
        )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE xev_by_day AS
        {" UNION ALL ".join(unions)}
        """.strip(),
        [train_job_ids] * (len(policies) * len(horizons) * 2),  # bind list reused in each policy query
    )

    # Aggregate per split/policy/bucket/horizon/cost
    con.execute(
        """
        CREATE OR REPLACE TABLE xev_policy_summary AS
        SELECT
          split,
          policy,
          bucket,
          cost_layer,
          horizon_s,
          sum(n)::INTEGER AS n,
          avg(xev_bps) AS xev_bps
        FROM xev_by_day
        GROUP BY 1,2,3,4,5
        """.strip()
    )

    # Stability across test days (policy-level).
    con.execute(
        """
        CREATE OR REPLACE TABLE stability_policy_test AS
        SELECT
          policy,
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

    # Delta vs baseline for test (per horizon/cost/bucket).
    con.execute(
        """
        CREATE OR REPLACE TABLE delta_policy_vs_baseline AS
        WITH b AS (
          SELECT bucket, cost_layer, horizon_s, xev_bps AS xev_base
          FROM xev_policy_summary
          WHERE split='test' AND policy='baseline_fade'
        )
        SELECT
          s.policy,
          s.bucket,
          s.cost_layer,
          s.horizon_s,
          s.xev_bps AS xev_policy_bps,
          b.xev_base AS xev_baseline_bps,
          (s.xev_bps - b.xev_base) AS delta_bps,
          s.n
        FROM xev_policy_summary s
        JOIN b USING (bucket, cost_layer, horizon_s)
        WHERE s.split='test' AND s.policy != 'baseline_fade'
        ORDER BY abs(delta_bps) DESC
        """.strip()
    )

    # Delta vs control (quoted only).
    con.execute(
        """
        CREATE OR REPLACE TABLE delta_policy_vs_control AS
        WITH c AS (
          SELECT horizon_s, xev_bps AS xev_control
          FROM xev_policy_summary
          WHERE split='test' AND policy='control_random' AND cost_layer='quoted'
        )
        SELECT
          s.policy,
          s.bucket,
          s.horizon_s,
          s.xev_bps AS xev_policy_bps,
          c.xev_control AS xev_control_bps,
          (s.xev_bps - c.xev_control) AS excess_over_control_bps,
          s.n
        FROM xev_policy_summary s
        JOIN c USING (horizon_s)
        WHERE s.split='test' AND s.cost_layer='quoted' AND s.policy != 'control_random'
        ORDER BY excess_over_control_bps DESC
        """.strip()
    )

    # Null tests (pre-selected contexts, to avoid a combinatorial explosion).
    rng = random.Random(int(cfg["null_models"]["seed"]))
    it_perm = int(cfg["null_models"]["permutation_iters"])
    it_block = int(cfg["null_models"]["block_bootstrap_iters"])
    block_size = int(cfg["null_models"]["block_size"])

    # We evaluate on TEST, bucket=medium, quoted, horizons where prior behavior differed.
    null_contexts = []
    for policy in ["baseline_fade", "medium_follow_all", "medium_follow_short_only", "medium_follow_if_trend_high"]:
        for h in [60, 180, 900, 1800, 3600]:
            if h not in horizons:
                continue
            # Build pnl series directly from opp_events + bars_outcomes for this policy/horizon.
            # We reuse the same direction expressions as above.
            if policy == "baseline_fade":
                d_expr = "(-1 * move_sign)"
            elif policy == "medium_follow_all":
                d_expr = "CASE WHEN bucket='medium' THEN move_sign ELSE (-1 * move_sign) END"
            elif policy == "medium_follow_short_only":
                d_expr = (
                    f"CASE WHEN bucket='medium' AND {h} > {short_only_max_h} THEN 0 "
                    f"WHEN bucket='medium' THEN move_sign ELSE (-1 * move_sign) END"
                )
            else:
                d_expr = (
                    "CASE WHEN bucket='medium' AND trend_regime=3 THEN move_sign "
                    "WHEN bucket='medium' THEN (-1 * move_sign) "
                    "ELSE (-1 * move_sign) END"
                )

            y = _fetch_floats(
                con,
                f"""
                SELECT
                  CASE
                    WHEN ({d_expr}) = 1 THEN ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0
                    WHEN ({d_expr}) = -1 THEN ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0
                    WHEN ({d_expr}) = 0 THEN 0.0
                    ELSE NULL
                  END AS pnl_bps
                FROM opp_events e
                JOIN bars_outcomes b USING (job_id, ts)
                WHERE e.job_id IN (SELECT * FROM UNNEST(?))
                  AND e.bucket='medium'
                  AND b.staleness_s=0 AND b.staleness_f_{h}=0
                  AND b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL
                ORDER BY e.job_id, e.ts
                """.strip(),
                [test_job_ids],
            )
            obs = _mean(y)
            perm = _permutation_null_means(y, iters=it_perm, rng=rng)
            block = _block_bootstrap_null_means(y, iters=it_block, block_size=block_size, rng=rng)
            null_contexts.append(
                {
                    "policy": policy,
                    "bucket": "medium",
                    "cost_layer": "quoted",
                    "horizon_s": int(h),
                    "n": len(y),
                    "observed_xev_bps": obs,
                    "perm_p_two_sided": _two_sided_p_value(obs, perm),
                    "block_p_two_sided": _two_sided_p_value(obs, block),
                }
            )

    (out_dir / "null_tests.json").write_text(
        json.dumps({"run_id": cfg["run_id"], "train_job_ids": train_job_ids, "test_job_ids": test_job_ids, "nulls": null_contexts}, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )

    # Export CSVs.
    con.execute(
        f"""
        COPY (SELECT * FROM xev_policy_summary ORDER BY split, policy, bucket, cost_layer, horizon_s)
        TO '{_sql_escape_path(out_dir / "xev_policy_summary.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM stability_policy_test ORDER BY cost_layer, horizon_s, policy, bucket)
        TO '{_sql_escape_path(out_dir / "stability_policy_test.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM delta_policy_vs_baseline ORDER BY abs(delta_bps) DESC)
        TO '{_sql_escape_path(out_dir / "delta_policy_vs_baseline.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM delta_policy_vs_control ORDER BY excess_over_control_bps DESC)
        TO '{_sql_escape_path(out_dir / "delta_policy_vs_control.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # Report (short, evidence-first).
    report: list[str] = []
    report.append(f"# {cfg['run_id']} — Comparison of 3 follow-ups\n")
    report.append("\n## What was tested\n")
    report.append("- Same opportunity timestamps and buckets (5s move threshold crossings).\n")
    report.append("- Compared policies: baseline_fade, medium_follow_all, medium_follow_short_only, medium_follow_if_trend_high.\n")
    report.append("- Evaluated both cost layers: mid + quoted.\n")
    report.append("- Evaluated delta vs direction-symmetric control_random (quoted).\n")
    report.append("\n## Where to look\n")
    report.append("- `out/xev_policy_summary.csv`\n")
    report.append("- `out/stability_policy_test.csv`\n")
    report.append("- `out/delta_policy_vs_baseline.csv`\n")
    report.append("- `out/delta_policy_vs_control.csv`\n")
    report.append("- `out/null_tests.json`\n")
    report.append("\n## Validation checklist\n")
    report.append("1) Null: no conditional edge after costs.\n")
    report.append("2) Opportunities: threshold crossings.\n")
    report.append("3) Representation: policy comparison + trend conditioning.\n")
    report.append("4) Justification: cycle_003 showed horizon-dependent sign flip; cycle_002 showed regime pockets.\n")
    report.append("5) Peak/decay: compare across horizons.\n")
    report.append("6) xEV vs null: `null_tests.json`.\n")
    report.append("7) After costs: quoted + delta-vs-control.\n")
    report.append("8) Walk-forward: 5-day train / 5-day test.\n")
    report.append("9) Failure: no stable positive quoted xEV and no null rejection.\n")
    report.append("10) Turn-off: reject policies that degrade long horizons or fail stability.\n")
    (out_dir / "report.md").write_text("".join(report), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

