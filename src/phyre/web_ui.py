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


def _default_step_instruction(project: PhysicalProject, step: int) -> str:
    """Generate the backend autonomous agent instruction from project data."""
    name = project.target_product_name or project.project_name
    enc = project.enclosure
    if step == 1:
        return (
            f"Read order_manifest.json for {name} ({len(project.bom)} parts), verify in-stock "
            "availability, swap drop-in equivalents if unavailable, add items to supplier shopping "
            "carts, and return staged cart links for checkout approval."
        )
    if step == 2:
        return (
            f"Expand cad_starter.py for {name} ({enc.width_mm} x {enc.depth_mm} x {enc.height_mm} mm, "
            f"{enc.wall_mm} mm wall) with exact fastener holes, component cutouts, gasket flanges, "
            "and flat-pattern cut files; upload to a fabrication shop and stage the quote."
        )
    if step == 3:
        return (
            f"Convert wiring_netlist.json and wiring_guide.csv for {name} into a complete "
            "pin-mapped circuit schematic and two-layer circuit board layout with reverse-polarity "
            "protection and enclosure mounting holes."
        )
    if step == 4:
        return (
            f"Complete controller_sketch/controller_sketch.ino for {name} with real sensor drivers, "
            "closed-loop speed control, display output, and hardware fault lockouts, then compile "
            "and upload to the connected board."
        )
    if step == 5:
        return (
            f"Ingest measured bench test results into project.json for {name}, upgrade unverified "
            "parameters to verified values, re-run physical sanity checks, and generate Revision 2 updates."
        )
    return f"Execute build automation step {step} for {name}."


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
        instruction = str(data.get("instruction", "")).strip() or _default_step_instruction(project, step)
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

    /* Quiet one-click automation button (no AI prompt wall) */
    .auto-btn {
      appearance: none;
      border: 1px solid var(--ink);
      background: var(--ink);
      color: #ffffff;
      padding: 8px 14px;
      border-radius: 8px;
      font-size: 0.8rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: opacity 0.12s ease;
    }
    .auto-btn:hover { opacity: 0.86; }
    .auto-btn:disabled { opacity: 0.5; cursor: wait; }
    .step-status {
      display: none;
      margin-bottom: 16px;
      padding: 10px 14px;
      border-radius: 8px;
      font-size: 0.82rem;
      font-weight: 500;
      background: var(--green-bg);
      color: var(--green);
      border: 1px solid #bbf7d0;
    }
    .step-status.show { display: block; }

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

    /* Visual Panel Cut Sheet (4 compact pictorial cards) */
    .cut-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 10px;
      margin-top: 14px;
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
    <!-- VIEW 1: VISUAL IKEA-STYLE BUILD MANUAL (FOR THE HUMAN) -->
    <div id="view-manual" class="view-panel active">
      <div class="cover">
        <div>
          <div class="cover-kicker" id="cover-kicker"></div>
          <h1 id="cover-title"></h1>
          <p class="cover-sub" id="cover-sub"></p>
        </div>
        <div class="trust-row" id="trust-row"></div>
      </div>

      <!-- PAGE 0: PARTS & TOOLS -->
      <section class="manual-page" id="step-0">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge step-badge-outline">✓</span>
            <div>
              <h2 class="page-title">Parts &amp; tools before you start</h2>
              <p class="page-sub" id="parts-sub"></p>
            </div>
          </div>
          <button class="auto-btn" type="button" data-step="1">Stage parts order</button>
        </div>
        <div class="step-status" id="status-step-1"></div>
        <div class="tools-strip" id="tools-strip"></div>
        <div class="parts-visual-grid" id="parts-visual-grid"></div>
      </section>

      <!-- STEP 1: FRAME ASSEMBLY (INTERACTIVE EXPLODED / ASSEMBLED 3D) -->
      <section class="manual-page" id="step-1">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">1</span>
            <div>
              <h2 class="page-title">Assemble the outer frame</h2>
              <p class="page-sub" id="frame-sub"></p>
            </div>
          </div>
          <button class="auto-btn" type="button" data-step="2">Build &amp; quote frame</button>
        </div>
        <div class="step-status" id="status-step-2"></div>
        <div class="diagram-frame">
          <div class="viewer-controls">
            <button class="view-pill active" type="button" id="btn-assembled">Assembled</button>
            <button class="view-pill" type="button" id="btn-exploded">Exploded</button>
          </div>
          <canvas id="viewer-3d" width="760" height="340"></canvas>
          <div class="diagram-caption">Drag to rotate · Switch between Assembled and Exploded views · Dimensions in millimeters</div>
        </div>
        <div class="cut-grid" id="cut-grid"></div>
      </section>

      <!-- STEP 2: MOUNT MOVING PARTS, FILTERS & SEALS -->
      <section class="manual-page" id="step-2">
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
      <section class="manual-page" id="step-3">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">3</span>
            <div>
              <h2 class="page-title">Connect power &amp; wiring</h2>
              <p class="page-sub">Solid lines carry power. Dashed lines carry control and sensor signals.</p>
            </div>
          </div>
          <button class="auto-btn" type="button" data-step="3">Build wiring &amp; board</button>
        </div>
        <div class="step-status" id="status-step-3"></div>
        <div class="diagram-frame">
          <div id="wiring-svg-wrap"></div>
          <div class="safety-bar">⚠ Check positive (+) and negative (−) polarity before plugging into wall power.</div>
        </div>
        <details>
          <summary><span>Pin-by-pin wiring table</span></summary>
          <div class="details-body">
            <div class="table-wrap"><table id="wiring-table"></table></div>
          </div>
        </details>
      </section>

      <!-- STEP 4: LOAD PROGRAM & TEST POWER -->
      <section class="manual-page" id="step-4">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">4</span>
            <div>
              <h2 class="page-title">Load controller program &amp; power on</h2>
              <p class="page-sub">Connect the controller board by cable, upload the program, and test the safety shutoff.</p>
            </div>
          </div>
          <button class="auto-btn" type="button" data-step="4">Build &amp; upload code</button>
        </div>
        <div class="step-status" id="status-step-4"></div>
        <div class="diagram-frame" id="program-svg-wrap"></div>
        <div class="micro-steps" id="firmware-micro-steps"></div>
      </section>

      <!-- STEP 5: VERIFY ON YOUR DESK -->
      <section class="manual-page" id="step-5">
        <div class="page-head">
          <div class="page-title-wrap">
            <span class="step-badge">5</span>
            <div>
              <h2 class="page-title">Measure on your desk &amp; verify</h2>
              <p class="page-sub" id="verify-sub"></p>
            </div>
          </div>
          <button class="auto-btn" type="button" data-step="5">Verify &amp; iterate</button>
        </div>
        <div class="step-status" id="status-step-5"></div>
        <div class="verify-grid" id="verify-grid"></div>
      </section>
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
    document.getElementById("trust-row").innerHTML = `
      <span class="pill ${physOk ? "pill-green" : ps.passed ? "pill-amber" : "pill-red"}">
        <span class="dot"></span>${physOk ? "Fit & physics verified" : ps.passed ? ps.warning_count + " physics warning" : ps.error_count + " fit error"}
      </span>
      <span class="pill ${ftoOk ? "pill-green" : "pill-red"}">
        <span class="dot"></span>${ftoOk ? "Patents clear" : fto.blockers.length + " patent blocker"}
      </span>
      <span class="pill">Prototype parts: ${usd(bom.prototype_1_unit_usd)}</span>
    `;

    // Minimalist monochrome IKEA SVG icons by part type
    const partIconSvg = (text) => {
      const t = (text || "").toLowerCase();
      if (/fan|blower|impeller/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.2"/><path d="M12 3c2 2.5 2 5 0 6.8M21 12c-2.5 2-5 2-6.8 0M12 21c-2-2.5-2-5 0-6.8M3 12c2.5-2 5-2 6.8 0"/></svg>`;
      }
      if (/filter|hepa|carbon|membrane|cartridge/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 3v18M12 3v18M16 3v18M4 9h16M4 15h16"/></svg>`;
      }
      if (/power|adapter|psu|battery/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M9 3v5M15 3v5M7 8h10v4a5 5 0 0 1-10 0V8zM12 17v4"/></svg>`;
      }
      if (/controller|microcontroller|esp32|board|pcba|driver/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/></svg>`;
      }
      if (/sensor|laser|particle|tds|temp|thermo/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="12" cy="12" r="3"/><path d="M7.5 7.5a6.5 6.5 0 0 0 0 9M16.5 7.5a6.5 6.5 0 0 1 0 9M4.5 4.5a10.5 10.5 0 0 0 0 15M19.5 4.5a10.5 10.5 0 0 1 0 15"/></svg>`;
      }
      if (/display|oled|screen|encoder|dial|button|ui/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 20h8M12 17v3"/></svg>`;
      }
      if (/frame|enclosure|chassis|sheet|housing|aluminum|steel|panel/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zM12 12l8-4.5M12 12v9M12 12L4 7.5"/></svg>`;
      }
      if (/gasket|seal|foam|o-ring|magnet/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><rect x="4" y="4" width="16" height="16" rx="4"/><rect x="8" y="8" width="8" height="8" rx="2" stroke-dasharray="2 2"/></svg>`;
      }
      if (/switch|interlock|safety|fuse/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="6" cy="14" r="2.2"/><circle cx="18" cy="14" r="2.2"/><path d="M8 13l8-5"/></svg>`;
      }
      if (/pump|valve|tube|tank|water/.test(t)) {
        return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><path d="M12 3s6 6.5 6 11a6 6 0 1 1-12 0c0-4.5 6-11 6-11z"/></svg>`;
      }
      return `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.6"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5"/></svg>`;
    };

    // PAGE 0: Tools + Parts Visual Grid
    const bomItems = P.bom || [];
    document.getElementById("parts-sub").textContent =
      `${bomItems.length} parts · Estimated single-prototype total: ${usd(bom.prototype_1_unit_usd)}`;

    const tools = [
      { name: "Screwdriver", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.7-3.7a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9l-3.7 3.7z"/></svg>` },
      { name: "Data cable", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><path d="M6 7h12v5a6 6 0 0 1-12 0V7zM9 3v4M15 3v4M12 18v3"/></svg>` },
      { name: "Measuring tape", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><rect x="3" y="8" width="18" height="8" rx="1.5"/><path d="M7 8v3M11 8v4M15 8v3M19 8v3"/></svg>` },
      { name: "Multimeter", svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#18181b" stroke-width="1.8"><rect x="5" y="3" width="14" height="18" rx="2"/><rect x="8" y="6" width="8" height="4"/><circle cx="12" cy="15" r="2.5"/></svg>` },
    ];
    document.getElementById("tools-strip").innerHTML =
      `<span class="tools-label">Tools needed</span>` +
      tools.map((t) => `<span class="tool-chip">${t.svg}${esc(t.name)}</span>`).join("");

    document.getElementById("parts-visual-grid").innerHTML = bomItems.map((b) => `
      <div class="part-tile">
        <div class="part-icon-box">${partIconSvg(b.item + " " + b.subsystem)}</div>
        <div style="min-width:0;">
          <div class="part-top">
            <span class="part-qty">${b.proto_qty}×</span>
            <a class="buy-link" href="${esc(BUY[b.item] || "#")}" target="_blank" rel="noopener noreferrer">${usd(b.proto_qty * b.proto_unit_usd)} · Buy ↗</a>
          </div>
          <div class="part-name">${esc(b.item)}</div>
          <div class="part-spec" title="${esc(b.specification)}">${esc(b.specification)}</div>
        </div>
      </div>
    `).join("");

    // Detect geometry features from BOM
    const fanItem = bomItems.find((b) => /fan/i.test(b.item + " " + b.specification));
    const fanMatch = fanItem ? (fanItem.item + " " + fanItem.specification).match(/(\d+)\s*[xX×]\s*(\d{2,3})\s*mm/) : null;
    const fanCount = fanMatch ? Number(fanMatch[1]) : 0;
    const fanDia = fanMatch ? Number(fanMatch[2]) : 0;
    const filterItem = bomItems.find((b) => /filter|hepa|carbon|panel/i.test(b.item + " " + b.specification));
    const hasSidePanels = bomItems.some((b) => b.proto_qty >= 2 && /filter|panel/i.test(b.item + " " + b.specification));

    // STEP 1: Interactive 3D Frame (Assembled <-> Exploded IKEA Animation)
    document.getElementById("frame-sub").textContent =
      `Six flat panels form a ${enc.width_mm} × ${enc.depth_mm} × ${enc.height_mm} mm enclosure (${enc.wall_mm} mm wall).`;

    const canvas = document.getElementById("viewer-3d");
    const ctx = canvas.getContext("2d");
    let yaw = -0.62;
    let pitch = 0.40;
    let explodeTarget = 0;
    let explodeCurrent = 0;

    const project3D = (x, y, z, scale, cx, cy) => {
      const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
      const cosP = Math.cos(pitch), sinP = Math.sin(pitch);
      const x1 = x * cosY - z * sinY;
      const z1 = x * sinY + z * cosY;
      const y2 = y * cosP - z1 * sinP;
      const z2 = y * sinP + z1 * cosP;
      return [cx + x1 * scale, cy - y2 * scale, z2];
    };

    const draw3D = () => {
      const W = canvas.width, H = canvas.height;
      ctx.clearRect(0, 0, W, H);
      const w = enc.width_mm, d = enc.depth_mm, h = enc.height_mm;
      const maxDim = Math.max(w, d, h, 100);
      const spread = explodeCurrent * maxDim * 0.24;
      const scale = (Math.min(W, H) * (explodeCurrent > 0.05 ? 0.41 : 0.52)) / maxDim;
      const cx = W * 0.5, cy = H * 0.53;
      const hw = w / 2, hh = h / 2, hd = d / 2;

      const panels = [
        {
          id: "D",
          fill: "rgba(228,228,231,0.45)",
          pts: [[-hw, -hh - spread, -hd], [hw, -hh - spread, -hd], [hw, -hh - spread, hd], [-hw, -hh - spread, hd]],
          guideFrom: [0, -hh, 0],
          guideTo: [0, -hh - spread, 0],
          labelPos: [0, -hh - spread, hd + 18],
        },
        {
          id: "C",
          fill: "rgba(244,244,242,0.8)",
          pts: [[-hw, -hh, -hd - spread], [hw, -hh, -hd - spread], [hw, hh, -hd - spread], [-hw, hh, -hd - spread]],
          guideFrom: [0, 0, -hd],
          guideTo: [0, 0, -hd - spread],
          labelPos: null,
        },
        {
          id: "B",
          fill: "rgba(235,233,230,0.72)",
          pts: [[-hw - spread, -hh, -hd], [-hw - spread, -hh, hd], [-hw - spread, hh, hd], [-hw - spread, hh, -hd]],
          guideFrom: [-hw, 0, 0],
          guideTo: [-hw - spread, 0, 0],
          sideBay: -hw - spread - 0.6,
          labelPos: [-hw - spread - 24, 0, 0],
        },
        {
          id: "B",
          fill: "rgba(235,233,230,0.72)",
          pts: [[hw + spread, -hh, -hd], [hw + spread, -hh, hd], [hw + spread, hh, hd], [hw + spread, hh, -hd]],
          guideFrom: [hw, 0, 0],
          guideTo: [hw + spread, 0, 0],
          sideBay: hw + spread + 0.6,
          labelPos: [hw + spread + 24, 0, 0],
        },
        {
          id: "C",
          fill: "rgba(250,250,249,0.78)",
          pts: [[-hw, -hh, hd + spread], [hw, -hh, hd + spread], [hw, hh, hd + spread], [-hw, hh, hd + spread]],
          guideFrom: [0, 0, hd],
          guideTo: [0, 0, hd + spread],
          labelPos: [0, 0, hd + spread + 22],
        },
        {
          id: "A",
          fill: "rgba(255,255,255,0.92)",
          pts: [[-hw, hh + spread, -hd], [hw, hh + spread, -hd], [hw, hh + spread, hd], [-hw, hh + spread, hd]],
          guideFrom: [0, hh, 0],
          guideTo: [0, hh + spread, 0],
          topFansY: hh + spread + 0.6,
          labelPos: [0, hh + spread + 24, 0],
        },
      ].map((p) => {
        const proj = p.pts.map(([x, y, z]) => project3D(x, y, z, scale, cx, cy));
        return { ...p, proj, zAvg: proj.reduce((s, pt) => s + pt[2], 0) / proj.length };
      }).sort((a, b) => a.zAvg - b.zAvg);

      // Draw dashed IKEA assembly guides when exploded
      if (explodeCurrent > 0.04) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "#a1a1aa";
        ctx.lineWidth = 1.1;
        panels.forEach((p) => {
          const a = project3D(...p.guideFrom, scale, cx, cy);
          const b = project3D(...p.guideTo, scale, cx, cy);
          ctx.beginPath();
          ctx.moveTo(a[0], a[1]);
          ctx.lineTo(b[0], b[1]);
          ctx.stroke();
        });
        ctx.restore();
      }

      // Draw each panel back-to-front
      panels.forEach((p) => {
        ctx.beginPath();
        p.proj.forEach((pt, k) => (k === 0 ? ctx.moveTo(pt[0], pt[1]) : ctx.lineTo(pt[0], pt[1])));
        ctx.closePath();
        ctx.fillStyle = p.fill;
        ctx.fill();
        ctx.strokeStyle = "#18181b";
        ctx.lineWidth = 1.45;
        ctx.stroke();

        // Top fan cutouts
        if (p.topFansY !== undefined && fanCount >= 2 && fanDia > 0) {
          let rows = 1;
          for (let r = 1; r <= Math.floor(Math.sqrt(fanCount)); r++) {
            if (fanCount % r === 0) rows = r;
          }
          const cols = fanCount / rows;
          const rad = fanDia * 0.44;
          for (let r = 0; r < rows; r++) {
            for (let c = 0; c < cols; c++) {
              const fx = -((cols - 1) * fanDia) / 2 + c * fanDia;
              const fz = -((rows - 1) * fanDia) / 2 + r * fanDia;
              ctx.beginPath();
              for (let a = 0; a <= 24; a++) {
                const ang = (a / 24) * Math.PI * 2;
                const pt = project3D(fx + Math.cos(ang) * rad, p.topFansY, fz + Math.sin(ang) * rad, scale, cx, cy);
                a === 0 ? ctx.moveTo(pt[0], pt[1]) : ctx.lineTo(pt[0], pt[1]);
              }
              ctx.strokeStyle = "#52525b";
              ctx.lineWidth = 1.15;
              ctx.stroke();
            }
          }
        }

        // Side intake bay openings
        if (p.sideBay !== undefined && hasSidePanels) {
          const m = 26;
          const bay = [
            [p.sideBay, -hh + m, -hd + m], [p.sideBay, -hh + m, hd - m],
            [p.sideBay, hh - m, hd - m], [p.sideBay, hh - m, -hd + m],
          ].map(([x, y, z]) => project3D(x, y, z, scale, cx, cy));
          ctx.beginPath();
          bay.forEach((pt, k) => (k === 0 ? ctx.moveTo(pt[0], pt[1]) : ctx.lineTo(pt[0], pt[1])));
          ctx.closePath();
          ctx.setLineDash([4, 3]);
          ctx.strokeStyle = "#71717a";
          ctx.lineWidth = 1.1;
          ctx.stroke();
          ctx.setLineDash([]);
        }
      });

      // Part letter callout bubbles when exploded, dimension labels when assembled
      if (explodeCurrent > 0.35) {
        const seen = new Set();
        panels.forEach((p) => {
          if (!p.labelPos || seen.has(p.id)) return;
          seen.add(p.id);
          const pt = project3D(...p.labelPos, scale, cx, cy);
          ctx.beginPath();
          ctx.arc(pt[0], pt[1], 11, 0, Math.PI * 2);
          ctx.fillStyle = "#ffffff";
          ctx.fill();
          ctx.strokeStyle = "#18181b";
          ctx.lineWidth = 1.5;
          ctx.stroke();
          ctx.font = "700 11px -apple-system, BlinkMacSystemFont, Inter, sans-serif";
          ctx.fillStyle = "#18181b";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(p.id, pt[0], pt[1] + 0.5);
        });
        ctx.textAlign = "left";
        ctx.textBaseline = "alphabetic";
      } else {
        ctx.font = "600 11.5px -apple-system, BlinkMacSystemFont, Inter, sans-serif";
        ctx.fillStyle = "#52525b";
        const midW = project3D(0, -hh - 26, hd + 20, scale, cx, cy);
        const midD = project3D(hw + 28, -hh - 16, 0, scale, cx, cy);
        const midH = project3D(-hw - 38, 0, hd, scale, cx, cy);
        ctx.fillText(`${w} mm`, midW[0] - 22, midW[1]);
        ctx.fillText(`${d} mm`, midD[0] - 10, midD[1]);
        ctx.fillText(`${h} mm`, midH[0] - 26, midH[1]);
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
    document.getElementById("btn-assembled").addEventListener("click", () => {
      document.getElementById("btn-assembled").classList.add("active");
      document.getElementById("btn-exploded").classList.remove("active");
      explodeTarget = 0;
      animateExplode();
    });
    document.getElementById("btn-exploded").addEventListener("click", () => {
      document.getElementById("btn-exploded").classList.add("active");
      document.getElementById("btn-assembled").classList.remove("active");
      explodeTarget = 1;
      animateExplode();
    });

    let dragging = false, lastX = 0, lastY = 0;
    canvas.addEventListener("pointerdown", (e) => { dragging = true; lastX = e.clientX; lastY = e.clientY; });
    window.addEventListener("pointerup", () => { dragging = false; });
    window.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      yaw += (e.clientX - lastX) * 0.01;
      pitch = Math.max(-1.1, Math.min(1.1, pitch + (e.clientY - lastY) * 0.01));
      lastX = e.clientX;
      lastY = e.clientY;
      draw3D();
    });
    draw3D();

    // Visual Panel Cut Sheet (4 pictorial cards beneath 3D viewer)
    const cutPanels = [
      {
        letter: "A",
        qty: "1×",
        name: "Top Plate",
        dim: `${enc.width_mm} × ${enc.depth_mm} mm`,
        note: fanCount >= 2 ? `${fanCount} circular openings (${fanDia} mm)` : "Top exhaust & control bezel",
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
      <thead><tr><th>Component</th><th>Power Rail</th><th>Signal Connection</th><th>Notes</th></tr></thead>
      <tbody>
        ${wRows.map((r) => `
          <tr>
            <td><strong>${esc(r.component)}</strong></td>
            <td>${esc(r.power_rail)}</td>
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
        <text x="410" y="140" text-anchor="middle" font-size="11.5" font-weight="600" fill="#18181b">2. Click Build &amp; upload code</text>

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

    // Wire all direct automated step buttons (no manual copy-paste, no AI prompt paragraphs)
    document.querySelectorAll(".auto-btn[data-step]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const stepNum = Number(btn.dataset.step);
        const statusEl = document.getElementById("status-step-" + stepNum);
        const orig = btn.textContent;
        btn.disabled = true;
        btn.textContent = "Running…";
        try {
          const resp = await fetch("/api/action", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "run_step", step: stepNum, project: P.project_name }),
          });
          const data = await resp.json();
          statusEl.textContent = data.message || "Completed.";
          statusEl.classList.add("show");
        } catch (_) {
          statusEl.textContent = "Start the local server (`phyre ui`) to run automated steps directly.";
          statusEl.classList.add("show");
        } finally {
          btn.disabled = false;
          btn.textContent = orig;
        }
      });
    });

    // SECONDARY TAB: ENGINEERING PROOF (clean, concise audit trail)
    const sanityIssues = (ps.issues || []).map((i) =>
      `<li><strong>${esc(i.severity)}:</strong> ${esc(i.summary)} — ${esc(i.detail)}</li>`
    ).join("");
    const physLimits = (P.physics_limits || []).map((l) => `<li>${esc(l)}</li>`).join("");
    document.getElementById("proof-sanity").innerHTML = `
      <div class="proof-top">
        <div class="proof-title">Geometry, Airflow &amp; Power Verification</div>
        <span class="pill ${physOk ? "pill-green" : ps.passed ? "pill-amber" : "pill-red"}">
          <span class="dot"></span>${physOk ? "Passed" : ps.passed ? ps.warning_count + " warning" : ps.error_count + " error"}
        </span>
      </div>
      ${sanityIssues
        ? `<ul class="plain-list" style="margin-bottom:10px;">${sanityIssues}</ul>`
        : `<p class="proof-body" style="margin-bottom:10px;">All declared components fit inside the ${enc.width_mm} × ${enc.depth_mm} × ${enc.height_mm} mm frame and pass loaded airflow and power checks.</p>`}
      ${physLimits ? `<div class="col-label" style="margin-top:12px;">Governing Physical Limits</div><ul class="plain-list">${physLimits}</ul>` : ""}
    `;

    document.getElementById("proof-patents").innerHTML = (fto.records || []).map((p) => {
      const clear = p.status === "CLEAR";
      return `
        <div class="proof-card">
          <div class="proof-top">
            <div class="proof-title">${esc(p.patent_number)} · ${esc(p.assignee)}</div>
            <span class="pill ${clear ? "pill-green" : "pill-red"}"><span class="dot"></span>${clear ? "Clear" : "Blocked"}</span>
          </div>
          <div class="proof-cols">
            <div><div class="col-label">Protected claim</div><p class="proof-body">${esc(p.independent_claim_summary)}</p></div>
            <div><div class="col-label">Element removed</div><p class="proof-body">${esc(p.design_around || "None")}</p></div>
          </div>
        </div>
      `;
    }).join("") || `<div class="proof-card"><p class="proof-body">No active patent conflicts recorded.</p></div>`;

    const decisionCards = (rt.records || []).map((r) => `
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
    `).join("");
    document.getElementById("proof-decisions").innerHTML = decisionCards || `<div class="proof-card"><p class="proof-body">No trade-off records logged.</p></div>`;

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
  </script>
</body>
</html>
"""


def render_dashboard_html(project: PhysicalProject) -> str:
    """Render a minimalist, IKEA-style visual build manual with secondary engineering proof."""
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
    title = html.escape(f"{project.target_product_name} — PhyRE Build Manual")
    return _DASHBOARD_TEMPLATE.replace("__TITLE__", title).replace("__DATA_JSON__", safe_json)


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
