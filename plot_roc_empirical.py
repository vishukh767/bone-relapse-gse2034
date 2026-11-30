#!/usr/bin/env python3
"""
plot_roc_empirical.py

Standalone reproduction script for Figure 1A (Empirical Out-of-Fold ROC Curves).
Loads raw out-of-fold predictions from repeated 5x5 nested cross-validation on GSE2034
(N=248: 69 bone relapse, 179 relapse-free; 15 folds across seeds 42, 123, 456).
Generates exact empirical step-function ROC curves directly from saved predictions
without parametric or spline smoothing.

Usage:
    python plot_roc_empirical.py
"""

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.metrics import roc_curve, roc_auc_score

def plot_empirical_roc(csv_path="oof_predictions_nested_cv.csv", output_png="figure_1a_empirical_roc.png"):
    p_csv = Path(csv_path)
    if not p_csv.exists():
        # Fallback to current directory or biotechpaper folder
        alt_p = Path(__file__).parent / "oof_predictions_nested_cv.csv"
        if alt_p.exists():
            p_csv = alt_p
        else:
            raise FileNotFoundError(f"Could not locate {csv_path}")

    print(f"Loading raw out-of-fold predictions from: {p_csv}")
    df = pd.read_csv(p_csv)
    print(f"Loaded {len(df)} sample-level predictions across seeds: {sorted(df['seed'].unique().tolist())}")

    models = [
        ('prob_RF', 'Random Forest', '#2b5c8f', 2.0),
        ('prob_LogReg', 'Elastic-Net Logistic Reg.', '#d95f02', 2.0),
        ('prob_SVM', 'RBF Support Vector Machine', '#7570b3', 2.0)
    ]

    # Compute fold-level metrics across the 15 evaluation folds
    fold_aucs = {m_col: [] for m_col, _, _, _ in models}
    for (seed, fold), grp in df.groupby(['seed', 'fold']):
        for m_col, _, _, _ in models:
            auc = roc_auc_score(grp['y_true'], grp[m_col])
            fold_aucs[m_col].append(auc)

    print("\nFold-Level Summary (Mean \u00b1 SD across 15 folds):")
    for m_col, name, _, _ in models:
        mean_auc = np.mean(fold_aucs[m_col])
        sd_auc = np.std(fold_aucs[m_col], ddof=1)
        pooled_auc = roc_auc_score(df['y_true'], df[m_col])
        print(f"  - {name:28s}: 15-Fold Mean AUC = {mean_auc:.3f} \u00b1 {sd_auc:.3f} | Pooled OOF AUC = {pooled_auc:.3f}")

    # Plot empirical ROC curves
    fig, ax = plt.subplots(figsize=(6.5, 6.0), dpi=300)

    # Diagonal chance line
    ax.plot([0, 1], [0, 1], linestyle='--', color='#7f7f7f', lw=1.2, label='Chance (AUC = 0.500)')

    for m_col, name, color, lw in models:
        fpr, tpr, _ = roc_curve(df['y_true'], df[m_col])
        mean_auc = np.mean(fold_aucs[m_col])
        sd_auc = np.std(fold_aucs[m_col], ddof=1)
        label = f"{name} (AUC = {mean_auc:.3f} \u00b1 {sd_auc:.3f})"
        ax.step(fpr, tpr, where='post', color=color, lw=lw, label=label)

    ax.set_xlim([-0.01, 1.01])
    ax.set_ylim([-0.01, 1.01])
    ax.set_xlabel('False Positive Rate (1 - Specificity)', fontsize=11, fontweight='bold', labelpad=8)
    ax.set_ylabel('True Positive Rate (Sensitivity)', fontsize=11, fontweight='bold', labelpad=8)
    ax.set_title('Figure 1A: Empirical Out-of-Fold ROC Curves\n(Repeated 5\u00d75 Nested CV on GSE2034, N = 248, 15 Folds)',
                 fontsize=11, fontweight='bold', pad=12)
    ax.grid(True, linestyle=':', alpha=0.6)
    ax.legend(loc='lower right', frameon=True, framealpha=0.92, edgecolor='#cccccc', fontsize=9.5)
    plt.tight_layout()

    out_p = Path(output_png)
    plt.savefig(out_p, dpi=300)
    plt.close()
    print(f"\nSuccessfully generated empirical ROC plot: {out_p.resolve()}")

if __name__ == '__main__':
    csv_file = sys.argv[1] if len(sys.argv) > 1 else "oof_predictions_nested_cv.csv"
    plot_empirical_roc(csv_file)
