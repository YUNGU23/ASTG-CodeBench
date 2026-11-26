"""Tests for exact 2D geometry operators, statutory rules, and Strong-Kleene K3 soundness."""
from __future__ import annotations

from astg_codebench.engine.oracle import audit
from astg_codebench.generator import build_benchmark_suite
from astg_codebench.schemas.layout import RuleFamily, Verdict


def test_verifier_determinism_and_100pct_agreement_with_independent_analytic_truth():
    cases, truths = build_benchmark_suite()
    truth_map = {g.case_id: g for g in truths}

    mismatches = []
    for c in cases:
        r1 = audit(c)
        r2 = audit(c)
        assert r1.verdict == r2.verdict
        assert len(r1.witnesses) == len(r2.witnesses)
        gt = truth_map[c.case_id]
        if r1.verdict != gt.expected_verdict:
            mismatches.append((gt.pair_id, c.case_id, gt.expected_verdict.value, r1.verdict.value, gt.analytic_formula))

    assert not mismatches, f"Mismatches vs independent analytic truth: {mismatches[:5]}"


def test_a117_52in_vs_ada_48in_push_separation():
    """Type A new-construction 50\"-51.5\" front-push doors must FAIL ICC A117.1-2017 (52\")."""
    cases, truths = build_benchmark_suite()
    case_map = {c.case_id: c for c in cases}
    traps = [
        g for g in truths
        if g.rule_family == RuleFamily.A117_DOOR_MANEUVERING
        and g.analytic_threshold == 52.0
        and g.expected_verdict == Verdict.FAIL
    ]
    assert len(traps) == 6
    for g in traps:
        assert 48.0 < (g.analytic_measured or 0.0) < 52.0
        res = audit(case_map[g.case_id])
        assert res.verdict == Verdict.FAIL
        assert any("52" in w.clause_id for w in res.witnesses)


def test_k3_fail_closed_on_all_indeterminate_cases():
    cases, truths = build_benchmark_suite()
    case_map = {c.case_id: c for c in cases}
    indets = [g for g in truths if g.is_indeterminate_case]
    assert len(indets) == 20
    for g in indets:
        res = audit(case_map[g.case_id])
        assert res.verdict == Verdict.INDETERMINATE, f"{g.pair_id} failed open: {res.verdict}"
        assert len(res.witnesses) >= 1
