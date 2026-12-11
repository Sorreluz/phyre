# Contributing to PhyRE

Core modules in `src/phyre/` use the Python 3.10+ standard library without required third-party dependencies. Optional dependencies (such as `cadquery`) are declared in `pyproject.toml`.

This repository stores the PhyRE engine only—do not commit commercial product teardowns, copyrighted manuals, proprietary CAD exports, or firmware binaries.

## Contribution Areas

### 1. Public OSINT Connectors (`src/phyre/osint.py`)
- EPO Espacenet OPS and Lens.org patent queries
- Regulatory certification parsers (UL, FCC OET, AHAM, CARB, NSF/IAPMO)
- iFixit teardown and repairability API adapter
- Component distributor pricing adapters (DigiKey, Mouser, LCSC, Octopart)

### 2. Exporters (`src/phyre/generators.py`)
- `build123d` and `OpenSCAD` parametric enclosure generators
- `KiCad` and `SKiDL` starter schematic generators

### 3. Engineering Analyzers (`src/phyre/analysis.py`)
- Commodity raw-material cost reference tables (polymers, metals, glass, cells, PCBs)
- Domain-specific physics validation modules (thermal, fluidics, aerodynamics, acoustics, battery/BMS)

### 4. Technical Brief UI & MCP Server (`src/phyre/web_ui.py`, `src/phyre/mcp_server.py`)
- Multi-project comparison views and printable PDF/report layouts
- Additional MCP resources and stage workflow tools

## Local Setup

```bash
git clone https://github.com/Sorreluz/phyre.git
cd phyre
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m phyre check . --strict
```

## Pull Request Checklist
1. Keep core `src/phyre/` free of required third-party dependencies.
2. Add synthetic, brand-free unit tests in `tests/` covering new functionality.
3. Verify tests and clean-room compliance pass locally:
   ```bash
   PYTHONPATH=src python3 -m unittest discover -s tests -v
   PYTHONPATH=src python3 -m phyre check . --strict
   ```
4. Sign off commits using the Developer Certificate of Origin (`git commit -s`), confirming you authored the work or have the right to submit it under the MIT license. CI checks every PR automatically.
