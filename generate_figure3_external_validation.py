#!/usr/bin/env python3
"""
generate_figure3_external_validation.py

Builds Figure 3 (350 dpi two-panel forest plot) directly from external_validation_results.csv
and internal GSE2034 benchmarks (results_table_main.csv, table2_baselines_summary.csv,
er_positive_subgroup_and_thresholds.csv).
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent


def load_internal_er_summary():
    lines = (BASE_DIR / "er_positive_subgroup_and_thresholds.csv").read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines:
        s = line.strip()
        if not s:
            if len(out) >= 5:
                break
            continue
        if s.startswith("#"):
            if "SECTION 2" in s:
                break
            continue
        out.append(line + "\n")
    import io
    return pd.read_csv(io.StringIO("".join(out))).set_index("Model")


def main():
    df_ext = pd.read_csv(BASE_DIR / "external_validation_results.csv")
    df_t1 = pd.read_csv(BASE_DIR / "results_table_main.csv").set_index("Model")
    df_t2 = pd.read_csv(BASE_DIR / "table2_baselines_summary.csv").set_index("tag")

    model_order = ["CD44_mean", "InFoldSingle", "RF", "LogReg", "SVM"]
    model_names = {
        "CD44_mean": "CD44 mean z-score",
        "InFoldSingle": "Single probe (CD44)",
        "RF": "Random Forest",
        "LogReg": "Elastic-Net LogReg",
        "SVM": "RBF-SVM",
    }
    colors = {
        "CD44_mean": "#1B9E77",
        "InFoldSingle": "#D95F02",
        "RF": "#2B5C8F",
        "LogReg": "#7570B3",
        "SVM": "#E7298A",
    }

    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(13.6, 6.2), dpi=350, sharey=True)

    # Panel A: Primary Contrast (Bone relapse vs. Distant relapse-free)
    groups_a = [
        ("GSE12276 Primary\n(n = 102 vs. 19 local)", df_ext[df_ext["eval_label"] == "GSE12276 (EMC192) Primary [local-only controls]"].set_index("model_key")),
        ("GSE2603 Primary\n(n = 14 vs. 55 GEO)", df_ext[df_ext["eval_label"] == "GSE2603 (MSK82) Primary [GEO relapse-free]"].set_index("model_key")),
    ]

    def parse_mean_sd(val_str):
        m, s = val_str.split("±")
        return float(m.strip()), float(s.strip())

    internal_rows = {}
    for mk, tag in [("RF", "RF"), ("LogReg", "LogReg"), ("SVM", "SVM"), ("CD44_mean", "CD44_mean"), ("InFoldSingle", "InFoldSingle")]:
        m, s = parse_mean_sd(df_t2.loc[tag, "auc_str"])
        internal_rows[mk] = (m, max(0.0, m - s), min(1.0, m + s))

    def plot_groups(ax, group_list, include_internal=False):
        y_pos = 0
        yticks, ylabels = [], []
        group_bounds = []
        all_groups = list(group_list)
        if include_internal:
            all_groups = [("GSE2034 Discovery\n(15-fold CV ± 1 SD)", None)] + all_groups

        for g_idx, (g_title, g_df) in enumerate(all_groups):
            g_start = y_pos
            for mk in model_order:
                if g_df is None:
                    auc, lo, hi = internal_rows[mk]
                    is_sd = True
                else:
                    row = g_df.loc[mk]
                    auc, lo, hi = float(row["auc"]), float(row["delong_ci_lo"]), float(row["delong_ci_hi"])
                    is_sd = False

                ax.errorbar(
                    auc, y_pos,
                    xerr=[[auc - lo], [hi - auc]],
                    fmt="s" if is_sd else "o",
                    color=colors[mk],
                    ecolor=colors[mk],
                    elinewidth=1.8,
                    capsize=3.5,
                    markersize=6.2,
                    zorder=4,
                )
                ax.text(
                    min(hi + 0.015, 0.99), y_pos,
                    f"{auc:.3f} [{lo:.3f}, {hi:.3f}]" if not is_sd else f"{auc:.3f} ± {auc - lo:.3f}",
                    va="center", ha="left", fontsize=7.8, color="#222222",
                )
                yticks.append(y_pos)
                ylabels.append(model_names[mk])
                y_pos += 1
            group_bounds.append((g_title, (g_start + y_pos - 1) / 2.0))
            if g_idx < len(all_groups) - 1:
                ax.axhline(y_pos - 0.15, color="#CCCCCC", lw=0.8, ls="-")
                y_pos += 0.7
        return yticks, ylabels, group_bounds, y_pos

    yt, yl, gb_a, max_y = plot_groups(ax_a, groups_a, include_internal=True)
    ax_a.axvline(0.50, color="#666666", lw=1.0, ls="--", zorder=2)
    ax_a.set_xlim(-0.22, 1.18)
    ax_a.set_ylim(-0.95, max_y - 0.25)
    ax_a.invert_yaxis()
    ax_a.set_xticks([0.2, 0.4, 0.6, 0.8, 1.0])
    ax_a.set_yticks(yt)
    ax_a.set_yticklabels(yl, fontsize=8.8)
    ax_a.set_xlabel("ROC-AUC (95% DeLong CI; Discovery ± 1 SD)", fontsize=9.8)
    ax_a.set_title("A. Primary Contrast (Bone vs. Distant Relapse-Free)", fontsize=10.5, fontweight="bold", loc="left", pad=8)
    for g_title, ym in gb_a:
        ax_a.text(-0.20, ym, g_title, va="center", ha="left", fontsize=8.0, fontweight="bold", color="#333333",
                  bbox=dict(boxstyle="round,pad=0.28", facecolor="#F5F5F5", edgecolor="#DDDDDD", lw=0.6))

    groups_b = [
        ("GSE12276 Secondary\n(n = 102 vs. 90 non-bone)", df_ext[df_ext["eval_label"] == "GSE12276 (EMC192) Secondary [bone vs all non-bone]"].set_index("model_key")),
        ("GSE2603 Secondary\n(n = 14 vs. 68 non-bone)", df_ext[df_ext["eval_label"] == "GSE2603 (MSK82) Secondary [bone vs all non-bone]"].set_index("model_key")),
        ("GSE12276 ER+ Primary\n(n = 74 vs. 11 local)", df_ext[df_ext["eval_label"] == "GSE12276 (EMC192) ER+ Primary [ER+-trained frozen]"].set_index("model_key")),
    ]
    _, _, gb_b, _ = plot_groups(ax_b, groups_b, include_internal=False)
    ax_b.axvline(0.50, color="#666666", lw=1.0, ls="--", zorder=2)
    ax_b.axvline(0.61, color="#888888", lw=1.0, ls=":", zorder=2)
    ax_b.text(0.61, -0.78, "Zhou & Liu (0.61)", fontsize=7.8, color="#444444", va="center", ha="center",
              bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none"))
    ax_b.set_xlim(-0.22, 1.18)
    ax_b.set_xticks([0.2, 0.4, 0.6, 0.8, 1.0])
    ax_b.set_xlabel("ROC-AUC (95% DeLong CI)", fontsize=9.8)
    ax_b.set_title("B. Secondary All-Control & ER+ Validation Slices", fontsize=10.5, fontweight="bold", loc="left", pad=8)
    for g_title, ym in gb_b:
        ax_b.text(-0.20, ym, g_title, va="center", ha="left", fontsize=8.0, fontweight="bold", color="#333333",
                  bbox=dict(boxstyle="round,pad=0.28", facecolor="#F5F5F5", edgecolor="#DDDDDD", lw=0.6))

    for ax in (ax_a, ax_b):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.tick_params(axis="x", labelsize=8.8)

    plt.tight_layout()
    out_p = BASE_DIR / "figure3_external_validation.png"
    plt.savefig(out_p, dpi=350, bbox_inches="tight")
    print(f"Saved {out_p}")


if __name__ == "__main__":
    main()
