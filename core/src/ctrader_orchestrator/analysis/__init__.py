"""
Analysis helpers that operate on artifacts (e.g. cTrader `report.json`).

This package is intentionally engine-agnostic at the API level:
- it reads normalized artifacts from `artifacts/jobs/<job_id>/raw/*`
- it does not depend on plugins or strategy-specific rules
"""

from __future__ import annotations

__all__ = ["metrics", "portfolio", "report_json"]

