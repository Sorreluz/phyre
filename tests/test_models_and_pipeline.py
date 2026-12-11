"""Unit tests for PhyRE 7-stage models, workspace persistence, and mandatory stage gates."""

from __future__ import annotations

import tempfile
import unittest

from fixtures import make_synthetic_complete_project
from phyre.models import (
    EvidenceClaim,
    FirstPrinciplesProposal,
    PatentRecord,
    ProductTeardown,
    RedTeamAudit,
)
from phyre.osint import build_osint_plan, detect_domain
from phyre.pipeline import evaluate_stage_gates, init_workspace, load_project, save_project


class TestModelsAndPipeline(unittest.TestCase):
    def test_init_save_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pf, proj = init_workspace(
                category="thermal beverage brewer",
                directory=tmp,
                anchor_product="Reference Brewer A",
                target_product_name="OpenBrewer-1",
                target_retail_usd=449.0,
            )
            self.assertTrue(pf.exists())
            self.assertEqual(proj.project_name, "openbrewer-1")

            loaded = load_project(tmp)
            self.assertEqual(loaded.category, "thermal beverage brewer")
            self.assertEqual(loaded.anchor_product, "Reference Brewer A")
            self.assertEqual(loaded.target_retail_usd, 449.0)

    def test_chestertons_fence_and_fto_gates_flag_missing_audits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _, proj = init_workspace(category="air purifier", directory=tmp)
            proj.products.append(
                ProductTeardown(
                    name="Reference Air A",
                    brand="Vendor A",
                    specs=[
                        EvidenceClaim(
                            attribute="CADR",
                            value="300 CFM",
                            confidence="VERIFIED",
                            source="Public Spec",
                        )
                    ],
                )
            )
            proj.patents.append(
                PatentRecord(
                    patent_number="US9999999B2",
                    assignee="Vendor A",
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
                    incumbent_assumption="Requires molded outer housing",
                    fundamental_physics="Axial airflow requires radial seal only",
                    proposed_solution="Open cylindrical filter with top fan",
                )
            )
            save_project(proj, tmp)

            gates = evaluate_stage_gates(load_project(tmp))
            self.assertFalse(gates["ready_for_prototyping"])
            self.assertEqual(gates["red_team_summary"]["unaudited_proposals"], ["FP-1"])
            self.assertTrue(any("Chesterton's Fence" in w for w in gates["warnings"]))
            self.assertTrue(any("Patent FTO" in w for w in gates["warnings"]))

            proj.patents[0].design_around = "Use standard flat panel seal"
            proj.patents[0].eliminated_elements = ["Keyed Ring"]
            proj.red_team_audits.append(
                RedTeamAudit(
                    proposal_id="FP-1",
                    proposal_title="Zero-Housing Bare HEPA Cylinder",
                    why_incumbents_did_not_build_it="Exposed pleat damage and UL 507 finger safety",
                    bucket="CERT_LIABILITY",
                    verdict="KEEP_HARDENED",
                    mitigation_or_action="Add perforated aluminum mesh guard.",
                )
            )
            save_project(proj, tmp)

            gates_after = evaluate_stage_gates(load_project(tmp))
            self.assertEqual(gates_after["red_team_summary"]["unaudited_proposals"], [])
            self.assertFalse(any("Chesterton's Fence" in w for w in gates_after["warnings"]))
            self.assertFalse(any("Patent FTO" in w for w in gates_after["warnings"]))

    def test_synthetic_complete_project_passes_all_7_stages(self) -> None:
        proj = make_synthetic_complete_project()
        gates = evaluate_stage_gates(proj)
        self.assertEqual(gates["stages_completed"], 7)
        self.assertEqual(gates["stages_total"], 7)
        self.assertTrue(gates["ready_for_prototyping"])
        self.assertEqual(gates["warnings"], [])

    def test_domain_aware_osint_plan_avoids_cross_domain_bias(self) -> None:
        self.assertEqual(detect_domain("HEPA air purifier"), "air")
        self.assertEqual(detect_domain("countertop RO water purifier"), "water")
        self.assertEqual(detect_domain("countertop espresso machine"), "thermal")
        self.assertEqual(detect_domain("biometric smart lock"), "electronics")

        air_plan = build_osint_plan("HEPA air purifier", anchor_product="Unit A")
        self.assertEqual(air_plan["domain"], "air")
        track3_str = " ".join(air_plan["tracks"][2]["queries"])
        track5_str = " ".join(air_plan["tracks"][4]["queries"])
        self.assertIn("AHAM", track3_str)
        self.assertNotIn("IAPMO", track3_str)
        self.assertNotIn("pump", track5_str)


if __name__ == "__main__":
    unittest.main()
