"""Commodity raw-material cost reference table for First-Principles material-floor estimation."""

from __future__ import annotations

from typing import Any

# Representative industrial bulk commodity floors (USD per kilogram, unfabricated raw feedstock).
RAW_MATERIAL_CATALOG: dict[str, dict[str, Any]] = {
    "abs_polymer": {
        "label": "Acrylonitrile butadiene styrene (ABS) resin",
        "usd_per_kg": 2.20,
        "range_usd_per_kg": [1.80, 2.80],
        "category": "polymer",
    },
    "polypropylene": {
        "label": "Food-grade polypropylene resin",
        "usd_per_kg": 1.60,
        "range_usd_per_kg": [1.30, 2.10],
        "category": "polymer",
    },
    "copolyester_tritan": {
        "label": "Clear food-grade copolyester resin",
        "usd_per_kg": 3.80,
        "range_usd_per_kg": [3.20, 4.60],
        "category": "polymer",
    },
    "aluminum_sheet": {
        "label": "Aluminum alloy sheet (5052 / 6061)",
        "usd_per_kg": 3.40,
        "range_usd_per_kg": [2.80, 4.50],
        "category": "metal",
    },
    "carbon_steel_sheet": {
        "label": "Cold-rolled carbon steel sheet",
        "usd_per_kg": 1.20,
        "range_usd_per_kg": [0.95, 1.60],
        "category": "metal",
    },
    "stainless_316l": {
        "label": "Food-grade 316L stainless steel",
        "usd_per_kg": 5.20,
        "range_usd_per_kg": [4.40, 6.50],
        "category": "metal",
    },
    "copper_windings": {
        "label": "Copper magnet wire and electrical conductors",
        "usd_per_kg": 9.50,
        "range_usd_per_kg": [8.50, 11.50],
        "category": "metal",
    },
    "borosilicate_glass": {
        "label": "Borosilicate thermal-shock glass",
        "usd_per_kg": 3.20,
        "range_usd_per_kg": [2.50, 4.20],
        "category": "glass",
    },
    "silicone_elastomer": {
        "label": "Platinum-cured food-grade silicone",
        "usd_per_kg": 7.50,
        "range_usd_per_kg": [6.00, 10.00],
        "category": "elastomer",
    },
    "glass_fiber_filter_media": {
        "label": "Fine glass-fiber particulate filter paper",
        "usd_per_kg": 6.50,
        "range_usd_per_kg": [5.00, 9.00],
        "category": "filtration",
    },
    "activated_coconut_carbon": {
        "label": "Pelletized coconut-shell activated carbon",
        "usd_per_kg": 3.00,
        "range_usd_per_kg": [2.20, 4.20],
        "category": "filtration",
    },
    "polyamide_membrane_sheet": {
        "label": "Thin-film composite reverse osmosis membrane sheet",
        "usd_per_kg": 8.00,
        "range_usd_per_kg": [6.00, 11.00],
        "category": "filtration",
    },
    "circuit_board_assembly_raw": {
        "label": "Fiberglass circuit board substrate and commodity silicon",
        "usd_per_kg": 38.00,
        "range_usd_per_kg": [28.00, 55.00],
        "category": "electronics",
    },
    "lithium_iron_phosphate_cells": {
        "label": "Lithium iron phosphate battery cells",
        "usd_per_kg": 18.00,
        "range_usd_per_kg": [14.00, 24.00],
        "category": "energy",
    },
}


def lookup_material(key_or_query: str) -> list[dict[str, Any]]:
    """Find matching materials from the commodity reference catalog."""
    q = key_or_query.strip().lower()
    if not q:
        return [{"key": k, **v} for k, v in RAW_MATERIAL_CATALOG.items()]
    if q in RAW_MATERIAL_CATALOG:
        return [{"key": q, **RAW_MATERIAL_CATALOG[q]}]
    matches = []
    for k, v in RAW_MATERIAL_CATALOG.items():
        hay = f"{k} {v['label']} {v['category']}".lower()
        if q in hay:
            matches.append({"key": k, **v})
    return matches
