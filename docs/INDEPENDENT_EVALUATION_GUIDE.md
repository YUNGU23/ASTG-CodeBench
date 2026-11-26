# Independent Verification Protocol (`v1.0.0-rc1`)

1. Install and run automated unit & cross-audit tests:
   ```bash
   pip install -e ".[dev]"
   pytest -v
   ```
   **Expected**: All 10 tests pass (100% agreement on `N=140` vs. independent analytic ground truth in `data/v1.0/ground_truth_audit.csv`, 0/40 life-safety false negatives, 20/20 `INDETERMINATE` fail-closed accuracy, verified PNG legibility $\ge 2.0\text{ px/in}$ at `1024 px`).
2. Run deterministic offline evaluation and McNemar/$\epsilon$-sweep audit:
   ```bash
   astg-bench evaluate --data-root data/v1.0
   ```
3. Inspect the three verified 2D statutory rule families:
   - `IBC_1020.3`: IBC 2024 §1020.3, §1005.3.2, §1005.7.1 (corridor bottleneck & per-angle door swing)
   - `IBC_1006.2.1`: IBC 2024 §1006.2.1, §1020.5 (Group R-2 space common path & dead-end corridor)
   - `A117_DOOR_MANEUVERING`: IBC §1108.6.2.2.1 / ICC A117.1-2017 (`52"` Type A new-const push; `31.75"` Type B) & 2010 ADA (`48"` public push)
4. Optional live multimodal API audit (requires explicit API credentials; zero synthetic fallback):
   ```bash
   astg-bench generate --render-pngs
   astg-bench live-eval --model <pinned-model-id> --modality json --limit 10
   astg-bench live-eval --model <pinned-model-id> --modality png  --limit 10
   ```
