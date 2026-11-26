"""Command-line interface for ASTG-CodeBench v1.0 (pure-2D building-code prechecks)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

app = typer.Typer(name="astg-bench", help="ASTG-CodeBench v1.0: Auditable 2D building-code precheck toolkit.", add_completion=False)
console = Console()
DEFAULT_DATA_ROOT = Path(__file__).parent.parent.parent / "data" / "v1.0"


@app.command()
def generate(
    output_root: Path = typer.Option(DEFAULT_DATA_ROOT, "--output-root", "-o"),
    render_pngs: bool = typer.Option(False, "--render-pngs", help="Also auto-render blind CAD-style PNGs via matplotlib."),
) -> None:
    """Generate the N=140 blind 2D benchmark suite and out-of-band independent ground truth."""
    from astg_codebench.generator import generate_all
    from astg_codebench.render import render_blind_png

    cases, truths = generate_all(output_root)
    console.print(f"[green]Generated N={len(cases)} blind cases and {len(truths)} independent ground-truth records in {output_root}[/green]")
    if render_pngs:
        png_dir = output_root / "renders"
        legible = 0
        for c in cases:
            stats = render_blind_png(c, png_dir / f"{c.case_id}.png")
            if stats["legible_half_inch"]:
                legible += 1
        console.print(f"[green]Rendered {len(cases)} blind PNGs ({legible}/{len(cases)} verified >= 2.0 px/in at 1024px)[/green]")


@app.command()
def audit(case_file: Path = typer.Argument(..., help="Path to a blind case JSON file.")) -> None:
    """Run the ASTG Typed IR + K3 verifier on one case."""
    from astg_codebench.engine.oracle import audit as run_audit
    from astg_codebench.schemas.layout import LayoutTestCase

    case = LayoutTestCase.model_validate(json.loads(case_file.read_text(encoding="utf-8")))
    res = run_audit(case)
    console.print(f"[bold]{res.case_id}[/bold] -> {res.verdict.value} ({len(res.witnesses)} witness(es))")
    for w in res.witnesses:
        console.print(f"  - [{w.verdict.value}] {w.clause_id} ({w.element_id}): {w.message}")


@app.command()
def evaluate(data_root: Path = typer.Option(DEFAULT_DATA_ROOT, "--data-root", "-d")) -> None:
    """Evaluate all deterministic offline comparators + McNemar tests + epsilon sweep."""
    from astg_codebench.evaluate import evaluate_deterministic_suite

    report = evaluate_deterministic_suite(data_root)
    console.print("\n" + report["markdown"] + "\n")
    console.print("[bold]Paired Exact McNemar vs ASTG (Holm-Bonferroni):[/bold]")
    for row in report["mcnemar_vs_astg"]:
        console.print(f"  {row['comparator']}: p_raw={row['p_raw']:.3e}, p_holm={row['p_holm']:.3e}")
    console.print("\n[bold]Epsilon Uncertainty Sweep (K3 Selective Risk):[/bold]")
    for row in report["epsilon_sweep"]:
        console.print(f"  eps={row['eps_in']}\" -> abstention={row['abstention_rate']:.3f}, selective_LS_FN={row['selective_life_safety_fn']}")


@app.command("live-eval")
def live_eval(
    model: str = typer.Option(..., "--model", help="Pinned model snapshot ID (e.g., gpt-4.1-2025-04-14)."),
    modality: str = typer.Option("json", "--modality", help="'json' or 'png'."),
    data_root: Path = typer.Option(DEFAULT_DATA_ROOT, "--data-root", "-d"),
    limit: Optional[int] = typer.Option(None, "--limit", help="Optional pilot case count (e.g., 10 for 12h pilot gate)."),
    log_jsonl: Path = typer.Option(Path("runs/live_eval.jsonl"), "--log-jsonl"),
    base_url: Optional[str] = typer.Option(None, "--base-url"),
) -> None:
    """Run pinned live multimodal API evaluation (temperature=0, ZERO synthetic fallback)."""
    from astg_codebench.baselines.llm_evaluator import evaluate_live_api, format_markdown_table
    from astg_codebench.evaluate import load_suite

    cases, truths = load_suite(data_root)
    if limit is not None:
        cases = cases[:limit]
        truths = truths[:limit]
    summary = evaluate_live_api(
        cases=cases, truths=truths, model_name=model, modality=modality,
        log_jsonl=log_jsonl, png_dir=data_root / "renders", base_url=base_url,
    )
    console.print("\n" + format_markdown_table([summary]))


if __name__ == "__main__":
    app()
