---
name: phyre
description: Run structured 7-stage Physical Reverse Engineering, First-Principles analysis, Chesterton's Fence constraint audits, Patent FTO checks, BOM modeling, and starter CAD generation from public OSINT.
---

# PhyRE — Physical Reverse Engineering & Synthesis Skill

Use this skill when the user wants to analyze a physical product or product category from publicly available information, evaluate first-principles improvements, map patent freedom-to-operate boundaries, and compile a clean-room hardware specification.

## When NOT to Use
- Pure software reverse engineering (use source inspection or software RE tools).
- Tasks requiring reproduction of copyrighted manuals, proprietary CAD exports, or leaked schematics.

## Mandatory 7-Stage Procedure

Always initialize a workspace **outside** the PhyRE repository (`phyre_init_project`) and persist structured data through PhyRE MCP tools.

### Build Goal & Industrial Design Direction (Set at Start)
Before selecting parts or enclosure geometry, set `build_goal` and `design_language` in `phyre_init_project` (or update via `phyre_set_enclosure_and_firmware`) based on what the user wants to achieve:
- `personal` (1 unit on a desk): standard off-the-shelf parts, zero factory molds, folded sheet metal / three-dimensional printing / wood, lowest upfront cost.
- `small_batch` (100–1,000 units): studio-grade industrial design with low-tooling fabrication (powder-coated bent aluminum, machined accents, custom circuit board), strong direct-sales margin, easy repair.
- `mass_production` (10,000+ units): sculpted injection-molded enclosures, custom-tooled internal parts, full safety certifications, and lowest unit cost.

### Stage 1: OSINT Collection
1. Call `phyre_generate_osint_plan` for the category (domain-aware: `water`, `air`, `thermal`, `electronics`, `general`).
2. Identify 5–8 reference systems representing distinct architectures.
3. Extract published specifications, certifications (UL, FCC, AHAM, CARB, NSF), OEM/customs records, and recurring field failure modes.
4. Record each product via `phyre_record_product` and each failure mode via `phyre_record_failure_mode`.
5. Label every claim `VERIFIED` (with explicit public `source`), `INFERRED`, or `UNKNOWN`. Always log the ~15–25% unmeasured physical parameters in `unknowns`.

### Stage 2: Subsystem Matrix & Patent FTO
1. Compare reference architectures by subsystem via `phyre_record_subsystem`.
2. Search public patent databases (`phyre_lookup_patents`) and litigation dockets.
3. For each relevant patent, list Claim 1 elements via `phyre_record_patent` and specify a clean-room `design_around` that eliminates at least one required element (`eliminated_elements`).

### Stage 3: First-Principles & Raw Material Floor
1. State governing physical, chemical, and thermodynamic limits.
2. Compute hardware and consumable price-to-raw-material ratios (`phyre_calculate_idiot_index`).
3. Log assumption-breaking proposals via `phyre_record_first_principles`.

### Stage 4: Constraint Audit (Mandatory Gate)
Every Stage 3 proposal MUST pass `phyre_red_team_audit` before entering the specification. Answer: *"Why have funded incumbents not built it this way?"*
- Classify into `BUSINESS_MODEL`, `PHYSICS_TRAP`, `BOM_ECONOMICS`, or `CERT_LIABILITY`.
- Assign verdict: `KEEP`, `KEEP_HARDENED`, `DEFER_V2`, or `REJECT`.

### Stage 5: Clean-Room Synthesis
1. Resolve subsystem conflicts via `phyre_record_tradeoff`.
2. Supply mechanical/hydraulic and electrical Mermaid schematics.

### Stage 6: Hardware-as-Code (Parts List, Enclosure & Physics Check)
1. Call `phyre_set_materials_and_physics` with governing physical limits and raw commodity material masses (use `phyre_lookup_material` for reference commodity prices).
2. Record every prototype and production component via `phyre_record_bom_item` (prototype, 1k, and 10k unit costs).
3. Set exact outer enclosure dimensions and controller operating states via `phyre_set_enclosure_and_firmware`.
4. Run `phyre_analyze_project` and confirm `physical_sanity.passed` is true (zero enclosure fit errors, zero parallel fan-array overflows, realistic loaded performance, and adequate power supply wattage). Fix any geometry or physics contradictions before proceeding.

### Stage 7: Autonomous Prototype Execution & Human Build Manual
Drive every software, file-generation, and sourcing step automatically without asking the human to copy prompts or press workflow buttons:
1. Record bench tests closing Stage 1 physical unknowns via `phyre_record_validation_test`.
2. Run `phyre_check_compliance` (`strict=true`) to verify zero forbidden binary files, 100% cited `VERIFIED` claims, zero geometry errors, and passing patent/constraint gates.
3. Run `phyre_compile_dossier` to emit `DOSSIER.md`, `bom_should_cost.csv`, `cad_starter.py`, `wiring_guide.csv`, `firmware_starter.cpp`, and the visual human Build Manual (`dashboard.html`).
4. **Drive build preparation automatically step by step:**
   - **Parts sourcing:** Populate an exact manufacturer `part_number` and direct distributor `order_url` on every component in `phyre_record_bom_item` (avoid generic search fallbacks), check stock, swap drop-in equivalents if unavailable, and stage supplier shopping carts using your available browser or ordering tools—pause ONLY for the human to approve payment checkout.
   - **Enclosure fabrication:** Expand `cad_starter.py` with fastener holes, component cutouts, and gasket flanges, export fabrication cut files if a 3D engine is installed, and stage a fabrication quote for human checkout approval.
   - **Electronics & controller program:** Verify the pin-mapped `wiring_guide.csv` and `firmware_starter.cpp` generated from the project's parts and operating states; upload directly once the human connects the board by cable.
   - **Industrial design visuals:** When image-generation or rendering tools are available, generate a clean studio concept render (`renders/concept_render.png` or `.jpg`) and an exploded assembly illustration (`renders/exploded_render.png` or `.jpg`) matching the exact verified enclosure dimensions and components; the Build Manual displays them automatically alongside the shaded interactive 3D viewer.
   - **Visual human guide:** Launch `phyre ui <workspace>` so the human has the clean, visual IKEA-style Build Manual (studio concept render, shaded interactive 3D and exploded assembly views, mechanical placement drawings, wiring diagram, power-on sequence, and desk checklist).
   - **End-of-run self-improvement loop (Mandatory Final Step):** Run `phyre_run_retrospective` at the end of every product synthesis. This audits PhyRE's own generated CAD, wiring, firmware, physics rules, and sourcing readiness, persists anonymized cross-project learnings locally (`~/.phyre/learnings.json`), and emits `ENGINE_IMPROVEMENTS.md`. If engine blind spots are discovered and the user has the PhyRE engine repository available, patch the engine cleanly using synthetic brand-free tests (`unittest` + `phyre check . --strict`) so PhyRE gets smarter with every product run.
   - **Revision 2 iteration:** Once the human reports measured bench results, record the verified measurements in `project.json`, re-run `phyre_analyze_project`, and recompile updated build files.

## Output Discipline
- Keep language concise, neutral, and plain (avoid unnecessary acronyms in human-facing summaries).
- Never claim public research replaces physical prototyping or formal patent counsel review.
