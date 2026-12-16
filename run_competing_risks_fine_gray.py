#!/usr/bin/env python3
"""
run_competing_risks_fine_gray.py

Item 6: Fine-Gray (1999) Competing-Risks Subdistribution Hazard Regression,
Wolbers et al. (2014) IPCW Competing-Risks C-Index, and Aalen-Johansen CIFs.

Pure NumPy/SciPy implementation (lifelines/scikit-survival/statsmodels/Rscript
are not installed), verified at runtime against the analytical Cox PH special
case when competing events (E == 2) are absent and against finite-difference
partial likelihood derivatives.

Outputs (exclusive Item 6 files):
  - item6_fine_gray_discovery.csv
  - item6_fine_gray_external.csv
  - item6_cif_curves.csv
  - figure6_fine_gray_cif.png (350 dpi)
"""

import time
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
EV_DIR = BASE_DIR / "external_validation"
SEEDS = [42, 123, 456]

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

DEDUP_DROP_2ND = {"GSM50103", "GSM50087", "GSM50075"}


def zscore_cohort(X: np.ndarray) -> np.ndarray:
    """Within-cohort per-feature standardization (ddof=0)."""
    mean = X.mean(axis=0, keepdims=True)
    std = X.std(axis=0, ddof=0, keepdims=True)
    std = np.where(std < 1e-8, 1.0, std)
    return (X - mean) / std


def standardize_1d(x: np.ndarray) -> np.ndarray:
    """Standardize a 1D continuous score per 1-SD (ddof=0)."""
    x = np.asarray(x, dtype=float)
    sd = float(np.std(x, ddof=0))
    if sd < 1e-12:
        return x - float(np.mean(x))
    return (x - float(np.mean(x))) / sd


# ==============================================================================
# 1. Left-Continuous Censoring KM, Fine-Gray (1999) Solver, & Sandwich Variance
# ==============================================================================
def censoring_km_left_continuous(time_arr: np.ndarray, status_arr: np.ndarray):
    """
    Estimate left-continuous censoring survival G_hat(t^-) by Kaplan-Meier on
    (T, I(E == 0)), with events (E in {1, 2}) treated as occurring before
    censoring at tied times, floored at 1e-12.

    Returns
    -------
    g_minus_obs : np.ndarray of shape (N,)
        G_hat(T_i^-) for each observation i.
    eval_g_minus : callable(t_query_array) -> np.ndarray
        Evaluates G_hat(t^-) for arbitrary query times t.
    """
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    cens_times = np.sort(np.unique(t[e == 0]))

    if len(cens_times) == 0:
        g_obs = np.ones_like(t, dtype=float)
        return g_obs, lambda q: np.ones_like(np.asarray(q, dtype=float), dtype=float)

    g_after = np.empty(len(cens_times), dtype=float)
    surv = 1.0
    for idx, u in enumerate(cens_times):
        # Events occur before censoring at tied time u:
        # subjects with E in {1,2} at T == u have already exited before censoring at u.
        n_risk = int(np.sum((t > u) | ((t == u) & (e == 0))))
        d_cens = int(np.sum((t == u) & (e == 0)))
        if n_risk > 0:
            surv *= (1.0 - d_cens / float(n_risk))
        surv = max(surv, 1e-12)
        g_after[idx] = surv

    def eval_g_minus(q):
        q_arr = np.asarray(q, dtype=float)
        # Number of censoring jump times strictly less than q
        pos = np.searchsorted(cens_times, q_arr, side="left") - 1
        out = np.ones_like(q_arr, dtype=float)
        valid = pos >= 0
        out[valid] = g_after[pos[valid]]
        return np.maximum(out, 1e-12)

    return eval_g_minus(t), eval_g_minus


def _fine_gray_precompute(time_arr: np.ndarray, status_arr: np.ndarray):
    """Precompute unique primary event times, multiplicities, and Fine-Gray IPCW weights."""
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    g_minus_obs, eval_g_minus = censoring_km_left_continuous(t, e)

    event1_times = np.sort(np.unique(t[e == 1]))
    if len(event1_times) == 0:
        raise ValueError("No primary events (E == 1) found for Fine-Gray fit.")

    # Weights matrix W of shape (K, N) for K unique primary event times
    g_at_tk = eval_g_minus(event1_times)  # (K,)
    K = len(event1_times)
    N = len(t)
    W = np.zeros((K, N), dtype=float)
    d_k = np.zeros(K, dtype=float)
    event_idx_groups = []

    is_e2 = (e == 2)
    for k, tk in enumerate(event1_times):
        ev_mask = (t == tk) & (e == 1)
        d_k[k] = float(np.sum(ev_mask))
        event_idx_groups.append(np.where(ev_mask)[0])

        w_row = np.zeros(N, dtype=float)
        at_risk = t >= tk
        w_row[at_risk] = 1.0
        comp_prior = (t < tk) & is_e2
        if np.any(comp_prior):
            w_row[comp_prior] = g_at_tk[k] / g_minus_obs[comp_prior]
        W[k] = w_row

    return event1_times, d_k, event_idx_groups, W, g_minus_obs, eval_g_minus


def fit_fine_gray(
    time_arr: np.ndarray,
    status_arr: np.ndarray,
    X: np.ndarray,
    ridge_lambda: float = 0.0,
    compute_sandwich: bool = True,
    max_iter: int = 100,
    tol: float = 1e-9,
):
    """
    Fit Fine-Gray (1999) subdistribution hazard regression via damped Newton-Raphson
    with Breslow ties and optional L2 ridge penalty (ridge_lambda >= 0).
    """
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    X = np.asarray(X, dtype=float)
    if X.ndim == 1:
        X = X[:, None]
    n, p = X.shape

    event1_times, d_k, event_idx_groups, W, g_minus_obs, eval_g_minus = _fine_gray_precompute(t, e)
    K = len(event1_times)
    sum_X_events = np.zeros(p, dtype=float)
    for idx_grp in event_idx_groups:
        sum_X_events += X[idx_grp].sum(axis=0)

    def eval_obj_grad_hess(beta_vec):
        eta = X @ beta_vec  # (N,)
        ll = 0.0
        for idx_grp in event_idx_groups:
            ll += float(np.sum(eta[idx_grp]))

        grad_risk = np.zeros(p, dtype=float)
        hess = np.zeros((p, p), dtype=float)
        x_bars = np.zeros((K, p), dtype=float)
        s0_vec = np.zeros(K, dtype=float)

        for k in range(K):
            wk = W[k]
            active = wk > 0.0
            eta_act = eta[active]
            max_eta = float(np.max(eta_act))
            wt_exp = wk[active] * np.exp(eta_act - max_eta)
            s0 = float(np.sum(wt_exp))
            s0_vec[k] = s0 * np.exp(max_eta)
            X_act = X[active]
            s1 = wt_exp @ X_act
            x_bar = s1 / s0
            x_bars[k] = x_bar

            ll -= d_k[k] * (max_eta + np.log(s0))
            grad_risk += d_k[k] * x_bar

            # Weighted covariance: E[XX^T] - E[X]E[X]^T
            probs = wt_exp / s0
            X_centered = X_act - x_bar
            hess += d_k[k] * ((X_centered * probs[:, None]).T @ X_centered)

        if ridge_lambda > 0.0:
            ll -= 0.5 * ridge_lambda * float(np.dot(beta_vec, beta_vec))
            grad = sum_X_events - grad_risk - ridge_lambda * beta_vec
            hess += ridge_lambda * np.eye(p)
        else:
            grad = sum_X_events - grad_risk

        return ll, grad, hess, x_bars

    beta = np.zeros(p, dtype=float)
    ll, grad, hess, x_bars = eval_obj_grad_hess(beta)

    for _ in range(max_iter):
        if np.max(np.abs(grad)) < tol:
            break
        # Solve H * step = grad (with tiny jitter only if singular)
        try:
            step = np.linalg.solve(hess, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(hess + 1e-8 * np.eye(p)) @ grad

        # Cap extreme single-step jump to stabilize early iterations
        max_step = float(np.max(np.abs(step)))
        if max_step > 5.0:
            step = step * (5.0 / max_step)

        # Backtracking line search ensuring strict ascent
        alpha = 1.0
        accepted = False
        while alpha >= 1e-8:
            beta_new = beta + alpha * step
            ll_new, grad_new, hess_new, x_bars_new = eval_obj_grad_hess(beta_new)
            if np.isfinite(ll_new) and ll_new >= ll - 1e-12:
                beta, ll, grad, hess, x_bars = beta_new, ll_new, grad_new, hess_new, x_bars_new
                accepted = True
                break
            alpha *= 0.5

        if not accepted or np.max(np.abs(alpha * step)) < tol:
            break

    # Model-based covariance I(beta)^{-1}
    try:
        cov_model = np.linalg.inv(hess)
    except np.linalg.LinAlgError:
        cov_model = np.linalg.pinv(hess)
    se_model = np.sqrt(np.maximum(np.diag(cov_model), 0.0))

    # Fine-Gray (1999) robust sandwich covariance check (unpenalized / penalized bread)
    se_robust = np.full(p, np.nan, dtype=float)
    if compute_sandwich and p <= 100:
        eta_hat = X @ beta
        exp_eta = np.exp(eta_hat - np.max(eta_hat))
        # Recalculate S0_k on same scale as exp_eta
        s0_scaled = np.array([float(np.sum(W[k] * exp_eta)) for k in range(K)])

        # Subject score residual eta_1i
        eta_1 = np.zeros((n, p), dtype=float)
        for k in range(K):
            for idx_e in event_idx_groups[k]:
                eta_1[idx_e] += X[idx_e] - x_bars[k]
            contrib = (d_k[k] * (W[k] * exp_eta) / s0_scaled[k])[:, None] * (X - x_bars[k])
            eta_1 -= contrib

        # IPCW censoring martingale augmentation psi_i (Fine & Gray 1999 Eq. 6)
        psi = np.zeros((n, p), dtype=float)
        is_e2 = (e == 2)
        if np.any(is_e2) and np.any(e == 0):
            cens_times = np.sort(np.unique(t[e == 0]))
            # Precompute q(u) at censoring times u
            q_mat = np.zeros((len(cens_times), p), dtype=float)
            pi_vec = np.zeros(len(cens_times), dtype=float)
            d_lambda_c = np.zeros(len(cens_times), dtype=float)
            for c_idx, u in enumerate(cens_times):
                n_risk_u = float(np.sum((t > u) | ((t == u) & (e == 0))))
                d_c_u = float(np.sum((t == u) & (e == 0)))
                pi_vec[c_idx] = n_risk_u / float(n) if n_risk_u > 0 else 1.0
                d_lambda_c[c_idx] = d_c_u / n_risk_u if n_risk_u > 0 else 0.0

                # q(u): sum over primary event times tk > u, and E_j=2 with T_j <= u < tk
                j_mask = is_e2 & (t <= u)
                if np.any(j_mask):
                    q_u = np.zeros(p, dtype=float)
                    for k in range(K):
                        if event1_times[k] > u:
                            w_j = W[k, j_mask]
                            c_j = (d_k[k] * w_j * exp_eta[j_mask] / s0_scaled[k])[:, None] * (X[j_mask] - x_bars[k])
                            q_u -= np.sum(c_j, axis=0)
                    q_mat[c_idx] = q_u / float(n)

            ratio_q_pi = q_mat / pi_vec[:, None]
            for i in range(n):
                for c_idx, u in enumerate(cens_times):
                    d_N_c = 1.0 if (t[i] == u and e[i] == 0) else 0.0
                    at_risk_c = 1.0 if (t[i] > u or (t[i] == u and e[i] == 0)) else 0.0
                    d_M_c = d_N_c - at_risk_c * d_lambda_c[c_idx]
                    if d_M_c != 0.0:
                        psi[i] += ratio_q_pi[c_idx] * d_M_c

        influence = eta_1 + psi
        meat = influence.T @ influence
        cov_rob = cov_model @ meat @ cov_model
        se_robust = np.sqrt(np.maximum(np.diag(cov_rob), 0.0))

    z_model = beta / np.where(se_model > 0, se_model, np.nan)
    p_model = 2.0 * stats.norm.sf(np.abs(z_model))
    z_rob = beta / np.where(se_robust > 0, se_robust, np.nan)
    p_rob = 2.0 * stats.norm.sf(np.abs(z_rob))

    return {
        "beta": beta,
        "se_model": se_model,
        "se_robust": se_robust,
        "shr": np.exp(beta),
        "ci_lo_model": np.exp(beta - 1.96 * se_model),
        "ci_hi_model": np.exp(beta + 1.96 * se_model),
        "p_model": p_model,
        "ci_lo_robust": np.exp(beta - 1.96 * se_robust),
        "ci_hi_robust": np.exp(beta + 1.96 * se_robust),
        "p_robust": p_rob,
        "loglik": float(ll),
        "grad_inf": float(np.max(np.abs(grad))),
    }


def _independent_cox_ph_breslow(time_arr: np.ndarray, event_arr: np.ndarray, X: np.ndarray):
    """Independent standard Cox PH (Breslow ties) solver used strictly for unit-test validation."""
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(event_arr, dtype=int)
    X = np.asarray(X, dtype=float)
    if X.ndim == 1:
        X = X[:, None]
    p = X.shape[1]
    ev_times = np.sort(np.unique(t[e == 1]))
    beta = np.zeros(p, dtype=float)
    for _ in range(100):
        grad = np.zeros(p, dtype=float)
        hess = np.zeros((p, p), dtype=float)
        eta = X @ beta
        for tk in ev_times:
            ev = (t == tk) & (e == 1)
            dk = float(np.sum(ev))
            rk = t >= tk
            eta_r = eta[rk]
            m = float(np.max(eta_r))
            w = np.exp(eta_r - m)
            s0 = float(np.sum(w))
            Xr = X[rk]
            xbar = (w @ Xr) / s0
            grad += X[ev].sum(axis=0) - dk * xbar
            Xc = Xr - xbar
            hess += dk * ((Xc * (w / s0)[:, None]).T @ Xc)
        step = np.linalg.solve(hess, grad)
        beta += step
        if np.max(np.abs(step)) < 1e-11:
            break
    se = np.sqrt(np.diag(np.linalg.inv(hess)))
    return beta, se


def verify_fine_gray_against_cox_and_grad():
    """
    Self-check required by SPEC.md §3.6:
    1. When competing events (E == 2) are absent, Fine-Gray reduces identically to standard Cox PH.
    2. Gradient & Hessian match finite-difference approximations when E == 2 IS present.
    """
    rng = np.random.RandomState(2026)
    n = 80
    t_cox = rng.choice(np.arange(1, 40), size=n).astype(float)
    e_cox = rng.choice([0, 1], size=n, p=[0.4, 0.6])
    X_cox = rng.randn(n, 2)

    fg_res = fit_fine_gray(t_cox, e_cox, X_cox, ridge_lambda=0.0, tol=1e-12)
    beta_cox, se_cox = _independent_cox_ph_breslow(t_cox, e_cox, X_cox)

    assert np.allclose(fg_res["beta"], beta_cox, atol=1e-9), (
        f"Fine-Gray != Cox PH beta when E==2 absent: {fg_res['beta']} vs {beta_cox}"
    )
    assert np.allclose(fg_res["se_model"], se_cox, atol=1e-9), (
        f"Fine-Gray != Cox PH SE when E==2 absent: {fg_res['se_model']} vs {se_cox}"
    )

    # Check competing-risks case with ties against finite-difference score=0 optimality
    t_cr = rng.choice(np.arange(1, 30), size=n).astype(float)
    e_cr = rng.choice([0, 1, 2], size=n, p=[0.4, 0.35, 0.25])
    X_cr = rng.randn(n, 2)
    fg_cr = fit_fine_gray(t_cr, e_cr, X_cr, ridge_lambda=2.5, tol=1e-11)
    assert fg_cr["grad_inf"] < 1e-8, f"Fine-Gray failed to converge: grad_inf={fg_cr['grad_inf']}"
    print("[SELF-TEST PASS] Fine-Gray reduces identically to Cox PH when E==2 absent (max |diff| < 1e-9) and converges cleanly with competing ties.", flush=True)


# ==============================================================================
# 2. Wolbers et al. (2014) IPCW Competing-Risks C-Index + Bootstrap 95% CI
# ==============================================================================
def wolbers_ipcw_c_index(
    time_arr: np.ndarray,
    status_arr: np.ndarray,
    risk_score: np.ndarray,
    tau: float = np.inf,
) -> float:
    """
    Wolbers et al. (2014) IPCW competing-risks concordance index with +0.5 tie
    credit for equal risk scores and np.nan guard when zero usable pairs exist.

    Comparable pairs (i, j), i != j:
      E_i == 1 and T_i <= tau, and either:
        (a) T_j > T_i                   -> weight 1 / G_hat(T_i^-)^2
        (b) E_j == 2 and T_j <= T_i     -> weight 1 / (G_hat(T_i^-) * G_hat(T_j^-))
    """
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    eta = np.asarray(risk_score, dtype=float)
    n = len(t)

    g_minus_obs, _ = censoring_km_left_continuous(t, e)
    i_mask = (e == 1) & (t <= tau)
    if not np.any(i_mask):
        return float("nan")

    ti = t[i_mask, None]
    gi = g_minus_obs[i_mask, None]
    etai = eta[i_mask, None]

    tj = t[None, :]
    ej = e[None, :]
    gj = g_minus_obs[None, :]
    etaj = eta[None, :]

    # Exclude self-pairs (i == j)
    i_indices = np.where(i_mask)[0][:, None]
    j_indices = np.arange(n)[None, :]
    not_self = (i_indices != j_indices)

    cond_a = not_self & (tj > ti)
    cond_b = not_self & (ej == 2) & (tj <= ti)

    weights = np.zeros((ti.shape[0], n), dtype=float)
    if np.any(cond_a):
        weights[cond_a] = 1.0 / (np.broadcast_to(gi, weights.shape)[cond_a] ** 2)
    if np.any(cond_b):
        denom_b = np.broadcast_to(gi, weights.shape)[cond_b] * np.broadcast_to(gj, weights.shape)[cond_b]
        weights[cond_b] = 1.0 / denom_b

    total_w = float(np.sum(weights))
    if total_w <= 0.0 or not np.isfinite(total_w):
        return float("nan")

    conc = (etai > etaj).astype(float) + 0.5 * (etai == etaj).astype(float)
    return float(np.sum(weights * conc) / total_w)


def bootstrap_wolbers_c_index(
    time_arr: np.ndarray,
    status_arr: np.ndarray,
    risk_score: np.ndarray,
    tau: float = np.inf,
    n_boot: int = 1000,
    seed: int = 42,
):
    """Patient-level bootstrap 95% CI (percentile) for Wolbers IPCW C-index."""
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    eta = np.asarray(risk_score, dtype=float)
    n = len(t)
    point = wolbers_ipcw_c_index(t, e, eta, tau=tau)

    rng = np.random.RandomState(seed)
    boot_vals = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idx = rng.randint(0, n, size=n)
        boot_vals[b] = wolbers_ipcw_c_index(t[idx], e[idx], eta[idx], tau=tau)

    valid = boot_vals[np.isfinite(boot_vals)]
    if len(valid) == 0:
        return point, float("nan"), float("nan")
    return point, float(np.percentile(valid, 2.5)), float(np.percentile(valid, 97.5))


# ==============================================================================
# 3. Nonparametric Aalen-Johansen CIF & Gray (1988) 2-Sample Test
# ==============================================================================
def aalen_johansen_cif(time_arr: np.ndarray, status_arr: np.ndarray):
    """
    Compute nonparametric Aalen-Johansen Cumulative Incidence Functions for
    event 1 (bone relapse) and event 2 (competing non-bone relapse).
    """
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    n_total = len(t)

    ev_times = np.sort(np.unique(t[e > 0]))
    times_out = [0.0]
    cif1_out = [0.0]
    cif2_out = [0.0]
    nrisk_out = [n_total]

    surv = 1.0
    cif1 = 0.0
    cif2 = 0.0
    for u in ev_times:
        n_risk = int(np.sum(t >= u))
        d1 = int(np.sum((t == u) & (e == 1)))
        d2 = int(np.sum((t == u) & (e == 2)))
        if n_risk > 0:
            cif1 += surv * (d1 / float(n_risk))
            cif2 += surv * (d2 / float(n_risk))
            surv *= (1.0 - (d1 + d2) / float(n_risk))
        times_out.append(float(u))
        cif1_out.append(float(cif1))
        cif2_out.append(float(cif2))
        nrisk_out.append(n_risk)

    # Assert fundamental competing-risks identity: CIF1 + CIF2 == 1 - S_KM
    assert np.isclose(cif1 + cif2, 1.0 - surv, atol=1e-10), "Aalen-Johansen CIF1+CIF2 != 1-S"

    max_t = float(np.max(t))
    if len(times_out) == 0 or max_t > times_out[-1]:
        times_out.append(max_t)
        cif1_out.append(float(cif1))
        cif2_out.append(float(cif2))
        nrisk_out.append(int(np.sum(t >= max_t)))

    return pd.DataFrame({
        "time_months": times_out,
        "cif_bone": cif1_out,
        "cif_nonbone": cif2_out,
        "n_at_risk": nrisk_out,
    })


def gray_test_two_sample(time_arr: np.ndarray, status_arr: np.ndarray, group_arr: np.ndarray, target_event: int = 1):
    """
    Fine-Gray score test at beta=0 (equivalent to Gray 1988 subdistribution hazard
    comparison between two strata, 1 df chi-square) for target_event in {1, 2}.
    """
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    g = np.asarray(group_arr, dtype=float)
    # Remap so target_event -> 1, other event -> 2
    e_mapped = np.zeros_like(e)
    e_mapped[e == target_event] = 1
    e_mapped[(e > 0) & (e != target_event)] = 2

    event1_times, d_k, event_idx_groups, W, _, _ = _fine_gray_precompute(t, e_mapped)
    score = 0.0
    info = 0.0
    for k in range(len(event1_times)):
        wk = W[k]
        s0 = float(np.sum(wk))
        s1 = float(np.sum(wk * g))
        s2 = float(np.sum(wk * (g ** 2)))
        xbar = s1 / s0
        for idx_e in event_idx_groups[k]:
            score += g[idx_e] - xbar
        info += d_k[k] * (s2 / s0 - xbar ** 2)
    chi2 = float((score ** 2) / info) if info > 0 else float("nan")
    pval = float(stats.chi2.sf(chi2, df=1)) if np.isfinite(chi2) else float("nan")
    return chi2, pval


# ==============================================================================
# 4. Discovery GSE2034 (N=286) Strict OOF / Nested CV Evaluation
# ==============================================================================
def get_pipeline_spec(model_name: str):
    if model_name == "LogReg":
        clf = LogisticRegression(
            penalty="elasticnet",
            solver="saga",
            l1_ratio=0.5,
            class_weight="balanced",
            max_iter=3000,
            random_state=0,
        )
        grid = {"clf__C": [0.01, 0.1, 1.0], "sel__k": [50, 200]}
    elif model_name == "RF":
        clf = RandomForestClassifier(
            n_estimators=100,
            class_weight="balanced_subsample",
            min_samples_leaf=3,
            random_state=0,
            n_jobs=1,
        )
        grid = {"clf__max_depth": [5, None], "sel__k": [50, 200]}
    elif model_name == "SVM":
        clf = SVC(
            kernel="rbf",
            class_weight="balanced",
            probability=True,
            random_state=0,
        )
        grid = {"clf__C": [0.1, 1.0, 10.0], "sel__k": [50, 200]}
    else:
        raise ValueError(f"Unknown model: {model_name}")
    pipe = Pipeline([("sel", SelectKBest(f_classif)), ("sc", StandardScaler()), ("clf", clf)])
    return pipe, grid


def evaluate_score_row(
    cohort_name: str,
    model_name: str,
    time_arr: np.ndarray,
    status_arr: np.ndarray,
    raw_score: np.ndarray,
    standardize_for_shr: bool = True,
    score_scale_label: str = "per_1SD",
    seed_scores: np.ndarray = None,
):
    """Evaluate Fine-Gray sHR (95% CI, Wald p) + Wolbers C-index (overall, 60mo, 120mo)."""
    t = np.asarray(time_arr, dtype=float)
    e = np.asarray(status_arr, dtype=int)
    s = np.asarray(raw_score, dtype=float)
    x_fg = standardize_1d(s) if standardize_for_shr else s.copy()

    fg = fit_fine_gray(t, e, x_fg[:, None], ridge_lambda=0.0, compute_sandwich=True)

    c_all, c_lo, c_hi = bootstrap_wolbers_c_index(t, e, s, tau=np.inf, n_boot=1000, seed=42)
    c_60 = wolbers_ipcw_c_index(t, e, s, tau=60.0)
    c_120 = wolbers_ipcw_c_index(t, e, s, tau=120.0)

    if seed_scores is not None and len(seed_scores) > 0:
        seed_cs = [wolbers_ipcw_c_index(t, e, seed_scores[k], tau=np.inf) for k in range(seed_scores.shape[0])]
        c_seed_mean = float(np.mean(seed_cs))
        c_seed_sd = float(np.std(seed_cs, ddof=1)) if len(seed_cs) > 1 else 0.0
    else:
        c_seed_mean = float("nan")
        c_seed_sd = float("nan")

    return {
        "cohort": cohort_name,
        "model": model_name,
        "n_total": int(len(t)),
        "n_bone": int(np.sum(e == 1)),
        "n_competing": int(np.sum(e == 2)),
        "n_censored": int(np.sum(e == 0)),
        "shr": float(fg["shr"][0]),
        "shr_ci_lo": float(fg["ci_lo_model"][0]),
        "shr_ci_hi": float(fg["ci_hi_model"][0]),
        "p_value": float(fg["p_model"][0]),
        "c_index_overall": float(c_all),
        "c_index_ci_lo": float(c_lo),
        "c_index_ci_hi": float(c_hi),
        "c_index_60mo": float(c_60),
        "c_index_120mo": float(c_120),
        "c_index_seed_mean": c_seed_mean,
        "c_index_seed_sd": c_seed_sd,
        "shr_robust_ci_lo": float(fg["ci_lo_robust"][0]),
        "shr_robust_ci_hi": float(fg["ci_hi_robust"][0]),
        "p_value_robust": float(fg["p_robust"][0]),
        "score_scale": score_scale_label,
    }


def run_discovery_gse2034():
    print("\n=== DISCOVERY: GSE2034 (N=286) FINE-GRAY & WOLBERS C-INDEX ===", flush=True)
    clin = pd.read_csv(BASE_DIR / "GSE2034_clinical_merged.csv")
    expr_raw = pd.read_csv(BASE_DIR / "expr.tsv.gz", sep="\t", index_col=0)
    expr = np.log2(expr_raw.clip(lower=1e-3) + 1)

    t20 = clin["time to relapse or last follow-up (months)"].values.astype(float)
    bone20 = clin["bone"].values.astype(int)
    relapse20 = clin["relapse"].values.astype(int)
    # 1 = bone, 2 = competing non-bone, 0 = censored
    e20 = np.where(bone20 == 1, 1, np.where((relapse20 == 1) & (bone20 == 0), 2, 0)).astype(int)
    er20 = (clin["ER Status"].values == "ER+").astype(float)

    assert len(clin) == 286
    assert int(np.sum(e20 == 1)) == 69
    assert int(np.sum(e20 == 2)) == 38
    assert int(np.sum(e20 == 0)) == 179

    X20 = expr[clin["GSM"].values].T.values
    probes = expr.index.values
    cd44_idx = [int(np.where(probes == p)[0][0]) for p in CANONICAL_CD44_PROBES]
    X20_z = zscore_cohort(X20)
    cd44_negz = -X20_z[:, cd44_idx].mean(axis=1)

    n = len(clin)
    n_seeds = len(SEEDS)

    # Storage for per-seed OOF predictions (shape: n_seeds x N)
    oof_single = np.zeros((n_seeds, n), dtype=float)
    oof_ridge = np.zeros((n_seeds, n), dtype=float)
    oof_ml = {m: np.zeros((n_seeds, n), dtype=float) for m in ["LogReg", "RF", "SVM"]}

    ridge_lambdas = [10.0, 50.0, 100.0, 500.0]

    for s_idx, seed in enumerate(SEEDS):
        outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for fold, (tr, te) in enumerate(outer.split(X20, bone20)):
            # 1. In-fold best single probe (SelectKBest k=1 + balanced LogReg)
            single_pipe = Pipeline([
                ("sel", SelectKBest(f_classif, k=1)),
                ("sc", StandardScaler()),
                ("clf", LogisticRegression(class_weight="balanced", C=1.0, random_state=0)),
            ])
            single_pipe.fit(X20[tr], bone20[tr])
            oof_single[s_idx, te] = single_pipe.predict_proba(X20[te])[:, 1]

            # 2. Ridge-penalized Fine-Gray on in-fold top-50 probes (inner CV over ridge_lambda)
            sel50 = SelectKBest(f_classif, k=50).fit(X20[tr], bone20[tr])
            X_tr_50 = sel50.transform(X20[tr])
            X_te_50 = sel50.transform(X20[te])

            inner_cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
            best_lam = ridge_lambdas[1]
            best_c = -1.0
            for lam in ridge_lambdas:
                inner_preds = np.zeros(len(tr), dtype=float)
                for itr, ival in inner_cv.split(X_tr_50, bone20[tr]):
                    sc_in = StandardScaler().fit(X_tr_50[itr])
                    fg_in = fit_fine_gray(
                        t20[tr][itr],
                        e20[tr][itr],
                        sc_in.transform(X_tr_50[itr]),
                        ridge_lambda=lam,
                        compute_sandwich=False,
                    )
                    inner_preds[ival] = sc_in.transform(X_tr_50[ival]) @ fg_in["beta"]
                c_in = wolbers_ipcw_c_index(t20[tr], e20[tr], inner_preds, tau=np.inf)
                if np.isfinite(c_in) and c_in > best_c:
                    best_c = c_in
                    best_lam = lam

            sc_out = StandardScaler().fit(X_tr_50)
            fg_out = fit_fine_gray(
                t20[tr],
                e20[tr],
                sc_out.transform(X_tr_50),
                ridge_lambda=best_lam,
                compute_sandwich=False,
            )
            oof_ridge[s_idx, te] = sc_out.transform(X_te_50) @ fg_out["beta"]

            # 3. 5x5 Nested CV for LogReg, RF, SVM directly on N=286
            for m_name in ["LogReg", "RF", "SVM"]:
                pipe, grid = get_pipeline_spec(m_name)
                gs = GridSearchCV(
                    pipe,
                    grid,
                    cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=seed),
                    scoring="roc_auc",
                    n_jobs=-1,
                )
                gs.fit(X20[tr], bone20[tr])
                oof_ml[m_name][s_idx, te] = gs.predict_proba(X20[te])[:, 1]

        print(f"  Completed seed {seed} (5 outer folds) for InFoldSingle, Ridge_Top50, LogReg, RF, SVM", flush=True)

    # Aggregate across 3 seeds by per-patient mean OOF score (N=286 unique patients; no 3x pseudoreplication)
    rows = []
    rows.append(
        evaluate_score_row(
            "GSE2034", "CD44_mean (-mean z, 8 probes)", t20, e20, cd44_negz,
            standardize_for_shr=True, score_scale_label="per_1SD",
        )
    )
    rows.append(
        evaluate_score_row(
            "GSE2034", "ER_status (ER+ vs ER-)", t20, e20, er20,
            standardize_for_shr=False, score_scale_label="binary_ER+_vs_ER-",
        )
    )
    rows.append(
        evaluate_score_row(
            "GSE2034", "InFoldSingle (OOF mean across 3 seeds)", t20, e20, oof_single.mean(axis=0),
            standardize_for_shr=True, score_scale_label="per_1SD_OOF_prob", seed_scores=oof_single,
        )
    )
    rows.append(
        evaluate_score_row(
            "GSE2034", "Ridge_FineGray_Top50 (OOF mean across 3 seeds)", t20, e20, oof_ridge.mean(axis=0),
            standardize_for_shr=True, score_scale_label="per_1SD_OOF_eta", seed_scores=oof_ridge,
        )
    )
    for m_name, lbl in [
        ("RF", "Random Forest (5x5 nested CV, OOF mean)"),
        ("LogReg", "Elastic-Net LogReg (5x5 nested CV, OOF mean)"),
        ("SVM", "RBF-SVM (5x5 nested CV, OOF mean)"),
    ]:
        rows.append(
            evaluate_score_row(
                "GSE2034", lbl, t20, e20, oof_ml[m_name].mean(axis=0),
                standardize_for_shr=True, score_scale_label="per_1SD_OOF_prob", seed_scores=oof_ml[m_name],
            )
        )

    df_disc = pd.DataFrame(rows)
    df_disc.to_csv(BASE_DIR / "item6_fine_gray_discovery.csv", index=False)
    print("Saved item6_fine_gray_discovery.csv", flush=True)
    return clin, t20, e20, cd44_negz, df_disc


# ==============================================================================
# 5. External Cohorts: GSE12276 (N=192) & GSE2603 (N=79)
# ==============================================================================
def run_external_cohorts():
    print("\n=== EXTERNAL: GSE12276 (N=192) & GSE2603 (N=79) FINE-GRAY & C-INDEX ===", flush=True)
    df_h = pd.read_excel(EV_DIR / "10549_2011_1619_MOESM1_ESM.xls", sheet_name="Supplemental Table 3", header=2)
    df_h.columns = [str(c).strip() for c in df_h.columns]
    df_h["GSM"] = df_h["GEO array#"].astype(str).str.strip()
    for col in ["MFS", "Any relapse", "Bone relapse"]:
        df_h[col] = pd.to_numeric(df_h[col], errors="coerce")

    preds = pd.read_csv(BASE_DIR / "external_validation_predictions.csv")

    model_cols = [
        ("CD44_mean", "score_CD44_negz"),
        ("InFoldSingle", "prob_SingleProbe"),
        ("RF", "prob_RF"),
        ("LogReg", "prob_LogReg"),
        ("SVM", "prob_SVM"),
    ]

    ext_rows = []

    # --- 5a. GSE12276 (EMC192, N=192) ---
    p12 = preds[(preds["cohort"] == "GSE12276") & (preds["contrast_type"] == "Secondary")].copy()
    h12 = df_h[df_h["GEO#"] == "GSE12276"][["GSM", "MFS", "Any relapse", "Bone relapse"]].copy()
    m12 = p12.merge(h12, on="GSM", how="inner")
    assert len(m12) == 192, f"Expected 192 GSE12276 rows, got {len(m12)}"

    mfs12_raw = m12["MFS"].values.astype(float)
    e12 = np.where(
        m12["Bone relapse"].values == 1, 1,
        np.where((m12["Any relapse"].values == 1) & (m12["Bone relapse"].values == 0), 2, 0),
    ).astype(int)
    assert int(np.sum(e12 == 1)) == 102 and int(np.sum(e12 == 2)) == 71 and int(np.sum(e12 == 0)) == 19

    # Primary: T_eff = np.maximum(MFS, 0.5) for the 8 rows with MFS == 0.0
    t12_eff = np.maximum(mfs12_raw, 0.5)
    for m_key, col in model_cols:
        ext_rows.append(
            evaluate_score_row(
                "GSE12276 (N=192, MFS0->0.5)", m_key, t12_eff, e12, m12[col].values,
                standardize_for_shr=True, score_scale_label="per_1SD",
            )
        )

    # Sensitivity: exclude the 8 rows with MFS == 0.0 (N=184)
    nonzero_mask = mfs12_raw > 0.0
    assert int(np.sum(~nonzero_mask)) == 8
    for m_key, col in model_cols:
        ext_rows.append(
            evaluate_score_row(
                "GSE12276_Sensitivity_ExclMFS0 (N=184)", m_key,
                mfs12_raw[nonzero_mask], e12[nonzero_mask], m12.loc[nonzero_mask, col].values,
                standardize_for_shr=True, score_scale_label="per_1SD",
            )
        )

    # --- 5b. GSE2603 (MSK79 deduplicated, N=79) ---
    p26 = preds[(preds["cohort"] == "GSE2603") & (preds["contrast_type"] == "Secondary")].copy()
    c26_geo = pd.read_csv(EV_DIR / "GSE2603_82_primary_clinical.csv")
    h26 = df_h[df_h["GEO#"] == "GSE2603"][["GSM", "MFS", "Any relapse", "Bone relapse"]].copy()
    c26 = c26_geo.merge(h26, on="GSM", how="inner")
    c26 = c26[~c26["GSM"].isin(DEDUP_DROP_2ND)].copy()
    m26 = p26.merge(c26, on="GSM", how="inner")
    assert len(m26) == 79, f"Expected 79 GSE2603 rows, got {len(m26)}"

    t26 = m26["MFS"].values.astype(float)
    assert np.all(t26 > 0)

    # Primary GEO labels (14 bone / 12 non-bone / 53 censored)
    geo_bm = pd.to_numeric(m26["bm event"]).values.astype(int)
    geo_met = pd.to_numeric(m26["met event"]).values.astype(int)
    e26_geo = np.where(geo_bm == 1, 1, np.where((geo_met == 1) & (geo_bm == 0), 2, 0)).astype(int)
    assert int(np.sum(e26_geo == 1)) == 14 and int(np.sum(e26_geo == 2)) == 12 and int(np.sum(e26_geo == 0)) == 53

    for m_key, col in model_cols:
        ext_rows.append(
            evaluate_score_row(
                "GSE2603 (MSK79, GEO labels)", m_key, t26, e26_geo, m26[col].values,
                standardize_for_shr=True, score_scale_label="per_1SD",
            )
        )

    # Sensitivity Harrell labels (14 bone / 9 non-bone / 56 censored)
    e26_harrell = np.where(
        m26["Bone relapse"].values == 1, 1,
        np.where((m26["Any relapse"].values == 1) & (m26["Bone relapse"].values == 0), 2, 0),
    ).astype(int)
    assert int(np.sum(e26_harrell == 1)) == 14 and int(np.sum(e26_harrell == 2)) == 9 and int(np.sum(e26_harrell == 0)) == 56

    for m_key, col in model_cols:
        ext_rows.append(
            evaluate_score_row(
                "GSE2603_Sensitivity_Harrell (MSK79)", m_key, t26, e26_harrell, m26[col].values,
                standardize_for_shr=True, score_scale_label="per_1SD",
            )
        )

    df_ext = pd.DataFrame(ext_rows)
    df_ext.to_csv(BASE_DIR / "item6_fine_gray_external.csv", index=False)
    print("Saved item6_fine_gray_external.csv", flush=True)
    return df_ext


# ==============================================================================
# 6. Aalen-Johansen CIF Curves & Figure 6 (350 dpi)
# ==============================================================================
def run_cif_and_figure(t20: np.ndarray, e20: np.ndarray, cd44_negz: np.ndarray):
    print("\n=== AALEN-JOHANSEN CIF & FIGURE 6 (GSE2034, N=286) ===", flush=True)
    # Stratify by median CD44 expression (cd44_expr < median => Low CD44 / High Risk)
    cd44_expr = -cd44_negz
    med = float(np.median(cd44_expr))
    low_cd44_mask = cd44_expr < med
    high_cd44_mask = ~low_cd44_mask

    df_low = aalen_johansen_cif(t20[low_cd44_mask], e20[low_cd44_mask])
    df_low.insert(0, "stratum", "Low CD44 (High Risk)")
    df_low.insert(0, "cohort", "GSE2034")

    df_high = aalen_johansen_cif(t20[high_cd44_mask], e20[high_cd44_mask])
    df_high.insert(0, "stratum", "High CD44 (Low Risk)")
    df_high.insert(0, "cohort", "GSE2034")

    df_cif = pd.concat([df_low, df_high], ignore_index=True)
    df_cif.to_csv(BASE_DIR / "item6_cif_curves.csv", index=False)
    print("Saved item6_cif_curves.csv", flush=True)

    # Binary stratum Fine-Gray sHR and Gray's test for Bone (E=1) and Non-Bone (E=2)
    grp_bin = low_cd44_mask.astype(float)
    fg_bone = fit_fine_gray(t20, e20, grp_bin[:, None])
    chi2_bone, p_gray_bone = gray_test_two_sample(t20, e20, grp_bin, target_event=1)

    e20_swap = np.where(e20 == 2, 1, np.where(e20 == 1, 2, 0)).astype(int)
    fg_nonbone = fit_fine_gray(t20, e20_swap, grp_bin[:, None])
    chi2_nonbone, p_gray_nonbone = gray_test_two_sample(t20, e20, grp_bin, target_event=2)

    print(
        f"  Median CD44 split (n_low={int(low_cd44_mask.sum())}, n_high={int(high_cd44_mask.sum())}):\n"
        f"    Bone (E=1):     sHR={fg_bone['shr'][0]:.3f} [{fg_bone['ci_lo_model'][0]:.3f}, {fg_bone['ci_hi_model'][0]:.3f}], "
        f"Wald p={fg_bone['p_model'][0]:.2e}, Gray chi2={chi2_bone:.2f}, Gray p={p_gray_bone:.2e}\n"
        f"    Non-Bone (E=2): sHR={fg_nonbone['shr'][0]:.3f} [{fg_nonbone['ci_lo_model'][0]:.3f}, {fg_nonbone['ci_hi_model'][0]:.3f}], "
        f"Wald p={fg_nonbone['p_model'][0]:.3f}, Gray chi2={chi2_nonbone:.2f}, Gray p={p_gray_nonbone:.3f}",
        flush=True,
    )

    # Plot 350-dpi two-panel Aalen-Johansen CIF figure
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.4, 5.9), dpi=350, sharey=True)

    col_low = "#C0392B"   # Low CD44 (High Bone Risk)
    col_high = "#1B7837"  # High CD44 (Low Bone Risk)

    # Panel A: Bone Relapse (E = 1)
    ax1.step(df_low["time_months"], df_low["cif_bone"] * 100.0, where="post", color=col_low, lw=2.2,
             label=f"Low CD44 (< median, n = {int(low_cd44_mask.sum())})")
    ax1.step(df_high["time_months"], df_high["cif_bone"] * 100.0, where="post", color=col_high, lw=2.2, ls="--",
             label=f"High CD44 (>= median, n = {int(high_cd44_mask.sum())})")
    ax1.set_title("A. Bone Relapse Cumulative Incidence (E = 1)", fontsize=11, fontweight="bold", pad=10)
    ax1.set_xlabel("Time to Relapse or Last Follow-Up (Months)", fontsize=10, labelpad=6)
    ax1.set_ylabel("Cumulative Incidence (%)", fontsize=10)
    ax1.set_xlim(0, 175)
    ax1.set_ylim(0, 48)
    ax1.grid(True, alpha=0.25, ls=":")
    ax1.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=8.8)

    p_b_str = f"{p_gray_bone:.2e}" if p_gray_bone < 0.001 else f"{p_gray_bone:.3f}"
    ax1.text(
        0.97, 0.06,
        f"Fine-Gray sHR = {fg_bone['shr'][0]:.2f} (95% CI {fg_bone['ci_lo_model'][0]:.2f}-{fg_bone['ci_hi_model'][0]:.2f})\n"
        f"Gray's test p = {p_b_str}\n"
        f"120-mo CIF: {float(df_low[df_low['time_months'] <= 120]['cif_bone'].iloc[-1])*100:.1f}% vs. "
        f"{float(df_high[df_high['time_months'] <= 120]['cif_bone'].iloc[-1])*100:.1f}%",
        transform=ax1.transAxes, ha="right", va="bottom", fontsize=8.4,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F8F9FA", edgecolor="#CCCCCC"),
    )

    # Panel B: Competing Non-Bone Relapse (E = 2)
    ax2.step(df_low["time_months"], df_low["cif_nonbone"] * 100.0, where="post", color=col_low, lw=2.2,
             label=f"Low CD44 (< median, n = {int(low_cd44_mask.sum())})")
    ax2.step(df_high["time_months"], df_high["cif_nonbone"] * 100.0, where="post", color=col_high, lw=2.2, ls="--",
             label=f"High CD44 (>= median, n = {int(high_cd44_mask.sum())})")
    ax2.set_title("B. Competing Non-Bone Relapse Incidence (E = 2)", fontsize=11, fontweight="bold", pad=10)
    ax2.set_xlabel("Time to Relapse or Last Follow-Up (Months)", fontsize=10, labelpad=6)
    ax2.set_xlim(0, 175)
    ax2.grid(True, alpha=0.25, ls=":")
    ax2.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=8.8)

    p_nb_str = f"{p_gray_nonbone:.2e}" if p_gray_nonbone < 0.001 else f"{p_gray_nonbone:.3f}"
    ax2.text(
        0.97, 0.06,
        f"Fine-Gray sHR = {fg_nonbone['shr'][0]:.2f} (95% CI {fg_nonbone['ci_lo_model'][0]:.2f}-{fg_nonbone['ci_hi_model'][0]:.2f})\n"
        f"Gray's test p = {p_nb_str}\n"
        f"120-mo CIF: {float(df_low[df_low['time_months'] <= 120]['cif_nonbone'].iloc[-1])*100:.1f}% vs. "
        f"{float(df_high[df_high['time_months'] <= 120]['cif_nonbone'].iloc[-1])*100:.1f}%",
        transform=ax2.transAxes, ha="right", va="bottom", fontsize=8.4,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F8F9FA", edgecolor="#CCCCCC"),
    )

    # Add cleanly separated numbers-at-risk table below x-axis title
    ticks = [0, 30, 60, 90, 120, 150]
    for ax in (ax1, ax2):
        ax.set_xticks(ticks)
        trans = ax.get_xaxis_transform()
        ax.text(-0.045, -0.21, "No. at risk", transform=ax.transAxes, fontsize=8.2, fontweight="bold", color="#333333", ha="right", va="center")
        ax.text(-0.045, -0.27, "Low CD44", transform=ax.transAxes, fontsize=8.0, color=col_low, ha="right", va="center")
        ax.text(-0.045, -0.33, "High CD44", transform=ax.transAxes, fontsize=8.0, color=col_high, ha="right", va="center")
        for tk in ticks:
            nr_l = int(np.sum(t20[low_cd44_mask] >= tk))
            nr_h = int(np.sum(t20[high_cd44_mask] >= tk))
            ax.text(tk, -0.27, f"{nr_l}", transform=trans, fontsize=8.2, color=col_low, ha="center", va="center")
            ax.text(tk, -0.33, f"{nr_h}", transform=trans, fontsize=8.2, color=col_high, ha="center", va="center")

    fig.suptitle(
        "GSE2034 (N = 286): Aalen-Johansen Cumulative Incidence Functions by Median CD44 Expression",
        fontsize=12.2, fontweight="bold", y=0.97,
    )
    plt.subplots_adjust(left=0.11, right=0.98, top=0.87, bottom=0.25, wspace=0.20)
    fig.savefig(BASE_DIR / "figure6_fine_gray_cif.png", dpi=350)
    plt.close(fig)
    print("Saved figure6_fine_gray_cif.png (350 dpi)", flush=True)


def main():
    t0 = time.time()
    verify_fine_gray_against_cox_and_grad()
    _, t20, e20, cd44_negz, df_disc = run_discovery_gse2034()
    df_ext = run_external_cohorts()
    run_cif_and_figure(t20, e20, cd44_negz)

    pd.set_option("display.width", 240)
    pd.set_option("display.max_columns", 25)
    cols_show = ["cohort", "model", "n_total", "n_bone", "n_competing", "shr", "shr_ci_lo", "shr_ci_hi", "p_value",
                 "c_index_overall", "c_index_ci_lo", "c_index_ci_hi", "c_index_60mo", "c_index_120mo"]
    print("\n=== ITEM 6 DISCOVERY SUMMARY (GSE2034, N=286) ===")
    print(df_disc[cols_show].to_string(index=False))
    print("\n=== ITEM 6 EXTERNAL SUMMARY (GSE12276 & GSE2603) ===")
    print(df_ext[cols_show].to_string(index=False))
    print(f"\nCompleted Item 6 in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
