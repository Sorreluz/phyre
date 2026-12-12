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
    detect_agent_configs,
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
            "AGENTS.md",
            "DISCLAIMER.md",
            "SECURITY.md",
            "CHANGELOG.md",
        ):
            self.assertTrue((root / rel).is_file(), f"Missing {rel}")

        # Keep bundled wheel SKILL.md strictly synced with repo skill
        self.assertEqual(
            (root / ".agents/skills/phyre/SKILL.md").read_text(encoding="utf-8"),
            load_bundled_skill_markdown(),
        )

        for json_rel in (
            "mcp.json",
            ".claude-plugin/plugin.json",
            ".cursor-plugin/plugin.json",
        ):
            data = json.loads((root / json_rel).read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)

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

            detected = {d["client"]: d for d in detect_agent_configs(home=home)}
            self.assertTrue(detected["antigravity"]["exists"])
            self.assertTrue(detected["antigravity"]["path"].endswith(".gemini/config/mcp_config.json"))
            self.assertTrue(detected["cursor"]["exists"])
            self.assertFalse(detected["claude-code"]["exists"])

            # Verify global Antigravity skill dry-run + apply installation
            dry_skill = install_antigravity_skill(home=home, apply=False)
            self.assertEqual(dry_skill["mode"], "dry_run")
            self.assertFalse(Path(dry_skill["path"]).exists())

            applied_skill = install_antigravity_skill(home=home, apply=True)
            self.assertEqual(applied_skill["mode"], "applied")
            self.assertTrue(Path(applied_skill["path"]).is_file())
            self.assertIn("phyre_analyze_project", Path(applied_skill["path"]).read_text(encoding="utf-8"))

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
