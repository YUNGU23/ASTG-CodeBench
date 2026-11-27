# ASTG-CodeBench v1.0 — Verified Full N=140 Benchmark Results

## Table 1: Overall & Life-Safety Performance (N=140)
| Method | Paradigm | Paired Acc | Precision | Recall | F1 | Life-Safety FN (95% CI) | INDET Acc | Avg Latency |
|:-------|:---------|:----------:|:---------:|:------:|:--:|:-----------------------:|:---------:|:-----------:|
| ASTG Typed IR + K3 Verifier (Ours) | Exact 2D + K3 | 1.000 | 1.000 | 1.000 | 1.000 | 0/40 (0.000–0.088) | 1.000 | 9.65 ms |
| Two-Valued Direct 2D Geometry Baseline | Exact 2D (No K3/Scope) | 0.950 | 1.000 | 0.900 | 0.947 | 0/40 (0.000–0.088) | 0.000 | 10.39 ms |
| Disclosed Scalar AABB/Hop Heuristic | Non-Geometric Heuristic | 0.517 | 1.000 | 0.033 | 0.065 | 40/40 (0.912–1.000) | 0.000 | 0.02 ms |
| gemini-3.1-flash-lite [JSON] | Proprietary Cloud API | 0.592 | 0.593 | 0.593 | 0.593 | 17/40 (0.270–0.591) | 0.450 | 3773.78 ms |
| gemini-3.1-flash-lite [PNG] | Proprietary Cloud VLM | 0.500 | 0.500 | 0.583 | 0.538 | 22/40 (0.385–0.707) | 0.500 | 3891.89 ms |
| nemotron-3.5-super-vl-120b [JSON] | Open-Weight 120B API | 0.567 | 0.592 | 0.492 | 0.537 | 14/40 (0.206–0.517) | 0.500 | 3091.25 ms |
| nemotron-3.5-super-vl-120b [PNG] | Open-Weight 120B VLM | 0.375 | 0.558 | 0.690 | 0.617 | 13/40 (0.186–0.491) | 0.650 | 3496.78 ms |

## Pair-Cluster Accuracy (60 Matched Pairs) & Holm-Bonferroni McNemar
| Method | Both-Correct Pairs | Pair-Cluster Acc | Pair McNemar p_holm | Case McNemar p_holm |
|:-------|:------------------:|:----------------:|:-------------------:|:-------------------:|
| ASTG Typed IR + K3 Verifier (Ours) | 60/60 | 1.000 | — | — |
| Two-Valued Direct 2D Geometry Baseline | 54/60 | 0.900 | 3.125e-02 | 2.980e-08 |
| Disclosed Scalar AABB/Hop Heuristic | 2/60 | 0.033 | 4.163e-17 | 3.309e-23 |
| gemini-3.1-flash-lite [JSON] | 11/60 | 0.183 | 7.105e-15 | 3.469e-18 |
| gemini-3.1-flash-lite [PNG] | 6/60 | 0.100 | 5.551e-16 | 6.776e-21 |
| nemotron-3.5-super-vl-120b [JSON] | 9/60 | 0.150 | 2.665e-15 | 1.301e-18 |
| nemotron-3.5-super-vl-120b [PNG] | 7/60 | 0.117 | 8.882e-16 | 2.482e-24 |

## Per-Rule-Family & INDETERMINATE Decomposition
| Method | IBC_1020.3 Acc (FN/20, Abst) | IBC_1006.2.1 Acc (FN/20, Abst) | A117_DOOR Acc (FN/20, Abst) | INDET Missing (10) | INDET Interval (10) |
|:-------|:----------------------------:|:------------------------------:|:---------------------------:|:------------------:|:-------------------:|
| ASTG Typed IR + K3 Verifier (Ours) | 1.000 (0, 0) | 1.000 (0, 0) | 1.000 (0, 0) | 1.00 | 1.00 |
| Two-Valued Direct 2D Geometry Baseline | 1.000 (0, 0) | 1.000 (0, 0) | 0.850 (6, 0) | 0.00 | 0.00 |
| Disclosed Scalar AABB/Hop Heuristic | 0.500 (20, 0) | 0.500 (20, 0) | 0.550 (18, 0) | 0.00 | 0.00 |
| gemini-3.1-flash-lite [JSON] | 0.550 (5, 0) | 0.600 (12, 0) | 0.625 (7, 1) | 0.90 | 0.00 |
| gemini-3.1-flash-lite [PNG] | 0.425 (10, 0) | 0.600 (12, 0) | 0.475 (3, 0) | 1.00 | 0.00 |
| nemotron-3.5-super-vl-120b [JSON] | 0.575 (1, 1) | 0.600 (13, 1) | 0.525 (16, 0) | 0.90 | 0.10 |
| nemotron-3.5-super-vl-120b [PNG] | 0.550 (2, 0) | 0.500 (11, 2) | 0.075 (0, 37) | 1.00 | 0.30 |
