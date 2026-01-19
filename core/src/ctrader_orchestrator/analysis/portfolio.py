from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .report_json import load_report_json


@dataclass(frozen=True)
class Point:
    ts_ms: int
    balance: float
    min_equity: float
    max_equity: float


def load_equity_points(report: Mapping[str, Any]) -> list[Point]:
    """
    Load equity points from a cTrader `report.json` payload.

    Ported for behavioral equivalence from `research_log/tools/portfolio_curve.py`.
    """
    equity = report.get("equity") or {}
    if not isinstance(equity, Mapping):
        return []
    pts = equity.get("points") or []
    if not isinstance(pts, list):
        return []

    out: list[Point] = []
    for p in pts:
        if not isinstance(p, Mapping):
            continue
        try:
            out.append(
                Point(
                    ts_ms=int(p["timestamp"]),
                    balance=float(p["balance"]),
                    min_equity=float(p["minEquity"]),
                    max_equity=float(p["maxEquity"]),
                )
            )
        except Exception:
            continue

    out.sort(key=lambda x: x.ts_ms)
    return out


def load_equity_points_from_report_json(path: Path) -> list[Point]:
    return load_equity_points(load_report_json(path))


def _ts_to_iso(ts_ms: int) -> str:
    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


def _all_timestamps(series: Iterable[Sequence[Point]]) -> list[int]:
    s: set[int] = set()
    for pts in series:
        for p in pts:
            s.add(p.ts_ms)
    return sorted(s)


def _forward_fill(pts: Sequence[Point], ts: int) -> Point:
    """
    Decision: forward-fill last known point (step function) between report points.
    """
    # Fast path: most common case in portfolio aggregation.
    if ts <= pts[0].ts_ms:
        return pts[0]
    if ts >= pts[-1].ts_ms:
        return pts[-1]

    # Binary search for rightmost point with ts_ms <= ts.
    lo, hi = 0, len(pts) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if pts[mid].ts_ms <= ts:
            lo = mid + 1
        else:
            hi = mid - 1
    return pts[max(0, hi)]


def build_portfolio_rows(series: Sequence[Sequence[Point]]) -> list[tuple[int, float, float, float]]:
    """
    Build (timestamp_ms, balance_sum, min_equity_sum, max_equity_sum) rows.
    """
    if not series:
        return []
    ts_all = _all_timestamps(series)
    rows: list[tuple[int, float, float, float]] = []
    for ts in ts_all:
        bal = 0.0
        min_eq = 0.0
        max_eq = 0.0
        for pts in series:
            p = _forward_fill(pts, ts)
            bal += p.balance
            min_eq += p.min_equity
            max_eq += p.max_equity
        rows.append((ts, bal, min_eq, max_eq))
    return rows


def write_portfolio_csv(path: Path, rows: Sequence[tuple[int, float, float, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts_utc", "portfolio_balance", "portfolio_min_equity", "portfolio_max_equity"])
        for ts, bal, mn, mx in rows:
            w.writerow([_ts_to_iso(ts), f"{bal:.6f}", f"{mn:.6f}", f"{mx:.6f}"])


def write_svg_line(path: Path, xs: Sequence[int], ys: Sequence[float]) -> None:
    """
    Minimal dependency-free SVG line chart.
    """
    if not xs or not ys:
        raise ValueError("empty series")

    w, h = 1200, 400
    pad = 40

    x0, x1 = int(xs[0]), int(xs[-1])
    y0, y1 = float(min(ys)), float(max(ys))
    if x1 == x0:
        x1 += 1
    if y1 == y0:
        y1 += 1e-9

    def sx(x: int) -> float:
        return pad + (x - x0) * (w - 2 * pad) / (x1 - x0)

    def sy(y: float) -> float:
        return h - pad - (y - y0) * (h - 2 * pad) / (y1 - y0)

    d = "M " + " L ".join(f"{sx(int(x)):.2f},{sy(float(y)):.2f}" for x, y in zip(xs, ys))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <rect x="0" y="0" width="{w}" height="{h}" fill="white"/>
  <text x="{pad}" y="{pad - 15}" font-family="system-ui, -apple-system" font-size="14" fill="#111">Portfolio equity (approx)</text>
  <text x="{pad}" y="{h - 10}" font-family="system-ui, -apple-system" font-size="12" fill="#555">min={y0:.2f} max={y1:.2f}</text>
  <path d="{d}" fill="none" stroke="#1f77b4" stroke-width="2"/>
</svg>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding="utf-8")


def write_portfolio_svg(path: Path, rows: Sequence[tuple[int, float, float, float]]) -> None:
    # For the SVG line, plot mid-equity as a reasonable single-series approximation.
    xs = [ts for (ts, _b, _mn, _mx) in rows]
    ys = [(mn + mx) / 2.0 for (_ts, _b, mn, mx) in rows]
    write_svg_line(path, xs, ys)

