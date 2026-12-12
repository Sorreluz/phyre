"""Unit tests for phyre setup (dry-run, backup, merge) and repository agent/plugin manifests."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from phyre.cli import main as cli_main
from phyre.setup_agent import (
    apply_mcp_config_to_file,
    apply_mcp_config_to_toml_file,
    detect_agent_configs,
    install_agent_skills,
    install_antigravity_skill,
    link_cli_binaries,
    load_bundled_skill_markdown,
)


class TestSetupAndManifests(unittest.TestCase):
    def test_repo_agent_manifests_and_trust_files_valid(self) -> None:
        root = Path(__file__).resolve().parents[1]
        for rel in (
            ".agents/skills/phyre/SKILL.md",
            "src/phyre/data/SKILL.md",
            "plugins/phyre/skills/phyre/SKILL.md",
            "plugins/phyre/assets/logo.svg",
            ".codex/config.toml",
            "AGENTS.md",
            "DISCLAIMER.md",
            "SECURITY.md",
            "CHANGELOG.md",
        ):
            self.assertTrue((root / rel).is_file(), f"Missing {rel}")

        # Keep bundled wheel and plugin SKILL.md strictly synced with repo skill
        canonical_skill = (root / ".agents/skills/phyre/SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(canonical_skill, load_bundled_skill_markdown())
        self.assertEqual(
            canonical_skill,
            (root / "plugins/phyre/skills/phyre/SKILL.md").read_text(encoding="utf-8"),
        )
        self.assertIn("Immediate Terminal Fallback", canonical_skill)

        for json_rel in (
            "mcp.json",
            "plugins/phyre/plugin.json",
            "plugins/phyre/mcp_config.json",
            ".claude-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
        ):
            data = json.loads((root / json_rel).read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)

        agy_plugin = json.loads((root / "plugins/phyre/plugin.json").read_text(encoding="utf-8"))
        allowed_agy_fields = {
            "name",
            "displayName",
            "version",
            "description",
            "logo",
            "author",
            "homepage",
            "repository",
            "suggestedPrompts",
            "disabled",
        }
        self.assertTrue(set(agy_plugin.keys()).issubset(allowed_agy_fields))

    def test_setup_dry_run_and_apply_preserves_existing_servers_with_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "mcp_config.json"
            original = {"mcpServers": {"other": {"command": "echo", "args": ["ok"]}}}
            cfg.write_text(json.dumps(original), encoding="utf-8")

            # Dry run must not alter file or create backups
            dry = apply_mcp_config_to_file(cfg, apply=False)
            self.assertEqual(dry["mode"], "dry_run")
            self.assertIsNone(dry["backup_path"])
            self.assertEqual(json.loads(cfg.read_text(encoding="utf-8")), original)

            # Apply must merge cleanly and create a timestamped .bak backup
            applied = apply_mcp_config_to_file(cfg, apply=True)
            self.assertEqual(applied["mode"], "applied")
            self.assertIsNotNone(applied["backup_path"])
            self.assertTrue(Path(applied["backup_path"]).is_file())

            merged = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertIn("other", merged["mcpServers"])
            self.assertIn("phyre", merged["mcpServers"])
            self.assertEqual(merged["mcpServers"]["phyre"]["args"], ["-m", "phyre", "mcp"])

            # Verify CLI setup --target-file works cleanly
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli_main(["setup", "--target-file", str(cfg), "--json"])
            self.assertEqual(rc, 0)

    def test_detect_agent_configs_with_synthetic_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".gemini" / "config").mkdir(parents=True)
            (home / ".gemini" / "config" / "mcp_config.json").write_text("", encoding="utf-8")
            (home / ".cursor").mkdir(parents=True)
            (home / ".cursor" / "mcp.json").write_text("{}", encoding="utf-8")
            (home / ".claude").mkdir(parents=True)
            (home / ".codex").mkdir(parents=True)
            (home / ".codeium" / "windsurf").mkdir(parents=True)

            detected = {d["client"]: d for d in detect_agent_configs(home=home)}
            self.assertTrue(detected["antigravity"]["exists"])
            self.assertTrue(detected["antigravity"]["path"].endswith(".gemini/config/mcp_config.json"))
            self.assertTrue(detected["cursor"]["exists"])
            self.assertTrue(detected["windsurf"]["parent_exists"])
            self.assertFalse(detected["claude-code"]["exists"])

            # Verify global skill installation across ALL detected coding agents
            dry_all = install_agent_skills(home=home, apply=False)
            self.assertEqual({r["client"] for r in dry_all}, {"antigravity", "claude-code", "cursor", "codex", "windsurf"})
            self.assertTrue(all(r["mode"] == "dry_run" for r in dry_all))

            applied_all = install_agent_skills(home=home, apply=True)
            self.assertTrue(all(r["mode"] == "applied" for r in applied_all))
            for r in applied_all:
                self.assertTrue(Path(r["path"]).is_file())
                self.assertIn("Immediate Terminal Fallback", Path(r["path"]).read_text(encoding="utf-8"))

            # Re-running Antigravity helper reports unchanged
            synced_agy = install_antigravity_skill(home=home, apply=True)
            self.assertEqual(synced_agy["mode"], "unchanged")

            # Verify OpenAI Codex / ChatGPT Desktop TOML dry-run, apply, backup, and idempotency
            codex_toml = home / ".codex" / "config.toml"
            codex_toml.write_text('model = "gpt-5"\n\n[mcp_servers.other]\ncommand = "echo"\n', encoding="utf-8")
            dry_toml = apply_mcp_config_to_toml_file(codex_toml, apply=False)
            self.assertEqual(dry_toml["mode"], "dry_run")
            self.assertNotIn("[mcp_servers.phyre]", codex_toml.read_text(encoding="utf-8"))

            app_toml = apply_mcp_config_to_toml_file(codex_toml, apply=True)
            self.assertEqual(app_toml["mode"], "applied")
            self.assertTrue(Path(app_toml["backup_path"]).is_file())
            txt = codex_toml.read_text(encoding="utf-8")
            self.assertIn('model = "gpt-5"', txt)
            self.assertIn("[mcp_servers.other]", txt)
            self.assertIn("[mcp_servers.phyre]", txt)
            self.assertIn("[mcp_servers.phyre.env]", txt)
            self.assertEqual(txt.count("[mcp_servers.phyre]"), 1)

            # Re-applying must remain idempotent with no duplicate sections
            reapp_toml = apply_mcp_config_to_toml_file(codex_toml, apply=True)
            self.assertTrue(reapp_toml["already_configured"])
            self.assertEqual(codex_toml.read_text(encoding="utf-8").count("[mcp_servers.phyre]"), 1)

            # Verify CLI symlinking into ~/.local/bin
            fake_bin = home / "venv" / "bin"
            fake_bin.mkdir(parents=True)
            (fake_bin / "phyre").write_text("#!/bin/sh\n", encoding="utf-8")
            (fake_bin / "phyre-hw").write_text("#!/bin/sh\n", encoding="utf-8")
            dry_links = link_cli_binaries(home=home, apply=False, source_bin_dir=fake_bin)
            self.assertEqual(len(dry_links), 2)
            self.assertTrue(all(x["mode"] == "dry_run" for x in dry_links))
            applied_links = link_cli_binaries(home=home, apply=True, source_bin_dir=fake_bin)
            self.assertTrue(all(x["mode"] == "applied" for x in applied_links))
            self.assertTrue((home / ".local" / "bin" / "phyre").is_symlink())
            self.assertTrue((home / ".local" / "bin" / "phyre-hw").is_symlink())


if __name__ == "__main__":
    unittest.main()
