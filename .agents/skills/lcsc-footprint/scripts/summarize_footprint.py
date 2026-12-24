#!/usr/bin/env python3
"""Summarize pads and 3D model paths from a KiCad footprint file.

Usage:
  python3 summarize_footprint.py FOOTPRINT.kicad_mod
  python3 summarize_footprint.py DIR/*.kicad_mod

Reads both KiCad 10 `(footprint ...)` files and older `(module ...)` files
written by easyeda2kicad. Prints pad numbers, types, positions, sizes, and
model paths. Standard library only. Read-only.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PAD_RE = re.compile(
    r'\(pad\s+"?([^"\s)]+)"?\s+(\S+)\s+(\S+)\s+'
    r"\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\)\s+"
    r"\(size\s+([-\d.]+)\s+([-\d.]+)\)",
)
MODEL_RE = re.compile(r'\(model\s+"?([^"\n)]+)"?')
NAME_RE = re.compile(r'\((?:footprint|module)\s+"?([^"\s)]+)"?')
LCSC_RE = re.compile(r'\(property\s+"LCSC Part"\s+"([^"]+)"\)')


def summarize(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    name_match = NAME_RE.search(text)
    name = name_match.group(1) if name_match else path.stem
    lcsc_match = LCSC_RE.search(text)
    lines = [f"{path}: {name}"]
    if lcsc_match:
        lines.append(f"  LCSC: {lcsc_match.group(1)}")
    pads = PAD_RE.findall(text)
    lines.append(f"  pads: {len(pads)}")
    for number, pad_type, shape, x, y, sx, sy in pads:
        lines.append(
            f"    {number} {pad_type} {shape} at ({x}, {y}) size ({sx}, {sy})"
        )
    models = MODEL_RE.findall(text)
    if models:
        for model in models:
            lines.append(f"  model: {model}")
    else:
        lines.append("  model: none")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    missing = [path for path in args.paths if not path.is_file()]
    if missing:
        for path in missing:
            print(f"missing: {path}", file=sys.stderr)
        return 2
    for path in args.paths:
        print(summarize(path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
