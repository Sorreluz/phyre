"""Hardware-as-Code generators: 7-stage Markdown Dossier, BOM CSV, and starter CadQuery CAD."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from .analysis import run_full_analysis
from .models import PhysicalProject
from .pipeline import evaluate_stage_gates


def render_dossier_markdown(project: PhysicalProject) -> str:
    """Compile a structured PhysicalProject into a complete 7-stage Markdown engineering dossier."""
    gates = evaluate_stage_gates(project)
    analysis = run_full_analysis(project)
    ii = analysis["idiot_index"]
    bom_econ = analysis["bom_economics"]

    lines: list[str] = [
        f"# {project.target_product_name} — 7-Stage Physical Reverse Engineering & Synthesis Dossier",
        "",
        f"> **Category:** {project.category}  ",
        f"> **Anchor Product:** {project.anchor_product or 'Category-Wide'}  ",
        f"> **Pipeline Readiness:** {gates['stages_completed']}/{gates['stages_total']} stages complete | "
        f"Verified Claims: {gates['evidence']['verified_claims']} | "
        f"Inferred: {gates['evidence']['inferred_claims']} | "
        f"Logged Physical Unknowns: {gates['evidence']['explicit_physical_unknowns']}",
        "",
    ]

    if gates["warnings"]:
        lines.append("> **Gate Warnings:**")
        for w in gates["warnings"]:
            lines.append(f"> - {w}")
        lines.append("")

    # Stage 1: OSINT Deconstruction
    lines.extend(["---", "", "## Stage 1: OSINT Deconstruction (Benchmark Products)", ""])
    if project.products:
        lines.append("| Product | Brand | Retail (USD) | Annual Consumables | OEM / Factory Clues | Certifications |")
        lines.append("| :--- | :--- | ---: | ---: | :--- | :--- |")
        for p in project.products:
            tag = " *(Anchor)*" if p.is_anchor else ""
            oems = ", ".join(p.oem_manufacturers) if p.oem_manufacturers else "—"
            certs = ", ".join(p.certifications) if p.certifications else "—"
            lines.append(
                f"| **{p.name}**{tag} | {p.brand} | \\${p.retail_price_usd:.0f} | "
                f"\\${p.annual_consumable_usd:.0f}/yr | {oems} | {certs} |"
            )
        lines.append("")

        for p in project.products:
            if p.specs or p.unknowns:
                lines.append(f"### {p.name} Evidence Breakdown")
                for s in p.specs:
                    src = f" *(src: {s.source})*" if s.source else ""
                    lines.append(f"- **[{s.confidence}]** **{s.attribute}:** {s.value}{src}")
                if p.unknowns:
                    lines.append("- **Explicit Physical Unknowns (OSINT Gap):**")
                    for u in p.unknowns:
                        lines.append(f"  - `[UNKNOWN]` {u}")
                lines.append("")

    if project.failure_modes:
        lines.extend(["### Mined Field Failure Modes", ""])
        lines.append("| Failure Mode | Severity | Affected Products | Root Cause | Clean-Room Fix |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for f in project.failure_modes:
            lines.append(
                f"| **{f.title}** | `{f.severity}` | {', '.join(f.affected_products)} | "
                f"{f.root_cause} | {f.clean_room_fix} |"
            )
        lines.append("")

    # Stage 2: Subsystem Matrix & Patent FTO
    lines.extend(["---", "", "## Stage 2: Subsystem Matrix & Patent FTO Fence Map", ""])
    if project.subsystems:
        lines.append("| Subsystem | Incumbent Winner | Synthesized Clean-Room Approach |")
        lines.append("| :--- | :--- | :--- |")
        for sub in project.subsystems:
            lines.append(
                f"| **{sub.subsystem}** | {sub.winner_product} | {sub.synthesized_approach} |"
            )
        lines.append("")

    if project.patents:
        lines.extend(["### Patent Freedom-to-Operate (FTO) Fence Map", ""])
        lines.append("| Patent | Assignee | Risk | Litigated? | Eliminated Claim Element(s) | Clean-Room Design-Around |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for pt in project.patents:
            lit = "YES" if pt.actively_litigated else "No"
            elim = "; ".join(pt.eliminated_elements) if pt.eliminated_elements else "*(none yet)*"
            lines.append(
                f"| `{pt.patent_number}` | {pt.assignee} | `{pt.fto_risk}` | {lit} | {elim} | {pt.design_around} |"
            )
        lines.append("")

    # Stage 3: First-Principles & Idiot Index
    lines.extend(["---", "", "## Stage 3: First-Principles & Idiot-Index Audit", ""])
    if project.physics_limits:
        lines.append("### Fundamental Physics & Chemistry Limits")
        for lim in project.physics_limits:
            lines.append(f"- {lim}")
        lines.append("")

    if project.raw_materials:
        lines.append("### Raw-Atom Floor & Idiot Index")
        lines.append(
            f"- **Hardware Raw Material Floor:** \\${ii['hardware_raw_material_floor_usd']:.2f} "
            f"vs. Market Retail \\${ii['hardware_market_retail_usd']:.2f} → "
            f"**Idiot Index = {ii['hardware_idiot_index']}x**"
        )
        lines.append(f"- **Assessment:** {ii['hardware_interpretation']}")
        if ii["consumable_idiot_index"] is not None:
            lines.append(
                f"- **Consumable Idiot Index:** \\${ii['consumable_annual_retail_usd']:.2f}/yr ÷ "
                f"\\${ii['consumable_raw_material_floor_usd']:.2f} raw = "
                f"**{ii['consumable_idiot_index']}x** — {ii['consumable_note']}"
            )
        lines.append("")

    if project.first_principles_proposals:
        lines.append("### Assumption-Breaking First-Principles Proposals")
        for fp in project.first_principles_proposals:
            lines.append(f"- **`{fp.id}` — {fp.title}:**")
            lines.append(f"  - *Incumbent Assumption:* {fp.incumbent_assumption}")
            lines.append(f"  - *First-Principles Truth:* {fp.fundamental_physics}")
            lines.append(f"  - *Proposed Breakthrough:* {fp.proposed_solution}")
        lines.append("")

    # Stage 4: Chesterton's Fence / Red-Team Audit
    lines.extend(["---", "", "## Stage 4: Chesterton's Fence / Red-Team Audit (Why Didn't Funded Incumbents Build This?)", ""])
    if project.red_team_audits:
        lines.append("| ID | Proposal | Why Incumbents Didn't Build It | Bucket | Verdict | Mitigation / Action |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for rt in project.red_team_audits:
            lines.append(
                f"| `{rt.proposal_id}` | **{rt.proposal_title}** | {rt.why_incumbents_did_not_build_it} | "
                f"`{rt.bucket}` | **`{rt.verdict}`** | {rt.mitigation_or_action} |"
            )
        lines.append("")

    # Stage 5: Clean-Room Synthesis
    lines.extend(["---", "", "## Stage 5: Clean-Room Architecture & Trade-off Resolution", ""])
    if project.tradeoffs:
        for t in project.tradeoffs:
            lines.append(f"- **Conflict:** {t.conflict}")
            lines.append(f"  - **Resolution:** {t.resolution} — *{t.rationale}*")
        lines.append("")

    if project.hydraulic_or_mechanical_mermaid:
        lines.extend([
            "### Mechanical / Hydraulic Architecture",
            "",
            "```mermaid",
            project.hydraulic_or_mechanical_mermaid.strip(),
            "```",
            "",
        ])

    if project.electrical_mermaid:
        lines.extend([
            "### Electrical & Control Architecture",
            "",
            "```mermaid",
            project.electrical_mermaid.strip(),
            "```",
            "",
        ])

    if project.firmware_state_machine:
        lines.append("### Control / Firmware State Machine")
        for idx, step in enumerate(project.firmware_state_machine, start=1):
            lines.append(f"{idx}. {step}")
        lines.append("")

    # Stage 6: Hardware-as-Code BOM
    lines.extend(["---", "", "## Stage 6: Should-Cost BOM & Hardware Economics", ""])
    lines.append(
        f"- **1-Unit Bench Prototype BOM:** \\${bom_econ['prototype_1_unit_usd']:.2f}"
    )
    lines.append(
        f"- **1,000-Unit Mass Production BOM:** \\${bom_econ['mass_prod_1k_unit_usd']:.2f} "
        f"(Gross Margin @ \\${project.target_retail_usd:.0f}: {bom_econ['gross_margin_1k_pct']}%)"
    )
    lines.append(
        f"- **10,000-Unit Volume BOM:** \\${bom_econ['mass_prod_10k_unit_usd']:.2f} "
        f"(Gross Margin @ \\${project.target_retail_usd:.0f}: {bom_econ['gross_margin_10k_pct']}%)"
    )
    lines.append(f"- **Channel Verdict:** {bom_econ['channel_verdict']}")
    lines.append("")

    if project.bom:
        lines.append("| Subsystem | Item | Spec | Proto (USD) | 1k Mass (USD) | Sourcing |")
        lines.append("| :--- | :--- | :--- | ---: | ---: | :--- |")
        for b in project.bom:
            lines.append(
                f"| {b.subsystem} | **{b.item}** | {b.specification} | "
                f"\\${b.proto_total_usd:.2f} | \\${b.mass_prod_1k_usd:.2f} | {b.sourcing_channel} |"
            )
        lines.append("")

    # Stage 7: Physical Validation Plan
    lines.extend(["---", "", "## Stage 7: Physical Validation Plan (Closing the Final ~20% Gap)", ""])
    if project.validation_tests:
        lines.append("| Test | Target Unknown | Method | Pass Criteria | Est. Cost |")
        lines.append("| :--- | :--- | :--- | :--- | ---: |")
        for vt in project.validation_tests:
            lines.append(
                f"| **{vt.name}** | {vt.target_unknown} | {vt.test_method} | "
                f"{vt.pass_criteria} | \\${vt.estimated_cost_usd:.0f} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_bom_csv(project: PhysicalProject) -> str:
    """Serialize project BOM to clean CSV with computed total row."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Subsystem",
            "Item",
            "Specification",
            "Proto_Qty",
            "Proto_Unit_USD",
            "Proto_Total_USD",
            "MassProd_1k_USD",
            "MassProd_10k_USD",
            "Sourcing_Channel",
            "Notes",
        ]
    )
    proto_sum = 0.0
    m1k_sum = 0.0
    m10k_sum = 0.0
    for b in project.bom:
        p_tot = b.proto_total_usd
        m10k = b.mass_prod_10k_usd if b.mass_prod_10k_usd > 0 else round(b.mass_prod_1k_usd * 0.78, 2)
        proto_sum += p_tot
        m1k_sum += b.mass_prod_1k_usd
        m10k_sum += m10k
        writer.writerow(
            [
                b.subsystem,
                b.item,
                b.specification,
                b.proto_qty,
                f"{b.proto_unit_usd:.2f}",
                f"{p_tot:.2f}",
                f"{b.mass_prod_1k_usd:.2f}",
                f"{m10k:.2f}",
                b.sourcing_channel,
                b.notes,
            ]
        )
    writer.writerow(
        [
            "TOTAL",
            "ESTIMATED HARDWARE BOM TOTAL",
            f"Target Retail: ${project.target_retail_usd:.2f}",
            "-",
            f"{proto_sum:.2f}",
            f"{proto_sum:.2f}",
            f"{m1k_sum:.2f}",
            f"{m10k_sum:.2f}",
            "Excludes NRE / Tooling / Certifications",
            "",
        ]
    )
    return buf.getvalue()


def render_cad_starter_script(project: PhysicalProject) -> str:
    """Generate a parametric CadQuery starter script matching project enclosure dimensions."""
    enc = project.enclosure
    safe_name = project.project_name.replace("-", "_")
    return f'''"""
{project.target_product_name} — Parametric CadQuery Enclosure Starter
Generated automatically by PhyRE (PHYsical Reverse Engineering Engine).

Envelope: {enc.width_mm:.1f} mm (W) x {enc.depth_mm:.1f} mm (D) x {enc.height_mm:.1f} mm (H)
Wall thickness: {enc.wall_mm:.1f} mm
Notes: {enc.notes or "Clean-room parametric envelope starter."}

Usage:
    pip install cadquery
    python cad_starter.py
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Envelope:
    width_mm: float = {enc.width_mm:.1f}
    depth_mm: float = {enc.depth_mm:.1f}
    height_mm: float = {enc.height_mm:.1f}
    wall_mm: float = {enc.wall_mm:.1f}


def build_chassis(e: Envelope = Envelope()):
    import cadquery as cq

    outer = (
        cq.Workplane("XY")
        .box(e.width_mm, e.depth_mm, e.height_mm, centered=(True, True, False))
        .edges("|Z")
        .fillet(10.0)
    )
    shell = outer.faces(">Z").shell(-e.wall_mm)

    # Bottom acoustic mounting bosses (4 corners)
    boss_dx = e.width_mm / 2.0 - 22.0
    boss_dy = e.depth_mm / 2.0 - 22.0
    bosses = (
        cq.Workplane("XY")
        .workplane(offset=e.wall_mm)
        .rect(boss_dx * 2.0, boss_dy * 2.0, forConstruction=True)
        .vertices()
        .circle(6.0)
        .extrude(10.0)
    )
    return shell.union(bosses)


if __name__ == "__main__":
    model = build_chassis()
    import cadquery as cq

    cq.exporters.export(model, "{safe_name}_enclosure.step")
    print("Exported {safe_name}_enclosure.step")
'''


def build_wiring_rows(project: PhysicalProject) -> list[dict[str, str]]:
    """Build structured bench-prototype wiring rows from electronic, sensor, and actuator parts."""
    rows: list[dict[str, str]] = []
    for b in project.bom:
        sub = b.subsystem.lower()
        text = f"{b.item} {b.specification}".lower()
        if sub in ("mechanical", "packaging", "vessel", "filtration", "fluidics", "plumbing") and not any(
            k in text for k in ("sensor", "led", "uv", "motor", "fan", "pump", "valve", "solenoid", "heater", "switch")
        ):
            continue
        if any(k in text for k in ("adapter", "power supply", "psu")):
            rail, sig = "Main Direct-Current Input", "Power Input to Main Bus and Voltage Regulator"
        elif any(k in text for k in ("fan", "pump", "solenoid", "valve", "uv")):
            rail, sig = "Main Direct-Current Bus (12V/24V)", "Transistor Switch / Speed Control Pin + Speed or Current Sense"
        elif any(k in text for k in ("oled", "display", "rotary", "encoder")):
            rail, sig = "3.3-Volt Logic Rail", "Two-Wire Serial Bus + Push-Button Input"
        elif any(k in text for k in ("sensor", "probe", "load cell", "flow", "pressure")):
            rail, sig = "3.3-Volt or 5-Volt Regulated", "Serial, Analog, or Digital Sensor Input"
        elif any(k in text for k in ("esp32", "mcu", "controller", "pcb", "pcba")):
            rail, sig = "3.3-Volt Regulated", "Central Microcontroller Board"
        else:
            rail, sig = "Check Part Sheet", "Verify Pinout on Component Sheet"
        rows.append(
            {
                "component": b.item,
                "subsystem": b.subsystem,
                "power_rail": rail,
                "signal_interface": sig,
                "notes": b.specification,
            }
        )
    return rows


def render_wiring_guide_csv(project: PhysicalProject) -> str:
    """Generate a starter bench-prototype wiring table from electronic, sensor, and actuator parts."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Component", "Subsystem", "Power_Rail", "Signal_Interface", "Prototype_Notes"]
    )
    for r in build_wiring_rows(project):
        writer.writerow(
            [r["component"], r["subsystem"], r["power_rail"], r["signal_interface"], r["notes"]]
        )
    return buf.getvalue()


def render_firmware_starter_cpp(project: PhysicalProject) -> str:
    """Generate a clean starter C++ / Arduino embedded control skeleton matching Stage 5 logic."""
    states = project.firmware_state_machine or [
        "IDLE: All actuators disabled; poll safety sensors continuously.",
        "ACTIVE: Run closed-loop control while monitoring fault thresholds.",
        "FAULT_LOCKOUT: Cut actuator power rail immediately on anomaly.",
    ]
    state_comments = "\n".join(f" * {i + 1}. {s}" for i, s in enumerate(states))
    return f"""/*
 * {project.target_product_name} — Starter Embedded Control Sketch (C++ / Arduino)
 * Generated by PhyRE as a benchtop prototype starting point.
 *
 * Control State Sequence:
{state_comments}
 *
 * IMPORTANT: Verify pin assignments, voltage levels, and hardware safety cutoffs
 * before energizing motors, heaters, or fluid valves.
 */

#include <Arduino.h>

enum class SystemState {{
  IDLE,
  ACTIVE,
  FAULT_LOCKOUT
}};

constexpr int PIN_ACTUATOR_CONTROL = 4;   // Pulse-width speed or transistor gate pin
constexpr int PIN_SAFETY_SENSOR    = 5;   // Leak, stall, or over-temperature fault input
constexpr int PIN_USER_BUTTON      = 6;   // Start / mode toggle input

SystemState currentState = SystemState::IDLE;

void disableAllActuators() {{
  analogWrite(PIN_ACTUATOR_CONTROL, 0);
}}

bool safetyFaultDetected() {{
  // Replace with actual leak strip, rotor stall, pressure, or thermal threshold check
  return digitalRead(PIN_SAFETY_SENSOR) == LOW;
}}

void setup() {{
  Serial.begin(115200);
  pinMode(PIN_ACTUATOR_CONTROL, OUTPUT);
  pinMode(PIN_SAFETY_SENSOR, INPUT_PULLUP);
  pinMode(PIN_USER_BUTTON, INPUT_PULLUP);
  disableAllActuators();
  Serial.println("{project.target_product_name} prototype controller initialized.");
}}

void loop() {{
  if (safetyFaultDetected()) {{
    disableAllActuators();
    currentState = SystemState::FAULT_LOCKOUT;
  }}

  switch (currentState) {{
    case SystemState::IDLE:
      disableAllActuators();
      if (digitalRead(PIN_USER_BUTTON) == LOW) {{
        currentState = SystemState::ACTIVE;
        delay(200);
      }}
      break;

    case SystemState::ACTIVE:
      // Ramp actuator smoothly; replace 160 with sensor-driven closed-loop duty cycle
      analogWrite(PIN_ACTUATOR_CONTROL, 160);
      if (digitalRead(PIN_USER_BUTTON) == LOW) {{
        currentState = SystemState::IDLE;
        delay(200);
      }}
      break;

    case SystemState::FAULT_LOCKOUT:
      disableAllActuators();
      Serial.println("FAULT_LOCKOUT: Inspect sensors and power-cycle to reset.");
      delay(1000);
      break;
  }}
}}
"""


def compile_project_artifacts(
    project: PhysicalProject,
    output_dir: str | Path,
) -> dict[str, str]:
    """Write compiled Dossier Markdown, BOM CSV, CadQuery starter, wiring guide, firmware starter, and HTML brief."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    dossier_path = out / "DOSSIER.md"
    bom_path = out / "bom_should_cost.csv"
    cad_path = out / "cad_starter.py"
    wiring_path = out / "wiring_guide.csv"
    firmware_path = out / "firmware_starter.cpp"
    dashboard_path = out / "dashboard.html"

    from .web_ui import export_dashboard_html

    dossier_path.write_text(render_dossier_markdown(project), encoding="utf-8")
    bom_path.write_text(render_bom_csv(project), encoding="utf-8")
    cad_path.write_text(render_cad_starter_script(project), encoding="utf-8")
    wiring_path.write_text(render_wiring_guide_csv(project), encoding="utf-8")
    firmware_path.write_text(render_firmware_starter_cpp(project), encoding="utf-8")
    export_dashboard_html(project, dashboard_path)

    return {
        "dossier_md": str(dossier_path),
        "bom_csv": str(bom_path),
        "cad_starter_py": str(cad_path),
        "wiring_guide_csv": str(wiring_path),
        "firmware_starter_cpp": str(firmware_path),
        "dashboard_html": str(dashboard_path),
    }
