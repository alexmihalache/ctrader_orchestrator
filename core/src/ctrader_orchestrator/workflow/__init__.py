"""
Manifest-driven sequential workflows.

The workflow runner is designed to reproduce the "run remaining jobs" research pattern:
- deterministic job_id from build_id/params_id/scenario_id
- cleanup partial job directories
- run, parse/ingest, and emit per-job report metrics
- resume safely
"""

from __future__ import annotations

__all__ = ["manifest", "resume", "runner"]

