from __future__ import annotations

import atexit
import base64
import datetime as dt
import decimal
import hashlib
import json
import os
import shutil
import signal
import threading
import tempfile
import time
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import duckdb


APP_ROOT = Path(__file__).resolve().parent  # research/duckdb_ui
STATIC_DIR = APP_ROOT / "duckdb_ui" / "static"


def _repo_root() -> Path:
    # .../repo/research/duckdb_ui/server.py -> repo
    return APP_ROOT.parent.parent


def _default_allowed_roots() -> list[Path]:
    repo = _repo_root()
    return [
        (repo / "research").resolve(),
        (repo / "research" / "workspaces").resolve(),
    ]


def _allowed_roots_from_env() -> list[Path]:
    raw = os.environ.get("DUCKDB_UI_ROOTS", "").strip()
    if not raw:
        return _default_allowed_roots()
    roots: list[Path] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        roots.append(Path(part).expanduser().resolve())
    return roots or _default_allowed_roots()


def _is_within_roots(p: Path, roots: list[Path]) -> bool:
    for r in roots:
        try:
            if p == r or p.is_relative_to(r):
                return True
        except Exception:
            # Defensive: Path.is_relative_to should not throw for absolute paths,
            # but keep this tool robust to unexpected input.
            continue
    return False


def _is_within_dir(p: Path, base: Path) -> bool:
    base = base.resolve()
    p = p.resolve()
    try:
        return p == base or p.is_relative_to(base)
    except Exception:
        return False


def _safe_resolve_path(raw_path: str, roots: list[Path]) -> Path:
    if not raw_path:
        raise ValueError("path is required")
    p = Path(raw_path).expanduser().resolve()
    if not _is_within_roots(p, roots):
        raise PermissionError("path is outside allowed roots")
    return p


def _json_error(code: int, message: str, *, details: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": False, "error": message}
    if details:
        payload["details"] = details
    payload["status"] = code
    return payload


def _json_default(obj: Any) -> Any:
    # DuckDB commonly returns Python datetime/date/time/Decimal for TIMESTAMP/DATE/TIME/DECIMAL,
    # which are not JSON-serializable by default.
    if isinstance(obj, (dt.datetime, dt.date, dt.time)):
        return obj.isoformat()
    if isinstance(obj, decimal.Decimal):
        # Preserve precision by default.
        return str(obj)
    if isinstance(obj, (bytes, bytearray, memoryview)):
        b = bytes(obj)
        try:
            return b.decode("utf-8")
        except Exception:
            return base64.b64encode(b).decode("ascii")
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

def _markdown_to_html(md_text: str) -> tuple[str, list[dict[str, Any]]]:
    """
    Render markdown to HTML with HTML disabled (safe).
    Returns (html, toc) where toc is a list of heading items.
    """
    try:
        from markdown_it import MarkdownIt  # type: ignore
        from mdit_py_plugins.tasklists import tasklists_plugin  # type: ignore
        from mdit_py_plugins.footnote import footnote_plugin  # type: ignore
    except Exception as ex:  # noqa: BLE001
        raise RuntimeError(
            "markdown rendering dependencies are missing. Install: pip install -r research/duckdb_ui/requirements.txt"
        ) from ex

    md = (
        MarkdownIt("commonmark", {"html": False, "linkify": True, "typographer": True})
        .enable(["table", "strikethrough"])
        .use(tasklists_plugin)
        .use(footnote_plugin)
    )
    tokens = md.parse(md_text)
    toc: list[dict[str, Any]] = []
    # Extract headings from tokens.
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.type == "heading_open":
            level = 0
            try:
                level = int((t.tag or "h1").lstrip("h"))
            except Exception:
                level = 0
            # next inline contains the text
            text = ""
            if i + 1 < len(tokens) and tokens[i + 1].type == "inline":
                text = tokens[i + 1].content or ""
            # slug
            slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in text).strip("-")
            while "--" in slug:
                slug = slug.replace("--", "-")
            toc.append({"level": level, "text": text, "id": slug})
        i += 1

    html = md.render(md_text)
    return html, toc

def _discover_md_tree(
    *,
    root_dir: Path,
    max_depth: int = 8,
    max_nodes: int = 4000,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Build a directory tree containing only directories and *.md files.
    Returns (tree, stats). Tree includes only non-hidden paths.
    Hard caps prevent huge roots from freezing the UI.
    """
    max_depth = max(0, min(max_depth, 32))
    max_nodes = max(100, min(max_nodes, 20000))

    nodes = 0
    truncated = False

    def _dir_children(p: Path) -> list[Path]:
        try:
            children = list(p.iterdir())
        except Exception:
            return []
        out: list[Path] = []
        for c in children:
            if c.name.startswith("."):
                continue
            out.append(c)
        out.sort(key=lambda x: (not x.is_dir(), x.name.lower()))
        return out

    def rec(p: Path, depth: int) -> dict[str, Any] | None:
        nonlocal nodes, truncated
        if nodes >= max_nodes:
            truncated = True
            return None
        if not p.exists():
            return None
        if p.is_file():
            if p.suffix.lower() != ".md":
                return None
            nodes += 1
            return {"type": "file", "name": p.name, "path": str(p)}
        if not p.is_dir():
            return None
        if depth > max_depth:
            return None

        children_nodes: list[dict[str, Any]] = []
        for c in _dir_children(p):
            if nodes >= max_nodes:
                truncated = True
                break
            if c.is_dir():
                child_node = rec(c, depth + 1)
                if child_node:
                    children_nodes.append(child_node)
            elif c.is_file() and c.suffix.lower() == ".md":
                nodes += 1
                children_nodes.append({"type": "file", "name": c.name, "path": str(c)})

        # Prune empty directories unless it's the root.
        if not children_nodes and depth != 0:
            return None

        nodes += 1
        return {"type": "dir", "name": p.name or str(p), "path": str(p), "children": children_nodes}

    tree = rec(root_dir, 0) or {"type": "dir", "name": root_dir.name, "path": str(root_dir), "children": []}
    stats = {"nodes": nodes, "truncated": truncated, "max_depth": max_depth, "max_nodes": max_nodes}
    return tree, stats


def _canonical_json(value: Any) -> str:
    """
    Minimal copy of `core/src/ctrader_orchestrator/core/ids.py::canonical_json`.
    We keep it here to avoid coupling the web UI server to the core package import path.
    """

    def _normalize(v: Any) -> Any:
        if isinstance(v, dict):
            return {str(k): _normalize(v[k]) for k in sorted(v.keys(), key=lambda x: str(x))}
        if isinstance(v, (list, tuple)):
            return [_normalize(x) for x in v]
        return v

    normalized = _normalize(value)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _stable_hash(value: Any, *, n: int) -> str:
    digest = hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()
    return digest[:n]


def _compute_job_id(build_id: str, params_id: str, scenario_id: str) -> str:
    return _stable_hash({"build_id": build_id, "params_id": params_id, "scenario_id": scenario_id}, n=16)


def _read_jsonl_slice(*, path: Path, offset: int, limit: int) -> tuple[int, list[dict[str, Any]]]:
    """
    Stream jsonl and return (total_lines, slice_records).
    """
    total = 0
    out: list[dict[str, Any]] = []
    if not path.is_file():
        raise FileNotFoundError("manifest not found")
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            total += 1
            if total <= offset:
                continue
            if len(out) >= limit:
                continue
            obj = json.loads(line)
            if isinstance(obj, dict):
                out.append(obj)
    return total, out


def _read_json_file_if_exists(path: Path) -> dict[str, Any] | None:
    try:
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _extract_cbotset_path(*, artifacts_root: Path, job_id: str, raw_dir: Path) -> dict[str, Any]:
    """
    Return best-effort cbotset paths for a job:
    - `used`: from raw/meta.json cmd (path actually passed to cTrader)
    - `canonical`: from artifacts/materialized_cbotsets/<strategy_id>/<build_id>/<params_id>.cbotset when registry metadata exists
    """
    used: str | None = None
    canonical: str | None = None

    meta = _read_json_file_if_exists(raw_dir / "meta.json")
    if meta and isinstance(meta.get("cmd"), list):
        for part in meta["cmd"]:
            try:
                s = str(part)
            except Exception:
                continue
            if s.endswith(".cbotset"):
                used = s
                break

    reg = _read_json_file_if_exists(artifacts_root / "registry" / "jobs" / f"{job_id}.json")
    if reg and isinstance(reg, dict):
        strategy_id = str(reg.get("strategy_id") or "").strip()
        build_id = str(reg.get("build_id") or "").strip()
        params_id = str(reg.get("params_id") or "").strip()
        if strategy_id and build_id and params_id:
            p = (artifacts_root / "materialized_cbotsets" / strategy_id / build_id / f"{params_id}.cbotset").resolve()
            canonical = str(p)

    return {"used": used, "canonical": canonical}


def _tail_lines(path: Path, *, n: int) -> list[str]:
    try:
        if not path.is_file():
            return []
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return lines[-max(0, int(n)) :]
    except Exception:
        return []


def _file_mtime(path: Path) -> float | None:
    try:
        if not path.exists():
            return None
        return float(path.stat().st_mtime)
    except Exception:
        return None


def _job_health_details(raw_dir: Path, *, now_ts: float, stalled_after_s: float) -> dict[str, Any]:
    """
    Best-effort health signals for a job directory based on filesystem markers and log mtimes.
    """
    start_ts = _file_mtime(raw_dir / ".RUN.START")
    ok_ts = _file_mtime(raw_dir / ".RUN.OK")
    report_ts = _file_mtime(raw_dir / "report.json")
    stdout_ts = _file_mtime(raw_dir / "stdout.log")
    stderr_ts = _file_mtime(raw_dir / "stderr.log")
    last_activity = max([t for t in [stdout_ts, stderr_ts, report_ts, ok_ts, start_ts] if t is not None], default=None)

    age_s = (now_ts - start_ts) if start_ts is not None else None
    idle_s = (now_ts - last_activity) if last_activity is not None else None
    stalled = bool(idle_s is not None and idle_s >= float(stalled_after_s))

    return {
        "has_start": start_ts is not None,
        "has_ok": ok_ts is not None,
        "has_report_json": report_ts is not None,
        "stdout_mtime": stdout_ts,
        "stderr_mtime": stderr_ts,
        "last_activity_mtime": last_activity,
        "age_seconds": age_s,
        "idle_seconds": idle_s,
        "stalled": stalled,
    }


def _job_status_from_raw(raw_dir: Path) -> str:
    # Mirrors `core/src/ctrader_orchestrator/workflow/resume.py` decision order.
    if (raw_dir / ".RUN.OK").is_file() or (raw_dir / "report.json").is_file():
        return "ok"
    if (raw_dir / ".RUN.START").is_file():
        return "running"
    if raw_dir.exists():
        return "error_or_incomplete"
    return "missing"


def _extract_report_headline(report_json: dict[str, Any] | None) -> dict[str, Any]:
    if not report_json or not isinstance(report_json, dict):
        return {}
    main = report_json.get("main") if isinstance(report_json.get("main"), dict) else {}
    out: dict[str, Any] = {}
    for k in ("roi", "netProfit", "startingCapital", "endingEquity", "endingBalance", "symbol", "period", "cBotName"):
        if k in main:
            out[k] = main.get(k)
    tp = main.get("testingPeriod") if isinstance(main.get("testingPeriod"), dict) else None
    if tp:
        out["testingPeriod"] = {
            "startDate": tp.get("startDate"),
            "endDate": tp.get("endDate"),
            "formatted": tp.get("formatted"),
            "duration": tp.get("duration"),
        }
    return out


def _extract_report_summary(report_json: dict[str, Any] | None) -> dict[str, Any]:
    """
    Extract a small, UI-friendly metrics summary from `report.json`.
    This is intentionally schema-tolerant; missing keys just don't appear.
    """
    if not report_json or not isinstance(report_json, dict):
        return {}
    out: dict[str, Any] = {}
    main = report_json.get("main") if isinstance(report_json.get("main"), dict) else {}
    equity = report_json.get("equity") if isinstance(report_json.get("equity"), dict) else {}
    ts = report_json.get("tradeStatistics") if isinstance(report_json.get("tradeStatistics"), dict) else {}

    for k in ("roi", "netProfit", "startingCapital", "endingEquity", "endingBalance", "symbol", "period", "cBotName"):
        if k in main:
            out[k] = main.get(k)
    tp = main.get("testingPeriod") if isinstance(main.get("testingPeriod"), dict) else None
    if tp:
        out["testingPeriod"] = {
            "startDate": tp.get("startDate"),
            "endDate": tp.get("endDate"),
            "formatted": tp.get("formatted"),
            "duration": tp.get("duration"),
        }

    for k in (
        "maxBalanceDrawdownPercent",
        "maxEquityDrawdownPercent",
        "maxBalanceDrawdownAbsolute",
        "maxEquityDrawdownAbsolute",
    ):
        if k in equity:
            out[k] = equity.get(k)

    # tradeStatistics values are nested as { all, long, short }.
    def _all(obj: Any) -> Any:
        if isinstance(obj, dict):
            return obj.get("all")
        return None

    out["profitFactor"] = _all(ts.get("profitFactor"))
    out["totalTrades"] = _all(ts.get("totalTrades"))
    out["winningTrades"] = _all(ts.get("winningTrades"))
    out["losingTrades"] = _all(ts.get("losingTrades"))
    return {k: v for k, v in out.items() if v is not None}


def _extract_equity_points(report_json: dict[str, Any] | None, *, max_points: int) -> list[dict[str, Any]] | None:
    if not report_json or not isinstance(report_json, dict):
        return None
    equity = report_json.get("equity") if isinstance(report_json.get("equity"), dict) else None
    if not equity:
        return None
    pts = equity.get("points")
    if not isinstance(pts, list) or not pts:
        return None

    # Keep only what we need for charting.
    cleaned: list[dict[str, Any]] = []
    for p in pts:
        if not isinstance(p, dict):
            continue
        cleaned.append({"t": p.get("timestamp"), "balance": p.get("balance"), "minEquity": p.get("minEquity"), "maxEquity": p.get("maxEquity")})

    if len(cleaned) <= max_points:
        return cleaned

    # Even downsample across the series.
    n = len(cleaned)
    target = max(2, int(max_points))
    step = (n - 1) / float(target - 1)
    idxs = [int(round(i * step)) for i in range(target)]
    out = [cleaned[i] for i in idxs if 0 <= i < n]
    # Ensure last point included.
    if out and out[-1] != cleaned[-1]:
        out[-1] = cleaned[-1]
    return out


def _discover_artifacts_roots(allowed_roots: list[Path]) -> list[Path]:
    """
    Heuristic: look under repo/research/workspaces/*/artifacts first (fast), then include any
    allowed root itself if it looks like an artifacts root.
    """
    repo = _repo_root()
    candidates: list[Path] = []
    workspaces = (repo / "research" / "workspaces")
    if workspaces.is_dir():
        try:
            for ws in sorted(workspaces.iterdir()):
                ar = (ws / "artifacts").resolve()
                if _is_within_roots(ar, allowed_roots) and (ar / "jobs").is_dir():
                    candidates.append(ar)
        except Exception:
            pass

    for r in allowed_roots:
        try:
            if (r / "jobs").is_dir() and (r / "registry").is_dir():
                candidates.append(r)
        except Exception:
            continue

    # De-dupe while preserving order.
    seen: set[str] = set()
    out: list[Path] = []
    for p in candidates:
        s = str(p)
        if s in seen:
            continue
        seen.add(s)
        out.append(p)
    return out


def _discover_manifests(*, root_dir: Path) -> list[dict[str, Any]]:
    """
    Find `jobs_*.jsonl` manifests under the given directory (bounded walk).
    """
    out: list[dict[str, Any]] = []
    if not root_dir.exists() or not root_dir.is_dir():
        return out

    # Bound recursion to keep UI snappy; the user can pick a narrower directory if needed.
    max_dirs = 5000
    seen_dirs = 0
    stack = [root_dir]
    while stack and seen_dirs < max_dirs:
        d = stack.pop()
        seen_dirs += 1
        try:
            for child in d.iterdir():
                name = child.name
                if name.startswith("."):
                    continue
                if child.is_dir():
                    # Skip obviously huge cache dirs.
                    if name in {"__pycache__", "node_modules", ".venv"}:
                        continue
                    stack.append(child)
                    continue
                if child.is_file() and name.startswith("jobs_") and name.endswith(".jsonl"):
                    try:
                        st = child.stat()
                        out.append(
                            {
                                "name": name,
                                "path": str(child.resolve()),
                                "size": int(st.st_size),
                                "mtime": float(st.st_mtime),
                            }
                        )
                    except Exception:
                        out.append({"name": name, "path": str(child.resolve())})
        except Exception:
            continue

    out.sort(key=lambda x: (-(x.get("mtime") or 0.0), x.get("name") or ""))
    return out


def _duckdb_connect_snapshot_if_locked(db_path: Path, *, open_snapshot_if_locked: bool) -> tuple[duckdb.DuckDBPyConnection | None, str | None, Path | None]:
    """
    Best-effort lock-aware open:
    - probe via connect(read_only=True) as a lock test
    - if locked and snapshot requested, copy to temp and open snapshot
    Returns (conn, error, opened_path).
    """
    try:
        conn = duckdb.connect(str(db_path), read_only=True)
        conn.execute("select 1").fetchone()
        return conn, None, db_path
    except Exception as ex:  # noqa: BLE001
        if not open_snapshot_if_locked:
            return None, str(ex), None

    try:
        snap_dir = Path(tempfile.gettempdir()) / "duckdb_ui_snapshots" / uuid.uuid4().hex
        snap_dir.mkdir(parents=True, exist_ok=True)
        opened = snap_dir / db_path.name
        shutil.copy2(db_path, opened)
        conn = duckdb.connect(str(opened), read_only=True)
        conn.execute("select 1").fetchone()
        return conn, None, opened
    except Exception as ex:  # noqa: BLE001
        return None, str(ex), None


@dataclass
class DbEntry:
    db_id: str
    path: Path
    label: str
    conn: duckdb.DuckDBPyConnection | None = None
    opened_path: Path | None = None
    read_only: bool = True
    snapshot_dir: Path | None = None
    last_error: str | None = None

    @property
    def connected(self) -> bool:
        return self.conn is not None


class DuckDbUiState:
    def __init__(self, *, allowed_roots: list[Path]) -> None:
        self.allowed_roots = allowed_roots
        self._lock = threading.RLock()
        self._dbs: dict[str, DbEntry] = {}
        self._db_order: list[str] = []

    def list_dbs(self) -> list[dict[str, Any]]:
        with self._lock:
            out: list[dict[str, Any]] = []
            for db_id in self._db_order:
                e = self._dbs[db_id]
                out.append(
                    {
                        "db_id": e.db_id,
                        "path": str(e.path),
                        "label": e.label,
                        "connected": e.connected,
                        "read_only": e.read_only,
                        "opened_path": str(e.opened_path) if e.opened_path else None,
                        "last_error": e.last_error,
                    }
                )
            return out

    def add_db(self, raw_path: str) -> DbEntry:
        p = _safe_resolve_path(raw_path, self.allowed_roots)
        if not p.exists() or not p.is_file():
            raise FileNotFoundError("file does not exist")
        if p.suffix.lower() not in {".duckdb", ".db"}:
            raise ValueError("not a .duckdb/.db file")

        with self._lock:
            for e in self._dbs.values():
                if e.path == p:
                    return e

            db_id = uuid.uuid4().hex
            label = p.name
            entry = DbEntry(db_id=db_id, path=p, label=label)
            self._dbs[db_id] = entry
            self._db_order.append(db_id)
            return entry

    def remove_db(self, db_id: str) -> None:
        with self._lock:
            e = self._dbs.get(db_id)
            if not e:
                return
        self.disconnect(db_id)
        with self._lock:
            self._dbs.pop(db_id, None)
            self._db_order = [x for x in self._db_order if x != db_id]

    def probe(self, db_id: str) -> dict[str, Any]:
        with self._lock:
            e = self._dbs.get(db_id)
            if not e:
                raise KeyError("unknown db_id")
            path = e.path

        try:
            conn = duckdb.connect(str(path), read_only=True)
            try:
                conn.execute("select 1").fetchone()
            finally:
                conn.close()
            return {"locked": False, "error": None}
        except Exception as ex:  # noqa: BLE001 (we want to show the user the raw failure)
            return {"locked": True, "error": str(ex)}

    def connect(self, db_id: str, *, read_only: bool, open_snapshot_if_locked: bool) -> DbEntry:
        with self._lock:
            e = self._dbs.get(db_id)
            if not e:
                raise KeyError("unknown db_id")

        # Always drop any existing connection first to prevent our own lock leakage.
        self.disconnect(db_id)

        path = e.path
        opened_path = path
        snapshot_dir: Path | None = None

        if open_snapshot_if_locked:
            probe = self.probe(db_id)
            if probe.get("locked"):
                snapshot_dir = Path(tempfile.gettempdir()) / "duckdb_ui_snapshots" / uuid.uuid4().hex
                snapshot_dir.mkdir(parents=True, exist_ok=True)
                opened_path = snapshot_dir / path.name
                shutil.copy2(path, opened_path)

        try:
            conn = duckdb.connect(str(opened_path), read_only=read_only)
        except Exception as ex:  # noqa: BLE001
            # Cleanup snapshot if connect failed.
            if snapshot_dir:
                shutil.rmtree(snapshot_dir, ignore_errors=True)
            with self._lock:
                e.last_error = str(ex)
            raise

        with self._lock:
            e.conn = conn
            e.opened_path = opened_path
            e.read_only = read_only
            e.snapshot_dir = snapshot_dir
            e.last_error = None
            return e

    def disconnect(self, db_id: str) -> None:
        with self._lock:
            e = self._dbs.get(db_id)
            if not e:
                return
            conn = e.conn
            snapshot_dir = e.snapshot_dir
            e.conn = None
            e.opened_path = None
            e.snapshot_dir = None

        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

        if snapshot_dir is not None:
            shutil.rmtree(snapshot_dir, ignore_errors=True)

    def shutdown(self) -> None:
        # Close everything. This releases locks held by this process.
        with self._lock:
            ids = list(self._dbs.keys())
        for db_id in ids:
            self.disconnect(db_id)

    def query(self, db_id: str, sql: str, *, max_rows: int) -> dict[str, Any]:
        sql = (sql or "").strip()
        if not sql:
            raise ValueError("sql is required")

        with self._lock:
            e = self._dbs.get(db_id)
            if not e:
                raise KeyError("unknown db_id")
            conn = e.conn

        if conn is None:
            raise RuntimeError("not connected")

        t0 = time.time()
        cur = conn.execute(sql)
        cols: list[str] = []
        rows: list[list[Any]] = []
        truncated = False

        if cur.description:
            cols = [d[0] for d in cur.description]
            fetched = cur.fetchmany(max_rows + 1)
            truncated = len(fetched) > max_rows
            rows = [list(r) for r in fetched[:max_rows]]

        elapsed_ms = int((time.time() - t0) * 1000)
        return {
            "columns": cols,
            "rows": rows,
            "truncated": truncated,
            "elapsed_ms": elapsed_ms,
        }

    def schema(self, db_id: str) -> dict[str, Any]:
        with self._lock:
            e = self._dbs.get(db_id)
            if not e:
                raise KeyError("unknown db_id")
            conn = e.conn
        if conn is None:
            raise RuntimeError("not connected")

        tables = conn.execute(
            """
            select table_schema, table_name, table_type
            from information_schema.tables
            where table_schema not in ('information_schema', 'pg_catalog')
            order by table_schema, table_name
            """
        ).fetchall()

        out: dict[str, Any] = {"schemas": {}}
        for schema, name, ttype in tables:
            s = out["schemas"].setdefault(schema, {"tables": []})
            s["tables"].append({"name": name, "type": ttype})
        return out

    def columns(self, db_id: str, table_schema: str, table_name: str) -> dict[str, Any]:
        with self._lock:
            e = self._dbs.get(db_id)
            if not e:
                raise KeyError("unknown db_id")
            conn = e.conn
        if conn is None:
            raise RuntimeError("not connected")

        cols = conn.execute(
            """
            select column_name, data_type, is_nullable
            from information_schema.columns
            where table_schema = ? and table_name = ?
            order by ordinal_position
            """,
            [table_schema, table_name],
        ).fetchall()
        return {"columns": [{"name": n, "type": t, "nullable": (nu == "YES")} for n, t, nu in cols]}


STATE = DuckDbUiState(allowed_roots=_allowed_roots_from_env())


def _install_shutdown_handlers() -> None:
    def _handler(_signum: int, _frame: Any) -> None:
        STATE.shutdown()
        raise SystemExit(0)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except Exception:
            pass

    atexit.register(STATE.shutdown)


class Handler(BaseHTTPRequestHandler):
    server_version = "DuckDB-UI/0.1"

    def _send_json(self, code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=_json_default).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        n = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(n) if n > 0 else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception as ex:  # noqa: BLE001
            raise ValueError(f"invalid json: {ex}") from ex

    def _send_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        # Basic content types (enough for this UI).
        ctype = "application/octet-stream"
        suf = path.suffix.lower()
        if suf == ".html":
            ctype = "text/html; charset=utf-8"
        elif suf == ".css":
            ctype = "text/css; charset=utf-8"
        elif suf == ".js":
            ctype = "text/javascript; charset=utf-8"
        elif suf == ".json":
            ctype = "application/json; charset=utf-8"
        elif suf in {".txt", ".log"}:
            ctype = "text/plain; charset=utf-8"
        elif suf == ".md":
            ctype = "text/markdown; charset=utf-8"
        elif suf == ".csv":
            ctype = "text/csv; charset=utf-8"
        elif suf == ".png":
            ctype = "image/png"
        elif suf in {".jpg", ".jpeg"}:
            ctype = "image/jpeg"
        elif suf == ".gif":
            ctype = "image/gif"
        elif suf == ".webp":
            ctype = "image/webp"
        elif suf == ".svg":
            ctype = "image/svg+xml"

        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_file_download(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        try:
            u = urlparse(self.path)
            if u.path == "/":
                return self._send_file(STATIC_DIR / "index.html")
            if u.path.startswith("/static/"):
                rel = u.path.removeprefix("/static/")
                resolved = (STATIC_DIR / rel).resolve()
                if not _is_within_dir(resolved, STATIC_DIR):
                    return self._send_json(403, _json_error(403, "forbidden"))
                return self._send_file(resolved)

            if u.path == "/api/config":
                return self._send_json(
                    200,
                    {
                        "ok": True,
                        "allowed_roots": [str(p) for p in STATE.allowed_roots],
                        "max_rows_default": 1000,
                        "jobs": {
                            "default_artifacts_roots": [str(p) for p in _discover_artifacts_roots(STATE.allowed_roots)],
                        },
                    },
                )

            if u.path == "/api/db/list":
                return self._send_json(200, {"ok": True, "dbs": STATE.list_dbs()})

            if u.path == "/api/fs/roots":
                return self._send_json(200, {"ok": True, "roots": [str(p) for p in STATE.allowed_roots]})

            if u.path == "/api/fs/list":
                qs = parse_qs(u.query)
                raw_path = (qs.get("path") or [""])[0]
                raw_exts = (qs.get("exts") or [""])[0]
                p = _safe_resolve_path(raw_path, STATE.allowed_roots)
                if not p.exists() or not p.is_dir():
                    return self._send_json(400, _json_error(400, "not a directory"))

                exts: set[str] = set()
                if raw_exts.strip():
                    for part in raw_exts.split(","):
                        part = part.strip().lower()
                        if not part:
                            continue
                        if not part.startswith("."):
                            part = "." + part
                        exts.add(part)
                else:
                    exts = {".duckdb", ".db"}

                entries: list[dict[str, Any]] = []
                for child in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                    if child.name.startswith("."):
                        continue
                    if child.is_dir():
                        entries.append({"name": child.name, "path": str(child), "type": "dir"})
                    elif child.is_file() and child.suffix.lower() in exts:
                        entries.append({"name": child.name, "path": str(child), "type": "file"})

                parent = p.parent
                parent_path = None
                if _is_within_roots(parent, STATE.allowed_roots):
                    parent_path = str(parent)

                return self._send_json(
                    200,
                    {
                        "ok": True,
                        "path": str(p),
                        "parent": parent_path,
                        "entries": entries,
                    },
                )

            if u.path == "/api/md/tree":
                qs = parse_qs(u.query)
                raw_root = (qs.get("root") or [""])[0]
                max_depth = int((qs.get("max_depth") or ["8"])[0] or "8")
                max_nodes = int((qs.get("max_nodes") or ["4000"])[0] or "4000")
                root_dir = _safe_resolve_path(raw_root, STATE.allowed_roots)
                if not root_dir.exists() or not root_dir.is_dir():
                    return self._send_json(400, _json_error(400, "not a directory"))
                tree, stats = _discover_md_tree(root_dir=root_dir, max_depth=max_depth, max_nodes=max_nodes)
                return self._send_json(200, {"ok": True, "root": str(root_dir), "tree": tree, "stats": stats})

            if u.path == "/api/jobs/file":
                qs = parse_qs(u.query)
                raw_path = (qs.get("path") or [""])[0]
                download = ((qs.get("download") or [""])[0] or "").strip() in {"1", "true", "yes"}
                p = _safe_resolve_path(raw_path, STATE.allowed_roots)
                if not p.exists() or not p.is_file():
                    return self._send_json(404, _json_error(404, "not found"))
                if download:
                    return self._send_file_download(p)
                # Reuse the existing content-type handling from _send_file; it is "good enough" for report.html/json/log.
                return self._send_file(p)

            if u.path == "/api/jobs/artifacts_roots":
                roots = _discover_artifacts_roots(STATE.allowed_roots)
                return self._send_json(200, {"ok": True, "artifacts_roots": [str(p) for p in roots]})

            if u.path == "/api/jobs/manifests":
                qs = parse_qs(u.query)
                raw_root = (qs.get("root") or [""])[0]
                root_dir = _safe_resolve_path(raw_root, STATE.allowed_roots)
                if not root_dir.exists() or not root_dir.is_dir():
                    return self._send_json(400, _json_error(400, "not a directory"))
                manifests = _discover_manifests(root_dir=root_dir)
                return self._send_json(200, {"ok": True, "manifests": manifests})

            if u.path == "/api/jobs/recent":
                qs = parse_qs(u.query)
                raw_ar = (qs.get("artifacts_root") or [""])[0]
                limit = int((qs.get("limit") or ["50"])[0] or "50")
                limit = max(1, min(limit, 500))

                ar = _safe_resolve_path(raw_ar, STATE.allowed_roots)
                jobs_dir = (ar / "jobs").resolve()
                if not jobs_dir.is_dir():
                    return self._send_json(400, _json_error(400, "artifacts_root has no jobs/"))

                candidates: list[Path] = []
                try:
                    for p in jobs_dir.iterdir():
                        if p.is_dir():
                            candidates.append(p)
                except Exception:
                    candidates = []
                candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                candidates = candidates[:limit]

                out: list[dict[str, Any]] = []
                for job_dir in candidates:
                    raw = job_dir / "raw"
                    report = _read_json_file_if_exists(raw / "report.json")
                    headline = _extract_report_headline(report)
                    try:
                        st = job_dir.stat()
                        mtime = float(st.st_mtime)
                    except Exception:
                        mtime = 0.0
                    out.append(
                        {
                            "job_id": job_dir.name,
                            "status": _job_status_from_raw(raw),
                            "mtime": mtime,
                            "headline": headline,
                        }
                    )
                return self._send_json(200, {"ok": True, "jobs": out})

            self.send_error(HTTPStatus.NOT_FOUND)
        except (ValueError, FileNotFoundError, KeyError, RuntimeError) as ex:
            self._send_json(400, _json_error(400, str(ex)))
        except PermissionError as ex:
            self._send_json(403, _json_error(403, "forbidden", details=str(ex)))
        except Exception as ex:  # noqa: BLE001
            self._send_json(500, _json_error(500, "server error", details=str(ex)))

    def do_POST(self) -> None:  # noqa: N802
        try:
            u = urlparse(self.path)
            if u.path == "/api/db/add":
                body = self._read_json_body()
                entry = STATE.add_db(str(body.get("path") or ""))
                return self._send_json(200, {"ok": True, "db": {"db_id": entry.db_id, "path": str(entry.path)}})

            if u.path == "/api/db/remove":
                body = self._read_json_body()
                db_id = str(body.get("db_id") or "")
                STATE.remove_db(db_id)
                return self._send_json(200, {"ok": True})

            if u.path == "/api/db/probe":
                body = self._read_json_body()
                db_id = str(body.get("db_id") or "")
                res = STATE.probe(db_id)
                return self._send_json(200, {"ok": True, **res})

            if u.path == "/api/db/connect":
                body = self._read_json_body()
                db_id = str(body.get("db_id") or "")
                mode = str(body.get("mode") or "read_only")
                open_snapshot = bool(body.get("open_snapshot_if_locked") or False)
                read_only = mode != "read_write"
                entry = STATE.connect(db_id, read_only=read_only, open_snapshot_if_locked=open_snapshot)
                return self._send_json(
                    200,
                    {
                        "ok": True,
                        "db": {
                            "db_id": entry.db_id,
                            "path": str(entry.path),
                            "opened_path": str(entry.opened_path) if entry.opened_path else None,
                            "read_only": entry.read_only,
                        },
                    },
                )

            if u.path == "/api/db/disconnect":
                body = self._read_json_body()
                db_id = str(body.get("db_id") or "")
                STATE.disconnect(db_id)
                return self._send_json(200, {"ok": True})

            if u.path == "/api/schema":
                body = self._read_json_body()
                db_id = str(body.get("db_id") or "")
                return self._send_json(200, {"ok": True, "schema": STATE.schema(db_id)})

            if u.path == "/api/columns":
                body = self._read_json_body()
                db_id = str(body.get("db_id") or "")
                table_schema = str(body.get("table_schema") or "")
                table_name = str(body.get("table_name") or "")
                return self._send_json(
                    200, {"ok": True, "columns": STATE.columns(db_id, table_schema, table_name)["columns"]}
                )

            if u.path == "/api/query":
                body = self._read_json_body()
                db_id = str(body.get("db_id") or "")
                sql = str(body.get("sql") or "")
                max_rows = int(body.get("max_rows") or 1000)
                max_rows = max(1, min(max_rows, 50_000))
                res = STATE.query(db_id, sql, max_rows=max_rows)
                return self._send_json(200, {"ok": True, **res})

            if u.path == "/api/jobs/manifest/list":
                body = self._read_json_body()
                manifest_path = _safe_resolve_path(str(body.get("manifest_path") or ""), STATE.allowed_roots)
                artifacts_root = _safe_resolve_path(str(body.get("artifacts_root") or ""), STATE.allowed_roots)
                offset = int(body.get("offset") or 0)
                limit = int(body.get("limit") or 200)
                limit = max(1, min(limit, 2000))

                total, records = _read_jsonl_slice(path=manifest_path, offset=offset, limit=limit)
                jobs_dir = (artifacts_root / "jobs").resolve()
                if not jobs_dir.is_dir():
                    return self._send_json(400, _json_error(400, "artifacts_root has no jobs/"))

                out: list[dict[str, Any]] = []
                for r in records:
                    build_id = str(r.get("build_id") or "").strip()
                    params_id = str(r.get("params_id") or "").strip()
                    scenario_id = str(r.get("scenario_id") or "").strip()
                    strategy_id = str(r.get("strategy_id") or "").strip()
                    label = str(r.get("label") or "")
                    tags = r.get("tags") if isinstance(r.get("tags"), list) else []

                    if not (build_id and params_id and scenario_id):
                        continue
                    jid = _compute_job_id(build_id, params_id, scenario_id)
                    raw = jobs_dir / jid / "raw"
                    status = _job_status_from_raw(raw)
                    has_report = (raw / "report.json").is_file()
                    out.append(
                        {
                            "job_id": jid,
                            "strategy_id": strategy_id,
                            "build_id": build_id,
                            "params_id": params_id,
                            "scenario_id": scenario_id,
                            "label": label,
                            "tags": tags,
                            "status": status,
                            "has_report": has_report,
                        }
                    )

                return self._send_json(200, {"ok": True, "total": total, "offset": offset, "limit": limit, "jobs": out})

            if u.path == "/api/jobs/manifest/summary":
                body = self._read_json_body()
                manifest_path = _safe_resolve_path(str(body.get("manifest_path") or ""), STATE.allowed_roots)
                artifacts_root = _safe_resolve_path(str(body.get("artifacts_root") or ""), STATE.allowed_roots)
                sample_durations = int(body.get("sample_durations") or 50)
                sample_durations = max(5, min(sample_durations, 200))

                jobs_dir = (artifacts_root / "jobs").resolve()
                if not jobs_dir.is_dir():
                    return self._send_json(400, _json_error(400, "artifacts_root has no jobs/"))

                total = 0
                ok = 0
                running = 0
                error = 0
                missing = 0
                recent_completed: list[tuple[float, str]] = []
                durations_s: list[float] = []

                if not manifest_path.is_file():
                    return self._send_json(400, _json_error(400, "manifest not found"))

                with manifest_path.open("r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        total += 1
                        try:
                            r = json.loads(line)
                        except Exception:
                            continue
                        if not isinstance(r, dict):
                            continue
                        build_id = str(r.get("build_id") or "").strip()
                        params_id = str(r.get("params_id") or "").strip()
                        scenario_id = str(r.get("scenario_id") or "").strip()
                        if not (build_id and params_id and scenario_id):
                            continue
                        jid = _compute_job_id(build_id, params_id, scenario_id)
                        raw = jobs_dir / jid / "raw"
                        st = _job_status_from_raw(raw)
                        if st == "ok":
                            ok += 1
                            # track recent completions by job dir mtime
                            try:
                                mtime = float((jobs_dir / jid).stat().st_mtime)
                                recent_completed.append((mtime, jid))
                            except Exception:
                                pass
                            # duration estimate from marker mtimes (best-effort)
                            if len(durations_s) < sample_durations:
                                try:
                                    start_m = (raw / ".RUN.START").stat().st_mtime
                                    end_m = (raw / ".RUN.OK").stat().st_mtime if (raw / ".RUN.OK").is_file() else (raw / "report.json").stat().st_mtime
                                    if end_m >= start_m:
                                        durations_s.append(float(end_m - start_m))
                                except Exception:
                                    pass
                        elif st == "running":
                            running += 1
                        elif st == "error_or_incomplete":
                            error += 1
                        elif st == "missing":
                            missing += 1

                recent_completed.sort(key=lambda x: x[0], reverse=True)
                recent_ids = [jid for _, jid in recent_completed[:5]]
                avg_s = (sum(durations_s) / len(durations_s)) if durations_s else None
                remaining = max(0, total - ok - running - error)
                eta_s = (avg_s * remaining) if (avg_s is not None) else None

                return self._send_json(
                    200,
                    {
                        "ok": True,
                        "manifest_path": str(manifest_path),
                        "total": total,
                        "counts": {"ok": ok, "running": running, "error": error, "missing": missing, "remaining": remaining},
                        "recent_completed": recent_ids,
                        "eta_seconds": eta_s,
                        "avg_duration_seconds": avg_s,
                    },
                )

            if u.path == "/api/jobs/manifest/overview":
                body = self._read_json_body()
                manifest_path = _safe_resolve_path(str(body.get("manifest_path") or ""), STATE.allowed_roots)
                artifacts_root = _safe_resolve_path(str(body.get("artifacts_root") or ""), STATE.allowed_roots)

                stalled_after_s = float(body.get("stalled_after_seconds") or 600.0)
                limit_running = int(body.get("limit_running") or 50)
                limit_remaining = int(body.get("limit_remaining") or 50)
                limit_errors = int(body.get("limit_errors") or 50)
                include_stderr_tail = bool(body.get("include_stderr_tail") or False)
                stderr_tail_lines = int(body.get("stderr_tail_lines") or 80)

                limit_running = max(1, min(limit_running, 500))
                limit_remaining = max(1, min(limit_remaining, 500))
                limit_errors = max(1, min(limit_errors, 500))
                stderr_tail_lines = max(1, min(stderr_tail_lines, 2000))
                stalled_after_s = max(10.0, min(stalled_after_s, 24 * 3600.0))

                jobs_dir = (artifacts_root / "jobs").resolve()
                if not jobs_dir.is_dir():
                    return self._send_json(400, _json_error(400, "artifacts_root has no jobs/"))
                if not manifest_path.is_file():
                    return self._send_json(400, _json_error(400, "manifest not found"))

                now_ts = time.time()

                total = 0
                ok = 0
                running = 0
                error = 0
                missing = 0

                running_items: list[dict[str, Any]] = []
                remaining_items: list[dict[str, Any]] = []
                error_items: list[dict[str, Any]] = []

                def _push_limited(arr: list[dict[str, Any]], item: dict[str, Any], limit: int) -> None:
                    if len(arr) < limit:
                        arr.append(item)

                with manifest_path.open("r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        total += 1
                        try:
                            r = json.loads(line)
                        except Exception:
                            continue
                        if not isinstance(r, dict):
                            continue
                        build_id = str(r.get("build_id") or "").strip()
                        params_id = str(r.get("params_id") or "").strip()
                        scenario_id = str(r.get("scenario_id") or "").strip()
                        label = str(r.get("label") or "")
                        tags = r.get("tags") if isinstance(r.get("tags"), list) else []
                        if not (build_id and params_id and scenario_id):
                            continue

                        jid = _compute_job_id(build_id, params_id, scenario_id)
                        job_raw = jobs_dir / jid / "raw"
                        st = _job_status_from_raw(job_raw)

                        if st == "ok":
                            ok += 1
                            continue
                        if st == "running":
                            running += 1
                            details = _job_health_details(job_raw, now_ts=now_ts, stalled_after_s=stalled_after_s)
                            _push_limited(
                                running_items,
                                {
                                    "job_id": jid,
                                    "label": label,
                                    "tags": tags,
                                    "status": st,
                                    "health": details,
                                },
                                limit_running,
                            )
                            continue
                        if st == "missing":
                            missing += 1
                            _push_limited(
                                remaining_items,
                                {"job_id": jid, "label": label, "tags": tags, "status": st},
                                limit_remaining,
                            )
                            continue
                        if st == "error_or_incomplete":
                            error += 1
                            details = _job_health_details(job_raw, now_ts=now_ts, stalled_after_s=stalled_after_s)
                            item: dict[str, Any] = {"job_id": jid, "label": label, "tags": tags, "status": st, "health": details}
                            if include_stderr_tail:
                                item["stderr_tail"] = _tail_lines(job_raw / "stderr.log", n=stderr_tail_lines)
                            _push_limited(error_items, item, limit_errors)
                            continue

                # Sort running by "worst" first: stalled then longest idle.
                def _idle_key(x: dict[str, Any]) -> tuple[int, float]:
                    h = x.get("health") or {}
                    stalled = 1 if h.get("stalled") else 0
                    idle = float(h.get("idle_seconds") or 0.0)
                    return (-stalled, -idle)

                running_items.sort(key=_idle_key)

                remaining = max(0, total - ok - running - error)
                return self._send_json(
                    200,
                    {
                        "ok": True,
                        "manifest_path": str(manifest_path),
                        "total": total,
                        "counts": {"ok": ok, "running": running, "error": error, "missing": missing, "remaining": remaining},
                        "stalled_after_seconds": stalled_after_s,
                        "lists": {
                            "running": running_items,
                            "remaining": remaining_items,
                            "errors": error_items,
                        },
                    },
                )

            if u.path == "/api/jobs/headlines":
                body = self._read_json_body()
                artifacts_root = _safe_resolve_path(str(body.get("artifacts_root") or ""), STATE.allowed_roots)
                job_ids = body.get("job_ids") or []
                if not isinstance(job_ids, list):
                    return self._send_json(400, _json_error(400, "job_ids must be a list"))
                job_ids = [str(x) for x in job_ids if str(x).strip()]
                job_ids = job_ids[:1000]

                jobs_dir = (artifacts_root / "jobs").resolve()
                if not jobs_dir.is_dir():
                    return self._send_json(400, _json_error(400, "artifacts_root has no jobs/"))

                out: dict[str, Any] = {}
                for jid in job_ids:
                    raw = jobs_dir / jid / "raw"
                    report = _read_json_file_if_exists(raw / "report.json")
                    out[jid] = _extract_report_summary(report)
                return self._send_json(200, {"ok": True, "headlines": out})

            if u.path == "/api/jobs/job":
                body = self._read_json_body()
                job_id = str(body.get("job_id") or "").strip()
                artifacts_root = _safe_resolve_path(str(body.get("artifacts_root") or ""), STATE.allowed_roots)
                include_db = bool(body.get("include_db") or False)
                snapshot_if_locked = bool(body.get("open_snapshot_if_locked") or False)
                include_equity = bool(body.get("include_equity") or False)

                if not job_id:
                    return self._send_json(400, _json_error(400, "job_id is required"))
                jobs_dir = (artifacts_root / "jobs").resolve()
                if not jobs_dir.is_dir():
                    return self._send_json(400, _json_error(400, "artifacts_root has no jobs/"))

                raw = (jobs_dir / job_id / "raw").resolve()
                if not _is_within_dir(raw, jobs_dir):
                    return self._send_json(403, _json_error(403, "forbidden"))

                status = _job_status_from_raw(raw)
                report = _read_json_file_if_exists(raw / "report.json")
                resolved_params = _read_json_file_if_exists(raw / "resolved_params.json")
                report_summary = _extract_report_summary(report)
                equity = _extract_equity_points(report, max_points=400) if include_equity else None
                cbotset = _extract_cbotset_path(artifacts_root=artifacts_root, job_id=job_id, raw_dir=raw)

                files: list[dict[str, Any]] = []
                try:
                    for p in sorted(raw.iterdir(), key=lambda x: x.name):
                        if not p.is_file():
                            continue
                        try:
                            st = p.stat()
                            files.append({"name": p.name, "path": str(p), "size": int(st.st_size), "mtime": float(st.st_mtime)})
                        except Exception:
                            files.append({"name": p.name, "path": str(p)})
                except Exception:
                    files = []

                db_info: dict[str, Any] = {"available": False}
                if include_db:
                    db_path = (artifacts_root / "results.duckdb").resolve()
                    if db_path.is_file() and _is_within_roots(db_path, STATE.allowed_roots):
                        conn, err, opened = _duckdb_connect_snapshot_if_locked(db_path, open_snapshot_if_locked=snapshot_if_locked)
                        if conn is None:
                            db_info = {"available": False, "locked_or_error": True, "error": err}
                        else:
                            try:
                                row = conn.execute(
                                    "SELECT status, started_at, ended_at FROM runs WHERE job_id = ? LIMIT 1", [job_id]
                                ).fetchone()
                                db_info = {
                                    "available": True,
                                    "opened_path": str(opened) if opened else None,
                                    "run": {"status": row[0], "started_at": str(row[1] or ""), "ended_at": str(row[2] or "")} if row else None,
                                }
                            finally:
                                try:
                                    conn.close()
                                except Exception:
                                    pass

                return self._send_json(
                    200,
                    {
                        "ok": True,
                        "job": {
                            "job_id": job_id,
                            "status": status,
                            "raw_dir": str(raw),
                            "headline": _extract_report_headline(report),
                            "report_summary": report_summary,
                            "equity": equity,
                            "resolved_params": resolved_params,
                            "cbotset": cbotset,
                            "files": files,
                            "tails": {
                                "stdout": _tail_lines(raw / "stdout.log", n=80),
                                "stderr": _tail_lines(raw / "stderr.log", n=40),
                            },
                            "db": db_info,
                        },
                    },
                )

            if u.path == "/api/jobs/file/tail":
                body = self._read_json_body()
                raw_path = str(body.get("path") or "")
                n = int(body.get("n") or 80)
                n = max(1, min(n, 5000))
                p = _safe_resolve_path(raw_path, STATE.allowed_roots)
                if not p.exists() or not p.is_file():
                    return self._send_json(400, _json_error(400, "not a file"))
                return self._send_json(200, {"ok": True, "path": str(p), "lines": _tail_lines(p, n=n)})

            if u.path == "/api/md/render":
                body = self._read_json_body()
                raw_path = str(body.get("path") or "")
                p = _safe_resolve_path(raw_path, STATE.allowed_roots)
                if not p.exists() or not p.is_file():
                    return self._send_json(404, _json_error(404, "not found"))
                if p.suffix.lower() != ".md":
                    return self._send_json(400, _json_error(400, "not a .md file"))
                text = p.read_text(encoding="utf-8", errors="replace")
                html, toc = _markdown_to_html(text)
                return self._send_json(
                    200,
                    {
                        "ok": True,
                        "path": str(p),
                        "base_dir": str(p.parent),
                        "html": html,
                        "toc": toc,
                    },
                )

            self.send_error(HTTPStatus.NOT_FOUND)
        except (ValueError, FileNotFoundError, KeyError, RuntimeError) as ex:
            self._send_json(400, _json_error(400, str(ex)))
        except PermissionError as ex:
            self._send_json(403, _json_error(403, "forbidden", details=str(ex)))
        except Exception as ex:  # noqa: BLE001
            self._send_json(500, _json_error(500, "server error", details=str(ex)))

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep it quiet unless debugging.
        if os.environ.get("DUCKDB_UI_DEBUG", "").strip():
            super().log_message(format, *args)


def main() -> None:
    _install_shutdown_handlers()
    host = os.environ.get("DUCKDB_UI_HOST", "127.0.0.1")
    port = int(os.environ.get("DUCKDB_UI_PORT", "8015"))

    if not STATIC_DIR.exists():
        raise RuntimeError(f"static dir missing: {STATIC_DIR}")

    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"DuckDB UI running on http://{host}:{port}/ (allowed_roots={len(STATE.allowed_roots)})")
    httpd.serve_forever()


if __name__ == "__main__":
    main()

