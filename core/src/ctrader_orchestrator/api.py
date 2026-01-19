from __future__ import annotations

"""
Programmatic interface for the orchestrator.

This module is intentionally small for now: it exposes a stable way for research/notebooks
to invoke the orchestrator without subprocesses or sys.path hacks.

Design:
- Research can call `run_cli([...])` to trigger the same behavior as the CLI, but in-process.
- IDs are re-exported for convenience.
"""

import io
import sys
from pathlib import Path
from typing import Optional

from .core.ids import build_id as compute_build_id
from .core.ids import job_id as compute_job_id
from .core.ids import params_id as compute_params_id
from .core.ids import scenario_id as compute_scenario_id


def run_cli(
    args: list[str],
    *,
    repo_root: Optional[Path] = None,
    artifacts_root: Optional[Path] = None,
    db_path: Optional[Path] = None,
    env_file: Optional[Path] = None,
    env_override: bool = False,
) -> str:
    """
    Run the orchestrator CLI entrypoint in-process and return captured stdout.

    This is primarily for research automation and notebooks:
    - avoids brittle stdout parsing from subprocesses (still returns stdout for callers who need it)
    - avoids requiring `run_cli.py` shims or repo-local sys.path hacks (assuming package is importable)

    Notes:
    - Exceptions are not swallowed; callers should catch and handle them as needed.
    - `args` should be the subcommand and its flags, e.g. ["run-job", "--strategy-id", ...].
    """
    from .cli import main as cli_main  # local import to keep import-time surface small

    argv: list[str] = []
    if env_file is not None:
        argv += ["--env-file", str(env_file)]
    if env_override:
        argv += ["--env-override"]
    if repo_root is not None:
        argv += ["--repo-root", str(repo_root)]
    if artifacts_root is not None:
        argv += ["--artifacts-root", str(artifacts_root)]
    if db_path is not None:
        argv += ["--db-path", str(db_path)]
    argv += list(args)

    buf = io.StringIO()
    _stdout = sys.stdout
    try:
        sys.stdout = buf
        cli_main(argv)
    finally:
        sys.stdout = _stdout
    return buf.getvalue().strip()

