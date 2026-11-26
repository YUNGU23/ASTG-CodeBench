"""ASTG Typed IR + Strong-Kleene (K3) verifier and deterministic offline comparators."""
from __future__ import annotations

import math
from typing import Optional

import networkx as nx

from astg_codebench.rules import ada_404_door, ibc_1006_egress, ibc_1020_corridor
from astg_codebench.schemas.layout import (
    DoorApproach,
    LayoutTestCase,
    RuleFamily,
    SpaceType,
    Verdict,
    ZoneScope,
)
from astg_codebench.schemas.rule import AuditResult, Witness, k3_and

__version__ = "1.0.0-rc1"


def audit(
    case: LayoutTestCase,
    eps_in: Optional[float] = None,
    eps_ft: Optional[float] = None,
) -> AuditResult:
    """Run the exact 2D ASTG Typed IR + Strong-Kleene (K3) precheck verifier."""
    v_corr, w_corr = ibc_1020_corridor.evaluate(case, eps_in=eps_in)
    v_eg, w_eg = ibc_1006_egress.evaluate(case, eps_ft=eps_ft)
    v_door, w_door = ada_404_door.evaluate(case, eps_in=eps_in)

    rule_verdicts = {
        RuleFamily.IBC_1020_3.value: v_corr,
        RuleFamily.IBC_1006_2_1.value: v_eg,
        RuleFamily.A117_DOOR_MANEUVERING.value: v_door,
    }
    overall = k3_and(list(rule_verdicts.values()))
    return AuditResult(
        case_id=case.case_id,
        verdict=overall,
        witnesses=w_corr + w_eg + w_door,
        rule_verdicts=rule_verdicts,
        rules_evaluated=3,
        verifier_version=f"astg_codebench.engine.oracle v{__version__}",
    )


def audit_direct_two_valued(case: LayoutTestCase) -> AuditResult:
    """Two-Valued Direct 2D Geometry Baseline (exact Shapely/visibility, no K3 or scope gating).

    Isolates the exact value added by ASTG scope typing & Strong-Kleene K3 abstention:
    fills missing metadata optimistically (fail-open defaults: sprinklered=True, OL=20,
    public_common 48\" push, has_closer=False, is_in_unit=False) and drops interval eps=0.
    """
    patched = case.model_copy(deep=True)
    patched.scope.measurement_eps_in = 0.0
    patched.scope.measurement_eps_ft = 0.0
    if patched.scope.sprinklered is None:
        patched.scope.sprinklered = True
    if patched.scope.sprinkler_evacs is None:
        patched.scope.sprinkler_evacs = False
    if patched.scope.is_in_unit is None:
        patched.scope.is_in_unit = False
    # Naive geometry baseline conflates residential Type A push (52") with ADA 2010 (48")
    if patched.scope.zone_scope in (None, ZoneScope.DWELLING_TYPE_A):
        patched.scope.zone_scope = ZoneScope.PUBLIC_COMMON
    for s in patched.spaces:
        if s.occupant_load is None:
            s.occupant_load = 20
        if s.is_in_unit is None:
            s.is_in_unit = False
    for d in patched.doors:
        if d.zone_scope in (None, ZoneScope.DWELLING_TYPE_A):
            d.zone_scope = ZoneScope.PUBLIC_COMMON
        if d.is_in_unit is None:
            d.is_in_unit = False
        if d.has_closer is None:
            d.has_closer = False
        if d.has_latch is None:
            d.has_latch = False
    res = audit(patched, eps_in=0.0, eps_ft=0.0)
    # Two-valued baseline forces INDETERMINATE -> PASS (fail-open)
    if res.verdict == Verdict.INDETERMINATE:
        res.verdict = Verdict.PASS
    res.verifier_version = "direct_2d_two_valued_baseline"
    return res


def audit_scalar_heuristic(case: LayoutTestCase) -> AuditResult:
    """Disclosed non-geometric scalar heuristic baseline (AABB minor axis + hop*20ft + opening only)."""
    witnesses: list[Witness] = []
    # 1. Corridor AABB minor-axis width (ignores obstacles & door swing encroachment)
    for s in case.spaces:
        if s.type == SpaceType.CORRIDOR:
            xs = [p.x for p in s.polygon]
            ys = [p.y for p in s.polygon]
            aabb_w = min(max(xs) - min(xs), max(ys) - min(ys))
            ol = s.occupant_load or 0
            req = 44.0 if ol >= 50 else 36.0
            if aabb_w < req:
                witnesses.append(Witness(
                    element_id=s.id, clause_id="HEURISTIC_CORR", zone_scope="aabb",
                    verdict=Verdict.FAIL, measured_low=aabb_w, threshold=req, units="inches",
                ))
    # 2. Hop-count * 20 ft egress estimate (ignores actual corridor length & reflex corners)
    G = nx.Graph()
    for s in case.spaces:
        G.add_node(s.id, stype=s.type)
    for e in case.topology:
        G.add_edge(e.source, e.target)
    exits = [s.id for s in case.spaces if s.type in (SpaceType.STAIRWELL, SpaceType.ENTRY)]
    if exits:
        for s in case.spaces:
            if s.start_point is not None:
                try:
                    hops = min(nx.shortest_path_length(G, s.id, ex) for ex in exits)
                    est_ft = hops * 20.0
                except nx.NetworkXNoPath:
                    est_ft = 9999.0
                if est_ft > 125.0:
                    witnesses.append(Witness(
                        element_id=s.id, clause_id="HEURISTIC_EGRESS", zone_scope="hops",
                        verdict=Verdict.FAIL, measured_low=est_ft, threshold=125.0, units="feet",
                    ))
    # 3. Raw door opening width only (ignores maneuvering clearance rectangles)
    for d in case.doors:
        if d.is_accessible:
            w = math.hypot(d.latch_end.x - d.hinge.x, d.latch_end.y - d.hinge.y) - d.frame_stop_in
            if w < 32.0:
                witnesses.append(Witness(
                    element_id=d.id, clause_id="HEURISTIC_DOOR", zone_scope="opening",
                    verdict=Verdict.FAIL, measured_low=w, threshold=32.0, units="inches",
                ))
    return AuditResult(
        case_id=case.case_id,
        verdict=Verdict.FAIL if witnesses else Verdict.PASS,
        witnesses=witnesses,
        rules_evaluated=3,
        verifier_version="disclosed_scalar_heuristic",
    )
