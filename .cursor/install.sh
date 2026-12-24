#!/usr/bin/env bash
# Confirm the Cloud Agent toolchain after checkout. No repo packages to install.
set -euo pipefail

python3 - <<'PY'
import re
import shutil
import subprocess
import sys

def run(cmd: list[str]) -> str:
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return (result.stdout or "") + (result.stderr or "")

def version_tuple(text: str) -> tuple[int, ...]:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not match:
        raise SystemExit(f"could not parse version from: {text!r}")
    return tuple(int(part) for part in match.groups(default="0"))

for tool in (
    "kicad",
    "kicad-cli",
    "python3",
    "git",
    "gh",
    "freerouting",
    "java",
    "ngspice",
    "pdftotext",
    "pdfinfo",
):
    if shutil.which(tool) is None:
        raise SystemExit(f"missing required tool: {tool}")

for module in ("jsonschema", "referencing", "yaml"):
    run(["python3", "-c", f"import {module}"])

from pathlib import Path

kicad_cfg = Path.home() / ".config" / "kicad" / "10.0"
for table in ("fp-lib-table", "sym-lib-table"):
    path = kicad_cfg / table
    if not path.is_file():
        raise SystemExit(f"missing KiCad global library table: {path}")

kicad_cli = run(["kicad-cli", "--version"])
if version_tuple(kicad_cli) < (10, 0, 9):
    raise SystemExit(f"KiCad 10.0.9+ required, got: {kicad_cli.strip()}")

pcbnew_version = run(["python3", "-c", "import pcbnew; print(pcbnew.Version())"])
if version_tuple(pcbnew_version) < (10, 0, 9):
    raise SystemExit(f"pcbnew 10.0.9+ required, got: {pcbnew_version.strip()}")

java_version = run(["java", "-version"])
if version_tuple(java_version) < (25, 0, 0):
    raise SystemExit(f"JDK 25+ required, got: {java_version.strip()}")

freerouting = run(["freerouting", "--help"])
if version_tuple(freerouting) < (2, 6, 0):
    raise SystemExit(f"Freerouting 2.6+ required, got: {freerouting.strip()}")

print("kicad-cli:", kicad_cli.strip().splitlines()[0])
print("pcbnew:", pcbnew_version.strip())
print("python3:", sys.version.split()[0])
print("git:", run(["git", "--version"]).strip())
print("gh:", run(["gh", "--version"]).strip().splitlines()[0])
print("java:", java_version.strip().splitlines()[0])
print("freerouting:", next(line.strip() for line in freerouting.splitlines() if "Freerouting" in line))
ngspice_version = run(["ngspice", "--version"])
print("ngspice:", next(line.strip() for line in ngspice_version.splitlines() if "ngspice-" in line))
print("pdftotext:", run(["pdftotext", "-v"]).strip().splitlines()[0])
print("pdfinfo:", run(["pdfinfo", "-v"]).strip().splitlines()[0])
print("jsonschema:", run(["python3", "-c", "import importlib.metadata; print(importlib.metadata.version('jsonschema'))"]).strip())
print("yaml:", run(["python3", "-c", "import yaml; print(yaml.__version__)"]).strip())
PY
