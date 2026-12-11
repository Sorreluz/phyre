"""Unit tests for automated physical sanity checks, material catalog, and prototype build artifacts."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fixtures import make_synthetic_complete_project
from phyre.compliance import run_compliance_check
from phyre.generators import compile_project_artifacts
from phyre.materials import lookup_material
from phyre.mcp_server import dispatch_tool
from phyre.models import BOMItem, EnclosureDimensions, ValidationTest
from phyre.physics import run_physical_sanity_checks
from phyre.pipeline import init_workspace, save_project
from phyre.web_ui import build_supplier_url, discover_visual_assets, render_dashboard_html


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
            self.assertIn("Studio 3D", dash_html)
            self.assertIn("Exploded 3D", dash_html)
            self.assertIn("X-Ray", dash_html)
            self.assertIn("Measure on your desk", dash_html)
            self.assertNotIn("Copy prompt", dash_html)
            self.assertNotIn("Automated agent", dash_html)
            self.assertNotIn("Stage parts order", dash_html)
            self.assertNotIn("/api/action", dash_html)

            # Verify automatic discovery of agent-generated studio renders in workspace/renders/
            renders_dir = Path(tmp) / "renders"
            renders_dir.mkdir(exist_ok=True)
            (renders_dir / "concept_render.png").write_bytes(b"png-placeholder")
            (renders_dir / "exploded_render.jpg").write_bytes(b"jpg-placeholder")
            discovered = discover_visual_assets(Path(tmp), url_prefix="/assets/test/")
            self.assertEqual(discovered["concept_render"], "/assets/test/renders/concept_render.png")
            self.assertEqual(discovered["exploded_render"], "/assets/test/renders/exploded_render.jpg")
            rendered_with_assets = render_dashboard_html(proj, workspace=Path(tmp))
            self.assertIn("renders/concept_render.png", rendered_with_assets)
            self.assertIn("renders/exploded_render.jpg", rendered_with_assets)

            # Verify direct supplier URLs
            self.assertIn("digikey.com", build_supplier_url("Sensor", "3.3V", "DigiKey"))
            self.assertIn("mcmaster.com", build_supplier_url("Gasket", "EPDM", "McMaster-Carr"))
            self.assertIn("sendcutsend.com", build_supplier_url("Frame", "1mm", "SendCutSend"))

    def test_build_goal_modes_tailor_analysis_and_manual(self) -> None:
        from phyre.analysis import run_full_analysis

        with tempfile.TemporaryDirectory() as tmp:
            # Invalid build goal raises ValueError
            with self.assertRaises(ValueError):
                init_workspace(category="air cleaner", directory=tmp, build_goal="invalid_mode")

            # Verify personal, small_batch, and mass_production primary cost & labels
            for goal, expected_label, expected_cost_label in (
                ("personal", "Personal build (1 unit)", "Prototype parts"),
                ("small_batch", "Small batch (100–1,000 units)", "Estimated landed at 1,000"),
                ("mass_production", "Factory scale (10,000+ units)", "Factory parts at 10,000"),
            ):
                proj = make_synthetic_complete_project()
                proj.build_goal = goal
                proj.design_language = "Matte warm-stone folded aluminum with charcoal louvers"
                rep = run_full_analysis(proj)
                self.assertEqual(rep["build_goal"]["goal"], goal)
                self.assertEqual(rep["build_goal"]["label"], expected_label)
                self.assertEqual(rep["build_goal"]["primary_cost_label"], expected_cost_label)
                self.assertGreater(rep["build_goal"]["primary_cost_usd"], 0)
                html_out = render_dashboard_html(proj)
                self.assertIn(expected_label, html_out)
                self.assertIn("Matte warm-stone folded aluminum", html_out)

            # Verify MCP init + enclosure update round-trip for build_goal
            mcp_dir = Path(tmp) / "mcp_goal_test"
            init_res = dispatch_tool(
                "phyre_init_project",
                {
                    "category": "desk fan",
                    "directory": str(mcp_dir),
                    "build_goal": "personal",
                    "design_language": "Brushed aluminum desktop cube",
                },
            )
            self.assertEqual(init_res["build_goal"], "personal")
            upd_res = dispatch_tool(
                "phyre_set_enclosure_and_firmware",
                {
                    "project_path": str(mcp_dir),
                    "build_goal": "mass_production",
                    "design_language": "Sculpted matte ABS shell",
                },
            )
            self.assertEqual(upd_res["build_goal"], "mass_production")
            self.assertEqual(upd_res["design_language"], "Sculpted matte ABS shell")


if __name__ == "__main__":
    unittest.main()
