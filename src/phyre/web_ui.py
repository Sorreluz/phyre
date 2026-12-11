"""Zero-dependency minimalist Visual Web Studio and self-contained HTML exporter for PhyRE."""

from __future__ import annotations

import html
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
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


def detect_local_agent_runner() -> tuple[str, list[str]] | None:
    """Detect an autonomous agent command from PHYRE_AGENT_CMD or local PATH."""
    raw = os.environ.get("PHYRE_AGENT_CMD")
    if raw is not None:
        custom = raw.strip()
        if not custom or custom.lower() in {"none", "off", "false", "0"}:
            return None
        parts = shlex.split(custom)
        if parts:
            return (parts[0], parts)
        return None
    for name, args in (
        ("claude", ["claude", "-p"]),
        ("codex", ["codex", "exec"]),
        ("gemini", ["gemini", "-p"]),
    ):
        found = shutil.which(name)
        if found:
            return (name, [found, *args[1:]])
    return None


_ACTIVE_AGENT_PROCS: list[subprocess.Popen[Any]] = []


def dispatch_agent_step(
    workspace: Path,
    step_num: int,
    instruction: str,
    context_files: list[str],
) -> dict[str, Any]:
    """Persist a structured task packet and launch a local autonomous agent if available."""
    runs_dir = workspace / "agent_runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    task_file = runs_dir / f"step_{step_num}_task.json"
    task_file.write_text(
        json.dumps(
            {
                "step": step_num,
                "workspace": str(workspace),
                "instruction": instruction,
                "context_files": context_files,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    runner = detect_local_agent_runner()
    if not runner:
        return {
            "dispatched": False,
            "runner": None,
            "task_file": str(task_file),
            "log_file": None,
        }

    runner_name, base_cmd = runner
    log_file = runs_dir / f"step_{step_num}.log"
    full_prompt = (
        f"Workspace: {workspace}\n"
        f"Relevant files: {', '.join(context_files)}\n"
        f"Task (Step {step_num}): {instruction}"
    )
    _ACTIVE_AGENT_PROCS[:] = [p for p in _ACTIVE_AGENT_PROCS if p.poll() is None]
    with log_file.open("w", encoding="utf-8") as fh:
        proc = subprocess.Popen(  # noqa: S603
            [*base_cmd, full_prompt],
            cwd=str(workspace),
            stdout=fh,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    _ACTIVE_AGENT_PROCS.append(proc)
    return {
        "dispatched": True,
        "runner": runner_name,
        "pid": proc.pid,
        "task_file": str(task_file),
        "log_file": str(log_file),
    }


def execute_local_action(
    project_file: Path,
    action: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a safe allowlisted local prototype action inside the project workspace."""
    workspace = project_file.parent.resolve()
    project = load_project(project_file)
    data = payload or {}

    if action == "run_step":
        step = int(data.get("step", 0))
        instruction = str(data.get("instruction", "")).strip()
        context_files = [str(project_file)]
        local_summary = ""

        if step == 1:
            manifest_path = workspace / "order_manifest.json"
            manifest = [
                {
                    "subsystem": b.subsystem,
                    "component": b.item,
                    "specification": b.specification,
                    "quantity": b.proto_qty,
                    "unit_usd": b.proto_unit_usd,
                    "supplier": b.sourcing_channel,
                    "order_url": build_supplier_url(b.item, b.specification, b.sourcing_channel),
                }
                for b in project.bom
            ]
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            context_files.append(str(manifest_path))
            local_summary = f"Prepared order manifest ({len(manifest)} parts) in {manifest_path.name}."
        elif step == 2:
            res_3d = execute_local_action(project_file, "export_3d")
            context_files.append(str(workspace / "cad_starter.py"))
            local_summary = res_3d["message"]
        elif step == 3:
            from .generators import build_wiring_rows, render_wiring_guide_csv

            w_csv = workspace / "wiring_guide.csv"
            w_json = workspace / "wiring_netlist.json"
            w_csv.write_text(render_wiring_guide_csv(project), encoding="utf-8")
            w_json.write_text(json.dumps(build_wiring_rows(project), indent=2) + "\n", encoding="utf-8")
            context_files.extend([str(w_csv), str(w_json)])
            local_summary = f"Generated wiring table and netlist ({w_json.name})."
        elif step == 4:
            res_flash = execute_local_action(project_file, "flash_board")
            context_files.append(str(workspace / "controller_sketch" / "controller_sketch.ino"))
            local_summary = res_flash["message"]
        elif step == 5:
            from .generators import compile_project_artifacts

            compile_project_artifacts(project, workspace)
            report = run_full_analysis(project)
            sanity = report["physical_sanity"]
            local_summary = (
                f"Re-verified project ({sanity['error_count']} geometry errors, "
                f"{sanity['warning_count']} warnings) and refreshed all build files."
            )
        else:
            return {"ok": False, "action": action, "message": f"Unknown step: {step}"}

        dispatch = dispatch_agent_step(workspace, step, instruction, context_files)
        if dispatch["dispatched"]:
            msg = (
                f"{local_summary} Dispatched automatically to {dispatch['runner']} "
                f"(log: agent_runs/step_{step}.log)."
            )
        else:
            msg = (
                f"{local_summary} Saved task packet (agent_runs/step_{step}_task.json). "
                "Set PHYRE_AGENT_CMD to connect your autonomous agent runner."
            )
        return {
            "ok": True,
            "action": action,
            "step": step,
            "message": msg,
            "dispatch": dispatch,
        }

    if action == "compile":
        from .generators import compile_project_artifacts

        files = compile_project_artifacts(project, workspace)
        return {
            "ok": True,
            "action": action,
            "message": f"Updated {len(files)} prototype files in {workspace}",
            "files": files,
        }

    if action == "export_3d":
        from .generators import render_cad_starter_script

        cad_script = workspace / "cad_starter.py"
        cad_script.write_text(render_cad_starter_script(project), encoding="utf-8")
        try:
            __import__("cadquery")
        except ImportError:
            return {
                "ok": False,
                "action": action,
                "message": (
                    f"Saved 3D script to {cad_script}. To export the 3D file locally, install the "
                    "3D engine once (`pip install cadquery`) and click Build & quote frame again."
                ),
            }
        proc = subprocess.run(
            [sys.executable, str(cad_script)],
            cwd=str(workspace),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode == 0:
            return {
                "ok": True,
                "action": action,
                "message": (proc.stdout.strip() or f"Exported 3D file inside {workspace}"),
            }
        return {
            "ok": False,
            "action": action,
            "message": f"3D export failed: {(proc.stderr or proc.stdout).strip()[:240]}",
        }

    if action == "flash_board":
        from .generators import render_firmware_starter_cpp

        sketch_dir = workspace / "controller_sketch"
        sketch_dir.mkdir(parents=True, exist_ok=True)
        ino_path = sketch_dir / "controller_sketch.ino"
        ino_path.write_text(render_firmware_starter_cpp(project), encoding="utf-8")

        arduino_cli = shutil.which("arduino-cli")
        if not arduino_cli:
            return {
                "ok": False,
                "action": action,
                "message": (
                    f"Saved ready-to-upload controller sketch at {ino_path}. "
                    "Install the free uploader once (`brew install arduino-cli`), connect your board, and click Build & upload code again."
                ),
            }

        probe = subprocess.run(
            [arduino_cli, "board", "list", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        detected_ports = []
        try:
            parsed = json.loads(probe.stdout or "{}")
            for entry in parsed.get("detected_ports") or []:
                if entry.get("matching_boards"):
                    detected_ports.append(entry)
        except json.JSONDecodeError:
            pass

        if not detected_ports:
            return {
                "ok": False,
                "action": action,
                "message": (
                    f"Controller uploader is ready and sketch is saved at {ino_path}. "
                    "No microcontroller board detected—plug in your board via cable and click Build & upload code again."
                ),
            }

        first = detected_ports[0]
        port_addr = first["port"]["address"]
        fqbn = first["matching_boards"][0]["fqbn"]
        upload = subprocess.run(
            [arduino_cli, "compile", "--upload", "-p", port_addr, "--fqbn", fqbn, str(sketch_dir)],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        if upload.returncode == 0:
            return {
                "ok": True,
                "action": action,
                "message": f"Uploaded controller program to {fqbn} on {port_addr}.",
            }
        return {
            "ok": False,
            "action": action,
            "message": f"Board upload failed on {port_addr}: {(upload.stderr or upload.stdout).strip()[:240]}",
        }

    if action == "open_folder":
        system = platform.system()
        cmd = ["open", str(workspace)] if system == "Darwin" else (
            ["explorer", str(workspace)] if system == "Windows" else ["xdg-open", str(workspace)]
        )
        try:
            subprocess.Popen(cmd)  # noqa: S603
            return {"ok": True, "action": action, "message": f"Opened folder: {workspace}"}
        except OSError as exc:
            return {"ok": False, "action": action, "message": f"Could not open folder: {exc}"}

    return {"ok": False, "action": action, "message": f"Unsupported action: {action}"}


def render_dashboard_html(project: PhysicalProject) -> str:
    """Render a minimalist, scientific HTML technical brief for any PhysicalProject."""
    gates = evaluate_stage_gates(project)
    analysis = run_full_analysis(project)

    from .generators import (
        build_wiring_rows,
        render_cad_starter_script,
        render_firmware_starter_cpp,
    )

    payload = {
        "project": project.to_dict(),
        "gates": gates,
        "analysis": analysis,
        "buy_links": {
            b.item: build_supplier_url(b.item, b.specification, b.sourcing_channel)
            for b in project.bom
        },
        "build_files": {
            "wiring_rows": build_wiring_rows(project),
            "firmware_cpp": render_firmware_starter_cpp(project),
            "cad_python": render_cad_starter_script(project),
        },
    }
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(f"{project.target_product_name} — PhyRE Technical Brief")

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
    html {{ scroll-behavior: smooth; scroll-padding-top: 72px; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.58;
      -webkit-font-smoothing: antialiased;
    }}
    a {{ color: inherit; text-decoration: none; }}

    header {{
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(250, 250, 249, 0.94);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
    }}
    .nav-inner {{
      max-width: 900px;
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
      font-size: 0.9rem;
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
      font-size: 0.84rem;
      color: var(--ink-2);
    }}
    nav a:hover {{ color: var(--ink); }}

    main {{
      max-width: 900px;
      margin: 0 auto;
      padding: 48px 24px 80px;
    }}

    .eyebrow {{
      font-size: 0.76rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--muted);
      margin-bottom: 8px;
    }}
    h1 {{
      margin: 0 0 8px;
      font-size: 2.1rem;
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.15;
    }}
    .lead {{
      margin: 0 0 32px;
      font-size: 0.98rem;
      color: var(--ink-2);
      max-width: 640px;
    }}

    .metrics {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px;
      margin-bottom: 52px;
    }}
    .metric {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px 20px;
    }}
    .metric-label {{
      font-size: 0.78rem;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    .metric-value {{
      font-size: 1.85rem;
      font-weight: 700;
      letter-spacing: -0.03em;
      line-height: 1.15;
      margin-bottom: 6px;
      font-variant-numeric: tabular-nums;
    }}
    .metric-note {{
      font-size: 0.8rem;
      color: var(--ink-2);
    }}

    section {{
      padding-top: 40px;
      margin-top: 40px;
      border-top: 1px solid var(--border);
      scroll-margin-top: 72px;
    }}
    section:first-of-type {{
      padding-top: 0;
      margin-top: 0;
      border-top: none;
    }}
    h2 {{
      margin: 0 0 4px;
      font-size: 1.24rem;
      font-weight: 650;
      letter-spacing: -0.02em;
    }}
    .section-desc {{
      margin: 0 0 22px;
      font-size: 0.88rem;
      color: var(--muted);
    }}

    .stack {{ display: flex; flex-direction: column; gap: 12px; }}
    .item-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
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
      font-size: 0.94rem;
    }}
    .item-body {{
      font-size: 0.86rem;
      color: var(--ink-2);
      margin: 0;
    }}
    .item-meta {{
      margin-top: 10px;
      padding-top: 10px;
      border-top: 1px solid var(--subtle);
      font-size: 0.85rem;
      color: var(--ink);
    }}

    .tag {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 0.74rem;
      font-weight: 600;
      padding: 2px 9px;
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

    .compare-row {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
    }}
    @media (max-width: 640px) {{
      .compare-row {{ grid-template-columns: 1fr; }}
      nav {{ gap: 12px; font-size: 0.78rem; }}
    }}
    .col-label {{
      font-size: 0.72rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-bottom: 4px;
    }}

    .table-wrap {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.84rem;
    }}
    th, td {{
      text-align: left;
      padding: 11px 14px;
      border-bottom: 1px solid var(--subtle);
      vertical-align: top;
    }}
    tr:last-child td {{ border-bottom: none; }}
    th {{
      font-size: 0.72rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      background: var(--bg);
    }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}

    .sim-box {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px 20px;
      margin-bottom: 14px;
    }}
    .sim-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 10px;
    }}
    .sim-price {{
      font-size: 1.45rem;
      font-weight: 700;
      letter-spacing: -0.02em;
      font-variant-numeric: tabular-nums;
    }}
    input[type="range"] {{
      width: 100%;
      accent-color: var(--ink);
      cursor: pointer;
    }}
    .sim-stats {{
      display: flex;
      flex-wrap: wrap;
      gap: 22px;
      margin-top: 10px;
      font-size: 0.84rem;
      color: var(--ink-2);
    }}

    details {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 13px 16px;
      margin-top: 12px;
    }}
    summary {{
      cursor: pointer;
      font-weight: 600;
      font-size: 0.88rem;
      list-style: none;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    summary::-webkit-details-marker {{ display: none; }}
    summary::after {{
      content: "+";
      color: var(--muted);
      font-size: 1.05rem;
      font-weight: 400;
    }}
    details[open] summary::after {{ content: "−"; }}
    .details-body {{ margin-top: 14px; }}

    .search-input {{
      width: 100%;
      max-width: 300px;
      padding: 7px 11px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--ink);
      font-size: 0.84rem;
      margin-bottom: 12px;
    }}
    pre.diagram {{
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 14px;
      overflow-x: auto;
      font-size: 0.76rem;
      color: var(--ink-2);
    }}
    .code-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin: 16px 0 6px;
    }}
    .copy-btn {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 3px 10px;
      font-size: 0.76rem;
      font-weight: 600;
      color: var(--ink-2);
      cursor: pointer;
    }}
    .copy-btn:hover {{ border-color: var(--ink); color: var(--ink); }}

    /* IKEA-style visual build guide */
    .action-bar {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 22px;
    }}
    .btn-primary {{
      background: var(--ink);
      color: #ffffff;
      border: 1px solid var(--ink);
      border-radius: 8px;
      padding: 9px 15px;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .btn-primary:hover {{ opacity: 0.88; }}
    .btn-secondary {{
      background: var(--surface);
      color: var(--ink);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 9px 14px;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .btn-secondary:hover {{ border-color: var(--ink); }}
    .ikea-step {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px 22px;
      margin-bottom: 14px;
    }}
    .ikea-step-head {{
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 12px;
    }}
    .step-circle {{
      width: 28px;
      height: 28px;
      border-radius: 50%;
      background: var(--ink);
      color: #ffffff;
      font-size: 0.84rem;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .step-heading {{
      font-size: 1rem;
      font-weight: 650;
      margin: 0;
    }}
    .step-sub {{
      font-size: 0.84rem;
      color: var(--muted);
      margin: 2px 0 0;
    }}
    .canvas-wrap {{
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      position: relative;
      text-align: center;
    }}
    canvas#viewer-3d {{
      width: 100%;
      max-width: 680px;
      height: 310px;
      cursor: grab;
      display: block;
      margin: 0 auto;
    }}
    canvas#viewer-3d:active {{ cursor: grabbing; }}
    .viewer-hint {{
      font-size: 0.76rem;
      color: var(--muted);
      margin-top: 6px;
    }}
    .wiring-svg-wrap {{
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      overflow-x: auto;
      margin-bottom: 14px;
    }}
    .checklist-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 10px;
    }}
    .checklist-box {{
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
      font-size: 0.84rem;
    }}
    .checklist-box ul {{
      margin: 6px 0 0;
      padding-left: 16px;
      color: var(--ink-2);
    }}
    .checklist-box li {{ margin-bottom: 4px; }}
    .handoff-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
      margin-top: 14px;
    }}
    @media (max-width: 640px) {{
      .handoff-grid {{ grid-template-columns: 1fr; }}
    }}
    .handoff-box {{
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
      font-size: 0.84rem;
    }}
    .handoff-agent {{
      background: #18181b;
      border-color: #18181b;
      color: #f4f4f5;
    }}
    .handoff-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 6px;
    }}
    .role-pill {{
      font-size: 0.7rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--subtle);
      color: var(--ink);
    }}
    .role-pill-agent {{
      background: #27272a;
      color: #fafaf9;
    }}
    .agent-prompt-txt {{
      margin: 0;
      font-size: 0.82rem;
      line-height: 1.5;
      color: #d4d4d8;
    }}
    .run-step-btn {{
      background: #fafaf9;
      border: 1px solid #fafaf9;
      color: #18181b;
      border-radius: 6px;
      padding: 4px 12px;
      font-size: 0.76rem;
      font-weight: 700;
      cursor: pointer;
    }}
    .run-step-btn:hover {{ opacity: 0.88; }}
    .run-step-btn:disabled {{ opacity: 0.55; cursor: wait; }}
    .step-run-status {{
      margin-top: 8px;
      font-size: 0.78rem;
      color: #86efac;
      display: none;
    }}
    .step-run-status.show {{ display: block; }}
    .buy-link {{
      color: var(--ink);
      font-size: 0.78rem;
      font-weight: 600;
      text-decoration: underline;
      text-underline-offset: 2px;
      white-space: nowrap;
    }}
    .buy-link:hover {{ opacity: 0.7; }}
    .unknown-list {{
      margin: 0;
      padding-left: 18px;
      font-size: 0.86rem;
      color: var(--ink-2);
    }}
    .unknown-list li {{ margin-bottom: 5px; }}

    footer {{
      max-width: 900px;
      margin: 0 auto;
      padding: 22px 24px;
      border-top: 1px solid var(--border);
      font-size: 0.78rem;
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
        <a href="#failures">Failure Modes</a>
        <a href="#evaluation">First Principles</a>
        <a href="#patents">Patents</a>
        <a href="#economics">Cost</a>
        <a href="#build-guide">Build Guide</a>
      </nav>
    </div>
  </header>

  <main id="top">
    <div class="eyebrow" id="hero-eyebrow"></div>
    <h1 id="hero-title"></h1>
    <p class="lead" id="hero-lead"></p>

    <div class="metrics" id="hero-metrics"></div>

    <section id="failures">
      <h2>Observed Failure Modes</h2>
      <p class="section-desc" id="bench-summary"></p>
      <div class="stack" id="failures-list"></div>

      <details>
        <summary><span>Reference systems &amp; subsystem matrix</span></summary>
        <div class="details-body">
          <div class="table-wrap" style="margin-bottom:14px;"><table id="products-table"></table></div>
          <div class="table-wrap"><table id="subsystems-table"></table></div>
        </div>
      </details>

      <details>
        <summary><span>Hydraulic &amp; electrical schematics</span></summary>
        <div class="details-body">
          <pre class="diagram mermaid" id="mermaid-mech"></pre>
          <pre class="diagram mermaid" id="mermaid-elec" style="margin-top:12px;"></pre>
        </div>
      </details>
    </section>

    <section id="evaluation">
      <h2>First-Principles Evaluation</h2>
      <p class="section-desc">
        Design proposals evaluated against physical constraints, incumbent rationale, and compliance criteria.
      </p>
      <div class="stack" id="redteam-list"></div>

      <details>
        <summary><span>Physical limits &amp; raw material floor</span></summary>
        <div class="details-body">
          <ul class="unknown-list" id="physics-list" style="margin-bottom:14px;"></ul>
          <div class="table-wrap"><table id="raw-table"></table></div>
        </div>
      </details>
    </section>

    <section id="patents">
      <h2>Patent Clearance</h2>
      <p class="section-desc">
        Active claims from public patent filings and the elements removed by this design.
      </p>
      <div class="stack" id="patents-list"></div>
    </section>

    <section id="economics">
      <h2>Cost, Physics Check &amp; Validation</h2>
      <p class="section-desc">Margin sensitivity across 1,000-unit and 10,000-unit production volumes, plus automated geometry and physics checks.</p>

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

      <div class="item-card" id="sanity-card" style="margin-bottom:14px;"></div>

      <details open>
        <summary><span>Parts list (<span id="bom-count"></span>)</span></summary>
        <div class="details-body">
          <input id="bom-search" class="search-input" placeholder="Filter by part, subsystem, or supplier" />
          <div class="table-wrap"><table id="bom-table"></table></div>
        </div>
      </details>

      <details>
        <summary><span>Unverified parameters &amp; bench test protocol</span></summary>
        <div class="details-body">
          <div class="col-label" style="margin-bottom:8px;">Parameters Requiring Physical Measurement</div>
          <ul class="unknown-list" id="unknowns-list" style="margin-bottom:16px;"></ul>
          <div class="col-label" style="margin-bottom:8px;">Bench Validation Protocol</div>
          <div class="table-wrap"><table id="validation-table"></table></div>
        </div>
      </details>
    </section>

    <section id="build-guide">
      <h2>Step-by-Step Prototype Build Guide</h2>
      <p class="section-desc">Each step separates hands-on <strong>Human</strong> work from automated <strong>Agent</strong> actions you can run directly.</p>

      <div class="ikea-step">
        <div class="ikea-step-head">
          <span class="step-circle">1</span>
          <div>
            <h3 class="step-heading">Order &amp; lay out prototype parts</h3>
            <p class="step-sub" id="step1-sub"></p>
          </div>
        </div>
        <div class="checklist-grid" id="parts-checklist"></div>
        <div class="handoff-grid" id="handoff-1"></div>
      </div>

      <div class="ikea-step">
        <div class="ikea-step-head">
          <span class="step-circle">2</span>
          <div>
            <h3 class="step-heading">Cut &amp; assemble the outer frame</h3>
            <p class="step-sub" id="step2-sub"></p>
          </div>
        </div>
        <div class="canvas-wrap" style="margin-bottom:14px;">
          <canvas id="viewer-3d" width="680" height="310"></canvas>
          <div class="viewer-hint">Drag to rotate the 3D frame · Outer dimensions shown in millimeters</div>
        </div>
        <div class="col-label" style="margin-bottom:8px;">Panel Cut Sheet</div>
        <div class="table-wrap"><table id="cutsheet-table"></table></div>
        <div class="handoff-grid" id="handoff-2"></div>
      </div>

      <div class="ikea-step">
        <div class="ikea-step-head">
          <span class="step-circle">3</span>
          <div>
            <h3 class="step-heading">Connect power, controller, sensors &amp; moving parts</h3>
            <p class="step-sub">Solid lines show power rails; dashed lines show control and sensor signals.</p>
          </div>
        </div>
        <div class="wiring-svg-wrap" id="wiring-svg-container"></div>
        <div class="table-wrap"><table id="wiring-table"></table></div>
        <div class="handoff-grid" id="handoff-3"></div>
      </div>

      <div class="ikea-step">
        <div class="ikea-step-head">
          <span class="step-circle">4</span>
          <div>
            <h3 class="step-heading">Program the controller &amp; power on</h3>
            <p class="step-sub">Upload the controller program over cable and verify startup and safety shutoff behavior.</p>
          </div>
        </div>
        <ol class="unknown-list" id="firmware-steps-list" style="margin-bottom:14px;"></ol>
        <div class="handoff-grid" id="handoff-4"></div>
        <details style="margin-top:12px;">
          <summary><span>View starter code &amp; 3D script</span></summary>
          <div class="details-body">
            <div class="code-head">
              <div class="col-label" style="margin:0;">Starter Microcontroller Code (firmware_starter.cpp)</div>
            </div>
            <pre class="diagram" id="firmware-code"></pre>

            <div class="code-head">
              <div class="col-label" style="margin:0;">Starter 3D Enclosure Script (cad_starter.py)</div>
            </div>
            <pre class="diagram" id="cad-code"></pre>
          </div>
        </details>
      </div>

      <div class="ikea-step">
        <div class="ikea-step-head">
          <span class="step-circle">5</span>
          <div>
            <h3 class="step-heading">Measure on your desk &amp; iterate to Revision 2</h3>
            <p class="step-sub">Real hardware closes the final 20% that public data cannot measure. Feed your bench measurements back into the design.</p>
          </div>
        </div>
        <div class="handoff-grid" id="handoff-5" style="margin-top:0;"></div>
      </div>
    </section>
  </main>

  <footer>
    <span>PhyRE · Public-Data Hardware Synthesis</span>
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
      BUSINESS_MODEL: "Incentive",
      PHYSICS_TRAP: "Physics",
      BOM_ECONOMICS: "Economics",
      CERT_LIABILITY: "Compliance",
    }};
    const VERDICT_META = {{
      KEEP: {{ label: "Retained", cls: "tag-green" }},
      KEEP_HARDENED: {{ label: "Modified", cls: "tag-amber" }},
      DEFER_V2: {{ label: "Deferred", cls: "" }},
      REJECT: {{ label: "Rejected", cls: "tag-red" }},
    }};

    document.getElementById("nav-name").textContent = P.target_product_name || P.project_name;
    document.getElementById("hero-eyebrow").textContent = `${{P.category}} · Technical Synthesis`;
    document.getElementById("hero-title").textContent = P.target_product_name || P.project_name;
    document.getElementById("hero-lead").textContent =
      `Public-data synthesis of ${{(P.products || []).length}} reference systems` +
      (P.anchor_product ? ` (anchor: ${{P.anchor_product}}).` : ".");

    const ps = A.physical_sanity || {{ passed: true, error_count: 0, warning_count: 0, issues: [], landed_cost_1k: null }};
    const keptCount = (rt.verdict_breakdown.KEEP || 0) + (rt.verdict_breakdown.KEEP_HARDENED || 0);
    const rejectedCount = rt.verdict_breakdown.REJECT || 0;
    const metrics = [
      {{
        label: "Parts Cost (1,000 units)",
        value: usd(bom.mass_prod_1k_unit_usd),
        note: `Raw materials: ${{usd(ii.hardware_raw_material_floor_usd)}} · Reference retail: ${{usd(ii.hardware_market_retail_usd)}} (${{ii.hardware_idiot_index ? ii.hardware_idiot_index.toFixed(1) + "x" : "—"}})`,
      }},
      {{
        label: "Consumable Markup",
        value: ii.consumable_idiot_index ? `${{Math.round(ii.consumable_idiot_index)}}x` : "—",
        note: ii.consumable_idiot_index
          ? `${{usd(ii.consumable_annual_retail_usd)}}/year retail vs. ${{usd2(ii.consumable_raw_material_floor_usd)}} raw media`
          : "None",
      }},
      {{
        label: "Verification Status",
        value: fto.blockers.length === 0 && rt.gate_passed && ps.passed ? "Clear" : "Review",
        note: `${{keptCount}} retained, ${{rejectedCount}} rejected · ${{ps.error_count}} geometry errors, ${{fto.blockers.length}} patent blockers`,
      }},
    ];
    document.getElementById("hero-metrics").innerHTML = metrics.map((m) => `
      <div class="metric">
        <div class="metric-label">${{esc(m.label)}}</div>
        <div class="metric-value">${{esc(m.value)}}</div>
        <div class="metric-note">${{esc(m.note)}}</div>
      </div>
    `).join("");

    document.getElementById("bench-summary").textContent =
      `Field failures documented across ${{(P.products || []).map((p) => p.name).join(", ")}}.`;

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
            <div class="col-label">Mechanism</div>
            <p class="item-body">${{esc(f.root_cause)}}</p>
          </div>
          <div>
            <div class="col-label">Mitigation</div>
            <p class="item-body" style="color:var(--ink);">${{esc(f.clean_room_fix)}}</p>
          </div>
        </div>
      </div>
    `).join("");

    document.getElementById("products-table").innerHTML = `
      <thead><tr><th>System</th><th class="num">Retail</th><th class="num">Consumables / year</th><th>Manufacturer</th><th>Certifications</th></tr></thead>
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
      <thead><tr><th>Subsystem</th><th>Reference Leader</th><th>Synthesized Specification</th></tr></thead>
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

    document.getElementById("mermaid-mech").textContent = P.hydraulic_or_mechanical_mermaid || "Not specified.";
    document.getElementById("mermaid-elec").textContent = P.electrical_mermaid || "Not specified.";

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
          <p class="item-body"><strong>Constraint:</strong> ${{esc(a.why_incumbents_did_not_build_it)}}</p>
          <div class="item-meta"><strong>Resolution:</strong> ${{esc(a.mitigation_or_action)}}</div>
        </div>
      `;
    }}).join("");

    document.getElementById("physics-list").innerHTML = (P.physics_limits || [])
      .map((l) => `<li>${{esc(l)}}</li>`).join("");

    document.getElementById("raw-table").innerHTML = `
      <thead><tr><th>Material</th><th class="num">Mass (kg)</th><th class="num">Raw Cost</th></tr></thead>
      <tbody>
        ${{(ii.breakdown || []).map((m) => `
          <tr><td>${{esc(m.material)}}</td><td class="num">${{m.mass_kg}}</td><td class="num">${{usd2(m.raw_cost_usd)}}</td></tr>
        `).join("")}}
      </tbody>
    `;

    document.getElementById("patents-list").innerHTML = (P.patents || []).map((pt) => `
      <div class="item-card">
        <div class="item-top">
          <div class="item-title">${{esc(pt.patent_number)}} · ${{esc(pt.assignee)}}</div>
          <div style="display:flex;gap:6px;">
            ${{pt.actively_litigated ? '<span class="tag tag-red"><span class="dot"></span>Litigated</span>' : ""}}
            <span class="tag tag-green"><span class="dot"></span>Element eliminated</span>
          </div>
        </div>
        <p class="item-body"><strong>Claim scope:</strong> ${{esc(pt.title)}}${{pt.litigation_notes ? " — " + esc(pt.litigation_notes) : ""}}</p>
        <div class="item-meta"><strong>Design-around:</strong> ${{esc(pt.design_around)}}</div>
      </div>
    `).join("");

    const slider = document.getElementById("retail-slider");
    slider.value = Math.round(P.target_retail_usd || 369);
    const updateSim = () => {{
      const price = Number(slider.value);
      const m1k = ((price - bom.mass_prod_1k_unit_usd) / price * 100).toFixed(0);
      const m10k = ((price - bom.mass_prod_10k_unit_usd) / price * 100).toFixed(0);
      const mult = (price / Math.max(bom.mass_prod_1k_unit_usd, 1)).toFixed(1);
      const landedTxt = ps.landed_cost_1k
        ? `<span>Estimated landed at 1,000 units: <strong>${{usd2(ps.landed_cost_1k.estimated_landed_1k_usd)}}</strong> (parts + assembly + shipping + warranty)</span>`
        : "";
      document.getElementById("retail-readout").textContent = `$${{price}}`;
      document.getElementById("margin-readout").innerHTML = `
        <span><strong>${{m1k}}%</strong> parts margin at 1,000 units (${{usd2(bom.mass_prod_1k_unit_usd)}})</span>
        <span><strong>${{m10k}}%</strong> at 10,000 units (${{usd2(bom.mass_prod_10k_unit_usd)}})</span>
        <span>Single prototype: <strong>${{usd(bom.prototype_1_unit_usd)}}</strong></span>
        ${{landedTxt}}
      `;
      const tagEl = document.getElementById("channel-tag");
      if (price >= bom.recommended_wholesale_retail_1k_usd) {{
        tagEl.innerHTML = `<span class="tag tag-green"><span class="dot"></span>Retail + Direct sales (${{mult}}x)</span>`;
      }} else if (price >= bom.recommended_dtc_retail_1k_usd) {{
        tagEl.innerHTML = `<span class="tag tag-green"><span class="dot"></span>Direct sales viable (${{mult}}x)</span>`;
      }} else {{
        tagEl.innerHTML = `<span class="tag tag-amber"><span class="dot"></span>Below 3.2x margin target (${{mult}}x)</span>`;
      }}
    }};
    slider.addEventListener("input", updateSim);
    updateSim();

    const sanityIssues = (ps.issues || []).map((i) =>
      `<li style="color:${{i.severity === "ERROR" ? "var(--red)" : "var(--amber)"}};"><strong>${{esc(i.component)}}:</strong> ${{esc(i.message)}}</li>`
    ).join("");
    document.getElementById("sanity-card").innerHTML = `
      <div class="item-top">
        <div class="item-title">Automated Physical Sanity Check (Geometry, Airflow &amp; Power)</div>
        <span class="tag ${{ps.passed && ps.warning_count === 0 ? "tag-green" : ps.passed ? "tag-amber" : "tag-red"}}">
          <span class="dot"></span>${{ps.passed && ps.warning_count === 0 ? "Passed" : ps.passed ? ps.warning_count + " warning(s)" : ps.error_count + " error(s)"}}
        </span>
      </div>
      ${{sanityIssues ? `<ul class="unknown-list">${{sanityIssues}}</ul>` : `<p class="item-body">Declared components fit inside the ${{P.enclosure.width_mm}} x ${{P.enclosure.depth_mm}} x ${{P.enclosure.height_mm}} mm enclosure and pass loaded airflow and power checks.</p>`}}
    `;

    const BUY = DATA.buy_links || {{}};
    document.getElementById("bom-count").textContent = `${{(P.bom || []).length}} items`;
    const renderBom = (q = "") => {{
      const term = q.trim().toLowerCase();
      const rows = (P.bom || []).filter((b) => !term || `${{b.subsystem}} ${{b.item}} ${{b.specification}} ${{b.sourcing_channel}}`.toLowerCase().includes(term));
      document.getElementById("bom-table").innerHTML = `
        <thead><tr><th>Component</th><th>Subsystem</th><th class="num">Prototype</th><th class="num">1,000-unit Cost</th><th>Order</th></tr></thead>
        <tbody>
          ${{rows.map((b) => `
            <tr>
              <td><strong>${{esc(b.item)}}</strong><div style="font-size:0.78rem;color:var(--muted);">${{esc(b.specification)}}</div></td>
              <td>${{esc(b.subsystem)}}</td>
              <td class="num">${{usd2(b.proto_qty * b.proto_unit_usd)}}</td>
              <td class="num">${{usd2(b.mass_prod_1k_usd)}}</td>
              <td>
                <a class="buy-link" href="${{esc(BUY[b.item] || "#")}}" target="_blank" rel="noopener noreferrer">Find / Buy ↗</a>
                <div style="font-size:0.74rem;color:var(--muted);">${{esc(b.sourcing_channel)}}</div>
              </td>
            </tr>
          `).join("")}}
        </tbody>
      `;
    }};
    renderBom();
    document.getElementById("bom-search").addEventListener("input", (e) => renderBom(e.target.value));

    const BF = DATA.build_files || {{ wiring_rows: [], firmware_cpp: "", cad_python: "" }};

    const runStepAutomatically = async (stepNum, instruction, btn, statusEl) => {{
      const orig = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Running…";
      try {{
        const resp = await fetch("/api/action", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ action: "run_step", step: stepNum, instruction, project: P.project_name }}),
        }});
        const data = await resp.json();
        statusEl.textContent = data.message || "Completed.";
        statusEl.classList.add("show");
      }} catch (_) {{
        statusEl.textContent = "Start the local server (`phyre ui`) to run automated steps directly.";
        statusEl.classList.add("show");
      }} finally {{
        btn.disabled = false;
        btn.textContent = orig;
      }}
    }};

    // Step 1: Grouped IKEA parts layout with direct Buy links
    document.getElementById("step1-sub").textContent =
      `${{(P.bom || []).length}} components · Estimated single-prototype total: ${{usd(bom.prototype_1_unit_usd)}} · Click any item link to order.`;
    const grouped = {{}};
    (P.bom || []).forEach((b) => {{
      (grouped[b.subsystem] = grouped[b.subsystem] || []).push(b);
    }});
    document.getElementById("parts-checklist").innerHTML = Object.entries(grouped).map(([sub, items]) => `
      <div class="checklist-box">
        <div class="col-label">${{esc(sub)}}</div>
        <ul>${{items.map((it) => `<li><strong>${{it.proto_qty}}×</strong> ${{esc(it.item)}} <a class="buy-link" href="${{esc(BUY[it.item] || "#")}}" target="_blank" rel="noopener noreferrer">Buy ↗</a></li>`).join("")}}</ul>
      </div>
    `).join("");

    // Step 2: Interactive IKEA-style 3D wireframe + features renderer (zero external deps!)
    const enc = P.enclosure || {{ width_mm: 300, depth_mm: 250, height_mm: 400, wall_mm: 2 }};
    document.getElementById("step2-sub").textContent =
      `Outer frame: ${{enc.width_mm}} mm wide × ${{enc.depth_mm}} mm deep × ${{enc.height_mm}} mm tall (${{enc.wall_mm}} mm wall).`;

    const fanItem = (P.bom || []).find((b) => /fan/i.test(b.item + " " + b.specification));
    const fanCountMatch = fanItem ? (fanItem.item + " " + fanItem.specification).match(/(\\d+)\\s*[xX×]\\s*(\\d{{2,3}})\\s*mm/) : null;
    const fanCount = fanCountMatch ? Number(fanCountMatch[1]) : 0;
    const fanDia = fanCountMatch ? Number(fanCountMatch[2]) : 0;
    const hasSidePanels = (P.bom || []).some((b) => b.proto_qty >= 2 && /filter|panel/i.test(b.item + " " + b.specification));

    // IKEA-style Panel Cut Sheet right beneath the 3D preview
    const cutPanels = [
      {{
        part: "Top Plate",
        qty: 1,
        size: `${{enc.width_mm}} × ${{enc.depth_mm}} × ${{enc.wall_mm}} mm`,
        cutouts: fanCount >= 2 ? `${{fanCount}} circular openings (${{fanDia}} mm diameter) + corner mounting holes` : "Top access and control bezel opening",
      }},
      {{
        part: "Left & Right Side Panels",
        qty: 2,
        size: `${{enc.depth_mm}} × ${{enc.height_mm}} × ${{enc.wall_mm}} mm`,
        cutouts: hasSidePanels ? "Filter intake bay opening + perimeter gasket flange" : "Solid structural side walls",
      }},
      {{
        part: "Front & Back Panels",
        qty: 2,
        size: `${{enc.width_mm}} × ${{enc.height_mm}} × ${{enc.wall_mm}} mm`,
        cutouts: "Magnetic service access panel + rear power entry notch",
      }},
      {{
        part: "Base Plate",
        qty: 1,
        size: `${{enc.width_mm}} × ${{enc.depth_mm}} × ${{enc.wall_mm}} mm`,
        cutouts: "4 rubber-foot mounting holes + internal controller board standoffs",
      }},
    ];
    document.getElementById("cutsheet-table").innerHTML = `
      <thead><tr><th>Panel</th><th class="num">Qty</th><th>Dimensions</th><th>Cutouts &amp; Features</th></tr></thead>
      <tbody>
        ${{cutPanels.map((c) => `
          <tr>
            <td><strong>${{esc(c.part)}}</strong></td>
            <td class="num">${{c.qty}}</td>
            <td style="white-space:nowrap;">${{esc(c.size)}}</td>
            <td style="color:var(--ink-2);">${{esc(c.cutouts)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    const canvas = document.getElementById("viewer-3d");
    const ctx = canvas.getContext("2d");
    let yaw = -0.62;
    let pitch = 0.42;

    const project3D = (x, y, z, scale, cx, cy) => {{
      const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
      const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
      const x1 = x * cosY - z * sinY;
      const z1 = x * sinY + z * cosY;
      const y2 = y * cosP - z1 * sinP;
      const z2 = y * sinP + z1 * cosP;
      return [cx + x1 * scale, cy - y2 * scale, z2];
    }};

    const draw3D = () => {{
      const W = canvas.width, H = canvas.height;
      ctx.clearRect(0, 0, W, H);
      const w = enc.width_mm, d = enc.depth_mm, h = enc.height_mm;
      const maxDim = Math.max(w, d, h, 100);
      const scale = Math.min(W, H) * 0.52 / maxDim;
      const cx = W * 0.5, cy = H * 0.54;

      const hw = w / 2, hh = h / 2, hd = d / 2;
      const verts = [
        [-hw, -hh, -hd], [hw, -hh, -hd], [hw, -hh, hd], [-hw, -hh, hd],
        [-hw,  hh, -hd], [hw,  hh, -hd], [hw,  hh, hd], [-hw,  hh, hd],
      ];
      const P2 = verts.map(([x, y, z]) => project3D(x, y, z, scale, cx, cy));

      // Subtle shaded faces (painter's algorithm by average depth)
      const faces = [
        {{ idx: [0,1,2,3], fill: "rgba(228,228,231,0.35)" }},
        {{ idx: [4,5,6,7], fill: "rgba(255,255,255,0.85)" }},
        {{ idx: [0,1,5,4], fill: "rgba(244,244,242,0.75)" }},
        {{ idx: [2,3,7,6], fill: "rgba(250,250,249,0.75)" }},
        {{ idx: [1,2,6,5], fill: "rgba(231,229,228,0.65)" }},
        {{ idx: [0,3,7,4], fill: "rgba(231,229,228,0.65)" }},
      ].map((f) => ({{
        ...f,
        zAvg: f.idx.reduce((s, i) => s + P2[i][2], 0) / 4,
      }})).sort((a, b) => a.zAvg - b.zAvg);

      faces.forEach((f) => {{
        ctx.beginPath();
        f.idx.forEach((vi, k) => (k === 0 ? ctx.moveTo(P2[vi][0], P2[vi][1]) : ctx.lineTo(P2[vi][0], P2[vi][1])));
        ctx.closePath();
        ctx.fillStyle = f.fill;
        ctx.fill();
        ctx.strokeStyle = "#18181b";
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }});

      // Draw top fan cutouts if a parallel fan array is present
      if (fanCount >= 2 && fanDia > 0) {{
        let rows = 1;
        for (let r = 1; r <= Math.floor(Math.sqrt(fanCount)); r++) {{
          if (fanCount % r === 0) rows = r;
        }}
        const cols = fanCount / rows;
        const rad = fanDia * 0.44;
        for (let r = 0; r < rows; r++) {{
          for (let c = 0; c < cols; c++) {{
            const fx = -((cols - 1) * fanDia) / 2 + c * fanDia;
            const fz = -((rows - 1) * fanDia) / 2 + r * fanDia;
            ctx.beginPath();
            for (let a = 0; a <= 24; a++) {{
              const ang = (a / 24) * Math.PI * 2;
              const pt = project3D(fx + Math.cos(ang) * rad, hh + 0.5, fz + Math.sin(ang) * rad, scale, cx, cy);
              a === 0 ? ctx.moveTo(pt[0], pt[1]) : ctx.lineTo(pt[0], pt[1]);
            }}
            ctx.strokeStyle = "#52525b";
            ctx.lineWidth = 1.1;
            ctx.stroke();
          }}
        }}
      }}

      // Draw opposing filter intake bays on left/right faces when present
      if (hasSidePanels) {{
        [-hw - 0.5, hw + 0.5].forEach((sx) => {{
          const m = 24;
          const pts = [
            [sx, -hh + m, -hd + m], [sx, -hh + m, hd - m],
            [sx,  hh - m, hd - m],  [sx,  hh - m, -hd + m],
          ].map(([x, y, z]) => project3D(x, y, z, scale, cx, cy));
          ctx.beginPath();
          pts.forEach((p, k) => (k === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
          ctx.closePath();
          ctx.setLineDash([4, 3]);
          ctx.strokeStyle = "#71717a";
          ctx.lineWidth = 1.1;
          ctx.stroke();
          ctx.setLineDash([]);
        }});
      }}

      // Crisp IKEA-style dimension labels along bottom/side edges
      ctx.font = "600 11px -apple-system, BlinkMacSystemFont, Inter, sans-serif";
      ctx.fillStyle = "#52525b";
      const midW = project3D(0, -hh - 26, hd + 18, scale, cx, cy);
      const midD = project3D(hw + 26, -hh - 18, 0, scale, cx, cy);
      const midH = project3D(-hw - 36, 0, hd, scale, cx, cy);
      ctx.fillText(`${{w}} mm`, midW[0] - 22, midW[1]);
      ctx.fillText(`${{d}} mm`, midD[0] - 12, midD[1]);
      ctx.fillText(`${{h}} mm`, midH[0] - 28, midH[1]);
    }};

    let dragging = false, lastX = 0, lastY = 0;
    canvas.addEventListener("pointerdown", (e) => {{ dragging = true; lastX = e.clientX; lastY = e.clientY; }});
    window.addEventListener("pointerup", () => {{ dragging = false; }});
    window.addEventListener("pointermove", (e) => {{
      if (!dragging) return;
      yaw += (e.clientX - lastX) * 0.01;
      pitch = Math.max(-1.1, Math.min(1.1, pitch + (e.clientY - lastY) * 0.01));
      lastX = e.clientX;
      lastY = e.clientY;
      draw3D();
    }});
    draw3D();

    // Step 3: Visual IKEA-style SVG wiring diagram + table
    const wRows = BF.wiring_rows || [];
    const powerItems = wRows.filter((r) => /input/i.test(r.power_rail) || /power|adapter|psu/i.test(r.component));
    const ctrlItems = wRows.filter((r) => !powerItems.includes(r) && /controller|microcontroller|esp32|board|pcba/i.test(r.component + " " + r.signal_interface));
    const loadItems = wRows.filter((r) => !powerItems.includes(r) && !ctrlItems.includes(r));
    const rightCount = Math.max(loadItems.length, 1);
    const svgH = Math.max(190, rightCount * 58 + 36);
    const midY = svgH / 2;
    const rightBoxes = loadItems.map((it, idx) => {{
      const y = 22 + idx * 56;
      const isActuator = /fan|pump|valve|motor|uv/i.test(it.component);
      const label = esc(it.component.length > 32 ? it.component.slice(0, 31) + "…" : it.component);
      const sub = esc(it.power_rail);
      return `
        <line x1="470" y1="${{midY}}" x2="548" y2="${{y + 22}}" stroke="#18181b" stroke-width="1.4" ${{isActuator ? "" : 'stroke-dasharray="4 3"'}} />
        <rect x="550" y="${{y}}" width="270" height="44" rx="7" fill="#ffffff" stroke="#d6d3d1" stroke-width="1.3"/>
        <text x="562" y="${{y + 19}}" font-size="11.5" font-weight="600" fill="#18181b">${{label}}</text>
        <text x="562" y="${{y + 34}}" font-size="10" fill="#71717a">${{sub}}</text>
      `;
    }}).join("");

    const clip = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
    const pwrLabel = esc(clip(powerItems[0]?.component || "External Power Supply", 26));
    const ctrlLabel = esc(clip(ctrlItems[0]?.component || "Main Controller Board", 24));
    document.getElementById("wiring-svg-container").innerHTML = `
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 ${{svgH}}" width="100%" style="max-width:840px;display:block;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Inter,sans-serif;">
        <rect x="16" y="${{midY - 30}}" width="195" height="60" rx="8" fill="#ffffff" stroke="#18181b" stroke-width="1.5"/>
        <text x="28" y="${{midY - 7}}" font-size="10" font-weight="700" fill="#71717a">POWER SOURCE</text>
        <text x="28" y="${{midY + 13}}" font-size="11.5" font-weight="600" fill="#18181b">${{pwrLabel}}</text>

        <line x1="211" y1="${{midY}}" x2="268" y2="${{midY}}" stroke="#18181b" stroke-width="2"/>

        <rect x="270" y="${{midY - 36}}" width="200" height="72" rx="8" fill="#18181b"/>
        <text x="284" y="${{midY - 10}}" font-size="10" font-weight="700" fill="#a1a1aa">CENTRAL BRAIN</text>
        <text x="284" y="${{midY + 9}}" font-size="12" font-weight="700" fill="#ffffff">${{ctrlLabel}}</text>
        <text x="284" y="${{midY + 25}}" font-size="10" fill="#d4d4d8">Speed, safety &amp; sensor loop</text>

        ${{rightBoxes}}
      </svg>
    `;

    document.getElementById("wiring-table").innerHTML = `
      <thead><tr><th>Component</th><th>Power Rail</th><th>Signal Connection</th><th>Notes</th></tr></thead>
      <tbody>
        ${{wRows.map((r) => `
          <tr>
            <td><strong>${{esc(r.component)}}</strong></td>
            <td>${{esc(r.power_rail)}}</td>
            <td>${{esc(r.signal_interface)}}</td>
            <td style="color:var(--muted);">${{esc(r.notes)}}</td>
          </tr>
        `).join("")}}
      </tbody>
    `;

    // Step 4: Plain-English firmware operating steps + raw code inspector
    const fwSteps = (P.firmware_state_machine && P.firmware_state_machine.length)
      ? P.firmware_state_machine
      : ["Power on and confirm safety sensors are clear.", "Press start to run automatic closed-loop speed control.", "Verify hardware fault lockout cuts power immediately when triggered."];
    document.getElementById("firmware-steps-list").innerHTML = fwSteps.map((s) => `<li>${{esc(s)}}</li>`).join("");

    document.getElementById("firmware-code").textContent = BF.firmware_cpp || "";
    document.getElementById("cad-code").textContent = BF.cad_python || "";

    // Human + Automated Agent Execution Cards for Steps 1-5 (no manual copy-paste!)
    const targetName = P.target_product_name || P.project_name;
    const renderHandoff = (elId, stepNum, humanText, agentText, btnLabel) => {{
      const statusId = `${{elId}}-status`;
      const btnId = `${{elId}}-run`;
      document.getElementById(elId).innerHTML = `
        <div class="handoff-box">
          <div class="handoff-head"><span class="role-pill">Human action</span></div>
          <p class="item-body" style="color:var(--ink);">${{esc(humanText)}}</p>
        </div>
        <div class="handoff-box handoff-agent">
          <div class="handoff-head">
            <span class="role-pill role-pill-agent">Automated agent</span>
            <button class="run-step-btn" type="button" id="${{btnId}}">${{esc(btnLabel)}}</button>
          </div>
          <p class="agent-prompt-txt">${{esc(agentText)}}</p>
          <div class="step-run-status" id="${{statusId}}"></div>
        </div>
      `;
      const btn = document.getElementById(btnId);
      const st = document.getElementById(statusId);
      btn.addEventListener("click", () => runStepAutomatically(stepNum, agentText, btn, st));
    }};

    renderHandoff(
      "handoff-1",
      1,
      "Approve checkout on the carts staged by your agent, then unbox the delivered parts on a clear workbench.",
      `Find in-stock parts matching all ${{(P.bom || []).length}} components in ${{targetName}}, swap drop-in equivalents if anything is unavailable, add them to supplier shopping carts, and return staged cart links for checkout approval.`,
      "Stage parts order"
    );
    renderHandoff(
      "handoff-2",
      2,
      "Approve the fabrication order staged by your agent, then bolt the delivered panels together and seat the perimeter sealing gaskets.",
      `Expand cad_starter.py for ${{targetName}} (${{enc.width_mm}} × ${{enc.depth_mm}} × ${{enc.height_mm}} mm, ${{enc.wall_mm}} mm wall) with exact fastener holes, ${{fanCount >= 2 ? fanCount + " circular " + fanDia + " mm fan cutouts, " : ""}}gasket flanges, and flat-pattern cut files; upload to a metal-cutting or 3D-printing shop and stage the quote.`,
      "Build & quote frame"
    );
    renderHandoff(
      "handoff-3",
      3,
      "Connect the power adapter, controller board, motors, sensors, and screen following the wiring illustration above—double-check polarity before plugging into wall power.",
      `Generate wiring_netlist.json and convert wiring_guide.csv for ${{targetName}} into a complete pin-mapped circuit schematic and two-layer circuit board layout with reverse-polarity protection.`,
      "Build wiring & board"
    );
    renderHandoff(
      "handoff-4",
      4,
      "Connect the microcontroller board to your computer with a cable, then verify the start button and deliberate fault shutoff once uploaded.",
      `Complete firmware_starter.cpp for ${{targetName}} with real sensor drivers, closed-loop speed control, display rendering, and hardware fault lockouts, then compile and upload to the connected board.`,
      "Build & upload code"
    );
    renderHandoff(
      "handoff-5",
      5,
      `Run the ${{(P.validation_tests || []).length}} bench validation tests on your assembled prototype and record measured output, decibels, power draw in watts, and any sealing or thermal findings.`,
      `Ingest measured bench test results into project.json for ${{targetName}}, upgrade unverified parameters to verified values, re-run physical sanity checks, and generate Revision 2 updates.`,
      "Verify & iterate"
    );

    const unknowns = (P.products || []).flatMap((p) => (p.unknowns || []).map((u) => `<li><strong>${{esc(p.name)}}:</strong> ${{esc(u)}}</li>`));
    document.getElementById("unknowns-list").innerHTML = unknowns.join("") || "<li>None logged.</li>";

    document.getElementById("validation-table").innerHTML = `
      <thead><tr><th>Test</th><th>Acceptance Criteria</th><th class="num">Est. Cost</th></tr></thead>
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
      `${{G.evidence.verified_claims}} verified · ${{G.evidence.inferred_claims}} inferred · ${{G.evidence.explicit_physical_unknowns}} unverified parameters`;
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
                    body = render_dashboard_html(load_project(projects[0])).encode("utf-8")
                else:
                    body = render_library_index_html(projects).encode("utf-8")
                self._send(200, "text/html; charset=utf-8", body)
                return

            if self.path.startswith("/project/"):
                slug = self.path.split("/project/", 1)[1].strip("/")
                pf = by_name.get(slug)
                if pf:
                    body = render_dashboard_html(load_project(pf)).encode("utf-8")
                    self._send(200, "text/html; charset=utf-8", body)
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

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/action":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(min(length, 65536)).decode("utf-8", errors="replace")
            try:
                body_json = json.loads(raw or "{}")
            except json.JSONDecodeError:
                self._send(400, "application/json; charset=utf-8", b'{"ok":false,"message":"Invalid JSON"}')
                return

            projects = discover_projects(target)
            by_name = {load_project(pf).project_name: pf for pf in projects}
            pf = by_name.get(body_json.get("project", "")) or (projects[0] if projects else None)
            if not pf:
                self._send(404, "application/json; charset=utf-8", b'{"ok":false,"message":"Project not found"}')
                return

            result = execute_local_action(pf, str(body_json.get("action", "")), body_json)
            self._send(200, "application/json; charset=utf-8", json.dumps(result).encode("utf-8"))

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}/"
    print(f"PhyRE Web Studio running at {url} (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped PhyRE Web Studio.")
    finally:
        server.server_close()
