from __future__ import annotations

import gzip
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import duckdb


def _parse_v0_line(line: str) -> Optional[tuple[datetime, float, float, float, str]]:
    # Example:
    # 2024-01-02 00:00:00.627, Bid: 16842.4, Ask: 16844.3, Spread: 1.9
    parts = [p.strip() for p in line.split(",")]
    if not parts:
        return None
    try:
        ts = datetime.strptime(parts[0], "%Y-%m-%d %H:%M:%S.%f")
    except Exception:
        return None
    bid = ask = spread = None
    for p in parts[1:]:
        if p.startswith("Bid:"):
            try:
                bid = float(p.split(":", 1)[1].strip())
            except Exception:
                bid = None
        elif p.startswith("Ask:"):
            try:
                ask = float(p.split(":", 1)[1].strip())
            except Exception:
                ask = None
        elif p.startswith("Spread:"):
            try:
                spread = float(p.split(":", 1)[1].strip())
            except Exception:
                spread = None
    if bid is None or ask is None or spread is None:
        return None
    return (ts, bid, ask, spread, line)


def _gzip_size_bytes(path: Path) -> int:
    t0 = time.time()
    out = path.with_suffix(path.suffix + ".bench.gz")
    with path.open("rb") as f_in, gzip.open(out, "wb", compresslevel=6) as f_out:
        while True:
            chunk = f_in.read(1024 * 1024)
            if not chunk:
                break
            f_out.write(chunk)
    sz = out.stat().st_size
    out.unlink(missing_ok=True)
    _ = time.time() - t0
    return sz


def main() -> int:
    root = Path(__file__).resolve().parent
    bench = json.loads((root / "bench_results.json").read_text(encoding="utf-8"))
    r0 = bench["results"][0]
    r1 = bench["results"][1]

    v0_path = Path(r0["tick_file"])
    v1_path = Path(r1["tick_file"])

    out_db = root / "ingest_only.duckdb"
    if out_db.is_file():
        out_db.unlink()
    con = duckdb.connect(str(out_db))
    con.execute(
        """
        CREATE TABLE plugin__tickcapture__ticks (
          job_id VARCHAR,
          ts TIMESTAMP,
          bid DOUBLE,
          ask DOUBLE,
          spread DOUBLE,
          raw_line VARCHAR
        );
        """.strip()
    )

    # V1 ingest (DuckDB read_csv)
    t0 = time.time()
    con.execute(
        """
        INSERT INTO plugin__tickcapture__ticks
        SELECT
          ? AS job_id,
          ts, bid, ask, spread,
          NULL AS raw_line
        FROM read_csv(
          ?,
          header=true,
          columns={'ts':'TIMESTAMP','bid':'DOUBLE','ask':'DOUBLE','spread':'DOUBLE'},
          timestampformat='%Y-%m-%d %H:%M:%S.%f'
        )
        """.strip(),
        ["v1", str(v1_path)],
    )
    v1_s = time.time() - t0
    v1_n = int(con.execute("SELECT COUNT(*) FROM plugin__tickcapture__ticks WHERE job_id='v1'").fetchone()[0])

    # V0 ingest (Python parse + executemany)
    t0 = time.time()
    batch: list[list[Any]] = []
    with v0_path.open("r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            row = _parse_v0_line(raw.strip())
            if row is None:
                continue
            ts, bid, ask, spread, raw_line = row
            batch.append(["v0", ts, bid, ask, spread, raw_line])
            if len(batch) >= 10_000:
                con.executemany(
                    """
                    INSERT INTO plugin__tickcapture__ticks (job_id, ts, bid, ask, spread, raw_line)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """.strip(),
                    batch,
                )
                batch.clear()
    if batch:
        con.executemany(
            """
            INSERT INTO plugin__tickcapture__ticks (job_id, ts, bid, ask, spread, raw_line)
            VALUES (?, ?, ?, ?, ?, ?)
            """.strip(),
            batch,
        )
    v0_s = time.time() - t0
    v0_n = int(con.execute("SELECT COUNT(*) FROM plugin__tickcapture__ticks WHERE job_id='v0'").fetchone()[0])

    v0_gz_bytes = _gzip_size_bytes(v0_path)
    out = {
        "v0": {"path": str(v0_path), "bytes_txt": v0_path.stat().st_size, "bytes_gz_est": v0_gz_bytes, "ingest_s": v0_s, "n": v0_n},
        "v1": {"path": str(v1_path), "bytes_gz": v1_path.stat().st_size, "ingest_s": v1_s, "n": v1_n},
        "db": str(out_db),
    }
    (root / "ingest_only_results.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

