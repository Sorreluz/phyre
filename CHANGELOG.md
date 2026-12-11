# Changelog

All notable changes to PhyRE are documented in this file.

## [0.2.1] - 2026-12-11
### Added
- Native Agent Skill (`.agents/skills/phyre/SKILL.md`), `AGENTS.md`, `mcp.json`, `.claude-plugin/plugin.json`, and `.cursor-plugin/plugin.json`.
- Root legal and security documentation (`DISCLAIMER.md`, `SECURITY.md`, `CHANGELOG.md`).
- Safe auto-detecting `phyre setup` command (`src/phyre/setup_agent.py`) supporting `--dry-run`, `--apply`, automatic `.bak` backups, and custom `--target-file`.

## [0.2.0] - 2026-12-11
### Added
- Domain-aware OSINT planner (`water`, `air`, `thermal`, `electronics`, `general`) in `osint.py`.
- Full 18-tool MCP server coverage across Stages 1–7 plus clean-room compliance.
- Multi-project workspace library view in `phyre ui`.
- `--strict` stage-completion mode in `phyre check` and synthetic brand-free test fixtures.

### Changed
- Converted repository to pure open-source engine (removed commercial product examples).
- Fixed non-existent workspace directory resolution in `pipeline.py`.

## [0.1.0] - 2026-12-11
### Added
- Initial 7-stage Physical Reverse Engineering CLI, stdio JSON-RPC 2.0 MCP server, minimalist HTML technical brief, and clean-room compliance scanner.
