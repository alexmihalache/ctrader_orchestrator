from __future__ import annotations

# cSpell:ignore duckdb jsonl mtime noqa roi utf jid

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from ..analysis.metrics import extract_report_metrics
from ..analysis.report_json import load_report_json
from ..core.artifacts import ArtifactPaths
from ..core.ids import job_id as compute_job_id
from ..core.ids import params_id as compute_params_id
from ..store.duckdb_store import make_store
from ..workflow.manifest import parse_manifest_jsonl
from ..workflow.resume import check_job_completion
from . import UiMode, resolve_ui
from .ansi import clear_screen, progress_bar, rule


def _utc_now() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _tail(path: Path, n: int = 10) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return lines[-n:]
    except Exception:
        return []


def _safe_connect(store: Any):
    try:
        return store._connect()  # noqa: SLF001
    except Exception:
        return None


@dataclass(frozen=True)
class JobSnapshot:
    job_id: str
    status: str
    has_report_json: bool
    has_run_ok: bool
    started_at: str
    ended_at: str
    net_profit: Optional[float]
    roi: Optional[float]
    tail_stdout: tuple[str, ...]
    tail_stderr: tuple[str, ...]


def snapshot_job(*, artifacts_root: Path, db_path: Path, job_id: str) -> JobSnapshot:
    paths = ArtifactPaths(root=artifacts_root)
    raw = paths.job_raw_dir(job_id)
    has_report_json = (raw / "report.json").is_file()
    has_run_ok = (raw / ".RUN.OK").is_file()

    try:
        store = make_store(
            db_path=db_path,
            schema_sql_path=Path(__file__).resolve().parents[1] / "store" / "schema.sql",
            read_only=True,
            ensure_schema=False,
        )
    except Exception:
        store = None
    status = "unknown"
    started_at = ""
    ended_at = ""
    con = _safe_connect(store) if store is not None else None
    try:
        if con is not None:
            row = con.execute("SELECT status, started_at, ended_at FROM runs WHERE job_id = ?", [job_id]).fetchone()
            if row:
                status = str(row[0])
                started_at = str(row[1] or "")
                ended_at = str(row[2] or "")
        else:
            status = "duckdb_unavailable_or_locked"
    except Exception:
        pass
    finally:
        if con is not None:
            con.close()

    net_profit = None
    roi = None
    if has_report_json:
        try:
            m = extract_report_metrics(load_report_json(raw / "report.json"), job_id=job_id)
            net_profit = float(m["netProfit"]) if m.get("netProfit") is not None else None
            roi = float(m["roi"]) if m.get("roi") is not None else None
        except Exception:
            pass

    return JobSnapshot(
        job_id=job_id,
        status=status,
        has_report_json=has_report_json,
        has_run_ok=has_run_ok,
        started_at=started_at,
        ended_at=ended_at,
        net_profit=net_profit,
        roi=roi,
        tail_stdout=tuple(_tail(raw / "stdout.log", 8)),
        tail_stderr=tuple(_tail(raw / "stderr.log", 5)),
    )


def _render_job_ansi(s: JobSnapshot) -> list[str]:
    lines: list[str] = []
    lines.append(rule(f"monitor-job {s.job_id}  {_utc_now()}"))
    lines.append(f"status={s.status}  run_ok={s.has_run_ok}  report.json={s.has_report_json}")
    if s.net_profit is not None or s.roi is not None:
        lines.append(f"netProfit={s.net_profit}  roi={s.roi}")
    if s.started_at or s.ended_at:
        lines.append(f"started_at={s.started_at}  ended_at={s.ended_at}")
    if s.tail_stdout:
        lines.append(rule("stdout.log (tail)","-"))
        lines.extend(s.tail_stdout)
    if s.tail_stderr:
        lines.append(rule("stderr.log (tail)","-"))
        lines.extend(s.tail_stderr)
    lines.append(rule("Ctrl+C to stop"))
    return lines


def monitor_job(
    *,
    artifacts_root: Path,
    db_path: Path,
    job_id: str,
    ui: UiMode = "auto",
    interval_s: float = 5.0,
    once: bool = False,
    duration_s: float = 0.0,
) -> None:
    mode = resolve_ui(ui)
    if mode == "rich":
        from .rich_ui import monitor_job_rich

        monitor_job_rich(
            artifacts_root=artifacts_root,
            db_path=db_path,
            job_id=job_id,
            interval_s=interval_s,
            once=once,
            duration_s=duration_s,
        )
        return

    deadline = time.time() + float(duration_s) if duration_s and duration_s > 0 else None
    while True:
        clear_screen()
        snap = snapshot_job(artifacts_root=artifacts_root, db_path=db_path, job_id=job_id)
        for line in _render_job_ansi(snap):
            print(line)
        if once:
            return
        if deadline is not None and time.time() >= deadline:
            return
        time.sleep(max(0.5, float(interval_s)))


@dataclass(frozen=True)
class WorkflowSnapshot:
    manifest_path: str
    total: int
    completed: int
    failures: int
    last_completed: tuple[str, ...]


def _read_failures_jsonl(path: Path) -> int:
    try:
        if not path.is_file():
            return 0
        return sum(1 for _ in path.read_text(encoding="utf-8").splitlines() if _.strip())
    except Exception:
        return 0


def snapshot_workflow(*, artifacts_root: Path, db_path: Path, manifest_path: Path, failures_jsonl: Optional[Path] = None) -> WorkflowSnapshot:
    paths = ArtifactPaths(root=artifacts_root)
    # Important: DuckDB places an exclusive lock during writes. Monitors must remain usable while a workflow is running,
    # so treat DuckDB as optional and fall back to filesystem markers when the DB is locked.
    try:
        store = make_store(
            db_path=db_path,
            schema_sql_path=Path(__file__).resolve().parents[1] / "store" / "schema.sql",
            read_only=True,
            ensure_schema=False,
        )
    except Exception:
        store = None
    jobs = parse_manifest_jsonl(manifest_path)
    jids = [compute_job_id(j.build_id, j.params_id, j.scenario_id) for j in jobs]

    completed = 0
    store_for_check = store if store is not None else None
    for jid in jids:
        if check_job_completion(paths, job_id=jid, store=store_for_check).ok:
            completed += 1

    fail_path = failures_jsonl or (manifest_path.parent / "failures.jsonl")
    failures = _read_failures_jsonl(fail_path)

    # Last completed jobs (restricted to this manifest) by mtime on job dir.
    jobs_dir = paths.jobs_dir()
    recent: list[str] = []
    try:
        jids_set = set(jids)
        candidates = [
            p
            for p in jobs_dir.iterdir()
            if p.is_dir() and p.name in jids_set and (p / "raw" / "report.json").is_file()
        ]
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        recent = [p.name for p in candidates[:5]]
    except Exception:
        recent = []

    return WorkflowSnapshot(
        manifest_path=str(manifest_path),
        total=len(jids),
        completed=completed,
        failures=failures,
        last_completed=tuple(recent),
    )


def _render_workflow_ansi(s: WorkflowSnapshot) -> list[str]:
    lines: list[str] = []
    lines.append(rule(f"monitor-workflow  {_utc_now()}"))
    lines.append(f"manifest: {s.manifest_path}")
    bar = progress_bar(s.completed, s.total, 50)
    pct = (s.completed / s.total * 100.0) if s.total else 0.0
    lines.append(f"Progress: [{bar}] {s.completed}/{s.total} ({pct:.1f}%)  failures={s.failures}")
    if s.last_completed:
        lines.append(rule("recent completed","-"))
        for jid in s.last_completed:
            lines.append(f"- {jid}")
    lines.append(rule("Ctrl+C to stop"))
    return lines


def monitor_workflow(
    *,
    artifacts_root: Path,
    db_path: Path,
    manifest_path: Path,
    failures_jsonl: Optional[Path] = None,
    ui: UiMode = "auto",
    interval_s: float = 5.0,
    once: bool = False,
    duration_s: float = 0.0,
) -> None:
    mode = resolve_ui(ui)
    if mode == "rich":
        from .rich_ui import monitor_workflow_rich

        monitor_workflow_rich(
            artifacts_root=artifacts_root,
            db_path=db_path,
            manifest_path=manifest_path,
            failures_jsonl=failures_jsonl,
            interval_s=interval_s,
            once=once,
            duration_s=duration_s,
        )
        return

    deadline = time.time() + float(duration_s) if duration_s and duration_s > 0 else None
    while True:
        clear_screen()
        snap = snapshot_workflow(
            artifacts_root=artifacts_root, db_path=db_path, manifest_path=manifest_path, failures_jsonl=failures_jsonl
        )
        for line in _render_workflow_ansi(snap):
            print(line)
        if once:
            return
        if deadline is not None and time.time() >= deadline:
            return
        time.sleep(max(0.5, float(interval_s)))


@dataclass(frozen=True)
class SweepSnapshot:
    total: int
    completed: int
    running: int
    error: int


def _iter_params_jsonl(path: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if not isinstance(obj, dict):
            raise ValueError(f"Each jsonl line must be a JSON object (line {i} of {path})")
        out.append(obj)
    return out


def snapshot_sweep(*, artifacts_root: Path, build_id: str, scenario_id: str, params_jsonl: Path) -> SweepSnapshot:
    paths = ArtifactPaths(root=artifacts_root)
    params = _iter_params_jsonl(params_jsonl)
    job_ids = [compute_job_id(build_id, compute_params_id(p), scenario_id) for p in params]

    completed = 0
    running = 0
    error = 0
    for jid in job_ids:
        raw = paths.job_raw_dir(jid)
        if (raw / ".RUN.OK").is_file():
            completed += 1
        elif (raw / ".RUN.START").is_file():
            running += 1
        elif raw.exists():
            error += 1
    return SweepSnapshot(total=len(job_ids), completed=completed, running=running, error=error)


def _render_sweep_ansi(s: SweepSnapshot) -> list[str]:
    lines: list[str] = []
    lines.append(rule(f"monitor-sweep  {_utc_now()}"))
    bar = progress_bar(s.completed, s.total, 50)
    pct = (s.completed / s.total * 100.0) if s.total else 0.0
    lines.append(f"Progress: [{bar}] {s.completed}/{s.total} ({pct:.1f}%)")
    lines.append(f"running={s.running}  error={s.error}")
    lines.append(rule("Ctrl+C to stop"))
    return lines


def monitor_sweep(
    *,
    artifacts_root: Path,
    build_id: str,
    scenario_id: str,
    params_jsonl: Path,
    ui: UiMode = "auto",
    interval_s: float = 5.0,
    once: bool = False,
    duration_s: float = 0.0,
) -> None:
    mode = resolve_ui(ui)
    if mode == "rich":
        from .rich_ui import monitor_sweep_rich

        monitor_sweep_rich(
            artifacts_root=artifacts_root,
            build_id=build_id,
            scenario_id=scenario_id,
            params_jsonl=params_jsonl,
            interval_s=interval_s,
            once=once,
            duration_s=duration_s,
        )
        return

    deadline = time.time() + float(duration_s) if duration_s and duration_s > 0 else None
    while True:
        clear_screen()
        snap = snapshot_sweep(artifacts_root=artifacts_root, build_id=build_id, scenario_id=scenario_id, params_jsonl=params_jsonl)
        for line in _render_sweep_ansi(snap):
            print(line)
        if once:
            return
        if deadline is not None and time.time() >= deadline:
            return
        time.sleep(max(0.5, float(interval_s)))

