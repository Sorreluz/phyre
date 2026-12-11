"""7-Stage Physical Reverse Engineering workspace manager and stage gate validator."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .models import (
    BuildGoal,
    Confidence,
    HardwareRevision,
    PhysicalProject,
    RedTeamVerdict,
    normalize_build_goal,
    normalize_hardware_revision,
)

PROJECT_FILENAME = "project.json"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return slug or "physical-project"


def resolve_project_file(path: str | Path) -> Path:
    p = Path(path)
    if p.suffix.lower() == ".json":
        return p
    return p / PROJECT_FILENAME


def init_workspace(
    category: str,
    directory: str | Path,
    anchor_product: str = "",
    target_product_name: str = "",
    target_retail_usd: float = 0.0,
    build_goal: str = BuildGoal.SMALL_BATCH.value,
    design_language: str = "",
    hardware_revision: str = HardwareRevision.REV1_BENCH_RIG.value,
) -> tuple[Path, PhysicalProject]:
    """Create a new 7-stage Physical RE project workspace."""
    workspace = Path(directory)
    workspace.mkdir(parents=True, exist_ok=True)

    normalized_goal = normalize_build_goal(build_goal)
    normalized_rev = normalize_hardware_revision(hardware_revision)
    project_name = slugify(target_product_name or category)
    project = PhysicalProject(
        project_name=project_name,
        category=category,
        anchor_product=anchor_product,
        target_product_name=target_product_name or f"Open-{slugify(category).upper()}",
        target_retail_usd=target_retail_usd,
        build_goal=normalized_goal,
        hardware_revision=normalized_rev,
        design_language=design_language.strip(),
    )

    project_file = workspace / PROJECT_FILENAME
    save_project(project, project_file)
    return project_file, project


def load_project(path: str | Path) -> PhysicalProject:
    project_file = resolve_project_file(path)
    raw = json.loads(project_file.read_text(encoding="utf-8"))
    return PhysicalProject.from_dict(raw)


def save_project(project: PhysicalProject, path: str | Path) -> Path:
    project_file = resolve_project_file(path)
    project_file.parent.mkdir(parents=True, exist_ok=True)
    project_file.write_text(
        json.dumps(project.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return project_file


def evaluate_stage_gates(project: PhysicalProject) -> dict[str, Any]:
    """Evaluate completion, evidence coverage, and mandatory engineering gates across all 7 stages."""
    # Evidence counts across all product teardowns
    verified = inferred = unknown_specs = 0
    explicit_unknowns = 0
    for p in project.products:
        explicit_unknowns += len(p.unknowns)
        for s in p.specs:
            if s.confidence == Confidence.VERIFIED.value:
                verified += 1
            elif s.confidence == Confidence.INFERRED.value:
                inferred += 1
            else:
                unknown_specs += 1

    # Stage 4 mandatory gate: every First-Principles proposal must be Red-Teamed!
    audited_ids = {a.proposal_id for a in project.red_team_audits}
    unaudited_proposals = [
        fp.id for fp in project.first_principles_proposals if fp.id not in audited_ids
    ]

    # Stage 2 FTO gate: every CRITICAL/HIGH patent should have a design-around eliminating >= 1 element
    unmitigated_patents = [
        pt.patent_number
        for pt in project.patents
        if pt.fto_risk in ("CRITICAL", "HIGH")
        and (not pt.design_around or not pt.eliminated_elements)
    ]

    stages = [
        {
            "stage": 1,
            "name": "OSINT Deconstruction",
            "complete": len(project.products) >= 1 and len(project.failure_modes) >= 1,
            "summary": f"{len(project.products)} products, {len(project.failure_modes)} failure modes",
        },
        {
            "stage": 2,
            "name": "Subsystem Matrix & Patent FTO Fence",
            "complete": len(project.subsystems) >= 1
            and len(project.patents) >= 1
            and len(unmitigated_patents) == 0,
            "summary": f"{len(project.subsystems)} subsystems, {len(project.patents)} patents ({len(unmitigated_patents)} unmitigated high-risk)",
        },
        {
            "stage": 3,
            "name": "First-Principles & Idiot-Index Audit",
            "complete": len(project.raw_materials) >= 1
            and len(project.first_principles_proposals) >= 1,
            "summary": f"{len(project.raw_materials)} raw material entries, {len(project.first_principles_proposals)} proposals",
        },
        {
            "stage": 4,
            "name": "Chesterton's Fence / Red-Team Audit",
            "complete": len(project.first_principles_proposals) >= 1
            and len(unaudited_proposals) == 0,
            "summary": f"{len(project.red_team_audits)}/{len(project.first_principles_proposals)} proposals audited",
        },
        {
            "stage": 5,
            "name": "Clean-Room Synthesis & Trade-offs",
            "complete": len(project.tradeoffs) >= 1
            and bool(project.hydraulic_or_mechanical_mermaid or project.electrical_mermaid),
            "summary": f"{len(project.tradeoffs)} trade-offs resolved",
        },
        {
            "stage": 6,
            "name": "Hardware-as-Code (BOM + CAD)",
            "complete": len(project.bom) >= 1,
            "summary": f"{len(project.bom)} BOM line items",
        },
        {
            "stage": 7,
            "name": "Physical Validation Plan",
            "complete": len(project.validation_tests) >= 1,
            "summary": f"{len(project.validation_tests)} bench validation tests",
        },
    ]

    rejected_count = sum(
        1 for a in project.red_team_audits if a.verdict == RedTeamVerdict.REJECT.value
    )
    hardened_count = sum(
        1
        for a in project.red_team_audits
        if a.verdict == RedTeamVerdict.KEEP_HARDENED.value
    )

    warnings: list[str] = []
    if unaudited_proposals:
        warnings.append(
            f"Chesterton's Fence gate incomplete: unaudited proposals {unaudited_proposals}"
        )
    if unmitigated_patents:
        warnings.append(
            f"Patent FTO gate incomplete: unmitigated CRITICAL/HIGH patents {unmitigated_patents}"
        )
    if project.products and explicit_unknowns == 0:
        warnings.append(
            "No physical unknowns logged yet — OSINT always has a ~15-25% physical gap; log explicit unknowns."
        )

    completed = sum(1 for s in stages if s["complete"])
    return {
        "project_name": project.project_name,
        "category": project.category,
        "target_product": project.target_product_name,
        "stages_completed": completed,
        "stages_total": len(stages),
        "stages": stages,
        "evidence": {
            "verified_claims": verified,
            "inferred_claims": inferred,
            "unknown_claims": unknown_specs,
            "explicit_physical_unknowns": explicit_unknowns,
        },
        "red_team_summary": {
            "total_audits": len(project.red_team_audits),
            "hardened": hardened_count,
            "rejected": rejected_count,
            "unaudited_proposals": unaudited_proposals,
        },
        "warnings": warnings,
        "ready_for_prototyping": completed == len(stages) and not warnings,
    }
