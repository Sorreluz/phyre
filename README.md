# PhyRE

**PhyRE** (Physical Reverse Engineering) is an open-source, zero-dependency Python toolkit for structured analysis and clean-room synthesis of physical products from public data.

The tool applies scientific and engineering constraints to hardware research: separate verified evidence from inference, derive limits from physics and raw material costs, audit assumptions against incumbent constraints, map active patent claims, and compile reproducible engineering specifications, bills of materials (BOM), and parametric CAD starters.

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

1. **OSINT Collection:** Document reference systems from public sources (specifications, patents, FCC/UL/NSF filings, import records, field failure reports). Every claim is labeled `VERIFIED`, `INFERRED`, or `UNKNOWN`. Parameters that cannot be measured remotely (~15–25% of a physical design) are recorded explicitly as unknowns.
2. **Subsystem Matrix & Patent FTO:** Compare reference architectures by subsystem. Record active patent claims and verify that proposed designs eliminate at least one required claim element (All-Elements Rule).
3. **First-Principles & Material Floor:** State governing physical and chemical limits. Compute the ratio of market price to raw material cost (Idiot Index) for both hardware and recurring consumables.
4. **Constraint Audit (Chesterton's Fence):** Before retaining any first-principles proposal, classify why existing manufacturers did not implement it:
   - `BUSINESS_MODEL` — Economic or recurring-revenue incentive misalignment
   - `PHYSICS_TRAP` — Physical, reliability, fouling, or usability failure mode
   - `BOM_ECONOMICS` — Unit cost incompatible with target distribution multiplier
   - `CERT_LIABILITY` — Regulatory certification (NSF, UL, FCC) or liability constraint
   Each proposal receives a formal status: `KEEP`, `KEEP_HARDENED`, `DEFER_V2`, or `REJECT`.
5. **Clean-Room Synthesis:** Resolve subsystem trade-offs and define hydraulic, mechanical, electrical, and control architectures.
6. **BOM & CAD Generation:** Compile structured specifications (`DOSSIER.md`), volume BOM models (`bom_should_cost.csv`), parametric `CadQuery` scripts (`cad_starter.py`), and a standalone HTML brief (`dashboard.html`).
7. **Physical Validation:** Define bench tests, pass criteria, and cost estimates required to verify unmeasured physical parameters.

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

## Reference Example (`OpenRO-1`)

The repository includes a completed 7-stage analysis of countertop reverse osmosis water purifiers anchored on the AquaTru Carafe Alkaline (Model AT100) and 4 competing systems.

```bash
# Check stage completion, evidence counts, and gate status
PYTHONPATH=src python3 -m phyre status examples/countertop-ro-synthesis

# Run Idiot Index, Patent FTO, constraint audit, and BOM margin analysis
PYTHONPATH=src python3 -m phyre analyze examples/countertop-ro-synthesis

# Compile DOSSIER.md, bom_should_cost.csv, cad_starter.py, and dashboard.html
PYTHONPATH=src python3 -m phyre compile examples/countertop-ro-synthesis

# Serve the local technical brief in a browser
PYTHONPATH=src python3 -m phyre ui examples/countertop-ro-synthesis
```

## Starting a New Project

```bash
# 1. Initialize workspace
PYTHONPATH=src python3 -m phyre init "countertop espresso machine" \
  --anchor "Breville Bambino Plus" \
  --name "OpenEspresso-1" \
  --target-retail 449 \
  --dir ./workspaces/espresso

# 2. Generate public search queries (patents, FCC, certifications, suppliers, field failures)
PYTHONPATH=src python3 -m phyre plan "countertop espresso machine" --anchor "Breville Bambino Plus"

# 3. Query public patent or FCC endpoints
PYTHONPATH=src python3 -m phyre osint patents "Breville thermojet espresso"
PYTHONPATH=src python3 -m phyre osint fcc --query "Waterdrop smart RO"
```

## MCP Server (`phyre mcp`)

PhyRE includes a stdio JSON-RPC 2.0 Model Context Protocol (MCP) server exposing 12 tools and 3 stage prompts (`full_7_stage_category_re`, `stage_3_first_principles`, `stage_4_chestertons_fence`).

Print client configuration JSON:

```bash
PYTHONPATH=src python3 -m phyre setup-agent
```

| Tool | Stage | Function |
| :--- | :--- | :--- |
| `phyre_init_project` | Init | Initialize `project.json` and generate OSINT query plan |
| `phyre_project_status` | All | Evaluate stage completion, evidence counts, and gate compliance |
| `phyre_generate_osint_plan` | 1 | Build public search queries and URLs |
| `phyre_lookup_patents` | 1–2 | Query USPTO PatentsView API and return patent search links |
| `phyre_lookup_fcc` | 1 | Generate FCC ID and internal-photo lookup URLs |
| `phyre_record_product` | 1 | Record an evidence-tagged reference product teardown |
| `phyre_record_patent` | 2 | Record patent claim elements and evaluate FTO status |
| `phyre_calculate_idiot_index` | 3 | Compute hardware and consumable price-to-raw-material ratios |
| `phyre_record_first_principles` | 3 | Record a first-principles design proposal |
| `phyre_red_team_audit` | 4 | Record a 4-bucket constraint audit and verdict |
| `phyre_analyze_project` | 1–6 | Run all quantitative analyzers |
| `phyre_compile_dossier` | 6–7 | Export `DOSSIER.md`, `bom_should_cost.csv`, `cad_starter.py`, and `dashboard.html` |

## Technical Brief UI (`phyre ui`)

`phyre ui` serves or exports a static, single-page technical brief displaying:
- Unit BOM (1k / 10k), raw material floor, consumable markup ratio, and audit status
- Observed failure modes paired with design mitigations
- First-principles proposals with constraint classification and engineering resolution
- Patent FTO summary showing litigated claims and eliminated elements
- Retail-price margin calculator, filterable BOM, unverified physical parameters, and bench validation protocol

```bash
# Serve locally
PYTHONPATH=src python3 -m phyre ui examples/countertop-ro-synthesis

# Export static HTML
PYTHONPATH=src python3 -m phyre ui examples/countertop-ro-synthesis --export-html ./dashboard.html
```

## Testing

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Contributing & Roadmap

- [CONTRIBUTING.md](CONTRIBUTING.md) — Guidelines for submitting product analyses, OSINT connectors, and exporters
- [ROADMAP.md](ROADMAP.md) — Planned milestones
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — Community standards

## Legal Notice

PhyRE is intended for clean-room engineering using publicly available data. Automated patent FTO checks are technical screening aids and do not constitute legal advice. Obtain formal patent counsel review before commercial manufacturing or sale.

## License

MIT — see [LICENSE](LICENSE).
