<div align="center">

<img src="docs/assets/phyre-logo.svg" alt="PhyRE logo" width="96" />

# PhyRE: Physical Reverse Engineering

**Understand any physical product, down to the atoms. Re-engineer from first principles.**

Point your coding agent at any physical product category. PhyRE gathers public engineering<br />
evidence, audits physics and incumbent constraints, maps patent boundaries, and compiles a clean-room specification, BOM, and starter CAD.

[![CI](https://img.shields.io/github/actions/workflow/status/Sorreluz/phyre/ci.yml?style=flat-square&label=CI)](https://github.com/Sorreluz/phyre/actions)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-18181b?style=flat-square)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-18181b?style=flat-square)](pyproject.toml)
[![MIT License](https://img.shields.io/badge/license-MIT-18181b?style=flat-square)](LICENSE)

<br />

<img src="docs/assets/phyre-hero.svg" alt="PhyRE workflow from public product inquiry down to raw atoms and clean-room hardware files" width="920" />

<sub>Public OSINT in. First-principles physics, patent FTO, constraint audits, priced BOM, and starter CAD out.</sub>

</div>

---

## What PhyRE does

Want to understand how a physical product is built—or engineer a better clean-room version—before buying hardware or cutting molds?

PhyRE connects AI coding agents (Antigravity, Claude Code, Cursor, Codex) and engineers to a structured 7-stage physical reverse-engineering pipeline. Analysis runs locally on your machine using publicly available technical data (patents, FCC internal PCB photos, regulatory listings, import records, and field failure reports). Every parameter is tagged `VERIFIED`, `INFERRED`, or `UNKNOWN`, and the remaining ~15–25% physical gap is logged explicitly for bench validation.

This repository stores the pure zero-dependency Python engine. Product analyses and generated outputs live in each user's local workspace.

## Get started

Requires Python 3.10+. Core modules use the Python standard library only.

```bash
git clone https://github.com/Sorreluz/phyre.git
cd phyre

# Preview detected coding-agent MCP configs (dry-run by default)
PYTHONPATH=src python3 -m phyre setup

# Register PhyRE MCP automatically (creates a timestamped .bak backup first)
PYTHONPATH=src python3 -m phyre setup --apply
```

Restart your coding agent. Native plugin and skill files (`.agents/skills/phyre/SKILL.md`, `mcp.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`) are included at the repository root.

### Run directly from the terminal

```bash
# 1. Initialize a local workspace outside this repository (pick personal, small_batch, or mass_production)
PYTHONPATH=src python3 -m phyre init "<product category>" \
  --anchor "<reference product>" \
  --name "<target design>" \
  --goal small_batch \
  --design "Matte folded aluminum with linear intake louvers" \
  --target-retail 350 \
  --dir ../my-workspace

# 2. Generate domain-aware public research queries (water, air, thermal, electronics, general)
PYTHONPATH=src python3 -m phyre plan "<product category>" --anchor "<reference product>"

# 3. Query public patents, FCC internal photos, or commodity raw-material costs
PYTHONPATH=src python3 -m phyre osint patents "<mechanism query>"
PYTHONPATH=src python3 -m phyre osint fcc --query "<device model>"
PYTHONPATH=src python3 -m phyre materials aluminum

# 4. Run stage-gate status, quantitative physics & margin analysis, and strict clean-room compliance
PYTHONPATH=src python3 -m phyre status ../my-workspace
PYTHONPATH=src python3 -m phyre analyze ../my-workspace
PYTHONPATH=src python3 -m phyre check ../my-workspace --strict

# 5. Compile DOSSIER.md, bom_should_cost.csv, wiring_guide.csv, firmware_starter.cpp, cad_starter.py, and dashboard.html
PYTHONPATH=src python3 -m phyre compile ../my-workspace

# 6. Run end-of-project self-improvement audit (persists anonymized local learnings and writes ENGINE_IMPROVEMENTS.md)
PYTHONPATH=src python3 -m phyre retro ../my-workspace

# 7. Open the visual Build Manual in the browser (single project or multi-project directory)
PYTHONPATH=src python3 -m phyre ui ../my-workspace
```

Optional dependency for exporting `.STEP` geometry via `CadQuery`:

```bash
pip install -e ".[cad]"
```

## How it works

<div align="center">
<img src="docs/assets/phyre-method.svg" alt="PhyRE 7-stage pipeline with Patent FTO and Constraint Audit blocking gates" width="920" />
</div>

1. **OSINT Collection:** Document 5–8 reference architectures from public sources. Tag every claim `VERIFIED` (with source), `INFERRED`, or `UNKNOWN`, and log unmeasured physical tolerances explicitly.
2. **Patent FTO & Matrix *(Gate)*:** Compare subsystems across reference systems. Map Claim 1 elements of active utility patents and verify that clean-room designs eliminate at least one required element (All-Elements Rule).
3. **First Principles:** State governing physical and chemical limits. Compute the ratio of market price to raw-atom material cost (Idiot Index) for hardware and recurring consumables.
4. **Constraint Audit *(Gate)*:** Before retaining any first-principles proposal, classify why funded incumbents did not build it (`BUSINESS_MODEL`, `PHYSICS_TRAP`, `BOM_ECONOMICS`, `CERT_LIABILITY`) and issue a verdict (`KEEP`, `KEEP_HARDENED`, `DEFER_V2`, `REJECT`).
5. **Clean-Room Synthesis:** Resolve subsystem trade-offs and define hydraulic/mechanical, electrical, and control schematics.
6. **Hardware-as-Code & Physics Check:** Compile volume parts lists (`personal`, `small_batch`, `mass_production`), run automated geometry/flow/power sanity checks, and emit `cad_starter.py`, `wiring_guide.csv`, `firmware_starter.cpp`, and the visual Build Manual (`dashboard.html`).
7. **Physical Validation *(Gate)*:** Specify bench tests, acceptance criteria, and cost estimates to empirically verify unmeasured physical parameters and iterate to Revision 2.

## Visual Build Manual (`phyre ui`)

Every workspace compiles to a self-contained, zero-dependency visual **Build Manual** (`dashboard.html`) designed for the human builder—with visual part icons, a solid shaded interactive 3D viewer (`Studio 3D`, `Exploded 3D`, `X-Ray`, and automatic studio render showcase when `renders/concept_render.*` or `renders/exploded_render.*` exist), mechanical assembly drawings, wiring diagrams, a three-panel power-on storyboard, and interactive desk check cards—plus a clean **Engineering Proof** tab for patents, physics checks, and scale economics:

<div align="center">
<img src="docs/assets/phyre-web-brief.png" alt="PhyRE visual Build Manual rendered from a synthetic brand-free workspace" width="920" />
</div>

<sub>Live output of <code>phyre ui</code> rendered from the synthetic fixture in <code>tests/fixtures.py</code> (solid shaded interactive 3D enclosure, four-column pictorial panel cut sheet, build-goal badges, and secondary Engineering Proof tab).</sub>

## MCP tools (`phyre mcp`)

PhyRE exposes **23 tools** and **3 prompts** (`full_7_stage_category_re`, `stage_3_first_principles`, `stage_4_chestertons_fence`) over stdio JSON-RPC 2.0:

| Stage | Tools |
| :--- | :--- |
| **Init & Status** | `phyre_init_project`, `phyre_project_status`, `phyre_check_compliance`, `phyre_run_retrospective` |
| **1. Public Research** | `phyre_generate_osint_plan`, `phyre_lookup_patents`, `phyre_lookup_fcc`, `phyre_record_product`, `phyre_record_failure_mode` |
| **2. Matrix & Patents** | `phyre_record_subsystem`, `phyre_record_patent` |
| **3. First Principles** | `phyre_lookup_materials`, `phyre_set_materials_and_physics`, `phyre_calculate_idiot_index`, `phyre_record_first_principles` |
| **4. Constraint Audit** | `phyre_red_team_audit` |
| **5–7. Synthesis & Export** | `phyre_record_tradeoff`, `phyre_record_bom_item`, `phyre_set_enclosure_and_firmware`, `phyre_record_assembly_module`, `phyre_record_validation_test`, `phyre_analyze_project`, `phyre_compile_dossier` |

## Testing & Compliance

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m phyre check . --strict
```

## Documentation & Governance

- [CONTRIBUTING.md](CONTRIBUTING.md) — Contribution guidelines and DCO sign-off (`git commit -s`)
- [AGENTS.md](AGENTS.md) — Repository guide for AI coding agents
- [ROADMAP.md](ROADMAP.md) — Open engineering questions and contributor discussion topics
- [CHANGELOG.md](CHANGELOG.md) — Release history
- [DISCLAIMER.md](DISCLAIMER.md) — Clean-room scope, physical safety, and non-legal-advice notice
- [SECURITY.md](SECURITY.md) — Vulnerability and compliance reporting
- [LICENSE](LICENSE) — MIT License
