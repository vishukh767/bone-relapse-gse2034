#!/usr/bin/env python3
"""
verify_cmpb_package.py

Automated end-to-end verification suite for the 14-file Computer Methods and
Programs in Biomedicine (CMPB, Elsevier) submission bundle in `cmpb_submission/`
and `CMPB_submission_files_updated.zip`.
"""

import hashlib
import re
import sys
import zipfile
from pathlib import Path

import docx
import numpy as np
import pandas as pd
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
CMPB_DIR = BASE_DIR / "cmpb_submission"
ZIP_PATH = BASE_DIR / "CMPB_submission_files_updated.zip"

EXPECTED_FILES = [
    "Cover_Letter.docx",
    "Declarations_and_author_statements.docx",
    "Ethics_Statement.docx",
    "Highlights.docx",
    "Manuscript.docx",
    "Supplementary_Tables.docx",
    "Tables.docx",
    "Figure1.tif",
    "Figure2.tif",
    "Figure3.tif",
    "Figure4.tif",
    "Figure5.tif",
    "Figure6.tif",
    "Graphical_Abstract.tif",
]

CMPB_TITLE = (
    "Auditing machine learning prediction of breast cancer bone relapse: "
    "information leakage, single-gene baselines and frozen external validation"
)


class Verifier:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, cond: bool, msg: str):
        if cond:
            self.passed += 1
            print(f"[PASS] {msg}")
        else:
            self.failed += 1
            print(f"[FAIL] {msg}")


def para_text(p) -> str:
    return "".join(p._element.xpath(".//w:t/text()")).strip()


def check_apa_booktabs(v: Verifier, doc, label: str):
    for ti, tbl in enumerate(doc.tables, start=1):
        xml = tbl._tbl.xml
        v_borders = [
            val for val in re.findall(r'w:(?:left|right|insideV)[^>]*w:val="([^"]+)"', xml) if val != "none"
        ]
        has_shd = "w:shd" in xml
        v.check((not has_shd) and (len(v_borders) == 0), f"{label} Table {ti} formal 3-line booktabs (no shading/vertical rules)")


def main():
    v = Verifier()

    # 1. File & ZIP completeness
    for fname in EXPECTED_FILES:
        fp = CMPB_DIR / fname
        v.check(fp.exists() and fp.stat().st_size > 0, f"cmpb_submission/{fname} exists and non-empty")

    v.check(ZIP_PATH.exists() and ZIP_PATH.stat().st_size > 0, "CMPB_submission_files_updated.zip exists")
    if ZIP_PATH.exists():
        with zipfile.ZipFile(ZIP_PATH, "r") as zf:
            znames = sorted(zf.namelist())
            v.check(znames == sorted(EXPECTED_FILES), f"ZIP contains exact 14 root files ({len(znames)})")

    # 2. TIFF verification
    expected_tifs = {
        "Figure1.tif": (BASE_DIR / "figure1_composite_revised.png", 300.0),
        "Figure2.tif": (BASE_DIR / "extracted_figure_2.png", 300.0),
        "Figure3.tif": (BASE_DIR / "figure3_external_validation.png", 300.0),
        "Figure4.tif": (BASE_DIR / "figure4_calibration_dca_gse12276.png", 300.0),
        "Figure5.tif": (BASE_DIR / "figure5_learning_curve.png", 300.0),
        "Figure6.tif": (BASE_DIR / "figure6_fine_gray_cif.png", 300.0),
        "Graphical_Abstract.tif": (BASE_DIR / "graphical_abstract.png", 300.0),
    }
    for tname, (src_png, min_dpi) in expected_tifs.items():
        with Image.open(CMPB_DIR / tname) as tim, Image.open(src_png) as pim:
            dpi_x = float(tim.info.get("dpi", (0, 0))[0])
            comp = tim.info.get("compression")
            v.check(
                tim.mode == "RGB" and tim.size == pim.size and dpi_x >= min_dpi - 0.5 and comp == "tiff_lzw",
                f"{tname} matches {src_png.name} size {tim.size}, RGB, dpi={dpi_x:.0f}, compression={comp}",
            )

    # 3. Highlights verification
    h_doc = docx.Document(CMPB_DIR / "Highlights.docx")
    h_lines = [para_text(p) for p in h_doc.paragraphs if para_text(p)]
    bullets = h_lines[1:]
    v.check(3 <= len(bullets) <= 5, f"Highlights has 3-5 bullets (actual: {len(bullets)})")
    over_85 = [(b, len(b)) for b in bullets if len(b) > 85]
    v.check(len(over_85) == 0, f"All Highlights bullets <= 85 chars incl. spaces ({over_85})")

    # 4. Tables.docx verification (Main Tables 1-3)
    t_doc = docx.Document(CMPB_DIR / "Tables.docx")
    v.check(len(t_doc.tables) == 3, f"Tables.docx has 3 main tables (got {len(t_doc.tables)})")
    check_apa_booktabs(v, t_doc, "Tables.docx")

    df_t1 = pd.read_csv(BASE_DIR / "results_table_main.csv").set_index("Model")
    v.check(t_doc.tables[0].cell(1, 1).text.strip() == df_t1.loc["LogReg", "AUC"], "Tables.docx T1 LogReg AUC matches CSV")
    v.check(t_doc.tables[0].cell(2, 1).text.strip() == df_t1.loc["RF", "AUC"], "Tables.docx T1 RF AUC matches CSV")
    v.check(t_doc.tables[0].cell(3, 1).text.strip() == df_t1.loc["SVM", "AUC"], "Tables.docx T1 SVM AUC matches CSV")

    df_ext = pd.read_csv(BASE_DIR / "external_validation_results.csv")
    rf_12p = df_ext[df_ext["eval_label"].str.contains("GSE12276.*Primary.*local-only", regex=True)].set_index("model_key").loc["RF", "auc_ci_str"]
    rf_12s = df_ext[df_ext["eval_label"] == "GSE12276 (EMC192) Secondary [bone vs all non-bone]"].set_index("model_key").loc["RF", "auc_ci_str"]
    rf_26p = df_ext[df_ext["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) Primary \\[GEO", regex=True)].set_index("model_key").loc["RF", "auc_ci_str"]
    alt_rows = df_ext[df_ext["eval_label"] == "GSE2603 (MSK79 alt-keep deduplicated) Primary [GEO relapse-free]"]
    alt_range = f"{alt_rows['auc'].min():.3f}–{alt_rows['auc'].max():.3f}"
    v.check(t_doc.tables[2].cell(3, 1).text.strip() == rf_12p, f"Tables.docx T3 RF GSE12276 Primary matches CSV ({rf_12p})")
    v.check(t_doc.tables[2].cell(3, 2).text.strip() == rf_12s, f"Tables.docx T3 RF GSE12276 Secondary matches CSV ({rf_12s})")
    v.check(t_doc.tables[2].cell(3, 3).text.strip() == rf_26p, f"Tables.docx T3 RF GSE2603 Primary matches CSV ({rf_26p})")
    t_all_text = "\n".join(para_text(p) for p in t_doc.paragraphs) + "\n" + "\n".join(
        c.text for tbl in t_doc.tables for r in tbl.rows for c in r.cells
    )
    v.check(
        all(bad not in t_all_text for bad in ("dtype: object", "Name: auc_ci_str", "nan–nan")),
        "Tables.docx contains zero pandas Series dumps or nan–nan placeholders",
    )
    v.check(alt_range in t_all_text, f"Tables.docx T3 footnote reports exact alt-keep range ({alt_range})")

    # 5. Unified Supplementary_Tables.docx verification (31 tables: S1-S18)
    s_doc = docx.Document(CMPB_DIR / "Supplementary_Tables.docx")
    v.check(len(s_doc.tables) == 31, f"Unified Supplementary_Tables.docx has 31 tables S1-S18 (got {len(s_doc.tables)})")
    v.check(CMPB_TITLE in para_text(s_doc.paragraphs[0]), "Unified Supplementary_Tables.docx header matches CMPB title")
    check_apa_booktabs(v, s_doc, "Unified Supplementary")

    # 6. Manuscript.docx verification
    m_doc = docx.Document(CMPB_DIR / "Manuscript.docx")
    m_texts = [para_text(p) for p in m_doc.paragraphs if para_text(p)]
    full_ms = "\n".join(m_texts)

    v.check(m_texts[0] == CMPB_TITLE, "Manuscript.docx has exact Dr. Chaudhary CMPB title")
    v.check("Running title: Auditing bone relapse prediction models" in m_texts[1], "Manuscript.docx has exact running title")
    v.check("parnitachaudhary@gmail.com" in full_ms and "parneeta@vips.edu" in full_ms, "Manuscript.docx includes both corresponding emails")
    v.check(len(m_doc.tables) == 0, "Manuscript.docx has 0 inline tables (moved to Tables.docx)")

    # Structured abstract checks
    abs_i = m_texts.index("Abstract")
    kw_i = next(i for i, t in enumerate(m_texts) if t.startswith("Keywords:"))
    abs_paras = m_texts[abs_i + 1 : kw_i]
    abs_words = sum(len(t.split()) for t in abs_paras)
    print(f"  CMPB Structured Abstract words: {abs_words}")
    v.check(abs_words <= 350, f"CMPB Structured Abstract <= 350 words (actual: {abs_words})")
    for subh in ("Background and objective:", "Methods:", "Results:", "Conclusions:"):
        v.check(any(t.startswith(subh) for t in abs_paras), f"Abstract has subheading '{subh}'")
    kws = [k.strip() for k in m_texts[kw_i].replace("Keywords:", "").rstrip(".").split(";") if k.strip()]
    v.check(3 <= len(kws) <= 6, f"Keywords count in 3..6 (actual: {len(kws)})")

    # Sequential citations [1]..[31] check
    intro_i = m_texts.index("1. Introduction")
    ref_i = m_texts.index("References")
    leg_i = m_texts.index("Figure legends")
    body_paras = m_texts[intro_i:ref_i]
    ref_paras = m_texts[ref_i + 1 : leg_i]

    seen_order = []
    for bp in body_paras:
        for grp in re.findall(r"\[(\d+(?:[–,\s]+\d+)*)\]", bp):
            for tok in re.split(r",\s*", grp):
                if "–" in tok:
                    a, b = tok.split("–")
                    nums = list(range(int(a), int(b) + 1))
                else:
                    nums = [int(tok)]
                for n in nums:
                    if n not in seen_order:
                        seen_order.append(n)

    expected_seq = list(range(1, len(ref_paras) + 1))
    v.check(len(ref_paras) == 31, f"Manuscript has 31 verified references (got {len(ref_paras)})")
    v.check(seen_order == expected_seq, f"Body citations appear strictly sequentially 1..{len(ref_paras)} ({seen_order})")
    v.check("3:1%3C32::AID-CNCR2820030106%3E3.0.CO;2-3" in full_ms, "Youden [14] full unclipped DOI preserved")

    # Embedded Figures 1-6 MD5 verification
    embedded_blobs = [
        part.blob
        for rel in m_doc.part.rels.values()
        if "image" in rel.reltype
        for part in [rel.target_part]
    ]
    v.check(len(embedded_blobs) == 6, f"Manuscript embeds all 6 figures (got {len(embedded_blobs)})")
    embedded_md5s = {hashlib.md5(b).hexdigest() for b in embedded_blobs}
    for idx_f, png_name in enumerate(
        [
            "figure1_composite_revised.png",
            "extracted_figure_2.png",
            "figure3_external_validation.png",
            "figure4_calibration_dca_gse12276.png",
            "figure5_learning_curve.png",
            "figure6_fine_gray_cif.png",
        ],
        start=1,
    ):
        h = hashlib.md5((BASE_DIR / png_name).read_bytes()).hexdigest()
        v.check(h in embedded_md5s, f"Embedded Figure {idx_f} matches {png_name} ({h[:12]})")

    # Key old + new empirical tokens present in Manuscript.docx
    required_tokens = [
        "0.695 ± 0.062",
        "0.680 ± 0.035",
        "0.665 ± 0.044",
        "0.627 ± 0.093",
        "0.704 ± 0.074",
        "0.701 (0.586–0.817)",
        "0.352 (0.186–0.517)",
        "0.546 (0.390–0.701)",
        "0.659 (0.513–0.806)",
        "0.711 (0.638–0.785)",
        "0.481 (0.324–0.638)",
        "0.464 (0.302–0.626)",
        "0.713 (0.541–0.885)",
        "0.633 (0.549–0.718)",
        "0.708 (0.622–0.795; 40 vs. 169)",
        "0.538, 95% CI 0.449–0.627",
        "0.455 [0.366–0.544]",
        "0.9059 ± 0.0271",
        "0.7883 ± 0.0284",
        "0.7013 ± 0.0585",
        "+0.2046",
        "microarray-leakage-audit",
        "1.908",
        "0.683",
        "35.2% vs. 13.6%",
    ]
    for tok in required_tokens:
        v.check(tok in full_ms, f"Manuscript contains verified metric/token '{tok}'")

    # Stylometrics & human-grade-research-writer checks on body prose
    prose_paras = [p for p in body_paras if not re.match(r"^\d+(\.\d+)?\.\s", p)]
    sents = []
    for pp in prose_paras:
        cleaned = re.sub(r"\b(?:et al|vs|Fig|Figs|Eq|Dr)\.", "ABBR", pp)
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", cleaned):
            s = s.strip()
            if s:
                sents.append(s)
    lengths = [len(s.split()) for s in sents]
    mean_len = float(np.mean(lengths))
    short_lt5 = [s for s, l in zip(sents, lengths) if l < 5]
    part_openers = [s[:45] for s in sents if re.match(r"^(?:Using|Leveraging|Building|Utilizing|Employing|Harnessing|Adding)\b", s)]
    part_clauses = re.findall(r",\s+[a-z]+ing\b", " ".join(prose_paras))

    banned_patterns = [
        r"\bdelv(?:e|es|ing)\b",
        r"\bcrucially\b",
        r"\bnotably\b",
        r"\bit is worth noting\b",
        r"\bin the realm of\b",
        r"\bpaving the way\b",
        r"\borchestrat\w*\b",
        r"\bsynergistic\w*\b",
        r"\bsubstantially\b",
        r"\bmodest\b",
        r"\bunderscor\w*\b",
    ]
    banned_hits = {}
    for pat in banned_patterns:
        hits = re.findall(pat, " ".join(prose_paras), flags=re.IGNORECASE)
        if hits:
            banned_hits[pat] = hits

    print(
        f"  CMPB Stylometrics: paras={len(prose_paras)}, sents={len(sents)}, mean={mean_len:.2f}, "
        f"<5w={len(short_lt5)}, part_openers={len(part_openers)}, part_clauses={len(part_clauses)}"
    )
    v.check(mean_len <= 26.0, f"Mean sentence length <= 26.0 (actual: {mean_len:.2f})")
    v.check(len(short_lt5) == 0, f"Zero abrupt (<5w) staccato sentences ({short_lt5})")
    v.check(len(part_openers) <= 2, f"Participial sentence openers <= 2 ({part_openers})")
    v.check(len(banned_hits) == 0, f"Zero banned AI markers ({banned_hits})")

    # 7. Cover Letter & Declarations checks
    cl_doc = docx.Document(CMPB_DIR / "Cover_Letter.docx")
    cl_txt = "\n".join(para_text(p) for p in cl_doc.paragraphs if para_text(p))
    v.check("Computer Methods and Programs in Biomedicine" in cl_txt, "Cover_Letter.docx addresses CMPB")
    v.check("0000-0003-4314-3573" in cl_txt, "Cover_Letter.docx preserves Dr. Chaudhary's ORCID")
    v.check("microarray-leakage-audit" in cl_txt, "Cover_Letter.docx highlights pip-installable package")

    dec_doc = docx.Document(CMPB_DIR / "Declarations_and_author_statements.docx")
    dec_txt = "\n".join(para_text(p) for p in dec_doc.paragraphs if para_text(p))
    v.check("CRediT authorship contribution statement:" in dec_txt, "Declarations includes CRediT")
    v.check("TRIPOD+AI" in dec_txt, "Declarations includes TRIPOD+AI")
    v.check("microarray-leakage-audit" in dec_txt, "Declarations includes pip-installable package")

    print("=" * 70)
    if v.failed == 0:
        print(f"[OVERALL PASS] All {v.passed} CMPB submission checks passed 100%!")
        sys.exit(0)
    else:
        print(f"[OVERALL FAIL] {v.failed} check(s) failed out of {v.passed + v.failed}.")
        sys.exit(1)


if __name__ == "__main__":
    main()
