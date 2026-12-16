#!/usr/bin/env python3
"""
run_published_signatures.py

Item 1 (Script 1C): Probe Mapping & External Evaluation of Pre-Registered
Published Bone-Metastasis Signatures.

Executed strictly AFTER the dated pre-registration commit (`preregistered_signatures.json`
and `PRE_REGISTRATION_ITEM1.md`). Zero parameters, weights, thresholds, or risk
directions are fitted, tuned, or flipped on external cohorts.

Outputs:
- item1_probe_mappings.csv
- item1_unmapped_genes.csv
- item1_signature_external_results.csv
- item1_signature_predictions.csv
"""

import gzip
import io
import json
import os
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"
GPL570_URL = "https://ftp.ncbi.nlm.nih.gov/geo/platforms/GPLnnn/GPL570/annot/GPL570.annot.gz"

CANONICAL_CD44_PROBES = [
    "204489_s_at",
    "204490_s_at",
    "209835_x_at",
    "210916_s_at",
    "212014_x_at",
    "212063_at",
    "216056_at",
    "217523_at",
]
SINGLE_PROBE_ID = "209835_x_at"


def ensure_gpl570_annot(dest: Path) -> Path:
    """Download GPL570.annot.gz atomically via temp file + Path.replace if missing."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="gpl570_", suffix=".annot.gz.tmp", dir=str(dest.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        print(f"Downloading {GPL570_URL} -> {dest} ...", flush=True)
        urllib.request.urlretrieve(GPL570_URL, tmp_path)
        tmp_path.replace(dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    return dest


def read_geo_matrix(gz_path: Path) -> pd.DataFrame:
    lines = []
    in_tbl = False
    with gzip.open(gz_path, "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if in_tbl:
                if line.startswith("!series_matrix_table_end"):
                    break
                lines.append(line)
            elif line.startswith("!series_matrix_table_begin"):
                in_tbl = True
    return pd.read_csv(io.StringIO("".join(lines)), sep="\t", index_col=0)


def read_gpl570_symbols(gz_path: Path) -> pd.DataFrame:
    lines = []
    in_tbl = False
    with gzip.open(gz_path, "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if in_tbl:
                if line.startswith("!platform_table_end"):
                    break
                lines.append(line)
            elif line.startswith("!platform_table_begin"):
                in_tbl = True
    return pd.read_csv(io.StringIO("".join(lines)), sep="\t", dtype=str, usecols=["ID", "Gene symbol"])


def zscore_cohort(X: np.ndarray) -> np.ndarray:
    """Within-cohort per-probe standardization (ddof=0, std < 1e-8 -> 1.0)."""
    mean = X.mean(axis=0, keepdims=True)
    std = X.std(axis=0, ddof=0, keepdims=True)
    std = np.where(std < 1e-8, 1.0, std)
    return (X - mean) / std


def build_symbol_index(df: pd.DataFrame, symbol_col: str, allowed_probes: set | None = None) -> dict[str, list[str]]:
    """Build token-split ('///') exact gene symbol -> sorted unique probe IDs index."""
    idx: dict[str, set[str]] = {}
    for pid, val in zip(df["ID"], df[symbol_col]):
        if allowed_probes is not None and pid not in allowed_probes:
            continue
        if pd.isna(val):
            continue
        for tok in [s.strip() for s in str(val).split("///")]:
            if tok and tok != "---":
                idx.setdefault(tok, set()).add(str(pid))
    return {k: sorted(v) for k, v in idx.items()}


def match_gene_to_probes(symbol: str, aliases: list[str], sym_index: dict[str, list[str]]) -> tuple[str | None, list[str]]:
    """Check primary symbol first, then explicit pre-registered aliases."""
    for cand in [symbol] + list(aliases):
        if cand in sym_index:
            return cand, sym_index[cand]
    return None, []


def _midrank(x: np.ndarray) -> np.ndarray:
    order = np.argsort(x)
    xs = x[order]
    n = len(xs)
    t = np.zeros(n, dtype=float)
    i = 0
    while i < n:
        j = i
        while j < n and xs[j] == xs[i]:
            j += 1
        t[i:j] = 0.5 * (i + j - 1) + 1.0
        i = j
    out = np.empty(n, dtype=float)
    out[order] = t
    return out


def delong_components(y_true: np.ndarray, y_score: np.ndarray):
    """Return (auc, se, ci_lo, ci_hi, v10, v01) via Sun & Xu (2014) fast DeLong."""
    y_true = np.asarray(y_true, dtype=int)
    y_score = np.asarray(y_score, dtype=float)
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    m, n = len(pos), len(neg)

    tx = _midrank(pos)
    ty = _midrank(neg)
    tz = _midrank(np.concatenate([pos, neg]))
    v10 = (tz[:m] - tx) / n          # length m (positives)
    v01 = 1.0 - (tz[m:] - ty) / m    # length n (negatives)

    auc = float(np.mean(v10))
    var = float(np.var(v10, ddof=1) / m + np.var(v01, ddof=1) / n)
    se = float(np.sqrt(max(var, 0.0)))
    z = float(stats.norm.ppf(0.975))
    lo = float(np.clip(auc - z * se, 0.0, 1.0))
    hi = float(np.clip(auc + z * se, 0.0, 1.0))
    return auc, se, lo, hi, v10, v01


def paired_delong_pvalue(y_true: np.ndarray, score_a: np.ndarray, score_b: np.ndarray) -> tuple[float, float, float]:
    """
    Two-sided paired DeLong z-test (DeLong et al., 1988 / Sun & Xu, 2014)
    comparing AUC(score_a) vs AUC(score_b) on identical samples.
    Returns (auc_a, auc_b, p_value).
    """
    y_true = np.asarray(y_true, dtype=int)
    m = int((y_true == 1).sum())
    n = int((y_true == 0).sum())
    auc_a, _, _, _, v10_a, v01_a = delong_components(y_true, score_a)
    auc_b, _, _, _, v10_b, v01_b = delong_components(y_true, score_b)

    s10 = np.cov(np.vstack([v10_a, v10_b]), ddof=1)
    s01 = np.cov(np.vstack([v01_a, v01_b]), ddof=1)
    cov = s10 / m + s01 / n
    var_diff = float(cov[0, 0] + cov[1, 1] - 2.0 * cov[0, 1])
    if var_diff <= 1e-15:
        return auc_a, auc_b, 1.0
    z = (auc_a - auc_b) / np.sqrt(var_diff)
    p = float(2.0 * stats.norm.sf(abs(z)))
    return auc_a, auc_b, p


def bootstrap_auc_ci(y_true: np.ndarray, y_score: np.ndarray, n_boot: int = 2000, seed: int = 42) -> tuple[float, float]:
    rng = np.random.RandomState(seed)
    pos_idx = np.where(y_true == 1)[0]
    neg_idx = np.where(y_true == 0)[0]
    aucs = []
    for _ in range(n_boot):
        bp = rng.choice(pos_idx, size=len(pos_idx), replace=True)
        bn = rng.choice(neg_idx, size=len(neg_idx), replace=True)
        idx = np.concatenate([bp, bn])
        aucs.append(roc_auc_score(y_true[idx], y_score[idx]))
    return float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5))


def score_signature(
    Z_df: pd.DataFrame,
    genes: list[dict],
    sym_index: dict[str, list[str]],
) -> tuple[np.ndarray, np.ndarray, int]:
    """
    Compute pre-registered signed gene-mean z-score and probe-average sensitivity score.
    Z_df: DataFrame indexed by GSM sample IDs, columns = probe IDs (already z-scored).
    Returns (score_gene_mean, score_probe_mean, n_genes_mapped).
    """
    gene_contribs = []
    probe_contribs = []
    for g in genes:
        direction = g.get("direction")
        if direction not in (1, -1):
            continue
        _, probes = match_gene_to_probes(g["symbol"], g.get("aliases", []), sym_index)
        valid_probes = [p for p in probes if p in Z_df.columns]
        if not valid_probes:
            continue
        p_mat = Z_df[valid_probes].values  # (n_samples, |P_g|)
        gene_z = p_mat.mean(axis=1)
        gene_contribs.append(float(direction) * gene_z)
        for j in range(p_mat.shape[1]):
            probe_contribs.append(float(direction) * p_mat[:, j])

    n_mapped = len(gene_contribs)
    if n_mapped == 0:
        raise RuntimeError("Zero mapped genes for signature!")
    score_gene_mean = np.mean(np.vstack(gene_contribs), axis=0)
    score_probe_mean = np.mean(np.vstack(probe_contribs), axis=0)
    return score_gene_mean, score_probe_mean, n_mapped


def main():
    # 1. Load pre-registered signatures
    with open(BASE_DIR / "preregistered_signatures.json", "r", encoding="utf-8") as f:
        prereg = json.load(f)
    print(f"Loaded preregistered_signatures.json (UTC: {prereg['preregistered_utc']})")

    # 2. Load GPL96 and GPL570 annotations
    g96 = pd.read_csv(BASE_DIR / "gpl96.tsv", sep="\t", dtype=str, usecols=["ID", "Gene Symbol"])
    assert len(g96) == 22283, f"Expected 22283 GPL96 probes, got {len(g96)}"

    g570_path = ensure_gpl570_annot(EV_DIR / "GPL570.annot.gz")
    g570 = read_gpl570_symbols(g570_path)
    assert len(g570) == 54675, f"Expected 54675 GPL570 probes, got {len(g570)}"

    # Load expression matrices (raw MAS5 -> log2(clip(lower=1e-3) + 1))
    e20_idx = pd.read_csv(BASE_DIR / "expr.tsv.gz", sep="\t", index_col=0, usecols=[0]).index
    e12 = np.log2(read_geo_matrix(EV_DIR / "GSE12276_series_matrix.txt.gz").clip(lower=1e-3) + 1)
    e26 = np.log2(read_geo_matrix(EV_DIR / "GSE2603_series_matrix.txt.gz").clip(lower=1e-3) + 1)

    shared_probes = set(e20_idx).intersection(set(e12.index)).intersection(set(e26.index))
    assert len(shared_probes) == 22277, f"Expected 22277 shared probes, got {len(shared_probes)}"

    idx96_native = build_symbol_index(g96, "Gene Symbol")
    idx570_native = build_symbol_index(g570, "Gene symbol")
    idx96_shared = build_symbol_index(g96, "Gene Symbol", allowed_probes=shared_probes)
    idx570_shared = build_symbol_index(g570, "Gene symbol", allowed_probes=shared_probes)

    # 3. Probe mapping & unmapped audit across ALL signatures with gene lists
    map_rows = []
    unmap_rows = []
    for sig in prereg["signatures"]:
        genes = sig.get("genes", [])
        if not genes:
            continue
        sig_id = sig["id"]
        for g in genes:
            sym = g["symbol"]
            aliases = g.get("aliases", [])
            direction = g.get("direction")

            m96, p96 = match_gene_to_probes(sym, aliases, idx96_native)
            m570, p570 = match_gene_to_probes(sym, aliases, idx570_native)

            if m96 and m570:
                matched_str = m96 if m96 == m570 else f"GPL96:{m96};GPL570:{m570}"
            elif m96:
                matched_str = m96
            elif m570:
                matched_str = m570
            else:
                matched_str = ""

            map_rows.append({
                "signature_id": sig_id,
                "input_symbol": sym,
                "matched_symbol": matched_str,
                "direction": "" if direction is None else int(direction),
                "gpl96_probes": ";".join(p96),
                "n_gpl96": len(p96),
                "gpl570_probes": ";".join(p570),
                "n_gpl570": len(p570),
                "mapped_gpl96": len(p96) > 0,
                "mapped_gpl570": len(p570) > 0,
            })

            if len(p96) == 0 or len(p570) == 0:
                unmap_rows.append({
                    "signature_id": sig_id,
                    "gene_symbol": sym,
                    "aliases_checked": ";".join(aliases),
                    "missing_on_gpl96": len(p96) == 0,
                    "missing_on_gpl570": len(p570) == 0,
                })

    df_map = pd.DataFrame(map_rows)
    df_unmap = pd.DataFrame(unmap_rows)
    df_map.to_csv(BASE_DIR / "item1_probe_mappings.csv", index=False)
    df_unmap.to_csv(BASE_DIR / "item1_unmapped_genes.csv", index=False)
    print(f"Saved item1_probe_mappings.csv ({len(df_map)} rows) & item1_unmapped_genes.csv ({len(df_unmap)} rows)")

    # 4. Prepare External Cohorts (exact sample lists and standardization matching run_external_validation.py)
    df_h = pd.read_excel(EV_DIR / "10549_2011_1619_MOESM1_ESM.xls", sheet_name="Supplemental Table 3", header=2)
    df_h.columns = [str(c).strip() for c in df_h.columns]
    df_h["GSM"] = df_h["GEO array#"].astype(str).str.strip()
    for col in ["Any relapse", "Bone relapse", "ER clincial"]:
        df_h[col] = pd.to_numeric(df_h[col], errors="coerce")

    # GSE12276 (EMC192)
    h12 = df_h[df_h["GEO#"] == "GSE12276"].copy().reset_index(drop=True)
    assert len(h12) == 192
    X12_raw_df = e12[h12["GSM"].values].T  # (192, 54675)
    Z12_all = pd.DataFrame(zscore_cohort(X12_raw_df.values), index=X12_raw_df.index, columns=X12_raw_df.columns)
    er12_mask = (h12["ER clincial"] == 1).values
    Z12_er_only = pd.DataFrame(
        zscore_cohort(X12_raw_df.values[er12_mask]),
        index=X12_raw_df.index[er12_mask],
        columns=X12_raw_df.columns,
    )

    # GSE2603 (MSK79 deduplicated)
    DEDUP_DROP_2ND = {"GSM50103", "GSM50087", "GSM50075"}
    c26_geo = pd.read_csv(EV_DIR / "GSE2603_82_primary_clinical.csv")
    h26 = df_h[df_h["GEO#"] == "GSE2603"][["GSM", "Any relapse", "Bone relapse", "ER clincial"]].copy()
    c26_raw82 = c26_geo.merge(h26, on="GSM", how="inner").reset_index(drop=True)
    c26_raw82["geo_bm"] = pd.to_numeric(c26_raw82["bm event"]).astype(int)
    c26_raw82["geo_met"] = pd.to_numeric(c26_raw82["met event"]).astype(int)
    c26 = c26_raw82[~c26_raw82["GSM"].isin(DEDUP_DROP_2ND)].reset_index(drop=True)
    assert len(c26) == 79
    X26_raw_df = e26[c26["GSM"].values].T  # (79, 22283)
    Z26_all = pd.DataFrame(zscore_cohort(X26_raw_df.values), index=X26_raw_df.index, columns=X26_raw_df.columns)
    er26_mask = (c26["ER clincial"] == 1).values
    Z26_er_only = pd.DataFrame(
        zscore_cohort(X26_raw_df.values[er26_mask]),
        index=X26_raw_df.index[er26_mask],
        columns=X26_raw_df.columns,
    )

    # 5. Assert exact alignment with external_validation_predictions.csv & external_validation_results.csv
    ev_preds = pd.read_csv(BASE_DIR / "external_validation_predictions.csv")
    ev_res = pd.read_csv(BASE_DIR / "external_validation_results.csv")

    for cohort_id, Z_full, c_lbl in [
        ("GSE12276", Z12_all, "GSE12276 (EMC192) Secondary [bone vs all non-bone]"),
        ("GSE2603", Z26_all, "GSE2603 (MSK79 deduplicated) Secondary [bone vs all non-bone]"),
    ]:
        sub_p = ev_preds[(ev_preds["cohort"] == cohort_id) & (ev_preds["eval_label"] == c_lbl)]
        gsms = sub_p["GSM"].values
        calc_cd44 = -Z_full.loc[gsms, CANONICAL_CD44_PROBES].mean(axis=1).values
        max_diff = float(np.max(np.abs(calc_cd44 - sub_p["score_CD44_negz"].values)))
        assert max_diff < 1e-12, f"CD44_mean mismatch on {cohort_id}: {max_diff}"

        calc_sp = -Z_full.loc[gsms, SINGLE_PROBE_ID].values
        rho = float(stats.spearmanr(calc_sp, sub_p["prob_SingleProbe"].values).statistic)
        assert abs(rho - 1.0) < 1e-12, f"SingleProbe rank mismatch on {cohort_id}: {rho}"

    # 6. Define the 8 evaluation slices (6 primary/secondary/ER+ whole-cohort + 2 ER+ within-ER+ z-score sensitivities)
    h12_prim_mask = ~((h12["Any relapse"] == 1) & (h12["Bone relapse"] == 0))
    h12_er_df = h12[er12_mask].reset_index(drop=True)
    h12_er_prim_mask = ~((h12_er_df["Any relapse"] == 1) & (h12_er_df["Bone relapse"] == 0))

    c26_prim_mask = ~((c26["geo_met"] == 1) & (c26["geo_bm"] == 0))
    c26_er_df = c26[er26_mask].reset_index(drop=True)
    c26_er_prim_mask = ~((c26_er_df["geo_met"] == 1) & (c26_er_df["geo_bm"] == 0))

    eval_slices = [
        {
            "cohort": "GSE12276",
            "eval_label": "GSE12276 (EMC192) Primary [local-only controls]",
            "gsms": h12.loc[h12_prim_mask, "GSM"].values,
            "y": h12.loc[h12_prim_mask, "Bone relapse"].values.astype(int),
            "Z_mat": Z12_all,
            "idx_native": idx570_native,
            "idx_shared": idx570_shared,
            "ref_er_label": None,
        },
        {
            "cohort": "GSE12276",
            "eval_label": "GSE12276 (EMC192) Secondary [bone vs all non-bone]",
            "gsms": h12["GSM"].values,
            "y": h12["Bone relapse"].values.astype(int),
            "Z_mat": Z12_all,
            "idx_native": idx570_native,
            "idx_shared": idx570_shared,
            "ref_er_label": None,
        },
        {
            "cohort": "GSE12276",
            "eval_label": "GSE12276 (EMC192) ER+ Primary [whole-cohort z-score]",
            "gsms": h12_er_df.loc[h12_er_prim_mask, "GSM"].values,
            "y": h12_er_df.loc[h12_er_prim_mask, "Bone relapse"].values.astype(int),
            "Z_mat": Z12_all,
            "idx_native": idx570_native,
            "idx_shared": idx570_shared,
            "ref_er_label": "GSE12276 (EMC192) ER+ Primary [Full-cohort frozen]",
        },
        {
            "cohort": "GSE12276",
            "eval_label": "GSE12276 (EMC192) ER+ Primary [within-ER+ z-score sensitivity]",
            "gsms": h12_er_df.loc[h12_er_prim_mask, "GSM"].values,
            "y": h12_er_df.loc[h12_er_prim_mask, "Bone relapse"].values.astype(int),
            "Z_mat": Z12_er_only,
            "idx_native": idx570_native,
            "idx_shared": idx570_shared,
            "ref_er_label": "GSE12276 (EMC192) ER+ Primary [ER+-trained frozen]",
        },
        {
            "cohort": "GSE2603",
            "eval_label": "GSE2603 (MSK79 deduplicated) Primary [GEO relapse-free]",
            "gsms": c26.loc[c26_prim_mask, "GSM"].values,
            "y": c26.loc[c26_prim_mask, "geo_bm"].values.astype(int),
            "Z_mat": Z26_all,
            "idx_native": idx96_native,
            "idx_shared": idx96_shared,
            "ref_er_label": None,
        },
        {
            "cohort": "GSE2603",
            "eval_label": "GSE2603 (MSK79 deduplicated) Secondary [bone vs all non-bone]",
            "gsms": c26["GSM"].values,
            "y": c26["geo_bm"].values.astype(int),
            "Z_mat": Z26_all,
            "idx_native": idx96_native,
            "idx_shared": idx96_shared,
            "ref_er_label": None,
        },
        {
            "cohort": "GSE2603",
            "eval_label": "GSE2603 (MSK79 deduplicated) ER+ Primary [whole-cohort z-score]",
            "gsms": c26_er_df.loc[c26_er_prim_mask, "GSM"].values,
            "y": c26_er_df.loc[c26_er_prim_mask, "geo_bm"].values.astype(int),
            "Z_mat": Z26_all,
            "idx_native": idx96_native,
            "idx_shared": idx96_shared,
            "ref_er_label": "GSE2603 (MSK79 deduplicated) ER+ Primary GEO [Full-cohort frozen]",
        },
        {
            "cohort": "GSE2603",
            "eval_label": "GSE2603 (MSK79 deduplicated) ER+ Primary [within-ER+ z-score sensitivity]",
            "gsms": c26_er_df.loc[c26_er_prim_mask, "GSM"].values,
            "y": c26_er_df.loc[c26_er_prim_mask, "geo_bm"].values.astype(int),
            "Z_mat": Z26_er_only,
            "idx_native": idx96_native,
            "idx_shared": idx96_shared,
            "ref_er_label": "GSE2603 (MSK79 deduplicated) ER+ Primary GEO [ER+-trained frozen]",
        },
    ]

    # Verify comparator AUCs on ER+ slices match external_validation_results.csv exactly
    for sl in eval_slices:
        Z_sub = sl["Z_mat"].loc[sl["gsms"]]
        cd44_sc = -Z_sub[CANONICAL_CD44_PROBES].mean(axis=1).values
        sp_sc = -Z_sub[SINGLE_PROBE_ID].values
        sl["cd44_score"] = cd44_sc
        sl["single_probe_score"] = sp_sc
        if sl["ref_er_label"] is not None:
            ref_cd44 = float(
                ev_res.loc[
                    (ev_res["eval_label"] == sl["ref_er_label"]) & (ev_res["model_key"] == "CD44_mean"),
                    "auc",
                ].iloc[0]
            )
            ref_sp = float(
                ev_res.loc[
                    (ev_res["eval_label"] == sl["ref_er_label"]) & (ev_res["model_key"] == "InFoldSingle"),
                    "auc",
                ].iloc[0]
            )
            assert abs(roc_auc_score(sl["y"], cd44_sc) - ref_cd44) < 1e-12
            assert abs(roc_auc_score(sl["y"], sp_sc) - ref_sp) < 1e-12

    # 7. Evaluate every READY_* signature
    role_map = {
        "READY_EVALUATE": "Primary published signature",
        "READY_COMPANION_SENSITIVITY": "Secondary companion sensitivity (Smid 2008; NOT Smid 2006)",
    }

    res_rows = []
    pred_rows = []

    for sig in prereg["signatures"]:
        status = sig["status"]
        if not status.startswith("READY_"):
            print(f"Skipping {sig['id']} (status={status})")
            continue

        sig_id = sig["id"]
        sig_role = role_map.get(status, status)
        genes = sig["genes"]
        n_genes_total = len(genes)

        for sl in eval_slices:
            Z_sub = sl["Z_mat"].loc[sl["gsms"]]
            y_true = sl["y"]
            n_bone = int(y_true.sum())
            n_control = int((y_true == 0).sum())

            # Determine whether native platform mapping differs from 22,277 shared probes
            native_probes_per_gene = [
                tuple(match_gene_to_probes(g["symbol"], g.get("aliases", []), sl["idx_native"])[1])
                for g in genes
            ]
            shared_probes_per_gene = [
                tuple(match_gene_to_probes(g["symbol"], g.get("aliases", []), sl["idx_shared"])[1])
                for g in genes
            ]
            scopes = [("native_platform", sl["idx_native"])]
            if native_probes_per_gene != shared_probes_per_gene:
                scopes.append(("shared_22277", sl["idx_shared"]))

            for scope_name, sym_idx in scopes:
                s_gene, s_probe, n_mapped = score_signature(Z_sub, genes, sym_idx)
                auc, se, ci_lo, ci_hi, _, _ = delong_components(y_true, s_gene)
                b_lo, b_hi = bootstrap_auc_ci(y_true, s_gene, n_boot=2000, seed=42)
                probe_auc = float(roc_auc_score(y_true, s_probe))

                _, sp_auc, p_vs_sp = paired_delong_pvalue(y_true, s_gene, sl["single_probe_score"])
                _, cd44_auc, p_vs_cd44 = paired_delong_pvalue(y_true, s_gene, sl["cd44_score"])

                res_rows.append({
                    "signature_id": sig_id,
                    "signature_role": sig_role,
                    "probe_scope": scope_name,
                    "cohort": sl["cohort"],
                    "eval_label": sl["eval_label"],
                    "n_bone": n_bone,
                    "n_control": n_control,
                    "n_genes_total": n_genes_total,
                    "n_genes_mapped": n_mapped,
                    "auc": auc,
                    "delong_se": se,
                    "delong_ci_lo": ci_lo,
                    "delong_ci_hi": ci_hi,
                    "boot_ci_lo": b_lo,
                    "boot_ci_hi": b_hi,
                    "auc_ci_str": f"{auc:.3f} ({ci_lo:.3f}–{ci_hi:.3f})",
                    "single_probe_auc": sp_auc,
                    "delta_vs_single_probe": auc - sp_auc,
                    "delong_p_vs_single_probe": p_vs_sp,
                    "cd44_mean_auc": cd44_auc,
                    "delta_vs_cd44_mean": auc - cd44_auc,
                    "delong_p_vs_cd44_mean": p_vs_cd44,
                    "probe_avg_sensitivity_auc": probe_auc,
                })

                for i, gsm in enumerate(sl["gsms"]):
                    pred_rows.append({
                        "signature_id": sig_id,
                        "probe_scope": scope_name,
                        "cohort": sl["cohort"],
                        "eval_label": sl["eval_label"],
                        "GSM": str(gsm),
                        "y_true": int(y_true[i]),
                        "score_gene_mean": float(s_gene[i]),
                        "score_probe_mean": float(s_probe[i]),
                    })

    df_res = pd.DataFrame(res_rows)
    df_pred = pd.DataFrame(pred_rows)
    df_res.to_csv(BASE_DIR / "item1_signature_external_results.csv", index=False)
    df_pred.to_csv(BASE_DIR / "item1_signature_predictions.csv", index=False)

    pd.set_option("display.width", 240)
    pd.set_option("display.max_columns", 25)
    print("\n=== ITEM 1 PUBLISHED SIGNATURES EXTERNAL EVALUATION ===")
    cols = [
        "signature_id", "probe_scope", "eval_label", "n_bone", "n_control",
        "n_genes_mapped", "auc_ci_str", "single_probe_auc", "delong_p_vs_single_probe",
        "cd44_mean_auc", "delong_p_vs_cd44_mean", "probe_avg_sensitivity_auc",
    ]
    print(df_res[cols].to_string(index=False))
    print(
        f"\nSaved item1_signature_external_results.csv ({len(df_res)} rows) "
        f"& item1_signature_predictions.csv ({len(df_pred)} rows)"
    )


if __name__ == "__main__":
    main()
