"""Automated Clean-Room & Provenance Compliance Checker for PhyRE repositories and projects."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import Confidence
from .physics import run_physical_sanity_checks
from .pipeline import PROJECT_FILENAME, evaluate_stage_gates, load_project
from .verification import verify_generated_artifacts

# File extensions forbidden in clean-room public OSINT repositories:
# blocks copyrighted PDF manuals, third-party binary CAD exports, PCB Gerbers, and firmware dumps.
FORBIDDEN_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pdf",
        ".doc",
        ".docx",
        ".step",
        ".stp",
        ".iges",
        ".igs",
        ".sldprt",
        ".sldasm",
        ".f3d",
        ".dwg",
        ".dxf",
        ".stl",
        ".gbr",
        ".gerber",
        ".bin",
        ".hex",
        ".elf",
        ".fw",
        ".apk",
        ".ipa",
        ".zip",
        ".rar",
        ".7z",
    }
)

IGNORED_DIRS: frozenset[str] = frozenset(
    {".git", "__pycache__", ".venv", "venv", "node_modules", "dist", "build"}
)


def scan_forbidden_files(root: str | Path) -> list[str]:
    """Return relative paths of any forbidden proprietary/binary files under root."""
    base = Path(root).resolve()
    violations: list[str] = []
    if base.is_file():
        if base.suffix.lower() in FORBIDDEN_EXTENSIONS:
            return [base.name]
        return []

    for path in sorted(base.rglob("*")):
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in FORBIDDEN_EXTENSIONS:
            violations.append(str(path.relative_to(base)))
    return violations


def check_project_provenance(
    project_path: str | Path,
    strict: bool = False,
) -> dict[str, Any]:
    """Verify clean-room provenance, source attribution, FTO design-arounds, and Red-Team gates."""
    project = load_project(project_path)
    gates = evaluate_stage_gates(project)

    missing_sources: list[str] = []
    for prod in project.products:
        for spec in prod.specs:
            if spec.confidence == Confidence.VERIFIED.value and not spec.source.strip():
                missing_sources.append(f"{prod.name} -> {spec.attribute}")

    errors: list[str] = []
    if missing_sources:
        errors.append(
            f"VERIFIED claims missing public source attribution: {missing_sources}"
        )
    for w in gates["warnings"]:
        errors.append(w)
    if strict and gates["stages_completed"] < gates["stages_total"]:
        incomplete = [s["name"] for s in gates["stages"] if not s["complete"]]
        errors.append(
            f"Incomplete stages ({gates['stages_completed']}/{gates['stages_total']}): {incomplete}"
        )

    physics = run_physical_sanity_checks(project)
    for issue in physics["issues"]:
        if issue["severity"] == "ERROR":
            errors.append(f"Physical sanity error ({issue['check']}): {issue['message']}")

    code_verif = verify_generated_artifacts(project)
    for err in code_verif["cad_script"]["errors"]:
        errors.append(f"Generated enclosure script error: {err}")
    for err in code_verif["firmware_cpp"]["errors"]:
        errors.append(f"Generated firmware compile error: {err}")

    return {
        "project": project.project_name,
        "path": str(project_path),
        "passed": len(errors) == 0,
        "stages_completed": gates["stages_completed"],
        "stages_total": gates["stages_total"],
        "missing_sources": missing_sources,
        "physical_errors": physics["error_count"],
        "physical_warnings": physics["warning_count"],
        "code_verification": code_verif,
        "errors": errors,
    }


def run_compliance_check(
    target: str | Path,
    strict: bool = False,
) -> dict[str, Any]:
    """Run full clean-room compliance scan across a repository or single project directory."""
    root = Path(target).resolve()
    forbidden_files = scan_forbidden_files(root)

    project_files: list[Path] = []
    if root.is_file() and root.name == PROJECT_FILENAME:
        project_files = [root]
    elif (root / PROJECT_FILENAME).exists():
        project_files = [root / PROJECT_FILENAME]
    else:
        for pf in sorted(root.rglob(PROJECT_FILENAME)):
            if any(part in IGNORED_DIRS for part in pf.parts):
                continue
            project_files.append(pf)

    project_checks = [check_project_provenance(pf, strict=strict) for pf in project_files]

    passed = len(forbidden_files) == 0 and all(c["passed"] for c in project_checks)
    return {
        "target": str(root),
        "strict": strict,
        "passed": passed,
        "forbidden_files": forbidden_files,
        "projects_checked": len(project_checks),
        "project_results": project_checks,
    }
