"""IBC 2024 §1006.2.1 (Group R-2 space common path) & §1020.5 (dead-end corridor).

Computes exact Euclidean 2D polygon visibility-graph shortest path over
`is_egress=True` portals and explicit reflex wall/obstacle vertices on `nx.MultiDiGraph`.
"""
from __future__ import annotations

from typing import Optional

from shapely.ops import unary_union

from astg_codebench.engine.graph_builder import (
    build_astg_graph,
    compute_visibility_shortest_path_ft,
    space_free_polygon,
)
from astg_codebench.schemas.layout import LayoutTestCase, RuleFamily, SpaceType, Verdict
from astg_codebench.schemas.rule import Witness, k3_and, k3_lte

R2_MAX_SINGLE_EXIT_OL = 20
R2_MAX_COMMON_PATH_SPRINK_FT = 125.0
DEAD_END_UNSPRINK_FT = 20.0
DEAD_END_R2_SPRINK_FT = 50.0


def evaluate(case: LayoutTestCase, eps_ft: Optional[float] = None) -> tuple[Verdict, list[Witness]]:
    """Evaluate IBC 2024 §1006.2.1 space-level common path and §1020.5 dead-end length."""
    eps = case.scope.measurement_eps_ft if eps_ft is None else eps_ft
    verdicts: list[Verdict] = []
    witnesses: list[Witness] = []

    has_egress_infra = any(s.type in (SpaceType.STAIRWELL, SpaceType.ENTRY) for s in case.spaces) or any(
        s.is_dead_end for s in case.spaces
    )
    if not has_egress_infra and case.target_family != RuleFamily.IBC_1006_2_1:
        return Verdict.PASS, []

    if case.scope.sprinklered is None:
        return Verdict.INDETERMINATE, [Witness(
            element_id=case.case_id,
            clause_id="IBC 2024 §1006.2.1 / §1020.5",
            zone_scope=case.scope.occupancy,
            verdict=Verdict.INDETERMINATE,
            units="feet",
            message="Missing mandatory sprinklered flag required for Group R-2 common-path and dead-end limits.",
        )]

    G = build_astg_graph(case)
    egress_edges = [(u, v, d) for u, v, d in G.edges(data=True) if d.get("is_egress", False)]
    EG = G.edge_subgraph([(u, v, k) for u, v, k, d in G.edges(keys=True, data=True) if d.get("is_egress", False)])

    exit_spaces = [s for s in case.spaces if s.type in (SpaceType.STAIRWELL, SpaceType.ENTRY)]
    exit_targets: list[tuple[float, float]] = []
    for ex in exit_spaces:
        if ex.exit_portal is not None:
            exit_targets.append((ex.exit_portal.x, ex.exit_portal.y))
        elif ex.entry_portal is not None:
            exit_targets.append((ex.entry_portal.x, ex.entry_portal.y))
        else:
            c = space_free_polygon(ex).centroid
            exit_targets.append((float(c.x), float(c.y)))

    portal_pts = [d["portal"] for _, _, d in egress_edges if d.get("portal") is not None]
    walkable_union = unary_union([space_free_polygon(s) for s in case.spaces]).buffer(0)

    # 1. Space-level Group R-2 single-exit trigger & common path (§1006.2.1)
    occupied_starts = [s for s in case.spaces if s.start_point is not None]
    for space in occupied_starts:
        if space.occupant_load is None:
            verdicts.append(Verdict.INDETERMINATE)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1006.2.1",
                zone_scope=case.scope.occupancy,
                verdict=Verdict.INDETERMINATE,
                units="occupants",
                message=f"Occupied space '{space.id}' missing occupant_load for Table 1006.2.1 single-exit trigger.",
            ))
            continue

        if not case.scope.sprinklered:
            verdicts.append(Verdict.FAIL)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 Table 1006.2.1 (R-2 NP)",
                zone_scope="R-2_unsprinklered",
                verdict=Verdict.FAIL,
                measured_low=0.0,
                measured_high=0.0,
                threshold=0.0,
                units="boolean",
                message=f"Unsprinklered Group R-2 single-exit space '{space.id}' is Not Permitted (NP) under Table 1006.2.1.",
            ))
            continue

        if space.occupant_load > R2_MAX_SINGLE_EXIT_OL:
            verdicts.append(Verdict.FAIL)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 Table 1006.2.1 (OL <= 20)",
                zone_scope="R-2_sprinklered",
                verdict=Verdict.FAIL,
                measured_low=float(space.occupant_load),
                measured_high=float(space.occupant_load),
                threshold=float(R2_MAX_SINGLE_EXIT_OL),
                deficit=float(space.occupant_load - R2_MAX_SINGLE_EXIT_OL),
                units="occupants",
                message=f"Space '{space.id}' OL={space.occupant_load} exceeds single-exit limit of 20.",
            ))

        # Check topological reachability via is_egress=True edges first
        reachable_exits = [
            ex.id for ex in exit_spaces
            if space.id in EG and ex.id in EG and _has_path(EG, space.id, ex.id)
        ]
        if not reachable_exits:
            verdicts.append(Verdict.FAIL)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1006.2.1 (disconnected)",
                zone_scope="R-2_sprinklered",
                verdict=Verdict.FAIL,
                threshold=R2_MAX_COMMON_PATH_SPRINK_FT,
                units="feet",
                message=f"No continuous is_egress=True path from '{space.id}' to any exit.",
            ))
            continue

        # Build walkable geometry strictly from spaces reachable on the egress subgraph
        comp_spaces = [s for s in case.spaces if s.id in EG and _has_path(EG, space.id, s.id)]
        comp_walkable = unary_union([space_free_polygon(s) for s in comp_spaces]).buffer(0)
        start_xy = (space.start_point.x, space.start_point.y)
        d_ft, path_xy = compute_visibility_shortest_path_ft(comp_walkable, start_xy, exit_targets, portal_pts)

        if d_ft is None:
            verdicts.append(Verdict.FAIL)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1006.2.1 (blocked geometry)",
                zone_scope="R-2_sprinklered",
                verdict=Verdict.FAIL,
                threshold=R2_MAX_COMMON_PATH_SPRINK_FT,
                units="feet",
                message=f"Geometric egress path from '{space.id}' to exit is obstructed.",
            ))
        else:
            v_cp = k3_lte(d_ft, R2_MAX_COMMON_PATH_SPRINK_FT, eps)
            verdicts.append(v_cp)
            if v_cp != Verdict.PASS:
                witnesses.append(Witness(
                    element_id=space.id,
                    clause_id="IBC 2024 §1006.2.1",
                    zone_scope="R-2_sprinklered",
                    verdict=v_cp,
                    measured_low=round(d_ft - eps, 3),
                    measured_high=round(d_ft + eps, 3),
                    threshold=R2_MAX_COMMON_PATH_SPRINK_FT,
                    deficit=round(max(0.0, d_ft - R2_MAX_COMMON_PATH_SPRINK_FT), 3),
                    units="feet",
                    witness_geom={"path_in": [[round(x, 2), round(y, 2)] for x, y in path_xy]},
                    message=f"Common path from '{space.id}' is {d_ft:.2f} ft (+/-{eps:.2f} ft) vs 125.0 ft limit.",
                ))

    # 2. Dead-end corridor length (§1020.5)
    for space in case.spaces:
        if not space.is_dead_end:
            continue
        limit_ft = DEAD_END_R2_SPRINK_FT if case.scope.sprinklered else DEAD_END_UNSPRINK_FT
        if space.dead_end_anchor is None or space.exit_portal is None:
            verdicts.append(Verdict.INDETERMINATE)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1020.5",
                zone_scope="dead_end_corridor",
                verdict=Verdict.INDETERMINATE,
                units="feet",
                message=f"Dead-end corridor '{space.id}' missing dead_end_anchor or exit_portal.",
            ))
            continue

        d_dead_ft, path_xy = compute_visibility_shortest_path_ft(
            space_free_polygon(space),
            (space.dead_end_anchor.x, space.dead_end_anchor.y),
            [(space.exit_portal.x, space.exit_portal.y)],
        )
        v_dead = k3_lte(d_dead_ft, limit_ft, eps)
        verdicts.append(v_dead)
        if v_dead != Verdict.PASS:
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1020.5",
                zone_scope="R-2_sprinklered" if case.scope.sprinklered else "unsprinklered",
                verdict=v_dead,
                measured_low=round(d_dead_ft - eps, 3) if d_dead_ft is not None else None,
                measured_high=round(d_dead_ft + eps, 3) if d_dead_ft is not None else None,
                threshold=limit_ft,
                deficit=round(max(0.0, d_dead_ft - limit_ft), 3) if d_dead_ft is not None else None,
                units="feet",
                witness_geom={"path_in": [[round(x, 2), round(y, 2)] for x, y in path_xy]},
                message=f"Dead-end corridor '{space.id}' length {d_dead_ft:.2f} ft vs {limit_ft:.1f} ft limit.",
            ))

    return k3_and(verdicts) if verdicts else Verdict.PASS, witnesses


def _has_path(graph, src: str, dst: str) -> bool:
    import networkx as nx
    return nx.has_path(graph, src, dst)
