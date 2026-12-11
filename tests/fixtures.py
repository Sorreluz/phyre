"""Shared synthetic, brand-free 7-stage fixture builder for PhyRE unit tests."""

from __future__ import annotations

from pathlib import Path

from phyre.models import (
    BOMItem,
    EvidenceClaim,
    FailureMode,
    FirstPrinciplesProposal,
    PatentRecord,
    PhysicalProject,
    ProductTeardown,
    RawMaterialItem,
    RedTeamAudit,
    SubsystemComparison,
    TradeoffDecision,
    ValidationTest,
)
from phyre.pipeline import save_project


def make_synthetic_complete_project(name: str = "synth-unit-1") -> PhysicalProject:
    """Create a complete 7-stage synthetic hardware project with zero real brand names."""
    return PhysicalProject(
        project_name=name,
        category="electromechanical fluid system",
        anchor_product="Reference System A",
        target_product_name=name.upper(),
        target_retail_usd=350.0,
        products=[
            ProductTeardown(
                name="Reference System A",
                brand="Vendor A",
                model="MOD-100",
                is_anchor=True,
                retail_price_usd=380.0,
                annual_consumable_usd=160.0,
                oem_manufacturers=["Contract Manufacturer 1"],
                certifications=["ISO-TEST-1"],
                specs=[
                    EvidenceClaim(
                        attribute="Flow Rate",
                        value="1.5 L/min",
                        confidence="VERIFIED",
                        source="Public Spec Sheet A",
                    ),
                    EvidenceClaim(
                        attribute="Acoustic Output",
                        value="54 dBA",
                        confidence="INFERRED",
                        source="Field Review Summary",
                    ),
                ],
                unknowns=["Internal manifold wall thickness and elastomer durometer"],
            ),
            ProductTeardown(
                name="Reference System B",
                brand="Vendor B",
                model="MOD-200",
                is_anchor=False,
                retail_price_usd=290.0,
                annual_consumable_usd=70.0,
                specs=[
                    EvidenceClaim(
                        attribute="Flow Rate",
                        value="2.4 L/min",
                        confidence="VERIFIED",
                        source="Public Spec Sheet B",
                    )
                ],
                unknowns=["Motor bearing MTBF"],
            ),
        ],
        failure_modes=[
            FailureMode(
                title="Bottom Port Valve Leakage",
                severity="CRITICAL",
                affected_products=["Reference System A"],
                root_cause="Spring poppet misalignment under hydrostatic head.",
                source_signal="Public repair reports",
                clean_room_fix="Guided dry-break coupler with normally-closed intake solenoid and floor leak sensor.",
            )
        ],
        subsystems=[
            SubsystemComparison(
                subsystem="Drive Actuator",
                winner_product="Reference System B",
                synthesized_approach="24V brushless motor on Shore-40A elastomer isolation cradle.",
            )
        ],
        patents=[
            PatentRecord(
                patent_number="US0000001B2",
                assignee="Vendor A Inc.",
                title="Docked dual-vessel apparatus",
                claim_elements=["Base", "Source vessel", "Docked output vessel", "Inline cartridge"],
                actively_litigated=True,
                litigation_notes="Synthetic litigation test case.",
                fto_risk="CRITICAL",
                design_around="Open overhanging discharge spout above scale deck (no docked output vessel).",
                eliminated_elements=["Docked output vessel"],
            )
        ],
        raw_materials=[
            RawMaterialItem("Polymer chassis", 1.8, 2.5),
            RawMaterialItem("Metal and elastomer internals", 1.0, 10.0),
            RawMaterialItem("PCB and sensors", 0.2, 40.0),
        ],
        consumable_raw_cost_usd=4.0,
        physics_limits=["Operating pressure scales inversely with active element surface area."],
        first_principles_proposals=[
            FirstPrinciplesProposal(
                id="FP-1",
                title="Open-Standard Media Cartridge",
                incumbent_assumption="Requires proprietary molded shell",
                fundamental_physics="Separation depends on media chemistry and surface area, not bayonet geometry.",
                proposed_solution="Standard industrial cartridge dimensions.",
            ),
            FirstPrinciplesProposal(
                id="FP-2",
                title="Liquid Concentrate Micro-Dosing",
                incumbent_assumption="Solid media bed required",
                fundamental_physics="Liquid dosing maintains constant molarity.",
                proposed_solution="Peristaltic micro-doser.",
            ),
        ],
        red_team_audits=[
            RedTeamAudit(
                proposal_id="FP-1",
                proposal_title="Open-Standard Media Cartridge",
                why_incumbents_did_not_build_it="Recurring proprietary refills drive >50% margin.",
                bucket="BUSINESS_MODEL",
                verdict="KEEP_HARDENED",
                mitigation_or_action="Certify unit with low-cost open-standard cartridges.",
            ),
            RedTeamAudit(
                proposal_id="FP-2",
                proposal_title="Liquid Concentrate Micro-Dosing",
                why_incumbents_did_not_build_it="Biofilm risk, salt precipitation, and certification complexity.",
                bucket="CERT_LIABILITY",
                verdict="REJECT",
                mitigation_or_action="Use dry solid cartridge with proportional bypass valve.",
            ),
        ],
        tradeoffs=[
            TradeoffDecision(
                conflict="Flow speed vs. acoustic output",
                options_considered=["High-RPM brushed pump", "Isolated brushless pump"],
                resolution="Use 24V BLDC pump with silicone isolation cradle.",
                rationale="Maintains high flow below 42 dBA.",
            )
        ],
        hydraulic_or_mechanical_mermaid="flowchart TB\n    A[Intake] --> B[Actuator] --> C[Output]",
        electrical_mermaid="flowchart LR\n    PSU[24V PSU] --> MCU[Controller] --> ACT[Actuator]",
        firmware_state_machine=["IDLE: All valves closed.", "RUN: Closed-loop sensor control."],
        bom=[
            BOMItem("Hydraulics", "BLDC Pump", "24V quiet pump", 1, 50.0, 15.0, 11.0, "OEM"),
            BOMItem("Electronics", "Control PCBA", "MCU + MOSFET drivers", 1, 35.0, 8.0, 6.0, "PCBA"),
            BOMItem("Mechanical", "Enclosure", "Molded chassis", 1, 90.0, 12.0, 9.0, "Fab"),
        ],
        validation_tests=[
            ValidationTest(
                name="100k Cycle Endurance Test",
                target_unknown="Seal durability across tolerance stackup",
                test_method="Automated pressure cycling",
                pass_criteria="Zero leakage at 100k cycles",
                estimated_cost_usd=800.0,
            )
        ],
    )


def write_synthetic_project(directory: str | Path, name: str = "synth-unit-1") -> Path:
    proj = make_synthetic_complete_project(name=name)
    return save_project(proj, directory)
