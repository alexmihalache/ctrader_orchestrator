from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import duckdb


def _ts() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _log(msg: str) -> None:
    print(f"[{_ts()}] {msg}", flush=True)


def _load_cfg() -> dict[str, Any]:
    return json.loads((Path(__file__).resolve().parent / "config.json").read_text(encoding="utf-8"))


def _sql_escape_path(p: Path) -> str:
    return str(p).replace("'", "''")


def main() -> int:
    cfg = _load_cfg()
    out_dir = Path(__file__).resolve().parent / "out"
    out_db = out_dir / "cycle_005.duckdb"
    if not out_db.is_file():
        raise FileNotFoundError(f"Missing expected analysis DB: {out_db}")

    horizons = [int(x) for x in cfg["analysis"]["horizons_seconds"]]
    qfresh_s = int(cfg["analysis"]["quote_quality"]["qfresh_s"])
    spread_ok_pct = int(cfg["analysis"]["quote_quality"]["spread_ok_percentile"])

    _log(f"Opening {out_db}")
    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")

    # Sanity: required tables should exist from run_cycle_005.py.
    required = ["bars_feat", "thresholds_micro", "opportunities", "opp_outcomes_long"]
    for t in required:
        exists = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='main' AND table_name=?",
            [t],
        ).fetchone()[0]
        if int(exists) != 1:
            raise RuntimeError(f"Missing required table in {out_db}: {t}")

    _log("Building per-second microstress state (per fold, per day)...")
    # 1) Stress boolean per bar (per fold) using train-derived thresholds_micro.
    # Note: we treat staleness>qfresh_s as stress as well.
    con.execute(
        """
        CREATE OR REPLACE TABLE stress_state_raw AS
        SELECT
          fj.fold_id,
          fj.split,
          b.job_id,
          b.day,
          b.ts,
          (b.spread_pct >= tm.spread_pct_q95 OR b.ticks_10s <= tm.ticks10_q05 OR b.staleness_s > ?) AS stress,
          lag((b.spread_pct >= tm.spread_pct_q95 OR b.ticks_10s <= tm.ticks10_q05 OR b.staleness_s > ?))
            OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_stress
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        JOIN thresholds_micro tm ON tm.fold_id = fj.fold_id
        WHERE b.mid IS NOT NULL
        """.strip(),
        [qfresh_s, qfresh_s],
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE stress_state AS
        SELECT
          *,
          (stress AND (prev_stress IS NULL OR NOT prev_stress)) AS stress_on,
          ((NOT stress) AND prev_stress) AS stress_off
        FROM stress_state_raw
        """.strip()
    )
    # 2) Add last stress_on timestamp per fold/day stream.
    con.execute(
        """
        CREATE OR REPLACE TABLE stress_state_enriched AS
        SELECT
          *,
          max(CASE WHEN stress_on THEN ts ELSE NULL END) OVER (
            PARTITION BY fold_id, job_id, day ORDER BY ts
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
          ) AS last_stress_on_ts
        FROM stress_state
        """.strip()
    )

    _log("Joining stress state to move_5s_cross opportunities (test split)...")
    # Gate evaluation is on move_5s_cross baseline opportunity stream.
    con.execute(
        """
        CREATE OR REPLACE TABLE move_opps_test AS
        SELECT
          o.fold_id,
          o.job_id,
          o.day,
          o.ts,
          o.bucket,
          o.direction
        FROM opportunities o
        WHERE o.split='test' AND o.family='move_5s_cross'
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE move_opps_test_state AS
        SELECT
          m.*,
          s.stress AS is_stress,
          CASE
            WHEN s.last_stress_on_ts IS NULL THEN NULL
            ELSE (epoch(m.ts) - epoch(s.last_stress_on_ts))
          END AS since_stress_on_s
        FROM move_opps_test m
        JOIN stress_state_enriched s USING (fold_id, job_id, day, ts)
        """.strip()
    )

    _log("Building gating decisions and avoided-loss metrics (quoted) per horizon...")
    # Compute baseline quoted PnL directly from bars_feat so we can join on ts.
    unions: list[str] = []
    for h in horizons:
        unions.append(
            f"""
            SELECT
              o.fold_id,
              o.day,
              o.bucket,
              {h}::INTEGER AS horizon_s,
              CASE
                WHEN o.direction = 1 THEN ((b.bid_f_{h} - b.ask) / b.mid) * 10000.0
                WHEN o.direction = -1 THEN ((b.bid - b.ask_f_{h}) / b.mid) * 10000.0
                ELSE NULL
              END AS pnl_baseline_bps,
              o.is_stress,
              o.since_stress_on_s,
              CASE
                WHEN (b.staleness_s <= {qfresh_s}) AND (b.staleness_f_{h} <= {qfresh_s}) THEN 'fresh_fresh'
                ELSE 'stale_involved'
              END AS quote_quality,
              CASE
                WHEN (b.spread_pct <= {spread_ok_pct}) AND (b.spread_pct_f_{h} <= {spread_ok_pct}) THEN 'spread_ok'
                ELSE 'spread_wide'
              END AS spread_quality
            FROM move_opps_test_state o
            JOIN bars_feat b
              ON b.job_id=o.job_id AND b.day=o.day AND b.ts=o.ts AND b.mid IS NOT NULL
            WHERE b.bid_f_{h} IS NOT NULL AND b.ask_f_{h} IS NOT NULL
              AND b.staleness_s = 0 AND b.staleness_f_{h} = 0
            """.strip()
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE gating_long AS
        {" UNION ALL ".join(unions)}
        """.strip()
    )

    # Candidate gates:
    # - stress_on: allow if not stress
    # - cooldown_60: allow if since_stress_on_s is NULL or >60
    # - cooldown_180: allow if since_stress_on_s is NULL or >180
    # - quote_quality: allow if fresh_fresh and spread_ok (per horizon)
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_scored AS
        WITH base AS (
          SELECT
            *,
            (NOT is_stress) AS allow_stress_on,
            (since_stress_on_s IS NULL OR since_stress_on_s > 60) AS allow_cooldown_60,
            (since_stress_on_s IS NULL OR since_stress_on_s > 180) AS allow_cooldown_180,
            (quote_quality='fresh_fresh' AND spread_quality='spread_ok') AS allow_quote_quality
          FROM gating_long
        ),
        long AS (
          SELECT
            fold_id,
            day,
            bucket,
            horizon_s,
            'stress_on' AS gate,
            pnl_baseline_bps,
            CASE WHEN allow_stress_on THEN pnl_baseline_bps ELSE 0.0 END AS pnl_gated_bps,
            CASE WHEN allow_stress_on THEN 1 ELSE 0 END AS take
          FROM base
          UNION ALL
          SELECT fold_id, day, bucket, horizon_s, 'cooldown_60' AS gate,
            pnl_baseline_bps,
            CASE WHEN allow_cooldown_60 THEN pnl_baseline_bps ELSE 0.0 END AS pnl_gated_bps,
            CASE WHEN allow_cooldown_60 THEN 1 ELSE 0 END AS take
          FROM base
          UNION ALL
          SELECT fold_id, day, bucket, horizon_s, 'cooldown_180' AS gate,
            pnl_baseline_bps,
            CASE WHEN allow_cooldown_180 THEN pnl_baseline_bps ELSE 0.0 END AS pnl_gated_bps,
            CASE WHEN allow_cooldown_180 THEN 1 ELSE 0 END AS take
          FROM base
          UNION ALL
          SELECT fold_id, day, bucket, horizon_s, 'quote_quality' AS gate,
            pnl_baseline_bps,
            CASE WHEN allow_quote_quality THEN pnl_baseline_bps ELSE 0.0 END AS pnl_gated_bps,
            CASE WHEN allow_quote_quality THEN 1 ELSE 0 END AS take
          FROM base
        )
        SELECT
          *,
          -- Decision: define "avoided-loss / improvement" as positive when gating improves PnL.
          -- Because skipped trades have pnl_gated_bps = 0, a beneficial gate (skipping losers)
          -- yields pnl_gated_bps > pnl_baseline_bps on average.
          (pnl_gated_bps - pnl_baseline_bps) AS avoided_loss_bps
        FROM long
        """.strip()
    )

    # Aggregate per fold (stability) and overall.
    _log("Aggregating gating results (mean, ES5, retained fraction) ...")
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_by_fold AS
        WITH q AS (
          SELECT
            fold_id, gate, bucket, horizon_s,
            approx_quantile(pnl_baseline_bps, 0.05) AS q05_base,
            approx_quantile(pnl_gated_bps, 0.05) AS q05_gated
          FROM gating_scored
          GROUP BY 1,2,3,4
        )
        SELECT
          g.fold_id,
          g.gate,
          g.bucket,
          g.horizon_s,
          count(*)::INTEGER AS n,
          avg(g.pnl_baseline_bps) AS baseline_mean_bps,
          avg(g.pnl_gated_bps) AS gated_mean_bps,
          avg(g.avoided_loss_bps) AS avoided_loss_mean_bps,
          avg(g.take) AS retained_frac,
          avg(CASE WHEN g.pnl_baseline_bps <= q.q05_base THEN g.pnl_baseline_bps ELSE NULL END) AS baseline_es5_bps,
          avg(CASE WHEN g.pnl_gated_bps <= q.q05_gated THEN g.pnl_gated_bps ELSE NULL END) AS gated_es5_bps
        FROM gating_scored g
        JOIN q USING (fold_id, gate, bucket, horizon_s)
        GROUP BY 1,2,3,4
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_by_day AS
        SELECT
          fold_id,
          day,
          gate,
          bucket,
          horizon_s,
          count(*)::INTEGER AS n,
          avg(avoided_loss_bps) AS avoided_loss_mean_bps,
          avg(take) AS retained_frac,
          avg(pnl_baseline_bps) AS baseline_mean_bps,
          avg(pnl_gated_bps) AS gated_mean_bps
        FROM gating_scored
        GROUP BY 1,2,3,4,5
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_day_stability AS
        WITH per_fold AS (
          SELECT
            fold_id,
            gate,
            bucket,
            horizon_s,
            avg(CASE WHEN avoided_loss_mean_bps > 0 THEN 1 ELSE 0 END) AS frac_days_improved,
            avg(retained_frac) AS retained_frac
          FROM gating_by_day
          GROUP BY 1,2,3,4
        )
        SELECT
          gate,
          bucket,
          horizon_s,
          avg(frac_days_improved) AS frac_days_improved,
          avg(retained_frac) AS retained_frac
        FROM per_fold
        GROUP BY 1,2,3
        ORDER BY 1,2,3
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_overall AS
        SELECT
          gate,
          bucket,
          horizon_s,
          sum(n)::INTEGER AS n,
          avg(baseline_mean_bps) AS baseline_mean_bps,
          avg(gated_mean_bps) AS gated_mean_bps,
          avg(avoided_loss_mean_bps) AS avoided_loss_mean_bps,
          avg(retained_frac) AS retained_frac,
          avg(baseline_es5_bps) AS baseline_es5_bps,
          avg(gated_es5_bps) AS gated_es5_bps,
          avg(CASE WHEN avoided_loss_mean_bps > 0 THEN 1 ELSE 0 END) AS frac_folds_improved
        FROM gating_by_fold
        GROUP BY 1,2,3
        ORDER BY 1,2,3
        """.strip()
    )

    out_csv = out_dir / "gating_overall.csv"
    con.execute(
        f"""
        COPY (SELECT * FROM gating_overall ORDER BY gate, bucket, horizon_s)
        TO '{_sql_escape_path(out_csv)}' (HEADER, DELIMITER ',')
        """.strip()
    )

    out_csv2 = out_dir / "gating_by_fold.csv"
    con.execute(
        f"""
        COPY (SELECT * FROM gating_by_fold ORDER BY fold_id, gate, bucket, horizon_s)
        TO '{_sql_escape_path(out_csv2)}' (HEADER, DELIMITER ',')
        """.strip()
    )

    out_csv3 = out_dir / "gating_day_stability.csv"
    con.execute(
        f"""
        COPY (SELECT * FROM gating_day_stability ORDER BY gate, bucket, horizon_s)
        TO '{_sql_escape_path(out_csv3)}' (HEADER, DELIMITER ',')
        """.strip()
    )

    report = []
    report.append("# cycle_005 — Option B (gating) results\n\n")
    report.append("Baseline: trade all `move_5s_cross` opportunities with fade direction (quoted layer).\n\n")
    report.append("Gates evaluated (pre-registered): `stress_on`, `cooldown_60`, `cooldown_180`, `quote_quality`.\n\n")
    report.append("Outputs:\n")
    report.append(f"- `out/{out_csv.name}`\n")
    report.append(f"- `out/{out_csv2.name}`\n")
    report.append(f"- `out/{out_csv3.name}`\n")
    report.append("\nNotes:\n")
    report.append("- `avoided_loss_mean_bps = gated_mean_bps - baseline_mean_bps` (positive means gating improves PnL), where gated PnL is 0 when a trade is skipped.\n")
    report.append("- ES5 is computed as mean of PnL values below the 5% quantile (per fold).\n")
    (out_dir / "optionB_gating_report.md").write_text("".join(report), encoding="utf-8")

    _log("Option B gating done.")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())

