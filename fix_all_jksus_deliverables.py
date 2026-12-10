#!/usr/bin/env python3
"""
fix_all_jksus_deliverables.py

Master entrypoint regenerating all Computers in Biology and Medicine (CBM) deliverables
directly from verified repository CSVs:
1. GSE12276_feasibility_report.md
2. Information_leakage_selection_bias_and_parsimonious_baselines_in_microarray-based_breast_cancer_bone_metastasis_prediction.docx
3. Title_Page.docx
4. Highlights.docx
5. Supplementary_Tables.docx (Tables S1-S10)
6. TRACEABILITY_SUMMARY.md
"""

from build_final_jksus_submission import main as build_manuscript_bundle
from build_supplementary_tables import create_supplementary_tables


def main():
    create_supplementary_tables()
    build_manuscript_bundle()
    print("\n[SUCCESS] All CBM submission deliverables regenerated directly from verified CSVs.")


if __name__ == "__main__":
    main()
