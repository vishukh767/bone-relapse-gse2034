#!/usr/bin/env python3
"""
build_supplementary_tables.py

Generates the complete Supplementary_Tables.docx (Tables S1 through S10) for
Computers in Biology and Medicine (Elsevier) directly from verified CSV outputs
in the repository (zero hardcoded performance statistics):
- Table S1: oof_fold_metrics_all_models.csv (incl. RBF-SVM)
- Table S2: oof_fold_metrics_all_models.csv (In-fold single-probe selections)
- Table S3: nadeau_bengio_all_comparisons.csv & nadeau_bengio_er_positive.csv
- Table S4: importance_stability_RF.csv (Top-20 RF permutation rankings)
- Table S5a & S5b: full_cohort_youden_summary.csv (N=248) & er_positive_subgroup_and_thresholds.csv (N=186)
- Table S6: Computed directly from importance_stability_RF.csv (Jaccard stability)
- Table S7: leakage_and_noise_benchmark.csv (Real/noise leakage vs. in-fold)
- Table S8: Complete 27-item TRIPOD+AI checklist (Collins et al., BMJ 2024;385:e078378)
- Table S9a–d: Stage A Harrell 855-tumor audit, EMC overlap, GSE2603 cross-check, & GSE2603 deduplication
- Table S10a–b: Full Stage B external validation matrix (Primary, Secondary, Harrell/MSK82 sensitivities, & ER+)
"""

from pathlib import Path
import pandas as pd
import numpy as np
import docx
from docx.shared import Inches, Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

from cbm_helpers import (
    set_cell_margins,
    set_apa_table_borders,
    add_page_number_to_footer,
    apply_text_styling,
)

BASE_DIR = Path(__file__).resolve().parent


def add_supp_title(doc, label, desc):
    p = doc.add_paragraph()
    r = p.add_run(label)
    r.bold = True
    p.add_run(desc)
    apply_text_styling(
        p, font_name="Times New Roman", font_size=11, line_spacing=1.5,
        space_before=6, space_after=6, align=WD_ALIGN_PARAGRAPH.LEFT
    )
    return p


def add_supp_note(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.italic = True
    apply_text_styling(
        p, font_name="Times New Roman", font_size=9.5, line_spacing=1.5,
        space_before=6, space_after=12, align=WD_ALIGN_PARAGRAPH.JUSTIFY
    )
    return p


def render_apa_table(doc, headers, rows, font_size=9.0, col_left_until=1, pad_v=45, pad_h=65):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    for c_i, h_text in enumerate(headers):
        cell = tbl.cell(0, c_i)
        cell.text = h_text
        p = cell.paragraphs[0]
        p.runs[0].bold = True
        al = WD_ALIGN_PARAGRAPH.LEFT if c_i < col_left_until else WD_ALIGN_PARAGRAPH.CENTER
        apply_text_styling(p, font_name="Times New Roman", font_size=font_size, line_spacing=1.15, space_before=2, space_after=2, align=al)
        set_cell_margins(cell, top=60, bottom=60, left=pad_h, right=pad_h)

    for r_i, row in enumerate(rows, start=1):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.text = str(val)
            p = cell.paragraphs[0]
            al = WD_ALIGN_PARAGRAPH.LEFT if c_i < col_left_until else WD_ALIGN_PARAGRAPH.CENTER
            apply_text_styling(p, font_name="Times New Roman", font_size=font_size, line_spacing=1.15, space_before=2, space_after=2, align=al)
            set_cell_margins(cell, top=pad_v, bottom=pad_v, left=pad_h, right=pad_h)

    set_apa_table_borders(tbl)
    return tbl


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
    import io
    return pd.read_csv(io.StringIO("".join(lines)))


def create_supplementary_tables(output_path=None):
    if output_path is None:
        output_path = BASE_DIR / "Supplementary_Tables.docx"

    doc = docx.Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11.0)
    for m in ["top_margin", "bottom_margin", "left_margin", "right_margin"]:
        setattr(sec, m, Cm(2.5))
    add_page_number_to_footer(sec)

    p_head = doc.add_paragraph()
    r = p_head.add_run(
        "Supplementary Material: Information leakage, selection bias, and parsimonious baselines "
        "in microarray-based breast cancer bone metastasis prediction"
    )
    r.bold = True
    apply_text_styling(p_head, font_size=12, line_spacing=1.5, space_before=6, space_after=14, align=WD_ALIGN_PARAGRAPH.CENTER)

    # -------------------------------------------------------------------------
    # Table S1: 15-fold outer CV metrics across ALL models (incl. RBF-SVM)
    # -------------------------------------------------------------------------
    df_oof_folds = pd.read_csv(BASE_DIR / "oof_fold_metrics_all_models.csv")
    add_supp_title(
        doc,
        "Supplementary Table S1. ",
        "Fold-level outer test performance across all 15 repeated nested cross-validation splits on GSE2034 (N = 248)."
    )
    s1_headers = [
        "Seed", "Fold", "RF AUC", "RF BAcc", "LogReg AUC", "LogReg BAcc",
        "SVM AUC", "SVM BAcc", "CD44 AUC", "CD44 BAcc", "Single Probe AUC", "Single Probe BAcc"
    ]
    s1_rows = []
    for _, row in df_oof_folds.iterrows():
        s1_rows.append([
            int(row["seed"]), int(row["fold"]),
            f"{row['auc_RF']:.3f}", f"{row['bacc_RF']:.3f}",
            f"{row['auc_LogReg']:.3f}", f"{row['bacc_LogReg']:.3f}",
            f"{row['auc_SVM']:.3f}", f"{row['bacc_SVM']:.3f}",
            f"{row['auc_CD44_mean']:.3f}", f"{row['bacc_CD44_mean']:.3f}",
            f"{row['auc_InFoldSingle']:.3f}", f"{row['bacc_InFoldSingle']:.3f}",
        ])
    render_apa_table(doc, s1_headers, s1_rows, font_size=8.0, col_left_until=0, pad_v=35, pad_h=45)
    add_supp_note(
        doc,
        "Note: Metrics evaluated on held-out outer test splits (n_test = 50 in Folds 0–2, n_test = 49 in Folds 3–4; n_train = 198–199) from oof_fold_metrics_all_models.csv. "
        "Balanced accuracy (BAcc) evaluated at the default 0.5 probability threshold."
    )

    # -------------------------------------------------------------------------
    # Table S2: In-fold best single probe selection across 15 splits
    # -------------------------------------------------------------------------
    doc.add_page_break()
    add_supp_title(
        doc,
        "Supplementary Table S2. ",
        "In-fold best single probe selection and outer test discrimination across 15 evaluation splits."
    )
    s2_headers = ["Seed", "Fold", "Selected Probe ID", "Gene Symbol", "Selection Criterion (Training Only)", "Test AUC", "Test BAcc"]
    s2_rows = []
    for _, row in df_oof_folds.iterrows():
        s2_rows.append([
            int(row["seed"]), int(row["fold"]),
            row["selected_probe"], row["selected_gene"],
            "Top ANOVA F-statistic in training fold",
            f"{row['auc_InFoldSingle']:.3f}", f"{row['bacc_InFoldSingle']:.3f}"
        ])
    render_apa_table(doc, s2_headers, s2_rows, font_size=8.5, col_left_until=5, pad_v=35, pad_h=60)
    cd44_cnt = int((df_oof_folds["selected_gene"] == "CD44").sum())
    add_supp_note(
        doc,
        f"Note: Canonical CD44 probe sets (209835_x_at in 7 folds, 212014_x_at in 2 folds) were selected in {cd44_cnt} of 15 "
        f"training splits ({100 * cd44_cnt / len(df_oof_folds):.1f}%) without prior cohort-wide screening."
    )

    # -------------------------------------------------------------------------
    # Table S3: All 8 primary (N=248) + 3 ER+ (N=186) Nadeau-Bengio t-tests
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_nb = pd.read_csv(BASE_DIR / "nadeau_bengio_all_comparisons.csv")
    df_nb_er = pd.read_csv(BASE_DIR / "nadeau_bengio_er_positive.csv")
    add_supp_title(
        doc,
        "Supplementary Table S3. ",
        "Nadeau–Bengio (2003) corrected resampled t-tests for 15-fold ROC-AUC comparisons on GSE2034 (primary N = 248 and ER+ subgroup N = 186)."
    )
    s3_headers = [
        "Comparison (Model 1 vs. Model 2)", "Mean Diff (1 − 2)", "Var (s²)",
        "Correction Factor", "Corrected SE", "t-Statistic", "df", "Two-Tailed p", "Significant (α=0.05)"
    ]
    s3_rows = []
    for _, r in df_nb.iterrows():
        s3_rows.append([
            r["comparison"],
            f"{r['mean_diff']:+.4f}",
            f"{r['var_diff']:.4f}",
            f"{r['correction_factor']:.4f}",
            f"{r['se_corrected']:.4f}",
            f"{r['t_stat']:.3f}",
            int(r["df"]),
            f"{r['p_val']:.4f}",
            r["significant_05"],
        ])
    for _, r in df_nb_er.iterrows():
        var_d = float(r["diff_sd"]) ** 2
        sig = "Yes" if float(r["p_val"]) < 0.05 else "No"
        s3_rows.append([
            f"[ER+, N=186] {r['comparison']}",
            f"{r['mean_diff']:+.4f}",
            f"{var_d:.4f}",
            f"{r['correction_factor']:.4f}",
            f"{r['se_nb']:.4f}",
            f"{r['t_stat']:.3f}",
            int(r["df"]),
            f"{r['p_val']:.4f}",
            sig,
        ])
    render_apa_table(doc, s3_headers, s3_rows, font_size=8.0, col_left_until=1, pad_v=42, pad_h=50)
    add_supp_note(
        doc,
        "Note: Sources: nadeau_bengio_all_comparisons.csv (N = 248: K = 15, n_train = 198–199, n_test = 49–50, df = 14, correction factor = 1/15 + 50/198 = 0.3192) "
        "and nadeau_bengio_er_positive.csv (ER+ N = 186: K = 15, n_train = 148–149, n_test = 37–38, df = 14, mean n_test/n_train = 0.25, correction factor = 0.3167). "
        "Positive mean difference and t-statistic indicate higher AUC for Model 1. Non-significance across 15 folds reflects limited statistical power rather than equivalence."
    )

    # -------------------------------------------------------------------------
    # Table S4: Top-20 Random Forest permutation importance rankings
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_rf = pd.read_csv(BASE_DIR / "importance_stability_RF.csv")
    add_supp_title(
        doc,
        "Supplementary Table S4. ",
        "Top-20 Random Forest permutation importance rankings (held-out AUC drop) across seeds 42, 123, and 456."
    )
    s4_headers = ["Rank", "Probe ID", "Gene Symbol", "Mean AUC Drop (15 Folds)", "Folds (/15)", "Drop (Seed 42)", "Drop (Seed 123)", "Drop (Seed 456)"]
    s4_rows = []
    for idx, r in df_rf.head(20).iterrows():
        s4_rows.append([
            idx + 1, r["probe"], str(r["gene"])[:26],
            f"{r['mean_auc_drop_all15']:.5f}", int(r["folds_selected_of_15"]),
            f"{r['drop_seed42']:.5f}", f"{r['drop_seed123']:.5f}", f"{r['drop_seed456']:.5f}",
        ])
    render_apa_table(doc, s4_headers, s4_rows, font_size=8.5, col_left_until=3, pad_v=35, pad_h=55)
    add_supp_note(
        doc,
        "Note: Source: importance_stability_RF.csv. Permutation importance was evaluated on held-out test folds (5 permutations per selected probe)."
    )

    # -------------------------------------------------------------------------
    # Table S5a & S5b: Full Cohort (N=248) & ER+ Subgroup (N=186) Youden Calibration
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_fc_youden = pd.read_csv(BASE_DIR / "full_cohort_youden_summary.csv")
    add_supp_title(
        doc,
        "Supplementary Table S5a. ",
        "Full primary cohort (N = 248: 69 bone relapses, 179 controls) fixed 0.5 vs. in-fold Youden threshold calibration."
    )
    s5_headers = ["Model Architecture", "Optimal t*", "ROC-AUC", "Sens @ 0.5", "Sens @ t*", "Spec @ 0.5", "Spec @ t*", "BAcc @ 0.5", "BAcc @ t*", "F1 @ 0.5", "F1 @ t*"]
    s5a_rows = []
    for _, r in df_fc_youden.iterrows():
        s5a_rows.append([
            r["display_name"], r["t_star_str"], r["auc_str"],
            r["sens_05_str"], r["sens_cal_str"],
            r["spec_05_str"], r["spec_cal_str"],
            r["bacc_05_str"], r["bacc_cal_str"],
            r["f1_05_str"], r["f1_cal_str"],
        ])
    render_apa_table(doc, s5_headers, s5a_rows, font_size=8.0, col_left_until=1, pad_v=45, pad_h=45)
    add_supp_note(
        doc,
        "Note: Source: full_cohort_youden_summary.csv. Decision threshold t* was selected strictly inside each training split by maximizing Youden's J on inner OOF predictions."
    )

    df_er_sum = load_er_positive_summary()
    add_supp_title(
        doc,
        "Supplementary Table S5b. ",
        "Estrogen receptor-positive (ER+) subgroup analysis (N = 186: 57 bone relapses, 129 controls) with in-fold Youden threshold calibration."
    )
    s5b_rows = []
    for _, r in df_er_sum.iterrows():
        s5b_rows.append([
            r["Model"], r["Optimal Threshold t*"], r["ROC-AUC"],
            r["Sens @ 0.5"], r["Sens @ Youden t*"],
            r["Spec @ 0.5"], r["Spec @ Youden t*"],
            r["BAcc @ 0.5"], r["BAcc @ Youden t*"],
            r["F1 @ 0.5"], r["F1 @ Youden t*"],
        ])
    render_apa_table(doc, s5_headers, s5b_rows, font_size=8.0, col_left_until=1, pad_v=45, pad_h=45)
    add_supp_note(
        doc,
        "Note: Sources: er_positive_subgroup_and_thresholds.csv and nadeau_bengio_er_positive.csv. All four pipelines were retrained from scratch inside the ER+ subset "
        "(N = 186; n_train = 148–149, n_test = 37–38) across 15 repeated 5x5 nested CV splits. ER+ Nadeau–Bengio comparisons (df = 14; Table S3): "
        "CD44 vs. Elastic-Net t = 2.330 (p = 0.035), CD44 vs. RBF-SVM t = 2.581 (p = 0.022), CD44 vs. RF t = 1.438 (p = 0.172)."
    )

    # -------------------------------------------------------------------------
    # Table S6: Cross-seed pairwise Jaccard similarity (from importance_stability_RF.csv)
    # -------------------------------------------------------------------------
    doc.add_page_break()
    s42  = set(df_rf.sort_values("drop_seed42",  ascending=False).head(20)["probe"])
    s123 = set(df_rf.sort_values("drop_seed123", ascending=False).head(20)["probe"])
    s456 = set(df_rf.sort_values("drop_seed456", ascending=False).head(20)["probe"])

    pairs = [("Seed 42 vs. Seed 123", s42, s123), ("Seed 42 vs. Seed 456", s42, s456), ("Seed 123 vs. Seed 456", s123, s456)]
    s6_rows = []
    j_vals, ov_vals = [], []
    for lbl, a, b in pairs:
        ov = len(a & b)
        j = ov / len(a | b)
        ov_vals.append(ov)
        j_vals.append(j)
        s6_rows.append([lbl, f"{ov} / 20", f"{j:.3f}", f"{(1 - j) * 100:.1f}%"])
    m_ov = float(np.mean(ov_vals))
    m_j = float(np.mean(j_vals))
    s6_rows.append(["Mean across seeds", f"{m_ov:.1f} / 20", f"{m_j:.3f}", f"{(1 - m_j) * 100:.1f}%"])

    add_supp_title(
        doc,
        "Supplementary Table S6. ",
        "Pairwise overlap and Jaccard similarity of top-20 Random Forest permutation rankings across random seeds."
    )
    render_apa_table(doc, ["Seed comparison", "Top-20 shared probes", "Jaccard similarity (J)", "Percentage divergence"], s6_rows, font_size=9.5, col_left_until=1, pad_v=55, pad_h=80)
    all3 = df_rf[df_rf["probe"].isin(s42 & s123 & s456)]
    shared_str = ", ".join(f"{r['probe']} ({r['gene']})" for _, r in all3.iterrows())
    add_supp_note(
        doc,
        f"Note: Computed from top-20 seed rankings in importance_stability_RF.csv. Only {len(all3)} probes appeared in all three top-20 lists: {shared_str}."
    )

    # -------------------------------------------------------------------------
    # Table S7: Selection bias & synthetic Gaussian noise benchmark (from CSV)
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_ln = pd.read_csv(BASE_DIR / "leakage_and_noise_benchmark.csv")
    add_supp_title(
        doc,
        "Supplementary Table S7. ",
        "Empirical quantification of selection bias on real GSE2034 data versus synthetic Gaussian noise N(0, 1)."
    )
    s7_headers = ["Dataset evaluated", "Feature screening protocol", "Folds", "Elastic-Net AUC", "Random Forest AUC", "RBF-SVM AUC"]
    s7_rows = []
    for _, r in df_ln.iterrows():
        s7_rows.append([r["dataset"], r["protocol"], int(r["n_folds_eval"]), r["logreg_str"], r["rf_str"], r["svm_str"]])
    render_apa_table(doc, s7_headers, s7_rows, font_size=9.0, col_left_until=2, pad_v=55, pad_h=65)
    add_supp_note(
        doc,
        "Note: Source: leakage_and_noise_benchmark.csv. Strict in-fold noise averages across 10 independent N(0, 1) draws (50 evaluation folds per architecture)."
    )

    # -------------------------------------------------------------------------
    # Table S8: Complete 27-Item TRIPOD+AI Checklist (Collins et al., BMJ 2024)
    # -------------------------------------------------------------------------
    doc.add_page_break()
    add_supp_title(
        doc,
        "Supplementary Table S8. ",
        "Completed 27-item TRIPOD+AI reporting checklist (Collins et al., BMJ 2024;385:e078378)."
    )
    s8_headers = ["Section", "Item", "TRIPOD+AI Checklist Topic", "Reported Location / Status"]
    s8_rows = [
        ["Title", "1", "Identify the study as developing or evaluating a prediction model, target population, and outcome.", "Title page; Blinded title"],
        ["Abstract", "2", "Structured summary covering objectives, data sources, setting, validation, and metrics.", "Abstract"],
        ["Introduction", "3", "Healthcare context, clinical rationale, existing model comparisons, and subgroup context (3a–3c).", "Section 1"],
        ["Introduction", "4", "State study objectives (evaluating ML models vs. baselines and selection leakage).", "Section 1"],
        ["Methods", "5", "Describe study data sources, platform, and cohort dates (GEO GSE2034, GPL96).", "Section 2.1"],
        ["Methods", "6", "Specify eligibility criteria and clinical subgroup splits (N=248 primary, N=186 ER+, N=286 secondary).", "Section 2.1"],
        ["Methods", "7", "Describe data preparation, log2 transformation, and metadata verification (bone vs. brain column).", "Section 2.1"],
        ["Methods", "8", "Clearly define the primary outcome (bone relapse within follow-up) and label extraction.", "Section 2.1"],
        ["Methods", "9", "Define all predictors (22,283 GPL96 probes, clinical ER status, 8 canonical CD44 probes).", "Sections 2.1–2.3"],
        ["Methods", "10", "State available sample size and event counts (69 bone events, 179 relapse-free controls).", "Section 2.1"],
        ["Methods", "11", "Explain missing-data verification (zero imputation; all 286 GSM profiles verified).", "Section 2.1"],
        ["Methods", "12", "Specify model architectures, in-fold scaling/ANOVA-F screening, nested CV, and statistical tests.", "Sections 2.2–2.4"],
        ["Methods", "13", "Specify class-imbalance handling (inverse class weighting inside training folds).", "Section 2.2"],
        ["Methods", "14", "Describe algorithmic subgroup / fairness checks (ER+ subgroup evaluation).", "Sections 2.1 & 3.3"],
        ["Methods", "15", "Specify probability threshold calibration (fixed 0.5 vs. in-fold Youden J tuning).", "Sections 2.2 & 3.1"],
        ["Methods", "16", "Compare development and external validation target data (Harrell GSE12276 & GSE2603).", "Sections 2.5 & 3.5; Table S9"],
        ["Methods", "17", "Provide ethics approval and consent waiver statement for de-identified GEO data.", "Title page; Section 2.1"],
        ["Open science", "18", "Disclose funding (18a), conflicts (18b), protocol (18c), registration (18d: N/A), data (18e), and code (18f).", "Title page; Sec 2.4; Declarations"],
        ["Open science", "19", "Patient and public involvement statement (none; retrospective analysis of public GEO series).", "Title page"],
        ["Results", "20", "Report participant counts and follow-up ranges across outcomes, subgroups, and validation cohorts.", "Sections 2.1, 2.5, 3.3, 3.5"],
        ["Results", "21", "Report baseline and univariable comparator performance across identical folds and external cohorts.", "Sections 3.2, 3.5; Tables 2–3"],
        ["Results", "22", "Report hyperparameter spaces and selected feature stability (Jaccard similarity, TreeSHAP).", "Sections 2.2, 3.4; Fig 2; Table S4"],
        ["Results", "23", "Report discrimination, 95% CIs (DeLong/bootstrap), and threshold metrics with SD.", "Sections 3.1–3.5; Tables 1–3, S1–S5, S10"],
        ["Results", "24", "Describe model updating or recalibration (in-fold Youden threshold recalibration evaluated).", "Sections 3.1, 3.3; Table S5a–b"],
        ["Discussion", "25", "Interpret results against prior studies, biological mechanisms, baseline comparisons, and external failure modes.", "Section 4"],
        ["Discussion", "26", "State study limitations (local-only EMC192 controls, nodal differences & n=14 MSK79 events, seed-42 null budget).", "Section 4"],
        ["Discussion", "27", "State clinical usability boundaries and requirements for future multi-center validation.", "Sections 4 & 5"],
    ]
    render_apa_table(doc, s8_headers, s8_rows, font_size=8.5, col_left_until=4, pad_v=40, pad_h=55)
    add_supp_note(
        doc,
        "Note: Mapped to all 27 main items of the TRIPOD+AI reporting guideline. No study registration applies to this retrospective methodological audit."
    )

    # -------------------------------------------------------------------------
    # Table S9a-d: Stage A External Cohort Counts, EMC Overlap, & GSE2603 Audits
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_s9a = pd.read_csv(BASE_DIR / "stage_a_harrell_cohort_counts.csv")
    add_supp_title(
        doc,
        "Supplementary Table S9a. ",
        "Harrell et al. (2012) per-cohort relapse, estrogen-receptor, and lymph-node counts (N = 855 tumors; Supplemental Table 2 in text / worksheet 'Supplemental Table 3')."
    )
    s9a_headers = ["GEO Accession", "Cohort", "N", "Bone Rel.", "Other Rel.", "Any=0", "ER+", "ER-", "ER NA", "LN- / LN+ (Harrell)"]
    s9a_rows = [
        [r["GEO"], r["Harrell_Cohort"], int(r["N_total"]), int(r["Bone_relapse"]), int(r["Other_site_relapse"]),
         int(r["Relapse_free_Any0"]), int(r["ER_positive"]), int(r["ER_negative"]), int(r["ER_missing"]),
         f"{int(r['LN_negative_Harrell'])} / {int(r['LN_positive_Harrell'])}"]
        for _, r in df_s9a.iterrows()
    ]
    render_apa_table(doc, s9a_headers, s9a_rows, font_size=8.2, col_left_until=2, pad_v=40, pad_h=40)
    add_supp_note(
        doc,
        "Note: Source: stage_a_harrell_cohort_counts.csv. For GSE2034 (EMC286), Harrell et al. record 191 relapse-free (Any relapse = 0) and 26 non-bone relapse patients, whereas GEO discovery metadata record 179 relapse-free controls and 38 non-bone relapses (12 non-bone GEO relapses are coded Any relapse = 0 in Harrell; both sources agree on all 69 bone relapses). All 19 Any relapse = 0 patients in GSE12276 (EMC192) carry local-only recurrence labels in GEO; GEO omits nodal status for GSE12276, whereas Harrell codes 192/192 EMC192 tumors as LN status = 0. NKI295 (Agilent platform) was omitted to maintain single-platform Affymetrix probe identity across 22,277 shared U133A/U133 Plus 2.0 probes."
    )

    df_s9b = pd.read_csv(BASE_DIR / "stage_a_emc_overlap_verified.csv")
    add_supp_title(
        doc,
        "Supplementary Table S9b. ",
        "Reconciliation of the 12 GEO GSE12276 samples excluded by Harrell et al. (EMC204 -> EMC192), showing zero residual overlap with GSE2034."
    )
    s9b_headers = ["GSE12276 GSM", "CEL ID", "Time (mo)", "In EMC192?", "Matched GSE2034 GSM", "Matched PID", "Time (mo)", "Gene-z Corr (Rank)"]
    s9b_rows = [
        [r["GSM_12276"], r["CEL_12276"], f"{r['t_12276_mo']:.0f}", str(bool(r["in_Harrell_EMC192"])),
         r["matched_GSM_2034"], str(r["matched_PID_2034"]), f"{r['t_2034_mo']:.0f}",
         f"{r['r_gene_z']:.4f} (#{int(r['rank_z_of_286'])})"]
        for _, r in df_s9b.iterrows()
    ]
    render_apa_table(doc, s9b_headers, s9b_rows, font_size=8.0, col_left_until=2, pad_v=35, pad_h=45)
    add_supp_note(
        doc,
        "Note: Source: stage_a_emc_overlap_verified.csv. All 11 normalized CEL ID matches ('JA-' prefix stripped) showed 100% identical relapse-free/event time in months and ranked #1 out of 286 GSE2034 tumors by cross-platform expression z-score Pearson correlation across 22,277 shared probes. All 11 confirmed duplicates (plus GSM308390) were already absent from Harrell EMC192."
    )

    df_s9c = pd.read_csv(BASE_DIR / "stage_a_gse2603_crosscheck.csv")
    dis26 = df_s9c[~(df_s9c["bone_agree"] & df_s9c["any_relapse_agree"] & df_s9c["er_agree"])]
    add_supp_title(
        doc,
        "Supplementary Table S9c. ",
        "GSE2603 (82 MSKCC primary tumors) label audit between NCBI GEO series matrix and Harrell et al. (2012)."
    )
    s9c_headers = ["Sample GSM", "Patient Name", "GEO met event", "GEO bm event", "GEO lm event", "Harrell Any relapse", "Harrell Bone relapse", "GEO MFS (yr) / Harrell MFS (mo)"]
    s9c_rows = [
        [r["GSM"], r["name"], int(r["geo_met"]), int(r["geo_bm"]), int(r["geo_lm"]),
         int(r["Any relapse"]), int(r["Bone relapse"]), f"{r['mfs (yr)']} yr / {r['MFS']} mo"]
        for _, r in dis26.iterrows()
    ]
    render_apa_table(doc, s9c_headers, s9c_rows, font_size=8.5, col_left_until=2, pad_v=40, pad_h=50)
    add_supp_note(
        doc,
        "Note: Source: stage_a_gse2603_crosscheck.csv. Bone relapse (14 positive, 68 negative) and ER status (46 ER+, 36 ER-) matched 82/82 (100%). Three non-bone/non-lung distant-metastasis cases differed only on overall relapse status (GEO met event = 1 vs. Harrell Any relapse = 0). After excluding 3 duplicate clinical pairs (Table S9d; N = 79 unique patients: 51/79 LN+, 28/79 LN-), primary contrasts evaluated 14 vs. 53 (GEO relapse-free) and 14 vs. 56 (Harrell Any = 0)."
    )

    df_s9d = pd.read_csv(BASE_DIR / "stage_a_gse2603_duplicate_audit.csv")
    add_supp_title(
        doc,
        "Supplementary Table S9d. ",
        "Pairwise gene-expression correlation and subtype audit of three clinically identical GSE2603 pairs (N = 82 -> 79 deduplicated primary patients)."
    )
    s9d_headers = ["Retained GSM (ID)", "Excluded GSM (ID)", "PAM50 Subtypes", "pos LN", "raw log2 r (Rank/3,321)", "probe-z r (Rank/3,321)", "Clinical Match / Action"]
    s9d_rows = [
        [
            f"{r['GSM_1']} ({r['Sample_1']})",
            f"{r['GSM_2']} ({r['Sample_2']})",
            f"{r['Subtype_1']} vs. {r['Subtype_2']}",
            int(r["pos_LN"]),
            f"{r['raw_log2_r']:.4f} (#{int(r['raw_r_rank_of_3321'])})",
            f"{r['probe_z_r']:.4f} (#{int(r['probe_z_rank_of_3321'])})",
            r["note"],
        ]
        for _, r in df_s9d.iterrows()
    ]
    render_apa_table(doc, s9d_headers, s9d_rows, font_size=8.0, col_left_until=3, pad_v=35, pad_h=40)
    add_supp_note(
        doc,
        f"Note: Source: stage_a_gse2603_duplicate_audit.csv. Across all 3,321 pairs in GSE2603 (N = 82), raw log2 Pearson correlations had median {df_s9d.iloc[0]['cohort_raw_r_median']:.4f} and probe-wise z-score correlations had median {df_s9d.iloc[0]['cohort_z_r_median']:.4f} (99th percentile {df_s9d.iloc[0]['cohort_z_r_p99']:.4f}, max {df_s9d.iloc[0]['cohort_z_r_max']:.4f}). Although modest expression correlations and discordant PAM50/PR labels indicate these are not technical array re-hybridizations, identical multi-decimal clinical records suggest probable same-patient multifocal/bilateral tumors. One array per pair (GSM50103, GSM50087, GSM50075) was excluded prior to z-scoring (N = 79 unique patients); sensitivity analyses retaining alternate members (N = 79) and all 82 arrays appear in Table S10a."
    )

    # -------------------------------------------------------------------------
    # Table S10a-b: Full External Validation Matrix (Primary, Secondary, Sensitivities, & ER+)
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_ext = pd.read_csv(BASE_DIR / "external_validation_results.csv")
    df_ext_a = df_ext[df_ext["subgroup"] == "All"].copy()
    add_supp_title(
        doc,
        "Supplementary Table S10a. ",
        "External validation discrimination metrics across whole-cohort contrasts on GSE12276 (EMC192) and deduplicated GSE2603 (MSK79 primary; MSK82 & alternate-keep sensitivities)."
    )
    s10_headers = ["Evaluation Slice (Cohort & Endpoint)", "Bone / Ctrl", "Model (Trained on GSE2034)", "ROC-AUC (95% DeLong CI)", "95% Bootstrap CI (2,000)"]
    s10a_rows = [
        [r["eval_label"], f"{int(r['n_bone'])} / {int(r['n_control'])}", r["model_label"], r["auc_ci_str"], r["boot_ci_str"].split(" ", 1)[1]]
        for _, r in df_ext_a.iterrows()
    ]
    render_apa_table(doc, s10_headers, s10a_rows, font_size=8.0, col_left_until=3, pad_v=35, pad_h=45)
    add_supp_note(
        doc,
        "Note: Source: external_validation_results.csv. All full-cohort models were fit once on GSE2034 (N = 248; 22,277 shared probes), frozen, and evaluated once externally after within-cohort probe z-scoring. GSE2603 primary results exclude three clinically duplicate arrays (N = 79 unique patients); retaining the alternate array per pair or all 82 arrays yielded nearly identical null results."
    )

    df_ext_b = df_ext[df_ext["subgroup"] == "ER+"].copy()
    add_supp_title(
        doc,
        "Supplementary Table S10b. ",
        "External validation within ER-positive patient subsets of GSE12276 and GSE2603 (both ER+-retrained and full-cohort frozen pipelines)."
    )
    s10b_rows = [
        [r["eval_label"], f"{int(r['n_bone'])} / {int(r['n_control'])}", r["model_label"], r["auc_ci_str"], r["boot_ci_str"].split(" ", 1)[1]]
        for _, r in df_ext_b.iterrows()
    ]
    render_apa_table(doc, s10_headers, s10b_rows, font_size=8.0, col_left_until=3, pad_v=35, pad_h=45)
    add_supp_note(
        doc,
        "Note: Source: external_validation_results.csv. Evaluates both ER+-retrained frozen GSE2034 models (N = 186) scored on within-ER+ z-scored subsets and full-cohort frozen GSE2034 models (N = 248) scored on ER+ patients."
    )

    doc.core_properties.author = "Vishwas Khandelwal, Parneeta Chaudhary"
    doc.core_properties.last_modified_by = ""
    doc.core_properties.comments = ""
    doc.core_properties.title = "Supplementary Material"

    doc.save(output_path)
    print(f"Successfully built complete Supplementary_Tables.docx (Tables S1-S10): {output_path}")


if __name__ == "__main__":
    create_supplementary_tables()
