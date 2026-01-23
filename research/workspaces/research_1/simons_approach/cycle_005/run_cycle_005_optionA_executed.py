from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb


def _ts() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _log(msg: str) -> None:
    print(f"[{_ts()}] {msg}", flush=True)


def _sql_escape_path(p: Path) -> str:
    return str(p).replace("'", "''")


@dataclass(frozen=True)
class Params:
    params_id: str
    hold_s: int
    lookback_s: int
    thr_bps: float
    policy: str
    stress_gate_pips: float


def _load_params(repo_root: Path, params_id: str) -> Params:
    p = repo_root / "artifacts" / "registry" / "params" / f"{params_id}.json"
    obj = json.loads(p.read_text(encoding="utf-8"))
    pj = obj.get("params_json") or {}
    return Params(
        params_id=params_id,
        hold_s=int(pj.get("HoldSeconds")),
        lookback_s=int(pj.get("LookbackSeconds")),
        thr_bps=float(pj.get("MoveThresholdBps")),
        policy=str(pj.get("Policy")),
        stress_gate_pips=float(pj.get("DisableUnderStressMaxSpreadPips")),
    )


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    probe_db = out_dir / "optionA_probe.duckdb"
    if not probe_db.is_file():
        raise FileNotFoundError(f"Missing expected Option A probe DB: {probe_db}")

    scenario_filter = str(os.environ.get("OPTIONA_SCENARIO_ID") or "").strip()
    _log(f"Opening {probe_db}")
    con = duckdb.connect(str(probe_db), read_only=False)
    con.execute("PRAGMA enable_progress_bar=false;")

    # Attach params metadata from artifacts registry (Python side).
    if scenario_filter:
        _log(f"Filtering to scenario_id={scenario_filter}")
        job_params = con.execute(
            """
            SELECT DISTINCT job_id, params_id
            FROM job_metrics
            WHERE strategy_id='xev_probe_v1' AND scenario_id=?
            ORDER BY job_id
            """.strip(),
            [scenario_filter],
        ).fetchall()
    else:
        job_params = con.execute(
            """
            SELECT DISTINCT job_id, params_id
            FROM job_metrics
            WHERE strategy_id='xev_probe_v1'
            ORDER BY job_id
            """.strip()
        ).fetchall()
    params_by_id: dict[str, Params] = {}
    for _job_id, pid in job_params:
        pid = str(pid)
        if pid not in params_by_id:
            params_by_id[pid] = _load_params(repo_root, pid)

    # Build a small in-DB mapping table for joins.
    con.execute("DROP TABLE IF EXISTS probe_params;")
    con.execute(
        """
        CREATE TABLE probe_params (
          params_id VARCHAR,
          hold_s INTEGER,
          lookback_s INTEGER,
          thr_bps DOUBLE,
          policy VARCHAR,
          stress_gate_pips DOUBLE
        )
        """.strip()
    )
    rows = [
        (
            p.params_id,
            p.hold_s,
            p.lookback_s,
            p.thr_bps,
            p.policy,
            p.stress_gate_pips,
        )
        for p in params_by_id.values()
    ]
    if rows:
        con.executemany("INSERT INTO probe_params VALUES (?, ?, ?, ?, ?, ?)", rows)

    _log("Computing executed-layer returns in bps...")
    con.execute(
        """
        CREATE OR REPLACE TABLE probe_trades_enriched AS
        SELECT
          t.job_id,
          jm.params_id,
          pp.hold_s,
          pp.lookback_s,
          pp.thr_bps,
          pp.policy,
          pp.stress_gate_pips,
          t.open_time,
          t.close_time,
          upper(t.direction) AS direction,
          t.entry_price,
          t.exit_price,
          CASE
            WHEN t.entry_price IS NULL OR t.entry_price <= 0 OR t.exit_price IS NULL OR t.exit_price <= 0 THEN NULL
            WHEN upper(t.direction)='BUY' THEN ((t.exit_price / t.entry_price) - 1.0) * 10000.0
            WHEN upper(t.direction)='SELL' THEN ((t.entry_price / t.exit_price) - 1.0) * 10000.0
            ELSE NULL
          END AS ret_bps_executed
        FROM trades t
        JOIN job_metrics jm USING (job_id)
        JOIN probe_params pp USING (params_id)
        WHERE jm.strategy_id='xev_probe_v1'
        """.strip()
    )
    if scenario_filter:
        con.execute(
            "DELETE FROM probe_trades_enriched WHERE job_id NOT IN (SELECT job_id FROM job_metrics WHERE strategy_id='xev_probe_v1' AND scenario_id=?)",
            [scenario_filter],
        )

    _log("Aggregating executed-layer xEV summary...")
    con.execute(
        """
        CREATE OR REPLACE TABLE optionA_executed_summary AS
        WITH q AS (
          SELECT
            params_id,
            approx_quantile(ret_bps_executed, 0.05) AS q05
          FROM probe_trades_enriched
          GROUP BY 1
        )
        SELECT
          p.params_id,
          p.hold_s,
          p.lookback_s,
          p.thr_bps,
          p.policy,
          p.stress_gate_pips,
          count(*)::INTEGER AS n_trades,
          avg(p.ret_bps_executed) AS xev_executed_bps,
          approx_quantile(p.ret_bps_executed, 0.50) AS median_ret_bps,
          avg(CASE WHEN p.ret_bps_executed <= q.q05 THEN p.ret_bps_executed ELSE NULL END) AS es5_ret_bps
        FROM probe_trades_enriched p
        JOIN q USING (params_id)
        GROUP BY 1,2,3,4,5,6
        ORDER BY hold_s, thr_bps, policy, stress_gate_pips
        """.strip()
    )

    out_csv = out_dir / "optionA_executed_summary.csv"
    con.execute(
        f"""
        COPY (SELECT * FROM optionA_executed_summary)
        TO '{_sql_escape_path(out_csv)}' (HEADER, DELIMITER ',')
        """.strip()
    )

    md = []
    md.append("# cycle_005 — Option A (executed-layer) probe report\n\n")
    md.append("This report summarizes executed-layer returns from `xev_probe_v1`.\n\n")
    md.append("Key definitions:\n")
    md.append("- **Executed return (bps)** is computed from executed prices:\n")
    md.append("  - BUY: `((exit/entry)-1)*10000`\n")
    md.append("  - SELL: `((entry/exit)-1)*10000`\n")
    md.append("- **xEV_executed_bps** is the mean executed return per trade.\n")
    md.append("- **ES5** is the mean of returns below the 5% quantile (per params_id).\n\n")
    md.append("Outputs:\n")
    md.append(f"- `out/{out_csv.name}`\n")
    md.append("\n")
    (out_dir / "optionA_executed_layer_report.md").write_text("".join(md), encoding="utf-8")

    _log("Option A executed-layer summary done.")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())

