"""Tests for ASTG-CodeBench v1.0 schema integrity and zero label/scalar leakage."""
from __future__ import annotations

import json
import pytest
from pydantic import ValidationError

from astg_codebench.generator import build_benchmark_suite
from astg_codebench.schemas.layout import LayoutTestCase


def test_suite_size_balance_and_opaque_ids():
    cases, truths = build_benchmark_suite()
    assert len(cases) == 140
    assert len(truths) == 140
    assert len({c.case_id for c in cases}) == 140

    # 60 PASS, 60 FAIL, 20 INDETERMINATE; balanced 35 per unit type
    assert sum(1 for g in truths if g.expected_verdict.value == "PASS") == 60
    assert sum(1 for g in truths if g.expected_verdict.value == "FAIL") == 60
    assert sum(1 for g in truths if g.expected_verdict.value == "INDETERMINATE") == 20
    for ut in ("Studio", "1BR", "2BR", "3BR"):
        assert sum(1 for c in cases if c.unit_type == ut) == 35


def test_public_payload_has_zero_label_or_scalar_leakage():
    cases, _ = build_benchmark_suite()
    for c in cases:
        blob = json.dumps(c.to_public_payload())
        assert "PASS" not in blob
        assert "FAIL" not in blob
        assert "expected_label" not in blob
        assert "clear_width_in" not in blob
        assert "expected_violations" not in blob
        assert c.case_id.startswith("case_")


def test_label_leaking_case_id_rejected():
    cases, _ = build_benchmark_suite()
    raw = cases[0].to_public_payload()
    raw["case_id"] = "ASTG-US-CW-FAIL-01"
    with pytest.raises(ValidationError):
        LayoutTestCase.model_validate(raw)
