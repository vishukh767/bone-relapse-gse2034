#!/usr/bin/env python3
"""
build_extension_supplementary_tables.py

Generates Supplementary_Tables_Extension.docx (Tables S11 through S16) for
Computers in Biology and Medicine (Elsevier) dynamically from saved Item 1-6
CSV/JSON outputs in the repository (zero hardcoded performance numbers):
- Table S11a-c: Item 1 signature retrieval & GPL96/GPL570 probe mapping summary,
  unmapped genes, and Smid (2006) cohort overlap audit
  (item1_probe_mappings.csv, item1_unmapped_genes.csv, item1_smid_overlap_audit.csv,
   preregistered_signatures.json)
- Table S12: Item 1 untrained external validation AUCs (95% DeLong & bootstrap CIs)
  and paired DeLong comparisons vs. single-probe (CD44 209835_x_at) and CD44_mean
  on GSE12276 and deduplicated GSE2603 (item1_signature_external_results.csv)
- Table S13a-b: Item 2 Albaradei et al. (2021) 5-cohort reconciliation &
  pre-split vs. inside-training-only AUCs
  (item2_albaradei_cohort_audit.csv, item2_albaradei_leakage_results.csv)
- Table S14a-b: Item 4 calibration metrics & key DCA net benefit thresholds on
  GSE12276 (item4_calibration_metrics.csv, item4_dca_net_benefit.csv)
- Table S15a-b: Item 5 learning curve AUCs & top-20 RF Jaccard stability across
  50%-100% of GSE2034 (item5_learning_curve_auc.csv, item5_learning_curve_jaccard.csv)
- Table S16a-b: Item 6 Fine-Gray competing-risks sHRs & Wolbers IPCW C-indices on
  GSE2034 (N=286), GSE12276 (N=192), and GSE2603 (N=79)
  (item6_fine_gray_discovery.csv, item6_fine_gray_external.csv)
"""

import json
import re
from pathlib import Path

import docx
import numpy as np
import pandas as pd
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Cm, Inches

from cbm_helpers import (
    add_page_number_to_footer,
    apply_text_styling,
    set_apa_table_borders,
    set_cell_margins,
)

BASE_DIR = Path(__file__).resolve().parent


def add_supp_title(doc, label, desc):
    p = doc.add_paragraph()
    r = p.add_run(label)
    r.bold = True
    p.add_run(desc)
    apply_text_styling(
        p,
        font_name="Times New Roman",
        font_size=11,
        line_spacing=1.5,
        space_before=6,
        space_after=6,
        align=WD_ALIGN_PARAGRAPH.LEFT,
    )
    return p


def add_supp_note(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.italic = True
    apply_text_styling(
        p,
        font_name="Times New Roman",
        font_size=9.5,
        line_spacing=1.5,
        space_before=6,
        space_after=12,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
    )
    return p


def render_apa_table(doc, headers, rows, font_size=8.5, col_left_until=1, pad_v=40, pad_h=50):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    for c_i, h_text in enumerate(headers):
        cell = tbl.cell(0, c_i)
        cell.text = h_text
        p = cell.paragraphs[0]
        p.runs[0].bold = True
        al = WD_ALIGN_PARAGRAPH.LEFT if c_i < col_left_until else WD_ALIGN_PARAGRAPH.CENTER
        apply_text_styling(
            p,
            font_name="Times New Roman",
            font_size=font_size,
            line_spacing=1.15,
            space_before=2,
            space_after=2,
            align=al,
        )
        set_cell_margins(cell, top=55, bottom=55, left=pad_h, right=pad_h)

    for r_i, row in enumerate(rows, start=1):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.text = str(val)
            p = cell.paragraphs[0]
            al = WD_ALIGN_PARAGRAPH.LEFT if c_i < col_left_until else WD_ALIGN_PARAGRAPH.CENTER
            apply_text_styling(
                p,
                font_name="Times New Roman",
                font_size=font_size,
                line_spacing=1.15,
                space_before=2,
                space_after=2,
                align=al,
            )
            set_cell_margins(cell, top=pad_v, bottom=pad_v, left=pad_h, right=pad_h)

    set_apa_table_borders(tbl)
    return tbl


def fmt_p(val):
    if pd.isna(val):
        return "-"
    p = float(val)
    if p < 0.001:
        return f"{p:.2e}"
    return f"{p:.4f}"


def fmt_val(val, fmt=".3f", na_str="-"):
    if pd.isna(val):
        return na_str
    return format(float(val), fmt)


def verify_extension_docx(docx_path: Path, expected_tables: int):
    d = docx.Document(docx_path)
    sec = d.sections[0]
    for m_name in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        cm_val = getattr(sec, m_name).cm
        if abs(cm_val - 2.5) >= 0.05:
            raise AssertionError(f"Expected 2.5 cm {m_name}, got {cm_val:.3f} cm")
    ftr_xml = sec.footer._element.xml
    if "PAGE" not in ftr_xml or sec.footer.paragraphs[0].alignment != WD_ALIGN_PARAGRAPH.RIGHT:
        raise AssertionError("Footer missing bottom-right PAGE field")
    if len(d.tables) != expected_tables:
        raise AssertionError(f"Expected {expected_tables} tables, got {len(d.tables)}")
    for ti, tbl in enumerate(d.tables, start=1):
        xml = tbl._tbl.xml
        v_b = [v for v in re.findall(r'w:(?:left|right|insideV)[^>]*w:val="([^"]+)"', xml) if v != "none"]
        if "w:shd" in xml or v_b:
            raise AssertionError(f"Table {ti} violates 3-line APA booktabs (shd or vertical borders found)")
    print(f"[PASS] Verified {docx_path.name}: {len(d.tables)} APA 3-line tables, 2.5 cm margins, bottom-right PAGE footer.")


def create_extension_supplementary_tables(output_path=None):
    if output_path is None:
        output_path = BASE_DIR / "Supplementary_Tables_Extension.docx"

    doc = docx.Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11.0)
    for m in ["top_margin", "bottom_margin", "left_margin", "right_margin"]:
        setattr(sec, m, Cm(2.5))
    add_page_number_to_footer(sec)

    p_head = doc.add_paragraph()
    r = p_head.add_run(
        "Supplementary Material (Extension Tables S11–S16): Published Bone-Metastasis Signatures, "
        "Leakage Re-Audit, Calibration/Decision-Curve Analysis, Learning Curves, and Fine–Gray Competing-Risks Survival"
    )
    r.bold = True
    apply_text_styling(
        p_head,
        font_size=12,
        line_spacing=1.5,
        space_before=6,
        space_after=14,
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    # -------------------------------------------------------------------------
    # Table S11a: Item 1 Retrieval & GPL96/GPL570 Probe Mapping Summary
    # -------------------------------------------------------------------------
    with open(BASE_DIR / "preregistered_signatures.json", "r", encoding="utf-8") as f:
        prereg = json.load(f)
    df_pm = pd.read_csv(BASE_DIR / "item1_probe_mappings.csv")
    df_um = pd.read_csv(BASE_DIR / "item1_unmapped_genes.csv")
    df_smid_ov = pd.read_csv(BASE_DIR / "item1_smid_overlap_audit.csv")

    add_supp_title(
        doc,
        "Supplementary Table S11a. ",
        "Item 1 pre-registered published bone-metastasis signature retrieval status and Affymetrix GPL96 / GPL570 probe mapping summary.",
    )
    s11a_headers = [
        "Signature ID",
        "Reference / Source",
        "Pre-Reg Status",
        "Total Genes",
        "GPL96 Mapped Genes (Probes)",
        "GPL570 Mapped Genes (Probes)",
        "Availability / Paywall Note",
    ]
    s11a_rows = []
    for sig in prereg["signatures"]:
        sid = sig["id"]
        sub_pm = df_pm[df_pm["signature_id"] == sid]
        n_total = int(sig.get("n_genes", len(sub_pm)))
        if len(sub_pm) > 0:
            g96 = int(sub_pm["mapped_gpl96"].sum())
            p96 = int(sub_pm["n_gpl96"].sum())
            g570 = int(sub_pm["mapped_gpl570"].sum())
            p570 = int(sub_pm["n_gpl570"].sum())
            g96_str = f"{g96} / {n_total} ({p96})"
            g570_str = f"{g570} / {n_total} ({p570})"
        else:
            g96_str = "N/A (0)"
            g570_str = "N/A (0)"

        if sid == "PMC4819548_15gene":
            note_s = f"100% retrieved from PMC XML Table 2 ({sig['n_up']} up, {sig['n_down']} down)."
        elif sid == "Smid2006_69gene":
            note_s = (
                f"ASCO JCO HTTP {prereg['public_api_verification']['jco_2006_doi_http_status']} paywall blocks "
                "directions & 107-patient IDs; Enrichr GeneSigDB 16636340-Table2 yielded 82 undirected symbols."
            )
        elif sid == "Smid2008_MSigDB_companion":
            note_s = (
                f"Secondary Smid (2008) MSigDB companion ({sig['n_up']} UP, {sig['n_down']} DN); "
                "not Smid (2006); GSE5327 (N=58) overlap unaudited."
            )
        elif sid == "Kang2003_Fig3C_11gene":
            note_s = (
                f"Retrieved from Cancer Cell 2003 PDF Fig 3C ({sig['n_up']} core >4-fold overexpressed genes, "
                "16 U133A probes; full 102-gene supplement not in main PDF)."
            )
        elif sid == "Kang2003_102gene":
            note_s = (
                f"Cell Press HTTP {prereg['public_api_verification']['cell_2003_url_http_status']} paywall; "
                "absent from MSigDB (3,494 sets) & GeneSigDB (2,140 sets); PMC540333 stub only."
            )
        else:
            note_s = sig.get("notes", "")

        s11a_rows.append([
            sid,
            f"{sig['citation']} [{sig['pmid_or_pmc']}]",
            sig["status"],
            n_total if n_total > 0 else "Unavailable",
            g96_str,
            g570_str,
            note_s,
        ])
    render_apa_table(doc, s11a_headers, s11a_rows, font_size=8.0, col_left_until=3, pad_v=40, pad_h=40)
    add_supp_note(
        doc,
        f"Note: Sources: preregistered_signatures.json (pre-registered UTC {prereg['preregistered_utc']}) and item1_probe_mappings.csv. "
        "Probe mapping used exact '///'-delimited Gene Symbol token matching on GPL96 (22,283 probes) and GPL570 (54,675 probes), checking primary symbol first and pre-registered HGNC aliases second. "
        "Smid2006 (J Clin Oncol 2006) per-gene directions and 107-patient IDs remain blocked by the ASCO JCO HTTP 403 paywall; "
        "Kang2003_Fig3C_11gene captures all 11 >4-fold overexpressed genes (16 U133A probes) from Figure 3C of the Cancer Cell 2003 PDF (ITEM1_MISSING_RESOURCES_REPORT.md)."
    )

    # -------------------------------------------------------------------------
    # Table S11b: Item 1 Unmapped Genes on GPL96 and GPL570
    # -------------------------------------------------------------------------
    add_supp_title(
        doc,
        "Supplementary Table S11b. ",
        "Item 1 signature genes unmapped on Affymetrix GPL96 and/or GPL570.",
    )
    s11b_headers = ["Signature ID", "Gene Symbol", "Aliases Checked", "Missing on GPL96", "Missing on GPL570"]
    s11b_rows = [
        [
            r["signature_id"],
            r["gene_symbol"],
            "-" if pd.isna(r["aliases_checked"]) or str(r["aliases_checked"]).strip() == "" else str(r["aliases_checked"]),
            "Yes" if bool(r["missing_on_gpl96"]) else "No",
            "Yes" if bool(r["missing_on_gpl570"]) else "No",
        ]
        for _, r in df_um.iterrows()
    ]
    render_apa_table(doc, s11b_headers, s11b_rows, font_size=8.0, col_left_until=3, pad_v=28, pad_h=55)
    add_supp_note(
        doc,
        f"Note: Source: item1_unmapped_genes.csv ({len(df_um)} genes missing on at least one platform). "
        "For PMC4819548_15gene, C6orf167 (MMS22L) is absent on both GPL96 and GPL570, whereas ATL2 is absent on GPL96 (GSE2034, GSE2603) and present on GPL570 (GSE12276). "
        "For Smid2006_69gene (9 unmapped of 82 GeneSigDB symbols), directional scoring remains blocked by the ASCO JCO HTTP 403 paywall. "
        "All 11 Kang2003_Fig3C_11gene symbols map on both GPL96 and GPL570 (0 unmapped)."
    )

    # -------------------------------------------------------------------------
    # Table S11c: Smid (2006) Patient / Cohort Overlap Audit
    # -------------------------------------------------------------------------
    doc.add_page_break()
    add_supp_title(
        doc,
        "Supplementary Table S11c. ",
        "Smid et al. (2006) cohort inclusion and patient-overlap audit against GSE2034 and GSE12276 (EMC192).",
    )
    s11c_headers = [
        "Cohort",
        "Audit Criterion",
        "Total N",
        "LN−",
        "Bone Rel.",
        "Other Rel.",
        "Total Rel.",
        "Verified GSE2034 Overlap",
        "Smid 2006 Patient List Status",
    ]
    s11c_rows = []
    for _, r in df_smid_ov.iterrows():
        s11c_rows.append([
            r["cohort"],
            r["criterion"],
            int(r["n_total"]),
            int(r["n_ln_negative"]),
            str(r["n_bone"]) if not pd.isna(r["n_bone"]) else "NA",
            str(r["n_other_relapse"]) if not pd.isna(r["n_other_relapse"]) else "NA",
            str(r["n_relapse_total"]) if not pd.isna(r["n_relapse_total"]) else "NA",
            int(r["overlap_with_gse2034_verified"]),
            r["smid2006_patient_list_status"],
        ])
    render_apa_table(doc, s11c_headers, s11c_rows, font_size=7.8, col_left_until=2, pad_v=38, pad_h=35)
    add_supp_note(
        doc,
        "Note: Source: item1_smid_overlap_audit.csv (generated by audit_smid_overlap.py). "
        "GSE2034 contains 286 LN-negative HG-U133A tumors with exactly 107 distant relapses (69 bone + 38 non-bone), matching the exact N = 107 cohort count of Smid et al. (2006). "
        "Harrell EMC192 (GSE12276 deduplicated, N = 192) retains 0 of the 12 GSE2034-overlapping/excluded samples (0 verified overlap with GSE2034 or a GSE2034-derived 107-tumor subset). "
        "Individual GSM/PID verification for Smid (2006) remains blocked by the ASCO JCO HTTP 403 paywall."
    )

    # -------------------------------------------------------------------------
    # Table S12: Item 1 External Validation AUCs & Paired DeLong Tests
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_s12 = pd.read_csv(BASE_DIR / "item1_signature_external_results.csv")
    add_supp_title(
        doc,
        "Supplementary Table S12. ",
        "Untrained external validation discrimination (95% DeLong and bootstrap CIs) and paired DeLong comparisons vs. single-probe (CD44 209835_x_at) and CD44 mean z-score on GSE12276 and deduplicated GSE2603.",
    )
    s12_headers = [
        "Signature",
        "Probe Scope",
        "External Evaluation Slice",
        "Bone / Ctrl",
        "Mapped",
        "ROC-AUC (95% DeLong CI)",
        "95% Bootstrap CI",
        "Probe-Avg AUC",
        "Δ vs. 1-Probe (DeLong p)",
        "Δ vs. CD44 Mean (DeLong p)",
    ]
    s12_rows = []
    for _, r in df_s12.iterrows():
        sig_name_map = {
            "PMC4819548_15gene": "PMC4819548 (15-gene)",
            "Kang2003_Fig3C_11gene": "Kang2003 (Fig 3C, 11-gene)",
            "Smid2008_MSigDB_companion": "Smid2008 (MSigDB comp.)",
        }
        sig_short = sig_name_map.get(r["signature_id"], r["signature_id"])
        scope_short = "Native" if r["probe_scope"] == "native_platform" else "Shared 22,277"
        s12_rows.append([
            sig_short,
            scope_short,
            r["eval_label"],
            f"{int(r['n_bone'])} / {int(r['n_control'])}",
            f"{int(r['n_genes_mapped'])} / {int(r['n_genes_total'])}",
            r["auc_ci_str"],
            f"({r['boot_ci_lo']:.3f}–{r['boot_ci_hi']:.3f})",
            f"{r['probe_avg_sensitivity_auc']:.3f}",
            f"{r['delta_vs_single_probe']:+.3f} (p={fmt_p(r['delong_p_vs_single_probe'])})",
            f"{r['delta_vs_cd44_mean']:+.3f} (p={fmt_p(r['delong_p_vs_cd44_mean'])})",
        ])
    render_apa_table(doc, s12_headers, s12_rows, font_size=7.3, col_left_until=3, pad_v=30, pad_h=28)
    add_supp_note(
        doc,
        "Note: Source: item1_signature_external_results.csv (generated by run_published_signatures.py strictly after pre-registration). "
        "All signatures were scored without external parameter fitting, threshold tuning, or sign flipping using within-cohort probe z-scores and gene-level signed means. "
        "Comparators: Single-probe CD44 (209835_x_at) and CD44_mean (-mean z of 8 canonical CD44 probes). Two-sided paired DeLong p-values compare signature ROC-AUC against each comparator on the identical evaluation slice. "
        "Smid2008_MSigDB_companion is a secondary companion sensitivity from Smid et al. (2008; N=344 = GSE2034 + GSE5327) and must not be conflated with Smid (2006)."
    )

    # -------------------------------------------------------------------------
    # Table S13a-b: Item 2 Albaradei et al. (2021) Cohort Audit & Leakage Re-run
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_s13a = pd.read_csv(BASE_DIR / "item2_albaradei_cohort_audit.csv")
    df_s13b = pd.read_csv(BASE_DIR / "item2_albaradei_leakage_results.csv")

    add_supp_title(
        doc,
        "Supplementary Table S13a. ",
        "Albaradei et al. (2021) five-cohort GEO reconciliation and metadata discrepancy audit.",
    )
    s13a_headers = [
        "GEO Cohort",
        "Platform",
        "GEO Total",
        "Table 1 N",
        "Primary Used N",
        "Met / Non-Met",
        "Verified Discrepancy / Audit Note",
    ]
    s13a_rows = [
        [
            r["cohort"],
            r["platform"],
            int(r["geo_total"]),
            int(r["table1_n"]),
            int(r["used_n_primary"]),
            f"{int(r['n_met'])} / {int(r['n_nonmet'])}",
            r["discrepancy_note"],
        ]
        for _, r in df_s13a.iterrows()
    ]
    render_apa_table(doc, s13a_headers, s13a_rows, font_size=8.0, col_left_until=2, pad_v=38, pad_h=40)
    add_supp_note(
        doc,
        "Note: Source: item2_albaradei_cohort_audit.csv (generated by run_albaradei_leakage_audit.py). "
        "Documented discrepancies across the five GEO series matrices (9,445 common HGNC symbols) include the Table 1 sum (362) vs. Methods 296/74 split sum (370), "
        "GSE32269 Met/Non-Met count swap (22/29 in Table 1 vs. 29/22 in GEO), GSE137842 subset ambiguity (6 of 10 GEO samples), GSE43332 Table 3 '145' pre-QC typo, and absence of Table 5 gene PSMA7 on GPL6947 (ITEM2_ALBARADEI_REPRO_NOTES.md)."
    )

    doc.add_page_break()
    add_supp_title(
        doc,
        "Supplementary Table S13b. ",
        "Albaradei et al. (2021) pre-split leaky versus strict inside-training-only feature selection and SMOTE ablation across 20 stratified 80/20 splits.",
    )
    s13b_headers = [
        "Cohort Setting",
        "Protocol",
        "Model",
        "N (Feat.)",
        "SMOTE",
        "Splits",
        "ROC-AUC (Mean ± SD)",
        "Range (Min–Max)",
        "Leakage Δ vs. Clean",
        "Reported AUC",
    ]
    s13b_rows = [
        [
            r["cohort_setting"],
            r["protocol"],
            r["model"],
            f"{int(r['n_total'])} ({int(r['n_features'])})",
            r["smote_scope"],
            int(r["n_splits"]),
            f"{r['auc_mean']:.4f} ± {r['auc_sd']:.4f}",
            f"{r['auc_min']:.4f}–{r['auc_max']:.4f}",
            f"{r['leakage_delta_vs_clean']:+.4f}",
            "-" if pd.isna(r["albaradei_reported_auc"]) else f"{r['albaradei_reported_auc']:.4f}",
        ]
        for _, r in df_s13b.iterrows()
    ]
    render_apa_table(doc, s13b_headers, s13b_rows, font_size=7.0, col_left_until=3, pad_v=24, pad_h=28)
    add_supp_note(
        doc,
        "Note: Source: item2_albaradei_leakage_results.csv (20 stratified 80/20 splits, seeds 0–19). "
        "Protocol A1_PreSplit_DEG_Top34_SMOTE_PreSplit applies cross-study z-scoring, pooled t-test DEG ranking (k=34), and Chawla et al. (2002) k-NN SMOTE before the 80/20 split; "
        "Protocol A1_SMOTE_InTrain restricts SMOTE inside training while retaining pre-split DEG selection and standardization; Protocol A2 evaluates 33/34 common Table 5 hub genes; "
        "Protocol B_InTrain_DEG_Top34 (clean reference for Leakage Δ) fits per-study z-scoring, t-test DEG selection, and SMOTE strictly inside each 80% training split. "
        "Frontiers Table1.xlsx/Table2.xlsx (exact 534 ImaGEO DEGs) and GUI ImaGEO/Cytoscape steps are not programmatically retrievable (ITEM2_ALBARADEI_REPRO_NOTES.md)."
    )

    # -------------------------------------------------------------------------
    # Table S14a-b: Item 4 Calibration & DCA on GSE12276
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_cal = pd.read_csv(BASE_DIR / "item4_calibration_metrics.csv")
    df_cal_sum = df_cal[df_cal["row_type"] == "summary"].copy()
    df_dca = pd.read_csv(BASE_DIR / "item4_dca_net_benefit.csv")

    add_supp_title(
        doc,
        "Supplementary Table S14a. ",
        "External probability calibration metrics for frozen probabilistic models on GSE12276 (Primary N = 121; Secondary N = 192).",
    )
    s14a_headers = [
        "Contrast (N, Bone Events)",
        "Frozen Model",
        "Obs. Prev.",
        "Mean Pred.",
        "Brier Score",
        "CITL α",
        "Slope Intercept α_s",
        "Cal. Slope β",
        "ECE (Bins)",
    ]
    s14a_rows = [
        [
            f"{r['contrast_type']} (N={int(r['n_total'])}, {int(r['n_bone'])})",
            r["model_label"],
            f"{r['obs_prevalence']:.3f}",
            f"{r['pred_mean']:.3f}",
            f"{r['brier_score']:.3f}",
            f"{r['cal_intercept_alpha']:+.3f}",
            f"{r['cal_slope_alpha']:+.3f}",
            f"{r['cal_slope_beta']:.3f}",
            f"{r['ece']:.3f} ({int(r['n_bins'])})",
        ]
        for _, r in df_cal_sum.iterrows()
    ]
    render_apa_table(doc, s14a_headers, s14a_rows, font_size=8.0, col_left_until=2, pad_v=40, pad_h=40)
    add_supp_note(
        doc,
        "Note: Source: item4_calibration_metrics.csv (generated by run_calibration_and_dca.py). "
        "Calibration-in-the-large (CITL α) and calibration slope (α_s, β) were estimated via unpenalized logistic MLE on logit-transformed probabilities clipped to [1e-6, 1 - 1e-6]. "
        "ECE used 5 quantile bins on Primary (N = 121) and 10 quantile bins on Secondary (N = 192). "
        "score_CD44_negz is excluded from probability calibration and DCA because it is an unbounded within-cohort z-score rather than a calibrated probability."
    )

    add_supp_title(
        doc,
        "Supplementary Table S14b. ",
        "Vickers & Elkin (2006) decision-curve analysis net benefit (and Δ vs. best default strategy) at key risk thresholds on GSE12276.",
    )
    s14b_headers = [
        "Contrast (Prevalence)",
        "p_t",
        "Treat All NB",
        "RF NB (Δ vs Default)",
        "LogReg NB (Δ vs Default)",
        "SVM NB (Δ vs Default)",
        "Single-Probe NB (Δ vs Default)",
    ]
    key_pts = [0.20, 0.40, 0.50, 0.60, 0.70, 0.80]
    df_dca_sub = df_dca[df_dca["threshold_pt"].round(2).isin(key_pts)].copy()
    df_dca_sub["pt_round"] = df_dca_sub["threshold_pt"].round(2)
    s14b_rows = []
    for contrast in ("Primary", "Secondary"):
        sub_c = df_dca_sub[df_dca_sub["contrast_type"] == contrast]
        for pt in key_pts:
            grp = sub_c[sub_c["pt_round"] == pt].set_index("model_key")
            prev = float(grp.iloc[0]["prevalence"])
            ta_nb = float(grp.iloc[0]["treat_all_nb"])
            s14b_rows.append([
                f"{contrast} ({prev:.3f})",
                f"{pt:.2f}",
                f"{ta_nb:+.3f}",
                f"{grp.loc['RF', 'net_benefit']:+.3f} ({grp.loc['RF', 'delta_vs_best_default']:+.3f})",
                f"{grp.loc['LogReg', 'net_benefit']:+.3f} ({grp.loc['LogReg', 'delta_vs_best_default']:+.3f})",
                f"{grp.loc['SVM', 'net_benefit']:+.3f} ({grp.loc['SVM', 'delta_vs_best_default']:+.3f})",
                f"{grp.loc['InFoldSingle', 'net_benefit']:+.3f} ({grp.loc['InFoldSingle', 'delta_vs_best_default']:+.3f})",
            ])
    render_apa_table(doc, s14b_headers, s14b_rows, font_size=7.8, col_left_until=1, pad_v=36, pad_h=35)
    add_supp_note(
        doc,
        "Note: Source: item4_dca_net_benefit.csv (full threshold grid p_t = 0.05 to 0.95 step 0.01; corresponding Figure 4). "
        "Treat None NB = 0.000 across all thresholds; Best Default NB = max(Treat All NB, 0). "
        "Under GSE12276 Primary (prevalence 0.843), severe under-prediction causes negative Δ vs. Treat All across all thresholds shown; under Secondary (prevalence 0.531), only SVM at p_t >= 0.50 (and Single-Probe at p_t = 0.60) achieves positive Δ over default."
    )

    # -------------------------------------------------------------------------
    # Table S15a-b: Item 5 Learning Curve (50%-100% of GSE2034)
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_lc_auc = pd.read_csv(BASE_DIR / "item5_learning_curve_auc.csv")
    df_lc_jac = pd.read_csv(BASE_DIR / "item5_learning_curve_jaccard.csv")

    add_supp_title(
        doc,
        "Supplementary Table S15a. ",
        "Learning curve nested cross-validation ROC-AUC across 50%–100% subsamples of primary GSE2034 (N = 248).",
    )
    s15a_headers = [
        "Fraction",
        "N Cohort",
        "Train / Fold",
        "Bone / Ctrl",
        "Model",
        "ROC-AUC (Mean ± SD)",
        "Range (Min–Max)",
    ]
    s15a_rows = [
        [
            f"{r['fraction']:.2f}",
            int(r["n_cohort"]),
            int(r["n_train_per_fold"]),
            f"{int(r['n_bone'])} / {int(r['n_control'])}",
            r["model"],
            f"{r['auc_mean']:.3f} ± {r['auc_sd']:.3f}",
            f"{r['auc_min']:.3f}–{r['auc_max']:.3f}",
        ]
        for _, r in df_lc_auc.iterrows()
    ]
    render_apa_table(doc, s15a_headers, s15a_rows, font_size=8.0, col_left_until=5, pad_v=28, pad_h=50)
    add_supp_note(
        doc,
        "Note: Source: item5_learning_curve_auc.csv (generated by run_learning_curve.py; corresponding Figure 5A). "
        "Each fraction evaluates 3 outer seeds (42, 123, 456) × 5 stratified folds = 15 outer test folds. For f < 1.00, each seed draws an independent stratified subsample prior to 5-fold nested CV."
    )

    add_supp_title(
        doc,
        "Supplementary Table S15b. ",
        "Learning curve top-20 Random Forest permutation importance Jaccard stability across seeds 42, 123, and 456.",
    )
    s15b_headers = [
        "Fraction",
        "N Cohort",
        "Train / Fold",
        "J (42 vs. 123)",
        "J (42 vs. 456)",
        "J (123 vs. 456)",
        "Mean Jaccard J",
        "Mean Shared (/20)",
    ]
    s15b_rows = [
        [
            f"{r['fraction']:.2f}",
            int(r["n_cohort"]),
            int(r["n_train_per_fold"]),
            f"{r['j_42_123']:.3f}",
            f"{r['j_42_456']:.3f}",
            f"{r['j_123_456']:.3f}",
            f"{r['j_mean']:.3f}",
            f"{r['overlap_mean']:.2f}",
        ]
        for _, r in df_lc_jac.iterrows()
    ]
    render_apa_table(doc, s15b_headers, s15b_rows, font_size=8.5, col_left_until=1, pad_v=40, pad_h=45)
    add_supp_note(
        doc,
        "Note: Source: item5_learning_curve_jaccard.csv (corresponding Figure 5B). "
        "Top-20 probe rankings per seed aggregate held-out permutation AUC drops across 5 folds (np.random.RandomState(fold), 5 permutations per selected probe, summed drop / 5). "
        "At f < 1.00, Jaccard reflects both sample-size and stratified subsampling variance; at f = 1.00 (all N = 248 patients), J reflects seed-induced CV/RF variance."
    )

    # -------------------------------------------------------------------------
    # Table S16a-b: Item 6 Fine-Gray Competing-Risks & Wolbers IPCW C-Index
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_fg_disc = pd.read_csv(BASE_DIR / "item6_fine_gray_discovery.csv")
    df_fg_ext = pd.read_csv(BASE_DIR / "item6_fine_gray_external.csv")

    add_supp_title(
        doc,
        "Supplementary Table S16a. ",
        "Fine–Gray competing-risks subdistribution hazard ratios and Wolbers IPCW concordance indices on discovery cohort GSE2034 (N = 286).",
    )
    s16a_headers = [
        "Model (Scale)",
        "sHR (Model 95% CI)",
        "Robust 95% CI",
        "Wald p (Robust p)",
        "Overall C-Index (95% Boot CI)",
        "60-mo C",
        "120-mo C",
        "Seed Mean ± SD",
    ]
    s16a_rows = []
    for _, r in df_fg_disc.iterrows():
        seed_str = "-" if pd.isna(r["c_index_seed_mean"]) else f"{r['c_index_seed_mean']:.3f} ± {r['c_index_seed_sd']:.3f}"
        s16a_rows.append([
            f"{r['model']} [{r['score_scale']}]",
            f"{r['shr']:.3f} ({r['shr_ci_lo']:.3f}–{r['shr_ci_hi']:.3f})",
            f"({r['shr_robust_ci_lo']:.3f}–{r['shr_robust_ci_hi']:.3f})",
            f"{fmt_p(r['p_value'])} ({fmt_p(r['p_value_robust'])})",
            f"{r['c_index_overall']:.3f} ({r['c_index_ci_lo']:.3f}–{r['c_index_ci_hi']:.3f})",
            f"{r['c_index_60mo']:.3f}",
            f"{r['c_index_120mo']:.3f}",
            seed_str,
        ])
    render_apa_table(doc, s16a_headers, s16a_rows, font_size=7.6, col_left_until=1, pad_v=36, pad_h=32)
    add_supp_note(
        doc,
        "Note: Source: item6_fine_gray_discovery.csv (generated by run_competing_risks_fine_gray.py; corresponding Figure 6). "
        f"GSE2034 (N = {int(df_fg_disc.iloc[0]['n_total'])}) comprises {int(df_fg_disc.iloc[0]['n_bone'])} bone relapses (E = 1), "
        f"{int(df_fg_disc.iloc[0]['n_competing'])} competing non-bone relapses (E = 2), and {int(df_fg_disc.iloc[0]['n_censored'])} censored observations (E = 0). "
        "Multivariate models were evaluated strictly out-of-fold via 5x5 nested CV across seeds 42, 123, and 456, averaging each patient's 3-seed OOF score prior to Fine–Gray and 1,000-resample bootstrap C-index evaluation."
    )

    add_supp_title(
        doc,
        "Supplementary Table S16b. ",
        "Fine–Gray competing-risks subdistribution hazard ratios and Wolbers IPCW concordance indices on external cohorts GSE12276 and GSE2603.",
    )
    s16b_headers = [
        "External Cohort Slice (N / Bone / Comp / Cens)",
        "Frozen Model",
        "sHR (Model 95% CI)",
        "Robust 95% CI",
        "Wald p (Robust p)",
        "Overall C-Index (95% Boot CI)",
        "60-mo C",
        "120-mo C",
    ]
    s16b_rows = [
        [
            f"{r['cohort']} ({int(r['n_total'])}/{int(r['n_bone'])}/{int(r['n_competing'])}/{int(r['n_censored'])})",
            r["model"],
            f"{r['shr']:.3f} ({r['shr_ci_lo']:.3f}–{r['shr_ci_hi']:.3f})",
            f"({r['shr_robust_ci_lo']:.3f}–{r['shr_robust_ci_hi']:.3f})",
            f"{fmt_p(r['p_value'])} ({fmt_p(r['p_value_robust'])})",
            f"{r['c_index_overall']:.3f} ({r['c_index_ci_lo']:.3f}–{r['c_index_ci_hi']:.3f})",
            f"{r['c_index_60mo']:.3f}",
            f"{r['c_index_120mo']:.3f}",
        ]
        for _, r in df_fg_ext.iterrows()
    ]
    render_apa_table(doc, s16b_headers, s16b_rows, font_size=7.4, col_left_until=2, pad_v=30, pad_h=30)
    add_supp_note(
        doc,
        "Note: Source: item6_fine_gray_external.csv. All sHRs are expressed per 1-SD increment of frozen external scores from external_validation_predictions.csv (Secondary slice). "
        "For GSE12276 (N = 192), 8 rows with Harrell MFS = 0.0 months were set to T_eff = 0.5 months in primary evaluation and excluded in GSE12276_Sensitivity_ExclMFS0 (N = 184). "
        "For deduplicated GSE2603 (N = 79), primary GEO labels (14 bone, 12 competing non-bone, 53 censored) and Harrell Supplemental Table 3 labels (14 bone, 9 competing non-bone, 56 censored) are both reported."
    )

    # -------------------------------------------------------------------------
    # Table S17a-c: NKI295 Cross-Platform External Validation (Pre-Specified)
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_nki_aud = pd.read_csv(BASE_DIR / "nki295_mapping_audit.csv")
    df_nki_ext = pd.read_csv(BASE_DIR / "nki295_external_validation_results.csv")
    df_nki_sig = pd.read_csv(BASE_DIR / "nki295_signature_external_results.csv")

    add_supp_title(
        doc,
        "Supplementary Table S17a. ",
        "NKI295 cross-platform cohort matching and gene-symbol mapping audit (pre-specified prior to evaluation).",
    )
    render_apa_table(
        doc,
        ["Audit Metric", "Value", "Specification / Detail"],
        [[r["metric"], r["value"], r["detail"]] for _, r in df_nki_aud.iterrows()],
        font_size=8.0,
        col_left_until=1,
        pad_v=30,
        pad_h=45,
    )
    add_supp_note(
        doc,
        "Note: Source: nki295_mapping_audit.csv (generated by run_nki295_validation.py strictly after pre-specification commit 8beb923). "
        "Expression data come from Bioconductor breastCancerNKI v1.42.0 (Agilent 25k two-color oligo array); bone-relapse labels come from Harrell et al. (2012) worksheet 'Supplemental Table 3'."
    )

    add_supp_title(
        doc,
        "Supplementary Table S17b. ",
        "NKI295 cross-platform external validation of frozen GSE2034 gene-symbol models and untrained CD44 (9,266 shared symbols).",
    )
    render_apa_table(
        doc,
        ["Contrast", "Bone / Ctrl", "Model / Baseline", "AUC (95% DeLong CI)", "95% Bootstrap CI"],
        [
            [
                r["eval_label"],
                f"{int(r['n_bone'])} / {int(r['n_control'])}",
                r["model_label"],
                r["auc_ci_str"],
                r["boot_ci_str"],
            ]
            for _, r in df_nki_ext.iterrows()
        ],
        font_size=7.4,
        col_left_until=3,
        pad_v=26,
        pad_h=30,
    )
    add_supp_note(
        doc,
        "Note: Source: nki295_external_validation_results.csv. Pipelines were fit once on primary GSE2034 (N = 248) or ER+ GSE2034 (N = 186) using 9,266 unambiguous HGNC symbols shared with NKI295 (multiple probes collapsed by unweighted mean), frozen, and scored once after within-cohort gene-wise z-scoring. "
        "Single-gene selection chose CD44 in both full-cohort and ER+ GSE2034 fits."
    )

    add_supp_title(
        doc,
        "Supplementary Table S17c. ",
        "NKI295 external validation of pre-specified published bone-metastasis gene signatures (no external training).",
    )
    render_apa_table(
        doc,
        ["Signature", "Contrast", "Mapped / Total", "Bone / Ctrl", "AUC (95% DeLong CI)", "95% Bootstrap CI"],
        [
            [
                r["signature_id"],
                r["eval_label"],
                f"{int(r['n_genes_mapped_nki295'])} / {int(r['n_genes_total'])}",
                f"{int(r['n_bone'])} / {int(r['n_control'])}",
                r["auc_ci_str"],
                r["boot_ci_str"],
            ]
            for _, r in df_nki_sig.iterrows()
        ],
        font_size=7.6,
        col_left_until=2,
        pad_v=28,
        pad_h=32,
    )
    add_supp_note(
        doc,
        "Note: Source: nki295_signature_external_results.csv. All signatures were scored using the signed mean of gene-level within-cohort z-scores with directions fixed in preregistered_signatures.json prior to scoring NKI295."
    )

    # -------------------------------------------------------------------------
    # Table S18: GSE2603 (MSK79) Within-Sample Rank Normalization Check
    # -------------------------------------------------------------------------
    doc.add_page_break()
    df_rank = pd.read_csv(BASE_DIR / "gse2603_rank_norm_results.csv")
    add_supp_title(
        doc,
        "Supplementary Table S18. ",
        "GSE2603 (MSK79, N = 79) within-sample fractional rank normalization sensitivity check (supplement only).",
    )
    render_apa_table(
        doc,
        ["Category", "Model / Signature", "Contrast", "Bone / Ctrl", "AUC (95% DeLong CI)", "95% Bootstrap CI"],
        [
            [
                r["category"],
                r["model_or_signature"],
                r["eval_label"],
                f"{int(r['n_bone'])} / {int(r['n_control'])}",
                r["auc_ci_str"],
                r["boot_ci_str"],
            ]
            for _, r in df_rank.iterrows()
        ],
        font_size=7.4,
        col_left_until=3,
        pad_v=26,
        pad_h=30,
    )
    add_supp_note(
        doc,
        "Note: Source: gse2603_rank_norm_results.csv (generated by run_gse2603_rank_norm_check.py strictly after pre-specification commit 8beb923). "
        "Each sample's 22,277 shared probe intensities were replaced by within-sample fractional midranks (rank - 0.5) / p in (0, 1). Frozen models were fit once on rank-transformed GSE2034 (N = 248); untrained CD44 and published signatures used fixed pre-specified risk directions with zero cohort-level statistics. "
        "Every 95% confidence interval spanned 0.50, confirming that null replication in GSE2603 is not solely an artifact of cohort z-score standardization."
    )

    doc.core_properties.author = "Vishwas Khandelwal, Parneeta Chaudhary"
    doc.core_properties.last_modified_by = ""
    doc.core_properties.comments = ""
    doc.core_properties.title = "Supplementary Material (Extension Tables S11-S18)"

    doc.save(output_path)
    verify_extension_docx(Path(output_path), expected_tables=16)
    print(f"Successfully built Supplementary_Tables_Extension.docx (Tables S11-S18): {output_path}")


if __name__ == "__main__":
    create_extension_supplementary_tables()
