from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = Path(__file__).resolve().parent
ART_DIR = EXP_DIR / "artifacts"


def _read_is_bars() -> pd.DataFrame:
    p = (
        REPO_ROOT
        / "research"
        / "workspaces"
        / "research_1"
        / "info_theory_features_nas100_sb"
        / "bars"
        / "NAS100_SB_bars__m5__EXP-20260119-004_IS.csv.gz"
    )
    df = pd.read_csv(p, compression="infer")
    df["ts"] = pd.to_datetime(df["open_time"])
    df = df.sort_values("ts").reset_index(drop=True)
    # Strict window (as in config)
    start = pd.Timestamp("2024-01-02 00:00")
    end = pd.Timestamp("2024-03-31 22:00")
    df = df[df["ts"].between(start, end)].reset_index(drop=True)
    return df


def _compute_features(df: pd.DataFrame) -> pd.DataFrame:
    eps = 1e-12
    o = df["open"].astype(float)
    h = df["high"].astype(float)
    l = df["low"].astype(float)
    c = df["close"].astype(float)

    prev_c = c.shift(1)
    lr1 = np.log(c / prev_c.replace(0.0, np.nan))

    rng = (h - l)
    body = (c - o)
    tr = pd.concat([(h - l), (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr_14 = tr.rolling(14, min_periods=14).mean()
    sma_20 = c.rolling(20, min_periods=20).mean()
    roll_high_50 = h.rolling(50, min_periods=50).max()

    feat = pd.DataFrame(
        {
            "ts": df["ts"],
            "logret_1": lr1,
            "logret_12": np.log(c / c.shift(12)),
            "mom_20": (c / c.shift(20)) - 1.0,
            "roll_high_50_dist_atr14": (c - roll_high_50) / (atr_14 + eps),
        }
    )
    return feat


def _fwd_logret(lr1: pd.Series, horizon: int) -> pd.Series:
    shifted = [lr1.shift(-k) for k in range(1, horizon + 1)]
    return pd.concat(shifted, axis=1).sum(axis=1, min_count=horizon)


def _mi_discrete(xb: np.ndarray, y: np.ndarray, n_x: int) -> float:
    mask = (xb >= 0) & np.isfinite(y)
    xb2 = xb[mask].astype(int)
    y2 = y[mask].astype(int)
    if xb2.size == 0:
        return float("nan")
    joint = np.bincount(xb2 + n_x * y2, minlength=n_x * 2).reshape(2, n_x)
    n = joint.sum()
    px = joint.sum(axis=0) / n
    py = joint.sum(axis=1) / n
    pxy = joint / n
    mi = 0.0
    for yi in (0, 1):
        for xi in range(n_x):
            p = pxy[yi, xi]
            if p <= 0:
                continue
            mi += float(p) * math.log(float(p) / (float(px[xi]) * float(py[yi]) + 1e-300) + 1e-300)
    return mi


def _block_permute(y: np.ndarray, block: int, rng: np.random.Generator) -> np.ndarray:
    n = y.size
    if block <= 1 or block >= n:
        return y[rng.permutation(n)]
    blocks = [np.arange(i, min(i + block, n)) for i in range(0, n, block)]
    rng.shuffle(blocks)
    return y[np.concatenate(blocks)]


def _fit_edges(x: pd.Series, bins: int) -> np.ndarray:
    x = x.replace([np.inf, -np.inf], np.nan).dropna()
    if x.empty:
        return np.array([-np.inf, np.inf], dtype=float)
    q = np.linspace(0.0, 1.0, bins + 1)
    edges = np.unique(np.quantile(x.to_numpy(), q))
    if edges.size < 3:
        return np.array([-np.inf, np.inf], dtype=float)
    edges[0] = -np.inf
    edges[-1] = np.inf
    return edges


def _apply_edges(x: pd.Series, edges: np.ndarray) -> np.ndarray:
    xv = x.to_numpy(dtype=float)
    xv = np.where(np.isfinite(xv), xv, np.nan)
    idx = np.digitize(np.nan_to_num(xv, nan=-1e300), edges[1:-1], right=False).astype(int)
    idx[np.isnan(xv)] = -1
    return idx


def _mi_z(x: pd.Series, y: np.ndarray, *, bins: int, block: int, perms: int, seed: int) -> dict[str, float]:
    edges = _fit_edges(x, bins=bins)
    xb = _apply_edges(x, edges)
    n_x = max(int(edges.size - 1), 1)
    mi = 0.0 if edges.size <= 2 else _mi_discrete(xb, y, n_x=n_x)
    rng = np.random.default_rng(seed)
    null = np.zeros(perms, dtype=float)
    if edges.size > 2:
        for i in range(perms):
            yp = _block_permute(y, block=block, rng=rng)
            null[i] = _mi_discrete(xb, yp, n_x=n_x)
    mu = float(np.nanmean(null))
    sd = float(np.nanstd(null) + 1e-12)
    z = float((mi - mu) / sd) if np.isfinite(mi) else float("nan")
    return {"mi": float(mi), "null_mean": mu, "null_std": sd, "z": z}


def main() -> None:
    df = _read_is_bars()
    feat = _compute_features(df)

    horizon = 6
    bins = 10
    block = 48
    perms = 200

    fwd = _fwd_logret(feat["logret_1"], horizon=horizon)
    y = (fwd > 0.0).astype(int).to_numpy(dtype=int)

    # Placebo label: past return sign (should not be "predictable" from present features).
    past = feat["logret_1"].rolling(horizon, min_periods=horizon).sum()
    y_placebo = (past > 0.0).astype(int).to_numpy(dtype=int)

    top_feats = ["roll_high_50_dist_atr14", "mom_20", "logret_12"]
    results: dict[str, Any] = {"horizon": horizon, "bins": bins, "block": block, "perms": perms, "features": {}}

    for i, f in enumerate(top_feats):
        x = feat[f]
        results["features"][f] = {
            "baseline": _mi_z(x, y, bins=bins, block=block, perms=perms, seed=1000 + i),
            "shift_future_leak": _mi_z(x.shift(-1), y, bins=bins, block=block, perms=perms, seed=2000 + i),
            "shift_past": _mi_z(x.shift(1), y, bins=bins, block=block, perms=perms, seed=3000 + i),
            "placebo_label": _mi_z(x, y_placebo, bins=bins, block=block, perms=perms, seed=4000 + i),
        }

    ART_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ART_DIR / "leakage_trap_tests.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Wrote: {out_path}")


if __name__ == "__main__":
    main()

