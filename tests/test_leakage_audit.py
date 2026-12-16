"""Unit and integration tests for microarray-leakage-audit."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from leakage_audit import (
    AuditConfig,
    delong_roc_auc_ci,
    jaccard_similarity,
    load_expression_and_clinical,
    nadeau_bengio_ttest,
    phipson_smyth_p,
    run_full_audit,
)
from leakage_audit.cli import main as cli_main


def test_nadeau_bengio_ttest_formula():
    diffs = np.array([0.05, 0.03, 0.04, 0.02, 0.06, 0.01, 0.04, 0.05, 0.03, 0.02, 0.04, 0.03, 0.05, 0.04, 0.02])
    res = nadeau_bengio_ttest(diffs, n_train=198, n_test=50)
    expected_cf = (1.0 / 15.0) + (50.0 / 198.0)
    expected_se = np.sqrt(expected_cf * np.var(diffs, ddof=1))
    assert res["df"] == 14
    assert res["correction_factor"] == pytest.approx(expected_cf, rel=1e-6)
    assert res["se_corrected"] == pytest.approx(expected_se, rel=1e-6)
    assert res["t_stat"] == pytest.approx(np.mean(diffs) / expected_se, rel=1e-6)
    assert 0.0 < res["p_val"] < 0.05
    assert res["significant_05"] == "Yes"


def test_nadeau_bengio_zero_variance():
    res = nadeau_bengio_ttest([0.0, 0.0, 0.0], n_train=80, n_test=20)
    assert res["t_stat"] == 0.0
    assert res["p_val"] == 1.0
    assert res["significant_05"] == "No"


def test_delong_roc_auc_ci_and_ties():
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    scores = np.array([0.1, 0.2, 0.2, 0.4, 0.6, 0.7, 0.7, 0.9])
    auc, se, lo, hi = delong_roc_auc_ci(y, scores)
    assert auc == pytest.approx(1.0)
    assert se == pytest.approx(0.0)
    assert lo == pytest.approx(1.0)
    assert hi == pytest.approx(1.0)

    # Non-perfect with ties
    scores2 = np.array([0.1, 0.5, 0.3, 0.7, 0.4, 0.5, 0.8, 0.9])
    auc2, se2, lo2, hi2 = delong_roc_auc_ci(y, scores2)
    assert 0.5 < auc2 < 1.0
    assert se2 > 0.0
    assert 0.0 <= lo2 < auc2 < hi2 <= 1.0


def test_phipson_smyth_and_jaccard():
    assert phipson_smyth_p([0.45, 0.50, 0.55, 0.70], 0.65) == pytest.approx(2.0 / 5.0)
    assert phipson_smyth_p([0.45, 0.50, 0.55], 0.80) == pytest.approx(1.0 / 4.0)
    assert jaccard_similarity(["A", "B", "C"], ["B", "C", "D"]) == pytest.approx(2.0 / 4.0)
    assert jaccard_similarity([], []) == pytest.approx(1.0)


def _write_synthetic_dataset(
    tmp_path: Path,
    n_samples: int = 80,
    n_features: int = 500,
    signal_strength: float = 2.0,
    samples_as_rows: bool = False,
    raw_scale: bool = False,
    gzipped: bool = False,
    seed: int = 7,
) -> tuple[Path, Path]:
    rng = np.random.RandomState(seed)
    y = np.array([0] * (n_samples // 2) + [1] * (n_samples - n_samples // 2))
    rng.shuffle(y)
    relapse = np.where(y == 1, 1, 0)
    # Add 4 non-bone relapses to test exclude_query
    zero_idx = np.where(y == 0)[0][:4]
    relapse[zero_idx] = 1

    samples = [f"S{i:03d}" for i in range(n_samples)]
    features = [f"GENE_{j:04d}" for j in range(n_features)]
    X = rng.randn(n_samples, n_features)
    if signal_strength > 0:
        for k in range(3):
            X[:, k] += signal_strength * (y - 0.5) * 2.0
    if raw_scale:
        X = np.exp(X + 4.0)  # max > 50 to trigger log2 auto

    clin_df = pd.DataFrame({
        "sample_id": samples,
        "outcome": y,
        "relapse": relapse,
    })
    clin_path = tmp_path / "clinical.csv"
    clin_df.to_csv(clin_path, index=False)

    if samples_as_rows:
        expr_df = pd.DataFrame(X, index=samples, columns=features)
        ext = ".csv.gz" if gzipped else ".csv"
        expr_path = tmp_path / f"expr{ext}"
        expr_df.to_csv(expr_path, sep=",")
    else:
        expr_df = pd.DataFrame(X.T, index=features, columns=samples)
        ext = ".tsv.gz" if gzipped else ".tsv"
        expr_path = tmp_path / f"expr{ext}"
        expr_df.to_csv(expr_path, sep="\t")

    return expr_path, clin_path


def test_loader_orientation_exclude_and_log2(tmp_path: Path):
    expr_path, clin_path = _write_synthetic_dataset(
        tmp_path,
        n_samples=40,
        n_features=60,
        samples_as_rows=True,
        raw_scale=True,
        gzipped=True,
    )
    cfg = AuditConfig(
        expr_path=expr_path,
        clinical_path=clin_path,
        sample_col="sample_id",
        label_col="outcome",
        exclude_query="relapse == 1 and outcome == 0",
        log2="auto",
    )
    X, y, samples, feats, meta = load_expression_and_clinical(cfg)
    assert X.shape == (36, 60)
    assert len(y) == 36
    assert len(samples) == 36
    assert len(feats) == 60
    assert meta["orientation_detected"] == "samples_x_features"
    assert meta["log2_applied"] is True

    cfg_never = AuditConfig(
        expr_path=expr_path,
        clinical_path=clin_path,
        sample_col="sample_id",
        label_col="outcome",
        log2="never",
    )
    X_raw, _, _, _, meta_raw = load_expression_and_clinical(cfg_never)
    assert X_raw.shape == (40, 60)
    assert meta_raw["log2_applied"] is False


def test_full_audit_synthetic_signal_and_noise_leakage(tmp_path: Path):
    expr_path, clin_path = _write_synthetic_dataset(
        tmp_path,
        n_samples=80,
        n_features=4000,
        signal_strength=1.8,
        samples_as_rows=False,
        raw_scale=False,
        gzipped=True,
        seed=11,
    )
    out_dir = tmp_path / "audit_out"
    cfg = AuditConfig(
        expr_path=expr_path,
        clinical_path=clin_path,
        sample_col="sample_id",
        label_col="outcome",
        exclude_query="relapse == 1 and outcome == 0",
        log2="auto",
        seeds=(42, 123),
        outer_folds=4,
        inner_folds=3,
        k_grid=(20, 50),
        top_k_stability=10,
        noise_draws=2,
        noise_k=40,
        out_dir=out_dir,
        n_jobs=1,
    )
    report = run_full_audit(cfg)

    expected_files = [
        "audit_nested_cv_summary.csv",
        "audit_baseline_comparison.csv",
        "audit_feature_stability.csv",
        "audit_noise_leakage.csv",
        "audit_report.json",
        "audit_summary.md",
    ]
    for fname in expected_files:
        assert (out_dir / fname).exists(), f"Missing output file: {fname}"

    df_nested = pd.read_csv(out_dir / "audit_nested_cv_summary.csv").set_index("model")
    assert df_nested.loc["InFoldSingle", "auc_mean"] > 0.85
    assert df_nested.loc["RF", "auc_mean"] > 0.85

    # Single-gene baseline should repeatedly select one of the planted signal genes
    top_sel = report["baseline_comparison"]["infold_single_selected_features"][0]["feature"]
    assert top_sel in {"GENE_0000", "GENE_0001", "GENE_0002"}

    # Check Nadeau-Bengio comparisons
    df_nb = pd.read_csv(out_dir / "audit_baseline_comparison.csv")
    assert len(df_nb) == 5
    assert set(df_nb["df"]) == {7}

    # Check Jaccard stability
    df_stab = pd.read_csv(out_dir / "audit_feature_stability.csv")
    pair_row = df_stab[df_stab["pair"] != "MEAN"].iloc[0]
    assert 0.0 <= pair_row["jaccard"] <= 1.0

    # Check pure-noise leakage inflation detection
    df_noise = pd.read_csv(out_dir / "audit_noise_leakage.csv")
    strict_lr = df_noise[
        (df_noise["protocol"] == "Strict in-fold screening") & (df_noise["model"] == "LogReg")
    ]["auc_mean"].iloc[0]
    leaky_lr = df_noise[
        (df_noise["protocol"] == "Global pre-selection (leaky)") & (df_noise["model"] == "LogReg")
    ]["auc_mean"].iloc[0]
    assert 0.35 <= strict_lr <= 0.65
    assert leaky_lr > 0.78
    assert (leaky_lr - strict_lr) > 0.20


def test_cli_execution(tmp_path: Path):
    expr_path, clin_path = _write_synthetic_dataset(
        tmp_path,
        n_samples=60,
        n_features=200,
        signal_strength=1.5,
        gzipped=False,
    )
    out_dir = tmp_path / "cli_out"
    rc = cli_main([
        "--expr", str(expr_path),
        "--clinical", str(clin_path),
        "--sample-col", "sample_id",
        "--label-col", "outcome",
        "--fast",
        "--noise-k", "25",
        "--top-k-stability", "10",
        "--n-jobs", "1",
        "--out-dir", str(out_dir),
    ])
    assert rc == 0
    assert (out_dir / "audit_report.json").exists()
    data = json.loads((out_dir / "audit_report.json").read_text(encoding="utf-8"))
    assert data["dataset"]["n_samples"] == 60
    assert data["dataset"]["n_features"] == 200


def test_installed_console_entrypoint(tmp_path: Path):
    """Verify the installed `leakage-audit` console script works via subprocess."""
    expr_path, clin_path = _write_synthetic_dataset(
        tmp_path,
        n_samples=48,
        n_features=120,
        signal_strength=1.5,
        gzipped=False,
    )
    out_dir = tmp_path / "entry_out"
    exe_name = "leakage-audit.exe" if sys.platform == "win32" else "leakage-audit"
    candidates = []
    if found := shutil.which("leakage-audit"):
        candidates.append(Path(found))
    candidates.append(Path(sys.executable).parent / exe_name)
    candidates.append(Path(sysconfig.get_path("scripts")) / exe_name)
    user_scheme = "nt_user" if os.name == "nt" else "posix_user"
    candidates.append(Path(sysconfig.get_path("scripts", user_scheme)) / exe_name)
    exe = next((p for p in candidates if p.exists()), None)
    cmd = [str(exe)] if exe is not None else [sys.executable, "-m", "leakage_audit.cli"]
    cmd.extend([
        "--expr", str(expr_path),
        "--clinical", str(clin_path),
        "--sample-col", "sample_id",
        "--label-col", "outcome",
        "--fast",
        "--noise-k", "20",
        "--n-jobs", "1",
        "--out-dir", str(out_dir),
    ])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    assert (out_dir / "audit_summary.md").exists()
