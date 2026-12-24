#!/usr/bin/env python3
"""Download LCSC footprints for the capture-board BOM LCSC numbers.

Usage:
  python3 fetch_bom_footprints.py
  python3 fetch_bom_footprints.py --out hardware/lib/lcsc.pretty

Reads LCSC numbers from hardware/variant-*/fab/*-BOM.csv, downloads each
footprint with easyeda2kicad into a scratch directory, strips absolute 3D
model paths, and writes one file per LCSC number. Standard library plus the
separately installed easyeda2kicad tool.
"""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
MODEL_BLOCK_RE = re.compile(r"\n\t\(model\s+.*?\n\t\)", re.S)
LCSC_PROP_RE = re.compile(r'\(property\s+"LCSC Part"\s+"[^"]+"\)')


def bom_lcsc_ids() -> list[str]:
    ids: set[str] = set()
    for path in sorted(REPO.glob("hardware/variant-*/fab/*-BOM.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                lcsc = (row.get("LCSC") or "").strip()
                if lcsc:
                    ids.add(lcsc)
    return sorted(ids)


def strip_models(text: str, lcsc: str) -> str:
    text = MODEL_BLOCK_RE.sub("", text)
    if not LCSC_PROP_RE.search(text):
        text = text.replace(
            "(attr smd)",
            f'(attr smd)\n\t(property "LCSC Part" "{lcsc}")',
            1,
        )
    if not text.endswith("\n"):
        text += "\n"
    return text


def fetch_one(lcsc: str, scratch: Path) -> Path:
    out = scratch / lcsc
    cmd = [
        sys.executable,
        "-m",
        "easyeda2kicad",
        "--footprint",
        f"--lcsc_id={lcsc}",
        f"--output={out}",
        "--overwrite",
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    pretty = Path(str(out) + ".pretty")
    files = sorted(pretty.glob("*.kicad_mod"))
    if len(files) != 1:
        raise RuntimeError(f"{lcsc}: expected one footprint, found {len(files)}")
    return files[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO / "hardware" / "lib" / "lcsc.pretty",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    ok: list[str] = []
    failed: list[str] = []
    with tempfile.TemporaryDirectory(prefix="lcsc-fp-") as tmp:
        scratch = Path(tmp)
        for lcsc in bom_lcsc_ids():
            try:
                src = fetch_one(lcsc, scratch)
                dest = args.out / f"{lcsc}.kicad_mod"
                dest.write_text(strip_models(src.read_text(encoding="utf-8"), lcsc), encoding="utf-8")
                ok.append(lcsc)
                print(f"saved {dest.name} from {src.name}")
            except (subprocess.CalledProcessError, RuntimeError, OSError) as exc:
                failed.append(lcsc)
                detail = ""
                if isinstance(exc, subprocess.CalledProcessError):
                    detail = (exc.stderr or exc.stdout or "").strip().splitlines()[-1:]
                    detail = f" ({detail[0]})" if detail else ""
                print(f"failed {lcsc}{detail}", file=sys.stderr)

    print(f"saved {len(ok)} footprints; failed {len(failed)}")
    if failed:
        print("failed: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
