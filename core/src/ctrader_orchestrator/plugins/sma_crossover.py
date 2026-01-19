from __future__ import annotations

from typing import Any, Optional

from .api import StrategyPlugin, register_plugin


class SmaCrossoverPlugin:
    plugin_id = "sma_crossover"

    def validate_params(self, params_json: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        try:
            fast = int(params_json.get("FastPeriod"))
            slow = int(params_json.get("SlowPeriod"))
            if slow <= fast:
                errors.append("SlowPeriod must be > FastPeriod.")
        except Exception:
            errors.append("FastPeriod and SlowPeriod must be integers.")
        return errors

    def rank_jobs(self, store: Any, job_ids: list[str]) -> Optional[list[dict[str, Any]]]:
        # Strategy-specific ranking: rank by pnl_sum desc, then fewer trades (to prefer lower churn).
        if not job_ids:
            return []
        con = store._connect()  # noqa: SLF001
        try:
            rows = []
            for jid in job_ids:
                n_trades = con.execute("SELECT COUNT(*) FROM trades WHERE job_id = ?", [jid]).fetchone()[0]
                pnl_sum = con.execute("SELECT COALESCE(SUM(pnl),0) FROM trades WHERE job_id = ?", [jid]).fetchone()[0]
                rows.append({"job_id": jid, "n_trades": int(n_trades), "pnl_sum": float(pnl_sum)})
        finally:
            con.close()
        return sorted(rows, key=lambda r: (-r["pnl_sum"], r["n_trades"], r["job_id"]))


register_plugin(SmaCrossoverPlugin())


