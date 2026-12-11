# Roadmap & Open Engineering Questions

Nothing beyond the current release is fixed. This document separates what is already implemented from the open technical questions we want to solve with contributors.

If you have an engineering approach, trade-off analysis, or prototype for any question below, open an issue at https://github.com/Sorreluz/phyre/issues.

---

## Implemented (`v0.2.1`)
- 7-stage schema with `VERIFIED` / `INFERRED` / `UNKNOWN` evidence tagging (`models.py`, `pipeline.py`)
- Domain-aware public OSINT query planner (`water`, `air`, `thermal`, `electronics`, `general`) and USPTO/FCC adapters (`osint.py`)
- Hardware and consumable raw-material ratio (Idiot Index), All-Elements Patent FTO check, 4-bucket constraint audit, and volume BOM margin model (`analysis.py`)
- Automated clean-room compliance scanner (`phyre check --strict`) and PR DCO check (`compliance.py`)
- Zero-dependency CLI, 18-tool stdio MCP server, safe auto-detecting `phyre setup`, Agent Skill, and minimalist HTML technical brief (`cli.py`, `mcp_server.py`, `web_ui.py`)

---

## Open Questions (Proposals Welcome)

### 1. Public OSINT Data Extraction
**Goal:** Retrieve structured patent claims, FCC internal PCB photos, regulatory listings (UL, AHAM, CARB, NSF/IAPMO), and distributor component pricing reliably.
- Which public APIs or open datasets (EPO Espacenet OPS, Lens.org, FCC OET, iFixit, DigiKey/LCSC/Octopart) provide reliable structured data without fragile scraping or paid lock-in?
- How should retrieved artifacts be hashed, timestamped, and bounded so AI agents receive verifiable evidence within small context windows?

### 2. Raw-Atom Material Cost Floors
**Goal:** Estimate raw material floors accurately for any physical product category without manual lookup.
- Should PhyRE ship a lightweight, versioned commodity reference table (polymers, metals, glass, battery cells, PCBs) in the stdlib core, or query an external open dataset?
- How should uncertainty ranges (spot price volatility, alloy grades, regional manufacturing) be represented in the ratio calculation?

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
- Should the primary distribution channel be PyPI (`uvx phyre setup` / `pip install phyre`), a standalone install script, native plugin marketplaces, or all three?

---

## How to Contribute an Answer
Open an issue on https://github.com/Sorreluz/phyre/issues referencing the question number above, stating:
1. Proposed design or data source
2. Key engineering trade-offs and failure modes
3. Whether it stays zero-dependency in `src/phyre/` or fits as an optional extra
