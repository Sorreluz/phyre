"""Zero-dependency local Visual Web Studio and self-contained HTML dashboard exporter for PhyRE."""

from __future__ import annotations

import html
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .analysis import run_full_analysis
from .models import PhysicalProject
from .pipeline import evaluate_stage_gates, load_project


def render_dashboard_html(project: PhysicalProject) -> str:
    """Render a sleek, self-contained interactive HTML dashboard for any 7-stage PhysicalProject."""
    gates = evaluate_stage_gates(project)
    analysis = run_full_analysis(project)

    payload = {
        "project": project.to_dict(),
        "gates": gates,
        "analysis": analysis,
    }
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(f"{project.target_product_name} — PhyRE 7-Stage Hardware Studio")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    :root {{
      --bg: #0b0f17;
      --surface: #121826;
      --surface-2: #192234;
      --border: #26324a;
      --text: #e6edf7;
      --muted: #93a4bf;
      --accent: #38bdf8;
      --accent-2: #818cf8;
      --green: #34d399;
      --amber: #fbbf24;
      --red: #f87171;
      --radius: 12px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.55;
    }}
    header {{
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(11, 15, 23, 0.9);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
      padding: 14px 24px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }}
    .brand {{ display: flex; align-items: center; gap: 12px; }}
    .logo {{
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      color: #06101d;
      font-weight: 800;
      padding: 6px 10px;
      border-radius: 8px;
      letter-spacing: 0.04em;
      font-size: 0.85rem;
    }}
    .title-group h1 {{ margin: 0; font-size: 1.15rem; }}
    .title-group p {{ margin: 0; font-size: 0.82rem; color: var(--muted); }}
    nav {{ display: flex; flex-wrap: wrap; gap: 6px; }}
    nav button {{
      background: var(--surface);
      color: var(--muted);
      border: 1px solid var(--border);
      padding: 7px 12px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 0.82rem;
      font-weight: 600;
      transition: all 0.15s ease;
    }}
    nav button:hover {{ color: var(--text); border-color: var(--accent); }}
    nav button.active {{
      background: rgba(56, 189, 248, 0.14);
      color: var(--accent);
      border-color: var(--accent);
    }}
    main {{ max-width: 1260px; margin: 0 auto; padding: 24px; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px;
      margin-bottom: 22px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
    }}
    .kpi-label {{ font-size: 0.76rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; }}
    .kpi-val {{ font-size: 1.65rem; font-weight: 800; margin: 6px 0 4px; }}
    .kpi-sub {{ font-size: 0.8rem; color: var(--muted); }}
    .pill {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.03em;
    }}
    .pill-green {{ background: rgba(52, 211, 153, 0.16); color: var(--green); border: 1px solid rgba(52, 211, 153, 0.35); }}
    .pill-amber {{ background: rgba(251, 191, 36, 0.16); color: var(--amber); border: 1px solid rgba(251, 191, 36, 0.35); }}
    .pill-red {{ background: rgba(248, 113, 113, 0.16); color: var(--red); border: 1px solid rgba(248, 113, 113, 0.35); }}
    .pill-blue {{ background: rgba(56, 189, 248, 0.16); color: var(--accent); border: 1px solid rgba(56, 189, 248, 0.35); }}
    .stage-strip {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 10px;
      margin-bottom: 22px;
    }}
    .stage-chip {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 0.8rem;
    }}
    .stage-chip.done {{ border-color: rgba(52, 211, 153, 0.45); }}
    .stage-chip strong {{ display: block; margin-bottom: 3px; font-size: 0.82rem; }}
    .stage-chip span {{ color: var(--muted); font-size: 0.75rem; }}
    section.tab-panel {{ display: none; }}
    section.tab-panel.active {{ display: block; }}
    h2 {{ font-size: 1.12rem; margin: 0 0 14px; color: var(--text); }}
    h3 {{ font-size: 0.96rem; margin: 16px 0 8px; color: var(--accent); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }}
    th {{ color: var(--muted); font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; }}
    tr:hover td {{ background: rgba(255, 255, 255, 0.02); }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 16px; }}
    .redteam-card {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
      margin-bottom: 12px;
    }}
    .redteam-header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }}
    .bar-row {{ margin-bottom: 10px; }}
    .bar-label {{ display: flex; justify-content: space-between; font-size: 0.82rem; margin-bottom: 4px; }}
    .bar-track {{ height: 9px; background: var(--surface-2); border-radius: 999px; overflow: hidden; }}
    .bar-fill {{ height: 100%; background: linear-gradient(90deg, var(--accent), var(--accent-2)); border-radius: 999px; }}
    pre.diagram {{
      background: #090d14;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
      overflow-x: auto;
      font-size: 0.78rem;
      color: #c7d6ec;
    }}
    .search-box {{
      width: 100%;
      max-width: 340px;
      padding: 8px 12px;
      margin-bottom: 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      font-size: 0.85rem;
    }}
    .slider-wrap {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 14px;
      padding: 12px 14px;
      background: var(--surface-2);
      border-radius: 10px;
      margin-bottom: 16px;
      font-size: 0.86rem;
    }}
    footer {{
      text-align: center;
      color: var(--muted);
      font-size: 0.78rem;
      padding: 28px 16px 40px;
      border-top: 1px solid var(--border);
      margin-top: 32px;
    }}
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="logo">PhyRE</div>
      <div class="title-group">
        <h1 id="hdr-title"></h1>
        <p id="hdr-sub"></p>
      </div>
    </div>
    <nav id="nav-tabs">
      <button class="active" data-tab="overview">Overview &amp; Stages</button>
      <button data-tab="osint">1. OSINT &amp; Failures</button>
      <button data-tab="patents">2. Subsystems &amp; Patents</button>
      <button data-tab="redteam">3–4. First Principles &amp; Red-Team</button>
      <button data-tab="architecture">5. Architecture</button>
      <button data-tab="bom">6–7. BOM &amp; Validation</button>
    </nav>
  </header>

  <main>
    <div class="kpi-grid" id="kpi-grid"></div>

    <section id="tab-overview" class="tab-panel active">
      <h2>7-Stage Pipeline Readiness</h2>
      <div class="stage-strip" id="stage-strip"></div>
      <div class="grid-2">
        <div class="card" id="idiot-card"></div>
        <div class="card" id="channel-card"></div>
      </div>
    </section>

    <section id="tab-osint" class="tab-panel">
      <div class="card" style="margin-bottom:16px;">
        <h2>Stage 1: Benchmarked Products (Zero-Hardware OSINT)</h2>
        <div style="overflow-x:auto;"><table id="products-table"></table></div>
      </div>
      <div class="card" style="margin-bottom:16px;">
        <h2>Mined Field Failure Modes</h2>
        <div style="overflow-x:auto;"><table id="failures-table"></table></div>
      </div>
      <div class="card" id="unknowns-card"></div>
    </section>

    <section id="tab-patents" class="tab-panel">
      <div class="card" style="margin-bottom:16px;">
        <h2>Stage 2: Subsystem Comparison &amp; Best-of-Breed Selection</h2>
        <div style="overflow-x:auto;"><table id="subsystems-table"></table></div>
      </div>
      <div class="card">
        <h2>Patent Freedom-to-Operate (FTO) Fence Map</h2>
        <div style="overflow-x:auto;"><table id="patents-table"></table></div>
      </div>
    </section>

    <section id="tab-redteam" class="tab-panel">
      <div class="card" style="margin-bottom:16px;" id="physics-card"></div>
      <div class="card">
        <h2>Stage 4: Chesterton's Fence / Red-Team Audit ("Why Didn't Funded Incumbents Build This?")</h2>
        <div id="redteam-list"></div>
      </div>
    </section>

    <section id="tab-architecture" class="tab-panel">
      <div class="card" style="margin-bottom:16px;" id="tradeoffs-card"></div>
      <div class="grid-2">
        <div class="card">
          <h2>Hydraulic / Mechanical Schematic</h2>
          <div id="mermaid-mech"></div>
        </div>
        <div class="card">
          <h2>Electrical &amp; Sensing Architecture</h2>
          <div id="mermaid-elec"></div>
        </div>
      </div>
      <div class="card" style="margin-top:16px;" id="firmware-card"></div>
    </section>

    <section id="tab-bom" class="tab-panel">
      <div class="card" style="margin-bottom:16px;">
        <h2>Stage 6: Should-Cost BOM &amp; Margin Simulator</h2>
        <div class="slider-wrap">
          <label for="retail-slider"><strong>Simulate Target Retail Price:</strong></label>
          <input id="retail-slider" type="range" min="150" max="800" step="10" />
          <span id="retail-readout" style="font-weight:700;color:var(--accent);"></span>
          <span id="margin-readout" style="color:var(--green);font-weight:600;"></span>
        </div>
        <div id="subsystem-bars" style="margin-bottom:18px;"></div>
        <input id="bom-search" class="search-box" placeholder="Filter BOM items, subsystems, or suppliers..." />
        <div style="overflow-x:auto;"><table id="bom-table"></table></div>
      </div>
      <div class="card">
        <h2>Stage 7: Physical Validation Plan (Closing the Final ~20% Gap)</h2>
        <div style="overflow-x:auto;"><table id="validation-table"></table></div>
      </div>
    </section>
  </main>

  <footer>
    Generated by <strong>PhyRE</strong> (Open-Source Physical Reverse Engineering &amp; Synthesis Engine) &middot;
    Zero-Hardware OSINT + First Principles + Chesterton's Fence Red-Team Gate
  </footer>

  <script id="phyre-data" type="application/json">{safe_json}</script>
  <script>
    const DATA = JSON.parse(document.getElementById("phyre-data").textContent);
    const P = DATA.project;
    const G = DATA.gates;
    const A = DATA.analysis;

    const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}}[c]));
    const fmtUSD = (n) => "$" + Number(n || 0).toFixed(2);

    // Header
    document.getElementById("hdr-title").textContent = `${{P.target_product_name || P.project_name}} — ${{P.category}}`;
    document.getElementById("hdr-sub").textContent = `Anchor: ${{P.anchor_product || "Category-Wide"}} · ${{G.stages_completed}}/${{G.stages_total}} stages complete`;

    // Tabs
    document.querySelectorAll("#nav-tabs button").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#nav-tabs button").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll("section.tab-panel").forEach((s) => s.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
      }});
    }});

    // KPI Cards
    const ii = A.idiot_index;
    const bom = A.bom_economics;
    const rt = A.chestertons_fence_red_team;
    const fto = A.patent_fto;

    const kpis = [
      {{
        label: "Hardware Idiot Index",
        val: ii.hardware_idiot_index ? ii.hardware_idiot_index + "x" : "—",
        sub: `Raw floor ${{fmtUSD(ii.hardware_raw_material_floor_usd)}} vs Retail ${{fmtUSD(ii.hardware_market_retail_usd)}}`,
        color: "var(--accent)",
      }},
      {{
        label: "Consumable Idiot Index",
        val: ii.consumable_idiot_index ? ii.consumable_idiot_index + "x" : "—",
        sub: ii.consumable_idiot_index ? `${{fmtUSD(ii.consumable_annual_retail_usd)}}/yr vs ${{fmtUSD(ii.consumable_raw_material_floor_usd)}} raw` : "No recurring consumable",
        color: "var(--amber)",
      }},
      {{
        label: "1k / 10k Mass BOM",
        val: `${{fmtUSD(bom.mass_prod_1k_unit_usd)}}`,
        sub: `Proto: ${{fmtUSD(bom.prototype_1_unit_usd)}} · 10k: ${{fmtUSD(bom.mass_prod_10k_unit_usd)}}`,
        color: "var(--green)",
      }},
      {{
        label: "Red-Team & Patent Gates",
        val: rt.gate_passed && fto.blockers.length === 0 ? "PASSED" : "ACTION NEEDED",
        sub: `${{rt.audits_completed}}/${{rt.proposals_total}} Red-Teamed · ${{fto.litigated_patents.length}} litigated patent(s) cleared`,
        color: rt.gate_passed && fto.blockers.length === 0 ? "var(--green)" : "var(--red)",
      }},
    ];
    document.getElementById("kpi-grid").innerHTML = kpis.map((k) => `
      <div class="card">
        <div class="kpi-label">${{esc(k.label)}}</div>
        <div class="kpi-val" style="color:${{k.color}}">${{esc(k.val)}}</div>
        <div class="kpi-sub">${{esc(k.sub)}}</div>
      </div>
    `).join("");

    // Stage strip
    document.getElementById("stage-strip").innerHTML = G.stages.map((s) => `
      <div class="stage-chip ${{s.complete ? "done" : ""}}">
        <strong>${{s.complete ? "✓" : "○"}} Stage ${{s.stage}}: ${{esc(s.name)}}</strong>
        <span>${{esc(s.summary)}}</span>
      </div>
    `).join("");

    // Overview detail cards
    document.getElementById("idiot-card").innerHTML = `
      <h2>First-Principles Raw-Atom Breakdown</h2>
      <p style="color:var(--muted);font-size:0.86rem;">${{esc(ii.hardware_interpretation)}}</p>
      ${{ii.consumable_note ? `<p><span class="pill pill-amber">Razor-Blade Alert</span> <span style="font-size:0.84rem;">${{esc(ii.consumable_note)}}</span></p>` : ""}}
      <table>
        <thead><tr><th>Material</th><th>Mass (kg)</th><th>Raw Cost</th></tr></thead>
        <tbody>
          ${{(ii.breakdown || []).map((m) => `<tr><td>${{esc(m.material)}}</td><td>${{m.mass_kg}}</td><td>${{fmtUSD(m.raw_cost_usd)}}</td></tr>`).join("")}}
        </tbody>
      </table>
    `;

    document.getElementById("channel-card").innerHTML = `
      <h2>Evidence Coverage &amp; Channel Economics</h2>
      <p style="font-size:0.86rem;">
        <span class="pill pill-green">${{G.evidence.verified_claims}} VERIFIED</span>
        <span class="pill pill-blue">${{G.evidence.inferred_claims}} INFERRED</span>
        <span class="pill pill-amber">${{G.evidence.explicit_physical_unknowns}} LOGGED UNKNOWNS</span>
      </p>
      <p style="font-size:0.86rem;color:var(--muted);">${{esc(bom.channel_verdict)}}</p>
      <ul style="font-size:0.85rem;padding-left:18px;color:var(--text);">
        <li>Target Retail: <strong>${{fmtUSD(P.target_retail_usd)}}</strong></li>
        <li>Gross Margin @ 1k units: <strong>${{bom.gross_margin_1k_pct ?? "—"}}%</strong></li>
        <li>Gross Margin @ 10k units: <strong>${{bom.gross_margin_10k_pct ?? "—"}}%</strong></li>
        <li>Recommended DTC floor @ 1k (3.2x): <strong>${{fmtUSD(bom.recommended_dtc_retail_1k_usd)}}</strong></li>
        <li>Recommended Wholesale floor @ 1k (4.5x): <strong>${{fmtUSD(bom.recommended_wholesale_retail_1k_usd)}}</strong></li>
      </ul>
    `;

    // Stage 1: Products + Failures + Unknowns
    document.getElementById("products-table").innerHTML = `
      <thead><tr><th>Product</th><th>Brand</th><th>Retail</th><th>Consumables</th><th>OEM / Factory Clues</th><th>Certifications</th></tr></thead>
      <tbody>
        ${{(P.products || []).map((p) => `
          <tr>
            <td><strong>${{esc(p.name)}}</strong> ${{p.is_anchor ? '<span class="pill pill-blue">ANCHOR</span>' : ""}}</td>
            <td>${{esc(p.brand)}}</td>
            <td>${{fmtUSD(p.retail_price_usd)}}</td>
            <td>${{fmtUSD(p.annual_consumable_usd)}}/yr</td>
            <td>${{esc((p.oem_manufacturers || []).join("; ") || "—")}}</td>
            <td>${{esc((p.certifications || []).join(", ") || "—")}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    const sevPill = (s) => s === "CRITICAL" ? "pill-red" : s === "HIGH" ? "pill-amber" : "pill-blue";
    document.getElementById("failures-table").innerHTML = `
      <thead><tr><th>Failure Mode</th><th>Severity</th><th>Affected</th><th>Root Cause</th><th>Clean-Room Fix</th></tr></thead>
      <tbody>
        ${{(P.failure_modes || []).map((f) => `
          <tr>
            <td><strong>${{esc(f.title)}}</strong></td>
            <td><span class="pill ${{sevPill(f.severity)}}">${{esc(f.severity)}}</span></td>
            <td>${{esc((f.affected_products || []).join(", "))}}</td>
            <td>${{esc(f.root_cause)}}</td>
            <td style="color:var(--green);">${{esc(f.clean_room_fix)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    const allUnknowns = (P.products || []).flatMap((p) => (p.unknowns || []).map((u) => `<li><strong>${{esc(p.name)}}:</strong> ${{esc(u)}}</li>`));
    document.getElementById("unknowns-card").innerHTML = `
      <h2>Explicit Physical Unknowns (The Honest ~20% OSINT Gap)</h2>
      <ul style="font-size:0.86rem;color:var(--muted);padding-left:18px;">${{allUnknowns.join("") || "<li>None logged.</li>"}}</ul>
    `;

    // Stage 2: Subsystems & Patents
    document.getElementById("subsystems-table").innerHTML = `
      <thead><tr><th>Subsystem</th><th>Incumbent Winner</th><th>Synthesized Clean-Room Approach</th></tr></thead>
      <tbody>
        ${{(P.subsystems || []).map((s) => `
          <tr>
            <td><strong>${{esc(s.subsystem)}}</strong></td>
            <td>${{esc(s.winner_product)}}</td>
            <td style="color:var(--accent);">${{esc(s.synthesized_approach)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    document.getElementById("patents-table").innerHTML = `
      <thead><tr><th>Patent</th><th>Assignee</th><th>Risk</th><th>Litigated?</th><th>Eliminated Claim Element(s)</th><th>Clean-Room Design-Around</th></tr></thead>
      <tbody>
        ${{(P.patents || []).map((pt) => `
          <tr>
            <td><code>${{esc(pt.patent_number)}}</code><div style="font-size:0.76rem;color:var(--muted);">${{esc(pt.title)}}</div></td>
            <td>${{esc(pt.assignee)}}</td>
            <td><span class="pill ${{sevPill(pt.fto_risk)}}">${{esc(pt.fto_risk)}}</span></td>
            <td>${{pt.actively_litigated ? '<span class="pill pill-red">LITIGATED</span>' : '<span class="pill pill-blue">No</span>'}}</td>
            <td style="color:var(--green);">${{esc((pt.eliminated_elements || []).join("; ") || "None")}}</td>
            <td>${{esc(pt.design_around)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    // Stage 3 & 4: Physics & Chesterton's Fence
    document.getElementById("physics-card").innerHTML = `
      <h2>Stage 3: Fundamental Physics &amp; Chemistry Limits</h2>
      <ul style="font-size:0.86rem;padding-left:18px;">
        ${{(P.physics_limits || []).map((l) => `<li style="margin-bottom:6px;">${{esc(l)}}</li>`).join("")}}
      </ul>
    `;

    const verdictPill = (v) => v === "KEEP" ? "pill-green" : v === "KEEP_HARDENED" ? "pill-amber" : v === "REJECT" ? "pill-red" : "pill-blue";
    const fpById = Object.fromEntries((P.first_principles_proposals || []).map((f) => [f.id, f]));
    document.getElementById("redteam-list").innerHTML = (P.red_team_audits || []).map((a) => {{
      const fp = fpById[a.proposal_id] || {{}};
      return `
        <div class="redteam-card">
          <div class="redteam-header">
            <div><strong>${{esc(a.proposal_id)}} — ${{esc(a.proposal_title)}}</strong></div>
            <div>
              <span class="pill pill-blue">${{esc(a.bucket)}}</span>
              <span class="pill ${{verdictPill(a.verdict)}}">${{esc(a.verdict)}}</span>
            </div>
          </div>
          ${{fp.fundamental_physics ? `<div style="font-size:0.82rem;color:var(--muted);margin-bottom:6px;"><strong>First-Principles Physics:</strong> ${{esc(fp.fundamental_physics)}}</div>` : ""}}
          <div style="font-size:0.84rem;margin-bottom:6px;"><strong>Why Funded Incumbents Didn't Build It:</strong> ${{esc(a.why_incumbents_did_not_build_it)}}</div>
          <div style="font-size:0.84rem;color:var(--green);"><strong>Engineering Verdict &amp; Action:</strong> ${{esc(a.mitigation_or_action)}}</div>
        </div>
      `;
    }}).join("");

    // Stage 5: Architecture
    document.getElementById("tradeoffs-card").innerHTML = `
      <h2>Resolved Engineering Trade-Offs</h2>
      ${{(P.tradeoffs || []).map((t) => `
        <div style="margin-bottom:12px;">
          <strong>Conflict:</strong> ${{esc(t.conflict)}}<br />
          <span style="color:var(--accent);"><strong>Resolution:</strong> ${{esc(t.resolution)}}</span>
          <span style="color:var(--muted);font-size:0.84rem;"> — ${{esc(t.rationale)}}</span>
        </div>
      `).join("")}}
    `;

    document.getElementById("mermaid-mech").innerHTML = `<pre class="diagram mermaid">${{esc(P.hydraulic_or_mechanical_mermaid || "No schematic logged.")}}</pre>`;
    document.getElementById("mermaid-elec").innerHTML = `<pre class="diagram mermaid">${{esc(P.electrical_mermaid || "No electrical diagram logged.")}}</pre>`;
    document.getElementById("firmware-card").innerHTML = `
      <h2>Control / Firmware State Machine</h2>
      <ol style="font-size:0.86rem;padding-left:20px;">
        ${{(P.firmware_state_machine || []).map((st) => `<li style="margin-bottom:6px;">${{esc(st)}}</li>`).join("")}}
      </ol>
    `;

    // Stage 6: BOM + Interactive Margin Simulator
    const slider = document.getElementById("retail-slider");
    slider.value = Math.round(P.target_retail_usd || 350);
    const updateMargin = () => {{
      const price = Number(slider.value);
      const m1k = ((price - bom.mass_prod_1k_unit_usd) / price * 100).toFixed(1);
      const m10k = ((price - bom.mass_prod_10k_unit_usd) / price * 100).toFixed(1);
      document.getElementById("retail-readout").textContent = `$${{price}}`;
      document.getElementById("margin-readout").textContent = `Gross Margin: ${{m1k}}% (@1k) · ${{m10k}}% (@10k)`;
    }};
    slider.addEventListener("input", updateMargin);
    updateMargin();

    const subEntries = Object.entries(bom.by_subsystem || {{}}).sort((a, b) => b[1].mass_1k_usd - a[1].mass_1k_usd);
    const maxSub = Math.max(...subEntries.map((x) => x[1].mass_1k_usd), 1);
    document.getElementById("subsystem-bars").innerHTML = subEntries.map(([name, v]) => `
      <div class="bar-row">
        <div class="bar-label"><span>${{esc(name)}}</span><span>1k Mass: <strong>${{fmtUSD(v.mass_1k_usd)}}</strong> (Proto: ${{fmtUSD(v.proto_usd)}})</span></div>
        <div class="bar-track"><div class="bar-fill" style="width:${{(v.mass_1k_usd / maxSub * 100).toFixed(1)}}%"></div></div>
      </div>
    `).join("");

    const renderBomTable = (filterText = "") => {{
      const q = filterText.trim().toLowerCase();
      const rows = (P.bom || []).filter((b) => !q || `${{b.subsystem}} ${{b.item}} ${{b.specification}} ${{b.sourcing_channel}}`.toLowerCase().includes(q));
      document.getElementById("bom-table").innerHTML = `
        <thead><tr><th>Subsystem</th><th>Item</th><th>Specification</th><th>Proto</th><th>1k Mass</th><th>10k Mass</th><th>Sourcing</th></tr></thead>
        <tbody>
          ${{rows.map((b) => `
            <tr>
              <td>${{esc(b.subsystem)}}</td>
              <td><strong>${{esc(b.item)}}</strong></td>
              <td style="color:var(--muted);">${{esc(b.specification)}}</td>
              <td>${{fmtUSD(b.proto_qty * b.proto_unit_usd)}}</td>
              <td>${{fmtUSD(b.mass_prod_1k_usd)}}</td>
              <td>${{fmtUSD(b.mass_prod_10k_usd || b.mass_prod_1k_usd * 0.78)}}</td>
              <td>${{esc(b.sourcing_channel)}}</td>
            </tr>
          `).join("")}}
        </tbody>
      `;
    }};
    renderBomTable();
    document.getElementById("bom-search").addEventListener("input", (e) => renderBomTable(e.target.value));

    // Stage 7: Validation
    document.getElementById("validation-table").innerHTML = `
      <thead><tr><th>Bench Test</th><th>Target Unknown</th><th>Method</th><th>Pass Criteria</th><th>Est. Cost</th></tr></thead>
      <tbody>
        ${{(P.validation_tests || []).map((t) => `
          <tr>
            <td><strong>${{esc(t.name)}}</strong></td>
            <td>${{esc(t.target_unknown)}}</td>
            <td style="color:var(--muted);">${{esc(t.test_method)}}</td>
            <td style="color:var(--green);">${{esc(t.pass_criteria)}}</td>
            <td>${{fmtUSD(t.estimated_cost_usd)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;
  </script>
  <!-- Optional progressive enhancement: renders Mermaid diagrams visually when online -->
  <script type="module">
    try {{
      const mermaid = (await import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs")).default;
      mermaid.initialize({{ startOnLoad: false, theme: "dark" }});
      await mermaid.run({{ querySelector: ".mermaid" }});
    }} catch (_) {{
      // Offline fallback: raw Mermaid source remains readable inside <pre>
    }}
  </script>
</body>
</html>
"""


def export_dashboard_html(project: PhysicalProject, output_path: str | Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_dashboard_html(project), encoding="utf-8")
    return out


def serve_dashboard(
    project_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    """Serve live-reloading local Web Studio for a PhyRE project."""
    target = Path(project_path)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/index.html"):
                proj = load_project(target)
                body = render_dashboard_html(proj).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/project":
                proj = load_project(target)
                body = json.dumps(
                    {
                        "project": proj.to_dict(),
                        "gates": evaluate_stage_gates(proj),
                        "analysis": run_full_analysis(proj),
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}/"
    print(f"PhyRE Visual Web Studio running at {url} (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped PhyRE Web Studio.")
    finally:
        server.server_close()
