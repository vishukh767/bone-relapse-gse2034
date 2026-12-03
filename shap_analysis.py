#!/usr/bin/env python3
"""SHAP summary for the random forest (main comparison). Run in the same folder as the data files:
    pip install shap scikit-learn pandas matplotlib
    python shap_analysis.py
SHAP values are computed on held-out outer folds (seed 42) using only probes selected in that fold's training data."""
import warnings, numpy as np, pandas as pd, shap
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from sklearn.model_selection import StratifiedKFold, GridSearchCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
warnings.filterwarnings('ignore')
clin = pd.read_csv('GSE2034_clinical_merged.csv')
expr = np.log2(pd.read_csv('expr.tsv.gz', sep='\t', index_col=0).clip(lower=1e-3) + 1)
keep = clin[~((clin.relapse == 1) & (clin.bone == 0))]
y = keep.bone.values.astype(int); X = expr[keep.GSM.values].T.values; probes = expr.index.values
gpl = pd.read_csv('gpl96.tsv', sep='\t', dtype=str, usecols=['ID', 'Gene Symbol']).set_index('ID')['Gene Symbol']
name = lambda p: (gpl.get(p) or p).split(' /// ')[0] if isinstance(gpl.get(p), str) else p
sv = {}   # probe -> (list of shap values, list of feature values) over held-out samples where selected
for tr, te in StratifiedKFold(5, shuffle=True, random_state=42).split(X, y):
    pipe = Pipeline([('sel', SelectKBest(f_classif)), ('sc', StandardScaler()),
                     ('clf', RandomForestClassifier(n_estimators=100, class_weight='balanced_subsample', min_samples_leaf=3, random_state=0, n_jobs=-1))])
    b = GridSearchCV(pipe, {'clf__max_depth': [5, None], 'sel__k': [50, 200]}, cv=StratifiedKFold(5, shuffle=True, random_state=42), scoring='roc_auc').fit(X[tr], y[tr]).best_estimator_
    idx = b.named_steps['sel'].get_support(indices=True)
    Z = b.named_steps['sc'].transform(b.named_steps['sel'].transform(X[te]))
    s = shap.TreeExplainer(b.named_steps['clf']).shap_values(Z)
    s = s[1] if isinstance(s, list) else (s[:, :, 1] if np.ndim(s) == 3 else s)     # class 1 = bone relapse
    for k, j in enumerate(idx): sv.setdefault(j, ([], []))[0].extend(s[:, k]); sv[j][1].extend(Z[:, k])
imp = sorted(sv, key=lambda j: np.abs(sv[j][0]).sum() / len(y), reverse=True)[:20]
rng_plot = np.random.RandomState(42)
fig, ax = plt.subplots(figsize=(7.4, 6.6), dpi=350)
for r, j in enumerate(imp[::-1]):
    v, f = np.array(sv[j][0]), np.array(sv[j][1])
    ax.scatter(v, np.full(len(v), r) + rng_plot.uniform(-.25, .25, len(v)), c=f, cmap='coolwarm', s=10, vmin=-2, vmax=2, linewidths=0)
ax.set_yticks(range(len(imp)))
ax.set_yticklabels([f'{name(probes[j])} ({probes[j]})' for j in imp[::-1]], fontsize=9.5)
ax.axvline(0, c='k', lw=0.7)
ax.set_xlabel('SHAP value (impact on bone-relapse probability)', fontsize=10.5)
ax.tick_params(axis='x', labelsize=9.5)
cbar = plt.colorbar(plt.cm.ScalarMappable(cmap='coolwarm', norm=plt.Normalize(-2, 2)), ax=ax)
cbar.set_label('Expression (z-score)', fontsize=10)
cbar.ax.tick_params(labelsize=9)
plt.tight_layout()
plt.savefig('shap_summary.png', dpi=350, bbox_inches='tight')
plt.savefig('extracted_figure_2.png', dpi=350, bbox_inches='tight')
print('saved shap_summary.png and extracted_figure_2.png at 350 dpi')
pd.DataFrame({'probe': [probes[j] for j in imp], 'gene': [name(probes[j]) for j in imp], 'mean_abs_shap': [np.abs(sv[j][0]).sum() / len(y) for j in imp]}).to_csv('shap_top20.csv', index=False)
