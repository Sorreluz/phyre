"""Quantitative engineering analyzers: Idiot Index, Patent FTO, constraint audits, and BOM economics."""

from __future__ import annotations

from typing import Any

from .models import (
    BUILD_GOAL_PROFILES,
    BOMItem,
    PhysicalProject,
    RawMaterialItem,
    RedTeamBucket,
    RedTeamVerdict,
    normalize_build_goal,
)
from .physics import run_physical_sanity_checks
from .verification import verify_generated_artifacts


def calculate_idiot_index(
    market_retail_usd: float,
    raw_materials: list[RawMaterialItem],
    annual_consumable_retail_usd: float = 0.0,
    annual_consumable_raw_usd: float = 0.0,
) -> dict[str, Any]:
    """Compute price-to-raw-material ratio (Idiot Index) for hardware and consumables."""
    raw_floor = round(sum(item.raw_cost_usd for item in raw_materials), 2)
    hardware_index = (
        round(market_retail_usd / raw_floor, 2) if raw_floor > 0 and market_retail_usd > 0 else None
    )
    consumable_index = (
        round(annual_consumable_retail_usd / annual_consumable_raw_usd, 2)
        if annual_consumable_raw_usd > 0 and annual_consumable_retail_usd > 0
        else None
    )

    interpretation = "Insufficient raw material data."
    if hardware_index is not None:
        if hardware_index >= 12.0:
            interpretation = (
                "High ratio (>=12x): substantial spread between raw material floor and retail price."
            )
        elif hardware_index >= 6.0:
            interpretation = (
                "Moderate ratio (6-12x): typical electromechanical retail margin structure."
            )
        else:
            interpretation = (
                "Low ratio (<6x): narrow material spread; differentiation requires functional or efficiency gains."
            )

    consumable_note = ""
    if consumable_index is not None and consumable_index >= 15.0:
        consumable_note = (
            f"Consumable ratio is {consumable_index}x over raw media cost; "
            "open-standard or refillable media can reduce recurring user cost."
        )

    return {
        "hardware_market_retail_usd": market_retail_usd,
        "hardware_raw_material_floor_usd": raw_floor,
        "hardware_idiot_index": hardware_index,
        "hardware_interpretation": interpretation,
        "consumable_annual_retail_usd": annual_consumable_retail_usd,
        "consumable_raw_material_floor_usd": annual_consumable_raw_usd,
        "consumable_idiot_index": consumable_index,
        "consumable_note": consumable_note,
        "breakdown": [
            {
                "material": m.material,
                "mass_kg": m.mass_kg,
                "usd_per_kg": m.unit_cost_usd_per_kg,
                "raw_cost_usd": m.raw_cost_usd,
            }
            for m in raw_materials
        ],
    }


def analyze_patent_fto(project: PhysicalProject) -> dict[str, Any]:
    """Evaluate All-Elements Rule design-around coverage across logged patents."""
    assessments = []
    blockers = []

    for pt in project.patents:
        total_elements = len(pt.claim_elements)
        eliminated = len(pt.eliminated_elements)
        if pt.fto_risk == "EXPIRED_OR_PUBLIC":
            status = "CLEAR_PUBLIC_DOMAIN"
        elif total_elements > 0 and eliminated >= 1 and pt.design_around:
            status = "DESIGN_AROUND_PROPOSED"
        elif pt.fto_risk in ("CRITICAL", "HIGH"):
            status = "BLOCKER_NEEDS_DESIGN_AROUND"
            blockers.append(pt.patent_number)
        else:
            status = "MONITOR"

        assessments.append(
            {
                "patent_number": pt.patent_number,
                "assignee": pt.assignee,
                "fto_risk": pt.fto_risk,
                "actively_litigated": pt.actively_litigated,
                "claim_elements_count": total_elements,
                "eliminated_elements_count": eliminated,
                "eliminated_elements": pt.eliminated_elements,
                "status": status,
                "design_around": pt.design_around,
            }
        )

    return {
        "total_patents": len(project.patents),
        "litigated_patents": [p.patent_number for p in project.patents if p.actively_litigated],
        "blockers": blockers,
        "assessments": assessments,
        "legal_disclaimer": (
            "Technical screening aid only; not legal advice. "
            "Obtain formal patent counsel review before commercial manufacturing or sale."
        ),
    }


def analyze_red_team_chestertons_fence(project: PhysicalProject) -> dict[str, Any]:
    """Audit Stage 4 constraint coverage and classify outcomes across the 4 buckets."""
    audit_by_id = {a.proposal_id: a for a in project.red_team_audits}
    bucket_counts: dict[str, int] = {b.value: 0 for b in RedTeamBucket}
    verdict_counts: dict[str, int] = {v.value: 0 for v in RedTeamVerdict}

    for audit in project.red_team_audits:
        if audit.bucket in bucket_counts:
            bucket_counts[audit.bucket] += 1
        if audit.verdict in verdict_counts:
            verdict_counts[audit.verdict] += 1

    missing = [
        {"id": fp.id, "title": fp.title}
        for fp in project.first_principles_proposals
        if fp.id not in audit_by_id
    ]

    return {
        "proposals_total": len(project.first_principles_proposals),
        "audits_completed": len(project.red_team_audits),
        "missing_audits": missing,
        "gate_passed": len(project.first_principles_proposals) > 0 and len(missing) == 0,
        "bucket_breakdown": bucket_counts,
        "verdict_breakdown": verdict_counts,
        "audits": [
            {
                "proposal_id": a.proposal_id,
                "title": a.proposal_title,
                "bucket": a.bucket,
                "verdict": a.verdict,
                "why_incumbents_skipped": a.why_incumbents_did_not_build_it,
                "action": a.mitigation_or_action,
            }
            for a in project.red_team_audits
        ],
    }


def analyze_bom_economics(
    bom: list[BOMItem],
    target_retail_usd: float = 0.0,
) -> dict[str, Any]:
    """Compute BOM rollups across prototype, 1k, and 10k tiers plus channel margin thresholds."""
    proto_total = round(sum(b.proto_total_usd for b in bom), 2)
    mass_1k_total = round(sum(b.mass_prod_1k_usd for b in bom), 2)
    mass_10k_total = round(
        sum(
            b.mass_prod_10k_usd if b.mass_prod_10k_usd > 0 else round(b.mass_prod_1k_usd * 0.78, 2)
            for b in bom
        ),
        2,
    )

    by_subsystem: dict[str, dict[str, float]] = {}
    for b in bom:
        sub = by_subsystem.setdefault(
            b.subsystem, {"proto_usd": 0.0, "mass_1k_usd": 0.0, "mass_10k_usd": 0.0}
        )
        sub["proto_usd"] = round(sub["proto_usd"] + b.proto_total_usd, 2)
        sub["mass_1k_usd"] = round(sub["mass_1k_usd"] + b.mass_prod_1k_usd, 2)
        est_10k = b.mass_prod_10k_usd if b.mass_prod_10k_usd > 0 else round(b.mass_prod_1k_usd * 0.78, 2)
        sub["mass_10k_usd"] = round(sub["mass_10k_usd"] + est_10k, 2)

    dtc_viable_retail_1k = round(mass_1k_total * 3.2, 2)
    wholesale_viable_retail_1k = round(mass_1k_total * 4.5, 2)
    dtc_viable_retail_10k = round(mass_10k_total * 3.2, 2)

    gross_margin_1k = (
        round((target_retail_usd - mass_1k_total) / target_retail_usd * 100.0, 1)
        if target_retail_usd > 0 and mass_1k_total > 0
        else None
    )
    gross_margin_10k = (
        round((target_retail_usd - mass_10k_total) / target_retail_usd * 100.0, 1)
        if target_retail_usd > 0 and mass_10k_total > 0
        else None
    )

    channel_verdict = "Set target_retail_usd to evaluate distribution margin thresholds."
    if target_retail_usd > 0 and mass_1k_total > 0:
        if target_retail_usd >= wholesale_viable_retail_1k:
            channel_verdict = "Meets both DTC (3.2x) and wholesale retail (4.5x) thresholds at 1k volume."
        elif target_retail_usd >= dtc_viable_retail_1k:
            channel_verdict = "Meets DTC threshold (3.2x) at 1k volume; requires 10k volume for wholesale retail."
        elif target_retail_usd >= dtc_viable_retail_10k:
            channel_verdict = "Below 3.2x threshold at 1k volume; meets DTC threshold at 10k volume."
        else:
            channel_verdict = (
                f"Unit BOM exceeds 3.2x DTC threshold at ${target_retail_usd:.0f} retail; increase price or reduce BOM."
            )

    return {
        "line_items": len(bom),
        "prototype_1_unit_usd": proto_total,
        "mass_prod_1k_unit_usd": mass_1k_total,
        "mass_prod_10k_unit_usd": mass_10k_total,
        "target_retail_usd": target_retail_usd,
        "gross_margin_1k_pct": gross_margin_1k,
        "gross_margin_10k_pct": gross_margin_10k,
        "recommended_dtc_retail_1k_usd": dtc_viable_retail_1k,
        "recommended_wholesale_retail_1k_usd": wholesale_viable_retail_1k,
        "channel_verdict": channel_verdict,
        "by_subsystem": by_subsystem,
    }


def run_full_analysis(project: PhysicalProject) -> dict[str, Any]:
    """Run all quantitative PhyRE engineering analyzers in one call."""
    anchor = next((p for p in project.products if p.is_anchor), None) or (
        project.products[0] if project.products else None
    )
    anchor_retail = anchor.retail_price_usd if anchor else project.target_retail_usd
    anchor_consumable = anchor.annual_consumable_usd if anchor else 0.0

    bom_econ = analyze_bom_economics(project.bom, project.target_retail_usd)
    sanity = run_physical_sanity_checks(project)
    code_verif = verify_generated_artifacts(project)
    goal = normalize_build_goal(project.build_goal)
    profile = BUILD_GOAL_PROFILES[goal]
    landed_1k = (
        sanity["landed_cost_1k"]["estimated_landed_1k_usd"]
        if sanity.get("landed_cost_1k")
        else bom_econ["mass_prod_1k_unit_usd"]
    )
    cost_lookup = {
        "prototype_1_unit_usd": bom_econ["prototype_1_unit_usd"],
        "estimated_landed_1k_usd": landed_1k,
        "mass_prod_10k_unit_usd": bom_econ["mass_prod_10k_unit_usd"],
    }

    return {
        "project": project.project_name,
        "target_product": project.target_product_name,
        "build_goal": {
            "goal": goal,
            "label": profile["label"],
            "fabrication_path": profile["fabrication_path"],
            "parts_strategy": profile["parts_strategy"],
            "primary_cost_label": profile["primary_cost_label"],
            "primary_cost_usd": cost_lookup[profile["primary_cost_key"]],
            "design_language": project.design_language,
        },
        "idiot_index": calculate_idiot_index(
            market_retail_usd=anchor_retail,
            raw_materials=project.raw_materials,
            annual_consumable_retail_usd=anchor_consumable,
            annual_consumable_raw_usd=project.consumable_raw_cost_usd,
        ),
        "patent_fto": analyze_patent_fto(project),
        "chestertons_fence_red_team": analyze_red_team_chestertons_fence(project),
        "bom_economics": bom_econ,
        "physical_sanity": sanity,
        "code_verification": code_verif,
    }
