#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Point:
    ts_ms: int
    balance: float
    min_equity: float
    max_equity: float


def _load_points(report_json_path: Path) -> list[Point]:
    payload = json.loads(report_json_path.read_text(encoding="utf-8"))
    pts = (payload.get("equity") or {}).get("points") or []
    out: list[Point] = []
    for p in pts:
        out.append(
            Point(
                ts_ms=int(p["timestamp"]),
                balance=float(p["balance"]),
                min_equity=float(p["minEquity"]),
                max_equity=float(p["maxEquity"]),
            )
        )
    out.sort(key=lambda x: x.ts_ms)
    return out


def _ts_to_iso(ts_ms: int) -> str:
    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


def _all_timestamps(series: Iterable[list[Point]]) -> list[int]:
    s: set[int] = set()
    for pts in series:
        for p in pts:
            s.add(p.ts_ms)
    return sorted(s)


def _forward_fill(pts: list[Point], ts: int) -> Point:
    # Decision: forward-fill last known point (step function) between report points.
    last = pts[0]
    for p in pts:
        if p.ts_ms > ts:
            break
        last = p
    return last


def _write_svg(path: Path, xs: list[int], ys: list[float]) -> None:
    # Minimal dependency-free SVG line chart.
    if not xs or not ys:
        raise ValueError("empty series")

    w, h = 1200, 400
    pad = 40

    x0, x1 = xs[0], xs[-1]
    y0, y1 = min(ys), max(ys)
    if x1 == x0:
        x1 += 1
    if y1 == y0:
        y1 += 1e-9

    def sx(x: int) -> float:
        return pad + (x - x0) * (w - 2 * pad) / (x1 - x0)

    def sy(y: float) -> float:
        return h - pad - (y - y0) * (h - 2 * pad) / (y1 - y0)

    d = "M " + " L ".join(f"{sx(x):.2f},{sy(y):.2f}" for x, y in zip(xs, ys))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <rect x="0" y="0" width="{w}" height="{h}" fill="white"/>
  <text x="{pad}" y="{pad - 15}" font-family="system-ui, -apple-system" font-size="14" fill="#111">Portfolio equity (approx)</text>
  <text x="{pad}" y="{h - 10}" font-family="system-ui, -apple-system" font-size="12" fill="#555">min={y0:.2f} max={y1:.2f}</text>
  <path d="{d}" fill="none" stroke="#1f77b4" stroke-width="2"/>
</svg>
"""
    path.write_text(svg, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build a portfolio curve from cTrader report.json equity points.")
    ap.add_argument("--repo-root", required=True)
    ap.add_argument("--job-ids", required=True, help="Comma-separated job ids (one per market).")
    ap.add_argument("--out-csv", required=True)
    ap.add_argument("--out-svg", required=True)
    args = ap.parse_args()

    repo_root = Path(args.repo_root).expanduser().resolve()
    job_ids = [x.strip() for x in str(args.job_ids).split(",") if x.strip()]
    if not job_ids:
        raise SystemExit("No job_ids provided.")

    series: list[list[Point]] = []
    for jid in job_ids:
        report = repo_root / "artifacts" / "jobs" / jid / "raw" / "report.json"
        if not report.is_file():
            raise SystemExit(f"Missing report.json for job_id={jid}: {report}")
        pts = _load_points(report)
        if not pts:
            raise SystemExit(f"No equity points in report.json for job_id={jid}")
        series.append(pts)

    ts_all = _all_timestamps(series)

    rows = []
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

    out_csv = Path(args.out_csv).expanduser().resolve()
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts_utc", "portfolio_balance", "portfolio_min_equity", "portfolio_max_equity"])
        for ts, bal, mn, mx in rows:
            w.writerow([_ts_to_iso(ts), f"{bal:.6f}", f"{mn:.6f}", f"{mx:.6f}"])

    # For the SVG line, plot mid-equity as a reasonable single-series approximation.
    xs = [ts for (ts, _b, _mn, _mx) in rows]
    ys = [(mn + mx) / 2.0 for (_ts, _b, mn, mx) in rows]
    out_svg = Path(args.out_svg).expanduser().resolve()
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    _write_svg(out_svg, xs, ys)

    print(json.dumps({"out_csv": str(out_csv), "out_svg": str(out_svg), "points": len(rows)}, indent=2))


if __name__ == "__main__":
    main()


