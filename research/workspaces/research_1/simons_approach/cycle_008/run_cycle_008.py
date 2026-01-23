from __future__ import annotations

import json
import math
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
    print(f"[cycle_008][{ts}] {msg}", flush=True)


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


def _fetch_rows(con: duckdb.DuckDBPyConnection, sql: str, params: Iterable[Any] = ()) -> list[tuple[Any, ...]]:
    return con.execute(sql, params).fetchall()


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

    day_pnl: dict[Any, list[tuple[float, float] | None]] = {d: [None] * (mx + 1) for d, mx in day_max_idx.items()}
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


def _prefetch_state_by_day_idx(
    con: duckdb.DuckDBPyConnection, *, fold_id: int
) -> dict[Any, list[tuple[bool, bool, str | None, str | None] | None]]:
    # Arrays indexed by idx. Each element: (is_fresh, spread_ok_abs, persist_bin, rv_bin).
    rows = con.execute(
        """
        SELECT day, idx, is_fresh, spread_ok_abs, persist_bin, rv_bin
        FROM bars_state_test
        WHERE fold_id=?
        ORDER BY day, idx
        """.strip(),
        [int(fold_id)],
    ).fetchall()

    day_max_idx: dict[Any, int] = {}
    for d, idx, *_ in rows:
        if d is None or idx is None:
            continue
        ii = int(idx)
        prev = day_max_idx.get(d)
        if prev is None or ii > prev:
            day_max_idx[d] = ii

    out: dict[Any, list[tuple[bool, bool, str | None, str | None] | None]] = {
        d: [None] * (mx + 1) for d, mx in day_max_idx.items()
    }
    for d, idx, is_fresh, spread_ok_abs, persist_bin, rv_bin in rows:
        if d is None or idx is None:
            continue
        arr = out.get(d)
        if arr is None:
            continue
        ii = int(idx)
        if 0 <= ii < len(arr):
            out[d][ii] = (bool(is_fresh), bool(spread_ok_abs), str(persist_bin) if persist_bin is not None else None, str(rv_bin) if rv_bin is not None else None)
    return out


def main() -> int:
    repo = _repo_root()
    cfg = _load_cfg()

    out_dir = Path(__file__).resolve().parent / "out"
    _ensure_dir(out_dir)
    out_db = out_dir / "cycle_008.duckdb"

    manifest_path = Path(__file__).resolve().parent / "manifests" / f"tick_jobs_cycle_008__{cfg['symbol']}.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}. Run build_manifest_cycle_008.py first.")

    manifest = _load_manifest(manifest_path)
    jobs = [j for j in (manifest.get("jobs") or []) if isinstance(j, dict)]
    job_ids = [str(j["job_id"]) for j in jobs if j.get("job_id")]
    if not job_ids:
        raise RuntimeError("No job_ids in manifest.")

    horizons = [int(x) for x in cfg["analysis"]["horizons_seconds"]]
    max_h = max(horizons)

    qfresh_s = int(cfg["analysis"]["quote_quality"]["qfresh_s"])
    spread_ok_pct = int(cfg["analysis"]["quote_quality"]["spread_ok_percentile"])

    spread_cfg = dict(cfg["analysis"].get("spread_gates") or {})
    abs_q = float(spread_cfg.get("abs_train_quantile", spread_ok_pct / 100.0))
    roll_cfg = dict(spread_cfg.get("rolling") or {})
    roll_window_s = int(roll_cfg.get("window_seconds", 1800))
    roll_q = float(roll_cfg.get("quantile", spread_ok_pct / 100.0))
    roll_warmup_s = int(roll_cfg.get("warmup_seconds", 300))
    roll_before_ok = bool(roll_cfg.get("treat_before_warmup_as_ok", True))

    wf = cfg["analysis"]["walk_forward"]
    train_days = int(wf["train_days"])
    test_days = int(wf["test_days"])
    step_days = int(wf["step_days"])
    embargo_s = int(wf["embargo_seconds"])

    null_cfg = cfg["analysis"]["null_models"]
    rng = random.Random(int(null_cfg["seed"]))
    time_shift_iters = int(null_cfg["time_shift_iters"])
    jitter_iters = int(null_cfg["jitter_iters"])
    jitter_seconds = [int(x) for x in null_cfg["jitter_seconds"]]
    bb_iters = int(null_cfg["block_bootstrap_iters"])
    bb_block = int(null_cfg["block_size"])
    max_tries = int(null_cfg.get("matched_jitter_max_tries", 30))

    cycle8 = dict(cfg.get("cycle_008") or {})
    cand_cfg = dict(cycle8.get("candidate_selection") or {})
    micro_top_k = int(cand_cfg.get("microstress_top_k", 10))
    min_support_n = int(cand_cfg.get("min_support_n", 500))
    cand_horizons = [int(x) for x in cand_cfg.get("candidate_horizons_seconds", [900, 1800, 3600])]

    src_db = (repo / str(cfg["analysis"]["input_db_path"])).resolve()

    _log(f"db_in={src_db}")
    _log(f"db_out={out_db}")
    _log(f"symbol={cfg['symbol']} days={len(job_ids)} horizons={horizons}")
    _log(f"walk_forward train={train_days} test={test_days} step={step_days} embargo_s={embargo_s}")
    _log(f"qfresh_s={qfresh_s} spread_ok_pct={spread_ok_pct} abs_q={abs_q:.2f} roll(q={roll_q:.2f}, window_s={roll_window_s}, warmup_s={roll_warmup_s})")

    con = duckdb.connect(str(out_db))
    con.execute("PRAGMA enable_progress_bar=false;")
    # Keep large intermediates out of the persistent DB file; allow DuckDB to spill to a known temp dir.
    tmp_dir = out_dir / "tmp"
    _ensure_dir(tmp_dir)
    con.execute(f"PRAGMA temp_directory='{_sql_escape_path(tmp_dir)}';")
    con.execute(f"ATTACH '{_sql_escape_path(src_db)}' AS src (READ_ONLY);")

    # ------------------------------------------------------------------------------------
    # 0) Folds
    # ------------------------------------------------------------------------------------
    st = _stage("folds")
    con.execute("CREATE OR REPLACE TEMP TABLE jobs AS SELECT unnest AS job_id FROM UNNEST(?)", [job_ids])
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE job_days AS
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

    con.execute("CREATE OR REPLACE TEMP TABLE folds(fold_id INTEGER, split VARCHAR, day DATE)")
    for f in folds:
        fid = int(f["fold_id"])
        for d in f["train_days"]:
            con.execute("INSERT INTO folds VALUES (?, 'train', ?)", [fid, d])
        for d in f["test_days"]:
            con.execute("INSERT INTO folds VALUES (?, 'test', ?)", [fid, d])

    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE fold_jobs AS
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
    # 1) 1s bars + staleness + past-only rolling spread quantile
    # ------------------------------------------------------------------------------------
    st = _stage("bars_1s + staleness + rolling spread")
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE bars_1s_raw AS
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
        CREATE OR REPLACE TEMP TABLE bars_1s AS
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

    roll_rows = max(1, int(roll_window_s))
    warmup_rows = max(1, int(roll_warmup_s))
    before_ok_sql = "TRUE" if roll_before_ok else "FALSE"
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE bars_spread AS
        SELECT
          *,
          CASE WHEN mid > 0 THEN (spread / mid) * 10000.0 ELSE NULL END AS spread_bps,
          row_number() OVER (PARTITION BY job_id, day ORDER BY ts) AS rn,
          quantile_cont(
            CASE WHEN mid > 0 THEN (spread / mid) * 10000.0 ELSE NULL END,
            {float(roll_q)}
          ) OVER (
            PARTITION BY job_id, day
            ORDER BY ts
            ROWS BETWEEN {int(roll_rows)} PRECEDING AND CURRENT ROW
          ) AS roll_spread_bps_q,
          (row_number() OVER (PARTITION BY job_id, day ORDER BY ts) >= {int(warmup_rows)}) AS roll_ready,
          CASE
            WHEN (row_number() OVER (PARTITION BY job_id, day ORDER BY ts) >= {int(warmup_rows)})
              THEN (CASE WHEN mid > 0 THEN (spread / mid) * 10000.0 ELSE NULL END) <= quantile_cont(
                CASE WHEN mid > 0 THEN (spread / mid) * 10000.0 ELSE NULL END,
                {float(roll_q)}
              ) OVER (
                PARTITION BY job_id, day
                ORDER BY ts
                ROWS BETWEEN {int(roll_rows)} PRECEDING AND CURRENT ROW
              )
            ELSE {before_ok_sql}
          END AS spread_ok_roll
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
                f"lead(spread_bps, {h}) OVER w AS spread_bps_f_{h}",
            ]
        )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE bars_outcomes AS
        SELECT
          *,
          {", ".join(horizon_cols)}
        FROM bars_spread
        WINDOW w AS (PARTITION BY job_id, day ORDER BY ts)
        """.strip()
    )
    _end(st)

    # ------------------------------------------------------------------------------------
    # 2) Features
    # ------------------------------------------------------------------------------------
    st = _stage("features")
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE bars_ret AS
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
        CREATE OR REPLACE TEMP TABLE bars_feat AS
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
    # 3) Thresholds (train only; per fold)
    # ------------------------------------------------------------------------------------
    st = _stage("thresholds")
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE thresholds_move AS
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
        f"""
        CREATE OR REPLACE TEMP TABLE thresholds_spread AS
        SELECT
          fj.fold_id,
          approx_quantile(b.spread_bps, {abs_q}) AS spread_ok_bps
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        WHERE fj.split='train' AND b.staleness_s = 0 AND b.mid IS NOT NULL AND b.spread_bps IS NOT NULL
        GROUP BY 1
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE thresholds_micro AS
        SELECT
          fj.fold_id,
          approx_quantile(b.spread_bps, 0.95) AS spread_bps_q95,
          approx_quantile(b.ticks_10s, 0.05) AS ticks10_q05
        FROM fold_jobs fj
        JOIN bars_feat b USING (job_id, day)
        WHERE fj.split='train' AND b.staleness_s = 0 AND b.mid IS NOT NULL AND b.spread_bps IS NOT NULL
        GROUP BY 1
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE thresholds_regime AS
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
    # 4) Opportunities (move_5s_cross + microstress only)
    # ------------------------------------------------------------------------------------
    st = _stage("opportunities")
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE opp_move AS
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
            (b.spread_bps <= tspr.spread_ok_bps) AS entry_spread_ok_abs,
            (b.spread_ok_roll) AS entry_spread_ok_roll,
            (b.spread_bps >= tmic.spread_bps_q95 OR b.ticks_10s <= tmic.ticks10_q05 OR b.staleness_s > ?) AS stress_at_entry,
            lag(abs(b.ret_5s) * 10000.0 >= tmove.q80) OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_cond,
            (abs(b.ret_5s) * 10000.0 >= tmove.q80) AS cond
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_move tmove ON tmove.fold_id = fj.fold_id
          JOIN thresholds_spread tspr ON tspr.fold_id = fj.fold_id
          JOIN thresholds_micro tmic ON tmic.fold_id = fj.fold_id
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
          entry_spread_ok_abs,
          entry_spread_ok_roll,
          stress_at_entry
        FROM base
        WHERE cond AND (prev_cond IS NULL OR NOT prev_cond)
        """.strip(),
        [qfresh_s, qfresh_s],
    )

    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE opp_move_dir AS
        SELECT
          fold_id, split, job_id, day, ts, family, bucket,
          'fade' AS direction_policy,
          (-1 * move_sign) AS direction,
          entry_is_fresh, entry_spread_ok_abs, entry_spread_ok_roll, stress_at_entry
        FROM opp_move
        UNION ALL
        SELECT
          fold_id, split, job_id, day, ts, family, bucket,
          'follow' AS direction_policy,
          (1 * move_sign) AS direction,
          entry_is_fresh, entry_spread_ok_abs, entry_spread_ok_roll, stress_at_entry
        FROM opp_move
        """.strip()
    )

    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE opp_micro AS
        WITH base AS (
          SELECT
            fj.fold_id,
            fj.split,
            b.job_id,
            b.day,
            b.ts,
            (b.spread_bps >= tmic.spread_bps_q95 OR b.ticks_10s <= tmic.ticks10_q05 OR b.staleness_s > ?) AS stress,
            lag((b.spread_bps >= tmic.spread_bps_q95 OR b.ticks_10s <= tmic.ticks10_q05 OR b.staleness_s > ?))
              OVER (PARTITION BY fj.fold_id, b.job_id ORDER BY b.ts) AS prev_stress,
            (b.staleness_s <= ?) AS entry_is_fresh,
            (b.spread_bps <= tspr.spread_ok_bps) AS entry_spread_ok_abs,
            (b.spread_ok_roll) AS entry_spread_ok_roll
          FROM fold_jobs fj
          JOIN bars_feat b USING (job_id, day)
          JOIN thresholds_spread tspr ON tspr.fold_id = fj.fold_id
          JOIN thresholds_micro tmic ON tmic.fold_id = fj.fold_id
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
          entry_spread_ok_abs,
          entry_spread_ok_roll,
          stress AS stress_at_entry
        FROM base
        WHERE (stress AND (prev_stress IS NULL OR NOT prev_stress)) OR ((NOT stress) AND prev_stress)
        """.strip(),
        [qfresh_s, qfresh_s, qfresh_s],
    )

    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE opportunities AS
        SELECT fold_id, split, job_id, day, ts, family, bucket, direction_policy, direction,
               entry_is_fresh, entry_spread_ok_abs, entry_spread_ok_roll, stress_at_entry
        FROM opp_move_dir
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 'long' AS direction_policy, 1 AS direction,
               entry_is_fresh, entry_spread_ok_abs, entry_spread_ok_roll, stress_at_entry
        FROM opp_micro
        UNION ALL
        SELECT fold_id, split, job_id, day, ts, family, bucket, 'short' AS direction_policy, -1 AS direction,
               entry_is_fresh, entry_spread_ok_abs, entry_spread_ok_roll, stress_at_entry
        FROM opp_micro
        """.strip()
    )
    _end(st)

    # ------------------------------------------------------------------------------------
    # 5) Outcomes (quoted only) + entry-only labels (abs + roll)
    # ------------------------------------------------------------------------------------
    st = _stage("outcomes aggregation (per-horizon; quoted)")
    con.execute(
        """
        CREATE OR REPLACE TABLE xev_by_fold AS
        SELECT
          0::INTEGER AS fold_id,
          ''::VARCHAR AS split,
          ''::VARCHAR AS family,
          ''::VARCHAR AS bucket,
          ''::VARCHAR AS direction_policy,
          ''::VARCHAR AS cost_layer,
          ''::VARCHAR AS quote_quality,
          ''::VARCHAR AS spread_quality,
          0::INTEGER AS horizon_s,
          0::INTEGER AS n,
          0.0::DOUBLE AS xev_bps
        WHERE FALSE
        """.strip()
    )

    # Build a small gating table only for the baseline pocket (move_5s_cross/fade).
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE gating_eval_entry (
          fold_id INTEGER,
          split VARCHAR,
          day DATE,
          horizon_s INTEGER,
          pnl_bps DOUBLE,
          quote_quality VARCHAR,
          spread_quality VARCHAR,
          spread_quality_roll VARCHAR,
          stress_at_entry BOOLEAN,
          gate_entry_quote_bad BOOLEAN,
          gate_entry_spread_wide_abs BOOLEAN,
          gate_entry_spread_wide_roll BOOLEAN,
          gate_entry_stress_on BOOLEAN,
          gate_entry_combo_abs BOOLEAN,
          gate_entry_combo_roll BOOLEAN
        )
        """.strip()
    )

    for h in horizons:
        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE opp_outcomes_h AS
            SELECT
              o.fold_id,
              o.split,
              o.job_id,
              o.day,
              o.ts,
              o.family,
              o.bucket,
              o.direction_policy,
              o.direction,
              o.stress_at_entry,
              {int(h)}::INTEGER AS horizon_s,
              'quoted' AS cost_layer,
              CASE WHEN o.entry_is_fresh THEN 'fresh_fresh' ELSE 'stale_involved' END AS quote_quality,
              CASE WHEN o.entry_spread_ok_abs THEN 'spread_ok' ELSE 'spread_wide' END AS spread_quality,
              CASE WHEN o.entry_spread_ok_roll THEN 'spread_ok' ELSE 'spread_wide' END AS spread_quality_roll,
              CASE
                WHEN o.direction = 1 THEN ((b.bid_f_{int(h)} - b.ask) / b.mid) * 10000.0
                WHEN o.direction = -1 THEN ((b.bid - b.ask_f_{int(h)}) / b.mid) * 10000.0
                ELSE NULL
              END AS pnl_bps
            FROM opportunities o
            JOIN bars_feat b USING (job_id, day, ts)
            WHERE b.bid_f_{int(h)} IS NOT NULL AND b.ask_f_{int(h)} IS NOT NULL
            """.strip()
        )

        con.execute(
            """
            INSERT INTO xev_by_fold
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
              avg(pnl_bps) AS xev_bps
            FROM opp_outcomes_h
            WHERE pnl_bps IS NOT NULL
            GROUP BY 1,2,3,4,5,6,7,8,9
            """.strip()
        )

        con.execute(
            """
            INSERT INTO gating_eval_entry
            SELECT
              fold_id,
              split,
              day,
              horizon_s,
              pnl_bps,
              quote_quality,
              spread_quality,
              spread_quality_roll,
              stress_at_entry,
              (quote_quality='stale_involved') AS gate_entry_quote_bad,
              (spread_quality='spread_wide') AS gate_entry_spread_wide_abs,
              (spread_quality_roll='spread_wide') AS gate_entry_spread_wide_roll,
              (stress_at_entry) AS gate_entry_stress_on,
              (stress_at_entry OR quote_quality='stale_involved' OR spread_quality='spread_wide') AS gate_entry_combo_abs,
              (stress_at_entry OR quote_quality='stale_involved' OR spread_quality_roll='spread_wide') AS gate_entry_combo_roll
            FROM opp_outcomes_h
            WHERE family='move_5s_cross' AND direction_policy='fade' AND cost_layer='quoted'
              AND pnl_bps IS NOT NULL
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
    # 6) Regime bins for candidates + xEV by regime
    # ------------------------------------------------------------------------------------
    st = _stage("xev_by_regime (Track A)")
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE opp_features AS
        SELECT
          o.*,
          b.rv_60s_bps,
          b.persistence_30s
        FROM opportunities o
        JOIN bars_feat b USING (job_id, day, ts)
        """.strip()
    )
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE opp_regime AS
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
          0::INTEGER AS fold_id,
          ''::VARCHAR AS split,
          ''::VARCHAR AS family,
          ''::VARCHAR AS bucket,
          ''::VARCHAR AS direction_policy,
          ''::VARCHAR AS persist_bin,
          ''::VARCHAR AS rv_bin,
          ''::VARCHAR AS cost_layer,
          ''::VARCHAR AS quote_quality,
          ''::VARCHAR AS spread_quality,
          0::INTEGER AS horizon_s,
          0::INTEGER AS n,
          0.0::DOUBLE AS xev_bps
        WHERE FALSE
        """.strip()
    )

    for h in horizons:
        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE opp_outcomes_h AS
            SELECT
              o.fold_id,
              o.split,
              o.job_id,
              o.day,
              o.ts,
              o.family,
              o.bucket,
              o.direction_policy,
              o.direction,
              o.stress_at_entry,
              {int(h)}::INTEGER AS horizon_s,
              'quoted' AS cost_layer,
              CASE WHEN o.entry_is_fresh THEN 'fresh_fresh' ELSE 'stale_involved' END AS quote_quality,
              CASE WHEN o.entry_spread_ok_abs THEN 'spread_ok' ELSE 'spread_wide' END AS spread_quality,
              CASE
                WHEN o.direction = 1 THEN ((b.bid_f_{int(h)} - b.ask) / b.mid) * 10000.0
                WHEN o.direction = -1 THEN ((b.bid - b.ask_f_{int(h)}) / b.mid) * 10000.0
                ELSE NULL
              END AS pnl_bps
            FROM opportunities o
            JOIN bars_feat b USING (job_id, day, ts)
            WHERE b.bid_f_{int(h)} IS NOT NULL AND b.ask_f_{int(h)} IS NOT NULL
            """.strip()
        )

        con.execute(
            """
            INSERT INTO xev_by_regime
            SELECT
              r.fold_id,
              r.split,
              r.family,
              r.bucket,
              r.direction_policy,
              r.persist_bin,
              r.rv_bin,
              oh.cost_layer,
              oh.quote_quality,
              oh.spread_quality,
              oh.horizon_s,
              count(*)::INTEGER AS n,
              avg(oh.pnl_bps) AS xev_bps
            FROM opp_regime r
            JOIN opp_outcomes_h oh
              ON oh.fold_id = r.fold_id
             AND oh.split = r.split
             AND oh.job_id = r.job_id
             AND oh.day = r.day
             AND oh.ts = r.ts
             AND oh.family = r.family
             AND oh.bucket = r.bucket
             AND oh.direction_policy = r.direction_policy
             AND oh.direction = r.direction
             AND oh.stress_at_entry = r.stress_at_entry
            WHERE oh.pnl_bps IS NOT NULL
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
    # 7) Gating eval (baseline move_5s_cross/fade, quoted) with abs + roll variants
    # ------------------------------------------------------------------------------------
    st = _stage("gating_eval_entry (abs vs roll)")
    # gating_eval_entry was built incrementally during outcomes aggregation; only compute summaries here.

    con.execute(
        """
        CREATE OR REPLACE TABLE gating_entry_summary AS
        WITH base AS (
          SELECT
            split, horizon_s,
            count(*)::INTEGER AS n,
            avg(pnl_bps) AS baseline_xev_bps
          FROM gating_eval_entry
          GROUP BY 1,2
        ),
        gated AS (
          SELECT split, horizon_s, 'entry_quote_bad' AS gate_id,
                 avg(CASE WHEN gate_entry_quote_bad THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
                 sum(CASE WHEN gate_entry_quote_bad THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2
          UNION ALL
          SELECT split, horizon_s, 'entry_spread_wide_abs' AS gate_id,
                 avg(CASE WHEN gate_entry_spread_wide_abs THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
                 sum(CASE WHEN gate_entry_spread_wide_abs THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2
          UNION ALL
          SELECT split, horizon_s, 'entry_spread_wide_roll' AS gate_id,
                 avg(CASE WHEN gate_entry_spread_wide_roll THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
                 sum(CASE WHEN gate_entry_spread_wide_roll THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2
          UNION ALL
          SELECT split, horizon_s, 'entry_stress_on' AS gate_id,
                 avg(CASE WHEN gate_entry_stress_on THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
                 sum(CASE WHEN gate_entry_stress_on THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2
          UNION ALL
          SELECT split, horizon_s, 'entry_combo_abs' AS gate_id,
                 avg(CASE WHEN gate_entry_combo_abs THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
                 sum(CASE WHEN gate_entry_combo_abs THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2
          UNION ALL
          SELECT split, horizon_s, 'entry_combo_roll' AS gate_id,
                 avg(CASE WHEN gate_entry_combo_roll THEN 0.0 ELSE pnl_bps END) AS gated_xev_bps,
                 sum(CASE WHEN gate_entry_combo_roll THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2
        )
        SELECT
          b.split,
          b.horizon_s,
          g.gate_id,
          b.n,
          b.baseline_xev_bps,
          g.gated_xev_bps,
          (g.gated_xev_bps - b.baseline_xev_bps) AS improvement_xev_bps,
          g.retained_frac
        FROM base b
        JOIN gated g USING (split, horizon_s)
        ORDER BY 1,2,3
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
          SELECT day, split, horizon_s, avg(pnl_bps) AS baseline_mean
          FROM gating_eval_entry
          GROUP BY 1,2,3
        ),
        gated AS (
          SELECT day, split, horizon_s, 'entry_quote_bad' AS gate_id,
                 avg(CASE WHEN gate_entry_quote_bad THEN 0.0 ELSE pnl_bps END) AS gated_mean,
                 sum(CASE WHEN gate_entry_quote_bad THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2,3
          UNION ALL
          SELECT day, split, horizon_s, 'entry_spread_wide_abs' AS gate_id,
                 avg(CASE WHEN gate_entry_spread_wide_abs THEN 0.0 ELSE pnl_bps END) AS gated_mean,
                 sum(CASE WHEN gate_entry_spread_wide_abs THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2,3
          UNION ALL
          SELECT day, split, horizon_s, 'entry_spread_wide_roll' AS gate_id,
                 avg(CASE WHEN gate_entry_spread_wide_roll THEN 0.0 ELSE pnl_bps END) AS gated_mean,
                 sum(CASE WHEN gate_entry_spread_wide_roll THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2,3
          UNION ALL
          SELECT day, split, horizon_s, 'entry_stress_on' AS gate_id,
                 avg(CASE WHEN gate_entry_stress_on THEN 0.0 ELSE pnl_bps END) AS gated_mean,
                 sum(CASE WHEN gate_entry_stress_on THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2,3
          UNION ALL
          SELECT day, split, horizon_s, 'entry_combo_abs' AS gate_id,
                 avg(CASE WHEN gate_entry_combo_abs THEN 0.0 ELSE pnl_bps END) AS gated_mean,
                 sum(CASE WHEN gate_entry_combo_abs THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2,3
          UNION ALL
          SELECT day, split, horizon_s, 'entry_combo_roll' AS gate_id,
                 avg(CASE WHEN gate_entry_combo_roll THEN 0.0 ELSE pnl_bps END) AS gated_mean,
                 sum(CASE WHEN gate_entry_combo_roll THEN 0 ELSE 1 END)::DOUBLE / count(*)::DOUBLE AS retained_frac
          FROM gating_eval_entry GROUP BY 1,2,3
        )
        SELECT
          g.day,
          g.split,
          g.horizon_s,
          g.gate_id,
          b.baseline_mean,
          g.gated_mean,
          (g.gated_mean - b.baseline_mean) AS improvement_bps,
          g.retained_frac
        FROM gated g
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
          SELECT split, horizon_s, 'entry_spread_wide_abs' AS gate_id,
                 CASE WHEN gate_entry_spread_wide_abs THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
          UNION ALL
          SELECT split, horizon_s, 'entry_spread_wide_roll' AS gate_id,
                 CASE WHEN gate_entry_spread_wide_roll THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
          UNION ALL
          SELECT split, horizon_s, 'entry_stress_on' AS gate_id,
                 CASE WHEN gate_entry_stress_on THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
          UNION ALL
          SELECT split, horizon_s, 'entry_combo_abs' AS gate_id,
                 CASE WHEN gate_entry_combo_abs THEN 0.0 ELSE pnl_bps END AS pnl
          FROM gating_eval_entry
          UNION ALL
          SELECT split, horizon_s, 'entry_combo_roll' AS gate_id,
                 CASE WHEN gate_entry_combo_roll THEN 0.0 ELSE pnl_bps END AS pnl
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
    # 8) Candidate selection (train only)
    # ------------------------------------------------------------------------------------
    st = _stage("candidate selection")
    candidates: list[dict[str, Any]] = []
    for h in [1800, 3600]:
        if h in horizons:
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
                        "spread_quality": "spread_ok (abs threshold; past-only)",
                        "min_support_n": min_support_n,
                    },
                },
            }
        )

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
    _log(
        f"candidates: total={len(candidates)} (A={sum(c['candidate_id'].startswith('A_') for c in candidates)}, "
        f"B={sum(c['candidate_id'].startswith('B_') for c in candidates)}, C={sum(c['candidate_id'].startswith('C_') for c in candidates)})"
    )
    _end(st)

    # ------------------------------------------------------------------------------------
    # 9) Matched-conditioning null tests (time-shift + matched-jitter)
    # ------------------------------------------------------------------------------------
    st = _stage("matched null tests (time-shift + matched-jitter)")

    # Avoid large DuckDB temp spills in the null stage by prefetching per-fold (5 days) bar-state and PnL
    # arrays into Python, one fold at a time.
    null_horizons = sorted({int(c["horizon_s"]) for c in candidates})

    def _persist_bin(v: float, *, p25: float, p50: float, p75: float) -> str:
        if v < p25:
            return "p0"
        if v < p50:
            return "p25"
        if v < p75:
            return "p50"
        return "p75"

    def _rv_bin(v: float, *, p25: float, p50: float, p75: float) -> str:
        if v < p25:
            return "v0"
        if v < p50:
            return "v25"
        if v < p75:
            return "v50"
        return "v75"

    def _fold_test_jobs(fid: int) -> list[tuple[Any, str]]:
        rows = con.execute(
            "SELECT day, job_id FROM fold_jobs WHERE fold_id=? AND split='test' ORDER BY day",
            [int(fid)],
        ).fetchall()
        return [(d, str(j)) for (d, j) in rows if d is not None and j is not None]

    def _prefetch_fold_state_and_pnl(
        fid: int,
    ) -> tuple[
        dict[Any, int],
        dict[Any, dict[Any, int]],
        dict[Any, list[tuple[bool, bool, str | None, str | None] | None]],
        dict[int, dict[Any, list[tuple[float, float] | None]]],
    ]:
        # Returns:
        # - day_n: day -> n_bars
        # - ts_to_idx: day -> {ts -> idx}
        # - state_by_day: day -> [ (is_fresh, spread_ok_abs, persist_bin, rv_bin) | None ]
        # - pnl_by_horizon: h -> {day -> [ (pnl_long, pnl_short) | None ]}
        tr = con.execute(
            "SELECT p25_persist, p50_persist, p75_persist, p25_rv, p50_rv, p75_rv FROM thresholds_regime WHERE fold_id=?",
            [int(fid)],
        ).fetchone()
        if tr is None:
            raise RuntimeError(f"Missing thresholds_regime for fold_id={fid}")
        p25_persist, p50_persist, p75_persist, p25_rv, p50_rv, p75_rv = [float(x) for x in tr]
        spr_row = con.execute(
            "SELECT spread_ok_bps FROM thresholds_spread WHERE fold_id=?",
            [int(fid)],
        ).fetchone()
        if spr_row is None or spr_row[0] is None:
            raise RuntimeError(f"Missing thresholds_spread for fold_id={fid}")
        spread_ok_bps = float(spr_row[0])

        day_n: dict[Any, int] = {}
        ts_to_idx: dict[Any, dict[Any, int]] = {}
        state_by_day: dict[Any, list[tuple[bool, bool, str | None, str | None] | None]] = {}
        pnl_by_horizon: dict[int, dict[Any, list[tuple[float, float] | None]]] = {int(h): {} for h in null_horizons}

        # Query per (day, job_id) to keep DuckDB working sets small (prevents disk temp blowups).
        for day, job_id in _fold_test_jobs(fid):
            select_cols = [
                "ts",
                "bid",
                "ask",
                "mid",
                "staleness_s",
                "spread_bps",
                "rv_60s_bps",
                "persistence_30s",
            ]
            for h in null_horizons:
                select_cols.extend([f"bid_f_{int(h)}", f"ask_f_{int(h)}", f"staleness_f_{int(h)}"])

            rows = con.execute(
                f"""
                SELECT {", ".join(select_cols)}
                FROM bars_feat
                WHERE job_id=? AND day=?
                  AND mid IS NOT NULL AND mid_f_{int(max_h)} IS NOT NULL
                ORDER BY ts
                """.strip(),
                [job_id, day],
            ).fetchall()

            n = len(rows)
            day_n[day] = n
            ts_to_idx[day] = {}
            state_arr: list[tuple[bool, bool, str | None, str | None] | None] = [None] * n
            for h in null_horizons:
                pnl_by_horizon[int(h)][day] = [None] * n

            for idx, row in enumerate(rows):
                # Fixed columns
                ts = row[0]
                bid = row[1]
                ask = row[2]
                mid = row[3]
                staleness_s = row[4]
                spread_bps = row[5]
                rv_60s_bps = row[6]
                persistence_30s = row[7]

                ts_to_idx[day][ts] = idx

                if mid is None or spread_bps is None or rv_60s_bps is None or persistence_30s is None or staleness_s is None:
                    continue

                is_fresh = float(staleness_s) <= float(qfresh_s)
                spread_ok_abs = float(spread_bps) <= float(spread_ok_bps)
                pb = _persist_bin(float(persistence_30s), p25=p25_persist, p50=p50_persist, p75=p75_persist)
                rb = _rv_bin(float(rv_60s_bps), p25=p25_rv, p50=p50_rv, p75=p75_rv)
                state_arr[idx] = (bool(is_fresh), bool(spread_ok_abs), pb, rb)

                # Horizon-dependent pnl fields
                off = 8
                for h in null_horizons:
                    bid_f = row[off]
                    ask_f = row[off + 1]
                    staleness_f = row[off + 2]
                    off += 3
                    if bid_f is None or ask_f is None or staleness_f is None or bid is None or ask is None:
                        continue
                    if float(staleness_s) != 0.0 or float(staleness_f) != 0.0:
                        continue
                    # Quoted costs PnL.
                    pnl_long = ((float(bid_f) - float(ask)) / float(mid)) * 10000.0
                    pnl_short = ((float(bid) - float(ask_f)) / float(mid)) * 10000.0
                    pnl_by_horizon[int(h)][day][idx] = (pnl_long, pnl_short)

            state_by_day[day] = state_arr

        return day_n, ts_to_idx, state_by_day, pnl_by_horizon

    def _obs_rows(
        fid: int,
        cand: dict[str, Any],
        *,
        ts_to_idx: dict[Any, dict[Any, int]],
        state_by_day: dict[Any, list[tuple[bool, bool, str | None, str | None] | None]],
    ) -> list[tuple[Any, int, int]]:
        fam = cand["family"]
        buc = cand["bucket"]
        pol = cand["direction_policy"]
        persist = cand.get("persist_bin")
        rvb = cand.get("rv_bin")

        rows = _fetch_rows(
            con,
            """
            SELECT day, ts, direction
            FROM opportunities
            WHERE fold_id=? AND split='test'
              AND family=? AND bucket=? AND direction_policy=?
            ORDER BY day, ts
            """.strip(),
            [int(fid), fam, buc, pol],
        )

        out: list[tuple[Any, int, int]] = []
        for d, ts, direction in rows:
            if d is None or ts is None or direction is None:
                continue
            m = ts_to_idx.get(d)
            if not m:
                continue
            idx = m.get(ts)
            if idx is None:
                continue
            st_arr = state_by_day.get(d)
            if not st_arr or idx < 0 or idx >= len(st_arr):
                continue
            stv = st_arr[idx]
            if stv is None:
                continue
            is_fresh, spread_ok_abs, pb, rb = stv
            if not (is_fresh and spread_ok_abs):
                continue
            if persist is not None and rvb is not None:
                if pb != persist or rb != rvb:
                    continue
            out.append((d, int(idx), int(direction)))
        return out

    null_out: dict[str, Any] = {
        "run_id": str(cfg["run_id"]),
        "symbol": str(cfg["symbol"]),
        "iters": {"time_shift": time_shift_iters, "matched_jitter": jitter_iters, "jitter_seconds": jitter_seconds},
        "candidates": candidates,
        "results": [],
        "notes": [
            "Nulls are computed per fold over that fold's 5 test days (non-overlapping test windows).",
            "Observed samples and null sampling are matched on entry-only filters (fresh + spread_ok_abs).",
            "Null outcomes are computed from pnl_by_idx_{h} (staleness_s=0 and staleness_f=0) to align execution regime.",
        ],
    }

    total_tasks = len(folds) * len(candidates)
    done_tasks = 0
    for f in folds:
        fid = int(f["fold_id"])
        _log(f"nulls fold {fid+1}/{len(folds)}: prefetch state+pnl (5 test days) into python")
        day_n, ts_to_idx, state, pnl_by_horizon = _prefetch_fold_state_and_pnl(fid)
        for cand in candidates:
            done_tasks += 1
            h = int(cand["horizon_s"])
            pnl_by_day = pnl_by_horizon.get(h)
            if not pnl_by_day:
                continue

            opp_rows = _obs_rows(fid, cand, ts_to_idx=ts_to_idx, state_by_day=state)
            if not opp_rows:
                continue

            # Build observed y from pnl_by_idx to keep regime consistent.
            obs_y: list[float] = []
            used_rows: list[tuple[Any, int, int]] = []
            for d, idx, direction in opp_rows:
                arr = pnl_by_day.get(d)
                if not arr or idx < 0 or idx >= len(arr):
                    continue
                row = arr[idx]
                if row is None:
                    continue
                pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                obs_y.append(pnl)
                used_rows.append((d, idx, direction))
            obs = _mean(obs_y)

            bb = _block_bootstrap_null_means(obs_y, iters=bb_iters, block_size=bb_block, rng=rng)

            persist = cand.get("persist_bin")
            rvb = cand.get("rv_bin")

            # Prepare per-day valid index sets for matched conditioning.
            valid_idx_by_day: dict[Any, list[int]] = {}
            pos_by_day: dict[Any, dict[int, int]] = {}
            for d, n in day_n.items():
                arr_pnl = pnl_by_day.get(d)
                arr_state = state.get(d)
                if not arr_pnl or not arr_state:
                    continue
                m = min(len(arr_pnl), len(arr_state))
                valid: list[int] = []
                for ii in range(m):
                    if arr_pnl[ii] is None:
                        continue
                    stv = arr_state[ii]
                    if stv is None:
                        continue
                    is_fresh, spread_ok_abs, pb, rb = stv
                    if not (is_fresh and spread_ok_abs):
                        continue
                    if persist is not None and rvb is not None:
                        if pb != persist or rb != rvb:
                            continue
                    valid.append(ii)
                if valid:
                    valid_idx_by_day[d] = valid
                    pos_by_day[d] = {ii: j for j, ii in enumerate(valid)}

            # Matched time-shift null: shift within the valid index manifold.
            ts_means: list[float] = []
            for _ in range(time_shift_iters):
                offsets = {d: rng.randrange(0, len(valid)) for d, valid in valid_idx_by_day.items() if len(valid) > 0}
                s = 0.0
                k = 0
                for d, idx, direction in used_rows:
                    valid = valid_idx_by_day.get(d)
                    pos_map = pos_by_day.get(d)
                    if not valid or not pos_map:
                        continue
                    pos = pos_map.get(idx)
                    if pos is None:
                        continue
                    off = offsets.get(d)
                    if off is None:
                        continue
                    idx2 = valid[(pos + int(off)) % len(valid)]
                    arr = pnl_by_day.get(d)
                    if not arr or idx2 < 0 or idx2 >= len(arr):
                        continue
                    row = arr[idx2]
                    if row is None:
                        continue
                    pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                    s += pnl
                    k += 1
                if k > 0:
                    ts_means.append(s / k)

            # Matched jitter null: jitter around each opportunity, rejecting until matched conditioning holds.
            jit: dict[int, list[float]] = {J: [] for J in jitter_seconds}
            jit_accept: dict[int, dict[str, float]] = {J: {"accepted": 0.0, "attempted": 0.0} for J in jitter_seconds}
            for J in jitter_seconds:
                for _ in range(jitter_iters):
                    s = 0.0
                    k = 0
                    attempted = 0
                    accepted = 0
                    for d, idx, direction in used_rows:
                        valid = valid_idx_by_day.get(d)
                        if not valid:
                            continue
                        arr = pnl_by_day.get(d)
                        if not arr:
                            continue
                        attempted += 1
                        got: int | None = None
                        for _try in range(max_tries):
                            jitter = rng.randint(-J, J)
                            cand_idx = int(idx) + int(jitter)
                            if cand_idx < 0:
                                cand_idx = 0
                            if cand_idx >= len(arr):
                                cand_idx = len(arr) - 1
                            # Fast membership: if candidate isn't valid, reject.
                            # (For small valid lists membership is OK.)
                            if cand_idx in pos_by_day.get(d, {}):
                                got = cand_idx
                                break
                        if got is None:
                            continue
                        row = arr[got]
                        if row is None:
                            continue
                        pnl = float(row[0]) if int(direction) == 1 else float(row[1])
                        s += pnl
                        k += 1
                        accepted += 1
                    jit_accept[J]["attempted"] += float(attempted)
                    jit_accept[J]["accepted"] += float(accepted)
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
                    "n_opps_raw": len(opp_rows),
                    "n_opps_used": len(used_rows),
                    "observed_xev_bps": obs,
                    "nulls": {
                        "block_bootstrap": {"p_two_sided": _two_sided_p_value(obs, bb)},
                        "time_shift": {"percentile": _percentile(obs, ts_means), "p_two_sided": _two_sided_p_value(obs, ts_means)},
                        "matched_jitter": {
                            str(J): {
                                "percentile": _percentile(obs, jit[J]),
                                "p_two_sided": _two_sided_p_value(obs, jit[J]),
                                "accept_rate": (
                                    (jit_accept[J]["accepted"] / jit_accept[J]["attempted"])
                                    if jit_accept[J]["attempted"] > 0
                                    else None
                                ),
                            }
                            for J in jitter_seconds
                        },
                    },
                }
            )

            if done_tasks % 25 == 0 or done_tasks == total_tasks:
                _log(f"nulls progress: {done_tasks}/{total_tasks} tasks")

    (out_dir / "null_tests_matched.json").write_text(
        json.dumps(null_out, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _end(st)

    _log("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

