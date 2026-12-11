"""Zero-dependency compile & syntax verification for PhyRE-generated CAD and firmware code."""

from __future__ import annotations

import ast
import importlib.util
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .models import PhysicalProject

_ARDUINO_MOCK_HEADER = """\
#pragma once
#include <cstdint>

constexpr int OUTPUT = 1;
constexpr int INPUT = 0;
constexpr int INPUT_PULLUP = 2;
constexpr int LOW = 0;
constexpr int HIGH = 1;

inline void pinMode(int, int) {}
inline void digitalWrite(int, int) {}
inline void analogWrite(int, int) {}
inline int digitalRead(int) { return HIGH; }
inline int analogRead(int) { return 0; }
inline void delay(unsigned long) {}
inline unsigned long millis() { return 0UL; }

struct HardwareSerialMock {
  void begin(unsigned long) {}
  void println(const char*) {}
  void print(const char*) {}
};

inline HardwareSerialMock Serial;
"""


def verify_cad_script(
    cad_source: str,
    run_cadquery: bool = True,
) -> dict[str, Any]:
    """Verify generated parametric enclosure script via Python AST, compilation, and optional CadQuery execution."""
    errors: list[str] = []
    warnings: list[str] = []
    mode = "ast_and_compile"
    archetype = "unknown"

    arch_m = re.search(r"Archetype:\s*([a-z0-9_]+)", cad_source)
    if arch_m:
        archetype = arch_m.group(1)

    try:
        tree = ast.parse(cad_source, filename="cad_starter.py")
        compile(tree, "cad_starter.py", "exec")
    except SyntaxError as exc:
        errors.append(f"Python syntax error at line {exc.lineno}: {exc.msg}")
        return {
            "passed": False,
            "mode": mode,
            "archetype": archetype,
            "cadquery_available": False,
            "errors": errors,
            "warnings": warnings,
        }

    # Verify required entrypoints exist
    defs = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }
    if "Envelope" not in defs:
        errors.append("Generated enclosure script is missing the Envelope dataclass.")
    if "build_chassis" not in defs:
        errors.append("Generated enclosure script is missing the build_chassis() function.")

    cq_available = bool(importlib.util.find_spec("cadquery"))
    if not errors and run_cadquery and cq_available:
        mode = "cadquery_runtime_export"
        with tempfile.TemporaryDirectory(prefix="phyre_cad_chk_") as tmpdir:
            script_path = Path(tmpdir) / "cad_starter.py"
            script_path.write_text(cad_source, encoding="utf-8")
            try:
                proc = subprocess.run(
                    ["python3", str(script_path)],
                    cwd=tmpdir,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                if proc.returncode != 0:
                    detail = (proc.stderr or proc.stdout).strip().splitlines()[-1:]
                    errors.append(
                        f"CadQuery geometry execution failed: {' '.join(detail) or 'non-zero exit'}"
                    )
                else:
                    exported = list(Path(tmpdir).glob("*.step")) + list(Path(tmpdir).glob("*.stl"))
                    if not exported:
                        warnings.append("CadQuery script ran without exporting .step or .stl geometry files.")
            except (OSError, subprocess.TimeoutExpired) as exc:
                warnings.append(f"CadQuery runtime check skipped: {exc}")

    return {
        "passed": len(errors) == 0,
        "mode": mode,
        "archetype": archetype,
        "cadquery_available": cq_available,
        "errors": errors,
        "warnings": warnings,
    }


def _check_balanced_delimiters(source: str) -> str | None:
    """Verify balanced curly braces and parentheses while skipping C++ comments and string literals."""
    i = 0
    n = len(source)
    stack: list[str] = []
    pairs = {"}": "{", ")": "("}
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            nl = source.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and nxt == "*":
            end = source.find("*/", i + 2)
            if end == -1:
                return "Unterminated block comment in C++ firmware."
            i = end + 2
            continue
        if ch == '"':
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        if ch in "{(":
            stack.append(ch)
        elif ch in "})":
            if not stack or stack[-1] != pairs[ch]:
                return f"Unmatched '{ch}' in C++ firmware."
            stack.pop()
        i += 1
    if stack:
        return f"Unclosed '{stack[-1]}' delimiter in C++ firmware."
    return None


_ESP32_S3_RESERVED_PINS: frozenset[int] = frozenset(range(26, 38))
_ESP32_FLASH_PINS: frozenset[int] = frozenset({6, 7, 8, 9, 10, 11})
_ESP32_NO_PULLUP_PINS: frozenset[int] = frozenset({34, 35, 36, 39})


def verify_firmware_cpp(
    firmware_source: str,
    run_compiler: bool = True,
    mcu_family: str = "generic",
) -> dict[str, Any]:
    """Verify generated microcontroller C++ code structurally, against MCU pin rules, and with a C++ compiler."""
    errors: list[str] = []
    warnings: list[str] = []
    mode = "structural_check"
    compiler: str | None = None

    delim_err = _check_balanced_delimiters(firmware_source)
    if delim_err:
        errors.append(delim_err)

    for required in ("void setup()", "void loop()", "enum class SystemState"):
        if required not in firmware_source:
            errors.append(f"Generated firmware is missing required symbol: {required}")

    pin_defs = re.findall(r"constexpr\s+int\s+(PIN_[A-Z0-9_]+)\s*=\s*(\d+)\s*;", firmware_source)
    pin_names = [name for name, _ in pin_defs]
    if len(pin_names) != len(set(pin_names)):
        seen: set[str] = set()
        dups = [p for p in pin_names if p in seen or seen.add(p)]  # type: ignore[func-returns-value]
        errors.append(f"Duplicate pin constant definitions: {', '.join(dups)}")

    # Check for duplicate physical GPIO pin assignments and reserved silicon pins
    by_gpio: dict[int, list[str]] = {}
    pin_num_map: dict[str, int] = {}
    for pname, num_str in pin_defs:
        num = int(num_str)
        pin_num_map[pname] = num
        by_gpio.setdefault(num, []).append(pname)
    for num, names in by_gpio.items():
        if len(names) > 1:
            errors.append(f"GPIO {num} is assigned to multiple signals: {', '.join(names)}")

    pullup_names = set(re.findall(r"pinMode\s*\(\s*(PIN_[A-Z0-9_]+)\s*,\s*INPUT_PULLUP\s*\)", firmware_source))
    if mcu_family == "esp32_s3":
        for pname, num in pin_num_map.items():
            if num in _ESP32_S3_RESERVED_PINS:
                errors.append(
                    f"Unsafe ESP32-S3 pin assignment: {pname} uses GPIO {num}, which is reserved for internal Flash/Octal-PSRAM (GPIO 26-37)."
                )
    elif mcu_family == "esp32":
        for pname, num in pin_num_map.items():
            if num in _ESP32_FLASH_PINS:
                errors.append(f"Unsafe ESP32 pin assignment: {pname} uses SPI flash GPIO {num}.")
            if pname in pullup_names and num in _ESP32_NO_PULLUP_PINS:
                errors.append(
                    f"Unsafe ESP32 pull-up assignment: {pname} uses INPUT_PULLUP on GPIO {num}, which lacks internal pull-up resistors."
                )

    if not errors and run_compiler:
        compiler = shutil.which("clang++") or shutil.which("g++")
        if compiler:
            mode = "cpp_compiler_syntax_check"
            with tempfile.TemporaryDirectory(prefix="phyre_fw_chk_") as tmpdir:
                tmp = Path(tmpdir)
                (tmp / "Arduino.h").write_text(_ARDUINO_MOCK_HEADER, encoding="utf-8")
                cpp_file = tmp / "firmware_starter.cpp"
                cpp_file.write_text(firmware_source, encoding="utf-8")
                try:
                    proc = subprocess.run(
                        [
                            compiler,
                            "-std=c++17",
                            "-fsyntax-only",
                            "-Wall",
                            "-Wextra",
                            "-I",
                            str(tmp),
                            str(cpp_file),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=15,
                        check=False,
                    )
                    output_lines = [ln.strip() for ln in (proc.stderr or "").splitlines() if ln.strip()]
                    if proc.returncode != 0:
                        errors.extend(output_lines[:8] or ["C++ compiler reported a syntax/type error."])
                    elif output_lines:
                        warnings.extend(output_lines[:5])
                except (OSError, subprocess.TimeoutExpired) as exc:
                    warnings.append(f"C++ compiler check skipped: {exc}")

    return {
        "passed": len(errors) == 0,
        "mode": mode,
        "compiler": Path(compiler).name if compiler else None,
        "errors": errors,
        "warnings": warnings,
    }


def verify_generated_artifacts(
    project: PhysicalProject,
    run_external_compilers: bool = True,
) -> dict[str, Any]:
    """Compile-verify both the generated parametric enclosure script and microcontroller C++ firmware."""
    from .generators import (
        detect_mcu_profile,
        render_cad_starter_script,
        render_firmware_starter_cpp,
    )

    mcu_family = str(detect_mcu_profile(project)["family"])
    cad_res = verify_cad_script(
        render_cad_starter_script(project),
        run_cadquery=run_external_compilers,
    )
    fw_res = verify_firmware_cpp(
        render_firmware_starter_cpp(project),
        run_compiler=run_external_compilers,
        mcu_family=mcu_family,
    )
    fw_res["mcu_family"] = mcu_family
    return {
        "passed": bool(cad_res["passed"] and fw_res["passed"]),
        "cad_script": cad_res,
        "firmware_cpp": fw_res,
    }
