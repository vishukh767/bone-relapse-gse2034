#!/usr/bin/env python3
import warnings
warnings.filterwarnings('ignore', category=FutureWarning)

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score

clin = pd.read_csv('GSE2034_clinical_merged.csv')
keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
y = keep.bone.values.astype(int)
n_samples = len(y)
n_features = 22283

np.random.seed(42)
X_noise = np.random.randn(n_samples, n_features)

print(f"Testing on PURE NOISE ({n_samples} samples, {n_features} features)...")

# 1. LEAKY CV (Select top 50 globally on pure noise)
sel_global = SelectKBest(f_classif, k=50).fit(X_noise, y)
X_leaky = sel_global.transform(X_noise)

leaky_aucs = []
for seed in [42, 123, 456]:
    cv = StratifiedKFold(5, shuffle=True, random_state=seed)
    for tr, te in cv.split(X_leaky, y):
        sc = StandardScaler().fit(X_leaky[tr])
        clf = LogisticRegression(C=0.1, class_weight='balanced')
        clf.fit(sc.transform(X_leaky[tr]), y[tr])
        p = clf.predict_proba(sc.transform(X_leaky[te]))[:, 1]
        leaky_aucs.append(roc_auc_score(y[te], p))

# 2. STRICT IN-FOLD CV (Select top 50 inside training folds only)
clean_aucs = []
for seed in [42, 123, 456]:
    cv = StratifiedKFold(5, shuffle=True, random_state=seed)
    for tr, te in cv.split(X_noise, y):
        sel_fold = SelectKBest(f_classif, k=50).fit(X_noise[tr], y[tr])
        X_tr = sel_fold.transform(X_noise[tr])
        X_te = sel_fold.transform(X_noise[te])
        sc = StandardScaler().fit(X_tr)
        clf = LogisticRegression(C=0.1, class_weight='balanced')
        clf.fit(sc.transform(X_tr), y[tr])
        p = clf.predict_proba(sc.transform(X_te))[:, 1]
        clean_aucs.append(roc_auc_score(y[te], p))

print(f"Pure Noise - Leaky Selection AUC:        {np.mean(leaky_aucs):.3f} ± {np.std(leaky_aucs):.3f}")
print(f"Pure Noise - Strict In-Fold (Clean) AUC: {np.mean(clean_aucs):.3f} ± {np.std(clean_aucs):.3f}")