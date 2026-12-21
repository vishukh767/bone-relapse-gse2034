#!/usr/bin/env python3
"""
build_cmpb_package.py

Builds the complete 14-file Computer Methods and Programs in Biomedicine (CMPB, Elsevier)
submission package in `cmpb_submission/` and packs `CMPB_submission_files_updated.zip`:
  1. Manuscript.docx (Dr. Chaudhary's CMPB title, structured abstract <= 350 words,
     4-contributions framing, Items 1-6 integrated without altering any existing numbers,
     sequential Crossref-verified references [1]..[31], Figure legends 1-6, and Figures 1-6)
  2. Tables.docx (Main Tables 1-3 in 3-line APA/booktabs format, zero vertical rules/shading)
  3. Supplementary_Tables.docx (Unified Tables S1-S16b: 27 APA 3-line tables)
  4. Cover_Letter.docx (Updated CMPB cover letter with Dr. Chaudhary's ORCID & counts)
  5. Declarations_and_author_statements.docx (CRediT, TRIPOD+AI, GitHub + pip package, AI disclosure)
  6. Ethics_Statement.docx (GSE2034, GSE12276, GSE2603, and Albaradei GEO series)
  7. Highlights.docx (5 bullets, each strictly <= 85 characters including spaces)
  8. Figure1.tif .. Figure6.tif & Graphical_Abstract.tif (RGB, >= 300 dpi, LZW compression)
"""

import copy
import re
import zipfile
from pathlib import Path

import docx
import pandas as pd
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image

from build_cbm_submission import load_metrics_bundle, set_run_tnr
from build_extension_supplementary_tables import create_extension_supplementary_tables
from build_supplementary_tables import create_supplementary_tables
from cbm_helpers import (
    add_page_number_to_footer,
    apply_text_styling,
    set_apa_table_borders,
    set_cell_margins,
)

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "cmpb_submission"
ZIP_PATH = BASE_DIR / "CMPB_submission_files_updated.zip"

CMPB_TITLE = (
    "Auditing machine learning prediction of breast cancer bone relapse: "
    "information leakage, single-gene baselines and frozen external validation"
)
CMPB_RUNNING_TITLE = "Auditing bone relapse prediction models"


# ==============================================================================
# VERIFIED REFERENCE REGISTRY (AUTO-NUMBERED SEQUENTIALLY BY FIRST APPEARANCE)
# ==============================================================================

REFERENCE_BANK = {
    "weilbaecher2011": (
        "K.N. Weilbaecher, T.A. Guise, L.K. McCauley, Cancer to bone: a fatal attraction, "
        "Nat. Rev. Cancer 11 (6) (2011) 411–425. ",
        "https://doi.org/10.1038/nrc3055",
    ),
    "ebctcg2015": (
        "Early Breast Cancer Trialists' Collaborative Group (EBCTCG), Adjuvant bisphosphonate "
        "treatment in early breast cancer: meta-analyses of individual patient data from randomised trials, "
        "Lancet 386 (10001) (2015) 1353–1361. ",
        "https://doi.org/10.1016/S0140-6736(15)60908-4",
    ),
    "wang2005": (
        "Y. Wang, J.G.M. Klijn, Y. Zhang, A.M. Sieuwerts, M.P. Look, F. Yang, et al., "
        "Gene-expression profiles to predict distant metastasis of lymph-node-negative primary breast cancer, "
        "Lancet 365 (9460) (2005) 671–679. ",
        "https://doi.org/10.1016/S0140-6736(05)17947-1",
    ),
    "albaradei2021": (
        "S. Albaradei, M. Uludag, M.A. Thafar, T. Gojobori, M. Essack, X. Gao, "
        "Predicting Bone Metastasis Using Gene Expression-Based Machine Learning Models, "
        "Front. Genet. 12 (2021) 771092. ",
        "https://doi.org/10.3389/fgene.2021.771092",
    ),
    "zhou2014": (
        "X. Zhou, J. Liu, A computational model to predict bone metastasis in breast cancer "
        "by integrating the dysregulated pathways, BMC Cancer 14 (2014) 618. ",
        "https://doi.org/10.1186/1471-2407-14-618",
    ),
    "venet2011": (
        "D. Venet, J.E. Dumont, V. Detours, Most Random Gene Expression Signatures Are "
        "Significantly Associated with Breast Cancer Outcome, PLoS Comput. Biol. 7 (10) (2011) e1002240. ",
        "https://doi.org/10.1371/journal.pcbi.1002240",
    ),
    "simon2003": (
        "R. Simon, M.D. Radmacher, K. Dobbin, L.M. McShane, Pitfalls in the Use of DNA Microarray Data "
        "for Diagnostic and Prognostic Classification, J. Natl. Cancer Inst. 95 (1) (2003) 14–18. ",
        "https://doi.org/10.1093/jnci/95.1.14",
    ),
    "varma2006": (
        "S. Varma, R. Simon, Bias in error estimation when using cross-validation for model selection, "
        "BMC Bioinformatics 7 (2006) 91. ",
        "https://doi.org/10.1186/1471-2105-7-91",
    ),
    "kapoor2023": (
        "S. Kapoor, A. Narayanan, Leakage and the reproducibility crisis in machine-learning-based science, "
        "Patterns 4 (9) (2023) 100804. ",
        "https://doi.org/10.1016/j.patter.2023.100804",
    ),
    "eindor2006": (
        "L. Ein-Dor, O. Zuk, E. Domany, Thousands of samples are needed to generate a robust gene list "
        "for predicting outcome in cancer, Proc. Natl. Acad. Sci. U.S.A. 103 (15) (2006) 5923–5928. ",
        "https://doi.org/10.1073/pnas.0601231103",
    ),
    "harrell2012": (
        "J.C. Harrell, A. Prat, J.S. Parker, C. Fan, X. He, L. Carey, et al., "
        "Genomic analysis identifies unique signatures predictive of brain, lung, and liver relapse, "
        "Breast Cancer Res. Treat. 132 (2) (2012) 523–535. ",
        "https://doi.org/10.1007/s10549-011-1619-7",
    ),
    "collins2024": (
        "G.S. Collins, K.G.M. Moons, P. Dhiman, R.D. Riley, A.L. Beam, B. Van Calster, et al., "
        "TRIPOD+AI statement: updated guidance for reporting clinical prediction models that use "
        "regression or machine learning methods, BMJ 385 (2024) e078378. ",
        "https://doi.org/10.1136/bmj-2023-078378",
    ),
    "pedregosa2011": (
        "F. Pedregosa, G. Varoquaux, A. Gramfort, V. Michel, B. Thirion, O. Grisel, et al., "
        "Scikit-learn: Machine learning in Python, J. Mach. Learn. Res. 12 (2011) 2825–2830. ",
        "https://jmlr.org/papers/v12/pedregosa11a.html",
    ),
    "youden1950": (
        "W.J. Youden, Index for rating diagnostic tests, Cancer 3 (1) (1950) 32–35. ",
        "https://doi.org/10.1002/1097-0142(1950)3:1%3C32::AID-CNCR2820030106%3E3.0.CO;2-3",
    ),
    "nadeau2003": (
        "C. Nadeau, Y. Bengio, Inference for the Generalization Error, Mach. Learn. 52 (3) (2003) 239–281. ",
        "https://doi.org/10.1023/A:1024068626366",
    ),
    "phipson2010": (
        "B. Phipson, G.K. Smyth, Permutation P-values Should Never Be Zero: Calculating Exact P-values "
        "When Permutations Are Randomly Drawn, Stat. Appl. Genet. Mol. Biol. 9 (1) (2010) Article 39. ",
        "https://doi.org/10.2202/1544-6115.1585",
    ),
    "lundberg2020": (
        "S.M. Lundberg, G. Erion, H. Chen, A. DeGrave, J.M. Prutkin, B. Nair, et al., "
        "From local explanations to global understanding with explainable AI for trees, "
        "Nat. Mach. Intell. 2 (1) (2020) 56–67. ",
        "https://doi.org/10.1038/s42256-019-0138-9",
    ),
    "chawla2002": (
        "N.V. Chawla, K.W. Bowyer, L.O. Hall, W.P. Kegelmeyer, "
        "SMOTE: Synthetic Minority Over-sampling Technique, J. Artif. Intell. Res. 16 (2002) 321–357. ",
        "https://doi.org/10.1613/jair.953",
    ),
    "bos2009": (
        "P.D. Bos, X.H. Zhang, C. Nadal, W. Shu, R.R. Gomis, D.X. Nguyen, et al., "
        "Genes that mediate breast cancer metastasis to the brain, Nature 459 (7249) (2009) 1005–1009. ",
        "https://doi.org/10.1038/nature08021",
    ),
    "minn2005": (
        "A.J. Minn, G.P. Gupta, P.M. Siegel, P.D. Bos, W. Shu, D.D. Giri, et al., "
        "Genes that mediate breast cancer metastasis to lung, Nature 436 (7050) (2005) 518–524. ",
        "https://doi.org/10.1038/nature03799",
    ),
    "delong1988": (
        "E.R. DeLong, D.M. DeLong, D.L. Clarke-Pearson, Comparing the Areas under Two or More Correlated "
        "Receiver Operating Characteristic Curves: A Nonparametric Approach, Biometrics 44 (3) (1988) 837–845. ",
        "https://doi.org/10.2307/2531595",
    ),
    "sun2014": (
        "X. Sun, W. Xu, Fast Implementation of DeLong's Algorithm for Comparing the Areas Under Correlated "
        "Receiver Operating Characteristic Curves, IEEE Signal Process. Lett. 21 (11) (2014) 1389–1393. ",
        "https://doi.org/10.1109/LSP.2014.2337313",
    ),
    "savci2016": (
        "C.D. Savci-Heijink, H. Halfwerk, J. Koster, M.J. van de Vijver, "
        "A novel gene expression signature for bone metastasis in breast carcinomas, "
        "Breast Cancer Res. Treat. 156 (2) (2016) 249–259. ",
        "https://doi.org/10.1007/s10549-016-3741-z",
    ),
    "smid2006": (
        "M. Smid, Y. Wang, J.G.M. Klijn, A.M. Sieuwerts, Y. Zhang, D. Atkins, et al., "
        "Genes Associated With Breast Cancer Metastatic to Bone, J. Clin. Oncol. 24 (15) (2006) 2261–2267. ",
        "https://doi.org/10.1200/JCO.2005.03.8802",
    ),
    "smid2008": (
        "M. Smid, Y. Wang, Y. Zhang, A.M. Sieuwerts, J. Yu, J.G.M. Klijn, et al., "
        "Subtypes of Breast Cancer Show Preferential Site of Relapse, Cancer Res. 68 (9) (2008) 3108–3114. ",
        "https://doi.org/10.1158/0008-5472.CAN-07-5644",
    ),
    "kang2003": (
        "Y. Kang, P.M. Siegel, W. Shu, M. Drobnjak, S.M. Kakonen, C. Cordón-Cardo, et al., "
        "A multigenic program mediating breast cancer metastasis to bone, Cancer Cell 3 (6) (2003) 537–549. ",
        "https://doi.org/10.1016/s1535-6108(03)00132-6",
    ),
    "vickers2006": (
        "A.J. Vickers, E.B. Elkin, Decision Curve Analysis: A Novel Method for Evaluating Prediction Models, "
        "Med. Decis. Making 26 (6) (2006) 565–574. ",
        "https://doi.org/10.1177/0272989X06295361",
    ),
    "fine1999": (
        "J.P. Fine, R.J. Gray, A Proportional Hazards Model for the Subdistribution of a Competing Risk, "
        "J. Am. Stat. Assoc. 94 (446) (1999) 496–509. ",
        "https://doi.org/10.1080/01621459.1999.10474144",
    ),
    "wolbers2014": (
        "M. Wolbers, P. Blanche, M.T. Koller, J.C.M. Witteman, T.A. Gerds, "
        "Concordance for prognostic models with competing risks, Biostatistics 15 (3) (2014) 526–539. ",
        "https://doi.org/10.1093/biostatistics/kxt059",
    ),
    "alhajj2003": (
        "M. Al-Hajj, M.S. Wicha, A. Benito-Hernandez, S.J. Morrison, M.F. Clarke, "
        "Prospective identification of tumorigenic breast cancer cells, "
        "Proc. Natl. Acad. Sci. U.S.A. 100 (7) (2003) 3983–3988. ",
        "https://doi.org/10.1073/pnas.0530291100",
    ),
    "hiraga2013": (
        "T. Hiraga, S. Ito, H. Nakamura, Cancer Stem-like Cell Marker CD44 Promotes Bone Metastases "
        "by Enhancing Tumorigenicity, Cell Motility, and Hyaluronan Production, "
        "Cancer Res. 73 (13) (2013) 4112–4122. ",
        "https://doi.org/10.1158/0008-5472.CAN-12-3801",
    ),
}


class CitationAssigner:
    """Assigns Vancouver [1]..[N] numbers strictly in order of first appearance."""

    def __init__(self):
        self.key_to_num = {}
        self.ordered_keys = []

    def num(self, key: str) -> int:
        if key not in REFERENCE_BANK:
            raise KeyError(f"Unknown reference key: {key}")
        if key not in self.key_to_num:
            n = len(self.ordered_keys) + 1
            self.key_to_num[key] = n
            self.ordered_keys.append(key)
        return self.key_to_num[key]

    def fmt_group(self, keys) -> str:
        nums = sorted(self.num(k) for k in keys)
        ranges = []
        i = 0
        while i < len(nums):
            j = i
            while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
                j += 1
            if j - i >= 2:
                ranges.append(f"{nums[i]}–{nums[j]}")
            elif j - i == 1:
                ranges.append(f"{nums[i]}, {nums[j]}")
            else:
                ranges.append(str(nums[i]))
            i = j + 1
        return "[" + ", ".join(ranges) + "]"

    def resolve(self, text: str) -> str:
        def _repl(match):
            keys = [k.strip() for k in match.group(1).split(",") if k.strip()]
            return self.fmt_group(keys)

        return re.sub(r"\{cite:([^}]+)\}", _repl, text)


# ==============================================================================
# DOCX STYLING HELPERS
# ==============================================================================

def init_cmpb_doc():
    doc = docx.Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor(0, 0, 0)
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Times New Roman")
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11.0)
    for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(sec, m, Cm(2.5))
    add_page_number_to_footer(sec)
    return doc


def add_hyperlink(paragraph, text, url, font_size=12):
    part = paragraph.part
    r_id = part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Times New Roman")
    rPr.append(rFonts)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(font_size * 2)))
    rPr.append(sz)
    szCs = OxmlElement("w:szCs")
    szCs.set(qn("w:val"), str(int(font_size * 2)))
    rPr.append(szCs)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "000000")
    rPr.append(color)
    new_run.append(rPr)

    t_el = OxmlElement("w:t")
    t_el.text = text
    new_run.append(t_el)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)
    return hyperlink


def render_booktabs_table(doc, headers, rows, font_size=9.5, left_cols=1):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c_i, h_text in enumerate(headers):
        cell = tbl.cell(0, c_i)
        cell.text = h_text
        p = cell.paragraphs[0]
        p.runs[0].bold = True
        al = WD_ALIGN_PARAGRAPH.LEFT if c_i < left_cols else WD_ALIGN_PARAGRAPH.CENTER
        apply_text_styling(p, font_name="Times New Roman", font_size=font_size, line_spacing=1.15, space_before=2, space_after=2, align=al)
        set_cell_margins(cell, top=60, bottom=60, left=70, right=70)
    for r_i, row in enumerate(rows, start=1):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.text = str(val)
            p = cell.paragraphs[0]
            al = WD_ALIGN_PARAGRAPH.LEFT if c_i < left_cols else WD_ALIGN_PARAGRAPH.CENTER
            apply_text_styling(p, font_name="Times New Roman", font_size=font_size, line_spacing=1.15, space_before=2, space_after=2, align=al)
            set_cell_margins(cell, top=45, bottom=45, left=70, right=70)
    set_apa_table_borders(tbl)
    return tbl


def add_p(doc, text="", bold=False, italic=False, ls=1.5, sb=0, sa=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    if text:
        r = p.add_run(text)
        set_run_tnr(r, font_size=12, bold=bold, italic=italic)
    p.alignment = align
    pf = p.paragraph_format
    pf.line_spacing = ls
    pf.space_before = Pt(sb)
    pf.space_after = Pt(sa)
    return p


def add_labeled_p(doc, label: str, body: str, ls=1.5, sb=0, sa=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    rl = p.add_run(label)
    set_run_tnr(rl, font_size=12, bold=True)
    rb = p.add_run(body)
    set_run_tnr(rb, font_size=12)
    p.alignment = align
    pf = p.paragraph_format
    pf.line_spacing = ls
    pf.space_before = Pt(sb)
    pf.space_after = Pt(sa)
    return p


def add_text_with_urls(p, text: str, font_size=12):
    url_pattern = re.compile(r"(https?://[^\s\),;]+)")
    pos = 0
    for m in url_pattern.finditer(text):
        if m.start() > pos:
            r = p.add_run(text[pos : m.start()])
            set_run_tnr(r, font_size=font_size)
        add_hyperlink(p, m.group(1), m.group(1), font_size=font_size)
        pos = m.end()
    if pos < len(text):
        r = p.add_run(text[pos:])
        set_run_tnr(r, font_size=font_size)


def load_extension_metrics():
    s12 = pd.read_csv(BASE_DIR / "item1_signature_external_results.csv")
    s13b = pd.read_csv(BASE_DIR / "item2_albaradei_leakage_results.csv")
    s14a = pd.read_csv(BASE_DIR / "item4_calibration_metrics.csv")
    s14b = pd.read_csv(BASE_DIR / "item4_dca_net_benefit.csv")
    s15a = pd.read_csv(BASE_DIR / "item5_learning_curve_auc.csv")
    s15b = pd.read_csv(BASE_DIR / "item5_learning_curve_jaccard.csv")
    s16a = pd.read_csv(BASE_DIR / "item6_fine_gray_discovery.csv")
    s16b = pd.read_csv(BASE_DIR / "item6_fine_gray_external.csv")
    return {
        "s12": s12,
        "s13b": s13b,
        "s14a": s14a[s14a["row_type"] == "summary"].copy(),
        "s14b": s14b,
        "s15a": s15a,
        "s15b": s15b,
        "s16a": s16a,
        "s16b": s16b,
    }


# ==============================================================================
# 1. EXPORT LZW 300-DPI TIFF FIGURES (Figure1.tif .. Figure6.tif + Graphical_Abstract.tif)
# ==============================================================================

def export_tiff_figures():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig_map = [
        (BASE_DIR / "figure1_composite_revised.png", OUT_DIR / "Figure1.tif", (300.0, 300.0)),
        (BASE_DIR / "extracted_figure_2.png", OUT_DIR / "Figure2.tif", (300.0, 300.0)),
        (BASE_DIR / "figure3_external_validation.png", OUT_DIR / "Figure3.tif", (300.0, 300.0)),
        (BASE_DIR / "figure4_calibration_dca_gse12276.png", OUT_DIR / "Figure4.tif", (300.0, 300.0)),
        (BASE_DIR / "figure5_learning_curve.png", OUT_DIR / "Figure5.tif", (300.0, 300.0)),
        (BASE_DIR / "figure6_fine_gray_cif.png", OUT_DIR / "Figure6.tif", (300.0, 300.0)),
        (BASE_DIR / "graphical_abstract.png", OUT_DIR / "Graphical_Abstract.tif", (310.0, 310.0)),
    ]
    for src_png, dst_tif, dpi in fig_map:
        with Image.open(src_png) as im:
            rgb = im.convert("RGB")
            rgb.save(dst_tif, format="TIFF", dpi=dpi, compression="tiff_lzw")
        print(f"[+] Exported LZW TIFF: {dst_tif.name} ({rgb.size[0]}x{rgb.size[1]}, dpi={dpi[0]:.0f})")


# ==============================================================================
# 2. BUILD Tables.docx (MAIN TABLES 1-3, ZERO CHANGES TO EXISTING NUMBERS)
# ==============================================================================

def build_cmpb_tables_docx(M):
    doc = init_cmpb_doc()

    # Table 1
    add_labeled_p(
        doc,
        "Table 1. ",
        "Leakage-free nested cross-validation performance and 100-permutation empirical null benchmarks on GSE2034 (N = 248).",
        ls=2.0,
        sb=0,
        sa=6,
        align=WD_ALIGN_PARAGRAPH.LEFT,
    )
    t1_headers = [
        "Model",
        "15-Fold ROC-AUC",
        "Balanced Accuracy",
        "Sensitivity",
        "Specificity",
        "F1-Score",
        "Seed 42 Null AUC (mean ± SD / max)",
        "Seed 42 Empirical p",
    ]
    t1_rows = []
    for m_key, m_disp in [("LogReg", "Elastic-Net LogReg"), ("RF", "Random Forest"), ("SVM", "RBF-SVM")]:
        r_m = M["t1"].loc[m_key]
        r_n = M["null"].loc[m_key]
        p_emp = float(r_n["empirical_p"])
        p_str = f"p < 0.01 ({p_emp:.4f})" if p_emp < 0.01 else f"p = {p_emp:.3f} ({p_emp:.4f})"
        t1_rows.append([
            m_disp,
            r_m["AUC"],
            r_m["Balanced Acc"],
            r_m["SENS"],
            r_m["SPEC"],
            r_m["F1"],
            f"{r_n['null_mean']:.3f} ± {r_n['null_sd']:.3f} / {r_n['null_max']:.3f}",
            p_str,
        ])
    render_booktabs_table(doc, t1_headers, t1_rows, font_size=9.5, left_cols=1)
    lr_n = M["null"].loc["LogReg"]
    rf_n = M["null"].loc["RF"]
    sv_n = M["null"].loc["SVM"]
    add_p(
        doc,
        f"Note: Values show mean ± SD across 15 outer test folds (5 folds x seeds 42, 123, 456) at the 0.5 threshold. "
        f"The 100-permutation null test ran on seed 42 (unpermuted seed 42 AUCs: "
        f"Elastic-Net {lr_n['seed42_real_auc']:.3f} [b = {int(lr_n['n_exceeding'])}, Phipson–Smyth p = {int(lr_n['n_exceeding'])+1}/101 = {lr_n['empirical_p']:.4f}], "
        f"RF {rf_n['seed42_real_auc']:.3f} [b = {int(rf_n['n_exceeding'])}, p = {int(rf_n['n_exceeding'])+1}/101 = {rf_n['empirical_p']:.4f}], "
        f"RBF-SVM {sv_n['seed42_real_auc']:.3f} [b = {int(sv_n['n_exceeding'])}, p = {int(sv_n['n_exceeding'])+1}/101 = {sv_n['empirical_p']:.4f}]).",
        italic=True,
        ls=2.0,
        sb=6,
        sa=12,
    )

    doc.add_page_break()

    # Table 2
    add_labeled_p(
        doc,
        "Table 2. ",
        "Comparison of multivariate machine learning models against unbiased in-fold single-probe, CD44, and clinical baselines across 15 evaluation folds (N = 248).",
        ls=2.0,
        sb=0,
        sa=6,
        align=WD_ALIGN_PARAGRAPH.LEFT,
    )
    t2_headers = [
        "Pipeline / Baseline",
        "Candidate Features (p)",
        "15-Fold ROC-AUC",
        "Balanced Accuracy",
        "Nadeau–Bengio t-test vs. RF",
    ]
    nb_map = {}
    for _, row in M["nb"].iterrows():
        if row["model_a"] == "RF":
            nb_map[row["model_b"]] = row["display_str"]
    t2_rows = []
    for tag, row in M["t2"].iterrows():
        nb_str = "Reference model" if tag == "RF" else nb_map[tag]
        t2_rows.append([
            row["pipeline"],
            f"{int(row['features_p']):,}",
            row["auc_str"],
            row["bacc_str"],
            nb_str,
        ])
    render_booktabs_table(doc, t2_headers, t2_rows, font_size=10.0, left_cols=1)
    nb_lr_inf = M["nb"].loc["Elastic-Net vs. In-Fold Best Single Probe"]
    add_p(
        doc,
        f"Note: Two-tailed p-values use the Nadeau–Bengio (2003) corrected resampled t-test "
        f"(K = 15, n_train = 198–199, n_test = 49–50, df = 14) on AUC_RF minus AUC_comparator (positive t favors RF). "
        f"Elastic-Net vs. in-fold best single probe: {nb_lr_inf['display_str']}.",
        italic=True,
        ls=2.0,
        sb=6,
        sa=12,
    )

    doc.add_page_break()

    # Table 3
    ext_df = M["ext"]
    ext_12p = ext_df[ext_df["eval_label"].str.contains("GSE12276.*Primary.*local-only", regex=True)].set_index("model_key")
    ext_12s = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) Secondary [bone vs all non-bone]"].set_index("model_key")
    ext_26p = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) Primary \\[GEO", regex=True)].set_index("model_key")
    ext_26s = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) Secondary", regex=True)].set_index("model_key")
    ext_26h = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) Primary \\[Harrell", regex=True)].set_index("model_key")
    ext_26alt = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 alt-keep deduplicated) Primary [GEO relapse-free]"].set_index("model_key")
    ext_26all = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK82", regex=True)].set_index("model_key")
    assert len(ext_12s) == 5 and len(ext_26alt) == 5, f"Unexpected slice sizes: ext_12s={len(ext_12s)}, ext_26alt={len(ext_26alt)}"

    add_labeled_p(
        doc,
        "Table 3. ",
        "External validation ROC-AUC (95% DeLong CI) of frozen GSE2034 models and the untrained CD44 baseline in non-overlapping GSE12276 (EMC192) and deduplicated GSE2603 (N = 79) cohorts.",
        ls=2.0,
        sb=0,
        sa=6,
        align=WD_ALIGN_PARAGRAPH.LEFT,
    )
    t3_headers = [
        "Frozen Model / Baseline",
        "GSE12276 Primary\n(102 bone vs. 19 local)",
        "GSE12276 Secondary\n(102 bone vs. 90 non-bone)",
        "GSE2603 Primary\n(14 bone vs. 53 relapse-free)",
        "GSE2603 Secondary\n(14 bone vs. 65 non-bone)",
    ]
    t3_order = [
        ("CD44_mean", "CD44 mean z-score (no training)"),
        ("InFoldSingle", "Single-probe baseline [CD44 (209835_x_at)]"),
        ("RF", "Random Forest (200 probes, frozen)"),
        ("LogReg", "Elastic-Net logistic regression (200 probes, frozen)"),
        ("SVM", "RBF-SVM (200 probes, frozen)"),
    ]
    t3_rows = [
        [
            disp,
            ext_12p.loc[mk, "auc_ci_str"],
            ext_12s.loc[mk, "auc_ci_str"],
            ext_26p.loc[mk, "auc_ci_str"],
            ext_26s.loc[mk, "auc_ci_str"],
        ]
        for mk, disp in t3_order
    ]
    render_booktabs_table(doc, t3_headers, t3_rows, font_size=9.5, left_cols=1)
    add_p(
        doc,
        f"Note: Pipelines were fit once on primary GSE2034 (N = 248 across 22,277 shared GPL96/GPL570 probes), frozen, and scored once after within-cohort probe standardization. "
        f"CD44 mean z-score uses fixed GSE2034 direction (lower expression = higher risk) without training. "
        f"GSE12276 (EMC192) contains zero patients shared with GSE2034 (11 duplicate Erasmus MC samples verified removed); all 19 distant-relapse-free controls carry local-only recurrence annotations in GEO. "
        f"GSE2603 primary analyses exclude three clinically duplicate arrays (N = 79 unique patients; 51 of 79 LN+); sensitivity runs using Harrell Any = 0 controls "
        f"(14 vs. 56; {ext_26h['auc'].min():.3f}–{ext_26h['auc'].max():.3f}), retaining alternate pair members "
        f"({ext_26alt['auc'].min():.3f}–{ext_26alt['auc'].max():.3f}), or retaining all 82 arrays "
        f"({ext_26all['auc'].min():.3f}–{ext_26all['auc'].max():.3f}) yielded concordant null results. "
        f"Bootstrap 95% CIs and ER+ subset results appear in Supplementary Tables S10a and S10b.",
        italic=True,
        ls=2.0,
        sb=6,
        sa=12,
    )

    out_p = OUT_DIR / "Tables.docx"
    doc.save(out_p)
    print(f"[+] Saved: {out_p} (3 tables)")


# ==============================================================================
# 3. BUILD UNIFIED Supplementary_Tables.docx (TABLES S1 THROUGH S16b: 27 TABLES)
# ==============================================================================

def build_cmpb_unified_supplementary():
    tmp_base = OUT_DIR / "_tmp_s1_s10.docx"
    tmp_ext = OUT_DIR / "_tmp_s11_s16.docx"
    create_supplementary_tables(tmp_base)
    create_extension_supplementary_tables(tmp_ext)

    doc_base = docx.Document(tmp_base)
    doc_ext = docx.Document(tmp_ext)

    p0 = doc_base.paragraphs[0]
    p0.text = ""
    r0 = p0.add_run(f"Supplementary Material (Tables S1–S18): {CMPB_TITLE}")
    set_run_tnr(r0, font_size=12, bold=True)
    p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p0.paragraph_format.line_spacing = 1.5
    p0.paragraph_format.space_before = Pt(6)
    p0.paragraph_format.space_after = Pt(14)

    doc_base.add_page_break()

    body_base = doc_base.element.body
    sect_pr = body_base.find(qn("w:sectPr"))
    skipped_first_p = False
    for child in list(doc_ext.element.body):
        if child.tag.endswith("sectPr"):
            continue
        if not skipped_first_p and child.tag.endswith("p"):
            skipped_first_p = True
            continue
        cloned = copy.deepcopy(child)
        if sect_pr is not None:
            sect_pr.addprevious(cloned)
        else:
            body_base.append(cloned)

    doc_base.core_properties.author = "Vishwas Khandelwal, Parneeta Chaudhary"
    doc_base.core_properties.title = f"Supplementary Material (Tables S1-S18): {CMPB_TITLE}"

    out_p = OUT_DIR / "Supplementary_Tables.docx"
    doc_base.save(out_p)
    tmp_base.unlink(missing_ok=True)
    tmp_ext.unlink(missing_ok=True)
    print(f"[+] Saved unified CMPB Supplementary_Tables.docx: {out_p} ({len(doc_base.tables)} tables)")


# ==============================================================================
# 4. BUILD Manuscript.docx (CMPB STRUCTURED ABSTRACT, ITEMS 1-6, FIGURES 1-6)
# ==============================================================================

def build_cmpb_manuscript(M, E):
    doc = init_cmpb_doc()
    cit = CitationAssigner()

    rf_auc_m, _ = M["t1"].loc["RF", "AUC"].split(" ± ")
    svm_auc_m, _ = M["t1"].loc["SVM", "AUC"].split(" ± ")

    infold_row = M["t2"].loc["InFoldSingle"]
    cd44_row = M["t2"].loc["CD44_mean"]
    nb_rf_inf = M["nb"].loc["Random Forest vs. In-Fold Best Single Probe"]
    nb_rf_cd44 = M["nb"].loc["Random Forest vs. CD44 mean z-score baseline"]
    nb_lr_inf = M["nb"].loc["Elastic-Net vs. In-Fold Best Single Probe"]

    lk_df = M["leak"]
    lk50 = lk_df[lk_df["protocol"].str.contains("Global un-nested screening \\(k = 50\\)") & lk_df["dataset"].str.contains("GSE2034")].iloc[0]
    lk200 = lk_df[lk_df["protocol"].str.contains("Global un-nested screening \\(k = 200\\)")].iloc[0]
    nk_in = lk_df[lk_df["protocol"].str.contains("10 noise draws")].iloc[0]
    nk_gl = lk_df[lk_df["protocol"].str.contains("Global un-nested screening \\(k = 50\\)") & lk_df["dataset"].str.contains("Synthetic")].iloc[0]

    lk50_min = min(lk50["logreg_mean"], lk50["rf_mean"], lk50["svm_mean"])
    lk50_max = max(lk50["logreg_mean"], lk50["rf_mean"], lk50["svm_mean"])
    lk200_min = min(lk200["logreg_mean"], lk200["rf_mean"], lk200["svm_mean"])
    lk200_max = max(lk200["logreg_mean"], lk200["rf_mean"], lk200["svm_mean"])
    nk_min = min(nk_gl["logreg_mean"], nk_gl["rf_mean"], nk_gl["svm_mean"])
    nk_max = max(nk_gl["logreg_mean"], nk_gl["rf_mean"], nk_gl["svm_mean"])

    ext_df = M["ext"]
    ext_12p = ext_df[ext_df["eval_label"].str.contains("GSE12276.*Primary.*local-only", regex=True)].set_index("model_key")
    ext_12s = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) Secondary [bone vs all non-bone]"].set_index("model_key")
    ext_26p = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) Primary \\[GEO", regex=True)].set_index("model_key")
    ext_26s = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) Secondary", regex=True)].set_index("model_key")
    ext_26h = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) Primary \\[Harrell", regex=True)].set_index("model_key")
    ext_26alt = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 alt-keep deduplicated) Primary [GEO relapse-free]"].set_index("model_key")
    ext_26all = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK82", regex=True)].set_index("model_key")
    assert len(ext_12s) == 5 and len(ext_26alt) == 5, f"Unexpected slice sizes: ext_12s={len(ext_12s)}, ext_26alt={len(ext_26alt)}"
    ext_12er_fc = ext_df[
        ext_df["eval_label"].str.contains("GSE12276.*ER\\+ Primary", regex=True)
        & (ext_df["train_source"].isin(["GSE2034_N248", "None (fixed GSE2034 direction: -mean z)"]))
    ].set_index("model_key")
    ext_12er_tr = ext_df[
        ext_df["eval_label"].str.contains("GSE12276.*ER\\+ Primary", regex=True)
        & (ext_df["train_source"] == "GSE2034_ERpos_N186")
    ].set_index("model_key")
    ext_26er = ext_df[ext_df["eval_label"].str.contains("GSE2603 \\(MSK79 deduplicated\\) ER\\+ Primary", regex=True)]

    s12 = E["s12"]
    pmc_12p = s12[(s12["signature_id"] == "PMC4819548_15gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE12276.*Primary \\[local")].iloc[0]
    pmc_12s = s12[(s12["signature_id"] == "PMC4819548_15gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE12276.*Secondary")].iloc[0]
    pmc_26p = s12[(s12["signature_id"] == "PMC4819548_15gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE2603.*Primary \\[GEO")].iloc[0]
    pmc_26s = s12[(s12["signature_id"] == "PMC4819548_15gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE2603.*Secondary")].iloc[0]
    sm08_12p = s12[(s12["signature_id"] == "Smid2008_MSigDB_companion") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE12276.*Primary \\[local")].iloc[0]
    sm08_12s = s12[(s12["signature_id"] == "Smid2008_MSigDB_companion") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE12276.*Secondary")].iloc[0]
    sm08_26p = s12[(s12["signature_id"] == "Smid2008_MSigDB_companion") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE2603.*Primary \\[GEO")].iloc[0]
    kang_12p = s12[(s12["signature_id"] == "Kang2003_Fig3C_11gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE12276.*Primary \\[local")].iloc[0]
    kang_12s = s12[(s12["signature_id"] == "Kang2003_Fig3C_11gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE12276.*Secondary")].iloc[0]
    kang_26p = s12[(s12["signature_id"] == "Kang2003_Fig3C_11gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE2603.*Primary \\[GEO")].iloc[0]
    kang_26s = s12[(s12["signature_id"] == "Kang2003_Fig3C_11gene") & (s12["probe_scope"] == "native_platform") & s12["eval_label"].str.contains("GSE2603.*Secondary")].iloc[0]

    s13 = E["s13b"]
    alb_a1_pre = s13[(s13["cohort_setting"] == "Primary_N362") & (s13["protocol"] == "A1_PreSplit_DEG_Top34_SMOTE_PreSplit")].set_index("model")
    alb_a1_in = s13[(s13["cohort_setting"] == "Primary_N362") & (s13["protocol"] == "A1_PreSplit_DEG_Top34_SMOTE_InTrain")].set_index("model")
    alb_a2_pre = s13[(s13["cohort_setting"] == "Primary_N362") & (s13["protocol"] == "A2_PreSplit_Table5_SMOTE_PreSplit")].set_index("model")
    alb_a2_in = s13[(s13["cohort_setting"] == "Primary_N362") & (s13["protocol"] == "A2_PreSplit_Table5_SMOTE_InTrain")].set_index("model")
    alb_b = s13[(s13["cohort_setting"] == "Primary_N362") & (s13["protocol"] == "B_InTrain_DEG_Top34")].set_index("model")
    alb_s2_a1 = s13[(s13["cohort_setting"] == "Sensitivity2_Unfiltered_N370") & (s13["protocol"] == "A1_PreSplit_DEG_Top34_SMOTE_PreSplit") & (s13["model"] == "MLP_DNN")].iloc[0]

    s14a = E["s14a"]
    cal_p = s14a[s14a["contrast_type"] == "Primary"].set_index("model_key")
    cal_s = s14a[s14a["contrast_type"] == "Secondary"].set_index("model_key")
    dca_s50 = E["s14b"][(E["s14b"]["contrast_type"] == "Secondary") & (E["s14b"]["threshold_pt"].round(2) == 0.50)].set_index("model_key")

    s15a = E["s15a"]
    s15b = E["s15b"].set_index("fraction")
    lc_rf_50 = s15a[(s15a["fraction"] == 0.50) & (s15a["model"] == "RF")].iloc[0]
    lc_rf_100 = s15a[(s15a["fraction"] == 1.00) & (s15a["model"] == "RF")].iloc[0]

    fg_d = E["s16a"].set_index("model")
    fg_cd44 = fg_d.loc["CD44_mean (-mean z, 8 probes)"]
    fg_rf = fg_d.loc["Random Forest (5x5 nested CV, OOF mean)"]
    fg_inf = fg_d.loc["InFoldSingle (OOF mean across 3 seeds)"]
    fg_ridge = fg_d.loc["Ridge_FineGray_Top50 (OOF mean across 3 seeds)"]
    fg_lr = fg_d.loc["Elastic-Net LogReg (5x5 nested CV, OOF mean)"]
    fg_svm = fg_d.loc["RBF-SVM (5x5 nested CV, OOF mean)"]

    fg_e = E["s16b"]
    fg_12 = fg_e[fg_e["cohort"].str.startswith("GSE12276 (N=192")].set_index("model")
    fg_26 = fg_e[fg_e["cohort"].str.startswith("GSE2603 (MSK79, GEO")].set_index("model")

    # Title block matching Dr. Chaudhary's CMPB Manuscript.docx
    p_t = doc.add_paragraph()
    rt = p_t.add_run(CMPB_TITLE)
    set_run_tnr(rt, font_size=14, bold=True)
    p_t.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_t.paragraph_format.line_spacing = 1.5
    p_t.paragraph_format.space_after = Pt(6)

    add_p(doc, f"Running title: {CMPB_RUNNING_TITLE}", italic=True, ls=1.5, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)

    p_au = doc.add_paragraph()
    r_a1 = p_au.add_run("Vishwas Khandelwal")
    set_run_tnr(r_a1, font_size=12, bold=True)
    r_s1 = p_au.add_run("1")
    set_run_tnr(r_s1, font_size=12)
    r_s1.font.superscript = True
    r_cm = p_au.add_run(", ")
    set_run_tnr(r_cm, font_size=12)
    r_a2 = p_au.add_run("Parneeta Chaudhary")
    set_run_tnr(r_a2, font_size=12, bold=True)
    r_s2 = p_au.add_run("1*")
    set_run_tnr(r_s2, font_size=12)
    r_s2.font.superscript = True
    p_au.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_au.paragraph_format.line_spacing = 1.5
    p_au.paragraph_format.space_after = Pt(4)

    p_af = doc.add_paragraph()
    rs_af1 = p_af.add_run("1")
    set_run_tnr(rs_af1, font_size=11)
    rs_af1.font.superscript = True
    r_af1 = p_af.add_run("Department of Computer Science and Engineering, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India\n")
    set_run_tnr(r_af1, font_size=11)
    rs_af2 = p_af.add_run("1*")
    set_run_tnr(rs_af2, font_size=11)
    rs_af2.font.superscript = True
    r_af2 = p_af.add_run("Department of Applied Sciences and Humanities, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India")
    set_run_tnr(r_af2, font_size=11)
    p_af.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_af.paragraph_format.line_spacing = 1.5
    p_af.paragraph_format.space_after = Pt(4)

    p_co = doc.add_paragraph()
    rs_co = p_co.add_run("1*")
    set_run_tnr(rs_co, font_size=11)
    rs_co.font.superscript = True
    r_col = p_co.add_run("Corresponding author: ")
    set_run_tnr(r_col, font_size=11, bold=True)
    r_cob = p_co.add_run("Dr. Parneeta Chaudhary; Email: parnitachaudhary@gmail.com ; parneeta@vips.edu")
    set_run_tnr(r_cob, font_size=11)
    p_co.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_co.paragraph_format.line_spacing = 1.5
    p_co.paragraph_format.space_after = Pt(12)

    # Structured Abstract (CMPB <= 350 words)
    add_p(doc, "Abstract", bold=True, ls=1.5, sb=6, sa=4, align=WD_ALIGN_PARAGRAPH.LEFT)
    abs_blocks = [
        (
            "Background and objective: ",
            "Machine learning classifiers trained on public microarray cohorts including GSE2034 report ROC-AUCs of up to 0.921 for predicting breast cancer bone relapse, but few have been compared with simple baselines or tested in independent cohorts. We audited whether multi-gene models add validated value over single-gene baselines.",
        ),
        (
            "Methods: ",
            "On GSE2034 (69 bone relapses vs. 179 relapse-free controls), Elastic-Net, Random Forest (RF) and RBF-SVM were evaluated with repeated nested cross-validation (three seeds × five outer folds), keeping normalization, ANOVA screening, class weighting and threshold calibration inside training folds, alongside 50%–100% learning curves and Fine–Gray competing-risks survival (N = 286). Comparators were a single probe selected in each training fold and an 8-probe CD44 score (Nadeau–Bengio corrected t-tests). Leakage from pre-split screening and oversampling was measured on GSE2034, Gaussian noise, and a five-cohort re-run of a published 0.921 deep-learning pipeline. Frozen models and untrained published signatures were tested on non-overlapping GSE12276 and deduplicated GSE2603 (N = 79), including probability calibration and decision-curve analysis.",
        ),
        (
            f"Results: ",
            f"Multivariate models reached AUCs of {svm_auc_m}–{rf_auc_m} (permutation p ≤ 0.020), not significantly different from the single probe ({infold_row['auc_mean']:.3f}; p = {nb_rf_inf['p_val']:.3f}) or CD44 ({cd44_row['auc_mean']:.3f}; p = {nb_rf_cd44['p_val']:.3f}), with concordant Fine–Gray C-indices (CD44 {fg_cd44['c_index_overall']:.3f} vs. RF {fg_rf['c_index_overall']:.3f}). Pre-split screening inflated GSE2034 AUCs to {lk50_min:.3f}–{lk200_max:.3f} and noise to {nk_min:.3f}–{nk_max:.3f}, while restricting the five-cohort pipeline inside training folds lowered neural-network AUC from {alb_a1_pre.loc['MLP_DNN', 'auc_mean']:.3f} to {alb_b.loc['MLP_DNN', 'auc_mean']:.3f}. Top-20 RF probes shifted across seeds and sample fractions (Jaccard {s15b.loc[0.5, 'j_mean']:.3f}–{M['j_mean']}). On same-institution GSE12276, RF ({ext_12p.loc['RF', 'auc']:.3f}, 95% CI {ext_12p.loc['RF', 'delong_ci_lo']:.3f}–{ext_12p.loc['RF', 'delong_ci_hi']:.3f}) and a 15-gene signature ({pmc_12p['auc']:.3f} primary; {pmc_12s['auc']:.3f} all-control) partly replicated with severe prevalence-shift miscalibration (ECE {cal_s['ece'].min():.3f}–{cal_p['ece'].max():.3f}), while Elastic-Net ({ext_12p.loc['LogReg', 'auc']:.3f}) and the Kang 11-gene program ({kang_12p['auc']:.3f}) failed. On MSKCC GSE2603, frozen models spanned chance ({ext_26p['auc'].min():.3f}–{ext_26p['auc'].max():.3f}), whereas the MSKCC-derived Kang program reached {kang_26p['auc']:.3f} ({kang_26p['delong_ci_lo']:.3f}–{kang_26p['delong_ci_hi']:.3f}), leaving no signature generalizing across both centers.",
        ),
        (
            "Conclusions: ",
            "Multi-gene classifiers gave no validated advantage over a single gene across binary or competing-risks endpoints. We release an installable Python package (microarray-leakage-audit) implementing this evaluation protocol for omics classifiers.",
        ),
    ]
    for lbl, btxt in abs_blocks:
        add_labeled_p(doc, lbl, btxt, ls=1.5, sa=4)

    add_labeled_p(
        doc,
        "Keywords: ",
        "Breast cancer; Bone metastasis; Information leakage; External validation; Machine learning; Biomarker stability.",
        ls=1.5,
        sa=12,
    )

    sections = [
        ("H1", "1. Introduction"),
        (
            "P",
            "Bone is the most frequent site of distant recurrence in breast cancer, especially in estrogen receptor-positive (ER+) disease {cite:weilbaecher2011}. "
            "Early markers of bone tropism help select candidates for adjuvant bisphosphonate therapy {cite:ebctcg2015}. "
            "Since 2005, Gene Expression Omnibus (GEO) cohort GSE2034 has served as a primary testbed for predictive modeling {cite:wang2005}. "
            "The cohort profiles 286 lymph-node-negative primary breast tumors from patients who received no adjuvant systemic therapy on Affymetrix HG-U133A microarrays {cite:wang2005}.",
        ),
        (
            "P",
            "Machine learning (ML) pipelines apply Random Forest (RF), radial basis function Support Vector Machines (RBF-SVM), penalized regression, and neural networks to microarray cohorts and frequently report high discrimination. "
            "For example, Albaradei et al. {cite:albaradei2021} pooled five GEO cohorts including GSE2034 and selected differentially expressed genes via ImaGEO across 370 tumors. "
            "On an 80/20 split (296 train, 74 validation), their classifier achieved ROC-AUCs of 0.921 internally and 0.858 on TCGA data. "
            "By contrast, Zhou and Liu {cite:zhou2014} trained a Dysregulated Pathway Based prediction Model (DPBM) on pooled external cohorts (GSE12276, GSE2603, and NKI295). "
            "When evaluated independently on GSE2034, DPBM achieved an AUC of 0.61 compared with 0.60 for comparator SVM classifiers (Table 3 of {cite:zhou2014}). "
            "Random gene sets also frequently match published signatures in breast cancer outcome prediction {cite:venet2011}.",
        ),
        (
            "P",
            "Sample-constrained transcriptomics (p = 22,283 probes; n = 69 bone events in GSE2034) amplifies selection bias and ranking instability. "
            "Analysis of variance (ANOVA) or differential-expression screening across all samples prior to data partitioning leaks test labels into the feature set and inflates cross-validated AUC upward {cite:simon2003,varma2006,kapoor2023}. "
            "Sample perturbations also reorder top feature lists because hundreds of transcripts share narrow correlations with outcome {cite:eindor2006}. "
            "Multivariate ensembles are also rarely benchmarked against single-gene comparators trained on identical folds. "
            "If a 22,283-probe ensemble shows no gain over one in-fold transcript, the extra parameters fit fold noise.",
        ),
        (
            "P",
            "We audited Elastic-Net logistic regression, RF, and RBF-SVM on GSE2034 under a 15-fold repeated nested cross-validation design. "
            "Comparators were an unbiased in-fold single probe and a literature CD44 baseline tested via the Nadeau–Bengio corrected t-test. "
            "We also examined ER+ subgroup retraining, in-fold Youden threshold calibration, cross-seed and sample-size feature stability via Jaccard similarity (J) and Shapley Additive Explanations (SHAP), synthetic Gaussian noise leakage, a five-cohort re-run of the Albaradei et al. {cite:albaradei2021} pipeline, and Fine–Gray competing-risks time-to-bone-relapse regression. "
            "From organ-specific relapse annotations compiled by Harrell et al. {cite:harrell2012}, we froze GSE2034 models and pre-registered published bone-relapse gene sets to test external discrimination, probability calibration, and decision-curve net benefit in non-overlapping Erasmus MC (GSE12276) and deduplicated Memorial Sloan Kettering Cancer Center (MSKCC; GSE2603) cohorts.",
        ),
        (
            "P",
            "To our knowledge, no earlier study of bone relapse prediction on GSE2034 has combined these checks. "
            "The study makes four contributions. First, it tests frozen GSE2034-trained classifiers and untrained published bone-relapse signatures across two external cohorts after an explicit patient-overlap audit. "
            "External discrimination is paired with probability calibration and decision-curve net benefit. "
            "Second, it quantifies pre-split screening and oversampling leakage on GSE2034 and matched Gaussian noise. "
            "We also re-run the pooled five-cohort Albaradei et al. {cite:albaradei2021} workflow before versus strictly inside training splits. "
            "Third, it benchmarks every multi-gene model against an in-fold single probe across 50%–100% discovery sample fractions and under Fine–Gray competing-risks survival. "
            "Fourth, it packages the evaluation protocol as a pip-installable Python tool (microarray-leakage-audit) alongside all out-of-fold predictions and verification scripts.",
        ),
        ("H1", "2. Materials and methods"),
        ("H2", "2.1. Discovery cohort curation and ethics statement"),
        (
            "P",
            "Expression profiles and clinical annotations came from NCBI GEO accession GSE2034 (Affymetrix HG-U133A, GPL96, 22,283 probes; 286 lymph-node-negative primary tumors without adjuvant systemic therapy) {cite:wang2005}. "
            "Because all datasets are public and de-identified, institutional review board approval and informed consent were not required. "
            "Raw MAS5 intensities from the series matrix underwent log2(x + 1) transformation, clinical metadata came from the GEO SOFT file, and arrays were linked cleanly by GSM accession.",
        ),
        (
            "P",
            "The public GSE2034 web summary contains a metadata mismatch. Its final column reads 'Brain relapses (1=yes, 0=no)' with 10 events, whereas the series matrix characteristics field (!Sample_characteristics_ch1 = bone relapses: 1/0) records all 69 bone recurrences. "
            "Across all 286 patients, 179 stayed distant relapse-free (median follow-up 104 months; range 50–171), 69 developed bone relapse (median 27 months), and 38 developed non-bone metastasis (median 29 months). "
            "Our primary contrast paired the 69 bone cases against the 179 relapse-free controls (N = 248). "
            "Because non-bone metastases are competing events, a secondary sensitivity analysis retained all 217 non-bone patients as controls (N = 286). "
            "To isolate hormone-receptor effects, we retrained and evaluated all pipelines from scratch within ER+ tumors (N = 186; 57 bone relapses, 129 controls).",
        ),
        ("H2", "2.2. Repeated nested cross-validation and model specifications"),
        (
            "P",
            "All modeling and validation pipelines adhered to the TRIPOD+AI reporting guideline {cite:collins2024}. "
            "Three random seeds (42, 123, 456) generated 15 stratified five-fold outer splits (n_train = 198–199, n_test = 49–50 in primary runs; n_train = 148–149, n_test = 37–38 in ER+ runs). "
            "Inner five-fold validation tuned ROC-AUC hyperparameters. In-fold pipelines applied StandardScaler variance normalization, ANOVA F-test probe filtering (SelectKBest, k in {50, 200}), and inverse-frequency class weights (~1:2.6) strictly inside training partitions so outer test folds remained isolated.",
        ),
        (
            "P",
            "Three scikit-learn {cite:pedregosa2011} classifiers were evaluated: Elastic-Net logistic regression (SAGA solver, L1 ratio 0.5, balanced weights, C in {0.01, 0.1, 1.0}), Random Forest (100 trees, balanced subsample weights, leaf size ≥ 3, depth in {5, None}), and RBF-SVM (balanced weights, Platt scaling, C in {0.1, 1.0, 10.0}). "
            "Evaluation metrics were computed at the default 0.50 cutoff and at an inner Youden threshold t* (J_Youden = sensitivity + specificity - 1) {cite:youden1950} across N = 248 and ER+ N = 186 without using test-fold labels.",
        ),
        ("H2", "2.3. Single-feature baselines and statistical testing"),
        (
            "P",
            "Because whole-cohort candidate selection introduces bias, our primary comparator selected the single probe with the highest training-fold ANOVA F-statistic (SelectKBest, k = 1) and fit balanced logistic regression. "
            "On identical outer splits, we tested clinical ER status alone, an 8-probe CD44 mean z-score, all eight CD44 probes (omitting RACGAP1 probe 222077_s_at), and ER plus CD44. "
            "The canonical CD44 set comprised probes 204489_s_at, 204490_s_at, 209835_x_at, 210916_s_at, 212014_x_at, 212063_at, 216056_at, and 217523_at. "
            "Pairwise comparisons used the Nadeau–Bengio {cite:nadeau2003} corrected resampled t-test (K = 15, n_train = 198–199, n_test = 49–50, df = 14; ER+ n_test = 37–38). "
            "Global above-chance signal was tested with 100 label permutations on seed 42 via the Phipson–Smyth estimator p = (b + 1)/(m + 1) {cite:phipson2010}.",
        ),
        ("H2", "2.4. Feature stability, learning curves, leakage benchmarks, and software package"),
        (
            "P",
            "Out-of-fold permutation importance (5 shuffles per selected probe; drop in test AUC) quantified RF feature weights across all 15 splits, supplemented by TreeSHAP attributions {cite:lundberg2020} on seed 42. "
            "Cross-seed overlap among top-20 RF probes was measured by pairwise Jaccard similarity J(A, B) = |A ∩ B| / |A ∪ B|. "
            "To test sample-size scaling, stratified subsamples spanning 50% to 100% of primary GSE2034 (N = 124 to 248) were evaluated across seeds 42, 123, and 456. "
            "Selection leakage was measured by comparing strict in-fold screening against global pre-screening (k in {50, 200} across all 248 samples) on real expression data and across 10 synthetic N(0, 1) noise matrices (248 × 22,283; 50 outer evaluations per model). "
            "We also re-ran the five-cohort integration of Albaradei et al. {cite:albaradei2021} across GSE103357, GSE137842, GSE2034, GSE32269, and GSE43332 (9,445 shared HGNC symbols; N = 362 post-QC and N = 370 unfiltered) over 20 stratified 80/20 splits (seeds 0–19). "
            "For their two-hidden-layer neural network (12 and 8 ReLU units), RF, and RBF-SVM, we compared pre-split cross-study standardization, pooled t-test top-34 selection (plus their 33/34 common Table 5 hub genes), and k-nearest-neighbor Synthetic Minority Over-sampling Technique (SMOTE, k = 5) {cite:chawla2002} against strict inside-training preprocessing (Supplementary Tables S13a and S13b). "
            "The full audit workflow is distributed as an installable Python package (microarray-leakage-audit; CLI command leakage-audit) at https://github.com/vishukh767/bone-relapse-gse2034.",
        ),
        ("H2", "2.5. External validation cohorts, published signatures, and calibration"),
        (
            "P",
            "Raw GEO metadata for GSE12276 {cite:bos2009} pool non-brain metastases into an undifferentiated 'other' label. "
            "Harrell et al. {cite:harrell2012} compiled organ-specific first relapse annotations across 855 primary tumors, referenced as Supplemental Table 2 in their text and archived on worksheet 'Supplemental Table 3' of their published workbook (https://doi.org/10.1007/s10549-011-1619-7). "
            "Those annotations enabled external testing on GSE12276 (EMC192, N = 192; https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276) and GSE2603 (MSK82, 82 primary tumors before deduplication; https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2603). "
            "In GSE2034, Harrell et al. record 191 distant-relapse-free patients (Any relapse = 0) and 26 non-bone relapses, whereas GEO discovery metadata list 179 relapse-free controls and 38 non-bone relapses. "
            "Twelve non-bone GEO relapses are coded as Any relapse = 0 in Harrell's table, while both sources agree on all 69 bone relapses. "
            "Discovery analyses therefore use GEO's GSE2034 endpoints, whereas external validation uses Harrell's organ-specific definitions cross-checked against GEO in GSE2603. "
            "Both analyses contrast bone relapse against distant relapse-free patients in primary runs and retain other-site relapses in secondary sensitivity runs. "
            "All 19 distant-relapse-free (Any relapse = 0) tumors in EMC192 carry local recurrence annotations in GEO. "
            "For NKI295 (295 tumors on an Agilent 25k two-color array; 53 bone relapses, 31 other-site, 211 relapse-free; 225 ER+, 191 LN−, 104 LN+), we retrieved expression profiles from Bioconductor breastCancerNKI v1.42.0 (295/295 matched to Harrell Supplemental Table 3) and evaluated cross-platform transfer across 9,266 unambiguous HGNC gene symbols shared with GPL96 (multi-probe collapse by unweighted mean; pre-specified prior to evaluation; Supplementary Tables S17a–c).",
        ),
        (
            "P",
            "Nodal status and systemic therapy differed markedly across the three Affymetrix cohorts (Supplementary Table S9a). "
            "All 286 GSE2034 tumors were lymph-node-negative and untreated with adjuvant therapy {cite:wang2005}, and GEO omits nodal status for GSE12276 while Harrell codes all 192 EMC192 tumors as node-negative (46 chemotherapy, 36 endocrine therapy). "
            "By contrast, 54 of 82 primary GSE2603 tumors (65.9%) were lymph-node-positive (25 chemotherapy, 10 endocrine therapy). "
            "Because GSE2034 and GSE12276 both originated at Erasmus MC, we audited sample overlap across all 204 raw GSE12276 arrays via normalized CEL identifiers, survival times, and rank-1 cross-platform expression correlations across 22,277 shared probes. "
            "Eleven overlapping Erasmus MC patients were identified in raw GEO GSE12276 (r_z = 0.384–0.540); all 11 duplicates plus GSM308390 had already been excluded from Harrell's EMC192 cohort, leaving zero patient overlap (Supplementary Table S9b).",
        ),
        (
            "P",
            "In GSE2603 {cite:minn2005}, removing 22 MDA-MB-231 cell-line arrays and 17 tumors lacking follow-up yielded 82 primary tumors. "
            "GEO ('bm event', 'path er status') matched Harrell et al. on all 82 tumors for bone relapse (14 positive, 68 negative) and ER status (46 ER+, 36 ER−), while three non-bone cases (GSM50062, GSM50100, GSM50102) had met event = 1 in GEO versus Any relapse = 0 in Harrell (Supplementary Table S9c). "
            "Three node-positive clinical pairs in GSE2603 shared identical age, tumor size, nodal count, ER status, and follow-up time: B114-T/B95-T (GSM50035, GSM50103), B85-T/B86-T (GSM50086, GSM50087), and B104-T/B105-T (GSM50074, GSM50075; discordant progesterone receptor status). "
            "Across all 3,321 cohort pairs, low-to-moderate correlations (raw r = 0.8834–0.8857; z-score r = 0.1058–0.2164 vs. cohort max 0.5861) and discordant PAM50 subtypes on two pairs (Her2/LumB and LumA/Claudin-low) ruled out array re-hybridization (Supplementary Table S9d). "
            "To eliminate potential patient-level pseudoreplication, we excluded the second array of each pair (GSM50103, GSM50087, GSM50075) before z-scoring, leaving N = 79 unique primary tumors (51 of 79 [64.6%] node-positive; 14 bone relapses, 53 GEO relapse-free controls), and ran sensitivity checks keeping alternate pair members and all 82 arrays.",
        ),
        (
            "P",
            "External validation followed a fixed, non-iterative protocol. Raw MAS5 intensities from GSE12276 and deduplicated GSE2603 (N = 79) were log2(x + 1)-transformed and standardized probe-wise within each cohort (mean 0, SD 1). "
            "Next, an untrained CD44 score multiplied the within-cohort 8-probe mean z-score by -1 so lower CD44 indicated higher risk (direction fixed from GSE2034). "
            "Elastic-Net, RF, RBF-SVM, and the single-probe selector (k = 1) were fit once on primary GSE2034 (N = 248 across 22,277 shared probes; inner 5-fold CV only) and frozen. "
            "ER+ subsets were scored using both ER+-retrained (N = 186) and full-cohort frozen pipelines, and 95% confidence intervals (CIs) were estimated with DeLong's nonparametric method {cite:delong1988,sun2014} and 2,000 stratified bootstraps. "
            "Under an identical pre-registered within-cohort signed mean z-score rule, we scored three published gene sets: the 15-gene signature of Savci-Heijink et al. (PMC4819548; 3 up, 12 down) {cite:savci2016}, the 11 core >4-fold overexpressed bone-metastasis genes from Figure 3C of Kang et al. (2003; 16 U133A probes, all +1; aliases CTGF/CCN2 and PRG1/SRGN) {cite:kang2003}, and the 423-gene Smid et al. (2008) MSigDB companion panel {cite:smid2008}. "
            "Each signature was compared against single-probe CD44 via two-sided paired DeLong tests (Supplementary Tables S11a–c and S12). "
            "Closed journal paywalls blocked public retrieval of per-gene directional weights for the Smid et al. (2006) 69-gene panel {cite:smid2006}, and the legacy 102-gene Kang et al. (2003) supplement was not bundled with the article PDF. "
            "Enrichr GeneSigDB retained 82 undirected symbols for Smid 2006, and no incomplete proxy sets were fabricated. "
            "For probabilistic frozen models on GSE12276 (Primary N = 121; Secondary N = 192), we computed Brier scores, logistic calibration-in-the-large (α), calibration slope (β), and quantile-binned expected calibration error (ECE; 5 primary and 10 secondary bins). "
            "Clinical utility across threshold probabilities p_t = 0.05–0.95 was evaluated with Vickers–Elkin decision-curve net benefit {cite:vickers2006}.",
        ),
        ("H2", "2.6. Competing-risks time-to-bone-relapse analysis"),
        (
            "P",
            "Distant non-bone recurrences preclude observing primary skeletal relapse as a first event. "
            "We therefore fit Fine–Gray subdistribution hazard models {cite:fine1999} with bone relapse as the primary event (E = 1), non-bone distant metastasis as a competing risk (E = 2), and relapse-free follow-up as right-censored (E = 0). "
            "Cumulative incidence functions (CIFs) were estimated nonparametrically via the Aalen–Johansen estimator and compared with Gray's test. "
            "Prognostic concordance under competing risks was measured by Wolbers inverse-probability-of-censoring-weighted (IPCW) C-index {cite:wolbers2014} overall and at 60 and 120 months across 1,000 bootstrap resamples. "
            "On discovery GSE2034 (N = 286: 69 bone, 38 competing non-bone, 179 censored), multivariate classifiers and an in-fold top-50 L2 Fine–Gray model were scored out-of-fold across seeds 42, 123, and 456. "
            "Frozen external scores were evaluated identically on GSE12276 (N = 192, plus N = 184 excluding MFS = 0) and deduplicated GSE2603 (N = 79).",
        ),
        ("H1", "3. Results"),
        ("H2", "3.1. Nested cross-validation performance and permutation null tests"),
        (
            "P",
            "Multivariate models stayed below 0.70 ROC-AUC (Table 1; Figure 1A; Supplementary Table S1). "
            "RF achieved a mean AUC of 0.695 ± 0.062 (pooled 0.692), Elastic-Net 0.680 ± 0.035 (pooled 0.677), and RBF-SVM 0.665 ± 0.044 (pooled 0.659). "
            "At the 0.50 cutoff, sensitivity remained low for RF (0.320 ± 0.106) and RBF-SVM (0.348 ± 0.107), while balanced accuracy spanned 0.585–0.601. "
            "In-fold Youden cutoffs t* lifted RF sensitivity to 0.755 ± 0.122 (t* = 0.258 ± 0.044) and Elastic-Net sensitivity to 0.647 ± 0.097 (t* = 0.349 ± 0.107). "
            "RBF-SVM reached 0.649 ± 0.183 at t* = 0.219 ± 0.091, while specificity across architectures ranged from 0.522 to 0.597 (Supplementary Table S5a). "
            "A secondary contrast retaining all 217 non-bone controls (N = 286) lowered AUCs to 0.678 ± 0.070 (RF), 0.655 ± 0.064 (Elastic-Net), and 0.653 ± 0.076 (RBF-SVM). "
            "Across 100 label permutations on seed 42, null AUCs centered near 0.50 (Elastic-Net 0.503 ± 0.049; RF 0.494 ± 0.060; RBF-SVM 0.498 ± 0.060). "
            "Seed-42 real AUCs exceeded all 100 shuffles for RF (0.725; p < 0.01, exact p = 0.0099) and RBF-SVM (0.702; p < 0.01, exact p = 0.0099). "
            "Elastic-Net exceeded 99 of 100 shuffles (0.692; exact p = 0.0198).",
        ),
        ("H2", "3.2. Comparison against in-fold single-probe and CD44 baselines"),
        (
            "P",
            f"High-dimensional models gave comparable discrimination to single-gene baselines across identical splits (Table 2; Figure 1C; Supplementary Tables S2–S3). "
            f"The unbiased in-fold single-probe selector achieved a mean AUC of {infold_row['auc_mean']:.3f} ± {infold_row['auc_sd']:.3f} and balanced accuracy of {infold_row['bacc_mean']:.3f} ± {infold_row['bacc_sd']:.3f}. "
            f"It chose a CD44 probe in 9 of 15 training folds (209835_x_at in 7 folds; 212014_x_at in 2). "
            f"Under the Nadeau–Bengio t-test, RF did not differ significantly from the in-fold single probe (mean difference +0.0681; t = {nb_rf_inf['t_stat']:.3f}, p = {nb_rf_inf['p_val']:.3f}) or Elastic-Net vs. single probe (+0.0536; t = {nb_lr_inf['t_stat']:.3f}, p = {nb_lr_inf['p_val']:.3f}). "
            f"The literature CD44 mean z-score reached AUC {cd44_row['auc_mean']:.3f} ± {cd44_row['auc_sd']:.3f} and balanced accuracy {cd44_row['bacc_mean']:.3f} ± {cd44_row['bacc_sd']:.3f} (RF comparison: t = {nb_rf_cd44['t_stat']:.3f}, p = {nb_rf_cd44['p_val']:.3f}). "
            f"Neither eight CD44 probes (p = 0.979) nor clinical ER plus CD44 (p = 0.950) differed significantly from RF, though statistical power across 15 folds remains limited.",
        ),
        ("H2", "3.3. ER-positive subgroup analysis and subgroup calibration"),
        (
            "P",
            "Within ER+ tumors alone (N = 186; 57 bone events, 129 controls; Supplementary Table S5b), all four pipelines were retrained from scratch across 15 repeated nested splits (n_train = 148–149, n_test = 37–38). "
            "Retrained multivariate AUCs fell to 0.663 ± 0.102 for RF, 0.635 ± 0.091 for RBF-SVM, and 0.619 ± 0.088 for Elastic-Net. "
            "By contrast, univariate CD44 reached AUC 0.724 ± 0.105 (balanced accuracy 0.654 ± 0.095), with lower expression in bone-relapse cases (mean log2 8.873 vs. 9.437). "
            "Under the ER+ Nadeau–Bengio t-test (df = 14; Supplementary Table S3), CD44 exceeded Elastic-Net (t = 2.330, p = 0.035) and RBF-SVM (t = 2.581, p = 0.022). "
            "However, its difference against RF was not statistically significant (t = 1.438, p = 0.172). "
            "Subgroup cutoffs (mean t* = 0.236–0.368) lifted sensitivity from 0.320 ± 0.154 to 0.602 ± 0.207 (RF) and 0.404 ± 0.164 to 0.581 ± 0.176 (Elastic-Net), while RBF-SVM rose from 0.316 ± 0.143 to 0.613 ± 0.188.",
        ),
        ("H2", "3.4. Feature ranking instability, learning curves, and selection bias"),
        (
            "P",
            "Top-20 RF permutation rankings shifted sharply across random seeds (Figure 1D; Supplementary Tables S4 and S6). "
            "Pairwise probe overlap was 3/20 (seeds 42 vs. 123; J = 0.081), 3/20 (42 vs. 456; J = 0.081), and 6/20 (123 vs. 456; J = 0.176). "
            "These pairings gave a mean overlap of 4.0/20 (J = 0.113). Only 209831_x_at (DNASE2) and 203429_s_at (SUCO) appeared in all three top-20 lists. "
            "Four CD44 probes ranked in the seed-42 TreeSHAP top 20 (Figure 2). By contrast, osteoprotegerin (TNFRSF11B, 204933_s_at) survived screening in 4/15 folds (mean AUC drop 0.00073).",
        ),
        (
            "P",
            f"ANOVA screening across all 248 patients prior to cross-validation inflated real AUCs to {lk50_min:.3f}–{lk50_max:.3f} (k = 50) and {lk200_min:.3f}–{lk200_max:.3f} (k = 200; Figure 1B; Supplementary Table S7). "
            f"Synthetic N(0, 1) noise showed the same leakage jump. Strict in-fold screening across 10 independent noise draws stayed near 0.50 (50 folds per model: Elastic-Net {nk_in['logreg_mean']:.3f} ± {nk_in['logreg_sd']:.3f}; RF {nk_in['rf_mean']:.3f} ± {nk_in['rf_sd']:.3f}; RBF-SVM {nk_in['svm_mean']:.3f} ± {nk_in['svm_sd']:.3f}). "
            f"Global pre-selection of 50 noise probes inflated AUCs to {nk_gl['logreg_mean']:.3f} ± {nk_gl['logreg_sd']:.3f} (Elastic-Net), {nk_gl['rf_mean']:.3f} ± {nk_gl['rf_sd']:.3f} (RF), and {nk_gl['svm_mean']:.3f} ± {nk_gl['svm_sd']:.3f} (RBF-SVM).",
        ),
        (
            "P",
            f"Across the 50%–100% learning curve on primary GSE2034 (N = 124 to 248; Figure 5; Supplementary Tables S15a and S15b), nested CV discrimination plateaued early (RF {lc_rf_50['auc_mean']:.3f} ± {lc_rf_50['auc_sd']:.3f} at 50% vs. {lc_rf_100['auc_mean']:.3f} ± {lc_rf_100['auc_sd']:.3f} at 100%). "
            f"By contrast, 5-fold-averaged top-20 RF Jaccard similarity rose only from {s15b.loc[0.5, 'j_mean']:.3f} (0.67/20 shared probes) to {s15b.loc[1.0, 'j_mean']:.3f} (3.00/20 shared probes). "
            f"Re-running the five-cohort Albaradei et al. {{cite:albaradei2021}} pipeline across 20 stratified 80/20 splits (N = 362; Supplementary Tables S13a and S13b) reproduced their 0.921 regime when standardization, top-34 filtering, and SMOTE preceded splitting. "
            f"Under that leaky configuration, neural-network AUC reached {alb_a1_pre.loc['MLP_DNN', 'auc_mean']:.4f} ± {alb_a1_pre.loc['MLP_DNN', 'auc_sd']:.4f} (RBF-SVM {alb_a1_pre.loc['RBF_SVM', 'auc_mean']:.4f} ± {alb_a1_pre.loc['RBF_SVM', 'auc_sd']:.4f}; fixed 33/34 Table 5 genes {alb_a2_pre.loc['MLP_DNN', 'auc_mean']:.4f}). "
            f"Confining SMOTE inside training splits dropped neural-network AUC to {alb_a1_in.loc['MLP_DNN', 'auc_mean']:.4f} ± {alb_a1_in.loc['MLP_DNN', 'auc_sd']:.4f} ({alb_a2_in.loc['MLP_DNN', 'auc_mean']:.4f} on Table 5 genes). "
            f"Restricting standardization and top-34 selection strictly inside training folds further reduced neural-network AUC to {alb_b.loc['MLP_DNN', 'auc_mean']:.4f} ± {alb_b.loc['MLP_DNN', 'auc_sd']:.4f} (RF {alb_b.loc['RF', 'auc_mean']:.4f}; RBF-SVM {alb_b.loc['RBF_SVM', 'auc_mean']:.4f}). "
            f"Total leakage inflation equaled +{alb_a1_pre.loc['MLP_DNN', 'leakage_delta_vs_clean']:.4f} AUC (+{alb_s2_a1['leakage_delta_vs_clean']:.4f} on unfiltered N = 370). "
            f"Auditing the five GEO series matrices also uncovered a 362 versus 370 sample-count mismatch, a swapped 22/29 versus 29/22 class count in GSE32269, a 145 versus 14 pre-QC typo in GSE43332, and absence of Table 5 gene PSMA7 on GPL6947.",
        ),
        ("H2", "3.5. External validation, published signatures, and calibration"),
        (
            "P",
            f"When fit on all primary GSE2034 tumors (22,277 shared probes), inner CV selected k = 200 probes for RF, Elastic-Net, and RBF-SVM. "
            f"On both full (N = 248) and ER+ (N = 186) cohorts, the single-probe baseline chose CD44 probe 209835_x_at. "
            f"In non-overlapping Erasmus MC GSE12276 primary contrasts (102 bone relapses vs. 19 local-only controls; Table 3; Figure 3A), discrimination partly replicated for frozen RF ({ext_12p.loc['RF', 'auc_ci_str']}), RBF-SVM ({ext_12p.loc['SVM', 'auc_ci_str']}), single-probe CD44 ({ext_12p.loc['InFoldSingle', 'auc_ci_str']}), and untrained CD44 ({ext_12p.loc['CD44_mean', 'auc_ci_str']}). "
            f"By contrast, Elastic-Net did not replicate ({ext_12p.loc['LogReg', 'auc_ci_str']}, CI spanning 0.50). "
            f"When all 90 non-bone patients served as controls (N = 192; Figure 3B), AUCs compressed to {ext_12s['auc'].min():.3f}–{ext_12s['auc'].max():.3f} across comparators (RF {ext_12s.loc['RF', 'auc_ci_str']}; single-probe CD44 {ext_12s.loc['InFoldSingle', 'auc_ci_str']}).",
        ),
        (
            "P",
            f"On the deduplicated MSKCC cohort GSE2603 (N = 79; 14 bone relapses vs. 53 GEO relapse-free controls), no model generalized above chance (Table 3; Figure 3). "
            f"Frozen multivariate AUCs were {ext_26p.loc['SVM', 'auc_ci_str']} for RBF-SVM, {ext_26p.loc['LogReg', 'auc_ci_str']} for Elastic-Net, and {ext_26p.loc['RF', 'auc_ci_str']} for RF. "
            f"Untrained CD44 ({ext_26p.loc['CD44_mean', 'auc_ci_str']}) and single-probe CD44 ({ext_26p.loc['InFoldSingle', 'auc_ci_str']}) stayed below 0.50 as well. "
            f"Harrell Any = 0 controls (14 vs. 56; {ext_26h['auc'].min():.3f}–{ext_26h['auc'].max():.3f}), alternate pair selection ({ext_26alt['auc'].min():.3f}–{ext_26alt['auc'].max():.3f}), all 82 arrays ({ext_26all['auc'].min():.3f}–{ext_26all['auc'].max():.3f}), and all 65 non-bone controls ({ext_26s['auc'].min():.3f}–{ext_26s['auc'].max():.3f}) gave concordant null results (Supplementary Table S10a). "
            f"Within GSE12276 ER+ patients (74 vs. 11), full-cohort frozen RF scored {ext_12er_fc.loc['RF', 'auc_ci_str']} and CD44 {ext_12er_fc.loc['CD44_mean', 'auc_ci_str']}, while ER+-retrained pipelines scored {ext_12er_tr['auc'].min():.3f}–{ext_12er_tr['auc'].max():.3f}. "
            f"Within deduplicated GSE2603 ER+ patients (9 vs. 31), all pipelines remained between {ext_26er['auc'].min():.3f} and {ext_26er['auc'].max():.3f} (Supplementary Table S10b).",
        ),
        (
            "P",
            f"Pre-registered published bone-relapse gene sets followed a similar external pattern (Supplementary Tables S11a–c and S12). "
            f"In our cohort-inclusion audit, GSE2034 contained 107 distant relapses (69 bone, 38 non-bone), matching the 107-patient design of Smid et al. (2006) {{cite:smid2006}}, while EMC192 retained zero overlapping GSE2034 tumors. "
            f"The untrained 15-gene signature of Savci-Heijink et al. (PMC4819548; 14/15 mapped on GPL570, 13/15 on GPL96) {{cite:savci2016}} achieved {pmc_12p['auc_ci_str']} on GSE12276 primary contrasts (DeLong p = {pmc_12p['delong_p_vs_single_probe']:.3f} vs. single-probe CD44). "
            f"On GSE12276 all-control contrasts, where the signature had originally been derived against non-bone metastases, it reached {pmc_12s['auc_ci_str']} (+{pmc_12s['delta_vs_single_probe']:.3f} over single-probe CD44, p = {pmc_12s['delong_p_vs_single_probe']:.3f}). "
            f"On independent GSE2603, its discrimination fell to {pmc_26p['auc_ci_str']} (primary) and {pmc_26s['auc_ci_str']} (secondary). "
            f"The 423-gene Smid et al. (2008) MSigDB companion panel {{cite:smid2008}} scored {sm08_12p['auc_ci_str']} (primary) and {sm08_12s['auc_ci_str']} (secondary) on GSE12276, and {sm08_26p['auc_ci_str']} on primary GSE2603. "
            f"The 11-gene Kang et al. (2003) Figure 3C program (11/11 genes mapped on both platforms) {{cite:kang2003}} showed the reverse institutional pattern. "
            f"On Erasmus MC GSE12276, it fell below chance at {kang_12p['auc_ci_str']} (primary; DeLong p = {kang_12p['delong_p_vs_single_probe']:.3f} vs. single-probe CD44) and {kang_12s['auc_ci_str']} (secondary; p = {kang_12s['delong_p_vs_single_probe']:.3f} worse than single-probe CD44). "
            f"On MSKCC GSE2603, however, it reached {kang_26p['auc_ci_str']} on primary contrasts (p = {kang_26p['delong_p_vs_single_probe']:.3f} over single-probe CD44; p = {kang_26p['delong_p_vs_cd44_mean']:.3f} over CD44 mean) and {kang_26s['auc_ci_str']} on secondary contrasts (p = {kang_26s['delong_p_vs_single_probe']:.3f}). "
            f"Probability calibration on GSE12276 showed strong under-prediction due to prevalence shift from discovery GSE2034 (27.8% bone relapse) to GSE12276 (84.3% primary; 53.1% secondary; Figure 4A–B; Supplementary Table S14a). "
            f"Mean predicted probabilities spanned {cal_p['pred_mean'].min():.3f}–{cal_p['pred_mean'].max():.3f} on primary contrasts (α = +{cal_p['cal_intercept_alpha'].min():.2f} to +{cal_p['cal_intercept_alpha'].max():.2f}; ECE {cal_p['ece'].min():.3f}–{cal_p['ece'].max():.3f}) and {cal_s['pred_mean'].min():.3f}–{cal_s['pred_mean'].max():.3f} on secondary contrasts (single-probe CD44 Brier {cal_s.loc['InFoldSingle', 'brier_score']:.3f}, ECE {cal_s.loc['InFoldSingle', 'ece']:.3f}). "
            f"Decision-curve net benefit on primary GSE12276 remained below Treat-All across p_t = 0.20–0.80. "
            f"On secondary GSE12276, only RBF-SVM at p_t = 0.50 (+{dca_s50.loc['SVM', 'net_benefit']:.3f} vs. Treat-All +{dca_s50.loc['SVM', 'treat_all_nb']:.3f}) and single-probe CD44 at p_t = 0.60 (+0.036 vs. 0.000) exceeded default strategies (Figure 4C–D; Supplementary Table S14b).",
        ),
        (
            "P",
            "In a third, cross-platform validation cohort from an independent institution (NKI295, Agilent 25k array; 295/295 matched to Harrell Supplemental Table 3 across 9,266 unambiguous shared HGNC symbols; Supplementary Tables S17a–c), frozen GSE2034 multivariate models retained moderate discrimination on primary contrasts (53 bone relapses vs. 211 relapse-free controls): RF 0.633 (0.549–0.718), RBF-SVM 0.625 (0.541–0.709), and Elastic-Net 0.604 (0.519–0.688), with ER+-retrained RF reaching 0.708 (0.622–0.795; 40 vs. 169). "
            "By contrast, untrained CD44 and the single-gene CD44 baseline did not exceed chance on NKI295 (0.538, 95% CI 0.449–0.627), and all three pre-specified published signatures spanned chance on primary contrasts (PMC4819548 0.450 [0.370–0.530], 11/15 mapped; Smid 2008 companion 0.525 [0.438–0.611], 326/423 mapped; Kang 2003 Fig. 3C 0.455 [0.366–0.544], 11/11 mapped). "
            "Finally, replacing cohort z-scores with within-sample fractional rank normalization on deduplicated GSE2603 (Supplementary Table S18) left every 95% confidence interval spanning 0.50 (RF 0.557 [0.397–0.716]; Elastic-Net 0.608 [0.454–0.762]; RBF-SVM 0.472 [0.325–0.619]; CD44 mean 0.387 [0.217–0.557]; Kang 2003 Fig. 3C 0.605 [0.422–0.789]), confirming that null replication in GSE2603 is not solely an artifact of cohort z-scoring.",
        ),
        ("H2", "3.6. Competing-risks time-to-bone-relapse analysis"),
        (
            "P",
            f"Fine–Gray competing-risks regression across all 286 GSE2034 patients (69 bone events, 38 competing non-bone metastases, 179 censored) corroborated the binary nested-CV findings (Figure 6; Supplementary Table S16a). "
            f"Lower bulk CD44 expression was associated with higher cumulative bone-relapse incidence (sHR {fg_cd44['shr']:.3f} per 1-SD decrease, 95% CI {fg_cd44['shr_ci_lo']:.3f}–{fg_cd44['shr_ci_hi']:.3f}, p = 1.14 × 10^-8; Wolbers IPCW C-index {fg_cd44['c_index_overall']:.3f}, 95% CI {fg_cd44['c_index_ci_lo']:.3f}–{fg_cd44['c_index_ci_hi']:.3f}). "
            f"At 120 months, bone-relapse cumulative incidence reached 35.2% vs. 13.6% below versus above median CD44 (Gray's p = 2.13 × 10^-5), while competing non-bone incidence trended oppositely (9.9% vs. 16.9%; p = 0.080). "
            f"Out-of-fold multi-gene competing-risks and binary scores did not surpass CD44 on GSE2034: top-50 L2 Fine–Gray reached IPCW C = {fg_ridge['c_index_overall']:.3f} ({fg_ridge['c_index_ci_lo']:.3f}–{fg_ridge['c_index_ci_hi']:.3f}), single probe {fg_inf['c_index_overall']:.3f}, RF {fg_rf['c_index_overall']:.3f}, Elastic-Net {fg_lr['c_index_overall']:.3f}, and RBF-SVM {fg_svm['c_index_overall']:.3f}. "
            f"Externally (Supplementary Table S16b), frozen scores yielded GSE12276 competing-risks C-indices of {fg_12.loc['RF', 'c_index_overall']:.3f} for RF (p = {fg_12.loc['RF', 'p_value']:.3f}), {fg_12.loc['InFoldSingle', 'c_index_overall']:.3f} for single-probe CD44 (p = {fg_12.loc['InFoldSingle', 'p_value']:.3f}), {fg_12.loc['CD44_mean', 'c_index_overall']:.3f} for CD44 mean (p = {fg_12.loc['CD44_mean', 'p_value']:.3f}), and {fg_12.loc['LogReg', 'c_index_overall']:.3f} for Elastic-Net (p = {fg_12.loc['LogReg', 'p_value']:.3f}). "
            f"On deduplicated GSE2603, competing-risks C-indices spanned {fg_26['c_index_overall'].min():.3f}–{fg_26['c_index_overall'].max():.3f} (all p ≥ 0.24).",
        ),
        ("H1", "4. Discussion"),
        (
            "P",
            f"GSE2034 bulk transcriptomics holds real but limited signal (permutation p ≤ 0.020; AUC {svm_auc_m}–{rf_auc_m}; Table 1). "
            "Osteotropic spread depends on marrow-niche survival and dormancy exit {cite:weilbaecher2011,kang2003}, and because whole-tumor biopsies average epithelial, immune, and stromal compartments, rare bone-tropic transcripts are attenuated in bulk RNA. "
            "At 1:2.6 case-control imbalance, the 0.50 cutoff pinned RF sensitivity at 0.320, whereas in-fold Youden calibration lifted sensitivity to 0.647–0.755 (t* = 0.219–0.349; Supplementary Table S5a) and reduced specificity to 0.522–0.597.",
        ),
        (
            "P",
            "Under the Nadeau–Bengio test, models trained on all 22,283 probes (with in-fold selection) did not differ significantly from single-gene baselines across 15 folds (p = 0.252 and p = 0.835; Table 2), though statistical power remains limited, and Fine–Gray competing-risks regression yielded the same ordering (CD44 IPCW C = 0.683 vs. OOF RF 0.659; Figure 6). "
            "In-fold selection picked CD44 in 9 of 15 splits (60%), and preclinical studies link CD44+CD24−/low tumor-initiating cells {cite:alhajj2003} and CD44-driven hyaluronan production to bone metastasis {cite:hiraga2013}. "
            "In our SHAP and subgroup results, lower bulk CD44 expression tracked higher bone relapse risk in all GSE2034 patients and in ER+ disease (AUC 0.724 ± 0.105). "
            "Because this inverse pattern persisted within ER+ tumors, ER subtype confounding is unlikely to fully explain it; instead, standard 3' probes aggregate CD44s and CD44v splice isoforms across mixed tumor and stromal cell populations. "
            "Because ER+ pipelines were retrained from scratch on fewer patients (N = 186; 57 events), their lower multivariate AUCs (0.619–0.663) may reflect both reduced training sample size and the removal of luminal-basal expression differences.",
        ),
        (
            "P",
            f"Feature rankings shifted sharply across splits, with 88.7% of top-20 RF probes turning over between seeds (J = 0.113). "
            f"Across 50%–100% subsamples, stability climbed only from J = {s15b.loc[0.5, 'j_mean']:.3f} at N = 124 to {s15b.loc[1.0, 'j_mean']:.3f} at N = 248 while AUC stayed flat near 0.68–0.70 (Figure 5). "
            "Ein-Dor et al. {cite:eindor2006} explained this regime: when sample sizes sit near 250, many transcripts share narrow correlation margins, so resampling reorders ranks without improving discrimination. "
            f"Global screening of 50 to 200 probes before cross-validation yielded AUCs of {lk50_min:.3f}–{lk200_max:.3f} on real data and up to {nk_max:.3f} on Gaussian noise {{cite:simon2003,varma2006,kapoor2023}}. "
            f"Our five-cohort re-run of Albaradei et al. {{cite:albaradei2021}} quantified this mechanism in a published pipeline. "
            f"Pre-split gene filtering, cross-study scaling, and pre-split SMOTE yielded a neural-network AUC of {alb_a1_pre.loc['MLP_DNN', 'auc_mean']:.3f} (RBF-SVM {alb_a1_pre.loc['RBF_SVM', 'auc_mean']:.3f}). "
            f"Restricting SMOTE inside training dropped AUC to {alb_a1_in.loc['MLP_DNN', 'auc_mean']:.3f}, and confining feature screening and scaling inside training splits reduced AUC to {alb_b.loc['MLP_DNN', 'auc_mean']:.3f} (+{alb_a1_pre.loc['MLP_DNN', 'leakage_delta_vs_clean']:.3f} inflation), below clean RF ({alb_b.loc['RF', 'auc_mean']:.3f}) and RBF-SVM ({alb_b.loc['RBF_SVM', 'auc_mean']:.3f}).",
        ),
        (
            "P",
            f"External validation confirmed both the boundaries of single-center generalization and the cross-cohort difficulty reported by Zhou and Liu (Table 3 of {{cite:zhou2014}}). "
            "Although raw GEO metadata for GSE12276 pooled non-brain metastases under an 'other' label, Harrell et al. {cite:harrell2012} curated site-specific relapse indicators across cohorts, and our audit confirmed zero patient overlap between GSE2034 and EMC192. "
            f"In that same-institution Erasmus MC cohort, discrimination partly replicated for frozen RF ({ext_12p.loc['RF', 'auc']:.3f}), single-probe CD44 ({ext_12p.loc['InFoldSingle', 'auc']:.3f}), and the untrained 15-gene Savci-Heijink signature ({pmc_12p['auc']:.3f} primary; {pmc_12s['auc']:.3f} all-control) {{cite:savci2016}}. "
            f"Elastic-Net ({ext_12p.loc['LogReg', 'auc']:.3f}) and the MDA-MB-231-derived Kang 11-gene program ({kang_12p['auc']:.3f} primary; {kang_12s['auc']:.3f} secondary) {{cite:kang2003}} did not replicate on GSE12276, and uncalibrated frozen probabilities under-predicted absolute risk under higher external prevalence (Figure 4). "
            f"In deduplicated MSKCC GSE2603 (N = 79), 200-probe frozen models ({ext_26p.loc['RF', 'auc']:.3f}–{ext_26p.loc['SVM', 'auc']:.3f}), Savci-Heijink ({pmc_26p['auc']:.3f}), Smid 2008 ({sm08_26p['auc']:.3f}), and CD44 ({ext_26p.loc['CD44_mean', 'auc']:.3f}) stayed at chance across binary and competing-risks metrics, whereas the MSKCC-derived Kang 11-gene program reached {kang_26p['auc']:.3f} ({kang_26p['delong_ci_lo']:.3f}–{kang_26p['delong_ci_hi']:.3f}). "
            "No single classifier or published signature generalized across both clinical centers. "
            "These findings carry four limitations. First, all 19 distant-relapse-free controls in EMC192 experienced local recurrences rather than remaining disease-free, and GSE12276 originates from Erasmus MC rather than an external center. "
            "Second, cohort clinical profiles differ: GSE2034 comprises untreated, node-negative tumors, whereas 51 of 79 deduplicated GSE2603 tumors (64.6%) were node-positive and a subset received systemic therapy. "
            "Third, GSE2603 includes only 14 bone relapses, so confidence intervals remain wide (0.19–0.89). "
            "Fourth, compute cost restricted 100-permutation null runs to seed 42, closed publisher paywalls blocked directional weights for Smid et al. (2006) {cite:smid2006} and the full 102-gene Kang et al. (2003) supplement {cite:kang2003}, and Frontiers/GUI dependencies required pooled t-test and Table 5 approximations in the Albaradei re-run.",
        ),
        ("H1", "5. Conclusion"),
        (
            "P",
            f"On GSE2034, multi-gene classifiers trained on all 22,283 probes achieved bone relapse discrimination (AUC {svm_auc_m}–{rf_auc_m}) that did not differ significantly from an in-fold single probe (p = 0.252) or CD44 (p = 0.835). "
            f"Fine–Gray competing-risks regression gave concordant results (CD44 C = {fg_cd44['c_index_overall']:.3f} vs. RF {fg_rf['c_index_overall']:.3f}). "
            f"Top-20 probe rankings remained unstable across seeds and 50%–100% sample fractions (J = {s15b.loc[0.5, 'j_mean']:.3f}–0.113). "
            f"Un-nested screening inflated real GSE2034 AUCs to {lk50_min:.3f}–{lk200_max:.3f} and Gaussian noise to {nk_min:.3f}–{nk_max:.3f}, while confining a pooled five-cohort pipeline strictly inside training splits lowered neural-network AUC from {alb_a1_pre.loc['MLP_DNN', 'auc_mean']:.3f} to {alb_b.loc['MLP_DNN', 'auc_mean']:.3f}. "
            f"Across external cohorts, Erasmus MC-trained classifiers and the 15-gene signature partly replicated in same-institution GSE12276 with marked prevalence-shift miscalibration but spanned chance in MSKCC GSE2603 ({ext_26p['auc'].min():.3f}–{ext_26p['auc'].max():.3f}), whereas the MSKCC-derived Kang 11-gene program showed the opposite split ({kang_26p['auc']:.3f} in GSE2603 vs. {kang_12p['auc']:.3f} in GSE12276). "
            "Our open-source microarray-leakage-audit Python package operationalizes in-fold selection, single-gene baselines, stability auditing, and noise-leakage checks for future transcriptomic studies.",
        ),
    ]

    for kind, raw_txt in sections:
        txt = cit.resolve(raw_txt)
        if kind == "H1":
            add_p(doc, txt, bold=True, ls=1.5, sb=12, sa=4, align=WD_ALIGN_PARAGRAPH.LEFT)
        elif kind == "H2":
            add_p(doc, txt, bold=True, italic=True, ls=1.5, sb=8, sa=4, align=WD_ALIGN_PARAGRAPH.LEFT)
        else:
            p = doc.add_paragraph()
            add_text_with_urls(p, txt, font_size=12)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.5
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(6)

    # References [1]..[N] strictly in first-appearance order
    add_p(doc, "References", bold=True, ls=1.5, sb=12, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    for idx, key in enumerate(cit.ordered_keys, start=1):
        ref_body, ref_url = REFERENCE_BANK[key]
        p_r = doc.add_paragraph()
        r_b = p_r.add_run(f"[{idx}] {ref_body}")
        set_run_tnr(r_b, font_size=11)
        add_hyperlink(p_r, ref_url, ref_url, font_size=11)
        p_r.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_r.paragraph_format.line_spacing = 1.5
        p_r.paragraph_format.space_before = Pt(0)
        p_r.paragraph_format.space_after = Pt(3)

    # Figure Legends (Figures 1-6) on separate page
    doc.add_page_break()
    add_p(doc, "Figure legends", bold=True, ls=1.5, sb=6, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    legends = [
        (
            "Figure 1. ",
            "Repeated nested cross-validation performance, selection bias benchmark, parsimonious baseline comparisons, and cross-seed feature stability on GSE2034 (N = 248). "
            "(A) Empirical step-function ROC curves from pooled out-of-fold predictions across 15 test splits for Random Forest, Elastic-Net logistic regression, and RBF-SVM against the chance diagonal. "
            "(B) Apparent 15-fold ROC-AUC under strict in-fold ANOVA F-test screening versus global pre-screening (k = 50 and k = 200 probes). "
            "(C) 15-fold ROC-AUC across 22,283-probe classifiers and parsimonious baselines (error bars denote ± 1 SD). "
            "(D) Shared probe counts and pairwise Jaccard similarity (J) among top-20 Random Forest permutation rankings across seeds 42, 123, and 456.",
            BASE_DIR / "figure1_composite_revised.png",
            Inches(6.3),
        ),
        (
            "Figure 2. ",
            "Out-of-fold TreeSHAP feature attribution beeswarm plot for the top 20 probes in the Random Forest model (seed 42). "
            "Each point shows one patient evaluated in a held-out fold, with SHAP impact on bone-relapse probability along the horizontal axis and z-score expression in color. "
            "Four CD44 probes (212014_x_at, 209835_x_at, 204490_s_at, 204489_s_at) fall in the top 20, with lower tumor expression (blue) linked to higher predicted bone-relapse probability.",
            BASE_DIR / "extracted_figure_2.png",
            Inches(6.0),
        ),
        (
            "Figure 3. ",
            "External validation of frozen GSE2034 pipelines and no-training CD44 baseline across non-overlapping GSE12276 (EMC192) and deduplicated GSE2603 (N = 79) cohorts. "
            "(A) Primary contrast (bone relapse vs. distant-relapse-free controls) comparing GSE2034 15-fold nested cross-validation (squares, mean ± 1 SD) with frozen external validation on GSE12276 (102 bone vs. 19 local-only controls) and deduplicated GSE2603 (14 bone vs. 53 GEO relapse-free controls; circles show point ROC-AUC and whiskers show 95% DeLong CIs). "
            "(B) Secondary all-control contrasts (bone vs. all non-bone controls in GSE12276 N = 192 and deduplicated GSE2603 N = 79) and GSE12276 ER+ primary validation (74 vs. 11 controls).",
            BASE_DIR / "figure3_external_validation.png",
            Inches(6.4),
        ),
        (
            "Figure 4. ",
            "External probability calibration and Vickers–Elkin decision-curve analysis for frozen GSE2034 probabilistic models on GSE12276. "
            "(A) Reliability diagram across 5 quantile bins on GSE12276 primary contrasts (N = 121; observed bone-relapse prevalence 0.843; error bars show 95% Wilson CIs). "
            "(B) Reliability diagram across 10 quantile bins on GSE12276 secondary all-control contrasts (N = 192; prevalence 0.531). "
            "(C, D) Net benefit across threshold probabilities p_t = 0.05–0.95 against Treat-All and Treat-None default strategies on primary and secondary GSE12276 contrasts.",
            BASE_DIR / "figure4_calibration_dca_gse12276.png",
            Inches(6.3),
        ),
        (
            "Figure 5. ",
            "Sample-size learning curves across stratified 50%–100% subsamples of primary GSE2034 (N = 124 to 248; seeds 42, 123, 456). "
            "(A) Nested five-fold cross-validation ROC-AUC (mean ± 1 SD across 15 splits per fraction) for Random Forest, Elastic-Net, RBF-SVM, and the unbiased in-fold single-probe selector. "
            "(B) Pairwise and mean top-20 Random Forest permutation-importance Jaccard similarity (J) as a function of discovery cohort size.",
            BASE_DIR / "figure5_learning_curve.png",
            Inches(6.4),
        ),
        (
            "Figure 6. ",
            "Aalen–Johansen competing-risks cumulative incidence functions on discovery cohort GSE2034 (N = 286) stratified by median 8-probe CD44 expression (n = 143 per group), with numbers at risk below each panel. "
            "(A) Cumulative incidence of primary bone relapse (E = 1; Fine–Gray dichotomous sHR = 2.98, 95% CI 1.76–5.05, Gray's test p = 2.13 × 10^-5; 120-month incidence 35.2% vs. 13.6%). "
            "(B) Cumulative incidence of competing non-bone distant metastasis (E = 2; Gray's test p = 0.080; 120-month incidence 9.9% vs. 16.9%).",
            BASE_DIR / "figure6_fine_gray_cif.png",
            Inches(6.4),
        ),
    ]

    for flbl, fdesc, _, _ in legends:
        add_labeled_p(doc, flbl, fdesc, ls=1.5, sa=6)

    for flbl, fdesc, fpath, fwidth in legends:
        doc.add_page_break()
        short_cap = fdesc.split(". (")[0] + "."
        add_labeled_p(doc, flbl, short_cap, ls=1.5, sa=8, align=WD_ALIGN_PARAGRAPH.LEFT)
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.add_run().add_picture(str(fpath), width=fwidth)

    doc.core_properties.author = "Vishwas Khandelwal, Parneeta Chaudhary"
    doc.core_properties.title = CMPB_TITLE

    out_p = OUT_DIR / "Manuscript.docx"
    doc.save(out_p)

    all_texts = ["".join(p._element.xpath(".//w:t/text()")).strip() for p in doc.paragraphs]
    abs_idx = all_texts.index("Abstract")
    kw_idx = next(i for i, t in enumerate(all_texts) if t.startswith("Keywords:"))
    intro_idx = all_texts.index("1. Introduction")
    ref_idx = all_texts.index("References")
    abs_words = sum(len(t.split()) for t in all_texts[abs_idx + 1 : kw_idx])
    main_words = sum(len(t.split()) for t in all_texts[intro_idx:ref_idx])
    print(
        f"[+] Saved: {out_p} (abstract_words={abs_words}, main_text_intro_to_concl={main_words}, refs={len(cit.ordered_keys)})"
    )
    return {"abs_words": abs_words, "main_words": main_words, "n_refs": len(cit.ordered_keys)}


# ==============================================================================
# 5. BUILD COMPANION CMPB DOCX FILES (Highlights, Ethics, Declarations, Cover Letter)
# ==============================================================================

def build_cmpb_companions(ms_stats):
    h_doc = init_cmpb_doc()
    add_p(h_doc, "Highlights", bold=True, ls=2.0, sb=0, sa=8, align=WD_ALIGN_PARAGRAPH.LEFT)
    bullets = [
        "Nested CV on GSE2034 yields 0.665–0.695 AUCs, comparable to single-gene CD44.",
        "Un-nested screening inflates real AUCs (0.787–0.847) and noise (0.947–0.988).",
        "In-fold re-run of a pooled 0.921 pipeline drops DNN AUC from 0.906 to 0.701.",
        "RF and CD44 partly replicated in GSE12276; MSKCC GSE2603 (N=79) spanned chance.",
        "Includes Fine-Gray survival, DCA, and pip-installable leakage-audit Python CLI.",
    ]
    for b in bullets:
        if len(b) > 85:
            raise ValueError(f"Highlight exceeds 85 chars ({len(b)}): {b}")
        add_p(h_doc, b, ls=2.0, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    h_doc.save(OUT_DIR / "Highlights.docx")
    print(f"[+] Saved: {OUT_DIR / 'Highlights.docx'} (5 bullets, max={max(len(b) for b in bullets)} chars)")

    e_doc = init_cmpb_doc()
    add_p(e_doc, "Ethics Statement", bold=True, ls=1.5, sa=8, align=WD_ALIGN_PARAGRAPH.LEFT)
    add_p(
        e_doc,
        "This study used only publicly available, de-identified gene expression and clinical data from the "
        "NCBI Gene Expression Omnibus (accessions GSE2034, GSE12276, GSE2603, GSE103357, GSE137842, GSE32269, and GSE43332) "
        "and published supplemental metadata compiled by Harrell et al. (2012). No new data were collected from human participants "
        "or animals. Ethics committee approval and informed consent were therefore not required for this secondary analysis.",
        ls=1.5,
        sa=6,
    )
    e_doc.save(OUT_DIR / "Ethics_Statement.docx")
    print(f"[+] Saved: {OUT_DIR / 'Ethics_Statement.docx'}")

    d_doc = init_cmpb_doc()
    add_p(d_doc, "Declarations and author statements", bold=True, ls=1.5, sa=8, align=WD_ALIGN_PARAGRAPH.LEFT)
    decls = [
        (
            "CRediT authorship contribution statement: ",
            "Vishwas Khandelwal: Conceptualization, Methodology, Software, Formal analysis, Data curation, Investigation, Visualization, Writing – original draft, Writing – review & editing. "
            "Parneeta Chaudhary: Conceptualization, Methodology, Validation, Investigation, Supervision, Project administration, Writing – original draft, Writing – review & editing.",
        ),
        (
            "Declaration of competing interest: ",
            "The authors declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.",
        ),
        (
            "Funding: ",
            "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.",
        ),
        (
            "Acknowledgements: ",
            "The authors thank the investigators who generated and publicly archived the GSE2034, GSE12276, GSE2603, GSE103357, GSE137842, GSE32269, GSE43332, and Harrell et al. curated cancer cohorts.",
        ),
        (
            "Reporting guideline compliance (TRIPOD+AI): ",
            "This study followed the TRIPOD+AI (Transparent Reporting of a multivariable prediction model for Individual Prognosis Or Diagnosis + Artificial Intelligence) statement. The completed 27-item checklist appears in Supplementary Table S8.",
        ),
        (
            "Data and code availability: ",
            "Raw microarray datasets are publicly available from NCBI GEO under accessions GSE2034 (https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034), "
            "GSE12276 (https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276), GSE2603 (https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2603), "
            "GSE103357, GSE137842, GSE32269, and GSE43332. Curated relapse annotations are available from Harrell et al. (https://doi.org/10.1007/s10549-011-1619-7). "
            "All analysis scripts, pre-registered signature manifests, out-of-fold predictions, external validation outputs, verification scripts, and the pip-installable microarray-leakage-audit Python package (leakage-audit CLI) are publicly available at https://github.com/vishukh767/bone-relapse-gse2034.",
        ),
        (
            "Declaration of generative AI and AI-assisted technologies in the manuscript preparation process: ",
            "During the preparation of this work, the authors used Google Gemini (Antigravity) to assist with writing and refactoring Python analysis scripts, packaging the microarray-leakage-audit tool, generating document and figure build scripts, verifying references, and drafting and editing manuscript text. "
            "All statistical analyses, numerical results, and figures were produced deterministically by executing Python code on the cited public datasets; no data, metrics, or results were fabricated by AI tools. "
            "The authors reviewed, verified, and edited all code, outputs, and text as needed and take full responsibility for the content of the published article.",
        ),
    ]
    for lbl, body in decls:
        p = d_doc.add_paragraph()
        rl = p.add_run(lbl)
        set_run_tnr(rl, font_size=12, bold=True)
        add_text_with_urls(p, body, font_size=12)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_after = Pt(6)
    d_doc.save(OUT_DIR / "Declarations_and_author_statements.docx")
    print(f"[+] Saved: {OUT_DIR / 'Declarations_and_author_statements.docx'}")

    c_doc = init_cmpb_doc()
    add_p(c_doc, "17 December 2026", ls=1.5, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    add_p(c_doc, "The Editor-in-Chief\nComputer Methods and Programs in Biomedicine", ls=1.5, sa=8, align=WD_ALIGN_PARAGRAPH.LEFT)
    add_p(c_doc, "Dear Editor,", ls=1.5, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    add_p(
        c_doc,
        f"We submit the manuscript “{CMPB_TITLE}” for consideration as a Full Length Article in Computer Methods and Programs in Biomedicine.",
        ls=1.5,
        sa=6,
    )
    add_p(
        c_doc,
        "Many classifiers trained on public microarray cohorts, often including GSE2034, report ROC-AUCs of up to 0.921 for predicting bone relapse in breast cancer. "
        "Few of these models have been compared with simple baselines, and fewer have been tested on independent patients. "
        "Our study is a methodological evaluation and reusable auditing software contribution rather than a new biomarker claim. "
        "Using GSE2034 (248 lymph-node-negative tumors; 69 bone relapses), we kept feature screening, normalization, class weighting and threshold calibration inside the training folds of a repeated nested cross-validation design, extended the audit to competing-risks survival and a five-cohort re-run of a published 0.921 deep-learning workflow, and froze all models and published signatures for external testing.",
        ls=1.5,
        sa=6,
    )
    add_p(c_doc, "The main findings are:", ls=1.5, sa=4, align=WD_ALIGN_PARAGRAPH.LEFT)
    findings = [
        "• Elastic-Net, Random Forest and RBF-SVM classifiers reached ROC-AUCs of 0.665–0.695 on GSE2034, which did not differ significantly from a single probe selected inside each training fold (0.627; p = 0.252) or from a CD44 expression score (0.704; p = 0.835; Nadeau–Bengio corrected t-tests), with concordant Fine–Gray competing-risks concordance on N = 286 (CD44 IPCW C-index 0.683 vs. Random Forest 0.659).",
        "• Gene screening on the full cohort before cross-validation raised AUCs to 0.787–0.847 on real GSE2034 data and to 0.947–0.988 on matched Gaussian noise; directly re-running a published five-cohort deep neural network pipeline strictly inside training splits reduced its AUC from 0.906 to 0.701 (+0.205 leakage inflation).",
        "• Top-ranked Random Forest probes changed markedly across random seeds and 50%–100% discovery sample fractions (mean Jaccard similarity 0.018–0.113 while AUC plateaued near 0.68–0.70).",
        "• Frozen models and pre-registered published signatures showed center-specific transferability: RF (AUC 0.701) and the 15-gene Savci-Heijink signature (0.659 primary; 0.711 all-control) partly replicated in same-institution GSE12276 with severe prevalence-shift miscalibration (ECE 0.119–0.561) while spanning chance in MSKCC GSE2603 (0.352–0.546), whereas the MSKCC-derived Kang et al. 11-gene program reached 0.713 in GSE2603 yet fell to 0.464 in GSE12276.",
    ]
    for f_line in findings:
        add_p(c_doc, f_line, ls=1.5, sa=4)

    p_suit = c_doc.add_paragraph()
    add_text_with_urls(
        p_suit,
        "We believe the paper suits Computer Methods and Programs in Biomedicine because it delivers both a rigorous methodological audit and a reusable, pip-installable Python package (microarray-leakage-audit; CLI command leakage-audit) automating in-fold selection, single-gene baseline testing, multi-seed Jaccard stability, and Gaussian-noise leakage checks for high-dimensional omics datasets. "
        "All source code, pre-registered manifests, out-of-fold predictions and automated verification scripts are publicly available at https://github.com/vishukh767/bone-relapse-gse2034.",
        font_size=12,
    )
    p_suit.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_suit.paragraph_format.line_spacing = 1.5
    p_suit.paragraph_format.space_after = Pt(6)

    approx_main = int(round(ms_stats["main_words"], -1))
    add_p(c_doc, "Manuscript details:", bold=True, ls=1.5, sb=4, sa=2, align=WD_ALIGN_PARAGRAPH.LEFT)
    details = [
        f"• Title: {len(CMPB_TITLE)} characters ({len(CMPB_TITLE.split())} words); running title: {len(CMPB_RUNNING_TITLE)} characters",
        f"• Structured abstract: {ms_stats['abs_words']} words (≤ 350-word limit); keywords: 6",
        f"• Main text (Introduction to Conclusion): approximately {approx_main:,} words",
        f"• References: {ms_stats['n_refs']}; main tables: 3; main figures: 6; graphical abstract: 1",
        "• Highlights: 5 (each ≤ 85 characters including spaces)",
        "• Supplementary material: 1 unified file containing Supplementary Tables S1–S18 (31 tables, including the 27-item TRIPOD+AI checklist in Table S8)",
    ]
    for d_line in details:
        add_p(c_doc, d_line, ls=1.5, sa=2, align=WD_ALIGN_PARAGRAPH.LEFT)

    add_p(
        c_doc,
        "We confirm that the manuscript is original, has not been published elsewhere and is not under consideration by any other journal. "
        "Both authors have approved the submission. The study used only publicly available, de-identified data, so ethics approval was not required. "
        "The authors declare no competing interests and received no specific funding. The use of AI-assisted tools is disclosed in the manuscript declarations.",
        ls=1.5,
        sb=6,
        sa=6,
    )
    add_p(c_doc, "Thank you for considering our submission.", ls=1.5, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    add_p(c_doc, "Yours sincerely,", ls=1.5, sa=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    add_p(
        c_doc,
        "Dr. Parneeta Chaudhary (Corresponding author, on behalf of both authors)\n"
        "Assistant Professor, Department of Applied Sciences and Humanities\n"
        "School of Engineering & Technology\n"
        "Vivekananda Institute of Professional Studies – Technical Campus\n"
        "Outer Ring Road, Pitampura, Delhi 110034, India\n"
        "Email: parneeta@vips.edu\n"
        "ORCID: 0000-0003-4314-3573",
        ls=1.5,
        sa=4,
        align=WD_ALIGN_PARAGRAPH.LEFT,
    )
    c_doc.save(OUT_DIR / "Cover_Letter.docx")
    print(f"[+] Saved: {OUT_DIR / 'Cover_Letter.docx'}")


# ==============================================================================
# 6. PACK CMPB_submission_files_updated.zip
# ==============================================================================

def pack_cmpb_zip():
    expected = [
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
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in expected:
            fpath = OUT_DIR / fname
            if not fpath.exists():
                raise FileNotFoundError(f"Missing CMPB bundle file: {fpath}")
            zf.write(fpath, arcname=fname)
    print(f"[+] Packed {len(expected)} files into: {ZIP_PATH} ({ZIP_PATH.stat().st_size:,} bytes)")


def main():
    M = load_metrics_bundle()
    E = load_extension_metrics()
    export_tiff_figures()
    build_cmpb_tables_docx(M)
    build_cmpb_unified_supplementary()
    ms_stats = build_cmpb_manuscript(M, E)
    build_cmpb_companions(ms_stats)
    pack_cmpb_zip()
    print("\n[SUCCESS] Complete CMPB submission bundle built and zipped.")


if __name__ == "__main__":
    main()
