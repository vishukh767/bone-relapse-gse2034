#!/usr/bin/env python3
"""
build_cbm_submission.py

Rebuilds all submission deliverables cleanly from repository CSV outputs for
Computers in Biology and Medicine (Elsevier) with uniform typography
(Times New Roman 12 pt, double-spaced, 2.5 cm margins, justified body,
3-line booktabs tables) and human-grade research prose:
1. GSE12276_feasibility_report.md (updated with Harrell et al. 2012 audit)
2. Information_leakage_selection_bias_and_parsimonious_baselines_in_microarray-based_breast_cancer_bone_metastasis_prediction.docx
3. Title_Page.docx
4. Highlights.docx (<= 85 characters per bullet)
5. TRACEABILITY_SUMMARY.md
"""

import io
import shutil
from pathlib import Path

from PIL import Image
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
HIGHLIGHTS_FILENAME = "Highlights.docx"
GITHUB_URL = "https://github.com/vishukh767/bone-relapse-gse2034"
GSE2034_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034"
GSE12276_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276"
GSE2603_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2603"
HARRELL_DOI_URL = "https://doi.org/10.1007/s10549-011-1619-7"


# ==============================================================================
# FORMATTING HELPERS (CBM: TIMES NEW ROMAN 12 PT, DOUBLE-SPACED)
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
    df_ext = pd.read_csv(BASE_DIR / "external_validation_results.csv")
    df_stagea_counts = pd.read_csv(BASE_DIR / "stage_a_harrell_cohort_counts.csv").set_index("GEO")
    df_stagea_ov = pd.read_csv(BASE_DIR / "stage_a_emc_overlap_verified.csv")
    df_stagea_26 = pd.read_csv(BASE_DIR / "stage_a_gse2603_crosscheck.csv")
    df_stagea_dup26 = pd.read_csv(BASE_DIR / "stage_a_gse2603_duplicate_audit.csv")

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
        "ext": df_ext,
        "sa_counts": df_stagea_counts,
        "sa_ov": df_stagea_ov,
        "sa_26": df_stagea_26,
        "sa_dup26": df_stagea_dup26,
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
    report_text = r"""# External Validation Feasibility & Label Audit Report: GEO GSE12276 and GSE2603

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
"""
    out_p = BASE_DIR / "GSE12276_feasibility_report.md"
    out_p.write_text(report_text.lstrip(), encoding="utf-8")
    print(f"[+] Saved: {out_p}")


# ==============================================================================
# 2. SINGLE-ANONYMIZED MANUSCRIPT BUILDER (Computers in Biology and Medicine)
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

    # Single-Anonymized Header (Title, Running Title, Authors, Affiliations)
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
    apply_text_styling(p_run, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.CENTER)

    p_auth = doc.add_paragraph()
    p_auth.add_run("Vishwas Khandelwal").bold = True
    p_auth.add_run("1").font.superscript = True
    p_auth.add_run(", ")
    p_auth.add_run("Parneeta Chaudhary").bold = True
    p_auth.add_run("2,*").font.superscript = True
    apply_text_styling(p_auth, font_size=12, line_spacing=2.0, space_after=4, align=WD_ALIGN_PARAGRAPH.CENTER)

    p_aff = doc.add_paragraph()
    p_aff.add_run("1 ").font.superscript = True
    p_aff.add_run("Department of Computer Science and Engineering, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India\n")
    p_aff.add_run("2 ").font.superscript = True
    p_aff.add_run("Department of Applied Sciences and Humanities, Vivekananda Institute of Professional Studies – Technical Campus (VIPS-TC), Delhi 110034, India")
    apply_text_styling(p_aff, font_size=12, line_spacing=2.0, space_after=4, align=WD_ALIGN_PARAGRAPH.CENTER)

    p_corr = doc.add_paragraph()
    p_corr.add_run("*Corresponding author: ").bold = True
    p_corr.add_run("Parneeta Chaudhary; Email: parneeta@vips.edu")
    apply_text_styling(p_corr, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.CENTER)

    # Extract external validation helpers for concise Abstract, Results 3.5, and Table 3
    ext_df = M["ext"]
    ext_12p = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) Primary [local-only controls]"].set_index("model_key")
    ext_12s = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) Secondary [bone vs all non-bone]"].set_index("model_key")
    ext_26p = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 deduplicated) Primary [GEO relapse-free]"].set_index("model_key")
    ext_26h = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 deduplicated) Primary [Harrell Any=0 controls]"].set_index("model_key")
    ext_26s = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 deduplicated) Secondary [bone vs all non-bone]"].set_index("model_key")
    ext_26alt = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 alt-keep deduplicated) Primary [GEO relapse-free]"].set_index("model_key")
    ext_26_82 = ext_df[ext_df["eval_label"] == "GSE2603 (MSK82 un-deduplicated sensitivity) Primary [GEO relapse-free]"].set_index("model_key")
    ext_12er = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) ER+ Primary [ER+-trained frozen]"].set_index("model_key")
    ext_12er_f = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) ER+ Primary [Full-cohort frozen]"].set_index("model_key")
    ext_26er = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 deduplicated) ER+ Primary GEO [ER+-trained frozen]"].set_index("model_key")
    ext_26er_f = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 deduplicated) ER+ Primary GEO [Full-cohort frozen]"].set_index("model_key")

    # Concise CBM Abstract (<= 250 words)
    add_heading_1(doc, "Abstract")
    abs_text = (
        f"A published bone metastasis classifier built on pooled microarray cohorts including GSE2034 reported an area under the receiver operating characteristic curve (ROC-AUC) of 0.858–0.921, whereas cross-cohort evaluation yields lower accuracy. "
        f"We audited repeated nested cross-validation (5×5 outer folds across three seeds) on GSE2034 (69 bone relapses vs. 179 relapse-free controls) using Elastic-Net logistic regression, Random Forest (RF), and RBF-SVM. "
        f"Normalization, ANOVA screening, class weights, and Youden threshold calibration remained inside training folds. "
        f"In GSE2034, multivariate models achieved ROC-AUCs of {svm_auc_m}–{rf_auc_m} (permutation p <= 0.020), comparable to an in-fold single probe (AUC 0.627; p = {p_inf}) and an 8-probe CD44 baseline (AUC 0.704; p = {p_cd44}). "
        f"Top-20 RF rankings diverged across seeds (mean Jaccard J = {M['j_mean']}), while un-nested screening inflated real-data AUCs to {lk_min}–{lk_max} and Gaussian noise to {nk_min}–{nk_max}. "
        f"Frozen GSE2034 models were tested externally on non-overlapping Erasmus MC GSE12276 (102 bone vs. 19 local-only controls) and deduplicated MSKCC GSE2603 (N = 79; 14 bone vs. 53 controls). "
        f"Discrimination partly replicated in the same-institution GSE12276 cohort for RF (AUC {ext_12p.loc['RF', 'auc']:.3f}, 95% CI {ext_12p.loc['RF', 'delong_ci_lo']:.3f}–{ext_12p.loc['RF', 'delong_ci_hi']:.3f}), single-probe CD44 ({ext_12p.loc['InFoldSingle', 'auc']:.3f}), and untrained CD44 ({ext_12p.loc['CD44_mean', 'auc']:.3f}). "
        f"Elastic-Net did not replicate ({ext_12p.loc['LogReg', 'auc']:.3f}, 95% CI {ext_12p.loc['LogReg', 'delong_ci_lo']:.3f}–{ext_12p.loc['LogReg', 'delong_ci_hi']:.3f}), all-control AUCs fell to {ext_12s.loc['LogReg', 'auc']:.3f}–{ext_12s.loc['RF', 'auc']:.3f}, and no model exceeded chance on GSE2603 ({ext_26p.loc['InFoldSingle', 'auc']:.3f}–{ext_26p.loc['SVM', 'auc']:.3f}). "
        f"Overall, multi-gene classifiers offered no validated advantage over single-probe baselines. Strict in-fold validation and multi-center testing remain essential."
    )
    add_body_p(doc, abs_text, space_after=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    p_kw = doc.add_paragraph()
    r_k = p_kw.add_run("Keywords: ")
    r_k.bold = True
    p_kw.add_run("Breast cancer; Bone metastasis; Information leakage; External validation; Machine learning; Biomarker stability.")
    apply_text_styling(p_kw, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    # 1. Introduction (CBM order: abbreviations defined on first use)
    add_heading_1(doc, "1. Introduction")
    add_body_p(
        doc,
        "Bone is the most frequent site of distant recurrence in breast cancer, especially in estrogen receptor-positive (ER+) disease [1]. "
        "Early markers of bone tropism help select candidates for adjuvant bisphosphonate therapy [2]. "
        "Since 2005, Gene Expression Omnibus (GEO) cohort GSE2034 has served as a primary testbed for predictive modeling [3]. "
        "The cohort profiles 286 lymph-node-negative primary breast tumors from patients who received no adjuvant systemic therapy on Affymetrix HG-U133A microarrays [3]."
    )
    add_body_p(
        doc,
        "Machine learning (ML) pipelines apply Random Forest (RF), radial basis function Support Vector Machines (RBF-SVM), penalized regression, "
        "and neural networks to microarray cohorts and frequently report high discrimination. "
        "For example, Albaradei et al. [4] pooled five GEO cohorts including GSE2034 and selected differentially expressed genes via ImaGEO across 370 tumors. "
        "On an 80/20 split (296 train, 74 validation), their classifier achieved ROC-AUCs of 0.921 internally and 0.858 on TCGA data. "
        "By contrast, Zhou and Liu [5] trained a Dysregulated Pathway Based prediction Model (DPBM) on pooled external cohorts (GSE12276, GSE2603, and NKI295). "
        "When evaluated independently on GSE2034, DPBM achieved an AUC of 0.61 compared with 0.60 for comparator SVM classifiers (Table 3 of [5]). "
        "Random gene sets also frequently match published signatures in breast cancer outcome prediction [6]."
    )
    add_body_p(
        doc,
        "Sample-constrained transcriptomics (p = 22,283 probes; n = 69 bone events in GSE2034) amplifies selection bias and ranking instability. "
        "Analysis of variance (ANOVA) or differential-expression screening across all samples prior to data partitioning leaks test labels into the feature set "
        "and inflates cross-validated AUC upward [7–9]. Sample perturbations also reorder top feature lists because hundreds of transcripts share narrow correlations with outcome [10]. "
        "Multivariate ensembles are also rarely benchmarked against single-gene comparators trained on identical folds. "
        "If a 22,283-probe ensemble shows no gain over one in-fold transcript, the extra parameters fit fold noise."
    )
    add_body_p(
        doc,
        "We audited Elastic-Net logistic regression, RF, and RBF-SVM on GSE2034 under a 15-fold repeated nested cross-validation design. "
        "Comparators were an unbiased in-fold single probe and a literature CD44 baseline tested via the Nadeau–Bengio corrected t-test. "
        "We also examined ER+ subgroup retraining, in-fold Youden threshold calibration, cross-seed feature stability via Jaccard similarity (J) "
        "and Shapley Additive Explanations (SHAP), and synthetic Gaussian noise leakage. "
        "Using organ-specific relapse annotations compiled by Harrell et al. [11], we further froze GSE2034 models and tested external generalization "
        "in non-overlapping Erasmus MC (GSE12276) and deduplicated Memorial Sloan Kettering Cancer Center (MSKCC; GSE2603) cohorts."
    )

    # 2. Materials and methods
    add_heading_1(doc, "2. Materials and methods")

    add_heading_2(doc, "2.1. Discovery cohort curation and ethics statement")
    add_body_p(
        doc,
        "Expression profiles and clinical annotations came from NCBI GEO accession GSE2034 (Affymetrix HG-U133A, GPL96, 22,283 probes; 286 lymph-node-negative primary tumors without adjuvant systemic therapy) [3]. "
        "Because all datasets are public and de-identified, institutional review board approval and informed consent were not required. "
        "Raw MAS5 intensities from the series matrix underwent log2(x + 1) transformation, clinical metadata came from the GEO SOFT file, and arrays were linked cleanly by GSM accession."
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
        "All modeling and validation pipelines adhered to the TRIPOD+AI reporting guideline [12]. "
        "Three random seeds (42, 123, 456) generated 15 stratified five-fold outer splits (n_train = 198–199, n_test = 49–50 in primary runs; n_train = 148–149, n_test = 37–38 in ER+ runs). "
        "Inner five-fold validation tuned ROC-AUC hyperparameters. "
        "In-fold pipelines applied StandardScaler variance normalization, ANOVA F-test probe filtering (SelectKBest, k in {50, 200}), "
        "and inverse-frequency class weights (~1:2.6) strictly inside training partitions so outer test folds remained isolated."
    )
    add_body_p(
        doc,
        "Three scikit-learn [13] classifiers were evaluated: Elastic-Net logistic regression (SAGA solver, L1 ratio 0.5, balanced weights, C in {0.01, 0.1, 1.0}), "
        "Random Forest (100 trees, balanced subsample weights, leaf size >= 3, depth in {5, None}), and RBF-SVM (balanced weights, Platt scaling, C in {0.1, 1.0, 10.0}). "
        "Evaluation metrics were computed at the default 0.50 cutoff and at an inner Youden threshold t* (J_Youden = sensitivity + specificity - 1) [14] across N = 248 and ER+ N = 186 without using test-fold labels."
    )

    add_heading_2(doc, "2.3. Single-feature baselines and statistical testing")
    add_body_p(
        doc,
        "Because whole-cohort candidate selection introduces bias, our primary comparator selected the single probe "
        "with the highest training-fold ANOVA F-statistic (SelectKBest, k = 1) and fit balanced logistic regression. "
        "On identical outer splits, we tested clinical ER status alone, an 8-probe CD44 mean z-score, all eight CD44 probes (omitting RACGAP1 probe 222077_s_at), and ER plus CD44. "
        "The canonical CD44 set comprised probes 204489_s_at, 204490_s_at, 209835_x_at, 210916_s_at, 212014_x_at, 212063_at, 216056_at, and 217523_at. "
        "Pairwise comparisons used the Nadeau–Bengio [15] corrected resampled t-test (K = 15, n_train = 198–199, n_test = 49–50, df = 14; ER+ n_test = 37–38). "
        "Global above-chance signal was tested with 100 label permutations on seed 42 via the Phipson–Smyth estimator p = (b + 1)/(m + 1) [16]."
    )

    add_heading_2(doc, "2.4. Feature stability, information leakage, and code repository")
    add_body_p(
        doc,
        "Out-of-fold permutation importance (5 shuffles per selected probe; drop in test AUC) quantified RF feature weights across all 15 splits. "
        "TreeSHAP attributions [17] supplemented these rankings on seed 42. Cross-seed overlap among top-20 RF probes was measured by pairwise Jaccard similarity "
        "J(A, B) = |A ∩ B| / |A ∪ B|. To measure selection leakage, we compared strict in-fold screening against global pre-selection (k in {50, 200} across all 248 patients) "
        "on GSE2034 and 10 synthetic N(0, 1) Gaussian noise draws (248 x 22,283). "
        f"All analysis scripts, out-of-fold predictions, external validation outputs, and verification checks are publicly available at {GITHUB_URL}."
    )

    add_heading_2(doc, "2.5. External validation cohorts and frozen evaluation protocol")
    add_body_p(
        doc,
        f"Raw GEO metadata for GSE12276 [18] pool non-brain metastases into an undifferentiated 'other' label. "
        f"Harrell et al. [11] compiled organ-specific first relapse annotations across 855 primary tumors, referenced as Supplemental Table 2 in their text and archived on worksheet 'Supplemental Table 3' of their published workbook ({HARRELL_DOI_URL}). "
        f"Those annotations enabled external testing on GSE12276 (EMC192, N = 192; {GSE12276_URL}) and GSE2603 (MSK82, 82 primary tumors before deduplication; {GSE2603_URL}). "
        f"In GSE2034, Harrell et al. record 191 distant-relapse-free patients (Any relapse = 0) and 26 non-bone relapses, whereas GEO discovery metadata list 179 relapse-free controls and 38 non-bone relapses. "
        f"Twelve non-bone GEO relapses are coded as Any relapse = 0 in Harrell's table, while both sources agree on all 69 bone relapses. "
        f"Discovery analyses therefore use GEO's GSE2034 endpoints, whereas external validation uses Harrell's organ-specific definitions cross-checked against GEO in GSE2603. "
        f"Both analyses contrast bone relapse against distant relapse-free patients in primary runs and retain other-site relapses in secondary sensitivity runs. "
        f"All 19 distant-relapse-free (Any relapse = 0) tumors in EMC192 carry local recurrence annotations in GEO. "
        f"We omitted NKI295 (295 tumors on an Agilent array) to keep exact Affymetrix probe correspondence across all 22,277 shared GPL96/GPL570 probes (zero missing values)."
    )
    add_body_p(
        doc,
        "Nodal status and systemic therapy differed markedly across the three Affymetrix cohorts (Supplementary Table S9a). "
        "All 286 GSE2034 tumors were lymph-node-negative and untreated with adjuvant therapy [3], and GEO omits nodal status for GSE12276 while Harrell codes all 192 EMC192 tumors as node-negative (with 46 chemotherapy and 36 hormone therapy recipients). "
        "By contrast, 54 of 82 primary GSE2603 tumors (65.9%; 51 of 79 [64.6%] after deduplication) were lymph-node-positive, with 25 chemotherapy and 10 hormone therapy recipients. "
        "Because GSE2034 and GSE12276 share Erasmus MC provenance, we audited overlap using CEL filenames (stripping 'JA-' prefixes and leading zeros), exact survival months, and z-score expression correlations across the 22,277 shared probes. "
        "That check detected 11 shared Erasmus MC patients in raw GEO GSE12276 (r_z = 0.384–0.540, all rank #1 of 286). "
        "Harrell et al. had already excluded all 11 duplicates plus GSM308390, leaving zero overlap in EMC192 (102 bone, 71 other-site, 19 local-only; 116 ER+, 73 ER−, 3 missing)."
    )
    add_body_p(
        doc,
        "In GSE2603 [19], removing 22 MDA-MB-231 cell-line arrays and 17 tumors lacking follow-up yielded 82 primary tumors. "
        "GEO ('bm event', 'path er status') matched Harrell et al. on all 82 tumors for bone relapse (14 positive, 68 negative) and ER status (46 ER+, 36 ER−), while three non-bone cases (GSM50062, GSM50100, GSM50102) differed on overall relapse (GEO met event = 1 vs. Harrell Any relapse = 0). "
        "Three pairs showed identical multi-decimal clinical records (age, tumor size, positive and total nodes, ER status, follow-up): B114-T/B95-T (GSM50035/GSM50103), B85-T/B86-T (GSM50086/GSM50087), and B104-T/B105-T (GSM50074/GSM50075; PR differed). "
        "Across all 3,321 cohort pairs, low-to-moderate correlations (raw r = 0.8834–0.8857; z-score r = 0.1058–0.2164 vs. cohort max 0.5861) and discordant PAM50 subtypes on two pairs (Her2/LumB and LumA/Claudin-low) ruled out array re-hybridization (Supplementary Table S9d). "
        "To avoid non-independent clinical outcomes from probable bilateral or multifocal tumors, we conservatively excluded the second array of each pair (GSM50103, GSM50087, GSM50075) before z-scoring. "
        "The deduplicated GSE2603 cohort (N = 79) was tested under GEO relapse-free controls (14 vs. 53), Harrell Any = 0 controls (14 vs. 56), and all non-bone controls (14 vs. 65), alongside alternate-member (N = 79) and un-deduplicated (N = 82) sensitivity runs."
    )
    add_body_p(
        doc,
        "External validation followed a fixed, non-iterative protocol. Raw MAS5 intensities from GSE12276 and deduplicated GSE2603 (N = 79) were log2(x + 1)-transformed and standardized probe-wise within each cohort (mean 0, SD 1). "
        "Next, an untrained CD44 score multiplied the within-cohort 8-probe mean z-score by -1 so lower CD44 indicated higher risk (direction fixed from GSE2034). "
        "Elastic-Net, RF, RBF-SVM, and the single-probe selector (k = 1) were then fit once on primary GSE2034 (N = 248 across 22,277 shared probes; inner 5-fold CV only) and frozen. "
        "ER+ subsets were scored using both ER+-retrained (N = 186) and full-cohort frozen pipelines, and 95% confidence intervals (CIs) were estimated with DeLong's nonparametric method [20, 21] and 2,000 stratified bootstraps."
    )

    # 3. Results
    add_heading_1(doc, "3. Results")

    add_heading_2(doc, "3.1. Nested cross-validation performance and permutation null tests")
    add_body_p(
        doc,
        f"Multivariate models stayed below 0.70 ROC-AUC (Table 1; Figure 1A; Supplementary Table S1). "
        f"RF achieved a mean AUC of {rf_auc} (pooled {M['pooled']['RF']}), Elastic-Net {lr_auc} (pooled {M['pooled']['LogReg']}), and RBF-SVM {svm_auc} (pooled {M['pooled']['SVM']}). "
        f"At the 0.50 cutoff, sensitivity remained low for RF ({rf_sens}) and RBF-SVM ({svm_sens}), while balanced accuracy spanned 0.585–0.601. "
        f"In-fold Youden cutoffs t* lifted RF sensitivity to {fc_rf_scal} (t* = {fc_rf_t}) and Elastic-Net sensitivity to {fc_lr_scal} (t* = {fc_lr_t}). "
        f"RBF-SVM reached {fc_svm_scal} at t* = {fc_svm_t}, while specificity across architectures ranged from {fc_rf_sp} to {fc_lr_sp} (Supplementary Table S5a). "
        f"A secondary contrast retaining all 217 non-bone controls (N = 286) lowered AUCs to {sec.loc['RF', 'AUC']} (RF), {sec.loc['LogReg', 'AUC']} (Elastic-Net), and {sec.loc['SVM', 'AUC']} (RBF-SVM). "
        f"Across 100 label permutations on seed 42, null AUCs centered near 0.50 (Elastic-Net {null_lr_str}; RF {null_rf_str}; RBF-SVM {null_svm_str}). "
        f"Seed-42 real AUCs exceeded all 100 shuffles for RF ({nl.loc['RF', 'seed42_real_auc']:.3f}; p < 0.01, exact p = {nl.loc['RF', 'empirical_p']:.4f}) and "
        f"RBF-SVM ({nl.loc['SVM', 'seed42_real_auc']:.3f}; p < 0.01, exact p = {nl.loc['SVM', 'empirical_p']:.4f}). Elastic-Net exceeded 99 of 100 shuffles "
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
        f"Neither eight CD44 probes (p = {p_cd44_8}) nor clinical ER plus CD44 (p = {p_er_cd44}) differed significantly from RF, though statistical power across 15 folds remains limited."
    )

    add_heading_2(doc, "3.3. ER-positive subgroup analysis and subgroup calibration")
    add_body_p(
        doc,
        f"Within ER+ tumors alone (N = 186; 57 bone events, 129 controls; Supplementary Table S5b), all four pipelines were retrained from scratch "
        f"across 15 repeated nested splits (n_train = 148–149, n_test = 37–38). Retrained multivariate AUCs fell to {er_rf} for RF, {er_svm} for RBF-SVM, "
        f"and {er_lr} for Elastic-Net. By contrast, univariate CD44 reached AUC {er_cd44} (balanced accuracy {er_cd44_ba}), with lower expression in bone-relapse "
        f"cases (mean log2 8.873 vs. 9.437). Under the ER+ Nadeau–Bengio t-test (df = 14; Supplementary Table S3), CD44 exceeded Elastic-Net ({nb_er_lr}) and RBF-SVM ({nb_er_svm}). "
        f"However, its difference against RF was not statistically significant ({nb_er_rf}). "
        f"Subgroup cutoffs (mean t* = 0.236–0.368) lifted sensitivity from {er_rf_s05} to {er_rf_scal} (RF) and {er_lr_s05} to {er_lr_scal} (Elastic-Net), while RBF-SVM rose from {er_svm_s05} to {er_svm_scal}."
    )

    add_heading_2(doc, "3.4. Feature ranking instability and selection bias")
    add_body_p(
        doc,
        f"Top-20 RF permutation rankings shifted sharply across random seeds (Figure 1D; Supplementary Tables S4 and S6). "
        f"Pairwise probe overlap was {M['ov_42_123']}/20 (seeds 42 vs. 123; J = {M['j_42_123']}), {M['ov_42_456']}/20 (42 vs. 456; J = {M['j_42_456']}), "
        f"and {M['ov_123_456']}/20 (123 vs. 456; J = {M['j_123_456']}). These pairings gave a mean overlap of {M['ov_mean']}/20 (J = {M['j_mean']}). "
        f"Only 209831_x_at (DNASE2) and 203429_s_at (SUCO) appeared in all three top-20 lists. Four CD44 probes ranked in the seed-42 TreeSHAP top 20 (Figure 2). "
        f"By contrast, osteoprotegerin (TNFRSF11B, 204933_s_at) survived screening in {M['tnf_folds']}/15 folds (mean AUC drop {M['tnf_drop']})."
    )
    add_body_p(
        doc,
        f"ANOVA screening across all 248 patients prior to cross-validation inflated real AUCs to {lk50_min}–{lk50_max} (k = 50) and {lk200_min}–{lk200_max} (k = 200; Figure 1B; Supplementary Table S7). "
        f"Synthetic N(0, 1) noise showed the same leakage jump. Strict in-fold screening across 10 independent noise draws stayed near 0.50 "
        f"(50 folds per model: Elastic-Net {nk_clean['logreg_str']}; RF {nk_clean['rf_str']}; RBF-SVM {nk_clean['svm_str']}). "
        f"Global pre-selection of 50 noise probes inflated AUCs to {nk_leak['logreg_str']} (Elastic-Net), {nk_leak['rf_str']} (RF), and {nk_leak['svm_str']} (RBF-SVM)."
    )

    add_heading_2(doc, "3.5. External validation on GSE12276 and GSE2603")
    add_body_p(
        doc,
        f"When fit on all primary GSE2034 tumors (22,277 shared probes), inner CV selected k = 200 probes for RF, Elastic-Net, and RBF-SVM. "
        f"On both full (N = 248) and ER+ (N = 186) cohorts, the single-probe baseline chose CD44 probe 209835_x_at. "
        f"In non-overlapping Erasmus MC GSE12276 primary contrasts (102 bone relapses vs. 19 local-only controls; Table 3; Figure 3A), "
        f"discrimination partly replicated for frozen RF ({ext_12p.loc['RF', 'auc_ci_str']}), RBF-SVM ({ext_12p.loc['SVM', 'auc_ci_str']}), single-probe CD44 ({ext_12p.loc['InFoldSingle', 'auc_ci_str']}), and untrained CD44 ({ext_12p.loc['CD44_mean', 'auc_ci_str']}). "
        f"By contrast, Elastic-Net did not replicate ({ext_12p.loc['LogReg', 'auc_ci_str']}, CI spanning 0.50). "
        f"When all 90 non-bone patients served as controls (N = 192; Figure 3B), AUCs compressed to {ext_12s.loc['LogReg', 'auc']:.3f}–{ext_12s.loc['RF', 'auc']:.3f} across comparators (RF {ext_12s.loc['RF', 'auc_ci_str']}; single-probe CD44 {ext_12s.loc['InFoldSingle', 'auc_ci_str']})."
    )
    add_body_p(
        doc,
        f"On the deduplicated MSKCC cohort GSE2603 (N = 79; 14 bone relapses vs. 53 GEO relapse-free controls), no model generalized above chance (Table 3; Figure 3). "
        f"Frozen multivariate AUCs were {ext_26p.loc['SVM', 'auc_ci_str']} for RBF-SVM, {ext_26p.loc['LogReg', 'auc_ci_str']} for Elastic-Net, and {ext_26p.loc['RF', 'auc_ci_str']} for RF. "
        f"Untrained CD44 ({ext_26p.loc['CD44_mean', 'auc_ci_str']}) and single-probe CD44 ({ext_26p.loc['InFoldSingle', 'auc_ci_str']}) stayed below 0.50 as well. "
        f"Harrell Any = 0 controls (14 vs. 56; {ext_26h['auc'].min():.3f}–{ext_26h['auc'].max():.3f}), alternate pair selection ({ext_26alt['auc'].min():.3f}–{ext_26alt['auc'].max():.3f}), all 82 arrays ({ext_26_82['auc'].min():.3f}–{ext_26_82['auc'].max():.3f}), and all 65 non-bone controls ({ext_26s['auc'].min():.3f}–{ext_26s['auc'].max():.3f}) gave concordant null results (Table S10a). "
        f"Within GSE12276 ER+ patients (74 vs. 11), full-cohort frozen RF scored {ext_12er_f.loc['RF', 'auc_ci_str']} and CD44 {ext_12er.loc['CD44_mean', 'auc_ci_str']}, while ER+-retrained pipelines scored {ext_12er['auc'].min():.3f}–{ext_12er['auc'].max():.3f}. "
        f"Within deduplicated GSE2603 ER+ patients (9 vs. 31), all pipelines remained between {ext_26er['auc'].min():.3f} and {ext_26er_f['auc'].max():.3f} (Supplementary Table S10b)."
    )

    # 4. Discussion (Stage D updates + Stage D.3 "may reflect")
    add_heading_1(doc, "4. Discussion")
    add_body_p(
        doc,
        f"GSE2034 bulk transcriptomics holds real but limited signal (permutation p <= 0.020; AUC {svm_auc_m}–{rf_auc_m}; Table 1). "
        f"Osteotropic spread depends on marrow-niche survival and dormancy exit [1, 22], and because whole-tumor biopsies average epithelial, immune, and stromal compartments, rare bone-tropic transcripts are attenuated in bulk RNA. "
        f"At 1:2.6 case-control imbalance, the 0.50 cutoff pinned RF sensitivity at {fc_rf_s05_m}, whereas in-fold Youden calibration lifted sensitivity to {fc_sens_range} (t* = {fc_t_range}; Supplementary Table S5a) and reduced specificity to {fc_rf_sp}–{fc_lr_sp}."
    )
    add_body_p(
        doc,
        f"Under the Nadeau–Bengio test, 22,283-probe models did not differ significantly from single-gene baselines across 15 folds (p = {p_inf} and p = {p_cd44}; Table 2), though statistical power remains limited. "
        f"In-fold selection picked CD44 in 9 of 15 splits (60%), and preclinical studies link CD44+CD24−/low tumor-initiating cells [23] and CD44-driven hyaluronan production to bone metastasis [24]. "
        f"In our SHAP and subgroup results, lower bulk CD44 expression tracked higher bone relapse risk in all GSE2034 patients and in ER+ disease (AUC {er_cd44}). "
        f"Because this inverse pattern persisted within ER+ tumors, ER subtype confounding is unlikely to fully explain it; instead, standard 3' probes aggregate CD44s and CD44v splice isoforms across mixed tumor and stromal cell populations. "
        f"Because ER+ pipelines were retrained from scratch on fewer patients (N = 186; 57 events), "
        f"their lower multivariate AUCs ({er_min}–{er_max}) may reflect both reduced training sample size and the removal of luminal-basal expression differences."
    )
    add_body_p(
        doc,
        f"Feature rankings shifted sharply across splits, with {M['div_pct']} of top-20 RF probes turning over between seeds (J = {M['j_mean']}). "
        f"Ein-Dor et al. [10] explained this instability: when sample sizes sit near 250, many transcripts share narrow correlation margins, so resampling reorders ranks. "
        f"Global screening of 50 to 200 probes before cross-validation yielded AUCs of {lk50_min}–{lk200_max} on real data and up to {nk_max} on Gaussian noise [7–9]. "
        f"This leakage behavior may partly explain why a pooled meta-analysis using pre-split gene filtering reported AUCs of 0.858–0.921 [4]."
    )
    add_body_p(
        doc,
        f"External validation confirmed both the boundaries of single-center generalization and the cross-cohort difficulty reported by Zhou and Liu (Table 3 of [5]). "
        f"Although raw GEO metadata for GSE12276 pooled non-brain metastases under an 'other' label, Harrell et al. [11] curated site-specific relapse indicators across cohorts. "
        f"Our duplicate audit verified that Harrell's EMC192 set excluded all 11 patients shared with GSE2034. "
        f"In that same-institution Erasmus MC cohort, discrimination partly replicated for frozen RF ({ext_12p.loc['RF', 'auc']:.3f}) and single-probe CD44 ({ext_12p.loc['InFoldSingle', 'auc']:.3f}) against local-recurrence controls, whereas Elastic-Net did not replicate ({ext_12p.loc['LogReg', 'auc']:.3f}, CI spanning 0.50). "
        f"When 71 non-bone distant metastases joined the control pool, AUCs compressed to {ext_12s.loc['LogReg', 'auc']:.3f}–{ext_12s.loc['RF', 'auc']:.3f}, near Zhou and Liu's independent GSE2034 AUC of 0.61 under the same control definition [5]. "
        f"In the deduplicated independent-center MSKCC cohort GSE2603 (N = 79), neither 200-probe models ({ext_26p.loc['RF', 'auc']:.3f}–{ext_26p.loc['SVM', 'auc']:.3f}) nor CD44 ({ext_26p.loc['CD44_mean', 'auc']:.3f}) exceeded chance. "
        f"These findings are subject to four methodological limitations. First, all 19 distant-relapse-free controls in EMC192 experienced local recurrences rather than remaining disease-free, and GSE12276 comes from Erasmus MC (same center as GSE2034) rather than an independent center like MSKCC. "
        f"Second, cohort risk profiles differ: GSE2034 comprises untreated, node-negative tumors, whereas 51 of 79 deduplicated GSE2603 tumors (64.6%) were node-positive and a subset received systemic therapy, which may contribute to cross-cohort differences. "
        f"Third, GSE2603 includes only 14 bone relapses, so wide CIs spanning chance (0.19–0.70) preclude firm conclusions from that cohort alone. "
        f"Fourth, compute cost restricted 100-permutation null runs to seed 42, and our audit evaluated binary endpoints rather than competing-risk survival models."
    )

    # 5. Conclusion
    add_heading_1(doc, "5. Conclusion")
    add_body_p(
        doc,
        f"On GSE2034, 22,283-probe classifiers achieved bone relapse discrimination (AUC {svm_auc_m}–{rf_auc_m}) that did not differ significantly from an in-fold single probe (p = {p_inf}) or CD44 (p = {p_cd44}). "
        f"Top-20 probe rankings shifted across seeds (mean Jaccard {M['j_mean']}), and un-nested screening inflated real AUCs to {lk_min}–{lk_max} and pure noise to {nk_min}–{nk_max}. "
        f"Frozen GSE2034 models only partly replicated in same-institution Erasmus MC tumors with local-recurrence controls (RF {ext_12p.loc['RF', 'auc']:.3f}; CD44 {ext_12p.loc['CD44_mean', 'auc']:.3f}; Elastic-Net {ext_12p.loc['LogReg', 'auc']:.3f}) and failed to exceed chance in deduplicated MSKCC GSE2603 ({ext_26p.loc['InFoldSingle', 'auc']:.3f}–{ext_26p.loc['SVM', 'auc']:.3f}). "
        f"Accordingly, reproducible transcriptomic classifiers must keep feature selection strictly in-fold, audit multi-seed stability, benchmark against single-gene baselines, and demonstrate external generalization across independent clinical centers."
    )

    # CBM Back-Matter Sections (Elsevier Guide for Authors order)
    add_heading_1(doc, "CRediT authorship contribution statement")
    add_body_p(
        doc,
        "Vishwas Khandelwal: Conceptualization, Methodology, Software, Formal analysis, Data curation, Investigation, Visualization, Writing – original draft, Writing – review & editing. "
        "Parneeta Chaudhary: Conceptualization, Methodology, Validation, Supervision, Project administration, Writing – review & editing."
    )

    add_heading_1(doc, "Declaration of competing interest")
    add_body_p(doc, "The authors declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.")

    add_heading_1(doc, "Funding")
    add_body_p(doc, "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.")

    add_heading_1(doc, "Ethics statement")
    add_body_p(
        doc,
        "This study analyzed publicly available, de-identified human gene expression and clinical records from NCBI GEO (GSE2034, GSE12276, GSE2603) and Harrell et al. (2012). "
        "Institutional review board approval and informed consent were not required."
    )

    add_heading_1(doc, "Data and code availability")
    add_body_p(
        doc,
        f"Microarray datasets analyzed in this study are publicly available at NCBI GEO under accessions GSE2034 ({GSE2034_URL}), GSE12276 ({GSE12276_URL}), and GSE2603 ({GSE2603_URL}). "
        f"Curated organ-specific relapse annotations are publicly available in Supplemental Table 3 of Harrell et al. ({HARRELL_DOI_URL}). "
        f"All analysis scripts, out-of-fold predictions, external validation outputs, and automated verification checks are publicly available at {GITHUB_URL}."
    )

    add_heading_1(doc, "Acknowledgements")
    add_body_p(doc, "The authors thank the investigators who generated and publicly archived the GSE2034, GSE12276, GSE2603, and Harrell et al. curated breast cancer cohorts.")

    add_heading_1(doc, "Declaration of Generative AI and AI-assisted technologies in the writing process")
    add_body_p(
        doc,
        "During the preparation of this work the authors used large language model tools (Google Gemini and Anthropic Claude) in order to assist with Python code refactoring, pipeline verification, and manuscript copy-editing. "
        "After using these tools, the authors reviewed, verified, and edited the content as needed and take full responsibility for the content of the publication."
    )

    # References (24 Crossref-verified references in Elsevier numbered style)
    add_heading_1(doc, "References")
    refs = [
        "[1] K.N. Weilbaecher, T.A. Guise, L.K. McCauley, Cancer to bone: a fatal attraction, Nat. Rev. Cancer 11 (6) (2011) 411–425. https://doi.org/10.1038/nrc3055",
        "[2] Early Breast Cancer Trialists' Collaborative Group (EBCTCG), Adjuvant bisphosphonate treatment in early breast cancer: meta-analyses of individual patient data from randomised trials, Lancet 386 (10001) (2015) 1353–1361. https://doi.org/10.1016/S0140-6736(15)60908-4",
        "[3] Y. Wang, J.G.M. Klijn, Y. Zhang, A.M. Sieuwerts, M.P. Look, F. Yang, et al., Gene-expression profiles to predict distant metastasis of lymph-node-negative primary breast cancer, Lancet 365 (9460) (2005) 671–679. https://doi.org/10.1016/S0140-6736(05)17947-1",
        "[4] S. Albaradei, M. Uludag, M.A. Thafar, T. Gojobori, M. Essack, X. Gao, Predicting Bone Metastasis Using Gene Expression-Based Machine Learning Models, Front. Genet. 12 (2021) 771092. https://doi.org/10.3389/fgene.2021.771092",
        "[5] X. Zhou, J. Liu, A computational model to predict bone metastasis in breast cancer by integrating the dysregulated pathways, BMC Cancer 14 (2014) 618. https://doi.org/10.1186/1471-2407-14-618",
        "[6] D. Venet, J.E. Dumont, V. Detours, Most Random Gene Expression Signatures Are Significantly Associated with Breast Cancer Outcome, PLoS Comput. Biol. 7 (10) (2011) e1002240. https://doi.org/10.1371/journal.pcbi.1002240",
        "[7] R. Simon, M.D. Radmacher, K. Dobbin, L.M. McShane, Pitfalls in the Use of DNA Microarray Data for Diagnostic and Prognostic Classification, J. Natl. Cancer Inst. 95 (1) (2003) 14–18. https://doi.org/10.1093/jnci/95.1.14",
        "[8] S. Varma, R. Simon, Bias in error estimation when using cross-validation for model selection, BMC Bioinformatics 7 (2006) 91. https://doi.org/10.1186/1471-2105-7-91",
        "[9] S. Kapoor, A. Narayanan, Leakage and the reproducibility crisis in machine-learning-based science, Patterns 4 (9) (2023) 100804. https://doi.org/10.1016/j.patter.2023.100804",
        "[10] L. Ein-Dor, O. Zuk, E. Domany, Thousands of samples are needed to generate a robust gene list for predicting outcome in cancer, Proc. Natl. Acad. Sci. U.S.A. 103 (15) (2006) 5923–5928. https://doi.org/10.1073/pnas.0601231103",
        "[11] J.C. Harrell, A. Prat, J.S. Parker, C. Fan, X. He, L. Carey, et al., Genomic analysis identifies unique signatures predictive of brain, lung, and liver relapse, Breast Cancer Res. Treat. 132 (2) (2012) 523–535. https://doi.org/10.1007/s10549-011-1619-7",
        "[12] G.S. Collins, K.G.M. Moons, P. Dhiman, R.D. Riley, A.L. Beam, B. Van Calster, et al., TRIPOD+AI statement: updated guidance for reporting clinical prediction models that use regression or machine learning methods, BMJ 385 (2024) e078378. https://doi.org/10.1136/bmj-2023-078378",
        "[13] F. Pedregosa, G. Varoquaux, A. Gramfort, V. Michel, B. Thirion, O. Grisel, et al., Scikit-learn: Machine learning in Python, J. Mach. Learn. Res. 12 (2011) 2825–2830. https://jmlr.org/papers/v12/pedregosa11a.html",
        "[14] W.J. Youden, Index for rating diagnostic tests, Cancer 3 (1) (1950) 32–35. https://doi.org/10.1002/1097-0142(1950)3:1<32::aid-cncr2820030106>3.0.co;2-3",
        "[15] C. Nadeau, Y. Bengio, Inference for the Generalization Error, Mach. Learn. 52 (3) (2003) 239–281. https://doi.org/10.1023/A:1024068626366",
        "[16] B. Phipson, G.K. Smyth, Permutation P-values Should Never Be Zero: Calculating Exact P-values When Permutations Are Randomly Drawn, Stat. Appl. Genet. Mol. Biol. 9 (1) (2010) Article 39. https://doi.org/10.2202/1544-6115.1585",
        "[17] S.M. Lundberg, G. Erion, H. Chen, A. DeGrave, J.M. Prutkin, B. Nair, et al., From local explanations to global understanding with explainable AI for trees, Nat. Mach. Intell. 2 (1) (2020) 56–67. https://doi.org/10.1038/s42256-019-0138-9",
        "[18] P.D. Bos, X.H. Zhang, C. Nadal, W. Shu, R.R. Gomis, D.X. Nguyen, et al., Genes that mediate breast cancer metastasis to the brain, Nature 459 (7249) (2009) 1005–1009. https://doi.org/10.1038/nature08021",
        "[19] A.J. Minn, G.P. Gupta, P.M. Siegel, P.D. Bos, W. Shu, D.D. Giri, et al., Genes that mediate breast cancer metastasis to lung, Nature 436 (7050) (2005) 518–524. https://doi.org/10.1038/nature03799",
        "[20] E.R. DeLong, D.M. DeLong, D.L. Clarke-Pearson, Comparing the Areas under Two or More Correlated Receiver Operating Characteristic Curves: A Nonparametric Approach, Biometrics 44 (3) (1988) 837–845. https://doi.org/10.2307/2531595",
        "[21] X. Sun, W. Xu, Fast Implementation of DeLong's Algorithm for Comparing the Areas Under Correlated Receiver Operating Characteristic Curves, IEEE Signal Process. Lett. 21 (11) (2014) 1389–1393. https://doi.org/10.1109/LSP.2014.2337313",
        "[22] Y. Kang, P.M. Siegel, W. Shu, M. Drobnjak, S.M. Kakonen, C. Cordón-Cardo, et al., A multigenic program mediating breast cancer metastasis to bone, Cancer Cell 3 (6) (2003) 537–549. https://doi.org/10.1016/s1535-6108(03)00132-6",
        "[23] M. Al-Hajj, M.S. Wicha, A. Benito-Hernandez, S.J. Morrison, M.F. Clarke, Prospective identification of tumorigenic breast cancer cells, Proc. Natl. Acad. Sci. U.S.A. 100 (7) (2003) 3983–3988. https://doi.org/10.1073/pnas.0530291100",
        "[24] T. Hiraga, S. Ito, H. Nakamura, Cancer Stem-like Cell Marker CD44 Promotes Bone Metastases by Enhancing Tumorigenicity, Cell Motility, and Hyaluronan Production, Cancer Res. 73 (13) (2013) 4112–4122. https://doi.org/10.1158/0008-5472.CAN-12-3801",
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
    add_body_p(
        doc,
        "Figure 3. External validation of frozen GSE2034 pipelines and no-training CD44 baseline across non-overlapping GSE12276 (EMC192) and deduplicated GSE2603 (N = 79) cohorts. "
        "(A) Primary contrast (bone relapse vs. distant-relapse-free controls) comparing GSE2034 15-fold nested cross-validation (squares, mean ± 1 SD) with frozen external validation on GSE12276 (102 bone vs. 19 local-only controls) and deduplicated GSE2603 (14 bone vs. 53 GEO relapse-free controls; circles show point ROC-AUC and whiskers show 95% DeLong CIs). "
        "(B) Secondary all-control contrasts (bone vs. all non-bone controls in GSE12276 N = 192 and deduplicated GSE2603 N = 79) and GSE12276 ER+ primary validation (74 vs. 11 controls)."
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

    # Separate Page: Table 3 (External Validation across GSE12276 and GSE2603)
    doc.add_page_break()
    p_t3 = doc.add_paragraph()
    r_t3 = p_t3.add_run(
        "Table 3. External validation ROC-AUC (95% DeLong CI) of frozen GSE2034 models and the untrained CD44 baseline "
        "in non-overlapping GSE12276 (EMC192) and deduplicated GSE2603 (N = 79) cohorts."
    )
    r_t3.bold = True
    apply_text_styling(p_t3, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.LEFT)

    t3_models = [
        ("CD44_mean", "CD44 mean z-score (no training)"),
        ("InFoldSingle", "Single-probe baseline [CD44 (209835_x_at)]"),
        ("RF", "Random Forest (200 probes, frozen)"),
        ("LogReg", "Elastic-Net logistic regression (200 probes, frozen)"),
        ("SVM", "RBF Support Vector Machine (200 probes, frozen)"),
    ]
    t3_data = [[
        "Model / Baseline",
        "GSE12276 Primary\n(102 vs. 19 local)",
        "GSE12276 Secondary\n(102 vs. 90 non-bone)",
        "GSE2603 Primary\n(14 vs. 53 GEO RF)",
        "GSE2603 Secondary\n(14 vs. 65 non-bone)",
    ]]
    for mk, lbl in t3_models:
        t3_data.append([
            lbl,
            ext_12p.loc[mk, "auc_ci_str"],
            ext_12s.loc[mk, "auc_ci_str"],
            ext_26p.loc[mk, "auc_ci_str"],
            ext_26s.loc[mk, "auc_ci_str"],
        ])

    tbl3 = doc.add_table(rows=len(t3_data), cols=len(t3_data[0]))
    tbl3.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_i, row in enumerate(t3_data):
        for c_i, val in enumerate(row):
            cell = tbl3.cell(r_i, c_i)
            cell.text = val
            p = cell.paragraphs[0]
            if r_i == 0:
                p.runs[0].bold = True
            apply_text_styling(p, font_size=9.5, line_spacing=1.4, space_after=0, align=WD_ALIGN_PARAGRAPH.LEFT if c_i == 0 else WD_ALIGN_PARAGRAPH.CENTER)
            set_cell_margins(cell, top=55, bottom=55, left=60, right=60)
    set_apa_table_borders(tbl3)

    p_t3_n = doc.add_paragraph()
    r_n3 = p_t3_n.add_run(
        f"Note: Pipelines were fit once on primary GSE2034 (N = 248 across 22,277 shared GPL96/GPL570 probes), frozen, and scored once after within-cohort probe standardization. "
        f"CD44 mean z-score uses fixed GSE2034 direction (lower expression = higher risk) without training. "
        f"GSE12276 (EMC192) contains zero patients shared with GSE2034 (11 duplicate Erasmus MC samples verified removed); all 19 distant-relapse-free controls carry local-only recurrence annotations in GEO. "
        f"GSE2603 primary analyses exclude three clinically duplicate arrays (N = 79 unique patients; 51 of 79 LN+); sensitivity runs using Harrell Any = 0 controls (14 vs. 56; {ext_26h['auc'].min():.3f}–{ext_26h['auc'].max():.3f}), retaining alternate pair members ({ext_26alt['auc'].min():.3f}–{ext_26alt['auc'].max():.3f}), or retaining all 82 arrays ({ext_26_82['auc'].min():.3f}–{ext_26_82['auc'].max():.3f}) yielded concordant null results. "
        f"Bootstrap 95% CIs and ER+ subset results appear in Supplementary Table S10."
    )
    r_n3.italic = True
    apply_text_styling(p_t3_n, font_size=12, line_spacing=2.0, space_before=6, space_after=0, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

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

    # Separate Page: Figure 3
    doc.add_page_break()
    p_f3 = doc.add_paragraph()
    r_f3 = p_f3.add_run(
        "Figure 3. External validation of frozen GSE2034 pipelines and no-training CD44 baseline "
        "across non-overlapping GSE12276 (EMC192) and deduplicated GSE2603 (N = 79) cohorts."
    )
    r_f3.bold = True
    apply_text_styling(p_f3, font_size=12, line_spacing=2.0, space_after=12, align=WD_ALIGN_PARAGRAPH.LEFT)

    p_img3 = doc.add_paragraph()
    apply_text_styling(p_img3, font_size=12, line_spacing=2.0, space_after=0, align=WD_ALIGN_PARAGRAPH.CENTER)
    p_img3.add_run().add_picture(str(BASE_DIR / "figure3_external_validation.png"), width=Inches(6.4))

    # Single-anonymized Elsevier metadata
    doc.core_properties.author = "Vishwas Khandelwal, Parneeta Chaudhary"
    doc.core_properties.last_modified_by = ""
    doc.core_properties.comments = ""
    doc.core_properties.title = (
        "Information leakage, selection bias, and parsimonious baselines in "
        "microarray-based breast cancer bone metastasis prediction"
    )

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
        "abs_no_labels": abs_w,
        "ms_excl_refs": ms_excl_refs,
        "ref_w": ref_w,
    }


# ==============================================================================
# 3. TITLE PAGE & HIGHLIGHTS BUILDERS (COMPUTERS IN BIOLOGY AND MEDICINE)
# ==============================================================================
def build_title_page(ms_counts):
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

    add_heading_1(doc, "Declarations and author statements")
    for lbl, txt in [
        (
            "CRediT authorship contribution statement: ",
            "Vishwas Khandelwal: Conceptualization, Methodology, Software, Formal analysis, Data curation, Investigation, Visualization, Writing – original draft, Writing – review & editing. Parneeta Chaudhary: Conceptualization, Methodology, Validation, Supervision, Project administration, Writing – review & editing."
        ),
        (
            "Declaration of competing interest: ",
            "The authors declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper."
        ),
        (
            "Funding: ",
            "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors."
        ),
        (
            "Reporting guideline compliance (TRIPOD+AI): ",
            "This study followed the TRIPOD+AI (Transparent Reporting of a multivariable prediction model for Individual Prognosis Or Diagnosis + Artificial Intelligence) statement. The completed 27-item checklist appears in Supplementary Table S8."
        ),
        (
            "Ethics statement: ",
            "This study analyzed publicly available, de-identified human gene expression and clinical records from NCBI GEO (GSE2034, GSE12276, GSE2603) and Harrell et al. (2012). Institutional review board approval and informed consent were not required."
        ),
        (
            "Data and code availability: ",
            f"Raw microarray datasets are publicly available from NCBI GEO under accessions GSE2034 ({GSE2034_URL}), GSE12276 ({GSE12276_URL}), and GSE2603 ({GSE2603_URL}). Curated relapse annotations are available from Harrell et al. ({HARRELL_DOI_URL}). Analysis scripts, out-of-fold predictions, external validation outputs, and verification scripts are publicly available at {GITHUB_URL}."
        ),
        (
            "Declaration of Generative AI and AI-assisted technologies in the writing process: ",
            "During the preparation of this work the authors used large language model tools (Google Gemini and Anthropic Claude) in order to assist with Python code refactoring, pipeline verification, and manuscript copy-editing. After using these tools, the authors reviewed, verified, and edited the content as needed and take full responsibility for the content of the publication."
        ),
    ]:
        p = doc.add_paragraph()
        p.add_run(lbl).bold = True
        p.add_run(txt)
        apply_text_styling(p, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    doc.core_properties.author = "Vishwas Khandelwal, Parneeta Chaudhary"
    doc.core_properties.title = "Title Page"
    doc.save(BASE_DIR / TITLE_PAGE_FILENAME)
    w_tp = sum(len(p.text.split()) for p in doc.paragraphs)
    print(f"[+] Saved {TITLE_PAGE_FILENAME} ({w_tp} words)")


def build_highlights_doc():
    bullets = [
        "Nested CV on GSE2034 yields 0.665-0.695 AUCs, comparable to single-gene CD44.",
        "Un-nested screening inflates real AUCs (0.787-0.847) and noise (0.947-0.988).",
        "RF and CD44 partly replicated in same-center GSE12276 (19 local controls).",
        "On independent MSKCC GSE2603 (N=79), all models spanned chance (0.352-0.546).",
    ]
    for b in bullets:
        assert len(b) <= 85, f"Highlight exceeds 85 chars ({len(b)}): {b}"

    doc = docx.Document()
    configure_doc_base(doc)
    add_heading_1(doc, "Highlights")
    for b in bullets:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(b)
        apply_text_styling(p, font_size=12, line_spacing=2.0, space_after=6, align=WD_ALIGN_PARAGRAPH.LEFT)

    doc.core_properties.author = "Vishwas Khandelwal, Parneeta Chaudhary"
    doc.core_properties.title = "Highlights"
    doc.save(BASE_DIR / HIGHLIGHTS_FILENAME)
    print(f"[+] Saved {HIGHLIGHTS_FILENAME} ({len(bullets)} bullets, max len = {max(len(b) for b in bullets)} chars)")


# ==============================================================================
# 4. UPDATE TRACEABILITY_SUMMARY.md DYNAMICALLY FROM SAVED CSVs
# ==============================================================================
def write_traceability_summary(M):
    t1 = M["t1"]
    nl = M["null"]
    t2 = M["t2"]
    nb = M["nb"]
    fc = M["fc"]
    er = M["er"]
    lk = M["leak"]
    ext_df = M["ext"]
    ext_12p = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) Primary [local-only controls]"].set_index("model_key")
    ext_12s = ext_df[ext_df["eval_label"] == "GSE12276 (EMC192) Secondary [bone vs all non-bone]"].set_index("model_key")
    ext_26p = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 deduplicated) Primary [GEO relapse-free]"].set_index("model_key")
    ext_26s = ext_df[ext_df["eval_label"] == "GSE2603 (MSK79 deduplicated) Secondary [bone vs all non-bone]"].set_index("model_key")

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

    t3_models = [
        ("CD44_mean", "CD44 mean z-score (no training)"),
        ("InFoldSingle", "Single-probe baseline [CD44 (209835_x_at)]"),
        ("RF", "Random Forest (200 probes, frozen)"),
        ("LogReg", "Elastic-Net logistic regression (200 probes, frozen)"),
        ("SVM", "RBF-SVM (200 probes, frozen)"),
    ]
    t3_rows_md = "\n".join(
        f"| **{lbl}** | {ext_12p.loc[mk, 'auc_ci_str']} | {ext_12s.loc[mk, 'auc_ci_str']} | {ext_26p.loc[mk, 'auc_ci_str']} | {ext_26s.loc[mk, 'auc_ci_str']} |"
        for mk, lbl in t3_models
    )

    w2, h2 = Image.open(BASE_DIR / "extracted_figure_2.png").size
    w3, h3 = Image.open(BASE_DIR / "figure3_external_validation.png").size
    ga_path = BASE_DIR / "graphical_abstract.png"
    ga_line = ""
    if ga_path.exists():
        wg, hg = Image.open(ga_path).size
        ga_line = f"\n* **Graphical Abstract (`graphical_abstract.png`, 310 dpi):** Rendered by `generate_graphical_abstract.py` directly from saved discovery, leakage, stability, ER+ subgroup, and external validation CSVs (`{wg} × {hg}` px landscape)."

    md = f"""# Traceability and Verification Summary for Submission
**Project:** Microarray-Based Breast Cancer Bone Metastasis Prediction Audit (GSE2034 discovery; GSE12276 & GSE2603 external validation)  
**Target Journal:** *Computers in Biology and Medicine* (Elsevier)  
**Repository:** {GITHUB_URL}  

Every number, figure panel, and table cell in `{MANUSCRIPT_FILENAME}` and `Supplementary_Tables.docx` maps directly to a saved output CSV generated by `run_pipeline.py`, `run_infold_baseline_and_ttest.py`, `run_er_positive_and_threshold_calibration.py`, `compute_er_positive_nadeau_bengio.py`, `null_rf_svm.py`, `run_full_traceability_suite.py`, `check_emc_overlap.py`, and `run_external_validation.py`.

---

## 1. Figures Verification

* **Figure 1A (Empirical Step-Function ROC Curves):** Generated by `plot_roc_empirical.py` and `generate_revised_figure1.py` using `matplotlib.pyplot.step(fpr, tpr, where='post')` on exact `roc_curve` outputs from `oof_predictions_nested_cv.csv` (744 sample-level rows = 248 patients × 3 outer seeds). Zero spline or KDE smoothing is applied.
  * Random Forest: 15-Fold Mean AUC = {t1.loc['RF', 'AUC']} | Pooled OOF AUC = {M['pooled']['RF']}
  * Elastic-Net LogReg: 15-Fold Mean AUC = {t1.loc['LogReg', 'AUC']} | Pooled OOF AUC = {M['pooled']['LogReg']}
  * RBF-SVM: 15-Fold Mean AUC = {t1.loc['SVM', 'AUC']} | Pooled OOF AUC = {M['pooled']['SVM']}
* **Figure 1B (Selection Bias Benchmark):** Plotted dynamically from `leakage_and_noise_benchmark.csv` (rows 1–3).
* **Figure 1C (Parsimonious Baselines):** Plotted dynamically from `table2_baselines_summary.csv`.
* **Figure 1D (Cross-Seed Feature Stability):** Computed directly from `importance_stability_RF.csv` (`J = {M['j_42_123']}`, `{M['j_42_456']}`, `{M['j_123_456']}`; Mean `J = {M['j_mean']}`).
* **Figure 2 (TreeSHAP Beeswarm, 350 dpi):** Rendered by `shap_analysis.py` from `shap_top20.csv` on seed 42 (`{w2} × {h2}` px).
* **Figure 3 (External Validation Forest Plot, 350 dpi):** Rendered by `generate_figure3_external_validation.py` directly from `external_validation_results.csv` and `table2_baselines_summary.csv` (`{w3} × {h3}` px).{ga_line}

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

### Table 3: External Validation (`external_validation_results.csv` & `external_validation_predictions.csv`)

| Model / Baseline | GSE12276 Primary (`102 vs 19`) | GSE12276 Secondary (`102 vs 90`) | GSE2603 Primary (`14 vs 53`) | GSE2603 Secondary (`14 vs 65`) |
|---|---|---|---|---|
{t3_rows_md}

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
| **Table S9a–d** (Harrell 855-tumor audit, EMC overlap, GSE2603 check & duplicate audit) | `stage_a_harrell_cohort_counts.csv`, `stage_a_emc_overlap_verified.csv`, `stage_a_gse2603_crosscheck.csv`, `stage_a_gse2603_duplicate_audit.csv` | 0 overlap in `EMC192` (`11` duplicates removed); `82/82` `bm event` & `ER` match in `MSK82` (`3` `Any relapse` diffs); `82 -> 79` clinical pair deduplication |
| **Table S10a–b** (Full external validation matrix + ER+) | `external_validation_results.csv` & `external_validation_frozen_model_specs.csv` | All 13 external slices (`DeLong` & `bootstrap` 95% CIs across Primary, Secondary, Harrell `Any=0`, `MSK79 alt-keep`, `MSK82`, and ER+) |
| **Secondary $N=286$ sensitivity** | `results_table_secondary.csv` | RF `{M['sec'].loc['RF', 'AUC']}`, Elastic-Net `{M['sec'].loc['LogReg', 'AUC']}`, RBF-SVM `{M['sec'].loc['SVM', 'AUC']}` |
"""
    out_p = BASE_DIR / "TRACEABILITY_SUMMARY.md"
    marker = "<!-- BEGIN EXTENSION ITEMS 1-6 -->"
    if out_p.exists():
        existing = out_p.read_text(encoding="utf-8")
        if marker in existing:
            md = md.rstrip() + "\n\n" + existing[existing.index(marker):].rstrip() + "\n"
    out_p.write_text(md, encoding="utf-8")
    print(f"[+] Saved: {out_p}")


def main():
    write_gse12276_report()
    M = load_metrics_bundle()
    ms_counts = build_manuscript(M)
    print(f"[+] Saved {MANUSCRIPT_FILENAME} ({ms_counts})")
    build_title_page(ms_counts)
    build_highlights_doc()
    write_traceability_summary(M)


if __name__ == "__main__":
    main()
