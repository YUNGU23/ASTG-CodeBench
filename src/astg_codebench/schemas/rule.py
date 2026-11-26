"""Strong-Kleene (K3) interval semantics, witness schemas, and evaluation metrics."""
from __future__ import annotations

import math
from typing import Any, Optional
from pydantic import BaseModel, Field

from .layout import Verdict

TOL = 1e-6


def k3_gte(x_hat: Optional[float], theta: float, eps: float = 0.0) -> Verdict:
    """Strong-Kleene lower-bound interval predicate for x >= theta."""
    if x_hat is None or math.isnan(x_hat):
        return Verdict.INDETERMINATE
    if x_hat - eps >= theta - TOL:
        return Verdict.PASS
    if x_hat + eps < theta - TOL:
        return Verdict.FAIL
    return Verdict.INDETERMINATE


def k3_lte(x_hat: Optional[float], theta: float, eps: float = 0.0) -> Verdict:
    """Strong-Kleene upper-bound interval predicate for x <= theta."""
    if x_hat is None or math.isnan(x_hat):
        return Verdict.INDETERMINATE
    if x_hat + eps <= theta + TOL:
        return Verdict.PASS
    if x_hat - eps > theta + TOL:
        return Verdict.FAIL
    return Verdict.INDETERMINATE


def k3_and(verdicts: list[Verdict]) -> Verdict:
    """Strong-Kleene conjunction: FAIL dominates INDETERMINATE dominates PASS."""
    if any(v == Verdict.FAIL for v in verdicts):
        return Verdict.FAIL
    if any(v == Verdict.INDETERMINATE for v in verdicts):
        return Verdict.INDETERMINATE
    return Verdict.PASS


class Witness(BaseModel):
    """Structured clause-level counterexample or abstention witness."""
    element_id: str
    clause_id: str
    zone_scope: str
    verdict: Verdict
    measured_low: Optional[float] = None
    measured_high: Optional[float] = None
    threshold: Optional[float] = None
    deficit: Optional[float] = None
    units: str = "inches"
    witness_geom: dict[str, Any] = Field(default_factory=dict)
    message: str = ""


class AuditResult(BaseModel):
    """Complete deterministic precheck output for one case."""
    case_id: str
    verdict: Verdict
    witnesses: list[Witness] = Field(default_factory=list)
    rule_verdicts: dict[str, Verdict] = Field(default_factory=dict)
    rules_evaluated: int = 0
    verifier_version: str = "astg_codebench v1.0.0-rc1"


class BenchmarkMetrics(BaseModel):
    """Three-valued & life-safety benchmark evaluation metrics."""
    total_cases: int = 0
    paired_cases: int = 0
    indeterminate_cases: int = 0
    true_positives: int = 0   # Expected FAIL, predicted FAIL
    true_negatives: int = 0   # Expected PASS, predicted PASS
    false_positives: int = 0  # Expected PASS, predicted FAIL
    false_negatives: int = 0  # Expected FAIL, predicted PASS
    abstained_on_paired: int = 0
    indeterminate_correct: int = 0
    life_safety_fails: int = 0
    life_safety_fn: int = 0

    @property
    def precision(self) -> float:
        denom = self.true_positives + self.false_positives
        return self.true_positives / denom if denom > 0 else 0.0

    @property
    def recall(self) -> float:
        denom = self.true_positives + self.false_negatives
        return self.true_positives / denom if denom > 0 else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2.0 * p * r / (p + r) if (p + r) > 0 else 0.0

    @property
    def paired_accuracy(self) -> float:
        return (self.true_positives + self.true_negatives) / self.paired_cases if self.paired_cases else 0.0

    @property
    def life_safety_fnr(self) -> float:
        return self.life_safety_fn / self.life_safety_fails if self.life_safety_fails else 0.0

    @property
    def abstention_rate_paired(self) -> float:
        return self.abstained_on_paired / self.paired_cases if self.paired_cases else 0.0

    @property
    def indeterminate_accuracy(self) -> float:
        return self.indeterminate_correct / self.indeterminate_cases if self.indeterminate_cases else 0.0
