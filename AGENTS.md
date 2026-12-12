# AGENTS.md — PhyRE Repository Guide

Instructions for AI coding agents working in or contributing to `Sorreluz/phyre`.

## Repository Scope
- `Sorreluz/phyre` is a pure, zero-dependency Python 3.10+ open-source engine (`src/phyre/`).
- Do **not** commit commercial product analyses, brand-specific teardowns, PDFs, binary CAD exports, PCB Gerbers, or firmware dumps to this repository.
- All unit tests under `tests/` must use synthetic, brand-free fixtures (`tests/fixtures.py`).

## Architecture
- `src/phyre/models.py` — 7-stage typed dataclasses (`VERIFIED` / `INFERRED` / `UNKNOWN`) and `build_goal` profiles (`personal`, `small_batch`, `mass_production`).
- `src/phyre/pipeline.py` — Workspace persistence and mandatory stage-gate evaluation.
- `src/phyre/osint.py` — Domain-aware public OSINT planners and USPTO/FCC adapters.
- `src/phyre/materials.py` — Built-in commodity raw-material reference catalog (`USD/kg`).
- `src/phyre/engineering.py` — Universal domain-independent engineering, math, and physics kernel (Ohm's law & ampacity, Newton's law of cooling thermal rise, rotational power conservation, 3D volume packing & RSS tolerance stack-up, typed Interface Control Document graph solver, FMEA risk priority, and DFMA metrics).
- `src/phyre/physics.py` — Automated enclosure fit, fan-array geometry, airflow derating, power-budget, interface-mating, sourcing readiness, landed-cost, and universal engineering orchestration.
- `src/phyre/verification.py` — Zero-dependency Python CAD AST/runtime verification, system C++ firmware syntax compilation, and silicon-aware MCU pin-safety gate.
- `src/phyre/analysis.py` — Idiot Index, Patent FTO All-Elements check, constraint audit, BOM margin analysis, and build-goal summary.
- `src/phyre/compliance.py` — Automated forbidden-file, provenance, physical sanity, and strict stage-gate scanner.
- `src/phyre/demo.py` — Built-in synthetic, brand-free 7-stage hardware demo project for `phyre demo` and GitHub Pages.
- `src/phyre/geometry.py` — Zero-dependency parametric 3D triangle and binary STL mesh generator driven by `SolidPrimitive` geometry.
- `src/phyre/generators.py` — Markdown dossier, BOM CSV, silicon-aware pin-mapped wiring guide CSV, state/pin-mapped microcontroller C++, and feature-driven CadQuery compilers.
- `src/phyre/retrospective.py` — End-of-run self-improvement audit, anonymized local learnings store (`~/.phyre/learnings.json`), and `ENGINE_IMPROVEMENTS.md` generator.
- `src/phyre/web_ui.py` — Minimalist visual IKEA-style Build Manual (shaded 3D viewer, automatic studio render showcase, secondary Engineering Proof tab) and multi-project library viewer.
- `src/phyre/mcp_server.py` — Zero-dependency stdio JSON-RPC 2.0 MCP server (26 tools, 3 prompts).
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
