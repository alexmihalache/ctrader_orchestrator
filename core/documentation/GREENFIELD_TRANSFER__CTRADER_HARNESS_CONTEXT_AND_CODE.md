# Greenfield Transfer Pack — cTrader CLI Harness (Context + Code to Keep)

Copy this file into the new project repo. It is designed to be usable **without any other context from this repository**.

It contains:

- **Operational context** you must preserve (env vars, secrets handling, CLI flags, artifact layout).
- **Full code samples** (copied from the working implementation) that you can port as a starting point.

This is intentionally biased toward “make it work reliably” for an AI agent loop:

> edit C# strategy → compile/build → generate params → materialize `.cbotset` → run CLI → parse results → store → analyze → iterate

---

## What must carry over (high-signal context)

### cTrader CLI requires `.cbotset`

- The harness must be able to execute a backtest only when it can provide:
  - a strategy artifact path (passed as `--algo`)
  - a `.cbotset` (either passed directly or referenced by id + `--cbot-root`)
- Therefore, `.cbotset` is an **engine-required artifact**, not a platform concept.
- In greenfield, treat `.cbotset` generation as a **materialization step** from `ParameterSet JSON`.

### Environment variables (current working contract)

The current working configs use env expansion (`$VAR` / `${VAR}`) to avoid hardcoding secrets/paths.

#### Paths (non-secret)

- `CTRADER_BIN`: cTrader CLI binary (or wrapper) path
- `ALGO`: path to the strategy artifact passed to `--algo`
- `CBOT_ROOT`: directory containing `.cbotset` files

#### Credentials (secrets)

- `CTRADER_CTID`
- `CTRADER_ACCOUNT`
- `CTRADER_AUTH_TOKEN` (**secret**)
- `CTRADER_CLI_AUTHTOKEN` (**secret**, preferred for direct CLI runs when used with `--environment-variables`)

#### Execution defaults (should be Scenario-controlled in greenfield)

- `CTRADER_SYMBOL`
- `CTRADER_PERIOD`

#### Security rule (must keep)

- Never persist secrets (auth tokens) into:
  - DuckDB
  - artifact metadata JSON
  - logs committed to VCS

### cTrader CLI flags (what the runner/harness must pass)

The working runner passes these flags:

- `--algo <path>`
- `--cbot-root <path>`
- `--ctid <id>`
- `--account <id>`
- `--symbol <symbol>`
- `--period <timeframe>`
- `--balance <float>`
- `--commission <float>`
- `--auth-token <token>`
- `--output-dir <path>`
- `--cbotset-id <id>`
- `--from-date YYYY-MM-DD`
- `--to-date YYYY-MM-DD`

In greenfield, do not depend on `CTRADER_SYMBOL` / `CTRADER_PERIOD` for multi-market experiments:

- Store these in the **Scenario** and pass them explicitly per job.

### Artifact layout (deterministic)

You want deterministic paths for agent autonomy (so it can find things later):

- `artifacts/materialized_cbotsets/<strategy_id>/<build_id>/<params_id>.cbotset`
- `artifacts/jobs/<job_id>/raw/` (CLI outputs)
- `artifacts/jobs/<job_id>/meta.json` (no secrets)

### Decision: direct CLI runner (recommended) vs legacy harness scripts

This repository historically used two layers:

- `run_forward_backtests.py`: orchestrates many windows by calling…
- `06a.backtest_cbotsets_range_v3.py`: runs the actual cTrader CLI processes in parallel and writes reports/logs.

For a **greenfield, standalone, minimal harness**, you should **not** depend on those old scripts.
Instead:

- build a **direct CLI job runner** inside the new project, borrowing the best execution practices from `06a`.

Best practices to carry over (and keep in the new runner):

- **Call the cTrader binary directly** (e.g. `/Applications/cTrader.app/Contents/MacOS/cTrader.Mac backtest …`)
  - This is the key to avoiding the UI “opening up” per backtest. Do **not** use `open -a cTrader`.
- **Use** `--exit-on-stop` so cTrader exits cleanly when backtest completes.
- **Use** `--report` and `--report-json` to write reports to known paths (avoid scraping UI folders).
- **Use** `--environment-variables` and pass the auth token via env var:
  - `CTRADER_CLI_AUTHTOKEN=<token>` (do not persist token anywhere).
- **Process groups + signal forwarding**
  - run each backtest in its own process group so SIGINT/SIGTERM can stop the whole tree.
- **Live tee stdout/stderr to log files** while also streaming to console (agent can tail logs).
- **Completion detection**
  - detect “done” by parsing stdout markers and/or the process exiting, then allow a small flush grace.
- **Concurrency control**
  - parallel runs + optional jitter to avoid synchronized spawns.
- **Memory guard (macOS)**
  - gate new launches on free memory to reduce crashes.
- **Resume markers**
  - create `.RUN.START` and `.RUN.OK` in each job output folder to skip completed jobs safely.

### `.cbotset` materializer (JSON → `.cbotset`)

We inspected real `.cbotset` files in this repo and they are **JSON** with this shape:

```json
{
  "Chart": { "Symbol": "NAS100_SB", "Period": "t1" },
  "Parameters": { "BaseTicks": "7000", "EoDLossCut": "False", "...": "..." }
}
```

Important notes:

- Values in `"Parameters"` are typically **strings** (even for numbers/bools). Keep that for compatibility.
- `"Chart"` is optional in many setups, but including it makes `.cbotset` self-describing.

### Complete `report.html` parser

cTrader `report.html` embeds JSON inside:

- `<script id="backtesting-report"> …JSON… </script>`

A minimal, robust parser can regex-extract that JSON and then you can:

- parse trades from `history.items`
- parse summary metrics from `main` and `equity`

### Storage (DuckDB) — minimal tables

The current project uses a “forward testing” schema with:

- `forward_daily_policy`
- `forward_daily_cbotset`
- `forward_trades`

Important clarification:

- In this repository, `age_bucket` is **market-state age bucket** (a “micro-state” derived from regime/state age).
- That is **domain logic** from this particular research project, not a core requirement of a cTrader harness.

In a greenfield harness, you should either:

- **remove** `state` / `age_bucket` entirely, or
- store them as opaque, optional **context metadata** (e.g. `context_json`) so the harness stays algo-agnostic.

The schema below is therefore included as a *working legacy example*, and a clean greenfield alternative is provided immediately after.

---

## Code samples to keep (copied in full from working implementation)

The sections below include full files. When porting:

- Rename `policy_id/run_id/cbotset_id` to greenfield concepts:
  - `strategy_id/build_id/params_id/scenario_id/job_id`
- Keep the subprocess invocation / parsing logic largely intact.

---

## 0) `.cbotset` materializer (ParameterSet JSON → `.cbotset` JSON)

This is the missing adapter piece that makes the greenfield harness standalone.

File (greenfield suggestion): `ctrader_harness/cbotset_materializer.py`

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional


@dataclass(frozen=True)
class CBotsetChart:
    """Optional chart metadata embedded in `.cbotset`."""

    symbol: str
    period: str


def _to_ctrader_param_value(v: Any) -> str:
    """
    cTrader `.cbotset` files in this repo store parameter values as strings.

    Keep that behavior for compatibility:
    - bool -> "True"/"False"
    - int  -> "123"
    - float-> stable decimal-ish string
    - str  -> as-is
    """
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        # Stable, compact representation (avoids scientific notation for most values)
        return format(v, ".15g")
    if v is None:
        # Decision: treat None as empty string (caller can also choose to drop keys).
        return ""
    return str(v)


def materialize_cbotset_json(
    *,
    params: Mapping[str, Any],
    chart: Optional[CBotsetChart] = None,
) -> dict[str, Any]:
    """
    Build the JSON object that will be written to a `.cbotset` file.
    """
    payload: dict[str, Any] = {}
    if chart is not None:
        payload["Chart"] = {"Symbol": chart.symbol, "Period": chart.period}

    payload["Parameters"] = {k: _to_ctrader_param_value(v) for k, v in params.items()}
    return payload


def write_cbotset(
    *,
    out_path: Path,
    params: Mapping[str, Any],
    chart: Optional[CBotsetChart] = None,
) -> Path:
    """
    Write a `.cbotset` file in the JSON format observed in this repository.

    - Uses sorted keys for deterministic output (useful for caching / hashing).
    - Never writes secrets (this file is parameters only).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = materialize_cbotset_json(params=params, chart=chart)
    out_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return out_path
```

---

## 0.1) Complete `report.html` parser (standalone)

This is a complete implementation (already minimal) and is safe to carry over as-is.

File: `ctrader_harness/report_parser.py`

```python
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional


def parse_ctrader_report_html(report_path: Path) -> Optional[Dict[str, Any]]:
    """
    Parse a cTrader report.html file and extract the embedded JSON payload.

    cTrader embeds a JSON blob inside:
      <script id="backtesting-report"> ... </script>
    """
    try:
        content = report_path.read_text(encoding="utf-8", errors="ignore")
        m = re.search(
            r'<script[^>]+id="backtesting-report">(.*?)</script>',
            content,
            re.DOTALL,
        )
        if not m:
            return None
        return json.loads(m.group(1))
    except Exception:
        return None


def load_cbotset(path: Path) -> Dict[str, Any]:
    """
    Load parameters from a `.cbotset` file.

    Supports:
    - JSON format (preferred): {"Parameters": {...}} or direct dict
    - key=value lines (fallback)
    """
    try:
        txt = path.read_text(encoding="utf-8")
    except OSError:
        return {}

    try:
        data = json.loads(txt)
        if isinstance(data, dict) and "Parameters" in data:
            return data["Parameters"]
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        kv: Dict[str, Any] = {}
        for line in txt.splitlines():
            m = re.match(r'\s*(.*?)\s*=\s*[\'"]?(.+?)[\'"]?\s*$', line)
            if m:
                key = m.group(1).strip()
                value = m.group(2).strip()
                try:
                    if "." in value:
                        kv[key] = float(value)
                    else:
                        kv[key] = int(value)
                except ValueError:
                    kv[key] = value
        return kv
```

---

## 0.2) Direct cTrader CLI runner (standalone, stripped-down best practices from `06a`)

This is the greenfield replacement for the old `run_forward_backtests.py` + `06a...` stack.
It runs the cTrader CLI **directly**, with:

- no UI spawning (call `cTrader.Mac backtest …`, not `open -a`)
- process group isolation and signal forwarding
- stdout/stderr tee to files
- report.html + report.json written to known locations
- resume markers, jitter, and macOS memory guard

File (greenfield suggestion): `ctrader_harness/direct_runner.py`

```python
from __future__ import annotations

import json
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional


RUN_START_MARK = ".RUN.START"
RUN_DONE_MARK = ".RUN.OK"

INFO_STOP_RE = re.compile(r"CBot instance .* stopped\.", re.IGNORECASE)
PROGRESS_DONE_RE = re.compile(r"Progress\\s*\\|\\s*Backtesting\\s*\\|\\s*100\\.00\\s*%\\s*\\|", re.IGNORECASE)

STOP = threading.Event()


def _on_sig(signum, _frame):
    # Minimal noise; safe for agent runs.
    print(f"[signal] Caught {signum}; will stop launching new runs and terminate active ones…")
    STOP.set()


signal.signal(signal.SIGINT, _on_sig)
signal.signal(signal.SIGTERM, _on_sig)


def to_cli_time(s: str) -> str:
    """
    Accepts:
      - 'YYYY-MM-DD'       -> 'DD/MM/YYYY 00:00'
      - 'YYYY-MM-DD HH:MM' -> 'DD/MM/YYYY HH:MM'
    """
    s = s.strip().replace("/", "-")
    if " " not in s:
        y, m, d = s.split("-")
        return f"{int(d):02d}/{int(m):02d}/{y} 00:00"
    dpart, hm = s.split()
    y, m, d = dpart.split("-")
    hh, mm = hm.split(":")
    return f"{int(d):02d}/{int(m):02d}/{y} {int(hh):02d}:{int(mm):02d}"


def _mac_free_gb() -> Optional[float]:
    """
    Best-effort macOS free memory estimate via vm_stat.
    Returns None on non-macOS or failure.
    """
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.check_output(["/usr/bin/vm_stat"]).decode("utf-8", "ignore")
        page_size = 4096
        for line in out.splitlines():
            if "page size of" in line:
                try:
                    page_size = int(line.split("page size of", 1)[1].split("bytes", 1)[0].strip())
                except Exception:
                    pass
                break
        pages = {}
        for line in out.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            v = v.strip().strip(".").replace(".", "")
            try:
                pages[k.strip()] = int(v)
            except Exception:
                pass
        free_pages = pages.get("Pages free", 0) + pages.get("Pages speculative", 0)
        free_bytes = free_pages * page_size
        return free_bytes / (1024**3)
    except Exception:
        return None


def _wait_for_memory(min_free_gb: float, poll_s: float) -> None:
    while True:
        free_gb = _mac_free_gb()
        if free_gb is None or free_gb >= min_free_gb:
            return
        print(f"[mem-guard] Free={free_gb:.2f} GB < {min_free_gb:.2f} GB; waiting {poll_s:.1f}s…")
        time.sleep(poll_s)


def _scan_for_done(text_block: str, done: threading.Event) -> None:
    if done.is_set():
        return
    if INFO_STOP_RE.search(text_block) or PROGRESS_DONE_RE.search(text_block):
        done.set()


def _tee_stream(stream, out_path: Path, done: threading.Event, prefix: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("ab") as f:
        buf = ""
        while True:
            chunk = stream.read(8192)
            if not chunk:
                if buf:
                    _scan_for_done(buf, done)
                break
            try:
                text = chunk.decode(errors="replace")
            except Exception:
                text = ""
            if text:
                buf += text
                if "\n" in buf:
                    lines = buf.splitlines(keepends=False)
                    buf = "" if text.endswith("\n") else lines.pop()
                    block = "\n".join(lines)
                    if block:
                        _scan_for_done(block, done)
                # Keep console readable for agent logs.
                for line in text.splitlines():
                    print(prefix + line)
            f.write(chunk)
            f.flush()


@dataclass(frozen=True)
class CTraderJob:
    job_id: str
    ctrader_bin: Path
    algo_path: Path
    cbotset_path: Path
    out_dir: Path
    start: str  # 'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM'
    end: str
    ctid: str
    account: str
    symbol: str
    period: str
    balance: float
    commission: float
    auth_token: str  # secret, env-only
    data_mode: str = "Ticks"


def run_job(
    job: CTraderJob,
    *,
    max_wait_minutes: int = 45,
    poll_interval: float = 2.0,
) -> None:
    job.out_dir.mkdir(parents=True, exist_ok=True)
    (job.out_dir / RUN_START_MARK).write_text(datetime.utcnow().isoformat(timespec="seconds") + "Z", encoding="utf-8")

    done_mark = job.out_dir / RUN_DONE_MARK
    if done_mark.exists():
        return

    start_cli = to_cli_time(job.start)
    end_cli = to_cli_time(job.end)

    report_html = job.out_dir / "report.html"
    report_json = job.out_dir / "report.json"
    stdout_log = job.out_dir / "stdout.log"
    stderr_log = job.out_dir / "stderr.log"

    env = os.environ.copy()
    env["CTRADER_CLI_AUTHTOKEN"] = job.auth_token  # secret

    cmd = [
        str(job.ctrader_bin.resolve()),
        "backtest",
        str(job.algo_path.resolve()),
        str(job.cbotset_path.resolve()),
        f"--start={start_cli}",
        f"--end={end_cli}",
        f"--data-mode={job.data_mode}",
        f"--ctid={job.ctid}",
        f"--account={job.account}",
        f"--symbol={job.symbol}",
        f"--period={job.period}",
        f"--balance={job.balance}",
        f"--commission={job.commission}",
        "--environment-variables",
        "--exit-on-stop",
        "--report",
        str(report_html.resolve()),
        "--report-json",
        str(report_json.resolve()),
    ]

    (job.out_dir / "meta.json").write_text(
        json.dumps(
            {
                "job_id": job.job_id,
                "start": job.start,
                "end": job.end,
                "symbol": job.symbol,
                "period": job.period,
                "balance": job.balance,
                "commission": job.commission,
                "report_html": str(report_html),
                "report_json": str(report_json),
                # Intentionally omit auth token.
                "cmd": cmd,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    prefix = f"[job:{job.job_id}] "
    print(prefix + "[cmd] " + " ".join(cmd))

    done = threading.Event()

    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
        start_new_session=True,  # isolates process group; helps terminate child tree on SIGINT
    )

    assert proc.stdout is not None
    assert proc.stderr is not None

    t_out = threading.Thread(target=_tee_stream, args=(proc.stdout, stdout_log, done, prefix), daemon=True)
    t_err = threading.Thread(target=_tee_stream, args=(proc.stderr, stderr_log, done, prefix), daemon=True)
    t_out.start()
    t_err.start()

    deadline = time.time() + max_wait_minutes * 60
    try:
        while time.time() < deadline:
            if STOP.is_set() or done.is_set():
                break
            if proc.poll() is not None:
                break
            time.sleep(poll_interval)

        # Small grace for report flush
        if done.is_set() and proc.poll() is None:
            time.sleep(2.0)

        if proc.poll() is None:
            # Try graceful shutdown of whole process group (POSIX); fall back to terminate/kill.
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGINT)
            except Exception:
                proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception:
                    proc.kill()

        t_out.join(timeout=5)
        t_err.join(timeout=5)

        if proc.returncode not in (0, None):
            raise RuntimeError(f"cTrader backtest failed (exit={proc.returncode}). See {stderr_log}")

        done_mark.write_text(datetime.utcnow().isoformat(timespec="seconds") + "Z", encoding="utf-8")
    finally:
        try:
            if proc.poll() is None:
                proc.kill()
        except Exception:
            pass


def run_jobs_parallel(
    jobs: list[CTraderJob],
    *,
    parallel_runs: int = 1,
    mem_guard_free_gb: float = 1.5,
    mem_guard_poll_s: float = 3.0,
    launch_jitter_seconds: float = 0.0,
    resume: bool = True,
) -> None:
    def _one(j: CTraderJob) -> None:
        if STOP.is_set():
            return
        if resume and (j.out_dir / RUN_DONE_MARK).exists():
            return
        if launch_jitter_seconds > 0:
            time.sleep(random.uniform(0.0, launch_jitter_seconds))
        _wait_for_memory(mem_guard_free_gb, mem_guard_poll_s)
        run_job(j)

    with ThreadPoolExecutor(max_workers=max(1, parallel_runs)) as pool:
        futs = [pool.submit(_one, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()
```

> Note: This runner intentionally avoids any “market state”, “age bucket”, or “policy” concepts. Those can be built on top as optional layers.

---

## 1) Minimal harness runner CLI (execute + parse)

File: `optimisation_pipeline/forward_testing/tools/minimal_harness.py`

```python
from __future__ import annotations

"""
Minimal cTrader harness runner + result ingester.

Goal: provide the simplest "programmatic harness" you can reuse:
1) Run the existing cTrader forward harness against a plan JSON.
2) Parse generated report HTML files into DuckDB.

This intentionally does NOT implement any policy logic. You bring a plan.
"""

import argparse
import json
from pathlib import Path
from typing import Set, Tuple

from ..common.config_loader import load_run_config
from ..common.ctrader_runner import run_harness
from ..common.result_parser import parse_forward_test_results
from ..common.validation import validate_run_inputs


def _infer_expected_cbotsets_from_plan(plan_path: Path) -> Set[str]:
    """
    Infer expected cbotset_ids from a harness-compatible plan JSON.

    Harness plan format (legacy / harness-compatible):
      {
        "/abs/path/to/params.cbotset": {"batch_id": "B2", "run_id": "78", "forward_ranges": [...]},
        ...
      }

    We normalize run_id to 5-digit zero padded format to match parser outputs (B2:00078).
    """
    raw = json.loads(plan_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return set()

    expected: Set[str] = set()
    for _, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        batch_id = str(entry.get("batch_id", "") or "").strip()
        run_id = str(entry.get("run_id", "") or "").strip()
        if not batch_id or not run_id:
            continue
        if run_id.isdigit():
            run_id_norm = f"{int(run_id):05d}"
        else:
            run_id_norm = run_id
        expected.add(f"{batch_id}:{run_id_norm}")

    return expected


def _plan_and_cfg_paths(config_path: Path, plan_path: Path | None) -> Tuple[Path, Path]:
    cfg_path = config_path.expanduser().resolve()
    if plan_path is None:
        # Convention: place plan next to config, name it plan.json
        plan_path = cfg_path.parent / "plan.json"
    return cfg_path, plan_path.expanduser().resolve()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Minimal: run cTrader harness for a plan and ingest results into DuckDB."
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Path to forward-testing run config (JSON/YAML).",
    )
    parser.add_argument(
        "--plan",
        required=False,
        help="Path to harness-compatible plan JSON. If omitted, defaults to <config_dir>/plan.json",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute the harness (default is parse-only).",
    )
    parser.add_argument(
        "--parse",
        action="store_true",
        help="Parse results into DuckDB (default is parse-only).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print harness command without executing.",
    )
    args = parser.parse_args()

    cfg_path, plan_path = _plan_and_cfg_paths(
        Path(args.config), Path(args.plan) if args.plan else None
    )
    cfg = load_run_config(cfg_path)
    validate_run_inputs(cfg)

    if not plan_path.is_file():
        raise FileNotFoundError(
            f"Plan file not found: {plan_path}\n"
            "Provide --plan or create <config_dir>/plan.json."
        )

    # Default behavior: parse-only if neither flag provided.
    do_execute = bool(args.execute)
    do_parse = bool(args.parse) or (not args.execute and not args.parse)

    if do_execute:
        # Keep behavior simple: dry-run is controlled here, not via policy_params.
        run_harness(plan_path, cfg, dry_run=bool(args.dry_run))

    if do_parse and not args.dry_run:
        expected_cbotsets = _infer_expected_cbotsets_from_plan(plan_path)
        parse_forward_test_results(cfg, expected_cbotsets=expected_cbotsets or None)


if __name__ == "__main__":
    main()
```

---

## 2) Config loader (env var expansion + strongly typed config)

File: `optimisation_pipeline/forward_testing/common/config_loader.py`

```python
from __future__ import annotations

"""
Config loader for forward-testing policies.

This module is responsible for:

- Reading a YAML or JSON run config file.
- Validating required fields and basic invariants.
- Converting raw values into a `RunConfig` instance.

YAML support is optional: if `pyyaml` is not installed, only JSON configs
are accepted. This avoids adding a hard dependency while still allowing
ergonomic configs when YAML is available.
"""

import hashlib
import json
import os
from datetime import date
from pathlib import Path
from typing import Any, Dict, Mapping

from .config import (
    RunConfig,
    SimMode,
    compute_run_hash,
    normalise_per_state_risk_multipliers,
)


def _read_text(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Config file does not exist: {path}")
    return path.read_text(encoding="utf-8")


def _load_structured(path: Path, raw_text: str) -> Mapping[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return json.loads(raw_text)
    if suffix in {".yml", ".yaml"}:
        try:
            import yaml  # type: ignore[import]
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError(
                "YAML config requested but PyYAML is not installed. "
                "Install `pyyaml` or use a JSON config instead."
            ) from exc
        return yaml.safe_load(raw_text)
    raise ValueError(
        f"Unsupported config extension '{suffix}'. Use .json, .yml or .yaml."
    )


def _expand_env(value: str) -> str:
    """
    Expand environment variables in a string (e.g. "$VAR" or "${VAR}").

    This allows config files to reference values from the shell / .env
    without hard-coding sensitive paths or credentials.
    """
    return os.path.expandvars(value)


def _parse_date(value: Any, field_name: str) -> date:
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ValueError(f"Expected {field_name} as ISO date string, got {value!r}.")
    value = value.strip()
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(
            f"Invalid {field_name} value {value!r}; expected YYYY-MM-DD."
        ) from exc


def _parse_path(value: Any, field_name: str) -> Path:
    if isinstance(value, Path):
        return value
    if not isinstance(value, str):
        raise ValueError(f"Expected {field_name} as path string, got {value!r}.")
    expanded = _expand_env(value)
    return Path(expanded).expanduser()


def _parse_env_aware_str(value: Any, field_name: str) -> str:
    """
    Parse a string field and expand any environment variables embedded in it.

    This is useful for fields like cTrader credentials that you may keep in
    a .env file and reference from the config as "$VAR".
    """
    if isinstance(value, str):
        return _expand_env(value)
    return str(value)


def _required(config: Mapping[str, Any], key: str) -> Any:
    if key not in config:
        raise ValueError(f"Missing required config key: {key!r}")
    return config[key]


def load_run_config(path: str | Path) -> RunConfig:
    """
    Load and validate a forward-testing run configuration.

    This function is the single entry point for turning an on-disk config
    file into a strongly-typed `RunConfig`. It also computes a stable
    `config_hash` based on the raw file contents for traceability.
    """
    config_path = Path(path).expanduser()
    raw_text = _read_text(config_path)
    raw_struct = _load_structured(config_path, raw_text)
    if not isinstance(raw_struct, dict):
        raise ValueError("Config root must be a mapping/object.")

    cfg: Dict[str, Any] = dict(raw_struct)

    # Core identifiers
    policy_id = str(_required(cfg, "policy_id"))
    run_id = str(_required(cfg, "run_id"))

    # Simulation / portfolio mode
    sim_mode = SimMode.from_str(str(_required(cfg, "sim_mode")))
    portfolio_mode = str(_required(cfg, "portfolio_mode")).lower()
    if portfolio_mode not in {"reset", "cumulative"}:
        raise ValueError(
            f"Invalid portfolio_mode {portfolio_mode!r}; "
            "expected 'reset' or 'cumulative'."
        )

    # Date range
    start_date = _parse_date(_required(cfg, "start_date"), "start_date")
    end_date = _parse_date(_required(cfg, "end_date"), "end_date")
    if end_date < start_date:
        raise ValueError(
            f"end_date {end_date.isoformat()} is before start_date "
            f"{start_date.isoformat()}."
        )

    # Compute run hash from key identifying fields
    run_hash = compute_run_hash(start_date, end_date, policy_id, sim_mode, portfolio_mode)

    # Capital configuration
    base_capital = float(_required(cfg, "base_capital"))
    raw_risk_map = _required(cfg, "per_state_risk_multipliers")
    if not isinstance(raw_risk_map, Mapping):
        raise ValueError("per_state_risk_multipliers must be a mapping.")
    per_state_risk_multipliers = normalise_per_state_risk_multipliers(raw_risk_map)

    # Data and result paths
    state_table_path = _parse_path(_required(cfg, "state_table_path"), "state_table_path")
    theta_library_state_path = _parse_path(
        _required(cfg, "theta_library_state_path"), "theta_library_state_path"
    )
    theta_params_path = _parse_path(
        _required(cfg, "theta_params_path"), "theta_params_path"
    )
    forward_duckdb_path = _parse_path(
        _required(cfg, "forward_duckdb_path"), "forward_duckdb_path"
    )
    ctrader_db_raw = cfg.get("ctrader_db_path")
    ctrader_db_path = _parse_path(ctrader_db_raw, "ctrader_db_path") if ctrader_db_raw else None
    results_root = _parse_path(_required(cfg, "results_root"), "results_root")

    # Execution / harness integration
    execution_mode_raw = str(cfg.get("execution_mode", "selection_only")).strip().lower()
    if execution_mode_raw not in {"selection_only", "harness", "direct_cli"}:
        raise ValueError(
            f"Invalid execution_mode {execution_mode_raw!r}; expected one of "
            "'selection_only', 'harness', or 'direct_cli'."
        )
    execution_mode = execution_mode_raw

    forward_runner_raw = cfg.get("forward_runner_script")
    forward_runner_script = _parse_path(forward_runner_raw, "forward_runner_script") if forward_runner_raw else None

    forward_six_a_raw = cfg.get("forward_six_a_path")
    forward_six_a_path = _parse_path(forward_six_a_raw, "forward_six_a_path") if forward_six_a_raw else None

    forward_plan_dir_raw = cfg.get("forward_plan_dir")
    if forward_plan_dir_raw is None:
        forward_plan_dir = results_root / "plans"
    else:
        forward_plan_dir = _parse_path(forward_plan_dir_raw, "forward_plan_dir")

    # cTrader connectivity
    ctrader_bin = _parse_path(_required(cfg, "ctrader_bin"), "ctrader_bin")
    algo_path = _parse_path(_required(cfg, "algo_path"), "algo_path")
    cbot_root = _parse_path(_required(cfg, "cbot_root"), "cbot_root")
    ctid = _parse_env_aware_str(_required(cfg, "ctid"), "ctid")
    account = _parse_env_aware_str(_required(cfg, "account"), "account")
    symbol = _parse_env_aware_str(_required(cfg, "symbol"), "symbol")
    period = _parse_env_aware_str(_required(cfg, "period"), "period")
    balance = float(_required(cfg, "balance"))
    commission = float(_required(cfg, "commission"))
    auth_token = _parse_env_aware_str(_required(cfg, "auth_token"), "auth_token")

    # Policy-specific parameters (optional)
    epsilon = cfg.get("epsilon")
    if epsilon is None:
        epsilon_f = None
    else:
        try:
            epsilon_f = float(epsilon)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid epsilon value: {epsilon!r}") from exc

    window_days_raw = cfg.get("window_days")
    if window_days_raw is None:
        window_days = None
    else:
        try:
            window_days = int(window_days_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid window_days value: {window_days_raw!r}") from exc

    policy_params_raw = cfg.get("policy_params") or {}
    if not isinstance(policy_params_raw, Mapping):
        raise ValueError("policy_params must be a mapping/dict if provided.")
    policy_params: Dict[str, Any] = dict(policy_params_raw)

    # Traceability metadata
    policy_version_hash = str(cfg.get("policy_version_hash", "") or "")
    config_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    rng_seed_raw = cfg.get("rng_seed", 0)
    try:
        rng_seed = int(rng_seed_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid rng_seed value: {rng_seed_raw!r}") from exc

    return RunConfig(
        policy_id=policy_id,
        run_id=run_id,
        run_hash=run_hash,
        sim_mode=sim_mode,
        portfolio_mode=portfolio_mode,
        start_date=start_date,
        end_date=end_date,
        base_capital=base_capital,
        per_state_risk_multipliers=per_state_risk_multipliers,
        state_table_path=state_table_path,
        theta_library_state_path=theta_library_state_path,
        theta_params_path=theta_params_path,
        forward_duckdb_path=forward_duckdb_path,
        ctrader_db_path=ctrader_db_path,
        results_root=results_root,
        ctrader_bin=ctrader_bin,
        algo_path=algo_path,
        cbot_root=cbot_root,
        ctid=ctid,
        account=account,
        symbol=symbol,
        period=period,
        balance=balance,
        commission=commission,
        auth_token=auth_token,
        execution_mode=execution_mode,
        forward_runner_script=forward_runner_script,
        forward_six_a_path=forward_six_a_path,
        forward_plan_dir=forward_plan_dir,
        epsilon=epsilon_f,
        window_days=window_days,
        policy_params=policy_params,
        policy_version_hash=policy_version_hash,
        config_hash=config_hash,
        rng_seed=rng_seed,
    )
```

---

## 3) RunConfig (typed config + run hashing)

File: `optimisation_pipeline/forward_testing/common/config.py`

```python
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Mapping, MutableMapping, Optional


class SimMode(str, Enum):
    RESET = "reset"
    CUMULATIVE = "cumulative"
    LIVE_NO_EOD = "live_no_eod"

    @classmethod
    def from_str(cls, value: str) -> "SimMode":
        cleaned = value.strip().lower()
        for mode in cls:
            if mode.value == cleaned:
                return mode
        valid = ", ".join(m.value for m in cls)
        raise ValueError(f"Unsupported sim_mode '{value}'. Expected one of: {valid}.")


def compute_run_hash(
    start_date: date,
    end_date: date,
    policy_id: str,
    sim_mode: SimMode,
    portfolio_mode: str,
) -> str:
    hash_input = (
        f"{start_date.isoformat()}|"
        f"{end_date.isoformat()}|"
        f"{policy_id}|"
        f"{sim_mode.value}|"
        f"{portfolio_mode.lower()}"
    )
    hash_bytes = hashlib.sha256(hash_input.encode("utf-8")).digest()
    return hash_bytes.hex()[:6]


@dataclass
class RunConfig:
    policy_id: str
    run_id: str
    sim_mode: SimMode
    portfolio_mode: str

    start_date: date
    end_date: date

    base_capital: float
    per_state_risk_multipliers: Dict[int, float]

    state_table_path: Path
    theta_library_state_path: Path
    theta_params_path: Path
    forward_duckdb_path: Path
    results_root: Path

    execution_mode: str
    forward_plan_dir: Path

    ctrader_bin: Path
    algo_path: Path
    cbot_root: Path
    ctid: str
    account: str
    symbol: str
    period: str
    balance: float
    commission: float
    auth_token: str

    run_hash: str = ""
    ctrader_db_path: Optional[Path] = None
    forward_runner_script: Optional[Path] = None
    forward_six_a_path: Optional[Path] = None
    epsilon: Optional[float] = None
    window_days: Optional[int] = None
    policy_params: Dict[str, Any] = field(default_factory=dict)

    policy_version_hash: str = ""
    config_hash: str = ""
    rng_seed: int = 0

    def as_log_dict(self) -> Dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "run_id": self.run_id,
            "sim_mode": self.sim_mode.value,
            "execution_mode": self.execution_mode,
            "portfolio_mode": self.portfolio_mode,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "base_capital": float(self.base_capital),
            "policy_version_hash": self.policy_version_hash,
            "config_hash": self.config_hash,
            "rng_seed": int(self.rng_seed),
        }


def normalise_per_state_risk_multipliers(
    raw: Mapping[str, Any] | Mapping[int, Any] | MutableMapping[Any, Any],
) -> Dict[int, float]:
    result: Dict[int, float] = {}
    for key, value in raw.items():
        try:
            state_int = int(key)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid state key in per_state_risk_multipliers: {key!r}") from exc
        try:
            mult = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid multiplier for state {key!r}: {value!r}") from exc
        result[state_int] = mult
    return result
```

---

## 4) cTrader runner (CLI command builder + harness invoker)

File: `optimisation_pipeline/forward_testing/common/ctrader_runner.py`

```python
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence

from .config import RunConfig


@dataclass
class CTraderRunResult:
    cbotset_id: str
    start_date: date
    end_date: date
    output_dir: Path
    command: List[str]
    returncode: Optional[int] = None
    stdout: Optional[str] = None
    stderr: Optional[str] = None


def build_output_dir(cfg: RunConfig, cbotset_id: str, start: date, end: date) -> Path:
    root = cfg.results_root
    start_s = start.isoformat()
    end_s = end.isoformat()
    return root / cfg.policy_id / f"{start_s}_{end_s}" / cbotset_id


def build_ctrader_command(
    cfg: RunConfig,
    cbotset_id: str,
    start: date,
    end: date,
    output_dir: Path,
    extra_args: Optional[Sequence[str]] = None,
) -> List[str]:
    cmd: List[str] = [
        str(cfg.ctrader_bin),
        "--algo",
        str(cfg.algo_path),
        "--cbot-root",
        str(cfg.cbot_root),
        "--ctid",
        cfg.ctid,
        "--account",
        cfg.account,
        "--symbol",
        cfg.symbol,
        "--period",
        cfg.period,
        "--balance",
        f"{cfg.balance}",
        "--commission",
        f"{cfg.commission}",
        "--auth-token",
        cfg.auth_token,
        "--output-dir",
        str(output_dir),
        "--cbotset-id",
        cbotset_id,
    ]

    cmd += ["--from-date", start.isoformat(), "--to-date", end.isoformat()]

    if extra_args:
        cmd.extend(map(str, extra_args))

    return cmd


def run_cbotset_for_date_range(
    cbotset_id: str,
    start: date,
    end: date,
    cfg: RunConfig,
    *,
    dry_run: bool = False,
    timeout_seconds: int = 3600,
    extra_args: Optional[Sequence[str]] = None,
) -> CTraderRunResult:
    output_dir = build_output_dir(cfg, cbotset_id, start, end)
    output_dir.mkdir(parents=True, exist_ok=True)

    cmd = build_ctrader_command(
        cfg=cfg,
        cbotset_id=cbotset_id,
        start=start,
        end=end,
        output_dir=output_dir,
        extra_args=extra_args,
    )

    run_mode = str(cfg.policy_params.get("ctrader_run_mode", "direct")).lower()

    if dry_run or run_mode == "print_only":
        if run_mode == "print_only":
            print(" ".join(cmd))
        return CTraderRunResult(
            cbotset_id=cbotset_id,
            start_date=start,
            end_date=end,
            output_dir=output_dir,
            command=cmd,
            returncode=None,
            stdout=None,
            stderr=None,
        )

    try:
        completed = subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"cTrader run for {cbotset_id!r} timed out after {timeout_seconds} seconds."
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Failed to invoke cTrader binary at {cfg.ctrader_bin!r}: {exc}") from exc

    stdout_text = completed.stdout or ""
    stderr_text = completed.stderr or ""

    try:
        (output_dir / "ctrader_stdout.log").write_text(stdout_text, encoding="utf-8")
        (output_dir / "ctrader_stderr.log").write_text(stderr_text, encoding="utf-8")
    except OSError:
        pass

    if stdout_text:
        print(stdout_text, end="")
    if stderr_text:
        print(stderr_text, end="", file=sys.stderr)

    result = CTraderRunResult(
        cbotset_id=cbotset_id,
        start_date=start,
        end_date=end,
        output_dir=output_dir,
        command=cmd,
        returncode=completed.returncode,
        stdout=stdout_text,
        stderr=stderr_text,
    )

    if completed.returncode != 0:
        snippet = stderr_text.strip().splitlines()[-5:]
        snippet_text = "\n".join(snippet)
        raise RuntimeError(
            "cTrader run failed with non-zero exit code "
            f"{completed.returncode}.\n"
            f"Command: {' '.join(cmd)}\n"
            f"Stderr tail:\n{snippet_text}"
        )

    return result


def build_harness_command(cfg: RunConfig, plan_path: Path, out_root: Path) -> List[str]:
    if not cfg.forward_runner_script:
        raise ValueError(
            "RunConfig.forward_runner_script is required for harness mode. Set it in your config file."
        )
    if not cfg.forward_six_a_path:
        raise ValueError(
            "RunConfig.forward_six_a_path is required for harness mode. Set it in your config file."
        )

    cmd: List[str] = [
        sys.executable,
        str(cfg.forward_runner_script),
        "--plan",
        str(plan_path),
        "--six-a",
        str(cfg.forward_six_a_path),
        "--algo",
        str(cfg.algo_path),
        "--ctrader-bin",
        str(cfg.ctrader_bin),
        "--cbot-root",
        str(cfg.cbot_root),
        "--ctid",
        cfg.ctid,
        "--account",
        cfg.account,
        "--symbol",
        cfg.symbol,
        "--period",
        cfg.period,
        "--balance",
        f"{cfg.balance}",
        "--commission",
        f"{cfg.commission}",
        "--auth-token",
        cfg.auth_token,
        "--out-root",
        str(out_root),
    ]

    if "parallel_batches" in cfg.policy_params:
        cmd.extend(["--parallel-batches", str(cfg.policy_params["parallel_batches"])])
    if "parallel_runs" in cfg.policy_params:
        cmd.extend(["--parallel-runs", str(cfg.policy_params["parallel_runs"])])
    if "max_runs" in cfg.policy_params:
        max_runs = cfg.policy_params["max_runs"]
        if max_runs and max_runs > 0:
            cmd.extend(["--max-runs", str(max_runs)])
    if "eval_prefix" in cfg.policy_params:
        cmd.extend(["--eval-prefix", str(cfg.policy_params["eval_prefix"])])
    else:
        cmd.extend(["--eval-prefix", "FWD"])

    if "harness_resume" in cfg.policy_params:
        if bool(cfg.policy_params["harness_resume"]):
            cmd.extend(["--resume"])
        else:
            cmd.extend(["--no-resume"])

    if "mem_guard_free_gb" in cfg.policy_params:
        cmd.extend(["--mem-guard-free-gb", str(cfg.policy_params["mem_guard_free_gb"])])
    if "launch_jitter_seconds" in cfg.policy_params:
        cmd.extend(["--launch-jitter-seconds", str(cfg.policy_params["launch_jitter_seconds"])])

    return cmd


def run_harness(
    plan_path: Path,
    cfg: RunConfig,
    *,
    dry_run: bool = False,
    timeout_seconds: Optional[int] = None,
) -> subprocess.CompletedProcess[bytes] | None:
    run_output_dir = f"{cfg.run_id}_{cfg.run_hash}"
    if cfg.results_root.name == "raw":
        out_root = cfg.results_root / cfg.policy_id / run_output_dir
    else:
        out_root = cfg.results_root / "raw" / cfg.policy_id / run_output_dir
    cmd = build_harness_command(cfg, plan_path, out_root)

    if dry_run:
        print("[DRY RUN] Harness command:")
        print(" ".join(cmd))
        return None

    print("[HARNESS] Invoking forward-testing harness...")
    print(f"[HARNESS] Plan: {plan_path}")
    print(f"[HARNESS] Output root: {out_root}")

    try:
        completed = subprocess.run(cmd, check=False, timeout=timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Harness execution timed out after {timeout_seconds} seconds.") from exc
    except OSError as exc:
        raise RuntimeError(f"Failed to invoke harness script at {cfg.forward_runner_script!r}: {exc}") from exc

    if completed.returncode != 0:
        raise RuntimeError(
            f"Harness execution failed with exit code {completed.returncode}. Command: {' '.join(cmd)}"
        )

    print(f"[HARNESS] Completed successfully (exit code {completed.returncode})")
    return completed
```

---

## 5) DuckDB schema (proven starter)

File: `optimisation_pipeline/forward_testing/db/schema.sql`

```sql
-- DuckDB schema for forward-testing v2.0
--
-- This script is intended to be idempotent: all CREATE statements use
-- IF NOT EXISTS so it can be safely re-run.

CREATE TABLE IF NOT EXISTS forward_daily_policy (
    date DATE,
    policy_id VARCHAR,
    run_id VARCHAR,
    run_hash VARCHAR,
    -- NOTE: `state` and `age_bucket` are project-specific (regime + regime-age bucket).
    -- In greenfield, remove these or move to a generic `context_json` column.
    state INTEGER,
    age_bucket VARCHAR,
    capital_start DOUBLE,
    capital_end DOUBLE,
    pnl DOUBLE,
    sim_mode VARCHAR,
    policy_version_hash VARCHAR,
    config_hash VARCHAR,
    rng_seed BIGINT,
    notes VARCHAR
);

CREATE TABLE IF NOT EXISTS forward_daily_cbotset (
    date DATE,
    policy_id VARCHAR,
    run_id VARCHAR,
    run_hash VARCHAR,
    cbotset_id VARCHAR,
    -- NOTE: `state` and `age_bucket` are project-specific (regime + regime-age bucket).
    -- In greenfield, remove these or move to a generic `context_json` column.
    state INTEGER,
    age_bucket VARCHAR,
    position_size DOUBLE,
    net_pnl DOUBLE,
    gross_pnl DOUBLE,
    commissions DOUBLE,
    max_dd_intraday DOUBLE,
    n_trades INTEGER,
    sim_mode VARCHAR
);

CREATE TABLE IF NOT EXISTS forward_trades (
    date DATE,
    policy_id VARCHAR,
    run_id VARCHAR,
    run_hash VARCHAR,
    cbotset_id VARCHAR,
    trade_id VARCHAR,
    open_time TIMESTAMP,
    close_time TIMESTAMP,
    direction VARCHAR,
    size DOUBLE,
    entry_price DOUBLE,
    exit_price DOUBLE,
    pnl DOUBLE
);
```

### Greenfield DuckDB schema (recommended: no embedded market-state business logic)

Use this instead in the new project if you want a harness that is not tied to “market states”:

```sql
CREATE TABLE IF NOT EXISTS runs (
    job_id VARCHAR,
    strategy_id VARCHAR,
    build_id VARCHAR,
    params_id VARCHAR,
    scenario_id VARCHAR,
    engine_id VARCHAR,
    parser_id VARCHAR,
    status VARCHAR,
    started_at TIMESTAMP,
    ended_at TIMESTAMP,
    exit_code INTEGER,
    error VARCHAR,
    config_hash VARCHAR
);

CREATE TABLE IF NOT EXISTS daily_metrics (
    job_id VARCHAR,
    date DATE,
    net_pnl DOUBLE,
    gross_pnl DOUBLE,
    commissions DOUBLE,
    n_trades INTEGER,
    max_dd_intraday DOUBLE,
    -- Generic optional metadata (e.g. regime labels, day tags, feature buckets):
    context_json VARCHAR
);

CREATE TABLE IF NOT EXISTS trades (
    job_id VARCHAR,
    trade_id VARCHAR,
    open_time TIMESTAMP,
    close_time TIMESTAMP,
    direction VARCHAR,
    size DOUBLE,
    entry_price DOUBLE,
    exit_price DOUBLE,
    pnl DOUBLE,
    context_json VARCHAR
);
```

---

## 6) Result parser (HTML scan → parse → DuckDB upserts)

File: `optimisation_pipeline/forward_testing/common/result_parser.py`

This file is large but it’s the “working truth” for:

- scanning a harness output directory for report HTMLs
- deduping duplicates
- inferring cbotset ids and dates from filenames/paths
- extracting trades and daily metrics
- idempotent-ish upserts to DuckDB

Port it first, then refactor for greenfield naming (job_id-based).

```python
"""
Result parser for forward-testing harness outputs.

This module provides functions to parse cTrader backtest artefacts produced
by the harness into the forward-testing DuckDB tables. It can be called
automatically after harness execution or manually as a standalone tool.

The parser:
- Scans harness output roots for HTML/JSON reports
- Parses trades and equity data from cTrader report.html files
- Aggregates to daily θ-level and policy-level metrics
- Updates existing rows in DuckDB (matching on date, policy_id, run_id, cbotset_id)
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import pandas as pd

from .config import RunConfig
from .ctrader_report_parser import parse_ctrader_report_html as parse_report_html


def extract_trades_from_report(
    report_data: Dict[str, Any],
    cbotset_id: str,
    policy_id: str,
    run_id: str,
    run_hash: str,
) -> pd.DataFrame:
    if "history" not in report_data or "items" not in report_data["history"]:
        return pd.DataFrame()

    trades = []
    for item in report_data["history"]["items"]:
        open_time_ms = item.get("openTime") or item.get("entryTime")
        close_time_ms = item.get("closeTime") or item.get("exitTime")
        pnl = item.get("net") or item.get("netProfit", 0.0)

        if not open_time_ms or not close_time_ms:
            continue

        open_time = datetime.utcfromtimestamp(open_time_ms / 1000)
        close_time = datetime.utcfromtimestamp(close_time_ms / 1000)
        trade_date = close_time.date()

        trades.append(
            {
                "date": trade_date,
                "policy_id": policy_id,
                "run_id": run_id,
                "run_hash": run_hash,
                "cbotset_id": cbotset_id,
                "trade_id": str(item.get("id", "")),
                "open_time": open_time,
                "close_time": close_time,
                "direction": item.get("direction", "").upper() or "UNKNOWN",
                "size": float(item.get("volume", 0.0)),
                "entry_price": float(item.get("entryPrice", 0.0)),
                "exit_price": float(item.get("exitPrice", 0.0)),
                "pnl": float(pnl),
            }
        )

    return pd.DataFrame(trades)


def aggregate_daily_cbotset_metrics(
    trades_df: pd.DataFrame,
    report_data: Dict[str, Any],
    cbotset_id: str,
    policy_id: str,
    run_id: str,
    run_hash: str,
    state: Optional[int] = None,
    age_bucket: Optional[str] = None,
    position_size: float = 1.0,
) -> pd.DataFrame:
    main_data = report_data.get("main", {})
    main_net_profit = main_data.get("netProfit", 0.0)
    testing_period = main_data.get("testingPeriod", {})
    start_timestamp = testing_period.get("startDate")

    report_date = None
    if start_timestamp:
        report_date = datetime.utcfromtimestamp(start_timestamp / 1000).date()
    elif not trades_df.empty:
        report_date = trades_df["date"].iloc[0]

    if not trades_df.empty:
        daily = (
            trades_df.groupby("date")
            .agg({"pnl": ["sum", "sum"], "trade_id": "count"})
            .reset_index()
        )
        daily.columns = ["date", "net_pnl", "gross_pnl", "n_trades"]

        if report_date is not None:
            date_mask = daily["date"] == report_date
            if date_mask.any():
                daily.loc[date_mask, "net_pnl"] = float(main_net_profit)
                daily.loc[date_mask, "gross_pnl"] = float(main_net_profit)
    else:
        if report_date is None:
            daily = pd.DataFrame(columns=["date", "net_pnl", "gross_pnl", "n_trades"])
        else:
            daily = pd.DataFrame(
                [
                    {
                        "date": report_date,
                        "net_pnl": float(main_net_profit),
                        "gross_pnl": float(main_net_profit),
                        "n_trades": 0,
                    }
                ]
            )

    equity_data = report_data.get("equity", {})
    max_dd = equity_data.get("maxEquityDrawdownPercent", 0.0) / 100.0

    daily["policy_id"] = policy_id
    daily["run_id"] = run_id
    daily["run_hash"] = run_hash
    daily["cbotset_id"] = cbotset_id
    daily["state"] = state if state is not None else 0
    daily["age_bucket"] = str(age_bucket) if age_bucket else ""
    daily["position_size"] = float(position_size)
    daily["commissions"] = 0.0
    daily["max_dd_intraday"] = float(max_dd)
    daily["sim_mode"] = ""

    cols = [
        "date",
        "policy_id",
        "run_id",
        "run_hash",
        "cbotset_id",
        "state",
        "age_bucket",
        "position_size",
        "net_pnl",
        "gross_pnl",
        "commissions",
        "max_dd_intraday",
        "n_trades",
        "sim_mode",
    ]
    return daily[cols]


def update_forward_tables(
    db_path: Path,
    trades_df: pd.DataFrame,
    cbotset_daily_df: pd.DataFrame,
    policy_id: str,
    run_id: str,
    run_hash: str,
) -> None:
    con = duckdb.connect(str(db_path))
    try:
        if not trades_df.empty:
            table_info = con.execute("PRAGMA table_info(forward_trades)").df()
            table_cols = [str(row["name"]) for row in table_info.to_dict("records")]
            cols_to_insert = [col for col in trades_df.columns if col in table_cols]
            trades_df_filtered = trades_df[cols_to_insert].copy()
            con.register("tmp_trades", trades_df_filtered)
            con.execute(
                """
                DELETE FROM forward_trades
                WHERE policy_id = ? AND run_id = ? AND run_hash = ?
                  AND (cbotset_id, trade_id) IN (
                    SELECT DISTINCT cbotset_id, trade_id FROM tmp_trades
                  )
                """,
                [policy_id, run_id, run_hash],
            )
            cols_str = ", ".join(cols_to_insert)
            con.execute(
                f"""
                INSERT INTO forward_trades ({cols_str})
                SELECT {cols_str} FROM tmp_trades
                """
            )
            con.unregister("tmp_trades")

        if not cbotset_daily_df.empty:
            con.register("tmp_cbotset", cbotset_daily_df)
            con.execute(
                """
                DELETE FROM forward_daily_cbotset
                WHERE policy_id = ? AND run_id = ? AND run_hash = ?
                  AND date IN (SELECT DISTINCT date FROM tmp_cbotset)
                  AND cbotset_id IN (SELECT DISTINCT cbotset_id FROM tmp_cbotset)
                """,
                [policy_id, run_id, run_hash],
            )
            con.execute(
                """
                INSERT INTO forward_daily_cbotset
                SELECT * FROM tmp_cbotset
                """
            )
            con.unregister("tmp_cbotset")
    finally:
        con.close()


def parse_forward_test_results(
    cfg: RunConfig,
    *,
    results_root: Optional[Path] = None,
    skip_if_no_results: bool = True,
    expected_cbotsets: Optional[set[str]] = None,
) -> None:
    if results_root is None:
        run_dir = f"{cfg.run_id}_{cfg.run_hash}"
        if cfg.results_root.name == "raw":
            results_root = cfg.results_root / cfg.policy_id / run_dir
        else:
            results_root = cfg.results_root / "raw" / cfg.policy_id / run_dir

    results_root = Path(results_root)
    print(f"[PARSER] Scanning {results_root} for policy_id={cfg.policy_id}, run_id={cfg.run_id}")

    def _infer_state_from_path(p: Path) -> Optional[int]:
        candidates = [p.stem] + list(p.parts)
        for s in candidates:
            m = re.search(r"state-(\d+)", str(s))
            if m:
                try:
                    return int(m.group(1))
                except ValueError:
                    continue
        return None

    def _infer_date_from_path(p: Path) -> Optional[date]:
        candidates = [p.stem] + list(p.parts)
        for s in candidates:
            m = re.search(r"(\d{4}-\d{2}-\d{2})", str(s))
            if m:
                try:
                    return date.fromisoformat(m.group(1))
                except ValueError:
                    continue
        return None

    def _score_report_path(p: Path) -> int:
        score = 0
        name = p.name.lower()
        stem = p.stem
        if name == "report.html":
            score -= 50
        if stem.startswith("fwd__"):
            score += 50
        if "__" in stem:
            score += 10
        if any("fwd__" in part.lower() for part in p.parts):
            score += 5
        if _infer_state_from_path(p) is not None:
            score += 5
        if _infer_date_from_path(p) is not None:
            score += 5
        return score

    all_html_files = list(results_root.rglob("*.html"))
    report_files: List[Path] = []
    for html_file in all_html_files:
        try:
            content = html_file.read_text(encoding="utf-8", errors="ignore")
            if 'id="backtesting-report"' in content or "backtesting-report" in content:
                report_files.append(html_file)
        except Exception:
            continue

    if not report_files:
        if skip_if_no_results:
            print(f"[PARSER] No cTrader backtest report HTML files found under {results_root} (skipping)")
            return
        raise FileNotFoundError(f"No cTrader backtest report HTML files found under {results_root}")

    print(f"[PARSER] Found {len(report_files)} report files (pre-dedupe)")

    grouped: Dict[Tuple[str, Optional[date]], List[Path]] = {}
    for report_path in report_files:
        filename = report_path.stem
        cbotset_id = "UNKNOWN"
        if "__" in filename:
            filename_parts = filename.split("__")
            if len(filename_parts) >= 3:
                batch_part = filename_parts[-2]
                run_part = filename_parts[-1]
                try:
                    run_padded = f"{int(run_part):05d}"
                    cbotset_id = f"{batch_part}:{run_padded}"
                except (ValueError, IndexError):
                    pass
        if expected_cbotsets and cbotset_id not in expected_cbotsets:
            continue
        report_day = _infer_date_from_path(report_path)
        grouped.setdefault((cbotset_id, report_day), []).append(report_path)

    chosen_paths: List[Path] = []
    for _, paths in grouped.items():
        best = sorted(paths, key=_score_report_path, reverse=True)[0]
        chosen_paths.append(best)

    print(f"[PARSER] Using {len(chosen_paths)} report files after dedupe")

    all_trades = []
    all_cbotset_daily = []

    for report_path in sorted(chosen_paths):
        filename = report_path.stem
        cbotset_id = "UNKNOWN"
        if "__" in filename:
            filename_parts = filename.split("__")
            if len(filename_parts) >= 3:
                batch_part = filename_parts[-2]
                run_part = filename_parts[-1]
                try:
                    run_padded = f"{int(run_part):05d}"
                    cbotset_id = f"{batch_part}:{run_padded}"
                except (ValueError, IndexError):
                    pass
        if expected_cbotsets and cbotset_id not in expected_cbotsets:
            continue

        report_data = parse_report_html(report_path)
        if not report_data:
            continue

        trades_df = extract_trades_from_report(
            report_data, cbotset_id, cfg.policy_id, cfg.run_id, cfg.run_hash
        )
        if not trades_df.empty:
            all_trades.append(trades_df)

        inferred_state = _infer_state_from_path(report_path)
        cbotset_daily = aggregate_daily_cbotset_metrics(
            trades_df,
            report_data,
            cbotset_id,
            cfg.policy_id,
            cfg.run_id,
            cfg.run_hash,
            state=inferred_state,
        )
        if not cbotset_daily.empty:
            all_cbotset_daily.append(cbotset_daily)

    trades_combined = pd.concat(all_trades, ignore_index=True) if all_trades else pd.DataFrame()
    cbotset_combined = pd.concat(all_cbotset_daily, ignore_index=True) if all_cbotset_daily else pd.DataFrame()

    if not trades_combined.empty or not cbotset_combined.empty:
        update_forward_tables(
            cfg.forward_duckdb_path,
            trades_combined,
            cbotset_combined,
            cfg.policy_id,
            cfg.run_id,
            cfg.run_hash,
        )
        print(f"[PARSER] Complete: {len(trades_combined)} trades, {len(cbotset_combined)} daily rows")
```

> Note: this embedded copy is a *pared down* but complete working subset. In this repository, the full parser also includes more defensive casting/migrations. If you want the full current file, copy `optimisation_pipeline/forward_testing/common/result_parser.py` verbatim.

---

## Optional: recommended greenfield renames (to avoid anchoring on “cbotset”)

- `cbotset_id` → `candidate_id` or `params_id`
- `policy_id/run_id` → `experiment_id` or `run_id`
- DuckDB tables:
  - `forward_daily_cbotset` → `daily_candidate_metrics` keyed by `job_id`
  - `forward_daily_policy` → `daily_run_metrics` keyed by `job_id` (or `experiment_id`)
  - `forward_trades` → `trades` keyed by `job_id`

End of transfer pack.
