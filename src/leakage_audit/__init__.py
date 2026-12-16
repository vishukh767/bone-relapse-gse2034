"""Reusable leakage, baseline, stability, and noise-inflation audit package."""

from .core import AuditConfig, load_expression_and_clinical, run_full_audit
from .stats import (
    delong_roc_auc_ci,
    jaccard_similarity,
    nadeau_bengio_ttest,
    phipson_smyth_p,
)

__all__ = [
    "AuditConfig",
    "load_expression_and_clinical",
    "run_full_audit",
    "delong_roc_auc_ci",
    "jaccard_similarity",
    "nadeau_bengio_ttest",
    "phipson_smyth_p",
]

__version__ = "0.1.0"
