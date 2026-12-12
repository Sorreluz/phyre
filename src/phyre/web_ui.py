"""Zero-dependency minimalist Visual Web Studio and self-contained HTML exporter for PhyRE."""

from __future__ import annotations

import html
import json
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .analysis import run_full_analysis
from .models import PhysicalProject
from .pipeline import PROJECT_FILENAME, evaluate_stage_gates, load_project


def build_supplier_url(item: str, specification: str, sourcing_channel: str) -> str:
    """Construct a direct supplier search or ordering URL for an off-the-shelf prototype part."""
    chan = (sourcing_channel or "").lower()
    query_text = f"{item} {specification.split(',')[0]}".strip()
    q = urllib.parse.quote_plus(query_text)

    if "digikey" in chan:
        return f"https://www.digikey.com/en/products/result?keywords={q}"
    if "mouser" in chan:
        return f"https://www.mouser.com/c/?q={q}"
    if "mcmaster" in chan:
        return f"https://www.mcmaster.com/products/{urllib.parse.quote(item.lower())}"
    if "lcsc" in chan:
        return f"https://www.lcsc.com/search?q={q}"
    if "jlcpcb" in chan:
        return "https://jlcpcb.com/"
    if "sendcutsend" in chan:
        return "https://sendcutsend.com/"
    if "amazon" in chan:
        return f"https://www.amazon.com/s?k={q}"
    return f"https://www.google.com/search?tbm=shop&q={q}"


_ALLOWED_ASSET_MIME: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".stl": "application/octet-stream",
}


def discover_visual_assets(workspace: Path | None, url_prefix: str = "") -> dict[str, Any]:
    """Discover optional agent-generated studio renders, IKEA module illustrations, and 3D meshes."""
    if not workspace or not workspace.exists():
        return {}
    base = workspace.resolve()
    assets: dict[str, Any] = {}
    search_dirs = [base / "renders", base]
    img_exts = (".png", ".jpg", ".jpeg", ".webp", ".svg")

    def _find(stems: tuple[str, ...], exts: tuple[str, ...]) -> str | None:
        for d in search_dirs:
            if not d.is_dir():
                continue
            for stem in stems:
                for ext in exts:
                    cand = d / f"{stem}{ext}"
                    if cand.is_file():
                        rel = cand.relative_to(base).as_posix()
                        return f"{url_prefix}{rel}"
        return None

    concept = _find(("concept_render", "hero_render", "render"), (".png", ".jpg", ".jpeg", ".webp"))
    exploded = _find(("exploded_render", "exploded_view"), (".png", ".jpg", ".jpeg", ".webp"))
    stl = _find(("enclosure", "model"), (".stl",))
    if concept:
        assets["concept_render"] = concept
    if exploded:
        assets["exploded_render"] = exploded
    if stl:
        assets["stl_mesh"] = stl

    # Auto-discover per-module IKEA illustrations (renders/module_M1.jpg, module_FINAL.png, etc.)
    # and per-step illustrations (renders/step_M1_1.png, etc.)
    modules_map: dict[str, str] = {}
    steps_map: dict[str, str] = {}
    for d in search_dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.suffix.lower() not in img_exts:
                continue
            stem_low = f.stem.lower()
            rel = f.relative_to(base).as_posix()
            if stem_low.startswith("module_"):
                mod_key = f.stem[len("module_"):].upper()
                modules_map.setdefault(mod_key, f"{url_prefix}{rel}")
            elif stem_low.startswith("step_"):
                step_key = f.stem[len("step_"):].upper()
                steps_map.setdefault(step_key, f"{url_prefix}{rel}")

    if modules_map:
        assets["modules"] = modules_map
    if steps_map:
        assets["steps"] = steps_map
    return assets


_DASHBOARD_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__TITLE__</title>
  <style>
    :root {
      --bg: #fafaf9;
      --surface: #ffffff;
      --subtle: #f4f4f2;
      --border: #e7e5e4;
      --ink: #18181b;
      --ink-2: #52525b;
      --muted: #71717a;
      --green: #15803d;
      --green-bg: #f0fdf4;
      --amber: #b45309;
      --amber-bg: #fffbeb;
      --red: #b91c1c;
      --red-bg: #fef2f2;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; scroll-padding-top: 72px; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }
    a { color: inherit; text-decoration: none; }

    /* Minimal sticky header with clean 2-tab switch */
    header {
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(250, 250, 249, 0.94);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
    }
    .nav-inner {
      max-width: 920px;
      margin: 0 auto;
      padding: 12px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      font-size: 0.96rem;
      letter-spacing: -0.02em;
    }
    .brand-mark {
      width: 24px;
      height: 24px;
      border-radius: 5px;
      background: var(--ink);
      color: #fff;
      display: grid;
      place-items: center;
      font-size: 0.78rem;
      font-weight: 700;
    }
    .tab-switch {
      display: inline-flex;
      background: var(--subtle);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 3px;
      gap: 2px;
    }
    .tab-btn {
      border: none;
      background: transparent;
      color: var(--ink-2);
      padding: 6px 14px;
      border-radius: 6px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.12s ease, color 0.12s ease;
    }
    .tab-btn.active {
      background: var(--surface);
      color: var(--ink);
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
    }

    main {
      max-width: 920px;
      margin: 0 auto;
      padding: 36px 24px 88px;
    }
    .view-panel { display: none; }
    .view-panel.active { display: block; }

    /* Booklet cover header */
    .cover {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 24px;
      margin-bottom: 28px;
      border-bottom: 1px solid var(--border);
    }
    .cover-kicker {
      font-size: 0.74rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      margin-bottom: 6px;
    }
    h1 {
      margin: 0;
      font-size: clamp(1.9rem, 3.6vw, 2.5rem);
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.08;
    }
    .cover-sub {
      margin: 6px 0 0;
      font-size: 0.92rem;
      color: var(--ink-2);
    }
    .trust-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 11px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--ink);
      white-space: nowrap;
    }
    .dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
    .pill-green { color: var(--green); background: var(--green-bg); border-color: #bbf7d0; }
    .pill-amber { color: var(--amber); background: var(--amber-bg); border-color: #fde68a; }
    .pill-red { color: var(--red); background: var(--red-bg); border-color: #fecaca; }

    /* Hero studio product render showcase (shown automatically when agent generates a render) */
    .hero-showcase {
      display: none;
      margin-bottom: 24px;
      background: #f5f5f3;
      border: 1px solid var(--border);
      border-radius: 14px;
      overflow: hidden;
    }
    .hero-showcase.show { display: block; }
    .hero-showcase img {
      display: block;
      width: 100%;
      max-height: 520px;
      object-fit: contain;
      background: #f4f3ef;
    }
    .hero-caption {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
      padding: 11px 18px;
      background: var(--surface);
      border-top: 1px solid var(--border);
      font-size: 0.78rem;
      color: var(--muted);
    }
    .render-img-stage {
      display: none;
      width: 100%;
      max-height: 440px;
      object-fit: contain;
      border-radius: 8px;
      background: #fafaf9;
      margin: 0 auto;
    }
    .render-img-stage.show { display: block; }

    /* IKEA Booklet Page Cards */
    .manual-page {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 24px;
      margin-bottom: 22px;
    }
    .page-head {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 18px;
    }
    .page-title-wrap {
      display: flex;
      align-items: center;
      gap: 14px;
    }
    .step-badge {
      width: 36px;
      height: 36px;
      border-radius: 50%;
      background: var(--ink);
      color: #ffffff;
      display: grid;
      place-items: center;
      font-size: 1rem;
      font-weight: 700;
      flex-shrink: 0;
    }
    .step-badge-outline {
      background: var(--surface);
      color: var(--ink);
      border: 2px solid var(--ink);
    }
    .page-title {
      margin: 0;
      font-size: 1.18rem;
      font-weight: 700;
      letter-spacing: -0.015em;
    }
    .page-sub {
      margin: 2px 0 0;
      font-size: 0.84rem;
      color: var(--muted);
    }

    /* IKEA Page 0: Tools + Visual Parts Inventory */
    .tools-strip {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      padding: 12px 14px;
      border-radius: 10px;
      background: var(--bg);
      border: 1px solid var(--border);
      margin-bottom: 16px;
      align-items: center;
    }
    .tools-label {
      font-size: 0.72rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-right: 6px;
    }
    .tool-chip {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      font-size: 0.82rem;
      font-weight: 500;
      color: var(--ink);
      background: var(--surface);
      border: 1px solid var(--border);
      padding: 5px 10px;
      border-radius: 7px;
    }
    .parts-visual-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(245px, 1fr));
      gap: 10px;
    }
    .part-tile {
      display: grid;
      grid-template-columns: 44px 1fr;
      gap: 12px;
      align-items: center;
      padding: 12px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
    }
    .part-icon-box {
      width: 44px;
      height: 44px;
      border-radius: 8px;
      background: var(--bg);
      border: 1px solid var(--border);
      display: grid;
      place-items: center;
    }
    .part-top {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px;
    }
    .part-qty {
      font-size: 0.94rem;
      font-weight: 800;
      letter-spacing: -0.01em;
      color: var(--ink);
    }
    .part-name {
      font-size: 0.86rem;
      font-weight: 600;
      color: var(--ink);
      line-height: 1.25;
      margin-top: 2px;
    }
    .part-spec {
      font-size: 0.75rem;
      color: var(--muted);
      margin-top: 2px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .buy-link {
      font-size: 0.76rem;
      font-weight: 600;
      color: var(--ink);
      text-decoration: underline;
      text-underline-offset: 2px;
      white-space: nowrap;
    }
    .buy-link:hover { opacity: 0.65; }

    /* IKEA Illustration Frame (Canvas & SVG) */
    .diagram-frame {
      position: relative;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
      text-align: center;
      overflow: hidden;
    }
    .viewer-controls {
      position: absolute;
      top: 12px;
      right: 12px;
      display: inline-flex;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 3px;
      gap: 2px;
      z-index: 2;
    }
    .view-pill {
      border: none;
      background: transparent;
      color: var(--ink-2);
      padding: 5px 11px;
      border-radius: 6px;
      font-size: 0.76rem;
      font-weight: 600;
      cursor: pointer;
    }
    .view-pill.active {
      background: var(--ink);
      color: #ffffff;
    }
    canvas#viewer-3d {
      display: block;
      width: 100%;
      max-width: 760px;
      height: 340px;
      margin: 0 auto;
      cursor: grab;
      touch-action: none;
    }
    canvas#viewer-3d:active { cursor: grabbing; }
    .diagram-caption {
      font-size: 0.76rem;
      color: var(--muted);
      margin-top: 6px;
    }
    .flow-subhead {
      font-size: 0.76rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      margin: 14px 0 6px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .how-primer-card {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
      margin-bottom: 18px;
    }
    .how-section-kicker {
      font-size: 0.7rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--muted);
      margin-bottom: 4px;
    }
    .how-primer-title {
      margin: 0 0 8px;
      font-size: 1.02rem;
      font-weight: 750;
      color: var(--ink);
      letter-spacing: -0.015em;
    }
    .how-primer-body {
      margin: 0 0 12px;
      font-size: 0.88rem;
      line-height: 1.58;
      color: var(--ink-2);
    }
    .how-anatomy-chain {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      margin-bottom: 10px;
    }
    .how-anatomy-node {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 10px;
      border-radius: 8px;
      background: #ffffff;
      border: 1px solid var(--border);
      font-size: 0.77rem;
      font-weight: 650;
      color: var(--ink);
    }
    .how-anatomy-num {
      display: inline-grid;
      place-items: center;
      width: 18px;
      height: 18px;
      border-radius: 50%;
      background: var(--ink);
      color: #ffffff;
      font-size: 0.67rem;
      font-weight: 800;
    }
    .how-primer-note {
      margin: 6px 0 0;
      padding: 8px 11px;
      border-radius: 8px;
      background: #ffffff;
      border: 1px solid var(--border);
      font-size: 0.78rem;
      line-height: 1.45;
      color: var(--ink-2);
    }
    .how-approach-divider {
      margin: 18px 0 10px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .how-approach-title {
      margin: 0;
      font-size: 0.98rem;
      font-weight: 750;
      color: var(--ink);
      letter-spacing: -0.01em;
    }
    .how-lead-card {
      background: #ffffff;
      border: 1px solid var(--border);
      border-left: 3px solid var(--ink);
      border-radius: 10px;
      padding: 14px 16px;
      margin-bottom: 14px;
    }
    .how-lead-kicker {
      font-size: 0.7rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-bottom: 4px;
    }
    .how-lead-text {
      margin: 0;
      font-size: 0.9rem;
      line-height: 1.55;
      color: var(--ink);
    }
    .how-facts-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      margin-bottom: 18px;
    }
    @media (max-width: 760px) {
      .how-facts-grid { grid-template-columns: 1fr; }
    }
    .how-fact-card {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .how-fact-label {
      font-size: 0.7rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
    }
    .how-fact-title {
      font-size: 0.88rem;
      font-weight: 700;
      color: var(--ink);
      line-height: 1.3;
    }
    .how-fact-body {
      margin: 0;
      font-size: 0.79rem;
      color: var(--ink-2);
      line-height: 1.45;
    }
    .how-state-chain {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 4px;
      margin-top: 2px;
    }
    .how-state-pill {
      display: inline-block;
      padding: 2px 7px;
      border-radius: 999px;
      background: #ffffff;
      border: 1px solid var(--border);
      font-size: 0.72rem;
      font-weight: 600;
      color: var(--ink);
    }
    .how-state-pill.safe {
      background: var(--green-bg);
      border-color: #bbf7d0;
      color: var(--green);
    }
    .how-modules-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
      margin-top: 8px;
      margin-bottom: 18px;
    }
    @media (max-width: 720px) {
      .how-modules-grid { grid-template-columns: 1fr; }
    }
    .how-mod-card {
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 13px 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .how-mod-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .how-mod-title {
      font-size: 0.88rem;
      font-weight: 700;
      color: var(--ink);
      margin: 0;
    }
    .how-mod-thumb {
      width: 100%;
      height: 126px;
      object-fit: contain;
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 4px;
    }
    .how-mod-desc {
      margin: 0;
      font-size: 0.8rem;
      color: var(--ink-2);
      line-height: 1.45;
    }
    .how-mod-parts {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
    }
    .how-mod-part-chip {
      font-size: 0.71rem;
      color: var(--ink-2);
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 2px 7px;
    }
    .how-mod-jump {
      align-self: flex-start;
      margin-top: auto;
      padding: 4px 10px;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--ink);
      font-size: 0.74rem;
      font-weight: 600;
      cursor: pointer;
    }
    .how-mod-jump:hover {
      border-color: var(--ink);
      background: #ffffff;
    }
    .flow-subhead:first-child { margin-top: 0; }
    .conn-grid {
      display: grid;
      gap: 7px;
      margin-top: 8px;
    }
    .conn-row {
      display: grid;
      grid-template-columns: 108px minmax(0, 1fr) auto minmax(0, 1fr);
      align-items: center;
      gap: 10px;
      padding: 9px 12px;
      border: 1px solid var(--border);
      border-radius: 9px;
      background: #ffffff;
      font-size: 0.81rem;
      line-height: 1.35;
    }
    @media (max-width: 680px) {
      .conn-row {
        grid-template-columns: 1fr;
        gap: 5px;
      }
    }
    .conn-badge {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 3px 8px;
      border-radius: 999px;
      font-size: 0.68rem;
      font-weight: 800;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      white-space: nowrap;
    }
    .conn-fluid { background: #e0f2fe; color: #0369a1; border: 1px solid #bae6fd; }
    .conn-clean { background: #dcfce7; color: #166534; border: 1px solid #bbf7d0; }
    .conn-waste { background: #fef3c7; color: #92400e; border: 1px solid #fde68a; }
    .conn-power { background: #fee2e2; color: #991b1b; border: 1px solid #fecaca; }
    .conn-signal { background: #f3e8ff; color: #6b21a8; border: 1px solid #e9d5ff; }
    .conn-mech { background: #f4f4f5; color: #27272a; border: 1px solid #e4e4e7; }
    .conn-mid {
      display: inline-flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      font-size: 0.72rem;
      color: var(--muted);
      padding: 0 4px;
    }
    .conn-mid strong {
      color: var(--ink-2);
      font-weight: 600;
    }

    /* Visual Panel Cut Sheet (4 compact pictorial cards) */
    .cut-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
      margin-top: 14px;
    }
    @media (max-width: 640px) {
      .cut-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    .cut-card {
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      background: var(--surface);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .cut-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .letter-dot {
      width: 22px;
      height: 22px;
      border-radius: 50%;
      border: 1.5px solid var(--ink);
      display: grid;
      place-items: center;
      font-size: 0.74rem;
      font-weight: 700;
    }
    .cut-qty {
      font-size: 0.84rem;
      font-weight: 800;
    }
    .cut-name { font-size: 0.84rem; font-weight: 600; }
    .cut-dim { font-size: 0.78rem; font-weight: 600; color: var(--ink-2); }
    .cut-note { font-size: 0.74rem; color: var(--muted); }

    /* Numbered human micro-steps */
    .micro-steps {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 10px;
      margin-top: 14px;
    }
    .micro-step {
      display: flex;
      gap: 10px;
      align-items: flex-start;
      padding: 10px 12px;
      border-radius: 9px;
      background: var(--bg);
      border: 1px solid var(--border);
      font-size: 0.84rem;
      color: var(--ink);
    }
    .micro-num {
      width: 20px;
      height: 20px;
      border-radius: 50%;
      background: var(--ink);
      color: #fff;
      font-size: 0.72rem;
      font-weight: 700;
      display: grid;
      place-items: center;
      flex-shrink: 0;
      margin-top: 1px;
    }

    /* Safety bar inside wiring diagram */
    .safety-bar {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      margin-top: 10px;
      padding: 8px 12px;
      border-radius: 8px;
      background: var(--amber-bg);
      border: 1px solid #fde68a;
      color: var(--amber);
      font-size: 0.8rem;
      font-weight: 600;
    }

    /* Step 5: Interactive Desk Verification Cards */
    .verify-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 10px;
    }
    .verify-card {
      display: flex;
      gap: 12px;
      align-items: flex-start;
      padding: 14px;
      border-radius: 10px;
      border: 1.5px solid var(--border);
      background: var(--surface);
      cursor: pointer;
      transition: border-color 0.12s ease, background 0.12s ease;
      user-select: none;
    }
    .verify-card:hover { border-color: var(--ink-2); }
    .verify-card.checked {
      border-color: var(--ink);
      background: var(--bg);
    }
    .chk-box {
      width: 22px;
      height: 22px;
      border-radius: 6px;
      border: 1.8px solid var(--ink);
      display: grid;
      place-items: center;
      flex-shrink: 0;
      margin-top: 2px;
      background: var(--surface);
      font-size: 0.84rem;
      font-weight: 800;
      color: #ffffff;
    }
    .verify-card.checked .chk-box {
      background: var(--ink);
    }
    .verify-name { font-size: 0.86rem; font-weight: 700; }
    .verify-target {
      font-size: 0.96rem;
      font-weight: 700;
      color: var(--ink);
      margin-top: 2px;
    }
    .verify-method { font-size: 0.78rem; color: var(--muted); margin-top: 3px; }

    /* Collapsible details & tables (used sparingly) */
    details {
      margin-top: 14px;
      border: 1px solid var(--border);
      border-radius: 10px;
      background: var(--surface);
    }
    summary {
      list-style: none;
      cursor: pointer;
      padding: 11px 16px;
      font-size: 0.84rem;
      font-weight: 600;
      color: var(--ink-2);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    summary::-webkit-details-marker { display: none; }
    summary::after { content: "+"; font-size: 1rem; color: var(--muted); }
    details[open] summary::after { content: "−"; }
    details[open] summary { border-bottom: 1px solid var(--border); color: var(--ink); }
    .details-body { padding: 14px 16px; }

    .table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 8px; }
    table { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
    th {
      text-align: left;
      font-size: 0.72rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      background: var(--subtle);
      padding: 9px 12px;
      border-bottom: 1px solid var(--border);
      font-weight: 600;
    }
    td { padding: 9px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
    tr:last-child td { border-bottom: none; }
    .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }

    /* Secondary View: Engineering Proof (concise, calm) */
    .proof-section { margin-bottom: 36px; }
    .proof-section h2 {
      margin: 0 0 6px;
      font-size: 1.18rem;
      font-weight: 700;
      letter-spacing: -0.015em;
    }
    .proof-desc { margin: 0 0 14px; font-size: 0.86rem; color: var(--muted); }
    .stack { display: flex; flex-direction: column; gap: 10px; }
    .proof-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
    }
    .proof-top {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 10px;
      margin-bottom: 6px;
    }
    .proof-title { font-size: 0.92rem; font-weight: 600; }
    .proof-body { margin: 0; font-size: 0.86rem; color: var(--ink-2); }
    .proof-cols {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 14px;
      margin-top: 10px;
      padding-top: 10px;
      border-top: 1px solid var(--subtle);
    }
    .col-label {
      font-size: 0.7rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-bottom: 4px;
    }
    .sim-box {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px;
    }
    .sim-top {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 10px;
    }
    .sim-price { font-size: 1.6rem; font-weight: 700; font-variant-numeric: tabular-nums; }
    input[type="range"] { width: 100%; accent-color: var(--ink); cursor: pointer; }
    .sim-stats {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      gap: 12px;
      margin-top: 14px;
      padding-top: 14px;
      border-top: 1px solid var(--subtle);
    }
    .sim-stat-val { font-size: 1.08rem; font-weight: 700; font-variant-numeric: tabular-nums; }
    .sim-stat-sub { font-size: 0.76rem; color: var(--muted); }
    pre.code-block {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      overflow-x: auto;
      font-size: 0.76rem;
      margin: 8px 0 0;
      max-height: 300px;
    }
    .plain-list { margin: 0; padding-left: 18px; font-size: 0.86rem; color: var(--ink-2); }
    .plain-list li { margin-bottom: 4px; }

    /* IKEA Modular Subassemblies & Part-Code Badges */
    .parts-group-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin: 16px 0 10px;
      padding-bottom: 6px;
      border-bottom: 1px solid var(--border);
      font-size: 0.76rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--ink-2);
    }
    .part-code-tag {
      display: inline-block;
      padding: 1px 6px;
      border-radius: 4px;
      border: 1.4px solid var(--ink);
      font-size: 0.72rem;
      font-weight: 800;
      letter-spacing: 0.03em;
      color: var(--ink);
      background: var(--surface);
      margin-right: 5px;
      font-variant-numeric: tabular-nums;
    }
    .part-code-custom {
      background: var(--subtle);
      border-style: dashed;
    }
    .buy-verified { color: var(--green); }
    .buy-unverified { color: var(--amber); }
    .custom-badge {
      font-size: 0.72rem;
      font-weight: 600;
      color: var(--ink-2);
      background: var(--subtle);
      border: 1px solid var(--border);
      padding: 2px 7px;
      border-radius: 5px;
      white-space: nowrap;
    }

    .mod-map {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      padding: 14px 16px;
      border-radius: 12px;
      background: var(--surface);
      border: 1px solid var(--border);
      margin-bottom: 20px;
    }
    .mod-map-node {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 7px 12px;
      border-radius: 8px;
      border: 1.4px solid var(--border);
      background: var(--bg);
      font-size: 0.82rem;
      font-weight: 600;
    }
    .mod-map-node.final {
      border-color: var(--ink);
      background: var(--ink);
      color: #ffffff;
    }
    .mod-id-pill {
      display: inline-grid;
      place-items: center;
      min-width: 34px;
      height: 26px;
      padding: 0 8px;
      border-radius: 6px;
      background: var(--ink);
      color: #ffffff;
      font-size: 0.78rem;
      font-weight: 800;
      letter-spacing: 0.03em;
    }
    .mod-parts-tray {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      padding: 10px 12px;
      border-radius: 9px;
      background: var(--bg);
      border: 1px solid var(--border);
      margin-bottom: 16px;
    }
    .mod-tray-label {
      font-size: 0.7rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-right: 4px;
    }
    .mod-illustration-frame {
      margin-bottom: 16px;
      background: #ffffff;
      border: 1.5px solid var(--border);
      border-radius: 12px;
      padding: 12px;
      text-align: center;
      overflow: hidden;
    }
    .mod-illustration-frame img {
      display: block;
      width: 100%;
      max-height: 460px;
      object-fit: contain;
      margin: 0 auto;
      background: #ffffff;
    }
    .step-illustration-img {
      display: block;
      width: 100%;
      max-height: 220px;
      object-fit: contain;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: #ffffff;
      margin: 2px 0;
    }
    .ikea-panels-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    @media (max-width: 700px) {
      .mod-illustration-frame {
      margin-bottom: 16px;
      background: #ffffff;
      border: 1.5px solid var(--border);
      border-radius: 12px;
      padding: 12px;
      text-align: center;
      overflow: hidden;
    }
    .mod-illustration-frame img {
      display: block;
      width: 100%;
      max-height: 460px;
      object-fit: contain;
      margin: 0 auto;
      background: #ffffff;
    }
    .step-illustration-img {
      display: block;
      width: 100%;
      max-height: 220px;
      object-fit: contain;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: #ffffff;
      margin: 2px 0;
    }
    .ikea-panels-grid { grid-template-columns: 1fr; }
    }
    .ikea-step-panel {
      border: 1.4px solid var(--border);
      border-radius: 10px;
      padding: 15px;
      background: var(--bg);
      display: flex;
      flex-direction: column;
      gap: 9px;
    }
    .ikea-panel-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .ikea-panel-num {
      width: 26px;
      height: 26px;
      border-radius: 50%;
      background: var(--ink);
      color: #ffffff;
      font-size: 0.82rem;
      font-weight: 800;
      display: grid;
      place-items: center;
      flex-shrink: 0;
    }
    .ikea-panel-title {
      font-size: 0.92rem;
      font-weight: 700;
      color: var(--ink);
      margin: 0;
    }
    .ikea-panel-action {
      margin: 0;
      font-size: 0.84rem;
      color: var(--ink-2);
    }
    .zoom-callout {
      padding: 8px 10px;
      border-radius: 7px;
      background: var(--surface);
      border: 1px dashed var(--ink-2);
      font-size: 0.78rem;
      color: var(--ink);
    }
    .dont-callout {
      padding: 8px 10px;
      border-radius: 7px;
      background: var(--red-bg);
      border: 1px solid #fecaca;
      font-size: 0.78rem;
      color: var(--red);
      font-weight: 600;
    }
    .check-callout {
      font-size: 0.77rem;
      color: var(--green);
      font-weight: 600;
    }
    .mod-outcome-bar {
      margin-top: 14px;
      padding: 10px 14px;
      border-radius: 8px;
      background: var(--green-bg);
      border: 1px solid #bbf7d0;
      color: var(--green);
      font-size: 0.82rem;
      font-weight: 700;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }

    /* IKEA Booklet Page-Turner Navigation */
    .booklet-nav {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px 14px 10px;
      margin-bottom: 18px;
      box-shadow: var(--shadow);
    }
    .booklet-progress-track {
      width: 100%;
      height: 4px;
      background: var(--bg);
      border-radius: 999px;
      overflow: hidden;
      margin-bottom: 10px;
    }
    .booklet-progress-fill {
      height: 100%;
      width: 10%;
      background: var(--ink);
      border-radius: 999px;
      transition: width 0.2s ease;
    }
    .booklet-bar-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .booklet-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
    }
    .booklet-pill {
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--ink-2);
      border-radius: 999px;
      padding: 5px 11px;
      font-size: 0.76rem;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
    }
    .booklet-pill:hover { border-color: var(--ink); color: var(--ink); }
    .booklet-pill.active {
      background: var(--ink);
      color: #ffffff;
      border-color: var(--ink);
    }
    .booklet-pill.visited:not(.active) {
      background: var(--green-bg);
      border-color: #bbf7d0;
      color: var(--green);
    }
    .booklet-mode-btn {
      border: 1px solid var(--border);
      background: transparent;
      color: var(--muted);
      border-radius: 8px;
      padding: 5px 10px;
      font-size: 0.75rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
    }
    .booklet-mode-btn:hover { color: var(--ink); border-color: var(--ink); }
    .booklet-mode-btn.active {
      background: var(--bg);
      color: var(--ink);
      border-color: var(--ink);
    }
    #view-manual.booklet-mode .manual-page {
      display: none !important;
    }
    #view-manual.booklet-mode .manual-page.booklet-active {
      display: block !important;
      animation: bookletFade 0.18s ease-out;
    }
    #view-manual.booklet-mode .mod-map {
      display: none !important;
    }
    #view-manual.booklet-mode:not(.on-first-page) .hero-showcase {
      display: none !important;
    }
    @keyframes bookletFade {
      from { opacity: 0.35; transform: translateY(4px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .booklet-pager {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-top: 16px;
      padding: 14px 18px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      box-shadow: var(--shadow);
    }
    #view-manual:not(.booklet-mode) .booklet-pager {
      display: none;
    }
    .pager-btn {
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--ink);
      border-radius: 9px;
      padding: 10px 16px;
      font-size: 0.85rem;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: background 0.15s ease, opacity 0.15s ease;
    }
    .pager-btn:hover:not(:disabled) { border-color: var(--ink); background: var(--bg); }
    .pager-btn:disabled { opacity: 0.38; cursor: not-allowed; }
    .pager-btn.primary {
      background: var(--ink);
      color: #ffffff;
      border-color: var(--ink);
    }
    .pager-btn.primary:hover { background: #27272a; }
    .pager-center {
      text-align: center;
      font-size: 0.8rem;
      color: var(--muted);
      font-weight: 600;
    }
    .pager-hint {
      display: block;
      font-size: 0.7rem;
      color: var(--muted);
      font-weight: 500;
      margin-top: 2px;
    }
    @media (max-width: 640px) {
      .booklet-pager { flex-wrap: wrap; justify-content: center; }
      .pager-btn { flex: 1 1 130px; justify-content: center; }
      .pager-center { width: 100%; order: -1; }
    }
    @media print {
      .booklet-nav, .booklet-pager { display: none !important; }
      #view-manual.booklet-mode .manual-page { display: block !important; page-break-after: always; }
    }

    footer {
      max-width: 920px;
      margin: 0 auto;
      padding: 20px 24px;
      border-top: 1px solid var(--border);
      font-size: 0.76rem;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
    }
  </style>
</head>
<body>
  <header>
    <div class="nav-inner">
      <a class="brand" href="#top">
        <span class="brand-mark">P</span>
        <span id="nav-name">PhyRE</span>
      </a>
      <div class="tab-switch" role="tablist" aria-label="View selector">
        <button class="tab-btn active" type="button" data-tab="manual">Build Manual</button>
        <button class="tab-btn" type="button" data-tab="proof">Engineering Proof</button>
      </div>
    </div>
  </header>

  <main id="top">
    <!-- VIEW 1: VISUAL IKEA-STYLE BUILD MANUAL (BOOKLET PAGE-TURNER FOR THE HUMAN) -->
    <div id="view-manual" class="view-panel active booklet-mode on-first-page">
      <div class="cover">
        <div>
          <div class="cover-kicker" id="cover-kicker"></div>
          <h1 id="cover-title"></h1>
          <p class="cover-sub" id="cover-sub"></p>
        </div>
        <div class="trust-row" id="trust-row"></div>
      </div>

      <!-- BOOKLET PROGRESS & PAGE SELECTOR -->
      <nav class="booklet-nav" id="booklet-nav" aria-label="Build manual pages">
        <div class="booklet-progress-track"><div class="booklet-progress-fill" id="booklet-progress-fill"></div></div>
        <div class="booklet-bar-row">
          <div class="booklet-pills" id="booklet-pills"></div>
          <button class="booklet-mode-btn" type="button" id="btn-toggle-all-pages">View all pages</button>
        </div>
      </nav>

      <!-- INDUSTRIAL DESIGN STUDIO RENDER (auto-shown on Page 1 when renders/concept_render.* exists) -->
      <div class="hero-showcase" id="hero-showcase">
        <img id="hero-render-img" alt="Industrial design concept render" />
        <div class="hero-caption">
          <span id="hero-caption-left">Industrial design concept</span>
          <span id="hero-caption-right"></span>
        </div>
      </div>

      <!-- PAGE 1: HOW THIS MACHINE WORKS (General Category Primer -> Our Approach -> Building Blocks -> Visual Flow Diagrams) -->
      <section class="manual-page" id="how-it-works" data-page-label="How it works">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge step-badge-outline">→</span>
            <div>
              <h2 class="page-title">How these machines work &amp; our approach</h2>
              <p class="page-sub" id="how-it-works-sub">First understand how this type of product works in general, then see how our design puts the building blocks together.</p>
            </div>
          </div>
        </div>
        <div id="how-general-wrap"></div>
        <div id="how-overview-wrap"></div>
        <div id="how-modules-block" style="display:none;">
          <div class="flow-subhead">
            <span id="how-modules-label">Inside the machine · Main building blocks</span>
            <span>Click any block to jump to its build steps</span>
          </div>
          <div class="how-modules-grid" id="how-modules-grid"></div>
        </div>
        <div id="flow-material-block" style="display:none;">
          <div class="flow-subhead">
            <span id="flow-material-label">1. Material &amp; fluid path</span>
            <span>Solid arrows show flow direction</span>
          </div>
          <div class="diagram-frame" id="system-flow-svg" style="background:#ffffff;padding:16px 12px;"></div>
        </div>
        <div id="flow-electrical-block" style="display:none;">
          <div class="flow-subhead">
            <span>2. Power &amp; control path</span>
            <span>Solid red = power · Dashed purple = control &amp; sensors</span>
          </div>
          <div class="diagram-frame" id="electrical-flow-svg" style="background:#ffffff;padding:16px 12px;"></div>
        </div>
        <div id="system-flow-paths" style="margin-top:12px;display:grid;gap:6px;"></div>
      </section>

      <!-- PAGE 2: EXACT PART-TO-PART CONNECTION GUIDE -->
      <section class="manual-page" id="connection-map-page" data-page-label="Connections" style="display:none;">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge step-badge-outline">⇄</span>
            <div>
              <h2 class="page-title">Exact part-to-part connections</h2>
              <p class="page-sub" id="connection-count-label">Every tube, power wire, and control connection from part to part.</p>
            </div>
          </div>
        </div>
        <div class="conn-grid" id="connection-map-wrap"></div>
      </section>

      <!-- PAGE 3: PARTS & TOOLS -->
      <section class="manual-page" id="step-0" data-page-label="Parts & tools">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge step-badge-outline">✓</span>
            <div>
              <h2 class="page-title">Parts &amp; tools before you start</h2>
              <p class="page-sub" id="parts-sub"></p>
            </div>
          </div>
        </div>
        <div class="tools-strip" id="tools-strip"></div>
        <div id="parts-inventory-wrap"></div>
      </section>

      <!-- STEP 1: FRAME ASSEMBLY (INTERACTIVE EXPLODED / ASSEMBLED 3D) -->
      <section class="manual-page" id="step-1" data-page-label="3D Layout">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">1</span>
            <div>
              <h2 class="page-title">Inspect overall design &amp; outer frame</h2>
              <p class="page-sub" id="frame-sub"></p>
            </div>
          </div>
        </div>
        <div class="diagram-frame">
          <div class="viewer-controls" id="viewer-controls">
            <button class="view-pill active" type="button" id="btn-studio">Studio 3D</button>
            <button class="view-pill" type="button" id="btn-exploded">Exploded 3D</button>
            <button class="view-pill" type="button" id="btn-xray">X-Ray</button>
            <button class="view-pill active" type="button" id="btn-connections" style="display:none;">Lines: ON</button>
            <button class="view-pill" type="button" id="btn-mesh" style="display:none;">Mesh</button>
            <button class="view-pill" type="button" id="btn-illustrated" style="display:none;">Illustrated</button>
          </div>
          <canvas id="viewer-3d" width="760" height="360"></canvas>
          <img id="exploded-render-img" class="render-img-stage" alt="Exploded assembly illustration" />
          <div id="viewer-legend" style="display:none;flex-wrap:wrap;justify-content:center;gap:8px 14px;margin-top:10px;padding:8px 10px;background:#ffffff;border:1px solid var(--border);border-radius:8px;font-size:0.75rem;color:var(--ink-2);"></div>
          <div class="diagram-caption" id="viewer-caption">Drag to rotate · Solid shaded industrial design preview · Dimensions in millimeters</div>
        </div>
        <div class="cut-grid" id="cut-grid"></div>
      </section>

      <!-- IKEA MODULAR SUBASSEMBLY CHAPTERS (rendered when assembly_modules exist) -->
      <div id="modular-build-wrap"></div>

      <!-- STEP 2: MOUNT MOVING PARTS, FILTERS & SEALS -->
      <section class="manual-page" id="step-2" data-page-label="Assembly">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">2</span>
            <div>
              <h2 class="page-title" id="mount-title">Mount core parts &amp; seals</h2>
              <p class="page-sub" id="mount-sub"></p>
            </div>
          </div>
        </div>
        <div class="diagram-frame" id="mount-svg-wrap"></div>
        <div class="micro-steps" id="mount-steps"></div>
      </section>

      <!-- STEP 3: CONNECT POWER & WIRING -->
      <section class="manual-page" id="step-3" data-page-label="Wiring">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">3</span>
            <div>
              <h2 class="page-title">Connect power &amp; wiring</h2>
              <p class="page-sub">Solid lines carry power. Dashed lines carry control and sensor signals.</p>
            </div>
          </div>
        </div>
        <div class="diagram-frame">
          <div id="wiring-svg-wrap"></div>
          <div class="safety-bar">⚠ Check positive (+) and negative (−) polarity before plugging into wall power.</div>
        </div>
        <details open>
          <summary><span>Pin-by-pin wiring table</span></summary>
          <div class="details-body">
            <div class="table-wrap"><table id="wiring-table"></table></div>
          </div>
        </details>
      </section>

      <!-- STEP 4: LOAD PROGRAM & TEST POWER -->
      <section class="manual-page" id="step-4" data-page-label="Program">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">4</span>
            <div>
              <h2 class="page-title">Load controller program &amp; power on</h2>
              <p class="page-sub">Connect the controller board by cable so your agent can upload the program, then test the safety shutoff.</p>
            </div>
          </div>
        </div>
        <div class="diagram-frame" id="program-svg-wrap"></div>
        <div class="micro-steps" id="firmware-micro-steps"></div>
      </section>

      <!-- STEP 5: VERIFY ON YOUR DESK -->
      <section class="manual-page" id="step-5" data-page-label="Desk checks">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">5</span>
            <div>
              <h2 class="page-title">Measure on your desk &amp; verify</h2>
              <p class="page-sub" id="verify-sub"></p>
            </div>
          </div>
        </div>
        <div class="verify-grid" id="verify-grid"></div>
      </section>

      <!-- BOOKLET BOTTOM PAGE-TURN BAR -->
      <div class="booklet-pager" id="booklet-pager">
        <button class="pager-btn" type="button" id="btn-prev-page">← Previous</button>
        <div class="pager-center">
          <span id="booklet-page-status">Page 1 of 1</span>
          <span class="pager-hint">Use ← and → arrow keys to turn pages</span>
        </div>
        <button class="pager-btn primary" type="button" id="btn-next-page">Next page →</button>
      </div>
    </div>

    <!-- VIEW 2: ENGINEERING PROOF (SECONDARY AUDIT REFERENCE) -->
    <div id="view-proof" class="view-panel">
      <div class="proof-section">
        <h2>Physics &amp; Fit Check</h2>
        <p class="proof-desc">Automated geometry, flow, and power verification against physical limits.</p>
        <div class="proof-card" id="proof-sanity"></div>
      </div>

      <div class="proof-section">
        <h2>Patent Clearance</h2>
        <p class="proof-desc">Active claims from public patent filings and the elements removed by this design.</p>
        <div class="stack" id="proof-patents"></div>
      </div>

      <div class="proof-section">
        <h2>Key Design Decisions</h2>
        <p class="proof-desc">Observed failures in existing products and first-principles trade-offs kept or rejected.</p>
        <div class="stack" id="proof-decisions"></div>
      </div>

      <div class="proof-section">
        <h2>Cost at Production Scale</h2>
        <p class="proof-desc">Estimated unit economics if manufactured in 1,000-unit or 10,000-unit batches.</p>
        <div class="sim-box">
          <div class="sim-top">
            <div>
              <div class="col-label">Target Retail Price</div>
              <div class="sim-price" id="retail-readout"></div>
            </div>
            <div id="channel-tag"></div>
          </div>
          <input id="retail-slider" type="range" min="149" max="799" step="1" />
          <div class="sim-stats" id="margin-readout"></div>
        </div>
      </div>

      <div class="proof-section">
        <h2>Generated Starter Files</h2>
        <details>
          <summary><span>Starter Microcontroller Code (firmware_starter.cpp)</span></summary>
          <div class="details-body"><pre class="code-block" id="firmware-code"></pre></div>
        </details>
        <details>
          <summary><span>Starter 3D Enclosure Script (cad_starter.py)</span></summary>
          <div class="details-body"><pre class="code-block" id="cad-code"></pre></div>
        </details>
      </div>
    </div>
  </main>

  <footer>
    <span>PhyRE · Visual Hardware Build Manual</span>
    <span id="footer-meta"></span>
  </footer>

  <script id="phyre-data" type="application/json">__DATA_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById("phyre-data").textContent);
    const P = DATA.project;
    const G = DATA.gates;
    const A = DATA.analysis;
    const BUY = DATA.buy_links || {};
    const ASSETS = DATA.visual_assets || {};
    const BF = DATA.build_files || { wiring_rows: [], firmware_cpp: "", cad_python: "" };
    const ps = A.physical_sanity || { passed: true, error_count: 0, warning_count: 0, issues: [], landed_cost_1k: null };
    const fto = A.patent_fto || { blockers: [], records: [] };
    const bom = A.bom_economics || {};
    const rt = A.chestertons_fence_red_team || { records: [] };

    const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const usd = (n) => "$" + Math.round(Number(n || 0)).toLocaleString();
    const usd2 = (n) => "$" + Number(n || 0).toFixed(2);
    const clip = (s, n) => (String(s || "").length > n ? String(s).slice(0, n - 1) + "…" : String(s || ""));

    // Tab switching
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("view-" + btn.dataset.tab).classList.add("active");
        window.scrollTo({ top: 0, behavior: "instant" });
      });
    });

    // Cover
    const enc = P.enclosure || { width_mm: 300, depth_mm: 250, height_mm: 400, wall_mm: 2 };
    const targetName = P.target_product_name || P.project_name;
    document.getElementById("nav-name").textContent = targetName;
    document.getElementById("cover-kicker").textContent = `${P.category} · Assembly Manual`;
    document.getElementById("cover-title").textContent = targetName;
    document.getElementById("cover-sub").textContent =
      `Outer size: ${enc.width_mm} × ${enc.depth_mm} × ${enc.height_mm} mm · Wall: ${enc.wall_mm} mm`;

    const physOk = ps.passed && ps.warning_count === 0;
    const ftoOk = (fto.blockers || []).length === 0;
    const goalInfo = A.build_goal || { label: "Small batch (100–1,000 units)", primary_cost_label: "Prototype parts", primary_cost_usd: bom.prototype_1_unit_usd, fabrication_path: "", design_language: "" };
    const revLabels = {
      rev1_bench_rig: "Rev 1 · Open Bench Rig",
      rev2_integrated: "Rev 2 · Integrated Build",
      rev3_production: "Rev 3 · Production Form",
    };
    const revLabel = revLabels[P.hardware_revision || "rev1_bench_rig"] || "Rev 1 · Open Bench Rig";
    document.getElementById("trust-row").innerHTML = `
      <span class="pill" style="background:var(--ink);color:#fff;border-color:var(--ink);">${esc(revLabel)}</span>
      <span class="pill">${esc(goalInfo.label)}</span>
      <span class="pill ${physOk ? "pill-green" : ps.passed ? "pill-amber" : "pill-red"}">
        <span class="dot"></span>${physOk ? "Fit & physics verified" : ps.passed ? ps.warning_count + " physics warning" : ps.error_count + " fit error"}
      </span>
      <span class="pill ${ftoOk ? "pill-green" : "pill-red"}">
        <span class="dot"></span>${ftoOk ? "Patents clear" : fto.blockers.length + " patent blocker"}
      </span>
      <span class="pill">${esc(goalInfo.primary_cost_label)}: ${usd(goalInfo.primary_cost_usd)}</span>
    `;

    // Show industrial design studio render at top when generated
    if (ASSETS.concept_render) {
      const heroBox = document.getElementById("hero-showcase");
      document.getElementById("hero-render-img").src = ASSETS.concept_render;
      document.getElementById("hero-caption-left").textContent =
        goalInfo.design_language || `${targetName} · ${goalInfo.fabrication_path || "Industrial design concept"}`;
      document.getElementById("hero-caption-right").textContent = `${enc.width_mm} × ${enc.depth_mm} × ${enc.height_mm} mm`;
      heroBox.classList.add("show");
    }

    // Universal "How this machine works & connects" Visual System Flow + Part-to-Part Connection Renderer
    const parseMermaidGraph = (mermaidText) => {
      const raw = String(mermaidText || "").trim();
      const nodes = new Map();
      const edges = [];
      if (!raw) return { nodes, edges };
      const parseNodeToken = (tok) => {
        const s = tok.trim();
        const m = /^([A-Za-z0-9_]+)\s*(?:\[([^\]]+)\]|\(([^)]+)\))?$/.exec(s);
        if (!m) return null;
        const id = m[1];
        const lbl = (m[2] || m[3] || "").replace(/^["']|["']$/g, "").trim();
        if (!nodes.has(id)) nodes.set(id, lbl || id);
        else if (lbl) nodes.set(id, lbl);
        return id;
      };
      raw.split(/\r?\n/).forEach((line) => {
        const clean = line.trim();
        if (!clean || /^(flowchart|graph|subgraph|end|%%)/i.test(clean)) return;
        const parts = clean.split(/-->/);
        if (parts.length < 2) return;
        let prevId = parseNodeToken(parts[0]);
        for (let i = 1; i < parts.length; i++) {
          let seg = parts[i].trim();
          let edgeLabel = "";
          const lm = /^\|([^|]+)\|\s*(.*)$/.exec(seg);
          if (lm) {
            edgeLabel = lm[1].trim();
            seg = lm[2].trim();
          }
          const nextId = parseNodeToken(seg);
          if (prevId && nextId) {
            edges.push({ from: prevId, to: nextId, label: edgeLabel });
          }
          prevId = nextId;
        }
      });
      return { nodes, edges };
    };

    const buildFlowSvg = (graph, mode) => {
      const { nodes, edges } = graph;
      if (!nodes.size || !edges.length) return { svg: "", roots: [], adj: new Map() };
      const inDeg = new Map();
      const adj = new Map();
      nodes.forEach((_, id) => { inDeg.set(id, 0); adj.set(id, []); });
      edges.forEach((e) => {
        adj.get(e.from).push(e);
        inDeg.set(e.to, (inDeg.get(e.to) || 0) + 1);
      });
      const col = new Map();
      const roots = Array.from(nodes.keys()).filter((id) => (inDeg.get(id) || 0) === 0);
      const queue = roots.length ? [...roots] : [Array.from(nodes.keys())[0]];
      queue.forEach((id) => col.set(id, 0));
      let guard = 0;
      while (queue.length && guard < 200) {
        guard++;
        const u = queue.shift();
        const cu = col.get(u) || 0;
        (adj.get(u) || []).forEach((e) => {
          const nextCol = cu + 1;
          if (!col.has(e.to) || nextCol > col.get(e.to)) {
            col.set(e.to, nextCol);
            queue.push(e.to);
          }
        });
      }
      nodes.forEach((_, id) => { if (!col.has(id)) col.set(id, 0); });

      const byCol = new Map();
      let maxCol = 0;
      col.forEach((c, id) => {
        if (c > maxCol) maxCol = c;
        if (!byCol.has(c)) byCol.set(c, []);
        byCol.get(c).push(id);
      });
      let maxRows = 1;
      byCol.forEach((arr) => { if (arr.length > maxRows) maxRows = arr.length; });

      const nodeW = 148, nodeH = 58, gapY = 42, padX = 20, padY = 24;
      const gapAfter = new Array(maxCol + 1).fill(42);
      edges.forEach((e) => {
        const c1 = col.get(e.from) || 0;
        const c2 = col.get(e.to) || 0;
        if (e.label && c2 > c1) {
          const pillW = Math.min(142, Math.max(78, clip(e.label, 22).length * 6.0 + 18));
          gapAfter[c1] = Math.max(gapAfter[c1], Math.ceil(pillW + 26));
        }
      });
      const colX = [padX];
      for (let c = 1; c <= maxCol; c++) {
        colX[c] = colX[c - 1] + nodeW + gapAfter[c - 1];
      }
      const svgW = colX[maxCol] + nodeW + padX;
      const svgH = padY * 2 + maxRows * nodeH + (maxRows - 1) * gapY;
      const pos = new Map();
      byCol.forEach((arr, c) => {
        const colH = arr.length * nodeH + (arr.length - 1) * gapY;
        const startY = (svgH - colH) / 2;
        arr.forEach((id, r) => {
          pos.set(id, {
            x: colX[c],
            y: startY + r * (nodeH + gapY),
          });
        });
      });

      const wrapLines = (text, maxChars) => {
        const words = String(text || "").split(/\s+/);
        const out = [];
        let cur = "";
        words.forEach((w) => {
          if ((cur + " " + w).trim().length <= maxChars) cur = (cur + " " + w).trim();
          else { if (cur) out.push(cur); cur = w; }
        });
        if (cur) out.push(cur);
        return out.slice(0, 3);
      };

      const edgePathsSvg = [];
      const edgeLabelsSvg = [];
      edges.forEach((e) => {
        const p1 = pos.get(e.from), p2 = pos.get(e.to);
        if (!p1 || !p2) return;
        const x1 = p1.x + nodeW, y1 = p1.y + nodeH / 2;
        const x2 = p2.x, y2 = p2.y + nodeH / 2;
        const mx = (x1 + x2) / 2;
        let stroke = "#18181b";
        let dash = "";
        if (mode === "electrical") {
          const lbl = String(e.label || "");
          const fromTxt = String(nodes.get(e.from) || "");
          const toTxt = String(nodes.get(e.to) || "");
          const isPowerEdge = /\b(24v|12v|48v|5v\s*out|switched|twin wire|barrel|power\s*in|dc\s*bus)\b/i.test(lbl);
          const isSignal = !isPowerEdge && (
            /\b(gpio|pwm|control|signal|pin|i2c|spi|uart|sense|pulse|gate|feedback|fault)\b/i.test(lbl)
            || /\b(sensors?|probes?|tds|level|float|encoder|hall|optical|switch|button)\b/i.test(fromTxt)
            || (/\b(esp32|controller|mcu|stm32|arduino)\b/i.test(fromTxt) && /\b(mosfet|driver|relay|valve|solenoid|pump|fan|heater|led)\b/i.test(toTxt))
          );
          stroke = isSignal ? "#6d28d9" : "#b91c1c";
          dash = isSignal ? 'stroke-dasharray="5 3"' : "";
        } else {
          const isWaste = /reject|waste|brine|drain|exhaust/i.test(e.label + " " + (nodes.get(e.to) || ""));
          const isClean = /clean|permeate|pure|cup|pitcher|carafe/i.test(e.label + " " + (nodes.get(e.to) || ""));
          stroke = isWaste ? "#b45309" : (isClean ? "#15803d" : "#0369a1");
          dash = isWaste ? 'stroke-dasharray="5 3"' : "";
        }
        const pathD = Math.abs(y1 - y2) < 2
          ? `M${x1} ${y1} L${x2 - 4} ${y2}`
          : `M${x1} ${y1} C${mx} ${y1}, ${mx} ${y2}, ${x2 - 4} ${y2}`;
        edgePathsSvg.push(`
          <path d="${pathD}" fill="none" stroke="${stroke}" stroke-width="2" ${dash}/>
          <polygon points="${x2},${y2} ${x2 - 8},${y2 - 4.5} ${x2 - 8},${y2 + 4.5}" fill="${stroke}"/>
        `);
        if (e.label) {
          const shortLbl = clip(e.label, 22);
          const pillW = Math.min(142, Math.max(78, shortLbl.length * 6.0 + 18));
          const ly = (y1 + y2) / 2;
          edgeLabelsSvg.push(`
            <rect x="${mx - pillW / 2}" y="${ly - 10}" width="${pillW}" height="20" rx="10" fill="#ffffff" stroke="${stroke}" stroke-width="1.2"/>
            <text x="${mx}" y="${ly + 3}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${stroke}">${esc(shortLbl)}</text>
          `);
        }
      });

      const nodesSvg = Array.from(nodes.entries()).map(([id, label]) => {
        const p = pos.get(id);
        const isRoot = (inDeg.get(id) || 0) === 0;
        const isSink = (adj.get(id) || []).length === 0;
        let fill = "#ffffff", stroke = "#18181b", ink = "#18181b", tag = "";
        if (mode === "electrical") {
          const isPower = /brick|supply|psu|adapter|battery|mains/i.test(label) && isRoot;
          const isCtrl = /esp32|controller|mcu|stm32|arduino|brain/i.test(label);
          const isDriver = /switch board|mosfet|driver|relay|step-down|buck|regulator/i.test(label);
          const isSensor = !isDriver && /sensor|probe|tds|level|float|encoder|limit switch/i.test(label);
          if (isPower) { fill = "#991b1b"; stroke = "#991b1b"; ink = "#ffffff"; tag = "POWER IN"; }
          else if (isCtrl) { fill = "#1e1b4b"; stroke = "#1e1b4b"; ink = "#ffffff"; tag = "CONTROLLER"; }
          else if (isSensor) { fill = "#f5f3ff"; stroke = "#6d28d9"; ink = "#5b21b6"; tag = "SENSOR"; }
          else if (isDriver) { fill = "#fff7ed"; stroke = "#c2410c"; ink = "#9a3412"; tag = "POWER STAGE"; }
          else if (isSink) { fill = "#fef2f2"; stroke = "#b91c1c"; ink = "#7f1d1d"; tag = "LOAD"; }
        } else {
          const isWaste = /reject|waste|brine|drain/i.test(label);
          const isClean = isSink && !isWaste;
          fill = isRoot ? "#18181b" : (isWaste ? "#fffbeb" : (isClean ? "#f0fdf4" : "#ffffff"));
          stroke = isWaste ? "#b45309" : (isClean ? "#15803d" : "#18181b");
          ink = isRoot ? "#ffffff" : (isWaste ? "#92400e" : (isClean ? "#166534" : "#18181b"));
          tag = isRoot ? "INPUT" : (isWaste ? "WASTE OUT" : (isClean ? "CLEAN OUT" : ""));
        }
        const lines = wrapLines(label, 20);
        const baseY = p.y + (tag ? 26 : (lines.length === 1 ? 33 : lines.length === 2 ? 26 : 20));
        return `
          <rect x="${p.x}" y="${p.y}" width="${nodeW}" height="${nodeH}" rx="10" fill="${fill}" stroke="${stroke}" stroke-width="${isRoot || isSink ? "2" : "1.5"}"/>
          ${tag ? `<text x="${p.x + nodeW / 2}" y="${p.y + 13}" text-anchor="middle" font-size="8" font-weight="800" letter-spacing="0.06em" fill="${fill === "#18181b" || fill === "#991b1b" || fill === "#1e1b4b" ? "#e4e4e7" : stroke}">${tag}</text>` : ""}
          ${lines.map((ln, idx) => `<text x="${p.x + nodeW / 2}" y="${baseY + idx * 12}" text-anchor="middle" font-size="10.5" font-weight="700" fill="${ink}">${esc(ln)}</text>`).join("")}
        `;
      }).join("");

      const svg = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${svgW} ${svgH}" width="100%" style="max-width:100%;height:auto;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
          ${edgePathsSvg.join("")}
          ${nodesSvg}
          ${edgeLabelsSvg.join("")}
        </svg>
      `;
      return { svg, roots, adj };
    };

    const MAT_GRAPH = parseMermaidGraph(P.hydraulic_or_mechanical_mermaid);
    const ELEC_GRAPH = parseMermaidGraph(P.electrical_mermaid);
    const FLOW_DOMAIN = /water|osmosis|espresso|fluid|pump|hydro|liquid/i.test(P.category || "")
      ? "fluid"
      : /air|hepa|fan|blower|ventilat|fume|purifier/i.test(P.category || "")
        ? "air"
        : "mechanical";
    const FLOW_LABELS = FLOW_DOMAIN === "fluid"
      ? {
          title: "1. Water & tubing path (where water enters, splits, and exits)",
          flow: "Flow Tube",
          clean: "Clean Tube",
          waste: "Waste Tube",
          legFlow: "Pressurized / feed tube",
          legClean: "Clean output tube",
          legWaste: "Waste / reject tube",
          defaultVia: "1/4-in push-fit tube (push 14 mm deep)",
        }
      : FLOW_DOMAIN === "air"
        ? {
            title: "1. Airflow & filter path (where air enters, filters, and exits)",
            flow: "Airflow Path",
            clean: "Clean Air",
            waste: "Exhaust Path",
            legFlow: "Intake airflow path",
            legClean: "Clean air output",
            legWaste: "Exhaust / bypass path",
            defaultVia: "Sealed airflow duct / gasket",
          }
        : {
            title: "1. Material & mechanical path (drive chain and material flow)",
            flow: "Mechanical",
            clean: "Output Path",
            waste: "Byproduct",
            legFlow: "Drive / material path",
            legClean: "Finished output path",
            legWaste: "Reject / exhaust path",
            defaultVia: "Direct mechanical coupling / path",
          };

    const renderSystemFlowDiagram = () => {
      let shown = false;
      const matRes = buildFlowSvg(MAT_GRAPH, "material");
      if (matRes.svg) {
        document.getElementById("flow-material-label").textContent = FLOW_LABELS.title;
        document.getElementById("system-flow-svg").innerHTML = matRes.svg;
        document.getElementById("flow-material-block").style.display = "block";
        shown = true;

        // Concise human-readable path summary beneath the diagram
        const pathRows = [];
        const trace = (u, chain) => {
          const outs = matRes.adj.get(u) || [];
          if (!outs.length || chain.length > 10) {
            pathRows.push(chain.join(" → "));
            return;
          }
          outs.forEach((e) => {
            const stepLbl = e.label ? `(${e.label}) ${MAT_GRAPH.nodes.get(e.to)}` : MAT_GRAPH.nodes.get(e.to);
            trace(e.to, [...chain, stepLbl]);
          });
        };
        matRes.roots.forEach((r) => trace(r, [MAT_GRAPH.nodes.get(r)]));
        document.getElementById("system-flow-paths").innerHTML = pathRows.slice(0, 4).map((line, i) => `
          <div class="micro-step"><span class="micro-num">${i + 1}</span><span>${esc(line)}</span></div>
        `).join("");
      }

      const elecRes = buildFlowSvg(ELEC_GRAPH, "electrical");
      if (elecRes.svg) {
        document.getElementById("electrical-flow-svg").innerHTML = elecRes.svg;
        document.getElementById("flow-electrical-block").style.display = "block";
        shown = true;
      }

      // Build complete human-readable Part-to-Part Connection Guide (tubes, power wires, control signals, interfaces)
      const contracts = Array.isArray(P.interface_contracts) ? P.interface_contracts : [];
      const findContractHint = (fromTxt, toTxt) => {
        const fCodes = (String(fromTxt).match(/\b[PC]\d{2}\b/gi) || []).map((c) => c.toUpperCase());
        const tCodes = (String(toTxt).match(/\b[PC]\d{2}\b/gi) || []).map((c) => c.toUpperCase());
        const hit = contracts.find((ic) => {
          const s = String(ic.source_part || "").toUpperCase();
          const t = String(ic.target_part || "").toUpperCase();
          return (fCodes.includes(s) && tCodes.includes(t)) || (fCodes.includes(t) && tCodes.includes(s));
        });
        return hit ? `${hit.source_spec} → ${hit.target_spec}` : "";
      };

      const connRows = [];
      const seenPairs = new Set();
      MAT_GRAPH.edges.forEach((e) => {
        const fromName = MAT_GRAPH.nodes.get(e.from) || e.from;
        const toName = MAT_GRAPH.nodes.get(e.to) || e.to;
        const isWaste = /reject|waste|brine|drain|exhaust/i.test(e.label + " " + toName);
        const isClean = /clean|permeate|pure|cup|pitcher|carafe/i.test(e.label + " " + toName);
        const badgeClass = isWaste ? "conn-waste" : (isClean ? "conn-clean" : (FLOW_DOMAIN === "mechanical" ? "conn-mech" : "conn-fluid"));
        const badgeText = isWaste ? FLOW_LABELS.waste : (isClean ? FLOW_LABELS.clean : FLOW_LABELS.flow);
        const hint = findContractHint(fromName, toName);
        const via = e.label
          ? (hint ? `${e.label} · ${hint}` : e.label)
          : (hint || FLOW_LABELS.defaultVia);
        seenPairs.add(`${fromName}=>${toName}`);
        connRows.push({ badgeClass, badgeText, fromName, via, toName });
      });

      ELEC_GRAPH.edges.forEach((e) => {
        const fromName = ELEC_GRAPH.nodes.get(e.from) || e.from;
        const toName = ELEC_GRAPH.nodes.get(e.to) || e.to;
        const lbl = String(e.label || "");
        const isPowerEdge = /\b(24v|12v|48v|5v\s*out|switched|twin wire|barrel|power\s*in)\b/i.test(lbl);
        const isSignal = !isPowerEdge && (
          /\b(gpio|pwm|control|signal|pin|i2c|spi|uart|sense)\b/i.test(lbl)
          || /\b(sensor|probe|tds|level|float|encoder)\b/i.test(fromName)
        );
        const badgeClass = isSignal ? "conn-signal" : "conn-power";
        const badgeText = isSignal ? "Control Wire" : "Power Wire";
        const hint = findContractHint(fromName, toName);
        const via = e.label
          ? (hint ? `${e.label} · ${hint}` : e.label)
          : (hint || (isSignal ? "Low-voltage signal jumper wire" : "Power wire (+ / − matched)"));
        seenPairs.add(`${fromName}=>${toName}`);
        connRows.push({ badgeClass, badgeText, fromName, via, toName });
      });

      contracts.forEach((ic) => {
        const already = connRows.some((r) =>
          r.fromName.toUpperCase().includes(String(ic.source_part || "").toUpperCase())
          && r.toName.toUpperCase().includes(String(ic.target_part || "").toUpperCase())
        );
        if (!already && ic.source_part && ic.target_part) {
          const dom = String(ic.domain || "");
          const badgeClass = dom.includes("power") ? "conn-power" : dom.includes("signal") ? "conn-signal" : dom.includes("fluid") ? "conn-fluid" : "conn-mech";
          const badgeText = dom.includes("power") ? "Power Link" : dom.includes("signal") ? "Signal Link" : dom.includes("fluid") ? "Fluid Link" : "Mechanical";
          connRows.push({
            badgeClass,
            badgeText,
            fromName: `${ic.source_part} (${ic.source_spec})`,
            via: `${ic.operating_value} ${ic.unit} operating (rated ${ic.max_rating} ${ic.unit})`,
            toName: `${ic.target_part} (${ic.target_spec})`,
          });
        }
      });

      if (connRows.length) {
        document.getElementById("connection-count-label").textContent = `${connRows.length} physical connections — trace each link from left to right.`;
        document.getElementById("connection-map-wrap").innerHTML = connRows.map((c) => `
          <div class="conn-row">
            <span class="conn-badge ${c.badgeClass}">${esc(c.badgeText)}</span>
            <div><strong>${esc(c.fromName)}</strong></div>
            <div class="conn-mid"><span>──▶</span><strong>${esc(clip(c.via, 52))}</strong></div>
            <div><strong>${esc(c.toName)}</strong></div>
          </div>
        `).join("");
        document.getElementById("connection-map-page").style.display = "block";
      }

      if (shown) {
        document.getElementById("how-it-works").style.display = "block";
      }
    };
    renderSystemFlowDiagram();

    // Minimalist monochrome IKEA SVG icons by part type (word-boundary safe so "fluidics" never matches "ui")
    const partIconSvg = (text) => {
      const t = (text || "").toLowerCase();
      if (/\b(fan|blower|impeller)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.2"/><path d="M12 3c2 2.5 2 5 0 6.8M21 12c-2.5 2-5 2-6.8 0M12 21c-2-2.5-2-5 0-6.8M3 12c2.5-2 5-2 6.8 0"/></svg>`;
      }
      if (/\b(pump|booster)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="12" cy="12" r="8"/><path d="M10 8.5l6 3.5-6 3.5z"/><path d="M2 12h2M20 12h2"/></svg>`;
      }
      if (/\b(solenoid|valve|restrictor)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M4 9l8 4-8 4V9zM20 9l-8 4 8 4V9zM12 13V6M9 6h6"/></svg>`;
      }
      if (/\b(tubing|tube|fitting|spout|pipe)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M5 18V9a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v3"/><path d="M3 18h4M17 12h4"/></svg>`;
      }
      if (/\b(carafe|pitcher|glass|drip tray)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M6 5h10v13a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3V5zM16 8h2a2.5 2.5 0 0 1 0 5h-2"/></svg>`;
      }
      if (/\b(filter|hepa|carbon|membrane|cartridge|calcite|remineralizer)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 3v18M12 3v18M16 3v18M4 9h16M4 15h16"/></svg>`;
      }
      if (/\b(power|adapter|psu|battery|brick)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M9 3v5M15 3v5M7 8h10v4a5 5 0 0 1-10 0V8zM12 17v4"/></svg>`;
      }
      if (/\b(controller|microcontroller|esp32|board|pcba|mosfet|driver)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/></svg>`;
      }
      if (/\b(sensor|probe|laser|particle|tds|optical|float|temp|thermo)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="12" cy="12" r="3"/><path d="M7.5 7.5a6.5 6.5 0 0 0 0 9M16.5 7.5a6.5 6.5 0 0 1 0 9M4.5 4.5a10.5 10.5 0 0 0 0 15M19.5 4.5a10.5 10.5 0 0 1 0 15"/></svg>`;
      }
      if (/\b(display|oled|screen|encoder|dial|button)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 20h8M12 17v3"/></svg>`;
      }
      if (/\b(frame|enclosure|chassis|sheet|housing|aluminum|steel|panel)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zM12 12l8-4.5M12 12v9M12 12L4 7.5"/></svg>`;
      }
      if (/\b(gasket|seal|foam|o-ring|magnet)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="4" y="4" width="16" height="16" rx="4"/><rect x="8" y="8" width="8" height="8" rx="2" stroke-dasharray="2 2"/></svg>`;
      }
      if (/\b(tank|reservoir|cassette|water)\b/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M12 3s6 6.5 6 11a6 6 0 1 1-12 0c0-4.5 6-11 6-11z"/></svg>`;
      }
      return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5"/></svg>`;
    };

    // PAGE 0: IKEA Inventory — cleanly split into Off-the-Shelf Buy vs. Fabricate From Files
    const bomItems = P.bom || [];
    const VERIFIED_URLS = DATA.verified_urls || {};
    const otsParts = bomItems.filter((b) => (b.acquisition_type || "off_the_shelf") !== "custom_fabricated");
    const fabParts = bomItems.filter((b) => (b.acquisition_type || "off_the_shelf") === "custom_fabricated");

    let pIdx = 1, cIdx = 1;
    const assignedCode = new Map();
    otsParts.forEach((b) => { assignedCode.set(b.item, b.part_code || ("P" + String(pIdx++).padStart(2, "0"))); });
    fabParts.forEach((b) => { assignedCode.set(b.item, b.part_code || ("C" + String(cIdx++).padStart(2, "0"))); });

    document.getElementById("parts-sub").textContent =
      `${otsParts.length} off-the-shelf part(s)` +
      (fabParts.length ? ` · ${fabParts.length} custom fabricated item(s)` : "") +
      ` · Single-prototype total: ${usd(bom.prototype_1_unit_usd)}`;

    const tools = [
      { name: "Screwdriver", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.7-3.7a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9l-3.7 3.7z"/></svg>` },
      { name: "Data cable", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><path d="M6 7h12v5a6 6 0 0 1-12 0V7zM9 3v4M15 3v4M12 18v3"/></svg>` },
      { name: "Measuring tape", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><rect x="3" y="8" width="18" height="8" rx="1.5"/><path d="M7 8v3M11 8v4M15 8v3M19 8v3"/></svg>` },
      { name: "Multimeter", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><rect x="5" y="3" width="14" height="18" rx="2"/><rect x="8" y="6" width="8" height="4"/><circle cx="12" cy="15" r="2.5"/></svg>` },
    ];
    document.getElementById("tools-strip").innerHTML =
      `<span class="tools-label">Tools needed</span>` +
      tools.map((t) => `<span class="tool-chip">${t.svg}${esc(t.name)}</span>`).join("");

    const renderPartTile = (b, isCustom) => {
      const code = assignedCode.get(b.item) || "";
      const isDirect = Boolean(VERIFIED_URLS[b.item]);
      const actionHtml = isCustom
        ? `<span class="custom-badge">${usd(b.proto_qty * b.proto_unit_usd)} · Make from file</span>`
        : `<a class="buy-link ${isDirect ? "buy-verified" : "buy-unverified"}" href="${esc(BUY[b.item] || "#")}" target="_blank" rel="noopener noreferrer">${usd(b.proto_qty * b.proto_unit_usd)} · ${isDirect ? "Verified page ↗" : "Search ↗"}</a>`;
      return `
        <div class="part-tile">
          <div class="part-icon-box">${partIconSvg(b.item + " " + b.subsystem)}</div>
          <div style="min-width:0;">
            <div class="part-top">
              <span><span class="part-code-tag ${isCustom ? "part-code-custom" : ""}">${esc(code)}</span><span class="part-qty">${b.proto_qty}×</span></span>
              ${actionHtml}
            </div>
            <div class="part-name">${esc(b.item)}</div>
            <div class="part-spec" title="${esc(b.specification)}">${b.part_number ? `<strong>${esc(b.part_number)}</strong> · ` : ""}${esc(b.specification)}</div>
          </div>
        </div>
      `;
    };

    let invHtml = "";
    if (otsParts.length) {
      const directCount = otsParts.filter((b) => Boolean(VERIFIED_URLS[b.item])).length;
      invHtml += `
        <div class="parts-group-head">
          <span>Buy off-the-shelf (${otsParts.length})</span>
          <span style="font-weight:600;color:${directCount === otsParts.length ? "var(--green)" : "var(--amber)"};">${directCount}/${otsParts.length} direct product pages verified</span>
        </div>
        <div class="parts-visual-grid">${otsParts.map((b) => renderPartTile(b, false)).join("")}</div>
      `;
    }
    if (fabParts.length) {
      invHtml += `
        <div class="parts-group-head">
          <span>Fabricate from project files (${fabParts.length})</span>
          <span style="font-weight:500;color:var(--muted);">Made via cad_starter.py / board layout</span>
        </div>
        <div class="parts-visual-grid">${fabParts.map((b) => renderPartTile(b, true)).join("")}</div>
      `;
    }
    document.getElementById("parts-inventory-wrap").innerHTML = invHtml;

    // IKEA Modular Subassemblies (M1, M2, M3 -> FINAL Integration)
    const mods = P.assembly_modules || [];
    if (mods.length) {
      const mapHtml = `
        <div class="mod-map">
          <span class="mod-tray-label">Build sequence</span>
          ${mods.map((m, idx) => `
            ${idx > 0 ? `<span style="color:var(--muted);font-weight:700;">${m.is_final_integration ? "→" : "+"}</span>` : ""}
            <a class="mod-map-node ${m.is_final_integration ? "final" : ""}" href="#mod-${esc(m.module_id)}">
              <strong>${esc(m.module_id)}</strong> ${esc(m.title)}
            </a>
          `).join("")}
        </div>
      `;

      const modAssets = ASSETS.modules || {};
      const stepAssets = ASSETS.steps || {};
      const codeToItem = new Map();
      bomItems.forEach((b) => {
        const c = assignedCode.get(b.item);
        if (c) codeToItem.set(c.toUpperCase(), b);
      });

      const buildFallbackModuleSvg = (m) => {
        const tokens = (m.input_modules && m.input_modules.length ? m.input_modules : (m.parts_used || [])).slice(0, 5);
        if (!tokens.length) return "";
        const boxes = tokens.map((tok, i) => {
          const code = tok.split(/\s+/)[0].toUpperCase();
          const b = codeToItem.get(code);
          const x = 22 + i * 116;
          return `
            <rect x="${x}" y="22" width="96" height="68" rx="8" fill="#ffffff" stroke="#18181b" stroke-width="1.5"/>
            <text x="${x + 48}" y="48" text-anchor="middle" font-size="12" font-weight="800" fill="#18181b">${esc(tok)}</text>
            <text x="${x + 48}" y="68" text-anchor="middle" font-size="9" fill="#71717a">${esc(b ? clip(b.item, 14) : "Subassembly")}</text>
            ${i < tokens.length - 1 ? `<text x="${x + 106}" y="60" text-anchor="middle" font-size="14" font-weight="700" fill="#71717a">+</text>` : ""}
          `;
        }).join("");
        const arrowX = 22 + tokens.length * 116;
        const totalW = arrowX + 190;
        return `
          <div class="mod-illustration-frame">
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${totalW} 112" width="100%" style="max-width:780px;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
              ${boxes}
              <path d="M${arrowX - 6} 56h30M${arrowX + 18} 50l8 6-8 6" fill="none" stroke="#18181b" stroke-width="2"/>
              <rect x="${arrowX + 34}" y="18" width="144" height="76" rx="10" fill="#18181b"/>
              <text x="${arrowX + 106}" y="48" text-anchor="middle" font-size="12" font-weight="800" fill="#ffffff">[${esc(m.module_id)}]</text>
              <text x="${arrowX + 106}" y="68" text-anchor="middle" font-size="9.5" fill="#d4d4d8">${esc(clip(m.outcome_label, 20))}</text>
            </svg>
          </div>
        `;
      };

      const modsHtml = mods.map((m) => {
        const modImgUrl = modAssets[String(m.module_id || "").toUpperCase()];
        const visualHtml = modImgUrl
          ? `<div class="mod-illustration-frame"><img src="${esc(modImgUrl)}" alt="IKEA assembly illustration for ${esc(m.module_id)} ${esc(m.title)}" /></div>`
          : buildFallbackModuleSvg(m);
        const trayChips = [
          ...(m.input_modules || []).map((im) => `<span class="mod-id-pill" style="height:22px;font-size:0.72rem;">${esc(im)}</span>`),
          ...(m.parts_used || []).map((pc) => `<span class="part-code-tag">${esc(pc)}</span>`),
        ].join("");
        const stepsHtml = (m.steps || []).map((st) => {
          const stKey = `${String(m.module_id || "").toUpperCase()}_${st.step_number}`;
          const stImgUrl = stepAssets[stKey];
          return `
          <div class="ikea-step-panel">
            <div class="ikea-panel-head">
              <div style="display:flex;align-items:center;gap:9px;">
                <span class="ikea-panel-num">${st.step_number}</span>
                <h3 class="ikea-panel-title">${esc(st.title)}</h3>
              </div>
              <div>${(st.parts_used || []).map((pc) => `<span class="part-code-tag">${esc(pc)}</span>`).join("")}</div>
            </div>
            ${stImgUrl ? `<img class="step-illustration-img" src="${esc(stImgUrl)}" alt="Step ${st.step_number} illustration" />` : ""}
            <p class="ikea-panel-action">${esc(st.action)}</p>
            ${st.zoom_detail ? `<div class="zoom-callout"><strong>Close-up:</strong> ${esc(st.zoom_detail)}</div>` : ""}
            ${st.dont_do ? `<div class="dont-callout">✕ Do not: ${esc(st.dont_do)}</div>` : ""}
            ${st.check_before_next ? `<div class="check-callout">✓ Check: ${esc(st.check_before_next)}</div>` : ""}
          </div>
        `;
        }).join("");

        return `
          <section class="manual-page" id="mod-${esc(m.module_id)}" data-page-label="${esc(m.module_id)}">
            <div class="page-head">
              <div class="page-title-wrap">
                <span class="mod-id-pill">${esc(m.module_id)}</span>
                <div>
                  <h2 class="page-title">${esc(m.title)}</h2>
                  <p class="page-sub">${m.is_final_integration ? "Final integration — join completed subassemblies together" : "Build this subassembly standalone on your workbench"} · ~${m.estimated_minutes || 15} min</p>
                </div>
              </div>
            </div>
            ${trayChips ? `<div class="mod-parts-tray"><span class="mod-tray-label">${m.is_final_integration ? "Modules & parts for final assembly" : "Grab these pieces"}</span>${trayChips}</div>` : ""}
            ${visualHtml}
            <div class="ikea-panels-grid">${stepsHtml}</div>
            <div class="mod-outcome-bar">
              <span>✓ Completed subassembly: ${esc(m.outcome_label)}</span>
              <span>Set aside as unit [${esc(m.module_id)}]</span>
            </div>
          </section>
        `;
      }).join("");

      document.getElementById("modular-build-wrap").innerHTML = mapHtml + modsHtml;
      // Hide generic Step 2 card when detailed subassembly modules are present
      const step2El = document.getElementById("step-2");
      if (step2El) step2El.style.display = "none";
    }

    // PAGE 1: Plain-English + Visual Product Explainer (Part 1: How this category works in general -> Part 2: Our approach)
    (() => {
      const generalWrap = document.getElementById("how-general-wrap");
      const overviewWrap = document.getElementById("how-overview-wrap");
      const modsBlock = document.getElementById("how-modules-block");
      const modsGrid = document.getElementById("how-modules-grid");
      if (!overviewWrap) return;

      const ue = (ps && ps.universal_engineering) || {};
      const et = ue.electrical_and_thermal || {};
      const tr = ue.electrical_transients || {};
      const iso = ue.isolation_and_emc || {};
      const codeToItem = new Map();
      bomItems.forEach((b) => {
        const c = assignedCode.get(b.item);
        if (c) codeToItem.set(c.toUpperCase(), b);
      });

      const prodName = P.target_product_name || P.project_name || "This machine";
      const catClean = (P.category || "physical hardware system").trim();
      const subList = Array.isArray(P.subsystems) ? P.subsystems : [];
      const coreMods = mods.filter((m) => !m.is_final_integration);
      const benchProducts = Array.isArray(P.products) ? P.products : [];
      const failModes = Array.isArray(P.failure_modes) ? P.failure_modes : [];
      const keptChanges = (Array.isArray(P.red_team_audits) ? P.red_team_audits : [])
        .filter((r) => r.verdict === "KEEP" || r.verdict === "KEEP_HARDENED");

      // PART 1: General Category Primer ("How these machines work in general")
      if (generalWrap) {
        const subNames = subList.map((s) => s.subsystem).filter(Boolean);
        const modNames = coreMods.map((m) => m.title).filter(Boolean);

        // Build readable flow chain from the main material/fluid diagram if available
        let generalFlowSentence = "";
        const flowStageNames = [];
        const matNodes = MAT_GRAPH && MAT_GRAPH.nodes ? MAT_GRAPH.nodes : new Map();
        const matEdges = MAT_GRAPH && MAT_GRAPH.edges ? MAT_GRAPH.edges : [];
        if (matEdges.length && matNodes.size >= 2) {
          const cleanNode = (raw) => String(raw || "").replace(/\b[PC]\d{2}\b/gi, "").replace(/\s+/g, " ").trim();
          const seenN = new Set();
          matEdges.forEach((e) => {
            const a = cleanNode(matNodes.get(e.from));
            const b = cleanNode(matNodes.get(e.to));
            if (a && !seenN.has(a)) { seenN.add(a); flowStageNames.push(a); }
            if (b && !seenN.has(b)) { seenN.add(b); flowStageNames.push(b); }
          });
          if (flowStageNames.length >= 2) {
            generalFlowSentence = `In a typical machine, the working path starts at ${flowStageNames[0]}, connects through ${flowStageNames.slice(1, -1).join(", then ")}${flowStageNames.length > 2 ? ", and finishes at " : " into "}${flowStageNames[flowStageNames.length - 1]}.`;
          }
        }
        const anatomyItems = subNames.length >= 3
          ? subNames
          : (flowStageNames.length >= 3 ? flowStageNames : (subNames.length ? subNames : modNames));

        const customPrimer = String(P.category_primer || "").trim();
        let primerParagraph = customPrimer;
        if (!primerParagraph) {
          const parts = [];
          if (anatomyItems.length >= 2) {
            parts.push(
              `In general, a ${catClean} is composed of ${anatomyItems.length} core working sections: ${anatomyItems.slice(0, -1).join(", ")}, and ${anatomyItems[anatomyItems.length - 1]}.`
            );
          } else {
            parts.push(
              `In general, a ${catClean} combines a power source, an active drive or separation stage, a control loop, and an output interface inside one coordinated frame.`
            );
          }
          if (generalFlowSentence) parts.push(generalFlowSentence);
          const firstPhys = (Array.isArray(P.physics_limits) && P.physics_limits[0]) ? P.physics_limits[0] : "";
          if (firstPhys) parts.push(`Underlying physics: ${firstPhys}`);
          primerParagraph = parts.join(" ");
        }

        const anatomyHtml = anatomyItems.length ? `
          <div class="how-anatomy-chain">
            ${anatomyItems.slice(0, 6).map((label, idx) => `
              ${idx > 0 ? `<span style="color:var(--muted);font-weight:700;font-size:0.8rem;">→</span>` : ""}
              <span class="how-anatomy-node"><span class="how-anatomy-num">${idx + 1}</span><span>${esc(label)}</span></span>
            `).join("")}
          </div>
        ` : "";

        const commonIssuesText = failModes.length
          ? failModes.slice(0, 2).map((f) => `${f.title} (${f.root_cause})`).join("; ")
          : "";
        const benchCountNote = benchProducts.length
          ? `Benchmarked across ${benchProducts.length} commercial model${benchProducts.length === 1 ? "" : "s"}`
          : "Commercial baseline";

        generalWrap.innerHTML = `
          <div class="how-primer-card">
            <div class="how-section-kicker">1 · How these machines work in general</div>
            <h3 class="how-primer-title">Inside a typical ${esc(catClean)}</h3>
            <p class="how-primer-body">${esc(primerParagraph)}</p>
            ${anatomyHtml}
            ${commonIssuesText ? `<div class="how-primer-note"><strong>Common weak spots in commercial units (${esc(benchCountNote)}):</strong> ${esc(commonIssuesText)}.</div>` : ""}
          </div>
        `;
      }

      // PART 2: Our Approach ("How [Target Product Name] puts it together")
      const powerPart = bomItems.find((b) =>
        /power|adapter|brick|supply|battery|lithium|lipo|psu/i.test(b.item + " " + b.subsystem)
      );
      const controllerPart = bomItems.find((b) =>
        /esp32|stm32|arduino|microcontroller|controller|control board|pcba/i.test(b.item + " " + b.specification)
      );
      const blockCount = coreMods.length || subList.length;

      const powerTitle = iso.mains_architecture === "external_low_voltage_brick"
        ? `External ${et.bus_voltage_v ? et.bus_voltage_v + "-volt" : "low-voltage"} wall adapter`
        : iso.mains_architecture === "battery_powered"
        ? `Rechargeable battery pack${tr.battery_wh ? " (" + tr.battery_wh + " watt-hours)" : ""}`
        : iso.mains_architecture === "internal_mains_ac"
        ? "Internal wall power supply"
        : `${et.bus_voltage_v ? et.bus_voltage_v + "-volt direct current" : "Low-voltage electrical power"}`;

      const powerDetails = [];
      if (powerPart) powerDetails.push(powerPart.item + (powerPart.specification ? ` (${clip(powerPart.specification, 120)})` : ""));
      if (et.active_load_watts > 0 && et.estimated_bus_current_a > 0) {
        powerDetails.push(`Active draw: ~${et.active_load_watts} watts (${et.estimated_bus_current_a} amps).`);
      }
      if (tr.estimated_runtime_min != null) {
        powerDetails.push(`Estimated runtime: ~${tr.estimated_runtime_min} minutes per charge.`);
      }
      if (iso.mains_architecture === "external_low_voltage_brick") {
        powerDetails.push("High wall voltage stays safely sealed outside the machine.");
      }

      const leadParts = [];
      leadParts.push(`${prodName} re-engineers this category into ${blockCount ? blockCount + " clean, serviceable building blocks" : bomItems.length + " core parts"}.`);
      if (keptChanges.length) {
        leadParts.push(
          `Key changes from commercial units: ${keptChanges.slice(0, 2).map((k) => k.proposal_title).join(" and ")}.`
        );
      }
      if (P.design_language) {
        leadParts.push(`Build layout: ${P.design_language}.`);
      } else if (subList.length) {
        leadParts.push(
          subList.slice(0, 2).map((s) => `${s.subsystem}: ${s.synthesized_approach}`).join(" · ") + "."
        );
      }
      if (controllerPart) {
        leadParts.push(`A dedicated controller (${controllerPart.item}) coordinates every actuator and safety cutoff, while high-current loads stay isolated on their own power path.`);
      }

      // 2. Operating sequence pills from firmware_state_machine
      const rawStates = Array.isArray(P.firmware_state_machine) ? P.firmware_state_machine : [];
      const statePillsHtml = rawStates.length
        ? `<div class="how-state-chain">${rawStates.slice(0, 6).map((s, idx) => {
            const nameRaw = String(s).split(":")[0].trim().replace(/_/g, " ");
            const nice = nameRaw.charAt(0).toUpperCase() + nameRaw.slice(1).toLowerCase();
            const isSafe = /fault|lockout|shutoff|stop|safe|kill|cut/i.test(nameRaw);
            return `${idx > 0 ? `<span style="color:var(--muted);font-size:0.72rem;">→</span>` : ""}<span class="how-state-pill ${isSafe ? "safe" : ""}" title="${esc(s)}">${esc(nice)}</span>`;
          }).join("")}</div>`
        : "";
      const stateSummaryText = rawStates.length
        ? rawStates.slice(0, 3).map((s) => clip(String(s).replace(/^[A-Z0-9_ ]+:\s*/, ""), 110)).join(" ")
        : "Direct manual or continuous mechanical operation with no software loop required.";

      // 3. Top governing physics limits
      const limits = Array.isArray(P.physics_limits) ? P.physics_limits : [];
      const physText = limits.length
        ? limits.slice(0, 2).join(" · ")
        : "Verified automatically against energy balance, thermal equilibrium, structural stiffness, and fluid/mechanical limits.";

      overviewWrap.innerHTML = `
        <div class="how-approach-divider">
          <div>
            <div class="how-section-kicker">2 · Our approach</div>
            <h3 class="how-approach-title">How ${esc(prodName)} puts it together</h3>
          </div>
          <span style="font-size:0.75rem;color:var(--muted);">Flip forward when ready to buy parts &amp; build</span>
        </div>
        <div class="how-lead-card">
          <div class="how-lead-kicker">Our clean-room architecture</div>
          <p class="how-lead-text">${esc(leadParts.join(" "))}</p>
        </div>
        <div class="how-facts-grid">
          <div class="how-fact-card">
            <div class="how-fact-label">Powered by</div>
            <div class="how-fact-title">${esc(powerTitle)}</div>
            <p class="how-fact-body">${esc(powerDetails.join(" ") || "Low-voltage regulated power architecture.")}</p>
          </div>
          <div class="how-fact-card">
            <div class="how-fact-label">How it runs</div>
            <div class="how-fact-title">${rawStates.length ? `${rawStates.length} operating stages` : "Direct electromechanical drive"}</div>
            ${statePillsHtml}
            <p class="how-fact-body">${esc(stateSummaryText)}</p>
          </div>
          <div class="how-fact-card">
            <div class="how-fact-label">Governing science (${ue.laws_evaluated || 19} laws checked)</div>
            <div class="how-fact-title">${ps.passed ? "Verified from first principles" : "Engineering limits highlighted"}</div>
            <p class="how-fact-body">${esc(physText)}</p>
          </div>
        </div>
      `;

      // 4. Inside the Machine: Visual + Text Building Block Cards
      const modAssets = ASSETS.modules || {};
      if (coreMods.length && modsBlock && modsGrid) {
        document.getElementById("how-modules-label").textContent =
          `Inside the machine · ${coreMods.length} main building blocks`;
        modsGrid.innerHTML = coreMods.map((m) => {
          const mid = String(m.module_id || "").toUpperCase();
          const thumb = modAssets[mid];
          const partsChips = (m.parts_used || []).slice(0, 5).map((tok) => {
            const code = tok.split(/\s+/)[0].toUpperCase();
            const item = codeToItem.get(code);
            return `<span class="how-mod-part-chip"><strong>${esc(code)}</strong>${item ? " " + esc(clip(item.item, 28)) : ""}</span>`;
          }).join("");
          const stepBrief = (m.steps || []).slice(0, 2).map((st) => st.title).filter(Boolean).join(" → ");
          const desc = m.outcome_label
            ? `${m.outcome_label}${stepBrief ? " — " + stepBrief + "." : "."}`
            : (stepBrief || "Standalone functional subassembly.");
          return `
            <div class="how-mod-card">
              <div class="how-mod-head">
                <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                  <span class="mod-id-pill" style="height:22px;font-size:0.72rem;">${esc(m.module_id)}</span>
                  <h3 class="how-mod-title">${esc(m.title)}</h3>
                </div>
                <span style="font-size:0.72rem;color:var(--muted);white-space:nowrap;">~${m.estimated_minutes || 15} min</span>
              </div>
              ${thumb ? `<img class="how-mod-thumb" src="${esc(thumb)}" alt="Visual illustration of ${esc(m.title)}" />` : ""}
              <p class="how-mod-desc">${esc(desc)}</p>
              ${partsChips ? `<div class="how-mod-parts">${partsChips}</div>` : ""}
              <button type="button" class="how-mod-jump" data-jump-target="mod-${esc(m.module_id)}">See how to build ${esc(m.module_id)} →</button>
            </div>
          `;
        }).join("");
        modsBlock.style.display = "block";
      } else if (subList.length && modsBlock && modsGrid) {
        document.getElementById("how-modules-label").textContent =
          `Inside the machine · ${subList.length} core subsystems`;
        modsGrid.innerHTML = subList.map((s, idx) => `
          <div class="how-mod-card">
            <div class="how-mod-head">
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="mod-id-pill" style="height:22px;font-size:0.72rem;">S${idx + 1}</span>
                <h3 class="how-mod-title">${esc(s.subsystem)}</h3>
              </div>
            </div>
            <p class="how-mod-desc">${esc(s.synthesized_approach)}</p>
            ${s.winner_product ? `<div class="how-mod-parts"><span class="how-mod-part-chip">Benchmark reference: ${esc(s.winner_product)}</span></div>` : ""}
          </div>
        `).join("");
        modsBlock.style.display = "block";
      }
    })();

    // Detect geometry archetype from category & parts list
    const allBomText = bomItems.map((b) => b.item + " " + b.specification + " " + b.subsystem).join(" ");
    const fanItem = bomItems.find((b) => /fan/i.test(b.item + " " + b.specification));
    const fanMatch = fanItem ? (fanItem.item + " " + fanItem.specification).match(/(\d+)\s*[xX×]\s*(\d{2,3})\s*mm/) : null;
    const fanCount = fanMatch ? Number(fanMatch[1]) : 0;
    const fanDia = fanMatch ? Number(fanMatch[2]) : 0;
    const filterItem = bomItems.find((b) => /filter|hepa|carbon|panel/i.test(b.item + " " + b.specification));
    const hasSidePanels = fanCount >= 2 && bomItems.some((b) => b.proto_qty >= 2 && /filter|panel/i.test(b.item + " " + b.specification));
    const isRotaryDry = /burr|grinder|spindle|lathe|mill/i.test((P.category || "") + " " + allBomText);
    const isWaterProduct = fanCount === 0 && !isRotaryDry && /water|osmosis|carafe|pump|espresso|fluid|reservoir/i.test((P.category || "") + " " + allBomText);

    const PRIMS = Array.isArray(P.geometry_primitives) ? P.geometry_primitives : [];
    const isRev1Bench = (P.hardware_revision || "rev1_bench_rig") === "rev1_bench_rig" && PRIMS.length > 0;
    const hexToRgb = (hex) => {
      const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || "").trim());
      if (!m) return [96, 100, 108];
      const n = parseInt(m[1], 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
    };

    // STEP 1: Shaded Industrial-Design 3D Engine (Lambertian + Blinn-Phong lighting, universal primitives + STL Mesh)
    document.getElementById("frame-sub").textContent = isRev1Bench
      ? `Open Revision 1 bench rig on a ${enc.width_mm} × ${enc.depth_mm} mm layout (${PRIMS.length} mounted parts — zero custom shell required).`
      : (PRIMS.length > 0
        ? `Universal parametric three-dimensional assembly (${enc.width_mm} × ${enc.depth_mm} × ${enc.height_mm} mm · ${PRIMS.length} solid primitives).`
        : `Six flat panels form a ${enc.width_mm} × ${enc.depth_mm} × ${enc.height_mm} mm enclosure (${enc.wall_mm} mm wall).`);

    const canvas = document.getElementById("viewer-3d");
    const ctx = canvas.getContext("2d");
    const explodedImg = document.getElementById("exploded-render-img");
    const viewerCaption = document.getElementById("viewer-caption");

    let yaw = -0.58;
    let pitch = 0.28;
    let viewMode = "studio"; // studio | exploded | xray | mesh | illustrated
    let showConnections = true;
    let explodeTarget = 0;
    let explodeCurrent = 0;
    let loadedMeshFaces = null;
    let meshLoading = false;

    const rotPt = (x, y, z) => {
      const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
      const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
      const x1 = x * cosY - z * sinY;
      const z1 = x * sinY + z * cosY;
      const y2 = y * cosP - z1 * sinP;
      const z2 = y * sinP + z1 * cosP;
      return [x1, y2, z2];
    };

    // Pitch around local X axis (positive tilt pitches +Z front upward toward +Y)
    const tiltLocal = (px, py, pz, tiltX) => {
      if (!tiltX) return [px, py, pz];
      const ct = Math.cos(tiltX), st = Math.sin(tiltX);
      return [px, py * ct + pz * st, -py * st + pz * ct];
    };

    // Build an oriented 3D solid box (6 outward-facing quads) with optional X tilt and specular sheen
    const addBox = (faces, cx0, cy0, cz0, sx, sy, sz, rgb, opts = {}) => {
      const hx = sx / 2, hy = sy / 2, hz = sz / 2;
      const tiltX = opts.tiltX || 0;
      const raw = [
        [-hx, -hy, -hz], [hx, -hy, -hz], [hx, hy, -hz], [-hx, hy, -hz],
        [-hx, -hy, hz], [hx, -hy, hz], [hx, hy, hz], [-hx, hy, hz],
      ];
      const v = raw.map(([px, py, pz]) => {
        const [rx, ry, rz] = tiltLocal(px, py, pz, tiltX);
        return [cx0 + rx, cy0 + ry, cz0 + rz];
      });
      const defs = [
        [4, 5, 6, 7], // +Z front
        [1, 0, 3, 2], // -Z back
        [5, 1, 2, 6], // +X right
        [0, 4, 7, 3], // -X left
        [7, 6, 2, 3], // +Y top
        [0, 1, 5, 4], // -Y bottom
      ];
      defs.forEach((idx) => {
        faces.push({
          pts: idx.map((i) => v[i]),
          rgb,
          alpha: opts.alpha ?? 1,
          stroke: opts.stroke ?? null,
          strokeW: opts.strokeW ?? 0.6,
          spec: opts.spec ?? 0.08,
        });
      });
    };

    // Build a 3D cylinder along 'y' (vertical) or 'z' (coaxial front-back) with optional X tilt
    const addOrientedCyl = (faces, cx0, cy0, cz0, r, len, segs, rgb, opts = {}) => {
      const hl = len / 2;
      const axis = opts.axis || "y";
      const tiltX = opts.tiltX || 0;
      const capA = [];
      const capB = [];
      for (let i = 0; i < segs; i++) {
        const a = (i / segs) * Math.PI * 2;
        const ca = Math.cos(a) * r;
        const sa = Math.sin(a) * r;
        const pa = axis === "z" ? [ca, sa, -hl] : (axis === "x" ? [-hl, ca, sa] : [ca, -hl, sa]);
        const pb = axis === "z" ? [ca, sa, hl] : (axis === "x" ? [hl, ca, sa] : [ca, hl, sa]);
        const ra = tiltLocal(pa[0], pa[1], pa[2], tiltX);
        const rb = tiltLocal(pb[0], pb[1], pb[2], tiltX);
        capA.push([cx0 + ra[0], cy0 + ra[1], cz0 + ra[2]]);
        capB.push([cx0 + rb[0], cy0 + rb[1], cz0 + rb[2]]);
      }
      const alpha = opts.alpha ?? 1;
      const spec = opts.spec ?? 0.16;
      for (let i = 0; i < segs; i++) {
        const j = (i + 1) % segs;
        faces.push({
          pts: (axis === "z" || axis === "x") ? [capA[i], capA[j], capB[j], capB[i]] : [capA[i], capB[i], capB[j], capA[j]],
          rgb,
          alpha,
          stroke: null,
          strokeW: 0,
          spec,
        });
      }
      if (!opts.openEnds) {
        faces.push({ pts: (axis === "z" || axis === "x") ? [...capA].reverse() : capA, rgb, alpha, stroke: opts.capStroke ?? null, strokeW: 0.5, spec });
        faces.push({ pts: (axis === "z" || axis === "x") ? capB : [...capB].reverse(), rgb, alpha, stroke: opts.capStroke ?? null, strokeW: 0.5, spec });
      }
    };

    // Backwards-compatible vertical cylinder alias
    const addCyl = (faces, cx0, cy0, cz0, r, h, segs, rgb, opts = {}) =>
      addOrientedCyl(faces, cx0, cy0, cz0, r, h, segs, rgb, { ...opts, axis: "y", capStroke: opts.stroke ?? null });

    // Zero-dependency Binary & ASCII STL mesh parser
    const parseStlBuffer = (buf) => {
      const view = new DataView(buf);
      const triCount = buf.byteLength >= 84 ? view.getUint32(80, true) : 0;
      const isBinary = buf.byteLength === 84 + triCount * 50 && triCount > 0;
      const parsed = [];
      if (isBinary) {
        let off = 84;
        for (let i = 0; i < triCount; i++) {
          const v0 = [view.getFloat32(off + 12, true), view.getFloat32(off + 16, true), view.getFloat32(off + 20, true)];
          const v1 = [view.getFloat32(off + 24, true), view.getFloat32(off + 28, true), view.getFloat32(off + 32, true)];
          const v2 = [view.getFloat32(off + 36, true), view.getFloat32(off + 40, true), view.getFloat32(off + 44, true)];
          parsed.push({ pts: [v0, v1, v2], rgb: [120, 124, 132], alpha: 1, stroke: null, strokeW: 0, spec: 0.18 });
          off += 50;
        }
      } else {
        const text = new TextDecoder().decode(buf);
        const verts = [];
        for (const m of text.matchAll(/vertex\s+([-+eE0-9.]+)\s+([-+eE0-9.]+)\s+([-+eE0-9.]+)/g)) {
          verts.push([parseFloat(m[1]), parseFloat(m[2]), parseFloat(m[3])]);
          if (verts.length === 3) {
            parsed.push({ pts: verts.splice(0, 3), rgb: [120, 124, 132], alpha: 1, stroke: null, strokeW: 0, spec: 0.18 });
          }
        }
      }
      return parsed;
    };

    const draw3D = () => {
      const W = canvas.width, H = canvas.height;
      ctx.clearRect(0, 0, W, H);
      const w = enc.width_mm, d = enc.depth_mm, h = enc.height_mm;
      const maxDim = Math.max(w, d, h, 100);
      const spread = explodeCurrent * maxDim * 0.16;
      const scale = (Math.min(W, H) * (explodeCurrent > 0.05 ? 0.33 : 0.48)) / maxDim;
      const cx = W * 0.5, cy = explodeCurrent > 0.05 ? H * 0.57 : H * 0.53;
      const hw = w / 2, hh = h / 2, hd = d / 2;
      const t = Math.max(8, Math.min(14, maxDim * 0.025));
      const xray = viewMode === "xray";
      const shellAlpha = xray ? 0.24 : 1.0;

      // Soft studio floor contact shadow
      const shadowY = cy + (hh + 26 + spread * 0.55) * scale;
      const grad = ctx.createRadialGradient(cx, shadowY, 10, cx, shadowY, hw * scale * 1.45);
      grad.addColorStop(0, "rgba(24,24,27,0.16)");
      grad.addColorStop(0.65, "rgba(24,24,27,0.05)");
      grad.addColorStop(1, "rgba(24,24,27,0)");
      ctx.save();
      ctx.translate(cx, shadowY);
      ctx.scale(1.15, 0.32);
      ctx.beginPath();
      ctx.arc(0, 0, hw * scale * 1.35, 0, Math.PI * 2);
      ctx.fillStyle = grad;
      ctx.fill();
      ctx.restore();

      const faces = [];
      const stone = [240, 238, 232];
      const charcoal = [44, 45, 49];
      const slate = [66, 68, 74];
      const filterWhite = [232, 232, 228];
      const pcbGreen = [38, 86, 62];
      const alumDial = [212, 214, 218];
      const glassTint = [214, 228, 234];
      const smokeTank = [148, 154, 162];

      // 4 Matte black silicone feet under base (skipped in pure STL Mesh or custom primitive mode)
      if (viewMode !== "mesh" && PRIMS.length === 0) {
        const footY = -hh - 6 - spread * 0.9;
        [[-hw + 22, -hd + 22], [hw - 22, -hd + 22], [-hw + 22, hd - 22], [hw - 22, hd - 22]].forEach(([fx, fz]) => {
          addCyl(faces, fx, footY, fz, Math.min(14, w * 0.08), 10, 12, charcoal);
        });
      }

      // Base plate & internal controller board (for fallback non-primitive boxes)
      if (viewMode !== "mesh" && PRIMS.length === 0 && !isRotaryDry) {
        addBox(faces, 0, -hh + t / 2 - spread * 0.85, 0, w, t, d, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.18)" });
        addBox(faces, isWaterProduct ? hw * 0.25 : 0, -hh + t + 14 - spread * 0.45, isWaterProduct ? -10 : 0, Math.min(w * 0.34, 120), 10, Math.min(d * 0.28, 95), pcbGreen, { stroke: "rgba(24,24,27,0.35)" });
        addBox(faces, isWaterProduct ? hw * 0.25 : -12, -hh + t + 21 - spread * 0.45, isWaterProduct ? -8 : 4, 24, 6, 24, charcoal);
      } else if (viewMode !== "mesh" && PRIMS.length === 0 && isRotaryDry && (xray || explodeCurrent > 0.05)) {
        addBox(faces, 0, -hh + 18 - spread * 0.45, 10, Math.min(w * 0.62, 84), 8, Math.min(d * 0.32, 92), pcbGreen, { stroke: "rgba(24,24,27,0.35)" });
      }

      const topY = hh - t / 2 + spread * 0.72;
      const deckW = w - 64, deckD = d - 94, deckZ = -18;
      let grilleY = hh + 2 + spread * 1.68;

      if (viewMode === "mesh" && loadedMeshFaces && loadedMeshFaces.length) {
        loadedMeshFaces.forEach((f) => faces.push(f));
      } else if (PRIMS.length > 0) {
        // Universal Data-Driven 3D Primitives (works for any physical product with zero category hardcoding)
        const modOrder = Array.from(new Set(PRIMS.map((p) => p.module_id || "M1")));
        PRIMS.forEach((pr, idx) => {
          const rgb = hexToRgb(pr.color_hex);
          const mIdx = Math.max(0, modOrder.indexOf(pr.module_id || "M1"));
          const isBase = idx === 0 && /base|plate|board|frame|rail/i.test(pr.label || "");
          const liftY = isBase ? -spread * 0.45 : (mIdx * 0.55 + 0.35) * spread;
          const baseAlpha = Number(pr.alpha ?? 1);
          const effAlpha = xray ? Math.min(baseAlpha, isBase ? 0.35 : 0.48) : baseAlpha;
          const tiltRad = (Number(pr.tilt_x_deg || 0) * Math.PI) / 180;
          if ((pr.shape || "box").toLowerCase() === "cylinder") {
            addOrientedCyl(
              faces,
              Number(pr.x_mm || 0),
              Number(pr.y_mm || 0) + liftY,
              Number(pr.z_mm || 0),
              Math.max(1, Number(pr.sx_mm || 20) / 2),
              Math.max(1, Number(pr.sy_mm || 20)),
              24,
              rgb,
              { axis: (pr.axis || "y").toLowerCase(), tiltX: tiltRad, alpha: effAlpha, spec: 0.22 }
            );
          } else {
            addBox(
              faces,
              Number(pr.x_mm || 0),
              Number(pr.y_mm || 0) + liftY,
              Number(pr.z_mm || 0),
              Math.max(1, Number(pr.sx_mm || 20)),
              Math.max(1, Number(pr.sy_mm || 20)),
              Math.max(1, Number(pr.sz_mm || 20)),
              rgb,
              { tiltX: tiltRad, alpha: effAlpha, stroke: "rgba(24,24,27,0.22)", spec: 0.14 }
            );
          }
        });
      } else if (isWaterProduct) {
        // Countertop Water Purifier / Dispenser Architecture
        const rearTankD = d * 0.27;
        const alcoveD = d * 0.34;
        const towerD = d - rearTankD - alcoveD;
        const towerZ = -hd + rearTankD + towerD / 2;
        const alcoveZ = hd - alcoveD / 2;
        const tankZ = -hd + rearTankD / 2 - spread * 1.25;
        const headH = h * 0.22;

        // Removable smoked-grey translucent rear dual-chamber water cassette
        addBox(faces, 0, 12, tankZ, w - 12, h - 24, rearTankD - 8, smokeTank, { alpha: xray ? 0.28 : 0.62, stroke: "rgba(24,24,27,0.28)" });
        addBox(faces, 0, hh - 4, tankZ, w - 10, 8, rearTankD - 6, slate, { alpha: 0.9, stroke: "rgba(24,24,27,0.3)" });

        // Main folded aluminum mid-tower (back wall + left wall + right magnetic service door)
        addBox(faces, 0, 0, towerZ - towerD / 2 + t / 2, w, h, t, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.16)" });
        addBox(faces, -hw + t / 2 - spread * 0.55, 0, towerZ, t, h, towerD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.16)" });
        addBox(faces, hw - t / 2 + spread * 1.15, 0, towerZ, t, h - 16, towerD - 8, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.24)", strokeW: 0.9 });

        // 3 Vertical cylindrical push-fit inline filter cartridges inside the tower (slide right in Exploded 3D)
        const fzStep = Math.min(44, (towerD - 28) / 3);
        [-1, 0, 1].forEach((k) => {
          addCyl(faces, hw * 0.15 + spread * 0.65, 22, towerZ + k * fzStep, Math.min(20, w * 0.1), h * 0.56, 12, filterWhite, { stroke: "rgba(24,24,27,0.24)" });
        });

        // 24V Diaphragm booster pump isolated on base next to controller
        addBox(faces, -hw * 0.22, -hh + t + 28 - spread * 0.35, towerZ, w * 0.36, 42, Math.min(90, towerD * 0.65), charcoal, { stroke: "rgba(24,24,27,0.4)" });

        // Solid top hood overhanging front dispense alcove + flush OLED strip + rotary dial
        addBox(faces, 0, hh - headH / 2 + spread * 0.55, (towerZ - towerD / 2 + hd) / 2, w, headH, d - rearTankD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.18)" });
        addBox(faces, -14, hh - headH * 0.42 + spread * 0.55, hd + 1, w * 0.54, 18, 4, charcoal);
        addCyl(faces, hw - 34, hh - headH * 0.42 + spread * 0.55, hd + 6, 13, 12, 16, alumDial, { stroke: "rgba(24,24,27,0.35)" });

        // Curved 316L brushed stainless overhead dispense spout
        addBox(faces, 0, hh - headH - 12 + spread * 0.35, alcoveZ - 10, 14, 14, alcoveD * 0.55, alumDial, { stroke: "rgba(24,24,27,0.35)" });
        addCyl(faces, 0, hh - headH - 28 + spread * 0.35, alcoveZ + 8, 7, 28, 10, alumDial, { stroke: "rgba(24,24,27,0.35)" });

        // Brushed stainless drip tray + crystal-clear removable borosilicate glass carafe
        addBox(faces, 0, -hh + t + 6 - spread * 0.35, alcoveZ + spread * 0.9, w - 24, 10, alcoveD - 14, alumDial, { stroke: "rgba(24,24,27,0.3)" });
        const carafeR = Math.min(w * 0.31, alcoveD * 0.38);
        const carafeH = h - headH - 84;
        const carafeY = -hh + t + 12 + carafeH / 2;
        addCyl(faces, 0, carafeY, alcoveZ + spread * 1.15, carafeR, carafeH, 16, glassTint, { alpha: 0.48, stroke: "rgba(24,24,27,0.28)" });
        addCyl(faces, 0, carafeY + carafeH / 2 + 4, alcoveZ + spread * 1.15, carafeR * 0.88, 8, 16, alumDial, { stroke: "rgba(24,24,27,0.3)" });
      } else if (isRotaryDry) {
        // Precision Rotary Grinder Architecture — matches single-source-of-truth geometry.py & studio concept 1:1
        const brass = [196, 162, 96];
        const darkMetal = [68, 70, 76];
        const steel = [198, 202, 208];
        const tilt = (15 * Math.PI) / 180;
        const baseH = Math.max(36, Math.min(48, h * 0.145));
        const barrelR = Math.min(w * 0.43, 52);
        const barrelLen = d * 0.66;
        const barrelY = -hh + baseH + (h - baseH) * 0.56;
        const barrelZ = -d * 0.04;

        // Weighted matte charcoal pedestal base + flush OLED screen + knurled rotary dial on front face
        addBox(faces, 0, -hh + baseH / 2, 0, w, baseH, d, darkMetal, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.22)", spec: 0.14 });
        addBox(faces, -w * 0.16, -hh + baseH * 0.5, hd + 1, w * 0.36, 13, 3, [22, 24, 28], { spec: 0.25 });
        addOrientedCyl(faces, w * 0.22, -hh + baseH * 0.5, hd + 6, 10, 12, 20, slate, { axis: "z", spec: 0.22 });

        // Forward-angled monolithic riser column connecting base to tilted barrel
        const riserH = (barrelY - (-hh + baseH)) * 1.04;
        addBox(faces, 0, -hh + baseH + riserH * 0.46, -d * 0.06, w * 0.54, riserH, d * 0.22, darkMetal, { alpha: shellAlpha, tiltX: -tilt, spec: 0.14 });

        // 15-degree forward-tilted smooth cylindrical anodized aluminum barrel (28 segments)
        addOrientedCyl(faces, 0, barrelY, barrelZ, barrelR, barrelLen, 28, darkMetal, { axis: "z", tiltX: tilt, alpha: shellAlpha, spec: 0.22 });

        // Internal rear NEMA 34 brushless motor + 14-to-15mm disc coupler (visible in X-Ray / Exploded 3D)
        if (xray || explodeCurrent > 0.05) {
          const rearOff = -(barrelLen * 0.48 + spread * 0.95);
          addBox(faces, 0, barrelY + Math.sin(tilt) * rearOff, barrelZ + Math.cos(tilt) * rearOff, barrelR * 1.35, barrelR * 1.35, d * 0.34, charcoal, { tiltX: tilt, stroke: "rgba(24,24,27,0.4)" });
          const cplOff = -barrelLen * 0.06 - spread * 0.35;
          addOrientedCyl(faces, 0, barrelY + Math.sin(tilt) * cplOff, barrelZ + Math.cos(tilt) * cplOff, 16, 28, 18, steel, { axis: "z", tiltX: tilt, spec: 0.3 });
          const burrOff = barrelLen * 0.34 + spread * 0.42;
          addOrientedCyl(faces, 0, barrelY + Math.sin(tilt) * burrOff, barrelZ + Math.cos(tilt) * burrOff, 32, 16, 24, steel, { axis: "z", tiltX: tilt, spec: 0.35 });
        }

        // Round knurled brushed brass micrometer collar ring + recessed charcoal front cap (15-deg coaxial)
        const collarOff = barrelLen * 0.5 + 11 + spread * 0.85;
        const collarY = barrelY + Math.sin(tilt) * collarOff;
        const collarZ = barrelZ + Math.cos(tilt) * collarOff;
        addOrientedCyl(faces, 0, collarY, collarZ, barrelR * 1.06, 22, 28, brass, { axis: "z", tiltX: tilt, spec: 0.34 });
        const capOff = collarOff + 11.5;
        addOrientedCyl(faces, 0, barrelY + Math.sin(tilt) * capOff, barrelZ + Math.cos(tilt) * capOff, barrelR * 0.86, 3, 28, [82, 84, 90], { axis: "z", tiltX: tilt, spec: 0.16 });

        // Top cylindrical single-dose bean hopper + stepped flat lid (lifts cleanly in Exploded 3D)
        const hopperZ = barrelZ + barrelLen * 0.14;
        const hopperY = barrelY + barrelR * 1.08 + 18 + spread * 0.65;
        addOrientedCyl(faces, 0, hopperY, hopperZ, barrelR * 0.62, 48, 24, darkMetal, { axis: "y", alpha: shellAlpha, spec: 0.2 });
        addOrientedCyl(faces, 0, hopperY + 26 + spread * 0.45, hopperZ, barrelR * 0.64, 7, 24, slate, { axis: "y", spec: 0.22 });

        // Angled brushed 316L stainless cylindrical exit spout emerging under front burr collar
        const spoutOff = barrelLen * 0.36 + spread * 0.4;
        const spoutY = barrelY + Math.sin(tilt) * spoutOff - barrelR * 0.96;
        const spoutZ = barrelZ + Math.cos(tilt) * spoutOff;
        addOrientedCyl(faces, 0, spoutY, spoutZ, 10.5, 42, 20, steel, { axis: "y", tiltX: tilt, spec: 0.38 });

        // Recessed circular locating ring + 58mm cylindrical machined dosing cup on front base deck
        const cupZ = d * 0.25 + spread * 0.75;
        const cupR = Math.min(w * 0.28, 30);
        const cupH = Math.max(62, Math.min(92, (spoutY - 26) - (-hh + baseH)));
        addOrientedCyl(faces, 0, -hh + baseH + 3, d * 0.25, cupR * 1.15, 6, 24, slate, { axis: "y", spec: 0.18 });
        addOrientedCyl(faces, 0, -hh + baseH + cupH / 2 + 2, cupZ, cupR, cupH, 24, darkMetal, { axis: "y", spec: 0.22 });
      } else {
        // Back panel
        addBox(faces, 0, 0, -hd + t / 2 - spread * 0.85, w, h, t, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.18)" });

        // Left & Right side structural walls (+ vertical louver slats & filters when present)
        [-1, 1].forEach((side) => {
          const sx = side * (hw - t / 2 + spread * 0.72);
          const borderH = 34, borderD = 32;
          addBox(faces, sx, hh - borderH / 2, 0, t, borderH, d, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.15)" });
          addBox(faces, sx, -hh + borderH / 2, 0, t, borderH, d, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.15)" });
          addBox(faces, sx, 0, -hd + borderD / 2, t, h - borderH * 2, borderD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.15)" });
          addBox(faces, sx, 0, hd - borderD / 2, t, h - borderH * 2, borderD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.15)" });

          if (hasSidePanels) {
            const louverCount = 7;
            const spanD = d - borderD * 2 - 14;
            for (let i = 0; i < louverCount; i++) {
              const lz = -spanD / 2 + (i / (louverCount - 1)) * spanD;
              addBox(faces, sx, 0, lz, t * 0.85, h - borderH * 2, 10, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.14)" });
            }
            const fx = side * (hw - t - 22 + spread * 1.55);
            const fh = h - borderH * 2 - 12;
            const fd = d - borderD * 2 - 10;
            addBox(faces, fx, 0, 0, 32, fh, fd, charcoal, { stroke: "rgba(24,24,27,0.35)" });
            addBox(faces, fx + side * 4, 0, 0, 26, fh - 16, fd - 16, filterWhite, { stroke: "rgba(24,24,27,0.18)" });
          } else {
            addBox(faces, sx, 0, 0, t, h - borderH * 2, d - borderD * 2, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.15)" });
          }
        });

        // Front magnetic tool-free service door
        addBox(faces, 0, 0, hd - t / 2 + spread * 1.1, w - 12, h - 12, t, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.22)", strokeW: 0.9 });

        if (fanCount >= 2 && fanDia > 0) {
          // Open 4-rail top collar + recessed fan deck + slatted exhaust louver grille
          const frontStripD = (hd - (deckZ + deckD / 2));
          const backStripD = (hd + (deckZ - deckD / 2));
          const sideRailW = (w - deckW) / 2;
          addBox(faces, 0, topY, hd - frontStripD / 2, w, t, frontStripD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.16)" });
          addBox(faces, 0, topY, -hd + backStripD / 2, w, t, backStripD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.16)" });
          addBox(faces, -hw + sideRailW / 2, topY, deckZ, sideRailW, t, deckD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.16)" });
          addBox(faces, hw - sideRailW / 2, topY, deckZ, sideRailW, t, deckD, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.16)" });

          const bezelZ = hd - frontStripD * 0.5;
          addBox(faces, -24, topY + t / 2 + 1.5, bezelZ, w * 0.58, 3, Math.min(22, frontStripD * 0.55), charcoal);
          addCyl(faces, hw - 44, topY + t / 2 + 8, bezelZ, 15, 14, 16, alumDial, { stroke: "rgba(24,24,27,0.3)" });

          const fanY = hh - 10 + spread * 1.15;
          addBox(faces, 0, fanY - 8, deckZ, deckW - 4, 14, deckD - 4, charcoal, { alpha: xray ? 0.65 : 1 });

          let rows = 1;
          for (let r = 1; r <= Math.floor(Math.sqrt(fanCount)); r++) {
            if (fanCount % r === 0) rows = r;
          }
          const cols = fanCount / rows;
          const stepX = (deckW - 12) / cols;
          const stepZ = (deckD - 12) / rows;
          const hubR = Math.min(stepX, stepZ) * 0.22;
          for (let r = 0; r < rows; r++) {
            for (let c = 0; c < cols; c++) {
              const fx = -(deckW - 12) / 2 + (c + 0.5) * stepX;
              const fz = deckZ - (deckD - 12) / 2 + (r + 0.5) * stepZ;
              addCyl(faces, fx, fanY, fz, hubR * 1.85, 10, 14, slate);
              addCyl(faces, fx, fanY + 2, fz, hubR * 0.65, 12, 12, charcoal);
            }
          }

          const barCount = 9;
          for (let i = 0; i < barCount; i++) {
            const bz = deckZ - deckD / 2 + 8 + (i / (barCount - 1)) * (deckD - 16);
            addBox(faces, 0, grilleY, bz, deckW - 8, 4, 5, charcoal);
          }
          addBox(faces, -deckW / 2 + 4, grilleY, deckZ, 7, 5, deckD - 4, charcoal);
          addBox(faces, deckW / 2 - 4, grilleY, deckZ, 7, 5, deckD - 4, charcoal);
        } else {
          // Solid clean closed top plate + flush display strip & machined rotary dial
          addBox(faces, 0, topY, 0, w, t, d, stone, { alpha: shellAlpha, stroke: "rgba(24,24,27,0.18)" });
          addBox(faces, -20, topY + t / 2 + 1.5, hd - 34, w * 0.56, 3, 22, charcoal);
          addCyl(faces, hw - 44, topY + t / 2 + 8, hd - 34, 15, 14, 16, alumDial, { stroke: "rgba(24,24,27,0.3)" });
        }
      }

      // Subtle dashed IKEA guide lines when exploded
      if (explodeCurrent > 0.06) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "rgba(113,113,122,0.55)";
        ctx.lineWidth = 1.0;
        const guides = [
          [[0, hh, deckZ], [0, grilleY, deckZ]],
          [[-hw, 0, 0], [-hw - spread * 1.55, 0, 0]],
          [[hw, 0, 0], [hw + spread * 1.55, 0, 0]],
          [[0, 0, hd], [0, 0, hd + spread * 1.1]],
        ];
        guides.forEach(([p0, p1]) => {
          const r0 = rotPt(...p0), r1 = rotPt(...p1);
          ctx.beginPath();
          ctx.moveTo(cx + r0[0] * scale, cy - r0[1] * scale);
          ctx.lineTo(cx + r1[0] * scale, cy - r1[1] * scale);
          ctx.stroke();
        });
        ctx.restore();
      }

      // Project, back-face cull, Lambertian shade, and Z-sort all faces
      const lightDir = [0.42, 0.74, 0.52]; // Top-front-right studio key light
      const renderList = [];
      let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;

      for (const f of faces) {
        const rPts = f.pts.map(([x, y, z]) => rotPt(x, y, z));
        // Compute face normal in camera space
        const a = rPts[0], b = rPts[1], c = rPts[2];
        const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
        const vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
        const nx = uy * vz - uz * vy;
        const ny = uz * vx - ux * vz;
        const nz = ux * vy - uy * vx;
        const nLen = Math.hypot(nx, ny, nz) || 1;
        // Back-face culling for solid opaque faces (viewer looks from +Z)
        if (f.alpha >= 0.99 && nz < -0.02) continue;

        const nnx = nx / nLen, nny = ny / nLen, nnz = nz / nLen;
        const dot = Math.max(0, nnx * lightDir[0] + nny * lightDir[1] + nnz * lightDir[2]);
        const fillDot = Math.max(0, nnx * -0.5 + nny * 0.25 + nnz * 0.35);
        // Blinn-Phong soft metallic specular highlight (viewer at +Z)
        const hxL = lightDir[0], hyL = lightDir[1], hzL = lightDir[2] + 1.0;
        const hLen = Math.hypot(hxL, hyL, hzL) || 1;
        const specDot = Math.max(0, (nnx * hxL + nny * hyL + nnz * hzL) / hLen);
        const specAdd = Math.pow(specDot, 18) * (f.spec ?? 0.08) * 165;
        const shade = 0.56 + 0.44 * dot + 0.14 * fillDot;
        const proj = rPts.map(([x, y, z]) => {
          const sx = cx + x * scale, sy = cy - y * scale;
          if (sx < minX) minX = sx;
          if (sx > maxX) maxX = sx;
          if (sy < minY) minY = sy;
          if (sy > maxY) maxY = sy;
          return [sx, sy];
        });
        const zAvg = rPts.reduce((s, p) => s + p[2], 0) / rPts.length;
        renderList.push({
          proj,
          zAvg,
          alpha: f.alpha,
          fill: `rgba(${Math.min(255, Math.round(f.rgb[0] * shade + specAdd))},${Math.min(255, Math.round(f.rgb[1] * shade + specAdd))},${Math.min(255, Math.round(f.rgb[2] * shade + specAdd))},${f.alpha})`,
          stroke: f.stroke,
          strokeW: f.strokeW,
        });
      }

      renderList.sort((a, b) => a.zAvg - b.zAvg);
      for (const item of renderList) {
        ctx.beginPath();
        item.proj.forEach(([px, py], k) => (k === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py)));
        ctx.closePath();
        ctx.fillStyle = item.fill;
        ctx.fill();
        if (item.stroke) {
          ctx.strokeStyle = item.stroke;
          ctx.lineWidth = item.strokeW;
          ctx.stroke();
        }
      }

      // Live 3D Tubes, Power Wires, Signal Wires & Floating Part Labels (for universal primitive builds)
      if (PRIMS.length > 0 && showConnections && viewMode !== "mesh") {
        const modOrder = Array.from(new Set(PRIMS.map((p) => p.module_id || "M1")));
        const anchors = PRIMS.map((pr, idx) => {
          const mIdx = Math.max(0, modOrder.indexOf(pr.module_id || "M1"));
          const isBase = idx === 0 && /base|plate|board|frame|rail/i.test(pr.label || "");
          const liftY = isBase ? -spread * 0.45 : (mIdx * 0.55 + 0.35) * spread;
          const x = Number(pr.x_mm || 0);
          const y = Number(pr.y_mm || 0) + liftY;
          const z = Number(pr.z_mm || 0);
          const sy = Number(pr.sy_mm || 20);
          const codes = (String(pr.label || "").match(/\b[PC]\d{2}\b/gi) || []).map((c) => c.toUpperCase());
          const shortTag = codes.length
            ? codes.slice(0, 2).join("/")
            : (/pitcher|carafe/i.test(pr.label || "") ? "Pitcher" : clip(pr.label || "", 10));
          return { pr, idx, isBase, x, y, z, topY: y + sy / 2, botY: y - sy / 2, codes, shortTag };
        });

        const baseAnchor = anchors.find((a) => a.isBase);
        const deckY = baseAnchor ? baseAnchor.topY + 14 : -hh + 20;

        const matchAnchor = (nodeLabel) => {
          const txt = String(nodeLabel || "");
          const codes = (txt.match(/\b[PC]\d{2}\b/gi) || []).map((c) => c.toUpperCase());
          for (const c of codes) {
            const hit = anchors.find((a) => a.codes.includes(c));
            if (hit) return hit;
          }
          if (/pitcher|carafe|glass/i.test(txt)) return anchors.find((a) => /pitcher|carafe|glass/i.test(a.pr.label || ""));
          if (/pump/i.test(txt)) return anchors.find((a) => /pump/i.test(a.pr.label || ""));
          if (/valve|solenoid/i.test(txt)) return anchors.find((a) => /valve|solenoid/i.test(a.pr.label || ""));
          if (/membrane/i.test(txt)) return anchors.find((a) => /membrane|1812/i.test(a.pr.label || ""));
          if (/brick|supply|psu/i.test(txt)) return anchors.find((a) => /brick|supply|psu/i.test(a.pr.label || ""));
          return null;
        };

        const project3D = (pt) => {
          const r = rotPt(pt[0], pt[1], pt[2]);
          return [cx + r[0] * scale, cy - r[1] * scale];
        };

        const draw3DCurve = (p0, pMid, p1, stroke, width, dashed, isTube) => {
          const steps = 16;
          const pts2D = [];
          for (let i = 0; i <= steps; i++) {
            const t = i / steps;
            const omt = 1 - t;
            const px = omt * omt * p0[0] + 2 * omt * t * pMid[0] + t * t * p1[0];
            const py = omt * omt * p0[1] + 2 * omt * t * pMid[1] + t * t * p1[1];
            const pz = omt * omt * p0[2] + 2 * omt * t * pMid[2] + t * t * p1[2];
            pts2D.push(project3D([px, py, pz]));
          }
          ctx.save();
          ctx.lineCap = "round";
          ctx.lineJoin = "round";
          if (dashed) ctx.setLineDash([6, 4]);
          ctx.strokeStyle = stroke;
          ctx.lineWidth = width;
          ctx.beginPath();
          pts2D.forEach(([px, py], i) => (i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py)));
          ctx.stroke();
          if (isTube && !dashed) {
            ctx.setLineDash([]);
            ctx.strokeStyle = "rgba(255,255,255,0.48)";
            ctx.lineWidth = Math.max(1, width * 0.28);
            ctx.stroke();
          }
          // Midpoint directional arrow
          const midIdx = Math.floor(steps * 0.56);
          const a0 = pts2D[midIdx - 1], a1 = pts2D[midIdx];
          const ang = Math.atan2(a1[1] - a0[1], a1[0] - a0[0]);
          const head = isTube ? 7 : 5.5;
          ctx.setLineDash([]);
          ctx.fillStyle = stroke;
          ctx.beginPath();
          ctx.moveTo(a1[0], a1[1]);
          ctx.lineTo(a1[0] - head * Math.cos(ang - 0.45), a1[1] - head * Math.sin(ang - 0.45));
          ctx.lineTo(a1[0] - head * Math.cos(ang + 0.45), a1[1] - head * Math.sin(ang + 0.45));
          ctx.closePath();
          ctx.fill();
          ctx.restore();
        };

        // 1) Draw Electrical Power & Signal Wires cleanly along the lower bench plane
        const seenElec = new Set();
        ELEC_GRAPH.edges.forEach((e) => {
          const a = matchAnchor(ELEC_GRAPH.nodes.get(e.from));
          const b = matchAnchor(ELEC_GRAPH.nodes.get(e.to));
          if (!a || !b || a.idx === b.idx) return;
          const key = `${a.idx}->${b.idx}`;
          if (seenElec.has(key)) return;
          seenElec.add(key);
          const lbl = String(e.label || "");
          const fromTxt = String(ELEC_GRAPH.nodes.get(e.from) || "");
          const toTxt = String(ELEC_GRAPH.nodes.get(e.to) || "");
          const isPowerEdge = /\b(24v|12v|48v|5v\s*out|switched|twin wire|barrel|power\s*in|dc\s*bus)\b/i.test(lbl);
          const isSignal = !isPowerEdge && (
            /\b(gpio|pwm|control|signal|pin|i2c|spi|uart|sense|pulse|gate|feedback|fault)\b/i.test(lbl)
            || /\b(sensors?|probes?|tds|level|float|encoder|hall|optical|switch|button)\b/i.test(fromTxt)
            || (/\b(esp32|controller|mcu|stm32|arduino)\b/i.test(fromTxt) && /\b(mosfet|driver|relay|valve|solenoid|pump|fan|heater|led)\b/i.test(toTxt))
          );
          const p0 = [a.x, Math.max(deckY, a.botY + 12), a.z];
          const p1 = [b.x, Math.max(deckY, b.botY + 12), b.z];
          const pMid = [(p0[0] + p1[0]) / 2, deckY + (isSignal ? 22 : 8), (p0[2] + p1[2]) / 2 + 18];
          draw3DCurve(p0, pMid, p1, isSignal ? "#7c3aed" : "#dc2626", isSignal ? 2.0 : 2.6, isSignal, false);
        });

        // 2) Draw Fluid / Material Tubes arching smoothly between ports
        const seenMat = new Set();
        MAT_GRAPH.edges.forEach((e) => {
          const fromLbl = MAT_GRAPH.nodes.get(e.from) || "";
          const toLbl = MAT_GRAPH.nodes.get(e.to) || "";
          const a = matchAnchor(fromLbl);
          const b = matchAnchor(toLbl);
          if (!a || !b || a.idx === b.idx) return;
          const key = `${a.idx}->${b.idx}`;
          if (seenMat.has(key)) return;
          seenMat.add(key);
          const isWaste = /reject|waste|brine|drain|exhaust/i.test(e.label + " " + toLbl);
          const isClean = /clean|permeate|pure|cup|pitcher|carafe/i.test(e.label + " " + toLbl);
          const stroke = isWaste ? "#d97706" : (isClean ? "#16a34a" : "#0284c7");
          const aPortY = (a.pr.shape === "cylinder" && (a.pr.axis || "y") === "y") ? (isWaste ? a.botY + 24 : a.topY - 12) : a.y + 10;
          const bPortY = (b.pr.shape === "cylinder" && (b.pr.axis || "y") === "y") ? b.topY - 10 : b.y + 10;
          const p0 = [a.x, aPortY, a.z];
          const p1 = [b.x, bPortY, b.z];
          const archBoost = isWaste ? 16 : 38;
          const pMid = [(p0[0] + p1[0]) / 2, Math.max(p0[1], p1[1]) + archBoost, (p0[2] + p1[2]) / 2];
          draw3DCurve(p0, pMid, p1, stroke, 4.0, isWaste, true);
        });

        // 3) Draw crisp, deduplicated part-code badges in Exploded / X-Ray views (strictly below top toolbar)
        if (viewMode === "exploded" || viewMode === "xray") {
          ctx.save();
          ctx.font = "700 10px -apple-system, BlinkMacSystemFont, Inter, sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          const placedBadges = [];
          const seenTags = new Set();
          anchors.forEach((a) => {
            if (a.isBase) return;
            const txt = a.shortTag;
            if (!txt || seenTags.has(txt)) return;
            seenTags.add(txt);
            let [sx, sy] = project3D([a.x, a.topY + 10, a.z]);
            const tw = ctx.measureText(txt).width + 12;
            const th = 16;
            const minBadgeY = 58;
            const maxBadgeY = H - 22;
            sy = Math.max(minBadgeY, Math.min(maxBadgeY, sy));
            sx = Math.max(tw / 2 + 12, Math.min(W - tw / 2 - 12, sx));
            for (let tries = 0; tries < 6; tries++) {
              const hit = placedBadges.find((p) => Math.abs(sx - p.x) < (tw + p.w) / 2 + 5 && Math.abs(sy - p.y) < th + 4);
              if (!hit) break;
              if (sy + th + 5 <= maxBadgeY) {
                sy += th + 5;
              } else {
                sx = sx < W / 2 ? Math.max(tw / 2 + 12, sx - (tw + 8)) : Math.min(W - tw / 2 - 12, sx + (tw + 8));
              }
            }
            placedBadges.push({ x: sx, y: sy, w: tw });
            ctx.fillStyle = "rgba(24,24,27,0.88)";
            ctx.beginPath();
            ctx.roundRect(sx - tw / 2, sy - th / 2, tw, th, 8);
            ctx.fill();
            ctx.fillStyle = "#ffffff";
            ctx.fillText(txt, sx, sy + 0.5);
          });
          ctx.restore();
        }
      }

      // Clean non-overlapping outer dimension lines placed strictly outside silhouette
      if (explodeCurrent < 0.2 && isFinite(minX)) {
        ctx.save();
        ctx.strokeStyle = "#a1a1aa";
        ctx.fillStyle = "#52525b";
        ctx.lineWidth = 1;
        ctx.font = "600 11px -apple-system, BlinkMacSystemFont, Inter, sans-serif";

        // Height dimension cleanly to the left of the silhouette
        const hx = Math.max(58, minX - 24);
        ctx.beginPath();
        ctx.moveTo(hx, minY + 10);
        ctx.lineTo(hx, maxY - 10);
        ctx.moveTo(hx - 4, minY + 10);
        ctx.lineTo(hx + 4, minY + 10);
        ctx.moveTo(hx - 4, maxY - 10);
        ctx.lineTo(hx + 4, maxY - 10);
        ctx.stroke();
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        ctx.fillText(`${h} mm`, hx - 8, (minY + maxY) / 2);

        // Width & Depth cleanly below silhouette
        const by = Math.min(H - 18, maxY + 20);
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(`${w} mm wide × ${d} mm deep`, (minX + maxX) / 2, by);
        ctx.restore();
      }
    };

    const animateExplode = () => {
      const diff = explodeTarget - explodeCurrent;
      if (Math.abs(diff) < 0.01) {
        explodeCurrent = explodeTarget;
        draw3D();
        return;
      }
      explodeCurrent += diff * 0.16;
      draw3D();
      requestAnimationFrame(animateExplode);
    };

    const setViewerMode = (mode) => {
      viewMode = mode;
      document.querySelectorAll("#viewer-controls .view-pill").forEach((b) => {
        if (b.id !== "btn-connections") b.classList.remove("active");
      });
      const btn = document.getElementById("btn-" + mode);
      if (btn) btn.classList.add("active");
      if (mode === "illustrated" && ASSETS.exploded_render) {
        canvas.style.display = "none";
        explodedImg.src = ASSETS.exploded_render;
        explodedImg.classList.add("show");
        viewerCaption.textContent = "Exploded industrial-design assembly illustration · Switch to Studio 3D or Mesh to rotate interactively";
      } else if (mode === "mesh" && ASSETS.stl_mesh) {
        explodedImg.classList.remove("show");
        canvas.style.display = "block";
        explodeTarget = 0;
        explodeCurrent = 0;
        viewerCaption.textContent = "Drag to rotate · True parametric triangulated STL mesh (single source of truth) · Dimensions in millimeters";
        if (!loadedMeshFaces && !meshLoading) {
          meshLoading = true;
          fetch(ASSETS.stl_mesh)
            .then((r) => r.arrayBuffer())
            .then((buf) => {
              loadedMeshFaces = parseStlBuffer(buf);
              meshLoading = false;
              draw3D();
            })
            .catch(() => { meshLoading = false; });
        } else {
          draw3D();
        }
      } else {
        explodedImg.classList.remove("show");
        canvas.style.display = "block";
        explodeTarget = mode === "exploded" ? 1 : 0;
        viewerCaption.textContent = "Drag to rotate · Solid shaded industrial design preview · Dimensions in millimeters";
        animateExplode();
      }
    };

    document.getElementById("btn-studio").addEventListener("click", () => setViewerMode("studio"));
    document.getElementById("btn-exploded").addEventListener("click", () => setViewerMode("exploded"));
    document.getElementById("btn-xray").addEventListener("click", () => setViewerMode("xray"));

    if (PRIMS.length > 0) {
      const connBtn = document.getElementById("btn-connections");
      if (connBtn) {
        connBtn.style.display = "inline-block";
        connBtn.addEventListener("click", () => {
          showConnections = !showConnections;
          connBtn.classList.toggle("active", showConnections);
          connBtn.textContent = showConnections ? "Lines: ON" : "Lines: OFF";
          draw3D();
        });
      }
    }

    if (ASSETS.stl_mesh) {
      const meshBtn = document.getElementById("btn-mesh");
      meshBtn.style.display = "inline-block";
      meshBtn.addEventListener("click", () => setViewerMode("mesh"));
    }

    if (ASSETS.exploded_render) {
      const illusBtn = document.getElementById("btn-illustrated");
      illusBtn.style.display = "inline-block";
      illusBtn.addEventListener("click", () => setViewerMode("illustrated"));
      setViewerMode("illustrated");
    } else {
      draw3D();
    }

    let dragging = false, lastX = 0, lastY = 0;
    canvas.addEventListener("pointerdown", (e) => { dragging = true; lastX = e.clientX; lastY = e.clientY; });
    window.addEventListener("pointerup", () => { dragging = false; });
    window.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      yaw += (e.clientX - lastX) * 0.01;
      pitch = Math.max(-1.05, Math.min(1.05, pitch + (e.clientY - lastY) * 0.01));
      lastX = e.clientX;
      lastY = e.clientY;
      draw3D();
    });

    // Visual Panel Cut Sheet (or Open Bench Rig Module Layout for Rev 1 primitive builds)
    const legendEl = document.getElementById("viewer-legend");
    if (PRIMS.length > 0 && legendEl) {
      legendEl.style.display = "flex";
      const lineKey = `
        <div style="width:100%;display:flex;flex-wrap:wrap;justify-content:center;gap:10px 16px;padding-bottom:6px;margin-bottom:4px;border-bottom:1px solid var(--border);font-weight:600;">
          <span style="display:inline-flex;align-items:center;gap:5px;"><span style="width:18px;height:3px;background:#0284c7;display:inline-block;border-radius:2px;"></span>${esc(FLOW_LABELS.legFlow)}</span>
          <span style="display:inline-flex;align-items:center;gap:5px;"><span style="width:18px;height:3px;background:#16a34a;display:inline-block;border-radius:2px;"></span>${esc(FLOW_LABELS.legClean)}</span>
          <span style="display:inline-flex;align-items:center;gap:5px;"><span style="width:18px;height:0;border-top:2.5px dashed #d97706;display:inline-block;"></span>${esc(FLOW_LABELS.legWaste)}</span>
          <span style="display:inline-flex;align-items:center;gap:5px;"><span style="width:18px;height:2.5px;background:#dc2626;display:inline-block;border-radius:2px;"></span>Power wire</span>
          <span style="display:inline-flex;align-items:center;gap:5px;"><span style="width:18px;height:0;border-top:2px dashed #7c3aed;display:inline-block;"></span>Control signal wire</span>
        </div>
      `;
      legendEl.innerHTML = lineKey + PRIMS.map((pr) => `
        <span style="display:inline-flex;align-items:center;gap:6px;">
          <span style="width:10px;height:10px;border-radius:999px;background:${esc(pr.color_hex || "#52525b")};border:1px solid rgba(24,24,27,0.28);display:inline-block;"></span>
          <span>${esc(pr.label)}</span>
        </span>
      `).join("");
    }
    const cutGridEl = document.getElementById("cut-grid");
    if (isRev1Bench) {
      cutGridEl.innerHTML = PRIMS.slice(0, 8).map((pr, idx) => `
        <div class="cut-card">
          <div class="cut-head">
            <span class="letter-dot">${esc(pr.module_id || ("P" + (idx + 1)))}</span>
            <span class="cut-qty">${pr.shape === "cylinder" ? "Cyl" : "Box"}</span>
          </div>
          <div>
            <div class="cut-name">${esc(pr.label)}</div>
            <div class="cut-dim">${pr.shape === "cylinder" ? `Ø${pr.sx_mm} × ${pr.sy_mm} mm` : `${pr.sx_mm} × ${pr.sz_mm} × ${pr.sy_mm} mm`}</div>
            <div class="cut-note">Open bench mount @ (${pr.x_mm}, ${pr.y_mm}, ${pr.z_mm}) mm</div>
          </div>
        </div>
      `).join("");
    } else {
    const cutPanels = [
      {
        letter: "A",
        qty: "1×",
        name: "Top Plate",
        dim: `${enc.width_mm} × ${enc.depth_mm} mm`,
        note: fanCount >= 2 ? `${fanCount} circular openings (${fanDia} mm)` : (isWaterProduct ? "Closed top cover & control bezel" : "Top cover & control bezel"),
        svg: fanCount >= 2
          ? `<svg viewBox="0 0 120 64" width="100%" height="58"><rect x="10" y="6" width="100" height="52" rx="3" fill="#fafaf9" stroke="#18181b" stroke-width="1.4"/>${
              Array.from({ length: Math.min(fanCount, 6) }).map((_, i) => {
                const cols = fanCount >= 4 ? Math.ceil(fanCount / 2) : fanCount;
                const r = Math.floor(i / cols), c = i % cols;
                const cx = 10 + ((c + 0.5) * 100) / cols;
                const cy = fanCount >= 4 ? (r === 0 ? 20 : 44) : 32;
                return `<circle cx="${cx}" cy="${cy}" r="10" fill="#fff" stroke="#52525b" stroke-width="1.2"/>`;
              }).join("")
            }</svg>`
          : `<svg viewBox="0 0 120 64" width="100%" height="58"><rect x="10" y="6" width="100" height="52" rx="3" fill="#fafaf9" stroke="#18181b" stroke-width="1.4"/><rect x="36" y="20" width="48" height="24" rx="2" fill="#fff" stroke="#71717a" stroke-dasharray="3 2"/></svg>`,
      },
      {
        letter: "B",
        qty: "2×",
        name: "Side Panels",
        dim: `${enc.depth_mm} × ${enc.height_mm} mm`,
        note: hasSidePanels ? "Intake opening + seal flange" : "Structural side walls",
        svg: `<svg viewBox="0 0 120 64" width="100%" height="58"><rect x="26" y="4" width="68" height="56" rx="3" fill="#fafaf9" stroke="#18181b" stroke-width="1.4"/>${
          hasSidePanels ? `<rect x="34" y="12" width="52" height="40" rx="2" fill="#fff" stroke="#52525b" stroke-width="1.2" stroke-dasharray="4 3"/>` : ""
        }</svg>`,
      },
      {
        letter: "C",
        qty: "2×",
        name: "Front & Back",
        dim: `${enc.width_mm} × ${enc.height_mm} mm`,
        note: "Service door & rear power entry",
        svg: `<svg viewBox="0 0 120 64" width="100%" height="58"><rect x="20" y="4" width="80" height="56" rx="3" fill="#fafaf9" stroke="#18181b" stroke-width="1.4"/><circle cx="30" cy="14" r="2" fill="#18181b"/><circle cx="90" cy="14" r="2" fill="#18181b"/><circle cx="30" cy="50" r="2" fill="#18181b"/><circle cx="90" cy="50" r="2" fill="#18181b"/></svg>`,
      },
      {
        letter: "D",
        qty: "1×",
        name: "Base Plate",
        dim: `${enc.width_mm} × ${enc.depth_mm} mm`,
        note: "4 rubber feet + controller standoffs",
        svg: `<svg viewBox="0 0 120 64" width="100%" height="58"><rect x="10" y="6" width="100" height="52" rx="3" fill="#fafaf9" stroke="#18181b" stroke-width="1.4"/><rect x="44" y="20" width="32" height="24" rx="2" fill="#fff" stroke="#71717a" stroke-dasharray="3 2"/><circle cx="20" cy="15" r="2.2" fill="#18181b"/><circle cx="100" cy="15" r="2.2" fill="#18181b"/><circle cx="20" cy="49" r="2.2" fill="#18181b"/><circle cx="100" cy="49" r="2.2" fill="#18181b"/></svg>`,
      },
    ];
    document.getElementById("cut-grid").innerHTML = cutPanels.map((c) => `
      <div class="cut-card">
        <div class="cut-head">
          <span class="letter-dot">${c.letter}</span>
          <span class="cut-qty">${c.qty}</span>
        </div>
        ${c.svg}
        <div>
          <div class="cut-name">${esc(c.name)}</div>
          <div class="cut-dim">${esc(c.dim)}</div>
          <div class="cut-note">${esc(c.note)}</div>
        </div>
      </div>
    `).join("");
    }

    // STEP 2: IKEA Mechanical Assembly Illustration (Fans, Filters / Core Modules & Seals)
    if (fanCount >= 2 && hasSidePanels) {
      document.getElementById("mount-title").textContent = "Mount fans, filters & seals";
      document.getElementById("mount-sub").textContent =
        `Bolt the ${fanCount} fans onto the top plate, press perimeter foam seals around both intakes, and slide the side filters in.`;
      document.getElementById("mount-svg-wrap").innerHTML = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 310" width="100%" style="max-width:820px;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
          <!-- Upward clean airflow arrows -->
          <g stroke="#71717a" stroke-width="1.5" fill="none">
            <path d="M350 38V14M344 20l6-6 6 6"/>
            <path d="M410 38V14M404 20l6-6 6 6"/>
            <path d="M470 38V14M464 20l6-6 6 6"/>
          </g>
          <text x="500" y="28" font-size="11" font-weight="600" fill="#71717a">Clean airflow out</text>

          <!-- Top Fan Array dropping down into frame -->
          <rect x="305" y="48" width="210" height="32" rx="5" fill="#ffffff" stroke="#18181b" stroke-width="1.8"/>
          <circle cx="345" cy="64" r="10" fill="#fafaf9" stroke="#18181b" stroke-width="1.3"/>
          <circle cx="410" cy="64" r="10" fill="#fafaf9" stroke="#18181b" stroke-width="1.3"/>
          <circle cx="475" cy="64" r="10" fill="#fafaf9" stroke="#18181b" stroke-width="1.3"/>
          <!-- Downward bolt arrows -->
          <g stroke="#18181b" stroke-width="1.8" fill="none">
            <path d="M345 86v22M340 102l5 6 5-6"/>
            <path d="M475 86v22M470 102l5 6 5-6"/>
          </g>

          <!-- Callout 1 -->
          <circle cx="556" cy="64" r="12" fill="#18181b"/><text x="556" y="68" text-anchor="middle" font-size="11" font-weight="700" fill="#fff">1</text>
          <text x="576" y="68" font-size="12" font-weight="600" fill="#18181b">${fanCount}× ${fanDia} mm fans (bolt to top)</text>

          <!-- Main Enclosure Body -->
          <rect x="295" y="114" width="230" height="170" rx="6" fill="#ffffff" stroke="#18181b" stroke-width="2"/>
          <!-- Dashed inner perimeter gasket seals -->
          <line x1="305" y1="128" x2="305" y2="270" stroke="#18181b" stroke-width="2.5" stroke-dasharray="5 4"/>
          <line x1="515" y1="128" x2="515" y2="270" stroke="#18181b" stroke-width="2.5" stroke-dasharray="5 4"/>
          <!-- Internal controller board at base -->
          <rect x="360" y="246" width="100" height="26" rx="4" fill="#18181b"/>
          <text x="410" y="263" text-anchor="middle" font-size="10" font-weight="700" fill="#ffffff">CONTROLLER</text>
          <!-- Center air path hint -->
          <path d="M335 198h30M485 198h-30M410 198v-55M404 150l6-7 6 7" stroke="#a1a1aa" stroke-width="1.4" stroke-dasharray="4 3" fill="none"/>

          <!-- Left Filter Panel sliding in -->
          <rect x="148" y="132" width="44" height="134" rx="4" fill="#ffffff" stroke="#18181b" stroke-width="1.8"/>
          <path d="M158 132v134M170 132v134M182 132v134" stroke="#a1a1aa" stroke-width="1.1"/>
          <path d="M204 198h76M272 192l8 6-8 6" stroke="#18181b" stroke-width="2" fill="none"/>

          <!-- Right Filter Panel sliding in -->
          <rect x="628" y="132" width="44" height="134" rx="4" fill="#ffffff" stroke="#18181b" stroke-width="1.8"/>
          <path d="M638 132v134M650 132v134M662 132v134" stroke="#a1a1aa" stroke-width="1.1"/>
          <path d="M616 198h-76M548 192l-8 6 8 6" stroke="#18181b" stroke-width="2" fill="none"/>

          <!-- Callout 2 (Foam Seal) -->
          <circle cx="242" cy="144" r="12" fill="#18181b"/><text x="242" y="148" text-anchor="middle" font-size="11" font-weight="700" fill="#fff">2</text>
          <text x="150" y="114" font-size="12" font-weight="600" fill="#18181b">Press foam seal strips</text>
          <path d="M254 144h44" stroke="#71717a" stroke-width="1.2" stroke-dasharray="3 2"/>

          <!-- Callout 3 (Side Filters) -->
          <circle cx="650" cy="108" r="12" fill="#18181b"/><text x="650" y="112" text-anchor="middle" font-size="11" font-weight="700" fill="#fff">3</text>
          <text x="670" y="112" font-size="12" font-weight="600" fill="#18181b">Slide 2× filters snug</text>
        </svg>
      `;
      document.getElementById("mount-steps").innerHTML = [
        `Bolt all ${fanCount} fans onto the top plate with airflow arrows pointing upward.`,
        "Press continuous closed-cell foam gasket strips around both left and right intake flanges.",
        `Slide both ${filterItem ? clip(filterItem.item, 32) : "filter panels"} tightly against the seals and latch the service door.`,
      ].map((t, i) => `<div class="micro-step"><span class="micro-num">${i + 1}</span><span>${esc(t)}</span></div>`).join("");
    } else if (isWaterProduct) {
      document.getElementById("mount-title").textContent = "Plumb pump, filters & vessels";
      document.getElementById("mount-sub").textContent =
        "Isolate the booster pump on silicone mounts in the base, clip the vertical filters inside the side bay, and seat the overhead spout and rear tank.";
      document.getElementById("mount-svg-wrap").innerHTML = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 270" width="100%" style="max-width:820px;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
          <!-- Step 1: Rear Dual-Chamber Tank -->
          <rect x="34" y="42" width="124" height="176" rx="8" fill="#f4f4f2" stroke="#18181b" stroke-width="1.8"/>
          <line x1="96" y1="42" x2="96" y2="218" stroke="#18181b" stroke-width="1.4" stroke-dasharray="4 3"/>
          <text x="65" y="130" text-anchor="middle" font-size="10" font-weight="700" fill="#18181b">FRESH</text>
          <text x="127" y="130" text-anchor="middle" font-size="10" font-weight="600" fill="#71717a">REJECT</text>
          <circle cx="96" cy="24" r="11" fill="#18181b"/><text x="96" y="28" text-anchor="middle" font-size="10.5" font-weight="700" fill="#fff">1</text>
          <text x="96" y="242" text-anchor="middle" font-size="11.5" font-weight="600" fill="#18181b">Dual-chamber rear tank</text>

          <!-- Overhead siphon flow arrow -->
          <path d="M158 76h58M208 70l8 6-8 6" fill="none" stroke="#18181b" stroke-width="1.8"/>

          <!-- Step 2: Vertical 3-Cartridge Bay + Base Pump -->
          <rect x="224" y="42" width="290" height="176" rx="8" fill="#ffffff" stroke="#18181b" stroke-width="2"/>
          <!-- 3 vertical inline cartridges -->
          <rect x="252" y="58" width="38" height="92" rx="10" fill="#fafaf9" stroke="#18181b" stroke-width="1.5"/>
          <text x="271" y="108" text-anchor="middle" font-size="9" font-weight="700" fill="#18181b">PRE</text>
          <rect x="304" y="54" width="46" height="100" rx="12" fill="#fafaf9" stroke="#18181b" stroke-width="1.8"/>
          <text x="327" y="108" text-anchor="middle" font-size="9.5" font-weight="700" fill="#18181b">1812</text>
          <rect x="364" y="58" width="38" height="92" rx="10" fill="#fafaf9" stroke="#18181b" stroke-width="1.5"/>
          <text x="383" y="108" text-anchor="middle" font-size="9" font-weight="700" fill="#18181b">pH+</text>
          <!-- Base pump & isolated controller -->
          <rect x="248" y="170" width="108" height="34" rx="5" fill="#18181b"/>
          <text x="302" y="191" text-anchor="middle" font-size="10" font-weight="700" fill="#ffffff">24V PUMP</text>
          <rect x="380" y="170" width="112" height="34" rx="5" fill="#f0fdf4" stroke="#15803d" stroke-width="1.4"/>
          <text x="436" y="191" text-anchor="middle" font-size="10" font-weight="700" fill="#15803d">CONTROLLER</text>
          <circle cx="369" cy="24" r="11" fill="#18181b"/><text x="369" y="28" text-anchor="middle" font-size="10.5" font-weight="700" fill="#fff">2</text>
          <text x="369" y="242" text-anchor="middle" font-size="11.5" font-weight="600" fill="#18181b">Push-fit vertical filters &amp; damped base</text>

          <!-- Clean dispense spout arrow -->
          <path d="M514 86h90v26M598 104l6 8 6-8" fill="none" stroke="#18181b" stroke-width="2"/>

          <!-- Step 3: Free-standing Glass Carafe on Stainless Drip Tray -->
          <rect x="564" y="122" width="80" height="82" rx="10" fill="#ffffff" stroke="#18181b" stroke-width="1.8"/>
          <path d="M644 140h14a10 10 0 0 1 0 38h-14" fill="none" stroke="#18181b" stroke-width="1.8"/>
          <rect x="548" y="206" width="118" height="12" rx="4" fill="#e7e5e4" stroke="#18181b" stroke-width="1.4"/>
          <circle cx="604" cy="24" r="11" fill="#18181b"/><text x="604" y="28" text-anchor="middle" font-size="10.5" font-weight="700" fill="#fff">3</text>
          <text x="604" y="242" text-anchor="middle" font-size="11.5" font-weight="600" fill="#18181b">Glass carafe &amp; drip tray</text>
        </svg>
      `;
      document.getElementById("mount-steps").innerHTML = [
        "Mount the 24V booster pump on its four silicone isolation feet and place the controller board inside the dry base compartment.",
        "Clip the pre-filter, 1812 membrane vessel, and mineral cartridge vertically inside the side bay with quick-connect food-grade tubing.",
        "Seat the brushed stainless drip tray, free-standing glass carafe under the overhead spout, and dual-chamber rear tank.",
      ].map((t, i) => `<div class="micro-step"><span class="micro-num">${i + 1}</span><span>${esc(t)}</span></div>`).join("");
    } else {
      document.getElementById("mount-title").textContent = "Mount core modules & seals";
      document.getElementById("mount-sub").textContent = "Seat the main internal modules inside the frame and mount the controller on the base standoffs.";
      document.getElementById("mount-svg-wrap").innerHTML = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 240" width="100%" style="max-width:820px;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
          <rect x="280" y="48" width="260" height="164" rx="8" fill="#ffffff" stroke="#18181b" stroke-width="2"/>
          <rect x="320" y="72" width="180" height="58" rx="6" fill="#fafaf9" stroke="#18181b" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="410" y="105" text-anchor="middle" font-size="12" font-weight="600" fill="#18181b">Primary Mechanical Bay</text>
          <rect x="350" y="156" width="120" height="36" rx="5" fill="#18181b"/>
          <text x="410" y="178" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">CONTROLLER</text>
          <path d="M200 100h68M260 94l8 6-8 6" stroke="#18181b" stroke-width="2" fill="none"/>
          <text x="115" y="104" font-size="12" font-weight="600" fill="#18181b">Mount modules</text>
          <path d="M620 174h-68M560 168l-8 6 8 6" stroke="#18181b" stroke-width="2" fill="none"/>
          <text x="630" y="178" font-size="12" font-weight="600" fill="#18181b">Seat seals &amp; door</text>
        </svg>
      `;
      document.getElementById("mount-steps").innerHTML = [
        "Fasten the primary mechanical modules to their frame mounting flanges.",
        "Mount the controller board on insulated base standoffs clear of moving or wet parts.",
        "Seat perimeter sealing gaskets before closing the outer access panel.",
      ].map((t, i) => `<div class="micro-step"><span class="micro-num">${i + 1}</span><span>${esc(t)}</span></div>`).join("");
    }

    // STEP 3: IKEA Illustrated Wiring Diagram
    const wRows = BF.wiring_rows || [];
    const powerItems = wRows.filter((r) => /input/i.test(r.power_rail) || /power|adapter|psu/i.test(r.component));
    const ctrlItems = wRows.filter((r) => !powerItems.includes(r) && /controller|microcontroller|esp32|board|pcba/i.test(r.component + " " + r.signal_interface));
    const loadItems = wRows.filter((r) => !powerItems.includes(r) && !ctrlItems.includes(r));
    const rightCount = Math.max(loadItems.length, 1);
    const svgH = Math.max(210, rightCount * 62 + 36);
    const midY = svgH / 2;

    const rightBoxes = loadItems.map((it, idx) => {
      const y = 20 + idx * 60;
      const isPowerLoad = /fan|pump|valve|motor|uv/i.test(it.component);
      const label = esc(clip(it.component, 30));
      const rail = esc(clip(it.power_rail, 32));
      return `
        <line x1="472" y1="${midY}" x2="548" y2="${y + 24}" stroke="#18181b" stroke-width="${isPowerLoad ? "1.8" : "1.4"}" ${isPowerLoad ? "" : 'stroke-dasharray="5 4"'} />
        <circle cx="516" cy="${(midY + y + 24) / 2}" r="9" fill="#ffffff" stroke="#18181b" stroke-width="1.3"/>
        <text x="516" y="${(midY + y + 24) / 2 + 3.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#18181b">${idx + 1}</text>
        <rect x="550" y="${y}" width="268" height="48" rx="8" fill="#ffffff" stroke="#18181b" stroke-width="1.4"/>
        <text x="564" y="${y + 20}" font-size="11.5" font-weight="700" fill="#18181b">${label}</text>
        <text x="564" y="${y + 36}" font-size="10" fill="#71717a">${rail}</text>
      `;
    }).join("");

    const pwrLabel = esc(clip(powerItems[0]?.component || "External Power Supply", 24));
    const ctrlLabel = esc(clip(ctrlItems[0]?.component || "Main Controller Board", 22));
    document.getElementById("wiring-svg-wrap").innerHTML = `
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 834 ${svgH}" width="100%" style="max-width:834px;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
        <rect x="16" y="${midY - 34}" width="194" height="68" rx="9" fill="#ffffff" stroke="#18181b" stroke-width="1.8"/>
        <text x="30" y="${midY - 9}" font-size="10" font-weight="700" fill="#71717a">POWER INPUT</text>
        <text x="30" y="${midY + 11}" font-size="11.5" font-weight="700" fill="#18181b">${pwrLabel}</text>
        <text x="30" y="${midY + 25}" font-size="9.5" fill="#71717a">Plug in last</text>

        <line x1="210" y1="${midY}" x2="268" y2="${midY}" stroke="#18181b" stroke-width="2.4"/>

        <rect x="270" y="${midY - 40}" width="202" height="80" rx="10" fill="#18181b"/>
        <text x="286" y="${midY - 12}" font-size="10" font-weight="700" fill="#a1a1aa">CENTRAL CONTROLLER</text>
        <text x="286" y="${midY + 9}" font-size="12.5" font-weight="700" fill="#ffffff">${ctrlLabel}</text>
        <text x="286" y="${midY + 27}" font-size="10" fill="#d4d4d8">Power, speed &amp; safety</text>

        ${rightBoxes}
      </svg>
    `;

    document.getElementById("wiring-table").innerHTML = `
      <thead><tr><th>Component</th><th>Power Rail</th><th>Pin</th><th>Signal Connection</th><th>Notes</th></tr></thead>
      <tbody>
        ${wRows.map((r) => `
          <tr>
            <td><strong>${esc(r.component)}</strong></td>
            <td>${esc(r.power_rail)}</td>
            <td style="white-space:nowrap;font-weight:600;">${esc(r.pin || "—")}</td>
            <td>${esc(r.signal_interface)}</td>
            <td style="color:var(--muted);">${esc(r.notes)}</td>
          </tr>
        `).join("")}
      </tbody>
    `;

    // STEP 4: IKEA 3-Panel Storyboard SVG (Connect -> Upload -> Test Safety)
    document.getElementById("program-svg-wrap").innerHTML = `
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 176" width="100%" style="max-width:820px;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
        <!-- Panel 4a -->
        <rect x="14" y="14" width="234" height="148" rx="10" fill="#ffffff" stroke="#18181b" stroke-width="1.5"/>
        <circle cx="36" cy="36" r="12" fill="#18181b"/><text x="36" y="40" text-anchor="middle" font-size="10" font-weight="700" fill="#fff">4a</text>
        <!-- Laptop icon -->
        <rect x="44" y="64" width="56" height="36" rx="3" fill="#fafaf9" stroke="#18181b" stroke-width="1.6"/>
        <line x1="36" y1="104" x2="108" y2="104" stroke="#18181b" stroke-width="2.2"/>
        <!-- Cable -->
        <path d="M108 88h50" stroke="#18181b" stroke-width="2" stroke-dasharray="4 3"/>
        <path d="M150 83l8 5-8 5" fill="none" stroke="#18181b" stroke-width="1.8"/>
        <!-- Board icon -->
        <rect x="166" y="68" width="52" height="38" rx="4" fill="#18181b"/>
        <text x="192" y="91" text-anchor="middle" font-size="9" font-weight="700" fill="#fff">BOARD</text>
        <text x="131" y="140" text-anchor="middle" font-size="11.5" font-weight="600" fill="#18181b">1. Plug board into computer</text>

        <!-- Arrow 1->2 -->
        <path d="M258 88h26M277 82l8 6-8 6" fill="none" stroke="#18181b" stroke-width="1.8"/>

        <!-- Panel 4b -->
        <rect x="293" y="14" width="234" height="148" rx="10" fill="#ffffff" stroke="#18181b" stroke-width="1.5"/>
        <circle cx="315" cy="36" r="12" fill="#18181b"/><text x="315" y="40" text-anchor="middle" font-size="10" font-weight="700" fill="#fff">4b</text>
        <circle cx="410" cy="82" r="26" fill="#fafaf9" stroke="#18181b" stroke-width="1.8"/>
        <path d="M410 95V70M400 79l10-10 10 10" fill="none" stroke="#18181b" stroke-width="2.2"/>
        <text x="410" y="140" text-anchor="middle" font-size="11.5" font-weight="600" fill="#18181b">2. Agent uploads program</text>

        <!-- Arrow 2->3 -->
        <path d="M537 88h26M556 82l8 6-8 6" fill="none" stroke="#18181b" stroke-width="1.8"/>

        <!-- Panel 4c -->
        <rect x="572" y="14" width="234" height="148" rx="10" fill="#ffffff" stroke="#18181b" stroke-width="1.5"/>
        <circle cx="594" cy="36" r="12" fill="#18181b"/><text x="594" y="40" text-anchor="middle" font-size="10" font-weight="700" fill="#fff">4c</text>
        <!-- Power icon -->
        <circle cx="654" cy="82" r="22" fill="#fafaf9" stroke="#18181b" stroke-width="1.8"/>
        <path d="M654 68v14" stroke="#18181b" stroke-width="2.2"/>
        <!-- Safety shutoff icon -->
        <circle cx="726" cy="82" r="22" fill="#f0fdf4" stroke="#15803d" stroke-width="1.8"/>
        <path d="M717 82l6 6 12-13" fill="none" stroke="#15803d" stroke-width="2.2"/>
        <text x="689" y="140" text-anchor="middle" font-size="11.5" font-weight="600" fill="#18181b">3. Start &amp; test safety shutoff</text>
      </svg>
    `;

    const fwSteps = (P.firmware_state_machine && P.firmware_state_machine.length)
      ? P.firmware_state_machine.slice(0, 3)
      : ["Power on and confirm safety switches are clear.", "Press start to run automatic speed control.", "Open the service door to confirm power cuts immediately."];
    document.getElementById("firmware-micro-steps").innerHTML = fwSteps
      .map((s, i) => `<div class="micro-step"><span class="micro-num">${i + 1}</span><span>${esc(s)}</span></div>`)
      .join("");

    // STEP 5: Interactive Desk Verification Checklist
    const vTests = P.validation_tests || [];
    const updateVerifyCount = () => {
      const done = document.querySelectorAll(".verify-card.checked").length;
      document.getElementById("verify-sub").textContent =
        `${done} of ${vTests.length} bench checks confirmed on your desk.`;
    };
    document.getElementById("verify-grid").innerHTML = vTests.map((t, i) => `
      <div class="verify-card" data-vidx="${i}" role="checkbox" aria-checked="false" tabindex="0">
        <span class="chk-box">✓</span>
        <div>
          <div class="verify-name">${esc(t.name)}</div>
          <div class="verify-target">${esc(t.pass_criteria)}</div>
          <div class="verify-method">${esc(t.test_method)}</div>
        </div>
      </div>
    `).join("");
    document.querySelectorAll(".verify-card").forEach((card) => {
      const toggle = () => {
        card.classList.toggle("checked");
        card.setAttribute("aria-checked", card.classList.contains("checked") ? "true" : "false");
        updateVerifyCount();
      };
      card.addEventListener("click", toggle);
      card.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
    });
    updateVerifyCount();

    // SECONDARY TAB: ENGINEERING PROOF (clean, concise audit trail)
    const sanityIssues = (ps.issues || []).map((i) =>
      `<li><strong>${esc(i.severity)} (${esc(i.component || i.check || "Check")}):</strong> ${esc(i.message || i.detail || "")}</li>`
    ).join("");
    const physLimits = (P.physics_limits || []).map((l) => `<li>${esc(l)}</li>`).join("");
    const cv = A.code_verification || null;
    const ue = ps.universal_engineering || null;
    const et = ue ? (ue.electrical_and_thermal || {}) : {};
    const tr = ue ? (ue.electrical_transients || {}) : {};
    const pt = ue ? (ue.packing_and_tolerances || {}) : {};
    const pc = ue ? (ue.primitive_collisions || {}) : {};
    const ss = ue ? (ue.static_stability || {}) : {};
    const sm = ue ? (ue.structural_mechanics || {}) : {};
    const fl = ue ? (ue.fluid_and_pressure || {}) : {};
    const vb = ue ? (ue.vibration_and_resonance || {}) : {};
    const ms = ue ? (ue.material_and_safety || {}) : {};
    const ac = ue ? (ue.acoustics || {}) : {};
    const er = ue ? (ue.ergonomics_and_safety || {}) : {};
    const rl = ue ? (ue.reliability_and_aging || {}) : {};
    const ct = ue ? (ue.control_and_failsafes || {}) : {};
    const iso = ue ? (ue.isolation_and_emc || {}) : {};
    const mainsLabel = iso.mains_architecture === "external_low_voltage_brick"
      ? "External low-voltage brick"
      : iso.mains_architecture === "battery_powered"
      ? "Battery powered"
      : iso.mains_architecture === "internal_mains_ac"
      ? (iso.mains_protection_present ? "Protected internal mains" : "Unprotected internal mains")
      : "Low-voltage supply";
    const uniMetricsHtml = ue ? `
      <div class="col-label" style="margin-top:14px;">Universal Physics, Math, Geometry &amp; Science Laws (${ue.laws_evaluated || 19} enforced)</div>
      <div class="trust-row" style="margin-top:6px;">
        ${et.estimated_bus_current_a > 0 ? `<span class="pill">Ohm's law: ${et.estimated_bus_current_a} A · min wire ${esc(et.recommended_min_wire_gauge || "")}</span>` : ""}
        ${tr.voltage_drop_pct > 0 ? `<span class="pill ${tr.voltage_drop_pct > 3 ? "pill-amber" : "pill-green"}">Wire voltage drop: ${tr.voltage_drop_pct}% (${tr.two_way_voltage_drop_v} V)</span>` : ""}
        ${et.estimated_temp_rise_c > 0 ? `<span class="pill ${et.estimated_temp_rise_c > 28 ? "pill-amber" : "pill-green"}">Thermal rise: +${et.estimated_temp_rise_c} °C</span>` : ""}
        ${rl.arrhenius_life_multiplier != null ? `<span class="pill ${rl.arrhenius_life_multiplier < 0.15 ? "pill-amber" : "pill-green"}">Thermal aging life: ${rl.arrhenius_life_multiplier}× baseline</span>` : ""}
        ${pc.primitives_checked > 0 ? `<span class="pill ${pc.collision_count > 0 ? "pill-red" : "pill-green"}">3D collisions: ${pc.collision_count} (${pc.primitives_checked} solids)</span>` : ""}
        ${ss.checked ? `<span class="pill ${ss.min_tipping_angle_deg < 15 ? "pill-amber" : "pill-green"}">Tipping margin: ${ss.min_tipping_angle_deg}° (balance height ${ss.cg_height_above_floor_mm} mm)</span>` : ""}
        ${sm.plate_thickness_mm > 0 ? `<span class="pill ${sm.bending_safety_factor < 2 ? "pill-red" : "pill-green"}">Base sag: ${sm.deflection_mm} mm (${sm.bending_safety_factor}× margin)</span>` : ""}
        ${fl.tube_velocity_m_s > 0 ? `<span class="pill ${fl.tube_velocity_m_s > 3 ? "pill-amber" : "pill-green"}">Tube flow velocity: ${fl.tube_velocity_m_s} m/s</span>` : ""}
        ${ac.combined_dba != null ? `<span class="pill ${ac.combined_dba > 65 ? "pill-amber" : "pill-green"}">Combined sound: ${ac.combined_dba} dBA</span>` : ""}
        ${er.max_removable_lift_kg != null ? `<span class="pill ${er.max_removable_lift_kg > 4.5 ? "pill-amber" : "pill-green"}">Filled tank lift: ${er.max_removable_lift_kg} kg</span>` : ""}
        ${tr.estimated_runtime_min != null ? `<span class="pill">Battery runtime: ~${tr.estimated_runtime_min} min (${tr.battery_c_rate || "—"}C)</span>` : ""}
        ${vb.isolation_ratio != null ? `<span class="pill">Vibration isolation: ${vb.isolation_ratio}×</span>` : ""}
        ${ms.min_wet_dry_horizontal_mm != null ? `<span class="pill ${ms.min_wet_dry_horizontal_mm < 5 ? "pill-amber" : "pill-green"}">Wet/dry gap: ${ms.min_wet_dry_horizontal_mm} mm</span>` : ""}
        ${ct.has_controller && ct.has_active_actuator ? `<span class="pill ${ct.failsafe_state_present ? "pill-green" : "pill-amber"}">Fail-safe cutoff: ${ct.failsafe_state_present ? "Present" : "Missing"}</span>` : ""}
        ${iso.mains_architecture ? `<span class="pill ${iso.internal_mains_detected && !iso.mains_protection_present ? "pill-amber" : "pill-green"}">Power isolation: ${esc(mainsLabel)}</span>` : ""}
        ${pt.internal_volume_liters > 0 ? `<span class="pill">Internal volume: ${pt.internal_volume_liters} L</span>` : ""}
        ${(ue.interface_contracts || []).length ? `<span class="pill">Interface contracts: ${ue.interface_contracts.length}</span>` : ""}
        ${(pt.tolerance_chains || []).length ? `<span class="pill">Tolerance stack-ups: ${pt.tolerance_chains.length}</span>` : ""}
      </div>
    ` : "";
    const codeVerifHtml = cv ? `
      <div class="col-label" style="margin-top:14px;">Generated Code &amp; Interface Verification</div>
      <div class="trust-row" style="margin-top:6px;">
        <span class="pill ${cv.cad_script?.passed ? "pill-green" : "pill-red"}">
          <span class="dot"></span>Enclosure script: ${cv.cad_script?.passed ? "Verified" : "Error"} (${esc(cv.cad_script?.mode || "ast")})
        </span>
        <span class="pill ${cv.firmware_cpp?.passed ? "pill-green" : "pill-red"}">
          <span class="dot"></span>Controller code: ${cv.firmware_cpp?.passed ? "Compiled cleanly" : "Compile error"}${cv.firmware_cpp?.compiler ? " via " + esc(cv.firmware_cpp.compiler) : ""}
        </span>
      </div>
    ` : "";
    const ii = A.idiot_index || {};
    const idiotHtml = (ii.hardware_idiot_index != null || ii.consumable_idiot_index != null) ? `
      <div class="col-label" style="margin-top:14px;">First-Principles Raw Material Floor (Idiot Index)</div>
      <div class="trust-row" style="margin-top:6px;">
        ${ii.hardware_raw_material_floor_usd != null ? `<span class="pill">Raw-atom floor: ${usd2(ii.hardware_raw_material_floor_usd)}</span>` : ""}
        ${ii.hardware_idiot_index != null ? `<span class="pill">Hardware ratio: ${Number(ii.hardware_idiot_index).toFixed(1)}× retail/raw</span>` : ""}
        ${ii.consumable_idiot_index != null ? `<span class="pill pill-amber">Consumable ratio: ${Number(ii.consumable_idiot_index).toFixed(1)}× retail/raw</span>` : ""}
      </div>
      ${ii.hardware_interpretation ? `<p class="proof-body" style="margin-top:6px;">${esc(ii.hardware_interpretation)}${ii.consumable_note ? " " + esc(ii.consumable_note) : ""}</p>` : ""}
    ` : "";

    const icdRows = (P.interface_contracts || []).map((ic) => {
      const sf = ic.operating_value > 0 && ic.max_rating > 0 ? (ic.max_rating / ic.operating_value).toFixed(2) + "×" : "—";
      return `<li><strong>${esc(ic.interface_id)} (${esc(ic.source_part)} → ${esc(ic.target_part)}, ${esc(ic.domain)}):</strong> ${esc(ic.operating_value)} / ${esc(ic.max_rating)} ${esc(ic.unit)} (SF ${sf}, min ${esc(ic.safety_factor_min)}×) — ${esc(ic.notes || ic.source_spec)}</li>`;
    }).join("");
    const tolRows = (P.tolerance_chains || []).map((tc) => {
      const tols = tc.feature_tolerances_mm || [];
      const wc = tols.reduce((s, v) => s + Math.abs(Number(v)), 0);
      const rss = Math.sqrt(tols.reduce((s, v) => s + Number(v) * Number(v), 0));
      return `<li><strong>${esc(tc.name)}:</strong> RSS ±${rss.toFixed(3)} mm · Worst-case ±${wc.toFixed(3)} mm (limit ±${Number(tc.max_allowable_mm).toFixed(2)} mm)${tc.notes ? " — " + esc(tc.notes) : ""}</li>`;
    }).join("");
    const fmeaRows = (P.fmea_items || []).map((f) => {
      const rpn = Number(f.severity || 0) * Number(f.occurrence || 0) * Number(f.detection || 0);
      return `<li><strong>${esc(f.failure_mode)}</strong> (S=${f.severity}, O=${f.occurrence}, D=${f.detection}, RPN=${rpn}): Safeguard — ${esc(f.hardware_safeguard || "None logged")}${f.verification_test ? ` · Verified by: ${esc(f.verification_test)}` : ""}</li>`;
    }).join("");

    document.getElementById("proof-sanity").innerHTML = `
      <div class="proof-top">
        <div class="proof-title">Universal Engineering Laws, Interface Mating &amp; Code Verification</div>
        <span class="pill ${physOk && (!cv || cv.passed) ? "pill-green" : (ps.passed && (!cv || cv.passed)) ? "pill-amber" : "pill-red"}">
          <span class="dot"></span>${physOk && (!cv || cv.passed) ? "All checks passed" : ps.passed ? ps.warning_count + " warning" : ps.error_count + " error"}
        </span>
      </div>
      ${sanityIssues
        ? `<ul class="plain-list" style="margin-bottom:10px;">${sanityIssues}</ul>`
        : `<p class="proof-body" style="margin-bottom:10px;">All declared components fit inside the ${enc.width_mm} × ${enc.depth_mm} × ${enc.height_mm} mm frame, obey electrical/thermal/mechanical conservation laws, and cross-reference cleanly across assembly modules.</p>`}
      ${uniMetricsHtml}
      ${codeVerifHtml}
      ${idiotHtml}
      ${icdRows ? `<div class="col-label" style="margin-top:14px;">Interface Control Document (ICD) Margins</div><ul class="plain-list">${icdRows}</ul>` : ""}
      ${tolRows ? `<div class="col-label" style="margin-top:14px;">1D Dimensional Tolerance Stack-Ups (RSS)</div><ul class="plain-list">${tolRows}</ul>` : ""}
      ${fmeaRows ? `<div class="col-label" style="margin-top:14px;">FMEA Hazard &amp; Safeguard Matrix</div><ul class="plain-list">${fmeaRows}</ul>` : ""}
      ${physLimits ? `<div class="col-label" style="margin-top:14px;">Governing Physical Limits</div><ul class="plain-list">${physLimits}</ul>` : ""}
    `;

    const patentByNum = new Map((P.patents || []).map((p) => [p.patent_number, p]));
    const ftoList = (fto.assessments && fto.assessments.length) ? fto.assessments : (fto.records || []);
    document.getElementById("proof-patents").innerHTML = ftoList.map((p) => {
      const raw = patentByNum.get(p.patent_number) || {};
      const status = String(p.status || "");
      const clear = status === "CLEAR" || status === "CLEAR_PUBLIC_DOMAIN" || status === "DESIGN_AROUND_PROPOSED" || status === "MONITOR";
      const badgeLabel = status === "DESIGN_AROUND_PROPOSED" ? "Design-Around Clear" : (clear ? "Clear" : "Blocked");
      const claimSummary = p.independent_claim_summary
        || (raw.title ? `${raw.title}${raw.claim_elements?.length ? " — Claim 1 elements: " + raw.claim_elements.join("; ") : ""}` : "Claim elements logged");
      const elimText = (p.eliminated_elements && p.eliminated_elements.length)
        ? `Eliminated: ${p.eliminated_elements.join("; ")}. ${p.design_around || ""}`.trim()
        : (p.design_around || "None");
      return `
        <div class="proof-card">
          <div class="proof-top">
            <div class="proof-title">${esc(p.patent_number)} · ${esc(p.assignee)}${p.actively_litigated ? " · Actively Litigated" : ""}</div>
            <span class="pill ${clear ? "pill-green" : "pill-red"}"><span class="dot"></span>${esc(badgeLabel)}</span>
          </div>
          <div class="proof-cols">
            <div><div class="col-label">Protected claim</div><p class="proof-body">${esc(claimSummary)}</p></div>
            <div><div class="col-label">Element removed &amp; clean-room design-around</div><p class="proof-body">${esc(elimText)}</p></div>
          </div>
        </div>
      `;
    }).join("") || `<div class="proof-card"><p class="proof-body">No active patent conflicts recorded.</p></div>`;

    const auditCards = (P.red_team_audits || []).map((r) => {
      const v = String(r.verdict || "");
      const pillCls = v === "REJECT" ? "pill-red" : (v === "DEFER_V2" ? "pill-amber" : "pill-green");
      return `
        <div class="proof-card">
          <div class="proof-top">
            <div class="proof-title">[${esc(r.proposal_id || "Audit")}] ${esc(r.proposal_title || r.proposed_feature)}</div>
            <span class="pill ${pillCls}"><span class="dot"></span>${esc(v)}${r.bucket ? " · " + esc(r.bucket) : ""}</span>
          </div>
          <div class="proof-cols">
            <div><div class="col-label">Chesterton's Fence — Why incumbents skipped it</div><p class="proof-body">${esc(r.why_incumbents_did_not_build_it || r.incumbent_rationale)}</p></div>
            <div><div class="col-label">Engineering verdict &amp; mitigation</div><p class="proof-body">${esc(r.mitigation_or_action || r.design_response)}</p></div>
          </div>
        </div>
      `;
    }).join("");
    const tradeoffCards = (P.tradeoffs || []).map((t) => `
      <div class="proof-card">
        <div class="proof-top">
          <div class="proof-title">Trade-off: ${esc(t.conflict)}</div>
          <span class="pill">Resolved</span>
        </div>
        <div class="proof-cols">
          <div><div class="col-label">Chosen architecture</div><p class="proof-body">${esc(t.resolution)}</p></div>
          <div><div class="col-label">Engineering rationale</div><p class="proof-body">${esc(t.rationale)}</p></div>
        </div>
      </div>
    `).join("");
    const legacyDecisionCards = (!auditCards && !tradeoffCards) ? (rt.records || []).map((r) => `
      <div class="proof-card">
        <div class="proof-top">
          <div class="proof-title">${esc(r.proposed_feature)}</div>
          <span class="pill">${esc(r.verdict)}</span>
        </div>
        <div class="proof-cols">
          <div><div class="col-label">Why incumbents skip this</div><p class="proof-body">${esc(r.incumbent_rationale)}</p></div>
          <div><div class="col-label">Design decision</div><p class="proof-body">${esc(r.design_response)}</p></div>
        </div>
      </div>
    `).join("") : "";
    document.getElementById("proof-decisions").innerHTML = (auditCards + tradeoffCards + legacyDecisionCards) || `<div class="proof-card"><p class="proof-body">No trade-off records logged.</p></div>`;

    // Scale Economics Slider (only on Engineering Proof tab)
    const slider = document.getElementById("retail-slider");
    slider.value = Math.round(P.target_retail_usd || 299);
    const updateMargins = () => {
      const r = Number(slider.value);
      const c1k = Number(bom.mass_prod_1k_unit_usd || 0);
      const landed = ps.landed_cost_1k ? Number(ps.landed_cost_1k.estimated_landed_1k_usd) : c1k;
      const c10k = Number(bom.mass_prod_10k_unit_usd || 0);
      const m1k = r > 0 ? ((r - landed) / r) * 100 : 0;
      const m10k = r > 0 ? ((r - c10k) / r) * 100 : 0;
      document.getElementById("retail-readout").textContent = usd(r);
      document.getElementById("channel-tag").innerHTML = m1k >= 55
        ? `<span class="pill pill-green"><span class="dot"></span>Direct sales viable</span>`
        : `<span class="pill pill-amber"><span class="dot"></span>Tight margin</span>`;
      document.getElementById("margin-readout").innerHTML = `
        <div><div class="col-label">1-Unit Prototype</div><div class="sim-stat-val">${usd(bom.prototype_1_unit_usd)}</div><div class="sim-stat-sub">Off-the-shelf parts</div></div>
        <div><div class="col-label">1,000-Unit Landed</div><div class="sim-stat-val">${usd2(landed)}</div><div class="sim-stat-sub">${m1k.toFixed(0)}% gross margin</div></div>
        <div><div class="col-label">10,000-Unit Parts</div><div class="sim-stat-val">${usd2(c10k)}</div><div class="sim-stat-sub">${m10k.toFixed(0)}% parts margin</div></div>
      `;
    };
    slider.addEventListener("input", updateMargins);
    updateMargins();

    document.getElementById("firmware-code").textContent = BF.firmware_cpp || "";
    document.getElementById("cad-code").textContent = BF.cad_python || "";
    document.getElementById("footer-meta").textContent =
      `${G.evidence.verified_claims} verified · ${G.evidence.inferred_claims} inferred · ${G.evidence.explicit_physical_unknowns} parameters to measure`;

    // IKEA Booklet Page-Turner Controller (one focused page at a time, with instant All-Pages toggle)
    (() => {
      const manualEl = document.getElementById("view-manual");
      const pillsWrap = document.getElementById("booklet-pills");
      const progressFill = document.getElementById("booklet-progress-fill");
      const statusEl = document.getElementById("booklet-page-status");
      const prevBtn = document.getElementById("btn-prev-page");
      const nextBtn = document.getElementById("btn-next-page");
      const toggleAllBtn = document.getElementById("btn-toggle-all-pages");
      if (!manualEl || !pillsWrap) return;

      // Collect only active/populated manual pages (skip hidden empty sections like step-2 when modules exist)
      const pages = Array.from(manualEl.querySelectorAll(".manual-page")).filter((sec) => sec.style.display !== "none");
      if (!pages.length) return;

      let curIdx = 0;
      let bookletMode = true;

      const getLabel = (sec, idx) => sec.getAttribute("data-page-label") || `Page ${idx + 1}`;

      const renderBooklet = (shouldScroll) => {
        manualEl.classList.toggle("booklet-mode", bookletMode);
        manualEl.classList.toggle("on-first-page", curIdx === 0);
        pages.forEach((sec, idx) => {
          sec.classList.toggle("booklet-active", idx === curIdx);
        });

        const total = pages.length;
        const pct = Math.round(((curIdx + 1) / total) * 100);
        progressFill.style.width = `${bookletMode ? pct : 100}%`;

        pillsWrap.innerHTML = pages.map((sec, idx) => {
          const isAct = bookletMode && idx === curIdx;
          const isVis = bookletMode && idx < curIdx;
          const cls = isAct ? "booklet-pill active" : (isVis ? "booklet-pill visited" : "booklet-pill");
          return `<button type="button" class="${cls}" data-page-idx="${idx}"><span>${idx + 1}.</span><span>${esc(getLabel(sec, idx))}</span></button>`;
        }).join("");

        pillsWrap.querySelectorAll(".booklet-pill").forEach((btn) => {
          btn.addEventListener("click", () => {
            const idx = Number(btn.getAttribute("data-page-idx"));
            if (!bookletMode) {
              pages[idx].scrollIntoView({ behavior: "smooth", block: "start" });
            } else {
              curIdx = idx;
              renderBooklet(true);
            }
          });
        });

        statusEl.textContent = `Page ${curIdx + 1} of ${total} · ${getLabel(pages[curIdx], curIdx)}`;
        prevBtn.disabled = curIdx === 0;
        prevBtn.textContent = curIdx > 0 ? `← ${getLabel(pages[curIdx - 1], curIdx - 1)}` : "← Previous";
        if (curIdx < total - 1) {
          nextBtn.textContent = `Next: ${getLabel(pages[curIdx + 1], curIdx + 1)} →`;
        } else {
          nextBtn.textContent = "✓ Back to Page 1";
        }

        toggleAllBtn.textContent = bookletMode ? "View all pages" : "Back to booklet";
        toggleAllBtn.classList.toggle("active", !bookletMode);

        // Redraw 3D viewer whenever its page becomes visible
        if (!bookletMode || pages[curIdx].id === "step-1") {
          try { draw3D(); } catch (_) {}
        }
        if (shouldScroll) {
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      };

      prevBtn.addEventListener("click", () => {
        if (curIdx > 0) {
          curIdx--;
          renderBooklet(true);
        }
      });

      nextBtn.addEventListener("click", () => {
        curIdx = curIdx < pages.length - 1 ? curIdx + 1 : 0;
        renderBooklet(true);
      });

      toggleAllBtn.addEventListener("click", () => {
        bookletMode = !bookletMode;
        renderBooklet(false);
      });

      // Allow "See how to build M1 ->" buttons on Page 1 to jump straight to that module's booklet page
      manualEl.querySelectorAll(".how-mod-jump").forEach((btn) => {
        btn.addEventListener("click", () => {
          const targetId = btn.getAttribute("data-jump-target");
          const targetIdx = pages.findIndex((sec) => sec.id === targetId);
          if (targetIdx >= 0) {
            if (bookletMode) {
              curIdx = targetIdx;
              renderBooklet(true);
            } else {
              pages[targetIdx].scrollIntoView({ behavior: "smooth", block: "start" });
            }
          }
        });
      });

      document.addEventListener("keydown", (e) => {
        if (!bookletMode || !manualEl.classList.contains("active")) return;
        const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
        if (tag === "input" || tag === "textarea" || tag === "select") return;
        if (e.key === "ArrowRight" && curIdx < pages.length - 1) {
          curIdx++;
          renderBooklet(true);
        } else if (e.key === "ArrowLeft" && curIdx > 0) {
          curIdx--;
          renderBooklet(true);
        }
      });

      renderBooklet(false);
    })();
  </script>
</body>
</html>
"""


def render_dashboard_html(
    project: PhysicalProject,
    workspace: Path | None = None,
    asset_url_prefix: str = "",
) -> str:
    """Render a minimalist, IKEA-style visual build manual with secondary engineering proof."""
    gates = evaluate_stage_gates(project)
    analysis = run_full_analysis(project)

    from .generators import (
        build_wiring_rows,
        render_cad_starter_script,
        render_firmware_starter_cpp,
    )

    from .physics import is_direct_product_url

    assets = discover_visual_assets(workspace, url_prefix=asset_url_prefix)
    if asset_url_prefix and "stl_mesh" not in assets:
        assets["stl_mesh"] = f"/api/mesh/{project.project_name}.stl"

    payload = {
        "project": project.to_dict(),
        "gates": gates,
        "analysis": analysis,
        "visual_assets": assets,
        "verified_urls": {
            b.item: is_direct_product_url(b.order_url)
            for b in project.bom
        },
        "buy_links": {
            b.item: (
                b.order_url.strip()
                if b.order_url.strip()
                else build_supplier_url(b.part_number or b.item, b.specification, b.sourcing_channel)
            )
            for b in project.bom
        },
        "build_files": {
            "wiring_rows": build_wiring_rows(project),
            "firmware_cpp": render_firmware_starter_cpp(project),
            "cad_python": render_cad_starter_script(project),
        },
    }
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(f"{project.target_product_name} — PhyRE Build Manual")
    return _DASHBOARD_TEMPLATE.replace("__TITLE__", title).replace("__DATA_JSON__", safe_json)


def export_dashboard_html(project: PhysicalProject, output_path: str | Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_dashboard_html(project, workspace=out.parent), encoding="utf-8")
    return out


def discover_projects(root: str | Path) -> list[Path]:
    """Find project.json files under root (returns single-element list if root is a project)."""
    p = Path(root).resolve()
    if p.is_file() and p.name == PROJECT_FILENAME:
        return [p]
    if (p / PROJECT_FILENAME).exists():
        return [p / PROJECT_FILENAME]
    return sorted(p.rglob(PROJECT_FILENAME))


def render_library_index_html(project_files: list[Path]) -> str:
    """Render a minimalist multi-project index page for a directory of PhyRE workspaces."""
    cards: list[str] = []
    for pf in project_files:
        proj = load_project(pf)
        gates = evaluate_stage_gates(proj)
        analysis = run_full_analysis(proj)
        bom = analysis["bom_economics"]
        ii = analysis["idiot_index"]
        cards.append(
            f'<a class="card" href="/project/{html.escape(proj.project_name)}">'
            f'<div class="meta">{html.escape(proj.category)} · {gates["stages_completed"]}/{gates["stages_total"]} stages</div>'
            f'<h2>{html.escape(proj.target_product_name or proj.project_name)}</h2>'
            f'<div class="nums">1k BOM: ${bom["mass_prod_1k_unit_usd"]:.0f}'
            f' · Raw ratio: {ii["hardware_idiot_index"] or "—"}x</div>'
            f"</a>"
        )

    body_cards = "\n".join(cards) if cards else "<p>No PhyRE project.json files found in this directory.</p>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>PhyRE — Workspace Library</title>
  <style>
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Inter",sans-serif; background:#fafaf9; color:#18181b; }}
    main {{ max-width:900px; margin:0 auto; padding:56px 24px; }}
    h1 {{ margin:0 0 8px; font-size:1.8rem; letter-spacing:-0.02em; }}
    p.sub {{ margin:0 0 32px; color:#71717a; font-size:0.92rem; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:14px; }}
    .card {{ display:block; background:#fff; border:1px solid #e7e5e4; border-radius:10px; padding:20px; text-decoration:none; color:inherit; }}
    .card:hover {{ border-color:#18181b; }}
    .meta {{ font-size:0.74rem; text-transform:uppercase; letter-spacing:0.06em; color:#71717a; margin-bottom:6px; }}
    h2 {{ margin:0 0 10px; font-size:1.18rem; }}
    .nums {{ font-size:0.86rem; color:#52525b; }}
  </style>
</head>
<body>
  <main>
    <h1>PhyRE Workspaces</h1>
    <p class="sub">{len(project_files)} local hardware synthesis project(s).</p>
    <div class="grid">{body_cards}</div>
  </main>
</body>
</html>
"""


def _bind_dashboard_server(host: str, port: int, handler_cls: type[BaseHTTPRequestHandler]) -> tuple[ThreadingHTTPServer, int]:
    """Bind the local Build Manual server, falling back to the next open port if busy."""
    if port == 0:
        srv = ThreadingHTTPServer((host, 0), handler_cls)
        return srv, int(srv.server_address[1])
    for candidate in range(port, port + 25):
        try:
            srv = ThreadingHTTPServer((host, candidate), handler_cls)
            return srv, int(srv.server_address[1])
        except OSError:
            continue
    srv = ThreadingHTTPServer((host, 0), handler_cls)
    return srv, int(srv.server_address[1])


def serve_dashboard(
    project_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    """Serve live-reloading local Web Studio for a single PhyRE project or a directory of projects."""
    target = Path(project_path).resolve()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            projects = discover_projects(target)
            by_name = {load_project(pf).project_name: pf for pf in projects}

            if self.path in ("/", "/index.html"):
                if len(projects) == 1:
                    pf = projects[0]
                    proj = load_project(pf)
                    body = render_dashboard_html(
                        proj,
                        workspace=pf.parent,
                        asset_url_prefix=f"/assets/{proj.project_name}/",
                    ).encode("utf-8")
                else:
                    body = render_library_index_html(projects).encode("utf-8")
                self._send(200, "text/html; charset=utf-8", body)
                return

            if self.path.startswith("/project/"):
                slug = self.path.split("/project/", 1)[1].strip("/")
                pf = by_name.get(slug)
                if pf:
                    proj = load_project(pf)
                    body = render_dashboard_html(
                        proj,
                        workspace=pf.parent,
                        asset_url_prefix=f"/assets/{proj.project_name}/",
                    ).encode("utf-8")
                    self._send(200, "text/html; charset=utf-8", body)
                    return

            if self.path.startswith("/assets/"):
                rest = urllib.parse.unquote(self.path.split("/assets/", 1)[1])
                parts = rest.split("/", 1)
                if len(parts) == 2 and parts[0] in by_name:
                    ws = by_name[parts[0]].parent.resolve()
                    cand = (ws / parts[1]).resolve()
                    mime = _ALLOWED_ASSET_MIME.get(cand.suffix.lower())
                    if mime and cand.is_file() and cand.is_relative_to(ws):
                        self._send(200, mime, cand.read_bytes())
                        return

            if self.path.startswith("/api/mesh/") and projects:
                slug = self.path.split("/api/mesh/", 1)[1].strip("/")
                if slug.endswith(".stl"):
                    slug = slug[:-4]
                pf = by_name.get(slug) or projects[0]
                proj = load_project(pf)
                from .geometry import build_parametric_stl_bytes

                self._send(200, "application/octet-stream", build_parametric_stl_bytes(proj))
                return

            if self.path == "/api/project" and projects:
                proj = load_project(projects[0])
                body = json.dumps(
                    {
                        "project": proj.to_dict(),
                        "gates": evaluate_stage_gates(proj),
                        "analysis": run_full_analysis(proj),
                    }
                ).encode("utf-8")
                self._send(200, "application/json; charset=utf-8", body)
                return

            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    server, bound_port = _bind_dashboard_server(host, port, Handler)
    url = f"http://{host}:{bound_port}/"
    print(f"PhyRE Web Studio running at {url} (Ctrl+C to stop)", flush=True)
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped PhyRE Web Studio.")
    finally:
        server.server_close()
