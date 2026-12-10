# External Validation Feasibility & Label Audit Report: GEO GSE12276 and GSE2603

**Audited Discovery Cohort**: GEO [GSE2034](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034) (Wang et al., *Lancet* 2005; GPL96, $N = 286$)  
**External Validation Cohorts**: GEO [GSE12276](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276) (Bos et al., *Nature* 2009; GPL570) and GEO [GSE2603](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2603) (Minn et al., *Nature* 2005; GPL96)  
**Curated Relapse Annotation Source**: Harrell et al., *Breast Cancer Res Treat* 2012;132(2):523–535 ([DOI: 10.1007/s10549-011-1619-7](https://doi.org/10.1007/s10549-011-1619-7); referenced as *Supplemental Table 2* in text and stored on worksheet `Supplemental Table 3` of the published Excel workbook)  
**Feasibility Verdict**: **FEASIBLE via Harrell et al. (2012) Organ-Specific Relapse Annotations (with Control-Group, Nodal & Overlap Auditing)**  

---

## 1. Executive Summary

- **NCBI GEO metadata alone lacks bone relapse labels for GSE12276:** In the raw GEO series matrix (`N = 204`), non-brain metastases are pooled into `"other"` (`n = 169`), alongside `"local"` (`n = 19`), `"brain + other"` (`n = 8`), and `"brain"` (`n = 8`). Nodal status is omitted in GEO metadata for GSE12276, whereas Harrell et al. code all 192 `EMC192` tumors as lymph-node-negative (`LN status = 0`).
- **Harrell et al. (2012) (`N = 855`) supplies organ-specific labels:** Mapping GEO `GSM` accessions yields curated binary bone relapse and overall relapse labels for **GSE12276** (`EMC192`, $N = 192$: `102` bone, `71` other-site distant, `19` distant relapse-free [`Any relapse = 0`]; ER status: `116` ER+, `73` ER−, `3` missing) and **GSE2603** (`MSK82`, $N = 82$ primary tumors: `14` bone, `54/82` [65.9%] node-positive, `46` ER+, `36` ER−). Note that for discovery `GSE2034` (`EMC286`), Harrell et al. list `191` relapse-free (`Any relapse = 0`) and `26` non-bone relapse patients, whereas GEO metadata list `179` relapse-free and `38` non-bone relapses (`12` non-bone GEO relapses are coded `Any = 0` in Harrell; both agree on all `69` bone relapses).
- **Erasmus MC Duplicate Audit (`check_emc_overlap.py`):** Three-way audit across normalized CEL IDs (`JA-XXX` prefix stripped), exact survival month, and rank-1 cross-platform expression correlation (`22,277` shared probes) identified **11 overlapping patients** between `GSE2034` and the `204` GEO `GSE12276` arrays (`r_z = 0.384–0.540`). Harrell et al. had already excluded all **11** overlapping samples plus `GSM308390` (`705.CEL`, 61 months) when forming `EMC192`, leaving **0 residual patient overlap** with `GSE2034`.
- **GSE12276 Control-Group Caveat:** All `19` patients with `Any relapse = 0` in Harrell's `EMC192` cohort carry a `local` recurrence label in the raw GEO metadata rather than being completely disease-free. Both the **Primary** contrast (`102` bone vs. `19` local-only distant-relapse-free, $N = 121$) and the **Secondary** contrast (`102` bone vs. `90` all non-bone, $N = 192$) were evaluated.
- **GSE2603 Label & Clinical-Duplicate Audit (`82 -> 79` Unique Primary Patients):** After excluding 22 MDA-MB-231 cell lines and 17 unannotated tumors (`--`), `Bone relapse` (`14` positive, `68` negative) and `ER status` (`46` ER+, `36` ER−) matched **82/82 (100%)** between GEO (`bm event`) and Harrell et al.; three non-bone/non-lung cases (`GSM50062`, `GSM50100`, `GSM50102`) differed on overall relapse status (`GEO met event = 1` vs. `Harrell Any relapse = 0`). Three pairs (`GSM50035`/`GSM50103`, `GSM50086`/`GSM50087`, `GSM50074`/`GSM50075`) shared identical clinical records (`raw_r = 0.883–0.886`, `z_r = 0.106–0.216`, discordant subtypes on two pairs); one array per pair (`GSM50103`, `GSM50087`, `GSM50075`) was excluded prior to z-scoring, yielding **$N = 79$ unique patients** (`51/79` [64.6%] node-positive): Primary GEO controls (`14 vs. 53`, $N = 67$), Harrell `Any = 0` controls (`14 vs. 56`, $N = 70$), and Secondary all non-bone (`14 vs. 65`, $N = 79$).
- **NKI295 Platform Decision:** `NKI295` ($N = 295$, `53` bone, `104` node-positive) uses a two-color Agilent array and was omitted to maintain exact single-platform Affymetrix probe-level correspondence (`22,277/22,283` shared probes between `GPL96` and `GPL570`, zero missing values).

---

## 2. Harrell et al. (2012) Cohort Breakdown (`stage_a_harrell_cohort_counts.csv`)

| GEO Accession | Cohort ID | Total $N$ | Bone Relapse | Other-Site Relapse | Distant Relapse-Free (`Any = 0`) | ER+ / ER− / NA | LN− / LN+ (Harrell) |
|---|---|---:|---:|---:|---:|---|---|
| `GSE2034` | `EMC286` | 286 | 69 | 26 | 191 | 209 / 77 / 0 | 286 / 0 |
| `GSE12276` | `EMC192` | 192 | 102 | 71 | 19 | 116 / 73 / 3 | 192 / 0 |
| `GSE2603` | `MSK82` | 82 | 14 | 10 | 58 | 46 / 36 / 0 | 28 / 54 (28 / 51 in `N = 79`) |
| `NKI295` | `NKI295` | 295 | 53 | 31 | 211 | 225 / 70 / 0 | 191 / 104 |
