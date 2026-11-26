"""Zero-manual-CAD matplotlib CAD-style 2D floor-plan renderer & legibility verifier.

Renders blind evaluation PNGs (zero verdict/violation banners) with solid walls,
hatched obstacles, door swing arcs, scale bars, non-visual scope metadata headers,
and automatic zoomed critical-zone insets to preserve >= 2-3 px/in after VLM downscaling.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, Polygon as MplPolygon
from PIL import Image

from astg_codebench.schemas.layout import LayoutTestCase, SpaceType
from astg_codebench.schemas.rule import AuditResult

SPACE_FILLS = {
    SpaceType.LIVING: "#F4F8FB",
    SpaceType.BEDROOM: "#F3FAF7",
    SpaceType.KITCHEN: "#FEFBF2",
    SpaceType.BATHROOM: "#F8F4FA",
    SpaceType.CORRIDOR: "#F2F3F4",
    SpaceType.HALLWAY: "#F2F3F4",
    SpaceType.STAIRWELL: "#E5E8E8",
    SpaceType.ENTRY: "#FBFCFC",
}


def _scope_header(case: LayoutTestCase) -> str:
    s = case.scope
    ols = ", ".join(f"{sp.id}:OL={sp.occupant_load}" for sp in case.spaces if sp.occupant_load is not None) or "OL=unspecified"
    z = s.zone_scope.value if s.zone_scope else "unspecified"
    return (
        f"ID: {case.case_id[:13]} | Unit: {case.unit_type} | Occ: {s.occupancy} | "
        f"Sprinklered: {s.sprinklered} | EVACS: {s.sprinkler_evacs} | "
        f"Zone: {z} | InUnit: {s.is_in_unit} | {ols}"
    )


def _draw_case_axes(ax: plt.Axes, case: LayoutTestCase, show_witnesses: Optional[AuditResult] = None) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for sp in case.spaces:
        pts = [(p.x, p.y) for p in sp.polygon]
        xs.extend(p.x for p in sp.polygon)
        ys.extend(p.y for p in sp.polygon)
        ax.add_patch(MplPolygon(
            pts, closed=True, facecolor=SPACE_FILLS.get(sp.type, "#F7F7F7"),
            edgecolor="#1C2833", linewidth=2.4, zorder=2,
        ))
        cx = sum(p.x for p in sp.polygon) / len(sp.polygon)
        cy = sum(p.y for p in sp.polygon) / len(sp.polygon)
        ax.text(cx, cy, f"{sp.id}\n({sp.type.value})", ha="center", va="center", fontsize=8, color="#1C2833", zorder=4)
        for obs in sp.obstacles:
            opts = [(p.x, p.y) for p in obs.polygon]
            ax.add_patch(MplPolygon(opts, closed=True, facecolor="#95A5A6", edgecolor="#1C2833", hatch="///", linewidth=1.4, zorder=3))
        if sp.start_point is not None:
            ax.plot(sp.start_point.x, sp.start_point.y, marker="o", markersize=6, color="#1F618D", zorder=5)
            ax.text(sp.start_point.x + 6, sp.start_point.y + 6, "START", fontsize=7, color="#1F618D", weight="bold", zorder=5)
        if sp.exit_portal is not None and sp.type in (SpaceType.STAIRWELL, SpaceType.ENTRY):
            ax.plot(sp.exit_portal.x, sp.exit_portal.y, marker="s", markersize=6, color="#1E8449", zorder=5)
            ax.text(sp.exit_portal.x + 6, sp.exit_portal.y + 6, "EXIT", fontsize=7, color="#1E8449", weight="bold", zorder=5)

    for d in case.doors:
        hx, hy = d.hinge.x, d.hinge.y
        lx, ly = d.latch_end.x, d.latch_end.y
        r = math.hypot(lx - hx, ly - hy)
        base_deg = math.degrees(math.atan2(ly - hy, lx - hx))
        end_deg = base_deg + d.swing_dir * d.max_open_deg
        t1, t2 = (base_deg, end_deg) if d.swing_dir > 0 else (end_deg, base_deg)
        rad_end = math.radians(end_deg)
        ax.plot([hx, hx + r * math.cos(rad_end)], [hy, hy + r * math.sin(rad_end)], color="#2E86C1", linewidth=2.0, zorder=5)
        ax.add_patch(Arc((hx, hy), 2 * r, 2 * r, angle=0.0, theta1=t1, theta2=t2, color="#2E86C1", linestyle="--", linewidth=1.1, zorder=4))
        xs.extend([hx, lx, hx + r * math.cos(rad_end)])
        ys.extend([hy, ly, hy + r * math.sin(rad_end)])

    if show_witnesses is not None:
        for w in show_witnesses.witnesses:
            if "path_in" in w.witness_geom:
                px = [pt[0] for pt in w.witness_geom["path_in"]]
                py = [pt[1] for pt in w.witness_geom["path_in"]]
                ax.plot(px, py, color="#C0392B", linewidth=2.2, linestyle="-", zorder=6)
            if "required_maneuver_rect" in w.witness_geom:
                ax.add_patch(MplPolygon(
                    w.witness_geom["required_maneuver_rect"], closed=True,
                    facecolor="#E74C3C", alpha=0.22, edgecolor="#C0392B", linewidth=1.8, linestyle="--", zorder=6,
                ))

    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    # 60" (5 ft) architectural scale bar
    sb_y = miny - max(18.0, 0.08 * (maxy - miny))
    ax.plot([minx, minx + 60.0], [sb_y, sb_y], color="#1C2833", linewidth=3.0, zorder=6)
    ax.text(minx + 30.0, sb_y - 10.0, '5 ft (60")', ha="center", va="top", fontsize=7.5, color="#1C2833")
    pad_x = max(24.0, 0.08 * (maxx - minx))
    pad_y = max(30.0, 0.12 * (maxy - miny))
    ax.set_xlim(minx - pad_x, maxx + pad_x)
    ax.set_ylim(sb_y - 24.0, maxy + pad_y)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", linewidth=0.5, color="#D5D8DC", zorder=0)
    ax.set_xlabel("X (inches)", fontsize=8)
    ax.set_ylabel("Y (inches)", fontsize=8)
    return minx, miny, maxx, maxy


def render_blind_png(case: LayoutTestCase, output_path: Path, dpi: int = 180) -> dict:
    """Render a blind CAD-style 2D PNG (no PASS/FAIL labels) with legibility audit stats."""
    fig, ax = plt.subplots(figsize=(9.5, 6.2), dpi=dpi)
    minx, miny, maxx, maxy = _draw_case_axes(ax, case, show_witnesses=None)
    span_x = max(1.0, maxx - minx)
    span_y = max(1.0, maxy - miny)

    # Add a calibrated 100"x100" zoom inset when overall span exceeds 240" so +/-0.5" deltas remain legible
    has_inset = max(span_x, span_y) > 240.0
    if has_inset:
        ins = ax.inset_axes([0.66, 0.56, 0.31, 0.38])
        _draw_case_axes(ins, case, show_witnesses=None)
        focus_x, focus_y = minx + 0.5 * span_x, miny + 0.5 * span_y
        if case.doors:
            focus_x, focus_y = case.doors[0].hinge.x + 18.0, case.doors[0].hinge.y + 24.0
        elif any(s.obstacles for s in case.spaces):
            obs = next(o for s in case.spaces for o in s.obstacles)
            focus_x = sum(p.x for p in obs.polygon) / len(obs.polygon)
            focus_y = sum(p.y for p in obs.polygon) / len(obs.polygon)
        ins.set_xlim(focus_x - 50.0, focus_x + 50.0)
        ins.set_ylim(focus_y - 40.0, focus_y + 40.0)
        ins.set_title("Detail Inset (100\"x80\")", fontsize=7)
        ins.set_xlabel("")
        ins.set_ylabel("")
        ins.tick_params(labelsize=6)

    ax.set_title(_scope_header(case), fontsize=8.5, pad=8)
    if not has_inset:
        fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)

    return verify_png_legibility(output_path, max(span_x, span_y), has_inset=has_inset)


def verify_png_legibility(png_path: Path, max_span_in: float, has_inset: bool = False, api_max_px: int = 1024) -> dict:
    """Verify effective pixels-per-inch after target VLM API downscaling (target >= 2.0 px/in)."""
    with Image.open(png_path) as im:
        w_px, h_px = im.size
    scale = min(1.0, api_max_px / max(w_px, h_px))
    eff_w = w_px * scale
    full_px_per_in = eff_w / max(1.0, max_span_in)
    inset_px_per_in = (eff_w * 0.31) / 100.0 if has_inset else full_px_per_in
    effective_px_per_in = max(full_px_per_in, inset_px_per_in)
    return {
        "width_px": w_px,
        "height_px": h_px,
        "has_inset": has_inset,
        "full_px_per_in_at_1024": round(full_px_per_in, 2),
        "effective_px_per_in_at_1024": round(effective_px_per_in, 2),
        "legible_half_inch": effective_px_per_in >= 2.0,
    }
