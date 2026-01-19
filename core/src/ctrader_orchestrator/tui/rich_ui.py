from __future__ import annotations

# cSpell:ignore roi

import time
from pathlib import Path
from typing import Optional

from rich.console import Console  # type: ignore[import-not-found]
from rich.live import Live  # type: ignore[import-not-found]
from rich.panel import Panel  # type: ignore[import-not-found]
from rich.table import Table  # type: ignore[import-not-found]

from .monitor import snapshot_job, snapshot_sweep, snapshot_workflow


def monitor_job_rich(
    *,
    artifacts_root: Path,
    db_path: Path,
    job_id: str,
    interval_s: float,
    once: bool,
    duration_s: float = 0.0,
) -> None:
    console = Console()

    def render():
        s = snapshot_job(artifacts_root=artifacts_root, db_path=db_path, job_id=job_id)
        t = Table(title=f"Job {s.job_id}", show_lines=False)
        t.add_column("field")
        t.add_column("value")
        t.add_row("status", s.status)
        t.add_row("run_ok", str(s.has_run_ok))
        t.add_row("report.json", str(s.has_report_json))
        if s.net_profit is not None:
            t.add_row("netProfit", str(s.net_profit))
        if s.roi is not None:
            t.add_row("roi", str(s.roi))
        if s.started_at:
            t.add_row("started_at", s.started_at)
        if s.ended_at:
            t.add_row("ended_at", s.ended_at)

        logs = ""
        if s.tail_stdout:
            logs += "stdout.log (tail)\n" + "\n".join(s.tail_stdout) + "\n"
        if s.tail_stderr:
            logs += "stderr.log (tail)\n" + "\n".join(s.tail_stderr) + "\n"

        return Panel.fit(t, border_style="blue"), Panel(logs.rstrip() or "(no logs yet)", title="Logs", border_style="dim")

    if once:
        a, b = render()
        console.print(a)
        console.print(b)
        return

    deadline = time.time() + float(duration_s) if duration_s and duration_s > 0 else None
    with Live(console=console, refresh_per_second=max(1, int(1.0 / max(0.5, interval_s))), screen=True) as live:
        while True:
            a, b = render()
            grid = Table.grid(expand=True)
            grid.add_row(a)
            grid.add_row(b)
            live.update(Panel.fit(grid, title="monitor-job"))
            time.sleep(max(0.5, float(interval_s)))
            if deadline is not None and time.time() >= deadline:
                return


def monitor_workflow_rich(
    *,
    artifacts_root: Path,
    db_path: Path,
    manifest_path: Path,
    failures_jsonl: Optional[Path],
    interval_s: float,
    once: bool,
    duration_s: float = 0.0,
) -> None:
    console = Console()

    def render():
        s = snapshot_workflow(
            artifacts_root=artifacts_root, db_path=db_path, manifest_path=manifest_path, failures_jsonl=failures_jsonl
        )
        t = Table(title="Workflow", show_lines=False)
        t.add_column("field")
        t.add_column("value")
        t.add_row("manifest", s.manifest_path)
        t.add_row("completed", f"{s.completed}/{s.total}")
        t.add_row("failures", str(s.failures))
        r = Table(title="Recent completed", show_lines=False)
        r.add_column("job_id")
        for jid in s.last_completed:
            r.add_row(jid)
        return Panel.fit(t, border_style="blue"), Panel.fit(r, border_style="dim")

    if once:
        a, b = render()
        console.print(a)
        console.print(b)
        return

    deadline = time.time() + float(duration_s) if duration_s and duration_s > 0 else None
    with Live(console=console, refresh_per_second=max(1, int(1.0 / max(0.5, interval_s))), screen=True) as live:
        while True:
            a, b = render()
            grid = Table.grid(expand=True)
            grid.add_row(a)
            grid.add_row(b)
            live.update(Panel.fit(grid, title="monitor-workflow"))
            time.sleep(max(0.5, float(interval_s)))
            if deadline is not None and time.time() >= deadline:
                return


def monitor_sweep_rich(
    *,
    artifacts_root: Path,
    build_id: str,
    scenario_id: str,
    params_jsonl: Path,
    interval_s: float,
    once: bool,
    duration_s: float = 0.0,
) -> None:
    console = Console()

    def render():
        s = snapshot_sweep(artifacts_root=artifacts_root, build_id=build_id, scenario_id=scenario_id, params_jsonl=params_jsonl)
        t = Table(title="Sweep", show_lines=False)
        t.add_column("field")
        t.add_column("value")
        t.add_row("build_id", build_id)
        t.add_row("scenario_id", scenario_id)
        t.add_row("completed", f"{s.completed}/{s.total}")
        t.add_row("running", str(s.running))
        t.add_row("error", str(s.error))
        return Panel.fit(t, border_style="blue")

    if once:
        console.print(render())
        return

    deadline = time.time() + float(duration_s) if duration_s and duration_s > 0 else None
    with Live(console=console, refresh_per_second=max(1, int(1.0 / max(0.5, interval_s))), screen=True) as live:
        while True:
            live.update(render())
            time.sleep(max(0.5, float(interval_s)))
            if deadline is not None and time.time() >= deadline:
                return

