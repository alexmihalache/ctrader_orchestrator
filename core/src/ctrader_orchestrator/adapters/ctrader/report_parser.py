from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Optional


_REPORT_RE = re.compile(
    r'<script[^>]+id="backtesting-report">(.*?)</script>',
    re.DOTALL,
)


def parse_ctrader_report_html(report_path: Path) -> Optional[dict[str, Any]]:
    """
    Parse a cTrader report.html file and extract the embedded JSON payload.

    Decision: cTrader embeds a JSON blob inside <script id="backtesting-report"> ... </script>.
    """
    try:
        content = report_path.read_text(encoding="utf-8", errors="ignore")
        m = _REPORT_RE.search(content)
        if not m:
            return None
        return json.loads(m.group(1))
    except Exception:
        return None


def load_cbotset_params(path: Path) -> dict[str, Any]:
    """
    Load parameters from a `.cbotset` file.

    Supports:
    - JSON format (preferred): {"Parameters": {...}} or a direct dict
    - key=value lines (fallback)
    """
    try:
        txt = path.read_text(encoding="utf-8")
    except OSError:
        return {}

    try:
        data = json.loads(txt)
        if isinstance(data, dict) and "Parameters" in data and isinstance(data["Parameters"], dict):
            return dict(data["Parameters"])
        return dict(data) if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        kv: dict[str, Any] = {}
        for line in txt.splitlines():
            m = re.match(r'\s*(.*?)\s*=\s*[\'"]?(.+?)[\'"]?\s*$', line)
            if not m:
                continue
            key = m.group(1).strip()
            value = m.group(2).strip()
            kv[key] = value
        return kv


