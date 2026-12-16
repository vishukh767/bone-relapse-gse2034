#!/usr/bin/env python3
"""
run_calibration_and_dca.py

Item 4: Probability calibration and Vickers & Elkin (2006) decision-curve
analysis (DCA) for the four frozen probabilistic models (RF, Elastic-Net LogReg,
RBF-SVM, and Single-probe CD44 baseline) on external validation cohort GSE12276
(Primary N=121 [102 bone vs 19 local-only]; Secondary N=192 [102 bone vs 90 non-bone]).

Note: score_CD44_negz is an unbounded within-cohort z-score (not a calibrated
probability) and is explicitly excluded from probability calibration and DCA.
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit

BASE_DIR = Path(__file__).resolve().parent

MODELS = [
    ("RF", "Random Forest (frozen)", "prob_RF", "#2B5C8F", "-o"),
    ("LogReg", "Elastic-Net LogReg (frozen)", "prob_LogReg", "#7570B3", "-s"),
    ("SVM", "RBF-SVM (frozen)", "prob_SVM", "#E7298A", "-^"),
    ("InFoldSingle", "Single-probe CD44 (209835_x_at)", "prob_SingleProbe", "#D95F02", "-D"),
]


def logistic_calibration_mle(y: np.ndarray, p: np.ndarray):
    """
    Compute unpenalized logistic calibration-in-the-large (alpha with offset logit(p))
    and calibration slope (alpha_slope, beta) via scipy.optimize.minimize.
    Clips probabilities to [1e-6, 1 - 1e-6] before taking logit.
    """
    p_clip = np.clip(p, 1e-6, 1.0 - 1e-6)
    lp = np.log(p_clip / (1.0 - p_clip))

    def nll_citl(params):
        a = params[0]
        z = a + lp
        return float(np.sum(np.logaddexp(0.0, z) - y * z))

    def grad_citl(params):
        a = params[0]
        q = expit(a + lp)
        return np.array([float(np.sum(q - y))])

    res_citl = minimize(
        nll_citl,
        x0=np.array([0.0]),
        jac=grad_citl,
        method="BFGS",
        options={"gtol": 1e-8},
    )
    if np.linalg.norm(res_citl.jac) > 1e-5:
        raise RuntimeError(f"CITL optimization did not converge: grad={res_citl.jac}, {res_citl.message}")
    alpha_citl = float(res_citl.x[0])

    def nll_slope(params):
        a, b = params
        z = a + b * lp
        return float(np.sum(np.logaddexp(0.0, z) - y * z))

    def grad_slope(params):
        a, b = params
        q = expit(a + b * lp)
        r = q - y
        return np.array([float(np.sum(r)), float(np.sum(r * lp))])

    res_slope = minimize(
        nll_slope,
        x0=np.array([0.0, 1.0]),
        jac=grad_slope,
        method="BFGS",
        options={"gtol": 1e-8},
    )
    if np.linalg.norm(res_slope.jac) > 1e-5:
        raise RuntimeError(f"Calibration slope optimization did not converge: grad={res_slope.jac}, {res_slope.message}")
    alpha_slope = float(res_slope.x[0])
    beta_slope = float(res_slope.x[1])
    return alpha_citl, alpha_slope, beta_slope


def wilson_ci(k: int, n: int, z: float = 1.959963984540054):
    """95% Wilson score interval for binomial proportion."""
    if n == 0:
        return np.nan, np.nan
    phat = k / n
    denom = 1.0 + z * z / n
    center = (phat + z * z / (2.0 * n)) / denom
    half = (z * np.sqrt((phat * (1.0 - phat) + z * z / (4.0 * n)) / n)) / denom
    return float(max(0.0, center - half)), float(min(1.0, center + half))


def compute_calibration(df_slice: pd.DataFrame, contrast_type: str, n_bins: int):
    y = df_slice["y_true"].values.astype(int)
    n_total = len(y)
    n_bone = int(y.sum())
    obs_prev = float(np.mean(y))

    summary_rows = []
    bin_rows = []

    for model_key, model_label, col, _, _ in MODELS:
        p = df_slice[col].values.astype(float)
        pred_mean = float(np.mean(p))
        brier = float(np.mean((p - y) ** 2))
        alpha_citl, alpha_slope, beta_slope = logistic_calibration_mle(y, p)

        # Quantile bins (use rank tie-breaking only if duplicates would drop bins)
        try:
            bin_codes = pd.qcut(p, q=n_bins, labels=False, duplicates="raise")
        except ValueError:
            bin_codes = pd.qcut(pd.Series(p).rank(method="first"), q=n_bins, labels=False)
        bin_codes = np.asarray(bin_codes, dtype=int)

        ece = 0.0
        temp_bins = []
        for b in range(n_bins):
            mask = bin_codes == b
            n_b = int(np.sum(mask))
            if n_b == 0:
                continue
            k_b = int(np.sum(y[mask]))
            p_b = float(np.mean(p[mask]))
            o_b = float(np.mean(y[mask]))
            ci_lo, ci_hi = wilson_ci(k_b, n_b)
            ece += (n_b / n_total) * abs(o_b - p_b)
            temp_bins.append((b, n_b, p_b, o_b, ci_lo, ci_hi))

        summary_rows.append({
            "cohort": "GSE12276",
            "contrast_type": contrast_type,
            "model_key": model_key,
            "model_label": model_label,
            "row_type": "summary",
            "n_total": n_total,
            "n_bone": n_bone,
            "obs_prevalence": obs_prev,
            "pred_mean": pred_mean,
            "brier_score": brier,
            "cal_intercept_alpha": alpha_citl,
            "cal_slope_alpha": alpha_slope,
            "cal_slope_beta": beta_slope,
            "ece": float(ece),
            "n_bins": n_bins,
            "bin_idx": "ALL",
            "bin_n": n_total,
            "bin_pred_mean": pred_mean,
            "bin_obs_rate": obs_prev,
            "bin_obs_ci_lo": wilson_ci(n_bone, n_total)[0],
            "bin_obs_ci_hi": wilson_ci(n_bone, n_total)[1],
        })

        for b, n_b, p_b, o_b, ci_lo, ci_hi in temp_bins:
            bin_rows.append({
                "cohort": "GSE12276",
                "contrast_type": contrast_type,
                "model_key": model_key,
                "model_label": model_label,
                "row_type": "bin",
                "n_total": n_total,
                "n_bone": n_bone,
                "obs_prevalence": obs_prev,
                "pred_mean": pred_mean,
                "brier_score": brier,
                "cal_intercept_alpha": alpha_citl,
                "cal_slope_alpha": alpha_slope,
                "cal_slope_beta": beta_slope,
                "ece": float(ece),
                "n_bins": n_bins,
                "bin_idx": b,
                "bin_n": n_b,
                "bin_pred_mean": p_b,
                "bin_obs_rate": o_b,
                "bin_obs_ci_lo": ci_lo,
                "bin_obs_ci_hi": ci_hi,
            })

    return summary_rows, bin_rows


def compute_dca(df_slice: pd.DataFrame, contrast_type: str):
    y = df_slice["y_true"].values.astype(int)
    n_total = len(y)
    n_bone = int(y.sum())
    prev = float(np.mean(y))
    thresholds = np.round(np.arange(0.05, 0.951, 0.01), 2)

    rows = []
    for p_t in thresholds:
        odds = p_t / (1.0 - p_t)
        treat_all_nb = prev - (1.0 - prev) * odds
        treat_none_nb = 0.0
        best_default_nb = max(treat_all_nb, treat_none_nb)

        for model_key, model_label, col, _, _ in MODELS:
            p = df_slice[col].values.astype(float)
            pred_pos = p >= p_t
            tp = int(np.sum(pred_pos & (y == 1)))
            fp = int(np.sum(pred_pos & (y == 0)))
            nb = (tp / n_total) - (fp / n_total) * odds
            rows.append({
                "cohort": "GSE12276",
                "contrast_type": contrast_type,
                "n_total": n_total,
                "n_bone": n_bone,
                "prevalence": prev,
                "threshold_pt": float(p_t),
                "model_key": model_key,
                "model_label": model_label,
                "tp": tp,
                "fp": fp,
                "net_benefit": float(nb),
                "treat_all_nb": float(treat_all_nb),
                "treat_none_nb": float(treat_none_nb),
                "best_default_nb": float(best_default_nb),
                "delta_vs_best_default": float(nb - best_default_nb),
            })
    return rows


def plot_figure4(df_cal: pd.DataFrame, df_dca: pd.DataFrame, out_png: Path):
    fig, axes = plt.subplots(2, 2, figsize=(12.6, 10.2), dpi=350)
    (ax_a, ax_b), (ax_c, ax_d) = axes

    panel_cal_cfg = [
        (ax_a, "Primary", "A. Calibration: GSE12276 Primary (N = 121; 5 quantile bins)"),
        (ax_b, "Secondary", "B. Calibration: GSE12276 Secondary (N = 192; 10 quantile bins)"),
    ]

    for ax, contrast, title in panel_cal_cfg:
        ax.plot([0, 1], [0, 1], ls="--", color="#555555", lw=1.2, label="Ideal calibration (y = x)", zorder=1)
        sub_sum = df_cal[(df_cal["contrast_type"] == contrast) & (df_cal["row_type"] == "summary")].set_index("model_key")
        sub_bin = df_cal[(df_cal["contrast_type"] == contrast) & (df_cal["row_type"] == "bin")]
        obs_prev = float(sub_sum["obs_prevalence"].iloc[0])
        ax.axhline(obs_prev, ls=":", color="#888888", lw=1.0, label=f"Observed prevalence ({obs_prev:.3f})", zorder=1)

        for model_key, model_label, _, color, fmt in MODELS:
            b_df = sub_bin[sub_bin["model_key"] == model_key].sort_values("bin_idx")
            s_row = sub_sum.loc[model_key]
            x = b_df["bin_pred_mean"].values
            y_obs = b_df["bin_obs_rate"].values
            yerr_lo = np.maximum(0.0, y_obs - b_df["bin_obs_ci_lo"].values)
            yerr_hi = np.maximum(0.0, b_df["bin_obs_ci_hi"].values - y_obs)
            marker = fmt.replace("-", "")
            lbl = (
                f"{model_label.split(' (')[0]} "
                f"(\u03b1={s_row['cal_intercept_alpha']:+.2f}, "
                f"\u03b2={s_row['cal_slope_beta']:.2f}, "
                f"ECE={s_row['ece']:.3f})"
            )
            ax.errorbar(
                x, y_obs, yerr=[yerr_lo, yerr_hi],
                fmt=f"{marker}-", color=color, ecolor=color,
                lw=1.7, elinewidth=1.0, capsize=2.5, markersize=4.8,
                alpha=0.92, label=lbl, zorder=3,
            )

        ax.set_xlim(-0.02, 1.02)
        ax.set_ylim(-0.02, 1.05)
        ax.set_xlabel("Mean Predicted Bone-Relapse Probability", fontsize=9.8)
        ax.set_ylabel("Observed Bone-Relapse Proportion (95% Wilson CI)", fontsize=9.8)
        ax.set_title(title, fontsize=10.3, fontweight="bold", loc="left", pad=8)
        ax.legend(loc="lower right", fontsize=7.6, frameon=True, framealpha=0.92, edgecolor="#CCCCCC")
        ax.grid(True, ls=":", alpha=0.45)

    panel_dca_cfg = [
        (ax_c, "Primary", "C. Decision-Curve Analysis: GSE12276 Primary (N = 121)", (-0.15, 0.90)),
        (ax_d, "Secondary", "D. Decision-Curve Analysis: GSE12276 Secondary (N = 192)", (-0.12, 0.58)),
    ]

    for ax, contrast, title, ylim in panel_dca_cfg:
        sub = df_dca[df_dca["contrast_type"] == contrast]
        pts = sub[sub["model_key"] == "RF"]["threshold_pt"].values
        treat_all = sub[sub["model_key"] == "RF"]["treat_all_nb"].values
        treat_none = sub[sub["model_key"] == "RF"]["treat_none_nb"].values

        ax.plot(pts, treat_all, ls="--", color="#444444", lw=1.4, label="Treat All", zorder=2)
        ax.plot(pts, treat_none, ls="-", color="#000000", lw=1.2, label="Treat None (NB = 0)", zorder=2)

        for model_key, model_label, _, color, _ in MODELS:
            m_df = sub[sub["model_key"] == model_key].sort_values("threshold_pt")
            ax.plot(
                m_df["threshold_pt"].values,
                m_df["net_benefit"].values,
                color=color, lw=1.9, alpha=0.95,
                label=model_label.split(" (")[0], zorder=3,
            )

        ax.set_xlim(0.05, 0.95)
        ax.set_ylim(*ylim)
        ax.set_xlabel("Threshold Probability ($p_t$)", fontsize=9.8)
        ax.set_ylabel("Net Benefit", fontsize=9.8)
        ax.set_title(title, fontsize=10.3, fontweight="bold", loc="left", pad=8)
        ax.legend(loc="upper right", fontsize=8.0, frameon=True, framealpha=0.92, edgecolor="#CCCCCC")
        ax.grid(True, ls=":", alpha=0.45)

    for ax in axes.flat:
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.tick_params(labelsize=8.8)

    plt.tight_layout(pad=1.6)
    plt.savefig(out_png, dpi=350, bbox_inches="tight")
    plt.close(fig)


def main():
    pred_path = BASE_DIR / "external_validation_predictions.csv"
    df_all = pd.read_csv(pred_path)
    df_gse = df_all[
        (df_all["cohort"] == "GSE12276")
        & (df_all["contrast_type"].isin(["Primary", "Secondary"]))
    ].copy()

    print("Loaded GSE12276 predictions:")
    for ct, grp in df_gse.groupby("contrast_type"):
        print(f"  {ct}: N={len(grp)}, bone={int(grp['y_true'].sum())}, control={int((grp['y_true']==0).sum())}, prev={grp['y_true'].mean():.4f}")
    print("Note: score_CD44_negz is excluded from calibration & DCA because it is an unbounded z-score, not a calibrated probability.")

    cal_rows = []
    dca_rows = []
    for contrast_type, n_bins in [("Primary", 5), ("Secondary", 10)]:
        sub = df_gse[df_gse["contrast_type"] == contrast_type].reset_index(drop=True)
        s_rows, b_rows = compute_calibration(sub, contrast_type, n_bins=n_bins)
        cal_rows.extend(s_rows)
        cal_rows.extend(b_rows)
        dca_rows.extend(compute_dca(sub, contrast_type))

    df_cal = pd.DataFrame(cal_rows)
    df_dca = pd.DataFrame(dca_rows)

    cal_out = BASE_DIR / "item4_calibration_metrics.csv"
    dca_out = BASE_DIR / "item4_dca_net_benefit.csv"
    fig_out = BASE_DIR / "figure4_calibration_dca_gse12276.png"

    df_cal.to_csv(cal_out, index=False)
    df_dca.to_csv(dca_out, index=False)
    plot_figure4(df_cal, df_dca, fig_out)

    print(f"\nSaved {cal_out} ({len(df_cal)} rows)")
    print(f"Saved {dca_out} ({len(df_dca)} rows)")
    print(f"Saved {fig_out}")

    print("\nCalibration Summary:")
    cols_show = ["contrast_type", "model_key", "obs_prevalence", "pred_mean", "brier_score", "cal_intercept_alpha", "cal_slope_beta", "ece"]
    print(df_cal[df_cal["row_type"] == "summary"][cols_show].to_string(index=False))

    print("\nDCA Net Benefit at key thresholds (0.20, 0.50, 0.70, 0.80):")
    key_dca = df_dca[df_dca["threshold_pt"].isin([0.20, 0.50, 0.70, 0.80])]
    print(key_dca[["contrast_type", "threshold_pt", "model_key", "net_benefit", "treat_all_nb", "delta_vs_best_default"]].to_string(index=False))


if __name__ == "__main__":
    main()
