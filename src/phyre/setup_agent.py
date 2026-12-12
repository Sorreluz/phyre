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
    """Detect known local AI coding agent MCP configuration files (JSON and OpenAI Codex/ChatGPT TOML)."""
    base = home or Path.home()
    candidates = [
        ("antigravity", base / ".gemini" / "config" / "mcp_config.json", "json"),
        ("claude-code", base / ".claude.json", "json"),
        ("codex", base / ".codex" / "config.toml", "toml"),
        ("cursor", base / ".cursor" / "mcp.json", "json"),
        ("windsurf", base / ".codeium" / "windsurf" / "mcp_config.json", "json"),
    ]
    legacy_agy = base / ".gemini" / "antigravity" / "mcp_config.json"
    if legacy_agy.exists():
        candidates.insert(1, ("antigravity-legacy", legacy_agy, "json"))
    detected: list[dict[str, Any]] = []
    for client, cfg_path, fmt in candidates:
        detected.append(
            {
                "client": client,
                "path": str(cfg_path),
                "format": fmt,
                "exists": cfg_path.exists(),
                "parent_exists": cfg_path.parent.exists(),
            }
        )
    return detected


def load_bundled_skill_markdown() -> str:
    """Return the bundled PhyRE SKILL.md instructions shipped inside the package."""
    pkg_skill = Path(__file__).resolve().parent / "data" / "SKILL.md"
    if pkg_skill.is_file():
        return pkg_skill.read_text(encoding="utf-8")
    repo_skill = Path(__file__).resolve().parents[2] / ".agents" / "skills" / "phyre" / "SKILL.md"
    if repo_skill.is_file():
        return repo_skill.read_text(encoding="utf-8")
    return ""


def _write_skill_target(client: str, target: Path, content: str, apply: bool) -> dict[str, Any]:
    already_synced = target.is_file() and target.read_text(encoding="utf-8") == content
    wrote = False
    if apply and not already_synced:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        wrote = True
    return {
        "client": client,
        "path": str(target),
        "mode": "applied" if wrote else ("unchanged" if (apply and already_synced) else "dry_run"),
        "already_synced": already_synced,
    }


def install_antigravity_skill(home: Path | None = None, apply: bool = False) -> dict[str, Any]:
    """Preview or install the PhyRE global skill into ~/.gemini/config/skills/phyre/SKILL.md."""
    base = home or Path.home()
    target = base / ".gemini" / "config" / "skills" / "phyre" / "SKILL.md"
    content = load_bundled_skill_markdown()
    if not content:
        return {"client": "antigravity", "path": str(target), "mode": "skipped", "reason": "Bundled SKILL.md not found"}
    return _write_skill_target("antigravity", target, content, apply=apply)


def install_agent_skills(
    home: Path | None = None,
    apply: bool = False,
    client_filter: str = "all",
) -> list[dict[str, Any]]:
    """Preview or install PhyRE's global SKILL.md across all detected local coding agents."""
    base = home or Path.home()
    content = load_bundled_skill_markdown()
    if not content:
        return []
    candidates = [
        ("antigravity", base / ".gemini" / "config", base / ".gemini" / "config" / "skills" / "phyre" / "SKILL.md"),
        ("claude-code", base / ".claude", base / ".claude" / "skills" / "phyre" / "SKILL.md"),
        ("cursor", base / ".cursor", base / ".cursor" / "skills" / "phyre" / "SKILL.md"),
        ("codex", base / ".codex", base / ".codex" / "skills" / "phyre" / "SKILL.md"),
        ("windsurf", base / ".codeium" / "windsurf", base / ".codeium" / "windsurf" / "skills" / "phyre" / "SKILL.md"),
    ]
    results: list[dict[str, Any]] = []
    for client, marker_dir, target in candidates:
        if client_filter != "all" and client_filter != client:
            continue
        claude_cfg_exists = client == "claude-code" and (base / ".claude.json").exists()
        if marker_dir.exists() or claude_cfg_exists:
            results.append(_write_skill_target(client, target, content, apply=apply))
    return results


def link_cli_binaries(
    home: Path | None = None,
    apply: bool = False,
    source_bin_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Symlink installed phyre/phyre-hw entrypoints into ~/.local/bin so shells always find them."""
    base = home or Path.home()
    src_dir = source_bin_dir or Path(sys.executable).parent
    dest_dir = base / ".local" / "bin"
    results: list[dict[str, Any]] = []

    for cmd in ("phyre", "phyre-hw"):
        src = src_dir / cmd
        if not src.is_file():
            continue
        dest = dest_dir / cmd
        if dest.resolve() == src.resolve():
            results.append({"command": cmd, "path": str(dest), "target": str(src), "mode": "unchanged"})
            continue
        if dest.exists() and not dest.is_symlink():
            results.append(
                {
                    "command": cmd,
                    "path": str(dest),
                    "target": str(src),
                    "mode": "skipped",
                    "reason": "Existing non-symlink file preserved",
                }
            )
            continue
        if apply:
            dest_dir.mkdir(parents=True, exist_ok=True)
            if dest.is_symlink():
                dest.unlink()
            dest.symlink_to(src)
            results.append({"command": cmd, "path": str(dest), "target": str(src), "mode": "applied"})
        else:
            results.append({"command": cmd, "path": str(dest), "target": str(src), "mode": "dry_run"})
    return results


def build_codex_toml_block(python_executable: str | None = None) -> str:
    """Build the canonical OpenAI Codex / ChatGPT Desktop TOML block for PhyRE MCP."""
    entry = build_mcp_server_entry(python_executable=python_executable)
    cmd = json.dumps(entry["command"])
    args_str = ", ".join(json.dumps(a) for a in entry["args"])
    pypath = json.dumps(entry["env"]["PYTHONPATH"])
    return (
        "[mcp_servers.phyre]\n"
        f"command = {cmd}\n"
        f"args = [{args_str}]\n"
        "enabled = true\n\n"
        "[mcp_servers.phyre.env]\n"
        f"PYTHONPATH = {pypath}\n"
    )


def apply_mcp_config_to_toml_file(
    config_path: str | Path,
    apply: bool = False,
    python_executable: str | None = None,
) -> dict[str, Any]:
    """Preview (dry-run) or safely merge [mcp_servers.phyre] into an OpenAI Codex / ChatGPT config.toml."""
    path = Path(config_path)
    block = build_codex_toml_block(python_executable=python_executable)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""

    # Replace any existing [mcp_servers.phyre] / [mcp_servers.phyre.env] sections cleanly without touching other keys
    lines = existing.splitlines()
    kept: list[str] = []
    skipping = False
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            header = stripped.strip("[]").strip()
            if header in ("mcp_servers.phyre", "mcp_servers.phyre.env"):
                skipping = True
                continue
            skipping = False
        if not skipping:
            kept.append(ln)

    prefix = "\n".join(kept).rstrip()
    merged = f"{prefix}\n\n{block}" if prefix else block
    already_configured = existing.strip() == merged.strip()

    backup_path: str | None = None
    wrote = False
    if apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            bak = path.with_name(f"{path.name}.{stamp}.bak")
            shutil.copy2(path, bak)
            backup_path = str(bak)
        path.write_text(merged, encoding="utf-8")
        wrote = True

    return {
        "path": str(path),
        "mode": "applied" if wrote else "dry_run",
        "already_configured": already_configured,
        "backup_path": backup_path,
        "entry": {"toml": block},
    }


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
