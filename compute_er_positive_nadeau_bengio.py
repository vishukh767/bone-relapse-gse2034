#!/usr/bin/env python3
"""
compute_er_positive_nadeau_bengio.py

Computes Nadeau-Bengio (2003) corrected resampled t-tests comparing the
CD44 mean z-score baseline against each retrained 22,283-probe classifier
within the ER-positive subgroup (N = 186; 57 bone relapses, 129 controls)
across identical 15 outer splits (3 seeds x 5 folds; n_train = 148-149,
n_test = 37-38; mean n_test/n_train = 0.25, df = 14).
"""

import io
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

BASE_DIR = Path(__file__).resolve().parent


def main():
    lines = (BASE_DIR / "er_positive_subgroup_and_thresholds.csv").read_text(encoding="utf-8").splitlines()
    sec2_idx = next(i for i, line in enumerate(lines) if "SECTION 2" in line)
    sec2_text = "\n".join(line for line in lines[sec2_idx + 1:] if line.strip() and not line.startswith("#"))
    df_folds = pd.read_csv(io.StringIO(sec2_text))

    cd44 = df_folds[df_folds["model"] == "CD44"].sort_values(["seed", "fold"])["auc"].values
    k_folds = len(cd44)
    ratio = 0.25  # 5-fold stratified CV on N = 186 (n_test = 37-38, n_train = 148-149; mean ratio = 37.2 / 148.8)
    cf = (1.0 / k_folds) + ratio

    specs = [
        ("RF", "Random Forest (22,283 probes)"),
        ("LogReg", "Elastic-Net Logistic Reg. (22,283 probes)"),
        ("SVM", "RBF Support Vector Machine (22,283 probes)"),
    ]
    rows = []
    for model_key, label in specs:
        mv = df_folds[df_folds["model"] == model_key].sort_values(["seed", "fold"])["auc"].values
        diff = cd44 - mv
        mean_d = float(diff.mean())
        sd_d = float(diff.std(ddof=1))
        se_nb = float(np.sqrt(cf * float(diff.var(ddof=1))))
        t_stat = mean_d / se_nb
        p_val = float(2.0 * stats.t.sf(abs(t_stat), df=k_folds - 1))
        rows.append({
            "comparison": f"CD44 Mean Baseline vs. {label}",
            "model_key": model_key,
            "cd44_auc_mean": round(float(cd44.mean()), 6),
            "model_auc_mean": round(float(mv.mean()), 6),
            "mean_diff": round(mean_d, 6),
            "diff_sd": round(sd_d, 6),
            "correction_factor": round(cf, 6),
            "se_nb": round(se_nb, 6),
            "t_stat": round(t_stat, 4),
            "df": k_folds - 1,
            "p_val": round(p_val, 6),
            "display_str": f"t = {t_stat:.3f}, p = {p_val:.3f}",
        })

    out_df = pd.DataFrame(rows)
    out_path = BASE_DIR / "nadeau_bengio_er_positive.csv"
    out_df.to_csv(out_path, index=False)
    print(f"[+] Saved {out_path}")
    print(out_df[["comparison", "mean_diff", "t_stat", "p_val", "display_str"]].to_string(index=False))


if __name__ == "__main__":
    main()
