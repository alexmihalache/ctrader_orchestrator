from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    """
    Convenience entrypoint for running from a fresh repo checkout without installing the package.

    Decision: keep a no-install shim for local runs.
    Note: the package source lives under `core/src/`.
    """
    repo_root = Path(__file__).resolve().parent
    sys.path.insert(0, str(repo_root / "core" / "src"))
    from ctrader_orchestrator.cli import main as cli_main  # noqa: PLC0415

    cli_main()


if __name__ == "__main__":
    main()


