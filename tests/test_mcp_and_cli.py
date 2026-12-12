"""End-to-end tests for the PhyRE stdio JSON-RPC 2.0 MCP server and CLI."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from fixtures import write_synthetic_project
from phyre.cli import main as cli_main
from phyre.mcp_server import handle_jsonrpc_message, run_stdio_server


class TestMCPAndCLI(unittest.TestCase):
    def test_mcp_initialize_tools_and_prompts(self) -> None:
        init_resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
        )
        assert init_resp is not None
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "phyre")

        tools_resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        )
        assert tools_resp is not None
        tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
        for expected in (
            "phyre_init_project",
            "phyre_record_failure_mode",
            "phyre_record_subsystem",
            "phyre_record_tradeoff",
            "phyre_record_bom_item",
            "phyre_record_validation_test",
            "phyre_red_team_audit",
            "phyre_check_compliance",
            "phyre_compile_dossier",
        ):
            self.assertIn(expected, tool_names)

        prompts_resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 3, "method": "prompts/list", "params": {}}
        )
        assert prompts_resp is not None
        prompt_names = {p["name"] for p in prompts_resp["result"]["prompts"]}
        self.assertIn("full_7_stage_category_re", prompt_names)
        self.assertIn("stage_4_chestertons_fence", prompt_names)

    def test_mcp_stdio_full_7_stage_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            messages = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_init_project",
                        "arguments": {
                            "category": "air purifier",
                            "directory": tmp,
                            "anchor_product": "Reference Unit A",
                            "target_product_name": "OpenUnit-1",
                            "target_retail_usd": 299.0,
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_record_failure_mode",
                        "arguments": {
                            "project_path": tmp,
                            "title": "High-RPM Fan Noise",
                            "severity": "HIGH",
                            "root_cause": "Single small impeller.",
                            "clean_room_fix": "Parallel low-RPM BLDC fans.",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_record_subsystem",
                        "arguments": {
                            "project_path": tmp,
                            "subsystem": "Air Mover",
                            "winner_product": "Reference Unit B",
                            "synthesized_approach": "6x parallel 140mm BLDC fans.",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_record_first_principles",
                        "arguments": {
                            "project_path": tmp,
                            "id": "FP-1",
                            "title": "Standard Panel Filter",
                            "incumbent_assumption": "Proprietary shell required",
                            "fundamental_physics": "Capture depends on media area and grade",
                            "proposed_solution": "Open-standard H13 panel",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_red_team_audit",
                        "arguments": {
                            "project_path": tmp,
                            "proposal_id": "FP-1",
                            "proposal_title": "Standard Panel Filter",
                            "why_incumbents_did_not_build_it": "Recurring proprietary cartridge margin.",
                            "bucket": "BUSINESS_MODEL",
                            "verdict": "KEEP",
                            "mitigation_or_action": "Use EPDM compression gasket.",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_record_tradeoff",
                        "arguments": {
                            "project_path": tmp,
                            "conflict": "CADR vs Noise",
                            "resolution": "Increase intake face area.",
                            "hydraulic_or_mechanical_mermaid": "flowchart TB\n A[Air] --> B[Fan]",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_record_bom_item",
                        "arguments": {
                            "project_path": tmp,
                            "subsystem": "Air Mover",
                            "item": "BLDC Fan",
                            "specification": "140mm PWM",
                            "proto_qty": 6,
                            "proto_unit_usd": 9.0,
                            "mass_prod_1k_usd": 24.0,
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 9,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_record_validation_test",
                        "arguments": {
                            "project_path": tmp,
                            "name": "CADR Chamber Test",
                            "target_unknown": "Loaded static pressure stall margin",
                            "test_method": "AHAM AC-1 decay",
                            "pass_criteria": ">= 350 CFM",
                            "estimated_cost_usd": 2000.0,
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_compile_dossier",
                        "arguments": {"project_path": tmp},
                    },
                },
            ]
            stdin_buf = io.StringIO("\n".join(json.dumps(m) for m in messages) + "\n")
            stdout_buf = io.StringIO()
            rc = run_stdio_server(stdin=stdin_buf, stdout=stdout_buf)
            self.assertEqual(rc, 0)

            responses = [json.loads(line) for line in stdout_buf.getvalue().splitlines() if line.strip()]
            self.assertEqual(len(responses), 10)
            for r in responses:
                self.assertNotIn("error", r)

            self.assertTrue((Path(tmp) / "DOSSIER.md").exists())
            self.assertTrue((Path(tmp) / "dashboard.html").exists())
            self.assertTrue((Path(tmp) / "cad_starter.py").exists())
            compile_payload = json.loads(responses[-1]["result"]["content"][0]["text"])
            self.assertIn("phyre ui ", compile_payload.get("launch_ui_command", ""))
            self.assertIn("--no-browser", compile_payload.get("launch_ui_command", ""))
            self.assertIn("http://127.0.0.1:", compile_payload.get("presentation_instruction", ""))

    def test_dashboard_server_auto_picks_next_free_port(self) -> None:
        from http.server import BaseHTTPRequestHandler
        from phyre.web_ui import _bind_dashboard_server

        class _NoOp(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

        srv1, port1 = _bind_dashboard_server("127.0.0.1", 0, _NoOp)
        try:
            srv2, port2 = _bind_dashboard_server("127.0.0.1", port1, _NoOp)
            try:
                self.assertNotEqual(port1, port2)
                self.assertGreater(port2, 0)
            finally:
                srv2.server_close()
        finally:
            srv1.server_close()

    def test_cli_commands_on_synthetic_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj_dir = Path(tmp) / "proj"
            write_synthetic_project(proj_dir, name="synth-1")
            html_out = str(Path(tmp) / "dash.html")

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli_main(["status", str(proj_dir), "--json"]), 0)
                self.assertEqual(cli_main(["analyze", str(proj_dir), "--json"]), 0)
                self.assertEqual(cli_main(["check", str(proj_dir), "--strict", "--json"]), 0)
                self.assertEqual(cli_main(["plan", "HEPA air purifier", "--domain", "air", "--json"]), 0)
                self.assertEqual(cli_main(["ui", str(proj_dir), "--export-html", html_out]), 0)
                self.assertEqual(cli_main(["setup-agent"]), 0)

            html_text = Path(html_out).read_text(encoding="utf-8")
            self.assertIn("SYNTH-1", html_text)
            self.assertIn("US0000001B2", html_text)
            self.assertIn("Build Manual", html_text)
            self.assertIn("Engineering Proof", html_text)
            self.assertIn('id="phyre-data"', html_text)


if __name__ == "__main__":
    unittest.main()
