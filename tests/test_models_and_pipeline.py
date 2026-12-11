"""Unit tests for PhyRE 7-stage models, workspace persistence, and mandatory stage gates."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from phyre.models import (
    EvidenceClaim,
    FirstPrinciplesProposal,
    PatentRecord,
    ProductTeardown,
    RedTeamAudit,
)
from phyre.pipeline import evaluate_stage_gates, init_workspace, load_project, save_project


class TestModelsAndPipeline(unittest.TestCase):
    def test_init_save_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pf, proj = init_workspace(
                category="countertop espresso machine",
                directory=tmp,
                anchor_product="Breville Bambino Plus",
                target_product_name="OpenEspresso-1",
                target_retail_usd=449.0,
            )
            self.assertTrue(pf.exists())
            self.assertEqual(proj.project_name, "openespresso-1")

            loaded = load_project(tmp)
            self.assertEqual(loaded.category, "countertop espresso machine")
            self.assertEqual(loaded.anchor_product, "Breville Bambino Plus")
            self.assertEqual(loaded.target_retail_usd, 449.0)

    def test_chestertons_fence_and_fto_gates_flag_missing_audits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, proj = init_workspace(category="air purifier", directory=tmp)
            proj.products.append(
                ProductTeardown(
                    name="AnchorAir",
                    brand="Acme",
                    specs=[EvidenceClaim(attribute="CADR", value="300 CFM", confidence="VERIFIED")],
                )
            )
            proj.patents.append(
                PatentRecord(
                    patent_number="US9999999B2",
                    assignee="Acme",
                    title="Filter Lock",
                    claim_elements=["Base", "Keyed Ring"],
                    fto_risk="CRITICAL",
                    design_around="",
                    eliminated_elements=[],
                )
            )
            proj.first_principles_proposals.append(
                FirstPrinciplesProposal(
                    id="FP-1",
                    title="Zero-Housing Bare HEPA Cylinder",
                    incumbent_assumption="Needs molded outer housing",
                    fundamental_physics="Axial airflow only needs radial seal",
                    proposed_solution="Open cylindrical filter with top fan",
                )
            )
            save_project(proj, tmp)

            gates = evaluate_stage_gates(load_project(tmp))
            self.assertFalse(gates["ready_for_prototyping"])
            self.assertEqual(gates["red_team_summary"]["unaudited_proposals"], ["FP-1"])
            self.assertTrue(any("Chesterton's Fence" in w for w in gates["warnings"]))
            self.assertTrue(any("Patent FTO" in w for w in gates["warnings"]))

            # Now satisfy both gates!
            proj.patents[0].design_around = "Use standard flat panel seal"
            proj.patents[0].eliminated_elements = ["Keyed Ring"]
            proj.red_team_audits.append(
                RedTeamAudit(
                    proposal_id="FP-1",
                    proposal_title="Zero-Housing Bare HEPA Cylinder",
                    why_incumbents_did_not_build_it="Exposed pleat damage & finger safety UL 507",
                    bucket="CERT_LIABILITY",
                    verdict="KEEP_HARDENED",
                    mitigation_or_action="Add lightweight perforated aluminum mesh guard.",
                )
            )
            save_project(proj, tmp)

            gates_after = evaluate_stage_gates(load_project(tmp))
            self.assertEqual(gates_after["red_team_summary"]["unaudited_proposals"], [])
            self.assertFalse(any("Chesterton's Fence" in w for w in gates_after["warnings"]))
            self.assertFalse(any("Patent FTO" in w for w in gates_after["warnings"]))

    def test_showcase_openro1_passes_all_7_stages(self) -> None:
        showcase = Path(__file__).resolve().parents[1] / "examples" / "countertop-ro-synthesis"
        proj = load_project(showcase)
        gates = evaluate_stage_gates(proj)
        self.assertEqual(gates["stages_completed"], 7)
        self.assertEqual(gates["stages_total"], 7)
        self.assertTrue(gates["ready_for_prototyping"])
        self.assertEqual(gates["warnings"], [])


if __name__ == "__main__":
    unittest.main()
