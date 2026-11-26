"""IBC 2024 §1020.3 / §1005.1 / §1005.3.2 / §1005.7.1 — Corridor clear width & per-angle door swing.

Uses connected-component Shapely negative-erosion (`buffer(-r)`) binary search
verifying continuous entry-to-exit portal connectivity across
`(corridor - obstacles - door_leaf(phi))`, rather than scalar lookup or global max disk.
"""
from __future__ import annotations

import math
from typing import Optional

from shapely.affinity import rotate
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from astg_codebench.engine.graph_builder import space_free_polygon
from astg_codebench.schemas.layout import Door, LayoutTestCase, Space, SpaceType, Verdict
from astg_codebench.schemas.rule import Witness, k3_and, k3_gte, k3_lte

PORTAL_CHAMBER_IN = 60.0
SWING_ANGLES_DEG = (15.0, 30.0, 45.0, 60.0, 75.0, 90.0, 120.0, 150.0, 180.0)


def _portal_extended_corridor(free_poly: Polygon, p_in: Point, p_out: Point) -> tuple[object, Point, Point]:
    """Attach generous open end-foyers outside entry/exit walls so erosion tests corridor passage only."""
    minx, miny, maxx, maxy = free_poly.bounds
    parts = [free_poly]
    probes: list[Point] = []
    foyer_half = max(80.0, 0.6 * max(maxx - minx, maxy - miny))
    for pt in (p_in, p_out):
        d_left = abs(pt.x - minx)
        d_right = abs(pt.x - maxx)
        d_bot = abs(pt.y - miny)
        d_top = abs(pt.y - maxy)
        d_min = min(d_left, d_right, d_bot, d_top)
        if d_min == d_left:
            parts.append(Polygon([
                (minx - 2 * PORTAL_CHAMBER_IN, miny - foyer_half),
                (minx + 1e-3, miny - foyer_half),
                (minx + 1e-3, maxy + foyer_half),
                (minx - 2 * PORTAL_CHAMBER_IN, maxy + foyer_half),
            ]))
            probes.append(Point(minx - PORTAL_CHAMBER_IN, 0.5 * (miny + maxy)))
        elif d_min == d_right:
            parts.append(Polygon([
                (maxx - 1e-3, miny - foyer_half),
                (maxx + 2 * PORTAL_CHAMBER_IN, miny - foyer_half),
                (maxx + 2 * PORTAL_CHAMBER_IN, maxy + foyer_half),
                (maxx - 1e-3, maxy + foyer_half),
            ]))
            probes.append(Point(maxx + PORTAL_CHAMBER_IN, 0.5 * (miny + maxy)))
        elif d_min == d_bot:
            parts.append(Polygon([
                (minx - foyer_half, miny - 2 * PORTAL_CHAMBER_IN),
                (maxx + foyer_half, miny - 2 * PORTAL_CHAMBER_IN),
                (maxx + foyer_half, miny + 1e-3),
                (minx - foyer_half, miny + 1e-3),
            ]))
            probes.append(Point(0.5 * (minx + maxx), miny - PORTAL_CHAMBER_IN))
        else:
            parts.append(Polygon([
                (minx - foyer_half, maxy - 1e-3),
                (maxx + foyer_half, maxy - 1e-3),
                (maxx + foyer_half, maxy + 2 * PORTAL_CHAMBER_IN),
                (minx - foyer_half, maxy + 2 * PORTAL_CHAMBER_IN),
            ]))
            probes.append(Point(0.5 * (minx + maxx), maxy + PORTAL_CHAMBER_IN))
    return unary_union(parts).buffer(0), probes[0], probes[1]


def _portals_connected(eroded_geom, p_in: Point, p_out: Point) -> bool:
    """Verify p_in and p_out belong to the SAME connected component of the eroded corridor."""
    if eroded_geom.is_empty:
        return False
    comps = [eroded_geom] if eroded_geom.geom_type == "Polygon" else list(getattr(eroded_geom, "geoms", []))
    probe_in = p_in.buffer(1e-3)
    probe_out = p_out.buffer(1e-3)
    for comp in comps:
        if comp.geom_type == "Polygon" and comp.intersects(probe_in) and comp.intersects(probe_out):
            return True
    return False


def bottleneck_clear_width_in(free_poly: Polygon, p_in: Point, p_out: Point, extra_blocker=None) -> float:
    """Exact connected-component bottleneck passage width via binary search on Shapely erosion."""
    ext, probe_in, probe_out = _portal_extended_corridor(free_poly, p_in, p_out)
    if extra_blocker is not None and not extra_blocker.is_empty:
        ext = ext.difference(extra_blocker).buffer(0)
    if not _portals_connected(ext, probe_in, probe_out):
        return 0.0
    lo, hi = 0.0, 60.0
    for _ in range(28):
        mid = 0.5 * (lo + hi)
        if _portals_connected(ext.buffer(-mid, join_style=1), probe_in, probe_out):
            lo = mid
        else:
            hi = mid
    return round(2.0 * lo, 4)


def door_leaf_polygon_at_angle(door: Door, angle_deg: float) -> Polygon:
    """Construct the rotated 2D door leaf rectangle at opening angle phi."""
    closed_seg = LineString([(door.hinge.x, door.hinge.y), (door.latch_end.x, door.latch_end.y)])
    rot_seg = rotate(closed_seg, door.swing_dir * angle_deg, origin=(door.hinge.x, door.hinge.y))
    return rot_seg.buffer(door.leaf_thickness_in * 0.5, cap_style=2)


def _door_projection_into_corridor_in(
    w_unobstructed: float,
    door: Door,
    free_poly: Polygon,
    p_in: Point,
    p_out: Point,
) -> float:
    """Measure exact corridor clear-width reduction at max_open_deg (handles alcoves & wall stops)."""
    leaf = door_leaf_polygon_at_angle(door, door.max_open_deg)
    w_open = bottleneck_clear_width_in(free_poly, p_in, p_out, extra_blocker=leaf)
    return round(max(0.0, w_unobstructed - w_open), 4)


def evaluate(case: LayoutTestCase, eps_in: Optional[float] = None) -> tuple[Verdict, list[Witness]]:
    """Evaluate IBC 2024 §1020.3 corridor width and §1005.7.1 per-angle door-swing encroachment."""
    eps = case.scope.measurement_eps_in if eps_in is None else eps_in
    verdicts: list[Verdict] = []
    witnesses: list[Witness] = []

    corridors = [s for s in case.spaces if s.type == SpaceType.CORRIDOR]
    for space in corridors:
        # Fail-closed check for mandatory scope metadata
        is_in_unit = space.is_in_unit if space.is_in_unit is not None else case.scope.is_in_unit
        if space.occupant_load is None or is_in_unit is None:
            v = Verdict.INDETERMINATE
            verdicts.append(v)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1020.3",
                zone_scope="corridor",
                verdict=v,
                units="inches",
                message=f"Corridor '{space.id}' missing mandatory occupant_load or is_in_unit scope metadata.",
            ))
            continue

        ol = space.occupant_load
        if ol > 0 and case.scope.sprinkler_evacs is None and ol >= 180:
            v = Verdict.INDETERMINATE
            verdicts.append(v)
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1005.3.2",
                zone_scope="corridor",
                verdict=v,
                units="inches",
                message=f"Corridor '{space.id}' missing sprinkler_evacs flag required for capacity width factor.",
            ))
            continue

        min_table = 36.0 if (is_in_unit or ol < 50) else 44.0
        cap_factor = 0.15 if case.scope.sprinkler_evacs else 0.20
        req_width = max(min_table, round(cap_factor * ol, 4))

        free_poly = space_free_polygon(space)
        minx, miny, maxx, maxy = free_poly.bounds
        p_in = Point(space.entry_portal.x, space.entry_portal.y) if space.entry_portal else Point(minx, 0.5 * (miny + maxy))
        p_out = Point(space.exit_portal.x, space.exit_portal.y) if space.exit_portal else Point(maxx, 0.5 * (miny + maxy))

        w_eff = bottleneck_clear_width_in(free_poly, p_in, p_out)
        v_width = k3_gte(w_eff, req_width, eps)
        verdicts.append(v_width)
        if v_width != Verdict.PASS:
            witnesses.append(Witness(
                element_id=space.id,
                clause_id="IBC 2024 §1020.3 / §1005.3.2",
                zone_scope="in_unit" if is_in_unit else "public_corridor",
                verdict=v_width,
                measured_low=round(w_eff - eps, 3),
                measured_high=round(w_eff + eps, 3),
                threshold=req_width,
                deficit=round(max(0.0, req_width - w_eff), 3),
                units="inches",
                witness_geom={"p_in": [p_in.x, p_in.y], "p_out": [p_out.x, p_out.y]},
                message=f"Corridor '{space.id}' bottleneck width {w_eff:.2f}\" (+/-{eps:.2f}\") vs required {req_width:.2f}\" (OL={ol}).",
            ))

        # Per-angle door-swing encroachment (IBC 2024 §1005.7.1)
        swinging_doors = [d for d in case.doors if d.swing_into_space == space.id]
        for door in swinging_doors:
            d_in_unit = door.is_in_unit if door.is_in_unit is not None else is_in_unit
            if d_in_unit is None:
                verdicts.append(Verdict.INDETERMINATE)
                witnesses.append(Witness(
                    element_id=door.id,
                    clause_id="IBC 2024 §1005.7.1",
                    zone_scope="unknown",
                    verdict=Verdict.INDETERMINATE,
                    units="inches",
                    message=f"Door '{door.id}' missing is_in_unit flag for R-2 dwelling-unit swing exception.",
                ))
                continue
            if d_in_unit:
                # Exception: doors within individual Group R-2 dwelling units
                continue

            angles = [a for a in SWING_ANGLES_DEG if a <= door.max_open_deg]
            if door.max_open_deg not in angles:
                angles.append(door.max_open_deg)

            worst_w = float("inf")
            worst_phi = 0.0
            for phi in angles:
                leaf = door_leaf_polygon_at_angle(door, phi)
                w_phi = bottleneck_clear_width_in(free_poly, p_in, p_out, extra_blocker=leaf)
                if w_phi < worst_w:
                    worst_w = w_phi
                    worst_phi = phi

            half_req = 0.5 * req_width
            v_swing = k3_gte(worst_w, half_req, eps)
            verdicts.append(v_swing)
            if v_swing != Verdict.PASS:
                witnesses.append(Witness(
                    element_id=door.id,
                    clause_id="IBC 2024 §1005.7.1 (50% swing)",
                    zone_scope="public_corridor",
                    verdict=v_swing,
                    measured_low=round(worst_w - eps, 3),
                    measured_high=round(worst_w + eps, 3),
                    threshold=half_req,
                    deficit=round(max(0.0, half_req - worst_w), 3),
                    units="inches",
                    witness_geom={"worst_angle_deg": worst_phi},
                    message=f"Door '{door.id}' at {worst_phi:.0f} deg leaves {worst_w:.2f}\" residual width (< 50% of {req_width:.2f}\").",
                ))

            proj_open = _door_projection_into_corridor_in(w_eff, door, free_poly, p_in, p_out)
            v_open = k3_lte(proj_open, 7.0, eps)
            verdicts.append(v_open)
            if v_open != Verdict.PASS:
                witnesses.append(Witness(
                    element_id=door.id,
                    clause_id="IBC 2024 §1005.7.1 (7\" open projection)",
                    zone_scope="public_corridor",
                    verdict=v_open,
                    measured_low=round(proj_open - eps, 3),
                    measured_high=round(proj_open + eps, 3),
                    threshold=7.0,
                    deficit=round(max(0.0, proj_open - 7.0), 3),
                    units="inches",
                    witness_geom={"open_angle_deg": door.max_open_deg},
                    message=f"Door '{door.id}' fully open ({door.max_open_deg:.0f} deg) projects {proj_open:.2f}\" (> 7.0\").",
                ))

    return k3_and(verdicts) if verdicts else Verdict.PASS, witnesses
