"""Statistical helpers matching the GSE2034 leakage-audit methodology."""

from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np
from scipy import stats


def nadeau_bengio_ttest(
    diff: Sequence[float] | np.ndarray,
    n_train: float,
    n_test: float,
) -> dict[str, float | int | str]:
    """
    Nadeau & Bengio (2003) corrected resampled paired t-test across K splits.

    Formula:
        t = mean(diff) / sqrt((1 / K + n_test / n_train) * var(diff, ddof=1))
    with df = K - 1.
    """
    arr = np.asarray(diff, dtype=float)
    k_splits = len(arr)
    if k_splits < 2:
        raise ValueError("Need at least 2 fold differences for Nadeau-Bengio t-test.")
    if n_train <= 0 or n_test <= 0:
        raise ValueError("n_train and n_test must be positive.")

    df = k_splits - 1
    cf = (1.0 / k_splits) + (float(n_test) / float(n_train))
    mean_diff = float(np.mean(arr))
    var_diff = float(np.var(arr, ddof=1))
    se_corr = float(np.sqrt(max(cf * var_diff, 0.0)))

    if se_corr <= 1e-15:
        if abs(mean_diff) <= 1e-15:
            t_stat = 0.0
            p_val = 1.0
        else:
            t_stat = float(np.sign(mean_diff) * np.inf)
            p_val = 0.0
    else:
        t_stat = float(mean_diff / se_corr)
        p_val = float(2.0 * stats.t.sf(np.abs(t_stat), df=df))

    return {
        "mean_diff": mean_diff,
        "var_diff": var_diff,
        "correction_factor": cf,
        "se_corrected": se_corr,
        "t_stat": t_stat,
        "df": df,
        "p_val": p_val,
        "significant_05": "Yes" if p_val < 0.05 else "No",
        "display_str": f"t = {t_stat:.3f}, p = {p_val:.3f}",
    }


def _midrank(x: np.ndarray) -> np.ndarray:
    order = np.argsort(x)
    xs = x[order]
    n_len = len(xs)
    ranks = np.zeros(n_len, dtype=float)
    i = 0
    while i < n_len:
        j = i
        while j < n_len and xs[j] == xs[i]:
            j += 1
        ranks[i:j] = 0.5 * (i + j - 1) + 1.0
        i = j
    out = np.empty(n_len, dtype=float)
    out[order] = ranks
    return out


def delong_roc_auc_ci(
    y_true: Sequence[int] | np.ndarray,
    y_score: Sequence[float] | np.ndarray,
    alpha: float = 0.95,
) -> tuple[float, float, float, float]:
    """
    Asymptotic fast DeLong variance & normal-approximation CI (Sun & Xu, 2014).

    Handles ties via midranks and returns (auc, se, ci_lo, ci_hi).
    """
    y_arr = np.asarray(y_true, dtype=int)
    s_arr = np.asarray(y_score, dtype=float)
    if len(y_arr) != len(s_arr):
        raise ValueError("y_true and y_score must have identical length.")

    pos = s_arr[y_arr == 1]
    neg = s_arr[y_arr == 0]
    m, n = len(pos), len(neg)
    if m == 0 or n == 0:
        raise ValueError("Both positive and negative classes are required for ROC-AUC.")

    tx = _midrank(pos)
    ty = _midrank(neg)
    tz = _midrank(np.concatenate([pos, neg]))
    v01 = (tz[:m] - tx) / n
    v10 = 1.0 - (tz[m:] - ty) / m
    auc = float(np.mean(v01))

    var_pos = float(np.var(v01, ddof=1) / m) if m > 1 else 0.0
    var_neg = float(np.var(v10, ddof=1) / n) if n > 1 else 0.0
    se = float(np.sqrt(max(var_pos + var_neg, 0.0)))

    z = float(stats.norm.ppf(1.0 - (1.0 - alpha) / 2.0))
    lo = float(np.clip(auc - z * se, 0.0, 1.0))
    hi = float(np.clip(auc + z * se, 0.0, 1.0))
    return auc, se, lo, hi


def phipson_smyth_p(
    null_scores: Sequence[float] | np.ndarray,
    observed_score: float,
) -> float:
    """
    Exact Phipson & Smyth (2010) permutation p-value: (b + 1) / (M + 1).
    """
    arr = np.asarray(null_scores, dtype=float)
    if len(arr) == 0:
        raise ValueError("null_scores must not be empty.")
    b = int(np.sum(arr >= float(observed_score)))
    return float((b + 1) / (len(arr) + 1))


def jaccard_similarity(set_a: Iterable[str], set_b: Iterable[str]) -> float:
    """Pairwise Jaccard similarity |A & B| / |A | B|."""
    a = set(set_a)
    b = set(set_b)
    union = a | b
    if not union:
        return 1.0
    return float(len(a & b) / len(union))
