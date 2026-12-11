"""Structured 7-stage engineering prompts exposed by both the PhyRE CLI and MCP server."""

from __future__ import annotations

from typing import Any

STAGE_PROMPTS: dict[str, dict[str, Any]] = {
    "full_7_stage_category_re": {
        "name": "full_7_stage_category_re",
        "description": "Run the complete 7-stage OSINT, First-Principles, Chesterton's Fence, and Clean-Room Synthesis workflow for any physical product category.",
        "arguments": [
            {"name": "category", "description": "Physical product category (e.g., 'countertop RO water purifier')", "required": True},
            {"name": "anchor_product", "description": "Optional flagship product to anchor the deep teardown", "required": False},
        ],
        "template": (
            "You are running the PhyRE 7-Stage Physical Reverse Engineering & Synthesis pipeline.\n"
            "Category: {category}\n"
            "Anchor Product: {anchor_product}\n\n"
            "Execute all 7 stages strictly using public OSINT (zero physical hardware required) and persist findings via PhyRE MCP tools:\n"
            "1. OSINT DECONSTRUCTION: Identify top 5 distinct contenders (anchored on {anchor_product}). Extract specs, OEM/customs clues, "
            "FCC ID internal PCB photos, NSF/UL certifications, and recurring field failure modes from Reddit/reviews. Tag every claim "
            "[VERIFIED], [INFERRED], or [UNKNOWN] and explicitly log the ~15-25% physical unknowns.\n"
            "2. SUBSYSTEM MATRIX & PATENT FTO FENCE: Compare all contenders subsystem-by-subsystem. Find active utility patents & litigation. "
            "List Claim 1 elements and engineer clean-room design-arounds eliminating at least one required element.\n"
            "3. FIRST-PRINCIPLES & IDIOT-INDEX AUDIT: Strip away all incumbent designs. State fundamental physics/chemistry/thermodynamic limits, "
            "compute the Idiot Index (Market Retail / Raw Material Floor) for both hardware and consumables, and run a 'Delete the Part / "
            "Question Every Assumption' pass.\n"
            "4. CHESTERTON'S FENCE RED-TEAM AUDIT (MANDATORY GATE): Attack EVERY first-principles proposal by asking: 'Why haven't funded "
            "incumbents built it this way? They aren't stupid.' Classify each into BUSINESS_MODEL, PHYSICS_TRAP, BOM_ECONOMICS, or "
            "CERT_LIABILITY and issue verdict KEEP, KEEP_HARDENED, DEFER_V2, or REJECT.\n"
            "5. CLEAN-ROOM SYNTHESIS: Resolve physical trade-offs and produce hydraulic/mechanical + electrical Mermaid schematics and control logic.\n"
            "6. HARDWARE-AS-CODE: Produce a line-by-line should-cost BOM (1-off proto vs. 1k vs. 10k) and parametric CadQuery enclosure starter.\n"
            "7. PHYSICAL VALIDATION PLAN: Specify exact bench tests to close the remaining ~20% physical unknowns."
        ),
    },
    "stage_3_first_principles": {
        "name": "stage_3_first_principles",
        "description": "Perform a First-Principles physics & Idiot-Index audit stripping away industry assumptions.",
        "arguments": [
            {"name": "category", "description": "Physical product category", "required": True},
        ],
        "template": (
            "Ignore every existing product in '{category}'. Boil the core job-to-be-done down to bedrock physics, chemistry, "
            "thermodynamics, and raw-atom material costs. Compute the Idiot Index (Retail Price / Raw Material Cost) for both "
            "hardware and recurring consumables, then propose 3-5 assumption-breaking mechanisms."
        ),
    },
    "stage_4_chestertons_fence": {
        "name": "stage_4_chestertons_fence",
        "description": "Adversarial Red-Team audit asking why well-funded incumbents have NOT built the proposed first-principles ideas.",
        "arguments": [
            {"name": "proposal", "description": "First-principles engineering proposal to red-team", "required": True},
        ],
        "template": (
            "Act as a skeptical senior manufacturing & compliance engineer red-teaming this proposal:\n"
            "'{proposal}'\n\n"
            "Assume funded incumbents already considered this and rejected it for a reason. Classify the true reason into:\n"
            "- BUSINESS_MODEL (razor-blade / margin incentive misalignment -> real challenger opportunity)\n"
            "- PHYSICS_TRAP (hidden physics, reliability, fouling, or UX failure -> mitigate or reject)\n"
            "- BOM_ECONOMICS (4-5x retail multiplier kills target price point -> pick right channel)\n"
            "- CERT_LIABILITY (NSF/UL/FCC/product liability barrier -> engineer compliance boundary)\n"
            "Return a decisive verdict: KEEP, KEEP_HARDENED, DEFER_V2, or REJECT, with concrete engineering mitigation."
        ),
    },
}


def get_prompt_text(name: str, arguments: dict[str, str] | None = None) -> str:
    if name not in STAGE_PROMPTS:
        raise KeyError(f"Unknown prompt: {name}")
    spec = STAGE_PROMPTS[name]
    args = dict(arguments or {})
    for arg in spec["arguments"]:
        args.setdefault(arg["name"], "N/A")
    return spec["template"].format(**args)
