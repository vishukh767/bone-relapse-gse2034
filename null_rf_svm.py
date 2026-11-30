#!/usr/bin/env python3
"""100-permutation empirical null for Random Forest and SVM."""
import numpy as np, pandas as pd, warnings
from sklearn.model_selection import StratifiedKFold, GridSearchCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score
warnings.filterwarnings('ignore')

clin = pd.read_csv('GSE2034_clinical_merged.csv')
expr = np.log2(pd.read_csv('expr.tsv.gz', sep='\t', index_col=0).clip(lower=1e-3) + 1)
keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
y = keep.bone.values.astype(int)
X = expr[keep.GSM.values].T.values

def evaluate_pipeline(clf, grid, y_labels, seed=42):
    pipe = Pipeline([('sel', SelectKBest(f_classif)), ('sc', StandardScaler()), ('clf', clf)])
    aucs = []
    outer = StratifiedKFold(5, shuffle=True, random_state=seed)
    for tr, te in outer.split(X, y_labels):
        gs = GridSearchCV(pipe, grid, cv=StratifiedKFold(5, shuffle=True, random_state=seed), scoring='roc_auc', n_jobs=-1)
        gs.fit(X[tr], y_labels[tr])
        p = gs.predict_proba(X[te])[:, 1]
        aucs.append(roc_auc_score(y_labels[te], p))
    return np.mean(aucs)

# Real performance on seed 42
rf_real = evaluate_pipeline(RandomForestClassifier(n_estimators=100, class_weight='balanced_subsample', min_samples_leaf=3, random_state=0),
                            {'clf__max_depth': [5, None], 'sel__k': [50, 200]}, y)
svm_real = evaluate_pipeline(SVC(kernel='rbf', class_weight='balanced', probability=True, random_state=0),
                             {'clf__C': [0.1, 1, 10], 'sel__k': [50, 200]}, y)

print(f"Real Seed 42 AUC -> RF: {rf_real:.3f}, SVM: {svm_real:.3f}")

# 100 permutations
rng = np.random.RandomState(42)
null_rf, null_svm = [], []
for i in range(100):
    y_perm = rng.permutation(y)
    null_rf.append(evaluate_pipeline(RandomForestClassifier(n_estimators=100, class_weight='balanced_subsample', min_samples_leaf=3, random_state=0),
                                     {'clf__max_depth': [5, None], 'sel__k': [50, 200]}, y_perm))
    null_svm.append(evaluate_pipeline(SVC(kernel='rbf', class_weight='balanced', probability=True, random_state=0),
                                      {'clf__C': [0.1, 1, 10], 'sel__k': [50, 200]}, y_perm))
    if (i + 1) % 10 == 0:
        print(f"Completed {i+1}/100 permutations...")

p_rf = (1 + np.sum(np.array(null_rf) >= rf_real)) / (1 + 100)
p_svm = (1 + np.sum(np.array(null_svm) >= svm_real)) / (1 + 100)

print(f"RF Null: mean={np.mean(null_rf):.3f}, max={np.max(null_rf):.3f}, empirical p={p_rf:.3f}")
print(f"SVM Null: mean={np.mean(null_svm):.3f}, max={np.max(null_svm):.3f}, empirical p={p_svm:.3f}")

pd.DataFrame({'null_rf': null_rf, 'null_svm': null_svm}).to_csv('label_shuffle_null_rf_svm.csv', index=False)
