# `microarray-leakage-audit` (`leakage_audit`)

Reusable leakage-free nested cross-validation, parsimonious single-gene baseline, cross-seed feature stability, and Gaussian-noise leakage audit package accompanying:

> **Information leakage, selection bias, and parsimonious baselines in microarray-based breast cancer bone metastasis prediction**  
> Vishwas Khandelwal, Parneeta Chaudhary

---

## Installation

### From GitHub
```bash
pip install git+https://github.com/vishukh767/bone-relapse-gse2034.git
```

### From a local clone
```bash
# Standard install
pip install .

# Editable / development install
pip install -e .
```

*(If installing offline in an isolated environment without build-dependency network access, add `--no-build-isolation`.)*

---

## Single-Command CLI Quickstart (GSE2034)

```bash
leakage-audit \
  --expr expr.tsv.gz \
  --clinical GSE2034_clinical_merged.csv \
  --sample-col GSM \
  --label-col bone \
  --exclude-query "relapse == 1 and bone == 0" \
  --out-dir audit_outputs
```

*(For a quick CI/smoke run, add `--fast`.)*

---

## What One Command Runs

1. **Repeated Nested CV (`LogReg`, `RF`, `SVM`)**: `SelectKBest(f_classif)` + `StandardScaler` + classifier locked strictly inside inner/outer stratified CV folds, reporting per-fold ROC-AUC, pooled out-of-fold AUC with DeLong 95% CI, balanced accuracy, sensitivity, specificity, and F1 (`audit_nested_cv_summary.csv`).
2. **Unbiased In-Fold Single-Gene Baseline & Nadeau–Bengio Corrected $t$-Tests**: Fits `SelectKBest(f_classif, k=1)` + balanced logistic regression strictly inside each training fold and compares all multivariate models against the single-gene baseline via Nadeau & Bengio (2003) corrected resampled $t$-tests (`audit_baseline_comparison.csv`).
3. **Cross-Seed RF Permutation Importance & Jaccard Stability ($J$)**: Computes held-out permutation importance across random seeds (`42`, `123`, `456`), ranks top-$K$ features per seed, and computes pairwise Jaccard similarity $J = |A \cap B| / |A \cup B|$ (`audit_feature_stability.csv`).
4. **Gaussian-Noise $N(0, 1)$ Leakage Benchmark**: Compares strict in-fold feature screening against global pre-selection (`k = noise_k`) on pure Gaussian noise matching the dataset dimensions and labels (`audit_noise_leakage.csv`).
5. **Structured Reports**: `audit_report.json` and `audit_summary.md`.

---

## CLI Options

| Flag | Default | Description |
|---|---|---|
| `--expr` | *(required)* | Expression matrix (`.tsv`, `.tsv.gz`, `.csv`, `.csv.gz`); auto-orients probes × samples vs. samples × probes against clinical IDs |
| `--clinical` | *(required)* | Clinical metadata table (`.csv`, `.csv.gz`, `.tsv`, `.tsv.gz`) |
| `--sample-col` | `GSM` | Column in clinical table with sample identifiers |
| `--label-col` | `bone` | Binary outcome column (`0`/`1`, or specify `--positive-label`) |
| `--exclude-query` | `None` | Optional pandas filter query of samples to exclude (e.g. `"relapse == 1 and bone == 0"`) |
| `--log2` | `auto` | `auto` (apply $\log_2(\max(x, 10^{-3}) + 1)$ if $\max > 50$), `always`, or `never` |
| `--seeds` | `42 123 456` | Random seeds for repeated outer CV |
| `--outer-folds` | `5` | Number of outer stratified CV folds |
| `--inner-folds` | `5` | Number of inner stratified CV folds |
| `--k-grid` | `50 200` | Candidate `SelectKBest` feature counts tuned in inner CV |
| `--top-k-stability` | `20` | Top-$K$ features per seed for RF permutation Jaccard stability |
| `--noise-draws` | `3` | Independent $N(0, 1)$ Gaussian noise matrices evaluated |
| `--noise-k` | `50` | Number of features screened in the Gaussian-noise leakage test |
| `--fast` | `False` | Lightweight mode (fewer seeds/folds, 1 noise draw, single `k`) for fast smoke runs |
| `--out-dir` | `audit_outputs` | Output directory for the 6 audit artifacts |

---

## Python API

```python
from leakage_audit import AuditConfig, run_full_audit

config = AuditConfig(
    expr_path="expr.tsv.gz",
    clinical_path="GSE2034_clinical_merged.csv",
    sample_col="GSM",
    label_col="bone",
    exclude_query="relapse == 1 and bone == 0",
    out_dir="audit_outputs",
)
report = run_full_audit(config)
print(report["feature_stability"]["mean_jaccard"])
```

---

## Verified GSE2034 Example Output Summary

Running the documented command on GSE2034 (`expr.tsv.gz` + `GSE2034_clinical_merged.csv`, `N = 248`, `69` bone relapses vs. `179` relapse-free controls, `p = 22,283` probes, auto-detected `features_x_samples` orientation, `log2=True`) writes all six output files (`audit_nested_cv_summary.csv`, `audit_baseline_comparison.csv`, `audit_feature_stability.csv`, `audit_noise_leakage.csv`, `audit_report.json`, `audit_summary.md`) with the following verified results:

### 1. Leakage-Free 5×5 Repeated Nested CV & In-Fold Single-Probe Baseline (15 outer splits)

| Model | Fold ROC-AUC (mean ± SD) | Pooled OOF AUC (95% DeLong CI) | Balanced Acc. |
|---|---:|---:|---:|
| **Random Forest (`RF`)** | `0.695 ± 0.062` | `0.692 (0.652–0.732)` | `0.585 ± 0.058` |
| **Elastic-Net (`LogReg`)** | `0.680 ± 0.035` | `0.677 (0.635–0.719)` | `0.601 ± 0.053` |
| **RBF-SVM (`SVM`)** | `0.665 ± 0.044` | `0.659 (0.616–0.702)` | `0.590 ± 0.048` |
| **In-Fold Single Probe (`SelectKBest(k=1)`)** | `0.627 ± 0.093` | `N/A` | `0.589 ± 0.076` |

- Most frequently selected in-fold single probes: `209835_x_at` (`7/15` folds, *CD44*) and `212014_x_at` (`2/15` folds, *CD44*).
- Nadeau–Bengio corrected resampled $t$-tests ($df = 14$, mean $n_{\text{train}} = 198.4$, $n_{\text{test}} = 49.6$):
  - `RF` vs. `InFoldSingle`: $\Delta = +0.0681$, `t = 1.201, p = 0.250` (not significant)
  - `LogReg` vs. `InFoldSingle`: $\Delta = +0.0536$, `t = 0.963, p = 0.352` (not significant)
  - `SVM` vs. `InFoldSingle`: $\Delta = +0.0384$, `t = 0.671, p = 0.513` (not significant)

### 2. Cross-Seed Top-20 RF Permutation Stability (`seeds = 42, 123, 456`)

- **Mean pairwise Jaccard similarity:** `0.083` (mean overlap `3.0/20`)
- Pairwise overlaps: Seed `42` vs `123` = `2/20` (`J = 0.053`), Seed `42` vs `456` = `2/20` (`J = 0.053`), Seed `123` vs `456` = `5/20` (`J = 0.143`).

### 3. Gaussian-Noise $N(0, 1)$ Leakage Benchmark (`k = 50`, `3` draws, `15` folds)

| Protocol | LogReg ROC-AUC | RF ROC-AUC | SVM ROC-AUC |
|---|---:|---:|---:|
| **Strict in-fold screening** | `0.519 ± 0.086` | `0.481 ± 0.096` | `0.512 ± 0.095` |
| **Global pre-selection (leaky)** | `0.957 ± 0.030` (`+0.439`) | `0.932 ± 0.030` (`+0.452`) | `0.987 ± 0.013` (`+0.475`) |
