from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from ..adapters.ctrader.direct_runner import RUN_DONE_MARK
from ..core.artifacts import ArtifactPaths


@dataclass(frozen=True)
class JobCompletion:
    job_id: str
    ok: bool
    reason: str
    has_run_ok: bool
    has_report_json: bool
    has_report_html: bool


def _safe_connect(store: Any):
    try:
        return store._connect()  # noqa: SLF001 (intentional best-effort integration)
    except Exception:
        return None


def check_job_completion(paths: ArtifactPaths, *, job_id: str, store: Optional[Any] = None) -> JobCompletion:
    raw = paths.job_raw_dir(job_id)
    has_run_ok = (raw / RUN_DONE_MARK).is_file()
    has_report_json = (raw / "report.json").is_file()
    has_report_html = (raw / "report.html").is_file()

    if has_run_ok:
        return JobCompletion(
            job_id=job_id,
            ok=True,
            reason=".RUN.OK present",
            has_run_ok=has_run_ok,
            has_report_json=has_report_json,
            has_report_html=has_report_html,
        )

    if has_report_json:
        return JobCompletion(
            job_id=job_id,
            ok=True,
            reason="report.json present",
            has_run_ok=has_run_ok,
            has_report_json=has_report_json,
            has_report_html=has_report_html,
        )

    if store is not None:
        con = _safe_connect(store)
        try:
            if con is not None:
                row = con.execute("SELECT status FROM runs WHERE job_id = ?", [job_id]).fetchone()
                if row and str(row[0]) == "ok":
                    return JobCompletion(
                        job_id=job_id,
                        ok=True,
                        reason="runs.status == ok",
                        has_run_ok=has_run_ok,
                        has_report_json=has_report_json,
                        has_report_html=has_report_html,
                    )
        except Exception:
            pass
        finally:
            if con is not None:
                con.close()

    return JobCompletion(
        job_id=job_id,
        ok=False,
        reason="incomplete",
        has_run_ok=has_run_ok,
        has_report_json=has_report_json,
        has_report_html=has_report_html,
    )


def is_job_complete(paths: ArtifactPaths, *, job_id: str, store: Optional[Any] = None) -> bool:
    return bool(check_job_completion(paths, job_id=job_id, store=store).ok)

