"""Export reproducible deterministic benchmark tables and composite Figure 2 for Paper 2."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec

from astg_codebench.engine.oracle import audit as run_audit
from astg_codebench.evaluate import evaluate_deterministic_suite, load_suite
from astg_codebench.render import _draw_case_axes
from astg_codebench.schemas.layout import RuleFamily, Verdict

DATA_ROOT = BASE_DIR / "data" / "v1.0"
OUTPUT_DIR = BASE_DIR / "paper_assets"


def export_offline_tables() -> None:
    report = evaluate_deterministic_suite(DATA_ROOT)
    (OUTPUT_DIR / "table_offline_baselines.md").write_text(report["markdown"] + "\n", encoding="utf-8")
    (OUTPUT_DIR / "epsilon_sweep.json").write_text(json.dumps(report["epsilon_sweep"], indent=2), encoding="utf-8")
    (OUTPUT_DIR / "mcnemar_offline.json").write_text(json.dumps(report["mcnemar_vs_astg"], indent=2), encoding="utf-8")


def export_figure2() -> None:
    cases, truths = load_suite(DATA_ROOT)
    case_map = {c.case_id: c for c in cases}
    picks = [
        ("P_CORR_01", "(a) IBC §1020.3 Corridor Pilaster Pinch"),
        ("P_EG_01", "(b) IBC §1006.2.1 Group R-2 L-Corridor Common Path"),
        ("P_DOOR_09", "(c) ICC A117.1-2017 Type A Front-Push (52\" New Const.)"),
    ]
    fig = plt.figure(figsize=(14, 11), dpi=220)
    gs = GridSpec(3, 2, figure=fig, hspace=0.38, wspace=0.22)
    for row, (pid, label) in enumerate(picks):
        pair_gt = [g for g in truths if g.pair_id == pid]
        pass_c = case_map[next(g.case_id for g in pair_gt if g.expected_verdict == Verdict.PASS)]
        fail_c = case_map[next(g.case_id for g in pair_gt if g.expected_verdict == Verdict.FAIL)]
        ax_p = fig.add_subplot(gs[row, 0])
        _draw_case_axes(ax_p, pass_c, show_witnesses=run_audit(pass_c))
        ax_p.set_title(f"{label} — PASS", fontsize=9.5, weight="bold")
        ax_f = fig.add_subplot(gs[row, 1])
        _draw_case_axes(ax_f, fail_c, show_witnesses=run_audit(fail_c))
        ax_f.set_title(f"{label} — FAIL (Witness Overlay)", fontsize=9.5, weight="bold", color="#922B21")

    fig.savefig(OUTPUT_DIR / "fig2_paired_threshold_cases.png", dpi=220, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "fig2_paired_threshold_cases.pdf", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    export_offline_tables()
    export_figure2()
    print(f"[OK] Exported deterministic assets & Figure 2 to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
