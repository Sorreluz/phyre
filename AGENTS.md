# AGENTS.md — PhyRE Repository Guide

Instructions for AI coding agents working in or contributing to `Sorreluz/phyre`.

## Repository Scope
- `Sorreluz/phyre` is a pure, zero-dependency Python 3.10+ open-source engine (`src/phyre/`).
- Do **not** commit commercial product analyses, brand-specific teardowns, PDFs, binary CAD exports, PCB Gerbers, or firmware dumps to this repository.
- All unit tests under `tests/` must use synthetic, brand-free fixtures (`tests/fixtures.py`).

## Architecture
- `src/phyre/models.py` — 7-stage typed dataclasses (`VERIFIED` / `INFERRED` / `UNKNOWN`).
- `src/phyre/pipeline.py` — Workspace persistence and mandatory stage-gate evaluation.
- `src/phyre/osint.py` — Domain-aware public OSINT planners and USPTO/FCC adapters.
- `src/phyre/analysis.py` — Idiot Index, Patent FTO All-Elements check, constraint audit, BOM margin analysis.
- `src/phyre/compliance.py` — Automated forbidden-file, provenance, and strict stage-gate scanner.
- `src/phyre/generators.py` — Markdown dossier, BOM CSV, and CadQuery starter compilers.
- `src/phyre/web_ui.py` — Minimalist single-project and multi-project HTML technical brief viewer.
- `src/phyre/mcp_server.py` — Zero-dependency stdio JSON-RPC 2.0 MCP server (18 tools, 3 prompts).
- `src/phyre/setup_agent.py` — Safe agent MCP config detection, dry-run preview, and backup registration.
- `src/phyre/cli.py` — CLI entrypoint (`python3 -m phyre`).

## Verification Commands
Run both before committing any change:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m phyre check . --strict
```

## Commit Policy
- Keep core `src/phyre/` free of required third-party packages.
- Sign off commits with DCO (`git commit -s`).
- Write concise, neutral scientific/engineering prose in docs, CLI output, and UI labels.
