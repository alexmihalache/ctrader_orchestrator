#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    p = argparse.ArgumentParser(description="Extract key backtest metrics from a cTrader report.json")
    p.add_argument("--repo-root", required=True)
    p.add_argument("--job-id", required=True)
    args = p.parse_args()

    repo_root = Path(args.repo_root).expanduser().resolve()
    job_id = str(args.job_id).strip()
    report_json = repo_root / "artifacts" / "jobs" / job_id / "raw" / "report.json"

    if not report_json.is_file():
        raise SystemExit(f"report.json not found: {report_json}")

    payload = json.loads(report_json.read_text(encoding="utf-8"))
    main_section = payload.get("main") or {}
    equity = payload.get("equity") or {}
    stats = payload.get("tradeStatistics") or {}

    # Decision: prefer "main.netProfit" (includes swaps/commissions) for comparability across markets.
    out = {
        "job_id": job_id,
        "symbol": main_section.get("symbol"),
        "period": main_section.get("period"),
        "start": (main_section.get("testingPeriod") or {}).get("formatted"),
        "startingCapital": main_section.get("startingCapital"),
        "netProfit": main_section.get("netProfit"),
        "roi": main_section.get("roi"),
        "endingEquity": main_section.get("endingEquity"),
        "endingBalance": main_section.get("endingBalance"),
        "maxEquityDrawdownPercent": equity.get("maxEquityDrawdownPercent"),
        "maxEquityDrawdownAbsolute": equity.get("maxEquityDrawdownAbsolute"),
        "totalTrades": (stats.get("totalTrades") or {}).get("all"),
        "profitFactor": (stats.get("profitFactor") or {}).get("all"),
        "swaps": (stats.get("swaps") or {}).get("all"),
        "commissions": (stats.get("commissions") or {}).get("all"),
    }

    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()


