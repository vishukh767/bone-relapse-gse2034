#!/usr/bin/env python3
"""
run_external_validation.py

Executes the pre-specified Stage B external validation protocol:
1. CD44 (no training): mean within-cohort z-score of the 8 canonical CD44 probes
   on GPL96/GPL570, negated so lower CD44 = higher risk (direction fixed from GSE2034).
2. Full multivariate pipelines (Elastic-Net, Random Forest, RBF-SVM): trained once
   on GSE2034 (5-fold inner CV on GSE2034 only for hyperparameter tuning across the
   22,277 probes shared between GPL96 and GPL570), frozen, and evaluated once on
   each external validation cohort (with within-cohort probe standardization).
3. Single-probe baseline: SelectKBest(f_classif, k=1) + balanced LogisticRegression
   fit once on GSE2034, frozen, and tested once externally.
4. Evaluated across Primary (bone vs. distant relapse-free, other-site relapses excluded),
   Secondary (bone vs. all non-bone), and ER+ subsets for GSE12276 (Harrell EMC192)
   and GSE2603 (MSK79 deduplicated primary cohort after dropping 3 clinically duplicated
   patient records GSM50103, GSM50087, and GSM50075, plus N=82 & alternate-member sensitivities).
5. Reports AUC with both asymptotic DeLong (Sun & Xu, 2014) 95% CI and 2,000-resample
   stratified bootstrap 95% CI.
"""

import gzip
import io
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, f1_score, roc_auc_score, confusion_matrix
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"

CANONICAL_CD44_PROBES = [
    "204489_s_at",
    "204490_s_at",
    "209835_x_at",
    "210916_s_at",
    "212014_x_at",
    "212063_at",
    "216056_at",
    "217523_at",
]


def read_geo_matrix(gz_path: Path) -> pd.DataFrame:
    lines = []
    in_tbl = False
    with gzip.open(gz_path, "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if in_tbl:
                if line.startswith("!series_matrix_table_end"):
                    break
                lines.append(line)
            elif line.startswith("!series_matrix_table_begin"):
                in_tbl = True
    return pd.read_csv(io.StringIO("".join(lines)), sep="\t", index_col=0)


def zscore_cohort(X: np.ndarray) -> np.ndarray:
    """Within-cohort per-probe standardization (unsupervised across validation samples)."""
    mean = X.mean(axis=0, keepdims=True)
    std = X.std(axis=0, ddof=0, keepdims=True)
    std = np.where(std < 1e-8, 1.0, std)
    return (X - mean) / std


def delong_roc_auc_ci(y_true: np.ndarray, y_score: np.ndarray, alpha: float = 0.95):
    """
    Asymptotic fast DeLong variance & normal-approximation 95% CI (Sun & Xu, 2014).
    Handles ties via midranks and returns (auc, se, ci_lo, ci_hi).
    """
    y_true = np.asarray(y_true, dtype=int)
    y_score = np.asarray(y_score, dtype=float)
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    m, n = len(pos), len(neg)

    def _midrank(x):
        order = np.argsort(x)
        xs = x[order]
        N = len(xs)
        T = np.zeros(N, dtype=float)
        i = 0
        while i < N:
            j = i
            while j < N and xs[j] == xs[i]:
                j += 1
            T[i:j] = 0.5 * (i + j - 1) + 1.0
            i = j
        out = np.empty(N, dtype=float)
        out[order] = T
        return out

    tx = _midrank(pos)
    ty = _midrank(neg)
    tz = _midrank(np.concatenate([pos, neg]))
    v01 = (tz[:m] - tx) / n
    v10 = 1.0 - (tz[m:] - ty) / m
    auc = float(np.mean(v01))
    var = float(np.var(v01, ddof=1) / m + np.var(v10, ddof=1) / n)
    se = float(np.sqrt(max(var, 0.0)))
    z = float(stats.norm.ppf(1.0 - (1.0 - alpha) / 2.0))
    lo = float(np.clip(auc - z * se, 0.0, 1.0))
    hi = float(np.clip(auc + z * se, 0.0, 1.0))
    return auc, se, lo, hi


def bootstrap_auc_ci(y_true: np.ndarray, y_score: np.ndarray, n_boot: int = 2000, seed: int = 42):
    rng = np.random.RandomState(seed)
    pos_idx = np.where(y_true == 1)[0]
    neg_idx = np.where(y_true == 0)[0]
    aucs = []
    for _ in range(n_boot):
        bp = rng.choice(pos_idx, size=len(pos_idx), replace=True)
        bn = rng.choice(neg_idx, size=len(neg_idx), replace=True)
        idx = np.concatenate([bp, bn])
        aucs.append(roc_auc_score(y_true[idx], y_score[idx]))
    return float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5))


def fit_frozen_models(X_train_z: np.ndarray, y_train: np.ndarray, shared_probes: np.ndarray, gpl_map: pd.Series, train_tag: str):
    inner_cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    models = {}

    specs = {
        "LogReg": (
            Pipeline([
                ("sel", SelectKBest(f_classif)),
                ("sc", StandardScaler()),
                ("clf", LogisticRegression(penalty="elasticnet", solver="saga", l1_ratio=0.5, class_weight="balanced", max_iter=3000, random_state=0)),
            ]),
            {"clf__C": [0.01, 0.1, 1.0], "sel__k": [50, 200]},
        ),
        "RF": (
            Pipeline([
                ("sel", SelectKBest(f_classif)),
                ("sc", StandardScaler()),
                ("clf", RandomForestClassifier(n_estimators=100, class_weight="balanced_subsample", min_samples_leaf=3, random_state=0, n_jobs=-1)),
            ]),
            {"clf__max_depth": [5, None], "sel__k": [50, 200]},
        ),
        "SVM": (
            Pipeline([
                ("sel", SelectKBest(f_classif)),
                ("sc", StandardScaler()),
                ("clf", SVC(kernel="rbf", class_weight="balanced", probability=True, random_state=0)),
            ]),
            {"clf__C": [0.1, 1.0, 10.0], "sel__k": [50, 200]},
        ),
    }

    best_info = []
    for m_name, (pipe, grid) in specs.items():
        t0 = time.time()
        gs = GridSearchCV(pipe, grid, cv=inner_cv, scoring="roc_auc", n_jobs=1)
        gs.fit(X_train_z, y_train)
        models[m_name] = gs.best_estimator_
        best_info.append({
            "train_cohort": train_tag,
            "model": m_name,
            "best_params": str(gs.best_params_),
            "inner_cv_auc": round(float(gs.best_score_), 4),
            "fit_sec": round(time.time() - t0, 2),
        })
        print(f"  [{train_tag}] Frozen {m_name:6s} | best={gs.best_params_} | inner AUC={gs.best_score_:.4f} ({time.time()-t0:.1f}s)", flush=True)

    # Single-probe baseline fit once on GSE2034 (SelectKBest k=1 + balanced LogReg)
    single_pipe = Pipeline([
        ("sel", SelectKBest(f_classif, k=1)),
        ("sc", StandardScaler()),
        ("clf", LogisticRegression(class_weight="balanced", C=1.0, random_state=0)),
    ])
    single_pipe.fit(X_train_z, y_train)
    sel_idx = int(single_pipe.named_steps["sel"].get_support(indices=True)[0])
    sel_probe = str(shared_probes[sel_idx])
    sel_gene = str(gpl_map.get(sel_probe, sel_probe)).split(" /// ")[0]
    models["InFoldSingle"] = single_pipe
    best_info.append({
        "train_cohort": train_tag,
        "model": "InFoldSingle",
        "best_params": f"k=1 ({sel_probe} / {sel_gene})",
        "inner_cv_auc": np.nan,
        "fit_sec": 0.0,
    })
    print(f"  [{train_tag}] Frozen SingleProbe -> selected {sel_probe} ({sel_gene})", flush=True)
    return models, best_info, sel_probe, sel_gene


def evaluate_score(y_true: np.ndarray, y_score: np.ndarray, threshold: float = 0.5, is_prob: bool = True):
    auc, se, ci_lo, ci_hi = delong_roc_auc_ci(y_true, y_score)
    b_lo, b_hi = bootstrap_auc_ci(y_true, y_score, n_boot=2000, seed=42)
    if is_prob:
        pred = (y_score >= threshold).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
        sens = tp / (tp + fn) if (tp + fn) > 0 else np.nan
        spec = tn / (tn + fp) if (tn + fp) > 0 else np.nan
        bacc = float(balanced_accuracy_score(y_true, pred))
        f1 = float(f1_score(y_true, pred, zero_division=0))
    else:
        sens = spec = bacc = f1 = np.nan
    return {
        "auc": auc,
        "delong_se": se,
        "delong_ci_lo": ci_lo,
        "delong_ci_hi": ci_hi,
        "boot_ci_lo": b_lo,
        "boot_ci_hi": b_hi,
        "auc_ci_str": f"{auc:.3f} ({ci_lo:.3f}–{ci_hi:.3f})",
        "boot_ci_str": f"{auc:.3f} ({b_lo:.3f}–{b_hi:.3f})",
        "sens_05": sens,
        "spec_05": spec,
        "bacc_05": bacc,
        "f1_05": f1,
    }


def main():
    # 1. Load probe annotation and expression matrices (log2(clip(lower=1e-3)+1))
    gpl = pd.read_csv(BASE_DIR / "gpl96.tsv", sep="\t", dtype=str, usecols=["ID", "Gene Symbol"]).set_index("ID")["Gene Symbol"]
    e20 = np.log2(pd.read_csv(BASE_DIR / "expr.tsv.gz", sep="\t", index_col=0).clip(lower=1e-3) + 1)
    e12 = np.log2(read_geo_matrix(EV_DIR / "GSE12276_series_matrix.txt.gz").clip(lower=1e-3) + 1)
    e26 = np.log2(read_geo_matrix(EV_DIR / "GSE2603_series_matrix.txt.gz").clip(lower=1e-3) + 1)

    shared_probes = e20.index.intersection(e12.index).intersection(e26.index).values
    assert len(shared_probes) == 22277, f"Expected 22277 shared probes, got {len(shared_probes)}"
    cd44_idx = [int(np.where(shared_probes == p)[0][0]) for p in CANONICAL_CD44_PROBES]
    assert len(cd44_idx) == 8

    # 2. Load clinical metadata & Harrell Supplemental Table 3
    clin20 = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    df_h = pd.read_excel(EV_DIR / "10549_2011_1619_MOESM1_ESM.xls", sheet_name="Supplemental Table 3", header=2)
    df_h.columns = [str(c).strip() for c in df_h.columns]
    df_h["GSM"] = df_h["GEO array#"].astype(str).str.strip()
    for col in ["Any relapse", "Bone relapse", "ER clincial"]:
        df_h[col] = pd.to_numeric(df_h[col], errors="coerce")

    # Discovery GSE2034 cohorts
    c20_prim = clin20[~((clin20.relapse == 1) & (clin20.bone == 0))].reset_index(drop=True)  # N=248 (69 vs 179)
    c20_er = c20_prim[c20_prim["ER Status"] == "ER+"].reset_index(drop=True)                 # N=186 (57 vs 129)

    X20_prim_raw = e20.loc[shared_probes, c20_prim["GSM"].values].T.values
    y20_prim = c20_prim["bone"].values.astype(int)
    X20_prim_z = zscore_cohort(X20_prim_raw)

    X20_er_raw = e20.loc[shared_probes, c20_er["GSM"].values].T.values
    y20_er = c20_er["bone"].values.astype(int)
    X20_er_z = zscore_cohort(X20_er_raw)

    # Sanity check direction of CD44 on GSE2034 (confirm lower CD44 = higher risk -> AUC > 0.5 when negated)
    cd44_20_score = -X20_prim_z[:, cd44_idx].mean(axis=1)
    assert roc_auc_score(y20_prim, cd44_20_score) > 0.65

    print("=== FITTING FROZEN MODELS ON GSE2034 (22,277 SHARED PROBES) ===")
    models_full, fit_info_full, sp_probe_full, sp_gene_full = fit_frozen_models(
        X20_prim_z, y20_prim, shared_probes, gpl, "GSE2034_Primary_N248"
    )
    models_er, fit_info_er, sp_probe_er, sp_gene_er = fit_frozen_models(
        X20_er_z, y20_er, shared_probes, gpl, "GSE2034_ERpos_N186"
    )
    pd.DataFrame(fit_info_full + fit_info_er).to_csv(BASE_DIR / "external_validation_frozen_model_specs.csv", index=False)

    # 3. Prepare External Validation Cohorts (exact within-cohort z-scoring across all valid samples in cohort)
    # 3a. GSE12276 (Harrell EMC192; 0 overlap with GSE2034 verified)
    h12 = df_h[df_h["GEO#"] == "GSE12276"].copy().reset_index(drop=True)
    X12_all_raw = e12.loc[shared_probes, h12["GSM"].values].T.values
    X12_all_z = zscore_cohort(X12_all_raw)
    er12_mask = (h12["ER clincial"] == 1).values
    X12_er_z = zscore_cohort(X12_all_raw[er12_mask])  # z-scored within ER+ subset too

    # 3b. GSE2603 (MSK82 full & deduplicated MSK79 unique patients)
    # Exclude 2nd array of the 3 clinically identical pairs (B114-T/B95-T, B85-T/B86-T, B104-T/B105-T)
    DEDUP_DROP_2ND = {"GSM50103", "GSM50087", "GSM50075"}
    DEDUP_DROP_1ST = {"GSM50035", "GSM50086", "GSM50074"}

    c26_geo = pd.read_csv(EV_DIR / "GSE2603_82_primary_clinical.csv")
    h26 = df_h[df_h["GEO#"] == "GSE2603"][["GSM", "Any relapse", "Bone relapse", "ER clincial"]].copy()
    c26_raw82 = c26_geo.merge(h26, on="GSM", how="inner").reset_index(drop=True)
    c26_raw82["geo_bm"] = pd.to_numeric(c26_raw82["bm event"]).astype(int)
    c26_raw82["geo_met"] = pd.to_numeric(c26_raw82["met event"]).astype(int)
    assert len(c26_raw82) == 82 and int((c26_raw82["geo_bm"] == c26_raw82["Bone relapse"]).sum()) == 82

    # Primary deduplicated cohort (N = 79 unique patients; standardized strictly within N = 79)
    c26 = c26_raw82[~c26_raw82["GSM"].isin(DEDUP_DROP_2ND)].reset_index(drop=True)
    assert len(c26) == 79
    X26_all_raw = e26.loc[shared_probes, c26["GSM"].values].T.values
    X26_all_z = zscore_cohort(X26_all_raw)
    er26_mask = (c26["ER clincial"] == 1).values
    X26_er_z = zscore_cohort(X26_all_raw[er26_mask])

    # Sensitivity cohorts: alternate-member N=79 & full N=82
    c26_alt = c26_raw82[~c26_raw82["GSM"].isin(DEDUP_DROP_1ST)].reset_index(drop=True)
    X26_alt_z = zscore_cohort(e26.loc[shared_probes, c26_alt["GSM"].values].T.values)
    X26_82_z = zscore_cohort(e26.loc[shared_probes, c26_raw82["GSM"].values].T.values)

    # Define evaluation slices
    # Each entry: (cohort_id, eval_label, contrast_type, subgroup, X_eval, y_eval, gsms_eval, frozen_models, train_source, sp_probe_name)
    eval_specs = [
        # --- PRIMARY CONTRASTS (bone relapse vs. distant-relapse-free) ---
        (
            "GSE12276", "GSE12276 (EMC192) Primary [local-only controls]", "Primary", "All",
            X12_all_z[~((h12["Any relapse"] == 1) & (h12["Bone relapse"] == 0))],
            h12.loc[~((h12["Any relapse"] == 1) & (h12["Bone relapse"] == 0)), "Bone relapse"].values.astype(int),
            h12.loc[~((h12["Any relapse"] == 1) & (h12["Bone relapse"] == 0)), "GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        (
            "GSE2603", "GSE2603 (MSK79 deduplicated) Primary [GEO relapse-free]", "Primary", "All",
            X26_all_z[~((c26["geo_met"] == 1) & (c26["geo_bm"] == 0))],
            c26.loc[~((c26["geo_met"] == 1) & (c26["geo_bm"] == 0)), "geo_bm"].values.astype(int),
            c26.loc[~((c26["geo_met"] == 1) & (c26["geo_bm"] == 0)), "GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        (
            "GSE2603", "GSE2603 (MSK79 deduplicated) Primary [Harrell Any=0 controls]", "Primary_Sensitivity", "All",
            X26_all_z[~((c26["Any relapse"] == 1) & (c26["Bone relapse"] == 0))],
            c26.loc[~((c26["Any relapse"] == 1) & (c26["Bone relapse"] == 0)), "Bone relapse"].values.astype(int),
            c26.loc[~((c26["Any relapse"] == 1) & (c26["Bone relapse"] == 0)), "GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        (
            "GSE2603", "GSE2603 (MSK79 alt-keep deduplicated) Primary [GEO relapse-free]", "Primary_Sensitivity", "All",
            X26_alt_z[~((c26_alt["geo_met"] == 1) & (c26_alt["geo_bm"] == 0))],
            c26_alt.loc[~((c26_alt["geo_met"] == 1) & (c26_alt["geo_bm"] == 0)), "geo_bm"].values.astype(int),
            c26_alt.loc[~((c26_alt["geo_met"] == 1) & (c26_alt["geo_bm"] == 0)), "GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        (
            "GSE2603", "GSE2603 (MSK82 un-deduplicated sensitivity) Primary [GEO relapse-free]", "Primary_Sensitivity", "All",
            X26_82_z[~((c26_raw82["geo_met"] == 1) & (c26_raw82["geo_bm"] == 0))],
            c26_raw82.loc[~((c26_raw82["geo_met"] == 1) & (c26_raw82["geo_bm"] == 0)), "geo_bm"].values.astype(int),
            c26_raw82.loc[~((c26_raw82["geo_met"] == 1) & (c26_raw82["geo_bm"] == 0)), "GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        # --- SECONDARY CONTRASTS (bone vs. all non-bone) ---
        (
            "GSE12276", "GSE12276 (EMC192) Secondary [bone vs all non-bone]", "Secondary", "All",
            X12_all_z,
            h12["Bone relapse"].values.astype(int),
            h12["GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        (
            "GSE2603", "GSE2603 (MSK79 deduplicated) Secondary [bone vs all non-bone]", "Secondary", "All",
            X26_all_z,
            c26["geo_bm"].values.astype(int),
            c26["GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        # --- ER+ SUBGROUP: Models trained on GSE2034 ER+ (N=186) & scored on validation ER+ (within-ER+ z-score) ---
        (
            "GSE12276", "GSE12276 (EMC192) ER+ Primary [ER+-trained frozen]", "ER+_Primary", "ER+",
            X12_er_z[~((h12.loc[er12_mask, "Any relapse"].values == 1) & (h12.loc[er12_mask, "Bone relapse"].values == 0))],
            h12.loc[er12_mask].loc[~((h12.loc[er12_mask, "Any relapse"] == 1) & (h12.loc[er12_mask, "Bone relapse"] == 0)), "Bone relapse"].values.astype(int),
            h12.loc[er12_mask].loc[~((h12.loc[er12_mask, "Any relapse"] == 1) & (h12.loc[er12_mask, "Bone relapse"] == 0)), "GSM"].values,
            models_er, "GSE2034_ERpos_N186", f"{sp_gene_er} ({sp_probe_er})",
        ),
        (
            "GSE12276", "GSE12276 (EMC192) ER+ Secondary [ER+-trained frozen]", "ER+_Secondary", "ER+",
            X12_er_z,
            h12.loc[er12_mask, "Bone relapse"].values.astype(int),
            h12.loc[er12_mask, "GSM"].values,
            models_er, "GSE2034_ERpos_N186", f"{sp_gene_er} ({sp_probe_er})",
        ),
        (
            "GSE2603", "GSE2603 (MSK79 deduplicated) ER+ Primary GEO [ER+-trained frozen]", "ER+_Primary", "ER+",
            X26_er_z[~((c26.loc[er26_mask, "geo_met"].values == 1) & (c26.loc[er26_mask, "geo_bm"].values == 0))],
            c26.loc[er26_mask].loc[~((c26.loc[er26_mask, "geo_met"] == 1) & (c26.loc[er26_mask, "geo_bm"] == 0)), "geo_bm"].values.astype(int),
            c26.loc[er26_mask].loc[~((c26.loc[er26_mask, "geo_met"] == 1) & (c26.loc[er26_mask, "geo_bm"] == 0)), "GSM"].values,
            models_er, "GSE2034_ERpos_N186", f"{sp_gene_er} ({sp_probe_er})",
        ),
        (
            "GSE2603", "GSE2603 (MSK79 deduplicated) ER+ Secondary [ER+-trained frozen]", "ER+_Secondary", "ER+",
            X26_er_z,
            c26.loc[er26_mask, "geo_bm"].values.astype(int),
            c26.loc[er26_mask, "GSM"].values,
            models_er, "GSE2034_ERpos_N186", f"{sp_gene_er} ({sp_probe_er})",
        ),
        # --- ER+ SUBGROUP: Full-cohort GSE2034 (N=248) frozen models scored on validation ER+ subset (whole-cohort z-score) ---
        (
            "GSE12276", "GSE12276 (EMC192) ER+ Primary [Full-cohort frozen]", "ER+_Primary_FullModel", "ER+",
            X12_all_z[er12_mask][~((h12.loc[er12_mask, "Any relapse"].values == 1) & (h12.loc[er12_mask, "Bone relapse"].values == 0))],
            h12.loc[er12_mask].loc[~((h12.loc[er12_mask, "Any relapse"] == 1) & (h12.loc[er12_mask, "Bone relapse"] == 0)), "Bone relapse"].values.astype(int),
            h12.loc[er12_mask].loc[~((h12.loc[er12_mask, "Any relapse"] == 1) & (h12.loc[er12_mask, "Bone relapse"] == 0)), "GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
        (
            "GSE2603", "GSE2603 (MSK79 deduplicated) ER+ Primary GEO [Full-cohort frozen]", "ER+_Primary_FullModel", "ER+",
            X26_all_z[er26_mask][~((c26.loc[er26_mask, "geo_met"].values == 1) & (c26.loc[er26_mask, "geo_bm"].values == 0))],
            c26.loc[er26_mask].loc[~((c26.loc[er26_mask, "geo_met"] == 1) & (c26.loc[er26_mask, "geo_bm"] == 0)), "geo_bm"].values.astype(int),
            c26.loc[er26_mask].loc[~((c26.loc[er26_mask, "geo_met"] == 1) & (c26.loc[er26_mask, "geo_bm"] == 0)), "GSM"].values,
            models_full, "GSE2034_N248", f"{sp_gene_full} ({sp_probe_full})",
        ),
    ]

    result_rows = []
    pred_rows = []
    for cohort_id, eval_lbl, c_type, subgrp, Xe, ye, gsms_e, mod_dict, tr_src, sp_note in eval_specs:
        n_pos = int(ye.sum())
        n_neg = int((ye == 0).sum())
        n_tot = len(ye)

        # 1. CD44 no-training score (-mean z across 8 probes, direction fixed from GSE2034)
        s_cd44 = -Xe[:, cd44_idx].mean(axis=1)
        m_cd44 = evaluate_score(ye, s_cd44, is_prob=False)
        result_rows.append({
            "cohort": cohort_id,
            "eval_label": eval_lbl,
            "contrast_type": c_type,
            "subgroup": subgrp,
            "n_total": n_tot,
            "n_bone": n_pos,
            "n_control": n_neg,
            "train_source": "None (fixed GSE2034 direction: -mean z)",
            "model_key": "CD44_mean",
            "model_label": "CD44 mean z-score (no training)",
            **m_cd44,
        })

        # 2. Frozen ML models & single-probe baseline
        model_scores = {"CD44_mean": s_cd44}
        label_map = {
            "RF": "Random Forest (frozen)",
            "LogReg": "Elastic-Net LogReg (frozen)",
            "SVM": "RBF-SVM (frozen)",
            "InFoldSingle": f"Single-probe baseline [{sp_note}]",
        }
        for mk in ["RF", "LogReg", "SVM", "InFoldSingle"]:
            prob = mod_dict[mk].predict_proba(Xe)[:, 1]
            model_scores[mk] = prob
            met = evaluate_score(ye, prob, threshold=0.5, is_prob=True)
            result_rows.append({
                "cohort": cohort_id,
                "eval_label": eval_lbl,
                "contrast_type": c_type,
                "subgroup": subgrp,
                "n_total": n_tot,
                "n_bone": n_pos,
                "n_control": n_neg,
                "train_source": tr_src,
                "model_key": mk,
                "model_label": label_map[mk],
                **met,
            })

        # Store per-patient predictions for primary & secondary sets
        if c_type in ("Primary", "Primary_Sensitivity", "Secondary"):
            for idx_p, gsm in enumerate(gsms_e):
                pred_rows.append({
                    "cohort": cohort_id,
                    "eval_label": eval_lbl,
                    "contrast_type": c_type,
                    "GSM": gsm,
                    "y_true": int(ye[idx_p]),
                    "score_CD44_negz": float(model_scores["CD44_mean"][idx_p]),
                    "prob_RF": float(model_scores["RF"][idx_p]),
                    "prob_LogReg": float(model_scores["LogReg"][idx_p]),
                    "prob_SVM": float(model_scores["SVM"][idx_p]),
                    "prob_SingleProbe": float(model_scores["InFoldSingle"][idx_p]),
                })

    df_res = pd.DataFrame(result_rows)
    df_preds = pd.DataFrame(pred_rows)
    df_res.to_csv(BASE_DIR / "external_validation_results.csv", index=False)
    df_preds.to_csv(BASE_DIR / "external_validation_predictions.csv", index=False)

    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 20)
    print("\n=== EXTERNAL VALIDATION RESULTS SUMMARY ===")
    show = df_res[["eval_label", "n_bone", "n_control", "model_key", "auc_ci_str", "boot_ci_str", "bacc_05"]]
    print(show.to_string(index=False))
    print(f"\nSaved external_validation_results.csv ({len(df_res)} rows) & external_validation_predictions.csv ({len(df_preds)} rows)")


if __name__ == "__main__":
    main()
