from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = EXP_DIR / "artifacts"
SCRIPT_VERSION = "2026-01-19a"


def _load_config() -> dict[str, Any]:
    return json.loads((EXP_DIR / "config.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class SplitInputs:
    name: str
    path: Path


def _split_inputs() -> list[SplitInputs]:
    base = REPO_ROOT / "research" / "workspaces" / "research_1" / "info_theory_features_nas100_sb" / "bars"
    return [
        SplitInputs("IS", base / "NAS100_SB_bars__m5__EXP-20260119-004_IS.csv.gz"),
        SplitInputs("OOS1", base / "NAS100_SB_bars__m5__EXP-20260119-004_OOS1.csv.gz"),
        SplitInputs("OOS2", base / "NAS100_SB_bars__m5__EXP-20260119-004_OOS2.csv.gz"),
    ]


def _read_bars(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Missing bars file: {path}")
    df = pd.read_csv(path, compression="infer")
    want = {"tf", "open_time", "open", "high", "low", "close", "tick_volume"}
    missing = want - set(df.columns)
    if missing:
        raise ValueError(f"{path} missing columns: {sorted(missing)}")
    df = df[list(want)].copy()
    df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
    # Normalize to naive UTC timestamps for simple bucketing; keep semantics explicit in docs.
    df["open_time_utc"] = df["open_time"].dt.tz_convert("UTC").dt.tz_localize(None)
    df = df.drop(columns=["open_time"])
    df = df.sort_values("open_time_utc").reset_index(drop=True)
    return df


def _rolling_z(x: pd.Series, window: int) -> pd.Series:
    m = x.rolling(window, min_periods=window).mean()
    s = x.rolling(window, min_periods=window).std(ddof=0)
    return (x - m) / (s.replace(0.0, np.nan))


def _compute_features(df: pd.DataFrame) -> pd.DataFrame:
    eps = 1e-12
    o = df["open"].astype(float)
    h = df["high"].astype(float)
    l = df["low"].astype(float)
    c = df["close"].astype(float)
    v = df["tick_volume"].astype(float)

    prev_c = c.shift(1)

    rng = (h - l)
    body = (c - o)
    upper_wick = h - np.maximum(o, c)
    lower_wick = np.minimum(o, c) - l

    logret_1 = np.log(c / prev_c.replace(0.0, np.nan))
    # Rolling helpers
    tr = pd.concat([(h - l), (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr_14 = tr.rolling(14, min_periods=14).mean()
    atr_50 = tr.rolling(50, min_periods=50).mean()

    sma_20 = c.rolling(20, min_periods=20).mean()
    sma_50 = c.rolling(50, min_periods=50).mean()

    out = pd.DataFrame(
        {
            "ts": df["open_time_utc"],
            # Returns/momentum
            "logret_1": logret_1,
            "logret_3": np.log(c / c.shift(3)),
            "logret_6": np.log(c / c.shift(6)),
            "logret_12": np.log(c / c.shift(12)),
            "mom_20": (c / c.shift(20)) - 1.0,
            # Shape
            "range": rng,
            "range_norm_close": rng / (c.abs() + eps),
            "body": body,
            "body_abs": body.abs(),
            "body_frac_range": body / (rng + eps),
            "upper_wick": upper_wick,
            "lower_wick": lower_wick,
            "wick_total_frac_range": (upper_wick + lower_wick) / (rng + eps),
            "wick_imbalance": (upper_wick - lower_wick) / (rng + eps),
            "clv": ((c - l) - (h - c)) / (rng + eps),
            "close_to_high_frac": (h - c) / (rng + eps),
            "close_to_low_frac": (c - l) / (rng + eps),
            # Volatility/ATR
            "tr": tr,
            "atr_14": atr_14,
            "atr_50": atr_50,
            "rv_14": (logret_1.pow(2)).rolling(14, min_periods=14).sum().pow(0.5),
            "ret_std_14": logret_1.rolling(14, min_periods=14).std(ddof=0),
            "range_std_50": rng.rolling(50, min_periods=50).std(ddof=0),
            # Volume/intensity
            "log_vol": np.log1p(v),
            "vol_z_50": _rolling_z(np.log1p(v), 50),
            "vol_ratio_14_50": (v.rolling(14, min_periods=14).mean()) / (v.rolling(50, min_periods=50).mean()),
            "vol_per_range": v / (rng + eps),
            "range_per_vol": rng / (v + 1.0),
            "signed_vol": np.sign(body).replace(0.0, np.nan) * v,
            # Gaps
            "gap": o - prev_c,
            "gap_norm_atr14": (o - prev_c) / (atr_14 + eps),
            "gap_abs_norm_atr14": (o - prev_c).abs() / (atr_14 + eps),
            # Trend/levels
            "sma_20": sma_20,
            "sma_50": sma_50,
            "price_vs_sma20_atr14": (c - sma_20) / (atr_14 + eps),
            "price_vs_sma50_atr14": (c - sma_50) / (atr_14 + eps),
            "sma20_slope_6_atr14": (sma_20 - sma_20.shift(6)) / (atr_14 + eps),
            "sma50_slope_12_atr14": (sma_50 - sma_50.shift(12)) / (atr_14 + eps),
            "roll_high_50_dist_atr14": (c - h.rolling(50, min_periods=50).max()) / (atr_14 + eps),
            "roll_low_50_dist_atr14": (c - l.rolling(50, min_periods=50).min()) / (atr_14 + eps),
            # Calendar
            "utc_minute_bucket": (df["open_time_utc"].dt.hour * 60 + df["open_time_utc"].dt.minute) // 60,
            "day_of_week": df["open_time_utc"].dt.dayofweek,
        }
    )

    # A simple run-length proxy (consecutive positive returns) with a cap.
    # Past-only by construction because it depends on past logret_1 values.
    run = []
    cur = 0
    for x in out["logret_1"].to_numpy():
        if not np.isfinite(x):
            cur = 0
        elif x > 0:
            cur = min(cur + 1, 20)
        else:
            cur = 0
        run.append(cur)
    out["ret_pos_runlen_20"] = run
    return out


def _make_label(df_feat: pd.DataFrame, horizon: int) -> pd.Series:
    """
    Binary label Y_t = 1 if forward log return over H bars is > 0, else 0.
    """
    # fwd_logret_H = log(close_{t+H}/close_t) = sum_{i=1..H} logret_1[t+i]
    lr1 = df_feat["logret_1"]
    shifted = [lr1.shift(-k) for k in range(1, horizon + 1)]
    fwd = pd.concat(shifted, axis=1).sum(axis=1, min_count=horizon)
    return (fwd > 0.0).astype(int)


def _discretize_fit_edges(x: pd.Series, bins: int) -> np.ndarray:
    """
    Fit bin edges on training data (IS). Returns edges for np.digitize.
    """
    x = x.replace([np.inf, -np.inf], np.nan).dropna()
    if x.empty:
        return np.array([-np.inf, np.inf], dtype=float)
    # Quantile edges; duplicates dropped => can reduce number of bins for near-constant features.
    q = np.linspace(0.0, 1.0, bins + 1)
    edges = np.quantile(x.to_numpy(), q)
    edges = np.unique(edges)
    if edges.size < 3:
        return np.array([-np.inf, np.inf], dtype=float)
    edges[0] = -np.inf
    edges[-1] = np.inf
    return edges


def _discretize_apply(x: pd.Series, edges: np.ndarray) -> np.ndarray:
    x = x.to_numpy(dtype=float)
    x = np.where(np.isfinite(x), x, np.nan)
    # Digitize expects edges without -inf/+inf endpoints; we include them and handle by clipping.
    # np.digitize returns 1..len(edges)-1; shift to 0..nbins-1.
    idx = np.digitize(np.nan_to_num(x, nan=-1e300), edges[1:-1], right=False)
    idx = idx.astype(int)
    idx[np.isnan(x)] = -1  # missing
    return idx


def _mutual_info_discrete(xb: np.ndarray, y: np.ndarray, n_x: int) -> float:
    """
    MI(X;Y) for discrete X in [0..n_x-1] and binary Y in {0,1}.
    Missing xb == -1 are excluded.
    """
    mask = (xb >= 0) & np.isfinite(y)
    xb2 = xb[mask].astype(int)
    y2 = y[mask].astype(int)
    if xb2.size == 0:
        return float("nan")

    # Joint counts for (x, y) packed into one bincount.
    joint = np.bincount(xb2 + n_x * y2, minlength=n_x * 2).reshape(2, n_x)
    n = joint.sum()
    if n <= 0:
        return float("nan")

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
        perm = rng.permutation(n)
        return y[perm]
    blocks = [np.arange(i, min(i + block, n)) for i in range(0, n, block)]
    rng.shuffle(blocks)
    idx = np.concatenate(blocks)
    return y[idx]


def _score_split(
    *,
    split: str,
    df_feat: pd.DataFrame,
    y: np.ndarray,
    eval_mask: np.ndarray,
    feature_edges: dict[str, np.ndarray],
    x_bins: int,
    null_block: int,
    n_perm: int,
    seed: int,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows: list[dict[str, Any]] = []
    m = eval_mask.astype(bool)
    if m.size != y.size:
        raise ValueError(f"eval_mask size mismatch for {split}: {m.size} vs y {y.size}")
    for feat, edges in feature_edges.items():
        xb = _discretize_apply(df_feat[feat], edges)[m]
        y_eval = y[m]
        n_x = max(int(edges.size - 1), 1)
        # If edges collapsed, treat as 1-bin (MI 0).
        if edges.size <= 2:
            mi = 0.0
            null = np.zeros(n_perm, dtype=float)
        else:
            mi = _mutual_info_discrete(xb, y_eval, n_x=n_x)
            null = np.empty(n_perm, dtype=float)
            for i in range(n_perm):
                yp = _block_permute(y_eval, block=null_block, rng=rng)
                null[i] = _mutual_info_discrete(xb, yp, n_x=n_x)
        mu = float(np.nanmean(null))
        sd = float(np.nanstd(null) + 1e-12)
        z = float((mi - mu) / sd) if np.isfinite(mi) else float("nan")
        rows.append(
            {
                "split": split,
                "feature_id": feat,
                "mi": float(mi),
                "mi_null_mean": mu,
                "mi_null_std": sd,
                "mi_z": z,
            }
        )
    return pd.DataFrame(rows)


def _monthly_stability(
    df_feat: pd.DataFrame, y: np.ndarray, eval_mask: np.ndarray, feature_edges: dict[str, np.ndarray], x_bins: int
) -> pd.DataFrame:
    m = eval_mask.astype(bool)
    dfm = df_feat.loc[m].reset_index(drop=True)
    ym = y[m]
    ts = dfm["ts"]
    month = ts.dt.to_period("M").astype(str)
    out_rows: list[dict[str, Any]] = []
    for feat, edges in feature_edges.items():
        vals = []
        for m in sorted(month.unique()):
            mask = (month == m).to_numpy()
            xb = _discretize_apply(dfm.loc[mask, feat], edges)
            y_m = ym[mask]
            n_x = max(int(edges.size - 1), 1)
            mi = 0.0 if edges.size <= 2 else _mutual_info_discrete(xb, y_m, n_x=n_x)
            vals.append(mi)
        vals_arr = np.asarray(vals, dtype=float)
        mean = float(np.nanmean(vals_arr))
        std = float(np.nanstd(vals_arr))
        cv = float(std / (abs(mean) + 1e-12))
        out_rows.append({"feature_id": feat, "mi_month_mean": mean, "mi_month_std": std, "mi_month_cv": cv})
    return pd.DataFrame(out_rows)


def _voi_proxy(df_feat: pd.DataFrame, horizon: int, eval_mask: np.ndarray) -> pd.DataFrame:
    """
    Proxy VOI via a naive threshold policy on rolling z-scores:
      action = sign(z) when |z| > 1, else 0
      voi_proxy = P(|z|>1) * E[action * fwd_logret_H | |z|>1]
    """
    lr1 = df_feat["logret_1"]
    shifted = [lr1.shift(-k) for k in range(1, horizon + 1)]
    fwd = pd.concat(shifted, axis=1).sum(axis=1, min_count=horizon)

    rows = []
    for feat in [c for c in df_feat.columns if c not in {"ts"}]:
        if feat in {"utc_minute_bucket", "day_of_week"}:
            continue
        z = _rolling_z(df_feat[feat], 50)
        mask = (z.abs() > 1.0) & pd.Series(eval_mask.astype(bool), index=df_feat.index)
        p_change = float(mask.mean())
        if mask.sum() < 50:
            edge = float("nan")
        else:
            act = np.sign(z[mask]).to_numpy(dtype=float)
            edge = float(np.nanmean(act * fwd[mask].to_numpy(dtype=float)))
        voi = float(p_change * edge) if np.isfinite(edge) else float("nan")
        rows.append({"feature_id": feat, "voi_p_change": p_change, "voi_cond_edge": edge, "voi_proxy": voi})
    return pd.DataFrame(rows)


def main() -> None:
    cfg = _load_config()
    params = cfg.get("params") or {}

    horizon = int((params.get("target_horizons_bars") or [6])[0])
    x_bins = int(((params.get("x_discretization") or {}).get("bins") or 10))
    null_block = int(((params.get("null_calibration") or {}).get("block_size_bars") or 48))
    n_perm = int(((params.get("null_calibration") or {}).get("permutations") or 200))
    warmup_bars = int(params.get("warmup_bars") or 200)

    splits = _split_inputs()
    bars_by_split: dict[str, pd.DataFrame] = {s.name: _read_bars(s.path) for s in splits}

    # Parse evaluation windows (from config) and filter bars to (start - warmup) .. end.
    window = (cfg.get("data_scope") or {}).get("window") or {}
    win: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for k, v in window.items():
        if not isinstance(v, str) or ".." not in v:
            continue
        a, b = [s.strip() for s in v.split("..", 1)]
        win[str(k)] = (pd.Timestamp(a), pd.Timestamp(b))

    # Feature computation per split.
    feats_by_split: dict[str, pd.DataFrame] = {}
    eval_mask_by_split: dict[str, np.ndarray] = {}
    for name, df in bars_by_split.items():
        if name not in win:
            raise ValueError(f"Missing window definition for split {name} in config.json data_scope.window")
        start, end = win[name]
        warmup = pd.Timedelta(minutes=5 * warmup_bars)
        df = df[(df["open_time_utc"] >= (start - warmup)) & (df["open_time_utc"] <= end)].reset_index(drop=True)
        f = _compute_features(df)
        eval_mask_by_split[name] = ((f["ts"] >= start) & (f["ts"] <= end)).to_numpy(dtype=bool)
        feats_by_split[name] = f

    # Label per split (binary)
    y_by_split: dict[str, np.ndarray] = {}
    for name, f in feats_by_split.items():
        y = _make_label(f, horizon=horizon).to_numpy(dtype=float)
        y_by_split[name] = y

    # Fit discretization edges on IS only; apply to all splits.
    f_is = feats_by_split["IS"]
    y_is = y_by_split["IS"]

    feature_cols = [c for c in f_is.columns if c not in {"ts"}]
    feature_edges: dict[str, np.ndarray] = {}
    for feat in feature_cols:
        # Keep categorical features discretized by their own integer values.
        if feat in {"utc_minute_bucket", "day_of_week"}:
            # Force bins to cover observed categories in IS.
            vals = sorted({int(v) for v in f_is[feat].dropna().unique().tolist()})
            if not vals:
                edges = np.array([-np.inf, np.inf], dtype=float)
            else:
                edges = np.array([-np.inf] + [float(v) + 0.5 for v in vals] + [np.inf], dtype=float)
            feature_edges[feat] = edges
            continue
        feature_edges[feat] = _discretize_fit_edges(f_is[feat], bins=x_bins)

    # Score MI + null per split.
    scores = []
    for s in ("IS", "OOS1", "OOS2"):
        scores.append(
            _score_split(
                split=s,
                df_feat=feats_by_split[s],
                y=y_by_split[s],
                eval_mask=eval_mask_by_split[s],
                feature_edges=feature_edges,
                x_bins=x_bins,
                null_block=null_block,
                n_perm=n_perm,
                seed=12345 + (0 if s == "IS" else (1 if s == "OOS1" else 2)),
            )
        )
    scores_df = pd.concat(scores, ignore_index=True)

    # Monthly stability (MI only; no null per month to keep compute bounded).
    stab_is = _monthly_stability(
        feats_by_split["IS"], y_is, eval_mask_by_split["IS"], feature_edges, x_bins=x_bins
    ).add_prefix("is_")
    stab_oos1 = _monthly_stability(
        feats_by_split["OOS1"], y_by_split["OOS1"], eval_mask_by_split["OOS1"], feature_edges, x_bins=x_bins
    ).add_prefix("oos1_")

    # VOI proxy from IS only (decision-theory screening; OOS reserved).
    voi_is = _voi_proxy(feats_by_split["IS"], horizon=horizon, eval_mask=eval_mask_by_split["IS"])

    # Merge into a single ranking table using IS as primary sort key.
    is_scores = scores_df[scores_df["split"] == "IS"].drop(columns=["split"])
    oos1_scores = scores_df[scores_df["split"] == "OOS1"][["feature_id", "mi", "mi_z"]].rename(
        columns={"mi": "mi_oos1", "mi_z": "mi_z_oos1"}
    )
    oos2_scores = scores_df[scores_df["split"] == "OOS2"][["feature_id", "mi", "mi_z"]].rename(
        columns={"mi": "mi_oos2", "mi_z": "mi_z_oos2"}
    )

    out = (
        is_scores.merge(oos1_scores, on="feature_id", how="left")
        .merge(oos2_scores, on="feature_id", how="left")
        .merge(stab_is.rename(columns={"is_feature_id": "feature_id"}), on="feature_id", how="left")
        .merge(stab_oos1.rename(columns={"oos1_feature_id": "feature_id"}), on="feature_id", how="left")
        .merge(voi_is, on="feature_id", how="left")
    )

    out["rank_is_mi_z"] = out["mi_z"].rank(ascending=False, method="min").astype(int)
    out["rank_oos1_mi_z"] = out["mi_z_oos1"].rank(ascending=False, method="min").astype(int)
    out["rank_delta_abs_is_oos1"] = (out["rank_is_mi_z"] - out["rank_oos1_mi_z"]).abs()

    out = out.sort_values(["mi_z", "rank_delta_abs_is_oos1"], ascending=[False, True]).reset_index(drop=True)

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ARTIFACTS_DIR / "feature_screen_rankings.csv"
    out.to_csv(out_path, index=False)

    # Small run summary (durable) for sanity gate + results.md linking.
    summary = {
        "horizon_bars": horizon,
        "x_bins": x_bins,
        "null_block_bars": null_block,
        "permutations": n_perm,
        "inputs": {s.name: str(s.path) for s in splits},
        "outputs": {"ranking_csv": str(out_path)},
        "top10_by_is_mi_z": out.head(10)[["feature_id", "mi_z", "mi_oos1", "mi_z_oos1", "voi_proxy"]].to_dict(
            orient="records"
        ),
    }
    (ARTIFACTS_DIR / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"Wrote: {out_path}")
    print(f"Wrote: {ARTIFACTS_DIR / 'run_summary.json'}")


if __name__ == "__main__":
    main()

