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
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

RUN_START_MARK = ".RUN.START"
RUN_DONE_MARK = ".RUN.OK"

INFO_STOP_RE = re.compile(r"CBot instance .* stopped\.", re.IGNORECASE)
PROGRESS_DONE_RE = re.compile(r"Progress\s*\|\s*Backtesting\s*\|\s*100\.00\s*%\s*\|", re.IGNORECASE)

STOP = threading.Event()


def _on_sig(signum, _frame):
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
    """Best-effort macOS free memory estimate via vm_stat."""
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
        pages: dict[str, int] = {}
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
        time.sleep(poll_s)


def mac_free_gb() -> Optional[float]:
    """Public wrapper for best-effort free memory checks (used by sweep scheduling)."""
    return _mac_free_gb()


def wait_for_memory(min_free_gb: float, poll_s: float) -> None:
    """Public wrapper to gate launches based on free memory (best-effort on macOS)."""
    _wait_for_memory(min_free_gb, poll_s)


def _scan_for_done(text_block: str, done: threading.Event) -> None:
    if done.is_set():
        return
    if INFO_STOP_RE.search(text_block) or PROGRESS_DONE_RE.search(text_block):
        done.set()


def _tee_stream(stream, out_path: Path, done: threading.Event) -> None:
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
    auth_token: str  # secret (env-only)
    data_mode: str = "Ticks"


def run_job(
    job: CTraderJob,
    *,
    max_wait_minutes: int = 45,
    poll_interval: float = 2.0,
) -> int:
    job.out_dir.mkdir(parents=True, exist_ok=True)
    (job.out_dir / RUN_START_MARK).write_text(
        datetime.utcnow().isoformat(timespec="seconds") + "Z", encoding="utf-8"
    )

    done_mark = job.out_dir / RUN_DONE_MARK
    if done_mark.exists():
        return 0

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

    # Intentionally omit auth token from meta.json.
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
                "cmd": cmd,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    done = threading.Event()
    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
        start_new_session=True,  # isolates process group for termination
    )

    assert proc.stdout is not None
    assert proc.stderr is not None

    t_out = threading.Thread(target=_tee_stream, args=(proc.stdout, stdout_log, done), daemon=True)
    t_err = threading.Thread(target=_tee_stream, args=(proc.stderr, stderr_log, done), daemon=True)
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

        if done.is_set() and proc.poll() is None:
            time.sleep(2.0)  # flush grace

        if proc.poll() is None:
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

        rc = proc.returncode if proc.returncode is not None else 1
        if rc == 0:
            done_mark.write_text(datetime.utcnow().isoformat(timespec="seconds") + "Z", encoding="utf-8")
        return rc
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
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def _one(j: CTraderJob) -> None:
        if STOP.is_set():
            return
        if resume and (j.out_dir / RUN_DONE_MARK).exists():
            return
        if launch_jitter_seconds > 0:
            time.sleep(random.uniform(0.0, launch_jitter_seconds))
        _wait_for_memory(mem_guard_free_gb, mem_guard_poll_s)
        rc = run_job(j)
        if rc != 0:
            raise RuntimeError(f"cTrader backtest failed for job_id={j.job_id} (exit={rc}).")

    with ThreadPoolExecutor(max_workers=max(1, int(parallel_runs))) as pool:
        futs = [pool.submit(_one, j) for j in jobs]
        for fut in as_completed(futs):
            fut.result()


