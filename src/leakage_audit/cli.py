"""Command-line interface for microarray-leakage-audit."""

from __future__ import annotations

import argparse
from typing import Sequence

from .core import AuditConfig, run_full_audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="leakage-audit",
        description=(
            "Run leakage-free repeated nested CV, unbiased single-gene baseline & "
            "Nadeau-Bengio t-tests, cross-seed RF Jaccard stability, and Gaussian-noise "
            "leakage testing on an expression matrix."
        ),
    )
    parser.add_argument(
        "--expr",
        required=True,
        help="Path to expression matrix (.tsv, .tsv.gz, .csv, or .csv.gz).",
    )
    parser.add_argument(
        "--clinical",
        required=True,
        help="Path to clinical metadata table (.csv, .csv.gz, .tsv, or .tsv.gz).",
    )
    parser.add_argument(
        "--sample-col",
        default="GSM",
        help="Column in clinical table containing sample IDs (default: GSM).",
    )
    parser.add_argument(
        "--label-col",
        default="bone",
        help="Column in clinical table containing binary outcome labels (default: bone).",
    )
    parser.add_argument(
        "--positive-label",
        default="1",
        help="Value in --label-col representing the positive class if not 0/1 (default: 1).",
    )
    parser.add_argument(
        "--exclude-query",
        default=None,
        help='Optional pandas query of rows to exclude, e.g. "relapse == 1 and bone == 0".',
    )
    parser.add_argument(
        "--log2",
        choices=["auto", "always", "never"],
        default="auto",
        help="Apply log2(clip(1e-3)+1) transform: auto (if max > 50), always, or never (default: auto).",
    )
    parser.add_argument(
        "--seeds",
        nargs="+",
        type=int,
        default=[42, 123, 456],
        help="Random seeds for repeated outer CV (default: 42 123 456).",
    )
    parser.add_argument(
        "--outer-folds",
        type=int,
        default=5,
        help="Number of outer stratified CV folds (default: 5).",
    )
    parser.add_argument(
        "--inner-folds",
        type=int,
        default=5,
        help="Number of inner stratified CV folds (default: 5).",
    )
    parser.add_argument(
        "--k-grid",
        nargs="+",
        type=int,
        default=[50, 200],
        help="Candidate SelectKBest feature counts for inner-CV grid search (default: 50 200).",
    )
    parser.add_argument(
        "--top-k-stability",
        type=int,
        default=20,
        help="Top-K features per seed for RF permutation Jaccard stability (default: 20).",
    )
    parser.add_argument(
        "--noise-draws",
        type=int,
        default=3,
        help="Number of independent N(0,1) Gaussian noise draws (default: 3).",
    )
    parser.add_argument(
        "--noise-k",
        type=int,
        default=50,
        help="Number of features selected in Gaussian-noise leakage test (default: 50).",
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Lightweight mode (fewer seeds/folds, 1 noise draw, single k) for quick smoke runs.",
    )
    parser.add_argument(
        "--out-dir",
        default="audit_outputs",
        help="Output directory for CSV, JSON, and Markdown audit reports (default: audit_outputs).",
    )
    parser.add_argument(
        "--n-jobs",
        type=int,
        default=-1,
        help="Parallel worker count for GridSearchCV (default: -1).",
    )
    return parser


def _parse_positive_label(val: str) -> int | str:
    try:
        return int(val)
    except ValueError:
        return val


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    config = AuditConfig(
        expr_path=args.expr,
        clinical_path=args.clinical,
        sample_col=args.sample_col,
        label_col=args.label_col,
        positive_label=_parse_positive_label(args.positive_label),
        exclude_query=args.exclude_query,
        log2=args.log2,
        seeds=tuple(args.seeds),
        outer_folds=args.outer_folds,
        inner_folds=args.inner_folds,
        k_grid=tuple(args.k_grid),
        top_k_stability=args.top_k_stability,
        noise_draws=args.noise_draws,
        noise_k=args.noise_k,
        fast=args.fast,
        out_dir=args.out_dir,
        n_jobs=args.n_jobs,
    )
    report = run_full_audit(config)

    ds = report["dataset"]
    print(
        f"[leakage-audit] Dataset: N={ds['n_samples']} "
        f"({ds['n_positive']} pos / {ds['n_negative']} neg), p={ds['n_features']} "
        f"({ds['orientation_detected']}, log2={ds['log2_applied']})"
    )
    for row in report["nested_cv"]["summary"]:
        print(f"  {row['model']:12s} | Fold AUC: {row['auc_str']} | Pooled OOF: {row['pooled_oof_auc_ci_str']}")
    print(
        f"  Top-{report['feature_stability']['top_k']} RF Jaccard stability: "
        f"{report['feature_stability']['mean_jaccard']}"
    )
    print(f"[leakage-audit] Outputs written to: {report['config']['out_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
