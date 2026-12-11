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
# 1. Initialize a local workspace outside this repository
PYTHONPATH=src python3 -m phyre init "<product category>" \
  --anchor "<reference product>" \
  --name "<target design>" \
  --target-retail 350 \
  --dir ../my-workspace

# 2. Generate domain-aware public OSINT queries (water, air, thermal, electronics, general)
PYTHONPATH=src python3 -m phyre plan "<product category>" --anchor "<reference product>"

# 3. Query public patent or FCC internal-photo endpoints
PYTHONPATH=src python3 -m phyre osint patents "<mechanism query>"
PYTHONPATH=src python3 -m phyre osint fcc --query "<device model>"

# 4. Run stage-gate status, quantitative analysis, and strict clean-room compliance
PYTHONPATH=src python3 -m phyre status ../my-workspace
PYTHONPATH=src python3 -m phyre analyze ../my-workspace
PYTHONPATH=src python3 -m phyre check ../my-workspace --strict

# 5. Compile DOSSIER.md, bom_should_cost.csv, cad_starter.py, and dashboard.html
PYTHONPATH=src python3 -m phyre compile ../my-workspace

# 6. View one workspace or a folder of multiple workspaces in the browser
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
6. **BOM & CAD Export:** Compile volume BOM models (prototype, 1k, 10k units), distribution margin checks (3.2× DTC, 4.5× wholesale), parametric `CadQuery` scripts, and a static HTML technical brief.
7. **Physical Validation *(Gate)*:** Specify bench tests, acceptance criteria, and cost estimates to empirically verify unmeasured physical parameters.

## Technical Brief UI (`phyre ui`)

Every workspace compiles to a static, zero-dependency HTML technical brief (`dashboard.html`) or serves live locally—supporting both single-project views and multi-project workspace directories:

<div align="center">
<img src="docs/assets/phyre-web-brief.png" alt="PhyRE minimalist HTML technical brief rendered from a synthetic workspace" width="920" />
</div>

<sub>Live output of <code>phyre ui</code> rendered from the synthetic fixture in <code>tests/fixtures.py</code> (unit BOM, consumable ratio, audit status, failure modes, expandable schematics, and margin calculator).</sub>

## MCP tools (`phyre mcp`)

PhyRE exposes **18 tools** and **3 prompts** (`full_7_stage_category_re`, `stage_3_first_principles`, `stage_4_chestertons_fence`) over stdio JSON-RPC 2.0:

| Stage | Tools |
| :--- | :--- |
| **Init & Status** | `phyre_init_project`, `phyre_project_status`, `phyre_check_compliance` |
| **1. OSINT** | `phyre_generate_osint_plan`, `phyre_lookup_patents`, `phyre_lookup_fcc`, `phyre_record_product`, `phyre_record_failure_mode` |
| **2. Matrix & FTO** | `phyre_record_subsystem`, `phyre_record_patent` |
| **3. First Principles** | `phyre_calculate_idiot_index`, `phyre_record_first_principles` |
| **4. Constraint Audit** | `phyre_red_team_audit` |
| **5–7. Synthesis & Export** | `phyre_record_tradeoff`, `phyre_record_bom_item`, `phyre_record_validation_test`, `phyre_analyze_project`, `phyre_compile_dossier` |

## Testing & Compliance

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m phyre check . --strict
```

## Documentation & Governance

- [CONTRIBUTING.md](CONTRIBUTING.md) — Contribution guidelines and DCO sign-off (`git commit -s`)
- [AGENTS.md](AGENTS.md) — Repository guide for AI coding agents
- [ROADMAP.md](ROADMAP.md) — Planned milestones
- [CHANGELOG.md](CHANGELOG.md) — Release history
- [DISCLAIMER.md](DISCLAIMER.md) — Clean-room scope, physical safety, and non-legal-advice notice
- [SECURITY.md](SECURITY.md) — Vulnerability and compliance reporting
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — Community standards
- [LICENSE](LICENSE) — MIT License
