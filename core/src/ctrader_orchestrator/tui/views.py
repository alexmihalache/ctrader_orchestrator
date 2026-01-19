from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Optional

from ..analysis.metrics import extract_report_metrics
from ..analysis.report_json import load_report_json
from ..core.artifacts import ArtifactPaths
from ..core.registry import JsonFileRegistry
from ..store.duckdb_store import make_store
from . import UiMode, resolve_ui


def _safe_connect(store: Any):
    try:
        return store._connect()  # noqa: SLF001
    except Exception:
        return None


def _ansi_table(rows: list[dict[str, Any]], *, max_cols: int = 12, max_width: int = 120) -> str:
    if not rows:
        return "(no rows)"
    cols = list(rows[0].keys())[:max_cols]
    # Compute widths.
    widths = {c: min(30, max(len(c), max(len(str(r.get(c, ""))) for r in rows[:50]))) for c in cols}
    total = sum(widths.values()) + 3 * (len(cols) - 1)
    if total > max_width:
        # Shrink evenly.
        over = total - max_width
        per = max(1, over // len(cols))
        for c in cols:
            widths[c] = max(8, widths[c] - per)

    def fmt(v: Any, w: int) -> str:
        s = str(v)
        return s if len(s) <= w else (s[: max(0, w - 1)] + "…")

    head = " | ".join(fmt(c, widths[c]).ljust(widths[c]) for c in cols)
    sep = "-+-".join("-" * widths[c] for c in cols)
    body = [" | ".join(fmt(r.get(c, ""), widths[c]).ljust(widths[c]) for c in cols) for r in rows]
    return "\n".join([head, sep, *body])


def render_rows(rows: list[dict[str, Any]], *, title: str, ui: UiMode = "auto") -> None:
    mode = resolve_ui(ui)
    if mode == "ansi":
        print(title)
        print(_ansi_table(rows))
        return

    from rich.console import Console
    from rich.table import Table

    t = Table(title=title, show_lines=False)
    if not rows:
        Console().print(t)
        Console().print("(no rows)")
        return
    cols = list(rows[0].keys())
    for c in cols:
        t.add_column(str(c))
    for r in rows:
        t.add_row(*[str(r.get(c, "")) for c in cols])
    Console().print(t)


def compare_jobs(
    *,
    repo_root: Path,
    artifacts_root: Path,
    db_path: Path,
    job_ids: list[str],
    ui: UiMode = "auto",
) -> None:
    paths = ArtifactPaths(root=artifacts_root)
    store = make_store(
        db_path=db_path,
        schema_sql_path=Path(__file__).resolve().parents[1] / "store" / "schema.sql",
        read_only=True,
        ensure_schema=False,
    )
    con = _safe_connect(store)

    rows: list[dict[str, Any]] = []
    jm: dict[str, dict[str, Any]] = {}
    try:
        if con is not None:
            res = con.execute(
                """
                SELECT job_id, symbol, period, net_profit, roi, ending_equity, max_equity_drawdown_percent, total_trades
                FROM job_metrics
                WHERE job_id IN (SELECT * FROM UNNEST(?))
                """,
                [job_ids],
            ).fetchall()
            for r in res:
                jm[str(r[0])] = {
                    "symbol": r[1],
                    "period": r[2],
                    "net_profit": r[3],
                    "roi": r[4],
                    "ending_equity": r[5],
                    "max_dd_pct": r[6],
                    "total_trades": r[7],
                }
    except Exception:
        jm = {}
    finally:
        if con is not None:
            con.close()

    for jid in job_ids:
        m = jm.get(jid)
        if m is None:
            # Fallback: read report.json directly (best-effort).
            report = paths.job_raw_dir(jid) / "report.json"
            if report.is_file():
                try:
                    raw = extract_report_metrics(load_report_json(report), job_id=jid)
                    m = {
                        "symbol": raw.get("symbol"),
                        "period": raw.get("period"),
                        "net_profit": raw.get("netProfit"),
                        "roi": raw.get("roi"),
                        "ending_equity": raw.get("endingEquity"),
                        "max_dd_pct": raw.get("maxEquityDrawdownPercent"),
                        "total_trades": raw.get("totalTrades"),
                    }
                except Exception:
                    m = {}
            else:
                m = {}

        rows.append({"job_id": jid, **m})

    render_rows(rows, title="compare-jobs", ui=ui)


def explore_sweep(
    *,
    artifacts_root: Path,
    db_path: Path,
    build_id: str,
    scenario_id: str,
    limit: int = 50,
    ui: UiMode = "auto",
) -> None:
    store = make_store(
        db_path=db_path,
        schema_sql_path=Path(__file__).resolve().parents[1] / "store" / "schema.sql",
        read_only=True,
        ensure_schema=False,
    )
    con = _safe_connect(store)

    rows: list[dict[str, Any]] = []
    try:
        if con is not None:
            res = con.execute(
                """
                SELECT r.job_id, r.status, jm.net_profit, jm.roi, jm.total_trades, jm.max_equity_drawdown_percent
                FROM runs r
                LEFT JOIN job_metrics jm ON jm.job_id = r.job_id
                WHERE r.build_id = ? AND r.scenario_id = ?
                ORDER BY jm.net_profit DESC NULLS LAST
                LIMIT ?
                """,
                [build_id, scenario_id, int(limit)],
            ).fetchall()
            for r in res:
                rows.append(
                    {
                        "job_id": r[0],
                        "status": r[1],
                        "net_profit": r[2],
                        "roi": r[3],
                        "total_trades": r[4],
                        "max_dd_pct": r[5],
                    }
                )
    except Exception:
        rows = []
    finally:
        if con is not None:
            con.close()

    if rows:
        render_rows(rows, title=f"explore-sweep build_id={build_id} scenario_id={scenario_id}", ui=ui)
        return

    # Fallback: list registry jobs.
    reg = JsonFileRegistry(artifacts_root)
    reg_dir = artifacts_root / "registry" / "jobs"
    paths = ArtifactPaths(root=artifacts_root)

    matching_job_ids: list[str] = []
    for p in reg_dir.glob("*.json"):
        try:
            job_id = p.stem
            j = reg.get_job(job_id)
            if not j:
                continue
            if j.build_id != build_id or j.scenario_id != scenario_id:
                continue
            matching_job_ids.append(job_id)
        except Exception:
            continue

    # Prefer DuckDB metrics for ordering if available, even if runs table is missing.
    con2 = _safe_connect(store)
    try:
        if con2 is not None and matching_job_ids:
            res2 = con2.execute(
                """
                SELECT job_id, net_profit, roi, total_trades, max_equity_drawdown_percent
                FROM job_metrics
                WHERE job_id IN (SELECT * FROM UNNEST(?))
                ORDER BY net_profit DESC NULLS LAST
                LIMIT ?
                """,
                [matching_job_ids, int(limit)],
            ).fetchall()
            if res2:
                rows = [
                    {
                        "job_id": r[0],
                        "net_profit": r[1],
                        "roi": r[2],
                        "total_trades": r[3],
                        "max_dd_pct": r[4],
                    }
                    for r in res2
                ]
                render_rows(rows, title=f"explore-sweep (job_metrics) build_id={build_id} scenario_id={scenario_id}", ui=ui)
                return
    except Exception:
        pass
    finally:
        if con2 is not None:
            con2.close()

    # Last resort: read report.json directly and sort by netProfit desc.
    rows = []
    for job_id in matching_job_ids:
        report = paths.job_raw_dir(job_id) / "report.json"
        if not report.is_file():
            continue
        try:
            raw = extract_report_metrics(load_report_json(report), job_id=job_id)
            rows.append(
                {
                    "job_id": job_id,
                    "net_profit": raw.get("netProfit"),
                    "roi": raw.get("roi"),
                    "total_trades": raw.get("totalTrades"),
                }
            )
        except Exception:
            continue

    rows.sort(key=lambda r: (r["net_profit"] is None, -(float(r["net_profit"] or 0.0)), str(r["job_id"])))
    render_rows(
        rows[: int(limit)],
        title=f"explore-sweep (fallback) build_id={build_id} scenario_id={scenario_id}",
        ui=ui,
    )

