"""Core audit pipeline for microarray information leakage and parsimonious baselines."""

from __future__ import annotations

import json
import warnings
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from .stats import delong_roc_auc_ci, jaccard_similarity, nadeau_bengio_ttest


@dataclass
class AuditConfig:
    """Configuration for running a full leakage and stability audit."""

    expr_path: str | Path
    clinical_path: str | Path
    sample_col: str = "GSM"
    label_col: str = "bone"
    exclude_query: str | None = None
    log2: str = "auto"  # "auto", "always", "never"
    seeds: tuple[int, ...] = (42, 123, 456)
    outer_folds: int = 5
    inner_folds: int = 5
    k_grid: tuple[int, ...] = (50, 200)
    top_k_stability: int = 20
    noise_draws: int = 3
    noise_k: int = 50
    fast: bool = False
    out_dir: str | Path = "audit_outputs"
    n_jobs: int = -1
    positive_label: int | str = 1

    def resolve(self) -> "AuditConfig":
        """Validate configuration and apply --fast lightweight overrides if requested."""
        if self.log2 not in {"auto", "always", "never"}:
            raise ValueError(f"log2 must be 'auto', 'always', or 'never', got {self.log2!r}")
        if self.outer_folds < 2 or self.inner_folds < 2:
            raise ValueError("outer_folds and inner_folds must be >= 2.")
        if self.top_k_stability < 1:
            raise ValueError("top_k_stability must be >= 1.")
        if self.noise_draws < 1 or self.noise_k < 1:
            raise ValueError("noise_draws and noise_k must be >= 1.")

        seeds = tuple(int(s) for s in self.seeds)
        outer_folds = int(self.outer_folds)
        inner_folds = int(self.inner_folds)
        k_grid = tuple(sorted({int(k) for k in self.k_grid if int(k) >= 1}))
        if not k_grid:
            raise ValueError("k_grid must contain at least one positive integer.")
        noise_draws = int(self.noise_draws)

        if self.fast:
            if len(seeds) > 2:
                seeds = seeds[:2]
            outer_folds = min(outer_folds, 3)
            inner_folds = min(inner_folds, 3)
            k_grid = (min(k_grid),)
            noise_draws = 1

        return AuditConfig(
            expr_path=Path(self.expr_path),
            clinical_path=Path(self.clinical_path),
            sample_col=self.sample_col,
            label_col=self.label_col,
            exclude_query=self.exclude_query,
            log2=self.log2,
            seeds=seeds,
            outer_folds=outer_folds,
            inner_folds=inner_folds,
            k_grid=k_grid,
            top_k_stability=int(self.top_k_stability),
            noise_draws=noise_draws,
            noise_k=int(self.noise_k),
            fast=bool(self.fast),
            out_dir=Path(self.out_dir),
            n_jobs=int(self.n_jobs),
            positive_label=self.positive_label,
        )


def _read_tabular(path: Path, index_col: int | None = None) -> pd.DataFrame:
    name_lower = path.name.lower()
    sep = "," if name_lower.endswith((".csv", ".csv.gz")) else "\t"
    return pd.read_csv(path, sep=sep, index_col=index_col)


def load_expression_and_clinical(
    config: AuditConfig,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """
    Load expression and clinical files, auto-orient samples vs features,
    apply optional exclusion query, and apply log2 transform according to config.log2.
    """
    clin = _read_tabular(Path(config.clinical_path), index_col=None)
    if config.sample_col not in clin.columns:
        raise ValueError(
            f"Sample column {config.sample_col!r} not found in clinical columns: {list(clin.columns)}"
        )
    if config.label_col not in clin.columns:
        raise ValueError(
            f"Label column {config.label_col!r} not found in clinical columns: {list(clin.columns)}"
        )

    if config.exclude_query:
        keep_mask = ~clin.eval(config.exclude_query)
        clin = clin.loc[keep_mask].copy()

    clin = clin.dropna(subset=[config.sample_col, config.label_col]).reset_index(drop=True)
    clin[config.sample_col] = clin[config.sample_col].astype(str)

    expr_df = _read_tabular(Path(config.expr_path), index_col=0)
    expr_df.index = expr_df.index.astype(str)
    expr_df.columns = expr_df.columns.astype(str)

    sample_ids = clin[config.sample_col].tolist()
    col_set = set(expr_df.columns)
    idx_set = set(expr_df.index)
    col_hits = sum(s in col_set for s in sample_ids)
    idx_hits = sum(s in idx_set for s in sample_ids)

    if col_hits == 0 and idx_hits == 0:
        raise ValueError(
            "No overlap between clinical sample IDs and expression matrix rows or columns."
        )

    if col_hits >= idx_hits:
        orientation = "features_x_samples"
        valid_mask = clin[config.sample_col].isin(col_set)
        clin = clin.loc[valid_mask].reset_index(drop=True)
        matched_ids = clin[config.sample_col].tolist()
        X_df = expr_df[matched_ids].T
    else:
        orientation = "samples_x_features"
        valid_mask = clin[config.sample_col].isin(idx_set)
        clin = clin.loc[valid_mask].reset_index(drop=True)
        matched_ids = clin[config.sample_col].tolist()
        X_df = expr_df.loc[matched_ids]

    # Drop completely empty feature columns if any exist
    X_df = X_df.dropna(axis=1, how="all")
    feature_names = X_df.columns.to_numpy(dtype=str)
    sample_names = clin[config.sample_col].to_numpy(dtype=str)
    X = X_df.to_numpy(dtype=float)

    raw_labels = clin[config.label_col]
    if pd.api.types.is_numeric_dtype(raw_labels) and set(raw_labels.unique()).issubset({0, 1}):
        y = raw_labels.to_numpy(dtype=int)
    else:
        y = (raw_labels == config.positive_label).astype(int).to_numpy()

    if len(np.unique(y)) != 2:
        raise ValueError(f"Expected binary labels (0/1), found classes: {np.unique(y)}")

    max_val = float(np.nanmax(X))
    if config.log2 == "always":
        do_log2 = True
    elif config.log2 == "never":
        do_log2 = False
    else:  # auto
        do_log2 = max_val > 50.0

    if do_log2:
        X = np.log2(np.clip(X, a_min=1e-3, a_max=None) + 1.0)

    meta = {
        "n_samples": int(X.shape[0]),
        "n_features": int(X.shape[1]),
        "n_positive": int(np.sum(y == 1)),
        "n_negative": int(np.sum(y == 0)),
        "prevalence": float(np.mean(y)),
        "orientation_detected": orientation,
        "raw_max_expression": max_val,
        "log2_applied": bool(do_log2),
        "has_missing_values": bool(np.isnan(X).any()),
    }
    return X, y, sample_names, feature_names, meta


def _make_model_spec(
    model_name: str,
    k_grid: tuple[int, ...],
    has_missing: bool,
) -> tuple[Pipeline, dict[str, list[Any]]]:
    if model_name == "LogReg":
        clf = LogisticRegression(
            penalty="elasticnet",
            solver="saga",
            l1_ratio=0.5,
            class_weight="balanced",
            max_iter=3000,
            random_state=0,
        )
        grid = {"clf__C": [0.01, 0.1, 1], "sel__k": list(k_grid)}
    elif model_name == "RF":
        clf = RandomForestClassifier(
            n_estimators=100,
            class_weight="balanced_subsample",
            min_samples_leaf=3,
            random_state=0,
            n_jobs=1,
        )
        grid = {"clf__max_depth": [5, None], "sel__k": list(k_grid)}
    elif model_name == "SVM":
        clf = SVC(
            kernel="rbf",
            class_weight="balanced",
            probability=True,
            random_state=0,
        )
        grid = {"clf__C": [0.1, 1, 10], "sel__k": list(k_grid)}
    else:
        raise ValueError(f"Unknown model: {model_name}")

    steps: list[tuple[str, Any]] = []
    if has_missing:
        steps.append(("imp", SimpleImputer(strategy="median")))
    steps.extend([
        ("sel", SelectKBest(f_classif)),
        ("sc", StandardScaler()),
        ("clf", clf),
    ])
    return Pipeline(steps), grid


def _calc_fold_metrics(y_true: np.ndarray, prob: np.ndarray) -> dict[str, float]:
    pred = (prob >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    sens = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    spec = float(tn / (tn + fp)) if (tn + fp) > 0 else 0.0
    bacc = float(balanced_accuracy_score(y_true, pred))
    f1 = float(f1_score(y_true, pred, zero_division=0))
    auc = float(roc_auc_score(y_true, prob))
    return {"auc": auc, "bacc": bacc, "sens": sens, "spec": spec, "f1": f1}


def _effective_k_grid(k_grid: Sequence[int], n_features: int) -> tuple[int, ...]:
    valid = sorted({min(int(k), n_features) for k in k_grid if n_features >= 1})
    return tuple(valid)


def run_full_audit(config: AuditConfig) -> dict[str, Any]:
    """
    Execute the complete leakage, baseline, stability, and Gaussian-noise audit.

    Writes the 6 standardized output artifacts into config.out_dir and returns
    the structured report dictionary.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return _run_full_audit_impl(config)


def _run_full_audit_impl(config: AuditConfig) -> dict[str, Any]:
    cfg = config.resolve()
    out_dir = Path(cfg.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    X, y, sample_names, feature_names, ds_meta = load_expression_and_clinical(cfg)
    n_samples, n_features = X.shape
    eff_k_grid = _effective_k_grid(cfg.k_grid, n_features)
    eff_noise_k = min(cfg.noise_k, n_features)
    has_missing = ds_meta["has_missing_values"]

    models = ["LogReg", "RF", "SVM"]
    oof_y: dict[str, list[int]] = {m: [] for m in models}
    oof_p: dict[str, list[float]] = {m: [] for m in models}
    fold_records: list[dict[str, Any]] = []

    # Track RF permutation importance per seed for cross-seed Jaccard stability
    rf_seed_imp: dict[int, dict[int, list[float]]] = {s: {} for s in cfg.seeds}
    train_sizes: list[int] = []
    test_sizes: list[int] = []

    for seed in cfg.seeds:
        outer_cv = StratifiedKFold(n_splits=cfg.outer_folds, shuffle=True, random_state=seed)
        for fold, (tr, te) in enumerate(outer_cv.split(X, y)):
            train_sizes.append(len(tr))
            test_sizes.append(len(te))
            inner_cv = StratifiedKFold(n_splits=cfg.inner_folds, shuffle=True, random_state=seed)

            fold_row: dict[str, Any] = {"seed": seed, "fold": fold}

            for m in models:
                pipe, grid = _make_model_spec(m, eff_k_grid, has_missing)
                gs = GridSearchCV(
                    pipe,
                    grid,
                    cv=inner_cv,
                    scoring="roc_auc",
                    n_jobs=cfg.n_jobs,
                )
                gs.fit(X[tr], y[tr])
                prob = gs.predict_proba(X[te])[:, 1]
                metrics = _calc_fold_metrics(y[te], prob)
                oof_y[m].extend(y[te].tolist())
                oof_p[m].extend(prob.tolist())
                for mk, mv in metrics.items():
                    fold_row[f"{mk}_{m}"] = mv

                if m == "RF":
                    best_est = gs.best_estimator_
                    sel_step = best_est.named_steps["sel"]
                    sc_step = best_est.named_steps["sc"]
                    clf_step = best_est.named_steps["clf"]
                    idx = sel_step.get_support(indices=True)

                    X_te_base = X[te]
                    if "imp" in best_est.named_steps:
                        X_te_base = best_est.named_steps["imp"].transform(X_te_base)
                    X_te_sel = sel_step.transform(X_te_base)

                    base_auc = metrics["auc"]
                    rng = np.random.RandomState(fold)
                    for pos, feat_idx in enumerate(idx):
                        drops = []
                        orig_col = X_te_sel[:, pos].copy()
                        for _ in range(5):
                            X_te_sel[:, pos] = rng.permutation(orig_col)
                            X_te_sc = sc_step.transform(X_te_sel)
                            p_perm = clf_step.predict_proba(X_te_sc)[:, 1]
                            drops.append(base_auc - float(roc_auc_score(y[te], p_perm)))
                        X_te_sel[:, pos] = orig_col
                        rf_seed_imp[seed].setdefault(int(feat_idx), []).append(float(np.mean(drops)))

            # Component (b): Unbiased In-Fold Single-Gene Baseline
            single_steps: list[tuple[str, Any]] = []
            if has_missing:
                single_steps.append(("imp", SimpleImputer(strategy="median")))
            single_steps.extend([
                ("sel", SelectKBest(f_classif, k=1)),
                ("sc", StandardScaler()),
                ("clf", LogisticRegression(class_weight="balanced", C=1.0, random_state=0)),
            ])
            pipe_single = Pipeline(single_steps)
            pipe_single.fit(X[tr], y[tr])
            p_single = pipe_single.predict_proba(X[te])[:, 1]
            single_metrics = _calc_fold_metrics(y[te], p_single)
            sel_single_idx = int(pipe_single.named_steps["sel"].get_support(indices=True)[0])

            fold_row["selected_feature"] = str(feature_names[sel_single_idx])
            for mk, mv in single_metrics.items():
                fold_row[f"{mk}_InFoldSingle"] = mv

            fold_records.append(fold_row)

    df_folds = pd.DataFrame(fold_records)
    n_splits_total = len(df_folds)

    # 1. Nested CV Summary
    nested_summary_rows = []
    for m in models + ["InFoldSingle"]:
        aucs = df_folds[f"auc_{m}"].to_numpy(dtype=float)
        baccs = df_folds[f"bacc_{m}"].to_numpy(dtype=float)
        senss = df_folds[f"sens_{m}"].to_numpy(dtype=float)
        specs = df_folds[f"spec_{m}"].to_numpy(dtype=float)
        f1s = df_folds[f"f1_{m}"].to_numpy(dtype=float)

        auc_mean, auc_sd = float(np.mean(aucs)), float(np.std(aucs, ddof=1))
        bacc_mean, bacc_sd = float(np.mean(baccs)), float(np.std(baccs, ddof=1))

        if m in oof_y:
            p_auc, _, p_lo, p_hi = delong_roc_auc_ci(oof_y[m], oof_p[m])
            pooled_ci_str = f"{p_auc:.3f} ({p_lo:.3f}–{p_hi:.3f})"
        else:
            p_auc, p_lo, p_hi = np.nan, np.nan, np.nan
            pooled_ci_str = "N/A"

        nested_summary_rows.append({
            "model": m,
            "n_splits": n_splits_total,
            "auc_mean": round(auc_mean, 6),
            "auc_sd": round(auc_sd, 6),
            "auc_str": f"{auc_mean:.3f} ± {auc_sd:.3f}",
            "pooled_oof_auc": round(p_auc, 6) if not np.isnan(p_auc) else np.nan,
            "pooled_oof_delong_ci_lo": round(p_lo, 6) if not np.isnan(p_lo) else np.nan,
            "pooled_oof_delong_ci_hi": round(p_hi, 6) if not np.isnan(p_hi) else np.nan,
            "pooled_oof_auc_ci_str": pooled_ci_str,
            "bacc_mean": round(bacc_mean, 6),
            "bacc_sd": round(bacc_sd, 6),
            "bacc_str": f"{bacc_mean:.3f} ± {bacc_sd:.3f}",
            "sens_mean": round(float(np.mean(senss)), 6),
            "sens_sd": round(float(np.std(senss, ddof=1)), 6),
            "spec_mean": round(float(np.mean(specs)), 6),
            "spec_sd": round(float(np.std(specs, ddof=1)), 6),
            "f1_mean": round(float(np.mean(f1s)), 6),
            "f1_sd": round(float(np.std(f1s, ddof=1)), 6),
        })

    df_nested = pd.DataFrame(nested_summary_rows)
    df_nested.to_csv(out_dir / "audit_nested_cv_summary.csv", index=False)

    # 2. Baseline Comparison & Nadeau-Bengio Corrected Resampled t-tests
    mean_n_train = float(np.mean(train_sizes))
    mean_n_test = float(np.mean(test_sizes))
    nb_comps = [
        ("Random Forest vs. In-Fold Best Single Feature", "RF", "InFoldSingle"),
        ("Elastic-Net LogReg vs. In-Fold Best Single Feature", "LogReg", "InFoldSingle"),
        ("RBF-SVM vs. In-Fold Best Single Feature", "SVM", "InFoldSingle"),
        ("Random Forest vs. Elastic-Net LogReg", "RF", "LogReg"),
        ("Random Forest vs. RBF-SVM", "RF", "SVM"),
    ]
    nb_rows = []
    for comp_name, a_tag, b_tag in nb_comps:
        a_vals = df_folds[f"auc_{a_tag}"].to_numpy(dtype=float)
        b_vals = df_folds[f"auc_{b_tag}"].to_numpy(dtype=float)
        nb = nadeau_bengio_ttest(a_vals - b_vals, n_train=mean_n_train, n_test=mean_n_test)
        nb_rows.append({
            "comparison": comp_name,
            "model_a": a_tag,
            "model_b": b_tag,
            "model_a_auc_mean": round(float(np.mean(a_vals)), 6),
            "model_a_auc_sd": round(float(np.std(a_vals, ddof=1)), 6),
            "model_b_auc_mean": round(float(np.mean(b_vals)), 6),
            "model_b_auc_sd": round(float(np.std(b_vals, ddof=1)), 6),
            "mean_diff": round(float(nb["mean_diff"]), 6),
            "var_diff": round(float(nb["var_diff"]), 6),
            "correction_factor": round(float(nb["correction_factor"]), 6),
            "se_corrected": round(float(nb["se_corrected"]), 6),
            "t_stat": round(float(nb["t_stat"]), 4),
            "df": int(nb["df"]),
            "p_val": round(float(nb["p_val"]), 6),
            "significant_05": str(nb["significant_05"]),
            "display_str": str(nb["display_str"]),
        })

    df_nb = pd.DataFrame(nb_rows)
    df_nb.to_csv(out_dir / "audit_baseline_comparison.csv", index=False)

    infold_freq = (
        df_folds["selected_feature"]
        .value_counts()
        .reset_index()
        .rename(columns={"selected_feature": "feature", "count": "count"})
    )

    # 3. Cross-Seed RF Permutation Importance & Pairwise Jaccard Stability
    eff_top_k = min(cfg.top_k_stability, n_features)
    per_seed_ranked: dict[int, list[tuple[str, float]]] = {}
    per_seed_top_sets: dict[int, set[str]] = {}
    for seed in cfg.seeds:
        items = [
            (str(feature_names[j]), float(np.sum(v) / cfg.outer_folds))
            for j, v in rf_seed_imp[seed].items()
        ]
        items.sort(key=lambda x: (-x[1], x[0]))
        per_seed_ranked[seed] = items[:eff_top_k]
        per_seed_top_sets[seed] = {feat for feat, _ in items[:eff_top_k]}

    stab_rows = []
    j_vals = []
    ov_vals = []
    for s1, s2 in combinations(cfg.seeds, 2):
        set1 = per_seed_top_sets[s1]
        set2 = per_seed_top_sets[s2]
        shared = sorted(set1 & set2)
        union_sz = len(set1 | set2)
        j_idx = jaccard_similarity(set1, set2)
        j_vals.append(j_idx)
        ov_vals.append(len(shared))
        stab_rows.append({
            "pair": f"Seed {s1} vs {s2}",
            "seed_a": str(s1),
            "seed_b": str(s2),
            "top_k": eff_top_k,
            "n_shared": float(len(shared)),
            "union_size": float(union_sz),
            "jaccard": round(j_idx, 6),
            "shared_features": ";".join(shared),
        })

    mean_jaccard = float(np.mean(j_vals)) if j_vals else float("nan")
    mean_overlap = float(np.mean(ov_vals)) if ov_vals else float("nan")
    stab_rows.append({
        "pair": "MEAN",
        "seed_a": "MEAN",
        "seed_b": "ALL",
        "top_k": eff_top_k,
        "n_shared": round(mean_overlap, 4) if not np.isnan(mean_overlap) else np.nan,
        "union_size": np.nan,
        "jaccard": round(mean_jaccard, 6) if not np.isnan(mean_jaccard) else np.nan,
        "shared_features": "",
    })
    df_stab = pd.DataFrame(stab_rows)
    df_stab.to_csv(out_dir / "audit_feature_stability.csv", index=False)

    # 4. Gaussian-Noise N(0, 1) Leakage Benchmark (Strict In-Fold vs Global Pre-Selection)
    noise_strict: dict[str, list[float]] = {m: [] for m in models}
    noise_leaky: dict[str, list[float]] = {m: [] for m in models}

    for draw_idx in range(cfg.noise_draws):
        rng = np.random.RandomState(100 + draw_idx)
        X_noise = rng.randn(n_samples, n_features)
        cv_noise = StratifiedKFold(n_splits=cfg.outer_folds, shuffle=True, random_state=cfg.seeds[0])

        # Global pre-selection on entire noise matrix before CV
        sel_global = SelectKBest(f_classif, k=eff_noise_k).fit(X_noise, y)
        X_noise_leaky = sel_global.transform(X_noise)

        for tr, te in cv_noise.split(X_noise, y):
            # Strict in-fold screening
            sel_fold = SelectKBest(f_classif, k=eff_noise_k).fit(X_noise[tr], y[tr])
            X_tr_clean = sel_fold.transform(X_noise[tr])
            X_te_clean = sel_fold.transform(X_noise[te])
            sc_clean = StandardScaler().fit(X_tr_clean)
            X_tr_cs = sc_clean.transform(X_tr_clean)
            X_te_cs = sc_clean.transform(X_te_clean)

            # Leaky global screening
            sc_leaky = StandardScaler().fit(X_noise_leaky[tr])
            X_tr_ls = sc_leaky.transform(X_noise_leaky[tr])
            X_te_ls = sc_leaky.transform(X_noise_leaky[te])

            for bucket, X_tr_use, X_te_use in [
                (noise_strict, X_tr_cs, X_te_cs),
                (noise_leaky, X_tr_ls, X_te_ls),
            ]:
                clf_lr = LogisticRegression(
                    penalty="elasticnet",
                    solver="saga",
                    l1_ratio=0.5,
                    C=0.1,
                    class_weight="balanced",
                    max_iter=3000,
                    random_state=0,
                ).fit(X_tr_use, y[tr])
                clf_rf = RandomForestClassifier(
                    n_estimators=100,
                    class_weight="balanced_subsample",
                    min_samples_leaf=3,
                    max_depth=None,
                    random_state=0,
                    n_jobs=1,
                ).fit(X_tr_use, y[tr])
                clf_svm = SVC(
                    kernel="rbf",
                    C=1.0,
                    class_weight="balanced",
                    probability=True,
                    random_state=0,
                ).fit(X_tr_use, y[tr])

                bucket["LogReg"].append(float(roc_auc_score(y[te], clf_lr.predict_proba(X_te_use)[:, 1])))
                bucket["RF"].append(float(roc_auc_score(y[te], clf_rf.predict_proba(X_te_use)[:, 1])))
                bucket["SVM"].append(float(roc_auc_score(y[te], clf_svm.predict_proba(X_te_use)[:, 1])))

    noise_rows = []
    for proto_label, bucket in [
        ("Strict in-fold screening", noise_strict),
        ("Global pre-selection (leaky)", noise_leaky),
    ]:
        for m in models:
            vals = np.asarray(bucket[m], dtype=float)
            mu = float(np.mean(vals))
            sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
            strict_mu = float(np.mean(noise_strict[m]))
            delta = 0.0 if proto_label.startswith("Strict") else (mu - strict_mu)
            noise_rows.append({
                "protocol": proto_label,
                "model": m,
                "noise_draws": cfg.noise_draws,
                "k_selected": eff_noise_k,
                "n_folds_eval": len(vals),
                "auc_mean": round(mu, 6),
                "auc_sd": round(sd, 6),
                "auc_str": f"{mu:.3f} ± {sd:.3f}",
                "inflation_vs_infold": round(delta, 6),
            })

    df_noise = pd.DataFrame(noise_rows)
    df_noise.to_csv(out_dir / "audit_noise_leakage.csv", index=False)

    # 5. Structured JSON Report
    config_dict = {
        k: (str(v) if isinstance(v, Path) else list(v) if isinstance(v, tuple) else v)
        for k, v in asdict(cfg).items()
    }
    report: dict[str, Any] = {
        "config": config_dict,
        "dataset": ds_meta,
        "effective_params": {
            "k_grid": list(eff_k_grid),
            "noise_k": eff_noise_k,
            "top_k_stability": eff_top_k,
            "n_splits_total": n_splits_total,
        },
        "nested_cv": {
            "summary": df_nested.to_dict(orient="records"),
            "folds": df_folds.to_dict(orient="records"),
        },
        "baseline_comparison": {
            "nadeau_bengio_tests": df_nb.to_dict(orient="records"),
            "infold_single_selected_features": infold_freq.to_dict(orient="records"),
        },
        "feature_stability": {
            "top_k": eff_top_k,
            "mean_jaccard": None if np.isnan(mean_jaccard) else round(mean_jaccard, 6),
            "mean_overlap": None if np.isnan(mean_overlap) else round(mean_overlap, 4),
            "pairwise": df_stab[df_stab["pair"] != "MEAN"].to_dict(orient="records"),
            "per_seed_top_features": {
                str(s): [{"feature": feat, "mean_auc_drop": round(val, 6)} for feat, val in lst]
                for s, lst in per_seed_ranked.items()
            },
        },
        "noise_leakage": df_noise.to_dict(orient="records"),
    }

    with open(out_dir / "audit_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # 6. Human-Readable Markdown Summary
    summary_lines = [
        "# Microarray Leakage & Parsimonious Baseline Audit Summary",
        "",
        "## Dataset Overview",
        f"- **Expression matrix:** `{cfg.expr_path}` (`{n_samples}` samples × `{n_features}` features, orientation `{ds_meta['orientation_detected']}`)",
        f"- **Clinical metadata:** `{cfg.clinical_path}` (`{ds_meta['n_positive']}` positive vs `{ds_meta['n_negative']}` negative; prevalence `{ds_meta['prevalence']:.3f}`)",
        f"- **log2 transform:** `{ds_meta['log2_applied']}` (mode=`{cfg.log2}`, raw max=`{ds_meta['raw_max_expression']:.2f}`)",
        f"- **CV design:** `{len(cfg.seeds)}` seeds `{list(cfg.seeds)}` × `{cfg.outer_folds}` outer folds (`{n_splits_total}` total splits) × `{cfg.inner_folds}` inner folds; `k_grid={list(eff_k_grid)}`",
        "",
        "## 1. Leakage-Free Nested CV & In-Fold Single-Feature Baseline",
        "",
        "| Model | Splits | Fold ROC-AUC | Pooled OOF AUC (95% DeLong CI) | Balanced Acc. |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in nested_summary_rows:
        summary_lines.append(
            f"| {r['model']} | {r['n_splits']} | {r['auc_str']} | {r['pooled_oof_auc_ci_str']} | {r['bacc_str']} |"
        )

    summary_lines.extend([
        "",
        "## 2. Nadeau–Bengio Corrected Resampled t-Tests",
        "",
        "| Comparison | Mean Diff | Test | Significant (alpha=0.05) |",
        "|---|---:|---|---|",
    ])
    for r in nb_rows:
        summary_lines.append(
            f"| {r['comparison']} | {r['mean_diff']:+.4f} | `{r['display_str']}` | {r['significant_05']} |"
        )

    top_infold = infold_freq.head(5)
    top_infold_str = ", ".join(
        f"`{row['feature']}` ({row['count']}/{n_splits_total})" for _, row in top_infold.iterrows()
    )
    summary_lines.extend([
        "",
        f"- **Most frequently selected single-feature baseline probes:** {top_infold_str}",
        "",
        f"## 3. Cross-Seed RF Feature Stability (Top-{eff_top_k})",
        "",
        f"- **Mean pairwise Jaccard similarity:** `{mean_jaccard:.3f}` (mean overlap `{mean_overlap:.1f}/{eff_top_k}`)"
        if not np.isnan(mean_jaccard)
        else "- **Cross-seed stability:** requires >= 2 seeds.",
        "",
        "| Seed Pair | Shared | Jaccard |",
        "|---|---:|---:|",
    ])
    for r in stab_rows:
        if r["pair"] == "MEAN":
            continue
        summary_lines.append(f"| {r['pair']} | {int(r['n_shared'])}/{eff_top_k} | {r['jaccard']:.3f} |")

    summary_lines.extend([
        "",
        f"## 4. Synthetic Gaussian Noise N(0, 1) Leakage Test (k = {eff_noise_k}, draws = {cfg.noise_draws})",
        "",
        "| Protocol | Model | Folds | ROC-AUC | Inflation vs. In-Fold |",
        "|---|---|---:|---:|---:|",
    ])
    for r in noise_rows:
        summary_lines.append(
            f"| {r['protocol']} | {r['model']} | {r['n_folds_eval']} | {r['auc_str']} | {r['inflation_vs_infold']:+.3f} |"
        )

    (out_dir / "audit_summary.md").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    return report
