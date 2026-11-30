#!/usr/bin/env python3
"""
run_full_traceability_suite.py

Generates all missing and corrected traceable CSV outputs for the GSE2034
bone-relapse manuscript and supplementary material (zero hardcoded numbers):
1. oof_fold_metrics_all_models.csv       (15 outer folds, incl. RBF-SVM)
2. table2_baselines_summary.csv          (Table 2 + Figure 1C, consistent ddof=1 SD)
3. nadeau_bengio_all_comparisons.csv     (All 8 Nadeau-Bengio corrected t-tests)
4. full_cohort_youden_summary.csv        (N=248 fixed 0.5 vs. Youden t* summary)
5. full_cohort_youden_folds.csv          (N=248 15-fold Youden threshold metrics)
6. leakage_and_noise_benchmark.csv       (Table S7 + Figure 1B real/noise benchmarks)
7. results_table_secondary.csv           (N=286 secondary cohort nested CV)
8. label_shuffle_null_all3.csv           (100-perm null for LogReg + RF + SVM)
9. label_shuffle_null_summary.csv        (Exact Phipson-Smyth null stats & SDs)
"""

import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy import stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
SEEDS = [42, 123, 456]


def load_base_data():
    clin = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    expr_raw = pd.read_csv(BASE_DIR / "expr.tsv", sep="\t", index_col=0)
    expr = np.log2(expr_raw.clip(lower=1e-3) + 1)
    gpl = pd.read_csv(
        BASE_DIR / "gpl96.tsv",
        sep="\t",
        dtype=str,
        usecols=["ID", "Gene Symbol"],
    ).set_index("ID")["Gene Symbol"]
    return clin, expr, gpl


def get_model_specs(model_name, rf_jobs=1):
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
    elif model_name == "RF":
        clf = RandomForestClassifier(
            n_estimators=100,
            class_weight="balanced_subsample",
            min_samples_leaf=3,
            random_state=0,
            n_jobs=rf_jobs,
        )
        grid = {"clf__max_depth": [5, None], "sel__k": [50, 200]}
    elif model_name == "SVM":
        clf = SVC(
            kernel="rbf",
            class_weight="balanced",
            probability=True,
            random_state=0,
        )
        grid = {"clf__C": [0.1, 1, 10], "sel__k": [50, 200]}
    else:
        raise ValueError(f"Unknown model: {model_name}")
    pipe = Pipeline([("sel", SelectKBest(f_classif)), ("sc", StandardScaler()), ("clf", clf)])
    return pipe, grid


def calc_threshold_metrics(y_true, y_pred):
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    bacc = balanced_accuracy_score(y_true, y_pred)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    return sens, spec, bacc, f1


# ------------------------------------------------------------------------------
# PART 1: OOF Fold Metrics, Table 2 Baselines Summary & Nadeau-Bengio t-tests
# ------------------------------------------------------------------------------
def run_part1_baselines_and_ttests(clin, expr, gpl):
    print("\n[Part 1] Computing all 15-fold baseline metrics and Nadeau-Bengio t-tests...", flush=True)
    keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
    y = keep.bone.values.astype(int)
    gsm = keep.GSM.values
    X = expr[gsm].T.values
    probes = expr.index.values

    cd44_idx = [i for i, p in enumerate(probes) if gpl.get(p) == "CD44"]
    assert len(cd44_idx) == 8, f"Expected 8 CD44 probes, got {len(cd44_idx)}"
    F_cd44_mean = X[:, cd44_idx].mean(axis=1, keepdims=True)
    F_cd44_all8 = X[:, cd44_idx]
    F_er = (keep["ER Status"] == "ER+").astype(float).values.reshape(-1, 1)
    F_er_cd44 = np.hstack([F_er, F_cd44_all8])

    oof = pd.read_csv(BASE_DIR / "oof_predictions_nested_cv.csv")
    infold_df = pd.read_csv(BASE_DIR / "baseline_comparison_infold_probe.csv", skiprows=3, comment="#")
    infold_df = infold_df[pd.to_numeric(infold_df["seed"], errors="coerce").notnull()].copy()
    infold_df["seed"] = infold_df["seed"].astype(int)
    infold_df["fold"] = infold_df["fold"].astype(int)

    fold_rows = []
    for seed in SEEDS:
        outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for fold, (tr, te) in enumerate(outer.split(X, y)):
            grp = oof[(oof["seed"] == seed) & (oof["fold"] == fold)]
            assert np.array_equal(grp["y_true"].values, y[te]), f"Label mismatch at seed={seed}, fold={fold}"

            inf_row = infold_df[(infold_df["seed"] == seed) & (infold_df["fold"] == fold)].iloc[0]

            row = {
                "seed": seed,
                "fold": fold,
                "selected_probe": str(inf_row["selected_probe"]),
                "selected_gene": str(inf_row["selected_gene"]),
                "auc_RF": float(roc_auc_score(y[te], grp["prob_RF"])),
                "bacc_RF": float(balanced_accuracy_score(y[te], (grp["prob_RF"] >= 0.5).astype(int))),
                "auc_LogReg": float(roc_auc_score(y[te], grp["prob_LogReg"])),
                "bacc_LogReg": float(balanced_accuracy_score(y[te], (grp["prob_LogReg"] >= 0.5).astype(int))),
                "auc_SVM": float(roc_auc_score(y[te], grp["prob_SVM"])),
                "bacc_SVM": float(balanced_accuracy_score(y[te], (grp["prob_SVM"] >= 0.5).astype(int))),
                "auc_InFoldSingle": float(inf_row["auc_InFoldSingle"]),
                "bacc_InFoldSingle": float(inf_row["bacc_InFoldSingle"]),
            }

            for tag, F in [
                ("ER", F_er),
                ("CD44_mean", F_cd44_mean),
                ("CD44_all8", F_cd44_all8),
                ("ER_CD44_all8", F_er_cd44),
            ]:
                sc = StandardScaler().fit(F[tr])
                clf = LogisticRegression(class_weight="balanced", C=1.0, random_state=0)
                clf.fit(sc.transform(F[tr]), y[tr])
                p = clf.predict_proba(sc.transform(F[te]))[:, 1]
                row[f"auc_{tag}"] = float(roc_auc_score(y[te], p))
                row[f"bacc_{tag}"] = float(balanced_accuracy_score(y[te], (p >= 0.5).astype(int)))

            fold_rows.append(row)

    df_folds = pd.DataFrame(fold_rows)
    df_folds.to_csv(BASE_DIR / "oof_fold_metrics_all_models.csv", index=False)
    print(f"  Saved oof_fold_metrics_all_models.csv ({len(df_folds)} rows)", flush=True)

    # Table 2 / Figure 1C baselines summary (consistent ddof=1)
    pipeline_specs = [
        ("Clinical ER status only", 1, "ER"),
        ("In-fold best single probe (unbiased)", 1, "InFoldSingle"),
        ("RBF Support Vector Machine (full pipeline)", 22283, "SVM"),
        ("Elastic-Net logistic regression (full pipeline)", 22283, "LogReg"),
        ("Random Forest (full pipeline)", 22283, "RF"),
        ("Clinical ER status + CD44 (8 probes)", 9, "ER_CD44_all8"),
        ("CD44 multi-probe baseline (all 8 probes)", 8, "CD44_all8"),
        ("CD44 mean z-score baseline (literature reference)", 1, "CD44_mean"),
    ]
    summary_rows = []
    for label, p_feat, tag in pipeline_specs:
        a_mean = df_folds[f"auc_{tag}"].mean()
        a_sd = df_folds[f"auc_{tag}"].std(ddof=1)
        b_mean = df_folds[f"bacc_{tag}"].mean()
        b_sd = df_folds[f"bacc_{tag}"].std(ddof=1)
        summary_rows.append({
            "pipeline": label,
            "tag": tag,
            "features_p": p_feat,
            "auc_mean": round(a_mean, 6),
            "auc_sd": round(a_sd, 6),
            "auc_str": f"{a_mean:.3f} ± {a_sd:.3f}",
            "bacc_mean": round(b_mean, 6),
            "bacc_sd": round(b_sd, 6),
            "bacc_str": f"{b_mean:.3f} ± {b_sd:.3f}",
        })
    df_t2 = pd.DataFrame(summary_rows)
    df_t2.to_csv(BASE_DIR / "table2_baselines_summary.csv", index=False)
    print("  Saved table2_baselines_summary.csv", flush=True)

    # Nadeau-Bengio (2003) corrected resampled t-test across K=15 outer splits
    K, n_train, n_test, df_dof = 15, 198, 50, 14
    cf = (1.0 / K) + (float(n_test) / n_train)

    comps = [
        ("Random Forest vs. Clinical ER status only", "RF", "ER"),
        ("Random Forest vs. In-Fold Best Single Probe", "RF", "InFoldSingle"),
        ("Random Forest vs. RBF-SVM (full pipeline)", "RF", "SVM"),
        ("Random Forest vs. Elastic-Net (full pipeline)", "RF", "LogReg"),
        ("Random Forest vs. Clinical ER + CD44 (8 probes)", "RF", "ER_CD44_all8"),
        ("Random Forest vs. CD44 multi-probe (all 8 probes)", "RF", "CD44_all8"),
        ("Random Forest vs. CD44 mean z-score baseline", "RF", "CD44_mean"),
        ("Elastic-Net vs. In-Fold Best Single Probe", "LogReg", "InFoldSingle"),
    ]
    nb_rows = []
    for name, a_tag, b_tag in comps:
        diff = df_folds[f"auc_{a_tag}"].values - df_folds[f"auc_{b_tag}"].values
        m_diff = float(np.mean(diff))
        v_diff = float(np.var(diff, ddof=1))
        se_corr = float(np.sqrt(cf * v_diff))
        t_stat = float(m_diff / se_corr)
        p_val = float(2.0 * stats.t.sf(np.abs(t_stat), df=df_dof))
        nb_rows.append({
            "comparison": name,
            "model_a": a_tag,
            "model_b": b_tag,
            "mean_diff": round(m_diff, 6),
            "var_diff": round(v_diff, 6),
            "correction_factor": round(cf, 6),
            "se_corrected": round(se_corr, 6),
            "t_stat": round(t_stat, 4),
            "df": df_dof,
            "p_val": round(p_val, 6),
            "significant_05": "Yes" if p_val < 0.05 else "No",
            "display_str": f"t = {t_stat:.3f}, p = {p_val:.3f}",
        })
    df_nb = pd.DataFrame(nb_rows)
    df_nb.to_csv(BASE_DIR / "nadeau_bengio_all_comparisons.csv", index=False)
    print("  Saved nadeau_bengio_all_comparisons.csv", flush=True)
    print(df_nb[["comparison", "mean_diff", "t_stat", "p_val"]].to_string(index=False), flush=True)


# ------------------------------------------------------------------------------
# PART 2: Full-Cohort (N=248) Youden Threshold Calibration
# ------------------------------------------------------------------------------
def run_part2_full_cohort_youden(clin, expr, gpl):
    print("\n[Part 2] Running full-cohort (N=248) in-fold Youden threshold calibration...", flush=True)
    t0 = time.time()
    keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
    y = keep.bone.values.astype(int)
    gsm = keep.GSM.values
    X = expr[gsm].T.values
    probes = expr.index.values
    cd44_idx = [i for i, p in enumerate(probes) if gpl.get(p) == "CD44"]
    F_cd44 = X[:, cd44_idx].mean(axis=1, keepdims=True)

    records = []
    for seed in SEEDS:
        outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for fold, (tr, te) in enumerate(outer.split(X, y)):
            inner = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
            for m in ["CD44", "LogReg", "RF", "SVM"]:
                if m == "CD44":
                    best_est = Pipeline([
                        ("sc", StandardScaler()),
                        ("clf", LogisticRegression(class_weight="balanced", C=1.0, random_state=0)),
                    ])
                    data = F_cd44
                    best_est.fit(data[tr], y[tr])
                else:
                    pipe, grid = get_model_specs(m, rf_jobs=1)
                    gs = GridSearchCV(pipe, grid, cv=inner, scoring="roc_auc", n_jobs=-1)
                    gs.fit(X[tr], y[tr])
                    best_est = gs.best_estimator_
                    data = X

                p_train_oof = cross_val_predict(
                    best_est, data[tr], y[tr], cv=inner, method="predict_proba", n_jobs=-1
                )[:, 1]
                fpr, tpr, th = roc_curve(y[tr], p_train_oof)
                yj = tpr - fpr
                valid_idx = int(np.argmax(yj[1:]) + 1)
                t_star = float(th[valid_idx])
                j_star = float(yj[valid_idx])

                p_test = best_est.predict_proba(data[te])[:, 1]
                auc = float(roc_auc_score(y[te], p_test))
                s05, sp05, ba05, f1_05 = calc_threshold_metrics(y[te], (p_test >= 0.5).astype(int))
                scal, spcal, bacal, f1_cal = calc_threshold_metrics(y[te], (p_test >= t_star).astype(int))

                records.append({
                    "seed": seed,
                    "fold": fold,
                    "model": m,
                    "t_optimal": t_star,
                    "youden_J_train": j_star,
                    "auc": auc,
                    "sens_fixed05": s05,
                    "spec_fixed05": sp05,
                    "bacc_fixed05": ba05,
                    "f1_fixed05": f1_05,
                    "sens_youden": scal,
                    "spec_youden": spcal,
                    "bacc_youden": bacal,
                    "f1_youden": f1_cal,
                })
        print(f"  Completed seed {seed} ({time.time() - t0:.1f}s elapsed)", flush=True)

    df_all = pd.DataFrame(records)
    df_all.to_csv(BASE_DIR / "full_cohort_youden_folds.csv", index=False)

    names = {
        "RF": "Random Forest (22,283 probes)",
        "LogReg": "Elastic-Net LogReg (22,283 probes)",
        "SVM": "RBF Support Vector Machine",
        "CD44": "CD44 Mean Baseline (8 probes)",
    }
    sum_rows = []
    for m in ["RF", "LogReg", "SVM", "CD44"]:
        sub = df_all[df_all["model"] == m]
        row = {"model": m, "display_name": names[m]}
        for col, out_k in [
            ("t_optimal", "t_star"),
            ("auc", "auc"),
            ("sens_fixed05", "sens_05"),
            ("sens_youden", "sens_cal"),
            ("spec_fixed05", "spec_05"),
            ("spec_youden", "spec_cal"),
            ("bacc_fixed05", "bacc_05"),
            ("bacc_youden", "bacc_cal"),
            ("f1_fixed05", "f1_05"),
            ("f1_youden", "f1_cal"),
        ]:
            mu, sd = sub[col].mean(), sub[col].std(ddof=1)
            row[f"{out_k}_mean"] = round(mu, 6)
            row[f"{out_k}_sd"] = round(sd, 6)
            row[f"{out_k}_str"] = f"{mu:.3f} ± {sd:.3f}"
        sum_rows.append(row)

    df_sum = pd.DataFrame(sum_rows)
    df_sum.to_csv(BASE_DIR / "full_cohort_youden_summary.csv", index=False)
    print(f"  Saved full_cohort_youden_summary.csv & full_cohort_youden_folds.csv in {time.time() - t0:.1f}s", flush=True)
    print(df_sum[["display_name", "t_star_str", "auc_str", "sens_05_str", "sens_cal_str", "spec_cal_str", "f1_cal_str"]].to_string(index=False), flush=True)


# ------------------------------------------------------------------------------
# PART 3: Leakage & Synthetic Multi-Draw Noise Benchmark (Table S7 + Figure 1B)
# ------------------------------------------------------------------------------
def eval_fixed_models_15fold(X_mat, y, global_k=None, seeds=SEEDS):
    if global_k is not None:
        sel = SelectKBest(f_classif, k=global_k).fit(X_mat, y)
        X_use = sel.transform(X_mat)
    else:
        X_use = X_mat

    aucs = {"LogReg": [], "RF": [], "SVM": []}
    for seed in seeds:
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for tr, te in cv.split(X_use, y):
            if global_k is None:
                sel_f = SelectKBest(f_classif, k=50).fit(X_use[tr], y[tr])
                X_tr, X_te = sel_f.transform(X_use[tr]), sel_f.transform(X_use[te])
            else:
                X_tr, X_te = X_use[tr], X_use[te]
            sc = StandardScaler().fit(X_tr)
            X_tr_s, X_te_s = sc.transform(X_tr), sc.transform(X_te)

            clf_lr = LogisticRegression(
                penalty="elasticnet", solver="saga", l1_ratio=0.5,
                C=0.1, class_weight="balanced", max_iter=3000, random_state=0,
            ).fit(X_tr_s, y[tr])
            clf_rf = RandomForestClassifier(
                n_estimators=100, class_weight="balanced_subsample",
                min_samples_leaf=3, max_depth=None, random_state=0, n_jobs=-1,
            ).fit(X_tr_s, y[tr])
            clf_svm = SVC(
                kernel="rbf", C=1.0, class_weight="balanced",
                probability=True, random_state=0,
            ).fit(X_tr_s, y[tr])

            aucs["LogReg"].append(roc_auc_score(y[te], clf_lr.predict_proba(X_te_s)[:, 1]))
            aucs["RF"].append(roc_auc_score(y[te], clf_rf.predict_proba(X_te_s)[:, 1]))
            aucs["SVM"].append(roc_auc_score(y[te], clf_svm.predict_proba(X_te_s)[:, 1]))
    return aucs


def run_part3_leakage_and_noise(clin, expr):
    print("\n[Part 3] Running real-data leakage & 10-draw synthetic Gaussian noise benchmark...", flush=True)
    t0 = time.time()
    keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
    y = keep.bone.values.astype(int)
    X = expr[keep.GSM.values].T.values

    # Row 1: Strict in-fold nested CV from oof_fold_metrics_all_models.csv
    df_folds = pd.read_csv(BASE_DIR / "oof_fold_metrics_all_models.csv")
    row1 = {
        "LogReg": df_folds["auc_LogReg"].values,
        "RF": df_folds["auc_RF"].values,
        "SVM": df_folds["auc_SVM"].values,
    }
    # Row 2 & 3: Global un-nested screening on real data (k=50, k=200)
    row2 = eval_fixed_models_15fold(X, y, global_k=50, seeds=SEEDS)
    row3 = eval_fixed_models_15fold(X, y, global_k=200, seeds=SEEDS)

    # Row 4: Synthetic Gaussian noise N(0,1), strict in-fold screening across 10 independent draws
    noise_infold = {"LogReg": [], "RF": [], "SVM": []}
    for d in range(10):
        rng = np.random.RandomState(100 + d)
        X_noise = rng.randn(len(y), X.shape[1])
        res_d = eval_fixed_models_15fold(X_noise, y, global_k=None, seeds=[42])
        for m in ["LogReg", "RF", "SVM"]:
            noise_infold[m].extend(res_d[m])

    # Row 5: Synthetic Gaussian noise N(0,1), global un-nested screening (k=50)
    X_noise_leaky = np.random.RandomState(42).randn(len(y), X.shape[1])
    row5 = eval_fixed_models_15fold(X_noise_leaky, y, global_k=50, seeds=SEEDS)

    rows = []
    specs = [
        ("GSE2034 real data (p = 22,283)", "Strict in-fold screening (leakage-free)", row1, 15),
        ("GSE2034 real data (p = 22,283)", "Global un-nested screening (k = 50)", row2, 15),
        ("GSE2034 real data (p = 22,283)", "Global un-nested screening (k = 200)", row3, 15),
        ("Synthetic Gaussian noise N(0, 1)", "Strict in-fold screening (10 noise draws)", noise_infold, 50),
        ("Synthetic Gaussian noise N(0, 1)", "Global un-nested screening (k = 50)", row5, 15),
    ]
    for ds, proto, dct, n_eval in specs:
        rec = {"dataset": ds, "protocol": proto, "n_folds_eval": n_eval}
        for m, k in [("LogReg", "logreg"), ("RF", "rf"), ("SVM", "svm")]:
            vals = np.array(dct[m])
            mu, sd = float(np.mean(vals)), float(np.std(vals, ddof=1))
            rec[f"{k}_mean"] = round(mu, 6)
            rec[f"{k}_sd"] = round(sd, 6)
            rec[f"{k}_str"] = f"{mu:.3f} ± {sd:.3f}"
        rows.append(rec)

    df_ln = pd.DataFrame(rows)
    df_ln.to_csv(BASE_DIR / "leakage_and_noise_benchmark.csv", index=False)
    print(f"  Saved leakage_and_noise_benchmark.csv in {time.time() - t0:.1f}s", flush=True)
    print(df_ln[["dataset", "protocol", "logreg_str", "rf_str", "svm_str"]].to_string(index=False), flush=True)


# ------------------------------------------------------------------------------
# PART 4: Secondary Analysis (N=286: 69 bone vs. all 217 non-bone)
# ------------------------------------------------------------------------------
def run_part4_secondary_cohort(clin, expr):
    print("\n[Part 4] Running secondary cohort (N=286) nested CV...", flush=True)
    t0 = time.time()
    y = clin.bone.values.astype(int)
    X = expr[clin.GSM.values].T.values

    rows_out = []
    for m in ["LogReg", "RF", "SVM"]:
        fold_metrics = []
        for seed in SEEDS:
            outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
            for fold, (tr, te) in enumerate(outer.split(X, y)):
                inner = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
                pipe, grid = get_model_specs(m, rf_jobs=1)
                gs = GridSearchCV(pipe, grid, cv=inner, scoring="roc_auc", n_jobs=-1)
                gs.fit(X[tr], y[tr])
                p = gs.predict_proba(X[te])[:, 1]
                pred = (p >= 0.5).astype(int)
                sens, spec, bacc, f1 = calc_threshold_metrics(y[te], pred)
                fold_metrics.append({
                    "auc": roc_auc_score(y[te], p),
                    "bacc": bacc,
                    "sens": sens,
                    "spec": spec,
                    "f1": f1,
                })
        df_m = pd.DataFrame(fold_metrics)
        rec = {"Model": m}
        for col, lbl in [("auc", "AUC"), ("bacc", "Balanced Acc"), ("sens", "SENS"), ("spec", "SPEC"), ("f1", "F1")]:
            mu, sd = df_m[col].mean(), df_m[col].std(ddof=1)
            rec[f"{col}_mean"] = round(mu, 6)
            rec[f"{col}_sd"] = round(sd, 6)
            rec[lbl] = f"{mu:.3f} ± {sd:.3f}"
        rows_out.append(rec)

    df_sec = pd.DataFrame(rows_out)
    df_sec.to_csv(BASE_DIR / "results_table_secondary.csv", index=False)
    print(f"  Saved results_table_secondary.csv in {time.time() - t0:.1f}s", flush=True)
    print(df_sec[["Model", "AUC", "Balanced Acc", "SENS", "SPEC", "F1"]].to_string(index=False), flush=True)


# ------------------------------------------------------------------------------
# PART 5: 100-Permutation Elastic-Net Null & Summary for All 3 Models
# ------------------------------------------------------------------------------
def eval_logreg_seed42_single(X, y_labels):
    pipe, grid = get_model_specs("LogReg", rf_jobs=1)
    outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    aucs = []
    for tr, te in outer.split(X, y_labels):
        inner = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        gs = GridSearchCV(pipe, grid, cv=inner, scoring="roc_auc", n_jobs=1)
        gs.fit(X[tr], y_labels[tr])
        p = gs.predict_proba(X[te])[:, 1]
        aucs.append(roc_auc_score(y_labels[te], p))
    return float(np.mean(aucs))


def run_part5_permutation_null(clin, expr):
    print("\n[Part 5] Running 100-permutation Elastic-Net null (seed=42) & consolidating all 3 models...", flush=True)
    t0 = time.time()
    keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
    y = keep.bone.values.astype(int)
    X = expr[keep.GSM.values].T.values

    # Exact same RandomState(42) permutation sequence as null_rf_svm.py
    rng = np.random.RandomState(42)
    y_perms = [rng.permutation(y) for _ in range(100)]

    null_lr = Parallel(n_jobs=-1, verbose=0)(
        delayed(eval_logreg_seed42_single)(X, yp) for yp in y_perms
    )

    df_rf_svm = pd.read_csv(BASE_DIR / "label_shuffle_null_rf_svm.csv")
    assert len(df_rf_svm) == 100, f"Expected 100 rows in label_shuffle_null_rf_svm.csv, got {len(df_rf_svm)}"

    df_all3 = pd.DataFrame({
        "perm_idx": np.arange(100),
        "null_logreg": null_lr,
        "null_rf": df_rf_svm["null_rf"].values,
        "null_svm": df_rf_svm["null_svm"].values,
    })
    df_all3.to_csv(BASE_DIR / "label_shuffle_null_all3.csv", index=False)

    # Compute exact real seed-42 AUCs from oof_fold_metrics_all_models.csv
    df_folds = pd.read_csv(BASE_DIR / "oof_fold_metrics_all_models.csv")
    s42 = df_folds[df_folds["seed"] == 42]
    real_s42 = {
        "LogReg": float(s42["auc_LogReg"].mean()),
        "RF": float(s42["auc_RF"].mean()),
        "SVM": float(s42["auc_SVM"].mean()),
    }

    sum_rows = []
    for m, col in [("LogReg", "null_logreg"), ("RF", "null_rf"), ("SVM", "null_svm")]:
        arr = df_all3[col].values
        r_auc = real_s42[m]
        b_cnt = int(np.sum(arr >= r_auc))
        p_emp = float((b_cnt + 1) / (len(arr) + 1))
        sum_rows.append({
            "model": m,
            "seed42_real_auc": round(r_auc, 6),
            "null_mean": round(float(np.mean(arr)), 6),
            "null_sd": round(float(np.std(arr, ddof=1)), 6),
            "null_max": round(float(np.max(arr)), 6),
            "n_exceeding": b_cnt,
            "n_perms": len(arr),
            "empirical_p": round(p_emp, 6),
        })
    df_ns = pd.DataFrame(sum_rows)
    df_ns.to_csv(BASE_DIR / "label_shuffle_null_summary.csv", index=False)
    print(f"  Saved label_shuffle_null_all3.csv & label_shuffle_null_summary.csv in {time.time() - t0:.1f}s", flush=True)
    print(df_ns.to_string(index=False), flush=True)


def main():
    t_start = time.time()
    clin, expr, gpl = load_base_data()
    run_part1_baselines_and_ttests(clin, expr, gpl)
    run_part2_full_cohort_youden(clin, expr, gpl)
    run_part3_leakage_and_noise(clin, expr)
    run_part4_secondary_cohort(clin, expr)
    run_part5_permutation_null(clin, expr)
    print(f"\n[DONE] Full traceability benchmark suite finished in {time.time() - t_start:.1f}s.", flush=True)


if __name__ == "__main__":
    main()
