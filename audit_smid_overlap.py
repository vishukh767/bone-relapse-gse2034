#!/usr/bin/env python3
"""
audit_smid_overlap.py

Audits patient overlap and inclusion-criteria alignment between:
  - Smid et al. (J Clin Oncol 2006;24(15):2261-2267, PMID 16636340):
    107 lymph-node-negative Erasmus MC primary breast tumors with distant relapse
    profiled on Affymetrix HG-U133A (69 bone vs 38 non-bone relapse).
  - GSE2034 (Wang et al., 2005; N=286 LN-negative primary breast tumors)
  - GSE12276 (Bos et al., 2009; GEO N=204 -> Harrell deduplicated EMC192)
  - Smid et al. (2008) MSigDB companion cohort (N=344 = GSE2034 N=286 + GSE5327 N=58)

Outputs:
  - item1_smid_overlap_audit.csv
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"


def main() -> None:
    clin2034 = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    ov_emc = pd.read_csv(BASE_DIR / "stage_a_emc_overlap_verified.csv")
    harrell_counts = pd.read_csv(BASE_DIR / "stage_a_harrell_cohort_counts.csv")
    clin12_geo = pd.read_csv(EV_DIR / "GSE12276_clinical_parsed.csv")
    df_h = pd.read_excel(
        EV_DIR / "10549_2011_1619_MOESM1_ESM.xls",
        sheet_name="Supplemental Table 3",
        header=2,
    )
    df_h.columns = [str(c).strip() for c in df_h.columns]

    # GSE2034 clinical checks
    n2034_total = int(len(clin2034))
    n2034_ln_neg = int((clin2034["lymph node status"].astype(str).str.lower() == "negative").sum())
    n2034_bone = int((clin2034["bone"] == 1).sum())
    n2034_other_rel = int(((clin2034["relapse"] == 1) & (clin2034["bone"] == 0)).sum())
    n2034_rel_total = int((clin2034["relapse"] == 1).sum())
    assert n2034_total == 286 and n2034_ln_neg == 286
    assert n2034_bone == 69 and n2034_other_rel == 38 and n2034_rel_total == 107

    # Harrell GSE2034 coding row
    h2034 = harrell_counts[harrell_counts["GEO"] == "GSE2034"].iloc[0]

    # Harrell EMC192 checks
    h12 = df_h[df_h["GEO#"] == "GSE12276"].copy()
    n12_harrell = int(len(h12))
    n12_ln_neg = int((pd.to_numeric(h12["LN status"], errors="coerce") == 0).sum())
    n12_bone = int((pd.to_numeric(h12["Bone relapse"], errors="coerce") == 1).sum())
    n12_other = int(
        (
            (pd.to_numeric(h12["Any relapse"], errors="coerce") == 1)
            & (pd.to_numeric(h12["Bone relapse"], errors="coerce") == 0)
        ).sum()
    )
    n12_rel = int((pd.to_numeric(h12["Any relapse"], errors="coerce") == 1).sum())
    assert n12_harrell == 192 and n12_ln_neg == 192
    assert n12_bone == 102 and n12_other == 71 and n12_rel == 173

    # Overlap remaining in EMC192 vs full GEO EMC204
    ov_in_emc192 = int(ov_emc["in_Harrell_EMC192"].sum())
    ov_confirmed_3way = int(
        ov_emc["status"].astype(str).str.contains("Confirmed 3-way", case=False).sum()
    )
    ov_excluded_by_harrell = int(len(ov_emc))
    assert ov_in_emc192 == 0 and ov_confirmed_3way == 11 and ov_excluded_by_harrell == 12

    # GEO EMC204 full series check
    n12_geo_total = int(len(clin12_geo))
    assert n12_geo_total == 204
    # In GEO GSE12276, bone vs non-bone site labels are derived from Harrell + GEO local/brain/other
    geo_local = int(clin12_geo["char_0"].astype(str).str.contains("local", case=False).sum())
    geo_other_or_brain = n12_geo_total - geo_local
    # Check excluded 12 samples' bone status in GSE2034
    excl_bone_in_2034 = int((ov_emc["bone_2034"] == 1).sum())

    rows = [
        {
            "cohort": "GSE2034 (Wang2005_Clinical)",
            "criterion": "LN-negative Erasmus MC primary tumors with distant relapse (Smid 2006 design match)",
            "n_total": n2034_total,
            "n_ln_negative": n2034_ln_neg,
            "n_bone": n2034_bone,
            "n_other_relapse": n2034_other_rel,
            "n_relapse_total": n2034_rel_total,
            "overlap_with_gse2034_verified": n2034_total,
            "smid2006_patient_list_status": "BLOCKED_PAYWALL_JCO_403",
            "notes": (
                "Exact cohort count match to Smid et al. (2006): GSE2034 contains 286 LN-negative "
                "HG-U133A tumors of which 107 experienced distant relapse (69 bone + 38 non-bone = 107). "
                "Individual GSM/PID list verification in Smid (2006) is blocked by ASCO JCO HTTP 403 paywall."
            ),
        },
        {
            "cohort": "GSE2034 (Harrell2012_Coding)",
            "criterion": "Harrell et al. (2012) Supplemental Table 3 coding of GSE2034",
            "n_total": int(h2034["N_total"]),
            "n_ln_negative": int(h2034["LN_negative_Harrell"]),
            "n_bone": int(h2034["Bone_relapse"]),
            "n_other_relapse": int(h2034["Other_site_relapse"]),
            "n_relapse_total": int(h2034["Any_relapse"]),
            "overlap_with_gse2034_verified": int(h2034["N_total"]),
            "smid2006_patient_list_status": "BLOCKED_PAYWALL_JCO_403",
            "notes": (
                "Cross-check reference: Harrell Supplemental Table 3 codes 69 bone and 26 other-site "
                "relapses (95 total) in GSE2034 vs 69 bone and 38 non-bone (107 total) in GSE2034_clinical_merged.csv."
            ),
        },
        {
            "cohort": "GSE12276 (GEO_EMC204)",
            "criterion": "Unfiltered GEO GSE12276 series before Harrell et al. deduplication",
            "n_total": n12_geo_total,
            "n_ln_negative": n12_ln_neg + ov_excluded_by_harrell,
            "n_bone": "NA (GEO omits bone label; 102 in EMC192 + 12 excluded)",
            "n_other_relapse": f"{geo_other_or_brain} distant-site in GEO ({geo_local} local)",
            "n_relapse_total": geo_other_or_brain,
            "overlap_with_gse2034_verified": ov_confirmed_3way,
            "smid2006_patient_list_status": "BLOCKED_PAYWALL_JCO_403",
            "notes": (
                f"GEO GSE12276 has 204 samples, of which 12 were excluded by Harrell et al. (11 confirmed "
                f"3-way GSE2034 duplicates by ID+time+rank-1 expression [7 with bone_2034=1, {excl_bone_in_2034-7 if excl_bone_in_2034>=7 else 0} "
                f"or {excl_bone_in_2034} total bone_2034=1 across the 12 excluded] + 1 rank-1 expression match)."
            ),
        },
        {
            "cohort": "GSE12276 (Harrell_EMC192)",
            "criterion": "Deduplicated external validation cohort (EMC192) vs GSE2034 / Smid 2006",
            "n_total": n12_harrell,
            "n_ln_negative": n12_ln_neg,
            "n_bone": n12_bone,
            "n_other_relapse": n12_other,
            "n_relapse_total": n12_rel,
            "overlap_with_gse2034_verified": ov_in_emc192,
            "smid2006_patient_list_status": "BLOCKED_PAYWALL_JCO_403",
            "notes": (
                "0 verified overlap with GSE2034 (0/12 overlapping/excluded samples retained in EMC192; "
                "verified via stage_a_emc_overlap_verified.csv). Consequently, 0 verified overlap with "
                "the 107-patient Smid (2006) subset if derived from GSE2034; individual GSM/PID "
                "verification for Smid (2006) remains blocked by the JCO 2006 paywall."
            ),
        },
        {
            "cohort": "Smid2008_Discovery (GSE2034+GSE5327)",
            "criterion": "Smid et al. (2008) MSigDB companion signature discovery cohort (N=344)",
            "n_total": 344,
            "n_ln_negative": 344,
            "n_bone": "NA",
            "n_other_relapse": "NA",
            "n_relapse_total": "NA",
            "overlap_with_gse2034_verified": n2034_total,
            "smid2006_patient_list_status": "NOT_APPLICABLE_SMID2008_N344",
            "notes": (
                "Smid et al. (2008) Cancer Res 68:3108-3114 discovered SMID_BREAST_CANCER_RELAPSE_IN_BONE_UP/DN "
                "on N=344 LN-negative tumors (GSE2034 N=286 + GSE5327 N=58 ER-negative Erasmus MC tumors). "
                "GSE2034 has 0 verified overlap with EMC192, whereas GSE5327 overlap with EMC192 is unaudited/unverified."
            ),
        },
    ]

    # Fix clean note for GEO_EMC204 without fragile inline arithmetic
    rows[2]["notes"] = (
        f"GEO GSE12276 has {n12_geo_total} samples, of which {ov_excluded_by_harrell} were excluded by Harrell et al. "
        f"({ov_confirmed_3way} confirmed 3-way GSE2034 duplicates by ID+time+rank-1 expression + 1 Harrell-excluded "
        f"rank-1 expression match; {excl_bone_in_2034} of 12 matched GSE2034 records had bone_2034=1)."
    )

    out_df = pd.DataFrame(rows)
    out_path = BASE_DIR / "item1_smid_overlap_audit.csv"
    out_df.to_csv(out_path, index=False)
    print(f"Wrote {out_path} ({len(out_df)} rows):")
    print(
        out_df[
            [
                "cohort",
                "n_total",
                "n_ln_negative",
                "n_bone",
                "n_other_relapse",
                "n_relapse_total",
                "overlap_with_gse2034_verified",
                "smid2006_patient_list_status",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
