"""Public OSINT query planners and live API adapters (USPTO/Google Patents, FCC, regulatory, customs)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DOMAIN_PROFILES: dict[str, dict[str, str]] = {
    "water": {
        "certs": "NSF OR IAPMO OR WQA OR UL",
        "failures": "leak OR noise OR scaling OR TDS OR pump OR valve",
        "internals": "pump OR solenoid OR manifold OR PCB",
    },
    "air": {
        "certs": "AHAM OR CARB OR UL 507 OR ETL OR Energy Star",
        "failures": "noise OR ozone OR sensor OR motor OR bypass OR failure",
        "internals": "motor OR impeller OR fan OR sensor OR PCB",
    },
    "thermal": {
        "certs": "UL 1082 OR UL 499 OR ETL OR CE",
        "failures": "thermostat OR scale OR leak OR heater OR pump OR fuse",
        "internals": "thermoblock OR boiler OR PID OR pump OR PCB",
    },
    "electronics": {
        "certs": "FCC OR UL OR CE OR RoHS OR Bluetooth SIG",
        "failures": "battery OR overheating OR firmware OR motor OR bricked",
        "internals": "PCB OR SoC OR battery OR schematic OR actuator",
    },
    "general": {
        "certs": "UL OR ETL OR CE OR FCC OR ISO",
        "failures": "failure OR defect OR noise OR wear OR broken",
        "internals": "motor OR actuator OR sensor OR PCB OR chassis",
    },
}


def detect_domain(category: str) -> str:
    """Infer a domain query profile from a product category string."""
    c = category.lower()
    if any(k in c for k in ("water", "ro ", "osmosis", "filter", "purifier")) and any(
        k in c for k in ("water", "ro", "osmosis", "aquatru", "carafe")
    ):
        return "water"
    if any(k in c for k in ("air", "hepa", "hvac", "fan", "humidifier", "dehumidifier")):
        return "air"
    if any(k in c for k in ("espresso", "coffee", "kettle", "heater", "oven", "fryer", "toaster")):
        return "thermal"
    if any(k in c for k in ("lock", "camera", "speaker", "battery", "power station", "vacuum", "drone")):
        return "electronics"
    return "general"


def build_osint_plan(
    category: str,
    anchor_product: str = "",
    brand: str = "",
    domain: str = "",
) -> dict[str, Any]:
    """Generate a domain-aware zero-hardware OSINT investigation plan with public search URLs."""
    target = anchor_product.strip() or category.strip()
    brand_hint = brand.strip() or (anchor_product.split()[0] if anchor_product.strip() else "")
    resolved_domain = domain.strip().lower() if domain.strip().lower() in DOMAIN_PROFILES else detect_domain(category)
    profile = DOMAIN_PROFILES[resolved_domain]

    q_patents = urllib.parse.quote_plus(f"{brand_hint} {category}".strip())
    q_litigation = urllib.parse.quote_plus(
        f'"{brand_hint or target}" patent lawsuit OR infringement OR "declaratory judgment"'
    )
    q_fcc = urllib.parse.quote_plus(f'"{target}" "FCC ID" OR site:fccid.io')
    q_certs = urllib.parse.quote_plus(f'"{target}" {profile["certs"]} certified')
    q_oem = urllib.parse.quote_plus(f'"{brand_hint or target}" ImportYeti OR supplier OR manufacturer OEM')
    q_failures = urllib.parse.quote_plus(f'"{target}" {profile["failures"]} site:reddit.com')
    q_teardown = urllib.parse.quote_plus(f'"{target}" teardown OR disassembly OR repair OR {profile["internals"]}')
    q_competitors = urllib.parse.quote_plus(f'best "{category}" comparison review specs')

    return {
        "category": category,
        "domain": resolved_domain,
        "anchor_product": anchor_product,
        "tracks": [
            {
                "track": "1_category_discovery",
                "goal": "Identify 5-8 reference systems representing distinct engineering architectures",
                "queries": [
                    f'best "{category}" comparison review specs',
                    f'"{anchor_product or category}" alternatives comparison reddit',
                ],
                "urls": [f"https://www.google.com/search?q={q_competitors}"],
            },
            {
                "track": "2_patents_and_litigation",
                "goal": "Locate utility patent claims, drawings, and active infringement litigation",
                "queries": [
                    f'site:patents.google.com "{brand_hint or target}" {category}',
                    f'"{brand_hint or target}" patent infringement lawsuit claim',
                ],
                "urls": [
                    f"https://patents.google.com/?q={q_patents}",
                    f"https://worldwide.espacenet.com/patent/search?q={q_patents}",
                    f"https://www.google.com/search?q={q_litigation}",
                ],
            },
            {
                "track": "3_regulatory_and_internal_photos",
                "goal": f"Collect FCC internal PCB photos and regulatory listings ({profile['certs']})",
                "queries": [
                    f'"{target}" "FCC ID" internal photos',
                    f'"{target}" {profile["certs"]} certified manufacturer',
                ],
                "urls": [
                    f"https://fccid.io/search.php?q={urllib.parse.quote_plus(target)}",
                    f"https://www.google.com/search?q={q_fcc}",
                    f"https://www.google.com/search?q={q_certs}",
                ],
            },
            {
                "track": "4_supply_chain_and_oem",
                "goal": "Identify contract manufacturers, ODM platforms, and component pricing",
                "queries": [
                    f'"{brand_hint or target}" ImportYeti supplier customs',
                    f'"{category}" OEM ODM wholesale BOM components',
                ],
                "urls": [
                    f"https://www.importyeti.com/search?q={urllib.parse.quote_plus(brand_hint or target)}",
                    f"https://www.google.com/search?q={q_oem}",
                ],
            },
            {
                "track": "5_teardowns_and_failure_mining",
                "goal": "Document recurring field failure modes from user reports, repair forums, and teardowns",
                "queries": [
                    f'"{target}" {profile["failures"]} site:reddit.com',
                    f'"{target}" teardown OR disassembly OR {profile["internals"]}',
                ],
                "urls": [
                    f"https://www.google.com/search?q={q_failures}",
                    f"https://www.google.com/search?q={q_teardown}",
                ],
            },
        ],
    }


def lookup_patents_live(
    query: str,
    limit: int = 10,
    timeout_sec: float = 8.0,
) -> dict[str, Any]:
    """Query public patent search endpoints with graceful offline fallback."""
    encoded = urllib.parse.quote_plus(query)
    google_url = f"https://patents.google.com/?q={encoded}"
    espacenet_url = f"https://worldwide.espacenet.com/patent/search?q={encoded}"

    endpoint = (
        "https://api.patentsview.org/patents/query"
        f'?q={urllib.parse.quote(json.dumps({"_text_any": {"patent_abstract": query}}))}'
        f'&f={urllib.parse.quote(json.dumps(["patent_number", "patent_title", "patent_date", "assignee_organization"]))}'
        f'&o={urllib.parse.quote(json.dumps({"per_page": limit}))}'
    )
    req = urllib.request.Request(
        endpoint,
        headers={"User-Agent": "PhyRE-OSINT/0.2 (+https://github.com/Sorreluz/phyre)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            patents = payload.get("patents") or []
            return {
                "status": "ok",
                "source": "patentsview",
                "query": query,
                "count": len(patents),
                "results": patents,
                "fallback_urls": [google_url, espacenet_url],
            }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {
            "status": "offline_or_unavailable",
            "source": "query_links_only",
            "query": query,
            "error": str(exc),
            "results": [],
            "fallback_urls": [google_url, espacenet_url],
            "hint": "Use an agent web-search tool or browser with fallback_urls when offline or rate-limited.",
        }


def lookup_fcc_id(
    fcc_id: str = "",
    search_term: str = "",
    timeout_sec: float = 8.0,
) -> dict[str, Any]:
    """Build direct FCC OET / fccid.io internal-photo lookup links and optionally probe availability."""
    cleaned_id = fcc_id.strip().upper()
    if cleaned_id:
        direct_urls = [
            f"https://fccid.io/{urllib.parse.quote(cleaned_id)}",
            f"https://fccid.io/{urllib.parse.quote(cleaned_id)}/Internal-Photos",
            "https://apps.fcc.gov/oetcf/eas/reports/GenericSearch.cfm?RequestTimeout=500",
        ]
        target_label = cleaned_id
    else:
        q = urllib.parse.quote_plus(search_term.strip())
        direct_urls = [
            f"https://fccid.io/search.php?q={q}",
            f"https://www.google.com/search?q={urllib.parse.quote_plus(search_term + ' FCC ID internal photos')}",
        ]
        target_label = search_term.strip()

    probe_status = "not_probed"
    if cleaned_id:
        req = urllib.request.Request(
            direct_urls[0],
            method="HEAD",
            headers={"User-Agent": "PhyRE-OSINT/0.2"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                probe_status = f"http_{resp.status}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            probe_status = f"offline_or_blocked: {exc}"

    return {
        "target": target_label,
        "fcc_id": cleaned_id or None,
        "probe_status": probe_status,
        "urls": direct_urls,
        "what_to_extract": [
            "Internal PCB top and bottom photographs",
            "IC markings (MCU, RF transceiver, power regulators)",
            "External power supply voltage and current ratings",
            "System block diagram and regulatory test limits",
        ],
    }
