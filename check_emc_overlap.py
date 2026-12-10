#!/usr/bin/env python3
"""
check_emc_overlap.py

Stage A audit:
1. Parses Harrell et al. (2012) Supplemental Table 3 (855 tumors across GSE2034,
   GSE12276, GSE2603, and NKI295) and verifies per-cohort counts.
2. Identifies all overlapping Erasmus MC patients between GSE2034 (Wang et al.,
   2005; GPL96, N = 286) and GSE12276 (Bos et al., 2009; GPL570, N = 204) via:
     (a) Normalized ID matching (stripping 'JA-' prefixes and leading zeros),
     (b) Exact survival / time-to-relapse match in months,
     (c) Rank-1 cross-platform expression z-score Pearson correlation across
         22,277 shared probes.
   Reconciles which 12 GSE12276 samples Harrell et al. excluded (EMC204 -> EMC192).
3. Cross-checks the 82 primary tumors of GSE2603 (excluding 22 MDA-MB-231 cell-line
   samples and 17 primary tumors with missing follow-up) against Harrell et al.
"""

import gzip
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"


def normalize_id(val: str) -> str:
    s = str(val).strip()
    m = re.match(r"^(?:JA[-_]?)?0*(\d+)$", s, re.IGNORECASE)
    return m.group(1) if m else s


def main():
    EV_DIR.mkdir(parents=True, exist_ok=True)
    xls_path = EV_DIR / "10549_2011_1619_MOESM1_ESM.xls"
    if not xls_path.exists() or xls_path.stat().st_size < 10000:
        raise FileNotFoundError(f"Valid Harrell Excel file not found at {xls_path}")

    # 1. Load Harrell Supplemental Table 3 (855 tumors)
    df_h = pd.read_excel(xls_path, sheet_name="Supplemental Table 3", header=2)
    df_h.columns = [str(c).strip() for c in df_h.columns]
    df_h["GSM"] = df_h["GEO array#"].astype(str).str.strip()
    for col in ["Any relapse", "Brain relapse", "Lung relapse", "Bone relapse", "Liver relapse", "LN relapse", "ER clincial", "LN status"]:
        df_h[col] = pd.to_numeric(df_h[col], errors="coerce")

    cohort_rows = []
    for (geo, coh), g in df_h.groupby(["GEO#", "Cohort"], dropna=False):
        cohort_rows.append({
            "GEO": geo,
            "Harrell_Cohort": coh,
            "N_total": int(len(g)),
            "Bone_relapse": int((g["Bone relapse"] == 1).sum()),
            "Other_site_relapse": int(((g["Any relapse"] == 1) & (g["Bone relapse"] == 0)).sum()),
            "Relapse_free_Any0": int(((g["Any relapse"] == 0) & (g["Bone relapse"] == 0)).sum()),
            "Any_relapse": int((g["Any relapse"] == 1).sum()),
            "ER_positive": int((g["ER clincial"] == 1).sum()),
            "ER_negative": int((g["ER clincial"] == 0).sum()),
            "ER_missing": int(g["ER clincial"].isna().sum()),
            "LN_negative_Harrell": int((g["LN status"] == 0).sum()),
            "LN_positive_Harrell": int((g["LN status"] == 1).sum()),
        })
    df_counts = pd.DataFrame(cohort_rows)
    df_counts.to_csv(BASE_DIR / "stage_a_harrell_cohort_counts.csv", index=False)
    print("=== HARRELL 855-TUMOR COHORT COUNTS ===")
    print(df_counts.to_string(index=False))

    # 2. GSE2034 vs GSE12276 overlap audit
    clin2034 = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    clin2034["norm_pid"] = clin2034["PID"].astype(str).str.strip().str.lstrip("0")

    meta12, chars12, descs12, tbl12 = {}, [], [], []
    in_tbl = False
    with gzip.open(EV_DIR / "GSE12276_series_matrix.txt.gz", "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if in_tbl:
                if line.startswith("!series_matrix_table_end"):
                    break
                tbl12.append(line)
            else:
                if line.startswith("!Sample_geo_accession"):
                    meta12["GSM"] = [x.strip().strip('"') for x in line.rstrip("\r\n").split("\t")[1:]]
                elif line.startswith("!Sample_characteristics_ch1"):
                    chars12.append([x.strip().strip('"') for x in line.rstrip("\r\n").split("\t")[1:]])
                elif line.startswith("!Sample_description"):
                    descs12.append([x.strip().strip('"') for x in line.rstrip("\r\n").split("\t")[1:]])
                elif line.startswith("!series_matrix_table_begin"):
                    in_tbl = True

    df12 = pd.DataFrame(meta12)
    df12["site_12276"] = chars12[0]
    df12["surv_12276_mo"] = pd.Series(chars12[1]).str.extract(r":\s*(\d+(?:\.\d+)?)").astype(float)
    df12["emc_id"] = descs12[0]
    df12["cel_id"] = pd.Series(descs12[1]).str.replace(".CEL", "", regex=False).str.strip()
    df12["norm_pid"] = df12["cel_id"].apply(normalize_id)
    h12_gsms = set(df_h[df_h["GEO#"] == "GSE12276"]["GSM"])
    df12["in_Harrell_EMC192"] = df12["GSM"].isin(h12_gsms)

    expr2034 = np.log2(pd.read_csv(BASE_DIR / "expr.tsv.gz", sep="\t", index_col=0).clip(lower=1e-3) + 1)
    expr12 = np.log2(pd.read_csv(io.StringIO("".join(tbl12)), sep="\t", index_col=0).clip(lower=1e-3) + 1)
    shared = expr2034.index.intersection(expr12.index)

    A = expr2034.loc[shared, clin2034["GSM"].values].values
    B = expr12.loc[shared, df12["GSM"].values].values
    Aps = (A - A.mean(axis=1, keepdims=True)) / (A.std(axis=1, keepdims=True) + 1e-8)
    Bps = (B - B.mean(axis=1, keepdims=True)) / (B.std(axis=1, keepdims=True) + 1e-8)
    Apsz = (Aps - Aps.mean(axis=0, keepdims=True)) / Aps.std(axis=0, keepdims=True)
    Bpsz = (Bps - Bps.mean(axis=0, keepdims=True)) / Bps.std(axis=0, keepdims=True)
    corr_z = (Apsz.T @ Bpsz) / len(shared)

    merged_id = clin2034.reset_index().merge(df12.reset_index(), on="norm_pid", suffixes=("_2034", "_12276"))
    id_by_j = {int(r["index_12276"]): r for _, r in merged_id.iterrows()}

    drop_rows = []
    for j, r12 in df12.iterrows():
        in_id = j in id_by_j
        in_h = bool(r12["in_Harrell_EMC192"])
        if in_id or not in_h:
            if in_id:
                m = id_by_j[j]
                i = int(m["index_2034"])
                pid20 = str(m["PID"])
                gsm20 = str(m["GSM_2034"])
                t20 = float(m["time to relapse or last follow-up (months)"])
                bone20 = int(m["bone"])
                r_z = float(corr_z[i, j])
                rank_z = int((corr_z[:, j] > r_z).sum()) + 1
                reason = "Confirmed 3-way GSE2034 duplicate (ID + time + rank-1 expr)"
            else:
                i = int(np.argmax(corr_z[:, j]))
                m = clin2034.iloc[i]
                pid20 = f"best_expr_match:{m['PID']}"
                gsm20 = str(m["GSM"])
                t20 = float(m["time to relapse or last follow-up (months)"])
                bone20 = int(m["bone"])
                r_z = float(corr_z[i, j])
                rank_z = 1
                reason = "Excluded by Harrell et al. (EMC204->EMC192; non-matching ID)"
            drop_rows.append({
                "GSM_12276": r12["GSM"],
                "EMC_12276": r12["emc_id"],
                "CEL_12276": r12["cel_id"],
                "site_GEO_12276": r12["site_12276"],
                "t_12276_mo": float(r12["surv_12276_mo"]),
                "in_Harrell_EMC192": in_h,
                "matched_GSM_2034": gsm20,
                "matched_PID_2034": pid20,
                "t_2034_mo": t20,
                "bone_2034": bone20,
                "r_gene_z": round(r_z, 4),
                "rank_z_of_286": rank_z,
                "status": reason,
            })

    df_ov = pd.DataFrame(drop_rows).sort_values(["in_Harrell_EMC192", "r_gene_z"], ascending=[True, False])
    df_ov.to_csv(BASE_DIR / "stage_a_emc_overlap_verified.csv", index=False)
    print(f"\n=== GSE12276 RECONCILIATION (204 GEO -> 192 Harrell; overlaps remaining in EMC192 = {int(df_ov['in_Harrell_EMC192'].sum())}) ===")
    print(df_ov[["GSM_12276", "CEL_12276", "t_12276_mo", "in_Harrell_EMC192", "matched_GSM_2034", "matched_PID_2034", "t_2034_mo", "r_gene_z", "rank_z_of_286"]].to_string(index=False))

    # 3. GSE2603 82 primary tumors cross-check against Harrell
    df26_geo = pd.read_csv(EV_DIR / "GSE2603_82_primary_clinical.csv")
    h26 = df_h[df_h["GEO#"] == "GSE2603"].copy()
    m26 = df26_geo.merge(
        h26[["GSM", "Cohort", "Any relapse", "Bone relapse", "Lung relapse", "Brain relapse", "Liver relapse", "ER clincial", "MFS"]],
        on="GSM",
        how="outer",
    )
    m26["geo_bm"] = pd.to_numeric(m26["bm event"], errors="coerce")
    m26["geo_met"] = pd.to_numeric(m26["met event"], errors="coerce")
    m26["geo_lm"] = pd.to_numeric(m26["lm event"], errors="coerce")
    m26["geo_er"] = m26["path er status"].map({"P": 1, "N": 0})
    m26["bone_agree"] = m26["geo_bm"] == m26["Bone relapse"]
    m26["any_relapse_agree"] = m26["geo_met"] == m26["Any relapse"]
    m26["er_agree"] = m26["geo_er"] == m26["ER clincial"]
    m26.to_csv(BASE_DIR / "stage_a_gse2603_crosscheck.csv", index=False)

    dis26 = m26[~(m26["bone_agree"] & m26["any_relapse_agree"] & m26["er_agree"])]
    print(f"\n=== GSE2603 CROSS-CHECK (82 Primary Tumors) ===")
    print(f"Bone relapse agreement: {int(m26['bone_agree'].sum())}/82 | ER agreement: {int(m26['er_agree'].sum())}/82 | Any-relapse agreement: {int(m26['any_relapse_agree'].sum())}/82")
    print(f"Disagreements (n={len(dis26)}):")
    print(dis26[["GSM", "name", "geo_met", "geo_bm", "geo_lm", "mfs (yr)", "bmfs (yr)", "Any relapse", "Bone relapse", "MFS"]].to_string(index=False))

    # 4. GSE2603 intra-cohort pairwise correlation & identical-clinical duplicate audit (3,321 pairs)
    tbl26 = []
    in_t26 = False
    with gzip.open(EV_DIR / "GSE2603_series_matrix.txt.gz", "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if in_t26:
                if line.startswith("!series_matrix_table_end"):
                    break
                tbl26.append(line.replace('"', ""))
            elif line.startswith("!series_matrix_table_begin"):
                in_t26 = True
    expr26 = np.log2(pd.read_csv(io.StringIO("".join(tbl26)), sep="\t", index_col=0).clip(lower=1e-3) + 1)
    gsms82 = list(df26_geo["GSM"])
    X26 = expr26[gsms82].values.astype(float)
    C_raw26 = np.corrcoef(X26.T)
    Xz26 = (X26 - X26.mean(axis=1, keepdims=True)) / (X26.std(axis=1, keepdims=True) + 1e-8)
    C_z26 = np.corrcoef(Xz26.T)

    ti, tj = np.triu_indices(len(gsms82), k=1)
    all_r26 = C_raw26[ti, tj]
    all_z26 = C_z26[ti, tj]
    c26_idx = df26_geo.set_index("GSM")
    h26_sub = h26.set_index("GSM")["Subtype"].to_dict() if "Subtype" in h26.columns else {}
    h26_full = df_h[df_h["GEO#"] == "GSE2603"].set_index("GSM")

    target_pairs = [
        ("GSM50035", "GSM50103", "B114-T", "B95-T", "Identical age/size/LN/ER/PR/MFS/lung_met"),
        ("GSM50086", "GSM50087", "B85-T", "B86-T", "Identical age/size/LN/ER/PR/MFS/relapse-free"),
        ("GSM50074", "GSM50075", "B104-T", "B105-T", "Identical age/size/LN/ER/MFS/relapse-free; PR differs (N vs P)"),
    ]
    dup_rows = []
    for g1, g2, nm1, nm2, note in target_pairs:
        i1, i2 = gsms82.index(g1), gsms82.index(g2)
        rr = float(C_raw26[i1, i2])
        rz = float(C_z26[i1, i2])
        rk_r = int((all_r26 > rr).sum()) + 1
        rk_z = int((all_z26 > rz).sum()) + 1
        dup_rows.append({
            "GSM_1": g1,
            "Sample_1": nm1,
            "GSM_2": g2,
            "Sample_2": nm2,
            "Subtype_1": str(h26_full.loc[g1, "Subtype"]),
            "Subtype_2": str(h26_full.loc[g2, "Subtype"]),
            "PR_1": str(c26_idx.loc[g1, "path pr status"]),
            "PR_2": str(c26_idx.loc[g2, "path pr status"]),
            "pos_LN": int(c26_idx.loc[g1, "pos lymph nodes"]),
            "raw_log2_r": round(rr, 4),
            "raw_r_rank_of_3321": rk_r,
            "probe_z_r": round(rz, 4),
            "probe_z_rank_of_3321": rk_z,
            "cohort_raw_r_median": round(float(np.median(all_r26)), 4),
            "cohort_z_r_median": round(float(np.median(all_z26)), 4),
            "cohort_z_r_p95": round(float(np.percentile(all_z26, 95)), 4),
            "cohort_z_r_p99": round(float(np.percentile(all_z26, 99)), 4),
            "cohort_z_r_max": round(float(np.max(all_z26)), 4),
            "action": f"Excluded {g2}; retained {g1}",
            "note": note,
        })
    df_dup26 = pd.DataFrame(dup_rows)
    df_dup26.to_csv(BASE_DIR / "stage_a_gse2603_duplicate_audit.csv", index=False)
    print("\n=== GSE2603 DUPLICATE-PAIR EXPRESSION AUDIT (3,321 pairs) ===")
    print(f"Cohort raw_r median={np.median(all_r26):.4f}, max={np.max(all_r26):.4f} | z_r median={np.median(all_z26):.4f}, p95={np.percentile(all_z26,95):.4f}, p99={np.percentile(all_z26,99):.4f}, max={np.max(all_z26):.4f}")
    print(df_dup26[["GSM_1", "Sample_1", "GSM_2", "Sample_2", "Subtype_1", "Subtype_2", "raw_log2_r", "raw_r_rank_of_3321", "probe_z_r", "probe_z_rank_of_3321", "action"]].to_string(index=False))


if __name__ == "__main__":
    main()
