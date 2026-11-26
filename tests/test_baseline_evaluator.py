"""Tests for deterministic comparators, stats, PNG legibility, and zero synthetic fallback."""
from __future__ import annotations

from pathlib import Path
import pytest

from astg_codebench.baselines.llm_evaluator import (
    clopper_pearson_ci95,
    evaluate_live_api,
    exact_mcnemar_pvalue,
    holm_bonferroni,
    run_deterministic_baselines,
    run_epsilon_sweep,
)
from astg_codebench.generator import build_benchmark_suite
from astg_codebench.render import render_blind_png


def test_deterministic_baselines_and_statistical_tests():
    cases, truths = build_benchmark_suite()
    summaries = run_deterministic_baselines(cases, truths)
    assert len(summaries) == 3

    astg, direct2v, heuristic = summaries
    # ASTG Typed IR + K3 matches independent analytic truth with 0 life-safety FN & 100% INDET accuracy
    assert astg.metrics.paired_accuracy == 1.0
    assert astg.metrics.life_safety_fn == 0
    assert astg.metrics.indeterminate_accuracy == 1.0

    # Two-valued direct geometry misses missing-metadata INDETERMINATE and Type A 52" push traps
    assert direct2v.metrics.indeterminate_accuracy == 0.0
    assert direct2v.metrics.paired_accuracy < 1.0

    # Disclosed scalar AABB/hop heuristic collapses on pilaster pinches, door swings, L-corridors & maneuvering
    assert heuristic.metrics.life_safety_fn > 0
    assert heuristic.metrics.f1 < 0.80

    p_vals = [exact_mcnemar_pvalue(astg.predictions, s.predictions) for s in (direct2v, heuristic)]
    adj = holm_bonferroni(p_vals)
    assert all(p < 0.01 for p in adj)

    lo, hi = clopper_pearson_ci95(0, 40)
    assert lo == 0.0 and 0.08 < hi < 0.10


def test_epsilon_sweep_maintains_zero_selective_life_safety_fn():
    cases, truths = build_benchmark_suite()
    rows = run_epsilon_sweep(cases, truths)
    assert len(rows) == 4
    assert rows[0]["abstention_rate"] == 0.0
    assert rows[-1]["abstention_rate"] > 0.0
    assert all(r["selective_life_safety_fn"] == 0 for r in rows)


def test_live_api_refuses_synthetic_fallback_without_key(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    cases, truths = build_benchmark_suite()
    with pytest.raises(RuntimeError, match="NEVER falls back to synthetic"):
        evaluate_live_api(cases[:1], truths[:1], "gpt-4.1", "json", tmp_path / "run.jsonl", api_key="")


def test_blind_png_rendering_preserves_half_inch_legibility(tmp_path: Path):
    cases, _ = build_benchmark_suite()
    # Test one case from each of the 3 families (including a long L-corridor needing inset zoom)
    samples = [cases[0], cases[40], cases[80]]
    for c in samples:
        stats = render_blind_png(c, tmp_path / f"{c.case_id}.png")
        assert stats["legible_half_inch"] is True, f"PNG illegible for {c.case_id}: {stats}"
