#!/usr/bin/env python3
"""
run_albaradei_leakage_audit.py

Item 2: Leakage audit & re-run of Albaradei et al. (2021),
"Predicting Bone Metastasis Using Gene Expression-Based Machine Learning Models"
(Frontiers in Genetics 12:771092, PMC8631472).

Compares:
- Protocol A (Pre-split global filtering, leaky):
  - Variant A1 (PreSplit_DEG_Top34): per-study z-score across all samples ->
    pooled two-sample t-test across all N samples before 80/20 split ->
    top 34 genes by smallest p-value; evaluated with SMOTE applied before split
    (A1_SMOTE_PreSplit) and inside training (A1_SMOTE_InTrain).
  - Variant A2 (PreSplit_Albaradei_Table5_34Genes): exact 34 hub genes from
    Albaradei et al. Table 5 intersected with the 5-study common gene set
    (33/34 mapped; PSMA7 absent on GPL6947); evaluated with SMOTE before split
    (A2_Table5_SMOTE_PreSplit) and inside training (A2_Table5_SMOTE_InTrain).
- Protocol B (Strict inside-training-only filtering, leakage-free):
  - 80/20 stratified split by (study, label) FIRST (20 seeds: 0..19, identical
    splits to Protocol A).
  - Inside 80% training split ONLY: per-study gene mean/SD fit on train and
    applied to test -> pooled two-sample t-test on train -> top k genes by
    smallest p-value (k=34 primary, plus k=80 and k=200 sensitivities) ->
    Chawla et al. (2002) k-NN SMOTE inside train -> fit MLP_DNN, RF, RBF_SVM ->
    evaluate once on untouched 20% test split.

Evaluated across three cohort settings:
1. Primary (N=362): Table 1 post-QC sample counts (112 Met vs 250 Non-Met).
2. Sensitivity_1_GSE137842_BoneMet (N=362): GSE137842 uses Bone with metastases (3)
   vs Non-metastatic primary tumour (3).
3. Sensitivity_2_Unfiltered_N370 (N=370): Unfiltered GEO sum (115 Met vs 255 Non-Met)
   matching the 296 train / 74 test split counts stated in Albaradei et al. Methods.
"""

from __future__ import annotations

import gzip
import io
import time
import urllib.request
import uuid
import warnings
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats
from scipy.spatial.distance import cdist
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.svm import SVC

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"

GEO_URLS = {
    "GSE103357_series_matrix.txt.gz": "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE103nnn/GSE103357/matrix/GSE103357_series_matrix.txt.gz",
    "GSE137842_series_matrix.txt.gz": "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE137nnn/GSE137842/matrix/GSE137842_series_matrix.txt.gz",
    "GSE32269_series_matrix.txt.gz": "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE32nnn/GSE32269/matrix/GSE32269_series_matrix.txt.gz",
    "GSE43332_series_matrix.txt.gz": "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE43nnn/GSE43332/matrix/GSE43332_series_matrix.txt.gz",
    "GPL6947.annot.gz": "https://ftp.ncbi.nlm.nih.gov/geo/platforms/GPL6nnn/GPL6947/annot/GPL6947.annot.gz",
    "GPL6244.annot.gz": "https://ftp.ncbi.nlm.nih.gov/geo/platforms/GPL6nnn/GPL6244/annot/GPL6244.annot.gz",
    "GPL570.annot.gz": "https://ftp.ncbi.nlm.nih.gov/geo/platforms/GPLnnn/GPL570/annot/GPL570.annot.gz",
}

ALBARADEI_TABLE5_34_GENES = [
    "UBC", "FN1", "XPO1", "PCNA", "YWHAE", "CSNK2B", "ACTB", "CUL2",
    "HNRNPA1", "COL1A1", "TUBA1A", "ILK", "TMEM109", "VAPA", "PCBP1", "BUB1",
    "COL5A1", "PSMA7", "SSR4", "SCRIB", "HSPA5", "TNNT1", "TUBB", "DOLPP1",
    "PMM1", "DCUN1D1", "GAPVD1", "SEC61B", "AURKA", "EZH2", "RASA1", "SATB2",
    "JAK2", "RPL26L1",
]

SEEDS = list(range(20))


def ensure_cached_downloads() -> None:
    """Download missing GEO series matrices and GPL annotations atomically."""
    EV_DIR.mkdir(parents=True, exist_ok=True)
    for fname, url in GEO_URLS.items():
        dest = EV_DIR / fname
        if dest.exists() and dest.stat().st_size > 0:
            continue
        tmp = EV_DIR / f".{fname}.{uuid.uuid4().hex}.tmp"
        print(f"Downloading {fname}...", flush=True)
        try:
            urllib.request.urlretrieve(url, tmp)
            tmp.replace(dest)
        finally:
            if tmp.exists():
                tmp.unlink()


def load_gpl_annot(gz_path: Path, symbol_col: str = "Gene symbol") -> pd.Series:
    lines: List[str] = []
    in_tbl = False
    with gzip.open(gz_path, "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if in_tbl:
                if line.startswith("!platform_table_end"):
                    break
                lines.append(line)
            elif line.startswith("!platform_table_begin"):
                in_tbl = True
    df = pd.read_csv(io.StringIO("".join(lines)), sep="\t", dtype=str, low_memory=False)
    df["ID"] = df["ID"].astype(str).str.strip()
    return df.set_index("ID")[symbol_col]


def load_geo_series_matrix(gz_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (expr_df [probes x GSM], meta_df indexed by GSM)."""
    meta: Dict[str, List[List[str]]] = {}
    tbl_lines: List[str] = []
    in_tbl = False
    with gzip.open(gz_path, "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if in_tbl:
                if line.startswith("!series_matrix_table_end"):
                    break
                tbl_lines.append(line)
            elif line.startswith("!series_matrix_table_begin"):
                in_tbl = True
            elif line.startswith((
                "!Sample_geo_accession",
                "!Sample_title",
                "!Sample_source_name_ch1",
                "!Sample_characteristics_ch1",
            )):
                parts = line.rstrip("\r\n").split("\t")
                key = parts[0]
                meta.setdefault(key, []).append([x.strip().strip('"') for x in parts[1:]])

    expr = pd.read_csv(io.StringIO("".join(tbl_lines)), sep="\t", index_col=0)
    expr.index = expr.index.astype(str).str.strip()
    expr.columns = expr.columns.astype(str).str.strip()

    gsms = meta["!Sample_geo_accession"][0]
    titles = meta.get("!Sample_title", [[""] * len(gsms)])[0]
    sources = meta.get("!Sample_source_name_ch1", [[""] * len(gsms)])[0]
    char_rows = meta.get("!Sample_characteristics_ch1", [])
    chars = []
    for i in range(len(gsms)):
        chars.append(" | ".join(r[i] for r in char_rows if i < len(r) and r[i]))
    meta_df = pd.DataFrame(
        {"title": titles, "source": sources, "characteristics": chars},
        index=gsms,
    )
    return expr, meta_df


def collapse_probes_to_genes(expr_df: pd.DataFrame, probe_to_sym: pd.Series) -> pd.DataFrame:
    """
    1. Apply log2(clip(1e-3) + 1) if raw max > 50.
    2. Match probe IDs to HGNC symbols via " /// "-delimited token expansion.
    3. Drop probes/genes missing in >10% of samples; collapse duplicate probes
       per gene symbol via median (matching ImaGEO).
    Returns DataFrame [samples x genes].
    """
    vals = expr_df.to_numpy(dtype=float)
    if np.nanmax(vals) > 50.0:
        vals = np.log2(np.clip(vals, 1e-3, None) + 1.0)
    df_log = pd.DataFrame(vals, index=expr_df.index, columns=expr_df.columns)

    # Filter probes with >10% missing values in this study
    keep_probe = df_log.isna().mean(axis=1) <= 0.10
    df_log = df_log.loc[keep_probe]

    sym_series = probe_to_sym.reindex(df_log.index).dropna().astype(str)
    rows_probe: List[str] = []
    rows_gene: List[str] = []
    for pid, raw_sym in sym_series.items():
        tokens = [t.strip() for t in raw_sym.split("///") if t.strip() and t.strip() != "---"]
        # Deduplicate tokens within the same probe so a probe is counted once per symbol
        seen = set()
        for tok in tokens:
            if tok not in seen:
                seen.add(tok)
                rows_probe.append(pid)
                rows_gene.append(tok)

    sub = df_log.loc[rows_probe].copy()
    sub["_gene"] = rows_gene
    gene_df = sub.groupby("_gene", sort=True).median()  # [genes x samples]
    # Drop any gene still missing in >10% of samples
    gene_df = gene_df.loc[gene_df.isna().mean(axis=1) <= 0.10]
    # Return [samples x genes]
    return gene_df.T


def smote_knn(X: np.ndarray, y: np.ndarray, k_neighbors: int = 5, seed: int = 0) -> Tuple[np.ndarray, np.ndarray]:
    """
    Pure-NumPy/SciPy implementation of Chawla et al. (2002) k-NN SMOTE
    to balance the minority class up to the majority class count.
    """
    rng = np.random.RandomState(seed)
    classes, counts = np.unique(y, return_counts=True)
    if len(classes) != 2 or counts[0] == counts[1]:
        return X.copy(), y.copy()

    min_cls = classes[int(np.argmin(counts))]
    n_min = int(np.min(counts))
    n_maj = int(np.max(counts))
    n_syn = n_maj - n_min
    if n_syn <= 0 or n_min < 2:
        return X.copy(), y.copy()

    X_min = X[y == min_cls]
    k_eff = min(k_neighbors, n_min - 1)
    dists = cdist(X_min, X_min, metric="euclidean")
    np.fill_diagonal(dists, np.inf)
    nn_idx = np.argsort(dists, axis=1)[:, :k_eff]

    syn_X = np.empty((n_syn, X.shape[1]), dtype=float)
    base_indices = rng.randint(0, n_min, size=n_syn)
    nn_choices = rng.randint(0, k_eff, size=n_syn)
    gaps = rng.random_sample(size=(n_syn, 1))
    for t in range(n_syn):
        i = base_indices[t]
        j = nn_idx[i, nn_choices[t]]
        syn_X[t] = X_min[i] + gaps[t] * (X_min[j] - X_min[i])

    syn_y = np.full(n_syn, min_cls, dtype=y.dtype)
    X_out = np.vstack([X, syn_X])
    y_out = np.concatenate([y, syn_y])
    return X_out, y_out


def zscore_per_study_fit_transform(
    X_train: np.ndarray,
    study_train: np.ndarray,
    X_test: np.ndarray,
    study_test: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Fit per-study gene mean/SD strictly on training samples; apply to train and test."""
    X_tr_z = np.empty_like(X_train, dtype=float)
    X_te_z = np.empty_like(X_test, dtype=float)
    for st in np.unique(study_train):
        m_tr = study_train == st
        m_te = study_test == st
        mu = X_train[m_tr].mean(axis=0, keepdims=True)
        sd = X_train[m_tr].std(axis=0, ddof=0, keepdims=True)
        sd = np.where(sd < 1e-8, 1.0, sd)
        X_tr_z[m_tr] = (X_train[m_tr] - mu) / sd
        if np.any(m_te):
            X_te_z[m_te] = (X_test[m_te] - mu) / sd
    return X_tr_z, X_te_z


def zscore_per_study_full(X: np.ndarray, studies: np.ndarray) -> np.ndarray:
    """Leaky pre-split per-study gene standardization across all samples in each study."""
    X_z = np.empty_like(X, dtype=float)
    for st in np.unique(studies):
        m = studies == st
        mu = X[m].mean(axis=0, keepdims=True)
        sd = X[m].std(axis=0, ddof=0, keepdims=True)
        sd = np.where(sd < 1e-8, 1.0, sd)
        X_z[m] = (X[m] - mu) / sd
    return X_z


def select_top_k_deg_indices(X: np.ndarray, y: np.ndarray, k: int) -> np.ndarray:
    """Pooled two-sample t-test; return indices of top-k genes by smallest p-value."""
    pos = X[y == 1]
    neg = X[y == 0]
    _, pvals = stats.ttest_ind(pos, neg, axis=0, equal_var=True, nan_policy="omit")
    pvals = np.where(np.isnan(pvals), 1.0, pvals)
    # Deterministic tie-breaking by column order via mergesort
    return np.argsort(pvals, kind="mergesort")[:k]


def build_models(seed: int) -> Dict[str, object]:
    return {
        "MLP_DNN": MLPClassifier(
            hidden_layer_sizes=(12, 8),
            activation="relu",
            alpha=1e-3,
            max_iter=500,
            early_stopping=False,
            random_state=seed,
        ),
        "RF": RandomForestClassifier(
            n_estimators=100,
            max_depth=2,
            random_state=seed,
            n_jobs=1,
        ),
        "RBF_SVM": SVC(
            kernel="rbf",
            gamma="auto",
            probability=True,
            random_state=seed,
        ),
    }


def evaluate_protocol_runs(
    cohort_setting: str,
    X_raw: np.ndarray,
    y: np.ndarray,
    studies: np.ndarray,
    common_genes: List[str],
    table5_idx: np.ndarray,
    albaradei_dnn_auc: float = 0.9211,
) -> Tuple[List[dict], List[dict]]:
    """Run Protocol A (leaky) and Protocol B (clean) across 20 stratified 80/20 splits."""
    strata = np.array([f"{st}_{lbl}" for st, lbl in zip(studies, y)])
    all_idx = np.arange(len(y))
    n_total = len(y)

    # Pre-split standardization & pre-split DEG selection for Protocol A
    X_full_z = zscore_per_study_full(X_raw, studies)
    deg34_presplit_idx = select_top_k_deg_indices(X_full_z, y, k=34)

    fold_rows: List[dict] = []

    def _run_split_and_fit(
        protocol_name: str,
        smote_scope: str,
        X_tr: np.ndarray,
        y_tr: np.ndarray,
        X_te: np.ndarray,
        y_te: np.ndarray,
        seed: int,
        n_feat: int,
    ) -> None:
        models = build_models(seed)
        for m_name, clf in models.items():
            clf.fit(X_tr, y_tr)
            prob = clf.predict_proba(X_te)[:, 1]
            auc = float(roc_auc_score(y_te, prob))
            fold_rows.append({
                "cohort_setting": cohort_setting,
                "protocol": protocol_name,
                "model": m_name,
                "seed": seed,
                "n_total": n_total,
                "n_train_raw": int(len(y_tr)) if smote_scope == "none" else np.nan,
                "n_train_fit": int(len(y_tr)),
                "n_test": int(len(y_te)),
                "n_features": n_feat,
                "smote_scope": smote_scope,
                "auc": auc,
            })

    # Pre-split SMOTE datasets (for A1_SMOTE_PreSplit and A2_Table5_SMOTE_PreSplit)
    # Note: Pre-split SMOTE generates synthetic minority samples from the full cohort
    # BEFORE splitting into 80/20 train/test, mirroring the SMOTE-before-split pitfall.
    for seed in SEEDS:
        tr_idx, te_idx = train_test_split(all_idx, test_size=0.20, stratify=strata, random_state=seed)
        # Verify >=4 samples per study in training split
        for st in np.unique(studies):
            assert np.sum(studies[tr_idx] == st) >= 4, f"Study {st} has <4 train samples at seed {seed}"

        # --- Protocol A1: PreSplit_DEG_Top34 ---
        X_a1_34 = X_full_z[:, deg34_presplit_idx]
        # A1_SMOTE_InTrain (feature selection + z-score leaked, SMOTE inside train)
        X_tr_a1_sm, y_tr_a1_sm = smote_knn(X_a1_34[tr_idx], y[tr_idx], k_neighbors=5, seed=seed)
        _run_split_and_fit(
            "A1_PreSplit_DEG_Top34_SMOTE_InTrain", "in_train",
            X_tr_a1_sm, y_tr_a1_sm, X_a1_34[te_idx], y[te_idx], seed, 34,
        )

        # A1_SMOTE_PreSplit (feature selection + z-score + SMOTE all leaked pre-split)
        X_a1_sm_all, y_a1_sm_all = smote_knn(X_a1_34, y, k_neighbors=5, seed=seed)
        tr_sm, te_sm = train_test_split(
            np.arange(len(y_a1_sm_all)), test_size=0.20, stratify=y_a1_sm_all, random_state=seed,
        )
        _run_split_and_fit(
            "A1_PreSplit_DEG_Top34_SMOTE_PreSplit", "pre_split",
            X_a1_sm_all[tr_sm], y_a1_sm_all[tr_sm], X_a1_sm_all[te_sm], y_a1_sm_all[te_sm], seed, 34,
        )

        # --- Protocol A2: PreSplit_Albaradei_Table5_34Genes (33 mapped across all 5 studies) ---
        X_a2 = X_full_z[:, table5_idx]
        n_t5 = len(table5_idx)
        X_tr_a2_sm, y_tr_a2_sm = smote_knn(X_a2[tr_idx], y[tr_idx], k_neighbors=5, seed=seed)
        _run_split_and_fit(
            "A2_PreSplit_Table5_SMOTE_InTrain", "in_train",
            X_tr_a2_sm, y_tr_a2_sm, X_a2[te_idx], y[te_idx], seed, n_t5,
        )

        X_a2_sm_all, y_a2_sm_all = smote_knn(X_a2, y, k_neighbors=5, seed=seed)
        tr_sm2, te_sm2 = train_test_split(
            np.arange(len(y_a2_sm_all)), test_size=0.20, stratify=y_a2_sm_all, random_state=seed,
        )
        _run_split_and_fit(
            "A2_PreSplit_Table5_SMOTE_PreSplit", "pre_split",
            X_a2_sm_all[tr_sm2], y_a2_sm_all[tr_sm2], X_a2_sm_all[te_sm2], y_a2_sm_all[te_sm2], seed, n_t5,
        )

        # --- Protocol B: Strict Inside-Training-Only Filtering (Leakage-Free) ---
        X_tr_z, X_te_z = zscore_per_study_fit_transform(
            X_raw[tr_idx], studies[tr_idx], X_raw[te_idx], studies[te_idx],
        )
        # Rank DEGs once on training fold only
        for k_deg, p_label in [
            (34, "B_InTrain_DEG_Top34"),
            (80, "B_InTrain_DEG_Top80"),
            (200, "B_InTrain_DEG_Top200"),
        ]:
            deg_tr_idx = select_top_k_deg_indices(X_tr_z, y[tr_idx], k=k_deg)
            X_tr_k = X_tr_z[:, deg_tr_idx]
            X_te_k = X_te_z[:, deg_tr_idx]
            X_tr_k_sm, y_tr_k_sm = smote_knn(X_tr_k, y[tr_idx], k_neighbors=5, seed=seed)
            _run_split_and_fit(
                p_label, "in_train",
                X_tr_k_sm, y_tr_k_sm, X_te_k, y[te_idx], seed, k_deg,
            )

    # Fix n_train_raw for fold_rows cleanly
    for r in fold_rows:
        if r["smote_scope"] == "in_train":
            r["n_train_raw"] = n_total - r["n_test"]
        else:
            r["n_train_raw"] = r["n_train_fit"]

    df_folds = pd.DataFrame(fold_rows)
    summary_rows: List[dict] = []

    # Reference clean AUCs (Protocol B_InTrain_DEG_Top34)
    clean_ref = (
        df_folds[df_folds["protocol"] == "B_InTrain_DEG_Top34"]
        .groupby("model")["auc"]
        .mean()
        .to_dict()
    )

    protocol_order = [
        "A1_PreSplit_DEG_Top34_SMOTE_PreSplit",
        "A1_PreSplit_DEG_Top34_SMOTE_InTrain",
        "A2_PreSplit_Table5_SMOTE_PreSplit",
        "A2_PreSplit_Table5_SMOTE_InTrain",
        "B_InTrain_DEG_Top34",
        "B_InTrain_DEG_Top80",
        "B_InTrain_DEG_Top200",
    ]
    for proto in protocol_order:
        sub_p = df_folds[df_folds["protocol"] == proto]
        for model in ["MLP_DNN", "RF", "RBF_SVM"]:
            sub = sub_p[sub_p["model"] == model]
            auc_mean = float(sub["auc"].mean())
            auc_sd = float(sub["auc"].std(ddof=1))
            auc_min = float(sub["auc"].min())
            auc_max = float(sub["auc"].max())
            delta = auc_mean - clean_ref[model]
            delta_r = 0.0 if abs(delta) < 1e-12 else round(delta, 4)
            rep_auc = albaradei_dnn_auc if model == "MLP_DNN" else np.nan
            summary_rows.append({
                "cohort_setting": cohort_setting,
                "protocol": proto,
                "model": model,
                "n_total": n_total,
                "n_features": int(sub["n_features"].iloc[0]),
                "smote_scope": str(sub["smote_scope"].iloc[0]),
                "n_splits": len(sub),
                "auc_mean": round(auc_mean, 4),
                "auc_sd": round(auc_sd, 4),
                "auc_min": round(auc_min, 4),
                "auc_max": round(auc_max, 4),
                "leakage_delta_vs_clean": delta_r,
                "albaradei_reported_auc": rep_auc,
            })

    return summary_rows, fold_rows


def main() -> None:
    t0 = time.time()
    print("=== Item 2: Albaradei et al. (2021) Leakage Audit ===", flush=True)
    ensure_cached_downloads()

    # Load platform annotations
    gpl96 = pd.read_csv(BASE_DIR / "gpl96.tsv", sep="\t", dtype=str).set_index("ID")["Gene Symbol"]
    gpl6947 = load_gpl_annot(EV_DIR / "GPL6947.annot.gz")
    gpl6244 = load_gpl_annot(EV_DIR / "GPL6244.annot.gz")
    gpl570 = load_gpl_annot(EV_DIR / "GPL570.annot.gz")

    # Load all 5 studies
    print("Loading & collapsing 5 GEO expression datasets to HGNC gene medians...", flush=True)
    # 1. GSE2034
    expr_2034_raw = pd.read_csv(BASE_DIR / "expr.tsv.gz", sep="\t", index_col=0)
    expr_2034_raw.index = expr_2034_raw.index.astype(str).str.strip()
    clin_2034 = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv").set_index("GSM")
    expr_2034_raw = expr_2034_raw[clin_2034.index]
    gene_2034 = collapse_probes_to_genes(expr_2034_raw, gpl96)
    y_2034 = clin_2034["bone"].astype(int)

    # 2. GSE103357
    expr_103357_raw, meta_103357 = load_geo_series_matrix(EV_DIR / "GSE103357_series_matrix.txt.gz")
    gene_103357 = collapse_probes_to_genes(expr_103357_raw, gpl6947)
    y_103357 = meta_103357["title"].str.contains("P7731", case=False).astype(int)

    # 3. GSE137842
    expr_137842_raw, meta_137842 = load_geo_series_matrix(EV_DIR / "GSE137842_series_matrix.txt.gz")
    gene_137842 = collapse_probes_to_genes(expr_137842_raw, gpl570)
    # Categories:
    # - GSM4089641..643: Bone with metastases (3)
    # - GSM4089644..646: Bone metastatic primary tumour (3)
    # - GSM4089647..649: Non-metastatic primary tumour (3)
    # - GSM4089650: Naive bone (1)

    # 4. GSE32269
    expr_32269_raw, meta_32269 = load_geo_series_matrix(EV_DIR / "GSE32269_series_matrix.txt.gz")
    gene_32269 = collapse_probes_to_genes(expr_32269_raw, gpl96)
    is_crpc_32269 = meta_32269["characteristics"].str.contains("bone metastases", case=False)
    is_loc_32269 = meta_32269["characteristics"].str.contains("localized prostate cancer", case=False)
    is_norm_32269 = meta_32269["characteristics"].str.contains("metastasis: normal", case=False)

    # 5. GSE43332
    expr_43332_raw, meta_43332 = load_geo_series_matrix(EV_DIR / "GSE43332_series_matrix.txt.gz")
    gene_43332 = collapse_probes_to_genes(expr_43332_raw, gpl6244)
    y_43332 = (~meta_43332["characteristics"].str.contains("non-bone", case=False)).astype(int)

    # Common gene-symbol intersection across all 5 studies
    common_genes = sorted(
        set(gene_2034.columns)
        & set(gene_103357.columns)
        & set(gene_137842.columns)
        & set(gene_32269.columns)
        & set(gene_43332.columns)
    )
    print(f"Common HGNC genes across all 5 studies: {len(common_genes)}", flush=True)

    missing_table5 = [g for g in ALBARADEI_TABLE5_34_GENES if g not in common_genes]
    present_table5 = [g for g in ALBARADEI_TABLE5_34_GENES if g in common_genes]
    table5_idx = np.array([common_genes.index(g) for g in present_table5], dtype=int)
    print(f"Albaradei Table 5 mapped: {len(present_table5)}/34 | missing: {missing_table5}", flush=True)

    # Cohort audit table
    cohort_audit = pd.DataFrame([
        {
            "cohort": "GSE103357",
            "platform": "GPL6947",
            "geo_total": int(len(meta_103357)),
            "table1_n": 5,
            "used_n_primary": 5,
            "n_met": int(y_103357.sum()),
            "n_nonmet": int((1 - y_103357).sum()),
            "discrepancy_note": (
                "Exact match (3 P7731 bone-metastatic cell line vs 2 primary breast tumor). "
                "Series matrix is already log-transformed (min=-4.02, max=5.19). "
                "Table 5 gene PSMA7 (Entrez 5688) has no probe on GPL6947."
            ),
        },
        {
            "cohort": "GSE137842",
            "platform": "GPL570",
            "geo_total": int(len(meta_137842)),
            "table1_n": 6,
            "used_n_primary": 6,
            "n_met": 3,
            "n_nonmet": 3,
            "discrepancy_note": (
                "GEO contains 10 samples (3 Bone with metastases, 3 Bone metastatic primary tumour, "
                "3 Non-metastatic primary tumour, 1 Naive bone). Table 1 uses 6 (3 vs 3) without specifying "
                "which met subset; Primary uses Bone metastatic primary tumour (3) vs Non-metastatic primary (3), "
                "Sensitivity 1 uses Bone with metastases (3) vs Non-metastatic primary (3), Sensitivity 2 includes all 10."
            ),
        },
        {
            "cohort": "GSE2034",
            "platform": "GPL96",
            "geo_total": 286,
            "table1_n": 286,
            "used_n_primary": 286,
            "n_met": int(y_2034.sum()),
            "n_nonmet": int((1 - y_2034).sum()),
            "discrepancy_note": "Exact match (69 bone relapse vs 217 non-bone/relapse-free lymph-node-negative breast tumors).",
        },
        {
            "cohort": "GSE32269",
            "platform": "GPL96",
            "geo_total": int(len(meta_32269)),
            "table1_n": 51,
            "used_n_primary": 51,
            "n_met": int(is_crpc_32269.sum()),
            "n_nonmet": int(is_loc_32269.sum()),
            "discrepancy_note": (
                "GEO contains 55 samples (29 bone metastases CRPC, 22 localized prostate cancer, 4 normal bone marrow). "
                "Table 1 uses 51 (excluding 4 normal) but swaps the counts (lists 22 Metastasis / 29 Non-metastasis "
                "instead of GEO's 29 Metastasis / 22 Non-metastasis). Sensitivity 2 includes all 55 (29 vs 26)."
            ),
        },
        {
            "cohort": "GSE43332",
            "platform": "GPL6244",
            "geo_total": int(len(meta_43332)),
            "table1_n": 14,
            "used_n_primary": 14,
            "n_met": int(y_43332.sum()),
            "n_nonmet": int((1 - y_43332).sum()),
            "discrepancy_note": (
                "Exact match (8 bone-metastatic vs 6 non-bone-metastatic prostate cell lines). "
                "Albaradei Table 3 contains a typographical error listing '145' Samples preQC and '14' Samples postQC."
            ),
        },
        {
            "cohort": "TOTAL_PRIMARY_TABLE1",
            "platform": "5-platform intersection",
            "geo_total": 370,
            "table1_n": 362,
            "used_n_primary": 362,
            "n_met": 112,
            "n_nonmet": 250,
            "discrepancy_note": (
                "Table 1 sums to N=362 (5+6+286+51+14; 112 Met vs 250 Non-Met), whereas Albaradei Methods Section 2.4 "
                "states 296 train + 74 test = 370 (the unfiltered GEO total 5+10+286+55+14). Both N=362 and N=370 are audited."
            ),
        },
    ])
    cohort_audit.to_csv(BASE_DIR / "item2_albaradei_cohort_audit.csv", index=False)

    # Helper to stack the 5 studies for each cohort setting
    def assemble_setting(gse137842_mode: str, include_all_geo: bool):
        # GSE137842
        if include_all_geo:
            m_137 = np.ones(len(meta_137842), dtype=bool)
            y_137 = (
                meta_137842["title"].str.contains("Bone with metastases|Bone metastatic primary", case=False)
            ).astype(int)
        elif gse137842_mode == "primary_tumor":
            m_137 = meta_137842["title"].str.contains("primary tumour", case=False).to_numpy()
            y_137 = meta_137842["title"].str.contains("Bone metastatic primary tumour", case=False).astype(int)
        elif gse137842_mode == "bone_met":
            m_137 = meta_137842["title"].str.contains("Bone with metastases|Non-metastatic primary", case=False).to_numpy()
            y_137 = meta_137842["title"].str.contains("Bone with metastases", case=False).astype(int)
        else:
            raise ValueError(gse137842_mode)

        # GSE32269
        if include_all_geo:
            m_322 = np.ones(len(meta_32269), dtype=bool)
            y_322 = is_crpc_32269.astype(int)
        else:
            m_322 = (~is_norm_32269).to_numpy()
            y_322 = is_crpc_32269.astype(int)

        X_parts = [
            gene_103357[common_genes].to_numpy(dtype=float),
            gene_137842.loc[meta_137842.index[m_137], common_genes].to_numpy(dtype=float),
            gene_2034[common_genes].to_numpy(dtype=float),
            gene_32269.loc[meta_32269.index[m_322], common_genes].to_numpy(dtype=float),
            gene_43332[common_genes].to_numpy(dtype=float),
        ]
        y_parts = [
            y_103357.to_numpy(dtype=int),
            y_137.loc[meta_137842.index[m_137]].to_numpy(dtype=int),
            y_2034.to_numpy(dtype=int),
            y_322.loc[meta_32269.index[m_322]].to_numpy(dtype=int),
            y_43332.to_numpy(dtype=int),
        ]
        s_parts = [
            np.repeat("GSE103357", len(y_parts[0])),
            np.repeat("GSE137842", len(y_parts[1])),
            np.repeat("GSE2034", len(y_parts[2])),
            np.repeat("GSE32269", len(y_parts[3])),
            np.repeat("GSE43332", len(y_parts[4])),
        ]
        X_all = np.vstack(X_parts)
        y_all = np.concatenate(y_parts)
        s_all = np.concatenate(s_parts)
        assert not np.isnan(X_all).any(), "Unexpected NaNs in assembled matrix"
        return X_all, y_all, s_all

    settings = [
        ("Primary_N362", "primary_tumor", False),
        ("Sensitivity1_GSE137842_BoneMet_N362", "bone_met", False),
        ("Sensitivity2_Unfiltered_N370", "all", True),
    ]

    all_summaries: List[dict] = []
    all_folds: List[dict] = []
    for label, mode, inc_all in settings:
        X_s, y_s, st_s = assemble_setting(mode, inc_all)
        print(
            f"\nRunning {label}: N={len(y_s)} (Met={int(y_s.sum())}, NonMet={int((1-y_s).sum())})",
            flush=True,
        )
        sum_rows, fold_rows = evaluate_protocol_runs(
            label, X_s, y_s, st_s, common_genes, table5_idx,
        )
        all_summaries.extend(sum_rows)
        all_folds.extend(fold_rows)
        df_tmp = pd.DataFrame(sum_rows)
        for _, r in df_tmp[df_tmp["model"] == "MLP_DNN"].iterrows():
            print(
                f"  MLP_DNN | {r['protocol']:38s} | AUC={r['auc_mean']:.4f} +/- {r['auc_sd']:.4f} "
                f"(delta={r['leakage_delta_vs_clean']:+.4f})",
                flush=True,
            )

    df_res = pd.DataFrame(all_summaries)
    df_folds = pd.DataFrame(all_folds)
    df_res.to_csv(BASE_DIR / "item2_albaradei_leakage_results.csv", index=False)
    df_folds.to_csv(BASE_DIR / "item2_albaradei_fold_details.csv", index=False)
    print(f"\nCompleted in {time.time() - t0:.1f}s. Saved outputs to {BASE_DIR}", flush=True)


if __name__ == "__main__":
    main()
