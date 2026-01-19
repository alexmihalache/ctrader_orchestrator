from __future__ import annotations

from typing import Any, Mapping


def extract_report_metrics(report: Mapping[str, Any], *, job_id: str) -> dict[str, Any]:
    """
    Extract comparable metrics from a cTrader `report.json` payload.

    Ported for behavioral equivalence from `research_log/tools/report_metrics.py`.
    """
    main_section = report.get("main") or {}
    equity = report.get("equity") or {}
    stats = report.get("tradeStatistics") or {}

    if not isinstance(main_section, Mapping):
        main_section = {}
    if not isinstance(equity, Mapping):
        equity = {}
    if not isinstance(stats, Mapping):
        stats = {}

    testing_period = main_section.get("testingPeriod") or {}
    if not isinstance(testing_period, Mapping):
        testing_period = {}

    total_trades = stats.get("totalTrades") or {}
    profit_factor = stats.get("profitFactor") or {}
    swaps = stats.get("swaps") or {}
    commissions = stats.get("commissions") or {}

    if not isinstance(total_trades, Mapping):
        total_trades = {}
    if not isinstance(profit_factor, Mapping):
        profit_factor = {}
    if not isinstance(swaps, Mapping):
        swaps = {}
    if not isinstance(commissions, Mapping):
        commissions = {}

    # Decision: prefer "main.netProfit" (includes swaps/commissions) for comparability across markets.
    return {
        "job_id": str(job_id).strip(),
        "symbol": main_section.get("symbol"),
        "period": main_section.get("period"),
        "start": testing_period.get("formatted"),
        "startingCapital": main_section.get("startingCapital"),
        "netProfit": main_section.get("netProfit"),
        "roi": main_section.get("roi"),
        "endingEquity": main_section.get("endingEquity"),
        "endingBalance": main_section.get("endingBalance"),
        "maxEquityDrawdownPercent": equity.get("maxEquityDrawdownPercent"),
        "maxEquityDrawdownAbsolute": equity.get("maxEquityDrawdownAbsolute"),
        "totalTrades": total_trades.get("all"),
        "profitFactor": profit_factor.get("all"),
        "swaps": swaps.get("all"),
        "commissions": commissions.get("all"),
    }

