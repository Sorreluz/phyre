# Contributing to PhyRE

Core modules in `src/phyre/` use the Python 3.10+ standard library without required third-party dependencies. Optional dependencies (such as `cadquery`) are declared in `pyproject.toml`.

## Contribution Areas

### 1. Product Category Analyses (`examples/<category>/`)
Submit a `project.json` that passes all 7 pipeline gates:

```bash
PYTHONPATH=src python3 -m phyre status examples/<category>
PYTHONPATH=src python3 -m phyre analyze examples/<category>
PYTHONPATH=src python3 -m phyre compile examples/<category>
```

Requirements:
- Use publicly available data only. Do not include copyrighted manuals, proprietary CAD, or non-public schematics.
- Label every technical parameter as `VERIFIED`, `INFERRED`, or `UNKNOWN`, and list physical unknowns that require bench measurement.
- Audit every Stage 3 proposal in Stage 4 (`BUSINESS_MODEL`, `PHYSICS_TRAP`, `BOM_ECONOMICS`, or `CERT_LIABILITY`) with an objective verdict (`KEEP`, `KEEP_HARDENED`, `DEFER_V2`, or `REJECT`).
- Include bench validation tests and acceptance criteria in Stage 7.

### 2. Public OSINT Connectors (`src/phyre/osint.py`)
- EPO Espacenet OPS and Lens.org patent queries
- NSF, IAPMO, WQA, and UL public certification parsers
- iFixit teardown and repairability API adapter
- Component distributor pricing adapters (DigiKey, Mouser, LCSC, Octopart)
- FCC OET exhibit index parser

### 3. Exporters (`src/phyre/generators.py`)
- `build123d` and `OpenSCAD` enclosure generators
- `KiCad` and `SKiDL` schematic generators

### 4. Engineering Analyzers (`src/phyre/analysis.py`)
- Commodity raw-material cost reference tables (polymers, metals, glass, cells, PCBs)
- Domain-specific physics validation modules (thermal, fluidics, acoustics, battery/BMS)

## Local Setup

```bash
git clone https://github.com/Sorreluz/phyre.git
cd phyre
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Pull Request Checklist
1. Keep core `src/phyre/` free of required third-party dependencies.
2. Add unit tests in `tests/` covering new functionality.
3. Verify tests and clean-room compliance pass locally:
   ```bash
   PYTHONPATH=src python3 -m unittest discover -s tests -v
   PYTHONPATH=src python3 -m phyre check .
   ```
4. Sign off your commits using the Developer Certificate of Origin (`git commit -s`), confirming you authored the work or have the right to submit it under the MIT license. CI checks every PR automatically.
