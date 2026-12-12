"""Universal Engineering, Math & Physics Kernel for PhyRE.

Applies domain-independent conservation laws and systems-engineering checks to any physical product:
1. Conservation of Energy, Ohm's Law, Ampacity & Steady-State Thermal Equilibrium (Newton's Law of Cooling)
2. Classical Rotational Mechanics (P = tau * omega conservation)
3. Conservation of Space (3D packing density) & 1D Tolerance Stack-Up (Worst-Case and Root-Sum-Square)
4. Universal Typed Interface Control Document (ICD) Graph Solver (mating & safety-factor margins)
5. Failure Mode & Effects Analysis (FMEA Risk Priority Number) & Design for Manufacturing/Assembly (DFMA)
"""

from __future__ import annotations

import math
import re
from typing import Any

from .models import PhysicalProject

_DIM_3D_RE = re.compile(r"(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*mm")
_WATT_RE = re.compile(r"\((\d{1,4}(?:\.\d+)?)\s*W\)|\b(\d{1,4}(?:\.\d+)?)\s*W\b")
_VOLT_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*V(?:DC|AC)?\b", re.IGNORECASE)
_AMP_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*A\b")
_RPM_RE = re.compile(r"\b(\d{2,5})\s*RPM\b", re.IGNORECASE)
_TORQUE_NM_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*N[\s·\-]*m\b", re.IGNORECASE)
_TORQUE_NCM_RE = re.compile(r"\b(\d{1,4}(?:\.\d+)?)\s*N[\s·\-]*cm\b", re.IGNORECASE)
_METRIC_FASTENER_RE = re.compile(r"\b(M[2-8])\b")
_MM_NUM_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*mm\b", re.IGNORECASE)
_FRAC_IN_RE = re.compile(r"\b(1/8|1/4|3/8|1/2|5/16)\s*(?:-?\s*in(?:ch)?|\")", re.IGNORECASE)


def recommend_copper_wire_awg(current_amps: float) -> str:
    """Return conservative chassis-wiring copper gauge (with 1.25x continuous safety margin)."""
    design_a = current_amps * 1.25
    if design_a <= 2.0:
        return "22 AWG"
    if design_a <= 4.0:
        return "20 AWG"
    if design_a <= 7.0:
        return "18 AWG"
    if design_a <= 11.0:
        return "16 AWG"
    if design_a <= 17.0:
        return "14 AWG"
    if design_a <= 25.0:
        return "12 AWG"
    return "10 AWG"


def evaluate_electrical_and_thermal(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply Ohm's Law (I = P/V), connector ampacity limits, and steady-state thermal equilibrium (dT = Q / hA)."""
    issues: list[dict[str, Any]] = []

    psu_watts = 0.0
    psu_volts = 0.0
    psu_amps = 0.0
    psu_uses_barrel = False
    active_load_watts = 0.0
    has_active_cooling = False
    has_metal_chassis = False

    for item in project.bom:
        name_low = item.item.lower()
        text = f"{item.item} {item.specification}"
        low = text.lower()

        if any(k in low for k in ("fan", "blower", "heatsink", "heat sink", "louver", "cooling vent")):
            has_active_cooling = True
        if any(k in low for k in ("aluminum", "aluminium", "steel", "metal")):
            has_metal_chassis = True

        if any(k in name_low for k in ("power supply", "adapter", "psu", "power brick", "desktop supply")):
            watts = [float(m.group(1) or m.group(2)) for m in _WATT_RE.finditer(text)]
            if watts:
                psu_watts = max(psu_watts, max(watts))
            volts = [
                float(m.group(1))
                for m in _VOLT_RE.finditer(text)
                if float(m.group(1)) not in (110.0, 115.0, 120.0, 220.0, 230.0, 240.0)
            ]
            if volts:
                psu_volts = max(psu_volts, max(volts))
            amps = [float(m.group(1)) for m in _AMP_RE.finditer(text)]
            if amps:
                psu_amps = max(psu_amps, max(amps))
            if any(k in low for k in ("barrel", "2.1x5.5", "5.5x2.1", "5.5x2.5", "-p1j")):
                psu_uses_barrel = True
        elif any(k in name_low for k in ("pump", "solenoid", "valve", "fan", "fans", "heater", "motor", "uv")):
            watts = [float(m.group(1) or m.group(2)) for m in _WATT_RE.finditer(text)]
            if watts:
                active_load_watts += max(watts) * max(item.proto_qty, 1)

    total_elec_watts = round(active_load_watts + (5.0 if active_load_watts > 0 else 0.0), 1)
    bus_current_a = round(total_elec_watts / psu_volts, 2) if psu_volts > 0 and total_elec_watts > 0 else 0.0
    wire_gauge = recommend_copper_wire_awg(bus_current_a) if bus_current_a > 0 else "N/A"

    # Ohm's Law ampacity check: DC barrel plugs overheat above ~5 A continuous
    if psu_uses_barrel and bus_current_a > 5.5:
        issues.append(
            {
                "check": "connector_ampacity_exceeded",
                "severity": "ERROR",
                "component": "Main Power Connector",
                "message": (
                    f"Calculated continuous bus current ({bus_current_a:.1f} A at {psu_volts:g} V) "
                    "exceeds standard DC barrel jack ampacity (~5 A max). Upgrade to a multi-pin "
                    "Molex Mini-Fit, XT60, or screw-terminal power input."
                ),
            }
        )

    if psu_amps > 0 and bus_current_a > psu_amps:
        issues.append(
            {
                "check": "ohm_current_budget",
                "severity": "ERROR",
                "component": "Power Supply Current",
                "message": (
                    f"Estimated peak load current ({bus_current_a:.1f} A = {total_elec_watts:.0f} W / {psu_volts:g} V) "
                    f"exceeds declared power supply current rating ({psu_amps:g} A)."
                ),
            }
        )

    # Second Law / Newton's Law of Cooling: steady-state internal temperature rise dT = Q_waste / (h * A)
    enc = project.enclosure
    w_m = max(enc.width_mm, 10.0) / 1000.0
    d_m = max(enc.depth_mm, 10.0) / 1000.0
    h_m = max(enc.height_mm, 10.0) / 1000.0
    surface_area_m2 = round(2.0 * (w_m * d_m + w_m * h_m + d_m * h_m), 4)

    # Conservative internal waste heat fraction (~22% electromechanical loss + logic watts)
    waste_heat_w = round(active_load_watts * 0.22 + (4.0 if active_load_watts > 0 else 0.0), 1)
    h_conv = 22.0 if has_active_cooling else (12.0 if has_metal_chassis else 9.0)
    est_temp_rise_c = round(waste_heat_w / (h_conv * surface_area_m2), 1) if waste_heat_w > 0 else 0.0

    if est_temp_rise_c > 40.0:
        issues.append(
            {
                "check": "thermal_equilibrium_exceeded",
                "severity": "ERROR",
                "component": "Thermal Envelope",
                "message": (
                    f"Steady-state internal temperature rise (~+{est_temp_rise_c:.1f} C above ambient from "
                    f"~{waste_heat_w:.1f} W waste heat across {surface_area_m2:.3f} m^2 surface area) "
                    "exceeds safe passive cooling limits. Add active ventilation, heatsinking, or larger surface area."
                ),
            }
        )
    elif est_temp_rise_c > 28.0:
        issues.append(
            {
                "check": "thermal_equilibrium_tight",
                "severity": "WARNING",
                "component": "Thermal Envelope",
                "message": (
                    f"Estimated continuous internal temperature rise is ~+{est_temp_rise_c:.1f} C "
                    f"(~{waste_heat_w:.1f} W waste heat across {surface_area_m2:.3f} m^2); "
                    "verify duty cycle, vents, or thermal conduction path to the outer shell."
                ),
            }
        )

    metrics = {
        "bus_voltage_v": psu_volts,
        "estimated_load_watts": total_elec_watts,
        "estimated_bus_current_a": bus_current_a,
        "recommended_min_wire_gauge": wire_gauge,
        "enclosure_surface_area_m2": surface_area_m2,
        "estimated_waste_heat_w": waste_heat_w,
        "estimated_temp_rise_c": est_temp_rise_c,
        "cooling_regime": "forced_vented" if has_active_cooling else ("conductive_metal" if has_metal_chassis else "sealed_natural"),
    }
    return issues, metrics


def evaluate_rotational_mechanics(project: PhysicalProject) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Verify rotational power conservation P_mech = tau * omega <= P_elec on all rotary motors."""
    issues: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []

    for item in project.bom:
        text = f"{item.item} {item.specification}"
        if "motor" not in text.lower() and "spindle" not in text.lower():
            continue
        watts_list = [float(m.group(1) or m.group(2)) for m in _WATT_RE.finditer(text)]
        rpm_m = _RPM_RE.search(text)
        nm_m = _TORQUE_NM_RE.search(text)
        ncm_m = _TORQUE_NCM_RE.search(text)
        if not (watts_list and rpm_m and (nm_m or ncm_m)):
            continue

        p_elec = max(watts_list)
        rpm = float(rpm_m.group(1))
        torque_nm = float(nm_m.group(1)) if nm_m else float(ncm_m.group(1)) / 100.0  # type: ignore[union-attr]
        omega = (2.0 * math.pi * rpm) / 60.0
        p_mech = round(torque_nm * omega, 1)
        ratio_pct = round((p_mech / p_elec) * 100.0, 1) if p_elec > 0 else 0.0

        checks.append(
            {
                "component": item.item,
                "electrical_watts": p_elec,
                "torque_nm": round(torque_nm, 3),
                "rpm": rpm,
                "mechanical_watts": p_mech,
                "shaft_to_electrical_pct": ratio_pct,
                "physically_consistent": p_mech <= p_elec * 1.08,
            }
        )
        if p_mech > p_elec * 1.08:
            issues.append(
                {
                    "check": "rotational_power_conservation",
                    "severity": "ERROR",
                    "component": item.item,
                    "message": (
                        f"Declared torque ({torque_nm:.2f} N-m) at {rpm:.0f} RPM requires "
                        f"{p_mech:.1f} W mechanical shaft power (P = tau * omega), which exceeds "
                        f"the declared {p_elec:.0f} W electrical rating (violates conservation of energy)."
                    ),
                }
            )
    return issues, checks


def evaluate_packing_and_tolerances(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply 3D volume conservation across all dimensioned parts plus 1D worst-case & RSS tolerance math."""
    issues: list[dict[str, Any]] = []
    enc = project.enclosure
    inner_w = max(enc.width_mm - 2.0 * enc.wall_mm, 1.0)
    inner_d = max(enc.depth_mm - 2.0 * enc.wall_mm, 1.0)
    inner_h = max(enc.height_mm - 2.0 * enc.wall_mm, 1.0)
    inner_vol_mm3 = inner_w * inner_d * inner_h

    occupied_mm3 = 0.0
    dimensioned_parts = 0
    for item in project.bom:
        if (item.acquisition_type or "off_the_shelf") == "custom_fabricated" and any(
            k in item.item.lower() for k in ("chassis", "enclosure", "frame", "barrel", "housing")
        ):
            continue
        text = f"{item.item} {item.specification}"
        m = _DIM_3D_RE.search(text)
        if m:
            vol = float(m.group(1)) * float(m.group(2)) * float(m.group(3)) * max(item.proto_qty, 1)
            occupied_mm3 += vol
            dimensioned_parts += 1

    packing_pct = round((occupied_mm3 / inner_vol_mm3) * 100.0, 1) if inner_vol_mm3 > 0 else 0.0
    if dimensioned_parts >= 2 and packing_pct > 78.0:
        issues.append(
            {
                "check": "volume_packing_conservation",
                "severity": "ERROR",
                "component": "3D Volume Packing",
                "message": (
                    f"Sum of dimensioned internal components occupies {packing_pct:.1f}% of internal "
                    f"enclosure volume ({inner_vol_mm3 / 1e6:.2f} L), leaving insufficient space for wiring, "
                    "fasteners, bend radii, and assembly clearance (universal electromechanical ceiling ~75%)."
                ),
            }
        )
    elif dimensioned_parts >= 2 and packing_pct > 62.0:
        issues.append(
            {
                "check": "volume_packing_conservation",
                "severity": "WARNING",
                "component": "3D Volume Packing",
                "message": (
                    f"Dimensioned internal components occupy {packing_pct:.1f}% of internal enclosure volume; "
                    "verify wiring harness routing and tool access."
                ),
            }
        )

    tol_results: list[dict[str, Any]] = []
    for chain in project.tolerance_chains:
        tols = [abs(float(t)) for t in chain.feature_tolerances_mm]
        worst_case = round(sum(tols), 4)
        rss = round(math.sqrt(sum(t * t for t in tols)), 4) if tols else 0.0
        limit = float(chain.max_allowable_mm)
        status = "PASS"
        if rss > limit:
            status = "FAIL"
            issues.append(
                {
                    "check": "tolerance_stackup_exceeded",
                    "severity": "ERROR",
                    "component": chain.name,
                    "message": (
                        f"Statistical root-sum-square tolerance stack-up (+/-{rss:.4f} mm; "
                        f"worst-case +/-{worst_case:.4f} mm) exceeds functional limit (+/-{limit:.4f} mm). "
                        "Tighten machining tolerances or reduce stacked mating parts."
                    ),
                }
            )
        elif worst_case > limit:
            status = "TIGHT"
            issues.append(
                {
                    "check": "tolerance_stackup_worst_case",
                    "severity": "WARNING",
                    "component": chain.name,
                    "message": (
                        f"Worst-case tolerance stack-up (+/-{worst_case:.4f} mm) exceeds limit (+/-{limit:.4f} mm) "
                        f"although statistical root-sum-square passes (+/-{rss:.4f} mm); plan inspection or datum consolidation."
                    ),
                }
            )
        tol_results.append(
            {
                "name": chain.name,
                "feature_count": len(tols),
                "worst_case_mm": worst_case,
                "rss_mm": rss,
                "max_allowable_mm": limit,
                "status": status,
            }
        )

    return issues, {
        "internal_volume_liters": round(inner_vol_mm3 / 1_000_000.0, 2),
        "dimensioned_parts_counted": dimensioned_parts,
        "solid_packing_pct": packing_pct,
        "tolerance_chains": tol_results,
    }


def _extract_connector_tag(text: str) -> str | None:
    low = text.lower()
    if any(k in low for k in ("molex", "mini-fit", "minifit", "6-pin", "-c6p")):
        return "molex_6pin"
    if any(k in low for k in ("4-pin din", "power din", "kycon", "-r7b")):
        return "din_4pin"
    if any(k in low for k in ("xt60", "xt-60")):
        return "xt60"
    if any(k in low for k in ("barrel", "5.5x2.1", "2.1x5.5", "5.5x2.5", "-p1j")):
        return "barrel"
    if any(k in low for k in ("usb-c", "usb type-c")):
        return "usb_c"
    if any(k in low for k in ("screw terminal", "terminal block")):
        return "screw_terminal"
    return None


def evaluate_interface_contracts(project: PhysicalProject) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Verify every typed part-to-part Interface Control Document (ICD) contract for mating and safety margin."""
    issues: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []

    for ic in project.interface_contracts:
        sf = round(ic.max_rating / ic.operating_value, 2) if ic.max_rating > 0 and ic.operating_value > 0 else None
        contract_errors: list[str] = []
        contract_warnings: list[str] = []

        # 1. Safety-factor / rating margin law
        if sf is not None:
            if sf < 1.0:
                msg = (
                    f"Interface {ic.interface_id} ({ic.source_part} -> {ic.target_part}): "
                    f"operating load ({ic.operating_value:g} {ic.unit}) exceeds rating ({ic.max_rating:g} {ic.unit}; SF={sf:.2f})."
                )
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_overload", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            elif sf < ic.safety_factor_min:
                msg = (
                    f"Interface {ic.interface_id} ({ic.source_part} -> {ic.target_part}): "
                    f"safety factor {sf:.2f} is below required minimum {ic.safety_factor_min:.2f}."
                )
                contract_warnings.append(msg)
                issues.append({"check": "interface_contract_low_margin", "severity": "WARNING", "component": ic.interface_id, "message": msg})

        # 2. Electrical AC/DC and voltage parity
        if ic.domain in ("electrical_power", "electrical_signal"):
            src_low = ic.source_spec.lower()
            tgt_low = ic.target_spec.lower()
            src_ac = bool(re.search(r"\b\d+\s*v\s*ac\b|\bvac\b", src_low))
            tgt_ac = bool(re.search(r"\b\d+\s*v\s*ac\b|\bvac\b", tgt_low))
            src_dc = bool(re.search(r"\b\d+\s*v\s*dc\b|\bvdc\b", src_low))
            tgt_dc = bool(re.search(r"\b\d+\s*v\s*dc\b|\bvdc\b", tgt_low))
            if (src_ac and tgt_dc) or (src_dc and tgt_ac):
                msg = f"Interface {ic.interface_id}: AC/DC mismatch between '{ic.source_spec}' and '{ic.target_spec}'."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            s_v = {float(m.group(1)) for m in _VOLT_RE.finditer(ic.source_spec)}
            t_v = {float(m.group(1)) for m in _VOLT_RE.finditer(ic.target_spec)}
            if len(s_v) == 1 and len(t_v) == 1 and abs(next(iter(s_v)) - next(iter(t_v))) > 1.0:
                msg = f"Interface {ic.interface_id}: voltage mismatch ({next(iter(s_v)):g}V vs {next(iter(t_v)):g}V)."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            s_conn = _extract_connector_tag(ic.source_spec)
            t_conn = _extract_connector_tag(ic.target_spec)
            if s_conn and t_conn and s_conn != t_conn:
                msg = f"Interface {ic.interface_id}: connector plug mismatch ({s_conn} vs {t_conn})."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})

        # 3. Mechanical & fluid dimensional mating parity
        if ic.domain in ("mechanical_fit", "fluid_pneumatic"):
            s_mm = [float(m.group(1)) for m in _MM_NUM_RE.finditer(ic.source_spec)]
            t_mm = [float(m.group(1)) for m in _MM_NUM_RE.finditer(ic.target_spec)]
            if len(s_mm) == 1 and len(t_mm) == 1 and abs(s_mm[0] - t_mm[0]) > 0.2:
                msg = f"Interface {ic.interface_id}: mating size mismatch ({s_mm[0]:g} mm vs {t_mm[0]:g} mm)."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            s_in = {m.group(1) for m in _FRAC_IN_RE.finditer(ic.source_spec)}
            t_in = {m.group(1) for m in _FRAC_IN_RE.finditer(ic.target_spec)}
            if len(s_in) == 1 and len(t_in) == 1 and s_in != t_in:
                msg = f"Interface {ic.interface_id}: fractional port mismatch ({next(iter(s_in))}-in vs {next(iter(t_in))}-in)."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})

        summaries.append(
            {
                "interface_id": ic.interface_id,
                "domain": ic.domain,
                "pair": f"{ic.source_part} -> {ic.target_part}",
                "safety_factor": sf,
                "status": "FAIL" if contract_errors else ("WARNING" if contract_warnings else "PASS"),
            }
        )

    return issues, summaries


def evaluate_fmea_and_dfma(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Evaluate Failure Mode & Effects Analysis (FMEA RPN) and Design for Manufacturing/Assembly (DFMA)."""
    issues: list[dict[str, Any]] = []
    fmea_rows: list[dict[str, Any]] = []

    for item in project.fmea_items:
        rpn = item.risk_priority_number
        mitigated = bool(item.hardware_safeguard.strip() or item.verification_test.strip())
        if (item.severity >= 8 or rpn >= 120) and not mitigated:
            issues.append(
                {
                    "check": "fmea_unmitigated_hazard",
                    "severity": "ERROR",
                    "component": item.failure_mode,
                    "message": (
                        f"High-risk failure mode (Severity={item.severity}, RPN={rpn}) lacks both a "
                        "hardware safeguard and a linked bench verification test."
                    ),
                }
            )
        fmea_rows.append(
            {
                "failure_mode": item.failure_mode,
                "severity": item.severity,
                "occurrence": item.occurrence,
                "detection": item.detection,
                "rpn": rpn,
                "mitigated": mitigated,
            }
        )

    # Boothroyd-Dewhurst DFMA metrics: part count, off-the-shelf ratio, and fastener standardization
    bom_blob = " ".join(f"{b.item} {b.specification}" for b in project.bom)
    step_blob = " ".join(
        f"{st.title} {st.action}"
        for m in project.assembly_modules
        for st in m.steps
    )
    fastener_sizes = sorted(set(_METRIC_FASTENER_RE.findall(bom_blob + " " + step_blob)))
    if len(fastener_sizes) > 3:
        issues.append(
            {
                "check": "dfma_fastener_proliferation",
                "severity": "WARNING",
                "component": "Design for Assembly",
                "message": (
                    f"{len(fastener_sizes)} distinct metric fastener sizes detected ({', '.join(fastener_sizes)}); "
                    "consolidate to 1-2 standard sizes to cut assembly errors and tool swaps."
                ),
            }
        )

    ots_count = sum(1 for b in project.bom if (b.acquisition_type or "off_the_shelf") != "custom_fabricated")
    custom_count = len(project.bom) - ots_count

    # Revision 1 ("Raptor 1") anti-over-engineering gate: warn on expensive cosmetic shells before physics are proven
    if getattr(project, "hardware_revision", "rev1_bench_rig") == "rev1_bench_rig":
        heavy_custom_shells = [
            b.item
            for b in project.bom
            if (b.acquisition_type or "off_the_shelf") == "custom_fabricated"
            and b.proto_total_usd > 60.0
            and any(k in f"{b.item} {b.specification}".lower() for k in ("chassis", "enclosure", "shell", "housing", "unibody"))
        ]
        if heavy_custom_shells:
            issues.append(
                {
                    "check": "rev1_premature_custom_enclosure",
                    "severity": "WARNING",
                    "component": "Revision 1 Bench Rig",
                    "message": (
                        f"Revision 1 bench rig includes expensive custom enclosure(s) ({', '.join(heavy_custom_shells)}). "
                        "Prove the core physics first on an open flat baseplate or aluminum rail with off-the-shelf parts, "
                        "then move cosmetic enclosures to Revision 2."
                    ),
                }
            )

    return issues, {
        "fmea_count": len(fmea_rows),
        "max_rpn": max((r["rpn"] for r in fmea_rows), default=0),
        "fmea_rows": fmea_rows,
        "dfma": {
            "hardware_revision": getattr(project, "hardware_revision", "rev1_bench_rig"),
            "total_bom_lines": len(project.bom),
            "off_the_shelf_count": ots_count,
            "custom_fabricated_count": custom_count,
            "unique_metric_fastener_sizes": fastener_sizes,
        },
    }


_HOLLOW_SHELL_RE = re.compile(
    r"\b(outer shell|enclosure shell|cabinet|shroud|cover shell|acrylic cover|protective hood)\b",
    re.IGNORECASE,
)


def primitive_aabb(prim: Any) -> tuple[float, float, float, float, float, float]:
    """Return world-space axis-aligned bounding box (xmin, xmax, ymin, ymax, zmin, zmax) in mm."""
    shape = str(getattr(prim, "shape", "box") or "box").lower()
    cx = float(getattr(prim, "x_mm", 0.0) or 0.0)
    cy = float(getattr(prim, "y_mm", 0.0) or 0.0)
    cz = float(getattr(prim, "z_mm", 0.0) or 0.0)
    sx = max(0.0, float(getattr(prim, "sx_mm", 0.0) or 0.0))
    sy = max(0.0, float(getattr(prim, "sy_mm", 0.0) or 0.0))
    sz = max(0.0, float(getattr(prim, "sz_mm", 0.0) or 0.0))
    axis = str(getattr(prim, "axis", "y") or "y").lower()
    tilt_deg = float(getattr(prim, "tilt_x_deg", 0.0) or 0.0)

    if shape == "cylinder":
        r = sx / 2.0
        half_len = sy / 2.0
        if axis == "x":
            hx, hy, hz = half_len, r, r
        elif axis == "z":
            hx, hy, hz = r, r, half_len
        else:
            hx, hy, hz = r, half_len, r
    else:
        hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0

    if abs(tilt_deg) > 1e-6:
        rad = math.radians(tilt_deg)
        ct, st = math.cos(rad), math.sin(rad)
        ys: list[float] = []
        zs: list[float] = []
        for dy in (-hy, hy):
            for dz in (-hz, hz):
                ys.append(dy * ct + dz * st)
                zs.append(-dy * st + dz * ct)
        return (cx - hx, cx + hx, cy + min(ys), cy + max(ys), cz + min(zs), cz + max(zs))

    return (cx - hx, cx + hx, cy - hy, cy + hy, cz - hz, cz + hz)


def _parallel_cylinders_clear(a: Any, b: Any, tolerance_mm: float) -> bool:
    """Return True when two un-tilted parallel cylinders have radial clearance despite AABB corner overlap."""
    if str(getattr(a, "shape", "")).lower() != "cylinder" or str(getattr(b, "shape", "")).lower() != "cylinder":
        return False
    ax_a = str(getattr(a, "axis", "y") or "y").lower()
    ax_b = str(getattr(b, "axis", "y") or "y").lower()
    if ax_a != ax_b:
        return False
    if abs(float(getattr(a, "tilt_x_deg", 0.0) or 0.0)) > 1e-6 or abs(float(getattr(b, "tilt_x_deg", 0.0) or 0.0)) > 1e-6:
        return False
    ra = float(getattr(a, "sx_mm", 0.0) or 0.0) / 2.0
    rb = float(getattr(b, "sx_mm", 0.0) or 0.0) / 2.0
    dx = float(getattr(a, "x_mm", 0.0) or 0.0) - float(getattr(b, "x_mm", 0.0) or 0.0)
    dy = float(getattr(a, "y_mm", 0.0) or 0.0) - float(getattr(b, "y_mm", 0.0) or 0.0)
    dz = float(getattr(a, "z_mm", 0.0) or 0.0) - float(getattr(b, "z_mm", 0.0) or 0.0)
    if ax_a == "y":
        dist = math.hypot(dx, dz)
    elif ax_a == "x":
        dist = math.hypot(dy, dz)
    else:
        dist = math.hypot(dx, dy)
    return dist >= (ra + rb - tolerance_mm)


def evaluate_primitive_collisions(
    project: PhysicalProject,
    tolerance_mm: float = 1.5,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Enforce rigid-body non-interpenetration across all solid 3D geometry primitives."""
    prims = getattr(project, "geometry_primitives", None) or []
    issues: list[dict[str, Any]] = []
    collisions: list[dict[str, Any]] = []
    solid_prims = [
        p
        for p in prims
        if float(getattr(p, "alpha", 1.0) or 1.0) >= 0.75
        and not _HOLLOW_SHELL_RE.search(str(getattr(p, "label", "")))
    ]
    aabbs = [primitive_aabb(p) for p in solid_prims]

    for i in range(len(solid_prims)):
        ax0, ax1, ay0, ay1, az0, az1 = aabbs[i]
        la = str(getattr(solid_prims[i], "label", f"Primitive {i}"))
        codes_a = {c.upper() for c in re.findall(r"\b[PC]\d{2}\b", la, flags=re.IGNORECASE)}
        for j in range(i + 1, len(solid_prims)):
            bx0, bx1, by0, by1, bz0, bz1 = aabbs[j]
            ox = min(ax1, bx1) - max(ax0, bx0)
            oy = min(ay1, by1) - max(ay0, by0)
            oz = min(az1, bz1) - max(az0, bz0)
            if ox > tolerance_mm and oy > tolerance_mm and oz > tolerance_mm:
                if _parallel_cylinders_clear(solid_prims[i], solid_prims[j], tolerance_mm):
                    continue
                lb = str(getattr(solid_prims[j], "label", f"Primitive {j}"))
                codes_b = {c.upper() for c in re.findall(r"\b[PC]\d{2}\b", lb, flags=re.IGNORECASE)}
                # Multi-primitive boolean union of one single custom fabricated part (e.g., C02 + C02) is not a collision
                if len(codes_a) == 1 and codes_a == codes_b and next(iter(codes_a)).startswith("C"):
                    continue
                collisions.append(
                    {
                        "part_a": la,
                        "part_b": lb,
                        "overlap_mm": [round(ox, 1), round(oy, 1), round(oz, 1)],
                    }
                )
                issues.append(
                    {
                        "check": "primitive_3d_collision",
                        "severity": "ERROR",
                        "component": f"{la} <-> {lb}",
                        "message": (
                            f"3D solid collision between '{la}' and '{lb}' "
                            f"(overlap {ox:.1f} x {oy:.1f} x {oz:.1f} mm > {tolerance_mm:.1f} mm flush tolerance). "
                            "Reposition one part or adjust clearances before generating visuals or cutting hardware."
                        ),
                    }
                )

    return issues, {
        "primitives_checked": len(solid_prims),
        "collision_count": len(collisions),
        "tolerance_mm": tolerance_mm,
        "collisions": collisions,
    }


def run_universal_engineering_checks(project: PhysicalProject) -> dict[str, Any]:
    """Run all domain-independent engineering, math, and physics laws on a project."""
    elec_issues, elec_metrics = evaluate_electrical_and_thermal(project)
    rot_issues, rot_checks = evaluate_rotational_mechanics(project)
    pack_issues, pack_metrics = evaluate_packing_and_tolerances(project)
    coll_issues, coll_metrics = evaluate_primitive_collisions(project)
    ic_issues, ic_summaries = evaluate_interface_contracts(project)
    fmea_issues, fmea_metrics = evaluate_fmea_and_dfma(project)

    all_issues = elec_issues + rot_issues + pack_issues + coll_issues + ic_issues + fmea_issues
    return {
        "passed": not any(i["severity"] == "ERROR" for i in all_issues),
        "issues": all_issues,
        "electrical_and_thermal": elec_metrics,
        "rotational_mechanics": rot_checks,
        "packing_and_tolerances": pack_metrics,
        "primitive_collisions": coll_metrics,
        "interface_contracts": ic_summaries,
        "fmea_and_dfma": fmea_metrics,
    }
