"""Automated physical sanity checks: geometry fit, loaded airflow, power headroom, and landed cost."""

from __future__ import annotations

import re
from typing import Any

from .models import PhysicalProject

# Patterns to extract dimensional, electrical, and hydraulic claims from specifications.
_DIM_3D_RE = re.compile(r"(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*mm")
_FAN_ARRAY_RE = re.compile(r"(\d+)\s*[xX×]\s*(\d{2,3})\s*mm\b")
_WATT_RE = re.compile(r"\((\d{1,4}(?:\.\d+)?)\s*W\)|\b(\d{1,4}(?:\.\d+)?)\s*W\b")
_CFM_RE = re.compile(r"(?:>=|≥)?\s*(\d{2,4})\s*CFM", re.IGNORECASE)
_LITER_RE = re.compile(r"(\d+(?:\.\d+)?)\s*L\b")
_GPD_RE = re.compile(r"(\d{2,4})\s*GPD\b", re.IGNORECASE)
_MIN_FILL_RE = re.compile(r"(?:<=|≤|<)\s*(\d+(?:\.\d+)?)\s*min", re.IGNORECASE)
_SEARCH_URL_RE = re.compile(
    r"(google\.com/search|/s\?k=|/result\?keywords=|/products/filter/|/search\?q=|/c/\?q=)",
    re.IGNORECASE,
)
_VOLT_RANGE_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*[-–to]+\s*(\d{1,3}(?:\.\d+)?)\s*V(?:DC|AC)?\b", re.IGNORECASE)
_VOLT_SINGLE_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*V(AC|DC)?\b", re.IGNORECASE)
_AC_HINT_RE = re.compile(r"\b\d{1,3}\s*v\s*ac\b|24vac|120vac|230vac|110vac", re.IGNORECASE)
_FRAC_PORT_RE = re.compile(
    r"\b(1/8|1/4|3/8|1/2|5/16)\s*(?:-?\s*in(?:ch)?|\"|”)?\s*(?:od|id|qc|quick[- ]?connect|push[- ]?fit|port|ports|barb|npt|fpt|mpt|tubing|tube|fitting)",
    re.IGNORECASE,
)
_MM_PORT_RE = re.compile(
    r"\b(4|6|8|10|12)\s*mm\s*(?:od|id|push[- ]?fit|port|ports|barb|tubing|tube|hose|fitting)",
    re.IGNORECASE,
)
_PART_CODE_RE = re.compile(r"^([PC]\d{1,3})\b", re.IGNORECASE)
_FASTENER_CALLOUT_RE = re.compile(
    r"\b(M[2-8]\s*(?:screw|bolt|nut|standoff|bolt|hex|socket|machine)?|screws?|bolts?|standoffs?|grommets?|zip\s*ties?|cable\s*ties?)\b",
    re.IGNORECASE,
)


def is_direct_product_url(url: str) -> bool:
    """Return True only if url points to a specific product page rather than a generic search or bare homepage."""
    cleaned = (url or "").strip()
    if not cleaned.startswith(("http://", "https://")):
        return False
    if _SEARCH_URL_RE.search(cleaned):
        return False
    # Reject bare domain homepages like https://jlcpcb.com/ with no product path
    without_scheme = cleaned.split("://", 1)[1]
    parts = without_scheme.split("/", 1)
    if len(parts) < 2 or not parts[1].strip("/"):
        return False
    return True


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
    """Sanity-check loaded fan airflow derating, total power budget, volume packing, and hydraulic flow."""
    issues: list[dict[str, Any]] = []

    total_open_air_cfm = 0.0
    psu_watts = 0.0
    active_load_watts = 0.0
    has_electronics = False
    vessel_liters = 0.0
    clean_batch_liters = 0.0
    min_gpd = 0.0

    for item in project.bom:
        text = f"{item.item} {item.specification}"
        lower = text.lower()
        sub = item.subsystem.lower()

        if sub in ("electronics", "air mover", "hydraulics", "fluidics", "sensors", "ui"):
            has_electronics = True

        if "fan" in lower:
            cfm_match = _CFM_RE.search(text)
            if cfm_match:
                per_fan = float(cfm_match.group(1))
                total_open_air_cfm += per_fan * max(item.proto_qty, 1)

        if any(k in lower for k in ("power supply", "adapter", "psu", "power brick", "desktop supply")):
            for wm in _WATT_RE.finditer(text):
                val = float(wm.group(1) or wm.group(2))
                psu_watts = max(psu_watts, val)
        else:
            # Sum declared load wattage of active powered components (pumps, valves, fans, heaters, UV)
            if any(k in lower for k in ("pump", "solenoid", "valve", "fan", "heater", "motor", "uv")):
                watts = [float(wm.group(1) or wm.group(2)) for wm in _WATT_RE.finditer(text)]
                if watts:
                    active_load_watts += max(watts) * max(item.proto_qty, 1)

        # Track water vessel volumes & hydraulic flow ratings
        if sub in ("vessel", "tank") or any(k in lower for k in ("carafe", "tank", "reservoir", "cassette")):
            l_matches = [float(m.group(1)) for m in _LITER_RE.finditer(item.item)] or [
                float(m.group(1)) for m in _LITER_RE.finditer(text)
            ]
            if l_matches:
                vol = sum(l_matches) * max(item.proto_qty, 1) if len(l_matches) <= 2 else max(l_matches) * max(item.proto_qty, 1)
                vessel_liters += vol
                if "carafe" in lower or "clean" in lower:
                    carafe_m = re.search(r"(\d+(?:\.\d+)?)\s*L\b[^,;]*?(?:carafe|pitcher|clean)", text, re.IGNORECASE)
                    clean_batch_liters = max(clean_batch_liters, float(carafe_m.group(1)) if carafe_m else min(l_matches))

        gpd_matches = [float(m.group(1)) for m in _GPD_RE.finditer(text)]
        if gpd_matches:
            g = min(gpd_matches)
            min_gpd = g if min_gpd == 0 else min(min_gpd, g)

    # 1. Under dense particulate filter resistance, axial fans deliver ~50-65% of open-air CFM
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

    # 2. Power supply presence and total electrical load headroom check
    if project.bom and psu_watts == 0 and has_electronics:
        issues.append(
            {
                "check": "power_supply",
                "severity": "WARNING",
                "component": "Power Supply",
                "message": "No power supply wattage detected in the parts list; specify rated watts to verify headroom.",
            }
        )
    elif psu_watts > 0 and active_load_watts > 0:
        total_with_logic = round(active_load_watts + 5.0, 1)
        if total_with_logic > psu_watts:
            issues.append(
                {
                    "check": "power_budget",
                    "severity": "ERROR",
                    "component": "Power Supply",
                    "message": (
                        f"Estimated peak load ({total_with_logic:.0f} W including 5 W controller allowance) "
                        f"exceeds declared power supply rating ({psu_watts:.0f} W)."
                    ),
                }
            )
        elif total_with_logic > psu_watts * 0.85:
            issues.append(
                {
                    "check": "power_budget",
                    "severity": "WARNING",
                    "component": "Power Supply",
                    "message": (
                        f"Power supply headroom is tight ({total_with_logic:.0f} W load on {psu_watts:.0f} W supply); "
                        "keep >= 15% safety margin for motor startup surge."
                    ),
                }
            )

    # 3. Internal vessel volume packing check (catches impossible multi-liter tanks in tiny boxes)
    if vessel_liters > 0:
        enc = project.enclosure
        inner_l = (
            max(enc.width_mm - 2.0 * enc.wall_mm, 1.0)
            * max(enc.depth_mm - 2.0 * enc.wall_mm, 1.0)
            * max(enc.height_mm - 2.0 * enc.wall_mm, 1.0)
        ) / 1_000_000.0
        fill_ratio = vessel_liters / inner_l
        if fill_ratio > 0.72:
            issues.append(
                {
                    "check": "volume_packing",
                    "severity": "ERROR",
                    "component": "Vessel Packing",
                    "message": (
                        f"Declared water vessels ({vessel_liters:.1f} L) occupy {fill_ratio * 100:.0f}% of total "
                        f"internal enclosure volume ({inner_l:.1f} L), leaving insufficient room for pump, filters, and electronics."
                    ),
                }
            )
        elif fill_ratio > 0.55:
            issues.append(
                {
                    "check": "volume_packing",
                    "severity": "WARNING",
                    "component": "Vessel Packing",
                    "message": (
                        f"Declared water vessels ({vessel_liters:.1f} L) consume {fill_ratio * 100:.0f}% of "
                        f"internal volume ({inner_l:.1f} L); verify clearance for cartridges and plumbing bends."
                    ),
                }
            )

    # 4. Hydraulic batch fill-time physics check (gallons-per-day membrane flux vs claimed batch fill time)
    if min_gpd > 0 and clean_batch_liters > 0:
        liters_per_min = (min_gpd * 3.78541) / 1440.0
        min_physical_minutes = clean_batch_liters / liters_per_min
        test_blob = " ".join(t.pass_criteria for t in project.validation_tests)
        claimed_mins = [float(m.group(1)) for m in _MIN_FILL_RE.finditer(test_blob)]
        if claimed_mins and min(claimed_mins) < min_physical_minutes * 0.92:
            issues.append(
                {
                    "check": "hydraulic_fill_time",
                    "severity": "WARNING",
                    "component": "Hydraulics",
                    "message": (
                        f"Claimed fill time (<= {min(claimed_mins):.1f} min for {clean_batch_liters:.1f} L) is faster "
                        f"than nominal {min_gpd:.0f} GPD membrane flux (~{min_physical_minutes:.1f} min physical minimum)."
                    ),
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


def _extract_voltages(text: str) -> tuple[list[float], list[tuple[float, float]], bool]:
    """Return (point_voltages, voltage_ranges, is_explicit_ac) from a part description."""
    is_ac = bool(_AC_HINT_RE.search(text))
    ranges: list[tuple[float, float]] = []
    # Strip AC mains input strings like "100-240VAC" or "90-264V AC" when reading DC supply specs
    cleaned = re.sub(r"\b(?:85|90|100|110|115|120)\s*[-–/]\s*(?:220|230|240|264)\s*V(?:\s*AC)?\b", "", text, flags=re.IGNORECASE)
    for m in _VOLT_RANGE_RE.finditer(cleaned):
        lo, hi = float(m.group(1)), float(m.group(2))
        if 1.0 <= lo <= hi <= 100.0:
            ranges.append((lo, hi))
    points: list[float] = []
    for m in _VOLT_SINGLE_RE.finditer(cleaned):
        val = float(m.group(1))
        kind = (m.group(2) or "").upper()
        if kind == "AC" and val <= 60.0:
            is_ac = True
        if 1.0 <= val <= 100.0:
            points.append(val)
    return points, ranges, is_ac


def _extract_fluid_ports(text: str) -> set[str]:
    """Extract normalized fluid tubing/port diameter tokens (e.g. '1/4-in', '3/8-in', '8mm')."""
    ports: set[str] = set()
    for m in _FRAC_PORT_RE.finditer(text):
        ports.add(f"{m.group(1)}-in")
    for m in _MM_PORT_RE.finditer(text):
        ports.add(f"{m.group(1)}mm")
    return ports


def check_interface_mating(project: PhysicalProject) -> list[dict[str, Any]]:
    """Verify electrical voltage compatibility, fluid port matching, module part cross-refs, and fasteners."""
    issues: list[dict[str, Any]] = []
    if not project.bom:
        return issues

    # 1. Voltage interface matching (DC vs AC, and power-rail compatibility across loads)
    psu_voltages: set[float] = set()
    psu_is_ac_only = False
    regulated_rails: set[float] = set()
    has_logic_regulator = False

    for item in project.bom:
        text = f"{item.item} {item.specification}"
        low = text.lower()
        pts, rngs, _ = _extract_voltages(text)
        if any(k in low for k in ("power supply", "adapter", "psu", "power brick", "desktop supply", "battery pack")):
            for v in pts:
                if v not in (110.0, 115.0, 120.0, 220.0, 230.0, 240.0):
                    psu_voltages.add(v)
            if "vac" in low and "vdc" not in low and "dc" not in low:
                psu_is_ac_only = True
        if any(k in low for k in ("buck", "step-down", "step down", "regulator", "dc-dc", "converter", "driver board", "carrier board", "esp32", "controller", "mcu")):
            has_logic_regulator = True
            regulated_rails.update({3.3, 5.0})
            for v in pts:
                if v in (3.3, 5.0, 12.0, 24.0):
                    regulated_rails.add(v)
            for lo, hi in rngs:
                for std in (3.3, 5.0, 12.0, 24.0):
                    if lo <= std <= hi:
                        regulated_rails.add(std)

    if psu_voltages:
        available_dc = set(psu_voltages) | (regulated_rails if has_logic_regulator else set())
        for item in project.bom:
            text = f"{item.item} {item.specification}"
            url_text = item.order_url or ""
            low = text.lower()
            if any(k in low for k in ("power supply", "adapter", "psu", "power brick", "desktop supply", "controller", "esp32", "mcu", "driver board", "carrier board")):
                continue
            if not any(k in low for k in ("pump", "solenoid", "valve", "fan", "motor", "heater", "uv", "esc", "driver", "actuator")):
                continue
            pts, rngs, is_ac_spec = _extract_voltages(text)
            is_ac_url = bool(_AC_HINT_RE.search(url_text))
            if (is_ac_spec or is_ac_url) and not psu_is_ac_only:
                where = "specification" if is_ac_spec else "linked supplier product page URL"
                issues.append(
                    {
                        "check": "voltage_interface_match",
                        "severity": "ERROR",
                        "component": item.item,
                        "message": (
                            f"AC-rated load detected in {where} while the power supply delivers DC "
                            f"({', '.join(f'{v:g}V' for v in sorted(psu_voltages))}). "
                            "Replace with a matching DC-rated component."
                        ),
                    }
                )
                continue

            # Check if declared operating voltage fits any available DC rail or range
            if pts or rngs:
                compatible = False
                for lo, hi in rngs:
                    if any(lo <= avail <= hi for avail in available_dc):
                        compatible = True
                for v in pts:
                    if any(abs(v - avail) <= 1.0 for avail in available_dc):
                        compatible = True
                if not compatible:
                    declared = ", ".join(
                        [f"{v:g}V" for v in sorted(set(pts))]
                        + [f"{lo:g}-{hi:g}V" for lo, hi in rngs]
                    )
                    avail_str = ", ".join(f"{v:g}V" for v in sorted(available_dc))
                    issues.append(
                        {
                            "check": "voltage_interface_match",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"Load voltage ({declared}) does not match declared DC power rails "
                                f"({avail_str}). Add a matching voltage regulator or align component ratings."
                            ),
                        }
                    )

    # 2. Fluid / plumbing port compatibility check
    all_text_low = " ".join(f"{b.subsystem} {b.item} {b.specification}" for b in project.bom).lower()
    has_adapter = any(
        any(k in f"{b.item} {b.specification}".lower() for k in ("reducer", "bushing", "fitting adapter", "port adapter", "thread adapter", "hose adapter", "barb adapter", "union reducer"))
        or (
            b.subsystem.lower() in ("fluidics", "hydraulics", "plumbing")
            and "adapter" in f"{b.item} {b.specification}".lower()
        )
        for b in project.bom
    )
    fluid_ports_by_item: list[tuple[str, set[str]]] = []
    for item in project.bom:
        sub = item.subsystem.lower()
        text = f"{item.item} {item.specification}"
        low = text.lower()
        is_fluid_part = sub in ("fluidics", "hydraulics", "plumbing") or any(
            k in low for k in ("tubing", "hose", "push-fit", "quick-connect", "diaphragm pump", "solenoid valve", "membrane", "calcite", "remineralizer")
        )
        if not is_fluid_part:
            continue
        ports = _extract_fluid_ports(text)
        if ports:
            fluid_ports_by_item.append((item.item, ports))

    if len(fluid_ports_by_item) >= 2 and not has_adapter:
        all_ports = {p for _, ps in fluid_ports_by_item for p in ps}
        if len(all_ports) > 1:
            summary = "; ".join(f"{name}: {', '.join(sorted(ps))}" for name, ps in fluid_ports_by_item)
            issues.append(
                {
                    "check": "fluid_port_interface_match",
                    "severity": "ERROR",
                    "component": "Fluid Interfaces",
                    "message": (
                        f"Mismatched fluid port/tubing sizes detected ({', '.join(sorted(all_ports))}) "
                        f"with no reducer/adapter in the parts list ({summary})."
                    ),
                }
            )

    # 3. Assembly module part-code cross-reference & completeness
    if project.assembly_modules:
        known_codes: set[str] = set()
        ots_idx = 0
        cust_idx = 0
        for item in project.bom:
            raw_code = (item.part_code or "").strip().upper()
            if raw_code:
                known_codes.add(raw_code)
            else:
                if (item.acquisition_type or "off_the_shelf") == "custom_fabricated":
                    cust_idx += 1
                    known_codes.add(f"C{cust_idx:02d}")
                else:
                    ots_idx += 1
                    known_codes.add(f"P{ots_idx:02d}")

        known_modules = {m.module_id.strip().upper() for m in project.assembly_modules if m.module_id.strip()}
        referenced_codes: set[str] = set()

        for mod in project.assembly_modules:
            for im in mod.input_modules:
                im_key = im.strip().upper()
                if im_key and im_key not in known_modules:
                    issues.append(
                        {
                            "check": "module_part_reference_integrity",
                            "severity": "ERROR",
                            "component": f"Module {mod.module_id}",
                            "message": f"Module '{mod.module_id}' references unknown input module '{im}'.",
                        }
                    )

            tokens = list(mod.parts_used) + [tok for st in mod.steps for tok in st.parts_used]
            for tok in tokens:
                m = _PART_CODE_RE.match(tok.strip())
                if not m:
                    continue
                code = m.group(1).upper()
                referenced_codes.add(code)
                if code not in known_codes:
                    issues.append(
                        {
                            "check": "module_part_reference_integrity",
                            "severity": "ERROR",
                            "component": f"Module {mod.module_id}",
                            "message": (
                                f"Assembly module '{mod.module_id}' references part code '{code}' "
                                "which does not exist in the parts list."
                            ),
                        }
                    )

        unreferenced = sorted(known_codes - referenced_codes)
        if unreferenced:
            issues.append(
                {
                    "check": "module_part_reference_integrity",
                    "severity": "WARNING",
                    "component": "Assembly Modules",
                    "message": (
                        f"Parts list item(s) not referenced in any assembly module: {', '.join(unreferenced)}."
                    ),
                }
            )

        # 4. Fastener completeness check
        step_blob = " ".join(
            f"{st.title} {st.action} {st.zoom_detail}"
            for mod in project.assembly_modules
            for st in mod.steps
        )
        fasteners_in_steps = sorted({m.group(1).lower() for m in _FASTENER_CALLOUT_RE.finditer(step_blob)})
        has_fasteners_in_bom = any(
            k in all_text_low
            for k in (
                "fastener",
                "screw",
                "bolt",
                "nut",
                "standoff",
                "grommet",
                "hardware kit",
                "mounting kit",
                "mounting feet",
                "silicone feet",
                "rubber feet",
                "m3 ",
                "m4 ",
                "m5 ",
            )
        )
        if fasteners_in_steps and not has_fasteners_in_bom:
            issues.append(
                {
                    "check": "fastener_completeness",
                    "severity": "WARNING",
                    "component": "Hardware & Fasteners",
                    "message": (
                        f"Assembly instructions call for fasteners ({', '.join(fasteners_in_steps[:5])}) "
                        "but no screws, standoffs, grommets, or fastener kit appear in the parts list."
                    ),
                }
            )

    return issues


def run_physical_sanity_checks(project: PhysicalProject) -> dict[str, Any]:
    """Run all automated physical reality and interface-mating checks on a project specification."""
    issues = (
        check_geometry_fit(project)
        + check_airflow_and_power(project)
        + check_interface_mating(project)
    )
    errors = [i for i in issues if i["severity"] == "ERROR"]
    warnings = [i for i in issues if i["severity"] == "WARNING"]

    parts_1k = round(sum(b.mass_prod_1k_usd for b in project.bom), 2)
    landed = estimate_landed_factory_cost(parts_1k) if parts_1k > 0 else None
    off_the_shelf = [b for b in project.bom if (b.acquisition_type or "off_the_shelf") != "custom_fabricated"]
    custom_fab = [b for b in project.bom if (b.acquisition_type or "off_the_shelf") == "custom_fabricated"]
    verified_pns = sum(1 for b in off_the_shelf if b.part_number.strip())
    direct_urls = sum(1 for b in off_the_shelf if is_direct_product_url(b.order_url))
    search_or_missing_urls = [b.item for b in off_the_shelf if not is_direct_product_url(b.order_url)]
    ots_total = len(off_the_shelf)

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "issues": issues,
        "landed_cost_1k": landed,
        "sourcing_readiness": {
            "total_parts": len(project.bom),
            "off_the_shelf_parts": ots_total,
            "custom_fabricated_parts": len(custom_fab),
            "verified_part_numbers": verified_pns,
            "direct_order_links": direct_urls,
            "unverified_url_items": search_or_missing_urls,
            "ready_pct": round((direct_urls / ots_total) * 100.0, 1) if ots_total else 100.0,
        },
    }
