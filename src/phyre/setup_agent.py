"""Safe, auto-detecting MCP agent registration for PhyRE (dry-run by default with .bak backups)."""

from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def build_mcp_server_entry(python_executable: str | None = None) -> dict[str, Any]:
    """Build the canonical mcpServers.phyre entry pointing to this PhyRE installation."""
    repo_src = str(Path(__file__).resolve().parents[1])
    return {
        "command": python_executable or sys.executable,
        "args": ["-m", "phyre", "mcp"],
        "env": {"PYTHONPATH": repo_src},
    }


def detect_agent_configs(home: Path | None = None) -> list[dict[str, Any]]:
    """Detect known local AI coding agent JSON MCP configuration files."""
    base = home or Path.home()
    candidates = [
        ("antigravity", base / ".gemini" / "antigravity" / "mcp_config.json"),
        ("claude-code", base / ".claude.json"),
        ("cursor", base / ".cursor" / "mcp.json"),
    ]
    detected: list[dict[str, Any]] = []
    for client, cfg_path in candidates:
        detected.append(
            {
                "client": client,
                "path": str(cfg_path),
                "exists": cfg_path.exists(),
                "parent_exists": cfg_path.parent.exists(),
            }
        )
    return detected


def apply_mcp_config_to_file(
    config_path: str | Path,
    apply: bool = False,
    python_executable: str | None = None,
) -> dict[str, Any]:
    """Preview (dry-run) or safely merge the PhyRE MCP server into a JSON config file with .bak backup."""
    path = Path(config_path)
    entry = build_mcp_server_entry(python_executable=python_executable)

    existing: dict[str, Any] = {}
    if path.exists():
        raw = path.read_text(encoding="utf-8").strip()
        if raw:
            loaded = json.loads(raw)
            if not isinstance(loaded, dict):
                raise ValueError(f"Expected JSON object in {path}")
            existing = loaded

    updated = dict(existing)
    servers = dict(updated.get("mcpServers") or {})
    already_configured = servers.get("phyre") == entry
    servers["phyre"] = entry
    updated["mcpServers"] = servers

    backup_path: str | None = None
    wrote = False

    if apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            bak = path.with_name(f"{path.name}.{stamp}.bak")
            shutil.copy2(path, bak)
            backup_path = str(bak)
        path.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
        wrote = True

    return {
        "path": str(path),
        "mode": "applied" if wrote else "dry_run",
        "already_configured": already_configured,
        "backup_path": backup_path,
        "entry": {"mcpServers": {"phyre": entry}},
    }
