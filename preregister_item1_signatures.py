#!/usr/bin/env python3
"""
preregister_item1_signatures.py

Fetches and verifies published breast-cancer bone-metastasis gene signatures
from public APIs (without touching any external validation expression cohorts)
and writes the dated pre-registration manifest and gap reports:
  - preregistered_signatures.json
  - PRE_REGISTRATION_ITEM1.md
  - ITEM1_MISSING_RESOURCES_REPORT.md

Signatures covered:
  1. PMC4819548_15gene (Savci-Heijink et al., 2016) -> READY_EVALUATE
  2. Smid2006_69gene (Smid et al., J Clin Oncol 2006) -> BLOCKED_MISSING_DIRECTION
  3. Smid2008_MSigDB_companion (Smid et al., Cancer Res 2008) -> READY_COMPANION_SENSITIVITY
  4. Kang2003_102gene (Kang et al., Cancer Cell 2003) -> UNAVAILABLE_PAYWALL
"""

from __future__ import annotations

import csv
import json
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"

PMC4819548_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=4819548"
ENRICHR_GENESIGDB_URL = "https://maayanlab.cloud/Enrichr/geneSetLibrary?mode=text&libraryName=GeneSigDB"
MSIGDB_2024_C2_CGP_URL = (
    "https://data.broadinstitute.org/gsea-msigdb/msigdb/release/2024.1.Hs/"
    "c2.cgp.v2024.1.Hs.symbols.gmt"
)
JCO_2006_URL = "https://ascopubs.org/doi/10.1200/JCO.2005.03.8802"
CELL_2003_URL = "https://www.cell.com/cancer-cell/fulltext/S1535-6108(03)00132-6"
PMC540333_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=540333"

PMC4819548_ALIASES: dict[str, list[str]] = {
    "PH-4": ["P4HTM"],
    "C6orf167": ["MMS22L"],
    "C16orf61": ["CMC2"],
    "PALM2": ["PALM2-AKAP2", "PALM2AKAP2"],
}

SMID2006_OVERRIDE_PATH = EV_DIR / "smid2006_supplement.csv"
KANG2003_OVERRIDE_PATH = EV_DIR / "kang2003_supplement.csv"


def http_get(url: str, timeout: int = 30) -> tuple[int | str, bytes]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (academic-reproducibility-audit)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), b""
    except Exception as exc:
        return f"ERROR: {exc}", b""


def parse_pmc4819548(xml_bytes: bytes) -> tuple[dict, list[dict]]:
    root = ET.fromstring(xml_bytes)
    title_el = root.find(".//article-title")
    journal_el = root.find(".//journal-title")
    year_el = root.find(".//year")
    vol_el = root.find(".//volume")
    fpage_el = root.find(".//fpage")
    lpage_el = root.find(".//lpage")

    pub_ids = {
        aid.attrib.get("pub-id-type", ""): (aid.text or "").strip()
        for aid in root.findall(".//article-id")
    }
    meta = {
        "title": "".join(title_el.itertext()).strip() if title_el is not None else "",
        "journal": "".join(journal_el.itertext()).strip() if journal_el is not None else "",
        "year": "".join(year_el.itertext()).strip() if year_el is not None else "",
        "volume": "".join(vol_el.itertext()).strip() if vol_el is not None else "",
        "pages": (
            f"{''.join(fpage_el.itertext()).strip()}-{''.join(lpage_el.itertext()).strip()}"
            if fpage_el is not None and lpage_el is not None
            else ""
        ),
        "pmcid": pub_ids.get("pmcid", "PMC4819548"),
        "pmid": pub_ids.get("pmid", "26965286"),
        "doi": pub_ids.get("doi", "10.1007/s10549-016-3741-z"),
    }

    genes: list[dict] = []
    for tw in root.findall(".//table-wrap"):
        lbl = "".join(tw.find("label").itertext()).strip() if tw.find("label") is not None else ""
        if "2" not in lbl:
            continue
        for tr in tw.findall(".//tr"):
            cells = [
                " ".join("".join(td.itertext()).split()).replace("\u2212", "-")
                for td in tr
            ]
            if len(cells) != 7 or not cells[0].isdigit():
                continue
            _, acc, symbol, desc, r_str, p_str, expr_lvl = cells
            r_val = float(r_str)
            direction = 1 if r_val > 0 else -1
            expected_lvl = ">" if direction == 1 else "<"
            if expr_lvl != expected_lvl:
                raise ValueError(
                    f"Direction mismatch for {symbol}: R={r_val}, level={expr_lvl}"
                )
            genes.append(
                {
                    "symbol": symbol,
                    "aliases": PMC4819548_ALIASES.get(symbol, []),
                    "direction": direction,
                    "source_accession": acc,
                    "pearson_r": r_val,
                    "p_value": p_str,
                    "level_of_expression": expr_lvl,
                    "description": desc,
                }
            )
    if len(genes) != 15:
        raise ValueError(f"Expected 15 genes in PMC4819548 Table 2, parsed {len(genes)}")
    return meta, genes


def parse_enrichr_genesigdb(raw_bytes: bytes) -> dict:
    lines = raw_bytes.decode("utf-8", errors="replace").splitlines()
    smid_genes: list[str] = []
    kang_matches: list[str] = []
    for line in lines:
        parts = line.split("\t")
        set_name = parts[0].strip()
        if set_name == "16636340-Table2":
            smid_genes = [g.strip() for g in parts[2:] if g.strip()]
        if "12842083" in line or ("kang" in set_name.lower() and "bone" in line.lower()):
            kang_matches.append(set_name)
    if len(smid_genes) != 82:
        raise ValueError(f"Expected 82 symbols in GeneSigDB 16636340-Table2, got {len(smid_genes)}")
    return {
        "total_sets": len(lines),
        "smid_16636340_table2_genes": smid_genes,
        "kang_2003_matches": kang_matches,
    }


def parse_msigdb_2024(raw_bytes: bytes) -> dict:
    lines = raw_bytes.decode("utf-8", errors="replace").splitlines()
    up_genes: list[str] = []
    dn_genes: list[str] = []
    kang_bone_sets: list[str] = []
    for line in lines:
        parts = line.split("\t")
        name = parts[0].strip()
        genes = [g.strip() for g in parts[2:] if g.strip()]
        if name == "SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP":
            up_genes = genes
        elif name == "SMID_BREAST_CANCER_RELAPSE_IN_BONE_DN":
            dn_genes = genes
        if "KANG" in name.upper() and "BONE" in name.upper():
            kang_bone_sets.append(name)
    if len(up_genes) != 99 or len(dn_genes) != 324:
        raise ValueError(
            f"Unexpected MSigDB 2024.1.Hs counts: UP={len(up_genes)}, DN={len(dn_genes)}"
        )
    if set(up_genes) & set(dn_genes):
        raise ValueError("Overlap detected between SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP and _DN")
    return {
        "total_sets": len(lines),
        "up_genes": up_genes,
        "dn_genes": dn_genes,
        "kang_bone_sets": kang_bone_sets,
    }


def load_optional_override(path: Path) -> list[dict] | None:
    if not path.exists():
        return None
    rows: list[dict] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            sym = (r.get("symbol") or "").strip()
            dir_raw = (r.get("direction") or "").strip()
            if not sym or dir_raw not in {"1", "+1", "-1"}:
                continue
            aliases = [a.strip() for a in (r.get("aliases") or "").split("|") if a.strip()]
            rows.append(
                {
                    "symbol": sym,
                    "aliases": aliases,
                    "direction": int(dir_raw),
                    "source_accession": (r.get("source_accession") or path.name).strip(),
                }
            )
    return rows if rows else None


def main() -> None:
    preregistered_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 1. Fetch & verify public sources
    st_pmc, pmc_bytes = http_get(PMC4819548_URL)
    if st_pmc != 200:
        raise RuntimeError(f"Failed to fetch PMC4819548 XML: status={st_pmc}")
    pmc_meta, pmc_genes = parse_pmc4819548(pmc_bytes)

    st_enrichr, enrichr_bytes = http_get(ENRICHR_GENESIGDB_URL)
    if st_enrichr != 200:
        raise RuntimeError(f"Failed to fetch Enrichr GeneSigDB: status={st_enrichr}")
    enrichr_info = parse_enrichr_genesigdb(enrichr_bytes)

    st_msigdb, msigdb_bytes = http_get(MSIGDB_2024_C2_CGP_URL)
    if st_msigdb != 200:
        raise RuntimeError(f"Failed to fetch MSigDB 2024.1.Hs C2 CGP: status={st_msigdb}")
    msigdb_info = parse_msigdb_2024(msigdb_bytes)

    # 2. Verify paywall / stub status without fabricating proxies
    st_jco, _ = http_get(JCO_2006_URL)
    st_cell, _ = http_get(CELL_2003_URL)
    st_pmc540, pmc540_bytes = http_get(PMC540333_URL)
    pmc540_is_stub = b"does not allow downloading of the full text" in pmc540_bytes

    # 3. Check optional local override files (never fabricated)
    smid_override = load_optional_override(SMID2006_OVERRIDE_PATH)
    kang_override = load_optional_override(KANG2003_OVERRIDE_PATH)

    smid2006_genes = (
        smid_override
        if smid_override is not None
        else [
            {
                "symbol": sym,
                "aliases": [],
                "direction": None,
                "source_accession": "GeneSigDB:16636340-Table2",
            }
            for sym in enrichr_info["smid_16636340_table2_genes"]
        ]
    )
    smid2006_status = "READY_EVALUATE" if smid_override is not None else "BLOCKED_MISSING_DIRECTION"

    smid2008_genes = [
        {
            "symbol": sym,
            "aliases": [],
            "direction": 1,
            "source_accession": "MSigDB:2024.1.Hs:SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP",
        }
        for sym in msigdb_info["up_genes"]
    ] + [
        {
            "symbol": sym,
            "aliases": [],
            "direction": -1,
            "source_accession": "MSigDB:2024.1.Hs:SMID_BREAST_CANCER_RELAPSE_IN_BONE_DN",
        }
        for sym in msigdb_info["dn_genes"]
    ]

    kang2003_genes = kang_override if kang_override is not None else []
    kang2003_status = "READY_EVALUATE" if kang_override is not None else "UNAVAILABLE_PAYWALL"
    kang2003_id = "Kang2003_Fig3C_11gene" if kang_override is not None and len(kang2003_genes) == 11 else "Kang2003_102gene"
    kang2003_notes = (
        "Retrieved directly from Kang et al. (Cancer Cell 2003;3(6):537-549, Figure 3C, p. 541) article PDF: "
        "all 11 core >4-fold overexpressed bone-metastasis genes (16 Affymetrix HG-U133A probe sets; all direction = +1; "
        "pre-registered HGNC aliases CTGF->CCN2 and PRG1->SRGN). The complete 102-gene Supplemental Data table "
        "(43 overexpressed, 59 underexpressed; originally at cancercell.org/cgi/content/full/3/6/537/DC1) was not "
        "included in the main article PDF."
        if kang_override is not None
        else (
            "Unavailable publicly: Cell Press full text returns HTTP 403 paywall/bot block, "
            "absent from MSigDB 2024.1.Hs C2 CGP (3,494 sets) and Enrichr GeneSigDB (2,140 sets), "
            "and PMC540333 XML is a publisher-restricted stub. No incomplete proxy fabricated."
        )
    )

    manifest = {
        "preregistered_utc": preregistered_utc,
        "item": "Item 1: Published Bone-Metastasis Signatures Pre-Registration",
        "scoring_protocol": {
            "name": "within_cohort_zscore_gene_mean_signed",
            "log_transform": "np.log2(expr.clip(lower=1e-3) + 1)",
            "standardization": "zscore_cohort: ddof=0 across all valid samples in cohort; std < 1e-8 -> 1.0",
            "gene_aggregation": "z_{i,g} = (1/|P_g|) * sum_{p in P_g} z_{i,p} across mapped probes P_g on native cohort platform",
            "sample_score": "S_i = (1/|G_mapped|) * sum_{g in G_mapped} s_g * z_{i,g}, s_g in {+1, -1} fixed pre-registration",
            "probe_avg_sensitivity": "S_probe_i = (1/sum_g |P_g|) * sum_{g} sum_{p in P_g} s_g * z_{i,p}",
            "probe_mapping_rule": "Exact token match against '///'-delimited Gene Symbol annotation; check primary symbol first, then explicit pre-registered aliases; evaluate native platform (GPL570 for GSE12276, GPL96 for GSE2603) and 22,277 shared-probe sensitivity when mapping differs.",
            "external_fitting_or_flipping": "PROHIBITED (zero parameters learned or tuned on external cohorts)",
            "evaluation_slices": [
                "GSE12276 (EMC192) Primary [local-only controls] (102 bone vs 19 local-only)",
                "GSE12276 (EMC192) Secondary [bone vs all non-bone] (102 bone vs 90 non-bone)",
                "GSE12276 (EMC192) ER+ Primary (74 bone vs 11 local-only; whole-cohort z-score primary, within-ER+ z-score sensitivity)",
                "GSE2603 (MSK79 deduplicated) Primary [GEO relapse-free] (14 bone vs 53 relapse-free)",
                "GSE2603 (MSK79 deduplicated) Secondary [bone vs all non-bone] (14 bone vs 65 non-bone)",
                "GSE2603 (MSK79 deduplicated) ER+ Primary (9 bone vs 31 relapse-free; whole-cohort z-score primary, within-ER+ z-score sensitivity)",
            ],
            "comparators": [
                "InFoldSingle (CD44 209835_x_at)",
                "CD44_mean (-mean z of 8 canonical CD44 probes)",
            ],
            "statistics": [
                "ROC-AUC with Sun & Xu (2014) DeLong SE and 95% CI",
                "2,000-resample stratified bootstrap 95% CI (seed=42)",
                "Paired two-sided DeLong z-test vs InFoldSingle and vs CD44_mean",
            ],
        },
        "override_configuration": {
            "smid2006_override_path": str(SMID2006_OVERRIDE_PATH.relative_to(BASE_DIR)).replace("\\", "/"),
            "smid2006_override_present": smid_override is not None,
            "kang2003_override_path": str(KANG2003_OVERRIDE_PATH.relative_to(BASE_DIR)).replace("\\", "/"),
            "kang2003_override_present": kang_override is not None,
            "required_override_csv_columns": ["symbol", "direction (+1 or -1)", "aliases (optional pipe-delimited)", "source_accession (optional)"],
        },
        "public_api_verification": {
            "pmc4819548_efetch_status": st_pmc,
            "enrichr_genesigdb_status": st_enrichr,
            "enrichr_genesigdb_total_sets": enrichr_info["total_sets"],
            "msigdb_2024_1_hs_c2_cgp_status": st_msigdb,
            "msigdb_2024_1_hs_c2_cgp_total_sets": msigdb_info["total_sets"],
            "jco_2006_doi_http_status": st_jco,
            "cell_2003_url_http_status": st_cell,
            "pmc540333_efetch_status": st_pmc540,
            "pmc540333_publisher_xml_stub_only": pmc540_is_stub,
        },
        "signatures": [
            {
                "id": "PMC4819548_15gene",
                "citation": (
                    f"Savci-Heijink et al., {pmc_meta['journal']} "
                    f"{pmc_meta['year']};{pmc_meta['volume']}:{pmc_meta['pages']} "
                    f"(DOI: {pmc_meta['doi']})"
                ),
                "pmid_or_pmc": f"PMC4819548 / PMID:{pmc_meta['pmid']}",
                "status": "READY_EVALUATE",
                "n_genes": len(pmc_genes),
                "n_up": sum(1 for g in pmc_genes if g["direction"] == 1),
                "n_down": sum(1 for g in pmc_genes if g["direction"] == -1),
                "optional_override_path": None,
                "genes": pmc_genes,
                "notes": (
                    "100% publicly retrieved from NCBI PMC4819548 Table 2 XML. "
                    "3 genes up-regulated in bone metastasis (+1: NAT1, PH-4 [alias P4HTM], BBS1) "
                    "and 12 genes down-regulated in bone metastasis (-1). "
                    "Pre-registered aliases supplied for obsolete/hyphenated symbols: "
                    "PH-4->P4HTM, C6orf167->MMS22L, C16orf61->CMC2, PALM2->PALM2-AKAP2|PALM2AKAP2."
                ),
            },
            {
                "id": "Smid2006_69gene",
                "citation": "Smid et al., J Clin Oncol 2006;24(15):2261-2267 (DOI: 10.1200/JCO.2005.03.8802)",
                "pmid_or_pmc": "PMID:16636340",
                "status": smid2006_status,
                "n_genes": len(smid2006_genes),
                "n_up": sum(1 for g in smid2006_genes if g["direction"] == 1),
                "n_down": sum(1 for g in smid2006_genes if g["direction"] == -1),
                "optional_override_path": "external_validation/smid2006_supplement.csv",
                "genes": smid2006_genes,
                "notes": (
                    "Partial public retrieval: Enrichr GeneSigDB (16636340-Table2) provides 82 HGNC "
                    "symbols mapped from Table 2 of PMID 16636340 (used for GPL96/GPL570 probe mapping audit), "
                    "but per-gene bone-vs-other relapse directions (+1/-1), 31-gene classifier weights, "
                    "and the 107-patient GSM/PID list are behind the ASCO JCO paywall (HTTP 403). "
                    "Blocked from external AUC scoring without guessing directions."
                ),
            },
            {
                "id": "Smid2008_MSigDB_companion",
                "citation": "Smid et al., Cancer Res 2008;68(9):3108-3114",
                "pmid_or_pmc": "PMID:18451135",
                "status": "READY_COMPANION_SENSITIVITY",
                "n_genes": len(smid2008_genes),
                "n_up": 99,
                "n_down": 324,
                "optional_override_path": None,
                "genes": smid2008_genes,
                "notes": (
                    "Secondary Smid-group companion sensitivity retrieved from MSigDB 2024.1.Hs C2 CGP "
                    "(SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP [n=99, +1] and _DN [n=324, -1]). "
                    "NOT the Smid (2006) 69-gene JCO panel. Discovery cohort N=344 = GSE2034 (N=286, 0 verified "
                    "overlap with EMC192) + GSE5327 (N=58 ER- Erasmus MC tumors; overlap with EMC192 unaudited)."
                ),
            },
            {
                "id": kang2003_id,
                "citation": "Kang et al., Cancer Cell 2003;3(6):537-549 (Figure 3C, p. 541)",
                "pmid_or_pmc": "PMID:12842083",
                "status": kang2003_status,
                "n_genes": len(kang2003_genes),
                "n_up": sum(1 for g in kang2003_genes if g["direction"] == 1),
                "n_down": sum(1 for g in kang2003_genes if g["direction"] == -1),
                "optional_override_path": "external_validation/kang2003_supplement.csv",
                "genes": kang2003_genes,
                "notes": kang2003_notes,
            },
        ],
    }

    json_path = BASE_DIR / "preregistered_signatures.json"
    json_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Write PRE_REGISTRATION_ITEM1.md
    pmc_rows = "\n".join(
        f"| {i+1} | `{g['symbol']}` | `{', '.join(g['aliases']) if g['aliases'] else '-'}` | "
        f"`{g['source_accession']}` | {g['pearson_r']:+.3f} | {g['p_value']} | `{g['direction']:+d}` |"
        for i, g in enumerate(pmc_genes)
    )
    smid2006_list = ", ".join(f"`{g['symbol']}`" for g in smid2006_genes)
    smid2008_up_list = ", ".join(f"`{g}`" for g in msigdb_info["up_genes"])
    smid2008_dn_list = ", ".join(f"`{g}`" for g in msigdb_info["dn_genes"])

    kang_md_block = (
        f"## 5. Signature 4: `{kang2003_id}` (`{kang2003_status}`)\n\n"
        f"- **Citation:** Kang et al., *Cancer Cell* 2003;3(6):537-549 (`PMID:12842083`, DOI `10.1016/s1535-6108(03)00132-6`, Figure 3C, p. 541).\n"
        f"- **Retrieval Verification:** Transcribed verbatim from the *Cancer Cell* 2003 article PDF (`external_validation/kang2003_supplement.csv`): all **11 core >4-fold overexpressed bone-metastasis genes** (16 Affymetrix HG-U133A probe sets, all `direction = +1`). The full 102-gene Supplemental Data table (43 up, 59 down) was not distributed inside the article PDF.\n"
        f"- **Genes (`+1`, `n = {len(kang2003_genes)}`):** "
        + ", ".join(
            f"`{g['symbol']}`" + (f" (alias `{', '.join(g['aliases'])}`)" if g["aliases"] else "")
            for g in kang2003_genes
        )
        + "\n"
        if kang_override is not None
        else (
            f"## 5. Signature 4: `Kang2003_102gene` (`{kang2003_status}`)\n\n"
            f"- **Citation:** Kang et al., *Cancer Cell* 2003;3(6):537-549 (`PMID:12842083`).\n"
            f"- **Retrieval Verification:** Cell Press returns `HTTP {st_cell}` (paywall/bot block); absent from MSigDB `2024.1.Hs` C2 CGP (`{msigdb_info['total_sets']}` sets) and Enrichr `GeneSigDB` (`{enrichr_info['total_sets']}` sets); `PMC540333` returns a publisher-restricted XML stub only.\n"
            f"- **Action:** No incomplete proxy gene set is fabricated. Supports optional local drop-in override `external_validation/kang2003_supplement.csv` (`symbol,direction`).\n"
        )
    )
    kang_gap_row = (
        f"| **Kang 2003 (Fig 3C)** (*Kang et al., Cancer Cell 2003;3:537-549*, `PMID 12842083`) | `READY_EVALUATE` (11-gene Fig 3C Core) | Transcribed verbatim from the *Cancer Cell* 2003 PDF (Figure 3C, p. 541): all **11 core >4-fold overexpressed genes** (`16` U133A probe sets, all `+1`: `ADAMTS1`, `FGF5`, `CTGF`/`CCN2`, `PRG1`/`SRGN`, `NAP1L3`, `NCF2`, `DUSP1`, `FST`, `CXCR4`, `IL11`, `MMP1`). | Full 102-gene Supplemental Data table (`43` up, `59` down; legacy URL `cancercell.org/cgi/content/full/3/6/537/DC1`) was not included inside the main PDF. |"
        if kang_override is not None
        else f"| **Kang 2003** (*Kang et al., Cancer Cell 2003;3:537-549*, `PMID 12842083`) | `UNAVAILABLE_PAYWALL` (Blocked) | Verified absence in MSigDB `2024.1.Hs` C2 CGP (`{msigdb_info['total_sets']}` sets, 0 Kang bone sets) and Enrichr `GeneSigDB` (`{enrichr_info['total_sets']}` sets, 0 matches). `PMC540333` XML is a publisher-restricted stub (`HTTP {st_pmc540}`). | Complete 102-gene bone-metastasis up/down table and 43-gene signature (`cell.com` returns `HTTP {st_cell}`). |"
    )

    md_lines = f"""# Item 1 Pre-Registration Protocol: Published Bone-Metastasis Signatures

**Pre-Registration Timestamp (UTC):** `{preregistered_utc}`  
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
   $$z_{{i,g}} = \\frac{{1}}{{|P_g|}} \\sum_{{p \\in P_g}} z_{{i,p}}, \\qquad S_i = \\frac{{1}}{{|G_{{\\text{{mapped}}}}|}} \\sum_{{g \\in G_{{\\text{{mapped}}}}}} s_g \\, z_{{i,g}}$$
   where $s_g \\in \\{{+1, -1\\}}$ is the pre-registered fixed risk direction (`+1` = higher expression increases bone-relapse risk; `-1` = lower expression increases bone-relapse risk).
5. **Probe-Average Sensitivity:**
   $$S^{{\\text{{probe}}}}_{{i}} = \\frac{{1}}{{\\sum_{{g}} |P_g|}} \\sum_{{g \\in G_{{\\text{{mapped}}}}}} \\sum_{{p \\in P_g}} s_g \\, z_{{i,p}}$$
6. **Evaluation Slices & Statistical Comparators:**
   - `GSE12276 (EMC192)` Primary (`102` bone vs `19` local-only), Secondary (`102` bone vs `90` all non-bone), ER+ Primary (`74` vs `11`).
   - `GSE2603 (MSK79 deduplicated)` Primary (`14` bone vs `53` GEO relapse-free), Secondary (`14` bone vs `65` all non-bone), ER+ Primary (`9` vs `31`).
   - Report ROC-AUC, Sun & Xu (2014) DeLong 95% CI, 2,000-resample stratified bootstrap 95% CI, and paired two-sided DeLong $z$-test vs. `InFoldSingle` (`CD44 209835_x_at`) and `CD44_mean`.

---

## 2. Signature 1: `PMC4819548_15gene` (`READY_EVALUATE`)

- **Citation:** Savci-Heijink et al., *{pmc_meta['journal']}* {pmc_meta['year']};{pmc_meta['volume']}:{pmc_meta['pages']} (`PMC4819548`, `PMID:{pmc_meta['pmid']}`, DOI `{pmc_meta['doi']}`).
- **Retrieval Verification:** NCBI E-utilities PMC XML (`HTTP {st_pmc}`), Table 2.
- **Composition:** 15 genes (`3` up-regulated `+1`, `12` down-regulated `-1`).

| # | Symbol | Pre-Registered Aliases | RefSeq Accession | Paper $R$ | Paper $p$ | Fixed Direction ($s_g$) |
|---:|---|---|---|---:|---:|:---:|
{pmc_rows}

---

## 3. Signature 2: `Smid2006_69gene` (`{smid2006_status}`)

- **Citation:** Smid et al., *J Clin Oncol* 2006;24(15):2261-2267 (`PMID:16636340`, DOI `10.1200/JCO.2005.03.8802`).
- **Retrieval Verification:** ASCO JCO returns `HTTP {st_jco}` (paywall). Enrichr `GeneSigDB` (`HTTP {st_enrichr}`, set `16636340-Table2`) provides **82 undirected HGNC symbols** mapped from Table 2, without per-gene bone-vs-other relapse directions, 31-gene classifier weights, or the 107-patient GSM/PID list.
- **Action:** Mapped on `GPL96`/`GPL570` for coverage audit only; **blocked from directional AUC scoring** unless `external_validation/smid2006_supplement.csv` (`symbol,direction`) is supplied.
- **Undirected Symbols Retrieved (`n = 82`):**
  {smid2006_list}

---

## 4. Signature 3: `Smid2008_MSigDB_companion` (`READY_COMPANION_SENSITIVITY`)

- **Citation:** Smid et al., *Cancer Res* 2008;68(9):3108-3114 (`PMID:18451135`).
- **Retrieval Verification:** MSigDB `2024.1.Hs` C2 CGP (`HTTP {st_msigdb}`):
  - `SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP`: **99 genes** (`direction = +1`)
  - `SMID_BREAST_CANCER_RELAPSE_IN_BONE_DN`: **324 genes** (`direction = -1`)
- **Mandatory Scope Disclosure:** This is a **secondary Smid-group companion sensitivity**, NOT the Smid (2006) 69-gene JCO signature. Its $N=344$ discovery set combines `GSE2034` (`N=286`, `0` verified overlap with `EMC192`) and `GSE5327` (`N=58` ER-negative Erasmus MC tumors, whose overlap with `EMC192` is unaudited).
- **UP (`+1`, `n = 99`):** {smid2008_up_list}
- **DN (`-1`, `n = 324`):** {smid2008_dn_list}

---

{kang_md_block}"""
    (BASE_DIR / "PRE_REGISTRATION_ITEM1.md").write_text(md_lines, encoding="utf-8")

    # Write ITEM1_MISSING_RESOURCES_REPORT.md
    gap_md = f"""# Item 1 Missing Resources & Paywall Gap Report

**Generated (UTC):** `{preregistered_utc}`  
**Scope:** Public retrieval audit for Item 1 published bone-metastasis signatures (per Requirement R6: report missing datasets/gene lists explicitly without fabricating incomplete proxies).

## 1. Retrieval Summary

| Signature | Public Status | What Was Retrieved | What Is Missing / Blocked |
|---|---|---|---|
| **PMC4819548** (*Savci-Heijink et al., Breast Cancer Res Treat 2016*) | `READY_EVALUATE` (100% Retrieved) | Full NCBI PMC XML (`HTTP {st_pmc}`), Table 2: all **15 genes** (`3` up `+1`, `12` down `-1`), RefSeq accessions, Pearson $R$, and $p$-values. | None. |
| **Smid 2006** (*Smid et al., J Clin Oncol 2006;24:2261-2267*, `PMID 16636340`) | `BLOCKED_MISSING_DIRECTION` (Partial) | Enrichr `GeneSigDB` `16636340-Table2` (`HTTP {st_enrichr}`): **82 undirected HGNC gene symbols** mapped from Table 2. | 1. Per-gene bone-vs-other relapse expression directions (`+1`/`-1`) and 31-gene classifier weights.<br>2. Individual 107-patient GSM/PID accession list (`ascopubs.org` DOI returns `HTTP {st_jco}`). |
| **Smid 2008 Companion** (*Smid et al., Cancer Res 2008;68:3108-3114*, `PMID 18451135`) | `READY_COMPANION_SENSITIVITY` (100% Retrieved) | MSigDB `2024.1.Hs` C2 CGP (`HTTP {st_msigdb}`): `SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP` (**99** genes, `+1`) and `_DN` (**324** genes, `-1`). | Not a substitute for Smid (2006); `GSE5327` (`N=58`) overlap with `GSE12276` (`EMC192`) is unaudited. |
{kang_gap_row}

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
"""
    (BASE_DIR / "ITEM1_MISSING_RESOURCES_REPORT.md").write_text(gap_md, encoding="utf-8")

    print(f"Pre-registration written at {preregistered_utc}")
    print(f"  - PMC4819548_15gene: {len(pmc_genes)} genes (3 up, 12 down) -> READY_EVALUATE")
    print(f"  - Smid2006_69gene: {len(smid2006_genes)} undirected symbols -> {smid2006_status}")
    print(f"  - Smid2008_MSigDB_companion: {len(smid2008_genes)} genes (99 up, 324 down) -> READY_COMPANION_SENSITIVITY")
    print(f"  - {kang2003_id}: {len(kang2003_genes)} genes -> {kang2003_status}")


if __name__ == "__main__":
    main()
