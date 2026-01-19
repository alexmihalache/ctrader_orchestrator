from __future__ import annotations

"""
Plugin registry.

Decision: keep discovery explicit (import known built-in plugins here) to avoid magic imports.
"""

# Built-in plugins (import for side-effect registration).
from . import tickcapture as _tickcapture  # noqa: F401
from . import sma_crossover as _sma_crossover  # noqa: F401


