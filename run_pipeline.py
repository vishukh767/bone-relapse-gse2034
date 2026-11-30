#!/usr/bin/env python3
"""GSE2034 bone-relapse prediction: nested CV, leakage-free (selection + class weights inside training folds)."""
import sys, json, warnings, numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from sklearn.model_selection import StratifiedKFold, GridSearchCV
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.pipeline import Pipeline
from sklearn.metrics import roc_auc_score, balanced_accuracy_score, confusion_matrix, f1_score, roc_curve
warnings.filterwarnings('ignore')
SECONDARY = '--secondary' in sys.argv          # 69 bone vs all 217 non-bone
TAG = 'secondary' if SECONDARY else 'main'
SEEDS = [42, 123, 456]

clin = pd.read_csv('GSE2034_clinical_merged.csv')
expr = pd.read_csv('expr.tsv', sep='\t', index_col=0)            # probes x GSM
expr = np.log2(expr.clip(lower=1e-3) + 1)                          # series matrix is not log-transformed
if SECONDARY: keep = clin
else: keep = clin[~((clin.relapse == 1) & (clin.bone == 0))]       # drop other-site relapses
y = keep.bone.values.astype(int)
X = expr[keep.GSM.values].T.values
probes = expr.index.values
print(TAG, X.shape, 'bone=', y.sum(), 'control=', (y == 0).sum(), flush=True)

def make(name):
    if name == 'LogReg':
        clf = LogisticRegression(penalty='elasticnet', solver='saga', l1_ratio=0.5, class_weight='balanced', max_iter=3000, random_state=0)
        grid = {'clf__C': [0.01, 0.1, 1], 'sel__k': [50, 200]}
    elif name == 'RF':
        clf = RandomForestClassifier(n_estimators=100, class_weight='balanced_subsample', min_samples_leaf=3, random_state=0, n_jobs=-1)
        grid = {'clf__max_depth': [5, None], 'sel__k': [50, 200]}
    else:
        clf = SVC(kernel='rbf', class_weight='balanced', probability=True, random_state=0)
        grid = {'clf__C': [0.1, 1, 10], 'sel__k': [50, 200]}
    return Pipeline([('sel', SelectKBest(f_classif)), ('sc', StandardScaler()), ('clf', clf)]), grid

models = ['LogReg', 'RF', 'SVM']
res = {m: {'rows': [], 'y': [], 'p': []} for m in models}
imp = {m: {} for m in models}
for m in models:
    for seed in SEEDS:
        outer = StratifiedKFold(5, shuffle=True, random_state=seed)
        for f, (tr, te) in enumerate(outer.split(X, y)):
            pipe, grid = make(m)
            gs = GridSearchCV(pipe, grid, cv=StratifiedKFold(5, shuffle=True, random_state=seed), scoring='roc_auc', n_jobs=1)
            gs.fit(X[tr], y[tr])
            p = gs.predict_proba(X[te])[:, 1]; pred = (p >= 0.5).astype(int)
            tn, fp, fn, tp = confusion_matrix(y[te], pred, labels=[0, 1]).ravel()
            res[m]['rows'].append(dict(auc=roc_auc_score(y[te], p), bacc=balanced_accuracy_score(y[te], pred),
                                       sens=tp / (tp + fn), spec=tn / (tn + fp), f1=f1_score(y[te], pred, zero_division=0)))
            res[m]['y'] += list(y[te]); res[m]['p'] += list(p)
            if seed == SEEDS[0]:   # permutation importance on held-out fold, selected probes only
                best = gs.best_estimator_; idx = best.named_steps['sel'].get_support(indices=True)
                base = roc_auc_score(y[te], p); rng = np.random.RandomState(f)
                for j in idx:
                    d = []
                    for _ in range(5):
                        Xp = X[te].copy(); Xp[:, j] = rng.permutation(Xp[:, j])
                        d.append(base - roc_auc_score(y[te], best.predict_proba(Xp)[:, 1]))
                    imp[m].setdefault(j, []).append(np.mean(d))
    s = pd.DataFrame(res[m]['rows']); print(m, s.mean().round(3).to_dict(), flush=True)

# table
tab = []
for m in models:
    s = pd.DataFrame(res[m]['rows'])
    tab.append({'Model': m, **{k.upper() if k != 'bacc' else 'Balanced Acc': f"{s[k].mean():.3f} ± {s[k].std():.3f}" for k in ['auc', 'bacc', 'sens', 'spec', 'f1']}})
tab = pd.DataFrame(tab); tab.to_csv(f'results_table_{TAG}.csv', index=False); print(tab.to_string(index=False))
# ROC (pooled out-of-fold predictions)
plt.figure(figsize=(5.5, 5))
for m in models:
    fpr, tpr, _ = roc_curve(res[m]['y'], res[m]['p']); plt.plot(fpr, tpr, label=f"{m} (AUC {np.mean([r['auc'] for r in res[m]['rows']]):.2f})")
plt.plot([0, 1], [0, 1], 'k--', lw=.8); plt.xlabel('False positive rate'); plt.ylabel('True positive rate'); plt.legend(); plt.title(f'ROC, nested CV ({TAG})'); plt.tight_layout(); plt.savefig(f'roc_{TAG}.png', dpi=200)
# importance for best model (by mean AUC)
best = max(models, key=lambda m: np.mean([r['auc'] for r in res[m]['rows']]))
gpl = pd.read_csv('gpl96.tsv', sep='\t', dtype=str, usecols=['ID', 'Gene Symbol']).set_index('ID')['Gene Symbol']
df = pd.DataFrame([{'probe': probes[j], 'gene': gpl.get(probes[j], ''), 'mean_auc_drop': np.sum(v) / 5, 'n_folds_selected': len(v)} for j, v in imp[best].items()]).sort_values('mean_auc_drop', ascending=False)
df.to_csv(f'permutation_importance_{best}_{TAG}.csv', index=False); top = df.head(20)
print('best model', best); print(top.to_string(index=False))
print('CD44/TNFRSF11B in selected probes:', df[df.gene.isin(['CD44', 'TNFRSF11B'])].to_string(index=False))
plt.figure(figsize=(6, 5.5)); lab = [f"{g if isinstance(g, str) and g else p} ({p})" for p, g in zip(top.probe, top.gene)]
plt.barh(lab[::-1], top.mean_auc_drop.values[::-1]); plt.xlabel('Mean AUC drop (permutation, held-out folds)'); plt.title(f'Top 20 probes, {best} ({TAG})'); plt.tight_layout(); plt.savefig(f'importance_{TAG}.png', dpi=200)
