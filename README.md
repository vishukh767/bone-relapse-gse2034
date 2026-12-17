# Auditing machine learning prediction of breast cancer bone relapse: information leakage, single-gene baselines and frozen external validation

**Running title:** Auditing bone relapse prediction models  
**Repository:** [https://github.com/vishukh767/bone-relapse-gse2034](https://github.com/vishukh767/bone-relapse-gse2034)  
**Target Journal:** *Computer Methods and Programs in Biomedicine* (Elsevier; single-anonymized review)

---

## Authors & Affiliations

- **Vishwas Khandelwal**<sup>1</sup> — Department of Computer Science and Engineering, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India
- **Parneeta Chaudhary**<sup>2,*</sup> — Department of Applied Sciences and Humanities, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India

<sup>*</sup>**Corresponding author:** Parneeta Chaudhary (`parneeta@vips.edu`)

---

## Public Datasets & Curation Audit (Stage A)

All microarray matrices and clinical metadata analyzed in this study are publicly hosted at NCBI GEO and in the supplemental curation of Harrell et al. (*Breast Cancer Res. Treat.* 2012;132(2):523–535, `doi:10.1007/s10549-011-1619-7`):

1. **Discovery Cohort — GSE2034** (Wang et al., *Lancet* 2005; Affymetrix HG-U133A / GPL96, 22,283 probes, $N = 286$ node-negative primary breast tumors):  
   [https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034)
   - **Primary contrast ($N = 248$):** 69 bone relapses vs. 179 distant relapse-free controls (using `!Sample_characteristics_ch1 = bone relapses: 1/0`, correcting the GEO web summary label `"Brain relapses"` which lists 10 events).
   - **Secondary sensitivity cohort ($N = 286$):** 69 bone relapses vs. 217 non-bone controls.
   - **ER-positive subgroup ($N = 186$):** 57 bone relapses vs. 129 relapse-free controls.
2. **External Validation Cohort 1 — GSE12276 / EMC192** (Bos et al., *Nature* 2009; Affymetrix HG-U133 Plus 2.0 / GPL570, $N = 204$ GEO arrays -> **$N = 192$** non-overlapping tumors in Harrell et al.; referenced as *Supplemental Table 2* in text and stored on worksheet `Supplemental Table 3` of their workbook):  
   [https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276)
   - Raw GEO metadata pools non-brain distant metastases into `"other"` and omits nodal status, whereas Harrell et al. compile organ-specific first/distant relapse (`102` bone, `71` other-site distant, `19` distant-relapse-free `Any relapse = 0`—all 19 annotated as `local` in GEO; ER status: `116 ER+`, `73 ER−`, `3 missing`; `192/192` coded `LN status = 0`).
   - Three-way duplicate audit (`check_emc_overlap.py`: CEL filename normalization stripping `JA-`, exact survival months, rank-1 cross-platform expression correlation across `22,277` shared probes) identified **11 overlapping Erasmus MC patients** in raw GEO `GSE12276` (`r_z = 0.384–0.540`); Harrell et al. had already removed all 11 duplicates plus `GSM308390`, leaving **0 residual patient overlap** in `EMC192`.
3. **External Validation Cohort 2 — GSE2603 / MSK79 (Deduplicated)** (Minn et al., *Nature* 2005; Affymetrix HG-U133A / GPL96, **82** primary tumors after excluding 22 MDA-MB-231 cell-line samples and 17 tumors lacking follow-up, reduced to **$N = 79$ unique patients** after deduplication):  
   [https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2603](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2603)
   - Cross-check (`stage_a_gse2603_crosscheck.csv`): **82/82 (100%)** match between GEO (`bm event`, `path er status`) and Harrell et al. on bone relapse (`14` positive, `68` negative) and ER status (`46 ER+`, `36 ER−`), with 3 non-bone/non-lung discrepancies on overall relapse (`GSM50062`, `GSM50100`, `GSM50102`: GEO `met event = 1` vs. Harrell `Any relapse = 0`).
   - Duplicate clinical pair audit (`stage_a_gse2603_duplicate_audit.csv`): Three pairs (`GSM50035`/`GSM50103`, `GSM50086`/`GSM50087`, `GSM50074`/`GSM50075`) had identical clinical profiles (`raw_r = 0.8834–0.8857`, `z_r = 0.1058–0.2164`, discordant subtypes on two pairs); one array per pair (`GSM50103`, `GSM50087`, `GSM50075`) was excluded prior to z-scoring, yielding **$N = 79$ unique primary patients** (`51/79` [64.6%] node-positive vs. `54/82` [65.9%] prior to deduplication).
4. **Harrell Workbook Cohort Counts ($N = 855$ total; `stage_a_harrell_cohort_counts.csv`):**  
   `EMC192 = 192` (`102` bone, `71` other, `19` `Any=0`; `192` LN−), `EMC286 = 286` (`69` bone, `26` other, `191` `Any=0` vs. `179` GEO relapse-free controls; `286` LN−), `MSK82 = 82` (`14` bone, `10` other, `58` `Any=0`; `28` LN− / `54` LN+), `NKI295 = 295` (`53` bone, `31` other, `211` `Any=0`; omitted to keep single-platform Affymetrix GPL96/GPL570 probe identity across `22,277` shared probes).

### Regenerating `expr.tsv` from NCBI GEO

The raw expression matrix (`expr.tsv`, ~37.5 MB) and compressed raw GEO series matrices (`external_validation/*.gz`, `*.xls`) are excluded from Git tracking via `.gitignore`. Download `GSE2034_series_matrix.txt.gz` from the GSE2034 GEO page above and extract `expr.tsv` (`probes x GSM`):

```bash
zcat GSE2034_series_matrix.txt.gz | sed -n '/series_matrix_table_begin/,/series_matrix_table_end/p' | grep -v '^!' | sed 's/"//g' > expr.tsv
```

On Windows PowerShell/Python, unzip `GSE2034_series_matrix.txt.gz`, keep lines strictly between `!series_matrix_table_begin` and `!series_matrix_table_end`, remove header `!` lines, strip quotes, and save as tab-separated `expr.tsv` in the repository root. Note that `GSE2034_clinical_merged.csv`, `gpl96.tsv`, and all downstream `.csv` result tables are committed directly in this repository for verification without re-running raw training.

---

## Key Verified Results Summary

All numbers below trace 1-to-1 to CSV outputs generated inside this repository (see [TRACEABILITY_SUMMARY.md](TRACEABILITY_SUMMARY.md)).

### 1. Leakage-Free 5×5 Repeated Nested CV & Seed-42 100-Permutation Null ($N = 248$)

| Model | 15-Fold ROC-AUC | Pooled OOF AUC | Balanced Acc. (@ 0.5) | Sensitivity (@ 0.5) | Sensitivity (Youden $t^*$) | Seed 42 Null AUC (mean ± SD / max) | Seed 42 Empirical $p$ |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Elastic-Net LogReg** | 0.680 ± 0.035 | 0.677 | 0.601 ± 0.053 | 0.503 ± 0.101 | 0.647 ± 0.097 | 0.503 ± 0.049 / 0.712 | `p = 0.020 (0.0198)` |
| **Random Forest (RF)** | 0.695 ± 0.062 | 0.692 | 0.585 ± 0.058 | 0.320 ± 0.106 | 0.755 ± 0.122 | 0.494 ± 0.060 / 0.669 | `p < 0.01 (0.0099)` |
| **RBF-SVM** | 0.665 ± 0.044 | 0.659 | 0.590 ± 0.048 | 0.348 ± 0.107 | 0.649 ± 0.183 | 0.498 ± 0.060 / 0.698 | `p < 0.01 (0.0099)` |

- **Secondary $N = 286$ sensitivity analysis:** RF = `0.678 ± 0.070`, Elastic-Net = `0.655 ± 0.064`, RBF-SVM = `0.653 ± 0.076` (`results_table_secondary.csv`).

### 2. Parsimonious Baselines & Nadeau–Bengio Corrected Resampled $t$-Tests ($df = 14$)

| Pipeline | Features ($p$) | 15-Fold ROC-AUC | Balanced Accuracy | Nadeau–Bengio Test (RF vs. Comparator) |
|---|---:|---:|---:|---|
| Clinical ER status only | 1 | 0.553 ± 0.052 | 0.553 ± 0.052 | `t = 3.998, p = 0.001` |
| In-fold best single probe (unbiased) | 1 | 0.627 ± 0.093 | 0.589 ± 0.076 | `t = 1.196, p = 0.252` |
| RBF-SVM (full pipeline) | 22,283 | 0.665 ± 0.044 | 0.590 ± 0.048 | `t = 0.912, p = 0.377` |
| Elastic-Net LogReg (full pipeline) | 22,283 | 0.680 ± 0.035 | 0.601 ± 0.053 | `t = 0.459, p = 0.654` |
| **Random Forest (full pipeline)** | 22,283 | **0.695 ± 0.062** | **0.585 ± 0.058** | *Reference model* |
| Clinical ER status + CD44 (8 probes) | 9 | 0.692 ± 0.068 | 0.622 ± 0.062 | `t = 0.064, p = 0.950` |
| CD44 multi-probe baseline (8 probes) | 8 | 0.696 ± 0.065 | 0.612 ± 0.064 | `t = -0.027, p = 0.979` |
| CD44 mean z-score baseline | 1 | 0.704 ± 0.074 | 0.650 ± 0.066 | `t = -0.213, p = 0.835` |

- Unbiased in-fold `SelectKBest(k=1)` selected a `CD44` probe in **9 / 15** training folds (`209835_x_at` in 7 folds; `212014_x_at` in 2 folds). Elastic-Net vs. in-fold single probe: `t = 0.959, p = 0.354`.

### 3. Frozen External Validation (Stage B; `22,277` Shared Affymetrix Probes, Zero Overlap)

| Model / Baseline | GSE12276 Primary (`102 vs 19`) | GSE12276 Secondary (`102 vs 90`) | GSE2603 Primary (`14 vs 53`) | GSE2603 Secondary (`14 vs 65`) |
|---|---|---|---|---|
| **CD44 mean z-score (no training)** | 0.686 (0.542–0.829) | 0.594 (0.513–0.675) | 0.394 (0.225–0.562) | 0.432 (0.263–0.601) |
| **Single-probe [CD44 (`209835_x_at`)]** | 0.698 (0.554–0.842) | 0.606 (0.526–0.686) | 0.352 (0.186–0.517) | 0.382 (0.216–0.548) |
| **Random Forest (`k = 200`, frozen)** | 0.701 (0.586–0.817) | 0.614 (0.535–0.694) | 0.511 (0.351–0.670) | 0.500 (0.342–0.658) |
| **Elastic-Net LogReg (`k = 200`, frozen)** | 0.591 (0.449–0.733) | 0.563 (0.481–0.644) | 0.527 (0.366–0.688) | 0.512 (0.353–0.671) |
| **RBF-SVM (`k = 200`, frozen)** | 0.669 (0.545–0.793) | 0.607 (0.527–0.686) | 0.546 (0.390–0.701) | 0.541 (0.386–0.695) |

- **Benchmark positioning (Stage C):** Zhou and Liu (*BMC Cancer* 2014;14:618; Table 3) trained DPBM across pooled external cohorts (`GSE12276`, `GSE2603`, `NKI295`) and reported **AUC = 0.61** on independent `GSE2034` (`SVM = 0.60`). Albaradei et al. (*Front. Genet.* 2021;12:771092) screened DEGs via ImaGEO across 5 pooled cohorts (`370` tumors) prior to an 80/20 split, reporting **92.11%** internal and **85.78%** TCGA AUCs.
- **ER+ subgroup validation (`Table S10b`):** Within `GSE12276` ER+ primary patients (`74 vs 11`), full-cohort frozen RF scored `0.683 (0.525–0.841)` and untrained CD44 scored `0.612 (0.394–0.830)`, while ER+-retrained frozen pipelines scored `0.459–0.630`; within deduplicated `GSE2603` ER+ primary patients (`9 vs 31`), all ER+-trained (`0.369–0.491`) and full-cohort (`0.369–0.527`) comparators stayed near chance.

### 4. ER+ Subgroup ($N = 186$), Leakage Benchmark & Cross-Seed Feature Stability

- **ER+ subgroup ($N = 186$, retrained from scratch inside ER+):** Retrained multivariate AUCs fell to **0.619–0.663** (RF `0.663 ± 0.102`, Elastic-Net `0.619 ± 0.088`, RBF-SVM `0.635 ± 0.091`), while `CD44` mean z-score reached **`0.724 ± 0.105`** (ER+ Nadeau–Bengio $df = 14$: CD44 vs. Elastic-Net `t = 2.330, p = 0.035`; CD44 vs. RBF-SVM `t = 2.581, p = 0.022`; CD44 vs. RF `t = 1.438, p = 0.172`). In-fold Youden thresholds raised ER+ RF sensitivity from `0.320 ± 0.154` to `0.602 ± 0.207` (`t* = 0.336 ± 0.076`).
- **Information leakage benchmark:** Un-nested global ANOVA screening on real GSE2034 inflated AUCs to **`0.787–0.813`** ($k = 50$) and **`0.820–0.847`** ($k = 200$). On 10 independent synthetic $N(0, 1)$ Gaussian noise matrices ($248 \times 22,283$), strict in-fold screening stayed near chance (`0.518 ± 0.096` / `0.500 ± 0.097` / `0.518 ± 0.091`), whereas global `k = 50` pre-selection inflated AUCs to **`0.947–0.988`** (`0.970 ± 0.015` Elastic-Net, `0.947 ± 0.031` RF, `0.988 ± 0.009` RBF-SVM).
- **Cross-seed top-20 RF probe stability:** Pairwise overlap across outer seeds (42, 123, 456) was `3/20` (`J = 0.081`), `3/20` (`J = 0.081`), and `6/20` (`J = 0.176`), giving mean overlap `4.0/20` (**mean Jaccard `J = 0.113`**).

### 5. CMPB Methodological Extensions (Items 1–6; Tables S11–S16b; Figures 4–6)

- **Pre-registered published bone-relapse signatures (`preregister_item1_signatures.py`, `run_published_signatures.py`, Tables S11a–c & S12):** Untrained Savci-Heijink et al. (2016; `PMC4819548` 15-gene signature) scored `0.659 (0.513–0.806)` on `GSE12276` Primary (`p = 0.655` vs. single-probe `CD44`), `0.711 (0.638–0.785)` on `GSE12276` Secondary (`p = 0.021`), and `0.481 (0.324–0.638)` on deduplicated `GSE2603`; Smid et al. (2008) MSigDB companion (`423` genes) scored `0.630` / `0.686` on `GSE12276` and `0.516` on `GSE2603`; the MSKCC-derived Kang et al. (2003) Figure 3C 11-gene program (`11/11` mapped) showed the reverse split, scoring **`0.713 (0.541–0.885)`** on MSKCC `GSE2603` Primary (`p = 0.0054` vs. single-probe `CD44`; `0.703` Secondary) yet falling to `0.464 (0.302–0.626)` on Erasmus MC `GSE12276` Primary (`0.424` Secondary, `p = 0.0050` worse than single-probe `CD44`). (`Smid 2006` directional weights and the legacy 102-gene Kang supplement remain documented in `ITEM1_MISSING_RESOURCES_REPORT.md`.)
- **Five-cohort Albaradei et al. (2021) leakage re-run (`run_albaradei_leakage_audit.py`, Tables S13a–b):** Across 20 stratified 80/20 splits on `GSE103357`, `GSE137842`, `GSE2034`, `GSE32269`, and `GSE43332` (`9,445` shared symbols, `N = 362`), pre-split standardization, top-34 DEG selection, and pre-split SMOTE yielded neural-network `AUC = 0.9059 ± 0.0271` (`RBF-SVM = 0.9200 ± 0.0264`), whereas restricting SMOTE inside training dropped `MLP_DNN` to `0.7883 ± 0.0284` and confining selection and standardization strictly inside training splits reduced `MLP_DNN` to **`0.7013 ± 0.0585`** (**`+0.2046` leakage inflation**).
- **External probability calibration & DCA (`run_calibration_and_dca.py`, Figure 4, Tables S14a–b):** Frozen `GSE2034` models under-predicted absolute risk on `GSE12276` under prevalence shift (`27.8%` discovery vs. `84.3%` Primary / `53.1%` Secondary; Primary `ECE = 0.361–0.561`, Secondary `Single-probe CD44` lowest Brier `0.255` and `ECE = 0.119`).
- **Sample-size learning curves (`run_learning_curve.py`, Figure 5, Tables S15a–b):** Across `50%–100%` of `GSE2034` (`N = 124..248`), RF nested-CV AUC plateaued (`0.695 ± 0.116` → `0.695 ± 0.062`) while 5-fold-averaged top-20 Jaccard climbed only from `J = 0.018` (`0.67/20`) to `0.083` (`3.00/20`).
- **Fine–Gray competing-risks survival (`run_competing_risks_fine_gray.py`, Figure 6, Tables S16a–b):** On `GSE2034` (`N = 286`: `69` bone `E = 1`, `38` competing non-bone `E = 2`, `179` censored), `CD44` achieved `sHR = 1.908 (1.528–2.382)` (`p = 1.14e-08`) and Wolbers IPCW `C = 0.683 (0.623–0.741)` (120-month bone CIF `35.2%` vs. `13.6%`), comparable to or exceeding OOF `Ridge_FineGray_Top50` (`0.660`), `InFoldSingle` (`0.659`), and `RF` (`0.659`); external IPCW `C`-indices spanned `0.519–0.570` on `GSE12276` and `0.396–0.555` on `GSE2603`.

---

## Reproduction Instructions

```bash
pip install -r requirements.txt

# 1. Core nested CV runs (requires expr.tsv in repo root)
python run_pipeline.py
python run_pipeline.py --secondary

# 2. Full CSV traceability suite (baselines, Nadeau-Bengio, Youden, leakage & noise, 100-perm nulls)
python run_full_traceability_suite.py

# 3. Stage A duplicate & cohort audit + Stage B external validation (requires raw files in external_validation/)
python check_emc_overlap.py
python run_external_validation.py

# 4. Empirical Figure 1, 350-dpi SHAP Figure 2, External Validation Figure 3 & Graphical Abstract
python generate_revised_figure1.py
python shap_analysis.py
python generate_figure3_external_validation.py
python generate_graphical_abstract.py

# 5. Build CBM manuscript, Title Page, Highlights, Supplementary Tables (S1-S10) & reports
python build_all_deliverables.py

# 6. Automated end-to-end verification suite (baseline CBM & CMPB 14-file bundle)
python verify_submission_package.py
python build_cmpb_package.py
python verify_cmpb_package.py
python -m pytest -v
```

---

## Repository Layout

- **CMPB Submission Bundle (`cmpb_submission/` & `CMPB_submission_files_updated.zip`):**
  - `cmpb_submission/Manuscript.docx` — CMPB Full Length Article (324-word structured abstract, Items 1–6 integrated, 31 Crossref-verified sequential references, Figure legends 1–6, embedded Figures 1–6)
  - `cmpb_submission/Tables.docx` — Main Tables 1–3 in 3-line APA/booktabs format
  - `cmpb_submission/Supplementary_Tables.docx` — Unified Supplementary Tables S1–S16b (27 APA 3-line tables including the 27-item TRIPOD+AI checklist in Table S8)
  - `cmpb_submission/Cover_Letter.docx`, `Declarations_and_author_statements.docx`, `Ethics_Statement.docx`, `Highlights.docx` (5 bullets, each <= 85 characters)
  - `cmpb_submission/Figure1.tif`–`Figure6.tif` & `Graphical_Abstract.tif` — LZW-compressed 300+ dpi RGB TIFF exports (generated by `build_cmpb_package.py`)
- **Baseline CBM Reference Documents:**
  - `Information_leakage_selection_bias_and_parsimonious_baselines_in_microarray-based_breast_cancer_bone_metastasis_prediction.docx` — Single-anonymized main manuscript (199-word Abstract, Tables 1–3, Figures 1–3, CBM back-matter)
  - `Title_Page.docx` — Title page, authors, affiliations, and mandatory CBM declarations
  - `Highlights.docx` — Four manuscript highlights (each <= 85 characters including spaces)
  - `graphical_abstract.png` — 310-dpi landscape Graphical Abstract (`3255 × 1302` px)
  - `Supplementary_Tables.docx` — Supplementary Tables S1–S10 (15 tables including the 27-item TRIPOD+AI checklist, Stage A audits incl. S9d GSE2603 deduplication, and Stage B full external validation matrix)
- **Figures & Audit Reports:**
  - `figure1_composite_revised.png`, `extracted_figure_2.png`, `figure3_external_validation.png`, `graphical_abstract.png`, `figure_1a_empirical_roc.png`
  - `GSE12276_feasibility_report.md`, `TRACEABILITY_SUMMARY.md`
- **Pipeline, Validation & Build Scripts:**
  - `run_pipeline.py`, `run_infold_baseline_and_ttest.py`, `run_er_positive_and_threshold_calibration.py`, `compute_er_positive_nadeau_bengio.py`, `run_full_traceability_suite.py`, `run_external_validation.py`, `generate_oof_and_empirical_roc.py`, `plot_roc_empirical.py`, `generate_revised_figure1.py`, `generate_figure3_external_validation.py`, `generate_graphical_abstract.py`, `shap_analysis.py`, `null_rf_svm.py`, `test_noise_leakage.py`, `extra_analyses.py`, `parse_gse12276.py`, `check_emc_overlap.py`, `check_gsm_details.py`, `check_probe_overlap.py`, `cbm_helpers.py`, `build_cbm_submission.py`, `build_supplementary_tables.py`, `build_all_deliverables.py`, `verify_submission_package.py`
- **Metadata & Saved Result CSVs:**
  - `GSE2034_clinical_merged.csv`, `gpl96.tsv`, `GSE12276_header.txt`, `results_table_main.csv`, `results_table_secondary.csv`, `oof_predictions_nested_cv.csv`, `oof_fold_metrics_all_models.csv`, `table2_baselines_summary.csv`, `nadeau_bengio_all_comparisons.csv`, `nadeau_bengio_er_positive.csv`, `baseline_comparison_infold_probe.csv`, `er_positive_subgroup_and_thresholds.csv`, `full_cohort_youden_summary.csv`, `full_cohort_youden_folds.csv`, `importance_stability_RF.csv`, `shap_top20.csv`, `label_shuffle_null_all3.csv`, `label_shuffle_null_summary.csv`, `leakage_and_noise_benchmark.csv`, `stage_a_harrell_cohort_counts.csv`, `stage_a_emc_overlap_verified.csv`, `stage_a_gse2603_crosscheck.csv`, `stage_a_gse2603_duplicate_audit.csv`, `external_validation_results.csv`, `external_validation_predictions.csv`, `external_validation_frozen_model_specs.csv`

---

## License

Released under the [MIT License](LICENSE).

---

## Reusable Leakage Audit Package (`microarray-leakage-audit`)

To run the full leakage-free nested CV, unbiased single-gene baseline, cross-seed Jaccard stability, and Gaussian-noise leakage audit on GSE2034 or any expression matrix via a single CLI command, see [AUDIT_PACKAGE_README.md](AUDIT_PACKAGE_README.md):

```bash
pip install .
leakage-audit --expr expr.tsv.gz --clinical GSE2034_clinical_merged.csv --sample-col GSM --label-col bone --exclude-query "relapse == 1 and bone == 0" --out-dir audit_outputs
```
