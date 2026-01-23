from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import duckdb


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _ts() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _log(msg: str) -> None:
    print(f"[{_ts()}] {msg}", flush=True)


def _load_cfg() -> dict[str, Any]:
    return json.loads((Path(__file__).resolve().parent / "config.json").read_text(encoding="utf-8"))


def _rows_as_dicts(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    return [dict(zip(cols, r)) for r in rows]


def main() -> int:
    cfg = _load_cfg()
    out_dir = Path(__file__).resolve().parent / "out"
    out_db = out_dir / "cycle_005.duckdb"
    if not out_db.is_file():
        raise FileNotFoundError(f"Missing expected analysis DB: {out_db}")

    null_cfg = cfg["analysis"]["null_models"]
    time_shift_iters = int(null_cfg["time_shift_iters"])
    jitter_iters = int(null_cfg["jitter_iters"])
    jitter_seconds = [int(x) for x in null_cfg["jitter_seconds"]]
    seed = int(null_cfg["seed"])

    # Null evaluation contexts: bounded (pre-registered subset).
    horizons = [int(x) for x in cfg["analysis"]["horizons_seconds"]]
    null_horizons = [h for h in [60, 180, 900] if h in horizons]
    contexts = [("move_5s_cross", "medium"), ("move_5s_cross", "high")]

    _log(f"Opening {out_db}")
    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")

    # Sanity: required tables must exist (these are built by run_cycle_005.py before the null stage).
    required = [
        "folds",
        "fold_jobs",
        "job_days",
        "opportunities",
        "opp_outcomes_long",
        "bars_feat",
        "bars_idx",
        "opp_test_idx",
    ]
    for t in required:
        exists = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='main' AND table_name=?",
            [t],
        ).fetchone()[0]
        if int(exists) != 1:
            raise RuntimeError(f"Missing required table in {out_db}: {t}")

    _log(f"Null horizons: {null_horizons}, contexts: {contexts}")

    # Observed xEV for null contexts (quoted, test, fresh_fresh+spread_ok as in prereg).
    _log("Computing observed xEV for null contexts...")
    con.execute(
        """
        CREATE OR REPLACE TABLE observed_ctx AS
        SELECT
          fold_id, family, bucket, horizon_s,
          avg(pnl_bps) AS observed_xev_bps,
          count(*)::INTEGER AS n
        FROM opp_outcomes_long
        WHERE split='test'
          AND cost_layer='quoted'
          AND quote_quality='fresh_fresh'
          AND spread_quality='spread_ok'
          AND family IN ('move_5s_cross')
          AND bucket IN ('medium','high')
          AND horizon_s IN (SELECT * FROM UNNEST(?))
        GROUP BY 1,2,3,4
        """.strip(),
        [null_horizons],
    )

    # Build per-second index and per-horizon pnl_by_idx tables if missing (resume-friendly).
    for h in null_horizons:
        tname = f"pnl_by_idx_{h}"
        exists = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='main' AND table_name=?",
            [tname],
        ).fetchone()[0]
        if int(exists) == 1:
            continue
        _log(f"Building {tname}...")
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {tname} AS
            SELECT
              i.job_id,
              i.day,
              i.idx,
              ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0 AS pnl_long_bps,
              ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0 AS pnl_short_bps
            FROM bars_idx i
            JOIN bars_feat b USING (job_id, day, ts)
            WHERE b.bid_f_{h} IS NOT NULL
              AND b.ask_f_{h} IS NOT NULL
              AND b.staleness_s = 0
              AND b.staleness_f_{h} = 0
            """.strip()
        )

    # TIME-SHIFT NULL (vectorized):
    # For each fold_id, iter, job_id: choose a deterministic random offset in [0, n_idx)
    # using DuckDB's random seeded by setseed(). This preserves per-day structure and avoids Python loops.
    _log("Computing time-shift null (vectorized SQL)...")
    con.execute("SELECT setseed(?)", [seed / 1000.0])
    con.execute(
        """
        CREATE OR REPLACE TABLE opp_ctx AS
        SELECT
          fold_id, family, bucket, job_id, day, idx, direction
        FROM opp_test_idx
        WHERE family IN ('move_5s_cross') AND bucket IN ('medium','high')
        """.strip()
    )

    time_shift_tables: list[str] = []
    for h in null_horizons:
        _log(f"  time-shift horizon={h}: building offsets + aggregations")
        con.execute(
            f"""
            CREATE OR REPLACE TABLE day_n_{h} AS
            SELECT job_id, day, max(idx)+1 AS n_idx
            FROM pnl_by_idx_{h}
            GROUP BY 1,2
            """.strip()
        )
        con.execute(
            f"""
            CREATE OR REPLACE TABLE time_shift_offsets_{h} AS
            SELECT
              o.fold_id,
              it AS iter,
              o.job_id,
              o.day,
              CAST(floor(random() * n.n_idx) AS BIGINT) AS off
            FROM (SELECT DISTINCT fold_id, job_id, day FROM opp_ctx) o
            JOIN day_n_{h} n USING (job_id, day)
            CROSS JOIN generate_series(0, {time_shift_iters - 1}) AS g(it)
            WHERE n.n_idx > 0
            """.strip()
        )

        con.execute(
            f"""
            CREATE OR REPLACE TABLE time_shift_null_means_{h} AS
            WITH joined AS (
              SELECT
                o.fold_id,
                o.family,
                o.bucket,
                x.iter,
                CASE
                  WHEN o.direction = 1 THEN p.pnl_long_bps
                  ELSE p.pnl_short_bps
                END AS pnl_bps
              FROM opp_ctx o
              JOIN time_shift_offsets_{h} x USING (fold_id, job_id, day)
              JOIN day_n_{h} n USING (job_id, day)
              JOIN pnl_by_idx_{h} p
                ON p.job_id=o.job_id
               AND p.day=o.day
               AND p.idx = ((o.idx + x.off) % n.n_idx)
            )
            SELECT
              fold_id, family, bucket, {h}::INTEGER AS horizon_s, iter,
              avg(pnl_bps) AS null_xev_bps,
              count(*)::INTEGER AS n
            FROM joined
            GROUP BY 1,2,3,4,5
            """.strip()
        )
        time_shift_tables.append(f"time_shift_null_means_{h}")

    _log("Summarizing time-shift null percentiles...")
    ts_union = " UNION ALL ".join([f"SELECT * FROM {t}" for t in time_shift_tables])
    con.execute(
        f"""
        CREATE OR REPLACE TABLE time_shift_summary AS
        WITH all_nulls AS (
          {ts_union}
        )
        SELECT
          o.fold_id,
          o.family,
          o.bucket,
          o.horizon_s,
          o.observed_xev_bps,
          o.n AS observed_n,
          avg(CASE WHEN n.null_xev_bps <= o.observed_xev_bps THEN 1 ELSE 0 END) AS pctl
        FROM observed_ctx o
        JOIN all_nulls n USING (fold_id, family, bucket, horizon_s)
        GROUP BY 1,2,3,4,5,6
        ORDER BY 1,2,3,4
        """.strip()
    )

    # JITTER NULL (vectorized, deterministic hash jitter):
    # Avoids per-row Python and avoids huge stored jitter tables by using a deterministic hash per (iter, opp).
    # We still must evaluate iter×opportunity, but we do it in one grouped SQL query per (h, J).
    _log("Computing jitter null (vectorized SQL, deterministic hash jitter)...")
    jitter_tables: list[str] = []
    for h in null_horizons:
        con.execute(
            f"""
            CREATE OR REPLACE TABLE day_n_j_{h} AS
            SELECT job_id, day, max(idx)+1 AS n_idx
            FROM pnl_by_idx_{h}
            GROUP BY 1,2
            """.strip()
        )
        for J in jitter_seconds:
            _log(f"  jitter horizon={h} J={J}: aggregating {jitter_iters} iters")
            con.execute(
                f"""
                CREATE OR REPLACE TABLE jitter_null_means_{h}_{J} AS
                WITH iters AS (
                  SELECT it AS iter FROM generate_series(0, {jitter_iters - 1}) AS g(it)
                ),
                expanded AS (
                  SELECT
                    o.fold_id,
                    o.family,
                    o.bucket,
                    o.job_id,
                    o.day,
                    o.idx,
                    o.direction,
                    i.iter,
                    n.n_idx,
                    (
                      CAST((hash(o.fold_id, o.job_id, o.idx, i.iter, {J}) % {2 * J + 1}) AS BIGINT)
                    ) - {J} AS jitter
                  FROM opp_ctx o
                  JOIN day_n_j_{h} n USING (job_id, day)
                  CROSS JOIN iters i
                  WHERE n.n_idx > 0
                ),
                mapped AS (
                  SELECT
                    fold_id, family, bucket, iter,
                    CASE
                      WHEN (idx + jitter) < 0 THEN 0
                      WHEN (idx + jitter) >= n_idx THEN n_idx - 1
                      ELSE (idx + jitter)
                    END AS jidx,
                    direction,
                    job_id,
                    day
                  FROM expanded
                ),
                joined AS (
                  SELECT
                    m.fold_id,
                    m.family,
                    m.bucket,
                    {h}::INTEGER AS horizon_s,
                    m.iter,
                    CASE WHEN m.direction=1 THEN p.pnl_long_bps ELSE p.pnl_short_bps END AS pnl_bps
                  FROM mapped m
                  JOIN pnl_by_idx_{h} p
                    ON p.job_id=m.job_id AND p.day=m.day AND p.idx=m.jidx
                )
                SELECT
                  fold_id, family, bucket, horizon_s, iter,
                  avg(pnl_bps) AS null_xev_bps,
                  count(*)::INTEGER AS n
                FROM joined
                GROUP BY 1,2,3,4,5
                """.strip()
            )
            jitter_tables.append(f"jitter_null_means_{h}_{J}")

    # Export jitter percentiles
    _log("Summarizing jitter null percentiles...")
    jitter_union = " UNION ALL ".join([f"SELECT * FROM {t}" for t in jitter_tables])
    con.execute(
        f"""
        CREATE OR REPLACE TABLE jitter_summary AS
        WITH all_nulls AS (
          {jitter_union}
        )
        SELECT
          o.fold_id,
          o.family,
          o.bucket,
          o.horizon_s,
          o.observed_xev_bps,
          o.n AS observed_n,
          avg(CASE WHEN n.null_xev_bps <= o.observed_xev_bps THEN 1 ELSE 0 END) AS pctl
        FROM observed_ctx o
        JOIN all_nulls n USING (fold_id, family, bucket, horizon_s)
        GROUP BY 1,2,3,4,5,6
        ORDER BY 1,2,3,4
        """.strip()
    )

    # Write JSON output.
    _log("Writing null_tests_microstructure.json ...")
    out = {
        "run_id": str(cfg["run_id"]),
        "seed": seed,
        "null_horizons": null_horizons,
        "contexts": [{"family": f, "bucket": b} for (f, b) in contexts],
        "time_shift": _rows_as_dicts(con, "SELECT * FROM time_shift_summary"),
        "jitter": _rows_as_dicts(con, "SELECT * FROM jitter_summary"),
    }
    (out_dir / "null_tests_microstructure.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Minimal reports (append/update).
    _log("Writing report.md and decision.md ...")
    (out_dir / "report.md").write_text(
        "# cycle_005 — Run report (fast nulls stage)\n\n"
        "This stage reuses `out/cycle_005.duckdb` and computes microstructure-consistent null summaries via set-based DuckDB SQL.\n\n"
        "Outputs:\n"
        "- `null_tests_microstructure.json`\n",
        encoding="utf-8",
    )
    (out_dir / "decision.md").write_text(
        "# cycle_005 — Decision (pending)\n\n"
        "- Option A executed-layer: pending (execution probe not run)\n"
        "- Option B gating avoided-loss: pending (not computed yet)\n",
        encoding="utf-8",
    )

    _log("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

