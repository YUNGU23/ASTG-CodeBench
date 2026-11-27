# ASTG-CodeBench (`v1.0.0-rc1`)

**Near-Threshold 2D Benchmarks and Fail-Closed Spatial-Topological Verification for Auditable Building-Code Prechecks**

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

---

## Overview

`ASTG-CodeBench` is a compact, pure-2D diagnostic benchmark and exact computational-geometry precheck verifier (`~900 LOC` modular Python, zero manual AutoCAD/Revit drafting). It evaluates automated building-code precheck methods across **3 verified U.S. statutory 2D rule families** (`N = 140` cases):

| Rule Family | Statutory Basis | Scope & Exact 2D Operator | Cases |
| :--- | :--- | :--- | :---: |
| **`IBC_1020.3`** | IBC 2024 §1020.3, §1005.1, §1005.3.2, §1005.7.1 | Connected-component Shapely negative-erosion (`buffer(-r)`) corridor bottleneck width + discrete per-angle door-swing sweep ($\ge 50\%$ residual width, $\le 7''$ open projection; Group R-2 in-unit exemption) | 20 pairs (40) |
| **`IBC_1006.2.1`** | IBC 2024 §1006.2.1 (Table 1006.2.1), §1020.5 | Group R-2 space single-exit ($OL \le 20 \land d_{cp} \le 125\text{ ft}$ sprinklered; `NP` unsprinklered) & dead-end corridor ($\le 20'/50'$) via 2D polygon visibility graph on `nx.MultiDiGraph` over reflex corners & `is_egress` portals | 20 pairs (40) |
| **`A117_DOOR_MANEUVERING`** | IBC §1108.6.2.2.1 / ICC A117.1-2017 §1103.5, Table 404.2.3.2, §1104.5.2.1; 2010 ADA §404.2.3–2.4.1 | `zone_scope`-gated 2D oriented maneuvering-rectangle inclusion: $\ge 32''$ clear ($31.75''$ Type B); front-pull $60'' \times (W+18'')$; front-push **$52''$ ICC A117.1-2017 new construction (`dwelling_type_A`)** vs. **$48''$ 2010 ADA (`public_common`)** ($+12''$ latch w/ closer+latch) | 20 pairs (40) |
| **`INDETERMINATE` Calibration** | Strong-Kleene $K_3$ fail-closed semantics | 10 missing-scope-metadata cases + 10 uncertainty-interval straddling cases | 20 |

## Scientific Integrity & Zero-Simulation Policy

- **No simulated LLM metrics**: All legacy v0.1 simulated prediction functions have been permanently removed. Live multimodal API evaluation (`astg-bench live-eval`) requires real credentials (`temperature=0`, frozen zero-shot prompt, immutable JSONL logs) and raises an error rather than simulating results.
- **No label or scalar leakage**: Blind public case JSONs use opaque deterministic UUIDs (`case_<32hex>`) with zero precomputed clearances or labels; independent closed-form analytic ground truth is stored out-of-band in `data/v1.0/ground_truth.json` and `ground_truth_audit.csv`.
- **Equivalent dual-modality evidence**: Both auto-rendered CAD-style PNGs (`matplotlib`, verified $\ge 2.0\text{ px/in}$ at `1024 px` via calibrated zoom inset) and de-scalared 2D polygon JSON inputs receive identical non-visual scope metadata.
- **Model-code precheck boundary**: This benchmark is a research tool for assistive model-code prechecks; it does not perform automated design modification or substitute for locally adopted codes, AHJ review, or U.S.-licensed design professionals.

## Verified Full Benchmark Results (`N = 140`, Zero Simulation)

All metrics below are computed directly from immutable JSONL logs (`temperature=0`, family-scoped zero-shot prompts, identical non-visual metadata across PNG and JSON, zero synthetic fallback; generated via `scripts/aggregate_full_results.py`):

| Method / Model (Modality) | Paired Acc (`N=120`) | Pair-Cluster Acc (`60` pairs) | F1 | Life-Safety FN (`95% CI`) | `INDET` Acc (`20`: Missing / Interval) | Avg Latency | Pair McNemar $p_{\mathrm{Holm}}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **ASTG Typed IR + $K_3$ Verifier (Ours)** | **1.000** | **60/60 (1.000)** | **1.000** | **0/40 (0.000–0.088)** | **1.000** (`1.00` / `1.00`) | **9.7 ms** | — |
| Two-Valued Direct 2D Geometry (No $K_3$/Scope) | 0.950 | 54/60 (0.900) | 0.947 | 0/40 (0.000–0.088) | 0.000 (`0.00` / `0.00`) | 10.4 ms | `3.13e-02` (case `2.98e-08`) |
| Disclosed Scalar AABB/Hop Heuristic | 0.517 | 2/60 (0.033) | 0.065 | 40/40 (0.912–1.000) | 0.000 (`0.00` / `0.00`) | 0.02 ms | `4.16e-17` |
| `gemini-3.1-flash-lite` [JSON] | 0.592 | 11/60 (0.183) | 0.593 | 17/40 (0.270–0.591) | 0.450 (`0.90` / `0.00`) | 3.77 s | `7.11e-15` |
| `gemini-3.1-flash-lite` [PNG] | 0.500 | 6/60 (0.100) | 0.538 | 22/40 (0.385–0.707) | 0.500 (`1.00` / `0.00`) | 3.89 s | `5.55e-16` |
| `nemotron-3.5-super-vl-120b` [JSON] | 0.567 | 9/60 (0.150) | 0.537 | 14/40 (0.206–0.517) | 0.500 (`0.90` / `0.10`) | 3.09 s | `2.67e-15` |
| `nemotron-3.5-super-vl-120b` [PNG] | 0.375 | 7/60 (0.117) | 0.617 | 13/40 (0.186–0.491) | 0.650 (`1.00` / `0.30`) | 3.50 s | `8.88e-16` |

- **Selective-Risk $\epsilon$-Sweep (ASTG $K_3$)**: Across $\epsilon \in \{0.0'', 0.25'', 0.5'', 1.0''\}$, abstention rises smoothly (`0.000 → 0.000 → 0.192 → 0.483`) while selective life-safety FN remains strictly **`0`**.
- **Full Breakdown & LaTeX Assets**: See [`paper_assets/full140_verified_results.md`](paper_assets/full140_verified_results.md), [`table1_full_benchmark.tex`](paper_assets/table1_full_benchmark.tex), [`table3_rule_breakdown.tex`](paper_assets/table3_rule_breakdown.tex), and [`fig2_paired_threshold_cases.png`](paper_assets/fig2_paired_threshold_cases.png).

## Quick Start

```bash
pip install -e ".[dev]"

# Regenerate N=140 blind dataset, out-of-band ground truth, and CAD-style PNGs
astg-bench generate --render-pngs

# Run deterministic offline comparators, exact McNemar tests, and epsilon sweep
astg-bench evaluate --data-root data/v1.0

# Run unit & cross-audit test suite
pytest -v

# Reproduce live multimodal API benchmark from local .env (resumable, zero synthetic fallback)
python scripts/run_live_eval.py --provider all --modality both
python scripts/aggregate_full_results.py
```

## License & Disclaimer

Code: [Apache License 2.0](LICENSE) · Synthetic Benchmark Data: CC BY 4.0.  
Independent open-source academic research project; not affiliated with, endorsed by, or sponsored by any employer.
