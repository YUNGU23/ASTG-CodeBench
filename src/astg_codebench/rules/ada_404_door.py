"""IBC 2024 §1108.6.2.2.1 / ICC A117.1-2017 §1103.5, Table 404.2.3.2 & 2010 ADA §404.

Strictly partitions accessible door maneuvering clearance by `zone_scope`:
- `dwelling_type_A` (ICC A117.1-2017 new construction): 32" clear, 60"x(W+18") front-pull, 52" front-push (+12" latch w/ closer+latch).
- `public_common` (2010 ADA §404.2.4.1): 32" clear, 60"x(W+18") front-pull, 48" front-push (+12" latch w/ closer+latch).
- `dwelling_type_B` (ICC A117.1-2017 §1104.5.2.1): 31.75" clear width, no mandatory §404 maneuvering rectangle.
"""
from __future__ import annotations

import math
from typing import Optional

from shapely.geometry import Polygon

from astg_codebench.engine.graph_builder import space_free_polygon
from astg_codebench.schemas.layout import (
    Door,
    DoorApproach,
    LayoutTestCase,
    RuleFamily,
    Verdict,
    ZoneScope,
)
from astg_codebench.schemas.rule import Witness, k3_and, k3_gte

TYPE_A_CLEAR_WIDTH_IN = 32.0
TYPE_B_CLEAR_WIDTH_IN = 31.75
FRONT_PULL_DEPTH_IN = 60.0
FRONT_PULL_LATCH_IN = 18.0
A117_2017_FRONT_PUSH_DEPTH_IN = 52.0  # ICC A117.1-2017 Table 404.2.3.2 new construction
ADA_2010_FRONT_PUSH_DEPTH_IN = 48.0   # 2010 ADA Standards §404.2.4.1
CLOSER_LATCH_SIDE_IN = 12.0


def door_clear_opening_in(door: Door) -> float:
    """Compute geometric 90-degree clear opening width directly from hinge/latch coordinates."""
    leaf_len = math.hypot(door.latch_end.x - door.hinge.x, door.latch_end.y - door.hinge.y)
    return round(max(0.0, leaf_len - door.frame_stop_in), 4)


def _oriented_rect(
    origin: tuple[float, float],
    u_vec: tuple[float, float],
    n_vec: tuple[float, float],
    u_start: float,
    u_end: float,
    depth: float,
) -> Polygon:
    """Build an oriented rectangle in local (u=hinge->latch, n=approach normal) coordinates."""
    ox, oy = origin
    ux, uy = u_vec
    nx, ny = n_vec
    p0 = (ox + u_start * ux, oy + u_start * uy)
    p1 = (ox + u_end * ux, oy + u_end * uy)
    p2 = (p1[0] + depth * nx, p1[1] + depth * ny)
    p3 = (p0[0] + depth * nx, p0[1] + depth * ny)
    return Polygon([p0, p1, p2, p3])


def measure_maneuvering_clearances_in(
    door: Door,
    approach_poly: Polygon,
    req_depth: float,
    req_latch: float,
) -> tuple[float, float, list[list[float]]]:
    """Measure exact available depth (at required width) and available latch extension (at required depth)."""
    ox, oy = door.hinge.x, door.hinge.y
    dx = door.latch_end.x - ox
    dy = door.latch_end.y - oy
    door_w = math.hypot(dx, dy)
    ux, uy = dx / door_w, dy / door_w
    if door.approach_normal is not None:
        n_len = math.hypot(door.approach_normal.x, door.approach_normal.y)
        nx, ny = door.approach_normal.x / n_len, door.approach_normal.y / n_len
    else:
        nx, ny = -uy, ux

    buffered = approach_poly.buffer(1e-5)

    # 1. Binary search max available depth across the door width [0, door_w]
    lo_d, hi_d = 0.0, 96.0
    for _ in range(26):
        mid = 0.5 * (lo_d + hi_d)
        rect = _oriented_rect((ox, oy), (ux, uy), (nx, ny), 0.0, door_w, mid)
        if buffered.covers(rect):
            lo_d = mid
        else:
            hi_d = mid

    # 2. Binary search max available latch-side extension at required depth (or available depth if shallower)
    lo_l, hi_l = 0.0, 48.0
    test_depth = min(req_depth, max(1.0, lo_d))
    for _ in range(26):
        mid = 0.5 * (lo_l + hi_l)
        rect = _oriented_rect((ox, oy), (ux, uy), (nx, ny), 0.0, door_w + mid, test_depth)
        if buffered.covers(rect):
            lo_l = mid
        else:
            hi_l = mid

    req_rect = _oriented_rect((ox, oy), (ux, uy), (nx, ny), 0.0, door_w + req_latch, req_depth)
    coords = [[round(x, 2), round(y, 2)] for x, y in list(req_rect.exterior.coords)[:-1]]
    return round(lo_d, 4), round(lo_l, 4), coords


def evaluate(case: LayoutTestCase, eps_in: Optional[float] = None) -> tuple[Verdict, list[Witness]]:
    """Evaluate IBC Ch.11 / ICC A117.1-2017 & 2010 ADA accessible door clearances."""
    eps = case.scope.measurement_eps_in if eps_in is None else eps_in
    verdicts: list[Verdict] = []
    witnesses: list[Witness] = []
    space_map = {s.id: s for s in case.spaces}

    for door in case.doors:
        if not door.is_accessible:
            continue
        # Only enforce door maneuvering on cases targeting door maneuvering or doors explicitly scoped
        if case.target_family != RuleFamily.A117_DOOR_MANEUVERING and door.approach is None:
            continue

        z_scope = door.zone_scope or case.scope.zone_scope
        if z_scope is None:
            verdicts.append(Verdict.INDETERMINATE)
            witnesses.append(Witness(
                element_id=door.id,
                clause_id="IBC §1108.6.2.2.1 / A117.1-2017 / ADA §404",
                zone_scope="missing",
                verdict=Verdict.INDETERMINATE,
                units="inches",
                message=f"Door '{door.id}' missing mandatory zone_scope (dwelling_type_A vs public_common vs dwelling_type_B).",
            ))
            continue

        # 1. Clear opening width at 90 degrees
        clear_w = door_clear_opening_in(door)
        req_clear = TYPE_B_CLEAR_WIDTH_IN if z_scope == ZoneScope.DWELLING_TYPE_B else TYPE_A_CLEAR_WIDTH_IN
        clause_w = (
            "ICC A117.1-2017 §1104.5.2.1" if z_scope == ZoneScope.DWELLING_TYPE_B
            else ("ICC A117.1-2017 §404.2.2" if z_scope == ZoneScope.DWELLING_TYPE_A else "2010 ADA §404.2.3")
        )
        v_w = k3_gte(clear_w, req_clear, eps)
        verdicts.append(v_w)
        if v_w != Verdict.PASS:
            witnesses.append(Witness(
                element_id=door.id,
                clause_id=clause_w,
                zone_scope=z_scope.value,
                verdict=v_w,
                measured_low=round(clear_w - eps, 3),
                measured_high=round(clear_w + eps, 3),
                threshold=req_clear,
                deficit=round(max(0.0, req_clear - clear_w), 3),
                units="inches",
                message=f"Door '{door.id}' clear opening {clear_w:.2f}\" vs required {req_clear:.2f}\" ({z_scope.value}).",
            ))

        # Type B interior passage doors do not require full §404 maneuvering rectangles
        if z_scope == ZoneScope.DWELLING_TYPE_B:
            continue

        if door.approach is None or door.approach_space is None or door.approach_space not in space_map:
            verdicts.append(Verdict.INDETERMINATE)
            witnesses.append(Witness(
                element_id=door.id,
                clause_id="ICC A117.1-2017 Table 404.2.3.2 / ADA §404.2.4.1",
                zone_scope=z_scope.value,
                verdict=Verdict.INDETERMINATE,
                units="inches",
                message=f"Door '{door.id}' missing approach side or approach_space geometry.",
            ))
            continue

        if door.approach == DoorApproach.FRONT_PUSH and (door.has_closer is None or door.has_latch is None):
            verdicts.append(Verdict.INDETERMINATE)
            witnesses.append(Witness(
                element_id=door.id,
                clause_id="ICC A117.1-2017 Table 404.2.3.2 / ADA §404.2.4.1",
                zone_scope=z_scope.value,
                verdict=Verdict.INDETERMINATE,
                units="inches",
                message=f"Push-side door '{door.id}' missing has_closer or has_latch hardware metadata.",
            ))
            continue

        if door.approach == DoorApproach.FRONT_PULL:
            req_depth = FRONT_PULL_DEPTH_IN
            req_latch = FRONT_PULL_LATCH_IN
            clause_m = "ICC A117.1-2017 Table 404.2.3.2 (pull)" if z_scope == ZoneScope.DWELLING_TYPE_A else "2010 ADA §404.2.4.1 (pull)"
        else:
            req_depth = (
                A117_2017_FRONT_PUSH_DEPTH_IN
                if z_scope == ZoneScope.DWELLING_TYPE_A
                else ADA_2010_FRONT_PUSH_DEPTH_IN
            )
            req_latch = CLOSER_LATCH_SIDE_IN if (door.has_closer and door.has_latch) else 0.0
            clause_m = (
                "ICC A117.1-2017 Table 404.2.3.2 (new-const 52\" push)"
                if z_scope == ZoneScope.DWELLING_TYPE_A
                else "2010 ADA §404.2.4.1 (48\" push)"
            )

        approach_poly = space_free_polygon(space_map[door.approach_space])
        avail_depth, avail_latch, req_rect_pts = measure_maneuvering_clearances_in(
            door, approach_poly, req_depth, req_latch
        )

        v_d = k3_gte(avail_depth, req_depth, eps)
        verdicts.append(v_d)
        if v_d != Verdict.PASS:
            witnesses.append(Witness(
                element_id=door.id,
                clause_id=clause_m,
                zone_scope=z_scope.value,
                verdict=v_d,
                measured_low=round(avail_depth - eps, 3),
                measured_high=round(avail_depth + eps, 3),
                threshold=req_depth,
                deficit=round(max(0.0, req_depth - avail_depth), 3),
                units="inches",
                witness_geom={"required_maneuver_rect": req_rect_pts},
                message=f"Door '{door.id}' maneuvering depth {avail_depth:.2f}\" vs required {req_depth:.1f}\" ({clause_m}).",
            ))

        if req_latch > 0.0:
            v_l = k3_gte(avail_latch, req_latch, eps)
            verdicts.append(v_l)
            if v_l != Verdict.PASS:
                witnesses.append(Witness(
                    element_id=door.id,
                    clause_id=clause_m,
                    zone_scope=z_scope.value,
                    verdict=v_l,
                    measured_low=round(avail_latch - eps, 3),
                    measured_high=round(avail_latch + eps, 3),
                    threshold=req_latch,
                    deficit=round(max(0.0, req_latch - avail_latch), 3),
                    units="inches",
                    witness_geom={"required_maneuver_rect": req_rect_pts},
                    message=f"Door '{door.id}' latch-side clearance {avail_latch:.2f}\" vs required {req_latch:.1f}\" ({clause_m}).",
                ))

    return k3_and(verdicts) if verdicts else Verdict.PASS, witnesses
