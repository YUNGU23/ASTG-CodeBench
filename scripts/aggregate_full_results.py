"""Aggregate all verified offline + live N=140 dual-modality JSONL logs into publication tables.

Computes:
- Unified 7-row Table 1 (ASTG K3, Two-Valued Direct 2D, Scalar Heuristic, Gemini JSON/PNG, Nemotron-120B JSON/PNG)
- Exact 95% Clopper-Pearson CIs on Life-Safety FNR
- Case-level AND pair-cluster-level Exact McNemar tests with Holm-Bonferroni FWER adjustment
- Per-rule-family & INDETERMINATE sub-type (missing-metadata vs interval-straddling) breakdown
- Per-delta near-threshold accuracy breakdown
- Native LaTeX tables & immutable JSON summary ledger
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from astg_codebench.baselines.llm_evaluator import (
    CasePrediction,
    EvaluationSummary,
    clopper_pearson_ci95,
    exact_mcnemar_pvalue,
    format_markdown_table,
    holm_bonferroni,
    run_deterministic_baselines,
    run_epsilon_sweep,
    score_predictions,
)
from astg_codebench.evaluate import load_suite
from astg_codebench.schemas.layout import GroundTruthRecord, RuleFamily, Verdict

DATA_ROOT = BASE_DIR / "data" / "v1.0"
RUNS_DIR = BASE_DIR / "runs"
ASSETS_DIR = BASE_DIR / "paper_assets"


def load_live_summary(
    jsonl_path: Path,
    method_label: str,
    paradigm: str,
    cases,
    truth_map: dict[str, GroundTruthRecord],
) -> EvaluationSummary:
    recs = {
        r["case_id"]: r
        for r in (json.loads(ln) for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip())
    }
    assert len(recs) == len(cases), f"{jsonl_path.name} has {len(recs)} != {len(cases)} records"
    preds = [
        CasePrediction(
            case_id=c.case_id,
            pair_id=truth_map[c.case_id].pair_id,
            predicted=Verdict(recs[c.case_id]["verdict"]),
            expected=truth_map[c.case_id].expected_verdict,
            latency_ms=float(recs[c.case_id]["latency_ms"]),
            model_name=method_label,
        )
        for c in cases
    ]
    return score_predictions(method_label, paradigm, preds, truth_map)


def pair_cluster_accuracy_and_mcnemar(
    astg: EvaluationSummary,
    other: EvaluationSummary,
    truth_map: dict[str, GroundTruthRecord],
) -> tuple[float, int, float]:
    """Score each of the 60 matched pairs as correct iff BOTH PASS and FAIL members are right."""
    def pair_outcomes(summary: EvaluationSummary) -> dict[str, bool]:
        by_pair: dict[str, list[bool]] = {}
        for p in summary.predictions:
            gt = truth_map[p.case_id]
            if gt.is_indeterminate_case:
                continue
            by_pair.setdefault(gt.pair_id, []).append(p.predicted == p.expected)
        return {pid: all(flags) for pid, flags in by_pair.items()}

    a_map = pair_outcomes(astg)
    o_map = pair_outcomes(other)
    n_pairs = len(o_map)
    both_correct = sum(1 for ok in o_map.values() if ok)
    b = sum(1 for pid in a_map if a_map[pid] and not o_map[pid])
    c = sum(1 for pid in a_map if not a_map[pid] and o_map[pid])
    n = b + c
    if n == 0:
        pval = 1.0
    else:
        k = min(b, c)
        pval = min(1.0, 2.0 * sum(math.comb(n, i) for i in range(0, k + 1)) * (0.5 ** n))
    return round(both_correct / n_pairs, 4), both_correct, pval


def per_family_breakdown(
    summaries: list[EvaluationSummary],
    truth_map: dict[str, GroundTruthRecord],
) -> list[dict]:
    rows = []
    for s in summaries:
        row: dict = {"method": s.method}
        for rf in RuleFamily:
            sub = [p for p in s.predictions if not truth_map[p.case_id].is_indeterminate_case and truth_map[p.case_id].rule_family == rf]
            acc = sum(1 for p in sub if p.predicted == p.expected) / len(sub)
            fails = [p for p in sub if p.expected == Verdict.FAIL]
            fn = sum(1 for p in fails if p.predicted == Verdict.PASS)
            abst = sum(1 for p in sub if p.predicted == Verdict.INDETERMINATE)
            row[rf.value] = {"acc": round(acc, 3), "fn": fn, "n_fail": len(fails), "abstain": abst}
        # Split INDETERMINATE into Missing Metadata (IND_01..10) vs Interval Uncertainty (IND_11..20)
        ind_miss = [p for p in s.predictions if truth_map[p.case_id].pair_id in {f"IND_{k:02d}" for k in range(1, 11)}]
        ind_eps = [p for p in s.predictions if truth_map[p.case_id].pair_id in {f"IND_{k:02d}" for k in range(11, 21)}]
        row["INDET_missing"] = round(sum(1 for p in ind_miss if p.predicted == Verdict.INDETERMINATE) / len(ind_miss), 3)
        row["INDET_interval"] = round(sum(1 for p in ind_eps if p.predicted == Verdict.INDETERMINATE) / len(ind_eps), 3)
        rows.append(row)
    return rows


def render_latex_table1(
    summaries: list[EvaluationSummary],
    pair_stats: dict[str, tuple[float, int, float]],
    case_p_holm: dict[str, float],
) -> str:
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\scriptsize",
        r"\renewcommand{\arraystretch}{1.15}",
        r"\caption{Full benchmark comparison on ASTG-CodeBench v1.0 ($N=140$: 60 matched near-threshold pairs + 20 \texttt{INDETERMINATE} calibration cases). Life-Safety FN counts missed violations across the 40 life-safety FAIL cases with exact two-sided 95\% Clopper-Pearson confidence intervals. Pair Acc requires both PASS and FAIL members of a matched pair to be classified correctly.}",
        r"\label{tab:baseline_comparison}",
        r"\begin{tabular}{@{}lcccccccc@{}}",
        r"\toprule",
        r"\textbf{Method / Model (Modality)} & \textbf{Paired Acc} & \textbf{Pair Acc} & \textbf{F1} & \textbf{Life-Safety FN (95\% CI)} & \textbf{Abstain (Paired)} & \textbf{INDET Acc} & \textbf{Avg. Latency} & \textbf{McNemar $p_{\mathrm{Holm}}$} \\",
        r"\midrule",
    ]
    for s in summaries:
        m = s.metrics
        lo, hi = s.life_safety_fnr_ci95
        p_acc, p_ok, _ = pair_stats[s.method]
        name = s.method.replace("_", r"\_").replace("K3", "$K_3$")
        lat = f"{m_lat:.1f}~ms" if (m_lat := s.avg_latency_ms) < 1000 else f"{m_lat/1000:.2f}~s"
        if s.method.startswith("ASTG"):
            p_str = "---"
            lines.append(
                f"\\textbf{{{name}}} & \\textbf{{{m.paired_accuracy:.3f}}} & \\textbf{{{p_acc:.3f}}} ({p_ok}/60) & "
                f"\\textbf{{{m.f1:.3f}}} & \\textbf{{{m.life_safety_fn}/40}} ({lo:.3f}--{hi:.3f}) & "
                f"{m.abstention_rate_paired:.3f} & \\textbf{{{m.indeterminate_accuracy:.3f}}} & \\textbf{{{lat}}} & {p_str} \\\\"
            )
        else:
            pv = case_p_holm[s.method]
            p_str = f"$<10^{{-17}}$" if pv < 1e-17 else (f"${pv:.2e}$" if pv < 1e-3 else f"{pv:.4f}")
            lines.append(
                f"{name} & {m.paired_accuracy:.3f} & {p_acc:.3f} ({p_ok}/60) & {m.f1:.3f} & "
                f"{m.life_safety_fn}/40 ({lo:.3f}--{hi:.3f}) & {m.abstention_rate_paired:.3f} & "
                f"{m.indeterminate_accuracy:.3f} & {lat} & {p_str} \\\\"
            )
    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table*}"])
    return "\n".join(lines) + "\n"


def render_latex_rule_breakdown(breakdown: list[dict]) -> str:
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\scriptsize",
        r"\renewcommand{\arraystretch}{1.15}",
        r"\caption{Per-rule-family accuracy, false negatives (FN/20), abstention counts on paired cases, and \texttt{INDETERMINATE} decomposition (10 missing-metadata cases vs.\ 10 uncertainty-interval straddling cases).}",
        r"\label{tab:rule_breakdown}",
        r"\begin{tabular}{@{}lccccc@{}}",
        r"\toprule",
        r"\textbf{Method / Model} & \textbf{\texttt{IBC\_1020.3} Acc (FN)} & \textbf{\texttt{IBC\_1006.2.1} Acc (FN)} & \textbf{\texttt{A117\_DOOR} Acc (FN)} & \textbf{INDET: Missing (10)} & \textbf{INDET: Interval (10)} \\",
        r"\midrule",
    ]
    for row in breakdown:
        name = row["method"].replace("_", r"\_").replace("K3", "$K_3$")
        c = row["IBC_1020.3"]
        e = row["IBC_1006.2.1"]
        d = row["A117_DOOR_MANEUVERING"]
        lines.append(
            f"{name} & {c['acc']:.3f} ({c['fn']}/20) & {e['acc']:.3f} ({e['fn']}/20) & "
            f"{d['acc']:.3f} ({d['fn']}/20) & {row['INDET_missing']:.2f} & {row['INDET_interval']:.2f} \\\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table*}"])
    return "\n".join(lines) + "\n"


def main() -> int:
    cases, truths = load_suite(DATA_ROOT)
    truth_map = {g.case_id: g for g in truths}

    summaries = run_deterministic_baselines(cases, truths)
    live_specs = [
        (RUNS_DIR / "full140_gemini_json.jsonl", "gemini-3.1-flash-lite [JSON]", "Proprietary Cloud API"),
        (RUNS_DIR / "full140_gemini_png.jsonl", "gemini-3.1-flash-lite [PNG]", "Proprietary Cloud VLM"),
        (RUNS_DIR / "full140_nvidia_json.jsonl", "nemotron-3.5-super-vl-120b [JSON]", "Open-Weight 120B API"),
        (RUNS_DIR / "full140_nvidia_png.jsonl", "nemotron-3.5-super-vl-120b [PNG]", "Open-Weight 120B VLM"),
    ]
    for path, label, paradigm in live_specs:
        summaries.append(load_live_summary(path, label, paradigm, cases, truth_map))

    astg = summaries[0]
    raw_case_p = [exact_mcnemar_pvalue(astg.predictions, s.predictions) for s in summaries[1:]]
    adj_case_p = holm_bonferroni(raw_case_p)
    case_p_holm = {summaries[i + 1].method: adj_case_p[i] for i in range(len(adj_case_p))}

    pair_stats: dict[str, tuple[float, int, float]] = {}
    raw_pair_p = []
    for s in summaries:
        p_acc, p_ok, p_val = pair_cluster_accuracy_and_mcnemar(astg, s, truth_map)
        pair_stats[s.method] = (p_acc, p_ok, p_val)
        if s.method != astg.method:
            raw_pair_p.append(p_val)
    adj_pair_p = holm_bonferroni(raw_pair_p)

    breakdown = per_family_breakdown(summaries, truth_map)
    eps_sweep = run_epsilon_sweep(cases, truths)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    tex1 = render_latex_table1(summaries, pair_stats, case_p_holm)
    tex3 = render_latex_rule_breakdown(breakdown)
    (ASSETS_DIR / "table1_full_benchmark.tex").write_text(tex1, encoding="utf-8")
    (ASSETS_DIR / "table3_rule_breakdown.tex").write_text(tex3, encoding="utf-8")

    md_lines = [
        "# ASTG-CodeBench v1.0 — Verified Full N=140 Benchmark Results",
        "",
        "## Table 1: Overall & Life-Safety Performance (N=140)",
        format_markdown_table(summaries),
        "",
        "## Pair-Cluster Accuracy (60 Matched Pairs) & Holm-Bonferroni McNemar",
        "| Method | Both-Correct Pairs | Pair-Cluster Acc | Pair McNemar p_holm | Case McNemar p_holm |",
        "|:-------|:------------------:|:----------------:|:-------------------:|:-------------------:|",
    ]
    for i, s in enumerate(summaries):
        p_acc, p_ok, _ = pair_stats[s.method]
        if i == 0:
            md_lines.append(f"| {s.method} | {p_ok}/60 | {p_acc:.3f} | — | — |")
        else:
            md_lines.append(f"| {s.method} | {p_ok}/60 | {p_acc:.3f} | {adj_pair_p[i-1]:.3e} | {adj_case_p[i-1]:.3e} |")

    md_lines.extend([
        "",
        "## Per-Rule-Family & INDETERMINATE Decomposition",
        "| Method | IBC_1020.3 Acc (FN/20, Abst) | IBC_1006.2.1 Acc (FN/20, Abst) | A117_DOOR Acc (FN/20, Abst) | INDET Missing (10) | INDET Interval (10) |",
        "|:-------|:----------------------------:|:------------------------------:|:---------------------------:|:------------------:|:-------------------:|",
    ])
    for r in breakdown:
        c, e, d = r["IBC_1020.3"], r["IBC_1006.2.1"], r["A117_DOOR_MANEUVERING"]
        md_lines.append(
            f"| {r['method']} | {c['acc']:.3f} ({c['fn']}, {c['abstain']}) | "
            f"{e['acc']:.3f} ({e['fn']}, {e['abstain']}) | {d['acc']:.3f} ({d['fn']}, {d['abstain']}) | "
            f"{r['INDET_missing']:.2f} | {r['INDET_interval']:.2f} |"
        )

    md_report = "\n".join(md_lines) + "\n"
    (ASSETS_DIR / "full140_verified_results.md").write_text(md_report, encoding="utf-8")
    (ASSETS_DIR / "full140_verified_results.json").write_text(
        json.dumps({
            "summaries": [s.model_dump(exclude={"predictions"}) for s in summaries],
            "pair_cluster": {
                s.method: {"pair_acc": pair_stats[s.method][0], "pairs_correct": pair_stats[s.method][1]}
                for s in summaries
            },
            "mcnemar_case_holm": case_p_holm,
            "mcnemar_pair_holm": {summaries[i + 1].method: adj_pair_p[i] for i in range(len(adj_pair_p))},
            "per_family_breakdown": breakdown,
            "epsilon_sweep": eps_sweep,
        }, indent=2),
        encoding="utf-8",
    )
    print(md_report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
