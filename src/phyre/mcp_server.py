"""Zero-dependency Model Context Protocol (MCP) stdio JSON-RPC 2.0 server for PhyRE."""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from . import __version__
from .analysis import (
    analyze_bom_economics,
    analyze_patent_fto,
    analyze_red_team_chestertons_fence,
    calculate_idiot_index,
    run_full_analysis,
)
from .compliance import run_compliance_check
from .generators import compile_project_artifacts
from .materials import lookup_material
from .models import (
    AssemblyModule,
    AssemblyStep,
    BOMItem,
    EnclosureDimensions,
    EvidenceClaim,
    FailureMode,
    FirstPrinciplesProposal,
    FMEAItem,
    InterfaceContract,
    PatentRecord,
    ProductTeardown,
    RawMaterialItem,
    RedTeamAudit,
    SolidPrimitive,
    SubsystemComparison,
    ToleranceChain,
    TradeoffDecision,
    ValidationTest,
)
from .osint import build_osint_plan, lookup_fcc_id, lookup_patents_live
from .physics import run_physical_sanity_checks
from .pipeline import evaluate_stage_gates, init_workspace, load_project, resolve_project_file, save_project
from .prompts import STAGE_PROMPTS, get_prompt_text
from .retrospective import run_retrospective

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "phyre_init_project",
        "description": "Initialize a new 7-stage OSINT Physical Reverse Engineering & Category Synthesis project workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "Product category (e.g., 'countertop RO water purifier')"},
                "directory": {"type": "string", "description": "Workspace directory path for project.json"},
                "anchor_product": {"type": "string", "description": "Optional flagship product to anchor the deep OSINT teardown"},
                "target_product_name": {"type": "string", "description": "Clean-room synthesized product name (e.g., 'OpenRO-1')"},
                "target_retail_usd": {"type": "number", "description": "Target retail price in USD"},
                "build_goal": {
                    "type": "string",
                    "enum": ["personal", "small_batch", "mass_production"],
                    "default": "small_batch",
                    "description": "Manufacturing objective: personal (1 desk build, zero molds), small_batch (100-1,000 units), or mass_production (10,000+ units)",
                },
                "hardware_revision": {
                    "type": "string",
                    "enum": ["rev1_bench_rig", "rev2_integrated", "rev3_production"],
                    "default": "rev1_bench_rig",
                    "description": "Iterative evolution stage: rev1_bench_rig (default open functional rig), rev2_integrated, or rev3_production",
                },
                "design_language": {"type": "string", "description": "Optional industrial design & material finish direction"},
            },
            "required": ["category", "directory"],
        },
    },
    {
        "name": "phyre_project_status",
        "description": "Inspect 7-stage completion, verified/inferred/unknown evidence coverage, and mandatory FTO + Chesterton's Fence gates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": "Path to project directory or project.json"},
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "phyre_generate_osint_plan",
        "description": "Generate targeted zero-hardware OSINT search queries and URLs (patents, litigation, FCC internal photos, NSF/UL, OEM customs, Reddit failure mining).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "anchor_product": {"type": "string"},
                "brand": {"type": "string"},
                "domain": {
                    "type": "string",
                    "enum": ["", "water", "air", "thermal", "electronics", "general"],
                },
            },
            "required": ["category"],
        },
    },
    {
        "name": "phyre_lookup_patents",
        "description": "Query public USPTO PatentsView API for patents matching a product/mechanism, with Google Patents and Espacenet fallback links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "phyre_lookup_fcc",
        "description": "Generate direct FCC ID / OET internal PCB photo lookup links and check availability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fcc_id": {"type": "string", "description": "Known FCC ID (e.g., '2ABCD-MODEL')"},
                "search_term": {"type": "string", "description": "Product name/model when FCC ID is unknown"},
            },
        },
    },
    {
        "name": "phyre_record_product",
        "description": "Add or update an evidence-backed OSINT teardown for a benchmark product in Stage 1.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "name": {"type": "string"},
                "brand": {"type": "string"},
                "model": {"type": "string"},
                "is_anchor": {"type": "boolean"},
                "retail_price_usd": {"type": "number"},
                "annual_consumable_usd": {"type": "number"},
                "oem_manufacturers": {"type": "array", "items": {"type": "string"}},
                "certifications": {"type": "array", "items": {"type": "string"}},
                "specs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "attribute": {"type": "string"},
                            "value": {"type": "string"},
                            "confidence": {"type": "string", "enum": ["VERIFIED", "INFERRED", "UNKNOWN"]},
                            "source": {"type": "string"},
                        },
                        "required": ["attribute", "value"],
                    },
                },
                "unknowns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["project_path", "name", "brand"],
        },
    },
    {
        "name": "phyre_record_patent",
        "description": "Record a patent with Claim 1 elements and design-around strategy in Stage 2, then evaluate All-Elements FTO status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "patent_number": {"type": "string"},
                "assignee": {"type": "string"},
                "title": {"type": "string"},
                "claim_elements": {"type": "array", "items": {"type": "string"}},
                "actively_litigated": {"type": "boolean"},
                "litigation_notes": {"type": "string"},
                "fto_risk": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW", "EXPIRED_OR_PUBLIC"]},
                "design_around": {"type": "string"},
                "eliminated_elements": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["project_path", "patent_number", "assignee", "title"],
        },
    },
    {
        "name": "phyre_calculate_idiot_index",
        "description": "Compute Hardware & Consumable Idiot Index (Market Retail / Raw Material Cost Floor) for Stage 3 First-Principles auditing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "market_retail_usd": {"type": "number"},
                "raw_materials": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "material": {"type": "string"},
                            "mass_kg": {"type": "number"},
                            "unit_cost_usd_per_kg": {"type": "number"},
                        },
                        "required": ["material", "mass_kg", "unit_cost_usd_per_kg"],
                    },
                },
                "annual_consumable_retail_usd": {"type": "number"},
                "annual_consumable_raw_usd": {"type": "number"},
            },
            "required": ["market_retail_usd", "raw_materials"],
        },
    },
    {
        "name": "phyre_record_first_principles",
        "description": "Add a Stage 3 assumption-breaking First-Principles engineering proposal (must subsequently pass Stage 4 Red-Team audit).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "id": {"type": "string"},
                "title": {"type": "string"},
                "incumbent_assumption": {"type": "string"},
                "fundamental_physics": {"type": "string"},
                "proposed_solution": {"type": "string"},
                "expected_gain": {"type": "string"},
            },
            "required": ["project_path", "id", "title", "incumbent_assumption", "fundamental_physics", "proposed_solution"],
        },
    },
    {
        "name": "phyre_red_team_audit",
        "description": "Record a Stage 4 Chesterton's Fence Red-Team Audit ('Why haven't funded incumbents built it this way?') classifying into BUSINESS_MODEL, PHYSICS_TRAP, BOM_ECONOMICS, or CERT_LIABILITY.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "proposal_id": {"type": "string"},
                "proposal_title": {"type": "string"},
                "why_incumbents_did_not_build_it": {"type": "string"},
                "bucket": {"type": "string", "enum": ["BUSINESS_MODEL", "PHYSICS_TRAP", "BOM_ECONOMICS", "CERT_LIABILITY"]},
                "verdict": {"type": "string", "enum": ["KEEP", "KEEP_HARDENED", "DEFER_V2", "REJECT"]},
                "mitigation_or_action": {"type": "string"},
            },
            "required": ["project_path", "proposal_id", "proposal_title", "why_incumbents_did_not_build_it", "bucket", "verdict"],
        },
    },
    {
        "name": "phyre_analyze_project",
        "description": "Run full quantitative analysis (Idiot Index, Patent FTO All-Elements Risk, Chesterton's Fence Gate, and BOM Should-Cost + Retail Multiplier check).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "phyre_compile_dossier",
        "description": "Compile a 7-stage Physical RE project into DOSSIER.md, bom_should_cost.csv, cad_starter.py, and dashboard.html.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "output_dir": {"type": "string", "description": "Optional output directory (defaults to project directory)"},
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "phyre_record_failure_mode",
        "description": "Record a field failure mode and clean-room mitigation in Stage 1.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "title": {"type": "string"},
                "severity": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]},
                "affected_products": {"type": "array", "items": {"type": "string"}},
                "root_cause": {"type": "string"},
                "source_signal": {"type": "string"},
                "clean_room_fix": {"type": "string"},
            },
            "required": ["project_path", "title", "severity", "root_cause", "clean_room_fix"],
        },
    },
    {
        "name": "phyre_record_subsystem",
        "description": "Record a Stage 2 subsystem benchmark comparison and synthesized approach.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "subsystem": {"type": "string"},
                "winner_product": {"type": "string"},
                "synthesized_approach": {"type": "string"},
                "incumbent_notes": {"type": "object"},
            },
            "required": ["project_path", "subsystem", "winner_product", "synthesized_approach"],
        },
    },
    {
        "name": "phyre_record_tradeoff",
        "description": "Record a Stage 5 engineering trade-off resolution and optional Mermaid schematics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "conflict": {"type": "string"},
                "resolution": {"type": "string"},
                "rationale": {"type": "string"},
                "options_considered": {"type": "array", "items": {"type": "string"}},
                "hydraulic_or_mechanical_mermaid": {"type": "string"},
                "electrical_mermaid": {"type": "string"},
            },
            "required": ["project_path", "conflict", "resolution"],
        },
    },
    {
        "name": "phyre_record_bom_item",
        "description": "Add or update a Stage 6 BOM component with prototype, 1k, and 10k unit costs. Always include datasheet-verified mating interfaces in specification: voltage (DC vs AC), wattage, exact power output connector (e.g. 5.5x2.1mm barrel or 6-pin Molex Mini-Fit), motor shaft diameter/length, bearing bore, or fluid port size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "subsystem": {"type": "string"},
                "item": {"type": "string"},
                "specification": {"type": "string"},
                "proto_qty": {"type": "integer", "default": 1},
                "proto_unit_usd": {"type": "number"},
                "mass_prod_1k_usd": {"type": "number"},
                "mass_prod_10k_usd": {"type": "number"},
                "sourcing_channel": {"type": "string"},
                "notes": {"type": "string"},
                "part_number": {"type": "string", "description": "Verified manufacturer part number (e.g., 'GST60A24-P1J')"},
                "order_url": {"type": "string", "description": "Direct distributor product page URL (not a search URL)"},
                "part_code": {"type": "string", "description": "Unique IKEA-style manual part code (e.g., 'P01', 'C01')"},
                "acquisition_type": {
                    "type": "string",
                    "enum": ["off_the_shelf", "custom_fabricated"],
                    "default": "off_the_shelf",
                    "description": "Whether this item is bought off-the-shelf or fabricated from project CAD/PCB files",
                },
            },
            "required": ["project_path", "subsystem", "item", "specification", "proto_unit_usd", "mass_prod_1k_usd"],
        },
    },
    {
        "name": "phyre_record_validation_test",
        "description": "Record a Stage 7 physical bench validation test closing an OSINT unknown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "name": {"type": "string"},
                "target_unknown": {"type": "string"},
                "test_method": {"type": "string"},
                "pass_criteria": {"type": "string"},
                "estimated_cost_usd": {"type": "number"},
            },
            "required": ["project_path", "name", "target_unknown", "test_method", "pass_criteria"],
        },
    },
    {
        "name": "phyre_check_compliance",
        "description": "Run clean-room compliance check (forbidden binaries/PDFs, VERIFIED source citations, FTO, Red-Team, and physical geometry sanity gates).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Directory or project path"},
                "strict": {"type": "boolean", "default": False},
            },
            "required": ["target"],
        },
    },
    {
        "name": "phyre_lookup_materials",
        "description": "Query built-in commodity raw-material reference costs (USD/kg) for polymers, metals, glass, filtration media, electronics, and battery cells.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": "", "description": "Material name, category, or empty for full catalog"},
            },
        },
    },
    {
        "name": "phyre_set_materials_and_physics",
        "description": "Persist Stage 3 raw material cost floor, consumable raw cost, and governing physics limits directly into project.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "raw_materials": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "material": {"type": "string"},
                            "mass_kg": {"type": "number"},
                            "unit_cost_usd_per_kg": {"type": "number"},
                            "notes": {"type": "string"},
                        },
                        "required": ["material", "mass_kg", "unit_cost_usd_per_kg"],
                    },
                },
                "consumable_raw_cost_usd": {"type": "number"},
                "physics_limits": {"type": "array", "items": {"type": "string"}},
                "category_primer": {
                    "type": "string",
                    "description": "Plain-English general explanation of how machines in this product category normally work: what core parts/subsystems they are composed of, how those parts connect, and what happens inside during operation.",
                },
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "phyre_set_enclosure_and_firmware",
        "description": "Persist Stage 5-6 enclosure dimensions and control state sequence into project.json, then run automated physical geometry and airflow sanity checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "width_mm": {"type": "number"},
                "depth_mm": {"type": "number"},
                "height_mm": {"type": "number"},
                "wall_mm": {"type": "number", "default": 3.2},
                "notes": {"type": "string"},
                "firmware_state_machine": {"type": "array", "items": {"type": "string"}},
                "build_goal": {
                    "type": "string",
                    "enum": ["personal", "small_batch", "mass_production"],
                },
                "design_language": {"type": "string"},
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "phyre_record_assembly_module",
        "description": "Record a standalone IKEA-style subassembly module (M1, M2, M3, or FINAL integration) with atomic numbered steps, part-code callouts, zoom-in connection details, and red-X error-prevention warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "module_id": {"type": "string", "description": "Module code such as 'M1', 'M2', 'M3', or 'FINAL'"},
                "title": {"type": "string", "description": "Plain module title (e.g., 'Base Power & Pump Subassembly')"},
                "outcome_label": {"type": "string", "description": "Name of completed subassembly treated as one unit later"},
                "estimated_minutes": {"type": "integer", "default": 15},
                "is_final_integration": {"type": "boolean", "default": False},
                "input_modules": {"type": "array", "items": {"type": "string"}, "description": "Completed module IDs joined in this module"},
                "parts_used": {"type": "array", "items": {"type": "string"}, "description": "Part codes and counts for this module (e.g., ['P01 x1', 'P06 x4'])"},
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "step_number": {"type": "integer"},
                            "title": {"type": "string"},
                            "action": {"type": "string"},
                            "parts_used": {"type": "array", "items": {"type": "string"}},
                            "zoom_detail": {"type": "string"},
                            "dont_do": {"type": "string"},
                            "check_before_next": {"type": "string"},
                        },
                        "required": ["step_number", "title", "action"],
                    },
                },
            },
            "required": ["project_path", "module_id", "title", "outcome_label", "steps"],
        },
    },
    {
        "name": "phyre_run_retrospective",
        "description": "Self-audit PhyRE's own generated CAD, wiring, firmware, physics checks, and sourcing readiness after a product run; persist anonymized engine learnings locally and emit ENGINE_IMPROVEMENTS.md.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "learnings_path": {"type": "string", "description": "Optional override path for local learnings JSON"},
                "persist_learning": {"type": "boolean", "default": True},
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "phyre_record_interface_contract",
        "description": "Record a typed part-to-part Interface Control Document (ICD) contract (electrical power/signal, mechanical fit, fluid/pneumatic, or thermal path) for automated mating and safety-factor verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "interface_id": {"type": "string", "description": "Unique interface ID (e.g., IF-01)"},
                "domain": {
                    "type": "string",
                    "enum": ["electrical_power", "electrical_signal", "mechanical_fit", "fluid_pneumatic", "thermal_path"],
                },
                "source_part": {"type": "string"},
                "target_part": {"type": "string"},
                "source_spec": {"type": "string"},
                "target_spec": {"type": "string"},
                "max_rating": {"type": "number", "default": 0.0},
                "operating_value": {"type": "number", "default": 0.0},
                "unit": {"type": "string", "default": ""},
                "safety_factor_min": {"type": "number", "default": 1.25},
                "notes": {"type": "string", "default": ""},
            },
            "required": ["project_path", "interface_id", "domain", "source_part", "target_part", "source_spec", "target_spec"],
        },
    },
    {
        "name": "phyre_record_engineering_analysis",
        "description": "Record universal 1D dimensional tolerance stack-up chains (worst-case & root-sum-square) and Failure Mode & Effects Analysis (FMEA) risk items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "tolerance_chains": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "feature_tolerances_mm": {"type": "array", "items": {"type": "number"}},
                            "max_allowable_mm": {"type": "number"},
                            "notes": {"type": "string"},
                        },
                        "required": ["name", "feature_tolerances_mm", "max_allowable_mm"],
                    },
                },
                "fmea_items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "failure_mode": {"type": "string"},
                            "effect": {"type": "string"},
                            "cause": {"type": "string"},
                            "severity": {"type": "integer"},
                            "occurrence": {"type": "integer"},
                            "detection": {"type": "integer"},
                            "hardware_safeguard": {"type": "string"},
                            "verification_test": {"type": "string"},
                        },
                        "required": ["failure_mode", "effect", "cause", "severity", "occurrence", "detection"],
                    },
                },
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "phyre_set_geometry_primitives",
        "description": "Define universal product-agnostic 3D solid primitives (boxes and cylinders with coordinates, tilt, color, and module_id) driving Studio 3D, Exploded 3D, triangulated STL mesh, and cad_starter.py from one single source of truth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "primitives": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "label": {"type": "string"},
                            "shape": {"type": "string", "enum": ["box", "cylinder"]},
                            "x_mm": {"type": "number"},
                            "y_mm": {"type": "number"},
                            "z_mm": {"type": "number"},
                            "sx_mm": {"type": "number"},
                            "sy_mm": {"type": "number"},
                            "sz_mm": {"type": "number"},
                            "axis": {"type": "string", "enum": ["x", "y", "z"]},
                            "tilt_x_deg": {"type": "number"},
                            "color_hex": {"type": "string"},
                            "alpha": {"type": "number"},
                            "module_id": {"type": "string"},
                        },
                        "required": ["label", "shape", "x_mm", "y_mm", "z_mm", "sx_mm", "sy_mm"],
                    },
                },
            },
            "required": ["project_path", "primitives"],
        },
    },
]


def dispatch_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "phyre_init_project":
        pf, project = init_workspace(
            category=args["category"],
            directory=args["directory"],
            anchor_product=args.get("anchor_product", ""),
            target_product_name=args.get("target_product_name", ""),
            target_retail_usd=float(args.get("target_retail_usd", 0.0)),
            build_goal=args.get("build_goal", "small_batch"),
            design_language=args.get("design_language", ""),
            hardware_revision=args.get("hardware_revision", "rev1_bench_rig"),
        )
        return {
            "project_file": str(pf),
            "project_name": project.project_name,
            "build_goal": project.build_goal,
            "osint_plan": build_osint_plan(project.category, project.anchor_product),
        }

    if name == "phyre_project_status":
        project = load_project(args["project_path"])
        return evaluate_stage_gates(project)

    if name == "phyre_generate_osint_plan":
        return build_osint_plan(
            category=args["category"],
            anchor_product=args.get("anchor_product", ""),
            brand=args.get("brand", ""),
            domain=args.get("domain", ""),
        )

    if name == "phyre_lookup_patents":
        return lookup_patents_live(
            query=args["query"],
            limit=int(args.get("limit", 10)),
        )

    if name == "phyre_lookup_fcc":
        return lookup_fcc_id(
            fcc_id=args.get("fcc_id", ""),
            search_term=args.get("search_term", ""),
        )

    if name == "phyre_record_product":
        project = load_project(args["project_path"])
        specs = [EvidenceClaim(**s) for s in args.get("specs", [])]
        prod = ProductTeardown(
            name=args["name"],
            brand=args["brand"],
            model=args.get("model", ""),
            is_anchor=bool(args.get("is_anchor", False)),
            retail_price_usd=float(args.get("retail_price_usd", 0.0)),
            annual_consumable_usd=float(args.get("annual_consumable_usd", 0.0)),
            oem_manufacturers=list(args.get("oem_manufacturers", [])),
            certifications=list(args.get("certifications", [])),
            specs=specs,
            unknowns=list(args.get("unknowns", [])),
        )
        project.products = [p for p in project.products if p.name != prod.name]
        project.products.append(prod)
        save_project(project, args["project_path"])
        return {"recorded": prod.name, "total_products": len(project.products)}

    if name == "phyre_record_patent":
        project = load_project(args["project_path"])
        pt = PatentRecord(
            patent_number=args["patent_number"],
            assignee=args["assignee"],
            title=args["title"],
            claim_elements=list(args.get("claim_elements", [])),
            actively_litigated=bool(args.get("actively_litigated", False)),
            litigation_notes=args.get("litigation_notes", ""),
            fto_risk=args.get("fto_risk", "MEDIUM"),
            design_around=args.get("design_around", ""),
            eliminated_elements=list(args.get("eliminated_elements", [])),
        )
        project.patents = [p for p in project.patents if p.patent_number != pt.patent_number]
        project.patents.append(pt)
        save_project(project, args["project_path"])
        return analyze_patent_fto(project)

    if name == "phyre_calculate_idiot_index":
        raw_items = [RawMaterialItem(**m) for m in args.get("raw_materials", [])]
        return calculate_idiot_index(
            market_retail_usd=float(args["market_retail_usd"]),
            raw_materials=raw_items,
            annual_consumable_retail_usd=float(args.get("annual_consumable_retail_usd", 0.0)),
            annual_consumable_raw_usd=float(args.get("annual_consumable_raw_usd", 0.0)),
        )

    if name == "phyre_record_first_principles":
        project = load_project(args["project_path"])
        fp = FirstPrinciplesProposal(
            id=args["id"],
            title=args["title"],
            incumbent_assumption=args["incumbent_assumption"],
            fundamental_physics=args["fundamental_physics"],
            proposed_solution=args["proposed_solution"],
            expected_gain=args.get("expected_gain", ""),
        )
        project.first_principles_proposals = [
            x for x in project.first_principles_proposals if x.id != fp.id
        ]
        project.first_principles_proposals.append(fp)
        save_project(project, args["project_path"])
        return {
            "recorded": fp.id,
            "next_required_gate": "Run phyre_red_team_audit (Chesterton's Fence) for this proposal.",
        }

    if name == "phyre_red_team_audit":
        project = load_project(args["project_path"])
        audit = RedTeamAudit(
            proposal_id=args["proposal_id"],
            proposal_title=args["proposal_title"],
            why_incumbents_did_not_build_it=args["why_incumbents_did_not_build_it"],
            bucket=args["bucket"],
            verdict=args["verdict"],
            mitigation_or_action=args.get("mitigation_or_action", ""),
        )
        project.red_team_audits = [
            x for x in project.red_team_audits if x.proposal_id != audit.proposal_id
        ]
        project.red_team_audits.append(audit)
        save_project(project, args["project_path"])
        return analyze_red_team_chestertons_fence(project)

    if name == "phyre_analyze_project":
        project = load_project(args["project_path"])
        return run_full_analysis(project)

    if name == "phyre_compile_dossier":
        project = load_project(args["project_path"])
        from pathlib import Path

        out_dir = args.get("output_dir")
        if not out_dir:
            p = Path(args["project_path"])
            out_dir = str(p if p.is_dir() else p.parent)
        compiled = compile_project_artifacts(project, out_dir)
        compiled["launch_ui_command"] = f"phyre ui {out_dir} --no-browser"
        compiled["presentation_instruction"] = (
            "Start the live Build Manual server in the background (`phyre ui <workspace> --no-browser`, which auto-selects "
            "a free port and prints http://127.0.0.1:<port>/), then IMMEDIATELY open that http://127.0.0.1:<port>/ URL "
            "inside the user's built-in AI app browser pane (never just hand the user a static dashboard.html file link "
            "or a wall of 9 raw workspace files). Lead your final reply with the live opened Build Manual."
        )
        return compiled

    if name == "phyre_record_failure_mode":
        project = load_project(args["project_path"])
        fm = FailureMode(
            title=args["title"],
            severity=args["severity"],
            affected_products=list(args.get("affected_products", [])),
            root_cause=args["root_cause"],
            source_signal=args.get("source_signal", ""),
            clean_room_fix=args["clean_room_fix"],
        )
        project.failure_modes = [x for x in project.failure_modes if x.title != fm.title]
        project.failure_modes.append(fm)
        save_project(project, args["project_path"])
        return {"recorded": fm.title, "total_failure_modes": len(project.failure_modes)}

    if name == "phyre_record_subsystem":
        project = load_project(args["project_path"])
        sub = SubsystemComparison(
            subsystem=args["subsystem"],
            incumbent_notes=dict(args.get("incumbent_notes", {})),
            winner_product=args["winner_product"],
            synthesized_approach=args["synthesized_approach"],
        )
        project.subsystems = [x for x in project.subsystems if x.subsystem != sub.subsystem]
        project.subsystems.append(sub)
        save_project(project, args["project_path"])
        return {"recorded": sub.subsystem, "total_subsystems": len(project.subsystems)}

    if name == "phyre_record_tradeoff":
        project = load_project(args["project_path"])
        tr = TradeoffDecision(
            conflict=args["conflict"],
            options_considered=list(args.get("options_considered", [])),
            resolution=args["resolution"],
            rationale=args.get("rationale", ""),
        )
        project.tradeoffs = [x for x in project.tradeoffs if x.conflict != tr.conflict]
        project.tradeoffs.append(tr)
        if args.get("hydraulic_or_mechanical_mermaid"):
            project.hydraulic_or_mechanical_mermaid = args["hydraulic_or_mechanical_mermaid"]
        if args.get("electrical_mermaid"):
            project.electrical_mermaid = args["electrical_mermaid"]
        save_project(project, args["project_path"])
        return {"recorded": tr.conflict, "total_tradeoffs": len(project.tradeoffs)}

    if name == "phyre_record_bom_item":
        project = load_project(args["project_path"])
        item = BOMItem(
            subsystem=args["subsystem"],
            item=args["item"],
            specification=args["specification"],
            proto_qty=int(args.get("proto_qty", 1)),
            proto_unit_usd=float(args["proto_unit_usd"]),
            mass_prod_1k_usd=float(args["mass_prod_1k_usd"]),
            mass_prod_10k_usd=float(args.get("mass_prod_10k_usd", 0.0)),
            sourcing_channel=args.get("sourcing_channel", ""),
            notes=args.get("notes", ""),
            part_number=args.get("part_number", ""),
            order_url=args.get("order_url", ""),
            part_code=args.get("part_code", ""),
            acquisition_type=args.get("acquisition_type", "off_the_shelf"),
        )
        project.bom = [x for x in project.bom if x.item != item.item]
        project.bom.append(item)
        save_project(project, args["project_path"])
        return analyze_bom_economics(project.bom, project.target_retail_usd)

    if name == "phyre_record_validation_test":
        project = load_project(args["project_path"])
        vt = ValidationTest(
            name=args["name"],
            target_unknown=args["target_unknown"],
            test_method=args["test_method"],
            pass_criteria=args["pass_criteria"],
            estimated_cost_usd=float(args.get("estimated_cost_usd", 0.0)),
        )
        project.validation_tests = [x for x in project.validation_tests if x.name != vt.name]
        project.validation_tests.append(vt)
        save_project(project, args["project_path"])
        return {"recorded": vt.name, "total_validation_tests": len(project.validation_tests)}

    if name == "phyre_check_compliance":
        return run_compliance_check(args["target"], strict=bool(args.get("strict", False)))

    if name == "phyre_lookup_materials":
        return {"materials": lookup_material(args.get("query", ""))}

    if name == "phyre_set_materials_and_physics":
        project = load_project(args["project_path"])
        if "raw_materials" in args:
            project.raw_materials = [RawMaterialItem(**m) for m in args["raw_materials"]]
        if "consumable_raw_cost_usd" in args:
            project.consumable_raw_cost_usd = float(args["consumable_raw_cost_usd"])
        if "physics_limits" in args:
            project.physics_limits = list(args["physics_limits"])
        if "category_primer" in args:
            project.category_primer = str(args["category_primer"])
        save_project(project, args["project_path"])
        return {
            "raw_materials_count": len(project.raw_materials),
            "physics_limits_count": len(project.physics_limits),
            "consumable_raw_cost_usd": project.consumable_raw_cost_usd,
            "has_category_primer": bool(project.category_primer.strip()),
        }

    if name == "phyre_set_enclosure_and_firmware":
        project = load_project(args["project_path"])
        if all(k in args for k in ("width_mm", "depth_mm", "height_mm")):
            project.enclosure = EnclosureDimensions(
                width_mm=float(args["width_mm"]),
                depth_mm=float(args["depth_mm"]),
                height_mm=float(args["height_mm"]),
                wall_mm=float(args.get("wall_mm", project.enclosure.wall_mm)),
                notes=args.get("notes", args.get("enclosure_notes", project.enclosure.notes)),
            )
        if "hydraulic_or_mechanical_mermaid" in args:
            project.hydraulic_or_mechanical_mermaid = str(args["hydraulic_or_mechanical_mermaid"])
        if "electrical_mermaid" in args:
            project.electrical_mermaid = str(args["electrical_mermaid"])
        if "firmware_state_machine" in args:
            project.firmware_state_machine = list(args["firmware_state_machine"])
        if "build_goal" in args:
            from .models import normalize_build_goal

            project.build_goal = normalize_build_goal(args["build_goal"])
        if "design_language" in args:
            project.design_language = str(args["design_language"]).strip()
        if "hardware_revision" in args:
            from .models import normalize_hardware_revision

            project.hardware_revision = normalize_hardware_revision(args["hardware_revision"])
        save_project(project, args["project_path"])
        return {
            "build_goal": project.build_goal,
            "design_language": project.design_language,
            "enclosure": {
                "width_mm": project.enclosure.width_mm,
                "depth_mm": project.enclosure.depth_mm,
                "height_mm": project.enclosure.height_mm,
            },
            "physical_sanity": run_physical_sanity_checks(project),
        }

    if name == "phyre_record_assembly_module":
        project = load_project(args["project_path"])
        steps = [AssemblyStep(**st) for st in args.get("steps", [])]
        mod = AssemblyModule(
            module_id=args["module_id"],
            title=args["title"],
            outcome_label=args["outcome_label"],
            estimated_minutes=int(args.get("estimated_minutes", 15)),
            is_final_integration=bool(args.get("is_final_integration", False)),
            input_modules=list(args.get("input_modules", [])),
            parts_used=list(args.get("parts_used", [])),
            steps=steps,
        )
        project.assembly_modules = [m for m in project.assembly_modules if m.module_id != mod.module_id]
        project.assembly_modules.append(mod)
        save_project(project, args["project_path"])
        return {
            "recorded_module": mod.module_id,
            "steps_count": len(mod.steps),
            "total_modules": len(project.assembly_modules),
        }

    if name == "phyre_run_retrospective":
        pf = resolve_project_file(args["project_path"])
        project = load_project(pf)
        return run_retrospective(
            project,
            workspace=pf.parent,
            learnings_path=args.get("learnings_path") or None,
            persist_learning=bool(args.get("persist_learning", True)),
        )

    if name == "phyre_record_interface_contract":
        project = load_project(args["project_path"])
        ic = InterfaceContract(
            interface_id=args["interface_id"],
            domain=args["domain"],
            source_part=args["source_part"],
            target_part=args["target_part"],
            source_spec=args["source_spec"],
            target_spec=args["target_spec"],
            max_rating=float(args.get("max_rating", 0.0)),
            operating_value=float(args.get("operating_value", 0.0)),
            unit=args.get("unit", ""),
            safety_factor_min=float(args.get("safety_factor_min", 1.25)),
            notes=args.get("notes", ""),
        )
        project.interface_contracts = [x for x in project.interface_contracts if x.interface_id != ic.interface_id]
        project.interface_contracts.append(ic)
        save_project(project, args["project_path"])
        return {
            "recorded_interface": ic.interface_id,
            "total_interfaces": len(project.interface_contracts),
            "physical_sanity": run_physical_sanity_checks(project),
        }

    if name == "phyre_record_engineering_analysis":
        project = load_project(args["project_path"])
        for tc_raw in args.get("tolerance_chains", []):
            tc = ToleranceChain(
                name=tc_raw["name"],
                feature_tolerances_mm=[float(x) for x in tc_raw.get("feature_tolerances_mm", [])],
                max_allowable_mm=float(tc_raw["max_allowable_mm"]),
                notes=tc_raw.get("notes", ""),
            )
            project.tolerance_chains = [x for x in project.tolerance_chains if x.name != tc.name]
            project.tolerance_chains.append(tc)
        for fm_raw in args.get("fmea_items", []):
            fi = FMEAItem(
                failure_mode=fm_raw["failure_mode"],
                effect=fm_raw["effect"],
                cause=fm_raw["cause"],
                severity=int(fm_raw.get("severity", 5)),
                occurrence=int(fm_raw.get("occurrence", 3)),
                detection=int(fm_raw.get("detection", 4)),
                hardware_safeguard=fm_raw.get("hardware_safeguard", ""),
                verification_test=fm_raw.get("verification_test", ""),
            )
            project.fmea_items = [x for x in project.fmea_items if x.failure_mode != fi.failure_mode]
            project.fmea_items.append(fi)
        save_project(project, args["project_path"])
        return {
            "tolerance_chains_count": len(project.tolerance_chains),
            "fmea_items_count": len(project.fmea_items),
            "physical_sanity": run_physical_sanity_checks(project),
        }

    if name == "phyre_set_geometry_primitives":
        project = load_project(args["project_path"])
        project.geometry_primitives = [
            SolidPrimitive(
                label=p["label"],
                shape=p.get("shape", "box"),
                x_mm=float(p.get("x_mm", 0.0)),
                y_mm=float(p.get("y_mm", 0.0)),
                z_mm=float(p.get("z_mm", 0.0)),
                sx_mm=float(p.get("sx_mm", 40.0)),
                sy_mm=float(p.get("sy_mm", 40.0)),
                sz_mm=float(p.get("sz_mm", 40.0)),
                axis=p.get("axis", "y"),
                tilt_x_deg=float(p.get("tilt_x_deg", 0.0)),
                color_hex=p.get("color_hex", "#52525b"),
                alpha=float(p.get("alpha", 1.0)),
                module_id=p.get("module_id", "M1"),
            )
            for p in args.get("primitives", [])
        ]
        save_project(project, args["project_path"])
        return {
            "primitives_count": len(project.geometry_primitives),
            "physical_sanity": run_physical_sanity_checks(project),
        }

    raise KeyError(f"Unknown tool: {name}")


def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP message and return a response dict (or None for notifications)."""
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id and expect no reply
    if msg_id is None:
        return None

    try:
        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": {"name": "phyre", "version": __version__},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            try:
                output = dispatch_tool(tool_name, tool_args)
                result = {
                    "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                    "isError": False,
                }
            except Exception as exc:  # noqa: BLE001
                result = {
                    "content": [{"type": "text", "text": f"Error running {tool_name}: {exc}"}],
                    "isError": True,
                }
        elif method == "prompts/list":
            result = {
                "prompts": [
                    {
                        "name": p["name"],
                        "description": p["description"],
                        "arguments": p["arguments"],
                    }
                    for p in STAGE_PROMPTS.values()
                ]
            }
        elif method == "prompts/get":
            prompt_name = params.get("name", "")
            prompt_args = params.get("arguments") or {}
            text = get_prompt_text(prompt_name, prompt_args)
            result = {
                "description": STAGE_PROMPTS[prompt_name]["description"],
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            }
        else:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }

        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    except KeyError as exc:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32602, "message": f"Invalid params: {exc}"},
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32603, "message": str(exc)},
        }


def run_stdio_server(
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
) -> int:
    """Run the newline-delimited JSON-RPC 2.0 MCP server loop over stdio."""
    for raw_line in stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            stdout.write(json.dumps(err) + "\n")
            stdout.flush()
            continue

        resp = handle_jsonrpc_message(msg)
        if resp is not None:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
    return 0
