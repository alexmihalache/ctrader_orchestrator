#!/usr/bin/env python3
"""
Generate METHOD_SCORECARD.csv from USAGE_LOG.ndjson.

Design goals:
- stdlib-only (no PyYAML dependency)
- robust to schema evolution (missing fields tolerated)
- deterministic output ordering
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any


USAGE_LOG_PATH = Path(__file__).with_name("USAGE_LOG.ndjson")
SCORECARD_PATH = Path(__file__).with_name("METHOD_SCORECARD.csv")


def _parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    # Expect ISO-8601-ish strings; tolerate trailing Z.
    try:
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        return datetime.fromisoformat(ts)
    except Exception:
        return None


def _safe_float(x: Any) -> float | None:
    if x is None:
        return None
    try:
        return float(x)
    except Exception:
        return None


@dataclass
class MethodAgg:
    uses: int = 0
    invalids: int = 0
    deltas: list[float] | None = None
    robustness_pass_count: int = 0
    last_used: datetime | None = None

    def add(self, record: dict[str, Any]) -> None:
        self.uses += 1

        outcome = record.get("outcome") or {}
        if isinstance(outcome, dict):
            result = outcome.get("result")
            if result == "invalid":
                self.invalids += 1

            delta = _safe_float(outcome.get("delta_metric"))
            if delta is not None:
                if self.deltas is None:
                    self.deltas = []
                self.deltas.append(delta)

            robustness = outcome.get("robustness_passed")
            if isinstance(robustness, list) and len(robustness) > 0:
                self.robustness_pass_count += 1

        ts = _parse_ts(record.get("ts"))
        if ts is not None and (self.last_used is None or ts > self.last_used):
            self.last_used = ts

    def invalid_rate(self) -> float | None:
        if self.uses <= 0:
            return None
        return self.invalids / self.uses

    def median_delta(self) -> float | None:
        if not self.deltas:
            return None
        try:
            return float(median(self.deltas))
        except Exception:
            return None

    def robustness_pass_rate(self) -> float | None:
        if self.uses <= 0:
            return None
        return self.robustness_pass_count / self.uses


def read_usage_log(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            # Skip malformed lines (append-only logs sometimes get partial writes).
            continue
        if isinstance(rec, dict):
            records.append(rec)
    return records


def build_scorecard(records: list[dict[str, Any]]) -> dict[str, MethodAgg]:
    aggs: dict[str, MethodAgg] = {}
    for rec in records:
        method_id = rec.get("method_id")
        if not isinstance(method_id, str) or not method_id.strip():
            continue
        mid = method_id.strip()
        agg = aggs.setdefault(mid, MethodAgg())
        agg.add(rec)
    return aggs


def write_csv(aggs: dict[str, MethodAgg], out_path: Path) -> None:
    rows = []
    for method_id in sorted(aggs.keys()):
        a = aggs[method_id]
        rows.append(
            {
                "method_id": method_id,
                "uses": a.uses,
                "invalid_rate": a.invalid_rate(),
                "median_delta_metric": a.median_delta(),
                "robustness_pass_rate": a.robustness_pass_rate(),
                "last_used_utc": a.last_used.isoformat().replace("+00:00", "Z") if a.last_used else None,
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "method_id",
                "uses",
                "invalid_rate",
                "median_delta_metric",
                "robustness_pass_rate",
                "last_used_utc",
            ],
        )
        w.writeheader()
        for r in rows:
            w.writerow(r)


def main() -> int:
    records = read_usage_log(USAGE_LOG_PATH)
    aggs = build_scorecard(records)
    write_csv(aggs, SCORECARD_PATH)
    print(f"Wrote: {SCORECARD_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

