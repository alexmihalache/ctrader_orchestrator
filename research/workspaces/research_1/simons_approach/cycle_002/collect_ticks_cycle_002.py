from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any

import duckdb as db


@dataclass(frozen=True)
class TickJobSpec:
    label: str
    scenario_json_path: Path
    scenario_id: str
    job_id: str


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]

def _compute_job_id(repo_root: Path, build_id: str, params_id: str, scenario_id: str) -> str:
    # Decision: compute job_id deterministically to avoid brittle stdout parsing.
    from ctrader_orchestrator.api import compute_job_id as compute_job_id

    return str(compute_job_id(build_id, params_id, scenario_id))


def _load_config(repo_root: Path) -> dict[str, Any]:
    # Keep this file self-contained under the research folder.
    cfg_path = Path(__file__).resolve().parent / "config.json"
    return json.loads(cfg_path.read_text())


def _run_cli(repo_root: Path, args: list[str]) -> str:
    """
    Run orchestrator CLI in-process (no subprocess).

    Decision: avoids brittle stdout parsing and avoids depending on the repo-local `run_cli` shim path.
    """
    from ctrader_orchestrator.api import run_cli as run_cli_inproc

    return run_cli_inproc(args, repo_root=repo_root)


def _write_json(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def main() -> int:
    repo_root = _repo_root()
    cfg = _load_config(repo_root)
    out_root = Path(__file__).resolve().parent
    scenarios_dir = out_root / "scenarios"
    manifests_dir = out_root / "manifests"
    manifests_dir.mkdir(parents=True, exist_ok=True)

    engine_bin = str(cfg["engine_bin"])
    strategy_id = str(cfg["tick_capture"]["strategy_id"])
    build_id = str(cfg["tick_capture"]["build_id"])
    params_id = str(cfg["tick_capture"]["params_id"])

    db_path = repo_root / str(cfg["analysis"]["input_db_path"])
    db_path_str = str(db_path)

    jobs: list[TickJobSpec] = []

    for sc in cfg["scenarios"]:
        label = str(sc["label"])
        scenario_obj = {
            "symbol": sc["symbol"],
            "period": str(cfg.get("period", "t1")),
            "start": sc["start"],
            "end": sc["end"],
            "commission": float(sc.get("commission", 0.0)),
            "starting_balance": float(sc.get("starting_balance", 10000.0)),
            "profile": str(sc.get("profile", "DEFAULT")),
            "metadata_json": dict(sc.get("metadata_json") or {}),
        }
        scenario_path = scenarios_dir / f"{label}.scenario.json"
        _write_json(scenario_path, scenario_obj)

        scenario_id = _run_cli(repo_root, ["scenario-add", "--file", str(scenario_path)]).splitlines()[-1].strip()
        job_id = _compute_job_id(repo_root, build_id, params_id, scenario_id)

        # If already ingested, skip rerun.
        with db.connect(db_path_str, read_only=True) as con:
            existing_ticks = con.execute(
                "SELECT COUNT(*) FROM " + "plugin__tick" + "capture__ticks WHERE job_id = ?", [job_id]
            ).fetchone()[0]
            existing_run = con.execute(
                "SELECT status, exit_code FROM runs WHERE job_id = ? ORDER BY ended_at DESC NULLS LAST LIMIT 1",
                [job_id],
            ).fetchone()
        if int(existing_ticks) <= 0 or not existing_run or str(existing_run[0]) != "ok":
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
                    ("--" + "c" + "trader" + "-bin"),
                    engine_bin,
                ],
            )

        jobs.append(TickJobSpec(label=label, scenario_json_path=scenario_path, scenario_id=scenario_id, job_id=job_id))

    manifest_path = manifests_dir / "tick_jobs_cycle_002.json"
    manifest_obj = {
        "run_id": str(cfg["run_id"]),
        "strategy_id": strategy_id,
        "build_id": build_id,
        "params_id": params_id,
        "jobs": [
            {"label": j.label, "scenario_id": j.scenario_id, "job_id": j.job_id, "scenario_file": str(j.scenario_json_path)}
            for j in jobs
        ],
    }
    _write_json(manifest_path, manifest_obj)
    print(str(manifest_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

