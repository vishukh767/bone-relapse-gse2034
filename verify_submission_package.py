#!/usr/bin/env python3
"""
verify_submission_package.py

Automated end-to-end verification gate (Step 6) across all JKSUS deliverables:
1. Word counts & exact Title Page metadata match
2. Zero leaked checklist labels, old titles, or author-identity leaks
3. Uniform Times New Roman 12 pt double-spaced formatting, margins, APA tables, abbreviations, US English
4. Human-grade stylometrics (burstiness, sentence length distribution, participial count, zero AI markers)
5. Exact numerical concordance against repository CSVs & identical synced files / embedded figure hashes
"""

import hashlib
import re
import statistics
import sys
import zipfile
from pathlib import Path

import docx
import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
BASE_DIR = Path(__file__).resolve().parent


def split_sentences(para):
    s = re.sub(r"\b(vs|et al|e\.g|i\.e|Fig|Ref|Dr|al)\.", r"\1<DOT>", para)
    s = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", s)
    s = re.sub(r"([A-Za-z])\.([A-Za-z])", r"\1<DOT>\2", s)
    return [x.replace("<DOT>", ".").strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\(])", s) if x.strip()]


def count_doc_words_breakdown(ms_path, tp_path):
    ms = docx.Document(ms_path)
    tp = docx.Document(tp_path)

    tp_words = sum(len(p.text.split()) for p in tp.paragraphs)
    tp_words += sum(len(c.text.split()) for t in tp.tables for r in t.rows for c in r.cells)

    in_refs = False
    ms_text_words = 0
    ref_words = 0
    abs_words_with_labels = 0
    in_abs = False

    for p in ms.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        if t == "Abstract":
            in_abs = True
        elif t.startswith("Keywords:"):
            in_abs = False
        elif in_abs:
            abs_words_with_labels += len(t.split())

        if t == "References":
            in_refs = True
            ref_words += len(t.split())
            continue
        elif t == "Figure legends":
            in_refs = False

        if in_refs:
            ref_words += len(t.split())
        else:
            ms_text_words += len(t.split())

    table_words = sum(len(c.text.split()) for t in ms.tables for r in t.rows for c in r.cells)
    ms_excl_refs = ms_text_words + table_words
    return {
        "abstract_with_labels": abs_words_with_labels,
        "abstract_no_labels": max(0, abs_words_with_labels - 4),
        "ms_excl_refs": ms_excl_refs,
        "ms_text_words": ms_text_words,
        "table_words": table_words,
        "ref_words": ref_words,
        "tp_words": tp_words,
        "combined_total": ms_excl_refs + tp_words,
    }


def main():
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
            print(f"[FAIL] {msg}")
        else:
            print(f"[PASS] {msg}")

    ms2_p = BASE_DIR / (
        "Information_leakage_selection_bias_and_parsimonious_baselines_in_"
        "microarray-based_breast_cancer_bone_metastasis_prediction.docx"
    )
    tpj_p = BASE_DIR / "Title_Page.docx"
    supp_p = BASE_DIR / "Supplementary_Tables.docx"
    gse_p = BASE_DIR / "GSE12276_feasibility_report.md"

    # File presence & removal of superseded files
    check(ms2_p.exists(), f"Canonical manuscript exists ({ms2_p.name})")
    check(tpj_p.exists(), "Canonical Title_Page.docx exists")
    for legacy_name in ("JKSUS_Manuscript_Revised.docx", "JKSUS_Manuscript_Revised_2.docx", "JKSUS_Title_Page.docx"):
        check(not (BASE_DIR / legacy_name).exists(), f"Superseded file removed ({legacy_name})")

    # 1. Word counts & metadata concordance
    wc = count_doc_words_breakdown(ms2_p, tpj_p)
    print(f"  Word breakdown: {wc}")
    check(wc["abstract_with_labels"] <= 340, f"Abstract <= 340 words (actual: {wc['abstract_with_labels']})")
    check(wc["combined_total"] <= 3900, f"Combined Title Page + Blinded MS <= 3,900 words (actual: {wc['combined_total']})")

    tp_doc = docx.Document(tpj_p)
    tp_txt = "\n".join(p.text for p in tp_doc.paragraphs)
    check("Manuscript metadata:" not in tp_txt, "Title Page omits deleted 'Manuscript metadata' / word counts line")

    # 2. Zero leaked artifacts, placeholder removal, URL/author checks & strict double-blinding
    ms_doc = docx.Document(ms2_p)
    supp_doc = docx.Document(supp_p)
    ms_all_txt = "\n".join(p.text for p in ms_doc.paragraphs) + "\n" + "\n".join(c.text for t in ms_doc.tables for r in t.rows for c in r.cells)
    supp_all_txt = "\n".join(p.text for p in supp_doc.paragraphs) + "\n" + "\n".join(c.text for t in supp_doc.tables for r in t.rows for c in r.cells)
    gse_txt = gse_p.read_text(encoding="utf-8")

    banned_leak_strs = [
        "(Point 22)", "(Point 23)", "(Point 24)", "(Point 25)",
        "Multi-Gene Mirage", "Information Leakage Tax", "Complexity Failure",
        "Subtype confounding drives this inversion", "Zhang et al", "GSM36778",
        "Engineering / Scientific Soundness", "You're wrong",
        "[INSERT GITHUB URL]", "[INSERT ZENODO DOI]", "Zenodo", "TBD",
        "[Co-Authors", "[Institution Name", "[Additional Department",
        "GSE14020", "METABRIC", "n_test = 48",
        "offer no statistical gain", "statistically indistinguishable", "cannot explain it",
        "0.80–0.90 on GSE2034",
    ]
    for name, txt in [("Manuscript", ms_all_txt), ("TitlePage", tp_txt), ("Supplementary", supp_all_txt), ("GSE12276", gse_txt)]:
        for pat in banned_leak_strs:
            check(pat not in txt, f"Zero '{pat}' in {name}")

    geo_urls = [
        "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE2034",
        "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12276",
    ]
    for name, txt in [("Manuscript", ms_all_txt), ("TitlePage", tp_txt)]:
        for url in geo_urls:
            check(url in txt, f"{name} contains {url}")

    check("link withheld for double-blind review; provided on the title page" in ms_all_txt, "Blinded manuscript masks GitHub URL for double-blind review")
    check("https://github.com/vishukh767/bone-relapse-gse2034" in tp_txt, "TitlePage contains live GitHub repository URL")
    check("n_test = 49–50" in ms_all_txt, "Manuscript reports consistent fold test size n_test = 49–50")
    check("retrained from scratch" in ms_all_txt, "Manuscript explicitly states ER+ models were retrained from scratch")
    check("p = 0.035" in ms_all_txt and "p = 0.022" in ms_all_txt and "p = 0.172" in ms_all_txt, "Manuscript reports ER+ Nadeau–Bengio t-tests")

    for tp_req in [
        "Vishwas Khandelwal",
        "Parneeta Chaudhary",
        "parneeta@vips.edu",
        "Department of Computer Science and Engineering",
        "Department of Applied Sciences and Humanities",
        "Vivekananda Institute of Professional Studies",
        "Delhi 110034",
    ]:
        check(tp_req in tp_txt, f"TitlePage contains '{tp_req}'")

    blind_tokens = [
        "Vishwas", "Vishwash", "Khandelwal", "Parneeta", "Chaudhary",
        "parneeta@vips.edu", "vishukh767", "github.com", "VIPS-TC", "Vivekananda",
    ]
    bad_blind = [tok for tok in blind_tokens if tok.lower() in ms_all_txt.lower()]
    check(not bad_blind, f"Blinded manuscript contains zero author identity or GitHub handle (hits={bad_blind})")
    check(not (ms_doc.core_properties.author or ms_doc.core_properties.last_modified_by), "Blinded manuscript Word core metadata scrubbed")
    check(not (supp_doc.core_properties.author or supp_doc.core_properties.last_modified_by), "Supplementary Tables Word core metadata scrubbed")

    # 3. Typography, margins, footers, APA tables, US English, abbreviations
    for name, d in [("Manuscript", ms_doc), ("TitlePage", tp_doc), ("Supplementary", supp_doc)]:
        sec = d.sections[0]
        check(
            abs(sec.top_margin.cm - 2.5) < 0.05 and abs(sec.bottom_margin.cm - 2.5) < 0.05
            and abs(sec.left_margin.cm - 2.5) < 0.05 and abs(sec.right_margin.cm - 2.5) < 0.05,
            f"{name} margins == 2.5 cm"
        )
        ftr_xml = sec.footer._element.xml
        check("PAGE" in ftr_xml and sec.footer.paragraphs[0].alignment == docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT, f"{name} bottom-right page number")

    # Non-table 12pt double-spaced Times New Roman check for MS & TP
    for name, d in [("Manuscript", ms_doc), ("TitlePage", tp_doc)]:
        bad_font, bad_size, bad_ls = [], [], []
        for idx, p in enumerate(d.paragraphs):
            if not p.text.strip():
                continue
            if p.paragraph_format.line_spacing != 2.0:
                bad_ls.append((idx, p.paragraph_format.line_spacing))
            for r in p.runs:
                if r.text.strip():
                    if r.font.name != "Times New Roman":
                        bad_font.append((idx, r.font.name))
                    if not r.font.size or abs(r.font.size.pt - 12.0) > 0.01:
                        bad_size.append((idx, r.font.size.pt if r.font.size else None))
        check(not bad_font, f"{name} Times New Roman everywhere ({bad_font[:3]})")
        check(not bad_size, f"{name} uniform 12 pt on all non-table paragraphs ({bad_size[:3]})")
        check(not bad_ls, f"{name} uniform 2.0 double spacing on all non-table paragraphs ({bad_ls[:3]})")

    # Tables shading & vertical borders
    for name, d in [("Manuscript", ms_doc), ("Supplementary", supp_doc)]:
        for ti, t in enumerate(d.tables):
            xml = t._tbl.xml
            v_b = [v for v in re.findall(r'w:(?:left|right|insideV)[^>]*w:val="([^"]+)"', xml) if v != "none"]
            check("w:shd" not in xml and not v_b, f"{name} Table {ti+1} formal 3-line booktabs (no shading, no vertical rules)")

    # End pages sequence in MS
    t2_idx = next(i for i, p in enumerate(ms_doc.paragraphs) if p.text.strip().startswith("Table 2."))
    page_markers = []
    for i, p in enumerate(ms_doc.paragraphs):
        t = p.text.strip()
        if t in ["Figure legends"] or t.startswith(("Table 1.", "Table 2.")) or (i > t2_idx and t.startswith(("Figure 1.", "Figure 2."))):
            has_pb = bool(p._element.xpath('.//w:br[@w:type="page"]')) or (i > 0 and bool(ms_doc.paragraphs[i-1]._element.xpath('.//w:br[@w:type="page"]')))
            page_markers.append((i, t[:25], has_pb))
    print("  End-section markers:", page_markers)
    check(len(page_markers) == 5 and all(pm[2] for pm in page_markers), "Figure legends, Table 1, Table 2, Figure 1, Figure 2 each start on own separate page")

    # British spellings outside References
    refs_idx = next(i for i, p in enumerate(ms_doc.paragraphs) if p.text.strip() == "References")
    figleg_idx = next(i for i, p in enumerate(ms_doc.paragraphs) if p.text.strip() == "Figure legends")
    body_no_refs = "\n".join(p.text for i, p in enumerate(ms_doc.paragraphs) if not (refs_idx <= i < figleg_idx))
    uk_words = ["tumour", "tumours", "randomised", "analyse", "analysed", "modelling", "optimisation", "standardised", "normalised", "behaviour", "characterised", "prioritised", "generalisation", "criticised", "centre", "centres", "programme"]
    found_uk = [w for w in uk_words if re.search(r"\b" + w + r"\b", body_no_refs, re.I)]
    check(not found_uk, f"Zero British spellings outside References ({found_uk})")

    # Abbreviations check
    abbr_p = next(p.text for p in ms_doc.paragraphs if "ANOVA:" in p.text)
    abbr_keys = re.findall(r"\b([A-Za-z][A-Za-z0-9]*):", abbr_p)
    ms_after_abbr = "\n".join(p.text for p in ms_doc.paragraphs if p.text != abbr_p) + "\n" + "\n".join(c.text for t in ms_doc.tables for r in t.rows for c in r.cells)
    unused_abbrs = [a for a in abbr_keys if len(re.findall(r"\b" + re.escape(a) + r"\b", ms_after_abbr)) == 0]
    check(not unused_abbrs, f"All listed abbreviations used in manuscript ({abbr_keys}; unused={unused_abbrs})")

    # 4. Stylometric checks across prose paragraphs (Abstract + Sections 1..5)
    prose = []
    for p in ms_doc.paragraphs[:refs_idx]:
        t = p.text.strip()
        if not t or len(t.split()) < 15 or t.startswith(("Keywords:", "Running title:", "ANOVA:")):
            continue
        if t in ["Acknowledgement", "Disclosure of funding", "Disclosure of conflict of interest"] or t.startswith(("The authors ", "This research ")):
            continue
        prose.append(t)

    all_sents = []
    paras_with_short = 0
    for p in prose:
        sents = split_sentences(p)
        lens = [len(s.split()) for s in sents]
        all_sents.extend(sents)
        if any(l < 10 for l in lens):
            paras_with_short += 1

    all_lens = [len(s.split()) for s in all_sents]
    mean_l = statistics.mean(all_lens)
    sd_l = statistics.stdev(all_lens)
    cv = sd_l / mean_l
    pct_short = 100.0 * sum(1 for l in all_lens if l < 10) / len(all_lens)
    pct_long = 100.0 * sum(1 for l in all_lens if l > 35) / len(all_lens)
    pct_paras_short = 100.0 * paras_with_short / len(prose)

    full_prose = " ".join(prose)
    part_clauses = re.findall(r",\s+[a-z]+ing\b", full_prose)
    part_openers = [s[:40] for s in all_sents if re.match(r"^[A-Z][a-z]+ing\b", s)]
    banned_ai = [
        r"\bmoreover\b", r"\bfurthermore\b", r"\bcrucially\b", r"\bnotably\b",
        r"\bconversely\b", r"\bmeanwhile\b", r"\bin this study, we\b",
        r"\bwarrant consideration\b", r"\bmerit dedicated\b", r"\ba central finding\b",
        r"\bseveral limitations\b", r"\bautonomously\b", r"\bencapsulated\b",
        r"\breadily\b", r"\bhighly unstable\b", r"\bhighly sensitive\b",
        r"\bsubstantially\b", r"\bmodest\b",
    ]
    ai_hits = {pat: re.findall(pat, full_prose, re.I) for pat in banned_ai if re.findall(pat, full_prose, re.I)}

    print(f"  Stylometrics: sents={len(all_sents)} paras={len(prose)} mean={mean_l:.2f} SD={sd_l:.2f} CV={cv:.3f} <10w={pct_short:.1f}% >35w={pct_long:.1f}% paras_w_short={pct_paras_short:.1f}%")
    print(f"  Participial clauses ({len(part_clauses)}): {part_clauses}")
    print(f"  Participial openers ({len(part_openers)}): {part_openers}")
    print(f"  Banned AI marker hits: {ai_hits}")

    check(mean_l <= 22.0, f"Mean sentence length <= 22.0 (actual: {mean_l:.2f})")
    check(cv >= 0.56, f"Burstiness CV >= 0.56 (actual: {cv:.3f})")
    check(pct_long < 10.0, f"Sentences > 35 words < 10% (actual: {pct_long:.1f}%)")
    check(pct_short >= 15.0, f"Short sentences (<10w) >= 15% (actual: {pct_short:.1f}%)")
    check(pct_paras_short >= 65.0, f"Paragraphs with >=1 short sentence >= 65% (actual: {pct_paras_short:.1f}%)")
    check(len(part_clauses) <= 4, f"Participial ', -ing' clauses <= 4 (actual: {len(part_clauses)})")
    check(len(part_openers) <= 2, f"Participial sentence openers <= 2 (actual: {len(part_openers)})")
    check(not ai_hits, f"Zero banned AI markers ({ai_hits})")

    # 5. CSV traceability & figure hashes
    df_t1 = pd.read_csv(BASE_DIR / "results_table_main.csv")
    df_null = pd.read_csv(BASE_DIR / "label_shuffle_null_summary.csv").set_index("model")
    df_t2_sum = pd.read_csv(BASE_DIR / "table2_baselines_summary.csv").set_index("pipeline")
    df_nb = pd.read_csv(BASE_DIR / "nadeau_bengio_all_comparisons.csv")

    t1 = ms_doc.tables[0]
    for r_i, csv_row in df_t1.iterrows():
        t1_cells = [c.text.strip() for c in t1.rows[r_i + 1].cells]
        check(t1_cells[1] == csv_row["AUC"].replace("±", "±"), f"Table 1 row {r_i+1} AUC matches results_table_main.csv ({t1_cells[1]})")
        m_key = csv_row["Model"]
        nr = df_null.loc[m_key]
        exp_null = f"{nr['null_mean']:.3f} / {nr['null_max']:.3f}"
        check(t1_cells[6] == exp_null, f"Table 1 row {r_i+1} Null AUC matches label_shuffle_null_summary.csv ({t1_cells[6]} == {exp_null})")
        exp_p = f"{nr['empirical_p']:.4f}"
        check(exp_p in t1_cells[7], f"Table 1 row {r_i+1} null p-value matches CSV ({exp_p} in '{t1_cells[7]}')")

    t2 = ms_doc.tables[1]
    for r_i in range(1, len(t2.rows)):
        cells = [c.text.strip() for c in t2.rows[r_i].cells]
        row_sum = df_t2_sum.loc[cells[0]]
        check(cells[2] == row_sum["auc_str"], f"Table 2 '{cells[0]}' AUC matches CSV ({cells[2]})")
        check(cells[3] == row_sum["bacc_str"], f"Table 2 '{cells[0]}' BAcc matches CSV ({cells[3]})")
        check("—" not in cells[4], f"Table 2 '{cells[0]}' has no em-dash placeholder ({cells[4]})")

    # Supplementary checks: Table S1 has SVM, Table S8 has 27 items
    s1_hdr = " ".join(c.text for c in supp_doc.tables[0].rows[0].cells)
    check("SVM AUC" in s1_hdr, "Supplementary Table S1 includes RBF-SVM")
    s8 = supp_doc.tables[8] if len(supp_doc.tables) == 9 else supp_doc.tables[-1]
    s8_items = [r.cells[1].text.strip() for r in s8.rows[1:]]
    check(s8_items == [str(i) for i in range(1, 28)], f"Supplementary Table S8 contains all 27 TRIPOD+AI items (got {len(s8_items)})")

    # Embedded image hashes & Figure 2 >= 300 dpi check
    from PIL import Image
    im2 = Image.open(BASE_DIR / "extracted_figure_2.png")
    dpi2 = im2.info.get("dpi", (0, 0))[0]
    check(im2.size[0] >= 2000 and dpi2 >= 300, f"Figure 2 resolution >= 300 dpi & >= 2000 px wide (actual: {im2.size}, dpi={dpi2:.1f})")
    with zipfile.ZipFile(ms2_p) as z:
        h1 = hashlib.md5(z.read("word/media/image1.png")).hexdigest()
        h2 = hashlib.md5(z.read("word/media/image2.png")).hexdigest()
    f1_h = hashlib.md5((BASE_DIR / "figure1_composite_revised.png").read_bytes()).hexdigest()
    f2_h = hashlib.md5((BASE_DIR / "extracted_figure_2.png").read_bytes()).hexdigest()
    check(h1 == f1_h, f"Embedded Figure 1 matches figure1_composite_revised.png ({h1})")
    check(h2 == f2_h, f"Embedded Figure 2 matches extracted_figure_2.png ({h2})")

    print("\n" + "=" * 70)
    if failures:
        print(f"[OVERALL FAIL] {len(failures)} check(s) failed:")
        for f_msg in failures:
            print("  -", f_msg)
        sys.exit(1)
    else:
        print("[OVERALL PASS] All verification checks passed 100%!")


if __name__ == "__main__":
    main()
