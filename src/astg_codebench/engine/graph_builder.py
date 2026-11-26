"""ASTG Typed IR MultiDiGraph builder and exact 2D polygon visibility graph."""
from __future__ import annotations

import math
from typing import Optional

import networkx as nx
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from astg_codebench.schemas.layout import LayoutTestCase, Point2D, Space

VIS_TOL = 1e-7


def space_free_polygon(space: Space) -> Polygon:
    """Return walkable 2D space polygon with fixed obstacles subtracted as holes."""
    base = Polygon([(p.x, p.y) for p in space.polygon])
    if not space.obstacles:
        return base.buffer(0)
    obs = unary_union([Polygon([(p.x, p.y) for p in o.polygon]) for o in space.obstacles])
    return base.difference(obs).buffer(0)


def build_astg_graph(case: LayoutTestCase) -> nx.MultiDiGraph:
    """Build attributed directed multi-graph G = (V, E, alpha_V, alpha_E)."""
    G = nx.MultiDiGraph()
    for s in case.spaces:
        poly = space_free_polygon(s)
        G.add_node(
            s.id,
            space_type=s.type.value,
            polygon=poly,
            area_sf=poly.area / 144.0,
            occupant_load=s.occupant_load,
            zone_scope=s.zone_scope.value if s.zone_scope else None,
            is_in_unit=s.is_in_unit,
            is_accessible=s.is_accessible,
            is_dead_end=s.is_dead_end,
        )
    door_map = {d.id: d for d in case.doors}
    for e in case.topology:
        d = door_map.get(e.via) if e.via else None
        portal = e.portal_point
        if portal is None and d is not None:
            portal = Point2D(
                x=0.5 * (d.hinge.x + d.latch_end.x),
                y=0.5 * (d.hinge.y + d.latch_end.y),
            )
        attrs = dict(
            via=e.via,
            portal=(portal.x, portal.y) if portal else None,
            is_egress=e.is_egress,
            is_accessible=e.is_accessible,
        )
        G.add_edge(e.source, e.target, **attrs)
        G.add_edge(e.target, e.source, **attrs)
    return G


def _extract_polygon_vertices(geom) -> list[tuple[float, float]]:
    """Collect exterior and interior-hole vertices (including all reflex corners)."""
    pts: list[tuple[float, float]] = []
    polys = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    for poly in polys:
        pts.extend(list(poly.exterior.coords)[:-1])
        for hole in poly.interiors:
            pts.extend(list(hole.coords)[:-1])
    # Deduplicate within 1e-5 in
    uniq: list[tuple[float, float]] = []
    for x, y in pts:
        if not any(math.hypot(x - ux, y - uy) < 1e-5 for ux, uy in uniq):
            uniq.append((float(x), float(y)))
    return uniq


def compute_visibility_shortest_path_ft(
    walkable_geom,
    start: tuple[float, float],
    targets: list[tuple[float, float]],
    portal_points: Optional[list[tuple[float, float]]] = None,
) -> tuple[Optional[float], list[tuple[float, float]]]:
    """Compute exact 2D Euclidean shortest path inside walkable polygon via visibility graph.

    Includes start point, target portals, explicit is_egress portal waypoints, and
    all polygon/obstacle boundary vertices (capturing all reflex corners).
    """
    if walkable_geom.is_empty or not targets:
        return None, []

    buffered = walkable_geom.buffer(VIS_TOL)
    if not buffered.covers(Point(start)):
        return None, []

    nodes: list[tuple[float, float]] = [start]
    for pt in list(targets) + list(portal_points or []) + _extract_polygon_vertices(walkable_geom):
        if not any(math.hypot(pt[0] - ux, pt[1] - uy) < 1e-5 for ux, uy in nodes):
            if buffered.covers(Point(pt)):
                nodes.append((float(pt[0]), float(pt[1])))

    VG = nx.MultiDiGraph()
    for idx, pt in enumerate(nodes):
        VG.add_node(idx, pos=pt)

    n = len(nodes)
    for i in range(n):
        xi, yi = nodes[i]
        for j in range(i + 1, n):
            xj, yj = nodes[j]
            seg = LineString([(xi, yi), (xj, yj)])
            if buffered.covers(seg):
                dist = math.hypot(xj - xi, yj - yi)
                VG.add_edge(i, j, weight=dist)
                VG.add_edge(j, i, weight=dist)

    best_in: Optional[float] = None
    best_path: list[tuple[float, float]] = []
    for tgt in targets:
        t_idx = next(
            (i for i, p in enumerate(nodes) if math.hypot(p[0] - tgt[0], p[1] - tgt[1]) < 1e-4),
            None,
        )
        if t_idx is None:
            continue
        try:
            d_in = nx.shortest_path_length(VG, 0, t_idx, weight="weight")
            if best_in is None or d_in < best_in:
                best_in = d_in
                idx_path = nx.shortest_path(VG, 0, t_idx, weight="weight")
                best_path = [nodes[k] for k in idx_path]
        except nx.NetworkXNoPath:
            continue

    if best_in is None:
        return None, []
    return best_in / 12.0, best_path
