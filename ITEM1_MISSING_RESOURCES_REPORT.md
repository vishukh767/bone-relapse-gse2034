# Item 1 Missing Resources & Paywall Gap Report

**Generated (UTC):** `2026-12-17T13:36:43Z`  
**Scope:** Public retrieval audit for Item 1 published bone-metastasis signatures (per Requirement R6: report missing datasets/gene lists explicitly without fabricating incomplete proxies).

## 1. Retrieval Summary

| Signature | Public Status | What Was Retrieved | What Is Missing / Blocked |
|---|---|---|---|
| **PMC4819548** (*Savci-Heijink et al., Breast Cancer Res Treat 2016*) | `READY_EVALUATE` (100% Retrieved) | Full NCBI PMC XML (`HTTP 200`), Table 2: all **15 genes** (`3` up `+1`, `12` down `-1`), RefSeq accessions, Pearson $R$, and $p$-values. | None. |
| **Smid 2006** (*Smid et al., J Clin Oncol 2006;24:2261-2267*, `PMID 16636340`) | `BLOCKED_MISSING_DIRECTION` (Partial) | Enrichr `GeneSigDB` `16636340-Table2` (`HTTP 200`): **82 undirected HGNC gene symbols** mapped from Table 2. | 1. Per-gene bone-vs-other relapse expression directions (`+1`/`-1`) and 31-gene classifier weights.<br>2. Individual 107-patient GSM/PID accession list (`ascopubs.org` DOI returns `HTTP 403`). |
| **Smid 2008 Companion** (*Smid et al., Cancer Res 2008;68:3108-3114*, `PMID 18451135`) | `READY_COMPANION_SENSITIVITY` (100% Retrieved) | MSigDB `2024.1.Hs` C2 CGP (`HTTP 200`): `SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP` (**99** genes, `+1`) and `_DN` (**324** genes, `-1`). | Not a substitute for Smid (2006); `GSE5327` (`N=58`) overlap with `GSE12276` (`EMC192`) is unaudited. |
| **Kang 2003 (Fig 3C)** (*Kang et al., Cancer Cell 2003;3:537-549*, `PMID 12842083`) | `READY_EVALUATE` (11-gene Fig 3C Core) | Transcribed verbatim from the *Cancer Cell* 2003 PDF (Figure 3C, p. 541): all **11 core >4-fold overexpressed genes** (`16` U133A probe sets, all `+1`: `ADAMTS1`, `FGF5`, `CTGF`/`CCN2`, `PRG1`/`SRGN`, `NAP1L3`, `NCF2`, `DUSP1`, `FST`, `CXCR4`, `IL11`, `MMP1`). | Full 102-gene Supplemental Data table (`43` up, `59` down; legacy URL `cancercell.org/cgi/content/full/3/6/537/DC1`) was not included inside the main PDF. |

## 2. Optional User-Supplied Override Drop-In Support

If institutional/journal PDF or supplementary tables for **Smid et al. (2006)** or **Kang et al. (2003)** are provided later, place CSV file(s) at:
- `external_validation/smid2006_supplement.csv`
- `external_validation/kang2003_supplement.csv`

Required CSV columns:
```csv
symbol,direction,aliases,source_accession
GENE1,1,ALIAS1|ALIAS2,Smid2006_Table2
GENE2,-1,,Smid2006_Table2
```
where `direction` is `+1` (higher expression increases bone-relapse risk) or `-1` (lower expression increases risk). Re-running `preregister_item1_signatures.py` and `run_published_signatures.py` will automatically promote the corresponding signature status to `READY_EVALUATE` and include it in external evaluation.
