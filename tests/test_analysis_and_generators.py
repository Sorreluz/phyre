"""Unit tests for Idiot Index, Patent FTO, constraint audits, BOM rollups, and generators."""

from __future__ import annotations

import ast
import csv
import io
import tempfile
import unittest
from pathlib import Path

from fixtures import make_synthetic_complete_project, write_synthetic_project
from phyre.analysis import (
    analyze_bom_economics,
    calculate_idiot_index,
    run_full_analysis,
)
from phyre.generators import (
    compile_project_artifacts,
    generate_skidl_script,
    render_bom_csv,
    render_cad_starter_script,
    render_dossier_markdown,
)
from phyre.models import BOMItem, InterfaceContract, RawMaterialItem
from phyre.web_ui import discover_projects, render_library_index_html


class TestAnalysisAndGenerators(unittest.TestCase):
    def test_idiot_index_calculation(self) -> None:
        materials = [
            RawMaterialItem(material="ABS", mass_kg=2.0, unit_cost_usd_per_kg=2.5),
            RawMaterialItem(material="Copper/Steel", mass_kg=1.0, unit_cost_usd_per_kg=10.0),
        ]
        res = calculate_idiot_index(
            market_retail_usd=300.0,
            raw_materials=materials,
            annual_consumable_retail_usd=160.0,
            annual_consumable_raw_usd=4.0,
        )
        self.assertEqual(res["hardware_raw_material_floor_usd"], 15.0)
        self.assertEqual(res["hardware_idiot_index"], 20.0)
        self.assertEqual(res["consumable_idiot_index"], 40.0)
        self.assertIn("40.0x", res["consumable_note"])

    def test_bom_economics_rollup(self) -> None:
        bom = [
            BOMItem("Hydraulics", "Pump", "24V BLDC", proto_qty=1, proto_unit_usd=50.0, mass_prod_1k_usd=15.0, mass_prod_10k_usd=11.0),
            BOMItem("Sensors", "Probe", "316L AC", proto_qty=3, proto_unit_usd=8.0, mass_prod_1k_usd=3.6, mass_prod_10k_usd=2.7),
        ]
        econ = analyze_bom_economics(bom, target_retail_usd=120.0)
        self.assertEqual(econ["prototype_1_unit_usd"], 74.0)
        self.assertEqual(econ["mass_prod_1k_unit_usd"], 18.6)
        self.assertEqual(econ["mass_prod_10k_unit_usd"], 13.7)
        self.assertGreater(econ["gross_margin_1k_pct"], 80.0)

    def test_full_analysis_compilation_and_multi_project_index(self) -> None:
        proj = make_synthetic_complete_project()
        report = run_full_analysis(proj)
        self.assertGreater(report["idiot_index"]["hardware_idiot_index"], 15.0)
        self.assertEqual(report["idiot_index"]["consumable_idiot_index"], 40.0)
        self.assertEqual(report["patent_fto"]["blockers"], [])
        self.assertIn("US0000001B2", report["patent_fto"]["litigated_patents"])
        self.assertTrue(report["chestertons_fence_red_team"]["gate_passed"])
        self.assertEqual(report["chestertons_fence_red_team"]["verdict_breakdown"]["REJECT"], 1)

        md = render_dossier_markdown(proj)
        self.assertIn("Stage 4: Chesterton's Fence / Red-Team Audit", md)
        self.assertIn("US0000001B2", md)
        self.assertIn("```mermaid", md)

        csv_text = render_bom_csv(proj)
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        self.assertEqual(rows[-1]["Subsystem"], "TOTAL")
        self.assertEqual(float(rows[-1]["Proto_Total_USD"]), 175.0)
        self.assertEqual(float(rows[-1]["MassProd_1k_USD"]), 35.0)

        cad_src = render_cad_starter_script(proj)
        ast.parse(cad_src)

        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "proj-a"
            p2 = Path(tmp) / "proj-b"
            write_synthetic_project(p1, name="unit-a")
            write_synthetic_project(p2, name="unit-b")

            artifacts = compile_project_artifacts(proj, p1)
            for path_str in artifacts.values():
                self.assertTrue(Path(path_str).exists())

            discovered = discover_projects(tmp)
            self.assertEqual(len(discovered), 2)
            idx_html = render_library_index_html(discovered)
            self.assertIn("UNIT-A", idx_html)
            self.assertIn("UNIT-B", idx_html)


    def test_skidl_starter_netlist_maps_power_controls_and_parses_without_skidl(self) -> None:
        proj = make_synthetic_complete_project()
        proj.bom[0].part_code = "P01"
        proj.bom[1].part_code = "C01"
        proj.interface_contracts = [
            InterfaceContract(
                interface_id="IF-01",
                domain="electrical_power",
                source_part="P01",
                target_part="C01",
                source_spec="24V DC 2.5A",
                target_spec="24V DC input rail",
                max_rating=60.0,
                operating_value=42.0,
                unit="W",
                safety_factor_min=1.25,
            ),
            InterfaceContract(
                interface_id="IF-02",
                domain="electrical_signal",
                source_part="C01",
                target_part="P01",
                source_spec="3.3V DC GPIO 16 PWM gate",
                target_spec="3.3V DC PWM input",
                max_rating=0.02,
                operating_value=0.005,
                unit="A",
                safety_factor_min=1.5,
            ),
        ]

        src = generate_skidl_script(proj)
        ast.parse(src)
        self.assertIn("from skidl import", src)
        self.assertIn("generate_netlist", src)
        self.assertIn('Net("GND")', src)
        self.assertIn('Net("VIN")', src)
        self.assertIn('Net("3V3")', src)
        self.assertIn("GPIO_16", src)
        self.assertIn("Load driver", src)
        self.assertIn("IF-01 [PASS]", src)
        self.assertIn("IF-02 [PASS]", src)
        self.assertIn("P01", src)
        self.assertIn("C01", src)

        with tempfile.TemporaryDirectory() as tmp:
            artifacts = compile_project_artifacts(proj, tmp)
            self.assertIn("skidl_starter_py", artifacts)
            saved = Path(artifacts["skidl_starter_py"]).read_text(encoding="utf-8")
            ast.parse(saved)
            self.assertIn("from skidl import", saved)


if __name__ == "__main__":
    unittest.main()
