"""Dataset loading and deterministic offline verification helpers."""
from __future__ import annotations

import json
from pathlib import Path

from astg_codebench.baselines.llm_evaluator import (
    EvaluationSummary,
    exact_mcnemar_pvalue,
    format_markdown_table,
    holm_bonferroni,
    run_deterministic_baselines,
    run_epsilon_sweep,
)
from astg_codebench.schemas.layout import GroundTruthRecord, LayoutTestCase


def load_suite(data_root: Path) -> tuple[list[LayoutTestCase], list[GroundTruthRecord]]:
    """Load blind cases and independent out-of-band ground-truth records."""
    gt_raw = json.loads((data_root / "ground_truth.json").read_text(encoding="utf-8"))
    truths = [GroundTruthRecord.model_validate(item) for item in gt_raw]
    cases_dir = data_root / "cases"
    cases = [
        LayoutTestCase.model_validate(json.loads((cases_dir / f"{g.case_id}.json").read_text(encoding="utf-8")))
        for g in truths
    ]
    return cases, truths


def evaluate_deterministic_suite(data_root: Path) -> dict:
    """Run all deterministic offline comparators, exact McNemar tests, and epsilon sweep."""
    cases, truths = load_suite(data_root)
    summaries: list[EvaluationSummary] = run_deterministic_baselines(cases, truths)
    astg = summaries[0]
    raw_p = [exact_mcnemar_pvalue(astg.predictions, other.predictions) for other in summaries[1:]]
    adj_p = holm_bonferroni(raw_p)
    eps_sweep = run_epsilon_sweep(cases, truths)
    return {
        "summaries": summaries,
        "markdown": format_markdown_table(summaries),
        "mcnemar_vs_astg": [
            {"comparator": summaries[i + 1].method, "p_raw": raw_p[i], "p_holm": adj_p[i]}
            for i in range(len(raw_p))
        ],
        "epsilon_sweep": eps_sweep,
    }
