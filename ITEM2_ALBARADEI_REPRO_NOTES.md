# Item 2 Reproduction & Leakage Audit Notes: Albaradei et al. (2021)

**Reference:** Albaradei, S., Uludag, M., Thafar, M. A., Gojobori, T., Essack, M., & Gao, X. (2021). *Predicting Bone Metastasis Using Gene Expression-Based Machine Learning Models.* Frontiers in Genetics, 12:771092 (`PMC8631472`, `PMID 34858485`, local XML: `external_validation/Albaradei2021_PMC8631472.xml`).  
**Audit Script:** `run_albaradei_leakage_audit.py`  
**Outputs:** `item2_albaradei_cohort_audit.csv`, `item2_albaradei_leakage_results.csv`, `item2_albaradei_fold_details.csv`

---

## 1. Summary of Leakage Quantification

Albaradei et al. (2021) reported a validation **AUC of 0.9211 (92.11%)** for a two-hidden-layer deep neural network (`DNN`, 12 and 8 nodes) trained on 34 hub genes across five pooled GEO breast and prostate cancer datasets (`GSE103357`, `GSE137842`, `GSE2034`, `GSE32269`, `GSE43332`). In their workflow, differential expression meta-analysis (ImaGEO), protein-protein interaction hub selection (GeneMANIA/CytoHubba), and cross-study standardization were performed across **all** GEO samples *before* the 80/20 train/validation split, and SMOTE oversampling placement was undisclosed.

Re-running the exact 5-study integration across 20 stratified 80/20 splits (`seeds = 0..19`, stratified by `(study, label)`) across `9,445` common HGNC symbols yields:

| Cohort Setting | Protocol & SMOTE Placement | `MLP_DNN` Mean AUC ± SD | `RF` Mean AUC ± SD | `RBF_SVM` Mean AUC ± SD | `MLP_DNN` Leakage Delta vs. Clean |
|---|---|---|---|---|---|
| **Primary (`N=362`)** | `A1_PreSplit_DEG_Top34_SMOTE_PreSplit` (all leaky) | **0.9059 ± 0.0271** | 0.8726 ± 0.0314 | 0.9200 ± 0.0264 | **+0.2046** |
| **Primary (`N=362`)** | `A1_PreSplit_DEG_Top34_SMOTE_InTrain` (DEG+z leaky) | **0.7883 ± 0.0284** | 0.8104 ± 0.0363 | 0.8324 ± 0.0374 | **+0.0871** |
| **Primary (`N=362`)** | `A2_PreSplit_Table5_SMOTE_PreSplit` (33/34 Table 5, SMOTE pre-split) | **0.8917 ± 0.0398** | 0.8552 ± 0.0412 | 0.9126 ± 0.0297 | **+0.1905** |
| **Primary (`N=362`)** | `A2_PreSplit_Table5_SMOTE_InTrain` (33/34 Table 5, SMOTE in-train) | **0.7539 ± 0.0490** | 0.7699 ± 0.0506 | 0.7770 ± 0.0432 | **+0.0526** |
| **Primary (`N=362`)** | `B_InTrain_DEG_Top34` (**strictly clean**) | **0.7013 ± 0.0585** | **0.7475 ± 0.0349** | **0.7494 ± 0.0451** | **0.0000** |
| **Primary (`N=362`)** | `B_InTrain_DEG_Top80` (clean sensitivity) | 0.7528 ± 0.0525 | 0.7614 ± 0.0329 | 0.7646 ± 0.0465 | +0.0515 |
| **Primary (`N=362`)** | `B_InTrain_DEG_Top200` (clean sensitivity) | 0.7858 ± 0.0500 | 0.7806 ± 0.0456 | 0.7765 ± 0.0468 | +0.0845 |
| **Sensitivity 1 (`N=362`)** | `A1_PreSplit_DEG_Top34_SMOTE_PreSplit` vs. `B_InTrain_DEG_Top34` | 0.9061 vs. 0.7391 | 0.8698 vs. 0.7604 | 0.9136 vs. 0.7620 | **+0.1670** |
| **Sensitivity 2 (`N=370`)** | `A1_PreSplit_DEG_Top34_SMOTE_PreSplit` vs. `B_InTrain_DEG_Top34` | 0.8862 vs. 0.7030 | 0.8457 vs. 0.7240 | 0.9128 vs. 0.7421 | **+0.1832** |

**Key Takeaway:**
1. Under **Protocol A (`A1_PreSplit_DEG_Top34_SMOTE_PreSplit`)**, pre-split standardization + pre-split DEG selection + pre-split SMOTE reproduces the high-AUC regime reported by Albaradei et al. (`0.9059` for `MLP_DNN`, `0.9200` for `RBF_SVM`, vs. reported `0.9211`).
2. Removing **SMOTE-before-split leakage alone** (`A1_SMOTE_PreSplit` → `A1_SMOTE_InTrain`) drops `MLP_DNN` AUC by **−0.1176** (from `0.9059` to `0.7883`).
3. Removing **pre-split DEG selection and standardization leakage** (`A1_SMOTE_InTrain` → `B_InTrain_DEG_Top34`) drops `MLP_DNN` AUC by an additional **−0.0871** (to **`0.7013 ± 0.0585`**), establishing a total leakage inflation of **+0.2046 AUC** (`~20.5` percentage points) on the Primary `N=362` cohort (`+0.1670` on Sensitivity 1; `+0.1832` on Sensitivity 2). Under leakage-free evaluation, `MLP_DNN` (`0.7013`) does not outperform simpler classifiers (`RF` `0.7475`, `RBF_SVM` `0.7494`), consistent with our paper's finding that deep/complex models on ~300–400 microarray samples do not genuinely surpass parsimonious models once leakage is removed.

---

## 2. Cohort & Metadata Discrepancies Documented in GEO vs. Albaradei et al. (2021)

Full sample counts and platform mappings are tabulated in `item2_albaradei_cohort_audit.csv`. Seven concrete discrepancies were identified directly from the NCBI GEO series matrices and `Albaradei2021_PMC8631472.xml`:

1. **Total Sample Count Mismatch (`362` in Table 1 vs. `370` in Methods Section 2.4):**
   - **Table 1** lists `5 + 6 + 286 + 51 + 14 = 362` post-QC samples (`112` Metastasis vs. `250` Non-Metastasis using GEO labels).
   - **Methods Section 2.4** states: *"we split the data into 80% training (296 samples) and 20% validation (74 samples)"*, which sums to **`370`** — matching the unfiltered total across all five GEO series matrices (`5 + 10 + 286 + 55 + 14 = 370`, i.e., retaining the 4 excluded samples in `GSE137842` and 4 normal bone marrow samples in `GSE32269`). Both `N=362` (Primary & Sensitivity 1) and `N=370` (Sensitivity 2) were audited.

2. **`GSE32269` (`GPL96`, Prostate Cancer) 22 / 29 Class-Count Swap & Excluded Normal Samples:**
   - The NCBI GEO series matrix (`GSE32269_series_matrix.txt.gz`) contains **55** samples: **29** `bone metastases (CRPC)` (`GSM799490`–`GSM799518`), **22** `localized prostate cancer` (`GSM799468`–`GSM799489`), and **4** `normal bone marrow` (`GSM799519`–`GSM799522`).
   - Albaradei Table 1 reports `51` samples (excluding the 4 normal samples) but **swaps** the Metastasis and Non-metastasis counts (`22` Metastasis / `29` Non-metastasis instead of GEO's `29` Metastasis / `22` Non-metastasis). Our Primary and Sensitivity 1 analyses use the verified GEO sample labels (`29` Met / `22` Non-Met); Sensitivity 2 includes all `55` samples (`29` Met / `26` Non-Met).

3. **`GSE137842` (`GPL570`, Breast Cancer) Subset Ambiguity:**
   - The NCBI GEO series matrix (`GSE137842_series_matrix.txt.gz`) contains **10** samples: `3` `Bone with metastases` (`GSM4089641`–`643`), `3` `Bone metastatic primary tumour` (`GSM4089644`–`646`), `3` `Non-metastatic primary tumour` (`GSM4089647`–`649`), and `1` `Naïve (patient matched) bone` (`GSM4089650`).
   - Albaradei Table 1 includes `6` samples (`3` Metastasis vs. `3` Non-metastasis) without specifying which metastatic triplet was selected. Therefore, **Primary (`N=362`)** compares `Bone metastatic primary tumour` (`3`) vs. `Non-metastatic primary tumour` (`3`), **Sensitivity 1 (`N=362`)** compares `Bone with metastases` (`3`) vs. `Non-metastatic primary tumour` (`3`), and **Sensitivity 2 (`N=370`)** includes all `10` GEO samples (`6` vs. `4`).

4. **`GSE43332` (`GPL6244`, Prostate Cancer Cell Lines) Pre-QC `145` Typo:**
   - Albaradei Table 3 reports **`145`** Samples preQC and **`14`** Samples postQC for `GSE43332`. The NCBI GEO series matrix (`GSE43332_series_matrix.txt.gz`) contains only **`14`** samples total (`8` bone-metastatic `PC3-ML`/`PC3-N(PDGFRα)` replicates and `6` non-bone-metastatic `PC3-N`/`DU-145` replicates). `145` is a typographical error in Table 3.

5. **`GSE103357` (`GPL6947`) Pre-Log Scale & Missing Table 5 Gene `PSMA7`:**
   - `GSE103357` (`3` `P7731` bone-metastatic breast cancer cell line replicates vs. `2` primary breast tumor samples) is already log-transformed in GEO (`min = -4.0158`, `max = 5.1851`).
   - Of the **34** hub genes listed in Albaradei Table 5 (`UBC, FN1, XPO1, PCNA, YWHAE, CSNK2B, ACTB, CUL2, HNRNPA1, COL1A1, TUBA1A, ILK, TMEM109, VAPA, PCBP1, BUB1, COL5A1, PSMA7, SSR4, SCRIB, HSPA5, TNNT1, TUBB, DOLPP1, PMM1, DCUN1D1, GAPVD1, SEC61B, AURKA, EZH2, RASA1, SATB2, JAK2, RPL26L1`), **33** map across all 5 platforms (`9,445` common HGNC symbols). **`PSMA7`** (Entrez Gene `5688`) has **zero probes** in `GPL6947.annot.gz` (Illumina HumanHT-12 V3.0), although it is present on `GPL96`, `GPL570`, and `GPL6244`. In ImaGEO, genes missing in `<=10%` of total samples (`GSE103357` is `5/362 = 1.38%`) are retained and imputed using group averages (`primary` vs. `metastasis`), which itself introduces label leakage if applied before train/test splitting.

6. **Label Mixing in `GSE2034` (`GPL96`) and Cell-Line Replication:**
   - Albaradei Table 1 labels all `217` non-bone `GSE2034` tumors as `"Non-metastasis"`, pooling `179` relapse-free patients with `38` patients who developed distant non-bone metastases (lung, liver, brain). Additionally, `GSE103357` (`P7731`) and `GSE43332` (`PC3`/`DU-145`) consist of technical/clonal cell-line replicates rather than independent patients.

---

## 3. Non-Reproducible Pipeline Components & Implementation Mapping

Several upstream files and software details from Albaradei et al. (2021) cannot be reproduced identically from public sources:

1. **Inaccessible Frontiers Supplementary Excel Files (`Table1.xlsx`, `Table2.xlsx`):**
   - Frontiers hosts `Table1.xlsx` (TCGA external test IDs) and `Table2.xlsx` (the 534 ImaGEO DEGs) behind a JavaScript interstitial (`Preparing to download...`), blocking automated HTTP retrieval. Consequently, the exact 534 ImaGEO DEGs could not be downloaded. However, all **80** top-ranked hub genes (Table 4) and the **34** final DNN hub genes (Table 5) are printed directly in `Albaradei2021_PMC8631472.xml` and are directly evaluated in Variant A2 (`33/34` common-gene intersection).
2. **ImaGEO (`MetaDE.ES`) & Cytoscape GUI Steps (`GeneMANIA` / `CytoHubba`):**
   - ImaGEO web-server `MetaDE.ES` ($\tau^2=0$, $Q_{pval}>0.05$, $\text{FDR}<0.05$, $|\log_2\text{FC}|>2$) and manual Cytoscape 3.6.0 `GeneMANIA` + `CytoHubba` betweenness-centrality (BC) filtering (including manual selection of 34 genes around the top 30) cannot be programmatically re-executed without the exact 2021 GUI/database snapshots. To isolate pre-split vs. in-training selection leakage cleanly on the exact same feature-ranking rule, Variant A1 and Protocol B both use per-study z-scoring followed by pooled two-sample $t$-test ranking of the top 34 genes (plus $k=80$ and $k=200$ in Protocol B), while Variant A2 directly evaluates Albaradei's fixed Table 5 hub gene set.
3. **Keras DNN vs. `scikit-learn` `MLPClassifier`, Undisclosed Seed & Undisclosed SMOTE Placement:**
   - TensorFlow/Keras is not installed in the Python 3.13 environment, and Albaradei et al. did not disclose their 80/20 random seed, Keras initialization seed, or whether SMOTE (`imbalanced-learn`) was applied before or after the 80/20 split. We implement `MLPClassifier(hidden_layer_sizes=(12, 8), activation='relu', alpha=1e-3, max_iter=500, early_stopping=False, random_state=seed)` (setting `early_stopping=False` with L2 regularization `alpha=1e-3` so internal validation never leaks across synthetic SMOTE neighbors), `RandomForestClassifier(n_estimators=100, max_depth=2)`, `SVC(kernel='rbf', gamma='auto', probability=True)`, and a pure-NumPy/SciPy implementation of Chawla et al. (2002) $k$-NN SMOTE (`k=5`), explicitly ablating `SMOTE_PreSplit` vs. `SMOTE_InTrain` across 20 seeds (`0..19`).
