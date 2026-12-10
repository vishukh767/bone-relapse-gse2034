#!/usr/bin/env python3
"""
generate_graphical_abstract.py

Generates the 300-dpi horizontal landscape Graphical Abstract (3000 x 1200 px)
for Computers in Biology and Medicine (Elsevier) directly from verified repository
CSV outputs via build_cbm_submission.load_metrics_bundle().
"""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from build_cbm_submission import load_metrics_bundle

BASE_DIR = Path(__file__).resolve().parent


def main():
    M = load_metrics_bundle()
    t1 = M["t1"]
    t2 = M["t2"]
    nb = M["nb"]
    nb_er = M["nb_er"]
    er = M["er"]
    lk = M["leak"]
    ext = M["ext"]

    lk_real = lk[lk["dataset"] == "GSE2034 real data (p = 22,283)"].set_index("protocol")
    lk_noise = lk[lk["dataset"] == "Synthetic Gaussian noise N(0, 1)"].set_index("protocol")

    p_cd44 = nb.loc["Random Forest vs. CD44 mean z-score baseline", "p_val"]
    p_inf = nb.loc["Random Forest vs. In-Fold Best Single Probe", "p_val"]

    ext_12p = ext[ext["eval_label"] == "GSE12276 (EMC192) Primary [local-only controls]"].set_index("model_key")
    ext_12s = ext[ext["eval_label"] == "GSE12276 (EMC192) Secondary [bone vs all non-bone]"].set_index("model_key")
    ext_26p = ext[ext["eval_label"] == "GSE2603 (MSK82) Primary [GEO relapse-free]"].set_index("model_key")

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 8.5,
        "axes.titlesize": 9.5,
        "axes.titleweight": "bold",
        "axes.edgecolor": "#444444",
        "axes.linewidth": 0.8,
    })

    fig, axes = plt.subplots(1, 3, figsize=(10.5, 4.2), dpi=310)
    fig.patch.set_facecolor("white")
    fig.subplots_adjust(left=0.155, right=0.975, top=0.77, bottom=0.18, wspace=0.78)

    fig.suptitle(
        "Transcriptomic Bone Metastasis Audit: GSE2034 Discovery vs. Frozen External Validation",
        fontsize=11.0, fontweight="bold", y=0.955, color="#1A252F"
    )
    fig.text(
        0.5, 0.885,
        "Repeated 5x5 Nested CV (15 Splits)  |  22,277 Shared Affymetrix Probes  |  Zero Erasmus MC Patient Overlap",
        ha="center", va="center", fontsize=8.2, color="#4A5568"
    )

    # ------------------------------------------------------------------
    # PANEL A: Discovery & Selection Leakage (GSE2034, N = 248)
    # ------------------------------------------------------------------
    ax = axes[0]
    a_labels = [
        "Noise in-fold (RF)",
        "In-fold 1-probe",
        "RBF-SVM (nested)",
        "Elastic-Net (nested)",
        "Random Forest (nested)",
        "CD44 z-score (8 probes)",
        "Leaked GSE2034 (k=200)",
        "Leaked noise (k=50)",
    ]
    a_vals = [
        float(lk_noise.loc["Strict in-fold screening (10 noise draws)", "rf_mean"]),
        float(t2.loc["InFoldSingle", "auc_mean"]),
        float(t2.loc["SVM", "auc_mean"]),
        float(t2.loc["LogReg", "auc_mean"]),
        float(t2.loc["RF", "auc_mean"]),
        float(t2.loc["CD44_mean", "auc_mean"]),
        float(lk_real.loc["Global un-nested screening (k = 200)", "svm_mean"]),
        float(lk_noise.loc["Global un-nested screening (k = 50)", "svm_mean"]),
    ]
    a_cols = [
        "#7F8C8D", "#16A085", "#2E86C1", "#2874A6", "#1B4F72",
        "#0E6655", "#E67E22", "#C0392B",
    ]
    y_a = np.arange(len(a_labels))
    ax.barh(y_a, a_vals, height=0.62, color=a_cols, edgecolor="none", alpha=0.92)
    ax.axvline(0.50, color="#666666", linestyle="--", linewidth=0.9)
    for y_i, v in zip(y_a, a_vals):
        ax.text(v + 0.015, y_i, f"{v:.3f}", va="center", ha="left", fontsize=7.6, fontweight="bold", color="#222222")
    ax.set_yticks(y_a)
    ax.set_yticklabels(a_labels, fontsize=7.2)
    ax.set_xlim(0.40, 1.15)
    ax.set_xticks([0.5, 0.7, 0.9])
    ax.set_xlabel("ROC-AUC", fontsize=8.0)
    ax.set_title("A. Discovery vs. Leakage", pad=8, color="#1A252F")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.text(
        0.5, -0.22,
        f"RF vs. CD44 p = {p_cd44:.3f} | vs. 1-Probe p = {p_inf:.3f}",
        transform=ax.transAxes, ha="center", va="top", fontsize=7.2,
        color="#2C3E50", style="italic"
    )

    # ------------------------------------------------------------------
    # PANEL B: Feature Instability & ER+ Subgroup Retraining (N = 186)
    # ------------------------------------------------------------------
    ax = axes[1]
    er_order = [
        ("Elastic-Net (ER+)", "Elastic-Net Logistic Reg. (22,283 probes)", "#2874A6"),
        ("RBF-SVM (ER+)", "RBF Support Vector Machine (22,283 probes)", "#2E86C1"),
        ("Random Forest (ER+)", "Random Forest (22,283 probes)", "#1B4F72"),
        ("CD44 baseline (ER+)", "CD44 Mean Baseline (8 probes)", "#0E6655"),
    ]
    b_labels = [x[0] for x in er_order]
    b_means = [float(er.loc[x[1], "ROC-AUC"].split(" ± ")[0]) for x in er_order]
    b_sds = [float(er.loc[x[1], "ROC-AUC"].split(" ± ")[1]) for x in er_order]
    b_cols = [x[2] for x in er_order]

    y_b = np.arange(len(b_labels))
    ax.barh(y_b, b_means, xerr=b_sds, height=0.50, color=b_cols, alpha=0.92,
            error_kw=dict(ecolor="#333333", elinewidth=1.0, capsize=2.5))
    ax.axvline(0.50, color="#666666", linestyle="--", linewidth=0.9)
    for y_i, m, sd in zip(y_b, b_means, b_sds):
        ax.text(m + sd + 0.015, y_i, f"{m:.3f}", va="center", ha="left", fontsize=7.6, fontweight="bold", color="#222222")
    ax.set_yticks(y_b)
    ax.set_yticklabels(b_labels, fontsize=7.2)
    ax.set_xlim(0.40, 0.95)
    ax.set_ylim(-0.6, 4.25)
    ax.set_xticks([0.5, 0.65, 0.8])
    ax.set_xlabel("15-Fold ROC-AUC (Mean ± SD)", fontsize=8.0)
    ax.set_title("B. ER+ Retraining & Instability", pad=8, color="#1A252F")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.text(
        0.5, 0.91,
        f"RF Top-20 Stability: J = {M['j_mean']} ({M['div_pct']} turnover)",
        transform=ax.transAxes, ha="center", va="center", fontsize=6.9, fontweight="bold",
        color="#7E5109",
        bbox=dict(boxstyle="round,pad=0.30", facecolor="#FEF5E7", edgecolor="#D68910", linewidth=0.8)
    )
    ax.text(
        0.5, -0.22,
        f"ER+ CD44 > Elastic-Net (p={nb_er.loc['LogReg','p_val']:.3f}), SVM (p={nb_er.loc['SVM','p_val']:.3f})",
        transform=ax.transAxes, ha="center", va="top", fontsize=7.2,
        color="#2C3E50", style="italic"
    )

    # ------------------------------------------------------------------
    # PANEL C: Frozen External Validation (95% DeLong CI)
    # ------------------------------------------------------------------
    ax = axes[2]
    ext_items = [
        ("GSE2603 CD44 (14v55)", ext_26p.loc["CD44_mean"], "#922B21"),
        ("GSE2603 RF (14v55)", ext_26p.loc["RF"], "#A93226"),
        ("GSE2603 SVM (14v55)", ext_26p.loc["SVM"], "#C0392B"),
        ("GSE12276 All-Ctrl CD44", ext_12s.loc["CD44_mean"], "#D68910"),
        ("GSE12276 All-Ctrl RF", ext_12s.loc["RF"], "#B7950B"),
        ("GSE12276 Prim. CD44", ext_12p.loc["CD44_mean"], "#0E6655"),
        ("GSE12276 Prim. 1-Probe", ext_12p.loc["InFoldSingle"], "#16A085"),
        ("GSE12276 Prim. RF", ext_12p.loc["RF"], "#1B4F72"),
    ]
    y_c = np.arange(len(ext_items))
    ax.axvline(0.50, color="#666666", linestyle="--", linewidth=0.9, label="Chance (0.50)")
    ax.axvline(0.61, color="#5B2C6F", linestyle=":", linewidth=1.1, label="Zhou & Liu (0.61)")
    ax.axhline(2.5, color="#DDDDDD", linewidth=0.8)
    ax.axhline(4.5, color="#DDDDDD", linewidth=0.8)

    for y_i, (lbl, row, col) in enumerate(ext_items):
        auc_v = float(row["auc"])
        lo_v = float(row["delong_ci_lo"])
        hi_v = float(row["delong_ci_hi"])
        ax.errorbar(
            auc_v, y_i,
            xerr=[[auc_v - lo_v], [hi_v - auc_v]],
            fmt="o", markersize=4.5, color=col, ecolor=col, elinewidth=1.3, capsize=2.5
        )
        ax.text(hi_v + 0.015, y_i, f"{auc_v:.3f}", va="center", ha="left", fontsize=7.4, fontweight="bold", color="#222222")

    ax.set_yticks(y_c)
    ax.set_yticklabels([x[0] for x in ext_items], fontsize=7.1)
    ax.set_xlim(0.16, 0.98)
    ax.set_ylim(-0.6, 8.35)
    ax.set_xticks([0.25, 0.50, 0.75])
    ax.set_xlabel("External ROC-AUC (95% DeLong CI)", fontsize=8.0)
    ax.set_title("C. Frozen External Validation", pad=8, color="#1A252F")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(
        loc="upper center", bbox_to_anchor=(0.50, 1.01), ncol=2,
        fontsize=6.5, frameon=True, facecolor="white", framealpha=0.95, edgecolor="#CCCCCC",
        handlelength=1.4, columnspacing=0.8
    )
    ax.text(
        0.48, -0.22,
        "EMC192 replicates | MSKCC GSE2603 at chance",
        transform=ax.transAxes, ha="center", va="top", fontsize=7.2,
        color="#2C3E50", style="italic"
    )

    out_path = BASE_DIR / "graphical_abstract.png"
    fig.savefig(out_path, dpi=310)
    plt.close(fig)

    from PIL import Image
    im = Image.open(out_path)
    print(f"[+] Saved {out_path.name}: size={im.size}, dpi={im.info.get('dpi')}")


if __name__ == "__main__":
    main()
