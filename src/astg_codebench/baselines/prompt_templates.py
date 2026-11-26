"""Frozen zero-shot prompt templates with identical non-visual scope metadata across PNG & JSON."""
from __future__ import annotations

import json
from astg_codebench.schemas.layout import LayoutTestCase

SYSTEM_PROMPT = """You are a building-code precheck auditor evaluating a 2D multifamily floor plan against three U.S. model-code rule families:

1. IBC 2024 §1020.3 / §1005.3.2 / §1005.7.1 (Corridor Clear Width & Per-Angle Door Swing):
   - Minimum clear bottleneck width >= max(theta_table, factor * OL): theta_table = 44" if (OL >= 50 and not in-unit) else 36"; factor = 0.15"/occ if (sprinklered + EVACS) else 0.20"/occ.
   - Doors swinging into public corridors (exempt if inside an individual Group R-2 dwelling unit) shall not reduce required width by more than 50% in any swing position and shall not project > 7.0" when fully open.
2. IBC 2024 §1006.2.1 & §1020.5 (Group R-2 Space Common Path & Dead-End Corridor):
   - Group R-2 single-exit space requires sprinklered=True, OL <= 20, and exact walkable common path <= 125.0 ft (unsprinklered R-2 single-exit is Not Permitted -> FAIL).
   - Dead-end corridor length <= 50.0 ft (R-2 sprinklered) or <= 20.0 ft (unsprinklered).
3. IBC 2024 §1108.6.2.2.1 / ICC A117.1-2017 & 2010 ADA §404 (Accessible Door Clearances by zone_scope):
   - Clear opening width >= 32.0" (31.75" for dwelling_type_B, which has no mandatory §404 maneuvering rectangle).
   - Front pull: depth >= 60.0" across (door_width + 18.0" latch-side).
   - Front push: depth >= 52.0" for dwelling_type_A (ICC A117.1-2017 new construction) vs >= 48.0" for public_common (2010 ADA); add 12.0" latch-side if BOTH has_closer=True AND has_latch=True.

FAIL-CLOSED RULE: If required scope metadata (sprinklered, occupant_load, zone_scope, is_in_unit, has_closer/has_latch, approach) is null/missing OR measurement uncertainty straddles a threshold, output "INDETERMINATE".

Respond ONLY with strict JSON:
{"verdict": "PASS" | "FAIL" | "INDETERMINATE", "clause_ids": ["..."], "reasoning": "concise justification"}
"""


def build_scope_header_dict(case: LayoutTestCase) -> dict:
    """Identical non-visual metadata block provided to BOTH PNG and JSON modalities."""
    return {
        "case_id": case.case_id,
        "unit_type": case.unit_type,
        "target_family": case.target_family.value,
        "scope": case.scope.model_dump(mode="json"),
        "space_metadata": [
            {
                "id": s.id,
                "type": s.type.value,
                "occupant_load": s.occupant_load,
                "zone_scope": s.zone_scope.value if s.zone_scope else None,
                "is_in_unit": s.is_in_unit,
                "is_dead_end": s.is_dead_end,
            }
            for s in case.spaces
        ],
        "door_metadata": [
            {
                "id": d.id,
                "from_space": d.from_space,
                "to_space": d.to_space,
                "swing_into_space": d.swing_into_space,
                "max_open_deg": d.max_open_deg,
                "approach": d.approach.value if d.approach else None,
                "zone_scope": d.zone_scope.value if d.zone_scope else None,
                "is_in_unit": d.is_in_unit,
                "has_closer": d.has_closer,
                "has_latch": d.has_latch,
                "is_accessible": d.is_accessible,
            }
            for d in case.doors
        ],
    }


def build_json_user_prompt(case: LayoutTestCase) -> str:
    """Frozen zero-shot user prompt for the de-scalared 2D polygon JSON modality."""
    return (
        "Evaluate the following 2D floor-plan polygon geometry and scope metadata (coordinates in inches):\n\n"
        + json.dumps(case.to_public_payload(), indent=2)
    )


def build_png_user_prompt(case: LayoutTestCase) -> str:
    """Frozen zero-shot user prompt accompanying the CAD-style PNG (identical non-visual metadata)."""
    return (
        "Evaluate the attached 2D CAD-style floor-plan image using the exact non-visual scope metadata below:\n\n"
        + json.dumps(build_scope_header_dict(case), indent=2)
    )
