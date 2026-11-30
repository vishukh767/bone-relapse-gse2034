#!/usr/bin/env python3
"""Sanity checks: (1) label-shuffle null for nested CV, (2) simple baselines (ER status, CD44 probes). Main cohort 69 vs 179."""
import warnings, numpy as np, pandas as pd
from sklearn.model_selection import StratifiedKFold, GridSearchCV
from sklearn.linear_model import LogisticRegression
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score, balanced_accuracy_score
warnings.filterwarnings('ignore')
clin = pd.read_csv('GSE2034_clinical_merged.csv')
expr = np.log2(pd.read_csv('expr.tsv', sep='\t', index_col=0).clip(lower=1e-3) + 1)
keep = clin[~((clin.relapse == 1) & (clin.bone == 0))].reset_index(drop=True)
y = keep.bone.values.astype(int); X = expr[keep.GSM.values].T.values; probes = expr.index.values
gpl = pd.read_csv('gpl96.tsv', sep='\t', dtype=str, usecols=['ID', 'Gene Symbol']).set_index('ID')['Gene Symbol']
# GPL96 maps exactly 8 probes to CD44: 204489_s_at, 204490_s_at, 209835_x_at, 210916_s_at, 212014_x_at, 212063_at, 216056_at, 217523_at
# Probe 222077_s_at maps to RACGAP1 and is not in this set.
cd44 = [i for i, p in enumerate(probes) if gpl.get(p) == 'CD44']
print('CD44 probes evaluated (', len(cd44), '):', [probes[i] for i in cd44], flush=True)
er = (keep['ER Status'] == 'ER+').astype(float).values.reshape(-1, 1)
print('ER+ in bone:', er[y == 1].mean().round(3), ' ER+ in control:', er[y == 0].mean().round(3), flush=True)

def cv_simple(F, seeds=(42, 123, 456)):
    out = []
    for s in seeds:
        for tr, te in StratifiedKFold(5, shuffle=True, random_state=s).split(F, y):
            sc = StandardScaler().fit(F[tr]); m = LogisticRegression(class_weight='balanced', C=1.0).fit(sc.transform(F[tr]), y[tr])
            p = m.predict_proba(sc.transform(F[te]))[:, 1]
            out.append((roc_auc_score(y[te], p), balanced_accuracy_score(y[te], (p >= .5).astype(int))))
    a = np.array(out); return a[:, 0].mean(), a[:, 0].std(), a[:, 1].mean(), a[:, 1].std()
rows = []
for name, F in [('ER status only', er), ('CD44 probes (8, mean of z)', X[:, cd44].mean(1, keepdims=True)),
                ('CD44 probes (8, all)', X[:, cd44]), ('ER + CD44 probes', np.hstack([er, X[:, cd44]]))]:
    a, sa, b, sb = cv_simple(F); rows.append({'Baseline': name, 'AUC': f'{a:.3f} ± {sa:.3f}', 'Balanced Acc': f'{b:.3f} ± {sb:.3f}'}); print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv('baselines.csv', index=False)

def nested_auc(yy, seed):
    pipe = Pipeline([('sel', SelectKBest(f_classif)), ('sc', StandardScaler()),
                     ('clf', LogisticRegression(penalty='elasticnet', solver='saga', l1_ratio=.5, class_weight='balanced', max_iter=3000))])
    grid = {'clf__C': [0.01, 0.1, 1], 'sel__k': [50, 200]}; aucs = []
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=seed).split(X, yy):
        gs = GridSearchCV(pipe, grid, cv=StratifiedKFold(5, shuffle=True, random_state=seed), scoring='roc_auc').fit(X[tr], yy[tr])
        aucs.append(roc_auc_score(yy[te], gs.predict_proba(X[te])[:, 1]))
    return np.mean(aucs)
real = nested_auc(y, 42); rng = np.random.RandomState(0); null = []
print('real LogReg AUC (seed 42):', round(real, 3), flush=True)
for i in range(20):
    null.append(nested_auc(rng.permutation(y), 42)); print(i + 1, round(null[-1], 3), flush=True)
null = np.array(null); pv = (1 + (null >= real).sum()) / (1 + len(null))
print(f'NULL mean={null.mean():.3f} sd={null.std():.3f} max={null.max():.3f} real={real:.3f} empirical p={pv:.3f}')
pd.DataFrame({'null_auc': null}).to_csv('label_shuffle_null.csv', index=False)
