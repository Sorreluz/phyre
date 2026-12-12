"""Unit tests for PhyRE's universal domain-independent engineering, math, and physics kernel."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fixtures import make_synthetic_complete_project
from phyre.engineering import recommend_copper_wire_awg, run_universal_engineering_checks
from phyre.mcp_server import dispatch_tool
from phyre.models import BOMItem, EnclosureDimensions, FMEAItem, InterfaceContract, ToleranceChain
from phyre.pipeline import load_project, save_project


class TestUniversalEngineeringKernel(unittest.TestCase):
    def test_ohm_ampacity_and_thermal_equilibrium(self) -> None:
        self.assertEqual(recommend_copper_wire_awg(1.5), "22 AWG")
        self.assertEqual(recommend_copper_wire_awg(8.5), "16 AWG")
        self.assertEqual(recommend_copper_wire_awg(15.0), "12 AWG")

        # 1. Tiny sealed plastic box with 200W load on a 24V barrel plug -> violates BOTH ampacity (>5A) & thermal equilibrium
        proj = make_synthetic_complete_project()
        proj.enclosure = EnclosureDimensions(width_mm=100.0, depth_mm=100.0, height_mm=100.0, wall_mm=2.0)
        proj.bom = [
            BOMItem("Electronics", "External Power Adapter", "24V 10A (240W) 5.5x2.1mm barrel plug", 1, 45.0, 14.0),
            BOMItem("Actuator", "24V High-Power Motor", "24V DC (200W) continuous motor", 1, 80.0, 28.0),
        ]
        res = run_universal_engineering_checks(proj)
        self.assertFalse(res["passed"])
        checks = {i["check"] for i in res["issues"]}
        self.assertIn("connector_ampacity_exceeded", checks)
        self.assertIn("thermal_equilibrium_exceeded", checks)
        self.assertEqual(res["electrical_and_thermal"]["recommended_min_wire_gauge"], "16 AWG")

        # 2. Larger ventilated aluminum enclosure + 6-pin Molex plug clears both ampacity and thermal checks
        proj.enclosure = EnclosureDimensions(width_mm=240.0, depth_mm=260.0, height_mm=260.0, wall_mm=2.0)
        proj.bom = [
            BOMItem("Electronics", "External Power Brick", "24V 12A (280W) 6-pin Molex Mini-Fit", 1, 70.0, 20.0),
            BOMItem("Actuator", "24V Brushless Motor + Cooling Fan", "24V DC (200W) motor with aluminum heatsink and fan", 1, 90.0, 30.0),
        ]
        res_ok = run_universal_engineering_checks(proj)
        self.assertTrue(res_ok["passed"], res_ok["issues"])
        self.assertLess(res_ok["electrical_and_thermal"]["estimated_temp_rise_c"], 28.0)

    def test_rotational_power_conservation(self) -> None:
        proj = make_synthetic_complete_project()
        # Impossible motor claim: 5.0 N-m at 3000 RPM = 1,570.8 W mechanical on a 100 W motor!
        proj.bom = [
            BOMItem("Drivetrain", "Overstated Spindle Motor", "24V DC (100W) 3000 RPM 5.0 N-m torque", 1, 50.0, 18.0),
        ]
        bad = run_universal_engineering_checks(proj)
        self.assertFalse(bad["passed"])
        self.assertIn("rotational_power_conservation", {i["check"] for i in bad["issues"]})

        # Physically consistent motor: 1.27 N-m at 1500 RPM = 199.5 W on a 200 W motor
        proj.bom = [
            BOMItem("Drivetrain", "Consistent Brushless Motor", "24V DC (200W) 1500 RPM 1.27 N-m", 1, 120.0, 44.0),
        ]
        good = run_universal_engineering_checks(proj)
        self.assertTrue(good["passed"], good["issues"])
        self.assertEqual(len(good["rotational_mechanics"]), 1)
        self.assertTrue(good["rotational_mechanics"][0]["physically_consistent"])

    def test_3d_packing_density_and_rss_tolerance_stackup(self) -> None:
        proj = make_synthetic_complete_project()
        proj.enclosure = EnclosureDimensions(width_mm=120.0, depth_mm=120.0, height_mm=120.0, wall_mm=2.0)
        proj.bom = [
            BOMItem("SubA", "Block A", "100x100x70 mm solid module", 1, 20.0, 8.0),
            BOMItem("SubB", "Block B", "100x100x70 mm solid module", 1, 20.0, 8.0),
        ]
        proj.tolerance_chains = [
            ToleranceChain(
                name="Coaxial Spindle Runout",
                feature_tolerances_mm=[0.02, 0.02, 0.02],
                max_allowable_mm=0.025,
            )
        ]
        res = run_universal_engineering_checks(proj)
        self.assertFalse(res["passed"])
        checks = {i["check"] for i in res["issues"]}
        self.assertIn("volume_packing_conservation", checks)
        self.assertIn("tolerance_stackup_exceeded", checks)

        # Tightening tolerances to +/-0.005 mm passes both worst-case (0.015) and RSS (0.0087) <= 0.025
        proj.enclosure = EnclosureDimensions(width_mm=240.0, depth_mm=240.0, height_mm=240.0, wall_mm=2.0)
        proj.tolerance_chains = [
            ToleranceChain(
                name="Coaxial Spindle Runout",
                feature_tolerances_mm=[0.005, 0.005, 0.005],
                max_allowable_mm=0.025,
            )
        ]
        res_ok = run_universal_engineering_checks(proj)
        self.assertTrue(res_ok["passed"], res_ok["issues"])
        self.assertEqual(res_ok["packing_and_tolerances"]["tolerance_chains"][0]["status"], "PASS")

    def test_interface_contracts_fmea_dfma_and_mcp_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "uni_ws"
            proj = make_synthetic_complete_project()
            proj.bom = [
                BOMItem("Power", "24V Brick", "24V DC 10A 6-pin Molex", 1, 50.0, 18.0, part_code="P01"),
                BOMItem("Hardware", "Mixed Screws", "M2, M3, M4, M5 screws", 1, 5.0, 1.0, part_code="P02"),
            ]
            save_project(proj, ws)

            # Record mismatched mechanical & overloaded electrical interface contracts via MCP
            dispatch_tool(
                "phyre_record_interface_contract",
                {
                    "project_path": str(ws),
                    "interface_id": "IF-MECH-01",
                    "domain": "mechanical_fit",
                    "source_part": "P01",
                    "target_part": "P02",
                    "source_spec": "14.0 mm motor shaft",
                    "target_spec": "15.0 mm bearing bore",
                },
            )
            ic_res = dispatch_tool(
                "phyre_record_interface_contract",
                {
                    "project_path": str(ws),
                    "interface_id": "IF-PWR-01",
                    "domain": "electrical_power",
                    "source_part": "P01",
                    "target_part": "C01",
                    "source_spec": "24V DC 6-pin Molex",
                    "target_spec": "24V DC barrel jack",
                    "max_rating": 5.0,
                    "operating_value": 8.3,
                    "unit": "A",
                },
            )
            eng_res = dispatch_tool(
                "phyre_record_engineering_analysis",
                {
                    "project_path": str(ws),
                    "tolerance_chains": [
                        {"name": "Gap Stack", "feature_tolerances_mm": [0.05, 0.05], "max_allowable_mm": 0.08}
                    ],
                    "fmea_items": [
                        {
                            "failure_mode": "Open-lid rotating hazard",
                            "effect": "Operator injury",
                            "cause": "Lid removed while spinning",
                            "severity": 9,
                            "occurrence": 4,
                            "detection": 5,
                            "hardware_safeguard": "",
                            "verification_test": "",
                        }
                    ],
                },
            )
            self.assertEqual(ic_res["total_interfaces"], 2)
            self.assertEqual(eng_res["fmea_items_count"], 1)

            reloaded = load_project(ws)
            check = run_universal_engineering_checks(reloaded)
            self.assertFalse(check["passed"])
            checks = {i["check"] for i in check["issues"]}
            self.assertIn("interface_contract_mismatch", checks)
            self.assertIn("interface_contract_overload", checks)
            self.assertIn("fmea_unmitigated_hazard", checks)
            self.assertIn("dfma_fastener_proliferation", checks)
            self.assertIn("tolerance_stackup_worst_case", checks)

            # Mitigating FMEA hazard and fixing contracts clears errors
            reloaded.interface_contracts = [
                InterfaceContract("IF-MECH-01", "mechanical_fit", "P01", "P02", "14.0 mm shaft", "14.0 mm coupler bore", 12.0, 2.0, "N-m", 1.5),
                InterfaceContract("IF-PWR-01", "electrical_power", "P01", "C01", "24V DC 6-pin Molex", "24V DC 6-pin Molex receptacle", 13.0, 8.3, "A", 1.25),
            ]
            reloaded.fmea_items = [
                FMEAItem("Open-lid rotating hazard", "Operator injury", "Lid removed", 9, 2, 2, "Hardware series microswitch interlock", "Lid cutoff bench test")
            ]
            reloaded.tolerance_chains = [ToleranceChain("Gap Stack", [0.02, 0.02], 0.08)]
            reloaded.bom[1].specification = "M4 stainless screws only"
            clean = run_universal_engineering_checks(reloaded)
            self.assertTrue(clean["passed"], clean["issues"])
            self.assertEqual(len(clean["issues"]), 0, clean["issues"])

    def test_parametric_stl_mesh_and_single_source_of_truth_viewer(self) -> None:
        import struct
        from phyre.geometry import build_parametric_stl_bytes
        from phyre.web_ui import render_dashboard_html

        for cat in (
            "single-dose 64mm flat-burr rotary mill",
            "countertop reverse osmosis water purifier",
            "generic benchtop instrument",
        ):
            proj = make_synthetic_complete_project()
            proj.category = cat
            stl = build_parametric_stl_bytes(proj)
            self.assertGreater(len(stl), 84)
            tri_count = struct.unpack("<I", stl[80:84])[0]
            self.assertGreater(tri_count, 20)
            self.assertEqual(len(stl), 84 + tri_count * 50)

        proj = make_synthetic_complete_project()
        proj.category = "single-dose 64mm flat-burr rotary mill"
        html_out = render_dashboard_html(proj, asset_url_prefix="/assets/test/")
        self.assertIn("addOrientedCyl", html_out)
        self.assertIn("parseStlBuffer", html_out)
        self.assertIn("/api/mesh/", html_out)

    def test_revision1_bench_rig_and_universal_data_driven_primitives(self) -> None:
        import struct
        from phyre.generators import render_cad_starter_script
        from phyre.geometry import build_parametric_stl_bytes
        from phyre.retrospective import audit_engine_gaps
        from phyre.web_ui import render_dashboard_html

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "rev1_ws"
            proj = make_synthetic_complete_project()
            proj.hardware_revision = "rev1_bench_rig"
            proj.bom = [
                BOMItem("Mechanical", "Custom CNC Unibody Shell", "Machined aluminum enclosure", 1, 140.0, 35.0, part_code="C01", acquisition_type="custom_fabricated"),
            ]
            save_project(proj, ws)

            # 1. Rev 1 warns against premature expensive custom enclosures and skips beauty-render requirement
            eng_warn = run_universal_engineering_checks(proj)
            self.assertIn("rev1_premature_custom_enclosure", {i["check"] for i in eng_warn["issues"]})
            audit = audit_engine_gaps(proj, workspace=ws)
            self.assertNotIn("missing_studio_concept_render", {g["id"] for g in audit["gaps"]})

            # 2. Universal product-agnostic primitives via MCP drive STL, CAD, and Studio 3D from one single list
            prim_res = dispatch_tool(
                "phyre_set_geometry_primitives",
                {
                    "project_path": str(ws),
                    "primitives": [
                        {"label": "Open Baseplate", "shape": "box", "x_mm": 0, "y_mm": -120, "z_mm": 0, "sx_mm": 320, "sy_mm": 10, "sz_mm": 220, "color_hex": "#d4d4d8", "module_id": "M1"},
                        {"label": "Drive Motor", "shape": "cylinder", "x_mm": -80, "y_mm": -60, "z_mm": 0, "sx_mm": 64, "sy_mm": 110, "axis": "z", "tilt_x_deg": 15, "color_hex": "#27272a", "module_id": "M1"},
                        {"label": "Filter Cylinder", "shape": "cylinder", "x_mm": 80, "y_mm": 0, "z_mm": -20, "sx_mm": 54, "sy_mm": 240, "axis": "y", "color_hex": "#f4f4f5", "module_id": "M2"},
                    ],
                },
            )
            self.assertEqual(prim_res["primitives_count"], 3)
            reloaded = load_project(ws)
            self.assertEqual(len(reloaded.geometry_primitives), 3)

            stl = build_parametric_stl_bytes(reloaded)
            tri_count = struct.unpack("<I", stl[80:84])[0]
            self.assertGreater(tri_count, 100)
            self.assertEqual(len(stl), 84 + tri_count * 50)

            cad_src = render_cad_starter_script(reloaded)
            self.assertIn("primitive_assembly", cad_src)
            self.assertIn("Open Baseplate", cad_src)
            self.assertIn("Drive Motor", cad_src)

            html_out = render_dashboard_html(reloaded, workspace=ws, asset_url_prefix="/assets/rev1/")
            self.assertIn("Rev 1 · Open Bench Rig", html_out)
            self.assertIn("Open Baseplate", html_out)
            self.assertIn("How these machines work &amp; our approach", html_out)
            self.assertIn("electrical-flow-svg", html_out)
            self.assertIn("connection-map-wrap", html_out)
            self.assertIn("btn-connections", html_out)
            self.assertIn("draw3DCurve", html_out)
            self.assertIn("FLOW_LABELS", html_out)
            self.assertIn("Drive / material path", html_out)
            self.assertIn("booklet-nav", html_out)
            self.assertIn("booklet-pager", html_out)
            self.assertIn("btn-next-page", html_out)
            self.assertIn("btn-toggle-all-pages", html_out)
            self.assertIn("viewer-legend", html_out)
            self.assertIn("how-general-wrap", html_out)
            self.assertIn("how-primer-card", html_out)
            self.assertIn("how-approach-divider", html_out)
            self.assertIn("how-overview-wrap", html_out)
            self.assertIn("how-modules-grid", html_out)
            self.assertIn("how-mod-jump", html_out)

            # 3. Retrospective audit must flag missing flow diagrams and unlinked 3D part codes
            from phyre.retrospective import audit_engine_gaps

            reloaded.hydraulic_or_mechanical_mermaid = ""
            reloaded.electrical_mermaid = ""
            gap_ids_missing = {g["id"] for g in audit_engine_gaps(reloaded)["gaps"]}
            self.assertIn("missing_system_flow_diagrams", gap_ids_missing)

            reloaded.hydraulic_or_mechanical_mermaid = "flowchart LR\n  IN[Feed] --> M[P01 Drive Motor] --> OUT[P02 Filter Cylinder]"
            reloaded.electrical_mermaid = "flowchart LR\n  PSU[P03 Brick] --> M[P01 Drive Motor]"
            # Primitives above lack P01/P02 codes -> should trigger unlinked_3d_connection_codes
            gap_ids_unlinked = {g["id"] for g in audit_engine_gaps(reloaded)["gaps"]}
            self.assertNotIn("missing_system_flow_diagrams", gap_ids_unlinked)
            self.assertIn("unlinked_3d_connection_codes", gap_ids_unlinked)

            # Tag primitives with matching P01/P02 codes -> unlinked_3d_connection_codes clears cleanly
            reloaded.geometry_primitives[1].label = "P01 Drive Motor"
            reloaded.geometry_primitives[2].label = "P02 Filter Cylinder"
            gap_ids_linked = {g["id"] for g in audit_engine_gaps(reloaded)["gaps"]}
            self.assertNotIn("unlinked_3d_connection_codes", gap_ids_linked)

    def test_primitive_3d_collision_detection(self) -> None:
        from phyre.engineering import evaluate_primitive_collisions
        from phyre.models import SolidPrimitive

        proj = make_synthetic_complete_project()
        proj.geometry_primitives = [
            SolidPrimitive(label="Open Baseplate", shape="box", x_mm=0, y_mm=-100, z_mm=0, sx_mm=300, sy_mm=10, sz_mm=200),
            # Flush on top of baseplate (bottom = -95 == baseplate top -95 -> 0 mm overlap, must PASS)
            SolidPrimitive(label="P01 Pump", shape="box", x_mm=-50, y_mm=-75, z_mm=0, sx_mm=60, sy_mm=40, sz_mm=60),
            # Translucent glass shroud around pump (alpha 0.45 -> must NOT trigger solid collision)
            SolidPrimitive(label="Glass Cover", shape="box", x_mm=-50, y_mm=-75, z_mm=0, sx_mm=80, sy_mm=60, sz_mm=80, alpha=0.45),
            # Two boolean-union panels belonging to ONE custom fabricated part C02 -> must NOT self-collide
            SolidPrimitive(label="Left Wall (C02)", shape="box", x_mm=100, y_mm=0, z_mm=0, sx_mm=10, sy_mm=100, sz_mm=80),
            SolidPrimitive(label="Top Flange (C02)", shape="box", x_mm=100, y_mm=48, z_mm=0, sx_mm=40, sy_mm=10, sz_mm=80),
        ]
        issues, metrics = evaluate_primitive_collisions(proj)
        self.assertEqual(metrics["collision_count"], 0, issues)
        self.assertEqual(issues, [])

        # Add a second solid part crashing straight through P01 Pump -> MUST trigger hard ERROR
        proj.geometry_primitives.append(
            SolidPrimitive(label="P02 Valve", shape="box", x_mm=-35, y_mm=-75, z_mm=5, sx_mm=40, sy_mm=30, sz_mm=40)
        )
        issues2, metrics2 = evaluate_primitive_collisions(proj)
        self.assertEqual(metrics2["collision_count"], 1)
        self.assertEqual(issues2[0]["check"], "primitive_3d_collision")
        self.assertEqual(issues2[0]["severity"], "ERROR")
        self.assertIn("P01 Pump", issues2[0]["message"])
        self.assertIn("P02 Valve", issues2[0]["message"])

    def test_all_seven_new_universal_physics_math_and_geometry_laws(self) -> None:
        from phyre.engineering import (
            evaluate_assembly_geometry,
            evaluate_electrical_transients,
            evaluate_fluid_and_pressure,
            evaluate_material_and_safety,
            evaluate_static_stability,
            evaluate_structural_mechanics,
            evaluate_vibration_and_resonance,
            run_universal_engineering_checks,
        )
        from phyre.models import BOMItem, SolidPrimitive

        # Law 7: Static Equilibrium & Tipping (overhanging heavy weight outside support footprint -> ERROR)
        p_tip = make_synthetic_complete_project()
        p_tip.geometry_primitives = [
            SolidPrimitive(label="Base Plinth", shape="box", x_mm=0, y_mm=-100, z_mm=0, sx_mm=100, sy_mm=10, sz_mm=100),
            SolidPrimitive(label="Heavy Motor Stack", shape="box", x_mm=140, y_mm=80, z_mm=0, sx_mm=90, sy_mm=120, sz_mm=90),
        ]
        tip_issues, tip_m = evaluate_static_stability(p_tip)
        self.assertTrue(tip_m["checked"])
        self.assertTrue(any(i["check"] == "static_tipping_instability" and i["severity"] == "ERROR" for i in tip_issues))

        # Law 8: Structural Bending & Shaft Torsional Shear (thin 1.5 mm HDPE under 12 kg + 3 mm shaft at 4 N-m -> ERRORS)
        p_str = make_synthetic_complete_project()
        p_str.hardware_revision = "rev1_bench_rig"
        p_str.enclosure.width_mm = 300.0
        p_str.enclosure.depth_mm = 260.0
        p_str.enclosure.wall_mm = 1.5
        p_str.enclosure.notes = "1.5 mm HDPE flat baseplate"
        p_str.geometry_primitives = [
            SolidPrimitive(label="Flat Baseplate", shape="box", x_mm=0, y_mm=-100, z_mm=0, sx_mm=300, sy_mm=1.5, sz_mm=260),
        ]
        p_str.raw_materials[0].mass_kg = 12.0
        p_str.bom.append(BOMItem("Drive", "High-Torque Motor", "24V DC, 4.0 N-m torque, 3 mm shaft", 1, 50.0, 20.0))
        str_issues, str_m = evaluate_structural_mechanics(p_str)
        str_checks = {i["check"] for i in str_issues}
        self.assertIn("structural_plate_yield", str_checks)
        self.assertIn("structural_plate_deflection", str_checks)
        self.assertIn("shaft_torsional_yield", str_checks)
        self.assertGreater(str_m["deflection_mm"], str_m["deflection_limit_mm"])

        # Law 9: Fluid & Airflow Pressure Deficit + Velocity Choking + Pressure Burst Margin
        p_fl = make_synthetic_complete_project()
        p_fl.physics_limits.append("Target suction static pressure 3200 Pa across carpet")
        p_fl.bom.append(BOMItem("Air", "Radial Blower", "24V DC blower, 1020 Pa static pressure", 1, 45.0, 15.0))
        p_fl.bom.append(BOMItem("Fluidics", "High-Flow Pump", "24V DC pump, 4.0 L/min, 100 PSI nominal", 1, 35.0, 12.0))
        p_fl.bom.append(BOMItem("Fluidics", "Thin Tubing", "1/4-in OD polyethylene tubing, 90 PSI rated", 1, 8.0, 2.0))
        fl_issues, fl_m = evaluate_fluid_and_pressure(p_fl)
        fl_checks = {i["check"] for i in fl_issues}
        self.assertIn("fluid_pressure_deficit", fl_checks)
        self.assertIn("fluid_tube_velocity_choking", fl_checks)
        self.assertIn("fluid_pressure_burst_margin", fl_checks)
        self.assertGreater(fl_m["tube_velocity_m_s"], 3.0)

        # Law 10: Electrical Transients (thin 26 AWG drop + stall inrush + missing flyback + high battery C-rate)
        p_tr = make_synthetic_complete_project()
        p_tr.bom = [
            BOMItem("Electronics", "Power Harness", "26 AWG thin wire lead", 1, 4.0, 1.0),
            BOMItem("Electronics", "Controller", "ESP32-S3 microcontroller", 1, 12.0, 4.0),
            BOMItem("Fluidics", "Solenoid Valve", "24V DC solenoid, stall current 12 A", 1, 18.0, 5.0),
            BOMItem("Power", "Lithium Battery Pack", "12V 500 mAh Li-ion battery pack", 1, 20.0, 8.0),
        ]
        tr_issues, tr_m = evaluate_electrical_transients(
            p_tr,
            {"bus_voltage_v": 12.0, "estimated_bus_current_a": 6.0, "psu_rated_amps": 5.0, "active_load_watts": 72.0},
        )
        tr_checks = {i["check"] for i in tr_issues}
        self.assertIn("wire_voltage_drop_excessive", tr_checks)
        self.assertIn("electrical_inrush_brownout", tr_checks)
        self.assertIn("inductive_flyback_protection", tr_checks)
        self.assertIn("battery_discharge_crate", tr_checks)
        self.assertGreater(tr_m["battery_c_rate"], 10.0)

        # Law 11: Vibration Resonance Band (750 RPM = 12.5 Hz right on ~12.9 Hz silicone mount natural frequency)
        p_vb = make_synthetic_complete_project()
        p_vb.bom.append(BOMItem("Drive", "Motor on Silicone Mounts", "24V motor, 750 RPM, rubber isolation mounts", 1, 30.0, 10.0))
        vb_issues, vb_m = evaluate_vibration_and_resonance(p_vb)
        self.assertTrue(any(i["check"] == "vibration_resonance_band" for i in vb_issues))
        self.assertAlmostEqual(vb_m["forcing_frequency_hz"], 12.5, places=1)

        # Law 12: Assembly Geometry (thin 0.5 mm plastic wall + tight 1/4-in tube bend without elbows)
        p_ag = make_synthetic_complete_project()
        p_ag.enclosure.wall_mm = 0.5
        p_ag.enclosure.notes = "0.5 mm PLA shell"
        p_ag.bom = [BOMItem("Fluidics", "Tubing", "1/4-in OD polyethylene tubing", 1, 8.0, 2.0)]
        p_ag.hydraulic_or_mechanical_mermaid = "flowchart LR\n  A[P01 Pump] --> B[P02 Filter]"
        p_ag.geometry_primitives = [
            SolidPrimitive(label="P01 Pump", shape="box", x_mm=0, y_mm=0, z_mm=0, sx_mm=40, sy_mm=40, sz_mm=40),
            SolidPrimitive(label="P02 Filter", shape="box", x_mm=15, y_mm=0, z_mm=0, sx_mm=40, sy_mm=40, sz_mm=40),
        ]
        ag_issues, _ = evaluate_assembly_geometry(p_ag)
        ag_checks = {i["check"] for i in ag_issues}
        self.assertIn("manufacturable_wall_thickness", ag_checks)
        self.assertIn("minimum_tube_bend_radius", ag_checks)

        # Law 13: Material Science & Safety (Aluminum + Copper galvanic corrosion, PLA melting at 52C, wet/dry 2 mm gap)
        p_ms = make_synthetic_complete_project()
        p_ms.category = "countertop water purifier"
        p_ms.enclosure.notes = "PLA enclosure housing"
        p_ms.bom = [
            BOMItem("Fluidics", "Aluminum Water Manifold", "Bare aluminum water pump block", 1, 20.0, 6.0),
            BOMItem("Fluidics", "Copper Water Spout", "Copper water outlet fitting", 1, 12.0, 3.0),
        ]
        p_ms.geometry_primitives = [
            SolidPrimitive(label="P01 Water Pump", shape="box", x_mm=0, y_mm=0, z_mm=0, sx_mm=40, sy_mm=40, sz_mm=40),
            SolidPrimitive(label="P02 ESP32 Controller", shape="box", x_mm=42, y_mm=0, z_mm=0, sx_mm=40, sy_mm=20, sz_mm=40),
        ]
        ms_issues, _ = evaluate_material_and_safety(p_ms, {"estimated_steady_temp_c": 52.0})
        ms_checks = {i["check"] for i in ms_issues}
        self.assertIn("galvanic_corrosion_risk", ms_checks)
        self.assertIn("polymer_thermal_deflection", ms_checks)
        self.assertIn("wet_dry_splash_clearance", ms_checks)

        # Full runner reports all 19 universal laws evaluated
        full = run_universal_engineering_checks(make_synthetic_complete_project())
        self.assertEqual(full["laws_evaluated"], 19)

    def test_all_six_cross_disciplinary_science_laws(self) -> None:
        from phyre.engineering import (
            evaluate_acoustics,
            evaluate_control_and_failsafes,
            evaluate_ergonomics_and_human_safety,
            evaluate_hygiene_and_chemistry,
            evaluate_isolation_and_emc,
            evaluate_reliability_and_aging,
        )
        from phyre.models import BOMItem

        # Law 14: Acoustics (2x 70 dBA fans = 73.0 dBA warning; 2x 74 dBA fans = 77.0 dBA error)
        p_ac = make_synthetic_complete_project()
        p_ac.bom = [
            BOMItem("Airflow", "High-Speed Radial Fan", "24V blower, 74 dBA at 1m", 2, 25.0, 8.0),
        ]
        ac_issues, ac_m = evaluate_acoustics(p_ac)
        self.assertAlmostEqual(ac_m["combined_dba"], 77.0, places=1)
        self.assertLess(ac_m["derated_80pct_dba"], 73.0)
        self.assertTrue(any(i["check"] == "acoustic_noise_excessive" and i["severity"] == "ERROR" for i in ac_issues))

        # Law 15: Ergonomics & Human Safety (bare aluminum at 68 C burn hazard + 7.5 L tank > 7 kg + unguarded blade)
        p_er = make_synthetic_complete_project()
        p_er.enclosure.notes = "2.0 mm bare aluminum panel"
        p_er.firmware_state_machine = ["IDLE: off"]
        p_er.fmea_items = []
        p_er.bom = [
            BOMItem("Fluidics", "Removable Water Tank", "7.5 L molded tank", 1, 20.0, 5.0),
            BOMItem("Drive", "Rotary Cutting Blade", "Stainless blade", 1, 15.0, 4.0),
            BOMItem("Drive", "Motor", "24V DC motor", 1, 25.0, 8.0),
            BOMItem("Power", "PSU", "24V brick", 1, 18.0, 6.0),
            BOMItem("Frame", "Rail", "Aluminum rail", 1, 12.0, 3.0),
        ]
        er_issues, er_m = evaluate_ergonomics_and_human_safety(p_er, {"estimated_steady_temp_c": 68.0})
        er_checks = {i["check"] for i in er_issues}
        self.assertIn("human_burn_hazard", er_checks)
        self.assertIn("ergonomic_lift_overload", er_checks)
        self.assertIn("pinch_point_guard_missing", er_checks)
        self.assertAlmostEqual(er_m["max_removable_lift_kg"], 7.95, places=2)

        # Law 16: Microbiology, Hygiene & Water Chemistry (stagnant tank + unspecified wetted tubing + heated boiler)
        p_hy = make_synthetic_complete_project()
        p_hy.category = "countertop hot water brewer"
        p_hy.enclosure.notes = "Sealed metal box"
        p_hy.firmware_state_machine = ["IDLE: wait", "BREW: run pump"]
        p_hy.tradeoffs = []
        p_hy.validation_tests = []
        p_hy.bom = [
            BOMItem("Fluidics", "Internal Water Tank", "2.0 L plastic tank", 1, 15.0, 4.0),
            BOMItem("Fluidics", "Water Tubing", "1/4-in vinyl hose", 1, 5.0, 1.0),
            BOMItem("Thermal", "Immersion Boiler", "24V 80W water boiler", 1, 28.0, 9.0),
            BOMItem("Fluidics", "Water Pump", "24V DC pump", 1, 22.0, 7.0),
            BOMItem("Power", "External Brick", "24V UL Class II brick", 1, 20.0, 7.0),
        ]
        hy_issues, _ = evaluate_hygiene_and_chemistry(p_hy, {"estimated_steady_temp_c": 40.0})
        hy_checks = {i["check"] for i in hy_issues}
        self.assertIn("biofilm_stagnation_risk", hy_checks)
        self.assertIn("food_contact_certification_missing", hy_checks)
        self.assertIn("mineral_scaling_risk", hy_checks)

        # Law 17: Reliability Physics & Chemical Aging (65 C -> Arrhenius ~0.063x + 3000 RPM plain sleeve bushing)
        p_rl = make_synthetic_complete_project()
        p_rl.bom = [
            BOMItem("Drive", "High-Speed Spindle", "24V motor, 3000 RPM on plain bushing", 1, 30.0, 10.0),
        ]
        rl_issues, rl_m = evaluate_reliability_and_aging(p_rl, {"estimated_steady_temp_c": 65.0})
        rl_checks = {i["check"] for i in rl_issues}
        self.assertAlmostEqual(rl_m["arrhenius_life_multiplier"], 0.062, places=2)
        self.assertIn("arrhenius_thermal_aging_high", rl_checks)
        self.assertIn("bearing_wear_life_risk", rl_checks)

        # Law 18: Control Theory & Fail-Safe Dynamics (MCU + boiler without temp sensor or fault lockout state)
        p_ct = make_synthetic_complete_project()
        p_ct.firmware_state_machine = ["IDLE: standby", "HEAT: energize element", "BREW: run pump"]
        p_ct.bom = [
            BOMItem("Electronics", "Controller", "ESP32-S3 microcontroller", 1, 12.0, 4.0),
            BOMItem("Thermal", "Cartridge Heater", "24V 60W heating element", 1, 15.0, 4.0),
            BOMItem("Fluidics", "Pump", "24V DC pump", 1, 20.0, 6.0),
            BOMItem("Power", "Brick", "24V external brick", 1, 20.0, 6.0),
            BOMItem("Frame", "Plate", "Aluminum plate", 1, 15.0, 5.0),
        ]
        ct_issues, _ = evaluate_control_and_failsafes(p_ct)
        ct_checks = {i["check"] for i in ct_issues}
        self.assertIn("control_failsafe_state_missing", ct_checks)
        self.assertIn("thermal_runaway_sensor_missing", ct_checks)

        # Law 19: Electrical Isolation & EMC (internal 120VAC PSU without fuse/earth + noisy pump with analog TDS)
        p_iso = make_synthetic_complete_project()
        p_iso.enclosure.notes = "Open aluminum plate"
        p_iso.fmea_items = []
        p_iso.bom = [
            BOMItem("Power", "Internal AC Supply", "120VAC LRS-150-24 open-frame power supply", 1, 24.0, 9.0),
            BOMItem("Fluidics", "Booster Pump", "24V DC 3.0A diaphragm pump", 1, 28.0, 10.0),
            BOMItem("Sensors", "Analog TDS Probe", "Raw analog conductivity probe", 1, 10.0, 3.0),
            BOMItem("Electronics", "Controller", "Bare MCU board", 1, 12.0, 4.0),
            BOMItem("Frame", "Baseplate", "Aluminum plate", 1, 15.0, 5.0),
        ]
        iso_issues, iso_m = evaluate_isolation_and_emc(p_iso, {"estimated_bus_current_a": 3.5})
        iso_checks = {i["check"] for i in iso_issues}
        self.assertEqual(iso_m["mains_architecture"], "internal_mains_ac")
        self.assertIn("mains_overcurrent_protection_missing", iso_checks)
        self.assertIn("mains_isolation_grounding_missing", iso_checks)
        self.assertIn("emc_sensor_supply_decoupling_missing", iso_checks)


if __name__ == "__main__":
    unittest.main()
