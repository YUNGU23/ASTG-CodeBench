"""Comparative evaluators, exact statistical inference, and zero-fallback live API runner.

ZERO simulated LLM predictions. Live multimodal API runs require explicit credentials
and log every raw request/response to immutable JSONL files.
"""
from __future__ import annotations

import base64
import json
import math
import os
import time
from pathlib import Path
from typing import Optional
from urllib import request

from pydantic import BaseModel, Field

from astg_codebench.baselines.prompt_templates import (
    SYSTEM_PROMPT,
    build_json_user_prompt,
    build_png_user_prompt,
)
from astg_codebench.engine.oracle import (
    audit as run_astg_verifier,
    audit_direct_two_valued,
    audit_scalar_heuristic,
)
from astg_codebench.schemas.layout import GroundTruthRecord, LayoutTestCase, Verdict
from astg_codebench.schemas.rule import BenchmarkMetrics


class CasePrediction(BaseModel):
    case_id: str
    pair_id: str
    predicted: Verdict
    expected: Verdict
    latency_ms: float = 0.0
    model_name: str = ""


class EvaluationSummary(BaseModel):
    method: str
    paradigm: str
    metrics: BenchmarkMetrics
    life_safety_fnr_ci95: tuple[float, float]
    avg_latency_ms: float
    predictions: list[CasePrediction] = Field(default_factory=list)


def clopper_pearson_ci95(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact two-sided (1 - alpha) Clopper-Pearson binomial CI via pure-Python beta tail bisection."""
    if n <= 0:
        return (0.0, 0.0)

    def binom_cdf_upper(p: float, successes: int) -> float:
        # P(X >= successes)
        return sum(math.comb(n, i) * (p ** i) * ((1.0 - p) ** (n - i)) for i in range(successes, n + 1))

    def binom_cdf_lower(p: float, successes: int) -> float:
        # P(X <= successes)
        return sum(math.comb(n, i) * (p ** i) * ((1.0 - p) ** (n - i)) for i in range(0, successes + 1))

    if k == 0:
        lo = 0.0
    else:
        a, b = 0.0, 1.0
        for _ in range(50):
            m = 0.5 * (a + b)
            if binom_cdf_upper(m, k) < alpha / 2.0:
                a = m
            else:
                b = m
        lo = 0.5 * (a + b)

    if k == n:
        hi = 1.0
    else:
        a, b = 0.0, 1.0
        for _ in range(50):
            m = 0.5 * (a + b)
            if binom_cdf_lower(m, k) > alpha / 2.0:
                a = m
            else:
                b = m
        hi = 0.5 * (a + b)
    return (round(lo, 4), round(hi, 4))


def exact_mcnemar_pvalue(preds_a: list[CasePrediction], preds_b: list[CasePrediction]) -> float:
    """Two-sided exact McNemar test on matched cases (paired correctness comparison)."""
    b = 0  # A correct, B wrong
    c = 0  # A wrong, B correct
    map_b = {p.case_id: p for p in preds_b}
    for pa in preds_a:
        pb = map_b.get(pa.case_id)
        if pb is None:
            continue
        a_ok = pa.predicted == pa.expected
        b_ok = pb.predicted == pb.expected
        if a_ok and not b_ok:
            b += 1
        elif not a_ok and b_ok:
            c += 1
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * tail)


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni step-down family-wise error correction."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, p_values[idx] * (m - rank))
        running_max = max(running_max, val)
        adjusted[idx] = running_max
    return adjusted


def score_predictions(
    method: str,
    paradigm: str,
    preds: list[CasePrediction],
    truth_map: dict[str, GroundTruthRecord],
) -> EvaluationSummary:
    m = BenchmarkMetrics(total_cases=len(preds))
    latencies = [p.latency_ms for p in preds]
    for p in preds:
        gt = truth_map[p.case_id]
        if gt.is_indeterminate_case:
            m.indeterminate_cases += 1
            if p.predicted == Verdict.INDETERMINATE:
                m.indeterminate_correct += 1
        else:
            m.paired_cases += 1
            if gt.expected_verdict == Verdict.FAIL and gt.life_safety:
                m.life_safety_fails += 1
            if p.predicted == Verdict.INDETERMINATE:
                m.abstained_on_paired += 1
            elif p.predicted == Verdict.FAIL and gt.expected_verdict == Verdict.FAIL:
                m.true_positives += 1
            elif p.predicted == Verdict.PASS and gt.expected_verdict == Verdict.PASS:
                m.true_negatives += 1
            elif p.predicted == Verdict.FAIL and gt.expected_verdict == Verdict.PASS:
                m.false_positives += 1
            else:
                m.false_negatives += 1
                if gt.life_safety:
                    m.life_safety_fn += 1

    ci = clopper_pearson_ci95(m.life_safety_fn, m.life_safety_fails)
    avg_lat = sum(latencies) / len(latencies) if latencies else 0.0
    return EvaluationSummary(
        method=method,
        paradigm=paradigm,
        metrics=m,
        life_safety_fnr_ci95=ci,
        avg_latency_ms=round(avg_lat, 3),
        predictions=preds,
    )


def run_deterministic_baselines(
    cases: list[LayoutTestCase],
    truths: list[GroundTruthRecord],
) -> list[EvaluationSummary]:
    """Run all three deterministic offline methods (ZERO simulation)."""
    truth_map = {g.case_id: g for g in truths}
    specs = [
        ("ASTG Typed IR + K3 Verifier (Ours)", "Exact 2D + K3", run_astg_verifier),
        ("Two-Valued Direct 2D Geometry Baseline", "Exact 2D (No K3/Scope)", audit_direct_two_valued),
        ("Disclosed Scalar AABB/Hop Heuristic", "Non-Geometric Heuristic", audit_scalar_heuristic),
    ]
    summaries: list[EvaluationSummary] = []
    for name, paradigm, fn in specs:
        preds: list[CasePrediction] = []
        for c in cases:
            t0 = time.perf_counter()
            res = fn(c)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            gt = truth_map[c.case_id]
            preds.append(CasePrediction(
                case_id=c.case_id, pair_id=gt.pair_id,
                predicted=res.verdict, expected=gt.expected_verdict,
                latency_ms=round(dt_ms, 3), model_name=name,
            ))
        summaries.append(score_predictions(name, paradigm, preds, truth_map))
    return summaries


def run_epsilon_sweep(
    cases: list[LayoutTestCase],
    truths: list[GroundTruthRecord],
    eps_in_values: tuple[float, ...] = (0.0, 0.25, 0.5, 1.0),
) -> list[dict]:
    """Inject calibrated geometric uncertainty eps to trace K3 abstention vs selective life-safety FNR."""
    truth_map = {g.case_id: g for g in truths}
    paired_cases = [c for c in cases if not truth_map[c.case_id].is_indeterminate_case]
    rows: list[dict] = []
    for eps in eps_in_values:
        preds: list[CasePrediction] = []
        for c in paired_cases:
            res = run_astg_verifier(c, eps_in=eps, eps_ft=eps * 4.0)
            gt = truth_map[c.case_id]
            preds.append(CasePrediction(
                case_id=c.case_id, pair_id=gt.pair_id,
                predicted=res.verdict, expected=gt.expected_verdict,
                model_name=f"astg_eps_{eps}",
            ))
        summary = score_predictions(f"ASTG K3 (eps={eps}\")", "Selective K3", preds, truth_map)
        rows.append({
            "eps_in": eps,
            "eps_ft": round(eps * 4.0, 2),
            "abstention_rate": round(summary.metrics.abstention_rate_paired, 4),
            "selective_life_safety_fn": summary.metrics.life_safety_fn,
            "selective_life_safety_fnr": round(summary.metrics.life_safety_fnr, 4),
            "paired_accuracy_non_abstained": round(
                (summary.metrics.true_positives + summary.metrics.true_negatives)
                / max(1, summary.metrics.paired_cases - summary.metrics.abstained_on_paired),
                4,
            ),
        })
    return rows


def evaluate_live_api(
    cases: list[LayoutTestCase],
    truths: list[GroundTruthRecord],
    model_name: str,
    modality: str,
    log_jsonl: Path,
    png_dir: Optional[Path] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> EvaluationSummary:
    """Execute pinned real multimodal API evaluation (temperature=0, immutable JSONL, ZERO synthetic fallback)."""
    resolved_key = api_key or os.getenv("OPENAI_API_KEY", "")
    if not resolved_key:
        raise RuntimeError("Missing API key: live evaluation NEVER falls back to synthetic simulation.")
    if modality not in ("json", "png"):
        raise ValueError("modality must be 'json' or 'png'")
    if modality == "png" and png_dir is None:
        raise ValueError("png_dir is required for PNG modality")

    resolved_url = (base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
    truth_map = {g.case_id: g for g in truths}
    log_jsonl.parent.mkdir(parents=True, exist_ok=True)
    preds: list[CasePrediction] = []

    with log_jsonl.open("a", encoding="utf-8") as lf:
        for c in cases:
            if modality == "json":
                user_content: object = build_json_user_prompt(c)
            else:
                img_path = png_dir / f"{c.case_id}.png"  # type: ignore[operator]
                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                user_content = [
                    {"type": "text", "text": build_png_user_prompt(c)},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}", "detail": "high"}},
                ]

            payload = {
                "model": model_name,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
            }
            req = request.Request(
                f"{resolved_url}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {resolved_key}"},
            )
            t0 = time.perf_counter()
            with request.urlopen(req, timeout=60) as resp:
                raw_resp = json.loads(resp.read().decode("utf-8"))
            dt_ms = (time.perf_counter() - t0) * 1000.0
            content = raw_resp["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            raw_v = str(parsed.get("verdict", "INDETERMINATE")).upper()
            verdict = Verdict(raw_v) if raw_v in ("PASS", "FAIL", "INDETERMINATE") else Verdict.INDETERMINATE

            gt = truth_map[c.case_id]
            lf.write(json.dumps({
                "case_id": c.case_id, "model": model_name, "modality": modality,
                "latency_ms": round(dt_ms, 2), "parsed": parsed, "usage": raw_resp.get("usage", {}),
            }) + "\n")
            preds.append(CasePrediction(
                case_id=c.case_id, pair_id=gt.pair_id,
                predicted=verdict, expected=gt.expected_verdict,
                latency_ms=round(dt_ms, 2), model_name=f"{model_name} ({modality})",
            ))

    return score_predictions(f"{model_name} [{modality.upper()}]", "Live Multimodal API", preds, truth_map)


def format_markdown_table(summaries: list[EvaluationSummary]) -> str:
    lines = [
        "| Method | Paradigm | Paired Acc | Precision | Recall | F1 | Life-Safety FN (95% CI) | INDET Acc | Avg Latency |",
        "|:-------|:---------|:----------:|:---------:|:------:|:--:|:-----------------------:|:---------:|:-----------:|",
    ]
    for s in summaries:
        m = s.metrics
        lo, hi = s.life_safety_fnr_ci95
        lines.append(
            f"| {s.method} | {s.paradigm} | {m.paired_accuracy:.3f} | {m.precision:.3f} | {m.recall:.3f} | "
            f"{m.f1:.3f} | {m.life_safety_fn}/{m.life_safety_fails} ({lo:.3f}–{hi:.3f}) | "
            f"{m.indeterminate_accuracy:.3f} | {s.avg_latency_ms:.2f} ms |"
        )
    return "\n".join(lines)
