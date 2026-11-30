#!/usr/bin/env python3
"""
run_er_positive_and_threshold_calibration.py
Executes repeated 5x5 nested cross-validation restricted to ER+ breast cancer patients (N=186: 57 bone relapse, 129 relapse-free)
across seeds [42, 123, 456] for Elastic-Net, Random Forest, SVM, and the CD44 baseline.
Implements in-fold Youden's J threshold calibration and compares fixed 0.5 vs. calibrated thresholds.
"""
import sys, time, warnings, shutil
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, cross_val_predict, GridSearchCV
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score, balanced_accuracy_score, confusion_matrix, f1_score, roc_curve

warnings.filterwarnings('ignore')

BIOTECH_DIR = Path(__file__).resolve().parent

# 1. Load data & filter to ER+
print("Loading data...", flush=True)
clin = pd.read_csv(BIOTECH_DIR / "GSE2034_clinical_merged.csv")
expr_path = BIOTECH_DIR / "expr.tsv.gz"
expr = pd.read_csv(expr_path, sep="\t", index_col=0)
expr = np.log2(expr.clip(lower=1e-3) + 1)

# Drop other-site relapses, then filter to ER+
keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
er_pos = keep[keep["ER Status"] == "ER+"].reset_index(drop=True)

y = er_pos.bone.values.astype(int)
gsm = er_pos.GSM.values
X = expr[gsm].T.values

print(f"Cohort filtered: Total ER+ N={len(y)} | Bone relapse (y=1)={y.sum()} ({y.mean()*100:.1f}%) | Relapse-free (y=0)={(y==0).sum()} ({(1-y.mean())*100:.1f}%)", flush=True)

# CD44 probes feature
gpl = pd.read_csv(BIOTECH_DIR / "gpl96.tsv", sep="\t", dtype=str, usecols=["ID", "Gene Symbol"]).set_index("ID")["Gene Symbol"]
cd44_probes = [i for i, p in enumerate(expr.index.values) if gpl.get(p) == "CD44"]
F_cd44 = X[:, cd44_probes].mean(axis=1, keepdims=True)

# 2. Model definitions
def get_model_specs(model_name):
    if model_name == "CD44":
        pipe = Pipeline([
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", C=1.0, random_state=0))
        ])
        grid = None
        data = F_cd44
    elif model_name == "LogReg":
        pipe = Pipeline([
            ("sel", SelectKBest(f_classif)),
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(penalty="elasticnet", solver="saga", l1_ratio=0.5, class_weight="balanced", max_iter=3000, random_state=0))
        ])
        grid = {"clf__C": [0.01, 0.1, 1], "sel__k": [50, 200]}
        data = X
    elif model_name == "RF":
        pipe = Pipeline([
            ("sel", SelectKBest(f_classif)),
            ("sc", StandardScaler()),
            ("clf", RandomForestClassifier(n_estimators=100, class_weight="balanced_subsample", min_samples_leaf=3, random_state=0, n_jobs=-1))
        ])
        grid = {"clf__max_depth": [5, None], "sel__k": [50, 200]}
        data = X
    elif model_name == "SVM":
        pipe = Pipeline([
            ("sel", SelectKBest(f_classif)),
            ("sc", StandardScaler()),
            ("clf", SVC(kernel="rbf", class_weight="balanced", probability=True, random_state=0))
        ])
        grid = {"clf__C": [0.1, 1, 10], "sel__k": [50, 200]}
        data = X
    else:
        raise ValueError(f"Unknown model: {model_name}")
    return pipe, grid, data

SEEDS = [42, 123, 456]
MODELS = ["CD44", "LogReg", "RF", "SVM"]

fold_records = []
total_start = time.time()

print("\nStarting repeated 5x5 nested cross-validation with in-fold Youden calibration on ER+ cohort...", flush=True)

for seed in SEEDS:
    outer_cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    for fold, (tr, te) in enumerate(outer_cv.split(X, y)):
        f_start = time.time()
        inner_cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        
        for m in MODELS:
            pipe, grid, data = get_model_specs(m)
            
            # Step A: Hyperparameter tuning / fitting on training fold
            if grid is not None:
                gs = GridSearchCV(pipe, grid, cv=inner_cv, scoring="roc_auc", n_jobs=1)
                gs.fit(data[tr], y[tr])
                best_estimator = gs.best_estimator_
            else:
                pipe.fit(data[tr], y[tr])
                best_estimator = pipe
            
            # Step B: In-fold training OOF cross-validation for threshold selection
            p_train_oof = cross_val_predict(best_estimator, data[tr], y[tr], cv=inner_cv, method="predict_proba")[:, 1]
            fpr, tpr, th = roc_curve(y[tr], p_train_oof)
            youden_j = tpr - fpr
            
            # Best threshold maximizing Youden's J (ignore th[0]=inf)
            valid_idx = np.argmax(youden_j[1:]) + 1
            t_star = float(th[valid_idx])
            j_star = float(youden_j[valid_idx])
            
            # Step C: Evaluate on held-out outer test fold
            p_test = best_estimator.predict_proba(data[te])[:, 1]
            auc = roc_auc_score(y[te], p_test)
            
            def calc_metrics(pred):
                tn, fp, fn, tp = confusion_matrix(y[te], pred, labels=[0, 1]).ravel()
                sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
                spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
                bacc = balanced_accuracy_score(y[te], pred)
                f1 = f1_score(y[te], pred, zero_division=0)
                return sens, spec, bacc, f1
            
            pred_05 = (p_test >= 0.5).astype(int)
            pred_cal = (p_test >= t_star).astype(int)
            
            sens_05, spec_05, bacc_05, f1_05 = calc_metrics(pred_05)
            sens_cal, spec_cal, bacc_cal, f1_cal = calc_metrics(pred_cal)
            
            fold_records.append({
                "seed": seed,
                "fold": fold,
                "model": m,
                "t_optimal": t_star,
                "youden_J_train": j_star,
                "auc": auc,
                "sens_fixed05": sens_05,
                "spec_fixed05": spec_05,
                "bacc_fixed05": bacc_05,
                "f1_fixed05": f1_05,
                "sens_youden": sens_cal,
                "spec_youden": spec_cal,
                "bacc_youden": bacc_cal,
                "f1_youden": f1_cal
            })
            
        print(f"Seed {seed} | Fold {fold} ({time.time()-f_start:.1f}s) completed.", flush=True)

print(f"\nAll 15 folds completed in {time.time()-total_start:.1f}s total.", flush=True)

df_all = pd.DataFrame(fold_records)

# 3. Compute Summary Statistics across the 15 folds for each model
summary_list = []
display_names = {
    "RF": "Random Forest (22,283 probes)",
    "LogReg": "Elastic-Net Logistic Reg. (22,283 probes)",
    "SVM": "RBF Support Vector Machine (22,283 probes)",
    "CD44": "CD44 Mean Baseline (8 probes)"
}

for m in ["RF", "LogReg", "SVM", "CD44"]:
    sub = df_all[df_all["model"] == m]
    summary_list.append({
        "Model": display_names[m],
        "Optimal Threshold t*": f"{sub['t_optimal'].mean():.3f} ± {sub['t_optimal'].std():.3f}",
        "ROC-AUC": f"{sub['auc'].mean():.3f} ± {sub['auc'].std():.3f}",
        "Sens @ 0.5": f"{sub['sens_fixed05'].mean():.3f} ± {sub['sens_fixed05'].std():.3f}",
        "Sens @ Youden t*": f"{sub['sens_youden'].mean():.3f} ± {sub['sens_youden'].std():.3f}",
        "Spec @ 0.5": f"{sub['spec_fixed05'].mean():.3f} ± {sub['spec_fixed05'].std():.3f}",
        "Spec @ Youden t*": f"{sub['spec_youden'].mean():.3f} ± {sub['spec_youden'].std():.3f}",
        "BAcc @ 0.5": f"{sub['bacc_fixed05'].mean():.3f} ± {sub['bacc_fixed05'].std():.3f}",
        "BAcc @ Youden t*": f"{sub['bacc_youden'].mean():.3f} ± {sub['bacc_youden'].std():.3f}",
        "F1 @ 0.5": f"{sub['f1_fixed05'].mean():.3f} ± {sub['f1_fixed05'].std():.3f}",
        "F1 @ Youden t*": f"{sub['f1_youden'].mean():.3f} ± {sub['f1_youden'].std():.3f}"
    })

df_summary = pd.DataFrame(summary_list)

# 4. Save results to CSV
output_csv = BIOTECH_DIR / "er_positive_subgroup_and_thresholds.csv"
with open(output_csv, "w", encoding="utf-8") as f:
    f.write("# ==============================================================================\n")
    f.write("# ER-POSITIVE SUBGROUP ANALYSIS (GSE2034, N = 186: 57 BONE RELAPSE, 129 RELAPSE-FREE)\n")
    f.write("# COMPARISON OF FIXED 0.5 THRESHOLD VS. IN-FOLD YOUDEN-CALIBRATED THRESHOLD\n")
    f.write("# ==============================================================================\n")
    f.write("# SECTION 1: 15-FOLD SUMMARY METRICS (MEAN ± SD)\n")
    f.write("# ==============================================================================\n")
    df_summary.to_csv(f, index=False)
    f.write("\n# ==============================================================================\n")
    f.write("# SECTION 2: FOLD-LEVEL METRICS ACROSS ALL 15 REPEATED NESTED CV SPLITS\n")
    f.write("# ==============================================================================\n")
    df_all.to_csv(f, index=False)

print(f"Results saved to: {output_csv}")

print("\n" + "="*95)
print("ER+ SUBGROUP: FIXED 0.5 VS. IN-FOLD YOUDEN CALIBRATED THRESHOLDS (15 FOLDS MEAN ± SD)")
print("="*95)
print(df_summary.to_string(index=False))
