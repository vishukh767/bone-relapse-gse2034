#!/usr/bin/env python3
"""
generate_revised_figure1.py

Generates the complete 4-panel composite Figure 1 for Computers in Biology and Medicine submission directly
from saved repository CSV outputs (zero hardcoded metrics):
- Panel A: Empirical step-function ROC curves (Random Forest, Elastic-Net, SVM, Chance)
           plotted directly from raw out-of-fold predictions (oof_predictions_nested_cv.csv).
- Panel B: "Selection Bias and Information Leakage Benchmark"
           (read from leakage_and_noise_benchmark.csv).
- Panel C: "Comparative Performance of Parsimonious Baselines"
           (read from table2_baselines_summary.csv).
- Panel D: "Feature Stability Across Cross-Validation Seeds"
           (computed directly from importance_stability_RF.csv).

Saves to figure1_composite_revised.png (300 DPI).
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.metrics import roc_curve, roc_auc_score


def build_composite_figure1():
    base_dir = Path(__file__).resolve().parent
    oof_csv = base_dir / "oof_predictions_nested_cv.csv"
    leak_csv = base_dir / "leakage_and_noise_benchmark.csv"
    t2_csv = base_dir / "table2_baselines_summary.csv"
    imp_csv = base_dir / "importance_stability_RF.csv"

    for p in [oof_csv, leak_csv, t2_csv, imp_csv]:
        if not p.exists():
            raise FileNotFoundError(f"Missing required input file: {p}")

    df_oof = pd.read_csv(oof_csv)
    df_leak = pd.read_csv(leak_csv)
    df_t2 = pd.read_csv(t2_csv).set_index("tag")
    df_imp = pd.read_csv(imp_csv)

    # Compute fold-level metrics for Panel A legend
    models_a = [
        ('prob_RF', 'Random Forest', '#2b5c8f', 2.0),
        ('prob_LogReg', 'Elastic-Net LogReg', '#d95f02', 2.0),
        ('prob_SVM', 'SVM RBF', '#7570b3', 2.0)
    ]
    fold_aucs = {m_col: [] for m_col, _, _, _ in models_a}
    for (_, _), grp in df_oof.groupby(['seed', 'fold']):
        for m_col, _, _, _ in models_a:
            fold_aucs[m_col].append(roc_auc_score(grp['y_true'], grp[m_col]))

    fig, axes = plt.subplots(2, 2, figsize=(14, 12), dpi=300)
    plt.subplots_adjust(wspace=0.30, hspace=0.32)

    # -------------------------------------------------------------------------
    # PANEL A: Empirical Out-of-Fold ROC Curves (Exact Step Function)
    # -------------------------------------------------------------------------
    ax_a = axes[0, 0]
    ax_a.plot([0, 1], [0, 1], linestyle='--', color='#555555', lw=1.1, label='Chance (AUC = 0.500)')

    for m_col, name, color, lw in models_a:
        fpr, tpr, _ = roc_curve(df_oof['y_true'], df_oof[m_col])
        mean_auc = float(np.mean(fold_aucs[m_col]))
        pooled_auc = float(roc_auc_score(df_oof['y_true'], df_oof[m_col]))
        label = f"{name} (15-fold AUC = {mean_auc:.3f}; pooled = {pooled_auc:.3f})"
        ax_a.step(fpr, tpr, where='post', color=color, lw=lw, label=label)

    ax_a.set_xlim([-0.01, 1.01])
    ax_a.set_ylim([-0.01, 1.05])
    ax_a.set_xlabel('False Positive Rate (1 - Specificity)', fontsize=12, fontweight='normal', labelpad=6)
    ax_a.set_ylabel('True Positive Rate (Sensitivity)', fontsize=12, fontweight='normal', labelpad=6)
    ax_a.set_title('A: Leakage-Free Nested CV (GSE2034)', fontsize=13, fontweight='bold', pad=10, loc='left')
    ax_a.grid(True, linestyle=':', alpha=0.6)
    ax_a.legend(loc='lower right', frameon=True, framealpha=0.94, edgecolor='#cccccc', fontsize=8.8)

    # -------------------------------------------------------------------------
    # PANEL B: Selection Bias and Information Leakage Benchmark
    # -------------------------------------------------------------------------
    ax_b = axes[0, 1]
    model_names_b = ['Elastic-Net', 'Random Forest', 'SVM (RBF)']
    cols_b = ['logreg', 'rf', 'svm']
    x = np.arange(len(model_names_b))
    width = 0.24

    real_rows = df_leak[df_leak['dataset'] == 'GSE2034 real data (p = 22,283)'].set_index('protocol')
    r_clean = real_rows.loc['Strict in-fold screening (leakage-free)']
    r_50 = real_rows.loc['Global un-nested screening (k = 50)']
    r_200 = real_rows.loc['Global un-nested screening (k = 200)']

    clean_means = [float(r_clean[f'{c}_mean']) for c in cols_b]
    clean_sds   = [float(r_clean[f'{c}_sd'])   for c in cols_b]
    l50_means   = [float(r_50[f'{c}_mean'])    for c in cols_b]
    l50_sds     = [float(r_50[f'{c}_sd'])      for c in cols_b]
    l200_means  = [float(r_200[f'{c}_mean'])   for c in cols_b]
    l200_sds    = [float(r_200[f'{c}_sd'])     for c in cols_b]

    ax_b.bar(x - width, clean_means, width, yerr=clean_sds, capsize=4,
             label='Strict In-Fold (Clean)', color='#2b5c8f', edgecolor='black', linewidth=0.8)
    ax_b.bar(x, l50_means, width, yerr=l50_sds, capsize=4,
             label='Leaky (Top 50 global)', color='#e67a33', edgecolor='black', linewidth=0.8)
    ax_b.bar(x + width, l200_means, width, yerr=l200_sds, capsize=4,
             label='Leaky (Top 200 global)', color='#d13838', edgecolor='black', linewidth=0.8)

    ax_b.axhline(0.50, linestyle='--', color='#555555', lw=1.1)
    ax_b.set_ylabel('ROC-AUC', fontsize=12, fontweight='normal', labelpad=6)
    ax_b.set_title('B: Selection Bias and Information Leakage Benchmark', fontsize=13, fontweight='bold', pad=10, loc='left')
    ax_b.set_xticks(x)
    ax_b.set_xticklabels(model_names_b, fontsize=11)
    ax_b.set_ylim([0.45, 0.96])
    ax_b.grid(True, linestyle=':', alpha=0.6, axis='y')
    ax_b.legend(loc='upper left', frameon=True, framealpha=0.92, edgecolor='#cccccc', fontsize=10.0)

    # -------------------------------------------------------------------------
    # PANEL C: Comparative Performance of Parsimonious Baselines
    # -------------------------------------------------------------------------
    ax_c = axes[1, 0]
    specs_c = [
        ('ER',           'ER Status (Clinical)',      '#7f7f7f'),
        ('InFoldSingle', 'In-Fold Best Single Probe', '#17becf'),
        ('SVM',          'SVM (22k probes)',          '#7570b3'),
        ('LogReg',       'Elastic-Net (22k probes)',  '#d95f02'),
        ('RF',           'Random Forest (22k probes)','#2b5c8f'),
        ('ER_CD44_all8', 'ER + CD44 (9 probes)',      '#9467bd'),
        ('CD44_all8',    'CD44 (All 8 probes)',       '#8c564b'),
        ('CD44_mean',    'CD44 (Mean z-score)',       '#d13838'),
    ]
    labels_c = [lbl for _, lbl, _ in specs_c]
    means_c  = [float(df_t2.loc[tag, 'auc_mean']) for tag, _, _ in specs_c]
    sds_c    = [float(df_t2.loc[tag, 'auc_sd'])   for tag, _, _ in specs_c]
    colors_c = [col for _, _, col in specs_c]

    y_pos = np.arange(len(labels_c))
    ax_c.barh(y_pos, means_c, xerr=sds_c, capsize=4,
              color=colors_c, edgecolor='black', linewidth=0.8, height=0.65)

    cd44_mean_auc = float(df_t2.loc['CD44_mean', 'auc_mean'])
    ax_c.axvline(0.50, linestyle='--', color='#555555', lw=1.1)
    ax_c.axvline(cd44_mean_auc, linestyle=':', color='#d13838', lw=1.2)
    ax_c.set_yticks(y_pos)
    ax_c.set_yticklabels(labels_c, fontsize=10.5)
    ax_c.set_xlabel('ROC-AUC', fontsize=12, fontweight='normal', labelpad=6)
    ax_c.set_xlim([0.45, 0.83])
    ax_c.set_title('C: Comparative Performance of Parsimonious Baselines', fontsize=13, fontweight='bold', pad=10, loc='left')
    ax_c.grid(True, linestyle=':', alpha=0.6, axis='x')

    # -------------------------------------------------------------------------
    # PANEL D: Feature Stability Across Cross-Validation Seeds
    # -------------------------------------------------------------------------
    ax_d = axes[1, 1]
    s42  = set(df_imp.sort_values('drop_seed42',  ascending=False).head(20)['probe'])
    s123 = set(df_imp.sort_values('drop_seed123', ascending=False).head(20)['probe'])
    s456 = set(df_imp.sort_values('drop_seed456', ascending=False).head(20)['probe'])

    pairs = [('Seed 42 vs 123', s42, s123), ('Seed 42 vs 456', s42, s456), ('Seed 123 vs 456', s123, s456)]
    labels_d = [p[0] for p in pairs] + ['Mean Overlap']
    shared_probes = [float(len(a & b)) for _, a, b in pairs]
    jaccards      = [float(len(a & b) / len(a | b)) for _, a, b in pairs]
    shared_probes.append(float(np.mean(shared_probes)))
    jaccards.append(float(np.mean(jaccards)))

    colors_d = ['#336699', '#5b9bd5', '#ed7d31', '#c00000']
    x_d = np.arange(len(labels_d))
    bars_d = ax_d.bar(x_d, shared_probes, width=0.48, color=colors_d, edgecolor='black', linewidth=0.8)

    for bar, sp, j in zip(bars_d, shared_probes, jaccards):
        y_val = bar.get_height()
        ax_d.text(bar.get_x() + bar.get_width() / 2, y_val + 0.35,
                  f"{sp:.1f}/20\n(J={j:.3f})", ha='center', va='bottom', fontsize=10.5, fontweight='bold')

    ax_d.text(1.5, 8.6, "Theoretical Maximum: 20/20 (J = 1.000)", ha='center', va='center',
              fontsize=10.5, fontstyle='italic', color='#555555')

    ax_d.set_ylabel('Number of Shared Probes (out of 20)', fontsize=12, fontweight='normal', labelpad=6)
    ax_d.set_title('D: Feature Stability Across Cross-Validation Seeds', fontsize=13, fontweight='bold', pad=10, loc='left')
    ax_d.set_xticks(x_d)
    ax_d.set_xticklabels(labels_d, fontsize=11, rotation=15)
    ax_d.set_ylim([0, 10.2])
    ax_d.grid(True, linestyle=':', alpha=0.6, axis='y')

    out_png = base_dir / "figure1_composite_revised.png"
    plt.savefig(out_png, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"Successfully generated revised composite figure: {out_png}")


if __name__ == '__main__':
    build_composite_figure1()
