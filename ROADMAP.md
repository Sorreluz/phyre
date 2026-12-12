# Roadmap & Open Engineering Questions

Nothing beyond the current release is fixed. This document separates what is already implemented from the open technical questions we want to solve with contributors.

If you have an engineering approach, trade-off analysis, or prototype for any question below, open an issue at https://github.com/Sorreluz/phyre/issues.

---

## Implemented (`v0.4.0`)
- 7-stage schema with `VERIFIED` / `INFERRED` / `UNKNOWN` evidence tagging, `build_goal` profiles (`personal`, `small_batch`, `mass_production`), and `hardware_revision` progression (`models.py`, `pipeline.py`)
- Domain-aware public OSINT query planner (`water`, `air`, `thermal`, `electronics`, `general`) and USPTO/FCC adapters (`osint.py`)
- Built-in commodity raw-material reference catalog (`materials.py`), Idiot Index ratio, All-Elements Patent FTO check, 4-bucket Chesterton's Fence constraint audit, and volume BOM margin model (`analysis.py`)
- Universal engineering kernel (`engineering.py`, `physics.py`, `verification.py`): Ohm's law & ampacity, thermal rise, rotational power conservation, 3D volume packing & RSS tolerance stack-up, typed Interface Control Document (ICD) graph solver, FMEA risk priority, CadQuery AST/runtime verification, and C++ firmware + silicon-aware MCU pin-safety gate
- Single-source-of-truth 3D geometry primitives driving `Studio 3D` / `Exploded 3D` / `X-Ray`, binary STL mesh export, and `cad_starter.py` (`geometry.py`, `generators.py`, `web_ui.py`)
- Zero-dependency CLI (`phyre demo`, `phyre ui`, `phyre setup`, `phyre retro`), 26-tool stdio MCP server (`mcp_server.py`), clean-room compliance gate (`compliance.py`), `phyre-hw` PyPI packaging, and automated GitHub Pages 3D demo deployment

---

## Open Questions (Proposals Welcome)

### 1. Public OSINT Data Extraction
**Goal:** Retrieve structured patent claims, FCC internal PCB photos, regulatory listings (UL, AHAM, CARB, NSF/IAPMO), and distributor component pricing reliably.
- Which public APIs or open datasets (EPO Espacenet OPS, Lens.org, FCC OET, iFixit, DigiKey/LCSC/Octopart) provide reliable structured data without fragile scraping or paid lock-in?
- How should retrieved artifacts be hashed, timestamped, and bounded so AI agents receive verifiable evidence within small context windows?

### 2. Raw-Atom Material Cost Floors
**Goal:** Estimate raw material floors accurately for any physical product category without manual lookup.
- `src/phyre/materials.py` now ships a lightweight built-in commodity reference table (polymers, metals, glass, cells, PCBs). Which alloys, specialty elastomers, magnet grades, and food-contact grades are highest priority to add next?
- How should uncertainty ranges (spot price volatility, alloy grades, regional manufacturing) be represented in the Idiot Index calculation?

### 3. Quantitative Physics Checks
**Goal:** Catch physically impossible designs before synthesis.
- Which first-principles calculators provide the highest leverage per line of code (e.g., fan affinity laws & pressure drop, osmotic/hydraulic head, thermal power & heat dissipation, battery energy density & C-rate)?
- How should domain physics checks plug into `phyre analyze` without turning core `src/phyre/` into a heavy simulation framework?

### 4. Closing the ~20% Physical Gap
**Goal:** Bridge remote OSINT specifications with real workbench hardware measurements.
- What is the cleanest schema for ingesting physical teardown data (caliper dimensions, tolerances, elastomer durometer, thermal/acoustic bench logs, PCB IC-marking photos)?
- How should empirical bench test outcomes automatically update `UNKNOWN` claims to `VERIFIED` and revise BOM/CAD parameters?

### 5. Automated Hardware-as-Code (CAD & EDA)
**Goal:** Generate genuinely useful starter geometry and schematics without pretending AI replaces detail engineering.
- Where is the practical boundary for generated `CadQuery` / `build123d` / `OpenSCAD` enclosures and `KiCad` / `SKiDL` schematics?
- Should PhyRE generate modular mechanical/electrical subsystem blocks (pump mounts, fan arrays, sensor breakouts, power rails) rather than monolithic enclosures?

### 6. Distribution & Agent Discovery
**Goal:** Make installation one command for both hardware engineers and AI coding agents.
- Core distribution targets PyPI as **`phyre-hw`** (`uvx phyre-hw demo` / `pip install phyre-hw`, exposing the `phyre` CLI) plus native agent plugin manifests. Should we also publish Homebrew formulas, MCP Registry entries, or standalone zipapp binaries?

---

## How to Contribute an Answer
Open an issue on https://github.com/Sorreluz/phyre/issues referencing the question number above, stating:
1. Proposed design or data source
2. Key engineering trade-offs and failure modes
3. Whether it stays zero-dependency in `src/phyre/` or fits as an optional extra
