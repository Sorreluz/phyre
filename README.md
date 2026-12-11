# PhyRE — Open-Source Physical Reverse Engineering & Synthesis

> **Mission:** Move open-source engineering from theory and software into the physical world—so anyone can deconstruct existing products from first principles, strip away artificial markups and legacy constraints, and build better physical hardware to progress society.

**PhyRE** is a zero-dependency Python CLI, MCP server, and minimalist Web Studio for **outcome-based physical product synthesis**. Every run starts with zero physical hardware (public OSINT), benchmarks an entire category, enforces First-Principles physics and **Chesterton's Fence** adversarial audits, maps patent freedom-to-operate boundaries, and compiles manufacturable **Hardware-as-Code** outputs (technical brief, priced BOM, parametric `CadQuery` CAD starter, and physical bench validation protocol).

### Outcome-Based Principles
- **Evidence over speculation:** Every parameter is tagged `VERIFIED`, `INFERRED`, or `UNKNOWN`, with the remaining ~20% physical gap logged explicitly for bench testing.
- **First principles over analogy:** Benchmark incumbent products to learn from field failures, then derive limits from physics, chemistry, and raw-material floors.
- **Reality checks over hype:** Every proposal must answer *"Why haven't well-funded incumbents built it this way?"* before entering the specification.
- **Build, test, iterate:** Digital synthesis compresses months of R&D into hours—real engineering finishes on the workbench, feeding physical test outcomes back into the open specification.

---

## The 7-Stage Pipeline

```mermaid
flowchart LR
    S1["1. OSINT\nDeconstruction\n(Top N Products)"] --> S2["2. Subsystem Matrix\n& Patent FTO\nFence Map"]
    S2 --> S3["3. First-Principles\n& Idiot-Index\nAudit"]
    S3 --> S4["4. Chesterton's Fence\nRed-Team Gate\n(Why Didn't They?)"]
    S4 --> S5["5. Clean-Room\nSynthesis &\nTrade-offs"]
    S5 --> S6["6. Hardware-as-Code\n(BOM + Schematics\n+ CadQuery CAD)"]
    S6 --> S7["7. Physical\nValidation Plan\n(Final ~20% Gap)"]
```

### Why PhyRE Isn't a Naive "AI Product Mashup"
1. **Evidence Tagging (`[VERIFIED]` / `[INFERRED]` / `[UNKNOWN]`):** Every extracted spec is tagged by confidence and source, and the pipeline explicitly flags the ~15–25% physical gap that cannot be known without bench testing.
2. **All-Elements Patent FTO Fence Mapping:** Extracts active utility patents and litigation across a category, lists Claim 1 elements, and verifies that clean-room proposals eliminate at least one required element.
3. **First-Principles & Idiot-Index Audit:** Calculates `Market Price ÷ Raw Material Cost Floor` for both hardware and recurring consumables to expose razor-and-blade markups and physics limits.
4. **Mandatory Chesterton's Fence Red-Team Gate:** Before any first-principles breakthrough enters the final spec, it must answer *"Why haven't well-funded incumbents built it this way?"* and be classified into:
   - `BUSINESS_MODEL` — Razor-and-blade / margin misalignment *(real challenger opportunity)*
   - `PHYSICS_TRAP` — Hidden fluidics, fouling, priming, or reliability failure *(mitigate or reject)*
   - `BOM_ECONOMICS` — 4–5× retail multiplier economics *(requires premium DTC or BOM cuts)*
   - `CERT_LIABILITY` — NSF / UL / FCC compliance or product liability barrier *(engineer compliance boundary)*

---

## Quickstart (Zero Dependencies — Python 3.10+)

```bash
# Run directly from source (no external dependencies required)
PYTHONPATH=src python3 -m phyre --help

# Or install editable locally
pip install -e .
```

### Explore the Built-in Showcase (`AquaTru Carafe Alkaline` → `OpenRO-1`)

```bash
# Inspect 7-stage progress, evidence counts, and mandatory gates
PYTHONPATH=src python3 -m phyre status examples/countertop-ro-synthesis

# Run quantitative Idiot Index, Patent FTO, Chesterton's Fence, and BOM economics
PYTHONPATH=src python3 -m phyre analyze examples/countertop-ro-synthesis

# Compile DOSSIER.md, bom_should_cost.csv, cad_starter.py, and interactive dashboard.html
PYTHONPATH=src python3 -m phyre compile examples/countertop-ro-synthesis

# Launch the interactive Visual Web Studio in your browser
PYTHONPATH=src python3 -m phyre ui examples/countertop-ro-synthesis
```

### Start Your Own Physical Product Category Investigation

```bash
# 1. Initialize a 7-stage workspace
PYTHONPATH=src python3 -m phyre init "countertop espresso machine" \
  --anchor "Breville Bambino Plus" \
  --name "OpenEspresso-1" \
  --target-retail 449 \
  --dir ./workspaces/espresso

# 2. Generate zero-hardware OSINT search queries (Patents, FCC, UL/NSF, Customs, Reddit failures)
PYTHONPATH=src python3 -m phyre plan "countertop espresso machine" --anchor "Breville Bambino Plus"

# 3. Query public patents or FCC ID internal PCB photos
PYTHONPATH=src python3 -m phyre osint patents "Breville thermojet espresso"
PYTHONPATH=src python3 -m phyre osint fcc --query "Waterdrop smart RO"
```

---

## Connecting AI Agents via MCP (`phyre mcp`)

PhyRE ships with a **zero-dependency stdio JSON-RPC 2.0 MCP server** exposing **12 tools** and **3 structured prompts** (`full_7_stage_category_re`, `stage_3_first_principles`, `stage_4_chestertons_fence`).

Generate a ready-to-paste MCP config for **Antigravity, Claude Code, Cursor, or Codex**:

```bash
PYTHONPATH=src python3 -m phyre setup-agent
```

### Exposed MCP Tools
| Tool | Stage | Purpose |
| :--- | :--- | :--- |
| `phyre_init_project` | Init | Scaffold a 7-stage `project.json` workspace + OSINT plan |
| `phyre_project_status` | All | Inspect completion, evidence counts, and mandatory stage gates |
| `phyre_generate_osint_plan` | 1 | Build targeted public search URLs & queries (Patents, FCC, NSF, Customs, Failures) |
| `phyre_lookup_patents` | 1–2 | Query USPTO PatentsView API + Google Patents / Espacenet links |
| `phyre_lookup_fcc` | 1 | Build FCC ID / OET internal PCB photo lookup links |
| `phyre_record_product` | 1 | Log evidence-tagged OSINT teardown for a benchmark product |
| `phyre_record_patent` | 2 | Log Claim 1 elements & run All-Elements FTO design-around check |
| `phyre_calculate_idiot_index` | 3 | Compute hardware & consumable Idiot Index (`Retail / Raw Material Floor`) |
| `phyre_record_first_principles` | 3 | Log physics-derived assumption-breaking proposals |
| `phyre_red_team_audit` | 4 | Run mandatory Chesterton's Fence 4-bucket Red-Team audit |
| `phyre_analyze_project` | 1–6 | Run all quantitative engineering & BOM margin analyzers |
| `phyre_compile_dossier` | 6–7 | Compile `DOSSIER.md`, `bom_should_cost.csv`, and `cad_starter.py` |

---

## Visual Web Studio (`phyre ui`)

Every PhyRE project compiles to a zero-dependency interactive web dashboard featuring:
- **7-Stage Readiness Strip** & evidence confidence counts (`VERIFIED` / `INFERRED` / `UNKNOWN`)
- **First-Principles Idiot Index** cards & raw-material cost floor breakdown
- **Patent FTO Fence Map** highlighting actively litigated patents & eliminated Claim 1 elements
- **Chesterton's Fence Red-Team Cards** color-coded by verdict (`KEEP`, `KEEP_HARDENED`, `DEFER_V2`, `REJECT`)
- **Interactive Margin Simulator & Searchable BOM** (slide target retail price to inspect 1k/10k gross margins)
- **Live Mermaid Hydraulic & Electrical Schematics**

```bash
# Live local server (auto-reloads project.json on refresh)
PYTHONPATH=src python3 -m phyre ui examples/countertop-ro-synthesis

# Or export a standalone static HTML file to share or host on GitHub Pages
PYTHONPATH=src python3 -m phyre ui examples/countertop-ro-synthesis --export-html ./dashboard.html
```

---

## Contributing & Roadmap

We welcome hardware engineers, makers, patent researchers, and AI builders!
- See **[CONTRIBUTING.md](CONTRIBUTING.md)** for how to submit a new **Product Category Showcase**, **OSINT Connector**, or **CAD/KiCad Exporter**.
- See **[ROADMAP.md](ROADMAP.md)** for upcoming milestones (live Espacenet/iFixit/DigiKey connectors, PCB photo IC-OCR, KiCad auto-synthesis).
- See **[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)** for community standards.

---

## Optional Parametric CAD Export (`.STEP`)

```bash
pip install -e ".[cad]"
python3 examples/countertop-ro-synthesis/05_cad_enclosure_starter.py
```

---

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## Legal & Engineering Notice

PhyRE is designed for **clean-room engineering, competitive research, patent design-around analysis, and open-source hardware development** using publicly available information. Automated patent FTO screens are engineering aids—not formal legal advice. Always have a registered patent attorney review production designs before commercial sale.

## License

MIT — see [LICENSE](LICENSE).
