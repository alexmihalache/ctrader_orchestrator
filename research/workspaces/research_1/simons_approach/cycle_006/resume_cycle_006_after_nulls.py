from __future__ import annotations

import json
import math
import os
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


def _require_table(con: duckdb.DuckDBPyConnection, name: str) -> None:
    row = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
        [name],
    ).fetchone()
    if not row or int(row[0]) <= 0:
        raise RuntimeError(f"Missing required table in out DB: {name}")

def _mean(xs: list[float]) -> float:
    return float(sum(xs) / len(xs)) if xs else float("nan")


def main() -> int:
    repo = _repo_root()
    cfg = _load_cfg()

    out_dir = Path(__file__).resolve().parent / "out"
    _ensure_dir(out_dir)
    out_db = out_dir / "cycle_006.duckdb"
    if not out_db.is_file():
        raise FileNotFoundError(f"Missing out DB: {out_db}. Run run_cycle_006.py first.")

    horizons = [int(x) for x in cfg["analysis"]["horizons_seconds"]]
    qfresh_s = int(cfg["analysis"]["quote_quality"]["qfresh_s"])
    spread_ok_pct = int(cfg["analysis"]["quote_quality"]["spread_ok_percentile"])

    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")

    # Validate core prerequisites created by the earlier stages of run_cycle_006.py.
    for t in ["bars_feat", "opportunities", "thresholds_regime", "thresholds_move", "thresholds_micro"]:
        _require_table(con, t)

    # -----------------------------------------------------------------------------
    # Rebuild opp_outcomes_long with (job_id, ts) so later joins are well-defined.
    # -----------------------------------------------------------------------------
    unions: list[str] = []
    for h in horizons:
        unions.append(
            f"""
            SELECT
              o.fold_id,
              o.split,
              o.job_id,
              o.ts,
              o.family,
              o.bucket,
              o.direction_policy,
              o.direction,
              o.stress_at_entry,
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
              o.job_id,
              o.ts,
              o.family,
              o.bucket,
              o.direction_policy,
              o.direction,
              o.stress_at_entry,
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
          direction_policy,
          cost_layer,
          quote_quality,
          spread_quality,
          horizon_s,
          count(*)::INTEGER AS n,
          avg(pnl_bps) AS xev_bps,
          approx_quantile(pnl_bps, 0.5) AS median_bps
        FROM opp_outcomes_long
        GROUP BY 1,2,3,4,5,6,7,8,9
        """.strip()
    )
    con.execute(
        f"""
        COPY (
          SELECT *
          FROM xev_by_fold
          ORDER BY fold_id, split, family, bucket, direction_policy, cost_layer, quote_quality, spread_quality, horizon_s
        )
        TO '{_sql_escape_path(out_dir / "xev_by_fold.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # -----------------------------------------------------------------------------
    # Track A (regime bins)
    # -----------------------------------------------------------------------------
    con.execute(
        """
        CREATE OR REPLACE TABLE opp_features AS
        SELECT
          o.*,
          b.move5_bps,
          b.rv_60s_bps,
          b.persistence_30s,
          b.spread_bps,
          b.ticks_10s,
          b.ticks_60s
        FROM opportunities o
        JOIN (
          SELECT
            job_id, day, ts,
            abs(ret_5s) * 10000.0 AS move5_bps,
            rv_60s_bps,
            persistence_30s,
            spread_bps,
            ticks_10s,
            ticks_60s
          FROM bars_feat
        ) b USING (job_id, day, ts)
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE opp_regime AS
        SELECT
          of.*,
          CASE
            WHEN of.persistence_30s < tr.p25_persist THEN 'p0'
            WHEN of.persistence_30s < tr.p50_persist THEN 'p25'
            WHEN of.persistence_30s < tr.p75_persist THEN 'p50'
            ELSE 'p75'
          END AS persist_bin,
          CASE
            WHEN of.rv_60s_bps < tr.p25_rv THEN 'v0'
            WHEN of.rv_60s_bps < tr.p50_rv THEN 'v25'
            WHEN of.rv_60s_bps < tr.p75_rv THEN 'v50'
            ELSE 'v75'
          END AS rv_bin
        FROM opp_features of
        JOIN thresholds_regime tr ON tr.fold_id = of.fold_id
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE xev_by_regime AS
        SELECT
          o.fold_id,
          o.split,
          o.family,
          o.bucket,
          o.direction_policy,
          o.persist_bin,
          o.rv_bin,
          ol.cost_layer,
          ol.quote_quality,
          ol.spread_quality,
          ol.horizon_s,
          count(*)::INTEGER AS n,
          avg(ol.pnl_bps) AS xev_bps
        FROM opp_regime o
        JOIN opp_outcomes_long ol USING (fold_id, split, job_id, day, ts, family, bucket, direction_policy, direction, stress_at_entry)
        GROUP BY 1,2,3,4,5,6,7,8,9,10,11
        """.strip()
    )
    con.execute(
        f"""
        COPY (
          SELECT *
          FROM xev_by_regime
          ORDER BY fold_id, split, family, bucket, direction_policy, persist_bin, rv_bin, cost_layer, quote_quality, spread_quality, horizon_s
        )
        TO '{_sql_escape_path(out_dir / "xev_by_regime.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # -----------------------------------------------------------------------------
    # Track C (event sequences, length 3)
    # -----------------------------------------------------------------------------
    max_h = max(horizons)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE tokens AS
        SELECT
          fj.fold_id,
          fj.split,
          b.job_id,
          b.day,
          b.ts,
          CASE
            WHEN abs(b.ret_5s) * 10000.0 >= tm.q99 THEN 'm4'
            WHEN abs(b.ret_5s) * 10000.0 >= tm.q95 THEN 'm3'
            WHEN abs(b.ret_5s) * 10000.0 >= tm.q80 THEN 'm2'
            WHEN abs(b.ret_5s) * 10000.0 >= tm.q50 THEN 'm1'
            ELSE 'm0'
          END AS m,
          CASE
            WHEN (b.spread_pct >= tmic.spread_pct_q95 OR b.ticks_10s <= tmic.ticks10_q05 OR b.staleness_s > {qfresh_s}) THEN 's1'
            ELSE 's0'
          END AS s
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        JOIN thresholds_move tm ON tm.fold_id=fj.fold_id
        JOIN thresholds_micro tmic ON tmic.fold_id=fj.fold_id
        WHERE b.mid IS NOT NULL AND b.mid_f_{max_h} IS NOT NULL
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE tokens_seq3 AS
        SELECT
          *,
          lag(m || s, 2) OVER w || '|' || lag(m || s, 1) OVER w || '|' || (m || s) AS seq3
        FROM tokens
        WINDOW w AS (PARTITION BY fold_id, job_id, day ORDER BY ts)
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE xev_by_seq3 AS
        SELECT
          o.fold_id,
          o.split,
          o.family,
          o.bucket,
          o.direction_policy,
          s.seq3,
          ol.cost_layer,
          ol.quote_quality,
          ol.spread_quality,
          ol.horizon_s,
          count(*)::INTEGER AS n,
          avg(ol.pnl_bps) AS xev_bps
        FROM opportunities o
        JOIN tokens_seq3 s USING (fold_id, split, job_id, day, ts)
        JOIN opp_outcomes_long ol USING (fold_id, split, job_id, day, ts, family, bucket, direction_policy, direction, stress_at_entry)
        WHERE s.seq3 IS NOT NULL
        GROUP BY 1,2,3,4,5,6,7,8,9,10
        """.strip()
    )

    if 60 in horizons:
        con.execute(
            f"""
            COPY (
              SELECT *
              FROM xev_by_seq3
              WHERE split='test' AND cost_layer='quoted' AND horizon_s=60
              ORDER BY n DESC
              LIMIT 300
            )
            TO '{_sql_escape_path(out_dir / "xev_by_seq3_top300_test_60s_quoted.csv")}' (HEADER, DELIMITER ',')
            """.strip()
        )

    # -----------------------------------------------------------------------------
    # Branch E (gating): avoided-loss improvement vs baseline (move_5s_cross fade, quoted)
    # -----------------------------------------------------------------------------
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_eval AS
        SELECT
          fold_id,
          split,
          day,
          horizon_s,
          cost_layer,
          quote_quality,
          spread_quality,
          stress_at_entry,
          pnl_bps,
          (stress_at_entry) AS gate_stress_on,
          (quote_quality='stale_involved' OR spread_quality='spread_wide') AS gate_quote_bad,
          (stress_at_entry OR quote_quality='stale_involved' OR spread_quality='spread_wide') AS gate_both
        FROM opp_outcomes_long
        WHERE family='move_5s_cross' AND direction_policy='fade' AND cost_layer='quoted'
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gating_summary AS
        WITH base AS (
          SELECT
            fold_id, split, horizon_s,
            count(*)::INTEGER AS n,
            avg(pnl_bps) AS baseline_xev_bps
          FROM gating_eval
          GROUP BY 1,2,3
        ),
        gate AS (
          SELECT
            fold_id, split, horizon_s,
            'stress_on' AS gate_id,
            avg(CASE WHEN gate_stress_on THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
            sum(CASE WHEN gate_stress_on THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            fold_id, split, horizon_s,
            'quote_quality' AS gate_id,
            avg(CASE WHEN gate_quote_bad THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
            sum(CASE WHEN gate_quote_bad THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            fold_id, split, horizon_s,
            'stress_or_quote' AS gate_id,
            avg(CASE WHEN gate_both THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
            sum(CASE WHEN gate_both THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval
          GROUP BY 1,2,3
        )
        SELECT
          b.fold_id,
          b.split,
          b.horizon_s,
          g.gate_id,
          b.n,
          b.baseline_xev_bps,
          g.gated_xev_bps,
          (g.gated_xev_bps - b.baseline_xev_bps) AS avoided_loss_improvement_bps,
          g.retained_frac
        FROM base b
        JOIN gate g USING (fold_id, split, horizon_s)
        ORDER BY 1,2,3,4
        """.strip()
    )

    con.execute(
        f"""
        COPY (SELECT * FROM gating_summary)
        TO '{_sql_escape_path(out_dir / "gating_summary.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # -----------------------------------------------------------------------------
    # Track B (continuous conditioning): 1D kernel regression on move5_bps (train), evaluate test deciles.
    # -----------------------------------------------------------------------------
    trackb: dict[str, Any] = {
        "note": "1D kernel regression on move5_bps using train split; evaluate test deciles.",
        "runs": [],
    }
    for h in [60, 180]:
        if h not in horizons:
            continue

        train = con.execute(
            """
            SELECT of.move5_bps, ol.pnl_bps
            FROM opp_features of
            JOIN opp_outcomes_long ol USING (fold_id, split, job_id, day, ts, family, bucket, direction_policy, direction, stress_at_entry)
            WHERE of.split='train'
              AND of.family='move_5s_cross'
              AND ol.cost_layer='quoted'
              AND ol.quote_quality='fresh_fresh' AND ol.spread_quality='spread_ok'
              AND ol.horizon_s=?
              AND of.move5_bps IS NOT NULL AND ol.pnl_bps IS NOT NULL
            """.strip(),
            [h],
        ).fetchall()
        if len(train) < 500:
            continue
        xs = [float(a) for a, _ in train]
        ys = [float(b) for _, b in train]

        xs_sorted = sorted(xs)
        q25 = xs_sorted[int(0.25 * (len(xs_sorted) - 1))]
        q75 = xs_sorted[int(0.75 * (len(xs_sorted) - 1))]
        iqr = max(1e-9, q75 - q25)
        bw = float(iqr / 10.0)  # conservative smoothing; avoids overfit.

        grid = [xs_sorted[int(p * (len(xs_sorted) - 1) / 49)] for p in range(50)]

        def f(x0: float) -> float:
            num = 0.0
            den = 0.0
            for x, y in zip(xs, ys):
                z = (x - x0) / bw
                w = math.exp(-0.5 * z * z)
                num += w * y
                den += w
            return num / den if den > 0 else float("nan")

        f_grid = [f(g) for g in grid]

        test = con.execute(
            """
            SELECT of.move5_bps, ol.pnl_bps
            FROM opp_features of
            JOIN opp_outcomes_long ol USING (fold_id, split, job_id, day, ts, family, bucket, direction_policy, direction, stress_at_entry)
            WHERE of.split='test'
              AND of.family='move_5s_cross'
              AND ol.cost_layer='quoted'
              AND ol.quote_quality='fresh_fresh' AND ol.spread_quality='spread_ok'
              AND ol.horizon_s=?
              AND of.move5_bps IS NOT NULL AND ol.pnl_bps IS NOT NULL
            """.strip(),
            [h],
        ).fetchall()
        if len(test) < 200:
            continue

        def nearest_idx(x0: float) -> int:
            lo, hi = 0, len(grid) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if grid[mid] < x0:
                    lo = mid + 1
                else:
                    hi = mid
            if lo == 0:
                return 0
            if lo >= len(grid):
                return len(grid) - 1
            return lo if abs(grid[lo] - x0) <= abs(grid[lo - 1] - x0) else lo - 1

        scored: list[tuple[float, float]] = []
        for x0, y0 in test:
            gi = nearest_idx(float(x0))
            scored.append((float(f_grid[gi]), float(y0)))
        scored.sort(key=lambda t: t[0])

        bins: list[dict[str, Any]] = []
        for i in range(10):
            a = int(i * len(scored) / 10)
            b = int((i + 1) * len(scored) / 10)
            part = scored[a:b]
            if not part:
                continue
            pred_mean = _mean([p for p, _ in part])
            realized_mean = _mean([y for _, y in part])
            bins.append(
                {
                    "decile": i,
                    "n": len(part),
                    "pred_mean": pred_mean,
                    "realized_xev_bps": realized_mean,
                }
            )

        trackb["runs"].append(
            {
                "horizon_s": h,
                "train_n": len(train),
                "test_n": len(test),
                "bandwidth": bw,
                "grid_n": len(grid),
                "deciles": bins,
            }
        )

    (out_dir / "trackB_continuous_kernel.json").write_text(
        json.dumps(trackb, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    # -----------------------------------------------------------------------------
    # Report + decision templates (write even if nulls were computed in a prior run)
    # -----------------------------------------------------------------------------
    report = []
    report.append("# cycle_006 — Run report (resume after nulls)\n\n")
    report.append(f"- symbol: `{cfg['symbol']}`\n")
    report.append(f"- horizons_s: {horizons}\n")
    report.append(f"- quote quality: qfresh_s={qfresh_s}, spread_ok_pct={spread_ok_pct}\n")
    report.append("\n## Outputs\n")
    for p in [
        "xev_by_fold.csv",
        "xev_by_regime.csv",
        "xev_by_seq3_top300_test_60s_quoted.csv",
        "gating_summary.csv",
        "null_tests.json",
    ]:
        if (out_dir / p).is_file():
            report.append(f"- `out/{p}`\n")
    (out_dir / "report.md").write_text("".join(report), encoding="utf-8")

    decision = []
    decision.append("# cycle_006 — Decision (fill after reading outputs)\n\n")
    decision.append("## Promotion checklist (per hypothesis)\n")
    decision.append("- [ ] Positive test xEV (or positive avoided-loss improvement)\n")
    decision.append("- [ ] Rejects block/bootstrap and at least one of (time-shift, jitter)\n")
    decision.append("- [ ] Stability: >60% test days positive/improved\n")
    decision.append("- [ ] Robust to ±10–20% perturbation\n")
    decision.append("- [ ] Not driven by stale/wide quotes\n\n")
    decision.append("## Findings summary\n- TBD\n\n")
    decision.append("## Decision\n- Promote: TBD\n- Iterate: TBD\n- Kill: TBD\n")
    (out_dir / "decision.md").write_text("".join(decision), encoding="utf-8")

    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())

