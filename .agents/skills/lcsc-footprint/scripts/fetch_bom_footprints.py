#!/usr/bin/env python3
"""Download, upgrade, and clean LCSC footprints for capture-board BOM parts.

Usage:
  python3 fetch_bom_footprints.py
  python3 fetch_bom_footprints.py --lcsc-id C1732 C7302
  python3 fetch_bom_footprints.py --patch-existing
  python3 fetch_bom_footprints.py --out hardware/lib/lcsc.pretty

Reads LCSC numbers from hardware/variant-*/fab/*-BOM.csv (or --lcsc-id),
downloads each footprint with easyeda2kicad into a scratch directory, strips
3D model blocks using a balanced S-expression parser, upgrades to KiCad 10
format via kicad-cli, and fixes systematic easyeda2kicad issues (mis-tagged
through_hole attributes on SMD parts, Layer 99 body outlines mapped to
F.CrtYd instead of F.Fab, missing pad-enclosing courtyards, tiny silkscreen
origin dots, sub-0.15 mm silkscreen lines, and degenerate zero-area polygons).
Standard library plus the separately installed easyeda2kicad and kicad-cli tools.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[4]
COURTYARD_MARGIN_MM = 0.25
MIN_SILK_WIDTH_MM = 0.15
STROKE_WIDTH_RE = re.compile(r"(\(stroke\s*\n?\s*\(width\s+)([-\d.]+)(\))")
LAYER_CRTYD_RE = re.compile(r'\(layer\s+"F\.CrtYd"\)')
AT_RE = re.compile(r"\(at\s+[-\d.]+\s+[-\d.]+(?:\s+[-\d.]+)?\)")


def parse_sexp(text: str, source: str = "<input>") -> list[Any]:
    """Parse a single S-expression string into nested Python lists/strings."""
    tokens: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch in "()":
            tokens.append(ch)
            i += 1
        elif ch == '"':
            i += 1
            chars: list[str] = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt == "n":
                        chars.append("\n")
                    elif nxt == "t":
                        chars.append("\t")
                    else:
                        chars.append(nxt)
                    i += 2
                else:
                    chars.append(text[i])
                    i += 1
            if i >= n:
                raise ValueError(f"{source}: unterminated string literal")
            i += 1
            tokens.append("".join(chars))
        else:
            start = i
            while i < n and not text[i].isspace() and text[i] not in "()\"":
                i += 1
            tokens.append(text[start:i])

    stack: list[list[Any]] = []
    root: list[Any] | None = None
    for tok in tokens:
        if tok == "(":
            node: list[Any] = []
            if stack:
                stack[-1].append(node)
            stack.append(node)
        elif tok == ")":
            if not stack:
                raise ValueError(f"{source}: unexpected ')'")
            finished = stack.pop()
            if not stack:
                if root is not None:
                    raise ValueError(f"{source}: multiple top-level expressions")
                root = finished
        else:
            if not stack:
                raise ValueError(f"{source}: unexpected token {tok!r} outside list")
            stack[-1].append(tok)

    if stack:
        raise ValueError(f"{source}: unbalanced '(' ({len(stack)} unclosed)")
    if root is None:
        raise ValueError(f"{source}: empty S-expression")
    return root


def iter_top_child_spans(text: str, source: str = "<input>") -> list[tuple[str, int, int]]:
    """Return (tag, start, end) character spans for each child list of the root expression."""
    spans: list[tuple[str, int, int]] = []
    depth = 0
    in_string = False
    child_start = -1
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "(":
            depth += 1
            if depth == 2:
                child_start = i
        elif ch == ")":
            if depth == 2 and child_start >= 0:
                tag_start = child_start + 1
                while tag_start < i and text[tag_start].isspace():
                    tag_start += 1
                tag_end = tag_start
                while tag_end < i and not text[tag_end].isspace() and text[tag_end] not in "()\"":
                    tag_end += 1
                spans.append((text[tag_start:tag_end], child_start, i + 1))
                child_start = -1
            depth -= 1
            if depth < 0:
                raise ValueError(f"{source}: unexpected ')'")
        i += 1
    if in_string:
        raise ValueError(f"{source}: unterminated string literal")
    if depth != 0:
        raise ValueError(f"{source}: unbalanced '(' ({depth} unclosed)")
    return spans


def first_child(node: list[Any], tag: str) -> list[Any] | None:
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == tag:
            return item
    return None


def child_nodes(node: list[Any], tag: str) -> list[list[Any]]:
    return [item for item in node[1:] if isinstance(item, list) and item and item[0] == tag]


def fmt_num(value: float) -> str:
    if abs(value) < 1e-9:
        value = 0.0
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if text != "-0" else "0"


def apply_span_edits(text: str, edits: list[tuple[int, int, str]]) -> str:
    """Apply non-overlapping (start, end, replacement) edits to text."""
    for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
        if replacement == "":
            # Also remove leading indentation/newline belonging to the deleted block.
            line_start = text.rfind("\n", 0, start)
            if line_start != -1 and text[line_start + 1 : start].strip() == "":
                start = line_start
        text = text[:start] + replacement + text[end:]
    return text


def strip_models_and_tag_lcsc(text: str, lcsc: str, source: str = "<input>") -> str:
    """Remove all (model ...) blocks and ensure an LCSC Part property exists."""
    spans = iter_top_child_spans(text, source)
    edits: list[tuple[int, int, str]] = []
    has_lcsc_prop = False
    insert_after_end = -1

    for tag, start, end in spans:
        if tag == "model":
            edits.append((start, end, ""))
        elif tag == "property":
            parsed = parse_sexp(text[start:end], source)
            if len(parsed) >= 3 and parsed[1] == "LCSC Part":
                has_lcsc_prop = True
            insert_after_end = end
        elif tag in ("attr", "layer") and insert_after_end < 0:
            insert_after_end = end

    if not has_lcsc_prop:
        prop_text = f'\n\t(property "LCSC Part" "{lcsc}")'
        if insert_after_end >= 0:
            edits.append((insert_after_end, insert_after_end, prop_text))
        else:
            close_idx = text.rfind(")")
            if close_idx < 0:
                raise ValueError(f"{source}: missing closing ')'")
            edits.append((close_idx, close_idx, prop_text + "\n"))

    text = apply_span_edits(text, edits)

    remaining_models = [tag for tag, _, _ in iter_top_child_spans(text, source) if tag == "model"]
    if remaining_models:
        raise RuntimeError(f"{source}: failed to strip {len(remaining_models)} model block(s)")

    if not text.endswith("\n"):
        text += "\n"
    return text


def polygon_area(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    total = 0.0
    for idx, (x1, y1) in enumerate(points):
        x2, y2 = points[(idx + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) * 0.5


def node_layer(parsed: list[Any]) -> str:
    layer_node = first_child(parsed, "layer")
    if layer_node and len(layer_node) >= 2 and isinstance(layer_node[1], str):
        return layer_node[1]
    return ""


def node_stroke_width(parsed: list[Any]) -> float | None:
    stroke = first_child(parsed, "stroke")
    if stroke is not None:
        width = first_child(stroke, "width")
        if width and len(width) >= 2:
            return float(width[1])
    width = first_child(parsed, "width")
    if width and len(width) >= 2:
        return float(width[1])
    return None


def pad_bbox(parsed: list[Any]) -> tuple[float, float, float, float] | None:
    at_node = first_child(parsed, "at")
    size_node = first_child(parsed, "size")
    if not at_node or len(at_node) < 3 or not size_node or len(size_node) < 3:
        return None
    px, py = float(at_node[1]), float(at_node[2])
    rot = float(at_node[3]) if len(at_node) >= 4 else 0.0
    sx, sy = float(size_node[1]), float(size_node[2])
    rad = math.radians(rot)
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    hx = 0.5 * (sx * cos_a + sy * sin_a)
    hy = 0.5 * (sx * sin_a + sy * cos_a)
    x0, y0, x1, y1 = px - hx, py - hy, px + hx, py + hy

    primitives = first_child(parsed, "primitives")
    if primitives is not None:
        r_cos = math.cos(rad)
        r_sin = math.sin(rad)
        for prim in primitives[1:]:
            if not isinstance(prim, list) or not prim:
                continue
            if prim[0] == "gr_poly":
                width_node = first_child(prim, "width")
                half_w = 0.5 * float(width_node[1]) if width_node and len(width_node) >= 2 else 0.0
                pts = first_child(prim, "pts")
                if pts is None:
                    continue
                for xy in child_nodes(pts, "xy"):
                    if len(xy) >= 3:
                        dx, dy = float(xy[1]), float(xy[2])
                        wx = px + dx * r_cos + dy * r_sin
                        wy = py - dx * r_sin + dy * r_cos
                        x0 = min(x0, wx - half_w)
                        y0 = min(y0, wy - half_w)
                        x1 = max(x1, wx + half_w)
                        y1 = max(y1, wy + half_w)
    return (x0, y0, x1, y1)


def graphic_bbox(parsed: list[Any]) -> tuple[float, float, float, float] | None:
    tag = parsed[0]
    xs: list[float] = []
    ys: list[float] = []
    if tag in ("fp_line", "fp_rect"):
        start = first_child(parsed, "start")
        end = first_child(parsed, "end")
        if start and end and len(start) >= 3 and len(end) >= 3:
            xs.extend([float(start[1]), float(end[1])])
            ys.extend([float(start[2]), float(end[2])])
    elif tag == "fp_circle":
        center = first_child(parsed, "center")
        end = first_child(parsed, "end")
        if center and end and len(center) >= 3 and len(end) >= 3:
            cx, cy = float(center[1]), float(center[2])
            r = math.hypot(float(end[1]) - cx, float(end[2]) - cy)
            xs.extend([cx - r, cx + r])
            ys.extend([cy - r, cy + r])
    elif tag == "fp_arc":
        for key in ("start", "mid", "end"):
            pt = first_child(parsed, key)
            if pt and len(pt) >= 3:
                xs.append(float(pt[1]))
                ys.append(float(pt[2]))
    elif tag == "fp_poly":
        pts = first_child(parsed, "pts")
        if pts is not None:
            for xy in child_nodes(pts, "xy"):
                if len(xy) >= 3:
                    xs.append(float(xy[1]))
                    ys.append(float(xy[2]))
    if not xs:
        return None
    half_w = 0.5 * (node_stroke_width(parsed) or 0.0)
    return (min(xs) - half_w, min(ys) - half_w, max(xs) + half_w, max(ys) + half_w)


def format_crtyd_rect(lcsc: str, x0: float, y0: float, x1: float, y1: float) -> str:
    rect_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"dogtra1900s:lcsc:{lcsc}:crtyd"))
    return (
        "\n\t(fp_rect\n"
        f"\t\t(start {fmt_num(x0)} {fmt_num(y0)})\n"
        f"\t\t(end {fmt_num(x1)} {fmt_num(y1)})\n"
        "\t\t(stroke\n"
        "\t\t\t(width 0.05)\n"
        "\t\t\t(type solid)\n"
        "\t\t)\n"
        "\t\t(fill no)\n"
        '\t\t(layer "F.CrtYd")\n'
        f'\t\t(uuid "{rect_uuid}")\n'
        "\t)"
    )


def format_lcsc_property_kicad10(lcsc: str) -> str:
    prop_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"dogtra1900s:lcsc:{lcsc}:prop"))
    return (
        f'\n\t(property "LCSC Part" "{lcsc}"\n'
        "\t\t(at 0 0 0)\n"
        '\t\t(layer "F.Fab")\n'
        "\t\t(hide yes)\n"
        f'\t\t(uuid "{prop_uuid}")\n'
        "\t\t(effects\n"
        "\t\t\t(font\n"
        "\t\t\t\t(size 1.27 1.27)\n"
        "\t\t\t)\n"
        "\t\t)\n"
        "\t)"
    )


def patch_kicad10_footprint(text: str, lcsc: str, source: str = "<input>") -> str:
    """Apply idempotent EasyEDA cleanup patches to a KiCad 10 footprint."""
    spans = iter_top_child_spans(text, source)
    parsed_spans: list[tuple[str, int, int, list[Any]]] = [
        (tag, start, end, parse_sexp(text[start:end], source))
        for tag, start, end in spans
    ]

    pad_types: list[str] = []
    pad_bboxes: list[tuple[float, float, float, float]] = []
    fab_graphic_count = 0
    crtyd_lines: list[tuple[int, int, list[Any]]] = []
    silk_bboxes: list[tuple[float, float, float, float]] = []
    has_lcsc_prop = False
    last_property_end = -1
    ref_prop: tuple[int, int] | None = None
    val_prop: tuple[int, int] | None = None

    for tag, start, end, parsed in parsed_spans:
        if tag == "pad":
            if len(parsed) >= 3 and isinstance(parsed[2], str):
                pad_types.append(parsed[2])
            bb = pad_bbox(parsed)
            if bb is not None:
                pad_bboxes.append(bb)
        elif tag == "property":
            last_property_end = end
            if len(parsed) >= 3 and parsed[1] == "LCSC Part":
                has_lcsc_prop = True
            elif len(parsed) >= 3 and parsed[1] == "Reference":
                ref_prop = (start, end)
            elif len(parsed) >= 3 and parsed[1] == "Value":
                val_prop = (start, end)
        elif tag in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly"):
            layer = node_layer(parsed)
            if layer == "F.Fab":
                fab_graphic_count += 1
            elif layer == "F.CrtYd" and tag == "fp_line":
                crtyd_lines.append((start, end, parsed))

    has_tht = any(pt == "thru_hole" for pt in pad_types)
    has_smd = any(pt == "smd" for pt in pad_types)
    migrate_easyeda_body = fab_graphic_count == 0 and bool(crtyd_lines)

    edits: list[tuple[int, int, str]] = []
    body_bboxes: list[tuple[float, float, float, float]] = []
    last_crtyd_end = -1

    for tag, start, end, parsed in parsed_spans:
        snippet = text[start:end]

        if tag == "model":
            edits.append((start, end, ""))
            continue

        if tag == "attr":
            flags = [item for item in parsed[1:] if isinstance(item, str)]
            updated_flags = list(flags)
            if has_smd and not has_tht and "through_hole" in updated_flags:
                updated_flags = ["smd" if f == "through_hole" else f for f in updated_flags]
            elif has_tht and "smd" in updated_flags:
                updated_flags = ["through_hole" if f == "smd" else f for f in updated_flags]
            if updated_flags != flags:
                edits.append((start, end, f"(attr {' '.join(updated_flags)})"))
            continue

        if tag == "fp_circle" and node_layer(parsed) == "F.SilkS":
            center = first_child(parsed, "center")
            end_pt = first_child(parsed, "end")
            width = node_stroke_width(parsed) or 0.0
            if center and end_pt and len(center) >= 3 and len(end_pt) >= 3:
                radius = math.hypot(
                    float(end_pt[1]) - float(center[1]),
                    float(end_pt[2]) - float(center[2]),
                )
                # EasyEDA emits tiny corner origin dots (r=0.03..0.05 mm, w=0.06..0.10 mm).
                if radius <= 0.06 and width <= 0.10:
                    edits.append((start, end, ""))
                    continue

        if tag == "fp_poly":
            pts_node = first_child(parsed, "pts")
            pts = [
                (float(xy[1]), float(xy[2]))
                for xy in (child_nodes(pts_node, "xy") if pts_node else [])
                if len(xy) >= 3
            ]
            if len(set(pts)) < 3 or polygon_area(pts) < 1e-6:
                edits.append((start, end, ""))
                continue
            if node_layer(parsed) == "F.SilkS":
                bb = graphic_bbox(parsed)
                if bb is not None:
                    silk_bboxes.append(bb)
            continue

        if tag in ("fp_line", "fp_arc", "fp_rect", "fp_circle") and node_layer(parsed) == "F.SilkS":
            width = node_stroke_width(parsed)
            if width is not None and 0.0 < width < MIN_SILK_WIDTH_MM:
                new_snippet = STROKE_WIDTH_RE.sub(
                    rf"\g<1>{fmt_num(MIN_SILK_WIDTH_MM)}\g<3>",
                    snippet,
                    count=1,
                )
                if new_snippet != snippet:
                    edits.append((start, end, new_snippet))
            bb = graphic_bbox(parsed)
            if bb is not None:
                silk_bboxes.append(bb)
            continue

        if migrate_easyeda_body and tag == "fp_line" and node_layer(parsed) == "F.CrtYd":
            new_snippet = LAYER_CRTYD_RE.sub('(layer "F.Fab")', snippet, count=1)
            new_snippet = STROKE_WIDTH_RE.sub(r"\g<1>0.12\g<3>", new_snippet, count=1)
            edits.append((start, end, new_snippet))
            bb = graphic_bbox(parsed)
            if bb is not None:
                body_bboxes.append(bb)
            last_crtyd_end = end
            continue

    if not has_lcsc_prop and last_property_end >= 0:
        edits.append((last_property_end, last_property_end, format_lcsc_property_kicad10(lcsc)))

    if migrate_easyeda_body and last_crtyd_end >= 0:
        all_boxes = pad_bboxes + body_bboxes
        if all_boxes:
            x0 = math.floor((min(b[0] for b in all_boxes) - COURTYARD_MARGIN_MM) * 100.0) / 100.0
            y0 = math.floor((min(b[1] for b in all_boxes) - COURTYARD_MARGIN_MM) * 100.0) / 100.0
            x1 = math.ceil((max(b[2] for b in all_boxes) + COURTYARD_MARGIN_MM) * 100.0) / 100.0
            y1 = math.ceil((max(b[3] for b in all_boxes) + COURTYARD_MARGIN_MM) * 100.0) / 100.0
            edits.append((last_crtyd_end, last_crtyd_end, format_crtyd_rect(lcsc, x0, y0, x1, y1)))

            top_edge = min([y0] + [b[1] for b in silk_bboxes])
            bot_edge = max([y1] + [b[3] for b in silk_bboxes])
            ref_y = math.floor((top_edge - 0.8) * 100.0) / 100.0
            val_y = math.ceil((bot_edge + 0.8) * 100.0) / 100.0
            if ref_prop is not None:
                r_start, r_end = ref_prop
                r_new = AT_RE.sub(f"(at 0 {fmt_num(ref_y)} 0)", text[r_start:r_end], count=1)
                edits.append((r_start, r_end, r_new))
            if val_prop is not None:
                v_start, v_end = val_prop
                v_new = AT_RE.sub(f"(at 0 {fmt_num(val_y)} 0)", text[v_start:v_end], count=1)
                edits.append((v_start, v_end, v_new))

    text = apply_span_edits(text, edits)

    if any(tag == "model" for tag, _, _ in iter_top_child_spans(text, source)):
        raise RuntimeError(f"{source}: model block survived patching")

    if not text.endswith("\n"):
        text += "\n"
    return text


def bom_lcsc_ids() -> list[str]:
    ids: set[str] = set()
    for path in sorted(REPO.glob("hardware/variant-*/fab/*-BOM.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                lcsc = (row.get("LCSC") or "").strip()
                if lcsc:
                    ids.add(lcsc)
    return sorted(ids)


def require_kicad_cli() -> str:
    kicad_cli = shutil.which("kicad-cli")
    if not kicad_cli:
        raise RuntimeError("kicad-cli not found on PATH; KiCad 10 is required to upgrade footprints")
    return kicad_cli


def upgrade_and_patch_file(path: Path, lcsc: str, kicad_cli: str) -> None:
    raw = path.read_text(encoding="utf-8")
    cleaned = strip_models_and_tag_lcsc(raw, lcsc, str(path))
    if cleaned.lstrip().startswith("(module "):
        # kicad-cli fp upgrade requires a .pretty directory (not a single .kicad_mod file)
        # to upgrade legacy modules without specifying a separate output library.
        with tempfile.TemporaryDirectory(prefix="kicad-fp-upgrade-") as tmp:
            stage_dir = Path(tmp) / "stage.pretty"
            stage_dir.mkdir()
            stage_fp = stage_dir / f"{lcsc}.kicad_mod"
            stage_fp.write_text(cleaned, encoding="utf-8")
            subprocess.run(
                [kicad_cli, "fp", "upgrade", str(stage_dir)],
                check=True,
                capture_output=True,
                text=True,
            )
            upgraded = stage_fp.read_text(encoding="utf-8")
    else:
        upgraded = cleaned
    patched = patch_kicad10_footprint(upgraded, lcsc, str(path))
    path.write_text(patched, encoding="utf-8")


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
    parser.add_argument(
        "--lcsc-id",
        nargs="+",
        dest="lcsc_ids",
        help="Fetch only the specified LCSC ID(s) instead of all BOM LCSC IDs.",
    )
    parser.add_argument(
        "--patch-existing",
        action="store_true",
        help="Upgrade and patch existing .kicad_mod files in --out without downloading.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Seconds to wait between EasyEDA API requests (default: 0.5).",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    kicad_cli = require_kicad_cli()

    if args.patch_existing:
        files = sorted(args.out.glob("*.kicad_mod"))
        if args.lcsc_ids:
            wanted = {item.strip() for item in args.lcsc_ids}
            files = [p for p in files if p.stem in wanted]
        for path in files:
            upgrade_and_patch_file(path, path.stem, kicad_cli)
            print(f"patched {path.name}")
        print(f"patched {len(files)} footprint(s)")
        return 0

    target_ids = sorted({item.strip() for item in args.lcsc_ids}) if args.lcsc_ids else bom_lcsc_ids()
    ok: list[str] = []
    failed: list[str] = []
    with tempfile.TemporaryDirectory(prefix="lcsc-fp-") as tmp:
        scratch = Path(tmp)
        for idx, lcsc in enumerate(target_ids):
            if idx > 0 and args.delay > 0:
                time.sleep(args.delay)
            try:
                src = fetch_one(lcsc, scratch)
                dest = args.out / f"{lcsc}.kicad_mod"
                dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
                upgrade_and_patch_file(dest, lcsc, kicad_cli)
                ok.append(lcsc)
                print(f"saved {dest.name} from {src.name}")
            except (subprocess.CalledProcessError, RuntimeError, ValueError, OSError) as exc:
                failed.append(lcsc)
                detail = ""
                if isinstance(exc, subprocess.CalledProcessError):
                    lines = (exc.stderr or exc.stdout or "").strip().splitlines()
                    detail = f" ({lines[-1]})" if lines else ""
                else:
                    detail = f" ({exc})"
                print(f"failed {lcsc}{detail}", file=sys.stderr)

    if not args.lcsc_ids:
        bom_set = set(target_ids)
        stale = sorted(p.stem for p in args.out.glob("*.kicad_mod") if p.stem not in bom_set)
        if stale:
            print("stale footprints not in any BOM: " + ", ".join(stale), file=sys.stderr)

    print(f"saved {len(ok)} footprints; failed {len(failed)}")
    if failed:
        print("failed: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
