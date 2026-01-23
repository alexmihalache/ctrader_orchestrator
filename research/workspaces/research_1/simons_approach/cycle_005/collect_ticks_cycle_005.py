from __future__ import annotations

import gzip
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from io import StringIO
from pathlib import Path
from typing import Any, Literal

import duckdb as db


CleanupMode = Literal["none", "gzip"]


@dataclass(frozen=True)
class TickJobSpec:
    label: str
    scenario_json_path: Path
    scenario_id: str
    job_id: str
    day: str


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_config() -> dict[str, Any]:
    cfg_path = Path(__file__).resolve().parent / "config.json"
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def _run_cli(repo_root: Path, args: list[str]) -> str:
    """
    Run orchestrator CLI in-process (no subprocess).

    Decision: avoids brittle stdout parsing and keeps job_id/scenario_id deterministic via canonical hashing.
    """
    from ctrader_orchestrator.api import run_cli as run_cli_inproc

    return run_cli_inproc(args, repo_root=repo_root)


def _compute_job_id(repo_root: Path, build_id: str, params_id: str, scenario_id: str) -> str:
    from ctrader_orchestrator.api import compute_job_id as compute_job_id

    return str(compute_job_id(build_id, params_id, scenario_id))


def _write_json(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _iter_weekdays(start: date, n: int) -> list[date]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d = d + timedelta(days=1)
    return out


def _next_weekday(d: date) -> date:
    nd = d
    while nd.weekday() >= 5:
        nd = nd + timedelta(days=1)
    return nd


def _ticks_count(con: db.DuckDBPyConnection, job_id: str) -> int:
    return int(con.execute("SELECT COUNT(*) FROM plugin__tickcapture__ticks WHERE job_id = ?", [job_id]).fetchone()[0])


def _run_status_ok(con: db.DuckDBPyConnection, job_id: str) -> bool:
    row = con.execute(
        "SELECT status, exit_code FROM runs WHERE job_id = ? ORDER BY ended_at DESC NULLS LAST LIMIT 1",
        [job_id],
    ).fetchone()
    if not row:
        return False
    return str(row[0]) == "ok" and (row[1] is None or int(row[1]) == 0)


def _resolve_tick_file_path(repo_root: Path, job_id: str, symbol: str) -> Path | None:
    """
    Safest linkage: read `resolved_params.json` written under artifacts/jobs/<job_id>/raw and reconstruct
    the plugin-owned tick file path.
    """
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
        base / f"{symbol}_ticks__{suffix}.txt.gz",
        base / f"{symbol}_ticks__{suffix}.txt",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def _gzip_file(src: Path) -> Path:
    dst = src.with_suffix(src.suffix + ".gz")
    if dst.is_file() and dst.stat().st_size > 0:
        return dst
    with src.open("rb") as f_in, gzip.open(dst, "wb", compresslevel=6) as f_out:
        while True:
            chunk = f_in.read(1024 * 1024)
            if not chunk:
                break
            f_out.write(chunk)
    return dst


def main() -> int:
    repo_root = _repo_root()
    cfg = _load_config()

    out_root = Path(__file__).resolve().parent
    scenarios_dir = out_root / "scenarios"
    manifests_dir = out_root / "manifests"
    manifests_dir.mkdir(parents=True, exist_ok=True)

    engine_bin = str(cfg["engine_bin"])
    symbol = str(cfg["symbol"])
    period = str(cfg.get("period", "t1"))

    strategy_id = str(cfg["tick_capture"]["strategy_id"])
    build_id = str(cfg["tick_capture"]["build_id"])
    params_id = str(cfg["tick_capture"]["params_id"])

    date_plan = dict(cfg.get("date_plan") or {})
    start_date = datetime.strptime(str(date_plan["start_date"]), "%Y-%m-%d").date()
    n_days = int(date_plan["trading_days"])
    day_start = str(date_plan.get("day_start_hhmm", "00:00"))
    day_end = str(date_plan.get("day_end_hhmm", "23:59"))

    cleanup_mode: CleanupMode = str((cfg.get("collection") or {}).get("cleanup_mode", "gzip")).strip().lower()  # type: ignore[assignment]
    if cleanup_mode not in ("none", "gzip"):
        cleanup_mode = "gzip"
    verify_min_ticks = int((cfg.get("collection") or {}).get("verify_min_ticks", 0))

    db_path = (repo_root / str(cfg["analysis"]["input_db_path"])).resolve()
    db_path_str = str(db_path)

    jobs: list[TickJobSpec] = []

    manifest_path = manifests_dir / f"tick_jobs_cycle_005__{symbol}.json"
    # Incremental manifest write: allows safe resume and audit even if the run is interrupted.
    # Decision: manifest is append-only by `day` so we can switch collectors (v0 -> v1) without duplicating days.
    if manifest_path.is_file():
        manifest_obj = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest_obj, dict):
            raise RuntimeError(f"Invalid manifest JSON: {manifest_path}")
        manifest_obj.setdefault("jobs", [])
        if not isinstance(manifest_obj["jobs"], list):
            raise RuntimeError(f"Invalid manifest jobs list: {manifest_path}")
    else:
        manifest_obj = {
            "run_id": str(cfg["run_id"]),
            "symbol": symbol,
            "period": period,
            "date_plan": {"start_date": start_date.isoformat(), "trading_days": n_days},
            "jobs": [],
        }

    existing_jobs = [j for j in manifest_obj.get("jobs", []) if isinstance(j, dict)]
    attempted_days = {str(j.get("day")) for j in existing_jobs if j.get("day")}

    # Count "ok" days (what we actually care about for the 90-day target).
    # Back-compat: for older entries without explicit status, infer ok if a tick file path is present.
    ok_days = set()
    for j in existing_jobs:
        day = str(j.get("day") or "")
        if not day:
            continue
        status = str(j.get("status") or "").strip().lower()
        if status == "ok":
            ok_days.add(day)
            continue
        if status:
            continue
        # Infer "ok" if a tick file path is present (v0/v1).
        tf = j.get("ticks_gz_file")
        if isinstance(tf, str) and tf:
            ok_days.add(day)

    def _update_progress() -> None:
        failed = 0
        for jj in manifest_obj.get("jobs", []):
            if not isinstance(jj, dict):
                continue
            if str(jj.get("status") or "").strip().lower() == "failed":
                failed += 1
        manifest_obj["progress"] = {
            "target_ok_days": n_days,
            "ok_days": len(ok_days),
            "attempted_days": len({str(j.get("day")) for j in manifest_obj.get("jobs", []) if isinstance(j, dict) and j.get("day")}),
            "failed_days": failed,
        }

    # Determine where to resume from (next calendar day after the latest attempted day).
    if attempted_days:
        last_attempted = max(attempted_days)
        cursor_day = date.fromisoformat(last_attempted) + timedelta(days=1)
    else:
        cursor_day = start_date

    # Safety: stop if we advance too far in calendar time without reaching target.
    max_calendar_days = int((cfg.get("date_plan") or {}).get("max_calendar_days", 220))
    consecutive_failures = 0

    # Keep collecting until we have N successful (non-zero) tick days.
    while len(ok_days) < n_days:
        if max_calendar_days <= 0:
            raise RuntimeError("max_calendar_days must be > 0")
        if (cursor_day - start_date).days > max_calendar_days:
            raise RuntimeError(f"Exceeded max_calendar_days={max_calendar_days} without reaching {n_days} ok days.")

        cursor_day = _next_weekday(cursor_day)
        day = cursor_day.isoformat()
        cursor_day = cursor_day + timedelta(days=1)

        if day in attempted_days:
            continue

        label = f"{symbol}__{day}_full_day"
        scenario_obj = {
            "symbol": symbol,
            "period": period,
            "start": f"{day} {day_start}",
            "end": f"{day} {day_end}",
            "commission": 0.0,
            "starting_balance": 10000.0,
            "profile": "DEFAULT",
            "metadata_json": {"cycle": "cycle_005", "label": label, "day": day},
        }

        scenario_path = scenarios_dir / f"{label}.scenario.json"
        _write_json(scenario_path, scenario_obj)

        scenario_id = _run_cli(repo_root, ["scenario-add", "--file", str(scenario_path)]).splitlines()[-1].strip()
        job_id = _compute_job_id(repo_root, build_id, params_id, scenario_id)

        # Check existing ingestion/run status (must close connection before calling run-job, to avoid config conflicts).
        with db.connect(db_path_str, read_only=True) as con:
            existing_ticks = _ticks_count(con, job_id)
            ok_run = _run_status_ok(con, job_id)

        if existing_ticks <= 0 or not ok_run:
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
            )

        # Verify ingestion.
        with db.connect(db_path_str, read_only=True) as con:
            ingested = _ticks_count(con, job_id)

        tick_file = _resolve_tick_file_path(repo_root, job_id, symbol)
        tick_path_str: str | None = str(tick_file) if tick_file else None

        gz_path: str | None = None
        if tick_file:
            if tick_file.suffix == ".gz":
                gz_path = str(tick_file)
            elif cleanup_mode == "gzip":
                gz = _gzip_file(tick_file)
                if gz.is_file() and gz.stat().st_size > 0:
                    try:
                        tick_file.unlink()
                    except Exception:
                        pass
                gz_path = str(gz)

        status = "ok"
        error_msg: str | None = None

        if verify_min_ticks and ingested < verify_min_ticks:
            # Do NOT crash the whole 90-day run; record the failure and move on (holidays/console errors happen).
            status = "failed"
            error_msg = f"Too few ticks ingested: {ingested} < {verify_min_ticks}"
            consecutive_failures += 1
        else:
            consecutive_failures = 0
            ok_days.add(day)

        if consecutive_failures >= 5:
            raise RuntimeError("Too many consecutive failed days; stopping to avoid burning cycles.")

        spec = TickJobSpec(label=label, scenario_json_path=scenario_path, scenario_id=scenario_id, job_id=job_id, day=day)
        jobs.append(spec)

        manifest_obj["jobs"].append(
            {
                "label": spec.label,
                "day": spec.day,
                "scenario_id": spec.scenario_id,
                "job_id": spec.job_id,
                "scenario_file": str(spec.scenario_json_path),
                "tick_file": tick_path_str,
                "ticks_gz_file": gz_path,
                "ingested_ticks": ingested,
                "status": status,
                "error": error_msg,
                "collector": {"strategy_id": strategy_id, "build_id": build_id, "params_id": params_id},
            }
        )
        attempted_days.add(day)
        _update_progress()
        _write_json(manifest_path, manifest_obj)

        if status == "ok":
            print(f"[cycle_005] ok {label} job_id={job_id} ticks={ingested} ok_days={len(ok_days)}/{n_days}")
        else:
            print(f"[cycle_005] FAIL {label} job_id={job_id} ticks={ingested} :: {error_msg}")

    print(str(manifest_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

