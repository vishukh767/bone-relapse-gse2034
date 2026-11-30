#!/usr/bin/env python3
"""
run_infold_baseline_and_ttest.py
Implements the strictly in-fold single-gene baseline and computes the
Nadeau-Bengio (2003) corrected resampled t-test across 15 repeated outer folds.
"""
import sys, shutil
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.model_selection import StratifiedKFold
from sklearn.linear_model import LogisticRegression
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score, balanced_accuracy_score

BIOTECH_DIR = Path(__file__).resolve().parent

# 1. Load data
print("Loading data...", flush=True)
clin = pd.read_csv(BIOTECH_DIR / "GSE2034_clinical_merged.csv")
expr_path = BIOTECH_DIR / "expr.tsv.gz"
expr = pd.read_csv(expr_path, sep="\t", index_col=0)
expr = np.log2(expr.clip(lower=1e-3) + 1)

# Filter main comparison: drop patients with relapse==1 & bone==0
keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
y = keep.bone.values.astype(int)
gsm = keep.GSM.values
X = expr[gsm].T.values
probes = expr.index.values

# GPL96 probe annotation
gpl = pd.read_csv(BIOTECH_DIR / "gpl96.tsv", sep="\t", dtype=str, usecols=["ID", "Gene Symbol"]).set_index("ID")["Gene Symbol"]
cd44_probes = [i for i, p in enumerate(probes) if gpl.get(p) == "CD44"]
F_cd44 = X[:, cd44_probes].mean(axis=1, keepdims=True)

# Load existing out-of-fold predictions for RF and LogReg
oof_path = BIOTECH_DIR / "oof_predictions_nested_cv.csv"
oof = pd.read_csv(oof_path)

SEEDS = [42, 123, 456]
fold_records = []

print("Running In-Fold Single-Probe and CD44 baselines across 15 folds...", flush=True)

for seed in SEEDS:
    outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    for fold, (tr, te) in enumerate(outer.split(X, y)):
        # 1. RF and LogReg from existing OOF
        grp = oof[(oof["seed"] == seed) & (oof["fold"] == fold)]
        auc_rf = roc_auc_score(grp["y_true"], grp["prob_RF"])
        bacc_rf = balanced_accuracy_score(grp["y_true"], (grp["prob_RF"] >= 0.5).astype(int))
        auc_lr = roc_auc_score(grp["y_true"], grp["prob_LogReg"])
        bacc_lr = balanced_accuracy_score(grp["y_true"], (grp["prob_LogReg"] >= 0.5).astype(int))
        
        # 2. CD44 Mean Baseline
        sc_cd44 = StandardScaler().fit(F_cd44[tr])
        clf_cd44 = LogisticRegression(class_weight="balanced", C=1.0, random_state=0)
        clf_cd44.fit(sc_cd44.transform(F_cd44[tr]), y[tr])
        p_cd44 = clf_cd44.predict_proba(sc_cd44.transform(F_cd44[te]))[:, 1]
        auc_cd44 = roc_auc_score(y[te], p_cd44)
        bacc_cd44 = balanced_accuracy_score(y[te], (p_cd44 >= 0.5).astype(int))
        
        # 3. In-Fold Best Single Probe Pipeline
        pipe_single = Pipeline([
            ("sel", SelectKBest(f_classif, k=1)),
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", C=1.0, random_state=0))
        ])
        pipe_single.fit(X[tr], y[tr])
        p_single = pipe_single.predict_proba(X[te])[:, 1]
        auc_single = roc_auc_score(y[te], p_single)
        bacc_single = balanced_accuracy_score(y[te], (p_single >= 0.5).astype(int))
        
        sel_idx = pipe_single.named_steps["sel"].get_support(indices=True)[0]
        sel_probe = probes[sel_idx]
        sel_gene = gpl.get(sel_probe, "Unknown")
        
        fold_records.append({
            "seed": seed,
            "fold": fold,
            "selected_probe": sel_probe,
            "selected_gene": sel_gene,
            "auc_RF": auc_rf,
            "auc_LogReg": auc_lr,
            "auc_CD44": auc_cd44,
            "auc_InFoldSingle": auc_single,
            "bacc_RF": bacc_rf,
            "bacc_LogReg": bacc_lr,
            "bacc_CD44": bacc_cd44,
            "bacc_InFoldSingle": bacc_single,
            "diff_RF_minus_InFoldSingle": auc_rf - auc_single,
            "diff_RF_minus_CD44": auc_rf - auc_cd44,
            "diff_LogReg_minus_InFoldSingle": auc_lr - auc_single
        })

df_folds = pd.DataFrame(fold_records)

# 2. Compute Summary Statistics
summary_rows = [
    {
        "Model / Baseline": "Random Forest (22,283 probes)",
        "Mean AUC": f"{df_folds['auc_RF'].mean():.3f} ± {df_folds['auc_RF'].std():.3f}",
        "Mean Balanced Acc": f"{df_folds['bacc_RF'].mean():.3f} ± {df_folds['bacc_RF'].std():.3f}"
    },
    {
        "Model / Baseline": "Elastic-Net Logistic Reg. (22,283 probes)",
        "Mean AUC": f"{df_folds['auc_LogReg'].mean():.3f} ± {df_folds['auc_LogReg'].std():.3f}",
        "Mean Balanced Acc": f"{df_folds['bacc_LogReg'].mean():.3f} ± {df_folds['bacc_LogReg'].std():.3f}"
    },
    {
        "Model / Baseline": "CD44 Mean Baseline (8 probes)",
        "Mean AUC": f"{df_folds['auc_CD44'].mean():.3f} ± {df_folds['auc_CD44'].std():.3f}",
        "Mean Balanced Acc": f"{df_folds['bacc_CD44'].mean():.3f} ± {df_folds['bacc_CD44'].std():.3f}"
    },
    {
        "Model / Baseline": "In-Fold Best Single Probe (1 probe)",
        "Mean AUC": f"{df_folds['auc_InFoldSingle'].mean():.3f} ± {df_folds['auc_InFoldSingle'].std():.3f}",
        "Mean Balanced Acc": f"{df_folds['bacc_InFoldSingle'].mean():.3f} ± {df_folds['bacc_InFoldSingle'].std():.3f}"
    }
]
df_summary = pd.DataFrame(summary_rows)

# 3. Compute Probe Selection Frequencies
probe_counts = df_folds.groupby(["selected_probe", "selected_gene"]).size().reset_index(name="selection_count")
probe_counts["selection_frequency"] = (probe_counts["selection_count"] / len(df_folds)).apply(lambda x: f"{x*100:.1f}%")
probe_counts = probe_counts.sort_values("selection_count", ascending=False).reset_index(drop=True)

# 4. Nadeau-Bengio (2003) Corrected Resampled t-test
# t = mean(diff) / sqrt( (1/K + n_test/n_train) * var(diff) )
# K = 15, n_train = 198, n_test = 50, df = K - 1 = 14
K = 15
n_train = 198
n_test = 50
df_ttest = K - 1
correction_factor = (1.0 / K) + (float(n_test) / n_train)

comparisons = [
    ("Random Forest vs. In-Fold Best Single Probe", df_folds["diff_RF_minus_InFoldSingle"].values),
    ("Random Forest vs. CD44 Mean Baseline", df_folds["diff_RF_minus_CD44"].values),
    ("Elastic-Net vs. In-Fold Best Single Probe", df_folds["diff_LogReg_minus_InFoldSingle"].values)
]

ttest_rows = []
for name, diff in comparisons:
    mean_diff = np.mean(diff)
    var_diff = np.var(diff, ddof=1)
    se_corrected = np.sqrt(correction_factor * var_diff)
    t_stat = mean_diff / se_corrected
    p_val = 2.0 * stats.t.sf(np.abs(t_stat), df=df_ttest)
    
    ttest_rows.append({
        "Comparison": name,
        "Mean Difference": f"{mean_diff:+.4f}",
        "Variance (ddof=1)": f"{var_diff:.4f}",
        "Correction Factor": f"{correction_factor:.4f}",
        "Corrected SE": f"{se_corrected:.4f}",
        "t-statistic": f"{t_stat:.3f}",
        "df": df_ttest,
        "p-value (two-tailed)": f"{p_val:.4f}",
        "Significant at alpha=0.05": "Yes" if p_val < 0.05 else "No"
    })

df_ttest_res = pd.DataFrame(ttest_rows)

# 5. Format comprehensive CSV
output_csv_path = BIOTECH_DIR / "baseline_comparison_infold_probe.csv"
with open(output_csv_path, "w", encoding="utf-8") as f:
    f.write("# ==============================================================================\n")
    f.write("# SECTION 1: FOLD-LEVEL PERFORMANCE ACROSS 15 OUTER EVALUATION SPLITS\n")
    f.write("# ==============================================================================\n")
    df_folds.to_csv(f, index=False)
    f.write("\n# ==============================================================================\n")
    f.write("# SECTION 2: SUMMARY METRICS ACROSS ALL 15 FOLDS (MEAN ± SD)\n")
    f.write("# ==============================================================================\n")
    df_summary.to_csv(f, index=False)
    f.write("\n# ==============================================================================\n")
    f.write("# SECTION 3: IN-FOLD BEST PROBE SELECTION FREQUENCIES (N = 15 FOLDS)\n")
    f.write("# ==============================================================================\n")
    probe_counts.to_csv(f, index=False)
    f.write("\n# ==============================================================================\n")
    f.write("# SECTION 4: NADEAU-BENGIO (2003) CORRECTED RESAMPLED T-TEST\n")
    f.write("# Formula: t = mean(diff) / sqrt( (1/K + n_test/n_train) * var(diff) )\n")
    f.write("# Parameters: K = 15, n_train = 198, n_test = 50, df = 14\n")
    f.write("# ==============================================================================\n")
    df_ttest_res.to_csv(f, index=False)

print(f"Results saved to: {output_csv_path}")

# Also print console report
print("\n" + "="*80)
print("SUMMARY METRICS (MEAN ± SD):")
print("="*80)
print(df_summary.to_string(index=False))

print("\n" + "="*80)
print("IN-FOLD PROBE SELECTION FREQUENCY:")
print("="*80)
print(probe_counts.to_string(index=False))

print("\n" + "="*80)
print("NADEAU-BENGIO (2003) CORRECTED RESAMPLED T-TEST RESULTS:")
print("="*80)
print(df_ttest_res.to_string(index=False))
