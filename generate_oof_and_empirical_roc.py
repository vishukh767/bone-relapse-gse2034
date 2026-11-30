#!/usr/bin/env python3
"""
generate_oof_and_empirical_roc.py
Executes repeated 5x5 nested cross-validation on GSE2034 (N=248: 69 bone relapse, 179 relapse-free)
across seeds [42, 123, 456] for Elastic-Net, Random Forest, and RBF-SVM.
Saves exact raw out-of-fold predictions (744 rows) and generates Figure 1A empirical ROC curves.
"""
import sys, time, warnings, shutil
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.model_selection import StratifiedKFold, GridSearchCV
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score, balanced_accuracy_score, roc_curve

warnings.filterwarnings('ignore')

BIOTECH_DIR = Path(__file__).resolve().parent

# 1. Load data
print("Loading clinical data and expression matrix...", flush=True)
clin = pd.read_csv(BIOTECH_DIR / "GSE2034_clinical_merged.csv")
expr_path = BIOTECH_DIR / "expr.tsv.gz"
expr = pd.read_csv(expr_path, sep="\t", index_col=0)
expr = np.log2(expr.clip(lower=1e-3) + 1)

# Filter main comparison: drop patients with relapse==1 & bone==0
keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
y = keep.bone.values.astype(int)
gsm = keep.GSM.values
X = expr[gsm].T.values

print(f"Cohort filtered: N={len(keep)} (bone={y.sum()}, control={(y==0).sum()}), features={X.shape[1]}", flush=True)

# 2. Setup models
def get_pipeline_and_grid(model_name):
    if model_name == 'LogReg':
        clf = LogisticRegression(penalty='elasticnet', solver='saga', l1_ratio=0.5, class_weight='balanced', max_iter=3000, random_state=0)
        grid = {'clf__C': [0.01, 0.1, 1], 'sel__k': [50, 200]}
    elif model_name == 'RF':
        clf = RandomForestClassifier(n_estimators=100, class_weight='balanced_subsample', min_samples_leaf=3, random_state=0, n_jobs=-1)
        grid = {'clf__max_depth': [5, None], 'sel__k': [50, 200]}
    elif model_name == 'SVM':
        clf = SVC(kernel='rbf', class_weight='balanced', probability=True, random_state=0)
        grid = {'clf__C': [0.1, 1, 10], 'sel__k': [50, 200]}
    else:
        raise ValueError(f"Unknown model: {model_name}")
    
    pipe = Pipeline([
        ('sel', SelectKBest(f_classif)),
        ('sc', StandardScaler()),
        ('clf', clf)
    ])
    return pipe, grid

SEEDS = [42, 123, 456]
MODELS = ['LogReg', 'RF', 'SVM']

oof_records = []
fold_metrics = {m: [] for m in MODELS}

# 3. Execute nested CV
print("Starting repeated 5x5 nested cross-validation across seeds [42, 123, 456]...", flush=True)
total_start = time.time()

for seed in SEEDS:
    seed_start = time.time()
    outer_cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    
    for fold, (tr, te) in enumerate(outer_cv.split(X, y)):
        f_start = time.time()
        inner_cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        
        fold_probs = {}
        for m in MODELS:
            pipe, grid = get_pipeline_and_grid(m)
            gs = GridSearchCV(pipe, grid, cv=inner_cv, scoring='roc_auc', n_jobs=1)
            gs.fit(X[tr], y[tr])
            
            prob = gs.predict_proba(X[te])[:, 1]
            fold_probs[m] = prob
            
            auc = roc_auc_score(y[te], prob)
            bacc = balanced_accuracy_score(y[te], (prob >= 0.5).astype(int))
            fold_metrics[m].append({'seed': seed, 'fold': fold, 'auc': auc, 'bacc': bacc})
        
        # Record sample-level OOF predictions
        for i, idx in enumerate(te):
            oof_records.append({
                'seed': seed,
                'fold': fold,
                'GSM': gsm[idx],
                'y_true': y[idx],
                'prob_LogReg': fold_probs['LogReg'][i],
                'prob_RF': fold_probs['RF'][i],
                'prob_SVM': fold_probs['SVM'][i]
            })
            
        print(f"Seed {seed} | Fold {fold} done in {time.time()-f_start:.1f}s | "
              f"AUCs -> LogReg: {fold_metrics['LogReg'][-1]['auc']:.3f}, "
              f"RF: {fold_metrics['RF'][-1]['auc']:.3f}, "
              f"SVM: {fold_metrics['SVM'][-1]['auc']:.3f}", flush=True)

print(f"\nNested CV completed in {time.time()-total_start:.1f}s total.", flush=True)

# 4. Save OOF predictions DataFrame
df_oof = pd.DataFrame(oof_records)
print(f"Total OOF prediction rows: {len(df_oof)} (Expected: 744)")
assert len(df_oof) == 744, f"Expected 744 rows, got {len(df_oof)}"
assert list(df_oof.columns) == ['seed', 'fold', 'GSM', 'y_true', 'prob_LogReg', 'prob_RF', 'prob_SVM']

oof_csv_path = BIOTECH_DIR / "oof_predictions_nested_cv.csv"
df_oof.to_csv(oof_csv_path, index=False)
print(f"Saved: {oof_csv_path}")

# Copy to New folder as well
if NEW_FOLDER_DIR.exists():
    shutil.copy2(oof_csv_path, NEW_FOLDER_DIR / "oof_predictions_nested_cv.csv")
    print(f"Copied to: {NEW_FOLDER_DIR / 'oof_predictions_nested_cv.csv'}")

# Summary statistics
summary_stats = {}
for m in MODELS:
    df_m = pd.DataFrame(fold_metrics[m])
    mean_auc = df_m['auc'].mean()
    sd_auc = df_m['auc'].std()
    mean_bacc = df_m['bacc'].mean()
    sd_bacc = df_m['bacc'].std()
    summary_stats[m] = {'mean_auc': mean_auc, 'sd_auc': sd_auc, 'mean_bacc': mean_bacc, 'sd_bacc': sd_bacc}
    print(f"Model {m}: AUC = {mean_auc:.3f} +/- {sd_auc:.3f}, Balanced Acc = {mean_bacc:.3f} +/- {sd_bacc:.3f}")

# 5. Generate Figure 1A Empirical ROC
print("\nGenerating Figure 1A empirical step-function ROC curve...", flush=True)
plt.figure(figsize=(6.5, 6.0), dpi=300)

colors = {
    'RF': '#2b5c8f',       # Deep Blue
    'LogReg': '#d95f02',   # Vermilion/Orange
    'SVM': '#7570b3'       # Muted Purple
}
display_names = {
    'RF': 'Random Forest',
    'LogReg': 'Elastic-Net Logistic Reg.',
    'SVM': 'RBF Support Vector Machine'
}

# Plot chance line
plt.plot([0, 1], [0, 1], linestyle='--', color='#7f7f7f', lw=1.2, label='Chance (AUC = 0.500)')

# Order: RF first (highest AUC), then LogReg, then SVM
for m in ['RF', 'LogReg', 'SVM']:
    fpr, tpr, _ = roc_curve(df_oof['y_true'], df_oof[f'prob_{m}'])
    mean_auc = summary_stats[m]['mean_auc']
    sd_auc = summary_stats[m]['sd_auc']
    label = f"{display_names[m]} (AUC = {mean_auc:.3f} \u00b1 {sd_auc:.3f})"
    plt.plot(fpr, tpr, color=colors[m], lw=2.0, label=label)

plt.xlim([-0.01, 1.01])
plt.ylim([-0.01, 1.01])
plt.xlabel('False Positive Rate (1 - Specificity)', fontsize=11, fontweight='bold', labelpad=8)
plt.ylabel('True Positive Rate (Sensitivity)', fontsize=11, fontweight='bold', labelpad=8)
plt.title('Figure 1A: Empirical Out-of-Fold ROC Curves\n(Repeated 5\u00d75 Nested CV on GSE2034, N = 248, 15 Folds)', fontsize=11, fontweight='bold', pad=12)
plt.grid(True, linestyle=':', alpha=0.6)
plt.legend(loc='lower right', frameon=True, framealpha=0.92, edgecolor='#cccccc', fontsize=9.5)
plt.tight_layout()

fig_path = BIOTECH_DIR / "figure_1a_empirical_roc.png"
plt.savefig(fig_path, dpi=300)
plt.close()
print("\nAll tasks completed successfully!")
