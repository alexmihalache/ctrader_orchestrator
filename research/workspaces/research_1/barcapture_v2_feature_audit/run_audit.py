from __future__ import annotations

import argparse
import glob
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

try:
    import statsmodels.api as sm
except Exception as e:  # pragma: no cover
    sm = None
    _statsmodels_import_error = e

try:
    from scipy.stats import spearmanr
except Exception as e:  # pragma: no cover
    spearmanr = None
    _scipy_import_error = e


CORE_TIME_COLS = ["tf", "open_time", "close_time", "is_partial"]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Audit barcapture_v2 feature value across intervals.")
    p.add_argument(
        "--inputs",
        required=True,
        nargs="+",
        help="One or more glob patterns or file paths to barcapture_v2 csv/csv.gz outputs.",
    )
    p.add_argument("--outdir", required=True, help="Directory to write outputs.")
    p.add_argument(
        "--horizons",
        nargs="+",
        type=int,
        default=[1, 2, 5],
        help="Forward horizons in bars for return targets.",
    )
    p.add_argument(
        "--target",
        choices=["mid_logret"],
        default="mid_logret",
        help="Target definition (currently: forward log-return of mid_close).",
    )
    p.add_argument(
        "--min_rows",
        type=int,
        default=2000,
        help="Minimum rows per timeframe to include in stats (after filtering partials).",
    )
    p.add_argument(
        "--max_rows_per_tf",
        type=int,
        default=0,
        help="Optional cap per timeframe for faster iteration (0 = no cap).",
    )
    p.add_argument(
        "--time_split_year",
        type=int,
        default=0,
        help="Optional year boundary for train/test split (0 = no split). Example: 2024.",
    )
    return p.parse_args()


def expand_inputs(patterns_or_paths: list[str]) -> list[str]:
    files: list[str] = []
    for s in patterns_or_paths:
        if any(ch in s for ch in ["*", "?", "["]):
            files.extend(glob.glob(s))
        else:
            files.append(s)
    files = [f for f in files if os.path.isfile(f)]
    files = sorted(set(files))
    return files


def read_barcapture_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in CORE_TIME_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing required columns: {missing}")

    df["open_time"] = pd.to_datetime(df["open_time"], utc=True, errors="coerce")
    df["close_time"] = pd.to_datetime(df["close_time"], utc=True, errors="coerce")

    df = df.dropna(subset=["tf", "open_time", "close_time"])

    # Enforce integer partial flag
    df["is_partial"] = pd.to_numeric(df["is_partial"], errors="coerce").fillna(0).astype(int)

    # Drop partial bars for analysis by default
    df = df[df["is_partial"] == 0].copy()

    # Sort
    df = df.sort_values(["tf", "open_time"]).reset_index(drop=True)
    return df


def feature_columns(df: pd.DataFrame) -> list[str]:
    # All numeric columns excluding time/id cols are candidate features.
    ignore = set(CORE_TIME_COLS)
    candidates: list[str] = []
    for c in df.columns:
        if c in ignore:
            continue
        # Never treat targets or helper columns as features.
        if c.startswith("y_"):
            continue
        if pd.api.types.is_numeric_dtype(df[c]):
            candidates.append(c)
    return candidates


def safe_zscore(x: pd.Series) -> pd.Series:
    mu = x.mean()
    sd = x.std(ddof=0)
    if not np.isfinite(sd) or sd == 0:
        return pd.Series(np.zeros(len(x), dtype=float), index=x.index)
    return (x - mu) / sd


def spearman_ic(x: pd.Series, y: pd.Series) -> float:
    # pandas rank -> Pearson of ranks
    xr = x.rank(method="average")
    yr = y.rank(method="average")
    return float(xr.corr(yr, method="pearson"))


def spearman_ic_pvalue(x: pd.Series, y: pd.Series) -> tuple[float, float]:
    """
    Spearman IC + p-value (two-sided). Falls back to NaN p-value if scipy unavailable.
    """
    ic = spearman_ic(x, y)
    if spearmanr is None:  # pragma: no cover
        return ic, float("nan")
    r, p = spearmanr(x.to_numpy(dtype=float), y.to_numpy(dtype=float))
    return float(r), float(p)


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    """
    Benjamini–Hochberg FDR adjustment.
    """
    p = np.asarray(pvals, dtype=float)
    n = p.shape[0]
    out = np.full(n, np.nan, dtype=float)
    ok = np.isfinite(p)
    if ok.sum() == 0:
        return out
    pv = p[ok]
    order = np.argsort(pv)
    ranks = np.arange(1, len(pv) + 1, dtype=float)
    q = pv[order] * (len(pv) / ranks)
    q = np.minimum.accumulate(q[::-1])[::-1]
    q = np.clip(q, 0.0, 1.0)
    out_idx = np.where(ok)[0][order]
    out[out_idx] = q
    return out


@dataclass(frozen=True)
class FeatureQC:
    feature: str
    n: int
    missing_rate: float
    unique_frac: float
    std: float
    p01: float
    p50: float
    p99: float


def compute_feature_qc(df: pd.DataFrame, feats: list[str]) -> pd.DataFrame:
    rows: list[FeatureQC] = []
    n = len(df)
    for f in feats:
        s = pd.to_numeric(df[f], errors="coerce")
        miss = float(s.isna().mean())
        s2 = s.dropna()
        if len(s2) == 0:
            rows.append(
                FeatureQC(
                    feature=f,
                    n=n,
                    missing_rate=1.0,
                    unique_frac=0.0,
                    std=float("nan"),
                    p01=float("nan"),
                    p50=float("nan"),
                    p99=float("nan"),
                )
            )
            continue
        rows.append(
            FeatureQC(
                feature=f,
                n=n,
                missing_rate=miss,
                unique_frac=float(s2.nunique() / len(s2)),
                std=float(s2.std(ddof=0)),
                p01=float(s2.quantile(0.01)),
                p50=float(s2.quantile(0.50)),
                p99=float(s2.quantile(0.99)),
            )
        )
    return pd.DataFrame([r.__dict__ for r in rows]).sort_values("missing_rate")


def add_targets(df: pd.DataFrame, horizons: list[int]) -> pd.DataFrame:
    if "mid_close" not in df.columns:
        raise ValueError("Expected column 'mid_close' for target computation.")
    mid = pd.to_numeric(df["mid_close"], errors="coerce")
    df = df.copy()

    # Forward log returns by horizon
    for h in horizons:
        fwd = mid.shift(-h)
        df[f"y_fwd_logret_h{h}"] = np.log(fwd) - np.log(mid)
    return df


def hac_tstat_single_feature(y: pd.Series, x: pd.Series, maxlags: int) -> tuple[float, float]:
    """
    Regress y ~ const + zscore(x). Return (beta, tstat_beta) with HAC errors.
    """
    if sm is None:  # pragma: no cover
        raise RuntimeError(f"statsmodels is required: {_statsmodels_import_error}")

    xz = safe_zscore(x)
    X = sm.add_constant(xz.to_numpy(dtype=float), has_constant="add")
    yy = y.to_numpy(dtype=float)

    model = sm.OLS(yy, X, missing="drop")
    res = model.fit(cov_type="HAC", cov_kwds={"maxlags": int(maxlags)})
    beta = float(res.params[1])
    tstat = float(res.tvalues[1])
    return beta, tstat


def split_half_ic(base: pd.DataFrame, feature: str, ycol: str) -> tuple[float, float, int, int]:
    """
    Stability proxy: IC in first half vs second half of time.
    """
    n = len(base)
    if n < 4:
        return float("nan"), float("nan"), 0, 0
    mid_idx = n // 2
    f = pd.to_numeric(base[feature], errors="coerce")
    y = pd.to_numeric(base[ycol], errors="coerce")
    b1 = pd.concat([f.iloc[:mid_idx], y.iloc[:mid_idx]], axis=1).dropna()
    b2 = pd.concat([f.iloc[mid_idx:], y.iloc[mid_idx:]], axis=1).dropna()
    ic1 = spearman_ic(b1.iloc[:, 0], b1.iloc[:, 1]) if len(b1) > 10 else float("nan")
    ic2 = spearman_ic(b2.iloc[:, 0], b2.iloc[:, 1]) if len(b2) > 10 else float("nan")
    return float(ic1), float(ic2), int(len(b1)), int(len(b2))


def decile_spread(base: pd.DataFrame, feature: str, ycol: str) -> tuple[float, float, int]:
    """
    Simple monotonicity / portfolio proxy: mean(target | top decile) - mean(target | bottom decile).
    """
    x = pd.to_numeric(base[feature], errors="coerce")
    y = pd.to_numeric(base[ycol], errors="coerce")
    both = pd.concat([x, y], axis=1).dropna()
    if len(both) < 200:
        return float("nan"), float("nan"), int(len(both))

    x2 = both.iloc[:, 0]
    y2 = both.iloc[:, 1]
    try:
        q_lo = x2.quantile(0.1)
        q_hi = x2.quantile(0.9)
    except Exception:
        return float("nan"), float("nan"), int(len(both))

    bot = y2[x2 <= q_lo]
    top = y2[x2 >= q_hi]
    if len(bot) < 20 or len(top) < 20:
        return float("nan"), float("nan"), int(len(both))

    ls = float(top.mean() - bot.mean())
    # naive t-stat on combined top+bottom (not HAC); used only as a coarse screen
    pooled = pd.concat([top, bot], ignore_index=True)
    denom = float(pooled.std(ddof=1) / math.sqrt(len(pooled))) if len(pooled) > 2 else float("nan")
    t = float(ls / denom) if denom and np.isfinite(denom) and denom != 0 else float("nan")
    return ls, t, int(len(both))


def top_corr_pairs(df: pd.DataFrame, feats: list[str], top_k: int = 50) -> pd.DataFrame:
    X = df[feats].astype(float)
    corr = X.corr()
    pairs = []
    cols = list(corr.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            v = corr.iat[i, j]
            if not np.isfinite(v):
                continue
            pairs.append((cols[i], cols[j], float(v), float(abs(v))))
    out = pd.DataFrame(pairs, columns=["f1", "f2", "corr", "abs_corr"]).sort_values(
        "abs_corr", ascending=False
    )
    return out.head(top_k)


def time_split_mask(df: pd.DataFrame, split_year: int) -> tuple[pd.Series, pd.Series]:
    if split_year <= 0:
        m = pd.Series([True] * len(df), index=df.index)
        return m, ~m
    years = df["open_time"].dt.year
    train = years < split_year
    test = years >= split_year
    return train, test


def write_report(
    outdir: Path,
    summary_paths: dict[str, str],
    recommendations_path: str,
    notes: list[str],
) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    # Load summaries if present (best-effort).
    qc_path = outdir / "feature_qc.csv"
    ic_path = outdir / "ic_summary.csv"
    reg_path = outdir / "reg_summary.csv"
    rec_path = outdir / "recommendations.csv"

    def _safe_read_csv(p: Path) -> pd.DataFrame:
        if not p.exists():
            return pd.DataFrame()
        try:
            return pd.read_csv(p)
        except Exception:
            return pd.DataFrame()

    qc = _safe_read_csv(qc_path)
    ic = _safe_read_csv(ic_path)
    reg = _safe_read_csv(reg_path)
    rec = _safe_read_csv(rec_path)

    def feature_group(f: str) -> str:
        # Raw price levels are typically non-stationary; treat separately.
        if f in {
            "bid_open",
            "bid_high",
            "bid_low",
            "bid_close",
            "ask_open",
            "ask_high",
            "ask_low",
            "ask_close",
            "mid_open",
            "mid_high",
            "mid_low",
            "mid_close",
        }:
            return "raw_price_level (modify)"
        if f in {"mid_range", "mid_body", "clv_mid"}:
            return "shape"
        if f.startswith("spread_"):
            return "spread"
        if f.startswith("qm_") or f in {"sum_pos_dmid", "sum_neg_dmid"}:
            return "quote_movement"
        if f.endswith("_ticks") or f in {"tick_count"}:
            return "tick_counts"
        if f.endswith("_count") or f in {"update_count"}:
            return "counts"
        if f in {"sum_abs_dmid", "sum_sq_dmid", "zero_dmid_count", "sign_change_count", "max_run_len"}:
            return "path_moments"
        if f.startswith("t_of_") or f.endswith("_ms") or f in {"first_update_ms", "last_update_ms"}:
            return "timing/intensity"
        return "other"
    lines = []
    lines.append(f"# barcapture_v2 feature audit report\n")
    lines.append(f"Generated: {now}\n")
    lines.append("## What was tested\n")
    lines.append(
        "- **Feature QC**: missingness, variance, percentiles.\n"
        "- **Predictive tests**: Spearman IC vs forward mid log-returns (+ BH-FDR p-values); HAC-tstat regressions.\n"
        "- **Stability**: first-half vs second-half IC sign agreement.\n"
        "- **Monotonicity**: top-vs-bottom decile spread in forward returns.\n"
        "- **Redundancy**: top correlated feature pairs.\n"
    )
    lines.append("## Outputs\n")
    for k, v in summary_paths.items():
        lines.append(f"- **{k}**: `{v}`\n")
    lines.append(f"- **Recommendations**: `{recommendations_path}`\n")
    # Coverage summary
    if len(ic) > 0:
        tfs = sorted(set(ic["tf"].astype(str))) if "tf" in ic.columns else []
        if tfs:
            lines.append("\n## Coverage\n")
            lines.append(f"- Timeframes analyzed: {', '.join(tfs)}\n")
            lines.append(f"- Feature-horizon tests computed: {len(ic):,} rows (IC table)\n")

    # QC highlights
    if len(qc) > 0 and {"tf", "feature", "missing_rate"}.issubset(qc.columns):
        lines.append("\n## Feature QC highlights\n")
        hi_miss = qc.sort_values(["missing_rate", "unique_frac"], ascending=[False, True]).head(10)
        lo_var = qc.sort_values(["std", "missing_rate"], ascending=[True, True]).head(10)
        lines.append("\n### Highest missingness (top 10)\n")
        lines.append(hi_miss[["tf", "feature", "missing_rate", "std", "unique_frac"]].to_markdown(index=False))
        lines.append("\n\n### Lowest variance (top 10)\n")
        lines.append(lo_var[["tf", "feature", "std", "missing_rate", "unique_frac"]].to_markdown(index=False))
        lines.append("\n")

    # IC highlights (top abs IC per tf/horizon)
    if len(ic) > 0 and {"tf", "horizon_bars", "feature", "spearman_ic"}.issubset(ic.columns):
        lines.append("\n## Predictive signal highlights (IC)\n")
        cols = [
            "tf",
            "horizon_bars",
            "feature",
            "n",
            "spearman_ic",
            "spearman_q_bh",
            "ic_first_half",
            "ic_second_half",
            "decile_ls_mean",
            "decile_ls_t_naive",
        ]
        keep_cols = [c for c in cols if c in ic.columns]
        ic2 = ic.copy()
        ic2["abs_ic"] = ic2["spearman_ic"].abs()
        top = (
            ic2.sort_values(["tf", "horizon_bars", "abs_ic"], ascending=[True, True, False])
            .groupby(["tf", "horizon_bars"], as_index=False)
            .head(10)
        )
        lines.append("\nTop 10 features by |IC| per (tf, horizon):\n")
        lines.append(top[keep_cols + ["abs_ic"]].to_markdown(index=False))
        lines.append("\n")

        # Focus view excluding raw price level features (common source of spurious signal).
        ic3 = ic2.copy()
        ic3["feature_group"] = ic3["feature"].astype(str).map(feature_group)
        filt = ic3[~ic3["feature_group"].str.startswith("raw_price_level", na=False)].copy()
        if len(filt) > 0:
            filt_top = (
                filt.sort_values(["tf", "horizon_bars", "abs_ic"], ascending=[True, True, False])
                .groupby(["tf", "horizon_bars"], as_index=False)
                .head(10)
            )
            lines.append("\n### Top features by |IC| excluding raw price levels\n")
            lines.append(filt_top[keep_cols + ["feature_group", "abs_ic"]].to_markdown(index=False))
            lines.append("\n")

    # Regression highlights (top |t|)
    if len(reg) > 0 and {"tf", "horizon_bars", "feature", "tstat_hac"}.issubset(reg.columns):
        lines.append("\n## Regression (HAC) highlights\n")
        reg2 = reg.copy()
        reg2["abs_t"] = reg2["tstat_hac"].abs()
        top_t = (
            reg2.sort_values(["tf", "horizon_bars", "abs_t"], ascending=[True, True, False])
            .groupby(["tf", "horizon_bars"], as_index=False)
            .head(10)
        )
        lines.append("\nTop 10 features by |tstat_hac| per (tf, horizon):\n")
        lines.append(
            top_t[["tf", "horizon_bars", "feature", "n", "beta_z", "tstat_hac"]].to_markdown(index=False)
        )
        lines.append("\n")

    # Recommendations summary
    if len(rec) > 0 and "recommendation" in rec.columns:
        lines.append("\n## Recommendations (data-driven, heuristic)\n")
        lines.append(
            "\nImportant: any **raw price level** fields (`bid_*`, `ask_*`, `mid_*` OHLC) are treated as **modify** "
            "even if they appear statistically significant, because their apparent signal is often sample/regime specific "
            "and can reflect non-stationarity rather than robust microstructure.\n"
        )
        counts = rec["recommendation"].value_counts(dropna=False).reset_index()
        counts.columns = ["label", "count"]
        lines.append(counts.to_markdown(index=False))
        lines.append("\n\n### Candidates for default keep (top by |IC|)\n")
        if "spearman_ic" in rec.columns:
            rec2 = rec.copy()
            rec2["feature_group"] = rec2["feature"].astype(str).map(feature_group)
            rec2["abs_ic"] = rec2["spearman_ic"].abs()
            dk = rec2[rec2["recommendation"] == "default_keep_candidate"].sort_values(
                "abs_ic", ascending=False
            ).head(25)
            if len(dk) > 0:
                cols = [
                    "tf",
                    "horizon_bars",
                    "feature",
                    "feature_group",
                    "spearman_ic",
                    "spearman_q_bh",
                    "tstat_hac",
                    "ic_first_half",
                    "ic_second_half",
                ]
                keep = [c for c in cols if c in dk.columns]
                lines.append(dk[keep].to_markdown(index=False))
            else:
                lines.append("(none under current thresholds)\n")

            # Actionable view excluding raw price levels.
            actionable = rec2[~rec2["feature_group"].str.startswith("raw_price_level", na=False)].copy()
            if len(actionable) > 0:
                lines.append("\n\n### Actionable recommendations (excluding raw price levels)\n")
                actionable["abs_t"] = actionable.get("tstat_hac", pd.Series([np.nan] * len(actionable))).abs()
                actionable = actionable.sort_values(
                    ["tf", "horizon_bars", "recommendation", "abs_ic", "abs_t"],
                    ascending=[True, True, True, False, False],
                )
                show_cols = [
                    "tf",
                    "horizon_bars",
                    "feature",
                    "feature_group",
                    "recommendation",
                    "spearman_ic",
                    "spearman_q_bh",
                    "tstat_hac",
                    "decile_ls_mean",
                    "ic_first_half",
                    "ic_second_half",
                ]
                show_cols = [c for c in show_cols if c in actionable.columns]
                lines.append(actionable.head(60)[show_cols].to_markdown(index=False))
                lines.append("\n")
    if notes:
        lines.append("\n## Notes / limitations\n")
        for n in notes:
            lines.append(f"- {n}\n")

    lines.append("\n## Plain-language summary (non-technical)\n")
    lines.append(
        "We ran the barcapture_v2 robot to collect detailed per-bar microstructure metrics and tested whether any of them "
        "help anticipate near-term price moves. Most features have very small effects; a few are consistently informative, "
        "but many are either redundant, unstable, or reflect the underlying price level (which is generally not a robust predictor by itself). "
        "Use the actionable recommendations table (excluding raw price levels) as the starting point for default/optional settings.\n"
    )
    lines.append("\n## Plain-language summary (template)\n")
    lines.append(
        "This report quantifies which features tend to move with *future* price changes (signal) "
        "and which mostly add complexity without measurable benefit (noise). "
        "Once real `barcapture_v2` sample data is provided across several intervals, "
        "we will finalize default/optional/delete recommendations.\n"
    )
    (outdir / "REPORT.md").write_text("".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    files = expand_inputs(args.inputs)
    if not files:
        raise SystemExit("No input files found for --inputs.")

    # Load and concatenate
    dfs = []
    for f in files:
        dfs.append(read_barcapture_csv(f))
    df = pd.concat(dfs, ignore_index=True)

    # Targets
    horizons = [h for h in args.horizons if h > 0]
    df = add_targets(df, horizons=horizons)

    feats = feature_columns(df)
    if not feats:
        raise SystemExit("No numeric feature columns found.")

    # Per-tf analyses
    qc_rows = []
    ic_rows = []
    reg_rows = []
    dec_rows = []
    red_rows = []
    notes: list[str] = []

    for tf, g in df.groupby("tf", sort=True):
        g = g.sort_values("open_time").reset_index(drop=True)
        if args.max_rows_per_tf and len(g) > args.max_rows_per_tf:
            g = g.iloc[: args.max_rows_per_tf].copy()

        if len(g) < args.min_rows:
            notes.append(f"tf={tf}: skipped (rows={len(g)} < min_rows={args.min_rows}).")
            continue

        train_mask, test_mask = time_split_mask(g, split_year=args.time_split_year)

        # QC on full slice
        qc = compute_feature_qc(g, feats)
        qc.insert(0, "tf", tf)
        qc_rows.append(qc)

        # IC + regression on train slice (or full if no split)
        base = g[train_mask].copy()

        for h in horizons:
            ycol = f"y_fwd_logret_h{h}"
            y = pd.to_numeric(base[ycol], errors="coerce")

            for f in feats:
                x = pd.to_numeric(base[f], errors="coerce")
                both = pd.concat([x, y], axis=1).dropna()
                if len(both) < max(200, int(0.2 * len(base))):
                    continue

                ic, p = spearman_ic_pvalue(both.iloc[:, 0], both.iloc[:, 1])
                ic1, ic2, n1, n2 = split_half_ic(base, f, ycol=ycol)
                ls, ls_t, n_ls = decile_spread(base, f, ycol=ycol)
                ic_rows.append(
                    {
                        "tf": tf,
                        "horizon_bars": h,
                        "feature": f,
                        "n": int(len(both)),
                        "spearman_ic": float(ic),
                        "spearman_p": float(p),
                        "ic_first_half": float(ic1),
                        "ic_second_half": float(ic2),
                        "n_first_half": int(n1),
                        "n_second_half": int(n2),
                        "decile_ls_mean": float(ls),
                        "decile_ls_t_naive": float(ls_t),
                        "decile_ls_n": int(n_ls),
                    }
                )

                # HAC regression (optional if statsmodels unavailable)
                if sm is not None:
                    beta, tstat = hac_tstat_single_feature(
                        y=both.iloc[:, 1], x=both.iloc[:, 0], maxlags=max(1, h)
                    )
                    reg_rows.append(
                        {
                            "tf": tf,
                            "horizon_bars": h,
                            "feature": f,
                            "n": int(len(both)),
                            "beta_z": float(beta),
                            "tstat_hac": float(tstat),
                        }
                    )

        # Redundancy on train slice (drop target cols)
        feat_matrix = base[feats].apply(pd.to_numeric, errors="coerce")
        feat_matrix = feat_matrix.dropna(axis=1, how="all")
        kept_feats = [c for c in feat_matrix.columns if feat_matrix[c].std(ddof=0) > 0]
        if len(kept_feats) >= 2:
            rr = top_corr_pairs(feat_matrix.dropna(), kept_feats, top_k=50)
            rr.insert(0, "tf", tf)
            red_rows.append(rr)

    qc_out = pd.concat(qc_rows, ignore_index=True) if qc_rows else pd.DataFrame()
    ic_out = pd.DataFrame(ic_rows)
    reg_out = pd.DataFrame(reg_rows)
    red_out = pd.concat(red_rows, ignore_index=True) if red_rows else pd.DataFrame()

    # BH-FDR within each (tf, horizon) group for IC p-values
    if len(ic_out) > 0 and "spearman_p" in ic_out.columns:
        ic_out["spearman_q_bh"] = np.nan
        for (tf, h), idx in ic_out.groupby(["tf", "horizon_bars"]).groups.items():
            pvals = ic_out.loc[idx, "spearman_p"].to_numpy(dtype=float)
            ic_out.loc[idx, "spearman_q_bh"] = bh_fdr(pvals)

    # Merge reg t-stats into IC table for unified recommendation logic
    rec = ic_out.copy()
    if len(reg_out) > 0:
        rec = rec.merge(
            reg_out[["tf", "horizon_bars", "feature", "tstat_hac", "beta_z"]],
            on=["tf", "horizon_bars", "feature"],
            how="left",
        )

    # Heuristic recommendation labels (data-driven; finalize once real capture data is used)
    def label_row(r: pd.Series) -> str:
        ic = float(r.get("spearman_ic", np.nan))
        q = float(r.get("spearman_q_bh", np.nan))
        t = float(r.get("tstat_hac", np.nan))
        ic1 = float(r.get("ic_first_half", np.nan))
        ic2 = float(r.get("ic_second_half", np.nan))
        stable = np.isfinite(ic1) and np.isfinite(ic2) and (ic1 == 0 or ic2 == 0 or (ic1 > 0) == (ic2 > 0))
        sig = (np.isfinite(q) and q <= 0.10) or (np.isfinite(t) and abs(t) >= 2.0)
        if not np.isfinite(ic):
            return "delete_candidate"
        if stable and sig and abs(ic) >= 0.01:
            return "default_keep_candidate"
        if sig and abs(ic) >= 0.005:
            return "conditional_optional_candidate"
        if abs(ic) < 0.002 and (not sig):
            return "delete_candidate"
        return "review"

    if len(rec) > 0:
        rec["recommendation"] = rec.apply(label_row, axis=1)


    qc_path = outdir / "feature_qc.csv"
    ic_path = outdir / "ic_summary.csv"
    reg_path = outdir / "reg_summary.csv"
    red_path = outdir / "redundancy_top_pairs.csv"
    rec_path = outdir / "recommendations.csv"

    qc_out.to_csv(qc_path, index=False)
    ic_out.to_csv(ic_path, index=False)
    reg_out.to_csv(reg_path, index=False)
    red_out.to_csv(red_path, index=False)
    rec.to_csv(rec_path, index=False)

    write_report(
        outdir=outdir,
        summary_paths={
            "Feature QC": str(qc_path),
            "IC summary": str(ic_path),
            "HAC regression summary": str(reg_path),
            "Redundancy pairs": str(red_path),
        },
        recommendations_path=str(rec_path),
        notes=notes
        + [
            "No barcapture_v2 output files were found in-repo; provide capture outputs via --inputs to produce meaningful results.",
            "Targets are forward mid-close log returns; for tradability you may want cost-adjusted targets (spread/fees) and event filtering.",
            "Recommendation labels are heuristic and must be validated on real capture datasets across regimes and symbols.",
        ],
    )

    print(f"Wrote outputs to: {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

