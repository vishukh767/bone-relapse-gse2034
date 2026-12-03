# Information leakage, selection bias, and parsimonious baselines in microarray-based breast cancer bone metastasis prediction

**Running title:** Parsimonious baselines and leakage in bone metastasis prediction  
**Repository:** [https://github.com/vishukh767/bone-relapse-gse2034](https://github.com/vishukh767/bone-relapse-gse2034)  
**Target Journal:** *Journal of King Saud University – Science* (JKSUS)

---

## Authors & Affiliations

- **Vishwas Khandelwal**<sup>1</sup> — Department of Computer Science and Engineering, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India
- **Parneeta Chaudhary**<sup>2,*</sup> — Department of Applied Sciences and Humanities, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India

<sup>*</sup>**Corresponding author:** Parneeta Chaudhary (`parneeta@vips.edu`)

---

## Public Datasets

All microarray expression matrices and clinical annotations analyzed in this study are publicly hosted at the NCBI Gene Expression Omnibus (GEO):

1. **Discovery / Primary Audit Cohort — GSE2034** (Wang et al., *Lancet* 2005; Affymetrix HG-U133A / GPL96, 22,283 probes, $N = 286$ node-negative primary breast tumors):  
   [https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034)
   - **Primary contrast ($N = 248$):** 69 bone relapses vs. 179 distant relapse-free controls (using `!Sample_characteristics_ch1 = bone relapses: 1/0`, correcting the web summary label `"Brain relapses"` which lists only 10 events).
   - **Secondary sensitivity cohort ($N = 286$):** 69 bone relapses vs. 217 non-bone controls.
   - **ER-positive subgroup ($N = 186$):** 57 bone relapses vs. 129 relapse-free controls.
2. **External Validation Feasibility Audit — GSE12276** (Bos et al., *Nature* 2009; Affymetrix HG-U133 Plus 2.0 / GPL570, $N = 204$ primary tumors):  
   [https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276)
   - Audited in [GSE12276_feasibility_report.md](GSE12276_feasibility_report.md): `other` ($n = 169$), `local` ($n = 19$), `brain + other` ($n = 8$), `brain` ($n = 8$), and **0 isolated bone relapse events**.

### Regenerating `expr.tsv` from NCBI GEO

The raw expression matrix (`expr.tsv`, ~37.5 MB) is excluded from Git tracking via `.gitignore`. Download `GSE2034_series_matrix.txt.gz` from the GSE2034 GEO page above and extract `expr.tsv` (`probes x GSM`):

```bash
zcat GSE2034_series_matrix.txt.gz | sed -n '/series_matrix_table_begin/,/series_matrix_table_end/p' | grep -v '^!' | sed 's/"//g' > expr.tsv
```

On Windows PowerShell/Python, unzip `GSE2034_series_matrix.txt.gz`, keep lines strictly between `!series_matrix_table_begin` and `!series_matrix_table_end`, remove header `!` lines, strip quotes, and save as tab-separated `expr.tsv` in the repository root. Note that `GSE2034_clinical_merged.csv` and `gpl96.tsv` are included directly in this repository, and all downstream `.csv` result tables are committed for verification without re-running raw training.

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

### 3. ER+ Subgroup ($N = 186$), Leakage Benchmark & Cross-Seed Feature Stability

- **ER+ subgroup ($N = 186$, retrained from scratch inside ER+):** Retrained multivariate AUCs fell to **0.619–0.663** (RF `0.663 ± 0.102`, Elastic-Net `0.619 ± 0.088`, RBF-SVM `0.635 ± 0.091`), while `CD44` mean z-score reached **`0.724 ± 0.105`** (ER+ Nadeau–Bengio $df = 14$: CD44 vs. Elastic-Net `t = 2.330, p = 0.035`; CD44 vs. RBF-SVM `t = 2.581, p = 0.022`; CD44 vs. RF `t = 1.438, p = 0.172`). In-fold Youden thresholds raised ER+ RF sensitivity from `0.320 ± 0.154` to `0.602 ± 0.207` (`t* = 0.336 ± 0.076`).
- **Information leakage benchmark:** Un-nested global ANOVA screening on real GSE2034 inflated AUCs to **`0.787–0.813`** ($k = 50$) and **`0.820–0.847`** ($k = 200$). On 10 independent synthetic $N(0, 1)$ Gaussian noise matrices ($248 \times 22,283$), strict in-fold screening stayed near chance (`0.500–0.518`), whereas global `k = 50` pre-selection inflated AUCs to **`0.947–0.988`** (`0.970 ± 0.015` Elastic-Net, `0.947 ± 0.031` RF, `0.988 ± 0.009` RBF-SVM).
- **Cross-seed top-20 RF probe stability:** Pairwise overlap across outer seeds (42, 123, 456) was `3/20` (`J = 0.081`), `3/20` (`J = 0.081`), and `6/20` (`J = 0.176`), giving mean overlap `4.0/20` (**mean Jaccard `J = 0.113`**).

---

## Reproduction Instructions

```bash
pip install -r requirements.txt

# 1. Core nested CV runs (requires expr.tsv in repo root)
python run_pipeline.py
python run_pipeline.py --secondary

# 2. Full CSV traceability suite (baselines, Nadeau-Bengio, Youden, leakage & noise, 100-perm nulls)
python run_full_traceability_suite.py

# 3. Empirical step-function composite Figure 1 (reads CSVs + OOF predictions)
python generate_revised_figure1.py

# 4. Build manuscript, Title Page, Supplementary Tables (S1-S8), and reports from CSVs
python fix_all_jksus_deliverables.py

# 5. Automated end-to-end verification suite
python verify_submission_package.py
```

---

## Repository Layout

- **Submission Documents:**
  - `Information_leakage_selection_bias_and_parsimonious_baselines_in_microarray-based_breast_cancer_bone_metastasis_prediction.docx` — Blinded main manuscript
  - `Title_Page.docx` — Title page, authors, affiliations, declarations, and exact word counts
  - `Supplementary_Tables.docx` — Supplementary Tables S1–S8 (including the 27-item TRIPOD+AI checklist)
- **Figures & Audit Reports:**
  - `figure1_composite_revised.png`, `extracted_figure_2.png`, `figure_1a_empirical_roc.png`
  - `GSE12276_feasibility_report.md`, `TRACEABILITY_SUMMARY.md`
- **Pipeline, Audit & Build Scripts:**
  - `run_pipeline.py`, `run_infold_baseline_and_ttest.py`, `run_er_positive_and_threshold_calibration.py`, `compute_er_positive_nadeau_bengio.py`, `run_full_traceability_suite.py`, `generate_oof_and_empirical_roc.py`, `plot_roc_empirical.py`, `generate_revised_figure1.py`, `shap_analysis.py`, `null_rf_svm.py`, `test_noise_leakage.py`, `extra_analyses.py`, `parse_gse12276.py`, `check_emc_overlap.py`, `check_gsm_details.py`, `check_probe_overlap.py`, `jksus_helpers.py`, `build_final_jksus_submission.py`, `build_supplementary_tables.py`, `fix_all_jksus_deliverables.py`, `verify_submission_package.py`
- **Metadata & Saved Result CSVs:**
  - `GSE2034_clinical_merged.csv`, `gpl96.tsv`, `GSE12276_header.txt`, `results_table_main.csv`, `results_table_secondary.csv`, `oof_predictions_nested_cv.csv`, `oof_fold_metrics_all_models.csv`, `table2_baselines_summary.csv`, `nadeau_bengio_all_comparisons.csv`, `nadeau_bengio_er_positive.csv`, `baseline_comparison_infold_probe.csv`, `er_positive_subgroup_and_thresholds.csv`, `full_cohort_youden_summary.csv`, `full_cohort_youden_folds.csv`, `importance_stability_RF.csv`, `shap_top20.csv`, `label_shuffle_null_all3.csv`, `label_shuffle_null_summary.csv`, `leakage_and_noise_benchmark.csv`

---

## License

Released under the [MIT License](LICENSE).
