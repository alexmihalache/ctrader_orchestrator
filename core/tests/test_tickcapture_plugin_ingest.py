from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from ctrader_orchestrator.core.models import Job, ParameterSet, Scenario, Strategy
from ctrader_orchestrator.plugins import get_plugin
from ctrader_orchestrator.plugins.runner import run_ingest
from ctrader_orchestrator.store.duckdb_store import DuckDbStore

# Ensure built-in plugins are registered.
from ctrader_orchestrator.plugins import registry as _plugin_registry  # noqa: F401


def test_tickcapture_ingest_creates_table_and_inserts_rows() -> None:
    plugin = get_plugin("tickcapture")
    assert plugin is not None

    with TemporaryDirectory() as td:
        root = Path(td)
        db_path = root / "t.duckdb"
        schema_sql = Path(__file__).resolve().parents[1] / "src" / "ctrader_orchestrator" / "store" / "schema.sql"
        store = DuckDbStore(db_path=db_path, schema_sql_path=schema_sql)

        # Simulate a harness job directory with a resolved_params.json that points to a plugin-owned output dir.
        raw_dir = root / "artifacts" / "jobs" / "j1" / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        out_dir = root / "artifacts" / "plugins" / "tickcapture" / "outputs" / "tickcapture_v0"
        out_dir.mkdir(parents=True, exist_ok=True)

        tick_file = out_dir / "NAS100_SB_ticks__unit__j1.txt"
        tick_file.write_text(
            "\n".join(
                [
                    "2024-01-02 00:00:00.100, Bid: 1.0, Ask: 2.0, Spread: 1.0",
                    "2024-01-02 00:00:00.200, Bid: 1.1, Ask: 2.1, Spread: 1.0",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        (raw_dir / "resolved_params.json").write_text(
            '{"FilePath": "%s", "FileNameSuffix": "unit__j1", "IncludeSpread": true}\n' % str(out_dir),
            encoding="utf-8",
        )

        strategy = Strategy(
            strategy_id="tickcapture_v0",
            engine="ctrader",
            language="csharp",
            source_dir=root,
            metadata_json={"plugin_id": "tickcapture"},
        )
        params = ParameterSet(
            params_id="p1",
            strategy_id="tickcapture_v0",
            schema_version="v1",
            # Persisted params do not need to carry run-specific output wiring.
            params_json={"IncludeSpread": True},
        )
        scenario = Scenario(
            scenario_id="s1",
            symbol="NAS100_SB",
            period="t1",
            start="2024-01-02 00:00",
            end="2024-01-02 00:10",
            commission=0.0,
            starting_balance=10000.0,
            profile="DEFAULT",
            metadata_json={},
        )
        job = Job(
            job_id="j1",
            strategy_id="tickcapture_v0",
            build_id="b1",
            params_id="p1",
            scenario_id="s1",
            created_at_utc="2025-01-01T00:00:00Z",
            tags=[],
        )

        # Run ingest.
        from ctrader_orchestrator.plugins.api import PluginContext

        run_ingest(
            store,
            plugin,
            PluginContext(strategy=strategy, build=None, params=params, scenario=scenario, job=job, job_raw_dir=raw_dir),
        )

        con = store._connect()
        try:
            n = con.execute("SELECT COUNT(*) FROM plugin__tickcapture__ticks WHERE job_id = 'j1'").fetchone()[0]
        finally:
            con.close()

        assert int(n) == 2


