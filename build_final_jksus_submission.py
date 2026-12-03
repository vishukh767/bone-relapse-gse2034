#!/usr/bin/env python3
"""
build_final_jksus_submission.py

Rebuilds all submission deliverables cleanly from repository CSV outputs with
uniform JKSUS formatting (Times New Roman 12 pt, double-spaced, 2.5 cm margins,
justified body, 3-line booktabs tables) and human-grade research prose:
1. GSE12276_feasibility_report.md
2. Information_leakage_selection_bias_and_parsimonious_baselines_in_microarray-based_breast_cancer_bone_metastasis_prediction.docx
3. Title_Page.docx (exact two-pass word counts)
4. TRACEABILITY_SUMMARY.md
"""

import io
import shutil
from pathlib import Path

import docx
import numpy as np
import pandas as pd
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent
MANUSCRIPT_FILENAME = (
    "Information_leakage_selection_bias_and_parsimonious_baselines_in_"
    "microarray-based_breast_cancer_bone_metastasis_prediction.docx"
)
TITLE_PAGE_FILENAME = "Title_Page.docx"
GITHUB_URL = "https://github.com/vishukh767/bone-relapse-gse2034"
GSE2034_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034"
GSE12276_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276"


# ==============================================================================
# FORMATTING HELPERS (STRICT JKSUS: TIMES NEW ROMAN 12 PT, DOUBLE-SPACED)
# ==============================================================================

def set_run_tnr(run, font_size=12, bold=None, italic=None):
    run.font.name = "Times New Roman"
    run.font.size = Pt(font_size)
    run.font.color.rgb = RGBColor(0, 0, 0)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Times New Roman")
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def configure_doc_base(doc):
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11.0)
    for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(sec, m, Cm(2.5))

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(12)
    rPr = normal_style.element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Times New Roman")

    add_page_number_to_footer(sec)
    return sec


def add_page_number_to_footer(section):
    footer = section.footer
    f_p = footer.paragraphs[0]
    f_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    f_p.text = ""
    fldSimple = OxmlElement("w:fldSimple")
    fldSimple.set(qn("w:instr"), "PAGE")
    r_el = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    for attr in ("ascii", "hAnsi", "cs"):
        rFonts.set(qn(f"w:{attr}"), "Times New Roman")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "24")
    rPr.append(rFonts)
    rPr.append(sz)
    r_el.append(rPr)
    fldSimple.append(r_el)
    f_p._p.append(fldSimple)


def apply_text_styling(
    paragraph,
    font_size=12,
    line_spacing=2.0,
    space_before=0,
    space_after=6,
    align=WD_ALIGN_PARAGRAPH.JUSTIFY,
):
    paragraph.alignment = align
    pf = paragraph.paragraph_format
    pf.line_spacing = line_spacing
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    for run in paragraph.runs:
        set_run_tnr(run, font_size=font_size)


def add_heading_1(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    apply_text_styling(p, font_size=12, line_spacing=2.0, space_before=12, space_after=6, align=WD_ALIGN_PARAGRAPH.LEFT)
    return p


def add_heading_2(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.italic = True
    apply_text_styling(p, font_size=12, line_spacing=2.0, space_before=6, space_after=4, align=WD_ALIGN_PARAGRAPH.LEFT)
    return p


def add_body_p(doc, text, space_after=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    p.add_run(text)
    apply_text_styling(p, font_size=12, line_spacing=2.0, space_before=0, space_after=space_after, align=align)
    return p


def set_cell_margins(cell, top=60, bottom=60, left=80, right=80):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m_name, m_val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{m_name}")
        node.set(qn("w:w"), str(m_val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_apa_table_borders(table):
    tblPr = table._tbl.tblPr
    for child in list(tblPr):
        if child.tag.endswith("tblBorders"):
            tblPr.remove(child)
    tblBorders = OxmlElement("w:tblBorders")
    for b_name, sz in (("top", "8"), ("bottom", "8")):
        el = OxmlElement(f"w:{b_name}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        tblBorders.append(el)
    for b_name in ("left", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{b_name}")
        el.set(qn("w:val"), "none")
        tblBorders.append(el)
    tblPr.append(tblBorders)
    if len(table.rows) > 0:
        for cell in table.rows[0].cells:
            tcPr = cell._tc.get_or_add_tcPr()
            tcBorders = OxmlElement("w:tcBorders")
            b = OxmlElement("w:bottom")
            b.set(qn("w:val"), "single")
            b.set(qn("w:sz"), "6")
            b.set(qn("w:space"), "0")
            b.set(qn("w:color"), "000000")
            tcBorders.append(b)
            tcPr.append(tcBorders)


def load_er_positive_summary():
    p = BASE_DIR / "er_positive_subgroup_and_thresholds.csv"
    lines = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s:
                if len(lines) >= 5:
                    break
                continue
            if s.startswith("#"):
                if "SECTION 2" in s:
                    break
                continue
            lines.append(line)
    return pd.read_csv(io.StringIO("".join(lines)))


def load_metrics_bundle():
    df_t1 = pd.read_csv(BASE_DIR / "results_table_main.csv").set_index("Model")
    df_sec = pd.read_csv(BASE_DIR / "results_table_secondary.csv").set_index("Model")
    df_null = pd.read_csv(BASE_DIR / "label_shuffle_null_summary.csv").set_index("model")
    df_t2 = pd.read_csv(BASE_DIR / "table2_baselines_summary.csv").set_index("tag")
    df_nb = pd.read_csv(BASE_DIR / "nadeau_bengio_all_comparisons.csv").set_index("comparison")
    df_nb_er = pd.read_csv(BASE_DIR / "nadeau_bengio_er_positive.csv").set_index("model_key")
    df_fc = pd.read_csv(BASE_DIR / "full_cohort_youden_summary.csv").set_index("model")
    df_er = load_er_positive_summary().set_index("Model")
    df_leak = pd.read_csv(BASE_DIR / "leakage_and_noise_benchmark.csv")
    df_rf = pd.read_csv(BASE_DIR / "importance_stability_RF.csv")
    df_oof = pd.read_csv(BASE_DIR / "oof_predictions_nested_cv.csv")
    df_folds = pd.read_csv(BASE_DIR / "oof_fold_metrics_all_models.csv")

    from sklearn.metrics import roc_auc_score
    pooled = {
        "RF": f"{roc_auc_score(df_oof['y_true'], df_oof['prob_RF']):.3f}",
        "LogReg": f"{roc_auc_score(df_oof['y_true'], df_oof['prob_LogReg']):.3f}",
        "SVM": f"{roc_auc_score(df_oof['y_true'], df_oof['prob_SVM']):.3f}",
    }

    s42 = set(df_rf.sort_values("drop_seed42", ascending=False).head(20)["probe"])
    s123 = set(df_rf.sort_values("drop_seed123", ascending=False).head(20)["probe"])
    s456 = set(df_rf.sort_values("drop_seed456", ascending=False).head(20)["probe"])
    j_42_123 = len(s42 & s123) / len(s42 | s123)
    j_42_456 = len(s42 & s456) / len(s42 | s456)
    j_123_456 = len(s123 & s456) / len(s123 | s456)
    j_mean = np.mean([j_42_123, j_42_456, j_123_456])
    ov_mean = np.mean([len(s42 & s123), len(s42 & s456), len(s123 & s456)])

    tnf = df_rf[df_rf["probe"] == "204933_s_at"].iloc[0]

    return {
        "t1": df_t1,
        "sec": df_sec,
        "null": df_null,
        "t2": df_t2,
        "nb": df_nb,
        "nb_er": df_nb_er,
        "fc": df_fc,
        "er": df_er,
        "leak": df_leak,
        "rf": df_rf,
        "oof": df_oof,
        "folds": df_folds,
        "pooled": pooled,
        "j_42_123": f"{j_42_123:.3f}",
        "j_42_456": f"{j_42_456:.3f}",
        "j_123_456": f"{j_123_456:.3f}",
        "j_mean": f"{j_mean:.3f}",
        "ov_42_123": len(s42 & s123),
        "ov_42_456": len(s42 & s456),
        "ov_123_456": len(s123 & s456),
        "ov_mean": f"{ov_mean:.1f}",
        "div_pct": f"{(1 - j_mean) * 100:.1f}%",
        "tnf_folds": int(tnf["folds_selected_of_15"]),
        "tnf_drop": f"{tnf['mean_auc_drop_all15']:.5f}",
    }


# ==============================================================================
# 1. GSE12276 FEASIBILITY REPORT
# ==============================================================================
def write_gse12276_report():
    report_text = r"""# Feasibility Audit Report: GEO GSE12276 for External Validation of Bone Metastasis Classifiers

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
"""
    out_p = BASE_DIR / "GSE12276_feasibility_report.md"
    out_p.write_text(report_text.lstrip(), encoding="utf-8")
    print(f"[+] Saved: {out_p}")


# ==============================================================================
# 2. BLINDED MANUSCRIPT BUILDER (JKSUS_Manuscript_Revised_2.docx & _Revised.docx)
# ==============================================================================
def build_manuscript(M):
    t1 = M["t1"]
    sec = M["sec"]
    nl = M["null"]
    t2 = M["t2"]
    nb = M["nb"]
    nb_er = M["nb_er"]
    fc = M["fc"]
    er = M["er"]
    lk = M["leak"]

    # Helper getters
    rf_auc = t1.loc["RF", "AUC"]
    lr_auc = t1.loc["LogReg", "AUC"]
    svm_auc = t1.loc["SVM", "AUC"]
    rf_auc_m = f"{t1.loc['RF', 'AUC'].split(' ± ')[0]}"
    lr_auc_m = f"{t1.loc['LogReg', 'AUC'].split(' ± ')[0]}"
    svm_auc_m = f"{t1.loc['SVM', 'AUC'].split(' ± ')[0]}"

    rf_sens = t1.loc["RF", "SENS"]
    svm_sens = t1.loc["SVM", "SENS"]

    inf_auc = t2.loc["InFoldSingle", "auc_str"]
    inf_bacc = t2.loc["InFoldSingle", "bacc_str"]
    cd44_auc = t2.loc["CD44_mean", "auc_str"]
    cd44_bacc = t2.loc["CD44_mean", "bacc_str"]

    p_inf = f"{nb.loc['Random Forest vs. In-Fold Best Single Probe', 'p_val']:.3f}"
    t_inf = f"{nb.loc['Random Forest vs. In-Fold Best Single Probe', 't_stat']:.3f}"
    d_inf = f"{nb.loc['Random Forest vs. In-Fold Best Single Probe', 'mean_diff']:+.4f}"

    p_cd44 = f"{nb.loc['Random Forest vs. CD44 mean z-score baseline', 'p_val']:.3f}"
    t_cd44 = f"{nb.loc['Random Forest vs. CD44 mean z-score baseline', 't_stat']:.3f}"
    d_cd44 = f"{nb.loc['Random Forest vs. CD44 mean z-score baseline', 'mean_diff']:+.4f}"

    p_lr_inf = f"{nb.loc['Elastic-Net vs. In-Fold Best Single Probe', 'p_val']:.3f}"
    t_lr_inf = f"{nb.loc['Elastic-Net vs. In-Fold Best Single Probe', 't_stat']:.3f}"
    d_lr_inf = f"{nb.loc['Elastic-Net vs. In-Fold Best Single Probe', 'mean_diff']:+.4f}"

    p_cd44_8 = f"{nb.loc['Random Forest vs. CD44 multi-probe (all 8 probes)', 'p_val']:.3f}"
    p_er_cd44 = f"{nb.loc['Random Forest vs. Clinical ER + CD44 (8 probes)', 'p_val']:.3f}"

    er_rf = er.loc["Random Forest (22,283 probes)", "ROC-AUC"]
    er_lr = er.loc["Elastic-Net Logistic Reg. (22,283 probes)", "ROC-AUC"]
    er_svm = er.loc["RBF Support Vector Machine (22,283 probes)", "ROC-AUC"]
    er_cd44 = er.loc["CD44 Mean Baseline (8 probes)", "ROC-AUC"]
    er_cd44_ba = er.loc["CD44 Mean Baseline (8 probes)", "BAcc @ Youden t*"]
    er_vals = [float(x.split(" ± ")[0]) for x in (er_rf, er_lr, er_svm)]
    er_min, er_max = f"{min(er_vals):.3f}", f"{max(er_vals):.3f}"

    er_rf_s05 = er.loc["Random Forest (22,283 probes)", "Sens @ 0.5"]
    er_rf_scal = er.loc["Random Forest (22,283 probes)", "Sens @ Youden t*"]
    er_lr_s05 = er.loc["Elastic-Net Logistic Reg. (22,283 probes)", "Sens @ 0.5"]
    er_lr_scal = er.loc["Elastic-Net Logistic Reg. (22,283 probes)", "Sens @ Youden t*"]
    er_svm_s05 = er.loc["RBF Support Vector Machine (22,283 probes)", "Sens @ 0.5"]
    er_svm_scal = er.loc["RBF Support Vector Machine (22,283 probes)", "Sens @ Youden t*"]
    nb_er_rf = nb_er.loc["RF", "display_str"]
    nb_er_lr = nb_er.loc["LogReg", "display_str"]
    nb_er_svm = nb_er.loc["SVM", "display_str"]

    fc_rf_s05_m = f"{fc.loc['RF', 'sens_05_mean']:.3f}"
    fc_rf_scal_m = f"{fc.loc['RF', 'sens_cal_mean']:.3f}"
    fc_rf_scal = fc.loc["RF", "sens_cal_str"]
    fc_lr_scal = fc.loc["LogReg", "sens_cal_str"]
    fc_svm_scal = fc.loc["SVM", "sens_cal_str"]
    fc_rf_t = fc.loc["RF", "t_star_str"]
    fc_lr_t = fc.loc["LogReg", "t_star_str"]
    fc_svm_t = fc.loc["SVM", "t_star_str"]
    fc_rf_sp = f"{fc.loc['RF', 'spec_cal_mean']:.3f}"
    fc_lr_sp = f"{fc.loc['LogReg', 'spec_cal_mean']:.3f}"
    fc_svm_sp = f"{fc.loc['SVM', 'spec_cal_mean']:.3f}"
    fc_sens_range = f"{min(fc.loc['LogReg', 'sens_cal_mean'], fc.loc['SVM', 'sens_cal_mean'], fc.loc['RF', 'sens_cal_mean']):.3f}–{max(fc.loc['LogReg', 'sens_cal_mean'], fc.loc['SVM', 'sens_cal_mean'], fc.loc['RF', 'sens_cal_mean']):.3f}"
    fc_t_range = f"{min(fc.loc['LogReg', 't_star_mean'], fc.loc['SVM', 't_star_mean'], fc.loc['RF', 't_star_mean']):.3f}–{max(fc.loc['LogReg', 't_star_mean'], fc.loc['SVM', 't_star_mean'], fc.loc['RF', 't_star_mean']):.3f}"

    lk_real = lk[lk["dataset"] == "GSE2034 real data (p = 22,283)"].set_index("protocol")
    lk_50 = lk_real.loc["Global un-nested screening (k = 50)"]
    lk_200 = lk_real.loc["Global un-nested screening (k = 200)"]
    lk_50_vals = [float(lk_50[f"{c}_mean"]) for c in ("logreg", "rf", "svm")]
    lk_200_vals = [float(lk_200[f"{c}_mean"]) for c in ("logreg", "rf", "svm")]
    lk_all_vals = lk_50_vals + lk_200_vals
    lk_min, lk_max = f"{min(lk_all_vals):.3f}", f"{max(lk_all_vals):.3f}"
    lk50_min, lk50_max = f"{min(lk_50_vals):.3f}", f"{max(lk_50_vals):.3f}"
    lk200_min, lk200_max = f"{min(lk_200_vals):.3f}", f"{max(lk_200_vals):.3f}"

    lk_noise = lk[lk["dataset"] == "Synthetic Gaussian noise N(0, 1)"].set_index("protocol")
    nk_clean = lk_noise.loc["Strict in-fold screening (10 noise draws)"]
    nk_leak = lk_noise.loc["Global un-nested screening (k = 50)"]
    nc_vals = [float(nk_clean[f"{c}_mean"]) for c in ("logreg", "rf", "svm")]
    nk_vals = [float(nk_leak[f"{c}_mean"]) for c in ("logreg", "rf", "svm")]
    nc_min, nc_max = f"{min(nc_vals):.3f}", f"{max(nc_vals):.3f}"
    nk_min, nk_max = f"{min(nk_vals):.3f}", f"{max(nk_vals):.3f}"

    null_lr_str = f"{nl.loc['LogReg', 'null_mean']:.3f} ± {nl.loc['LogReg', 'null_sd']:.3f}"
    null_rf_str = f"{nl.loc['RF', 'null_mean']:.3f} ± {nl.loc['RF', 'null_sd']:.3f}"
    null_svm_str = f"{nl.loc['SVM', 'null_mean']:.3f} ± {nl.loc['SVM', 'null_sd']:.3f}"
    s42_vals = [float(nl.loc[m, "seed42_real_auc"]) for m in ("LogReg", "RF", "SVM")]
    s42_min, s42_max = f"{min(s42_vals):.3f}", f"{max(s42_vals):.3f}"

    doc = docx.Document()
    configure_doc_base(doc)

    # Blinded Title & Running Title (12 pt Times New Roman)
    p_title = doc.add_paragraph()
    r_t = p_title.add_run(
        "Information leakage, selection bias, and parsimonious baselines in "
        "microarray-based breast cancer bone metastasis prediction"
    )
    r_t.bold = True
    apply_text_styling(p_title, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.CENTER)

    p_run = doc.add_paragraph()
    r_r = p_run.add_run("Running title: Parsimonious baselines and leakage in bone metastasis prediction")
    r_r.italic = True
    apply_text_styling(p_run, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.CENTER)

    # Structured Abstract (Objectives, Methods, Results, Conclusions; <= 350 words)
    add_heading_1(doc, "Abstract")
    abs_items = [
        (
            "Objectives: ",
            "Transcriptomic studies often pair microarray data with machine learning (ML) to predict cancer spread. "
            "Published bone metastasis classifiers built on public microarray cohorts, including GSE2034, report area under the receiver operating characteristic curve (ROC-AUC) values of 0.80–0.90. "
            "None have entered clinical practice. We tested whether multivariate classifiers capture true multi-gene interactions in GSE2034 "
            "or simply reflect un-nested feature screening and omitted baselines."
        ),
        (
            "Methods: ",
            "We built a repeated nested cross-validation pipeline (five outer folds across seeds 42, 123, and 456; five inner tuning folds) "
            "on 248 node-negative tumors from GSE2034 (69 bone relapses; 179 controls). Variance normalization, ANOVA screening (k in {50, 200}), "
            "class weighting, and Youden threshold calibration stayed inside training folds. Test folds stayed unseen. Elastic-Net logistic regression, "
            "Random Forest (RF), and radial basis function Support Vector Machines (RBF-SVM) were compared against an in-fold single probe and an "
            "8-probe CD44 baseline via the Nadeau–Bengio corrected t-test."
        ),
        (
            "Results: ",
            f"Nested cross-validation gave a 15-fold mean AUC of {rf_auc_m} for RF, {lr_auc_m} for Elastic-Net, and {svm_auc_m} for RBF-SVM (Table 1). "
            f"A 100-permutation test on seed 42 exceeded chance across all models (RF and RBF-SVM: p < 0.01; Elastic-Net: p = {nl.loc['LogReg', 'empirical_p']:.3f}). "
            f"Still, RF discrimination was comparable to both the in-fold single probe (AUC {inf_auc}; p = {p_inf}) and CD44 (AUC {cd44_auc}; p = {p_cd44}). "
            f"Among estrogen receptor-positive (ER+) tumors (N = 186), multivariate AUCs fell to {er_min}–{er_max}, whereas CD44 reached {er_cd44}. "
            f"In-fold Youden calibration lifted RF sensitivity from {fc_rf_s05_m} to {fc_rf_scal_m}. Top-20 RF rankings shifted across seeds. "
            f"Mean Jaccard similarity was J = {M['j_mean']}. "
            f"Global screening across all 248 samples inflated real AUCs to {lk_min}–{lk_max} and Gaussian noise to {nk_min}–{nk_max} "
            f"(vs. {nc_min}–{nc_max} in-fold across 10 draws)."
        ),
        (
            "Conclusions: ",
            "On GSE2034, 22,283-probe classifiers showed no statistically significant gain over single-gene baselines. Un-nested screening alone can produce AUCs above 0.80. "
            "Future biomarker pipelines must keep feature selection in-fold. They also require rank-stability audits and parsimonious comparators."
        ),
    ]
    for lbl, txt in abs_items:
        p = doc.add_paragraph()
        r = p.add_run(lbl)
        r.bold = True
        p.add_run(txt)
        apply_text_styling(p, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    p_kw = doc.add_paragraph()
    r_k = p_kw.add_run("Keywords: ")
    r_k.bold = True
    p_kw.add_run("Breast cancer; Bone metastasis; Information leakage; Cross-validation; Machine learning; Biomarker stability.")
    apply_text_styling(p_kw, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    # Abbreviations (strictly limited to abbreviations used in the main manuscript/tables)
    add_heading_1(doc, "Abbreviations")
    add_body_p(
        doc,
        "ANOVA: Analysis of variance; AUC: Area under the receiver operating characteristic curve; "
        "ER: Estrogen receptor; GEO: Gene Expression Omnibus; J: Jaccard similarity coefficient; "
        "ML: Machine learning; RBF: Radial basis function; RF: Random Forest; "
        "ROC: Receiver operating characteristic; SHAP: Shapley Additive Explanations; SVM: Support Vector Machine."
    )

    # 1. Introduction
    add_heading_1(doc, "1. Introduction")
    add_body_p(
        doc,
        "Bone is the most frequent site of distant recurrence in breast cancer, especially in ER+ disease [1]. "
        "Early markers of bone tropism help select candidates for adjuvant bisphosphonate or denosumab therapy [2]. "
        "Since 2005, Gene Expression Omnibus (GEO) cohort GSE2034 has served as a primary testbed for predictive modeling [3]. "
        "It profiles 286 node-negative primary tumors. Expression ran on Affymetrix HG-U133A arrays."
    )
    add_body_p(
        doc,
        "Published ML pipelines apply RF, SVM, penalized regression, and neural networks to microarray cohorts and routinely report "
        "ROC-AUC values between 0.80 and 0.90. For instance, Albaradei et al. [4] pooled five GEO cohorts including GSE2034 and "
        "reported high accuracy on a single 80/20 split. Reported gene signatures barely overlap across studies [5]. "
        "None have entered clinical care."
    )
    add_body_p(
        doc,
        "Sample-constrained transcriptomics (p = 22,283; n = 69 bone events) amplifies selection bias and ranking noise. "
        "Feature screening across all samples before cross-validation leaks test labels into the predictor set and pushes out-of-sample AUC upward [6–8]. "
        "Sample perturbations also destabilize gene ranks. As Ein-Dor et al. [9] showed, hundreds of transcripts share narrow correlations with outcome, "
        "so minor cohort shifts reorder top feature lists. Complex ensembles are also rarely tested against single-gene baselines on identical folds. "
        "If a 22,283-probe classifier matches one in-fold transcript, the extra parameters fit fold noise. Reproducible multi-gene signal is absent."
    )
    add_body_p(
        doc,
        "We audited Elastic-Net logistic regression, RF, and RBF-SVM on GSE2034 under a 15-fold nested cross-validation design. "
        "Each classifier was tested against an unbiased in-fold single probe and a literature CD44 baseline with the Nadeau–Bengio corrected t-test. "
        "We checked ER+ subgroup behavior, in-fold Youden threshold calibration, and multi-seed feature stability. "
        "We also tested un-nested screening on GSE2034. Synthetic Gaussian noise isolated pure chance inflation."
    )

    # 2. Materials and methods
    add_heading_1(doc, "2. Materials and methods")

    add_heading_2(doc, "2.1. Dataset curation and ethics statement")
    add_body_p(
        doc,
        "Expression profiles and clinical annotations came from NCBI GEO accession GSE2034 (Affymetrix HG-U133A, GPL96, 22,283 probes) [3]. "
        "Because the dataset is public and de-identified, institutional review board approval and informed consent were not required. "
        "Raw MAS5 intensities from the series matrix underwent log2(x + 1) transformation. Clinical metadata came from the GEO SOFT file. "
        "Arrays linked by GSM accession."
    )
    add_body_p(
        doc,
        "The public GSE2034 web summary contains a metadata mismatch. Its final column reads 'Brain relapses (1=yes, 0=no)' with 10 events, "
        "whereas the series matrix characteristics field (!Sample_characteristics_ch1 = bone relapses: 1/0) records all 69 bone recurrences. "
        "Across all 286 patients, 179 stayed distant relapse-free (median follow-up 104 months; range 50–171), 69 developed bone relapse (median 27 months), "
        "and 38 developed non-bone metastasis (median 29 months). Our primary contrast paired the 69 bone cases against the 179 relapse-free controls (N = 248). "
        "Because non-bone metastases are competing events, a secondary sensitivity analysis retained all 217 non-bone patients as controls (N = 286). "
        "To isolate hormone-receptor effects, we retrained and evaluated all pipelines from scratch within ER+ tumors (N = 186; 57 bone relapses, 129 controls)."
    )

    add_heading_2(doc, "2.2. Repeated nested cross-validation and model specifications")
    add_body_p(
        doc,
        "Pipelines followed TRIPOD+AI reporting [10]. "
        "Three seeds (42, 123, 456) generated 15 stratified five-fold outer splits (n_train = 198–199, n_test = 49–50 in primary runs; n_train = 148–149, n_test = 37–38 in ER+ runs). "
        "Inner five-fold validation tuned ROC-AUC hyperparameters. "
        "In-fold pipelines applied StandardScaler variance normalization, ANOVA F-test probe filtering (SelectKBest, k in {50, 200}), "
        "and inverse-frequency class weights (~1:2.6). Test folds stayed isolated."
    )
    add_body_p(
        doc,
        "We evaluated three scikit-learn [11] classifiers: Elastic-Net logistic regression (SAGA solver, L1 ratio 0.5, balanced class weights, C in {0.01, 0.1, 1.0}); "
        "Random Forest (100 trees, balanced subsample weights, minimum leaf size 3, depth in {5, None}); and RBF-SVM (balanced weights, Platt scaling, C in {0.1, 1.0, 10.0}). "
        "Predictions were scored by ROC-AUC, balanced accuracy, sensitivity, specificity, and F1-score at two operating points. "
        "First, we evaluated the default 0.5 probability cutoff. Second, an optimal cutoff t* was tuned inside each training fold by maximizing "
        "Youden's index (J = sensitivity + specificity - 1) [12] on inner out-of-fold probabilities. Both cutoffs ran on the full N = 248 cohort and the N = 186 ER+ subgroup."
    )

    add_heading_2(doc, "2.3. Single-feature baselines and statistical testing")
    add_body_p(
        doc,
        "Whole-cohort candidate selection introduces bias. Our main comparator therefore picked the single probe "
        "with the highest training-fold ANOVA F-statistic (SelectKBest, k = 1) and fit balanced logistic regression. On the identical 15 outer splits, "
        "we also evaluated four reference baselines: clinical ER status alone; the mean z-score of the eight canonical CD44 probes on GPL96 "
        "(204489_s_at, 204490_s_at, 209835_x_at, 210916_s_at, 212014_x_at, 212063_at, 216056_at, 217523_at; probe 222077_s_at maps to RACGAP1 and was omitted); "
        "all eight CD44 probes together; and ER status plus all eight CD44 probes. Pairwise 15-fold AUC differences used the Nadeau–Bengio [13] corrected resampled t-test "
        "(K = 15, n_train = 198–199, n_test = 49–50, df = 14; ER+ subgroup n_train = 148–149, n_test = 37–38, df = 14). Global above-chance signal was tested with 100 label permutations on seed 42 via the Phipson–Smyth estimator p = (b + 1)/(m + 1) [14]."
    )

    add_heading_2(doc, "2.4. Feature stability, information leakage, and external cohort audit")
    add_body_p(
        doc,
        "Out-of-fold permutation importance (5 shuffles per selected probe; drop in test AUC) quantified RF feature weights across all 15 splits. "
        "TreeSHAP attributions [15] supplemented these rankings on seed 42. Cross-seed overlap among top-20 RF probes was measured by pairwise Jaccard similarity "
        "J(A, B) = |A ∩ B| / |A ∪ B|. To measure selection leakage, we compared strict in-fold screening against global pre-selection (k in {50, 200} across all 248 patients) "
        "on GSE2034 and 10 synthetic N(0, 1) Gaussian noise draws (248 x 22,283). We also audited GSE12276 (N = 204, GPL570) for external validation."
    )
    add_body_p(
        doc,
        f"Microarray cohorts GSE2034 ({GSE2034_URL}) and GSE12276 ({GSE12276_URL}) are publicly hosted. "
        "All scripts, saved out-of-fold predictions, and result tables are publicly available in a code repository "
        "(link withheld for double-blind review; provided on the title page)."
    )

    # 3. Results
    add_heading_1(doc, "3. Results")

    add_heading_2(doc, "3.1. Nested cross-validation performance and permutation null tests")
    add_body_p(
        doc,
        f"Multivariate models stayed below 0.70 ROC-AUC (Table 1; Figure 1A; Supplementary Table S1). "
        f"RF achieved a mean AUC of {rf_auc} (pooled {M['pooled']['RF']}), Elastic-Net {lr_auc} (pooled {M['pooled']['LogReg']}), and RBF-SVM {svm_auc} (pooled {M['pooled']['SVM']}). "
        f"At the 0.5 threshold, balanced accuracy spanned 0.585–0.601. Unadjusted RF ({rf_sens}) and RBF-SVM ({svm_sens}) sensitivities stayed low. "
        f"In-fold Youden tuning shifted this trade-off (Supplementary Table S5a). In-fold cutoffs t* lifted full-cohort sensitivity to "
        f"{fc_rf_scal} for RF (t* = {fc_rf_t}), {fc_lr_scal} for Elastic-Net (t* = {fc_lr_t}), and {fc_svm_scal} for RBF-SVM (t* = {fc_svm_t}), at specificity {fc_rf_sp}–{fc_lr_sp}. "
        f"A secondary analysis with all 217 non-bone controls (N = 286) lowered AUCs to {sec.loc['RF', 'AUC']} for RF, {sec.loc['LogReg', 'AUC']} for Elastic-Net, and {sec.loc['SVM', 'AUC']} for RBF-SVM. "
        f"Across 100 label permutations on seed 42, null AUCs centered near 0.50 (Elastic-Net {null_lr_str}; RF {null_rf_str}; RBF-SVM {null_svm_str}). "
        f"Seed-42 real AUCs exceeded all 100 shuffles for RF ({nl.loc['RF', 'seed42_real_auc']:.3f}; p < 0.01, exact p = {nl.loc['RF', 'empirical_p']:.4f}) and "
        f"RBF-SVM ({nl.loc['SVM', 'seed42_real_auc']:.3f}; p < 0.01, exact p = {nl.loc['SVM', 'empirical_p']:.4f}), and 99 of 100 shuffles for Elastic-Net "
        f"({nl.loc['LogReg', 'seed42_real_auc']:.3f}; exact p = {nl.loc['LogReg', 'empirical_p']:.4f})."
    )

    add_heading_2(doc, "3.2. Comparison against in-fold single-probe and CD44 baselines")
    add_body_p(
        doc,
        f"High-dimensional models gave comparable discrimination to single-gene baselines across identical splits (Table 2; Figure 1C; Supplementary Tables S2–S3). "
        f"The unbiased in-fold single-probe selector achieved a mean AUC of {inf_auc} and balanced accuracy of {inf_bacc}. "
        f"It chose a CD44 probe in 9 of 15 training folds (209835_x_at in 7 folds; 212014_x_at in 2). Under the Nadeau–Bengio t-test, RF did not differ "
        f"significantly from the in-fold single probe (mean difference {d_inf}; t = {t_inf}, p = {p_inf}) or Elastic-Net vs. single probe ({d_lr_inf}; t = {t_lr_inf}, p = {p_lr_inf}). "
        f"The literature CD44 mean z-score reached AUC {cd44_auc} and balanced accuracy {cd44_bacc} (RF comparison: t = {t_cd44}, p = {p_cd44}). "
        f"Neither eight CD44 probes (p = {p_cd44_8}) nor clinical ER plus CD44 (p = {p_er_cd44}) differed significantly from RF. Power across 15 folds remains limited."
    )

    add_heading_2(doc, "3.3. ER-positive subgroup analysis and subgroup calibration")
    add_body_p(
        doc,
        f"Within ER+ tumors alone (N = 186; 57 bone events, 129 controls; Supplementary Table S5b), all four pipelines were retrained from scratch "
        f"across 15 repeated nested splits (n_train = 148–149, n_test = 37–38). Retrained multivariate AUCs fell to {er_rf} for RF, {er_svm} for RBF-SVM, "
        f"and {er_lr} for Elastic-Net. By contrast, univariate CD44 reached AUC {er_cd44} (balanced accuracy {er_cd44_ba}), with lower expression in bone-relapse "
        f"cases (mean log2 8.873 vs. 9.437). Under the ER+ Nadeau–Bengio t-test (df = 14; Supplementary Table S3), CD44 exceeded Elastic-Net ({nb_er_lr}) "
        f"and RBF-SVM ({nb_er_svm}), while its difference over RF was not statistically significant ({nb_er_rf}). Youden tuning still lifted sensitivity. "
        f"Subgroup cutoffs (mean t* = 0.236–0.368) raised sensitivity from {er_rf_s05} to {er_rf_scal} (RF), {er_lr_s05} to {er_lr_scal} (Elastic-Net), and {er_svm_s05} to {er_svm_scal} (RBF-SVM)."
    )

    add_heading_2(doc, "3.4. Feature ranking instability, selection bias, and external cohort feasibility")
    add_body_p(
        doc,
        f"Top-20 RF permutation rankings shifted sharply across random seeds (Figure 1D; Supplementary Tables S4 and S6). "
        f"Pairwise probe overlap was {M['ov_42_123']}/20 (seeds 42 vs. 123; J = {M['j_42_123']}), {M['ov_42_456']}/20 (42 vs. 456; J = {M['j_42_456']}), "
        f"and {M['ov_123_456']}/20 (123 vs. 456; J = {M['j_123_456']}). Mean overlap was {M['ov_mean']}/20 (J = {M['j_mean']}). "
        f"Only 209831_x_at (DNASE2) and 203429_s_at (SUCO) appeared in all three top-20 lists. Four CD44 probes ranked in the seed-42 TreeSHAP top 20 (Figure 2). "
        f"By contrast, osteoprotegerin (TNFRSF11B, 204933_s_at) survived screening in {M['tnf_folds']}/15 folds (mean AUC drop {M['tnf_drop']})."
    )
    add_body_p(
        doc,
        f"ANOVA screening across all 248 patients prior to cross-validation inflated real AUCs to {lk50_min}–{lk50_max} (k = 50) and {lk200_min}–{lk200_max} (k = 200; Figure 1B; Supplementary Table S7). "
        f"Synthetic N(0, 1) noise showed the same leakage jump. Strict in-fold screening across 10 independent noise draws stayed near 0.50 "
        f"(50 folds per model: Elastic-Net {nk_clean['logreg_str']}; RF {nk_clean['rf_str']}; RBF-SVM {nk_clean['svm_str']}). "
        f"Global pre-selection of 50 noise probes inflated AUCs to {nk_leak['logreg_str']} (Elastic-Net), {nk_leak['rf_str']} (RF), and {nk_leak['svm_str']} (RBF-SVM). "
        f"Our GSE12276 audit (N = 204 on GPL570) matched 99.97% of GPL96 probes but recorded only brain (n = 16), local (n = 19), and pooled 'other' relapses (n = 169), with 0 isolated bone events."
    )

    # 4. Discussion
    add_heading_1(doc, "4. Discussion")
    add_body_p(
        doc,
        f"GSE2034 bulk transcriptomics holds real but limited signal for bone recurrence (permutation p <= 0.020 across models; AUC {svm_auc_m}–{rf_auc_m}; Table 1). "
        f"Osteotropic spread depends on marrow-niche survival and dormancy exit years after surgery [1, 16]. Whole-tumor biopsies average epithelium, immune cells, and stroma. "
        f"Rare bone-tropic transcripts dilute in bulk RNA. At the 1:2.6 case-control ratio, the 0.5 cutoff pinned RF sensitivity at {fc_rf_s05_m}, whereas in-fold Youden calibration "
        f"lifted sensitivity across models to {fc_sens_range} (mean t* = {fc_t_range}; Supplementary Table S5a). Specificity fell to {fc_rf_sp}–{fc_lr_sp}."
    )
    add_body_p(
        doc,
        f"Under the Nadeau–Bengio test, 22,283-probe models did not differ significantly from single-gene baselines (p = {p_inf} and p = {p_cd44}; Table 2). "
        f"With 15 folds, power remains limited. In-fold selection chose CD44 in 9/15 splits (60%). Preclinical studies implicate CD44-high tumor cells and hyaluronan synthesis in bone homing [17, 18]. "
        f"In our SHAP and subgroup results, lower bulk CD44 expression tracked higher bone relapse risk in all patients and in ER+ disease (AUC {er_cd44}). "
        f"Because this inverse pattern persisted within ER+ tumors, ER subtype confounding is unlikely to fully explain it. Standard 3' microarrays sum standard (CD44s) "
        f"and variant (CD44v) splice isoforms across tumor and stromal compartments. Because ER+ pipelines were retrained from scratch on fewer patients (N = 186; 57 events), "
        f"their lower multivariate AUCs ({er_min}–{er_max}) reflect both reduced training sample size and the removal of luminal-basal expression differences."
    )
    add_body_p(
        doc,
        f"Feature rankings shifted sharply across splits, with {M['div_pct']} of top-20 RF probes turning over between seeds (J = {M['j_mean']}). "
        f"Ein-Dor et al. [9] explained this instability: when sample sizes sit near 250, many transcripts share narrow correlation margins, so resampling reorders ranks. "
        f"Global screening of 50 to 200 probes before cross-validation can produce AUCs in the {lk50_min}–{lk200_max} range on real data and up to {nk_max} on Gaussian noise [6–8]. "
        f"Un-nested selection manufactures apparent discrimination from high-dimensional variance."
    )
    add_body_p(
        doc,
        "This audit covers one legacy Affymetrix HG-U133A cohort (GSE2034, N = 248). External skeletal validation was not possible here. "
        "GSE12276 merged all non-brain distant relapses into a single 'other' category, which prevented out-of-cohort bone testing. "
        "External validation requires primary tumor cohorts with site-specific relapse annotation, such as GSE2603 (82 annotated primary tumors; 14 bone events) or larger multi-center cohorts. "
        "Compute budget constrained our 100-permutation null runs to seed 42 (5 folds x 3 models). "
        "We tested binary endpoints instead of survival models."
    )

    # 5. Conclusion
    add_heading_1(doc, "5. Conclusion")
    add_body_p(
        doc,
        f"On GSE2034, 22,283-probe classifiers gave bone relapse discrimination (AUC {svm_auc_m}–{rf_auc_m}) that did not differ significantly from an in-fold single probe (p = {p_inf}) "
        f"or CD44 (p = {p_cd44}). Top-20 probe lists changed across seeds. Mean Jaccard similarity was {M['j_mean']}. Un-nested screening inflated real AUCs to "
        f"{lk_min}–{lk_max}. Pure noise reached {nk_min}–{nk_max}. Future transcriptomic classifiers must keep feature screening and threshold calibration inside "
        f"training folds, verify rank stability across seeds, and demonstrate a statistically significant gain over single-feature baselines before clinical use."
    )

    # Back matter in exact JKSUS order
    add_heading_1(doc, "Acknowledgement")
    add_body_p(doc, "The authors thank the investigators who generated and deposited the GSE2034 dataset in the NCBI Gene Expression Omnibus.")

    add_heading_1(doc, "Disclosure of funding")
    add_body_p(doc, "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.")

    add_heading_1(doc, "Disclosure of conflict of interest")
    add_body_p(doc, "The authors declare no competing financial interests or personal relationships that could have influenced the work reported in this paper.")

    # References (18 verified references, all with direct DOI/URL, 12 pt double-spaced)
    add_heading_1(doc, "References")
    refs = [
        "[1] Weilbaecher KN, Guise TA, McCauley LK. Cancer to bone: a fatal attraction. Nat Rev Cancer. 2011;11(6):411–425. https://doi.org/10.1038/nrc3055",
        "[2] Early Breast Cancer Trialists' Collaborative Group (EBCTCG). Adjuvant bisphosphonate treatment in early breast cancer: meta-analyses of individual patient data from randomised trials. Lancet. 2015;386(10001):1353–1361. https://doi.org/10.1016/S0140-6736(15)60908-4",
        "[3] Wang Y, Klijn JG, Zhang Y, et al. Gene-expression profiles to predict distant metastasis of lymph-node-negative primary breast cancer. Lancet. 2005;365(9460):671–679. https://doi.org/10.1016/S0140-6736(05)17947-1",
        "[4] Albaradei S, Uludag M, Thafar MA, Gojobori T, Essack M, Gao X. Predicting Bone Metastasis Using Gene Expression-Based Machine Learning Models. Front Genet. 2021;12:771092. https://doi.org/10.3389/fgene.2021.771092",
        "[5] Venet D, Dumont JE, Detours V. Most random gene expression signatures are significantly associated with breast cancer outcome. PLoS Comput Biol. 2011;7(10):e1002240. https://doi.org/10.1371/journal.pcbi.1002240",
        "[6] Simon R, Radmacher MD, Dobbin K, McShane LM. Pitfalls in the use of DNA microarrays for evaluation of prognostic signatures. J Natl Cancer Inst. 2003;95(1):14–18. https://doi.org/10.1093/jnci/95.1.14",
        "[7] Varma S, Simon R. Bias in error estimation when using cross-validation for model selection. BMC Bioinformatics. 2006;7:91. https://doi.org/10.1186/1471-2105-7-91",
        "[8] Kapoor S, Narayanan A. Leakage and the reproducibility crisis in machine-learning-based science. Patterns (N Y). 2023;4(9):100804. https://doi.org/10.1016/j.patter.2023.100804",
        "[9] Ein-Dor L, Zuk O, Domany E. Thousands of samples are needed to generate a robust gene list for predicting outcome in cancer. Proc Natl Acad Sci U S A. 2006;103(15):5923–5928. https://doi.org/10.1073/pnas.0601231103",
        "[10] Collins GS, Moons KG, Dhiman P, et al. TRIPOD+AI statement: updated guidance for reporting clinical prediction models that use regression or machine learning methods. BMJ. 2024;385:e078378. https://doi.org/10.1136/bmj-2023-078378",
        "[11] Pedregosa F, Varoquaux G, Gramfort A, et al. Scikit-learn: Machine learning in Python. J Mach Learn Res. 2011;12:2825–2830. http://jmlr.org/papers/v12/pedregosa11a.html",
        "[12] Youden WJ. Index for rating diagnostic tests. Cancer. 1950;3(1):32–35. https://doi.org/10.1002/1097-0142(1950)3:1<32::aid-cncr2820030106>3.0.co;2-3",
        "[13] Nadeau C, Bengio Y. Inference for the generalization error. Mach Learn. 2003;52(3):239–281. https://doi.org/10.1023/A:1024068612657",
        "[14] Phipson B, Smyth GK. Permutation P-values should never be zero: calculating exact P-values when permutations are randomly drawn. Stat Appl Genet Mol Biol. 2010;9(1):Article 39. https://doi.org/10.2202/1544-6115.1585",
        "[15] Lundberg SM, Erion G, Chen H, et al. From local explanations to global understanding with explainable AI for trees. Nat Mach Intell. 2020;2(1):56–67. https://doi.org/10.1038/s42256-019-0138-9",
        "[16] Kang Y, Siegel PM, Shu W, et al. A multigenic program mediating breast cancer metastasis to bone. Cancer Cell. 2003;3(6):537–549. https://doi.org/10.1016/s1535-6108(03)00132-6",
        "[17] Al-Hajj M, Wicha MS, Benito-Hernandez A, Morrison SJ, Clarke MF. Prospective identification of tumorigenic breast cancer cells. Proc Natl Acad Sci U S A. 2003;100(7):3983–3988. https://doi.org/10.1073/pnas.0530291100",
        "[18] Hiraga T, Ito S, Nakamura H. Cancer stem-like cell marker CD44 promotes bone metastases by enhancing tumorigenicity, cell motility, and hyaluronan production. Cancer Res. 2013;73(13):4112–4122. https://doi.org/10.1158/0008-5472.CAN-12-3801",
    ]
    for r_str in refs:
        add_body_p(doc, r_str, space_after=4, align=WD_ALIGN_PARAGRAPH.LEFT)

    # Separate Page: Figure legends
    doc.add_page_break()
    add_heading_1(doc, "Figure legends")
    add_body_p(
        doc,
        "Figure 1. Repeated nested cross-validation performance, selection bias benchmark, parsimonious baseline comparisons, and cross-seed feature stability on GSE2034 (N = 248). "
        "(A) Empirical step-function ROC curves from pooled out-of-fold predictions across 15 test splits for Random Forest, Elastic-Net logistic regression, and RBF-SVM against the chance diagonal. "
        "(B) Apparent 15-fold ROC-AUC under strict in-fold ANOVA F-test screening versus global pre-screening (k = 50 and k = 200 probes). "
        "(C) 15-fold ROC-AUC across 22,283-probe classifiers and parsimonious baselines (error bars denote ± 1 SD). "
        "(D) Shared probe counts and pairwise Jaccard similarity (J) among top-20 Random Forest permutation rankings across seeds 42, 123, and 456."
    )
    add_body_p(
        doc,
        "Figure 2. Out-of-fold TreeSHAP feature attribution beeswarm plot for the top 20 probes in the Random Forest model (seed 42). "
        "Each point shows one patient evaluated in a held-out fold, with SHAP impact on bone-relapse probability along the horizontal axis and z-score expression in color. "
        "Four CD44 probes (212014_x_at, 209835_x_at, 204490_s_at, 204489_s_at) fall in the top 20, with lower tumor expression (blue) linked to higher predicted bone-relapse probability."
    )

    # Separate Page: Table 1
    doc.add_page_break()
    p_t1 = doc.add_paragraph()
    r = p_t1.add_run("Table 1. Leakage-free nested cross-validation performance and 100-permutation empirical null benchmarks on GSE2034 (N = 248).")
    r.bold = True
    apply_text_styling(p_t1, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.LEFT)

    def fmt_null_p(m_key):
        p_val = float(nl.loc[m_key, "empirical_p"])
        return "p < 0.01 (0.0099)" if p_val < 0.01 else f"p = {p_val:.3f} ({p_val:.4f})"

    t1_data = [
        ["Model architecture", "15-Fold ROC-AUC", "Balanced accuracy", "Sensitivity", "Specificity", "F1-score", "Null AUC (mean / max)", "Seed 42 null p-value"],
        ["Elastic-Net logistic regression", t1.loc["LogReg", "AUC"], t1.loc["LogReg", "Balanced Acc"], t1.loc["LogReg", "SENS"], t1.loc["LogReg", "SPEC"], t1.loc["LogReg", "F1"], f"{nl.loc['LogReg', 'null_mean']:.3f} / {nl.loc['LogReg', 'null_max']:.3f}", fmt_null_p("LogReg")],
        ["Random Forest", t1.loc["RF", "AUC"], t1.loc["RF", "Balanced Acc"], t1.loc["RF", "SENS"], t1.loc["RF", "SPEC"], t1.loc["RF", "F1"], f"{nl.loc['RF', 'null_mean']:.3f} / {nl.loc['RF', 'null_max']:.3f}", fmt_null_p("RF")],
        ["RBF Support Vector Machine", t1.loc["SVM", "AUC"], t1.loc["SVM", "Balanced Acc"], t1.loc["SVM", "SENS"], t1.loc["SVM", "SPEC"], t1.loc["SVM", "F1"], f"{nl.loc['SVM', 'null_mean']:.3f} / {nl.loc['SVM', 'null_max']:.3f}", fmt_null_p("SVM")],
    ]
    tbl1 = doc.add_table(rows=len(t1_data), cols=len(t1_data[0]))
    tbl1.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_i, row in enumerate(t1_data):
        for c_i, val in enumerate(row):
            cell = tbl1.cell(r_i, c_i)
            cell.text = val
            p = cell.paragraphs[0]
            if r_i == 0:
                p.runs[0].bold = True
            apply_text_styling(p, font_size=10, line_spacing=1.5, space_after=0, align=WD_ALIGN_PARAGRAPH.LEFT if c_i == 0 else WD_ALIGN_PARAGRAPH.CENTER)
            set_cell_margins(cell, top=55, bottom=55, left=70, right=70)
    set_apa_table_borders(tbl1)

    p_t1_n = doc.add_paragraph()
    r_n1 = p_t1_n.add_run(
        f"Note: Values show mean ± SD across 15 outer test folds (5 folds x seeds 42, 123, 456) at the 0.5 threshold. "
        f"The 100-permutation null test ran on seed 42 (unpermuted seed 42 AUCs: Elastic-Net {nl.loc['LogReg', 'seed42_real_auc']:.3f} [b = {int(nl.loc['LogReg', 'n_exceeding'])}, Phipson–Smyth p = 2/101 = {nl.loc['LogReg', 'empirical_p']:.4f}], "
        f"RF {nl.loc['RF', 'seed42_real_auc']:.3f} [b = {int(nl.loc['RF', 'n_exceeding'])}, p = 1/101 = {nl.loc['RF', 'empirical_p']:.4f}], "
        f"RBF-SVM {nl.loc['SVM', 'seed42_real_auc']:.3f} [b = {int(nl.loc['SVM', 'n_exceeding'])}, p = 1/101 = {nl.loc['SVM', 'empirical_p']:.4f}])."
    )
    r_n1.italic = True
    apply_text_styling(p_t1_n, font_size=12, line_spacing=2.0, space_before=6, space_after=0, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    # Separate Page: Table 2
    doc.add_page_break()
    p_t2 = doc.add_paragraph()
    r = p_t2.add_run("Table 2. Comparison of multivariate machine learning models against unbiased in-fold single-probe, CD44, and clinical baselines across 15 evaluation folds (N = 248).")
    r.bold = True
    apply_text_styling(p_t2, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.LEFT)

    comp_map = {
        "ER": "Random Forest vs. Clinical ER status only",
        "InFoldSingle": "Random Forest vs. In-Fold Best Single Probe",
        "SVM": "Random Forest vs. RBF-SVM (full pipeline)",
        "LogReg": "Random Forest vs. Elastic-Net (full pipeline)",
        "ER_CD44_all8": "Random Forest vs. Clinical ER + CD44 (8 probes)",
        "CD44_all8": "Random Forest vs. CD44 multi-probe (all 8 probes)",
        "CD44_mean": "Random Forest vs. CD44 mean z-score baseline",
    }
    t2_data = [["Predictor pipeline", "Features (p)", "15-Fold ROC-AUC", "Balanced accuracy", "Nadeau–Bengio t-test (RF − comparator)"]]
    for tag, row_s in t2.iterrows():
        col5 = "Reference model" if tag == "RF" else nb.loc[comp_map[tag], "display_str"]
        t2_data.append([row_s["pipeline"], str(int(row_s["features_p"])), row_s["auc_str"], row_s["bacc_str"], col5])

    tbl2 = doc.add_table(rows=len(t2_data), cols=len(t2_data[0]))
    tbl2.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_i, row in enumerate(t2_data):
        for c_i, val in enumerate(row):
            cell = tbl2.cell(r_i, c_i)
            cell.text = val
            p = cell.paragraphs[0]
            if r_i == 0:
                p.runs[0].bold = True
            apply_text_styling(p, font_size=10, line_spacing=1.5, space_after=0, align=WD_ALIGN_PARAGRAPH.LEFT if c_i == 0 else WD_ALIGN_PARAGRAPH.CENTER)
            set_cell_margins(cell, top=55, bottom=55, left=70, right=70)
    set_apa_table_borders(tbl2)

    p_t2_n = doc.add_paragraph()
    r_n2 = p_t2_n.add_run(
        f"Note: Two-tailed p-values use the Nadeau–Bengio (2003) corrected resampled t-test (K = 15, n_train = 198–199, n_test = 49–50, df = 14) on AUC_RF minus AUC_comparator "
        f"(positive t favors RF). Elastic-Net vs. in-fold best single probe: t = {t_lr_inf}, p = {p_lr_inf}."
    )
    r_n2.italic = True
    apply_text_styling(p_t2_n, font_size=12, line_spacing=2.0, space_before=6, space_after=0, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    # Separate Page: Figure 1
    doc.add_page_break()
    p_f1 = doc.add_paragraph()
    r_f1 = p_f1.add_run("Figure 1. Repeated nested cross-validation performance, selection bias benchmark, parsimonious baseline comparisons, and cross-seed feature stability on GSE2034 (N = 248).")
    r_f1.bold = True
    apply_text_styling(p_f1, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.LEFT)

    p_img1 = doc.add_paragraph()
    apply_text_styling(p_img1, font_size=12, line_spacing=2.0, space_after=0, align=WD_ALIGN_PARAGRAPH.CENTER)
    p_img1.add_run().add_picture(str(BASE_DIR / "figure1_composite_revised.png"), width=Inches(6.2))

    # Separate Page: Figure 2
    doc.add_page_break()
    p_f2 = doc.add_paragraph()
    r_f2 = p_f2.add_run("Figure 2. Out-of-fold TreeSHAP feature attribution beeswarm plot for the top 20 probes in the Random Forest classifier (seed 42).")
    r_f2.bold = True
    apply_text_styling(p_f2, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.LEFT)

    p_img2 = doc.add_paragraph()
    apply_text_styling(p_img2, font_size=12, line_spacing=2.0, space_after=0, align=WD_ALIGN_PARAGRAPH.CENTER)
    p_img2.add_run().add_picture(str(BASE_DIR / "extracted_figure_2.png"), width=Inches(5.6))

    # Scrub Word core properties so blinded file metadata carries zero author identity
    doc.core_properties.author = ""
    doc.core_properties.last_modified_by = ""
    doc.core_properties.comments = ""
    doc.core_properties.title = ""

    doc.save(BASE_DIR / MANUSCRIPT_FILENAME)

    # Compute exact word counts from saved manuscript
    ms = docx.Document(BASE_DIR / MANUSCRIPT_FILENAME)
    in_refs, in_abs = False, False
    abs_w, text_w, ref_w = 0, 0, 0
    for p in ms.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        if t == "Abstract":
            in_abs = True
        elif t.startswith("Keywords:"):
            in_abs = False
        elif in_abs:
            abs_w += len(t.split())

        if t == "References":
            in_refs = True
            ref_w += len(t.split())
            continue
        elif t == "Figure legends":
            in_refs = False
        if in_refs:
            ref_w += len(t.split())
        else:
            text_w += len(t.split())
    tbl_w = sum(len(c.text.split()) for t in ms.tables for r in t.rows for c in r.cells)
    ms_excl_refs = text_w + tbl_w
    return {
        "abs_with_labels": abs_w,
        "abs_no_labels": abs_w - 4,
        "ms_excl_refs": ms_excl_refs,
        "ref_w": ref_w,
    }


# ==============================================================================
# 3. TITLE PAGE BUILDER (TWO-PASS EXACT WORD COUNT SYNC, UNIFORM 12 PT)
# ==============================================================================
def build_title_page(ms_counts):
    def _write_tp(tp_word_est=None):
        doc = docx.Document()
        configure_doc_base(doc)

        p_cat = doc.add_paragraph()
        p_cat.add_run("ORIGINAL ARTICLE — TITLE PAGE").bold = True
        apply_text_styling(p_cat, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.RIGHT)

        p_title = doc.add_paragraph()
        p_title.add_run(
            "Information leakage, selection bias, and parsimonious baselines in "
            "microarray-based breast cancer bone metastasis prediction"
        ).bold = True
        apply_text_styling(p_title, font_size=12, line_spacing=2.0, space_before=6, space_after=12, align=WD_ALIGN_PARAGRAPH.CENTER)

        p_run = doc.add_paragraph()
        p_run.add_run("Running title: Parsimonious baselines and leakage in bone metastasis prediction").italic = True
        apply_text_styling(p_run, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.CENTER)

        p_auth = doc.add_paragraph()
        p_auth.add_run("Vishwas Khandelwal").bold = True
        p_auth.add_run("1").font.superscript = True
        p_auth.add_run(", ")
        p_auth.add_run("Parneeta Chaudhary").bold = True
        p_auth.add_run("2,*").font.superscript = True
        apply_text_styling(p_auth, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.CENTER)

        p_aff = doc.add_paragraph()
        p_aff.add_run("1 ").font.superscript = True
        p_aff.add_run("Department of Computer Science and Engineering, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India\n")
        p_aff.add_run("2 ").font.superscript = True
        p_aff.add_run("Department of Applied Sciences and Humanities, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India")
        apply_text_styling(p_aff, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.CENTER)

        p_corr = doc.add_paragraph()
        p_corr.add_run("*Corresponding author: ").bold = True
        p_corr.add_run("Parneeta Chaudhary; Email: parneeta@vips.edu")
        apply_text_styling(p_corr, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.LEFT)

        add_heading_1(doc, "Declarations and policy statements")
        for lbl, txt in [
            (
                "Reporting guideline compliance (TRIPOD+AI): ",
                "This study followed the TRIPOD+AI (Transparent Reporting of a multivariable prediction model for Individual Prognosis Or Diagnosis + Artificial Intelligence) statement. The completed 27-item checklist appears in Supplementary Table S8."
            ),
            (
                "Ethics statement: ",
                "This study analyzed publicly available, de-identified gene expression records from NCBI GEO (GSE2034). Institutional review board approval and informed consent were not required."
            ),
            (
                "Data and code availability: ",
                f"Raw microarray datasets are publicly available from NCBI GEO under accessions GSE2034 ({GSE2034_URL}) and GSE12276 ({GSE12276_URL}). Analysis scripts, saved 15-fold out-of-fold predictions, and exact table CSVs are publicly available at {GITHUB_URL}."
            ),
            (
                "Declaration of generative AI and AI-assisted technologies: ",
                "During preparation of this manuscript, large language model tools assisted with code debugging and copy-editing. After using these tools, the authors reviewed, verified, and edited all code, statistical outputs, and text and take full responsibility for publication content."
            ),
        ]:
            p = doc.add_paragraph()
            p.add_run(lbl).bold = True
            p.add_run(txt)
            apply_text_styling(p, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

        return doc

    doc1 = _write_tp(None)
    w_tp = sum(len(p.text.split()) for p in doc1.paragraphs)
    doc2 = _write_tp(w_tp)
    w_tp2 = sum(len(p.text.split()) for p in doc2.paragraphs)
    if w_tp2 != w_tp:
        doc2 = _write_tp(w_tp2)

    doc2.save(BASE_DIR / TITLE_PAGE_FILENAME)
    print(f"[+] Saved {TITLE_PAGE_FILENAME} ({w_tp2} words; combined total = {ms_counts['ms_excl_refs'] + w_tp2} words)")


# ==============================================================================
# 4. UPDATE TRACEABILITY_SUMMARY.md DYNAMICALLY FROM SAVED CSVs
# ==============================================================================
def write_traceability_summary(M):
    t1 = M["t1"]
    nl = M["null"]
    t2 = M["t2"]
    nb = M["nb"]
    nb_er = M["nb_er"]
    fc = M["fc"]
    er = M["er"]
    lk = M["leak"]

    lk_real = lk[lk["dataset"] == "GSE2034 real data (p = 22,283)"].set_index("protocol")
    lk_noise = lk[lk["dataset"] == "Synthetic Gaussian noise N(0, 1)"].set_index("protocol")

    comp_map = {
        "ER": "Random Forest vs. Clinical ER status only",
        "InFoldSingle": "Random Forest vs. In-Fold Best Single Probe",
        "SVM": "Random Forest vs. RBF-SVM (full pipeline)",
        "LogReg": "Random Forest vs. Elastic-Net (full pipeline)",
        "ER_CD44_all8": "Random Forest vs. Clinical ER + CD44 (8 probes)",
        "CD44_all8": "Random Forest vs. CD44 multi-probe (all 8 probes)",
        "CD44_mean": "Random Forest vs. CD44 mean z-score baseline",
    }

    t2_rows_md = []
    for tag, r in t2.iterrows():
        c5 = "Reference model" if tag == "RF" else nb.loc[comp_map[tag], "display_str"]
        t2_rows_md.append(f"| **{r['pipeline']}** | {int(r['features_p'])} | {r['auc_str']} | {r['bacc_str']} | {c5} | `table2_baselines_summary.csv` & `nadeau_bengio_all_comparisons.csv` |")

    md = f"""# Traceability and Verification Summary for JKSUS Submission
**Project:** Microarray-Based Breast Cancer Bone Metastasis Prediction Audit (GSE2034)  
**Target Journal:** *Journal of King Saud University – Science* (JKSUS)  
**Repository:** {GITHUB_URL}  

Every number, figure panel, and table cell in `{MANUSCRIPT_FILENAME}` and `Supplementary_Tables.docx` maps directly to a saved output CSV generated by `run_pipeline.py`, `run_infold_baseline_and_ttest.py`, `run_er_positive_and_threshold_calibration.py`, `null_rf_svm.py`, and `run_full_traceability_suite.py`.

---

## 1. Figure 1A–D and Figure 2 Verification (Check A1)

* **Figure 1A (Empirical Step-Function ROC Curves):** Generated by `plot_roc_empirical.py` and `generate_revised_figure1.py` using `matplotlib.pyplot.step(fpr, tpr, where='post')` on exact `roc_curve` outputs from `oof_predictions_nested_cv.csv` (744 sample-level rows = 248 patients × 3 outer seeds). Zero spline or KDE smoothing is applied.
  * Random Forest: 15-Fold Mean AUC = {t1.loc['RF', 'AUC']} | Pooled OOF AUC = {M['pooled']['RF']}
  * Elastic-Net LogReg: 15-Fold Mean AUC = {t1.loc['LogReg', 'AUC']} | Pooled OOF AUC = {M['pooled']['LogReg']}
  * RBF-SVM: 15-Fold Mean AUC = {t1.loc['SVM', 'AUC']} | Pooled OOF AUC = {M['pooled']['SVM']}
* **Figure 1B (Selection Bias Benchmark):** Plotted dynamically from `leakage_and_noise_benchmark.csv` (rows 1–3).
* **Figure 1C (Parsimonious Baselines):** Plotted dynamically from `table2_baselines_summary.csv`.
* **Figure 1D (Cross-Seed Feature Stability):** Computed directly from `importance_stability_RF.csv` (`J = {M['j_42_123']}`, `{M['j_42_456']}`, `{M['j_123_456']}`; Mean `J = {M['j_mean']}`).
* **Figure 2 (TreeSHAP Beeswarm):** Rendered by `shap_analysis.py` from `shap_top20.csv` on seed 42.

---

## 2. Main Manuscript Tables

### Table 1: Nested CV & 100-Permutation Null (`results_table_main.csv` + `label_shuffle_null_all3.csv` + `label_shuffle_null_summary.csv`)

| Model | 15-Fold ROC-AUC | Balanced Accuracy | Sensitivity | Specificity | F1-Score | Seed 42 Null (mean ± SD / max) | Seed 42 Empirical p |
|---|---|---|---|---|---|---|---|
| Elastic-Net LogReg | {t1.loc['LogReg', 'AUC']} | {t1.loc['LogReg', 'Balanced Acc']} | {t1.loc['LogReg', 'SENS']} | {t1.loc['LogReg', 'SPEC']} | {t1.loc['LogReg', 'F1']} | {nl.loc['LogReg', 'null_mean']:.3f} ± {nl.loc['LogReg', 'null_sd']:.3f} / {nl.loc['LogReg', 'null_max']:.3f} | {'p < 0.01 (0.0099)' if nl.loc['LogReg', 'empirical_p'] < 0.01 else f"p = {nl.loc['LogReg', 'empirical_p']:.3f} ({nl.loc['LogReg', 'empirical_p']:.4f})"} |
| Random Forest | {t1.loc['RF', 'AUC']} | {t1.loc['RF', 'Balanced Acc']} | {t1.loc['RF', 'SENS']} | {t1.loc['RF', 'SPEC']} | {t1.loc['RF', 'F1']} | {nl.loc['RF', 'null_mean']:.3f} ± {nl.loc['RF', 'null_sd']:.3f} / {nl.loc['RF', 'null_max']:.3f} | {'p < 0.01 (0.0099)' if nl.loc['RF', 'empirical_p'] < 0.01 else f"p = {nl.loc['RF', 'empirical_p']:.3f} ({nl.loc['RF', 'empirical_p']:.4f})"} |
| RBF-SVM | {t1.loc['SVM', 'AUC']} | {t1.loc['SVM', 'Balanced Acc']} | {t1.loc['SVM', 'SENS']} | {t1.loc['SVM', 'SPEC']} | {t1.loc['SVM', 'F1']} | {nl.loc['SVM', 'null_mean']:.3f} ± {nl.loc['SVM', 'null_sd']:.3f} / {nl.loc['SVM', 'null_max']:.3f} | {'p < 0.01 (0.0099)' if nl.loc['SVM', 'empirical_p'] < 0.01 else f"p = {nl.loc['SVM', 'empirical_p']:.3f} ({nl.loc['SVM', 'empirical_p']:.4f})"} |

### Table 2: Baselines & Nadeau–Bengio Corrected Resampled t-Tests

| Pipeline | Features | 15-Fold ROC-AUC | Balanced Accuracy | Nadeau–Bengio t-test (RF − comparator) | Source CSVs |
|---|---:|---|---|---|---|
{chr(10).join(t2_rows_md)}

*Note: Elastic-Net vs. In-Fold Best Single Probe = `{nb.loc['Elastic-Net vs. In-Fold Best Single Probe', 'display_str']}`.*

---

## 3. Supplementary Tables & Auxiliary Results Traceability

| Item | Primary Saved Source File | Key Verified Figures |
|---|---|---|
| **Table S1** (15-fold outer CV incl. RBF-SVM) | `oof_fold_metrics_all_models.csv` | All 15 splits for RF, LogReg, SVM, CD44, and In-Fold Single Probe |
| **Table S2** (In-fold single probe selections) | `baseline_comparison_infold_probe.csv` & `oof_fold_metrics_all_models.csv` | CD44 chosen in 9/15 folds (`209835_x_at` x7, `212014_x_at` x2) |
| **Table S3** (All 8 primary + 3 ER+ Nadeau–Bengio t-tests) | `nadeau_bengio_all_comparisons.csv` & `nadeau_bengio_er_positive.csv` | Primary $N=248$ (`df = 14`, `cf = 0.3192`) & ER+ $N=186$ (`df = 14`, `cf = 0.3167`: CD44 vs RF `p = 0.172`, LogReg `p = 0.035`, SVM `p = 0.022`) |
| **Table S4** (Top-20 RF permutation importance) | `importance_stability_RF.csv` | Top 20 probes by 15-fold mean AUC drop across seeds 42, 123, 456 |
| **Table S5a** (Full-cohort $N=248$ Youden tuning) | `full_cohort_youden_summary.csv` & `full_cohort_youden_folds.csv` | RF Sens `{fc.loc['RF', 'sens_05_str']}` -> `{fc.loc['RF', 'sens_cal_str']}` (`t* = {fc.loc['RF', 't_star_str']}`) |
| **Table S5b** (ER+ subgroup $N=186$ Youden tuning) | `er_positive_subgroup_and_thresholds.csv` | ER+ CD44 AUC `{er.loc['CD44 Mean Baseline (8 probes)', 'ROC-AUC']}`, RF `{er.loc['Random Forest (22,283 probes)', 'ROC-AUC']}` (Sens `{er.loc['Random Forest (22,283 probes)', 'Sens @ Youden t*']}`) |
| **Table S6** (Cross-seed Jaccard stability) | `importance_stability_RF.csv` | Shared: `{M['ov_42_123']}/20`, `{M['ov_42_456']}/20`, `{M['ov_123_456']}/20`; Mean `J = {M['j_mean']}` |
| **Table S7** (Real leakage & 10-draw noise) | `leakage_and_noise_benchmark.csv` | In-fold noise (10 draws): `{lk_noise.loc['Strict in-fold screening (10 noise draws)', 'logreg_str']}` / `{lk_noise.loc['Strict in-fold screening (10 noise draws)', 'rf_str']}` / `{lk_noise.loc['Strict in-fold screening (10 noise draws)', 'svm_str']}`; Global noise k=50: `{lk_noise.loc['Global un-nested screening (k = 50)', 'logreg_str']}` / `{lk_noise.loc['Global un-nested screening (k = 50)', 'rf_str']}` / `{lk_noise.loc['Global un-nested screening (k = 50)', 'svm_str']}` |
| **Table S8** (27-item TRIPOD+AI checklist) | `Supplementary_Tables.docx` | Complete 27-item reporting checklist (Collins et al., BMJ 2024;385:e078378) |
| **Secondary $N=286$ sensitivity** | `results_table_secondary.csv` | RF `{M['sec'].loc['RF', 'AUC']}`, Elastic-Net `{M['sec'].loc['LogReg', 'AUC']}`, RBF-SVM `{M['sec'].loc['SVM', 'AUC']}` |
| **GSE12276 external audit** | `GSE12276_feasibility_report.md` & `GSE12276_header.txt` | $N = 204$ GPL570; `other` ($n=169$), `local` ($n=19$), `brain+other` ($n=8$), `brain` ($n=8$), 0 isolated bone events |
"""
    out_p = BASE_DIR / "TRACEABILITY_SUMMARY.md"
    out_p.write_text(md, encoding="utf-8")
    print(f"[+] Saved: {out_p}")


def main():
    write_gse12276_report()
    M = load_metrics_bundle()
    ms_counts = build_manuscript(M)
    print(f"[+] Saved {MANUSCRIPT_FILENAME} ({ms_counts})")
    build_title_page(ms_counts)
    write_traceability_summary(M)


if __name__ == "__main__":
    main()
