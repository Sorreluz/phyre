# Contributing to PhyRE

Thank you for helping bring open-source reverse engineering, first-principles thinking, and clean-room hardware design to everyone!

PhyRE is built to stay **zero-dependency at its core** (Python 3.10+ standard library) so any engineer, maker, or AI agent can clone and run it immediately.

---

## High-Impact Ways to Contribute

### 1. Submit a New Product Category Showcase (`examples/<category>/`)
This is the fastest way to make PhyRE valuable to the community (espresso machines, air purifiers, smart locks, robot vacuums, e-bike chargers, desktop CNCs, coffee grinders, etc.).

**Requirements for a Showcase PR:**
- Include a complete `project.json` passing all 7 stages:
  ```bash
  PYTHONPATH=src python3 -m phyre status examples/<your-category>
  PYTHONPATH=src python3 -m phyre analyze examples/<your-category>
  PYTHONPATH=src python3 -m phyre compile examples/<your-category>
  ```
- Tag specs honestly as `VERIFIED`, `INFERRED`, or `UNKNOWN`, and log explicit physical unknowns (never pretend OSINT solved physical tolerances).
- Run a genuine **Stage 4 Chesterton's Fence Red-Team Audit** on every First-Principles proposal (at least one honest `KEEP_HARDENED` or `REJECT` shows real engineering rigor!).
- Never include copyrighted PDFs, private schematics, or non-public proprietary documents—**public OSINT and clean-room outputs only**.

### 2. Add a Public OSINT Connector (`src/phyre/osint.py`)
Great connector ideas:
- **EPO Espacenet OPS API** & **Lens.org** patent search
- **NSF / IAPMO / WQA / UL Product iQ** public certification parsers
- **iFixit API** teardown & repairability score fetcher
- **DigiKey / Mouser / LCSC / Octopart** live BOM pricing adapters
- **FCC OET** automatic exhibit & internal-photo index extractor

### 3. Add Hardware-as-Code Exporters (`src/phyre/generators.py`)
- `build123d` & `OpenSCAD` parametric enclosure templates
- `KiCad` / `SKiDL` / `tscircuit` starter schematic generators
- Interactive 3D STL/GLTF preview inside `web_ui.py`

### 4. Improve Core Analysis & MCP Tools
- Material cost floor database (`raw_materials` presets for ABS, 316L SS, aluminum, borosilicate glass, lithium cells, FR4 PCB)
- Domain-specific physics check modules (thermal/heaters, fluidics/pumps, battery/BMS, acoustics/motors)

---

## Development Setup

```bash
git clone <repo-url>
cd phyre

# Run all automated tests (zero dependencies required)
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Preview the Web Studio on the OpenRO-1 showcase
PYTHONPATH=src python3 -m phyre ui examples/countertop-ro-synthesis
```

## Pull Request Rules
1. Keep core `src/phyre/` free of required third-party dependencies (optional extras go in `pyproject.toml`).
2. Add unit tests under `tests/` for any new analyzer, OSINT adapter, MCP tool, or generator.
3. Ensure `PYTHONPATH=src python3 -m unittest discover -s tests -v` passes cleanly before opening a PR.
4. Keep all product designs strictly **clean-room**—cite public sources and map patent fences openly.
