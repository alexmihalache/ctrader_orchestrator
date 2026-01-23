from __future__ import annotations

import json
import math
import os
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


def _load_cfg() -> dict[str, Any]:
    return json.loads((Path(__file__).resolve().parent / "config.json").read_text(encoding="utf-8"))


def _load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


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
    # Mean is permutation-invariant, so shuffling does not change the statistic.
    # Keep behavior identical (a constant null), but avoid the O(iters * n) shuffle work.
    m = _mean(y)
    return [m for _ in range(int(iters))]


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
        # Avoid building large intermediate lists; accumulate mean directly.
        s = 0.0
        k = 0
        for _ in range(n_blocks):
            start = rng.randrange(0, max(1, n - b + 1))
            blk = y[start : start + b]
            for v in blk:
                s += float(v)
                k += 1
                if k >= n:
                    break
            if k >= n:
                break
        out.append(s / k if k > 0 else float("nan"))
    return out


def _prefetch_opp_test_idx(
    con: duckdb.DuckDBPyConnection, *, fold_id: int, family: str, bucket: str, direction_policy: str
) -> list[tuple[Any, int, int]]:
    # Matches the existing time-shift/jitter logic, which operates at (day, idx, direction) granularity.
    rows = con.execute(
        """
        SELECT day, idx, direction
        FROM opp_test_idx
        WHERE fold_id=? AND family=? AND bucket=? AND direction_policy=?
        ORDER BY day, idx, direction
        """.strip(),
        [fold_id, family, bucket, direction_policy],
    ).fetchall()
    out: list[tuple[Any, int, int]] = []
    for d, idx, direction in rows:
        if d is None or idx is None or direction is None:
            continue
        out.append((d, int(idx), int(direction)))
    return out


def _prefetch_pnl_by_day_idx(
    con: duckdb.DuckDBPyConnection, *, fold_id: int, horizon_s: int
) -> tuple[dict[Any, int], dict[Any, list[tuple[float, float] | None]]]:
    # Build an in-memory lookup for pnl_by_idx_{h} to avoid per-opportunity queries in null loops.
    # Note: current logic keys by (day, idx) (job_id is ignored); we preserve that behavior by collapsing
    # any duplicates with ANY_VALUE.
    rows = con.execute(
        f"""
        SELECT
          day,
          idx,
          any_value(pnl_long_bps) AS pnl_long_bps,
          any_value(pnl_short_bps) AS pnl_short_bps
        FROM pnl_by_idx_{int(horizon_s)}
        WHERE job_id IN (SELECT job_id FROM fold_jobs WHERE fold_id=? AND split='test')
        GROUP BY 1,2
        ORDER BY day, idx
        """.strip(),
        [int(fold_id)],
    ).fetchall()

    day_max_idx: dict[Any, int] = {}
    for d, idx, _, _ in rows:
        if d is None or idx is None:
            continue
        ii = int(idx)
        prev = day_max_idx.get(d)
        if prev is None or ii > prev:
            day_max_idx[d] = ii

    day_pnl: dict[Any, list[tuple[float, float] | None]] = {
        d: [None] * (mx + 1) for d, mx in day_max_idx.items()
    }
    for d, idx, pl, ps in rows:
        if d is None or idx is None or pl is None or ps is None:
            continue
        arr = day_pnl.get(d)
        if arr is None:
            continue
        ii = int(idx)
        if 0 <= ii < len(arr):
            arr[ii] = (float(pl), float(ps))

    day_n = {d: len(arr) for d, arr in day_pnl.items()}
    return day_n, day_pnl


def _percentile(obs: float, null: list[float]) -> float | None:
    if not null or math.isnan(obs):
        return None
    return float(sum(1 for v in null if v <= obs) / len(null))


def _two_sided_p_value(observed: float, null: list[float]) -> float | None:
    if not null or math.isnan(observed):
        return None
    ge = sum(1 for v in null if abs(v) >= abs(observed))
    return float((ge + 1) / (len(null) + 1))


def main() -> int:
    repo = _repo_root()
    cfg = _load_cfg()

    out_dir = Path(__file__).resolve().parent / "out"
    _ensure_dir(out_dir)
    out_db = out_dir / "cycle_006.duckdb"

    src_db = (repo / str(cfg["analysis"]["input_db_path"])).resolve()
    manifest_path = Path(__file__).resolve().parent / "manifests" / f"tick_jobs_cycle_006__{cfg['symbol']}.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Missing manifest: {manifest_path}. Run build_manifest_cycle_006.py first."
        )
    manifest = _load_manifest(manifest_path)

    jobs = [j for j in (manifest.get("jobs") or []) if isinstance(j, dict)]
    job_ids = [str(j["job_id"]) for j in jobs if j.get("job_id")]
    if not job_ids:
        raise RuntimeError("No job_ids in manifest.")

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
    con.execute(
        """
        CREATE OR REPLACE TABLE bars_ret AS
        SELECT
          *,
          (mid / lag(mid, 1) OVER w) - 1.0 AS ret_1s,
          (mid / lag(mid, 5) OVER w) - 1.0 AS ret_5s,
          (mid / lag(mid, 60) OVER w) - 1.0 AS ret_60s
        FROM bars_outcomes
        WINDOW w AS (PARTITION BY job_id, day ORDER BY ts)
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE bars_feat AS
        SELECT
          *,
          sqrt(avg(pow(ret_1s, 2)) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW)) * 10000.0
            AS rv_60s_bps,
          sqrt(avg(pow(ret_1s, 2)) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 599 PRECEDING AND CURRENT ROW)) * 10000.0
            AS rv_600s_bps,
          sum(tick_count) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 9 PRECEDING AND CURRENT ROW) AS ticks_10s,
          sum(tick_count) OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS ticks_60s,
          (abs(sum(CASE WHEN ret_1s > 0 THEN 1 WHEN ret_1s < 0 THEN -1 ELSE 0 END)
             OVER (PARTITION BY job_id, day ORDER BY ts ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)) / 30.0) AS persistence_30s
        FROM bars_ret
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 3) Thresholds per fold (train only)
    # ------------------------------------------------------------------------------------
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

    con.execute(
        """
        CREATE OR REPLACE TABLE thresholds_micro AS
        SELECT
          fj.fold_id,
          approx_quantile(b.spread_pct, 0.95) AS spread_pct_q95,
          approx_quantile(b.ticks_10s, 0.05) AS ticks10_q05
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        WHERE fj.split='train' AND b.mid IS NOT NULL
        GROUP BY 1
        """.strip()
    )

    # Track A bins: quantiles of persistence + rv (train only).
    con.execute(
        """
        CREATE OR REPLACE TABLE thresholds_regime AS
        SELECT
          fj.fold_id,
          approx_quantile(b.persistence_30s, 0.25) AS p25_persist,
          approx_quantile(b.persistence_30s, 0.50) AS p50_persist,
          approx_quantile(b.persistence_30s, 0.75) AS p75_persist,
          approx_quantile(b.rv_60s_bps, 0.25) AS p25_rv,
          approx_quantile(b.rv_60s_bps, 0.50) AS p50_rv,
          approx_quantile(b.rv_60s_bps, 0.75) AS p75_rv
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        WHERE fj.split='train' AND b.staleness_s = 0 AND b.mid IS NOT NULL
        GROUP BY 1
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 4) Opportunities (events) — logged regardless of trading
    # ------------------------------------------------------------------------------------
    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_move AS
        WITH base AS (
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
            (b.spread_pct >= tmicro.spread_pct_q95 OR b.ticks_10s <= tmicro.ticks10_q05 OR b.staleness_s > ?) AS stress_at_entry,
            lag(abs(b.ret_5s) * 10000.0 >= tmove.q80) OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_cond,
            (abs(b.ret_5s) * 10000.0 >= tmove.q80) AS cond
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_move tmove ON tmove.fold_id = fj.fold_id
          JOIN thresholds_micro tmicro ON tmicro.fold_id = fj.fold_id
          WHERE b.mid IS NOT NULL AND b.mid_f_{max_h} IS NOT NULL
        ),
        trig AS (
          SELECT *
          FROM base
          WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        )
        SELECT
          fold_id,
          split,
          job_id,
          day,
          ts,
          'move_5s_cross' AS family,
          CASE
            WHEN move5_bps >= (SELECT q99 FROM thresholds_move WHERE fold_id=trig.fold_id) THEN 'extreme'
            WHEN move5_bps >= (SELECT q95 FROM thresholds_move WHERE fold_id=trig.fold_id) THEN 'high'
            WHEN move5_bps >= (SELECT q80 FROM thresholds_move WHERE fold_id=trig.fold_id) THEN 'medium'
            WHEN move5_bps >= (SELECT q50 FROM thresholds_move WHERE fold_id=trig.fold_id) THEN 'small'
            ELSE 'none'
          END AS bucket,
          move_sign,
          entry_is_fresh,
          entry_spread_ok,
          stress_at_entry
        FROM trig
        """.strip(),
        [qfresh_s, spread_ok_pct, qfresh_s],
    )

    # Expand move opportunities into direction policies: fade and follow.
    con.execute(
        """
        CREATE OR REPLACE TABLE opp_move_dir AS
        SELECT
          fold_id, split, job_id, day, ts, family, bucket,
          'fade' AS direction_policy,
          (-1 * move_sign) AS direction,
          entry_is_fresh, entry_spread_ok, stress_at_entry
        FROM opp_move
        UNION ALL
        SELECT
          fold_id, split, job_id, day, ts, family, bucket,
          'follow' AS direction_policy,
          (1 * move_sign) AS direction,
          entry_is_fresh, entry_spread_ok, stress_at_entry
        FROM opp_move
        """.strip()
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_vol AS
        WITH base AS (
          SELECT
            fj.fold_id,
            fj.split,
            b.job_id,
            b.day,
            b.ts,
            CASE WHEN b.rv_600s_bps > 0 THEN (b.rv_60s_bps / b.rv_600s_bps) ELSE NULL END AS vol_ratio,
            (b.staleness_s <= ?) AS entry_is_fresh,
            (b.spread_pct <= ?) AS entry_spread_ok,
            (b.spread_pct >= tmicro.spread_pct_q95 OR b.ticks_10s <= tmicro.ticks10_q05 OR b.staleness_s > ?) AS stress_at_entry,
            lag(CASE WHEN b.rv_600s_bps > 0 THEN (b.rv_60s_bps / b.rv_600s_bps) >= tvol.q95_ratio ELSE NULL END)
              OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_cond,
            (CASE WHEN b.rv_600s_bps > 0 THEN (b.rv_60s_bps / b.rv_600s_bps) >= tvol.q95_ratio ELSE FALSE END) AS cond
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_vol tvol ON tvol.fold_id = fj.fold_id
          JOIN thresholds_micro tmicro ON tmicro.fold_id = fj.fold_id
          WHERE b.mid IS NOT NULL AND b.mid_f_{max_h} IS NOT NULL
        )
        SELECT
          fold_id, split, job_id, day, ts,
          'vol_spike' AS family,
          'spike' AS bucket,
          entry_is_fresh, entry_spread_ok, stress_at_entry
        FROM base
        WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        """.strip(),
        [qfresh_s, spread_ok_pct, qfresh_s],
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE opp_micro AS
        WITH base AS (
          SELECT
            fj.fold_id,
            fj.split,
            b.job_id,
            b.day,
            b.ts,
            (b.spread_pct >= tmicro.spread_pct_q95 OR b.ticks_10s <= tmicro.ticks10_q05 OR b.staleness_s > ?) AS stress,
            lag((b.spread_pct >= tmicro.spread_pct_q95 OR b.ticks_10s <= tmicro.ticks10_q05 OR b.staleness_s > ?))
              OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_stress,
            (b.staleness_s <= ?) AS entry_is_fresh,
            (b.spread_pct <= ?) AS entry_spread_ok
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_micro tmicro ON tmicro.fold_id = fj.fold_id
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
          entry_is_fresh,
          entry_spread_ok,
          stress AS stress_at_entry
        FROM base
        WHERE (stress AND (prev_stress IS NULL OR NOT prev_stress)) OR ((NOT stress) AND prev_stress)
        """.strip(),
        [qfresh_s, qfresh_s, qfresh_s, spread_ok_pct],
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE opportunities AS
        SELECT fold_id, split, job_id, day, ts, family, bucket, direction_policy, direction, entry_is_fresh, entry_spread_ok, stress_at_entry
        FROM opp_move_dir
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 'long' AS direction_policy, 1 AS direction, entry_is_fresh, entry_spread_ok, stress_at_entry FROM opp_vol
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 'short' AS direction_policy, -1 AS direction, entry_is_fresh, entry_spread_ok, stress_at_entry FROM opp_vol
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 'long' AS direction_policy, 1 AS direction, entry_is_fresh, entry_spread_ok, stress_at_entry FROM opp_micro
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 'short' AS direction_policy, -1 AS direction, entry_is_fresh, entry_spread_ok, stress_at_entry FROM opp_micro
        """.strip()
    )

    # ------------------------------------------------------------------------------------
    # 5) Outcomes long-form with quote-quality stratification
    # ------------------------------------------------------------------------------------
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

    # ------------------------------------------------------------------------------------
    # 6) Cost floor curve (quoted) + edge budget math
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

    con.execute(
        """
        CREATE OR REPLACE TABLE best_mid_edge_by_horizon AS
        WITH train_mid AS (
          SELECT
            horizon_s,
            max(xev_bps) AS best_mid_edge_bps
          FROM xev_by_fold
          WHERE split='train' AND cost_layer='mid'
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
    # 7) Null models (bounded contexts)
    # ------------------------------------------------------------------------------------
    # Contexts are bounded on purpose (fast falsification): move_5s_cross {medium,high} × {fade,follow},
    # quoted layer, tradable quotes only.
    null_horizons = [h for h in [60, 180, 900] if h in horizons]
    null_contexts = [(fam, buc, pol) for fam in ["move_5s_cross"] for buc in ["medium", "high"] for pol in ["fade", "follow"]]

    perm_iters = int(null_cfg["permutation_iters"])
    bb_iters = int(null_cfg["block_bootstrap_iters"])
    bb_block = int(null_cfg["block_size"])
    time_shift_iters = int(null_cfg["time_shift_iters"])
    jitter_iters = int(null_cfg["jitter_iters"])
    jitter_seconds = [int(x) for x in null_cfg["jitter_seconds"]]

    # Prepare idx mapping for microstructure-consistent nulls (time-shift / jitter).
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
          o.direction_policy,
          o.direction,
          i.idx
        FROM opportunities o
        JOIN bars_idx i USING (job_id, day, ts)
        WHERE o.split='test'
        """.strip()
    )

    null_results: dict[str, Any] = {
        "contexts": [
            {"family": fam, "bucket": buc, "direction_policy": pol, "horizons": null_horizons}
            for (fam, buc, pol) in null_contexts
        ],
        "permutation": [],
        "block_bootstrap": [],
        "time_shift": [],
        "jitter": [],
        "notes": [
            "Nulls evaluated on bounded context set: quoted layer, test split, fresh quotes only for time-shift/jitter (staleness==0 enforced).",
            "Permutation/bootstrap operate on per-opportunity pnl samples (ordered by ts for block bootstrap).",
        ],
    }

    # Observed means and raw pnl series for permutation/bootstrap.
    for fid in range(len(folds)):
        for fam, buc, pol in null_contexts:
            for h in null_horizons:
                y = _fetch_floats(
                    con,
                    """
                    SELECT pnl_bps
                    FROM opp_outcomes_long
                    WHERE fold_id=? AND split='test'
                      AND family=? AND bucket=? AND direction_policy=?
                      AND cost_layer='quoted'
                      AND quote_quality='fresh_fresh' AND spread_quality='spread_ok'
                      AND horizon_s=?
                    ORDER BY day, horizon_s
                    """.strip(),
                    [fid, fam, buc, pol, h],
                )
                if not y:
                    continue
                obs = _mean(y)
                perm = _permutation_null_means(y, iters=perm_iters, rng=rng)
                bb = _block_bootstrap_null_means(y, iters=bb_iters, block_size=bb_block, rng=rng)
                null_results["permutation"].append(
                    {
                        "fold_id": fid,
                        "family": fam,
                        "bucket": buc,
                        "direction_policy": pol,
                        "horizon_s": h,
                        "observed_xev_bps": obs,
                        "n": len(y),
                        "iters": len(perm),
                        "pctl": _percentile(obs, perm),
                        "p_two_sided": _two_sided_p_value(obs, perm),
                    }
                )
                null_results["block_bootstrap"].append(
                    {
                        "fold_id": fid,
                        "family": fam,
                        "bucket": buc,
                        "direction_policy": pol,
                        "horizon_s": h,
                        "observed_xev_bps": obs,
                        "n": len(y),
                        "iters": len(bb),
                        "block_size": bb_block,
                        "pctl": _percentile(obs, bb),
                        "p_two_sided": _two_sided_p_value(obs, bb),
                    }
                )

    # TIME-SHIFT null (circular shift by idx offset within each day).
    opp_cache: dict[tuple[int, str, str, str], list[tuple[Any, int, int]]] = {}
    for h in null_horizons:
        # Cache per horizon (not global): reduces repeated large prefetches across contexts while keeping memory bounded.
        pnl_cache_for_h: dict[int, tuple[dict[Any, int], dict[Any, list[tuple[float, float] | None]]]] = {}
        for fam, buc, pol in null_contexts:
            for fid in range(len(folds)):
                opp_key = (fid, fam, buc, pol)
                opp_rows = opp_cache.get(opp_key)
                if opp_rows is None:
                    opp_rows = _prefetch_opp_test_idx(
                        con, fold_id=fid, family=fam, bucket=buc, direction_policy=pol
                    )
                    opp_cache[opp_key] = opp_rows
                if not opp_rows:
                    continue

                cached = pnl_cache_for_h.get(fid)
                if cached is None:
                    cached = _prefetch_pnl_by_day_idx(con, fold_id=fid, horizon_s=h)
                    pnl_cache_for_h[fid] = cached
                day_n, pnl_by_day = cached

                null_means: list[float] = []
                for _ in range(time_shift_iters):
                    offsets = {d: rng.randrange(0, int(n)) for (d, n) in day_n.items() if int(n) > 0}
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
                        arr = pnl_by_day.get(d) if pnl_by_day is not None else None
                        if not arr or shifted < 0 or shifted >= len(arr):
                            continue
                        row = arr[shifted]
                        if row is None:
                            continue
                        pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                        pnl_sum += pnl
                        pnl_n += 1
                    if pnl_n > 0:
                        null_means.append(pnl_sum / pnl_n)

                obs = con.execute(
                    """
                    SELECT avg(pnl_bps) AS xev_bps, count(*)::INTEGER AS n
                    FROM opp_outcomes_long
                    WHERE fold_id=? AND split='test'
                      AND family=? AND bucket=? AND direction_policy=?
                      AND cost_layer='quoted'
                      AND quote_quality='fresh_fresh' AND spread_quality='spread_ok'
                      AND horizon_s=?
                    """.strip(),
                    [fid, fam, buc, pol, h],
                ).fetchone()
                if not obs or obs[0] is None:
                    continue
                obs_x, obs_n = float(obs[0]), int(obs[1])
                null_results["time_shift"].append(
                    {
                        "fold_id": fid,
                        "family": fam,
                        "bucket": buc,
                        "direction_policy": pol,
                        "horizon_s": h,
                        "observed_xev_bps": obs_x,
                        "n": obs_n,
                        "iters": len(null_means),
                        "pctl": _percentile(obs_x, null_means),
                    }
                )

    # JITTER null (±J seconds) — shift idx by ±J (clipped).
    for h in null_horizons:
        pnl_cache_for_h: dict[int, tuple[dict[Any, int], dict[Any, list[tuple[float, float] | None]]]] = {}
        for J in jitter_seconds:
            for fam, buc, pol in null_contexts:
                for fid in range(len(folds)):
                    opp_key = (fid, fam, buc, pol)
                    opp_rows = opp_cache.get(opp_key)
                    if opp_rows is None:
                        opp_rows = _prefetch_opp_test_idx(
                            con, fold_id=fid, family=fam, bucket=buc, direction_policy=pol
                        )
                        opp_cache[opp_key] = opp_rows
                    if not opp_rows:
                        continue

                    cached = pnl_cache_for_h.get(fid)
                    if cached is None:
                        cached = _prefetch_pnl_by_day_idx(con, fold_id=fid, horizon_s=h)
                        pnl_cache_for_h[fid] = cached
                    day_n, pnl_by_day = cached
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
                            arr = pnl_by_day.get(d) if pnl_by_day is not None else None
                            if not arr or shifted < 0 or shifted >= len(arr):
                                continue
                            row = arr[shifted]
                            if row is None:
                                continue
                            pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                            pnl_sum += pnl
                            pnl_n += 1
                        if pnl_n > 0:
                            null_means.append(pnl_sum / pnl_n)

                    obs = con.execute(
                        """
                        SELECT avg(pnl_bps) AS xev_bps, count(*)::INTEGER AS n
                        FROM opp_outcomes_long
                        WHERE fold_id=? AND split='test'
                          AND family=? AND bucket=? AND direction_policy=?
                          AND cost_layer='quoted'
                          AND quote_quality='fresh_fresh' AND spread_quality='spread_ok'
                          AND horizon_s=?
                        """.strip(),
                        [fid, fam, buc, pol, h],
                    ).fetchone()
                    if not obs or obs[0] is None:
                        continue
                    obs_x, obs_n = float(obs[0]), int(obs[1])
                    null_results["jitter"].append(
                        {
                            "fold_id": fid,
                            "family": fam,
                            "bucket": buc,
                            "direction_policy": pol,
                            "horizon_s": h,
                            "jitter_s": J,
                            "observed_xev_bps": obs_x,
                            "n": obs_n,
                            "iters": len(null_means),
                            "pctl": _percentile(obs_x, null_means),
                        }
                    )

    (out_dir / "null_tests.json").write_text(
        json.dumps(null_results, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    # ------------------------------------------------------------------------------------
    # 8) Track A (regime bins): persistence × rv quartiles
    # ------------------------------------------------------------------------------------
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

    # ------------------------------------------------------------------------------------
    # 9) Track C (event sequences, length 3) — bucketed move + stress state
    # ------------------------------------------------------------------------------------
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

    # Export top sequences by support on test, quoted, 60s horizon (diagnostic).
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

    # ------------------------------------------------------------------------------------
    # 10) Track B (continuous conditioning): 1D kernel regression on move5_bps (train), evaluate test deciles
    # ------------------------------------------------------------------------------------
    # Decision: bounded (move_5s_cross only, quoted, tradable quotes) to keep runtime predictable.
    trackb: dict[str, Any] = {"note": "1D kernel regression on move5_bps using train split; evaluate test deciles.", "runs": []}
    for h in [60, 180]:
        if h not in horizons:
            continue
        # Pull train samples.
        train = con.execute(
            """
            SELECT of.move5_bps, ol.pnl_bps
            FROM opp_features of
            JOIN opp_outcomes_long ol USING (fold_id, split, family, bucket, direction_policy, direction, stress_at_entry, day, horizon_s, cost_layer, quote_quality, spread_quality)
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

        # Grid over x for a smooth f(x).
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

        # Score test points by nearest grid point.
        test = con.execute(
            """
            SELECT of.move5_bps, ol.pnl_bps
            FROM opp_features of
            JOIN opp_outcomes_long ol USING (fold_id, split, family, bucket, direction_policy, direction, stress_at_entry, day, horizon_s, cost_layer, quote_quality, spread_quality)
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
            # grid is sorted (quantile grid).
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
            # pick closer of lo and lo-1
            return lo if abs(grid[lo] - x0) <= abs(grid[lo - 1] - x0) else lo - 1

        scored = []
        for x0, y0 in test:
            gi = nearest_idx(float(x0))
            scored.append((float(f_grid[gi]), float(y0)))
        scored.sort(key=lambda t: t[0])
        # Deciles by predicted score.
        bins = []
        for i in range(10):
            a = int(i * len(scored) / 10)
            b = int((i + 1) * len(scored) / 10)
            part = scored[a:b]
            if not part:
                continue
            pred_mean = _mean([p for p, _ in part])
            realized_mean = _mean([y for _, y in part])
            bins.append({"decile": i, "n": len(part), "pred_mean": pred_mean, "realized_xev_bps": realized_mean})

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

    # ------------------------------------------------------------------------------------
    # 11) Branch E (gating): avoided-loss improvement vs baseline (move_5s_cross fade, quoted)
    # ------------------------------------------------------------------------------------
    # Baseline = trade-all opportunities under move_5s_cross fade, quoted layer, all quote qualities.
    # Gate candidates: stress_on gate, quote-quality gate, both.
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
          -- gating predicates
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
            avg(pnl_bps) AS baseline_xev_bps,
            approx_quantile(pnl_bps, 0.05) AS baseline_es5_proxy_bps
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

    # ------------------------------------------------------------------------------------
    # 12) Report + decision templates
    # ------------------------------------------------------------------------------------
    report: list[str] = []
    report.append("# cycle_006 — Run report (tick-only xEV + nulls + track competition)\n\n")
    report.append("## Inputs\n")
    report.append(f"- manifest: `{manifest_path}`\n")
    report.append(f"- symbol: `{cfg['symbol']}`\n")
    report.append(f"- days in manifest: {len(job_ids)}\n")
    report.append(f"- horizons_s: {horizons}\n")
    report.append(f"- quote quality: qfresh_s={qfresh_s}, spread_ok_pct={spread_ok_pct}\n")
    report.append(f"- walk-forward: train={train_days}, test={test_days}, step={step_days}, embargo_s={embargo_s}\n")
    report.append("\n## Outputs\n")
    report.append("- `out/xev_by_fold.csv`\n")
    report.append("- `out/xev_by_regime.csv` (Track A)\n")
    report.append("- `out/xev_by_seq3_top300_test_60s_quoted.csv` (Track C diagnostic)\n")
    report.append("- `out/trackB_continuous_kernel.json` (Track B)\n")
    report.append("- `out/cost_floor_by_horizon.csv`\n")
    report.append("- `out/edge_budget_by_horizon.csv`\n")
    report.append("- `out/null_tests.json`\n")
    report.append("- `out/gating_summary.csv` (Branch E)\n")
    (out_dir / "report.md").write_text("".join(report), encoding="utf-8")

    decision: list[str] = []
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

