#!/usr/bin/env python3
"""
run_gse2603_rank_norm_check.py

Item 4 (Supplement Only): Within-sample rank-based normalization sensitivity check
for deduplicated GSE2603 (MSK79, N = 79).

Replaces within-cohort per-probe z-scoring with a cohort-independent within-sample
fractional midrank transform r_ij = (rank(x_ij) - 0.5) / p across the 22,277 shared
GPL96/GPL570 probes:
  - Frozen GSE2034 models (LogReg, RF, SVM, SingleProbe): trained once on
    within-sample rank-transformed GSE2034 (N = 248, 5-fold inner CV only), frozen,
    and scored once on rank-transformed GSE2603 (MSK79).
  - Untrained CD44 and pre-specified published signatures: mean within-sample
    fractional rank across mapped probes/genes with fixed pre-specified risk
    direction (zero fitting, zero cohort-level statistics).

Executed strictly AFTER pre-specification commit `8beb923`.
Output: gse2603_rank_norm_results.csv
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from run_external_validation import (
    CANONICAL_CD44_PROBES,
    bootstrap_auc_ci,
    delong_roc_auc_ci,
    fit_frozen_models,
    read_geo_matrix,
)
from run_published_signatures import build_symbol_index, match_gene_to_probes

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"
DROP_DUPS = {"GSM50103", "GSM50087", "GSM50075"}


def within_sample_frac_rank(X: np.ndarray) -> np.ndarray:
    """Replace each sample row's p probe intensities with fractional midranks in (0, 1)."""
    n, p = X.shape
    out = np.empty((n, p), dtype=float)
    for i in range(n):
        out[i] = (rankdata(X[i], method="average") - 0.5) / p
    return out


def score_entry(label_type: str, model_id: str, eval_label: str, y_true: np.ndarray, scores: np.ndarray, note: str = "") -> dict:
    auc, se, lo, hi = delong_roc_auc_ci(y_true, scores)
    blo, bhi = bootstrap_auc_ci(y_true, scores, n_boot=2000, seed=42)
    return {
        "category": label_type,
        "model_or_signature": model_id,
        "eval_label": eval_label,
        "n_total": int(len(y_true)),
        "n_bone": int(y_true.sum()),
        "n_control": int((y_true == 0).sum()),
        "auc": round(auc, 4),
        "delong_se": round(se, 4),
        "delong_ci_lo": round(lo, 4),
        "delong_ci_hi": round(hi, 4),
        "boot_ci_lo": round(blo, 4),
        "boot_ci_hi": round(bhi, 4),
        "auc_ci_str": f"{auc:.3f} ({lo:.3f}–{hi:.3f})",
        "boot_ci_str": f"{auc:.3f} ({blo:.3f}–{bhi:.3f})",
        "note": note,
    }


def main() -> None:
    # 1. Load GSE2034 & GSE2603 expression on the 22,277 shared GPL96/GPL570 probes
    expr_2034 = read_geo_matrix(EV_DIR / "GSE2034_series_matrix.txt.gz") if (EV_DIR / "GSE2034_series_matrix.txt.gz").exists() else pd.read_csv(BASE_DIR / "expr.tsv", sep="\t", index_col=0)
    expr_12276 = read_geo_matrix(EV_DIR / "GSE12276_series_matrix.txt.gz")
    expr_2603 = read_geo_matrix(EV_DIR / "GSE2603_series_matrix.txt.gz")
    expr_2034.index = expr_2034.index.astype(str)
    expr_12276.index = expr_12276.index.astype(str)
    expr_2603.index = expr_2603.index.astype(str)

    shared_probes = np.array(sorted(set(expr_2034.index) & set(expr_12276.index) & set(expr_2603.index)))
    assert len(shared_probes) == 22277, f"Expected 22,277 shared probes, got {len(shared_probes)}"

    # 2. Load clinical metadata (GSE2034 primary N=248; GSE2603 MSK79 deduplicated)
    clin_2034 = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    clin_2034_p = clin_2034[~((clin_2034["relapse"] == 1) & (clin_2034["bone"] == 0))].copy()

    c26 = pd.read_csv(EV_DIR / "GSE2603_82_primary_clinical.csv")
    c26 = c26[~c26["GSM"].isin(DROP_DUPS)].reset_index(drop=True)
    assert len(c26) == 79

    # 3. Within-sample fractional rank transform (monotone -> identical before/after log2)
    X_tr_raw = expr_2034.loc[shared_probes, clin_2034_p["GSM"].tolist()].T.values.astype(float)
    X_26_raw = expr_2603.loc[shared_probes, c26["GSM"].tolist()].T.values.astype(float)

    X_tr_rank = within_sample_frac_rank(X_tr_raw)
    X_26_rank = within_sample_frac_rank(X_26_raw)

    # 4. Fit frozen GSE2034 models on rank-transformed GSE2034 (5-fold inner CV only)
    gpl = pd.read_csv(BASE_DIR / "gpl96.tsv", sep="\t", comment="#", dtype=str, usecols=["ID", "Gene Symbol"])
    gpl["ID"] = gpl["ID"].astype(str)
    gpl_map = gpl.set_index("ID")["Gene Symbol"]

    y_tr = clin_2034_p["bone"].astype(int).values
    frozen, specs, _, _ = fit_frozen_models(X_tr_rank, y_tr, shared_probes, gpl_map, "GSE2034_N248_rank")

    # 5. Evaluate contrasts on deduplicated GSE2603 (Primary GEO relapse-free, Secondary all non-bone)
    y_bone = c26["bm event"].astype(int).values
    idx_prim = np.where((y_bone == 1) | (c26["met event"].astype(int).values == 0))[0]
    idx_sec = np.arange(len(c26))

    probe_to_idx = {p: i for i, p in enumerate(shared_probes)}
    cd44_idxs = [probe_to_idx[p] for p in CANONICAL_CD44_PROBES]
    single_idx = probe_to_idx["209835_x_at"]

    rows = []
    for eval_label, idx in [
        ("GSE2603 (MSK79) Primary [GEO relapse-free]", idx_prim),
        ("GSE2603 (MSK79) Secondary [bone vs all non-bone]", idx_sec),
    ]:
        yt = y_bone[idx]
        Xt = X_26_rank[idx]
        # Untrained CD44 mean rank (negated: lower CD44 = higher risk)
        sc_cd44 = -Xt[:, cd44_idxs].mean(axis=1)
        rows.append(score_entry("Untrained baseline", "CD44_mean (8 probes, -rank)", eval_label, yt, sc_cd44, "Fixed GSE2034 direction"))
        # Single-probe CD44 209835_x_at (negated)
        rows.append(score_entry("Untrained baseline", "Single-probe CD44 209835_x_at (-rank)", eval_label, yt, -Xt[:, single_idx], "Fixed GSE2034 direction"))
        # Frozen models trained on rank-transformed GSE2034
        for mk in ["InFoldSingle", "RF", "LogReg", "SVM"]:
            probs = frozen[mk].predict_proba(Xt)[:, 1]
            rows.append(score_entry("Frozen GSE2034 model (rank-trained)", mk, eval_label, yt, probs, "Trained on GSE2034 N=248 within-sample ranks"))

    # 6. Pre-specified published signatures (mean within-sample fractional rank, gene-averaged)
    pr = json.loads((BASE_DIR / "preregistered_signatures.json").read_text(encoding="utf-8"))
    sym_idx = build_symbol_index(gpl, "Gene Symbol", allowed_probes=set(shared_probes))
    sig_dict = pr["signatures"]
    sig_items = list(sig_dict.items()) if isinstance(sig_dict, dict) else [(s.get("signature_id", s.get("id")), s) for s in sig_dict]

    for sig_id, meta in sig_items:
        if meta.get("status") not in ("READY_EVALUATE", "READY_COMPANION_SENSITIVITY"):
            continue
        genes = meta.get("genes", [])
        if not genes:
            continue
        terms = []
        n_mapped = 0
        for g in genes:
            _, pids = match_gene_to_probes(g["symbol"], g.get("aliases", []), sym_idx)
            if pids:
                n_mapped += 1
                pidxs = [probe_to_idx[p] for p in pids]
                terms.append(float(g["direction"]) * X_26_rank[:, pidxs].mean(axis=1))
        sig_score = np.mean(np.vstack(terms), axis=0)
        for eval_label, idx in [
            ("GSE2603 (MSK79) Primary [GEO relapse-free]", idx_prim),
            ("GSE2603 (MSK79) Secondary [bone vs all non-bone]", idx_sec),
        ]:
            rows.append(
                score_entry(
                    "Published signature (mean rank)",
                    sig_id,
                    eval_label,
                    y_bone[idx],
                    sig_score[idx],
                    f"{n_mapped}/{len(genes)} mapped on shared 22,277 probes",
                )
            )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(BASE_DIR / "gse2603_rank_norm_results.csv", index=False)
    print("=== GSE2603 (MSK79) WITHIN-SAMPLE RANK NORMALIZATION RESULTS ===")
    print(out_df[["category", "model_or_signature", "eval_label", "auc_ci_str"]].to_string(index=False))
    print("\n=== RANK-TRAINED FROZEN SPECS ===")
    print(pd.DataFrame(specs).to_string(index=False))


if __name__ == "__main__":
    main()
