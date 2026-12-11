"""End-to-end tests for the PhyRE stdio JSON-RPC 2.0 MCP server and CLI."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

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
        self.assertIn("phyre_init_project", tool_names)
        self.assertIn("phyre_red_team_audit", tool_names)
        self.assertIn("phyre_compile_dossier", tool_names)

        prompts_resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 3, "method": "prompts/list", "params": {}}
        )
        assert prompts_resp is not None
        prompt_names = {p["name"] for p in prompts_resp["result"]["prompts"]}
        self.assertIn("full_7_stage_category_re", prompt_names)
        self.assertIn("stage_4_chestertons_fence", prompt_names)

        prompt_get = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "prompts/get",
                "params": {
                    "name": "stage_4_chestertons_fence",
                    "arguments": {"proposal": "Liquid mineral micro-dosing"},
                },
            }
        )
        assert prompt_get is not None
        self.assertIn("Liquid mineral micro-dosing", prompt_get["result"]["messages"][0]["content"]["text"])

    def test_mcp_stdio_end_to_end_workflow(self) -> None:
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
                            "category": "smart air purifier",
                            "directory": tmp,
                            "anchor_product": "AirDoctor 3500",
                            "target_product_name": "OpenAir-1",
                            "target_retail_usd": 299.0,
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_record_first_principles",
                        "arguments": {
                            "project_path": tmp,
                            "id": "FP-1",
                            "title": "Standard 12x12 Box HEPA Filter",
                            "incumbent_assumption": "Proprietary chip-locked filter",
                            "fundamental_physics": "HEPA capture depends only on media area & face velocity",
                            "proposed_solution": "Open standard industrial HEPA panel",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "phyre_red_team_audit",
                        "arguments": {
                            "project_path": tmp,
                            "proposal_id": "FP-1",
                            "proposal_title": "Standard 12x12 Box HEPA Filter",
                            "why_incumbents_did_not_build_it": "Incumbents earn 60% LTV from proprietary replacement filters.",
                            "bucket": "BUSINESS_MODEL",
                            "verdict": "KEEP",
                            "mitigation_or_action": "Sell open-standard gasketed HEPA frames.",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 5,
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
            # 5 requests with id (1 notification ignored)
            self.assertEqual(len(responses), 5)
            for r in responses:
                self.assertNotIn("error", r)

            rt_payload = json.loads(responses[3]["result"]["content"][0]["text"])
            self.assertTrue(rt_payload["gate_passed"])
            self.assertTrue((Path(tmp) / "DOSSIER.md").exists())
            self.assertTrue((Path(tmp) / "cad_starter.py").exists())

    def test_cli_commands_on_showcase(self) -> None:
        import contextlib

        showcase = str(Path(__file__).resolve().parents[1] / "examples" / "countertop-ro-synthesis")
        with tempfile.TemporaryDirectory() as tmp:
            html_out = str(Path(tmp) / "dash.html")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli_main(["status", showcase, "--json"]), 0)
                self.assertEqual(cli_main(["analyze", showcase, "--json"]), 0)
                self.assertEqual(cli_main(["plan", "countertop RO water purifier", "--anchor", "AquaTru", "--json"]), 0)
                self.assertEqual(cli_main(["ui", showcase, "--export-html", html_out]), 0)
                self.assertEqual(cli_main(["setup-agent"]), 0)

            html_text = Path(html_out).read_text(encoding="utf-8")
            self.assertIn("OpenRO-1", html_text)
            self.assertIn("US10532941B2", html_text)
            self.assertIn("First-Principles Evaluation", html_text)
            self.assertIn('id="phyre-data"', html_text)


if __name__ == "__main__":
    unittest.main()
