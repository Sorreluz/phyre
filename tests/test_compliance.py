"""Unit tests for PhyRE automated clean-room and provenance compliance checks."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from fixtures import write_synthetic_project
from phyre.cli import main as cli_main
from phyre.compliance import run_compliance_check
from phyre.models import EvidenceClaim, ProductTeardown
from phyre.pipeline import init_workspace, save_project


class TestCompliance(unittest.TestCase):
    def test_repo_root_passes_clean_room_compliance(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        report = run_compliance_check(repo_root, strict=True)
        self.assertTrue(report["passed"], f"Unexpected compliance failures: {report}")
        self.assertEqual(report["forbidden_files"], [])

    def test_strict_mode_fails_incomplete_project_and_passes_complete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_incomplete = Path(tmp) / "inc"
            init_workspace(category="test", directory=p_incomplete)
            res_inc = run_compliance_check(p_incomplete, strict=True)
            self.assertFalse(res_inc["passed"])
            self.assertTrue(any("Incomplete stages" in e for e in res_inc["project_results"][0]["errors"]))

            p_complete = Path(tmp) / "comp"
            write_synthetic_project(p_complete)
            res_comp = run_compliance_check(p_complete, strict=True)
            self.assertTrue(res_comp["passed"])

    def test_forbidden_pdf_and_cad_binaries_fail_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "manual.pdf").write_bytes(b"%PDF-1.4")
            (Path(tmp) / "copied_part.step").write_text("ISO-10303-21;", encoding="utf-8")
            (Path(tmp) / "firmware.bin").write_bytes(b"\x00\x01\x02")
            (Path(tmp) / "clean_notes.md").write_text("# Clean", encoding="utf-8")

            report = run_compliance_check(tmp)
            self.assertFalse(report["passed"])
            self.assertEqual(
                sorted(report["forbidden_files"]),
                ["copied_part.step", "firmware.bin", "manual.pdf"],
            )

            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli_main(["check", tmp])
            self.assertEqual(rc, 1)

    def test_verified_claim_without_source_fails_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, proj = init_workspace(category="test pump", directory=tmp)
            proj.products.append(
                ProductTeardown(
                    name="PumpX",
                    brand="Vendor X",
                    specs=[
                        EvidenceClaim(
                            attribute="Pressure",
                            value="80 PSI",
                            confidence="VERIFIED",
                            source="",
                        )
                    ],
                    unknowns=["Exact elastomer shore hardness"],
                )
            )
            save_project(proj, tmp)

            report = run_compliance_check(tmp)
            self.assertFalse(report["passed"])
            self.assertEqual(
                report["project_results"][0]["missing_sources"],
                ["PumpX -> Pressure"],
            )


if __name__ == "__main__":
    unittest.main()
