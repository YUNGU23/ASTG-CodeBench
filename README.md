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

## Quick Start

```bash
pip install -e ".[dev]"

# Regenerate N=140 blind dataset, out-of-band ground truth, and CAD-style PNGs
astg-bench generate --render-pngs

# Run deterministic offline comparators, exact McNemar tests, and epsilon sweep
astg-bench evaluate --data-root data/v1.0

# Run unit & cross-audit test suite
pytest -v

# Run pinned live multimodal API evaluation (requires OPENAI_API_KEY / compatible endpoint)
astg-bench live-eval --model <pinned-model-id> --modality json --limit 10 --log-jsonl runs/pilot_json.jsonl
astg-bench live-eval --model <pinned-model-id> --modality png  --limit 10 --log-jsonl runs/pilot_png.jsonl
```

## License & Disclaimer

Code: [Apache License 2.0](LICENSE) · Synthetic Benchmark Data: CC BY 4.0.  
Independent open-source academic research project; not affiliated with, endorsed by, or sponsored by any employer.
