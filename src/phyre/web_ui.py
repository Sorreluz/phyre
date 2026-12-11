"""Zero-dependency minimalist Visual Web Studio and self-contained HTML exporter for PhyRE."""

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
    """Render a calm, minimalist, human-readable HTML hardware brief for any PhysicalProject."""
    gates = evaluate_stage_gates(project)
    analysis = run_full_analysis(project)

    payload = {
        "project": project.to_dict(),
        "gates": gates,
        "analysis": analysis,
    }
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(f"{project.target_product_name} — PhyRE Hardware Brief")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    :root {{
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
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }}
    a {{ color: inherit; text-decoration: none; }}

    /* Minimal sticky top bar */
    header {{
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(250, 250, 249, 0.92);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
    }}
    .nav-inner {{
      max-width: 920px;
      margin: 0 auto;
      padding: 14px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 600;
      font-size: 0.92rem;
      letter-spacing: -0.01em;
    }}
    .brand-mark {{
      width: 22px;
      height: 22px;
      border-radius: 6px;
      background: var(--ink);
      color: #fff;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-size: 0.72rem;
      font-weight: 700;
    }}
    nav {{
      display: flex;
      gap: 20px;
      font-size: 0.85rem;
      color: var(--ink-2);
    }}
    nav a:hover {{ color: var(--ink); }}

    main {{
      max-width: 920px;
      margin: 0 auto;
      padding: 48px 24px 80px;
    }}

    /* Hero */
    .eyebrow {{
      font-size: 0.78rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      margin-bottom: 10px;
    }}
    h1 {{
      margin: 0 0 10px;
      font-size: 2.2rem;
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.15;
    }}
    .lead {{
      margin: 0 0 36px;
      font-size: 1.05rem;
      color: var(--ink-2);
      max-width: 660px;
    }}

    /* 3 clean headline metrics */
    .metrics {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 16px;
      margin-bottom: 56px;
    }}
    .metric {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px 22px;
    }}
    .metric-label {{
      font-size: 0.8rem;
      color: var(--muted);
      margin-bottom: 6px;
    }}
    .metric-value {{
      font-size: 1.9rem;
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.15;
      margin-bottom: 6px;
    }}
    .metric-note {{
      font-size: 0.82rem;
      color: var(--ink-2);
    }}

    /* Sections */
    section {{
      padding-top: 44px;
      margin-top: 44px;
      border-top: 1px solid var(--border);
    }}
    section:first-of-type {{
      padding-top: 0;
      margin-top: 0;
      border-top: none;
    }}
    h2 {{
      margin: 0 0 6px;
      font-size: 1.3rem;
      font-weight: 650;
      letter-spacing: -0.02em;
    }}
    .section-desc {{
      margin: 0 0 24px;
      font-size: 0.92rem;
      color: var(--muted);
    }}

    /* Clean list cards */
    .stack {{ display: flex; flex-direction: column; gap: 12px; }}
    .item-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
    }}
    .item-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .item-title {{
      font-weight: 600;
      font-size: 0.96rem;
    }}
    .item-body {{
      font-size: 0.88rem;
      color: var(--ink-2);
      margin: 0;
    }}
    .item-meta {{
      margin-top: 10px;
      padding-top: 10px;
      border-top: 1px solid var(--subtle);
      font-size: 0.86rem;
      color: var(--ink);
    }}

    /* Quiet status tags */
    .tag {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 0.76rem;
      font-weight: 600;
      padding: 3px 10px;
      border-radius: 999px;
      background: var(--subtle);
      color: var(--ink-2);
    }}
    .dot {{
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--muted);
    }}
    .tag-green {{ background: var(--green-bg); color: var(--green); }}
    .tag-green .dot {{ background: var(--green); }}
    .tag-amber {{ background: var(--amber-bg); color: var(--amber); }}
    .tag-amber .dot {{ background: var(--amber); }}
    .tag-red {{ background: var(--red-bg); color: var(--red); }}
    .tag-red .dot {{ background: var(--red); }}

    /* Clean two-column compare */
    .compare-row {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
    }}
    @media (max-width: 640px) {{
      .compare-row {{ grid-template-columns: 1fr; }}
      nav {{ gap: 12px; font-size: 0.8rem; }}
    }}
    .col-label {{
      font-size: 0.74rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-bottom: 4px;
    }}

    /* Minimal table */
    .table-wrap {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.86rem;
    }}
    th, td {{
      text-align: left;
      padding: 12px 16px;
      border-bottom: 1px solid var(--subtle);
      vertical-align: top;
    }}
    tr:last-child td {{ border-bottom: none; }}
    th {{
      font-size: 0.74rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      background: var(--bg);
    }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}

    /* Cost simulator */
    .sim-box {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px 22px;
      margin-bottom: 16px;
    }}
    .sim-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }}
    .sim-price {{
      font-size: 1.5rem;
      font-weight: 700;
      letter-spacing: -0.02em;
    }}
    input[type="range"] {{
      width: 100%;
      accent-color: var(--ink);
      cursor: pointer;
    }}
    .sim-stats {{
      display: flex;
      flex-wrap: wrap;
      gap: 24px;
      margin-top: 12px;
      font-size: 0.86rem;
      color: var(--ink-2);
    }}

    /* Details / progressive disclosure */
    details {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 18px;
      margin-top: 12px;
    }}
    summary {{
      cursor: pointer;
      font-weight: 600;
      font-size: 0.9rem;
      list-style: none;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    summary::-webkit-details-marker {{ display: none; }}
    summary::after {{
      content: "+";
      color: var(--muted);
      font-size: 1.1rem;
      font-weight: 400;
    }}
    details[open] summary::after {{ content: "−"; }}
    .details-body {{ margin-top: 16px; }}

    .search-input {{
      width: 100%;
      max-width: 320px;
      padding: 8px 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--ink);
      font-size: 0.85rem;
      margin-bottom: 12px;
    }}
    pre.diagram {{
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px;
      overflow-x: auto;
      font-size: 0.78rem;
      color: var(--ink-2);
    }}
    .unknown-list {{
      margin: 0;
      padding-left: 18px;
      font-size: 0.88rem;
      color: var(--ink-2);
    }}
    .unknown-list li {{ margin-bottom: 6px; }}

    footer {{
      max-width: 920px;
      margin: 0 auto;
      padding: 24px;
      border-top: 1px solid var(--border);
      font-size: 0.8rem;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
    }}
  </style>
</head>
<body>
  <header>
    <div class="nav-inner">
      <a class="brand" href="#top">
        <span class="brand-mark">P</span>
        <span id="nav-name">PhyRE</span>
      </a>
      <nav>
        <a href="#problems">What's Broken</a>
        <a href="#reality">Reality Check</a>
        <a href="#patents">Patents</a>
        <a href="#build">Cost &amp; Build</a>
      </nav>
    </div>
  </header>

  <main id="top">
    <div class="eyebrow" id="hero-eyebrow"></div>
    <h1 id="hero-title"></h1>
    <p class="lead" id="hero-lead"></p>

    <div class="metrics" id="hero-metrics"></div>

    <!-- 1. What's Broken & How We Beat It -->
    <section id="problems">
      <h2>What breaks in existing products — and our fix</h2>
      <p class="section-desc" id="bench-summary"></p>
      <div class="stack" id="failures-list"></div>

      <details>
        <summary>See all benchmarked competitors &amp; subsystem comparison</summary>
        <div class="details-body">
          <div class="table-wrap" style="margin-bottom:16px;"><table id="products-table"></table></div>
          <div class="table-wrap"><table id="subsystems-table"></table></div>
        </div>
      </details>

      <details>
        <summary>See system flow &amp; electronics diagram</summary>
        <div class="details-body">
          <pre class="diagram mermaid" id="mermaid-mech"></pre>
          <pre class="diagram mermaid" id="mermaid-elec" style="margin-top:12px;"></pre>
        </div>
      </details>
    </section>

    <!-- 2. First Principles & Reality Check -->
    <section id="reality">
      <h2>First principles &amp; reality check</h2>
      <p class="section-desc">
        Every breakthrough idea is challenged with one question:
        <strong>"Why haven't well-funded incumbents built it this way?"</strong>
      </p>
      <div class="stack" id="redteam-list"></div>

      <details>
        <summary>Underlying physics limits &amp; raw material cost floor</summary>
        <div class="details-body">
          <ul class="unknown-list" id="physics-list" style="margin-bottom:16px;"></ul>
          <div class="table-wrap"><table id="raw-table"></table></div>
        </div>
      </details>
    </section>

    <!-- 3. Patents -->
    <section id="patents">
      <h2>Patent safety (how we avoid getting sued)</h2>
      <p class="section-desc">
        Active patents found in public filings, what they protect, and the exact element our design removes to stay clean-room.
      </p>
      <div class="stack" id="patents-list"></div>
    </section>

    <!-- 4. Build Cost, Margin & What We Still Must Test -->
    <section id="build">
      <h2>Cost, margins &amp; what still needs physical testing</h2>
      <p class="section-desc">Slide target retail price to test unit economics at 1,000-unit and 10,000-unit production scale.</p>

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

      <details open>
        <summary>Parts list &amp; supplier cost breakdown (<span id="bom-count"></span>)</summary>
        <div class="details-body">
          <input id="bom-search" class="search-input" placeholder="Search parts, subsystems, or suppliers..." />
          <div class="table-wrap"><table id="bom-table"></table></div>
        </div>
      </details>

      <details>
        <summary>What we still don't know online (~20% physical gap) &amp; bench tests</summary>
        <div class="details-body">
          <div class="col-label" style="margin-bottom:8px;">Explicit Physical Unknowns</div>
          <ul class="unknown-list" id="unknowns-list" style="margin-bottom:18px;"></ul>
          <div class="col-label" style="margin-bottom:8px;">Required Bench Validation Tests</div>
          <div class="table-wrap"><table id="validation-table"></table></div>
        </div>
      </details>
    </section>
  </main>

  <footer>
    <span>Generated by <strong>PhyRE</strong> · Open-Source Physical Reverse Engineering</span>
    <span id="footer-meta"></span>
  </footer>

  <script id="phyre-data" type="application/json">{safe_json}</script>
  <script>
    const DATA = JSON.parse(document.getElementById("phyre-data").textContent);
    const P = DATA.project;
    const G = DATA.gates;
    const A = DATA.analysis;
    const ii = A.idiot_index;
    const bom = A.bom_economics;
    const rt = A.chestertons_fence_red_team;
    const fto = A.patent_fto;

    const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}}[c]));
    const usd = (n) => "$" + Math.round(Number(n || 0)).toLocaleString();
    const usd2 = (n) => "$" + Number(n || 0).toFixed(2);

    const BUCKET_LABEL = {{
      BUSINESS_MODEL: "Business model",
      PHYSICS_TRAP: "Hidden physics",
      BOM_ECONOMICS: "Cost economics",
      CERT_LIABILITY: "Safety & certification",
    }};
    const VERDICT_META = {{
      KEEP: {{ label: "Kept", cls: "tag-green" }},
      KEEP_HARDENED: {{ label: "Kept with fix", cls: "tag-amber" }},
      DEFER_V2: {{ label: "Saved for v2", cls: "" }},
      REJECT: {{ label: "Rejected", cls: "tag-red" }},
    }};

    // Hero
    document.getElementById("nav-name").textContent = P.target_product_name || P.project_name;
    document.getElementById("hero-eyebrow").textContent = `${{P.category}} · Clean-Room Hardware Brief`;
    document.getElementById("hero-title").textContent = P.target_product_name || P.project_name;
    document.getElementById("hero-lead").textContent =
      `Synthesized from public data across ${{(P.products || []).length}} leading products` +
      (P.anchor_product ? ` (anchored on ${{P.anchor_product}})` : "") +
      ` — keeping what works, fixing what breaks, and stepping around active patents.`;

    // 3 Human Metrics
    const keptCount = (rt.verdict_breakdown.KEEP || 0) + (rt.verdict_breakdown.KEEP_HARDENED || 0);
    const rejectedCount = rt.verdict_breakdown.REJECT || 0;
    const metrics = [
      {{
        label: "Factory Build Cost (1k units)",
        value: usd(bom.mass_prod_1k_unit_usd),
        note: `Raw materials are only ${{usd(ii.hardware_raw_material_floor_usd)}} vs. ${{usd(ii.hardware_market_retail_usd)}} retail (${{ii.hardware_idiot_index || "—"}}x markup)`,
      }},
      {{
        label: "Annual Consumables Markup",
        value: ii.consumable_idiot_index ? `${{Math.round(ii.consumable_idiot_index)}}x` : "None",
        note: ii.consumable_idiot_index
          ? `Incumbents charge ${{usd(ii.consumable_annual_retail_usd)}}/yr for ~${{usd2(ii.consumable_raw_material_floor_usd)}} of raw media`
          : "No recurring consumable lock-in",
      }},
      {{
        label: "Reality & Patent Check",
        value: fto.blockers.length === 0 && rt.gate_passed ? "Clear" : "Review",
        note: `${{keptCount}} ideas kept, ${{rejectedCount}} rejected · ${{fto.litigated_patents.length}} litigated patent avoided`,
      }},
    ];
    document.getElementById("hero-metrics").innerHTML = metrics.map((m) => `
      <div class="metric">
        <div class="metric-label">${{esc(m.label)}}</div>
        <div class="metric-value">${{esc(m.value)}}</div>
        <div class="metric-note">${{esc(m.note)}}</div>
      </div>
    `).join("");

    // Section 1: Failures & Fixes
    document.getElementById("bench-summary").textContent =
      `Top field failures mined from reviews and repair threads across ${{(P.products || []).map((p) => p.name).join(", ")}}.`;

    document.getElementById("failures-list").innerHTML = (P.failure_modes || []).map((f) => `
      <div class="item-card">
        <div class="item-top">
          <div class="item-title">${{esc(f.title)}}</div>
          <span class="tag ${{f.severity === "CRITICAL" ? "tag-red" : f.severity === "HIGH" ? "tag-amber" : ""}}">
            <span class="dot"></span>${{esc(f.severity.toLowerCase())}}
          </span>
        </div>
        <div class="compare-row">
          <div>
            <div class="col-label">Why it happens today</div>
            <p class="item-body">${{esc(f.root_cause)}}</p>
          </div>
          <div>
            <div class="col-label">How ${{esc(P.target_product_name)}} fixes it</div>
            <p class="item-body" style="color:var(--ink);">${{esc(f.clean_room_fix)}}</p>
          </div>
        </div>
      </div>
    `).join("");

    document.getElementById("products-table").innerHTML = `
      <thead><tr><th>Product</th><th class="num">Retail</th><th class="num">Filters / yr</th><th>OEM / Factory</th><th>Certifications</th></tr></thead>
      <tbody>
        ${{(P.products || []).map((p) => `
          <tr>
            <td><strong>${{esc(p.name)}}</strong>${{p.is_anchor ? ' <span class="tag">Anchor</span>' : ""}}</td>
            <td class="num">${{usd(p.retail_price_usd)}}</td>
            <td class="num">${{usd(p.annual_consumable_usd)}}</td>
            <td>${{esc((p.oem_manufacturers || []).join(", ") || "—")}}</td>
            <td>${{esc((p.certifications || []).slice(0, 3).join(", ") || "—")}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    document.getElementById("subsystems-table").innerHTML = `
      <thead><tr><th>Subsystem</th><th>Best Existing</th><th>Our Clean-Room Choice</th></tr></thead>
      <tbody>
        ${{(P.subsystems || []).map((s) => `
          <tr>
            <td><strong>${{esc(s.subsystem)}}</strong></td>
            <td>${{esc(s.winner_product)}}</td>
            <td>${{esc(s.synthesized_approach)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    document.getElementById("mermaid-mech").textContent = P.hydraulic_or_mechanical_mermaid || "No schematic logged.";
    document.getElementById("mermaid-elec").textContent = P.electrical_mermaid || "No electrical diagram logged.";

    // Section 2: Reality Check (Chesterton's Fence)
    document.getElementById("redteam-list").innerHTML = (P.red_team_audits || []).map((a) => {{
      const vm = VERDICT_META[a.verdict] || {{ label: a.verdict, cls: "" }};
      const bLabel = BUCKET_LABEL[a.bucket] || a.bucket;
      return `
        <div class="item-card">
          <div class="item-top">
            <div class="item-title">${{esc(a.proposal_title)}}</div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <span class="tag">${{esc(bLabel)}}</span>
              <span class="tag ${{vm.cls}}"><span class="dot"></span>${{esc(vm.label)}}</span>
            </div>
          </div>
          <p class="item-body"><strong>Why incumbents skipped it:</strong> ${{esc(a.why_incumbents_did_not_build_it)}}</p>
          <div class="item-meta"><strong>Decision:</strong> ${{esc(a.mitigation_or_action)}}</div>
        </div>
      `;
    }}).join("");

    document.getElementById("physics-list").innerHTML = (P.physics_limits || [])
      .map((l) => `<li>${{esc(l)}}</li>`).join("");

    document.getElementById("raw-table").innerHTML = `
      <thead><tr><th>Raw Material</th><th class="num">Mass (kg)</th><th class="num">Raw Cost</th></tr></thead>
      <tbody>
        ${{(ii.breakdown || []).map((m) => `
          <tr><td>${{esc(m.material)}}</td><td class="num">${{m.mass_kg}}</td><td class="num">${{usd2(m.raw_cost_usd)}}</td></tr>
        `).join("")}}
      </tbody>
    `;

    // Section 3: Patents
    document.getElementById("patents-list").innerHTML = (P.patents || []).map((pt) => `
      <div class="item-card">
        <div class="item-top">
          <div class="item-title">${{esc(pt.patent_number)}} · ${{esc(pt.assignee)}}</div>
          <div style="display:flex;gap:6px;">
            ${{pt.actively_litigated ? '<span class="tag tag-red"><span class="dot"></span>Actively litigated</span>' : ""}}
            <span class="tag tag-green"><span class="dot"></span>Designed around</span>
          </div>
        </div>
        <p class="item-body"><strong>What it covers:</strong> ${{esc(pt.title)}}${{pt.litigation_notes ? " — " + esc(pt.litigation_notes) : ""}}</p>
        <div class="item-meta"><strong>How we stay clear:</strong> ${{esc(pt.design_around)}}</div>
      </div>
    `).join("");

    // Section 4: Cost & Margin Simulator
    const slider = document.getElementById("retail-slider");
    slider.value = Math.round(P.target_retail_usd || 369);
    const updateSim = () => {{
      const price = Number(slider.value);
      const m1k = ((price - bom.mass_prod_1k_unit_usd) / price * 100).toFixed(0);
      const m10k = ((price - bom.mass_prod_10k_unit_usd) / price * 100).toFixed(0);
      const mult = (price / Math.max(bom.mass_prod_1k_unit_usd, 1)).toFixed(1);
      document.getElementById("retail-readout").textContent = `$${{price}}`;
      document.getElementById("margin-readout").innerHTML = `
        <span><strong>${{m1k}}%</strong> gross margin at 1k units (${{usd2(bom.mass_prod_1k_unit_usd)}} BOM)</span>
        <span><strong>${{m10k}}%</strong> at 10k units (${{usd2(bom.mass_prod_10k_unit_usd)}} BOM)</span>
        <span>1-off prototype: <strong>${{usd(bom.prototype_1_unit_usd)}}</strong></span>
      `;
      const tagEl = document.getElementById("channel-tag");
      if (price >= bom.recommended_wholesale_retail_1k_usd) {{
        tagEl.innerHTML = `<span class="tag tag-green"><span class="dot"></span>Retail + Direct viable (${{mult}}x)</span>`;
      }} else if (price >= bom.recommended_dtc_retail_1k_usd) {{
        tagEl.innerHTML = `<span class="tag tag-green"><span class="dot"></span>Direct-to-consumer viable (${{mult}}x)</span>`;
      }} else {{
        tagEl.innerHTML = `<span class="tag tag-amber"><span class="dot"></span>Tight margin at 1k (${{mult}}x)</span>`;
      }}
    }};
    slider.addEventListener("input", updateSim);
    updateSim();

    document.getElementById("bom-count").textContent = `${{(P.bom || []).length}} items`;
    const renderBom = (q = "") => {{
      const term = q.trim().toLowerCase();
      const rows = (P.bom || []).filter((b) => !term || `${{b.subsystem}} ${{b.item}} ${{b.specification}} ${{b.sourcing_channel}}`.toLowerCase().includes(term));
      document.getElementById("bom-table").innerHTML = `
        <thead><tr><th>Part</th><th>Subsystem</th><th class="num">Prototype</th><th class="num">1k Factory</th><th>Supplier</th></tr></thead>
        <tbody>
          ${{rows.map((b) => `
            <tr>
              <td><strong>${{esc(b.item)}}</strong><div style="font-size:0.78rem;color:var(--muted);">${{esc(b.specification)}}</div></td>
              <td>${{esc(b.subsystem)}}</td>
              <td class="num">${{usd2(b.proto_qty * b.proto_unit_usd)}}</td>
              <td class="num">${{usd2(b.mass_prod_1k_usd)}}</td>
              <td style="color:var(--ink-2);">${{esc(b.sourcing_channel)}}</td>
            </tr>
          `).join("")}}
        </tbody>
      `;
    }};
    renderBom();
    document.getElementById("bom-search").addEventListener("input", (e) => renderBom(e.target.value));

    // Unknowns & Validation
    const unknowns = (P.products || []).flatMap((p) => (p.unknowns || []).map((u) => `<li><strong>${{esc(p.name)}}:</strong> ${{esc(u)}}</li>`));
    document.getElementById("unknowns-list").innerHTML = unknowns.join("") || "<li>None logged.</li>";

    document.getElementById("validation-table").innerHTML = `
      <thead><tr><th>Bench Test</th><th>Pass Criteria</th><th class="num">Est. Cost</th></tr></thead>
      <tbody>
        ${{(P.validation_tests || []).map((t) => `
          <tr>
            <td><strong>${{esc(t.name)}}</strong><div style="font-size:0.78rem;color:var(--muted);">${{esc(t.test_method)}}</div></td>
            <td>${{esc(t.pass_criteria)}}</td>
            <td class="num">${{usd(t.estimated_cost_usd)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    document.getElementById("footer-meta").textContent =
      `${{G.evidence.verified_claims}} verified · ${{G.evidence.inferred_claims}} inferred · ${{G.evidence.explicit_physical_unknowns}} physical unknowns`;
  </script>
  <script type="module">
    try {{
      const mermaid = (await import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs")).default;
      mermaid.initialize({{ startOnLoad: false, theme: "neutral" }});
      await mermaid.run({{ querySelector: ".mermaid" }});
    }} catch (_) {{}}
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
