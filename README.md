# PhyRE

**PhyRE** (Physical Reverse Engineering) is an open-source, zero-dependency Python toolkit for structured analysis and clean-room synthesis of physical products from public data.

The repository contains the engine, CLI, MCP server, compliance scanner, and local technical-brief viewer. Product analyses and generated outputs live in each user's local workspace rather than inside this repository.

## Method

PhyRE enforces a 7-stage pipeline:

```mermaid
flowchart LR
    S1["1. OSINT\nCollection"] --> S2["2. Subsystem Matrix\n& Patent FTO"]
    S2 --> S3["3. First-Principles\n& Material Floor"]
    S3 --> S4["4. Constraint\nAudit"]
    S4 --> S5["5. Clean-Room\nSynthesis"]
    S5 --> S6["6. BOM & CAD\nGeneration"]
    S6 --> S7["7. Physical\nValidation"]
```

1. **OSINT Collection:** Document reference systems from public sources (specifications, patents, FCC/UL/regulatory filings, import records, field failure reports). Every claim is labeled `VERIFIED`, `INFERRED`, or `UNKNOWN`. Parameters that cannot be measured remotely (~15–25% of a physical design) are logged explicitly as unknowns.
2. **Subsystem Matrix & Patent FTO:** Compare reference architectures by subsystem. Record active patent claims and verify that proposed designs eliminate at least one required claim element (All-Elements Rule).
3. **First-Principles & Material Floor:** State governing physical and chemical limits. Compute the ratio of retail price to raw material cost (Idiot Index) for hardware and recurring consumables.
4. **Constraint Audit (Chesterton's Fence):** Before retaining any first-principles proposal, classify why existing manufacturers did not implement it:
   - `BUSINESS_MODEL` — Economic or recurring-revenue incentive misalignment
   - `PHYSICS_TRAP` — Physical, reliability, fouling, or usability failure mode
   - `BOM_ECONOMICS` — Unit cost incompatible with target distribution multiplier
   - `CERT_LIABILITY` — Regulatory certification or liability constraint
   Each proposal receives a formal status: `KEEP`, `KEEP_HARDENED`, `DEFER_V2`, or `REJECT`.
5. **Clean-Room Synthesis:** Resolve subsystem trade-offs and define hydraulic, mechanical, electrical, and control architectures.
6. **BOM & CAD Generation:** Compile structured specifications (`DOSSIER.md`), volume BOM models (`bom_should_cost.csv`), parametric `CadQuery` scripts (`cad_starter.py`), and a standalone HTML technical brief (`dashboard.html`).
7. **Physical Validation:** Define bench tests, acceptance criteria, and cost estimates required to verify unmeasured physical parameters.

## Installation

Requires Python 3.10+. Core modules use the Python standard library only.

```bash
git clone https://github.com/Sorreluz/phyre.git
cd phyre

# Run directly from source
PYTHONPATH=src python3 -m phyre --help

# Or install locally in editable mode
pip install -e .
```

Optional dependency for exporting `.STEP` CAD geometry:

```bash
pip install -e ".[cad]"
```

## Quickstart

```bash
# 1. Initialize a local workspace outside the repo
PYTHONPATH=src python3 -m phyre init "<product category>" \
  --anchor "<reference product>" \
  --name "<target design name>" \
  --target-retail 350 \
  --dir ./my-workspace

# 2. Generate domain-aware public OSINT search queries (water, air, thermal, electronics, general)
PYTHONPATH=src python3 -m phyre plan "<product category>" --anchor "<reference product>"

# 3. Query public patent or FCC endpoints
PYTHONPATH=src python3 -m phyre osint patents "<mechanism query>"
PYTHONPATH=src python3 -m phyre osint fcc --query "<device model>"

# 4. Inspect stage gates, run quantitative analysis, and check clean-room compliance
PYTHONPATH=src python3 -m phyre status ./my-workspace
PYTHONPATH=src python3 -m phyre analyze ./my-workspace
PYTHONPATH=src python3 -m phyre check ./my-workspace --strict

# 5. Compile DOSSIER.md, bom_should_cost.csv, cad_starter.py, and dashboard.html
PYTHONPATH=src python3 -m phyre compile ./my-workspace

# 6. View a single workspace or a directory of multiple workspaces in the browser
PYTHONPATH=src python3 -m phyre ui ./my-workspace
```

## MCP Server & Agent Plugins (`phyre setup` / `phyre mcp`)

PhyRE includes a stdio JSON-RPC 2.0 Model Context Protocol (MCP) server exposing **18 tools** (covering all 7 stages + compliance), **3 structured prompts**, and native agent packaging (`.agents/skills/phyre/SKILL.md`, `mcp.json`, `.claude-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `AGENTS.md`).

Preview detected coding-agent configurations (dry-run by default), then apply with automatic `.bak` backup:

```bash
# Preview detected agent configs (Antigravity, Claude Code, Cursor)
PYTHONPATH=src python3 -m phyre setup

# Register PhyRE MCP automatically (creates timestamped .bak backup first)
PYTHONPATH=src python3 -m phyre setup --apply
```

| Tool | Stage | Function |
| :--- | :--- | :--- |
| `phyre_init_project` | Init | Initialize `project.json` and generate domain-aware OSINT query plan |
| `phyre_project_status` | All | Evaluate stage completion, evidence counts, and gate compliance |
| `phyre_generate_osint_plan` | 1 | Build domain-aware public search queries and URLs |
| `phyre_lookup_patents` | 1–2 | Query USPTO PatentsView API and return patent search links |
| `phyre_lookup_fcc` | 1 | Generate FCC ID and internal-photo lookup URLs |
| `phyre_record_product` | 1 | Record an evidence-tagged reference product analysis |
| `phyre_record_failure_mode` | 1 | Record an observed field failure mode and clean-room mitigation |
| `phyre_record_subsystem` | 2 | Record a subsystem comparison and synthesized specification |
| `phyre_record_patent` | 2 | Record patent claim elements and evaluate FTO status |
| `phyre_calculate_idiot_index` | 3 | Compute hardware and consumable price-to-raw-material ratios |
| `phyre_record_first_principles` | 3 | Record a first-principles design proposal |
| `phyre_red_team_audit` | 4 | Record a 4-bucket constraint audit and verdict |
| `phyre_record_tradeoff` | 5 | Record a trade-off resolution and Mermaid architecture diagrams |
| `phyre_record_bom_item` | 6 | Record a BOM line item and compute volume margin rollups |
| `phyre_record_validation_test` | 7 | Record a physical bench validation test and acceptance criteria |
| `phyre_analyze_project` | 1–6 | Run all quantitative analyzers |
| `phyre_check_compliance` | All | Scan for forbidden binaries/PDFs, uncited verified claims, and incomplete gates |
| `phyre_compile_dossier` | 6–7 | Export `DOSSIER.md`, `bom_should_cost.csv`, `cad_starter.py`, and `dashboard.html` |

## Testing & Compliance

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m phyre check . --strict
```

## Contributing, Security & Legal

- [CONTRIBUTING.md](CONTRIBUTING.md) — Guidelines for contributing connectors, analyzers, exporters, and tests
- [ROADMAP.md](ROADMAP.md) — Planned milestones
- [CHANGELOG.md](CHANGELOG.md) — Release history
- [DISCLAIMER.md](DISCLAIMER.md) — Clean-room scope, safety, and non-legal-advice notice
- [SECURITY.md](SECURITY.md) — Vulnerability and compliance reporting
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — Community standards

## License

MIT — see [LICENSE](LICENSE).
