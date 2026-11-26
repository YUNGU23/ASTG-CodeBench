"""Deterministic offline comparators and zero-fallback live API evaluators."""
from __future__ import annotations

from .llm_evaluator import (
    CasePrediction,
    EvaluationSummary,
    clopper_pearson_ci95,
    evaluate_live_api,
    exact_mcnemar_pvalue,
    format_markdown_table,
    holm_bonferroni,
    run_deterministic_baselines,
    run_epsilon_sweep,
)

__all__ = [
    "CasePrediction",
    "EvaluationSummary",
    "clopper_pearson_ci95",
    "evaluate_live_api",
    "exact_mcnemar_pvalue",
    "format_markdown_table",
    "holm_bonferroni",
    "run_deterministic_baselines",
    "run_epsilon_sweep",
]
