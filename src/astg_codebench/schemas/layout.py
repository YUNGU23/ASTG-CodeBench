"""Pydantic v2 schemas for ASTG-CodeBench v1.0 (pure-2D building-code prechecks).

Strictly separates public blind benchmark inputs (opaque UUID, 2D polygons,
door geometry, and non-visual scope metadata) from independent analytic
ground-truth records stored out-of-band.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class Verdict(str, Enum):
    """Strong-Kleene three-valued compliance verdict (K3)."""
    PASS = "PASS"
    FAIL = "FAIL"
    INDETERMINATE = "INDETERMINATE"


class RuleFamily(str, Enum):
    """Three verified pure-2D statutory rule families."""
    IBC_1020_3 = "IBC_1020.3"
    IBC_1006_2_1 = "IBC_1006.2.1"
    A117_DOOR_MANEUVERING = "A117_DOOR_MANEUVERING"


class SpaceType(str, Enum):
    BEDROOM = "bedroom"
    LIVING = "living"
    KITCHEN = "kitchen"
    BATHROOM = "bathroom"
    CORRIDOR = "corridor"
    HALLWAY = "hallway"
    STAIRWELL = "stairwell"
    ENTRY = "entry"


class ZoneScope(str, Enum):
    """Statutory accessibility jurisdiction boundary."""
    DWELLING_TYPE_A = "dwelling_type_A"  # IBC §1108.6.2.2.1 -> ICC A117.1-2017 §1103 / Table 404.2.3.2 (52" push)
    DWELLING_TYPE_B = "dwelling_type_B"  # IBC §1108.6.2.2.2 -> ICC A117.1-2017 §1104.5.2.1 (31.75" clear)
    PUBLIC_COMMON = "public_common"      # 2010 ADA Standards §404.2.3 / §404.2.4.1 (48" push)


class DoorApproach(str, Enum):
    FRONT_PULL = "front_pull"
    FRONT_PUSH = "front_push"


class Point2D(BaseModel):
    """2D Cartesian point in inches."""
    x: float
    y: float


class Obstacle(BaseModel):
    """Fixed 2D obstruction polygon inside a space (column, pilaster, chase)."""
    id: str
    polygon: list[Point2D] = Field(..., min_length=3)


class Space(BaseModel):
    """2D architectural space polygon without precomputed compliance scalars."""
    id: str
    type: SpaceType
    polygon: list[Point2D] = Field(..., min_length=3)
    obstacles: list[Obstacle] = Field(default_factory=list)
    occupant_load: Optional[int] = Field(None, ge=0)
    zone_scope: Optional[ZoneScope] = None
    is_in_unit: Optional[bool] = None
    is_accessible: bool = True
    is_dead_end: bool = False
    entry_portal: Optional[Point2D] = None
    exit_portal: Optional[Point2D] = None
    start_point: Optional[Point2D] = None
    dead_end_anchor: Optional[Point2D] = None


class Door(BaseModel):
    """2D hinged door geometry and accessibility/egress scope metadata."""
    id: str
    from_space: str
    to_space: str
    hinge: Point2D
    latch_end: Point2D
    swing_into_space: str
    swing_dir: int = Field(1, description="+1 for CCW swing from closed leaf, -1 for CW")
    max_open_deg: float = Field(90.0, gt=0, le=180.0)
    frame_stop_in: float = Field(2.0, ge=0.0, description="Stop/leaf thickness deducted at 90 deg for clear width")
    leaf_thickness_in: float = Field(1.75, gt=0.0)
    approach: Optional[DoorApproach] = None
    approach_space: Optional[str] = None
    approach_normal: Optional[Point2D] = Field(
        None, description="Unit vector pointing from door plane into the approach maneuvering side"
    )
    zone_scope: Optional[ZoneScope] = None
    is_in_unit: Optional[bool] = None
    has_closer: Optional[bool] = None
    has_latch: Optional[bool] = None
    is_egress: bool = False
    is_accessible: bool = True


class TopologyEdge(BaseModel):
    """Directed adjacency edge connecting two spaces through a 2D portal."""
    source: str
    target: str
    via: Optional[str] = None
    portal_point: Optional[Point2D] = None
    is_egress: bool = False
    is_accessible: bool = True


class ScopeMetadata(BaseModel):
    """Non-visual statutory context supplied identically to PNG and JSON modalities."""
    occupancy: str = "R-2"
    sprinklered: Optional[bool] = None
    sprinkler_evacs: Optional[bool] = None
    zone_scope: Optional[ZoneScope] = None
    is_in_unit: Optional[bool] = None
    measurement_eps_in: float = Field(0.0, ge=0.0)
    measurement_eps_ft: float = Field(0.0, ge=0.0)


class LayoutTestCase(BaseModel):
    """Blind, label-free 2D benchmark input case with opaque UUID identifier."""
    case_id: str = Field(..., pattern=r"^case_[0-9a-f]{32}$")
    version: str = "1.0.0-rc1"
    seed: int
    unit_type: str = Field(..., pattern=r"^(Studio|1BR|2BR|3BR)$")
    target_family: RuleFamily
    scope: ScopeMetadata
    spaces: list[Space] = Field(..., min_length=1)
    doors: list[Door] = Field(default_factory=list)
    topology: list[TopologyEdge] = Field(default_factory=list)

    def to_public_payload(self) -> dict:
        """Return de-scalared, ground-truth-free JSON payload for VLM/LLM evaluation."""
        return self.model_dump(mode="json")


class GroundTruthRecord(BaseModel):
    """Independent out-of-band ground-truth record derived from analytic template formulas."""
    case_id: str = Field(..., pattern=r"^case_[0-9a-f]{32}$")
    pair_id: str
    rule_family: RuleFamily
    unit_type: str
    expected_verdict: Verdict
    is_indeterminate_case: bool = False
    delta_value: Optional[float] = None
    delta_units: str = "inches"
    analytic_measured: Optional[float] = None
    analytic_threshold: Optional[float] = None
    analytic_formula: str
    life_safety: bool
    notes: str = ""
