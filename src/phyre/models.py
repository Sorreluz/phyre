"""Typed data schemas for the 7-stage Physical Reverse Engineering pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class BuildGoal(str, Enum):
    PERSONAL = "personal"                 # Single desk prototype: off-the-shelf parts, zero molds
    SMALL_BATCH = "small_batch"           # 100-1,000 units: low-tooling metal/machining, strong direct margin
    MASS_PRODUCTION = "mass_production"   # 10,000+ units: custom molded shells, factory tooling, lowest unit cost


BUILD_GOAL_PROFILES: dict[str, dict[str, str]] = {
    BuildGoal.PERSONAL.value: {
        "label": "Personal build (1 unit)",
        "fabrication_path": "Zero-mold fabrication: laser-cut/bent sheet metal, three-dimensional printing, or wood.",
        "parts_strategy": "Standard off-the-shelf components available in single quantities.",
        "primary_cost_key": "prototype_1_unit_usd",
        "primary_cost_label": "Prototype parts",
    },
    BuildGoal.SMALL_BATCH.value: {
        "label": "Small batch (100–1,000 units)",
        "fabrication_path": "Low-tooling industrial design: powder-coated bent aluminum, machined accents, custom circuit board.",
        "parts_strategy": "Commercial off-the-shelf core modules plus small-run custom circuit board and sheet-metal panels.",
        "primary_cost_key": "estimated_landed_1k_usd",
        "primary_cost_label": "Estimated landed at 1,000",
    },
    BuildGoal.MASS_PRODUCTION.value: {
        "label": "Factory scale (10,000+ units)",
        "fabrication_path": "Sculpted injection-molded enclosures, custom factory tooling, and full safety certifications.",
        "parts_strategy": "Custom-tooled internal ducts, high-volume factory motors/electronics, lowest unit cost.",
        "primary_cost_key": "mass_prod_10k_unit_usd",
        "primary_cost_label": "Factory parts at 10,000",
    },
}


def normalize_build_goal(value: str | None) -> str:
    """Validate and normalize a build goal string, defaulting to small_batch."""
    cleaned = (value or BuildGoal.SMALL_BATCH.value).strip().lower().replace("-", "_").replace(" ", "_")
    valid = {g.value for g in BuildGoal}
    if cleaned not in valid:
        raise ValueError(f"Unsupported build_goal '{value}'. Expected one of: {', '.join(sorted(valid))}")
    return cleaned


class HardwareRevision(str, Enum):
    REV1_BENCH_RIG = "rev1_bench_rig"     # Raptor 1: open functional rig, off-the-shelf parts, prove physics fast
    REV2_INTEGRATED = "rev2_integrated"   # Raptor 2: simplified layout after Rev 1 measurements, clean enclosure
    REV3_PRODUCTION = "rev3_production"   # Raptor 3: part-deleted integrated production form & factory tooling


HARDWARE_REVISION_PROFILES: dict[str, dict[str, str]] = {
    HardwareRevision.REV1_BENCH_RIG.value: {
        "short_label": "Rev 1 · Open Bench Rig",
        "objective": "Prove the core physics work as fast and cheaply as possible using off-the-shelf parts mounted openly on a flat baseplate or aluminum rail.",
        "enclosure_rule": "Zero cosmetic shells, zero custom molds; keep every joint, wire, and sensor exposed for measurement and debugging.",
    },
    HardwareRevision.REV2_INTEGRATED.value: {
        "short_label": "Rev 2 · Integrated Build",
        "objective": "Delete unnecessary brackets/adapters based on Rev 1 bench measurements and wrap a clean serviceable enclosure around the proven layout.",
        "enclosure_rule": "Low-tooling folded aluminum, machined accents, and a consolidated carrier circuit board.",
    },
    HardwareRevision.REV3_PRODUCTION.value: {
        "short_label": "Rev 3 · Production Form",
        "objective": "Internalize routing, minimize part count, and move to production tooling and full certifications.",
        "enclosure_rule": "Integrated sculpted housing emerging from part deletion and manufacturability constraints.",
    },
}


def normalize_hardware_revision(value: str | None) -> str:
    """Validate and normalize a hardware revision stage, defaulting to rev1_bench_rig."""
    cleaned = (value or HardwareRevision.REV1_BENCH_RIG.value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "rev1": HardwareRevision.REV1_BENCH_RIG.value,
        "r1": HardwareRevision.REV1_BENCH_RIG.value,
        "bench": HardwareRevision.REV1_BENCH_RIG.value,
        "rev2": HardwareRevision.REV2_INTEGRATED.value,
        "r2": HardwareRevision.REV2_INTEGRATED.value,
        "rev3": HardwareRevision.REV3_PRODUCTION.value,
        "r3": HardwareRevision.REV3_PRODUCTION.value,
    }
    cleaned = aliases.get(cleaned, cleaned)
    valid = {r.value for r in HardwareRevision}
    if cleaned not in valid:
        raise ValueError(f"Unsupported hardware_revision '{value}'. Expected one of: {', '.join(sorted(valid))}")
    return cleaned


class Confidence(str, Enum):
    VERIFIED = "VERIFIED"
    INFERRED = "INFERRED"
    UNKNOWN = "UNKNOWN"


class RedTeamBucket(str, Enum):
    BUSINESS_MODEL = "BUSINESS_MODEL"          # Razor-blade / incentive misalignment (real opportunity)
    PHYSICS_TRAP = "PHYSICS_TRAP"              # Hidden physics / reliability / UX trap
    BOM_ECONOMICS = "BOM_ECONOMICS"            # Retail-multiplier / supply-chain margin constraint
    CERT_LIABILITY = "CERT_LIABILITY"          # Regulatory / NSF / UL / liability barrier


class RedTeamVerdict(str, Enum):
    KEEP = "KEEP"                              # Clear win; adopt directly
    KEEP_HARDENED = "KEEP_HARDENED"            # Keep only with engineering mitigation
    DEFER_V2 = "DEFER_V2"                      # Valid later, too risky/costly for v1
    REJECT = "REJECT"                          # Incumbents were right; drop this idea


class FTORisk(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    EXPIRED_OR_PUBLIC = "EXPIRED_OR_PUBLIC"


@dataclass
class EvidenceClaim:
    attribute: str
    value: str
    confidence: str = Confidence.INFERRED.value
    source: str = ""
    notes: str = ""


@dataclass
class FailureMode:
    title: str
    severity: str  # CRITICAL | HIGH | MEDIUM | LOW
    affected_products: list[str] = field(default_factory=list)
    root_cause: str = ""
    source_signal: str = ""
    clean_room_fix: str = ""


@dataclass
class ProductTeardown:
    name: str
    brand: str
    model: str = ""
    is_anchor: bool = False
    retail_price_usd: float = 0.0
    annual_consumable_usd: float = 0.0
    oem_manufacturers: list[str] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    fcc_id: str = ""
    specs: list[EvidenceClaim] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)


@dataclass
class PatentRecord:
    patent_number: str
    assignee: str
    title: str
    claim_elements: list[str] = field(default_factory=list)
    actively_litigated: bool = False
    litigation_notes: str = ""
    fto_risk: str = FTORisk.MEDIUM.value
    design_around: str = ""
    eliminated_elements: list[str] = field(default_factory=list)


@dataclass
class SubsystemComparison:
    subsystem: str
    incumbent_notes: dict[str, str] = field(default_factory=dict)
    winner_product: str = ""
    synthesized_approach: str = ""


@dataclass
class RawMaterialItem:
    material: str
    mass_kg: float
    unit_cost_usd_per_kg: float
    notes: str = ""

    @property
    def raw_cost_usd(self) -> float:
        return round(self.mass_kg * self.unit_cost_usd_per_kg, 2)


@dataclass
class FirstPrinciplesProposal:
    id: str
    title: str
    incumbent_assumption: str
    fundamental_physics: str
    proposed_solution: str
    expected_gain: str = ""


@dataclass
class RedTeamAudit:
    """Stage 4: Chesterton's Fence — 'Why haven't funded incumbents built it this way?'"""

    proposal_id: str
    proposal_title: str
    why_incumbents_did_not_build_it: str
    bucket: str = RedTeamBucket.PHYSICS_TRAP.value
    verdict: str = RedTeamVerdict.KEEP_HARDENED.value
    mitigation_or_action: str = ""


@dataclass
class TradeoffDecision:
    conflict: str
    options_considered: list[str] = field(default_factory=list)
    resolution: str = ""
    rationale: str = ""


@dataclass
class BOMItem:
    subsystem: str
    item: str
    specification: str
    proto_qty: int = 1
    proto_unit_usd: float = 0.0
    mass_prod_1k_usd: float = 0.0
    mass_prod_10k_usd: float = 0.0
    sourcing_channel: str = ""
    notes: str = ""
    part_number: str = ""
    order_url: str = ""
    part_code: str = ""                     # IKEA-style manual reference code (e.g., P01, C01)
    acquisition_type: str = "off_the_shelf" # off_the_shelf | custom_fabricated

    @property
    def proto_total_usd(self) -> float:
        return round(self.proto_qty * self.proto_unit_usd, 2)


@dataclass
class AssemblyStep:
    """Single atomic IKEA-style assembly step inside a subassembly module."""

    step_number: int
    title: str
    action: str
    parts_used: list[str] = field(default_factory=list)   # e.g., ["P01 x1", "P06 x4"]
    zoom_detail: str = ""                                 # Magnified tight-fit connection detail
    dont_do: str = ""                                     # Explicit red-X mistake prevention
    check_before_next: str = ""                           # Quick sanity verification before moving on


@dataclass
class AssemblyModule:
    """Standalone IKEA subassembly module built independently, then joined in final integration."""

    module_id: str                                        # e.g., "M1", "M2", "M3", "FINAL"
    title: str                                            # e.g., "Base Power & Pump Module"
    outcome_label: str                                    # e.g., "Completed Base Power Module [M1]"
    estimated_minutes: int = 15
    is_final_integration: bool = False
    input_modules: list[str] = field(default_factory=list)
    parts_used: list[str] = field(default_factory=list)
    steps: list[AssemblyStep] = field(default_factory=list)


@dataclass
class ValidationTest:
    name: str
    target_unknown: str
    test_method: str
    pass_criteria: str
    estimated_cost_usd: float = 0.0


@dataclass
class InterfaceContract:
    """Universal typed part-to-part interface edge (electrical, mechanical, fluid, thermal, or signal)."""

    interface_id: str                       # e.g., "IF-01"
    domain: str                             # electrical_power | electrical_signal | mechanical_fit | fluid_pneumatic | thermal_path
    source_part: str                        # Part code or item name (e.g., "P03")
    target_part: str                        # Part code or item name (e.g., "C03")
    source_spec: str                        # e.g., "24V DC, 6-pin Molex Mini-Fit, 11.7A max" or "14.0 mm shaft"
    target_spec: str                        # e.g., "24V DC, 6-pin Molex Mini-Fit receptacle, 12A rated" or "14.0 mm bore"
    max_rating: float = 0.0                 # Rated capacity (A, W, N-m, bar, C)
    operating_value: float = 0.0            # Peak operating demand in same units
    unit: str = ""                          # e.g., "A", "W", "mm", "bar", "N-m"
    safety_factor_min: float = 1.25         # Required design margin (rating / operating >= safety_factor_min)
    notes: str = ""


@dataclass
class ToleranceChain:
    """1D dimensional tolerance stack-up (worst-case and root-sum-square statistical analysis)."""

    name: str                               # e.g., "Burr Coaxial Runout Stack-Up"
    feature_tolerances_mm: list[float] = field(default_factory=list)  # +/- mm per mating feature
    max_allowable_mm: float = 0.05          # Functional ceiling (+/- mm)
    notes: str = ""


@dataclass
class FMEAItem:
    """Failure Mode and Effects Analysis record (Severity x Occurrence x Detection = Risk Priority Number)."""

    failure_mode: str
    effect: str
    cause: str
    severity: int = 5                       # 1 (minor) to 10 (safety/hazard)
    occurrence: int = 3                     # 1 (rare) to 10 (frequent)
    detection: int = 4                      # 1 (certain detection) to 10 (undetectable)
    hardware_safeguard: str = ""            # Physical interlock, fuse, thermal cutoff, mechanical stop
    verification_test: str = ""             # Linked Stage 7 bench test name

    @property
    def risk_priority_number(self) -> int:
        return int(self.severity) * int(self.occurrence) * int(self.detection)


@dataclass
class SolidPrimitive:
    """Universal product-agnostic 3D solid primitive driving Studio 3D, Exploded 3D, STL mesh, and CAD script."""

    label: str
    shape: str = "box"                      # box | cylinder
    x_mm: float = 0.0
    y_mm: float = 0.0
    z_mm: float = 0.0
    sx_mm: float = 40.0                     # Width (box) or outer diameter (cylinder)
    sy_mm: float = 40.0                     # Height (box) or length (cylinder)
    sz_mm: float = 40.0                     # Depth (box; unused for cylinder)
    axis: str = "y"                         # Cylinder axis: x | y | z
    tilt_x_deg: float = 0.0                 # Local X pitch tilt in degrees
    color_hex: str = "#52525b"              # Display material hex color
    alpha: float = 1.0                      # Opacity (e.g., 0.5 for glass vessel)
    module_id: str = "M1"                   # Assembly module tag for automatic Exploded 3D grouping


@dataclass
class EnclosureDimensions:
    width_mm: float = 200.0
    depth_mm: float = 350.0
    height_mm: float = 360.0
    wall_mm: float = 3.2
    notes: str = ""


@dataclass
class PhysicalProject:
    project_name: str
    category: str
    anchor_product: str = ""
    target_product_name: str = ""
    target_retail_usd: float = 0.0
    build_goal: str = BuildGoal.SMALL_BATCH.value
    hardware_revision: str = HardwareRevision.REV1_BENCH_RIG.value
    design_language: str = ""
    category_primer: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    # Stage 1: OSINT Deconstruction
    products: list[ProductTeardown] = field(default_factory=list)
    failure_modes: list[FailureMode] = field(default_factory=list)
    # Stage 2: Subsystem Matrix & Patent FTO Fence Map
    subsystems: list[SubsystemComparison] = field(default_factory=list)
    patents: list[PatentRecord] = field(default_factory=list)
    # Stage 3: First-Principles & Idiot-Index Audit
    raw_materials: list[RawMaterialItem] = field(default_factory=list)
    consumable_raw_cost_usd: float = 0.0
    physics_limits: list[str] = field(default_factory=list)
    first_principles_proposals: list[FirstPrinciplesProposal] = field(
        default_factory=list
    )
    # Stage 4: Chesterton's Fence / Red-Team Audit
    red_team_audits: list[RedTeamAudit] = field(default_factory=list)
    # Stage 5: Clean-Room Synthesis & Trade-offs
    tradeoffs: list[TradeoffDecision] = field(default_factory=list)
    hydraulic_or_mechanical_mermaid: str = ""
    electrical_mermaid: str = ""
    firmware_state_machine: list[str] = field(default_factory=list)
    # Stage 6: Hardware-as-Code (BOM + CAD)
    bom: list[BOMItem] = field(default_factory=list)
    enclosure: EnclosureDimensions = field(default_factory=EnclosureDimensions)
    # Stage 7: Physical Validation Plan & Modular IKEA Assembly Guide
    validation_tests: list[ValidationTest] = field(default_factory=list)
    assembly_modules: list[AssemblyModule] = field(default_factory=list)
    # Universal Engineering, Math & Physics Models (ICD graph, tolerance stack-ups, FMEA risk matrix, 3D primitives)
    interface_contracts: list[InterfaceContract] = field(default_factory=list)
    tolerance_chains: list[ToleranceChain] = field(default_factory=list)
    fmea_items: list[FMEAItem] = field(default_factory=list)
    geometry_primitives: list[SolidPrimitive] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PhysicalProject":
        products = []
        for p in data.get("products", []):
            p_copy = dict(p)
            p_copy["specs"] = [
                EvidenceClaim(**s) if isinstance(s, dict) else s
                for s in p_copy.get("specs", [])
            ]
            products.append(ProductTeardown(**p_copy))

        enc_data = data.get("enclosure")
        enclosure = (
            EnclosureDimensions(**enc_data)
            if isinstance(enc_data, dict)
            else EnclosureDimensions()
        )

        modules: list[AssemblyModule] = []
        for m in data.get("assembly_modules", []):
            m_copy = dict(m)
            m_copy["steps"] = [
                AssemblyStep(**st) if isinstance(st, dict) else st
                for st in m_copy.get("steps", [])
            ]
            modules.append(AssemblyModule(**m_copy))

        return cls(
            project_name=data["project_name"],
            category=data["category"],
            anchor_product=data.get("anchor_product", ""),
            target_product_name=data.get("target_product_name", ""),
            target_retail_usd=float(data.get("target_retail_usd", 0.0)),
            build_goal=normalize_build_goal(data.get("build_goal")),
            hardware_revision=normalize_hardware_revision(data.get("hardware_revision")),
            design_language=data.get("design_language", ""),
            category_primer=data.get("category_primer", ""),
            created_at=data.get(
                "created_at", datetime.now(timezone.utc).isoformat()
            ),
            products=products,
            failure_modes=[FailureMode(**f) for f in data.get("failure_modes", [])],
            subsystems=[
                SubsystemComparison(**s) for s in data.get("subsystems", [])
            ],
            patents=[PatentRecord(**pt) for pt in data.get("patents", [])],
            raw_materials=[
                RawMaterialItem(**rm) for rm in data.get("raw_materials", [])
            ],
            consumable_raw_cost_usd=float(data.get("consumable_raw_cost_usd", 0.0)),
            physics_limits=list(data.get("physics_limits", [])),
            first_principles_proposals=[
                FirstPrinciplesProposal(**fp)
                for fp in data.get("first_principles_proposals", [])
            ],
            red_team_audits=[
                RedTeamAudit(**rt) for rt in data.get("red_team_audits", [])
            ],
            tradeoffs=[
                TradeoffDecision(**tr) for tr in data.get("tradeoffs", [])
            ],
            hydraulic_or_mechanical_mermaid=data.get(
                "hydraulic_or_mechanical_mermaid", ""
            ),
            electrical_mermaid=data.get("electrical_mermaid", ""),
            firmware_state_machine=list(data.get("firmware_state_machine", [])),
            bom=[BOMItem(**b) for b in data.get("bom", [])],
            enclosure=enclosure,
            validation_tests=[
                ValidationTest(**vt) for vt in data.get("validation_tests", [])
            ],
            assembly_modules=modules,
            interface_contracts=[
                InterfaceContract(**ic) for ic in data.get("interface_contracts", [])
            ],
            tolerance_chains=[
                ToleranceChain(**tc) for tc in data.get("tolerance_chains", [])
            ],
            fmea_items=[
                FMEAItem(**fi) for fi in data.get("fmea_items", [])
            ],
            geometry_primitives=[
                SolidPrimitive(**gp) for gp in data.get("geometry_primitives", [])
            ],
        )
