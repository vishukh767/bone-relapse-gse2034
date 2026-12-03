# Feasibility Audit Report: GEO GSE12276 for External Validation of Bone Metastasis Classifiers

**Date of Audit**: October 2026  
**Audited Dataset**: GEO [GSE12276](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276)  
**Associated Publication**: Bos PD, Zhang XH, Nadal C, et al. *Genes that mediate breast cancer metastasis to the brain.* Nature. 2009;459(7249):1005–1009. (PMID: [19421193](https://pubmed.ncbi.nlm.nih.gov/19421193/))  
**Target Benchmark Platform**: GEO GSE2034 (Wang et al., Affymetrix HG-U133A / GPL96)  
**Feasibility Verdict**: **INCOMPATIBLE (Lacks Ground-Truth Bone Relapse Labels)**  

---

## 1. Executive Summary & Verdict

An audit of the NCBI GEO series matrix and sample-level clinical metadata for **GSE12276** confirms that this dataset cannot serve as an external validation cohort for bone relapse prediction models:

- **Clinical Phenotype Mismatch**: GSE12276 was curated specifically to investigate **brain metastasis** rather than skeletal recurrence.
- **Zero Isolated Bone Relapse Events**: The GEO sample characteristics do not record bone metastasis-free survival, bone recurrence event indicators, or bone relapse dates. All non-brain distant metastases (bone, lung, liver, pleura) are pooled into a single undifferentiated category (`"other"`, $n = 169$).
- **Validation Impossibility**: Because ground-truth binary bone relapse labels are absent ($0 / 204$ verified bone events), out-of-sample ROC-AUC, sensitivity, and specificity cannot be computed on GSE12276.

---

## 2. Cohort Demographics & Platform Specifications

| Parameter | Specification | Details |
| :--- | :--- | :--- |
| **Series Accession** | `GSE12276` | Public since June 13, 2009 (updated July 25, 2022) |
| **Total Sample Count** | $N = 204$ | GSM308256 through GSM308460 |
| **Microarray Platform** | `GPL570` | Affymetrix Human Genome U133 Plus 2.0 Array ($54,675$ probe sets) |
| **Tissue Specimen** | Primary Tumor | $204 / 204$ (100%) annotated as *"Snap frozen primary breast tumor"* |
| **Originating Institution** | Erasmus Medical Centre (Rotterdam, Netherlands) | Contact: Marcel Smid / John Foekens |

---

## 3. Detailed Audit of Clinical Characteristics

NCBI GEO metadata provides two sample characteristics rows for each of the 204 primary tumor specimens:

### 3.1 Relapse Site Annotation (`!Sample_characteristics_ch1` Row 1)
- **`other`**: $169$ patients (82.8%) — pools all non-brain distant recurrences (bone, lung, liver, pleura) without anatomical differentiation.
- **`local`**: $19$ patients (9.3%) — local recurrence (`"site of relapse (brain or other): local"`, $n=10$; `"Site of relapse: local"`, $n=9$).
- **`brain + other`**: $8$ patients (3.9%) — intracranial relapse with concomitant extracranial metastases.
- **`brain`**: $8$ patients (3.9%) — isolated intracranial recurrence.

### 3.2 Time-to-Event & Systemic Therapy Data (`!Sample_characteristics_ch1` Row 2)
- Reports overall `"survival time (months)"` ranging from $3$ to $139$ months without site-specific recurrence intervals or censoring indicators.
- Adjuvant chemotherapy, endocrine/tamoxifen therapy, HER2 status, and lymph node status are not reported ($0/204$).

---

## 4. Probe Identity & Feature Compatibility (GPL96 vs. GPL570)

| Platform Feature | GPL96 (GSE2034) | GPL570 (GSE12276) | Overlap / Concordance |
| :--- | :---: | :---: | :---: |
| **Total Probes** | $22,283$ | $54,675$ | $22,277$ (99.97% of GPL96) |
| **Missing Probes** | — | — | $6$ Affymetrix internal rRNA control probes (0.03%) |
| **CD44 Canonical Probes** | $8 / 8$ present | $8 / 8$ present | 100% mapped (`204489_s_at`, `204490_s_at`, `209835_x_at`, `210916_s_at`, `212014_x_at`, `212063_at`, `216056_at`, `217523_at`) |

---

## 5. Recommended Alternative Cohorts for External Validation

To perform external validation of breast cancer bone metastasis classifiers, primary tumor cohorts with explicit site-specific skeletal recurrence follow-up are required:
1. **GSE2603 (Minn et al., *Nature* 2005)**: Primary breast tumors from MSKCC profiled on Affymetrix HG-U133A (`GPL96`), whose GEO series matrix (`!Sample_characteristics_ch1`) explicitly records bone metastasis events (`bm event`: 14 positive, 68 negative across 82 annotated primary tumors) and bone metastasis-free survival (`bmfs (yr)`).
2. **Larger independent primary tumor cohorts with site-specific relapse annotation**: Because `GSE2603` contains only 14 bone metastasis events, adequately powered external validation requires larger multi-center primary tumor cohorts with explicit anatomical site-of-relapse follow-up.
