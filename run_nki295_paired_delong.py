#!/usr/bin/env python3
"""
run_nki295_paired_delong.py

Paired two-sided DeLong test (DeLong et al., 1988; Sun & Xu, 2014) comparing
frozen Random Forest vs. CD44 gene score and single-gene baseline on NKI295
(Agilent 25k, 9,266 shared unambiguous HGNC symbols, matched 295/295 to
Harrell et al. 2012 Supplemental Table 3).

Note: Because NKI295 is mapped cross-platform at the HGNC gene-symbol level
(3 Agilent CD44 probes collapsed by unweighted mean into one CD44 gene column),
the untrained CD44 score (-z) and the frozen single-gene baseline (SelectKBest
k=1, which selected CD44 in both full-cohort and ER+ GSE2034 fits) produce the
exact same ranking on NKI295 (up to a strictly monotonic affine transform) and
therefore yield identical paired DeLong test results against Random Forest.

Output: nki295_paired_delong_results.csv
"""

from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from run_external_validation import fit_frozen_models, zscore_cohort
from run_nki295_validation import (
    BASE_DIR,
    EV_DIR,
    collapse_by_symbol,
    load_nki295_expression,
    zscore_with_nan_to_zero,
)
from run_published_signatures import delong_components

warnings.filterwarnings("ignore")


def paired_delong_full(y_true: np.ndarray, score_a: np.ndarray, score_b: np.ndarray) -> dict:
    """Two-sided paired DeLong test returning diff, SE, 95% CI, z, and p-value."""
    y_true = np.asarray(y_true, dtype=int)
    m = int((y_true == 1).sum())
    n = int((y_true == 0).sum())
    auc_a, _, _, _, v10_a, v01_a = delong_components(y_true, score_a)
    auc_b, _, _, _, v10_b, v01_b = delong_components(y_true, score_b)

    s10 = np.cov(np.vstack([v10_a, v10_b]), ddof=1)
    s01 = np.cov(np.vstack([v01_a, v01_b]), ddof=1)
    cov = s10 / m + s01 / n
    var_diff = float(cov[0, 0] + cov[1, 1] - 2.0 * cov[0, 1])
    se_diff = float(np.sqrt(max(var_diff, 0.0)))
    diff = float(auc_a - auc_b)
    z_crit = float(stats.norm.ppf(0.975))
    ci_lo = diff - z_crit * se_diff
    ci_hi = diff + z_crit * se_diff
    if se_diff <= 1e-15:
        z_stat, p_val = 0.0, 1.0
    else:
        z_stat = diff / se_diff
        p_val = float(2.0 * stats.norm.sf(abs(z_stat)))
    return {
        "auc_rf": round(auc_a, 4),
        "auc_comp": round(auc_b, 4),
        "delta_auc": round(diff, 4),
        "se_diff": round(se_diff, 4),
        "ci_lo": round(ci_lo, 4),
        "ci_hi": round(ci_hi, 4),
        "z_stat": round(z_stat, 4),
        "p_value": round(p_val, 6),
        "delta_ci_str": f"{diff:+.3f} ({ci_lo:+.3f} to {ci_hi:+.3f})",
    }


def main() -> None:
    har = pd.read_excel(EV_DIR / "10549_2011_1619_MOESM1_ESM.xls", sheet_name="Supplemental Table 3", header=2)
    har_nki = har[har["Cohort"] == "NKI295"].copy()
    har_nki["nki_col"] = "NKI_" + har_nki["Other Patient ID"].astype(str).str.strip()
    har_nki["bone"] = har_nki["Bone relapse"].astype(int)
    har_nki["any_relapse"] = har_nki["Any relapse"].astype(int)
    har_nki["er"] = har_nki[" ER clincial "].astype(int)

    nki_expr_raw, _, fdata = load_nki295_expression()
    nki_expr_raw = nki_expr_raw[har_nki["nki_col"].tolist()]
    nki_probe_to_sym = {
        str(pid): str(sym).strip()
        for pid, sym in zip(fdata.index.astype(str), fdata["NCBI.gene.symbol"])
        if pd.notna(sym) and str(sym).strip() not in ("", "NA", "nan", "---")
    }
    nki_sym_df = collapse_by_symbol(nki_expr_raw, nki_probe_to_sym)

    clin = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    expr_2034 = pd.read_csv(BASE_DIR / "expr.tsv", sep="\t", index_col=0)
    expr_2034.index = expr_2034.index.astype(str)
    gpl = pd.read_csv(BASE_DIR / "gpl96.tsv", sep="\t", comment="#", dtype=str, usecols=["ID", "Gene Symbol"])
    gpl["ID"] = gpl["ID"].astype(str)
    gpl_probe_to_sym = {}
    for pid, val in zip(gpl["ID"], gpl["Gene Symbol"]):
        if pid not in expr_2034.index or pd.isna(val):
            continue
        toks = sorted({t.strip() for t in str(val).split("///") if t.strip() and t.strip() != "---"})
        if len(toks) == 1:
            gpl_probe_to_sym[pid] = toks[0]

    e2034_vals = expr_2034.values.astype(float)
    if np.nanmax(e2034_vals) > 50:
        expr_2034 = pd.DataFrame(np.log2(np.clip(e2034_vals, 0.0, None) + 1.0), index=expr_2034.index, columns=expr_2034.columns)
    e2034_sym_df = collapse_by_symbol(expr_2034, gpl_probe_to_sym)

    shared_syms = np.array(sorted(set(e2034_sym_df.index) & set(nki_sym_df.index)))
    assert len(shared_syms) == 9266

    clin_prim = clin[~((clin["relapse"] == 1) & (clin["bone"] == 0))].copy()
    clin_er = clin_prim[clin_prim["ER Status"].astype(str).str.strip().isin(["ER+", "1", "positive"])].copy()
    assert len(clin_er) == 186

    X_train_full = zscore_cohort(e2034_sym_df.loc[shared_syms, clin_prim["GSM"].tolist()].T.values.astype(float))
    y_train_full = clin_prim["bone"].astype(int).values
    X_train_er = zscore_cohort(e2034_sym_df.loc[shared_syms, clin_er["GSM"].tolist()].T.values.astype(float))
    y_train_er = clin_er["bone"].astype(int).values
    sym_series = pd.Series(shared_syms, index=shared_syms)

    frozen_full, _, sel_full, _ = fit_frozen_models(X_train_full, y_train_full, shared_syms, sym_series, "GSE2034_N248_sym")
    frozen_er, _, sel_er, _ = fit_frozen_models(X_train_er, y_train_er, shared_syms, sym_series, "GSE2034_ERpos_N186_sym")
    assert sel_full == "CD44" and sel_er == "CD44"

    X_nki_z = zscore_with_nan_to_zero(nki_sym_df.loc[shared_syms].T.values.astype(float))
    cd44_idx = int(np.where(shared_syms == "CD44")[0][0])
    sc_cd44 = -X_nki_z[:, cd44_idx]

    idx_prim = np.where((har_nki["bone"].values == 1) | (har_nki["any_relapse"].values == 0))[0]
    idx_sec = np.arange(len(har_nki))
    idx_er_prim = np.where((har_nki["er"].values == 1) & ((har_nki["bone"].values == 1) | (har_nki["any_relapse"].values == 0)))[0]

    # Cross-check exact reproducibility against saved nki295_external_validation_results.csv
    saved = pd.read_csv(BASE_DIR / "nki295_external_validation_results.csv")

    contrasts = [
        ("NKI295 Primary [bone vs relapse-free]", idx_prim, frozen_full),
        ("NKI295 Secondary [bone vs all non-bone]", idx_sec, frozen_full),
        ("NKI295 ER+ Primary [Full-cohort frozen]", idx_er_prim, frozen_full),
        ("NKI295 ER+ Primary [ER+-trained frozen]", idx_er_prim, frozen_er),
    ]

    rows = []
    for eval_label, idx, fdict in contrasts:
        yt = har_nki["bone"].values[idx]
        Xt = X_nki_z[idx]
        p_rf = fdict["RF"].predict_proba(Xt)[:, 1]
        p_single = fdict["InFoldSingle"].predict_proba(Xt)[:, 1]
        sc_c = sc_cd44[idx]

        # Sanity check exact match to saved CSV
        ref_rf = float(saved[(saved["eval_label"] == eval_label) & (saved["model_key"] == "RF")]["auc"].iloc[0])
        res_cd44 = paired_delong_full(yt, p_rf, sc_c)
        assert abs(res_cd44["auc_rf"] - ref_rf) <= 1e-4, f"AUC mismatch: {res_cd44['auc_rf']} vs {ref_rf}"

        res_single = paired_delong_full(yt, p_rf, p_single)
        rows.append({
            "contrast": eval_label,
            "n_bone": int(yt.sum()),
            "n_control": int((yt == 0).sum()),
            "comparison": "RF vs. CD44 gene score (-z, 3 Agilent probes collapsed)",
            **res_cd44,
        })
        rows.append({
            "contrast": eval_label,
            "n_bone": int(yt.sum()),
            "n_control": int((yt == 0).sum()),
            "comparison": "RF vs. single-gene baseline (CD44)",
            **res_single,
        })

    out_df = pd.DataFrame(rows)
    out_df.to_csv(BASE_DIR / "nki295_paired_delong_results.csv", index=False)
    print("\n=== NKI295 PAIRED DELONG TEST RESULTS ===")
    print(out_df[["contrast", "comparison", "auc_rf", "auc_comp", "delta_ci_str", "z_stat", "p_value"]].to_string(index=False))


if __name__ == "__main__":
    main()
