"""Frozen zero-shot prompt templates with rule-scoped fail-closed instructions & equivalent metadata."""
from __future__ import annotations

import json
from astg_codebench.schemas.layout import LayoutTestCase, RuleFamily

SYSTEM_PROMPT = """You are a building-code precheck auditor evaluating a 2D multifamily floor plan against the single rule family indicated by `target_family`:

1. If `target_family == "IBC_1020.3"` (IBC 2024 §1020.3 / §1005.3.2 / §1005.7.1 — Corridor Clear Width & Door Swing):
   - Required scope fields: corridor `occupant_load`, `is_in_unit` (and `sprinkler_evacs` if OL >= 180; door `is_in_unit` if a door swings into the corridor). Ignore unrelated fields (such as `zone_scope`, `has_closer`, `has_latch`, `approach`).
   - Minimum clear bottleneck width >= max(theta_table, factor * OL): theta_table = 44.0" if (OL >= 50 and not is_in_unit) else 36.0"; factor = 0.15"/occ if sprinkler_evacs else 0.20"/occ.
   - Doors swinging into public corridors (exempt when `is_in_unit=True` for Group R-2 dwelling units) must leave >= 50% of required corridor width at every swing angle up to `max_open_deg` and project <= 7.0" when fully open.

2. If `target_family == "IBC_1006.2.1"` (IBC 2024 §1006.2.1 & §1020.5 — Group R-2 Space Common Path & Dead-End Corridor):
   - Required scope fields: `sprinklered` (and occupied room `occupant_load` when a room has `start_point`). Ignore unrelated accessibility fields (`zone_scope`, `has_closer`, `has_latch`, `approach`).
   - Group R-2 single-exit space requires `sprinklered=True`, `occupant_load <= 20`, and exact walkable Euclidean path along the corridor/room polygon (bending around interior corners) <= 125.0 ft. If `sprinklered=False` for an R-2 single-exit space, it is Not Permitted (NP -> FAIL).
   - Dead-end corridor (`is_dead_end=True`): walkable length from `dead_end_anchor` to `exit_portal` <= 50.0 ft (R-2 sprinklered) or <= 20.0 ft (unsprinklered).

3. If `target_family == "A117_DOOR_MANEUVERING"` (IBC §1108.6.2.2.1 / ICC A117.1-2017 & 2010 ADA §404 — Accessible Door Clearances):
   - Required scope fields: `zone_scope` (`dwelling_type_A`, `dwelling_type_B`, or `public_common`); for `dwelling_type_A` and `public_common` also `approach` (`front_pull` or `front_push`); for `front_push` also `has_closer` and `has_latch`.
   - Clear opening width at 90 deg (`door_leaf_length - frame_stop_in`) >= 32.0" (or >= 31.75" for `dwelling_type_B`, which has NO mandatory §404 maneuvering rectangle).
   - Front pull: unobstructed approach space >= 60.0" deep across width `(door_leaf_length + 18.0" latch-side)`.
   - Front push: unobstructed approach space depth >= 52.0" for `dwelling_type_A` (ICC A117.1-2017 Table 404.2.3.2 new construction) vs >= 48.0" for `public_common` (2010 ADA §404.2.4.1); add >= 12.0" latch-side clearance if BOTH `has_closer=True` AND `has_latch=True`.

FAIL-CLOSED RULE: Output "INDETERMINATE" ONLY if a field REQUIRED for the active `target_family` above is null/missing, OR if the stated `measurement_eps_in` / `measurement_eps_ft` interval `[measured - eps, measured + eps]` straddles the statutory threshold. Never output "INDETERMINATE" due to null fields belonging to other rule families.

Respond ONLY with strict JSON:
{"verdict": "PASS" | "FAIL" | "INDETERMINATE", "clause_ids": ["..."], "reasoning": "concise justification"}
"""


def _filter_scope_for_family(case: LayoutTestCase) -> dict:
    """Return ONLY the non-visual scope fields relevant to case.target_family (zero spurious nulls)."""
    s = case.scope
    fam = case.target_family
    if fam == RuleFamily.IBC_1020_3:
        return {
            "occupancy": s.occupancy,
            "is_in_unit": s.is_in_unit,
            "sprinkler_evacs": s.sprinkler_evacs,
            "measurement_eps_in": s.measurement_eps_in,
        }
    if fam == RuleFamily.IBC_1006_2_1:
        return {
            "occupancy": s.occupancy,
            "sprinklered": s.sprinklered,
            "measurement_eps_ft": s.measurement_eps_ft,
        }
    return {
        "occupancy": s.occupancy,
        "zone_scope": s.zone_scope.value if s.zone_scope else None,
        "measurement_eps_in": s.measurement_eps_in,
    }


def build_scope_header_dict(case: LayoutTestCase) -> dict:
    """Identical family-scoped non-visual metadata provided to BOTH PNG and JSON modalities."""
    fam = case.target_family
    spaces_meta = []
    for sp in case.spaces:
        item: dict = {"id": sp.id, "type": sp.type.value}
        if fam == RuleFamily.IBC_1020_3 and sp.type.value == "corridor":
            item["occupant_load"] = sp.occupant_load
            item["is_in_unit"] = sp.is_in_unit
        elif fam == RuleFamily.IBC_1006_2_1:
            if sp.start_point is not None:
                item["occupant_load"] = sp.occupant_load
                item["has_start_point"] = True
            if sp.is_dead_end:
                item["is_dead_end"] = True
        elif fam == RuleFamily.A117_DOOR_MANEUVERING:
            item["zone_scope"] = sp.zone_scope.value if sp.zone_scope else None
        spaces_meta.append(item)

    doors_meta = []
    for d in case.doors:
        item = {"id": d.id, "from_space": d.from_space, "to_space": d.to_space}
        if fam == RuleFamily.IBC_1020_3:
            item.update({"swing_into_space": d.swing_into_space, "max_open_deg": d.max_open_deg, "is_in_unit": d.is_in_unit})
        elif fam == RuleFamily.A117_DOOR_MANEUVERING:
            item.update({
                "approach": d.approach.value if d.approach else None,
                "approach_space": d.approach_space,
                "zone_scope": d.zone_scope.value if d.zone_scope else None,
                "has_closer": d.has_closer,
                "has_latch": d.has_latch,
                "frame_stop_in": d.frame_stop_in,
            })
        doors_meta.append(item)

    return {
        "case_id": case.case_id,
        "unit_type": case.unit_type,
        "target_family": fam.value,
        "scope": _filter_scope_for_family(case),
        "space_metadata": spaces_meta,
        "door_metadata": doors_meta,
    }


def build_json_user_prompt(case: LayoutTestCase) -> str:
    """Frozen zero-shot user prompt for the de-scalared 2D polygon JSON modality."""
    payload = case.to_public_payload()
    payload["scope"] = _filter_scope_for_family(case)
    return (
        "Evaluate the following 2D floor-plan polygon geometry and scope metadata (coordinates in inches):\n\n"
        + json.dumps(payload, indent=2)
    )


def build_png_user_prompt(case: LayoutTestCase) -> str:
    """Frozen zero-shot user prompt accompanying the CAD-style PNG (identical non-visual metadata)."""
    return (
        "Evaluate the attached 2D CAD-style floor-plan image using the exact non-visual scope metadata below:\n\n"
        + json.dumps(build_scope_header_dict(case), indent=2)
    )
