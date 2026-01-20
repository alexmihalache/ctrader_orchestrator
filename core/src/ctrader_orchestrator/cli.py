from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import shutil
import subprocess
import time
import hashlib
from pathlib import Path
from typing import Any, Optional

from .analysis.metrics import extract_report_metrics
from .analysis.portfolio import build_portfolio_rows, load_equity_points_from_report_json, write_portfolio_csv, write_portfolio_svg
from .analysis.report_json import load_report_json
from .adapters.ctrader.cbotset_materializer import CBotsetChart, write_cbotset
from .adapters.ctrader.direct_runner import CTraderJob, run_job, wait_for_memory
from .adapters.ctrader.ingest import ingest_job_reports
from .core.artifacts import ArtifactPaths, default_artifacts_root
from .core.env import default_env_path, load_env_file
from .core.ids import build_id as compute_build_id
from .core.ids import job_id as compute_job_id
from .core.ids import params_id as compute_params_id
from .core.ids import scenario_id as compute_scenario_id
from .core.models import Build, Job, ParameterSet, Scenario, Strategy, utc_now_iso
from .core.registry import JsonFileRegistry
from .plugins import PluginContext, get_plugin
from .plugins import registry as _plugin_registry  # noqa: F401 (registers built-in plugins)
from .plugins.runner import run_ingest, validate_params as plugin_validate_params
from .store.duckdb_store import make_store
from .workflow.runner import WorkflowOptions, run_workflow_manifest
from .tui.monitor import monitor_job as tui_monitor_job
from .tui.monitor import monitor_sweep as tui_monitor_sweep
from .tui.monitor import monitor_workflow as tui_monitor_workflow
from .tui.views import compare_jobs as tui_compare_jobs
from .tui.views import explore_sweep as tui_explore_sweep
from .tui.views import render_rows as tui_render_rows
from .tui.dashboard import analyze_artifacts as tui_analyze_artifacts
from .tui.dashboard import dashboard as tui_dashboard


def _repo_root(repo_root: Optional[str]) -> Path:
    return Path(repo_root).expanduser().resolve() if repo_root else Path.cwd().resolve()


def _artifacts_root(repo_root: Path, artifacts_root: Optional[str]) -> Path:
    return Path(artifacts_root).expanduser().resolve() if artifacts_root else default_artifacts_root(repo_root)


def _default_db_path(artifacts_root: Path) -> Path:
    return artifacts_root / "results.duckdb"


def _store(artifacts_root: Path, db_path: Optional[str]):
    p = Path(db_path).expanduser().resolve() if db_path else _default_db_path(artifacts_root)
    schema = Path(__file__).parent / "store" / "schema.sql"
    return make_store(db_path=p, schema_sql_path=schema)


def _require_env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return v


def _profile_env(profile: str, key: str) -> str:
    return f"CTRADER_{profile.upper()}_{key}"


def _resolve_ctrader_creds(profile: str) -> tuple[str, str, str]:
    """
    Resolve credentials from profiled env vars:
      CTRADER_<PROFILE>_CTID / _ACCOUNT / _AUTH_TOKEN
    """
    profiled_ctid = os.environ.get(_profile_env(profile, "CTID"), "").strip()
    profiled_account = os.environ.get(_profile_env(profile, "ACCOUNT"), "").strip()
    profiled_token = os.environ.get(_profile_env(profile, "AUTH_TOKEN"), "").strip()

    if profiled_ctid and profiled_account and profiled_token:
        return profiled_ctid, profiled_account, profiled_token

    # Fallback to legacy/unprofiled env vars used in the older harness docs.
    legacy_ctid = os.environ.get("CTRADER_CTID", "").strip()
    legacy_account = os.environ.get("CTRADER_ACCOUNT", "").strip()
    legacy_token = os.environ.get("CTRADER_AUTH_TOKEN", "").strip()
    if legacy_ctid and legacy_account and legacy_token:
        return legacy_ctid, legacy_account, legacy_token

    raise RuntimeError(
        "Missing cTrader credentials in environment. Set either:\n"
        f"  - {_profile_env(profile, 'CTID')}, {_profile_env(profile, 'ACCOUNT')}, {_profile_env(profile, 'AUTH_TOKEN')}\n"
        "or legacy:\n"
        "  - CTRADER_CTID, CTRADER_ACCOUNT, CTRADER_AUTH_TOKEN"
    )


def cmd_strategy_add(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    reg = JsonFileRegistry(artifacts_root)
    s = Strategy(
        strategy_id=args.strategy_id,
        engine="ctrader",
        language="csharp",
        source_dir=Path(args.source_dir).expanduser().resolve(),
        metadata_json={"plugin_id": str(args.plugin_id).strip()} if args.plugin_id else {},
    )
    reg.put_strategy(s)
    print(s.strategy_id)


def cmd_params_add(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    reg = JsonFileRegistry(artifacts_root)
    raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("params.json must be an object/dict")

    # Plugin validation (if the strategy has an attached plugin).
    strategy = reg.get_strategy(args.strategy_id)
    plugin_id = str((strategy.metadata_json.get("plugin_id") if strategy else "") or "").strip()
    if plugin_id:
        plugin = get_plugin(plugin_id)
        if plugin:
            plugin_validate_params(plugin, raw)

    pid = compute_params_id(raw)
    p = ParameterSet(params_id=pid, strategy_id=args.strategy_id, schema_version="v1", params_json=raw)
    reg.put_params(p)
    print(p.params_id)


def cmd_scenario_add(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    reg = JsonFileRegistry(artifacts_root)
    raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("scenario.json must be an object/dict")
    sid = compute_scenario_id(raw)
    symbol = str(raw.get("symbol") or "").strip()
    period = str(raw.get("period") or "").strip()
    if not symbol or not period:
        raise ValueError("scenario.json must include symbol and period.")

    s = Scenario(
        scenario_id=sid,
        symbol=symbol,
        period=period,
        start=str(raw["start"]),
        end=str(raw["end"]),
        commission=float(raw.get("commission", 0.0)),
        starting_balance=float(raw.get("starting_balance", raw.get("balance", 0.0))),
        profile=str(raw.get("profile", "DEFAULT")),
        metadata_json=dict(raw.get("metadata_json") or {}),
    )
    reg.put_scenario(s)
    print(s.scenario_id)


def cmd_build_dotnet(args: argparse.Namespace) -> None:
    """
    Thin BuildAdapter: run dotnet build then copy the resulting artifact into artifacts/builds/....

    Decision: jobs should never target bin/Debug directly; always use the copied artifact path.
    """
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)
    reg = JsonFileRegistry(artifacts_root)

    csproj = Path(args.csproj).expanduser().resolve()
    if not csproj.is_file():
        raise FileNotFoundError(f"csproj not found: {csproj}")

    build_cfg = str(args.configuration)
    tfm = str(args.tfm)
    output_name = str(args.output_name)

    def _compute_source_rev(project_dir: Path) -> str:
        # Decision: build_id must reflect source changes; hash csproj + .cs contents (excluding bin/obj).
        h = hashlib.sha256()
        files = [csproj]
        for p in sorted(project_dir.rglob("*.cs")):
            if any(part in {"bin", "obj"} for part in p.parts):
                continue
            files.append(p)
        for p in files:
            h.update(str(p).encode("utf-8"))
            h.update(b"\0")
            h.update(p.read_bytes())
            h.update(b"\0")
        return h.hexdigest()[:12]

    source_rev = str(args.source_rev or _compute_source_rev(csproj.parent))

    bid = compute_build_id(
        {
            "strategy_id": args.strategy_id,
            "csproj": str(csproj),
            "configuration": build_cfg,
            "tfm": tfm,
            "output_name": output_name,
            "source_rev": source_rev,
        }
    )

    # Build in-place (writes to bin/<config>/<tfm>/...), then copy to artifacts/builds/<strategy>/<build_id>/.
    cmd = ["dotnet", "build", str(csproj), "-c", build_cfg]
    subprocess.run(cmd, check=True)

    built_artifact = csproj.parent / "bin" / build_cfg / tfm / output_name
    if not built_artifact.is_file():
        raise FileNotFoundError(f"Expected build output not found: {built_artifact}")

    out_dir = paths.build_dir(args.strategy_id, bid)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_artifact = out_dir / output_name
    shutil.copy2(built_artifact, out_artifact)

    b = Build(
        build_id=bid,
        strategy_id=args.strategy_id,
        created_at_utc=utc_now_iso(),
        artifact_path=out_artifact,
        toolchain_versions={},
        build_config={"configuration": build_cfg, "tfm": tfm, "output_name": output_name},
    )
    reg.put_build(b)
    print(b.build_id)


def cmd_run_job(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)
    reg = JsonFileRegistry(artifacts_root)
    store = _store(artifacts_root, args.db_path)

    strategy = reg.get_strategy(args.strategy_id)
    build = reg.get_build(args.build_id)
    params = reg.get_params(args.params_id)
    scenario = reg.get_scenario(args.scenario_id)
    if not strategy or not build or not params or not scenario:
        raise RuntimeError("Missing required registry entities (strategy/build/params/scenario).")

    jid = compute_job_id(build.build_id, params.params_id, scenario.scenario_id)
    job_dir = paths.job_dir(jid)
    raw_dir = paths.job_raw_dir(jid)
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Resolve plugin (strategy-specific) behavior.
    plugin_id = str((strategy.metadata_json.get("plugin_id") or "")).strip()
    plugin = get_plugin(plugin_id) if plugin_id else None

    # Ensure job exists in registry (idempotent).
    j = reg.get_job(jid)
    if j is None:
        j = Job(
            job_id=jid,
            strategy_id=strategy.strategy_id,
            build_id=build.build_id,
            params_id=params.params_id,
            scenario_id=scenario.scenario_id,
            created_at_utc=utc_now_iso(),
            tags=[],
        )
        reg.put_job(j)

    # Effective params = persisted params + optional job-specific plugin overlays.
    effective_params = dict(params.params_json)
    if plugin:
        overlay = plugin.prepare_params(
            PluginContext(
                strategy=strategy,
                build=build,
                params=params,
                scenario=scenario,
                job=j,
                job_raw_dir=raw_dir,
            ),
            effective_params,
        )
        if isinstance(overlay, dict) and overlay:
            effective_params.update(overlay)

    # Persist effective params for this job (no secrets). Plugins should read this for per-job linkage.
    (raw_dir / "resolved_params.json").write_text(
        json.dumps(effective_params, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    # Adapter-only materialization of .cbotset (canonical path).
    cbotset_path = paths.cbotset_path(strategy.strategy_id, build.build_id, params.params_id)
    write_cbotset(
        out_path=cbotset_path,
        params=effective_params,
        chart=CBotsetChart(symbol=scenario.symbol, period=scenario.period),
    )

    # Credentials from profile env vars.
    ctid, account, token = _resolve_ctrader_creds(scenario.profile)

    ctrader_bin = Path(args.ctrader_bin).expanduser().resolve()

    # Legacy env support: allow ALGO to override the build artifact for this run.
    algo_override = str(args.algo or "").strip()
    algo_path = Path(algo_override).expanduser().resolve() if algo_override else build.artifact_path
    if not Path(algo_path).is_file():
        # Back-compat for moved artifact roots: many historical registries stored absolute paths.
        # Fall back to the canonical artifact location under the *current* artifacts_root.
        fallback_name = str(getattr(build.artifact_path, "name", "") or "") or str(build.build_config.get("output_name") or "")
        if fallback_name:
            fallback = paths.build_dir(strategy.strategy_id, build.build_id) / fallback_name
            if fallback.is_file():
                algo_path = fallback
        if not Path(algo_path).is_file():
            raise FileNotFoundError(f"Algo artifact not found: {algo_path}")

    # Legacy env support: CBOT_ROOT is treated as a compatibility *mirror*, not the canonical store.
    # Decision: avoid duplication by symlinking CBOT_ROOT/<params_id>.cbotset -> artifacts/materialized_cbotsets/... .
    cbot_root = str(args.cbot_root or "").strip()
    if cbot_root:
        cbot_root_path = Path(cbot_root).expanduser().resolve()
        cbot_root_path.mkdir(parents=True, exist_ok=True)
        mirror = cbot_root_path / cbotset_path.name
        try:
            if mirror.exists() or mirror.is_symlink():
                mirror.unlink()
            mirror.symlink_to(cbotset_path)
        except OSError:
            # Fallback: copy if symlinks are disallowed on the filesystem.
            shutil.copy2(cbotset_path, mirror)

    started_at = None
    store.upsert_run(
        job_id=jid,
        strategy_id=strategy.strategy_id,
        build_id=build.build_id,
        params_id=params.params_id,
        scenario_id=scenario.scenario_id,
        engine_id="ctrader",
        parser_id="ctrader_html_v1",
        status="running",
        started_at=started_at,
        ended_at=None,
        exit_code=None,
        error=None,
        config_hash="",
    )

    print(json.dumps({"event": "job_start", "job_id": jid, "strategy_id": strategy.strategy_id}, indent=2))

    # Execute
    attempts = max(1, int(args.retries) + 1)
    last_rc: int = 1
    err: Optional[str] = None
    for attempt in range(1, attempts + 1):
        started_at = __import__("datetime").datetime.utcnow()
        rc = run_job(
            CTraderJob(
                job_id=jid,
                ctrader_bin=ctrader_bin,
                algo_path=algo_path,
                cbotset_path=cbotset_path,
                out_dir=raw_dir,
                start=scenario.start,
                end=scenario.end,
                ctid=ctid,
                account=account,
                symbol=scenario.symbol,
                period=scenario.period,
                balance=scenario.starting_balance,
                commission=scenario.commission,
                auth_token=token,
            ),
            max_wait_minutes=int(args.max_wait_minutes),
        )
        last_rc = int(rc)
        if last_rc == 0:
            err = None
            break
        err = f"cTrader CLI returned non-zero exit code (attempt {attempt}/{attempts})"
        if attempt < attempts:
            time.sleep(1.0)

    ended_at = __import__("datetime").datetime.utcnow()
    status = "ok" if last_rc == 0 else "error"
    store.upsert_run(
        job_id=jid,
        strategy_id=strategy.strategy_id,
        build_id=build.build_id,
        params_id=params.params_id,
        scenario_id=scenario.scenario_id,
        engine_id="ctrader",
        parser_id="ctrader_html_v1",
        status=status,
        started_at=started_at,
        ended_at=ended_at,
        exit_code=int(last_rc),
        error=err,
        config_hash="",
    )

    if last_rc == 0:
        ingest_job_reports(
            store=store,
            job_id=jid,
            job_raw_dir=raw_dir,
            job_identifiers={
                "strategy_id": strategy.strategy_id,
                "build_id": build.build_id,
                "params_id": params.params_id,
                "scenario_id": scenario.scenario_id,
            },
        )

        # Plugin ingest on successful run (optional).
        if plugin:
            run_ingest(
                store,
                plugin,
                PluginContext(
                    strategy=strategy,
                    build=build,
                    params=params,  # persisted params_id; overlays are in resolved_params.json
                    scenario=scenario,
                    job=j,
                    job_raw_dir=raw_dir,
                ),
            )

    print(jid)
    print(json.dumps({"event": "job_end", "job_id": jid, "exit_code": int(last_rc)}, indent=2))


def cmd_parse_job(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)
    store = _store(artifacts_root, args.db_path)
    reg = JsonFileRegistry(artifacts_root)
    job = reg.get_job(args.job_id)
    ingest_job_reports(
        store=store,
        job_id=args.job_id,
        job_raw_dir=paths.job_raw_dir(args.job_id),
        job_identifiers=(
            {
                "strategy_id": job.strategy_id,
                "build_id": job.build_id,
                "params_id": job.params_id,
                "scenario_id": job.scenario_id,
            }
            if job
            else None
        ),
    )

    # Plugin ingest (optional).
    if job:
        strategy = reg.get_strategy(job.strategy_id)
        params = reg.get_params(job.params_id)
        scenario = reg.get_scenario(job.scenario_id)
        plugin_id = str((strategy.metadata_json.get("plugin_id") if strategy else "") or "").strip()
        if plugin_id:
            plugin = get_plugin(plugin_id)
            if plugin:
                run_ingest(
                    store,
                    plugin,
                    PluginContext(
                        strategy=strategy,  # type: ignore[arg-type]
                        build=None,
                        params=params,
                        scenario=scenario,
                        job=job,
                        job_raw_dir=paths.job_raw_dir(job.job_id),
                    ),
                )
    print(args.job_id)


def cmd_migrate_store(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)
    store = _store(artifacts_root, args.db_path)
    reg = JsonFileRegistry(artifacts_root)

    # Ensure schema + migrations are applied.
    store.ensure_schema()

    if not args.backfill_job_metrics:
        print(json.dumps({"event": "store_migrate_ok", "backfill_job_metrics": False}))
        return

    jobs_dir = artifacts_root / "registry" / "jobs"
    if not jobs_dir.is_dir():
        raise RuntimeError(f"jobs registry dir not found: {jobs_dir}")

    # Backfill job_metrics for any job that has report.json. This is fast (report.json only).
    job_files = sorted(jobs_dir.glob("*.json"))
    n_total = len(job_files)
    n_ingested = 0
    for i, jf in enumerate(job_files, start=1):
        try:
            job_id = jf.stem
            job = reg.get_job(job_id)
            if not job:
                continue
            raw_dir = paths.job_raw_dir(job_id)
            if not (raw_dir / "report.json").is_file():
                continue
            ingest_job_reports(
                store=store,
                job_id=job_id,
                job_raw_dir=raw_dir,
                job_identifiers={
                    "strategy_id": job.strategy_id,
                    "build_id": job.build_id,
                    "params_id": job.params_id,
                    "scenario_id": job.scenario_id,
                },
                metrics_only=True,
            )
            n_ingested += 1
            if args.progress and (i == 1 or i % 50 == 0):
                print(json.dumps({"event": "store_migrate_progress", "i": i, "total": n_total, "ingested": n_ingested}))
        except Exception:
            # Best-effort backfill; skip problematic jobs (partial artifacts etc.)
            continue

    print(json.dumps({"event": "store_migrate_ok", "backfill_job_metrics": True, "jobs_seen": n_total, "jobs_ingested": n_ingested}))


def cmd_inspect_job(args: argparse.Namespace) -> None:
    """
    Lightweight inspection helper to "interact" with results:
    - show DB rows in daily_metrics/trades
    - for tickcapture_v0-like bots: infer the tick output file and show a small preview
    """
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)
    reg = JsonFileRegistry(artifacts_root)
    store = _store(artifacts_root, args.db_path)

    job = reg.get_job(args.job_id)
    if not job:
        raise RuntimeError(f"Job not found in registry: {args.job_id}")

    scenario = reg.get_scenario(job.scenario_id)
    params = reg.get_params(job.params_id)

    # DB inspection (no pandas dependency).
    try:
        con = store._connect()  # noqa: SLF001 (intentionally minimal helper)
    except Exception as exc:
        print(json.dumps({"duckdb_available": False, "reason": str(exc)}, indent=2))
        con = None
    try:
        if con is not None:
            daily = con.execute(
                "SELECT date, net_pnl, n_trades, max_dd_intraday FROM daily_metrics WHERE job_id = ? ORDER BY date",
                [job.job_id],
            ).fetchall()
            trades_n = con.execute("SELECT COUNT(*) FROM trades WHERE job_id = ?", [job.job_id]).fetchone()[0]
            run_rows = con.execute(
                "SELECT status, exit_code, started_at, ended_at, error FROM runs WHERE job_id = ?",
                [job.job_id],
            ).fetchall()
        else:
            daily = []
            trades_n = 0
            run_rows = []
    finally:
        if con is not None:
            con.close()

    print(json.dumps({"job_id": job.job_id, "runs": run_rows, "daily_rows": len(daily), "trades": trades_n}, indent=2, default=str))

    # Plugin inspect hook (strategy-attached, explicit).
    plugin_id = ""
    try:
        strategy = reg.get_strategy(job.strategy_id)
        plugin_id = str((strategy.metadata_json.get("plugin_id") if strategy else "") or "").strip()
    except Exception:
        plugin_id = ""

    if plugin_id:
        plugin = get_plugin(plugin_id)
        if plugin:
            pctx = PluginContext(
                strategy=strategy,  # type: ignore[arg-type]
                build=None,
                params=params,
                scenario=scenario,
                job=job,
                job_raw_dir=paths.job_raw_dir(job.job_id),
            )
            pres = plugin.inspect(pctx)
            if pres:
                print(json.dumps(pres, indent=2, default=str))

    # Show where raw artifacts live.
    print(json.dumps({"job_raw_dir": str(paths.job_raw_dir(job.job_id))}, indent=2))


def _is_read_only_sql(sql: str) -> bool:
    head = sql.strip().lstrip("(").strip().lower()
    return head.startswith(("select", "with", "pragma", "show", "describe", "explain"))


def cmd_sql(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    store = _store(artifacts_root, args.db_path)

    q = str(args.query)
    if not bool(args.unsafe) and not _is_read_only_sql(q):
        raise RuntimeError("Refusing to run non-read-only SQL without --unsafe.")

    con = store._connect()  # noqa: SLF001 (intentional CLI helper)
    try:
        cur = con.execute(q)
        cols = [d[0] for d in (cur.description or [])]
        rows = cur.fetchall()
    finally:
        con.close()

    out = [{"_row": i, **{cols[j]: row[j] for j in range(len(cols))}} for i, row in enumerate(rows)]
    print(json.dumps(out, indent=2, default=str))


def cmd_report_metrics(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)

    job_id = str(args.job_id).strip()
    report_path = paths.job_raw_dir(job_id) / "report.json"
    report = load_report_json(report_path)
    out = extract_report_metrics(report, job_id=job_id)

    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(json.dumps(out, indent=2, sort_keys=True))


def cmd_portfolio_curve(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)

    job_ids = [x.strip() for x in str(args.job_ids).split(",") if x.strip()]
    if not job_ids:
        raise ValueError("No job_ids provided.")

    series = []
    for jid in job_ids:
        report_path = paths.job_raw_dir(jid) / "report.json"
        pts = load_equity_points_from_report_json(report_path)
        if not pts:
            raise RuntimeError(f"No equity points in report.json for job_id={jid}: {report_path}")
        series.append(pts)

    rows = build_portfolio_rows(series)
    if not rows:
        raise RuntimeError("No portfolio rows generated (unexpected).")

    out_csv = Path(args.out_csv).expanduser().resolve()
    out_svg = Path(args.out_svg).expanduser().resolve()
    write_portfolio_csv(out_csv, rows)
    write_portfolio_svg(out_svg, rows)

    print(json.dumps({"out_csv": str(out_csv), "out_svg": str(out_svg), "points": len(rows)}, indent=2))


def cmd_analyze_rank(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    store = _store(artifacts_root, args.db_path)

    job_ids = [j.strip() for j in str(args.job_ids).split(",") if j.strip()]
    if not job_ids:
        raise ValueError("No job ids provided.")

    plugin_id = str(args.plugin_id or "").strip()
    if plugin_id:
        plugin = get_plugin(plugin_id)
        if plugin:
            ranked = plugin.rank_jobs(store, job_ids)
            if ranked is not None:
                print(json.dumps(ranked, indent=2, default=str))
                return

    # Core fallback ranking:
    # - prefer report-derived `job_metrics.net_profit` (handles "0 closed trades but positive netProfit" due to open PnL)
    # - fallback to SUM(trades.pnl) when job_metrics is absent
    con = store._connect()  # noqa: SLF001
    try:
        jm_rows = con.execute(
            """
            SELECT job_id, net_profit, roi, total_trades
            FROM job_metrics
            WHERE job_id IN (SELECT * FROM UNNEST(?))
            """,
            [job_ids],
        ).fetchall()
        jm = {str(r[0]): {"net_profit": r[1], "roi": r[2], "total_trades": r[3]} for r in jm_rows}

        rows = []
        for jid in job_ids:
            n_trades = con.execute("SELECT COUNT(*) FROM trades WHERE job_id = ?", [jid]).fetchone()[0]
            pnl_sum = con.execute("SELECT COALESCE(SUM(pnl),0) FROM trades WHERE job_id = ?", [jid]).fetchone()[0]
            m = jm.get(jid) or {}
            net_profit = m.get("net_profit")
            roi = m.get("roi")
            score = float(net_profit) if net_profit is not None else float(pnl_sum)
            score_source = "job_metrics.net_profit" if net_profit is not None else "trades.pnl_sum"
            rows.append(
                {
                    "job_id": jid,
                    "score": score,
                    "score_source": score_source,
                    "n_trades": int(n_trades),
                    "pnl_sum": float(pnl_sum),
                    "net_profit": float(net_profit) if net_profit is not None else None,
                    "roi": float(roi) if roi is not None else None,
                }
            )
    finally:
        con.close()
    ranked = sorted(rows, key=lambda r: (-r["score"], r["n_trades"], r["job_id"]))
    print(json.dumps(ranked, indent=2, default=str))


def cmd_workflow_run(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else _default_db_path(artifacts_root)

    opts = WorkflowOptions(
        repo_root=repo,
        artifacts_root=artifacts_root,
        db_path=db_path,
        ctrader_bin=Path(args.ctrader_bin).expanduser().resolve(),
        algo_override=(Path(args.algo).expanduser().resolve() if args.algo else None),
        cbot_root=(Path(args.cbot_root).expanduser().resolve() if args.cbot_root else None),
        max_wait_minutes=int(args.max_wait_minutes),
        retries=int(args.retries),
        resume=bool(args.resume),
        continue_on_error=bool(args.continue_on_error),
        failures_jsonl=(Path(args.failures_jsonl).expanduser().resolve() if args.failures_jsonl else None),
        metrics_dir=(Path(args.metrics_dir).expanduser().resolve() if args.metrics_dir else None),
    )

    run_workflow_manifest(Path(args.manifest).expanduser().resolve(), opts=opts)


def cmd_monitor_job(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else _default_db_path(artifacts_root)
    tui_monitor_job(
        artifacts_root=artifacts_root,
        db_path=db_path,
        job_id=str(args.job_id).strip(),
        ui=str(args.ui),
        interval_s=float(args.interval_s),
        once=bool(args.once),
        duration_s=float(args.duration_s),
    )


def cmd_monitor_workflow(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else _default_db_path(artifacts_root)
    tui_monitor_workflow(
        artifacts_root=artifacts_root,
        db_path=db_path,
        manifest_path=Path(args.manifest).expanduser().resolve(),
        failures_jsonl=(Path(args.failures_jsonl).expanduser().resolve() if args.failures_jsonl else None),
        ui=str(args.ui),
        interval_s=float(args.interval_s),
        once=bool(args.once),
        duration_s=float(args.duration_s),
    )


def cmd_monitor_sweep(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    # db_path unused for sweep monitor right now; keep consistent CLI surface.
    _ = Path(args.db_path).expanduser().resolve() if args.db_path else _default_db_path(artifacts_root)
    tui_monitor_sweep(
        artifacts_root=artifacts_root,
        build_id=str(args.build_id).strip(),
        scenario_id=str(args.scenario_id).strip(),
        params_jsonl=Path(args.params_jsonl).expanduser().resolve(),
        ui=str(args.ui),
        interval_s=float(args.interval_s),
        once=bool(args.once),
        duration_s=float(args.duration_s),
    )


def cmd_view_sql(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    store = _store(artifacts_root, args.db_path)

    q = str(args.query)
    if not bool(args.unsafe) and not _is_read_only_sql(q):
        raise RuntimeError("Refusing to run non-read-only SQL without --unsafe.")

    con = store._connect()  # noqa: SLF001
    try:
        cur = con.execute(q)
        cols = [d[0] for d in (cur.description or [])]
        rows = cur.fetchall()
    finally:
        con.close()

    limit = max(1, int(args.limit))
    offset = max(0, int(args.offset))
    rows = rows[offset : offset + limit]
    out = [{cols[j]: row[j] for j in range(len(cols))} for row in rows]
    tui_render_rows(out, title=f"view-sql (rows {offset}..{offset + len(out) - 1})", ui=str(args.ui))


def cmd_dashboard(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else _default_db_path(artifacts_root)
    tui_dashboard(
        artifacts_root=artifacts_root,
        db_path=db_path,
        since_hours=int(args.since_hours),
        limit=int(args.limit),
        ui=str(args.ui),
    )


def cmd_compare_jobs(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else _default_db_path(artifacts_root)
    job_ids = [x.strip() for x in str(args.job_ids).split(",") if x.strip()]
    if not job_ids:
        raise ValueError("No job ids provided.")
    tui_compare_jobs(repo_root=repo, artifacts_root=artifacts_root, db_path=db_path, job_ids=job_ids, ui=str(args.ui))


def cmd_explore_sweep(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else _default_db_path(artifacts_root)
    tui_explore_sweep(
        artifacts_root=artifacts_root,
        db_path=db_path,
        build_id=str(args.build_id).strip(),
        scenario_id=str(args.scenario_id).strip(),
        limit=int(args.limit),
        ui=str(args.ui),
    )


def cmd_analyze_artifacts(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    tui_analyze_artifacts(artifacts_root=artifacts_root, ui=str(args.ui))


def cmd_clean(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)

    removed: list[str] = []

    if bool(args.clean_strategy_build_dirs):
        # Remove common .NET build outputs (bin/obj) to reduce clutter and duplication; safe to rebuild anytime.
        # Supported layouts:
        # - <repo>/strategies/**/(bin|obj)
        # - <repo>/research/shared/strategies/**/(bin|obj)
        for strategies_root in (repo / "strategies", repo / "research" / "shared" / "strategies"):
            if not strategies_root.is_dir():
                continue
            for p in strategies_root.rglob("*"):
                if p.is_dir() and p.name in {"bin", "obj"}:
                    shutil.rmtree(p, ignore_errors=True)
                    removed.append(str(p))

    if bool(args.prune_incomplete_jobs):
        jobs_root = paths.jobs_dir()
        if jobs_root.is_dir():
            for job_dir in jobs_root.iterdir():
                raw = job_dir / "raw"
                if not raw.is_dir():
                    continue
                ok = raw / ".RUN.OK"
                report_html = raw / "report.html"
                if ok.exists():
                    continue
                # Incomplete: no OK marker and no report.html.
                if not report_html.exists():
                    shutil.rmtree(job_dir, ignore_errors=True)
                    removed.append(str(job_dir))

    if bool(args.clean_cbot_root_mirrors):
        # Remove legacy mirrors; canonical cbotsets remain under artifacts/materialized_cbotsets.
        for name in ("cbot_root_sma", "cbot_root_tickcapture"):
            p = artifacts_root / name
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
                removed.append(str(p))

    if bool(args.prune_orphan_job_registry):
        # Remove registry job entries that have no corresponding artifacts/jobs/<job_id> directory.
        reg_jobs_dir = artifacts_root / "registry" / "jobs"
        jobs_dir = paths.jobs_dir()
        if reg_jobs_dir.is_dir():
            for reg_job_file in reg_jobs_dir.glob("*.json"):
                job_id = reg_job_file.stem
                if not (jobs_dir / job_id).exists():
                    try:
                        reg_job_file.unlink()
                        removed.append(str(reg_job_file))
                    except Exception:
                        pass

    if bool(args.prune_orphan_job_dirs):
        # Remove artifacts/jobs/<job_id> directories that are not present in registry.
        reg_jobs_dir = artifacts_root / "registry" / "jobs"
        reg_ids = set()
        if reg_jobs_dir.is_dir():
            reg_ids = {p.stem for p in reg_jobs_dir.glob("*.json")}
        jobs_dir = paths.jobs_dir()
        if jobs_dir.is_dir():
            for job_dir in jobs_dir.iterdir():
                if not job_dir.is_dir():
                    continue
                if job_dir.name not in reg_ids:
                    shutil.rmtree(job_dir, ignore_errors=True)
                    removed.append(str(job_dir))

    print(json.dumps({"removed": removed}, indent=2))


def _iter_jsonl(path: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {i} of {path}: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"Each jsonl line must be a JSON object (line {i} of {path})")
        out.append(obj)
    return out


def cmd_run_sweep(args: argparse.Namespace) -> None:
    repo = _repo_root(args.repo_root)
    artifacts_root = _artifacts_root(repo, args.artifacts_root)
    paths = ArtifactPaths(root=artifacts_root)
    reg = JsonFileRegistry(artifacts_root)
    store = _store(artifacts_root, args.db_path)

    strategy = reg.get_strategy(args.strategy_id)
    build = reg.get_build(args.build_id)
    scenario = reg.get_scenario(args.scenario_id)
    if not strategy or not build or not scenario:
        raise RuntimeError("Missing required registry entities (strategy/build/scenario).")

    ctrader_bin = Path(args.ctrader_bin).expanduser().resolve()
    ctid, account, token = _resolve_ctrader_creds(scenario.profile)

    algo_override = str(args.algo or "").strip()
    algo_path = Path(algo_override).expanduser().resolve() if algo_override else build.artifact_path
    if not Path(algo_path).is_file():
        # Back-compat for moved artifact roots: many historical registries stored absolute paths.
        fallback_name = str(getattr(build.artifact_path, "name", "") or "") or str(build.build_config.get("output_name") or "")
        if fallback_name:
            fallback = paths.build_dir(strategy.strategy_id, build.build_id) / fallback_name
            if fallback.is_file():
                algo_path = fallback
        if not Path(algo_path).is_file():
            raise FileNotFoundError(f"Algo artifact not found: {algo_path}")

    cbot_root = str(args.cbot_root or "").strip()
    cbot_root_path = Path(cbot_root).expanduser().resolve() if cbot_root else None

    params_lines = _iter_jsonl(Path(args.params_jsonl).expanduser().resolve())
    if not params_lines:
        raise ValueError("params.jsonl is empty.")

    # Pre-register params and construct job definitions.
    jobs: list[tuple[str, ParameterSet, Path, Path]] = []
    plugin_id = str((strategy.metadata_json.get("plugin_id") or "")).strip()
    plugin = get_plugin(plugin_id) if plugin_id else None
    for pjson in params_lines:
        if plugin:
            plugin_validate_params(plugin, pjson)
        pid = compute_params_id(pjson)
        p = ParameterSet(params_id=pid, strategy_id=strategy.strategy_id, schema_version="v1", params_json=pjson)
        if reg.get_params(pid) is None:
            reg.put_params(p)

        jid = compute_job_id(build.build_id, pid, scenario.scenario_id)
        raw_dir = paths.job_raw_dir(jid)
        raw_dir.mkdir(parents=True, exist_ok=True)

        # Ensure job exists in registry (needed for plugin prepare_params overlays).
        job_obj = reg.get_job(jid)
        if job_obj is None:
            job_obj = Job(
                job_id=jid,
                strategy_id=strategy.strategy_id,
                build_id=build.build_id,
                params_id=pid,
                scenario_id=scenario.scenario_id,
                created_at_utc=utc_now_iso(),
                tags=[],
            )
            reg.put_job(job_obj)

        effective_params = dict(pjson)
        if plugin:
            overlay = plugin.prepare_params(
                PluginContext(
                    strategy=strategy,
                    build=build,
                    params=p,
                    scenario=scenario,
                    job=job_obj,
                    job_raw_dir=raw_dir,
                ),
                effective_params,
            )
            if isinstance(overlay, dict) and overlay:
                effective_params.update(overlay)

        (raw_dir / "resolved_params.json").write_text(
            json.dumps(effective_params, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )

        cbotset_path = paths.cbotset_path(strategy.strategy_id, build.build_id, pid)
        write_cbotset(
            out_path=cbotset_path,
            params=effective_params,
            chart=CBotsetChart(symbol=scenario.symbol, period=scenario.period),
        )
        if cbot_root_path is not None:
            cbot_root_path.mkdir(parents=True, exist_ok=True)
            mirror = cbot_root_path / cbotset_path.name
            try:
                if mirror.exists() or mirror.is_symlink():
                    mirror.unlink()
                mirror.symlink_to(cbotset_path)
            except OSError:
                shutil.copy2(cbotset_path, mirror)
        jobs.append((jid, p, cbotset_path, raw_dir))

    parallel = max(1, int(args.parallel))
    retries = max(0, int(args.retries))
    resume = bool(args.resume)
    continue_on_error = bool(args.continue_on_error)

    def _one(jid: str, p: ParameterSet, cbotset_path: Path, raw_dir: Path) -> tuple[str, int, Optional[str]]:
        # Resume is implemented by the runner marker file.
        if resume and (raw_dir / ".RUN.OK").exists():
            ingest_job_reports(store=store, job_id=jid, job_raw_dir=raw_dir)
            if plugin:
                job_obj = reg.get_job(jid)
                if job_obj:
                    run_ingest(
                        store,
                        plugin,
                        PluginContext(
                            strategy=strategy,
                            build=build,
                            params=p,
                            scenario=scenario,
                            job=job_obj,
                            job_raw_dir=raw_dir,
                        ),
                    )
            return jid, 0, None

        attempt_count = retries + 1
        last_rc = 1
        err: Optional[str] = None

        for attempt in range(1, attempt_count + 1):
            launch_jitter_s = float(args.launch_jitter_seconds)
            if launch_jitter_s > 0:
                time.sleep(random.uniform(0.0, launch_jitter_s))
            wait_for_memory(float(args.mem_guard_free_gb), float(args.mem_guard_poll_s))

            started_at = __import__("datetime").datetime.utcnow()
            store.upsert_run(
                job_id=jid,
                strategy_id=strategy.strategy_id,
                build_id=build.build_id,
                params_id=p.params_id,
                scenario_id=scenario.scenario_id,
                engine_id="ctrader",
                parser_id="ctrader_html_v1",
                status="running",
                started_at=started_at,
                ended_at=None,
                exit_code=None,
                error=None,
                config_hash="",
            )

            rc = run_job(
                CTraderJob(
                    job_id=jid,
                    ctrader_bin=ctrader_bin,
                    algo_path=algo_path,
                    cbotset_path=cbotset_path,
                    out_dir=raw_dir,
                    start=scenario.start,
                    end=scenario.end,
                    ctid=ctid,
                    account=account,
                    symbol=scenario.symbol,
                    period=scenario.period,
                    balance=scenario.starting_balance,
                    commission=scenario.commission,
                    auth_token=token,
                ),
                max_wait_minutes=int(args.max_wait_minutes),
            )
            last_rc = int(rc)
            ended_at = __import__("datetime").datetime.utcnow()

            if last_rc == 0:
                store.upsert_run(
                    job_id=jid,
                    strategy_id=strategy.strategy_id,
                    build_id=build.build_id,
                    params_id=p.params_id,
                    scenario_id=scenario.scenario_id,
                    engine_id="ctrader",
                    parser_id="ctrader_html_v1",
                    status="ok",
                    started_at=started_at,
                    ended_at=ended_at,
                    exit_code=last_rc,
                    error=None,
                    config_hash="",
                )
                ingest_job_reports(store=store, job_id=jid, job_raw_dir=raw_dir)
                if plugin:
                    job_obj = reg.get_job(jid)
                    if job_obj:
                        run_ingest(
                            store,
                            plugin,
                            PluginContext(
                                strategy=strategy,
                                build=build,
                                params=p,
                                scenario=scenario,
                                job=job_obj,
                                job_raw_dir=raw_dir,
                            ),
                        )
                return jid, 0, None

            err = f"cTrader CLI returned non-zero exit code (attempt {attempt}/{attempt_count})"
            store.upsert_run(
                job_id=jid,
                strategy_id=strategy.strategy_id,
                build_id=build.build_id,
                params_id=p.params_id,
                scenario_id=scenario.scenario_id,
                engine_id="ctrader",
                parser_id="ctrader_html_v1",
                status="error",
                started_at=started_at,
                ended_at=ended_at,
                exit_code=last_rc,
                error=err,
                config_hash="",
            )
            if attempt < attempt_count:
                time.sleep(1.0)

        return jid, last_rc, err

    failures: list[tuple[str, int, str]] = []
    total = len(jobs)
    completed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
        futs = [pool.submit(_one, jid, p, cbotset, raw) for (jid, p, cbotset, raw) in jobs]
        for fut in concurrent.futures.as_completed(futs):
            jid, rc, err = fut.result()
            completed += 1
            print(json.dumps({"event": "sweep_progress", "done": completed, "total": total, "job_id": jid, "exit_code": int(rc)}, indent=2))
            if rc != 0:
                failures.append((jid, rc, err or "unknown error"))
                if not continue_on_error:
                    break

    if failures and not continue_on_error:
        j0, rc0, e0 = failures[0]
        raise RuntimeError(f"Sweep failed (first failure job_id={j0}, exit={rc0}): {e0}")

    if bool(args.emit_job_ids):
        print(
            json.dumps(
                {
                    "job_ids": [jid for (jid, _p, _cb, _raw) in jobs],
                    "failures": [{"job_id": j, "exit_code": rc, "error": e} for (j, rc, e) in failures],
                },
                indent=2,
            )
        )
    else:
        print(json.dumps({"jobs": len(jobs), "failures": len(failures)}, indent=2))


def main(argv: Optional[list[str]] = None) -> None:
    p = argparse.ArgumentParser(prog="ctrader-orchestrator")
    p.add_argument("--env-file", required=False, help="Path to .env file to load before running commands.")
    p.add_argument(
        "--env-override",
        action="store_true",
        help="If set, .env values override existing environment variables.",
    )
    p.add_argument("--repo-root", required=False)
    p.add_argument("--artifacts-root", required=False)
    p.add_argument("--db-path", required=False)

    sub = p.add_subparsers(dest="cmd", required=True)

    s_add = sub.add_parser("strategy-add", help="Register a strategy source directory.")
    s_add.add_argument("--strategy-id", required=True)
    s_add.add_argument("--source-dir", required=True)
    s_add.add_argument("--plugin-id", required=False, help="Optional strategy plugin id (e.g. tickcapture).")
    s_add.set_defaults(func=cmd_strategy_add)

    p_add = sub.add_parser("params-add", help="Add a parameter set from params.json.")
    p_add.add_argument("--strategy-id", required=True)
    p_add.add_argument("--file", required=True)
    p_add.set_defaults(func=cmd_params_add)

    sc_add = sub.add_parser("scenario-add", help="Add a scenario from scenario.json.")
    sc_add.add_argument("--file", required=True)
    sc_add.set_defaults(func=cmd_scenario_add)

    b_dotnet = sub.add_parser("build-dotnet", help="Build a csproj and copy artifact into artifacts/builds/...")
    b_dotnet.add_argument("--strategy-id", required=True)
    b_dotnet.add_argument("--csproj", required=True)
    b_dotnet.add_argument("--configuration", default="Debug")
    b_dotnet.add_argument("--tfm", required=True, help="Target framework moniker (e.g. net6.0)")
    b_dotnet.add_argument("--output-name", required=True, help="Output file name (e.g. MyBot.dll)")
    b_dotnet.add_argument("--source-rev", required=False, help="Optional source revision marker for build hashing")
    b_dotnet.set_defaults(func=cmd_build_dotnet)

    r_job = sub.add_parser("run-job", help="Run a single job (materialize cbotset -> run -> parse -> ingest).")
    r_job.add_argument("--strategy-id", required=True)
    r_job.add_argument("--build-id", required=True)
    r_job.add_argument("--params-id", required=True)
    r_job.add_argument("--scenario-id", required=True)
    r_job.add_argument("--ctrader-bin", required=True, help="Path to cTrader binary (job-specific).")
    r_job.add_argument("--algo", required=False, help="Optional override for build artifact path (job-specific).")
    r_job.add_argument("--cbot-root", required=False, help="Optional .cbotset mirror folder (job-specific).")
    r_job.add_argument("--max-wait-minutes", default="45")
    r_job.add_argument("--retries", default="0", help="Number of retries after a failed run (default 0).")
    r_job.set_defaults(func=cmd_run_job)

    rs = sub.add_parser("run-sweep", help="Run many ParameterSets from params.jsonl against one build+scenario.")
    rs.add_argument("--strategy-id", required=True)
    rs.add_argument("--build-id", required=True)
    rs.add_argument("--scenario-id", required=True)
    rs.add_argument("--params-jsonl", required=True)
    rs.add_argument("--ctrader-bin", required=True, help="Path to cTrader binary (job-specific).")
    rs.add_argument("--algo", required=False, help="Optional override for build artifact path (job-specific).")
    rs.add_argument("--cbot-root", required=False, help="Optional .cbotset mirror folder (job-specific).")
    rs.add_argument("--parallel", default="1")
    rs.add_argument("--max-wait-minutes", default="45")
    rs.add_argument("--retries", default="0")
    rs.add_argument("--resume", action="store_true")
    rs.add_argument("--continue-on-error", action="store_true")
    rs.add_argument("--emit-job-ids", action="store_true", help="Print JSON with job_ids for downstream analysis.")
    rs.add_argument("--mem-guard-free-gb", default="1.5")
    rs.add_argument("--mem-guard-poll-s", default="3.0")
    rs.add_argument("--launch-jitter-seconds", default="0.0")
    rs.set_defaults(func=cmd_run_sweep)

    pj = sub.add_parser("parse-job", help="Parse+ingest an existing job raw directory into DuckDB.")
    pj.add_argument("--job-id", required=True)
    pj.set_defaults(func=cmd_parse_job)

    mig = sub.add_parser("migrate-store", help="Apply additive DuckDB schema migrations; optionally backfill job_metrics from artifacts.")
    mig.add_argument("--backfill-job-metrics", action="store_true", help="Scan registry jobs and ingest report.json into job_metrics.")
    mig.add_argument("--progress", action="store_true", help="Emit periodic progress JSON.")
    mig.set_defaults(func=cmd_migrate_store)

    ij = sub.add_parser("inspect-job", help="Inspect job results from DuckDB and preview tick output if present.")
    ij.add_argument("--job-id", required=True)
    ij.set_defaults(func=cmd_inspect_job)

    sqlp = sub.add_parser("sql", help="Run a read-only SQL query against the DuckDB results store.")
    sqlp.add_argument("--query", required=True, help="SQL query string (read-only statements only by default).")
    sqlp.add_argument("--unsafe", action="store_true", help="Allow non-read-only SQL (use with care).")
    sqlp.set_defaults(func=cmd_sql)

    rm = sub.add_parser("report-metrics", help="Extract key backtest metrics from artifacts/jobs/<job_id>/raw/report.json.")
    rm.add_argument("--job-id", required=True)
    rm.add_argument("--out", required=False, help="Optional path to write the JSON output to disk.")
    rm.set_defaults(func=cmd_report_metrics)

    pc = sub.add_parser("portfolio-curve", help="Build a portfolio curve from multiple jobs' report.json equity points.")
    pc.add_argument("--job-ids", required=True, help="Comma-separated job ids (one per market).")
    pc.add_argument("--out-csv", required=True)
    pc.add_argument("--out-svg", required=True)
    pc.set_defaults(func=cmd_portfolio_curve)

    ar = sub.add_parser("analyze-rank", help="Rank a set of job_ids by performance metrics.")
    ar.add_argument("--job-ids", required=True, help="Comma-separated job ids.")
    ar.add_argument("--plugin-id", required=False, help="Optional plugin id to use for ranking rules.")
    ar.set_defaults(func=cmd_analyze_rank)

    wf = sub.add_parser("workflow-run", help="Run a manifest (jobs.jsonl) sequentially with resume/retry and failure logs.")
    wf.add_argument("--manifest", required=True, help="Path to jobs.jsonl (one job object per line).")
    wf.add_argument("--ctrader-bin", required=True, help="Path to cTrader binary.")
    wf.add_argument("--algo", required=False, help="Optional override for build artifact path.")
    wf.add_argument("--cbot-root", required=False, help="Optional .cbotset mirror folder.")
    wf.add_argument("--max-wait-minutes", default="180")
    wf.add_argument("--retries", default="1", help="Number of retries after a failed run (default 1).")
    wf.add_argument("--resume", action="store_true", help="Skip completed jobs (.RUN.OK/report.json) and re-ingest/emit metrics.")
    wf.add_argument("--continue-on-error", action="store_true", help="Continue after failures (writes failures.jsonl).")
    wf.add_argument(
        "--failures-jsonl",
        required=False,
        help="Optional output path for failures.jsonl (default: <manifest_dir>/failures.jsonl).",
    )
    wf.add_argument("--metrics-dir", required=False, help="Optional directory to write per-job report-metrics JSON outputs.")
    wf.set_defaults(func=cmd_workflow_run)

    mj = sub.add_parser("monitor-job", help="Live monitor a single job (status + logs + report metrics).")
    mj.add_argument("--job-id", required=True)
    mj.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    mj.add_argument("--interval-s", default="5.0")
    mj.add_argument("--once", action="store_true", help="Render once and exit (no refresh loop).")
    mj.add_argument("--duration-s", default="0.0", help="Optional max monitoring duration in seconds (0=run until Ctrl+C).")
    mj.set_defaults(func=cmd_monitor_job)

    mw = sub.add_parser("monitor-workflow", help="Live monitor a manifest-driven workflow (progress + failures).")
    mw.add_argument("--manifest", required=True)
    mw.add_argument("--failures-jsonl", required=False, help="Optional failures.jsonl path (default: <manifest_dir>/failures.jsonl).")
    mw.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    mw.add_argument("--interval-s", default="5.0")
    mw.add_argument("--once", action="store_true")
    mw.add_argument("--duration-s", default="0.0", help="Optional max monitoring duration in seconds (0=run until Ctrl+C).")
    mw.set_defaults(func=cmd_monitor_workflow)

    ms = sub.add_parser("monitor-sweep", help="Live monitor a sweep definition (expected jobs from params.jsonl).")
    ms.add_argument("--strategy-id", required=False, help="Optional (for symmetry with run-sweep).")
    ms.add_argument("--build-id", required=True)
    ms.add_argument("--scenario-id", required=True)
    ms.add_argument("--params-jsonl", required=True)
    ms.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    ms.add_argument("--interval-s", default="5.0")
    ms.add_argument("--once", action="store_true")
    ms.add_argument("--duration-s", default="0.0", help="Optional max monitoring duration in seconds (0=run until Ctrl+C).")
    ms.set_defaults(func=cmd_monitor_sweep)

    vs = sub.add_parser("view-sql", help="Render SQL results as a table (ANSI or Rich).")
    vs.add_argument("--query", required=True, help="SQL query string (read-only statements only by default).")
    vs.add_argument("--unsafe", action="store_true", help="Allow non-read-only SQL (use with care).")
    vs.add_argument("--limit", default="50")
    vs.add_argument("--offset", default="0")
    vs.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    vs.set_defaults(func=cmd_view_sql)

    db = sub.add_parser("dashboard", help="Quick dashboard over runs + job_metrics.")
    db.add_argument("--since-hours", default="24")
    db.add_argument("--limit", default="10")
    db.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    db.set_defaults(func=cmd_dashboard)

    cj = sub.add_parser("compare-jobs", help="Compare jobs side-by-side using job_metrics/report.json.")
    cj.add_argument("--job-ids", required=True, help="Comma-separated job ids.")
    cj.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    cj.set_defaults(func=cmd_compare_jobs)

    es = sub.add_parser("explore-sweep", help="Explore jobs for a build_id + scenario_id (prefers DuckDB, falls back to artifacts).")
    es.add_argument("--build-id", required=True)
    es.add_argument("--scenario-id", required=True)
    es.add_argument("--limit", default="50")
    es.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    es.set_defaults(func=cmd_explore_sweep)

    aa = sub.add_parser("analyze-artifacts", help="Storage breakdown for artifacts/ (read-only).")
    aa.add_argument("--ui", default="auto", choices=["auto", "ansi", "rich"])
    aa.set_defaults(func=cmd_analyze_artifacts)

    cl = sub.add_parser("clean", help="Clean up generated artifacts safely.")
    cl.add_argument(
        "--clean-strategy-build-dirs",
        action="store_true",
        help="Remove common .NET build outputs under strategies/** and research/shared/strategies/** (bin/obj).",
    )
    cl.add_argument("--prune-incomplete-jobs", action="store_true", help="Remove artifacts/jobs/* without .RUN.OK and without report.html.")
    cl.add_argument("--clean-cbot-root-mirrors", action="store_true", help="Remove legacy artifacts/cbot_root_* mirror directories.")
    cl.add_argument("--prune-orphan-job-registry", action="store_true", help="Remove registry/jobs/*.json entries with no artifacts/jobs/<job_id> dir.")
    cl.add_argument("--prune-orphan-job-dirs", action="store_true", help="Remove artifacts/jobs/<job_id> dirs that are not present in registry/jobs.")
    cl.set_defaults(func=cmd_clean)

    args = p.parse_args(argv)

    # Load .env in-process for convenience and compatibility with legacy harness env layouts.
    repo_root = _repo_root(args.repo_root)
    env_path = Path(args.env_file).expanduser().resolve() if args.env_file else default_env_path(repo_root)
    load_env_file(env_path, override=bool(args.env_override))
    args.func(args)


if __name__ == "__main__":
    main()


