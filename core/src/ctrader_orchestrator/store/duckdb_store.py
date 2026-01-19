from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional


def _utcnow() -> datetime:
    return datetime.now(tz=timezone.utc).replace(microsecond=0)


def _is_duckdb_lock_error(exc: Exception) -> bool:
    msg = str(exc)
    return ("Conflicting lock is held" in msg) or ("Could not set lock on file" in msg)


@dataclass(frozen=True)
class DuckDbStore:
    db_path: Path
    schema_sql_path: Path
    read_only: bool = False

    def _connect(self):
        try:
            import duckdb  # type: ignore[import-not-found]
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(
                "duckdb is required. Install dependencies (e.g. `pip install -e .`)."
            ) from exc
        # DuckDB uses file locks across processes. During active workflow writes, read-only tools
        # (monitor/dashboard/views) should avoid taking write locks. Writers may still see transient
        # lock races; retry briefly rather than marking the job as parse_failed.
        retries = 8
        delay_s = 0.25
        for i in range(retries):
            try:
                return duckdb.connect(str(self.db_path), read_only=bool(self.read_only))
            except Exception as exc:
                if _is_duckdb_lock_error(exc) and i < retries - 1:
                    time.sleep(delay_s)
                    delay_s = min(2.0, delay_s * 1.6)
                    continue
                raise

    def execute(self, sql: str, params: Optional[list[Any]] = None) -> None:
        self.ensure_schema()
        con = self._connect()
        try:
            con.execute(sql, params or [])
        finally:
            con.close()

    def executemany(self, sql: str, rows: list[list[Any]]) -> None:
        self.ensure_schema()
        con = self._connect()
        try:
            con.executemany(sql, rows)
        finally:
            con.close()

    def ensure_schema(self) -> None:
        if self.read_only:
            return
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        sql = self.schema_sql_path.read_text(encoding="utf-8")
        con = self._connect()
        try:
            con.execute(sql)
            self._migrate_schema(con)
        finally:
            con.close()

    def _migrate_schema(self, con) -> None:
        """
        Lightweight, in-place schema migrations for existing DuckDB files.

        Decision: keep migrations additive-only (ADD COLUMN) to avoid destructive changes.
        """
        # ---- job_metrics: add identifiers needed for filtering/joins ----
        try:
            cols = {str(r[1]) for r in con.execute("PRAGMA table_info('job_metrics')").fetchall()}
        except Exception:
            cols = set()

        want: list[tuple[str, str]] = [
            ("strategy_id", "VARCHAR"),
            ("build_id", "VARCHAR"),
            ("params_id", "VARCHAR"),
            ("scenario_id", "VARCHAR"),
        ]
        for name, typ in want:
            if name in cols:
                continue
            try:
                con.execute(f"ALTER TABLE job_metrics ADD COLUMN {name} {typ}")
            except Exception:
                # Older DuckDB versions / race conditions: best effort.
                pass

    def upsert_run(
        self,
        *,
        job_id: str,
        strategy_id: str,
        build_id: str,
        params_id: str,
        scenario_id: str,
        engine_id: str,
        parser_id: str,
        status: str,
        started_at: Optional[datetime],
        ended_at: Optional[datetime],
        exit_code: Optional[int],
        error: Optional[str],
        config_hash: str,
    ) -> None:
        self.ensure_schema()
        con = self._connect()
        try:
            con.execute("DELETE FROM runs WHERE job_id = ?", [job_id])
            con.execute(
                """
                INSERT INTO runs (
                    job_id, strategy_id, build_id, params_id, scenario_id,
                    engine_id, parser_id, status, started_at, ended_at,
                    exit_code, error, config_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    job_id,
                    strategy_id,
                    build_id,
                    params_id,
                    scenario_id,
                    engine_id,
                    parser_id,
                    status,
                    started_at,
                    ended_at,
                    exit_code,
                    error,
                    config_hash,
                ],
            )
        finally:
            con.close()

    def replace_daily_metrics(self, job_id: str, rows: Iterable[dict[str, Any]]) -> None:
        self.ensure_schema()
        rows_l = list(rows)
        if not rows_l:
            return
        con = self._connect()
        try:
            dates = sorted({r["date"] for r in rows_l if "date" in r})
            if dates:
                con.execute(
                    "DELETE FROM daily_metrics WHERE job_id = ? AND date IN (SELECT * FROM UNNEST(?))",
                    [job_id, dates],
                )
            con.executemany(
                """
                INSERT INTO daily_metrics (
                    job_id, date, net_pnl, gross_pnl, commissions, n_trades, max_dd_intraday, context_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    [
                        job_id,
                        r.get("date"),
                        float(r.get("net_pnl", 0.0)),
                        float(r.get("gross_pnl", 0.0)),
                        float(r.get("commissions", 0.0)),
                        int(r.get("n_trades", 0)),
                        float(r.get("max_dd_intraday", 0.0)),
                        json.dumps(r.get("context_json") or {}, separators=(",", ":"), ensure_ascii=False),
                    ]
                    for r in rows_l
                ],
            )
        finally:
            con.close()

    def replace_trades(self, job_id: str, rows: Iterable[dict[str, Any]]) -> None:
        self.ensure_schema()
        rows_l = list(rows)
        if not rows_l:
            return
        con = self._connect()
        try:
            trade_ids = sorted({str(r.get("trade_id", "")) for r in rows_l if r.get("trade_id")})
            if trade_ids:
                con.execute(
                    """
                    DELETE FROM trades
                    WHERE job_id = ? AND trade_id IN (SELECT * FROM UNNEST(?))
                    """,
                    [job_id, trade_ids],
                )
            con.executemany(
                """
                INSERT INTO trades (
                    job_id, trade_id, open_time, close_time, direction, size,
                    entry_price, exit_price, pnl, context_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    [
                        job_id,
                        str(r.get("trade_id", "")),
                        r.get("open_time"),
                        r.get("close_time"),
                        str(r.get("direction", "UNKNOWN")),
                        float(r.get("size", 0.0)),
                        float(r.get("entry_price", 0.0)),
                        float(r.get("exit_price", 0.0)),
                        float(r.get("pnl", 0.0)),
                        json.dumps(r.get("context_json") or {}, separators=(",", ":"), ensure_ascii=False),
                    ]
                    for r in rows_l
                ],
            )
        finally:
            con.close()

    def upsert_job_metrics(self, *, metrics: Mapping[str, Any]) -> None:
        """
        Store report-derived per-job metrics used for ranking and dashboards.

        Decision: treat `job_id` as the primary key and upsert by delete+insert (simple, deterministic).
        """
        self.ensure_schema()
        jid = str(metrics.get("job_id") or "").strip()
        if not jid:
            raise ValueError("job_metrics requires metrics['job_id']")

        def _f(v: Any) -> Optional[float]:
            if v is None:
                return None
            try:
                return float(v)
            except Exception:
                return None

        def _i(v: Any) -> Optional[int]:
            if v is None:
                return None
            try:
                return int(v)
            except Exception:
                return None

        now = _utcnow()
        con = self._connect()
        try:
            con.execute("DELETE FROM job_metrics WHERE job_id = ?", [jid])
            con.execute(
                """
                INSERT INTO job_metrics (
                    job_id, strategy_id, build_id, params_id, scenario_id,
                    symbol, period, start,
                    starting_capital, net_profit, roi, ending_equity, ending_balance,
                    max_equity_drawdown_percent, max_equity_drawdown_absolute,
                    total_trades, profit_factor, swaps, commissions, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    jid,
                    metrics.get("strategy_id"),
                    metrics.get("build_id"),
                    metrics.get("params_id"),
                    metrics.get("scenario_id"),
                    metrics.get("symbol"),
                    metrics.get("period"),
                    metrics.get("start"),
                    _f(metrics.get("startingCapital")),
                    _f(metrics.get("netProfit")),
                    _f(metrics.get("roi")),
                    _f(metrics.get("endingEquity")),
                    _f(metrics.get("endingBalance")),
                    _f(metrics.get("maxEquityDrawdownPercent")),
                    _f(metrics.get("maxEquityDrawdownAbsolute")),
                    _i(metrics.get("totalTrades")),
                    _f(metrics.get("profitFactor")),
                    _f(metrics.get("swaps")),
                    _f(metrics.get("commissions")),
                    now,
                ],
            )
        finally:
            con.close()


@dataclass(frozen=True)
class NullStore:
    """
    No-op store used when DuckDB isn't available.

    Decision: allow running backtests + parsing artifacts even if `duckdb` isn't installed yet.
    """

    reason: str = "duckdb not available"

    def ensure_schema(self) -> None:
        return

    def upsert_run(self, **_kwargs: Any) -> None:
        return

    def replace_daily_metrics(self, _job_id: str, _rows: Iterable[dict[str, Any]]) -> None:
        return

    def replace_trades(self, _job_id: str, _rows: Iterable[dict[str, Any]]) -> None:
        return

    def upsert_job_metrics(self, **_kwargs: Any) -> None:
        return

    def execute(self, _sql: str, _params: Optional[list[Any]] = None) -> None:
        return

    def executemany(self, _sql: str, _rows: list[list[Any]]) -> None:
        return

    def _connect(self):
        raise RuntimeError(self.reason)


def make_store(db_path: Path, schema_sql_path: Path, *, read_only: bool = False, ensure_schema: bool = True):
    """
    Return a usable store. Falls back to NullStore if duckdb isn't installed.
    """
    s = DuckDbStore(db_path=db_path, schema_sql_path=schema_sql_path, read_only=bool(read_only))
    try:
        if bool(ensure_schema) and not bool(read_only):
            s.ensure_schema()
        return s
    except RuntimeError as exc:
        return NullStore(reason=str(exc))


