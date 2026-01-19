from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional, Protocol

from ...analysis.metrics import extract_report_metrics
from ...analysis.report_json import load_report_json
from .report_parser import parse_ctrader_report_html


class _Store(Protocol):
    def replace_trades(self, job_id: str, rows: list[dict[str, Any]]) -> None: ...
    def replace_daily_metrics(self, job_id: str, rows: list[dict[str, Any]]) -> None: ...
    def upsert_job_metrics(self, *, metrics: dict[str, Any]) -> None: ...


def _dt_from_ms(ms: Any) -> Optional[datetime]:
    try:
        return datetime.fromtimestamp(float(ms) / 1000.0, tz=timezone.utc).replace(tzinfo=None)
    except Exception:
        return None


def _date_from_ms(ms: Any) -> Optional[date]:
    dt = _dt_from_ms(ms)
    return dt.date() if dt else None


def extract_trades(report: dict[str, Any]) -> list[dict[str, Any]]:
    items = (((report.get("history") or {}).get("items")) or [])
    if not isinstance(items, list):
        return []

    out: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        open_ms = item.get("openTime") or item.get("entryTime")
        close_ms = item.get("closeTime") or item.get("exitTime")
        if not open_ms or not close_ms:
            continue
        out.append(
            {
                "trade_id": str(item.get("id", "")),
                "open_time": _dt_from_ms(open_ms),
                "close_time": _dt_from_ms(close_ms),
                "direction": str(item.get("direction", "") or "UNKNOWN").upper(),
                "size": float(item.get("volume", 0.0) or 0.0),
                "entry_price": float(item.get("entryPrice", 0.0) or 0.0),
                # cTrader report.json uses closePrice (history.items[].closePrice).
                "exit_price": float(item.get("exitPrice") or item.get("closePrice") or 0.0),
                "pnl": float(item.get("net") or item.get("netProfit") or 0.0),
                "context_json": {},
            }
        )
    return out


def extract_daily_metrics(report: dict[str, Any]) -> list[dict[str, Any]]:
    main = report.get("main") or {}
    equity = report.get("equity") or {}

    testing_period = (main.get("testingPeriod") or {}) if isinstance(main, dict) else {}
    start_ms = testing_period.get("startDate")
    day = _date_from_ms(start_ms) if start_ms else None

    net_profit = float((main.get("netProfit") if isinstance(main, dict) else 0.0) or 0.0)
    max_dd = float((equity.get("maxEquityDrawdownPercent") if isinstance(equity, dict) else 0.0) or 0.0)
    max_dd_frac = max_dd / 100.0

    if not day:
        # Best-effort fallback: no daily row without a date.
        return []

    return [
        {
            "date": day,
            "net_pnl": net_profit,
            "gross_pnl": net_profit,
            "commissions": 0.0,
            "n_trades": int(len((((report.get("history") or {}).get("items")) or []) or [])),
            "max_dd_intraday": max_dd_frac,
            "context_json": {},
        }
    ]


def ingest_job_reports(
    *,
    store: _Store,
    job_id: str,
    job_raw_dir: Path,
    job_identifiers: Optional[dict[str, str]] = None,
    metrics_only: bool = False,
) -> None:
    """
    Read report artifacts from a job's raw directory and write normalized results to DuckDB.
    """
    # Best-effort job summary metrics from report.json (important when trades are empty due to open PnL).
    report_json = job_raw_dir / "report.json"
    if report_json.is_file():
        try:
            payload = load_report_json(report_json)
            m = extract_report_metrics(payload, job_id=job_id)
            if job_identifiers:
                # Keep identifiers snake_case; DuckDB store inserts these columns directly.
                m = {**m, **job_identifiers}
            store.upsert_job_metrics(metrics=m)
        except Exception:
            # Metrics are optional; keep ingest resilient for partially-written artifacts.
            pass

    if metrics_only:
        return

    report_html = job_raw_dir / "report.html"
    if not report_html.is_file():
        return
    report = parse_ctrader_report_html(report_html)
    if not report:
        return

    store.replace_trades(job_id, extract_trades(report))
    store.replace_daily_metrics(job_id, extract_daily_metrics(report))


