"""Unit tests for automated physical sanity checks, material catalog, and prototype build artifacts."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fixtures import make_synthetic_complete_project
from phyre.compliance import run_compliance_check
from phyre.generators import compile_project_artifacts
from phyre.materials import lookup_material
from phyre.mcp_server import dispatch_tool
from phyre.models import BOMItem, EnclosureDimensions, ValidationTest
from phyre.physics import run_physical_sanity_checks
from phyre.pipeline import init_workspace, save_project
from phyre.web_ui import build_supplier_url, execute_local_action


class TestPhysicsAndMaterials(unittest.TestCase):
    def test_geometry_checker_catches_oversized_fans_and_panels(self) -> None:
        proj = make_synthetic_complete_project()
        proj.enclosure = EnclosureDimensions(width_mm=340.0, depth_mm=290.0, height_mm=470.0, wall_mm=1.2)
        proj.bom.append(
            BOMItem(
                subsystem="Air Mover",
                item="6x 140mm Brushless Fans",
                specification="12V 68 CFM each",
                proto_qty=6,
                proto_unit_usd=9.0,
                mass_prod_1k_usd=24.0,
            )
        )
        proj.bom.append(
            BOMItem(
                subsystem="Filtration",
                item="2x High-Efficiency Filter Panels",
                specification="305x406x50mm panel",
                proto_qty=2,
                proto_unit_usd=18.0,
                mass_prod_1k_usd=14.0,
            )
        )
        proj.validation_tests.append(
            ValidationTest(
                name="Airflow Test",
                target_unknown="Loaded airflow",
                test_method="Chamber test",
                pass_criteria=">= 360 CFM clean airflow",
            )
        )

        res = run_physical_sanity_checks(proj)
        self.assertFalse(res["passed"])
        checks = {i["check"] for i in res["issues"]}
        self.assertIn("fan_array_fit", checks)
        self.assertIn("geometry_fit", checks)
        self.assertIn("airflow_derating", checks)

        # Compliance check must also block geometry errors
        with tempfile.TemporaryDirectory() as tmp:
            save_project(proj, tmp)
            comp = run_compliance_check(tmp)
            self.assertFalse(comp["passed"])
            self.assertGreaterEqual(comp["project_results"][0]["physical_errors"], 2)

        # Fixing dimensions and realistic airflow clears all checks
        proj.enclosure = EnclosureDimensions(width_mm=450.0, depth_mm=340.0, height_mm=460.0, wall_mm=1.2)
        proj.validation_tests[-1].pass_criteria = ">= 250 CFM loaded airflow"
        proj.bom.append(
            BOMItem("Electronics", "External Power Adapter", "12V 4A (48W)", 1, 14.0, 3.4)
        )
        res_fixed = run_physical_sanity_checks(proj)
        self.assertTrue(res_fixed["passed"])
        self.assertEqual(res_fixed["warning_count"], 0)

    def test_material_catalog_and_new_mcp_tools_and_build_files(self) -> None:
        al = lookup_material("aluminum")
        self.assertEqual(len(al), 1)
        self.assertGreater(al[0]["usd_per_kg"], 0)
        self.assertGreaterEqual(len(lookup_material("")), 10)

        with tempfile.TemporaryDirectory() as tmp:
            init_workspace(category="air cleaner", directory=tmp, target_product_name="TestUnit")
            m_res = dispatch_tool(
                "phyre_set_materials_and_physics",
                {
                    "project_path": tmp,
                    "raw_materials": [{"material": "Aluminum sheet", "mass_kg": 3.0, "unit_cost_usd_per_kg": 3.4}],
                    "consumable_raw_cost_usd": 5.0,
                    "physics_limits": ["Power scales with cube of flow rate."],
                },
            )
            self.assertEqual(m_res["raw_materials_count"], 1)

            e_res = dispatch_tool(
                "phyre_set_enclosure_and_firmware",
                {
                    "project_path": tmp,
                    "width_mm": 450.0,
                    "depth_mm": 340.0,
                    "height_mm": 460.0,
                    "wall_mm": 1.2,
                    "firmware_state_machine": ["IDLE: Fans off.", "ACTIVE: Sensor-controlled speed."],
                },
            )
            self.assertTrue(e_res["physical_sanity"]["passed"])

            proj = make_synthetic_complete_project()
            artifacts = compile_project_artifacts(proj, tmp)
            self.assertTrue(Path(artifacts["wiring_guide_csv"]).is_file())
            self.assertTrue(Path(artifacts["firmware_starter_cpp"]).is_file())
            self.assertIn("enum class SystemState", Path(artifacts["firmware_starter_cpp"]).read_text(encoding="utf-8"))
            dash_html = Path(artifacts["dashboard_html"]).read_text(encoding="utf-8")
            self.assertIn("Build Manual", dash_html)
            self.assertIn("Engineering Proof", dash_html)
            self.assertIn("Parts &amp; tools before you start", dash_html)
            self.assertIn("Exploded", dash_html)
            self.assertIn("Measure on your desk", dash_html)
            self.assertIn("Stage parts order", dash_html)
            self.assertIn("Build &amp; upload code", dash_html)
            self.assertNotIn("Copy prompt", dash_html)
            self.assertNotIn("Automated agent", dash_html)

            # Verify direct supplier URLs and safe local step automation (server builds agent instructions)
            self.assertIn("digikey.com", build_supplier_url("Sensor", "3.3V", "DigiKey"))
            self.assertIn("mcmaster.com", build_supplier_url("Gasket", "EPDM", "McMaster-Carr"))
            self.assertIn("sendcutsend.com", build_supplier_url("Frame", "1mm", "SendCutSend"))

            pf = save_project(proj, tmp)
            with mock.patch.dict(os.environ, {"PHYRE_AGENT_CMD": "none"}):
                res_step1 = execute_local_action(pf, "run_step", {"step": 1})
                self.assertTrue(res_step1["ok"])
                self.assertFalse(res_step1["dispatch"]["dispatched"])
                self.assertTrue((Path(tmp) / "order_manifest.json").is_file())
                task1_text = (Path(tmp) / "agent_runs" / "step_1_task.json").read_text(encoding="utf-8")
                self.assertIn("order_manifest.json", task1_text)

                res_step3 = execute_local_action(pf, "run_step", {"step": 3})
                self.assertTrue(res_step3["ok"])
                self.assertTrue((Path(tmp) / "wiring_netlist.json").is_file())

                res_step5 = execute_local_action(pf, "run_step", {"step": 5})
                self.assertTrue(res_step5["ok"])

            # Verify custom autonomous agent dispatch writes log output
            echo_cmd = f'"{sys.executable}" -c "import sys; print(sys.argv[1])"'
            with mock.patch.dict(os.environ, {"PHYRE_AGENT_CMD": echo_cmd}):
                res_dispatch = execute_local_action(pf, "run_step", {"step": 1, "instruction": "Automated test"})
                self.assertTrue(res_dispatch["ok"])
                self.assertTrue(res_dispatch["dispatch"]["dispatched"])
                log_path = Path(res_dispatch["dispatch"]["log_file"])
                for _ in range(20):
                    if log_path.is_file() and "Automated test" in log_path.read_text(encoding="utf-8"):
                        break
                    time.sleep(0.05)
                self.assertIn("Automated test", log_path.read_text(encoding="utf-8"))

            res_bad = execute_local_action(pf, "rm_rf_invalid")
            self.assertFalse(res_bad["ok"])


if __name__ == "__main__":
    unittest.main()
