from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from ..adapters.ctrader.cbotset_materializer import CBotsetChart, write_cbotset
from ..adapters.ctrader.direct_runner import CTraderJob, run_job
from ..adapters.ctrader.ingest import ingest_job_reports
from ..analysis.metrics import extract_report_metrics
from ..analysis.report_json import load_report_json
from ..core.artifacts import ArtifactPaths
from ..core.ids import job_id as compute_job_id
from ..core.models import Job, utc_now_iso
from ..core.registry import JsonFileRegistry
from ..plugins import PluginContext, get_plugin
from ..plugins.runner import run_ingest
from ..store.duckdb_store import make_store
from .manifest import ManifestJob, parse_manifest_jsonl
from .resume import check_job_completion


def _append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")


def _schema_sql_path() -> Path:
    # `workflow/runner.py` -> `ctrader_orchestrator/`
    return Path(__file__).resolve().parents[1] / "store" / "schema.sql"


def _profile_env(profile: str, key: str) -> str:
    return f"CTRADER_{profile.upper()}_{key}"


def _resolve_ctrader_creds(profile: str) -> tuple[str, str, str]:
    profiled_ctid = os.environ.get(_profile_env(profile, "CTID"), "").strip()
    profiled_account = os.environ.get(_profile_env(profile, "ACCOUNT"), "").strip()
    profiled_token = os.environ.get(_profile_env(profile, "AUTH_TOKEN"), "").strip()
    if profiled_ctid and profiled_account and profiled_token:
        return profiled_ctid, profiled_account, profiled_token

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


@dataclass(frozen=True)
class WorkflowOptions:
    repo_root: Path
    artifacts_root: Path
    db_path: Path
    ctrader_bin: Path
    algo_override: Optional[Path] = None
    cbot_root: Optional[Path] = None
    max_wait_minutes: int = 180
    retries: int = 1
    resume: bool = True
    continue_on_error: bool = True
    failures_jsonl: Optional[Path] = None
    metrics_dir: Optional[Path] = None


def _write_metrics_json(metrics_dir: Path, job: ManifestJob, jid: str, metrics: dict[str, Any]) -> Path:
    label = (job.label or "").strip()
    safe_label = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in label).strip("_")
    name = safe_label if safe_label else jid
    out = metrics_dir / f"{name}__{jid}.json" if safe_label else metrics_dir / f"{jid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return out


def _ensure_job_in_registry(reg: JsonFileRegistry, job: ManifestJob, jid: str) -> None:
    if reg.get_job(jid) is not None:
        return
    reg.put_job(
        Job(
            job_id=jid,
            strategy_id=job.strategy_id,
            build_id=job.build_id,
            params_id=job.params_id,
            scenario_id=job.scenario_id,
            created_at_utc=utc_now_iso(),
            tags=list(job.tags),
        )
    )


def _ingest_only(*, reg: JsonFileRegistry, paths: ArtifactPaths, store: Any, jid: str) -> None:
    job_obj = reg.get_job(jid)
    ingest_job_reports(
        store=store,
        job_id=jid,
        job_raw_dir=paths.job_raw_dir(jid),
        job_identifiers=(
            {
                "strategy_id": job_obj.strategy_id,
                "build_id": job_obj.build_id,
                "params_id": job_obj.params_id,
                "scenario_id": job_obj.scenario_id,
            }
            if job_obj
            else None
        ),
    )

    if not job_obj:
        return
    strategy = reg.get_strategy(job_obj.strategy_id)
    params = reg.get_params(job_obj.params_id)
    scenario = reg.get_scenario(job_obj.scenario_id)
    plugin_id = str((strategy.metadata_json.get("plugin_id") if strategy else "") or "").strip()
    if not plugin_id:
        return
    plugin = get_plugin(plugin_id)
    if not plugin:
        return
    run_ingest(
        store,
        plugin,
        PluginContext(
            strategy=strategy,  # type: ignore[arg-type]
            build=None,
            params=params,
            scenario=scenario,
            job=job_obj,
            job_raw_dir=paths.job_raw_dir(jid),
        ),
    )


def run_workflow_manifest(manifest_path: Path, *, opts: WorkflowOptions) -> None:
    reg = JsonFileRegistry(opts.artifacts_root)
    paths = ArtifactPaths(root=opts.artifacts_root)
    store = make_store(db_path=opts.db_path, schema_sql_path=_schema_sql_path())

    failures_path = opts.failures_jsonl or (manifest_path.parent / "failures.jsonl")

    jobs = parse_manifest_jsonl(manifest_path)
    total = len(jobs)

    for idx, mj in enumerate(jobs, start=1):
        jid = compute_job_id(mj.build_id, mj.params_id, mj.scenario_id)
        _ensure_job_in_registry(reg, mj, jid)

        print(json.dumps({"event": "workflow_job_start", "i": idx, "total": total, "job_id": jid, "label": mj.label}))

        completion = check_job_completion(paths, job_id=jid, store=store)
        if opts.resume and completion.ok:
            try:
                _ingest_only(reg=reg, paths=paths, store=store, jid=jid)
            except Exception as exc:
                _append_jsonl(
                    failures_path,
                    {
                        "job_id": jid,
                        "error": "parse_failed",
                        "detail": str(exc),
                        "manifest": mj.raw,
                    },
                )
                print(json.dumps({"event": "workflow_job_end", "job_id": jid, "status": "error", "reason": "parse_failed"}))
                if not opts.continue_on_error:
                    raise
                continue

            # Metrics emission is idempotent for completed jobs.
            report_json = paths.job_raw_dir(jid) / "report.json"
            if report_json.is_file() and opts.metrics_dir is not None:
                try:
                    metrics = extract_report_metrics(load_report_json(report_json), job_id=jid)
                    _write_metrics_json(opts.metrics_dir, mj, jid, metrics)
                except Exception:
                    pass

            print(
                json.dumps(
                    {
                        "event": "workflow_job_end",
                        "job_id": jid,
                        "status": "ok",
                        "reason": f"resumed ({completion.reason})",
                    }
                )
            )
            continue

        # Cleanup partial artifacts/jobs/<job_id> before running (matches research workflow script behavior).
        job_dir = paths.job_dir(jid)
        if job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)

        # Validate required registry entities.
        strategy = reg.get_strategy(mj.strategy_id)
        build = reg.get_build(mj.build_id)
        params = reg.get_params(mj.params_id)
        scenario = reg.get_scenario(mj.scenario_id)
        if not strategy or not build or not params or not scenario:
            _append_jsonl(
                failures_path,
                {
                    "job_id": jid,
                    "error": "missing_registry_entities",
                    "manifest": mj.raw,
                },
            )
            print(json.dumps({"event": "workflow_job_end", "job_id": jid, "status": "error", "reason": "missing_registry_entities"}))
            if not opts.continue_on_error:
                raise RuntimeError(f"Missing registry entities for job_id={jid}")
            continue

        # Resolve plugin (strategy-specific) behavior.
        plugin_id = str((strategy.metadata_json.get("plugin_id") or "")).strip()
        plugin = get_plugin(plugin_id) if plugin_id else None

        raw_dir = paths.job_raw_dir(jid)
        raw_dir.mkdir(parents=True, exist_ok=True)

        # Effective params = persisted params + optional job-specific plugin overlays.
        effective_params = dict(params.params_json)
        if plugin:
            overlay = plugin.prepare_params(
                PluginContext(
                    strategy=strategy,
                    build=build,
                    params=params,
                    scenario=scenario,
                    job=reg.get_job(jid),
                    job_raw_dir=raw_dir,
                ),
                effective_params,
            )
            if isinstance(overlay, dict) and overlay:
                effective_params.update(overlay)

        (raw_dir / "resolved_params.json").write_text(
            json.dumps(effective_params, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )

        # Materialize .cbotset under canonical artifacts path.
        cbotset_path = paths.cbotset_path(strategy.strategy_id, build.build_id, params.params_id)
        write_cbotset(out_path=cbotset_path, params=effective_params, chart=CBotsetChart(symbol=scenario.symbol, period=scenario.period))

        # Optional mirror folder for compatibility with legacy setups.
        if opts.cbot_root is not None:
            opts.cbot_root.mkdir(parents=True, exist_ok=True)
            mirror = opts.cbot_root / cbotset_path.name
            try:
                if mirror.exists() or mirror.is_symlink():
                    mirror.unlink()
                mirror.symlink_to(cbotset_path)
            except OSError:
                shutil.copy2(cbotset_path, mirror)

        ctid, account, token = _resolve_ctrader_creds(scenario.profile)
        algo_path = opts.algo_override if opts.algo_override is not None else build.artifact_path
        if not Path(algo_path).is_file():
            # Back-compat for moved artifact roots: historical registries may store absolute paths.
            fallback_name = str(getattr(build.artifact_path, "name", "") or "") or str(build.build_config.get("output_name") or "")
            if fallback_name:
                fallback = paths.build_dir(strategy.strategy_id, build.build_id) / fallback_name
                if fallback.is_file():
                    algo_path = fallback

        attempts = max(1, int(opts.retries) + 1)
        last_rc = 1
        last_err: Optional[str] = None
        for attempt in range(1, attempts + 1):
            try:
                last_rc = int(
                    run_job(
                        CTraderJob(
                            job_id=jid,
                            ctrader_bin=opts.ctrader_bin,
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
                        max_wait_minutes=int(opts.max_wait_minutes),
                    )
                )
            except Exception as exc:
                last_rc = 1
                last_err = str(exc)
            else:
                last_err = None if last_rc == 0 else f"cTrader CLI returned non-zero exit code (attempt {attempt})"

            if last_rc == 0:
                break
            if attempt < attempts:
                # Match the research script: cleanup and retry once (or N times) on failure.
                shutil.rmtree(job_dir, ignore_errors=True)
                raw_dir.mkdir(parents=True, exist_ok=True)
                time.sleep(1.0)

        if last_rc != 0:
            _append_jsonl(
                failures_path,
                {
                    "job_id": jid,
                    "rc": int(last_rc),
                    "error": "run_failed",
                    "detail": last_err,
                    "manifest": mj.raw,
                },
            )
            print(json.dumps({"event": "workflow_job_end", "job_id": jid, "status": "error", "reason": "run_failed", "rc": int(last_rc)}))
            if not opts.continue_on_error:
                raise RuntimeError(f"run-job failed rc={last_rc} job_id={jid}")
            continue

        # Ensure report.json exists (critical for research metrics / open PnL handling).
        report_json = raw_dir / "report.json"
        if not report_json.is_file():
            _append_jsonl(
                failures_path,
                {
                    "job_id": jid,
                    "rc": 0,
                    "error": "missing_report",
                    "manifest": mj.raw,
                },
            )
            print(json.dumps({"event": "workflow_job_end", "job_id": jid, "status": "error", "reason": "missing_report"}))
            if not opts.continue_on_error:
                raise RuntimeError(f"missing report.json after run for job_id={jid}")
            continue

        # Parse/ingest (core + plugin).
        try:
            ingest_job_reports(
                store=store,
                job_id=jid,
                job_raw_dir=raw_dir,
                job_identifiers={
                    "strategy_id": mj.strategy_id,
                    "build_id": mj.build_id,
                    "params_id": mj.params_id,
                    "scenario_id": mj.scenario_id,
                },
            )
            if plugin:
                job_obj = reg.get_job(jid)
                if job_obj:
                    run_ingest(
                        store,
                        plugin,
                        PluginContext(
                            strategy=strategy,
                            build=build,
                            params=params,
                            scenario=scenario,
                            job=job_obj,
                            job_raw_dir=raw_dir,
                        ),
                    )
        except Exception as exc:
            _append_jsonl(
                failures_path,
                {
                    "job_id": jid,
                    "rc": 0,
                    "error": "parse_failed",
                    "detail": str(exc),
                    "manifest": mj.raw,
                },
            )
            print(json.dumps({"event": "workflow_job_end", "job_id": jid, "status": "error", "reason": "parse_failed"}))
            if not opts.continue_on_error:
                raise
            continue

        if opts.metrics_dir is not None:
            try:
                metrics = extract_report_metrics(load_report_json(report_json), job_id=jid)
                _write_metrics_json(opts.metrics_dir, mj, jid, metrics)
            except Exception:
                pass

        print(json.dumps({"event": "workflow_job_end", "job_id": jid, "status": "ok"}))

