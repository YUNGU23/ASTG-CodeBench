| Method | Paradigm | Paired Acc | Precision | Recall | F1 | Life-Safety FN (95% CI) | INDET Acc | Avg Latency |
|:-------|:---------|:----------:|:---------:|:------:|:--:|:-----------------------:|:---------:|:-----------:|
| ASTG Typed IR + K3 Verifier (Ours) | Exact 2D + K3 | 1.000 | 1.000 | 1.000 | 1.000 | 0/40 (0.000–0.088) | 1.000 | 9.78 ms |
| Two-Valued Direct 2D Geometry Baseline | Exact 2D (No K3/Scope) | 0.950 | 1.000 | 0.900 | 0.947 | 0/40 (0.000–0.088) | 0.000 | 10.34 ms |
| Disclosed Scalar AABB/Hop Heuristic | Non-Geometric Heuristic | 0.517 | 1.000 | 0.033 | 0.065 | 40/40 (0.912–1.000) | 0.000 | 0.02 ms |
