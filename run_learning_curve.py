#!/usr/bin/env python3
"""
run_learning_curve.py

Item 5: Learning curve across 50%–100% of Primary GSE2034 (N=248: 69 bone vs 179
relapse-free; 22,283 probes). Evaluates 5-fold nested CV ROC-AUC for RF,
Elastic-Net LogReg, RBF-SVM, and InFoldSingle across fractions [0.50, 0.60, 0.70,
0.80, 0.90, 1.00] and seeds [42, 123, 456], plus top-20 RF permutation importance
pairwise Jaccard stability at each fraction.

Note: For f < 1.00, each seed draws an independent stratified subsample via
StratifiedShuffleSplit before 5-fold nested CV, so J(f) reflects both sample-size
and subsampling variance. At f = 1.00, all N=248 samples are evaluated.
"""

import time
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold, StratifiedShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
FRACTIONS = [0.50, 0.60, 0.70, 0.80, 0.90, 1.00]
SEEDS = [42, 123, 456]
MODELS = ["RF", "LogReg", "SVM", "InFoldSingle"]


def make_model(model_name: str):
    if model_name == "LogReg":
        clf = LogisticRegression(
            penalty="elasticnet",
            solver="saga",
            l1_ratio=0.5,
            class_weight="balanced",
            max_iter=3000,
            random_state=0,
        )
        grid = {"clf__C": [0.01, 0.1, 1], "sel__k": [50, 200]}
        pipe = Pipeline([("sel", SelectKBest(f_classif)), ("sc", StandardScaler()), ("clf", clf)])
        return pipe, grid
    elif model_name == "RF":
        clf = RandomForestClassifier(
            n_estimators=100,
            class_weight="balanced_subsample",
            min_samples_leaf=3,
            random_state=0,
            n_jobs=1,
        )
        grid = {"clf__max_depth": [5, None], "sel__k": [50, 200]}
        pipe = Pipeline([("sel", SelectKBest(f_classif)), ("sc", StandardScaler()), ("clf", clf)])
        return pipe, grid
    elif model_name == "SVM":
        clf = SVC(
            kernel="rbf",
            class_weight="balanced",
            probability=True,
            random_state=0,
        )
        grid = {"clf__C": [0.1, 1, 10], "sel__k": [50, 200]}
        pipe = Pipeline([("sel", SelectKBest(f_classif)), ("sc", StandardScaler()), ("clf", clf)])
        return pipe, grid
    elif model_name == "InFoldSingle":
        pipe = Pipeline([
            ("sel", SelectKBest(f_classif, k=1)),
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", C=1.0, random_state=0)),
        ])
        return pipe, None
    else:
        raise ValueError(f"Unknown model: {model_name}")


def plot_figure5(df_auc: pd.DataFrame, df_jac: pd.DataFrame, out_png: Path):
    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(12.8, 5.2), dpi=350)

    style_cfg = {
        "RF": ("Random Forest", "#2B5C8F", "-o"),
        "LogReg": ("Elastic-Net LogReg", "#7570B3", "-s"),
        "SVM": ("RBF-SVM", "#E7298A", "-^"),
        "InFoldSingle": ("In-fold single probe", "#D95F02", "-D"),
    }

    # Panel A: ROC-AUC vs cohort size
    ax_a.axhline(0.50, ls="--", color="#666666", lw=1.1, label="Chance (AUC = 0.500)", zorder=1)
    for m in MODELS:
        label, color, fmt = style_cfg[m]
        marker = fmt.replace("-", "")
        sub = df_auc[df_auc["model"] == m].sort_values("n_cohort")
        x = sub["n_cohort"].values
        y_m = sub["auc_mean"].values
        y_sd = sub["auc_sd"].values
        ax_a.errorbar(
            x, y_m, yerr=y_sd,
            fmt=f"{marker}-", color=color, ecolor=color,
            lw=2.0, elinewidth=1.2, capsize=3.5, markersize=5.8,
            alpha=0.92, label=label, zorder=3,
        )

    xticks = df_jac.sort_values("n_cohort")["n_cohort"].values
    xlabels = [f"{int(n)}\n({int(f*100)}%)" for n, f in zip(df_jac["n_cohort"], df_jac["fraction"])]
    ax_a.set_xticks(xticks)
    ax_a.set_xticklabels(xlabels, fontsize=8.6)
    ax_a.set_ylim(0.42, 0.85)
    ax_a.set_xlabel("Subsampled Discovery Cohort Size $N$ (% of GSE2034 Primary)", fontsize=9.8)
    ax_a.set_ylabel("Nested 5-Fold CV ROC-AUC (Mean ± 1 SD)", fontsize=9.8)
    ax_a.set_title("A. Discrimination Learning Curve (GSE2034)", fontsize=10.5, fontweight="bold", loc="left", pad=8)
    ax_a.legend(loc="lower right", fontsize=8.3, frameon=True, framealpha=0.92, edgecolor="#CCCCCC")
    ax_a.grid(True, ls=":", alpha=0.45)

    # Panel B: Top-20 RF Jaccard stability vs cohort size
    df_j = df_jac.sort_values("n_cohort")
    x_j = df_j["n_cohort"].values
    y_j = df_j["j_mean"].values

    for pair_col, pair_lbl, p_marker, p_color in [
        ("j_42_123", "Pair (42, 123)", "o", "#7FA6C9"),
        ("j_42_456", "Pair (42, 456)", "s", "#9BB7D4"),
        ("j_123_456", "Pair (123, 456)", "^", "#5D8CB8"),
    ]:
        ax_b.scatter(
            x_j, df_j[pair_col].values,
            marker=p_marker, s=36, color=p_color, alpha=0.80,
            label=pair_lbl, zorder=2,
        )

    ax_b.plot(
        x_j, y_j, "-o", color="#2B5C8F", lw=2.3, markersize=6.8,
        label="Mean pairwise Jaccard $J$", zorder=4,
    )
    for xv, yv, ov in zip(x_j, y_j, df_j["overlap_mean"].values):
        ax_b.annotate(
            f"{yv:.3f}\n({ov:.1f}/20)",
            xy=(xv, yv),
            xytext=(0, -24 if yv > 0.05 else 12),
            textcoords="offset points",
            ha="center", va="center", fontsize=7.6, color="#1D3F63", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.78),
            zorder=5,
        )

    ax_b.set_xticks(xticks)
    ax_b.set_xticklabels(xlabels, fontsize=8.6)
    ax_b.set_ylim(-0.01, max(0.24, float(df_j[["j_42_123", "j_42_456", "j_123_456"]].max().max()) + 0.05))
    ax_b.set_xlabel("Subsampled Discovery Cohort Size $N$ (% of GSE2034 Primary)", fontsize=9.8)
    ax_b.set_ylabel("Top-20 RF Probe Set Pairwise Jaccard Index", fontsize=9.8)
    ax_b.set_title("B. Top-20 RF Feature Stability vs. Sample Size", fontsize=10.5, fontweight="bold", loc="left", pad=8)
    ax_b.legend(loc="upper left", fontsize=8.1, frameon=True, framealpha=0.92, edgecolor="#CCCCCC")
    ax_b.grid(True, ls=":", alpha=0.45)

    for ax in (ax_a, ax_b):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.tick_params(axis="y", labelsize=8.8)

    plt.tight_layout(pad=1.5)
    plt.savefig(out_png, dpi=350, bbox_inches="tight")
    plt.close(fig)


def main():
    t_start = time.time()
    clin = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    expr_path = BASE_DIR / "expr.tsv.gz"
    if not expr_path.exists():
        expr_path = BASE_DIR / "expr.tsv"
    expr_raw = pd.read_csv(expr_path, sep="\t", index_col=0)
    expr = np.log2(expr_raw.clip(lower=1e-3) + 1)

    keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
    y_full = keep.bone.values.astype(int)
    X_full = expr[keep.GSM.values].T.values
    probes = expr.index.values

    print(
        f"Loaded GSE2034 Primary: N={len(y_full)} (bone={int(y_full.sum())}, "
        f"control={int((y_full == 0).sum())}), probes={X_full.shape[1]}",
        flush=True,
    )

    auc_rows = []
    jac_rows = []

    for frac in FRACTIONS:
        t_frac = time.time()
        n_cohort = int(round(frac * len(y_full)))
        n_train_per_fold = int(np.floor(0.8 * n_cohort))

        fold_aucs = {m: [] for m in MODELS}
        top20_sets = {}
        n_bone_ref = None
        n_ctrl_ref = None

        for seed in SEEDS:
            if frac < 1.0:
                sss = StratifiedShuffleSplit(n_splits=1, train_size=n_cohort, random_state=seed)
                sub_idx, _ = next(sss.split(X_full, y_full))
                X_sub = X_full[sub_idx]
                y_sub = y_full[sub_idx]
            else:
                X_sub = X_full
                y_sub = y_full

            n_bone_ref = int(y_sub.sum())
            n_ctrl_ref = int((y_sub == 0).sum())

            outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
            inner = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
            rf_imp_seed = {}

            for fold, (tr, te) in enumerate(outer.split(X_sub, y_sub)):
                for m in MODELS:
                    pipe, grid = make_model(m)
                    if grid is not None:
                        gs = GridSearchCV(pipe, grid, cv=inner, scoring="roc_auc", n_jobs=-1)
                        gs.fit(X_sub[tr], y_sub[tr])
                        best = gs.best_estimator_
                    else:
                        pipe.fit(X_sub[tr], y_sub[tr])
                        best = pipe

                    p = best.predict_proba(X_sub[te])[:, 1]
                    auc_val = float(roc_auc_score(y_sub[te], p))
                    fold_aucs[m].append(auc_val)

                    if m == "RF":
                        idx = best.named_steps["sel"].get_support(indices=True)
                        X_te_sc = best.named_steps["sc"].transform(
                            best.named_steps["sel"].transform(X_sub[te])
                        )
                        clf_rf = best.named_steps["clf"]
                        rng = np.random.RandomState(fold)
                        for col_k, j in enumerate(idx):
                            d = []
                            for _ in range(5):
                                Xp_sc = X_te_sc.copy()
                                Xp_sc[:, col_k] = rng.permutation(Xp_sc[:, col_k])
                                d.append(
                                    auc_val - float(roc_auc_score(y_sub[te], clf_rf.predict_proba(Xp_sc)[:, 1]))
                                )
                            rf_imp_seed.setdefault(j, []).append(float(np.mean(d)))

            # Rank top-20 probes for this seed via summed AUC drop / 5
            scored = [(probes[j], float(np.sum(v) / 5.0)) for j, v in rf_imp_seed.items()]
            scored.sort(key=lambda kv: (-kv[1], kv[0]))
            top20_sets[seed] = set(p_id for p_id, _ in scored[:20])

        for m in MODELS:
            vals = np.asarray(fold_aucs[m], dtype=float)
            auc_rows.append({
                "fraction": frac,
                "n_cohort": n_cohort,
                "n_train_per_fold": n_train_per_fold,
                "n_bone": n_bone_ref,
                "n_control": n_ctrl_ref,
                "model": m,
                "auc_mean": float(np.mean(vals)),
                "auc_sd": float(np.std(vals, ddof=1)),
                "auc_min": float(np.min(vals)),
                "auc_max": float(np.max(vals)),
            })

        s42, s123, s456 = top20_sets[42], top20_sets[123], top20_sets[456]
        ov_42_123 = len(s42 & s123)
        ov_42_456 = len(s42 & s456)
        ov_123_456 = len(s123 & s456)
        j_42_123 = ov_42_123 / len(s42 | s123)
        j_42_456 = ov_42_456 / len(s42 | s456)
        j_123_456 = ov_123_456 / len(s123 | s456)
        j_mean = float(np.mean([j_42_123, j_42_456, j_123_456]))
        ov_mean = float(np.mean([ov_42_123, ov_42_456, ov_123_456]))

        jac_rows.append({
            "fraction": frac,
            "n_cohort": n_cohort,
            "n_train_per_fold": n_train_per_fold,
            "j_42_123": float(j_42_123),
            "j_42_456": float(j_42_456),
            "j_123_456": float(j_123_456),
            "j_mean": j_mean,
            "overlap_mean": ov_mean,
        })

        rf_row = [r for r in auc_rows if r["fraction"] == frac and r["model"] == "RF"][0]
        print(
            f"[frac={frac:.2f} | N={n_cohort} | train={n_train_per_fold}] "
            f"RF AUC={rf_row['auc_mean']:.3f} +/- {rf_row['auc_sd']:.3f} | "
            f"J_mean={j_mean:.3f} (ov={ov_42_123},{ov_42_456},{ov_123_456}) "
            f"in {time.time() - t_frac:.1f}s",
            flush=True,
        )

    df_auc = pd.DataFrame(auc_rows)
    df_jac = pd.DataFrame(jac_rows)

    auc_out = BASE_DIR / "item5_learning_curve_auc.csv"
    jac_out = BASE_DIR / "item5_learning_curve_jaccard.csv"
    fig_out = BASE_DIR / "figure5_learning_curve.png"

    df_auc.to_csv(auc_out, index=False)
    df_jac.to_csv(jac_out, index=False)
    plot_figure5(df_auc, df_jac, fig_out)

    print(f"\nSaved {auc_out} ({len(df_auc)} rows)")
    print(f"Saved {jac_out} ({len(df_jac)} rows)")
    print(f"Saved {fig_out}")
    print(f"Total runtime: {time.time() - t_start:.1f}s")


if __name__ == "__main__":
    main()
