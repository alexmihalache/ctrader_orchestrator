from __future__ import annotations

import json
import math
import os
import random
import time
from dataclasses import dataclass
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


def _now() -> float:
    return time.time()


def _log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[cycle_007][{ts}] {msg}", flush=True)


@dataclass(frozen=True)
class _Stage:
    name: str
    t0: float


def _stage(name: str) -> _Stage:
    _log(f"START {name}")
    return _Stage(name=name, t0=_now())


def _end(stage: _Stage) -> None:
    dt = _now() - stage.t0
    _log(f"DONE  {stage.name} ({dt:.1f}s)")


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


def _percentile(obs: float, null: list[float]) -> float | None:
    if not null or math.isnan(obs):
        return None
    return float(sum(1 for v in null if v <= obs) / len(null))


def _two_sided_p_value(observed: float, null: list[float]) -> float | None:
    if not null or math.isnan(observed):
        return None
    ge = sum(1 for v in null if abs(v) >= abs(observed))
    return float((ge + 1) / (len(null) + 1))


def _prefetch_pnl_by_day_idx(
    con: duckdb.DuckDBPyConnection, *, fold_id: int, horizon_s: int
) -> tuple[dict[Any, int], dict[Any, list[tuple[float, float] | None]]]:
    # Per (fold_id, horizon): in-memory lookup for pnl_by_idx_{h}. Scope is the fold's 5 test days.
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


def main() -> int:
    repo = _repo_root()
    cfg = _load_cfg()

    out_dir = Path(__file__).resolve().parent / "out"
    _ensure_dir(out_dir)
    out_db = out_dir / "cycle_007.duckdb"

    manifest_path = Path(__file__).resolve().parent / "manifests" / f"tick_jobs_cycle_007__{cfg['symbol']}.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Missing manifest: {manifest_path}. Run build_manifest_cycle_007.py first."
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

    cycle7 = dict(cfg.get("cycle_007") or {})
    cand_cfg = dict(cycle7.get("candidate_selection") or {})
    micro_top_k = int(cand_cfg.get("microstress_top_k", 10))
    min_support_n = int(cand_cfg.get("min_support_n", 500))
    cand_horizons = [int(x) for x in cand_cfg.get("candidate_horizons_seconds", [900, 1800, 3600])]

    src_db = (repo / str(cfg["analysis"]["input_db_path"])).resolve()

    _log(f"db_in={src_db}")
    _log(f"db_out={out_db}")
    _log(f"symbol={cfg['symbol']} days={len(job_ids)} horizons={horizons}")
    _log(f"walk_forward train={train_days} test={test_days} step={step_days} embargo_s={embargo_s}")
    _log(f"entry-only qfresh_s={qfresh_s} spread_ok_pct={spread_ok_pct}")

    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")
    con.execute(f"ATTACH '{_sql_escape_path(src_db)}' AS src (READ_ONLY);")

    # ------------------------------------------------------------------------------------
    # 0) Build job/day table and walk-forward folds
    # ------------------------------------------------------------------------------------
    st = _stage("folds")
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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 1) Build 1s bars with forward-fill quotes + staleness, and compute spread percentile per day.
    # ------------------------------------------------------------------------------------
    st = _stage("bars_1s + staleness + leads")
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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 2) Features for opportunity families
    # ------------------------------------------------------------------------------------
    st = _stage("features")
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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 3) Thresholds per fold (train only)
    # ------------------------------------------------------------------------------------
    st = _stage("thresholds")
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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 4) Opportunities (events) — logged regardless of trading
    # ------------------------------------------------------------------------------------
    st = _stage("opportunities")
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
        )
        SELECT
          fold_id,
          split,
          job_id,
          day,
          ts,
          'move_5s_cross' AS family,
          CASE
            WHEN move5_bps >= (SELECT q99 FROM thresholds_move WHERE fold_id=base.fold_id) THEN 'extreme'
            WHEN move5_bps >= (SELECT q95 FROM thresholds_move WHERE fold_id=base.fold_id) THEN 'high'
            WHEN move5_bps >= (SELECT q80 FROM thresholds_move WHERE fold_id=base.fold_id) THEN 'medium'
            WHEN move5_bps >= (SELECT q50 FROM thresholds_move WHERE fold_id=base.fold_id) THEN 'small'
            ELSE 'none'
          END AS bucket,
          move_sign,
          entry_is_fresh,
          entry_spread_ok,
          stress_at_entry
        FROM base
        WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        """.strip(),
        [qfresh_s, spread_ok_pct, qfresh_s],
    )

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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 5) Outcomes long-form (ENTRY-ONLY quote_quality/spread_quality) + exit diagnostics
    # ------------------------------------------------------------------------------------
    st = _stage("opp_outcomes_long (entry-only labels)")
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
              CASE WHEN o.entry_is_fresh THEN 'fresh_fresh' ELSE 'stale_involved' END AS quote_quality,
              CASE WHEN o.entry_spread_ok THEN 'spread_ok' ELSE 'spread_wide' END AS spread_quality,
              b.staleness_f_{h} AS exit_quote_age_s,
              b.spread_pct_f_{h} AS exit_spread_pct,
              (b.staleness_f_{h} <= {qfresh_s}) AS exit_is_fresh,
              (b.spread_pct_f_{h} <= {spread_ok_pct}) AS exit_spread_ok,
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
              CASE WHEN o.entry_is_fresh THEN 'fresh_fresh' ELSE 'stale_involved' END AS quote_quality,
              CASE WHEN o.entry_spread_ok THEN 'spread_ok' ELSE 'spread_wide' END AS spread_quality,
              b.staleness_f_{h} AS exit_quote_age_s,
              b.spread_pct_f_{h} AS exit_spread_pct,
              (b.staleness_f_{h} <= {qfresh_s}) AS exit_is_fresh,
              (b.spread_pct_f_{h} <= {spread_ok_pct}) AS exit_spread_ok,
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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 6) Track A (regime bins) + xEV by regime
    # ------------------------------------------------------------------------------------
    st = _stage("Track A (regime bins)")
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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 7) Track C (seq3 diagnostic)
    # ------------------------------------------------------------------------------------
    st = _stage("Track C (seq3 diagnostic)")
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
    _end(st)

    # ------------------------------------------------------------------------------------
    # 8) Track B (continuous conditioning) — bounded + heartbeat
    # ------------------------------------------------------------------------------------
    st = _stage("Track B (continuous conditioning)")
    trackb: dict[str, Any] = {"note": "1D kernel regression on move5_bps using train split; evaluate test deciles. Uses subsampling for runtime bounds.", "runs": []}
    for h in [60, 180]:
        if h not in horizons:
            continue
        _log(f"TrackB horizon={h}: pulling train/test samples (may be large)")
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
        if len(train) < 500 or len(test) < 200:
            continue

        # Subsample (deterministic) to bound O(grid * n) runtime.
        sample_rng = random.Random(123456 + h)
        max_train = 50_000
        max_test = 20_000
        if len(train) > max_train:
            train = sample_rng.sample(train, k=max_train)
        if len(test) > max_test:
            test = sample_rng.sample(test, k=max_test)

        xs = [float(a) for a, _ in train]
        ys = [float(b) for _, b in train]

        xs_sorted = sorted(xs)
        q25 = xs_sorted[int(0.25 * (len(xs_sorted) - 1))]
        q75 = xs_sorted[int(0.75 * (len(xs_sorted) - 1))]
        iqr = max(1e-9, q75 - q25)
        bw = float(iqr / 10.0)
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

        _log(f"TrackB horizon={h}: fitting kernel grid (n_train={len(xs)}, grid=50)")
        f_grid = [f(g) for g in grid]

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
            bins.append(
                {
                    "decile": i,
                    "n": len(part),
                    "pred_mean": _mean([p for p, _ in part]),
                    "realized_xev_bps": _mean([y for _, y in part]),
                }
            )

        trackb["runs"].append(
            {
                "horizon_s": h,
                "train_n_used": len(train),
                "test_n_used": len(test),
                "bandwidth": bw,
                "grid_n": len(grid),
                "deciles": bins,
            }
        )
    (out_dir / "trackB_continuous_kernel.json").write_text(
        json.dumps(trackb, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _end(st)

    # ------------------------------------------------------------------------------------
    # 9) Entry-only gating evaluation (deliverable)
    # ------------------------------------------------------------------------------------
    st = _stage("entry-only gating scoring")
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_eval_entry AS
        SELECT
          fold_id,
          split,
          job_id,
          day,
          ts,
          horizon_s,
          pnl_bps,
          quote_quality,
          spread_quality,
          stress_at_entry,
          -- entry-only gating predicates
          (quote_quality='stale_involved') AS gate_entry_quote_bad,
          (spread_quality='spread_wide') AS gate_entry_spread_wide,
          (stress_at_entry) AS gate_entry_stress_on,
          (stress_at_entry OR quote_quality='stale_involved' OR spread_quality='spread_wide') AS gate_entry_combo
        FROM opp_outcomes_long
        WHERE family='move_5s_cross' AND direction_policy='fade' AND cost_layer='quoted'
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gating_entry_summary AS
        WITH base AS (
          SELECT
            fold_id, split, horizon_s,
            count(*)::INTEGER AS n,
            avg(pnl_bps) AS baseline_xev_bps
          FROM gating_eval_entry
          GROUP BY 1,2,3
        ),
        gate AS (
          SELECT
            fold_id, split, horizon_s,
            'entry_quote_bad' AS gate_id,
            avg(CASE WHEN gate_entry_quote_bad THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
            sum(CASE WHEN gate_entry_quote_bad THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            fold_id, split, horizon_s,
            'entry_spread_wide' AS gate_id,
            avg(CASE WHEN gate_entry_spread_wide THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
            sum(CASE WHEN gate_entry_spread_wide THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            fold_id, split, horizon_s,
            'entry_stress_on' AS gate_id,
            avg(CASE WHEN gate_entry_stress_on THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
            sum(CASE WHEN gate_entry_stress_on THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            fold_id, split, horizon_s,
            'entry_combo' AS gate_id,
            avg(CASE WHEN gate_entry_combo THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
            sum(CASE WHEN gate_entry_combo THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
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
        COPY (SELECT * FROM gating_entry_summary)
        TO '{_sql_escape_path(out_dir / "gating_entry_summary.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE gating_entry_daily AS
        WITH base AS (
          SELECT
            day, split, horizon_s,
            avg(pnl_bps) AS baseline_mean
          FROM gating_eval_entry
          GROUP BY 1,2,3
        ),
        gates AS (
          SELECT
            day, split, horizon_s, 'entry_quote_bad' AS gate_id,
            avg(CASE WHEN gate_entry_quote_bad THEN 0.0 ELSE pnl_bps END) AS gated_mean,
            sum(CASE WHEN gate_entry_quote_bad THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            day, split, horizon_s, 'entry_spread_wide' AS gate_id,
            avg(CASE WHEN gate_entry_spread_wide THEN 0.0 ELSE pnl_bps END) AS gated_mean,
            sum(CASE WHEN gate_entry_spread_wide THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            day, split, horizon_s, 'entry_stress_on' AS gate_id,
            avg(CASE WHEN gate_entry_stress_on THEN 0.0 ELSE pnl_bps END) AS gated_mean,
            sum(CASE WHEN gate_entry_stress_on THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
          GROUP BY 1,2,3
          UNION ALL
          SELECT
            day, split, horizon_s, 'entry_combo' AS gate_id,
            avg(CASE WHEN gate_entry_combo THEN 0.0 ELSE pnl_bps END) AS gated_mean,
            sum(CASE WHEN gate_entry_combo THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry
          GROUP BY 1,2,3
        )
        SELECT
          g.day,
          g.split,
          g.horizon_s,
          g.gate_id,
          b.baseline_mean AS baseline_xev_bps,
          g.gated_mean AS gated_xev_bps,
          (g.gated_mean - b.baseline_mean) AS improvement_bps,
          g.retained_frac
        FROM gates g
        JOIN base b USING (day, split, horizon_s)
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_entry_stability AS
        SELECT
          split,
          horizon_s,
          gate_id,
          count(*)::INTEGER AS n_days,
          avg(improvement_bps) AS mean_improvement_bps,
          avg(retained_frac) AS mean_retained_frac,
          sum(CASE WHEN improvement_bps > 0 THEN 1 ELSE 0 END)::DOUBLE / count(*)::DOUBLE AS frac_days_improved
        FROM gating_entry_daily
        GROUP BY 1,2,3
        ORDER BY split, horizon_s, gate_id
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM gating_entry_stability)
        TO '{_sql_escape_path(out_dir / "gating_entry_stability.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )

    # Tail (ES5) evaluation on baseline vs gated streams.
    con.execute(
        """
        CREATE OR REPLACE TABLE gating_entry_tail AS
        WITH base_q AS (
          SELECT split, horizon_s, quantile_cont(pnl_bps, 0.05) AS q05
          FROM gating_eval_entry
          GROUP BY 1,2
        ),
        base_es AS (
          SELECT g.split, g.horizon_s, avg(g.pnl_bps) AS es5_mean
          FROM gating_eval_entry g
          JOIN base_q q USING (split, horizon_s)
          WHERE g.pnl_bps <= q.q05
          GROUP BY 1,2
        ),
        gated_stream AS (
          SELECT split, horizon_s, 'entry_quote_bad' AS gate_id,
                 CASE WHEN gate_entry_quote_bad THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
          UNION ALL
          SELECT split, horizon_s, 'entry_spread_wide' AS gate_id,
                 CASE WHEN gate_entry_spread_wide THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
          UNION ALL
          SELECT split, horizon_s, 'entry_stress_on' AS gate_id,
                 CASE WHEN gate_entry_stress_on THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
          UNION ALL
          SELECT split, horizon_s, 'entry_combo' AS gate_id,
                 CASE WHEN gate_entry_combo THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
        ),
        gated_q AS (
          SELECT split, horizon_s, gate_id, quantile_cont(pnl, 0.05) AS q05
          FROM gated_stream
          GROUP BY 1,2,3
        ),
        gated_es AS (
          SELECT s.split, s.horizon_s, s.gate_id, avg(s.pnl) AS es5_mean
          FROM gated_stream s
          JOIN gated_q q USING (split, horizon_s, gate_id)
          WHERE s.pnl <= q.q05
          GROUP BY 1,2,3
        ),
        base_mean AS (
          SELECT split, horizon_s, avg(pnl_bps) AS mean_bps
          FROM gating_eval_entry
          GROUP BY 1,2
        ),
        gated_mean AS (
          SELECT split, horizon_s, gate_id, avg(pnl) AS mean_bps
          FROM gated_stream
          GROUP BY 1,2,3
        )
        SELECT
          bm.split,
          bm.horizon_s,
          gm.gate_id,
          bm.mean_bps AS baseline_mean_bps,
          gm.mean_bps AS gated_mean_bps,
          (gm.mean_bps - bm.mean_bps) AS improvement_mean_bps,
          be.es5_mean AS baseline_es5_mean_bps,
          ge.es5_mean AS gated_es5_mean_bps,
          (ge.es5_mean - be.es5_mean) AS improvement_es5_bps
        FROM base_mean bm
        JOIN base_es be USING (split, horizon_s)
        JOIN gated_mean gm USING (split, horizon_s)
        JOIN gated_es ge USING (split, horizon_s, gate_id)
        ORDER BY 1,2,3
        """.strip()
    )
    con.execute(
        f"""
        COPY (SELECT * FROM gating_entry_tail)
        TO '{_sql_escape_path(out_dir / "gating_entry_tail.csv")}' (HEADER, DELIMITER ',')
        """.strip()
    )
    _end(st)

    # ------------------------------------------------------------------------------------
    # 10) Candidate selection (TRAIN-only for microstress pockets)
    # ------------------------------------------------------------------------------------
    st = _stage("candidate selection")
    # Candidate set A: fixed pocket.
    candidates: list[dict[str, Any]] = []
    for h in [1800, 3600]:
        if h not in horizons:
            continue
        candidates.append(
            {
                "candidate_id": f"A_move_extreme_follow_{h}",
                "family": "move_5s_cross",
                "bucket": "extreme",
                "direction_policy": "follow",
                "horizon_s": h,
                "persist_bin": None,
                "rv_bin": None,
                "selection": {"type": "fixed", "source": "cycle_006 best-pocket retest"},
            }
        )

    # Candidate set B: top-K microstress regime pockets from TRAIN only.
    train_rows = con.execute(
        """
        SELECT
          bucket,
          direction_policy,
          persist_bin,
          rv_bin,
          horizon_s,
          avg(xev_bps) AS train_xev_bps,
          sum(n)::BIGINT AS n
        FROM xev_by_regime
        WHERE split='train'
          AND family='microstress'
          AND cost_layer='quoted'
          AND quote_quality='fresh_fresh'
          AND spread_quality='spread_ok'
          AND horizon_s IN (SELECT * FROM UNNEST(?))
        GROUP BY 1,2,3,4,5
        HAVING sum(n) >= ?
        ORDER BY train_xev_bps DESC
        LIMIT ?
        """.strip(),
        [cand_horizons, min_support_n, micro_top_k],
    ).fetchall()

    for i, (bucket, direction_policy, persist_bin, rv_bin, horizon_s, train_xev_bps, n) in enumerate(train_rows):
        candidates.append(
            {
                "candidate_id": f"B_micro_{i:02d}_{bucket}_{direction_policy}_{persist_bin}_{rv_bin}_{int(horizon_s)}",
                "family": "microstress",
                "bucket": str(bucket),
                "direction_policy": str(direction_policy),
                "horizon_s": int(horizon_s),
                "persist_bin": str(persist_bin),
                "rv_bin": str(rv_bin),
                "selection": {
                    "type": "train_topk",
                    "train_xev_bps": float(train_xev_bps),
                    "train_n": int(n),
                    "constraints": {
                        "cost_layer": "quoted",
                        "quote_quality": "fresh_fresh (entry-only)",
                        "spread_quality": "spread_ok (entry-only)",
                        "min_support_n": min_support_n,
                    },
                },
            }
        )

    # Candidate set C: 2 negative controls (train bottom).
    neg_rows = con.execute(
        """
        SELECT
          bucket,
          direction_policy,
          persist_bin,
          rv_bin,
          horizon_s,
          avg(xev_bps) AS train_xev_bps,
          sum(n)::BIGINT AS n
        FROM xev_by_regime
        WHERE split='train'
          AND family='move_5s_cross'
          AND cost_layer='quoted'
          AND quote_quality='fresh_fresh'
          AND spread_quality='spread_ok'
          AND horizon_s IN (180, 300, 900)
        GROUP BY 1,2,3,4,5
        HAVING sum(n) >= ?
        ORDER BY train_xev_bps ASC
        LIMIT 2
        """.strip(),
        [min_support_n],
    ).fetchall()
    for i, (bucket, direction_policy, persist_bin, rv_bin, horizon_s, train_xev_bps, n) in enumerate(neg_rows):
        candidates.append(
            {
                "candidate_id": f"C_neg_{i:02d}_{bucket}_{direction_policy}_{persist_bin}_{rv_bin}_{int(horizon_s)}",
                "family": "move_5s_cross",
                "bucket": str(bucket),
                "direction_policy": str(direction_policy),
                "horizon_s": int(horizon_s),
                "persist_bin": str(persist_bin) if persist_bin is not None else None,
                "rv_bin": str(rv_bin) if rv_bin is not None else None,
                "selection": {"type": "train_bottom2", "train_xev_bps": float(train_xev_bps), "train_n": int(n)},
            }
        )

    candidate_set = {
        "run_id": str(cfg["run_id"]),
        "symbol": str(cfg["symbol"]),
        "candidate_horizons": sorted({c["horizon_s"] for c in candidates}),
        "microstress_top_k": micro_top_k,
        "min_support_n": min_support_n,
        "candidates": candidates,
    }
    (out_dir / "candidate_set.json").write_text(
        json.dumps(candidate_set, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _log(f"candidates: total={len(candidates)} (A={sum(c['candidate_id'].startswith('A_') for c in candidates)}, B={sum(c['candidate_id'].startswith('B_') for c in candidates)}, C={sum(c['candidate_id'].startswith('C_') for c in candidates)})")
    _end(st)

    # ------------------------------------------------------------------------------------
    # 11) Expanded microstructure-consistent null tests on candidates (per fold test window)
    # ------------------------------------------------------------------------------------
    st = _stage("expanded null tests (time-shift + jitter)")
    time_shift_iters = int(null_cfg["time_shift_iters"])
    jitter_iters = int(null_cfg["jitter_iters"])
    jitter_seconds = [int(x) for x in null_cfg["jitter_seconds"]]
    bb_iters = int(null_cfg["block_bootstrap_iters"])
    bb_block = int(null_cfg["block_size"])

    # Build idx mapping once; used for pnl_by_idx_{h} tables.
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

    # Create pnl_by_idx_{h} for unique candidate horizons only.
    null_horizons = sorted({int(c["horizon_s"]) for c in candidates})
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

    # Build a test-split opportunity index table with regime bins (needed for candidate B).
    con.execute(
        """
        CREATE OR REPLACE TABLE opp_test_idx_ext AS
        SELECT
          o.fold_id,
          o.day,
          o.job_id,
          o.ts,
          o.family,
          o.bucket,
          o.direction_policy,
          o.direction,
          o.stress_at_entry,
          o.persist_bin,
          o.rv_bin,
          i.idx
        FROM opp_regime o
        JOIN bars_idx i USING (job_id, day, ts)
        WHERE o.split='test'
        ORDER BY o.fold_id, o.day, o.ts
        """.strip()
    )

    # Cache per fold/horizon to keep memory bounded and avoid repeated big prefetch.
    pnl_cache: dict[tuple[int, int], tuple[dict[Any, int], dict[Any, list[tuple[float, float] | None]]]] = {}

    def _candidate_rows(fid: int, cand: dict[str, Any]) -> list[tuple[Any, int, int]]:
        fam = cand["family"]
        buc = cand["bucket"]
        pol = cand["direction_policy"]
        persist = cand.get("persist_bin")
        rvb = cand.get("rv_bin")
        if persist is None and rvb is None:
            rows = con.execute(
                """
                SELECT day, idx, direction
                FROM opp_test_idx_ext
                WHERE fold_id=? AND family=? AND bucket=? AND direction_policy=?
                ORDER BY day, idx
                """.strip(),
                [fid, fam, buc, pol],
            ).fetchall()
        else:
            rows = con.execute(
                """
                SELECT day, idx, direction
                FROM opp_test_idx_ext
                WHERE fold_id=? AND family=? AND bucket=? AND direction_policy=? AND persist_bin=? AND rv_bin=?
                ORDER BY day, idx
                """.strip(),
                [fid, fam, buc, pol, persist, rvb],
            ).fetchall()
        out: list[tuple[Any, int, int]] = []
        for d, idx, direction in rows:
            if d is None or idx is None or direction is None:
                continue
            out.append((d, int(idx), int(direction)))
        return out

    null_out: dict[str, Any] = {
        "run_id": str(cfg["run_id"]),
        "symbol": str(cfg["symbol"]),
        "iters": {"time_shift": time_shift_iters, "jitter": jitter_iters, "jitter_seconds": jitter_seconds},
        "candidates": candidates,
        "results": [],
        "notes": [
            "Expanded nulls are computed per fold over that fold's 5 test days (non-overlapping test windows).",
            "Time-shift offsets are sampled independently per day per iteration.",
        ],
    }

    total_tasks = len(folds) * len(candidates)
    done_tasks = 0
    for f in folds:
        fid = int(f["fold_id"])
        _log(f"nulls fold {fid+1}/{len(folds)}: prefetch cache will cover needed horizons")
        for cand_idx, cand in enumerate(candidates):
            done_tasks += 1
            h = int(cand["horizon_s"])
            key = (fid, h)
            cached = pnl_cache.get(key)
            if cached is None:
                cached = _prefetch_pnl_by_day_idx(con, fold_id=fid, horizon_s=h)
                pnl_cache[key] = cached
            day_n, pnl_by_day = cached

            opp_rows = _candidate_rows(fid, cand)
            if not opp_rows:
                continue

            # Observed xEV for this candidate on this fold's test (quoted, entry-only tradability filter).
            # For candidates we enforce entry-only tradability filter (fresh_fresh + spread_ok).
            if cand.get("persist_bin") and cand.get("rv_bin"):
                # opp_outcomes_long does not carry persist/rv bins; those live on opp_regime.
                # Join through opp_regime to filter regime pockets without inventing columns.
                obs_y = _fetch_floats(
                    con,
                    """
                    SELECT ol.pnl_bps
                    FROM opp_outcomes_long ol
                    JOIN opp_regime r
                      ON r.fold_id = ol.fold_id
                     AND r.split = ol.split
                     AND r.job_id = ol.job_id
                     AND r.day = ol.day
                     AND r.ts = ol.ts
                     AND r.family = ol.family
                     AND r.bucket = ol.bucket
                     AND r.direction_policy = ol.direction_policy
                     AND r.direction = ol.direction
                     AND r.stress_at_entry = ol.stress_at_entry
                    WHERE ol.fold_id=? AND ol.split='test'
                      AND ol.family=? AND ol.bucket=? AND ol.direction_policy=?
                      AND r.persist_bin=? AND r.rv_bin=?
                      AND ol.cost_layer='quoted'
                      AND ol.quote_quality='fresh_fresh' AND ol.spread_quality='spread_ok'
                      AND ol.horizon_s=?
                    """.strip(),
                    [
                        fid,
                        cand["family"],
                        cand["bucket"],
                        cand["direction_policy"],
                        cand["persist_bin"],
                        cand["rv_bin"],
                        h,
                    ],
                )
            else:
                obs_y = _fetch_floats(
                    con,
                    """
                    SELECT pnl_bps
                    FROM opp_outcomes_long
                    WHERE fold_id=? AND split='test'
                      AND family=? AND bucket=? AND direction_policy=?
                      AND cost_layer='quoted'
                      AND quote_quality='fresh_fresh' AND spread_quality='spread_ok'
                      AND horizon_s=?
                    """.strip(),
                    [fid, cand["family"], cand["bucket"], cand["direction_policy"], h],
                )
            obs = _mean(obs_y)

            # Block/bootstrap (secondary) on the observed samples.
            bb = _block_bootstrap_null_means(obs_y, iters=bb_iters, block_size=bb_block, rng=rng)

            # Time-shift null.
            ts_means: list[float] = []
            for _ in range(time_shift_iters):
                offsets = {d: rng.randrange(0, int(n)) for (d, n) in day_n.items() if int(n) > 0}
                s = 0.0
                k = 0
                for d, idx, direction in opp_rows:
                    n = day_n.get(d)
                    if not n:
                        continue
                    off = offsets.get(d)
                    if off is None:
                        continue
                    shifted = (int(idx) + int(off)) % int(n)
                    arr = pnl_by_day.get(d)
                    if not arr or shifted < 0 or shifted >= len(arr):
                        continue
                    row = arr[shifted]
                    if row is None:
                        continue
                    pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                    s += pnl
                    k += 1
                if k > 0:
                    ts_means.append(s / k)

            # Jitter null.
            jit: dict[int, list[float]] = {J: [] for J in jitter_seconds}
            for J in jitter_seconds:
                for _ in range(jitter_iters):
                    s = 0.0
                    k = 0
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
                        arr = pnl_by_day.get(d)
                        if not arr or shifted < 0 or shifted >= len(arr):
                            continue
                        row = arr[shifted]
                        if row is None:
                            continue
                        pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                        s += pnl
                        k += 1
                    if k > 0:
                        jit[J].append(s / k)

            null_out["results"].append(
                {
                    "fold_id": fid,
                    "candidate_id": cand["candidate_id"],
                    "family": cand["family"],
                    "bucket": cand["bucket"],
                    "direction_policy": cand["direction_policy"],
                    "persist_bin": cand.get("persist_bin"),
                    "rv_bin": cand.get("rv_bin"),
                    "horizon_s": h,
                    "n_opps": len(opp_rows),
                    "observed_xev_bps": obs,
                    "block_bootstrap": {
                        "iters": len(bb),
                        "p_two_sided": _two_sided_p_value(obs, bb),
                        "pctl": _percentile(obs, bb),
                    },
                    "time_shift": {"iters": len(ts_means), "pctl": _percentile(obs, ts_means)},
                    "jitter": {str(J): {"iters": len(jit[J]), "pctl": _percentile(obs, jit[J])} for J in jitter_seconds},
                }
            )

            if done_tasks % 10 == 0 or done_tasks == total_tasks:
                _log(f"nulls progress: {done_tasks}/{total_tasks} candidate-fold tasks")

    (out_dir / "null_tests_expanded.json").write_text(
        json.dumps(null_out, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _end(st)

    # ------------------------------------------------------------------------------------
    # 12) Minimal report + decision templates (filled later by analyst)
    # ------------------------------------------------------------------------------------
    st = _stage("write report templates")
    report = []
    report.append("# cycle_007 — Run report (auto)\n\n")
    report.append(f"- symbol: `{cfg['symbol']}`\n")
    report.append(f"- manifest: `{manifest_path}`\n")
    report.append(f"- horizons: {horizons}\n")
    report.append(f"- entry-only labels: qfresh_s={qfresh_s}, spread_ok_pct={spread_ok_pct}\n")
    report.append("\n## Outputs\n")
    for p in [
        "xev_by_fold.csv",
        "xev_by_regime.csv",
        "trackB_continuous_kernel.json",
        "xev_by_seq3_top300_test_60s_quoted.csv",
        "gating_entry_summary.csv",
        "gating_entry_stability.csv",
        "gating_entry_tail.csv",
        "candidate_set.json",
        "null_tests_expanded.json",
    ]:
        if (out_dir / p).is_file():
            report.append(f"- `out/{p}`\n")
    (out_dir / "report.md").write_text("".join(report), encoding="utf-8")

    decision = []
    decision.append("# cycle_007 — Decision (fill after reading outputs)\n\n")
    decision.append("## Promotion checklist (per hypothesis)\n")
    decision.append("- [ ] Positive test xEV (or positive avoided-loss improvement)\n")
    decision.append("- [ ] Rejects block/bootstrap and at least one of (time-shift, jitter)\n")
    decision.append("- [ ] Stability: >60% test days positive/improved\n")
    decision.append("- [ ] Robust to ±10–20% perturbation\n")
    decision.append("- [ ] Implementable: entry-only (no exit-lookahead)\n\n")
    decision.append("## Findings summary\n- TBD\n\n")
    decision.append("## Decision\n- Promote: TBD\n- Iterate: TBD\n- Kill: TBD\n")
    (out_dir / "decision.md").write_text("".join(decision), encoding="utf-8")

    final = []
    final.append("# cycle_007 — Final report (template)\n\n")
    final.append("This file should summarize:\n")
    final.append("- whether entry-only gating survives (mean + ES5 + stability)\n")
    final.append("- whether any candidate pockets survive expanded nulls\n")
    final.append("- whether we promote gating, kill tick-only alpha, or escalate to executed-layer\n")
    (out_dir / "FINAL_REPORT.md").write_text("".join(final), encoding="utf-8")
    _end(st)

    _log("SUCCESS")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())

