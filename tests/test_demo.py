"""Unit tests for built-in synthetic demo project, `phyre demo` CLI, and `phyre-hw` packaging."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from phyre.analysis import run_full_analysis
from phyre.cli import main as cli_main
from phyre.compliance import run_compliance_check
from phyre.demo import make_demo_project, materialize_demo_workspace
from phyre.geometry import build_parametric_stl_bytes
from phyre.pipeline import evaluate_stage_gates


class DemoTests(unittest.TestCase):
    def test_demo_project_passes_all_gates_physics_and_strict_compliance(self) -> None:
        proj = make_demo_project()
        gates = evaluate_stage_gates(proj)
        self.assertEqual(gates["stages_completed"], 7)
        self.assertEqual(gates["warnings"], [])
        self.assertGreaterEqual(len(proj.geometry_primitives), 8)
        self.assertGreaterEqual(len(proj.assembly_modules), 4)
        self.assertGreaterEqual(len(proj.interface_contracts), 3)

        analysis = run_full_analysis(proj)
        self.assertTrue(analysis["physical_sanity"]["passed"])
        self.assertEqual(analysis["physical_sanity"]["error_count"], 0)
        self.assertEqual(analysis["physical_sanity"]["warning_count"], 0)

        from phyre.retrospective import audit_engine_gaps

        demo_gaps = {g["id"] for g in audit_engine_gaps(proj)["gaps"]}
        self.assertNotIn("wiring_controller_misclassified", demo_gaps)

        stl = build_parametric_stl_bytes(proj)
        self.assertGreater(len(stl), 84)

        with tempfile.TemporaryDirectory() as tmp:
            pf, artifacts = materialize_demo_workspace(tmp)
            self.assertTrue(pf.is_file())
            for expected_key in (
                "dossier_md",
                "bom_csv",
                "wiring_guide_csv",
                "firmware_starter_cpp",
                "cad_starter_py",
                "dashboard_html",
            ):
                self.assertIn(expected_key, artifacts)
                self.assertTrue(Path(artifacts[expected_key]).is_file())

            chk = run_compliance_check(tmp, strict=True)
            self.assertTrue(chk["passed"], chk["project_results"])
            self.assertEqual(chk["forbidden_files"], [])

    def test_cli_demo_export_html_and_out_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            html_out = Path(tmp) / "site" / "index.html"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["demo", "--export-html", str(html_out)])
            self.assertEqual(rc, 0)
            self.assertTrue(html_out.is_file())
            content = html_out.read_text(encoding="utf-8")
            self.assertIn("HYDROFLOW-1", content)
            self.assertIn("Studio 3D", content)

            ws_out = Path(tmp) / "workspace"
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(["demo", "--out-dir", str(ws_out), "--no-serve"])
            self.assertEqual(rc2, 0)
            self.assertTrue((ws_out / "project.json").is_file())
            self.assertTrue((ws_out / "dashboard.html").is_file())

    def test_pyproject_uses_phyre_hw_and_exposes_cli_scripts(self) -> None:
        pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(
            encoding="utf-8"
        )
        self.assertIn('name = "phyre-hw"', pyproject)
        self.assertIn('phyre = "phyre.cli:main"', pyproject)
        self.assertIn('phyre-hw = "phyre.cli:main"', pyproject)


if __name__ == "__main__":
    unittest.main()
