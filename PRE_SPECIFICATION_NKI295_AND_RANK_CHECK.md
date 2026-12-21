# Pre-Specification: NKI295 External Validation & GSE2603 Rank-Based Normalization Check

**Date (UTC):** 2026-12-21  
**Status:** Committed to Git **prior** to computing any `NKI295` or `GSE2603` rank-normalized AUC or statistic.

---

## 1. NKI295 External Validation (Third Independent Cohort, Cross-Platform)

- **Expression source:** Official Bioconductor experiment package `breastCancerNKI` v1.42.0 (`nki.rda`, Agilent 25k two-color oligo array, `24,481` probes × `337` tumors, log-ratio scale `[-2.0, +2.0]`, `0.66%` missing values).
- **Clinical / bone-relapse labels:** Harrell et al. (2012) workbook `10549_2011_1619_MOESM1_ESM.xls`, worksheet `"Supplemental Table 3"`, `Cohort == "NKI295"` (`295` tumors; `53` bone relapse `Bone relapse = 1`, `31` other-site relapse `Any relapse = 1 & Bone relapse = 0`, `211` distant-relapse-free `Any relapse = 0`; `225 ER+`, `70 ER−`; `191 LN−`, `104 LN+`; `0` missing bone labels).
- **Sample matching:** Exact patient ID match between Harrell `"Other Patient ID"` and `breastCancerNKI` `phenoData` row name `NKI_<id>` (`295 / 295` matched, `0` missing).
- **Cross-platform gene-symbol mapping (fixed before looking at any outcome):**
  - On `GPL96` (`GSE2034`), each probe with a single unambiguous `Gene Symbol` token (or `'///'`-delimited exact HGNC token matching) is grouped by symbol and collapsed via **unweighted mean** of log2-transformed expression per sample.
  - On `NKI295` (`Agilent`), each probe with a non-empty `NCBI.gene.symbol` is grouped by symbol and collapsed via **unweighted mean** (skipping `NaN`) per sample.
  - The common feature matrix is the exact intersection of HGNC gene symbols present on both `GPL96` and `NKI295` (excluding empty / `---` tokens).
  - Residual gene-level `NaN` values in `NKI295` (after multi-probe averaging) are replaced by the cohort gene mean (equivalently `0.0` after within-cohort z-scoring).
- **Preprocessing & frozen model scoring:**
  - `GSE2034` (`N = 248`) and `NKI295` are standardized gene-wise **within each cohort** (`ddof=0`, `std < 1e-8 -> 1.0`).
  - `CD44` (no training): negated within-cohort z-score of `CD44` (lower `CD44` = higher risk; direction fixed from `GSE2034`).
  - Frozen pipelines (`LogReg`, `RF`, `SVM`, `SingleProbe`): fit **once** on primary `GSE2034` (`N = 248`) across the shared gene-symbol matrix using the exact 5-fold inner CV grid from `run_external_validation.py`, frozen, and scored **once** on `NKI295`.
  - Pre-specified published signatures (`PMC4819548_15gene`, `Kang2003_Fig3C_11gene`, `Smid2008_MSigDB_companion`): exact signed mean gene-level z-score rule with directions fixed from `preregistered_signatures.json`.
- **Contrasts evaluated:**
  - **Primary (`N = 264`):** `53` bone relapses vs. `211` distant-relapse-free controls (`31` other-site relapses excluded).
  - **Secondary (`N = 295`):** `53` bone relapses vs. `242` all non-bone controls.
  - **ER+ Primary** (`ER clincial == 1`): evaluated with both full-cohort-frozen and ER+-retrained-frozen models.
- **Inference:** Asymptotic DeLong 95% CI (Sun & Xu, 2014) and 2,000-resample stratified bootstrap 95% CI. All results reported regardless of direction or significance.

---

## 2. GSE2603 Rank-Based Within-Sample Normalization Check (Supplement Only)

- **Purpose:** Test whether the null replication of frozen models and published signatures in deduplicated `GSE2603` (`MSK79`, `N = 79`) is sensitive to within-cohort z-score normalization vs. a cohort-independent within-sample rank transformation.
- **Exact transform:** For each sample row `i`, replace its `p` probe intensities by within-sample fractional midranks: `r_ij = (rank(x_ij) - 0.5) / p` in `(0, 1)`.
- **Frozen models (`LogReg`, `RF`, `SVM`, `SingleProbe`):** Transform both `GSE2034` (`N = 248`) and `GSE2603` (`MSK79`) with the exact same within-sample fractional rank transform across the `22,277` shared GPL96/GPL570 probes; fit each pipeline once on rank-transformed `GSE2034` (5-fold inner CV only), freeze, and score once on rank-transformed `GSE2603`.
- **Untrained `CD44` & published signatures (`PMC4819548_15gene`, `Kang2003_Fig3C_11gene`, `Smid2008_MSigDB_companion`):** Score each patient by the signed mean of within-sample fractional ranks across mapped probes/genes (with pre-specified risk directions from `preregistered_signatures.json` / `GSE2034`), zero fitting and zero cohort-level statistics.
- **Reporting rule:** Supplement only (do not alter any existing `Table 3` or z-score discovery/external numbers).
