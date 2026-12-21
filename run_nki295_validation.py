#!/usr/bin/env python3
"""
run_nki295_validation.py

Cross-platform external validation of frozen GSE2034 models, untrained CD44,
and pre-specified published bone-metastasis signatures on NKI295 (van de Vijver
et al., 2002; Agilent 25k two-color oligo array via Bioconductor breastCancerNKI
v1.42.0), using organ-specific bone-relapse labels from Harrell et al. (2012)
worksheet "Supplemental Table 3".

Executed strictly AFTER pre-specification commit `8beb923`
(`PRE_SPECIFICATION_NKI295_AND_RANK_CHECK.md`). Zero parameters, weights,
thresholds, or risk directions are tuned or flipped on NKI295.

Outputs:
  - nki295_mapping_audit.csv
  - nki295_external_validation_results.csv
  - nki295_signature_external_results.csv
"""

from __future__ import annotations

import json
import tarfile
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import rdata
from sklearn.metrics import balanced_accuracy_score, f1_score, roc_auc_score, confusion_matrix

from run_external_validation import (
    bootstrap_auc_ci,
    delong_roc_auc_ci,
    fit_frozen_models,
    zscore_cohort,
)

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"


def load_nki295_expression() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Extract NKI295 expr (probes x samples), phenoData, and featureData from Bioconductor tarball."""
    tar_path = EV_DIR / "breastCancerNKI_1.42.0.tar.gz"
    if not tar_path.exists():
        raise FileNotFoundError(f"Missing {tar_path}")
    tmp_rda = EV_DIR / "_nki_tmp.rda"
    with tarfile.open(tar_path, "r:gz") as tf:
        raw = tf.extractfile("breastCancerNKI/data/nki.rda").read()
    tmp_rda.write_bytes(raw)
    try:
        nki = rdata.conversion.convert(rdata.parser.parse_file(str(tmp_rda)))["nki"]
        expr_da = nki.assayData.frame["exprs"]
        pdata = nki.phenoData.data.copy()
        fdata = nki.featureData.data.copy()
        arr = np.asarray(expr_da, dtype=float)
        expr_df = pd.DataFrame(arr, index=fdata.index.astype(str), columns=pdata.index.astype(str))
        return expr_df, pdata, fdata
    finally:
        if tmp_rda.exists():
            tmp_rda.unlink()


def collapse_by_symbol(expr_df: pd.DataFrame, probe_to_sym: dict[str, str]) -> pd.DataFrame:
    """Collapse multiple probes per HGNC gene symbol via unweighted mean (skipping NaN)."""
    mapped_probes = [p for p in expr_df.index if p in probe_to_sym]
    sub = expr_df.loc[mapped_probes].copy()
    sub["__sym__"] = [probe_to_sym[p] for p in mapped_probes]
    return sub.groupby("__sym__", sort=True).mean()


def zscore_with_nan_to_zero(X: np.ndarray) -> np.ndarray:
    """Within-cohort gene-wise z-score, setting residual NaNs (gene mean) to 0.0."""
    mean = np.nanmean(X, axis=0, keepdims=True)
    mean = np.where(np.isnan(mean), 0.0, mean)
    std = np.nanstd(X, axis=0, ddof=0, keepdims=True)
    std = np.where(np.isnan(std) | (std < 1e-8), 1.0, std)
    out = (X - mean) / std
    return np.where(np.isnan(out), 0.0, out)


def eval_scores(y_true: np.ndarray, y_score: np.ndarray, y_pred_prob: np.ndarray | None = None) -> dict:
    auc, se, lo, hi = delong_roc_auc_ci(y_true, y_score)
    blo, bhi = bootstrap_auc_ci(y_true, y_score, n_boot=2000, seed=42)
    res = {
        "auc": round(auc, 4),
        "delong_se": round(se, 4),
        "delong_ci_lo": round(lo, 4),
        "delong_ci_hi": round(hi, 4),
        "boot_ci_lo": round(blo, 4),
        "boot_ci_hi": round(bhi, 4),
        "auc_ci_str": f"{auc:.3f} ({lo:.3f}–{hi:.3f})",
        "boot_ci_str": f"{auc:.3f} ({blo:.3f}–{bhi:.3f})",
    }
    if y_pred_prob is not None:
        pred = (y_pred_prob >= 0.5).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
        res["sens_05"] = round(tp / (tp + fn) if (tp + fn) else 0.0, 4)
        res["spec_05"] = round(tn / (tn + fp) if (tn + fp) else 0.0, 4)
        res["bacc_05"] = round(float(balanced_accuracy_score(y_true, pred)), 4)
        res["f1_05"] = round(float(f1_score(y_true, pred, zero_division=0)), 4)
    else:
        res["sens_05"] = np.nan
        res["spec_05"] = np.nan
        res["bacc_05"] = np.nan
        res["f1_05"] = np.nan
    return res


def main() -> None:
    # 1. Load Harrell NKI295 clinical labels
    har = pd.read_excel(EV_DIR / "10549_2011_1619_MOESM1_ESM.xls", sheet_name="Supplemental Table 3", header=2)
    har_nki = har[har["Cohort"] == "NKI295"].copy()
    har_nki["patient_id"] = har_nki["Other Patient ID"].astype(str).str.strip()
    har_nki["nki_col"] = "NKI_" + har_nki["patient_id"]
    har_nki["bone"] = har_nki["Bone relapse"].astype(int)
    har_nki["any_relapse"] = har_nki["Any relapse"].astype(int)
    har_nki["er"] = har_nki[" ER clincial "].astype(int)
    har_nki["ln"] = har_nki["LN status"].astype(int)
    assert len(har_nki) == 295

    # 2. Load NKI295 expression and align 295/295
    nki_expr_raw, _, fdata = load_nki295_expression()
    missing_cols = [c for c in har_nki["nki_col"] if c not in nki_expr_raw.columns]
    if missing_cols:
        raise RuntimeError(f"Missing NKI295 sample columns: {missing_cols[:10]}")
    nki_expr_raw = nki_expr_raw[har_nki["nki_col"].tolist()]

    # 3. Map NKI295 probes -> NCBI.gene.symbol
    nki_probe_to_sym: dict[str, str] = {}
    for pid, sym in zip(fdata.index.astype(str), fdata["NCBI.gene.symbol"]):
        if pd.isna(sym):
            continue
        s = str(sym).strip()
        if s and s not in ("NA", "nan", "---"):
            nki_probe_to_sym[pid] = s
    nki_sym_df = collapse_by_symbol(nki_expr_raw, nki_probe_to_sym)

    # 4. Load GSE2034 discovery expression & clinical data; map GPL96 probes -> single-token Gene Symbol
    clin = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    expr_2034 = pd.read_csv(BASE_DIR / "expr.tsv", sep="\t", index_col=0)
    expr_2034.index = expr_2034.index.astype(str)
    gpl = pd.read_csv(BASE_DIR / "gpl96.tsv", sep="\t", comment="#", dtype=str, usecols=["ID", "Gene Symbol"])
    gpl["ID"] = gpl["ID"].astype(str)

    # Map unambiguous single-symbol probes (or first valid symbol for '///' entries? Pre-spec: exact token matching)
    # To avoid many-to-many probe ambiguity in the shared matrix, keep probes with a single unique HGNC token.
    gpl_probe_to_sym: dict[str, str] = {}
    for pid, val in zip(gpl["ID"], gpl["Gene Symbol"]):
        if pid not in expr_2034.index or pd.isna(val):
            continue
        toks = sorted({t.strip() for t in str(val).split("///") if t.strip() and t.strip() != "---"})
        if len(toks) == 1:
            gpl_probe_to_sym[pid] = toks[0]

    # GSE2034 log2(x+1) check: raw MAS5 intensities -> log2
    e2034_vals = expr_2034.values.astype(float)
    if np.nanmax(e2034_vals) > 50:
        expr_2034 = pd.DataFrame(np.log2(np.clip(e2034_vals, 0.0, None) + 1.0), index=expr_2034.index, columns=expr_2034.columns)
    e2034_sym_df = collapse_by_symbol(expr_2034, gpl_probe_to_sym)

    shared_syms = np.array(sorted(set(e2034_sym_df.index) & set(nki_sym_df.index)))
    assert "CD44" in shared_syms, "CD44 missing from shared symbols!"
    print(f"Shared unambiguous gene symbols (GPL96 <-> NKI295): {len(shared_syms)} | NKI295 matched: {nki_expr_raw.shape[1]}/295", flush=True)

    # Save mapping audit
    pr = json.loads((BASE_DIR / "preregistered_signatures.json").read_text(encoding="utf-8"))
    nki_sym_set = set(nki_sym_df.index)
    audit_rows = [
        {"metric": "nki295_matched_samples", "value": int(nki_expr_raw.shape[1]), "detail": "Harrell Supplemental Table 3 NKI295 <-> breastCancerNKI v1.42.0"},
        {"metric": "nki295_bone_relapse", "value": int(har_nki["bone"].sum()), "detail": "Bone relapse = 1"},
        {"metric": "nki295_other_relapse", "value": int(((har_nki["any_relapse"] == 1) & (har_nki["bone"] == 0)).sum()), "detail": "Any relapse = 1 & Bone relapse = 0"},
        {"metric": "nki295_relapse_free", "value": int((har_nki["any_relapse"] == 0).sum()), "detail": "Any relapse = 0"},
        {"metric": "nki295_er_positive", "value": int((har_nki["er"] == 1).sum()), "detail": "ER clinical = 1"},
        {"metric": "nki295_ln_positive", "value": int((har_nki["ln"] == 1).sum()), "detail": "LN status = 1"},
        {"metric": "nki295_total_probes", "value": int(nki_expr_raw.shape[0]), "detail": "Agilent 25k two-color oligo array"},
        {"metric": "nki295_mapped_unique_symbols", "value": int(len(nki_sym_df)), "detail": "Non-empty NCBI.gene.symbol collapsed by mean"},
        {"metric": "gpl96_mapped_unique_symbols", "value": int(len(e2034_sym_df)), "detail": "Single-token Gene Symbol collapsed by mean"},
        {"metric": "shared_gene_symbols", "value": int(len(shared_syms)), "detail": "Exact intersection used for frozen GSE2034 -> NKI295 models"},
    ]
    pd.DataFrame(audit_rows).to_csv(BASE_DIR / "nki295_mapping_audit.csv", index=False)

    # 5. Build aligned training matrices (Primary N=248 & ER+ N=186)
    clin_prim = clin[~((clin["relapse"] == 1) & (clin["bone"] == 0))].copy()
    clin_er = clin_prim[clin_prim["ER Status"].astype(str).str.strip().isin(["ER+", "1", "positive"])].copy()
    assert len(clin_er) == 186, f"Expected 186 ER+ discovery patients, got {len(clin_er)}"

    X_train_full = zscore_cohort(e2034_sym_df.loc[shared_syms, clin_prim["GSM"].tolist()].T.values.astype(float))
    y_train_full = clin_prim["bone"].astype(int).values
    X_train_er = zscore_cohort(e2034_sym_df.loc[shared_syms, clin_er["GSM"].tolist()].T.values.astype(float))
    y_train_er = clin_er["bone"].astype(int).values

    # Dummy symbol series for fit_frozen_models logging
    sym_series = pd.Series(shared_syms, index=shared_syms)
    print("Fitting frozen GSE2034 gene-symbol models (Primary N=248)...", flush=True)
    frozen_full, specs_full, _, _ = fit_frozen_models(X_train_full, y_train_full, shared_syms, sym_series, "GSE2034_N248_sym")
    print("Fitting frozen GSE2034 ER+ gene-symbol models (N=186)...", flush=True)
    frozen_er, specs_er, _, _ = fit_frozen_models(X_train_er, y_train_er, shared_syms, sym_series, "GSE2034_ERpos_N186_sym")

    # 6. Prepare NKI295 full-cohort z-scored matrix
    X_nki_all_z = zscore_with_nan_to_zero(nki_sym_df.loc[shared_syms].T.values.astype(float))
    cd44_idx = int(np.where(shared_syms == "CD44")[0][0])

    # Evaluation contrasts
    idx_prim = np.where((har_nki["bone"].values == 1) | (har_nki["any_relapse"].values == 0))[0]
    idx_sec = np.arange(len(har_nki))
    idx_er_prim = np.where((har_nki["er"].values == 1) & ((har_nki["bone"].values == 1) | (har_nki["any_relapse"].values == 0)))[0]
    idx_er_sec = np.where(har_nki["er"].values == 1)[0]

    contrasts = [
        ("NKI295 Primary [bone vs relapse-free]", "Primary", "All", idx_prim, frozen_full, "GSE2034_N248_sym"),
        ("NKI295 Secondary [bone vs all non-bone]", "Secondary", "All", idx_sec, frozen_full, "GSE2034_N248_sym"),
        ("NKI295 ER+ Primary [Full-cohort frozen]", "Primary", "ER+", idx_er_prim, frozen_full, "GSE2034_N248_sym"),
        ("NKI295 ER+ Primary [ER+-trained frozen]", "Primary", "ER+", idx_er_prim, frozen_er, "GSE2034_ERpos_N186_sym"),
        ("NKI295 ER+ Secondary [ER+-trained frozen]", "Secondary", "ER+", idx_er_sec, frozen_er, "GSE2034_ERpos_N186_sym"),
    ]

    model_labels = {
        "CD44_mean": "CD44 gene score (no training, -z)",
        "InFoldSingle": "Single-gene baseline (in-fold SelectKBest)",
        "RF": "Random Forest (frozen)",
        "LogReg": "Elastic-Net LogReg (frozen)",
        "SVM": "RBF-SVM (frozen)",
    }

    rows = []
    for eval_label, ctype, subg, idx, fdict, tsrc in contrasts:
        yt = har_nki["bone"].values[idx]
        Xt = X_nki_all_z[idx]
        # Untrained CD44
        sc_cd44 = -Xt[:, cd44_idx]
        m = eval_scores(yt, sc_cd44, None)
        rows.append({
            "cohort": "NKI295",
            "eval_label": eval_label,
            "contrast_type": ctype,
            "subgroup": subg,
            "n_total": int(len(idx)),
            "n_bone": int(yt.sum()),
            "n_control": int((yt == 0).sum()),
            "train_source": "None (fixed GSE2034 direction: -z)",
            "model_key": "CD44_mean",
            "model_label": model_labels["CD44_mean"],
            **m,
        })
        for mk in ["InFoldSingle", "RF", "LogReg", "SVM"]:
            probs = fdict[mk].predict_proba(Xt)[:, 1]
            m = eval_scores(yt, probs, probs)
            rows.append({
                "cohort": "NKI295",
                "eval_label": eval_label,
                "contrast_type": ctype,
                "subgroup": subg,
                "n_total": int(len(idx)),
                "n_bone": int(yt.sum()),
                "n_control": int((yt == 0).sum()),
                "train_source": tsrc,
                "model_key": mk,
                "model_label": model_labels[mk],
                **m,
            })

    res_df = pd.DataFrame(rows)
    res_df.to_csv(BASE_DIR / "nki295_external_validation_results.csv", index=False)
    print("\n=== NKI295 FROZEN MODEL RESULTS ===")
    print(res_df[["eval_label", "n_bone", "n_control", "model_key", "auc_ci_str"]].to_string(index=False))

    # 7. Pre-specified published signatures on NKI295 (using ALL mapped NCBI symbols on NKI295)
    nki_full_z = pd.DataFrame(
        zscore_with_nan_to_zero(nki_sym_df.T.values.astype(float)),
        index=nki_sym_df.columns,
        columns=nki_sym_df.index,
    )
    sig_rows = []
    # Match exact signature schema from preregistered_signatures.json
    sig_dict = pr["signatures"]
    if isinstance(sig_dict, dict):
        sig_items = list(sig_dict.items())
    else:
        sig_items = [(s.get("signature_id", s.get("id")), s) for s in sig_dict]

    for sig_id, meta in sig_items:
        if meta.get("status") not in ("READY_EVALUATE", "READY_COMPANION_SENSITIVITY"):
            continue
        genes = meta.get("genes", [])
        if not genes:
            continue
        terms = []
        n_mapped = 0
        for g in genes:
            cands = [g["symbol"]] + list(g.get("aliases", []))
            hit = next((c for c in cands if c in nki_sym_set), None)
            if hit is not None:
                n_mapped += 1
                terms.append(float(g["direction"]) * nki_full_z[hit].values)
        score = np.mean(np.vstack(terms), axis=0)
        for eval_label, idx in [
            ("NKI295 Primary [bone vs relapse-free]", idx_prim),
            ("NKI295 Secondary [bone vs all non-bone]", idx_sec),
            ("NKI295 ER+ Primary [whole-cohort z-score]", idx_er_prim),
        ]:
            yt = har_nki["bone"].values[idx]
            m = eval_scores(yt, score[idx], None)
            sig_rows.append({
                "signature_id": sig_id,
                "eval_label": eval_label,
                "n_genes_total": int(len(genes)),
                "n_genes_mapped_nki295": int(n_mapped),
                "n_total": int(len(idx)),
                "n_bone": int(yt.sum()),
                "n_control": int((yt == 0).sum()),
                **m,
            })

    sig_df = pd.DataFrame(sig_rows)
    sig_df.to_csv(BASE_DIR / "nki295_signature_external_results.csv", index=False)
    print("\n=== NKI295 PUBLISHED SIGNATURES RESULTS ===")
    print(sig_df[["signature_id", "eval_label", "n_genes_mapped_nki295", "n_genes_total", "auc_ci_str"]].to_string(index=False))

    # Print frozen model specs for traceability
    print("\n=== NKI295 FROZEN MODEL SELECTED SPECS ===")
    print(pd.DataFrame(specs_full).to_string(index=False))


if __name__ == "__main__":
    main()
