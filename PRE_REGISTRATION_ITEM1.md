# Item 1 Pre-Registration Protocol: Published Bone-Metastasis Signatures

**Pre-Registration Timestamp (UTC):** `2026-12-17T13:36:43Z`  
**Manifest JSON:** `preregistered_signatures.json`  
**Status at Pre-Registration:** Committed locally **prior** to any probe mapping or external evaluation on `GSE12276` (`EMC192`) or deduplicated `GSE2603` (`MSK79`).

---

## 1. Fixed Scoring Protocol (`within_cohort_zscore_gene_mean_signed`)

All `READY_*` signatures are evaluated strictly without training, parameter tuning, threshold fitting, or sign flipping on external cohorts, matching the untrained `CD44_mean` comparator:

1. **Log2 Transformation:** `np.log2(expr.clip(lower=1e-3) + 1)` on raw MAS5 intensities.
2. **Within-Cohort Probe Standardization:** For each probe $p$ across all valid samples in the external cohort (`N=192` for `GSE12276`, `N=79` for deduplicated `GSE2603`), standardize via `zscore_cohort` (`ddof=0`, replacing `std < 1e-8` with `1.0`).
   - *ER+ Primary subgroup rule:* Whole-cohort z-score subsetted to ER+ (`GSE12276`: `74 vs 11`; `GSE2603`: `9 vs 31`) as primary (matching Table S10b `Full-cohort frozen`), plus within-ER+ z-score as sensitivity (matching `ER+-trained frozen`).
3. **Probe Mapping Rule:** Match exact `" /// "`-delimited Gene Symbol tokens on `GPL96` (`22,283` probes) and `GPL570` (`54,675` probes), checking the primary symbol first and then pre-registered HGNC aliases. Primary scoring uses all mapped probes on each cohort's native platform (`GPL570` for `GSE12276`, `GPL96` for `GSE2603`); whenever native-platform gene/probe coverage differs from the `22,277` shared probes, also report a `22,277`-shared-probe sensitivity slice.
4. **Gene-Level Aggregation & Signed Score:**
   $$z_{i,g} = \frac{1}{|P_g|} \sum_{p \in P_g} z_{i,p}, \qquad S_i = \frac{1}{|G_{\text{mapped}}|} \sum_{g \in G_{\text{mapped}}} s_g \, z_{i,g}$$
   where $s_g \in \{+1, -1\}$ is the pre-registered fixed risk direction (`+1` = higher expression increases bone-relapse risk; `-1` = lower expression increases bone-relapse risk).
5. **Probe-Average Sensitivity:**
   $$S^{\text{probe}}_{i} = \frac{1}{\sum_{g} |P_g|} \sum_{g \in G_{\text{mapped}}} \sum_{p \in P_g} s_g \, z_{i,p}$$
6. **Evaluation Slices & Statistical Comparators:**
   - `GSE12276 (EMC192)` Primary (`102` bone vs `19` local-only), Secondary (`102` bone vs `90` all non-bone), ER+ Primary (`74` vs `11`).
   - `GSE2603 (MSK79 deduplicated)` Primary (`14` bone vs `53` GEO relapse-free), Secondary (`14` bone vs `65` all non-bone), ER+ Primary (`9` vs `31`).
   - Report ROC-AUC, Sun & Xu (2014) DeLong 95% CI, 2,000-resample stratified bootstrap 95% CI, and paired two-sided DeLong $z$-test vs. `InFoldSingle` (`CD44 209835_x_at`) and `CD44_mean`.

---

## 2. Signature 1: `PMC4819548_15gene` (`READY_EVALUATE`)

- **Citation:** Savci-Heijink et al., *Breast Cancer Research and Treatment* 2016;156:249-259 (`PMC4819548`, `PMID:26965286`, DOI `10.1007/s10549-016-3741-z`).
- **Retrieval Verification:** NCBI E-utilities PMC XML (`HTTP 200`), Table 2.
- **Composition:** 15 genes (`3` up-regulated `+1`, `12` down-regulated `-1`).

| # | Symbol | Pre-Registered Aliases | RefSeq Accession | Paper $R$ | Paper $p$ | Fixed Direction ($s_g$) |
|---:|---|---|---|---:|---:|:---:|
| 1 | `APOBEC3B` | `-` | `NM_004900` | -0.407 | 3.55e-03 | `-1` |
| 2 | `NUP155` | `-` | `NM_153485` | -0.385 | 8.43e-03 | `-1` |
| 3 | `MFAP3L` | `-` | `NM_021647` | -0.382 | 6.77e-03 | `-1` |
| 4 | `NIP7` | `-` | `NM_016101` | -0.375 | 8.67e-03 | `-1` |
| 5 | `C6orf167` | `MMS22L` | `NM_198468` | -0.371 | 7.22e-03 | `-1` |
| 6 | `KCNS1` | `-` | `NM_002251` | -0.368 | 7.41e-03 | `-1` |
| 7 | `PGBD5` | `-` | `NM_001258311` | -0.364 | 7.88e-03 | `-1` |
| 8 | `STEAP3` | `-` | `NM_182915` | -0.364 | 8.77e-03 | `-1` |
| 9 | `C16orf61` | `CMC2` | `NM_020188` | -0.357 | 9.84e-03 | `-1` |
| 10 | `PALM2` | `PALM2-AKAP2, PALM2AKAP2` | `NM_053016` | -0.356 | 9.02e-03 | `-1` |
| 11 | `ATL2` | `-` | `NM_022374` | -0.354 | 9.68e-03 | `-1` |
| 12 | `SFT2D2` | `-` | `NM_199344` | -0.353 | 9.66e-03 | `-1` |
| 13 | `NAT1` | `-` | `NM_001160170` | +0.352 | 9.24e-03 | `+1` |
| 14 | `PH-4` | `P4HTM` | `NM_177938` | +0.357 | 9.20e-03 | `+1` |
| 15 | `BBS1` | `-` | `NM_024649` | +0.372 | 8.29e-03 | `+1` |

---

## 3. Signature 2: `Smid2006_69gene` (`BLOCKED_MISSING_DIRECTION`)

- **Citation:** Smid et al., *J Clin Oncol* 2006;24(15):2261-2267 (`PMID:16636340`, DOI `10.1200/JCO.2005.03.8802`).
- **Retrieval Verification:** ASCO JCO returns `HTTP 403` (paywall). Enrichr `GeneSigDB` (`HTTP 200`, set `16636340-Table2`) provides **82 undirected HGNC symbols** mapped from Table 2, without per-gene bone-vs-other relapse directions, 31-gene classifier weights, or the 107-patient GSM/PID list.
- **Action:** Mapped on `GPL96`/`GPL570` for coverage audit only; **blocked from directional AUC scoring** unless `external_validation/smid2006_supplement.csv` (`symbol,direction`) is supplied.
- **Undirected Symbols Retrieved (`n = 82`):**
  `RARRES1`, `CD24L4`, `FGFBP1`, `DUSP4`, `HMGCS2`, `TFPI2`, `KLHL24`, `C14ORF80`, `RP1-40E16.8`, `MALL`, `TOX3`, `TMSB15A`, `KRT16`, `CEACAM6`, `ELMO2`, `TFF3`, `ITGA6`, `TFF1`, `RP5-955M13.3`, `SLC44A4`, `MAST4`, `USP34`, `SRRT`, `SLC1A1`, `KLK5`, `HTR2B`, `FOXO3`, `KLK8`, `LRRC31`, `KLK7`, `CLGN`, `KRT6A`, `ALAD`, `UCHL1`, `SCUBE2`, `KIF5C`, `TIMP4`, `BCAS1`, `REPS2`, `WWTR1`, `SERPINB5`, `EN1`, `PDE4DIP`, `UBE4B`, `NAT1`, `C9ORF116`, `SOD2`, `COL2A1`, `MLPH`, `SCGB2A2`, `NDUFA4L2`, `TOM1L1`, `JMJD7-PLA2G4B`, `SNAI1`, `RP3-477M7.2`, `FGFR3`, `CCNO`, `IGHM`, `AC110619.2`, `TRAF3IP2`, `TTYH1`, `ROPN1B`, `HTATSF1`, `SLC2A8`, `HPX`, `RND1`, `DNALI1`, `ARHGDIA`, `ALCAM`, `IMPA2`, `CYP2B6`, `IGHG1`, `BAG2`, `CLCA2`, `NRTN`, `ANXA9`, `AGR2`, `TSPAN1`, `EPHB3`, `IGHV3-7`, `MSMB`, `IGHV4-61`

---

## 4. Signature 3: `Smid2008_MSigDB_companion` (`READY_COMPANION_SENSITIVITY`)

- **Citation:** Smid et al., *Cancer Res* 2008;68(9):3108-3114 (`PMID:18451135`).
- **Retrieval Verification:** MSigDB `2024.1.Hs` C2 CGP (`HTTP 200`):
  - `SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP`: **99 genes** (`direction = +1`)
  - `SMID_BREAST_CANCER_RELAPSE_IN_BONE_DN`: **324 genes** (`direction = -1`)
- **Mandatory Scope Disclosure:** This is a **secondary Smid-group companion sensitivity**, NOT the Smid (2006) 69-gene JCO signature. Its $N=344$ discovery set combines `GSE2034` (`N=286`, `0` verified overlap with `EMC192`) and `GSE5327` (`N=58` ER-negative Erasmus MC tumors, whose overlap with `EMC192` is unaudited).
- **UP (`+1`, `n = 99`):** `ABAT`, `ACADSB`, `ADH1B`, `AGR2`, `ANXA9`, `ASCL1`, `ATRNL1`, `BCAS1`, `CA12`, `CAMP`, `CAPN9`, `CCNO`, `CEACAM5`, `CEACAM6`, `CELSR1`, `CHAD`, `CITED1`, `CLGN`, `CPB1`, `CRIP1`, `CYP2B6`, `CYP2B7P`, `DCLK1`, `DNALI1`, `DUSP4`, `EPHA3`, `ESR1`, `EVL`, `FAIM2`, `FBP1`, `FGFR3`, `GALNT6`, `GALNT7`, `GATA3`, `GFRA1`, `GP2`, `GPC1-AS1`, `GSTT2`, `HBA1`, `HMGCS2`, `HPX`, `IL24`, `INPP4B`, `INPP5J`, `JMJD7-PLA2G4B`, `KAZALD1`, `KIF5C`, `LIN7A`, `LRP1B`, `MAST4`, `MATN3`, `MB`, `MGAM`, `MLPH`, `MSMB`, `MUC1`, `NAT1`, `NELL2`, `NR2F1`, `PAH`, `PDE4DIP`, `PGAP3`, `PGGHG`, `PIDD1`, `PIERCE1`, `PLA1A`, `PLK2`, `PSD3`, `PTPRT`, `RAPGEF3`, `REPS2`, `RETREG1`, `RND1`, `SCCPDH`, `SCGB1D2`, `SCGB2A1`, `SCGB2A2`, `SCUBE2`, `SEMA3B`, `SEPTIN8`, `SERPINA5`, `SIL1`, `SLC19A2`, `SLC1A1`, `SLC39A6`, `SLC44A4`, `SLC4A8`, `SPDEF`, `SYT1`, `TBC1D19`, `TFF1`, `TFF3`, `TFPI2`, `TIMP4`, `TMEM101`, `TOM1L1`, `TOX3`, `TSPAN1`, `TTC12`
- **DN (`-1`, `n = 324`):** `ACAN`, `ACE2`, `ACTG2`, `ACTL8`, `ADD2`, `AKR1C1`, `AMD1`, `ANP32E`, `APBA2`, `AQP5`, `ARL4C`, `ART3`, `ATP6V1A`, `BAG2`, `BBOX1`, `BCL11A`, `BGN`, `BMP1`, `C6orf62`, `CA9`, `CALU`, `CAPN6`, `CASK`, `CCL20`, `CD22`, `CD24P2`, `CD24P4`, `CD44`, `CD52`, `CDC5L`, `CDH19`, `CDKAL1`, `CDKN2A`, `CDV3`, `CEACAM1`, `CEP170`, `CHI3L2`, `CHRM3`, `CHST3`, `CLDN1`, `CLDN10`, `CLIC4`, `CLIP4`, `COCH`, `COL11A2`, `COL2A1`, `COL4A2`, `COL9A3`, `CP`, `CRLF1`, `CRYAB`, `CSN3`, `CTAG1B`, `CWF19L1`, `CXCL5`, `CXCL8`, `CXCR4`, `CYBA`, `CYP26B1`, `CYP39A1`, `DKK1`, `DLAT`, `DNAJB4`, `DSC2`, `DSC3`, `DSG1`, `EDN1`, `EGFR`, `EIF5A`, `ELF5`, `ELN`, `EN1`, `ENO1`, `EPHB3`, `EPHX3`, `EPRS1`, `EXOC5`, `FABP7`, `FBXO17`, `FERMT1`, `FGFBP1`, `FLNA`, `FNDC4`, `FOLH1`, `FOXC1`, `FOXO3`, `FSCN1`, `FYN`, `FZD7`, `FZD9`, `GABRP`, `GAD2`, `GAGE1`, `GAL`, `GALNT14`, `GART`, `GBP1`, `GDI2`, `GJB3`, `GLDC`, `GPM6B`, `GPR161`, `GPR19`, `GPSM2`, `GSTM4`, `HAPLN1`, `HLA-DOB`, `HLA-DQB2`, `HLA-G`, `HOXA9`, `HPCAL1`, `HSPD1`, `ID4`, `IFI16`, `IGF2BP2`, `IGF2BP3`, `IGHG1`, `IGHV1-69`, `IGHV3-23`, `IGHV3-33`, `IGHV3-7`, `IGHV4-34`, `IGHV4-61`, `IGKV1D-13`, `IGKV1D-17`, `IGKV1D-37`, `IGKV1D-39`, `IGKV1OR1-1`, `IGKV1OR2-108`, `IGKV2D-28`, `IGKV3-20`, `IGKV4-1`, `IGLC2`, `IGLV2-14`, `IGLV3-10`, `IGLV3-19`, `IGLV3-25`, `IL12RB2`, `IL1R2`, `IL32`, `IMPA2`, `ITGA6`, `ITM2C`, `KCNG1`, `KCNK5`, `KCNN4`, `KHDRBS3`, `KLF5`, `KLF6`, `KLHL24`, `KLHL7`, `KLK10`, `KLK5`, `KLK6`, `KLK7`, `KRT14`, `KRT16`, `KRT17`, `KRT23`, `KRT5`, `KRT6A`, `KRT6B`, `KRT81`, `KRT83`, `KYNU`, `L1CAM`, `LAMP3`, `LDHB`, `LEFTY2`, `LGALS2`, `LGR5`, `LMO4`, `LRP12`, `LTBP1`, `MAGEA12`, `MAGEA2`, `MAGEA3`, `MAGEA4`, `MAGEA5P`, `MALL`, `MAP4K1`, `MAPK8`, `MARCO`, `MCL1`, `MCM5`, `MDC1`, `MFGE8`, `MIA`, `MICALL1`, `MMP14`, `MMP7`, `MRAS`, `MSH6`, `MSLN`, `MTAP`, `MUC16`, `NDUFA4L2`, `NFIB`, `NFIX`, `NFYC`, `NKX2-5`, `NLRP1`, `NMU`, `NPRL3`, `NPTX2`, `NSD2`, `NUP62`, `OBP2A`, `OBP2B`, `OCA2`, `ODAM`, `PADI2`, `PALS2`, `PAX6`, `PDAP1`, `PDE9A`, `PDK1`, `PDPN`, `PDZK1IP1`, `PEG10`, `PEG3`, `PERP`, `PGBD5`, `PGRMC1`, `PHGDH`, `PI3`, `PICALM`, `PKP1`, `PLA2G4A`, `PLEKHB1`, `PLOD2`, `POU2AF1`, `PRAME`, `PRDM13`, `PRELP`, `PRKD3`, `PRKDC`, `PRKX`, `PSAT1`, `PSPH`, `PTGFR`, `PTGS2`, `PTP4A3`, `PTPRF`, `PTPRZ1`, `PTX3`, `PYGB`, `QKI`, `QPCT`, `RAB23`, `RAC2`, `RARRES1`, `RBP1`, `RHEB`, `RIOK3`, `ROPN1`, `RRAGD`, `RUNX3`, `RYR1`, `S100A1`, `S100A2`, `S100A8`, `S100A9`, `S100B`, `SCRG1`, `SERPINB2`, `SFRP1`, `SIGMAR1`, `SIX3`, `SLC16A1`, `SLC16A3`, `SLC25A37`, `SLC2A3`, `SLC43A3`, `SLC6A14`, `SLC7A5`, `SLPI`, `SMPDL3B`, `SOD2`, `SOSTDC1`, `SOX10`, `SOX11`, `SOX9`, `SPIB`, `SRD5A1`, `SSRP1`, `ST8SIA1`, `STIP1`, `STXBP6`, `SYCP1`, `SYNM`, `TAGLN2`, `TBX19`, `TDO2`, `TFAP2C`, `TFCP2L1`, `TM4SF1`, `TMEM158`, `TMEM45A`, `TMSB15A`, `TNFRSF11B`, `TNFRSF21`, `TP53`, `TRIM2`, `TRIM29`, `TTLL4`, `TTYH1`, `TUBB2A`, `TUBB2B`, `UCHL1`, `USP34`, `VEGFA`, `VGLL1`, `WARS1`, `WIF1`, `WNT5B`, `WTAP`, `WWTR1`, `YBX1`, `YBX3`, `YWHAE`, `YWHAZ`, `ZFP36L2`, `ZIC1`

---

## 5. Signature 4: `Kang2003_Fig3C_11gene` (`READY_EVALUATE`)

- **Citation:** Kang et al., *Cancer Cell* 2003;3(6):537-549 (`PMID:12842083`, DOI `10.1016/s1535-6108(03)00132-6`, Figure 3C, p. 541).
- **Retrieval Verification:** Transcribed verbatim from the *Cancer Cell* 2003 article PDF (`external_validation/kang2003_supplement.csv`): all **11 core >4-fold overexpressed bone-metastasis genes** (16 Affymetrix HG-U133A probe sets, all `direction = +1`). The full 102-gene Supplemental Data table (43 up, 59 down) was not distributed inside the article PDF.
- **Genes (`+1`, `n = 11`):** `ADAMTS1`, `FGF5`, `CTGF` (alias `CCN2`), `PRG1` (alias `SRGN`), `NAP1L3`, `NCF2`, `DUSP1`, `FST`, `CXCR4`, `IL11`, `MMP1`
