from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from ..store.duckdb_store import make_store
from . import UiMode, resolve_ui
from .views import render_rows


def _safe_connect(store: Any):
    try:
        return store._connect()  # noqa: SLF001
    except Exception:
        return None


def dashboard(*, artifacts_root: Path, db_path: Path, since_hours: int = 24, limit: int = 10, ui: UiMode = "auto") -> None:
    """
    Simple read-only dashboard over `runs` + `job_metrics`.
    """
    store = make_store(
        db_path=db_path,
        schema_sql_path=Path(__file__).resolve().parents[1] / "store" / "schema.sql",
        read_only=True,
        ensure_schema=False,
    )
    con = _safe_connect(store)
    if con is None:
        render_rows([], title="dashboard (duckdb unavailable)", ui=ui)
        print("duckdb unavailable: install dependencies or run inside the repo venv.")
        return

    since = datetime.now(tz=timezone.utc) - timedelta(hours=int(since_hours))

    try:
        status_rows = con.execute("SELECT status, COUNT(*) AS n FROM runs GROUP BY status ORDER BY n DESC").fetchall()
        top_rows = con.execute(
            """
            SELECT r.job_id, r.status, jm.net_profit, jm.roi, jm.total_trades
            FROM runs r
            LEFT JOIN job_metrics jm ON jm.job_id = r.job_id
            WHERE r.ended_at IS NULL OR r.ended_at >= ?
            ORDER BY jm.net_profit DESC NULLS LAST
            LIMIT ?
            """,
            [since.replace(tzinfo=None), int(limit)],
        ).fetchall()
        recent_rows = con.execute(
            """
            SELECT job_id, status, ended_at
            FROM runs
            WHERE ended_at IS NOT NULL AND ended_at >= ?
            ORDER BY ended_at DESC
            LIMIT ?
            """,
            [since.replace(tzinfo=None), int(limit)],
        ).fetchall()
    finally:
        con.close()

    render_rows([{"status": r[0], "n": r[1]} for r in status_rows], title="dashboard: runs by status", ui=ui)
    render_rows(
        [{"job_id": r[0], "status": r[1], "net_profit": r[2], "roi": r[3], "total_trades": r[4]} for r in top_rows],
        title=f"dashboard: top net_profit (last ~{since_hours}h)",
        ui=ui,
    )
    render_rows(
        [{"job_id": r[0], "status": r[1], "ended_at": str(r[2] or "")} for r in recent_rows],
        title=f"dashboard: recent ended (last ~{since_hours}h)",
        ui=ui,
    )


def _dir_size_bytes(path: Path) -> int:
    total = 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except Exception:
            continue
    return total


def _human_bytes(n: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    x = float(n)
    for u in units:
        if x < 1024 or u == units[-1]:
            return f"{x:.2f}{u}"
        x /= 1024.0
    return f"{x:.2f}TB"


def analyze_artifacts(*, artifacts_root: Path, ui: UiMode = "auto") -> None:
    """
    Storage breakdown of artifacts/ (read-only).
    """
    parts = ["jobs", "builds", "registry", "materialized_cbotsets", "plugins"]
    rows = []
    for name in parts:
        p = artifacts_root / name
        if not p.exists():
            rows.append({"path": str(p), "size": "0B"})
            continue
        rows.append({"path": str(p), "size": _human_bytes(_dir_size_bytes(p))})

    render_rows(rows, title="analyze-artifacts: size breakdown", ui=ui)

