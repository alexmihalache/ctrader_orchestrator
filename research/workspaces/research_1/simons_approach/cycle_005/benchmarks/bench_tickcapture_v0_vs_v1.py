from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class JobResult:
    label: str
    strategy_id: str
    build_id: str
    params_id: str
    scenario_id: str
    job_id: str
    elapsed_s: float
    tick_file: str | None
    tick_file_bytes: int | None


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _run_cli(repo_root: Path, args: list[str], *, db_path: Path) -> str:
    from ctrader_orchestrator.api import run_cli as run_cli_inproc

    return run_cli_inproc(args, repo_root=repo_root, db_path=db_path)


def _compute_job_id(repo_root: Path, build_id: str, params_id: str, scenario_id: str) -> str:
    from ctrader_orchestrator.api import compute_job_id as compute_job_id

    return str(compute_job_id(build_id, params_id, scenario_id))


def _resolve_tick_file(repo_root: Path, job_id: str, symbol: str, strategy_id: str) -> Path | None:
    rp = repo_root / "artifacts" / "jobs" / job_id / "raw" / "resolved_params.json"
    if not rp.is_file():
        return None
    try:
        raw = json.loads(rp.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    file_path = str(raw.get("FilePath") or "").strip()
    suffix = str(raw.get("FileNameSuffix") or "").strip()
    if not file_path or not suffix:
        return None
    base = Path(file_path)
    candidates = [
        base / f"{symbol}_ticks__{suffix}.csv.gz",
        base / f"{symbol}_ticks__{suffix}.csv",
        base / f"{symbol}_ticks__{suffix}.txt",
        base / f"{symbol}_ticks__{suffix}.txt.gz",
    ]
    for p in candidates:
        if p.is_file():
            return p
    # Fallback: plugin-owned out dir inference (shouldn't be needed)
    out_dir = repo_root / "artifacts" / "plugins" / "tickcapture" / "outputs" / strategy_id
    for p in candidates:
        alt = out_dir / p.name
        if alt.is_file():
            return alt
    return None


def main() -> int:
    repo_root = _repo_root()
    cfg_path = repo_root / "simons_approach" / "cycle_005" / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    engine_bin = str(cfg["engine_bin"])
    symbol = str(cfg["symbol"])
    period = str(cfg.get("period", "t1"))

    # Use a dedicated DB file to avoid contending with the long-running 90-day collector.
    bench_db = repo_root / "simons_approach" / "cycle_005" / "benchmarks" / "bench_results.duckdb"
    bench_db.parent.mkdir(parents=True, exist_ok=True)
    if bench_db.is_file():
        bench_db.unlink()

    # Short window benchmark to keep it fast and comparable.
    # (Same window for v0 and v1.)
    start = "2024-01-02 00:00"
    end = "2024-01-02 02:00"

    scenario_obj = {
        "symbol": symbol,
        "period": period,
        "start": start,
        "end": end,
        "commission": 0.0,
        "starting_balance": 10000.0,
        "profile": "DEFAULT",
        "metadata_json": {"cycle": "cycle_005", "benchmark": True},
    }
    scenario_path = repo_root / "simons_approach" / "cycle_005" / "benchmarks" / "bench_scenario.json"
    scenario_path.write_text(json.dumps(scenario_obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    scenario_id = _run_cli(repo_root, ["scenario-add", "--file", str(scenario_path)], db_path=bench_db).splitlines()[-1].strip()

    jobs: list[JobResult] = []

    # Compute v1 params_id deterministically from its params JSON (avoids hardcoding).
    from ctrader_orchestrator.api import compute_params_id as compute_params_id

    v1_params_json = json.loads(
        (repo_root / "simons_approach" / "cycle_005" / "benchmarks" / "tickcapture_v1_params.json").read_text(encoding="utf-8")
    )
    v1_params_id = str(compute_params_id(v1_params_json))

    variants = [
        ("tickcapture_v0", str(cfg["tick_capture"]["build_id"]), str(cfg["tick_capture"]["params_id"])),
        ("tickcapture_v1", "ae7ed9951344", v1_params_id),
    ]

    for strategy_id, build_id, params_id in variants:
        job_id = _compute_job_id(repo_root, build_id, params_id, scenario_id)
        t0 = time.time()
        _run_cli(
            repo_root,
            [
                "run-job",
                "--strategy-id",
                strategy_id,
                "--build-id",
                build_id,
                "--params-id",
                params_id,
                "--scenario-id",
                scenario_id,
                "--ctrader-bin",
                engine_bin,
            ],
            db_path=bench_db,
        )
        elapsed = time.time() - t0
        tf = _resolve_tick_file(repo_root, job_id, symbol, strategy_id)
        jobs.append(
            JobResult(
                label=f"{strategy_id} {start}..{end}",
                strategy_id=strategy_id,
                build_id=build_id,
                params_id=params_id,
                scenario_id=scenario_id,
                job_id=job_id,
                elapsed_s=elapsed,
                tick_file=str(tf) if tf else None,
                tick_file_bytes=tf.stat().st_size if tf and tf.is_file() else None,
            )
        )

    out = {
        "bench_db": str(bench_db),
        "scenario_id": scenario_id,
        "results": [j.__dict__ for j in jobs],
    }
    out_path = repo_root / "simons_approach" / "cycle_005" / "benchmarks" / "bench_results.json"
    out_path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(str(out_path))

    for j in jobs:
        print(f"{j.strategy_id} job_id={j.job_id} elapsed_s={j.elapsed_s:.2f} tick_file_bytes={j.tick_file_bytes} tick_file={j.tick_file}")

    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())

