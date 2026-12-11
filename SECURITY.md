# Security & Compliance Policy

## Supported Versions
Security and compliance fixes are maintained on the latest `main` branch.

## Reporting Security Issues or Clean-Room Violations
If you discover:
- A security vulnerability in the CLI, MCP server, or local Web Studio (`web_ui.py`), or
- Any inadvertently committed proprietary/copyrighted material or compliance gap,

please open a private security advisory on GitHub (`https://github.com/Sorreluz/phyre/security/advisories/new`) or contact the repository maintainer via GitHub.

## Local Execution Boundaries
- `phyre ui` binds exclusively to `127.0.0.1` by default and should not be exposed to untrusted public networks.
- `phyre mcp` runs over local stdio JSON-RPC 2.0 and reads/writes only paths explicitly provided by the calling client.
- `phyre setup` defaults to dry-run preview mode and creates a timestamped `.bak` backup before modifying any local agent configuration file.
