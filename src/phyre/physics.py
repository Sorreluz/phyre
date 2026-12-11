"""Automated physical sanity checks: geometry fit, loaded airflow, power headroom, and landed cost."""

from __future__ import annotations

import re
from typing import Any

from .models import PhysicalProject

# Patterns to extract dimensional claims from specifications so impossible fits are caught automatically.
_DIM_3D_RE = re.compile(r"(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*mm")
_FAN_ARRAY_RE = re.compile(r"(\d+)\s*[xX×]\s*(\d{2,3})\s*mm\b")
_WATT_RE = re.compile(r"\((\d{2,4})\s*W\)|(\d{2,4})\s*W\b")
_CFM_RE = re.compile(r"(?:>=|≥)?\s*(\d{2,4})\s*CFM", re.IGNORECASE)


def check_geometry_fit(project: PhysicalProject) -> list[dict[str, Any]]:
    """Verify major specified sub-components fit inside the declared enclosure envelope."""
    enc = project.enclosure
    inner_w = enc.width_mm - 2.0 * enc.wall_mm
    inner_d = enc.depth_mm - 2.0 * enc.wall_mm
    inner_h = enc.height_mm - 2.0 * enc.wall_mm
    inner_sorted = sorted([inner_w, inner_d, inner_h])

    issues: list[dict[str, Any]] = []

    for item in project.bom:
        text = f"{item.item} {item.specification}"

        # 1. Check explicit 3D component boxes (e.g., 305x406x50mm filter panels)
        for m in _DIM_3D_RE.finditer(text):
            dims = sorted([float(m.group(1)), float(m.group(2)), float(m.group(3))])
            # Each sorted dimension of a single internal part must fit inside the sorted inner enclosure
            if any(part_d > enc_d for part_d, enc_d in zip(dims, inner_sorted)):
                issues.append(
                    {
                        "check": "geometry_fit",
                        "severity": "ERROR",
                        "component": item.item,
                        "message": (
                            f"Component dimensions ({m.group(1)} x {m.group(2)} x {m.group(3)} mm) "
                            f"exceed internal enclosure envelope ({inner_w:.1f} x {inner_d:.1f} x {inner_h:.1f} mm)."
                        ),
                    }
                )
            elif item.proto_qty >= 2 and any(k in text.lower() for k in ("panel", "filter")):
                # Dual opposing side panels require the panel's width (middle dimension) to fit the side depth
                side_span = min(inner_w, inner_d)
                if dims[1] > side_span:
                    issues.append(
                        {
                            "check": "geometry_fit",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"Opposing pair of panels ({dims[1]:.0f} mm wide) exceeds the enclosure's "
                                f"shorter side span ({side_span:.1f} mm)."
                            ),
                        }
                    )

        # 2. Check parallel fan arrays (e.g., 6x 140mm fans -> 2x3 = 280x420mm footprint)
        for m in _FAN_ARRAY_RE.finditer(text):
            count = int(m.group(1))
            dia = float(m.group(2))
            if "fan" in text.lower() and count >= 2:
                # Best rectangular grid for count fans (e.g., 6 -> 2x3, 4 -> 2x2, 2 -> 1x2)
                rows = 1
                for r in range(1, int(count**0.5) + 1):
                    if count % r == 0:
                        rows = r
                cols = count // rows
                req_short = rows * dia
                req_long = cols * dia
                top_short, top_long = sorted([inner_w, inner_d])
                if req_short > top_short or req_long > top_long:
                    issues.append(
                        {
                            "check": "fan_array_fit",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"{count} fans at {dia:.0f} mm ({rows}x{cols} grid needs "
                                f"{req_short:.0f} x {req_long:.0f} mm) do not fit inside top footprint "
                                f"({top_short:.1f} x {top_long:.1f} mm)."
                            ),
                        }
                    )

    return issues


def check_airflow_and_power(project: PhysicalProject) -> list[dict[str, Any]]:
    """Sanity-check loaded fan airflow derating and power supply wattage headroom."""
    issues: list[dict[str, Any]] = []

    # Check if air-mover BOM item claims open-air CFM and compare against target airflow claims
    total_open_air_cfm = 0.0
    psu_watts = 0.0

    for item in project.bom:
        text = f"{item.item} {item.specification}"
        lower = text.lower()
        if "fan" in lower:
            cfm_match = _CFM_RE.search(text)
            if cfm_match:
                per_fan = float(cfm_match.group(1))
                total_open_air_cfm += per_fan * max(item.proto_qty, 1)
        if any(k in lower for k in ("power supply", "adapter", "psu")):
            for wm in _WATT_RE.finditer(text):
                val = float(wm.group(1) or wm.group(2))
                psu_watts = max(psu_watts, val)

    # Under dense particulate filter resistance, axial fans typically deliver ~50-65% of open-air CFM
    if total_open_air_cfm > 0:
        realistic_loaded_max_cfm = round(total_open_air_cfm * 0.65, 1)
        target_blob = " ".join(
            [t.pass_criteria for t in project.validation_tests]
            + [f.clean_room_fix for f in project.failure_modes]
        )
        claimed = [float(m.group(1)) for m in _CFM_RE.finditer(target_blob)]
        if claimed:
            max_claimed = max(claimed)
            if max_claimed > realistic_loaded_max_cfm:
                issues.append(
                    {
                        "check": "airflow_derating",
                        "severity": "WARNING",
                        "component": "Air Mover",
                        "message": (
                            f"Target airflow ({max_claimed:.0f} cubic feet per minute) exceeds realistic "
                            f"loaded axial capacity (~{realistic_loaded_max_cfm:.0f} cubic feet per minute, "
                            f"65% of {total_open_air_cfm:.0f} open-air rating under dense filter resistance). "
                            "Lower the target rating, add fans, or switch to higher-pressure blowers."
                        ),
                    }
                )

    if project.bom and psu_watts == 0 and any(
        b.subsystem.lower() in ("electronics", "air mover", "hydraulics") for b in project.bom
    ):
        issues.append(
            {
                "check": "power_supply",
                "severity": "WARNING",
                "component": "Power Supply",
                "message": "No power supply wattage detected in the parts list; specify rated watts to verify headroom.",
            }
        )

    return issues


def estimate_landed_factory_cost(mass_1k_parts_usd: float) -> dict[str, float]:
    """Estimate realistic landed unit cost beyond bare parts (assembly, freight, duties, warranty buffer)."""
    assembly_and_test = round(max(6.0, mass_1k_parts_usd * 0.12), 2)
    freight_and_duty = round(max(8.0, mass_1k_parts_usd * 0.14), 2)
    warranty_reserve = round(mass_1k_parts_usd * 0.05, 2)
    landed_total = round(mass_1k_parts_usd + assembly_and_test + freight_and_duty + warranty_reserve, 2)
    return {
        "parts_only_1k_usd": round(mass_1k_parts_usd, 2),
        "assembly_and_test_usd": assembly_and_test,
        "freight_and_duty_usd": freight_and_duty,
        "warranty_reserve_usd": warranty_reserve,
        "estimated_landed_1k_usd": landed_total,
    }


def run_physical_sanity_checks(project: PhysicalProject) -> dict[str, Any]:
    """Run all automated physical reality checks on a project specification."""
    issues = check_geometry_fit(project) + check_airflow_and_power(project)
    errors = [i for i in issues if i["severity"] == "ERROR"]
    warnings = [i for i in issues if i["severity"] == "WARNING"]

    parts_1k = round(sum(b.mass_prod_1k_usd for b in project.bom), 2)
    landed = estimate_landed_factory_cost(parts_1k) if parts_1k > 0 else None

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "issues": issues,
        "landed_cost_1k": landed,
    }
