#!/usr/bin/env python3
"""Summarize and validate pads, geometry, attributes, and 3D model paths in KiCad footprints.

Usage:
  python3 summarize_footprint.py FOOTPRINT.kicad_mod
  python3 summarize_footprint.py --check DIR/*.kicad_mod

Reads both KiCad 10 `(footprint ...)` files and older `(module ...)` files
written by easyeda2kicad using a balanced S-expression parser. Prints footprint
attributes, pad numbers, types, shapes, positions, rotations, sizes, custom
polygon bounds, drills, F.Fab/F.CrtYd extents, and 3D model paths. With
`--check`, flags common library/download errors and exits non-zero on errors.
Standard library only. Read-only.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any


def parse_sexp(text: str, source: Path) -> list[Any]:
    """Parse a single top-level KiCad S-expression."""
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
    if root is None or not root or root[0] not in ("footprint", "module"):
        raise ValueError(f"{source}: expected top-level (footprint ...) or (module ...)")
    return root


def child_nodes(node: list[Any], tag: str) -> list[list[Any]]:
    return [item for item in node[1:] if isinstance(item, list) and item and item[0] == tag]


def first_child(node: list[Any], tag: str) -> list[Any] | None:
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == tag:
            return item
    return None


def fmt_num(value: float) -> str:
    if abs(value) < 1e-9:
        value = 0.0
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if text != "-0" else "0"


def format_drill(drill_node: list[Any]) -> str:
    args = [item for item in drill_node[1:] if isinstance(item, str)]
    if not args:
        return ""
    if args[0] == "oval" and len(args) >= 3:
        return f"oval ({fmt_num(float(args[1]))}, {fmt_num(float(args[2]))})"
    return fmt_num(float(args[0]))


def custom_primitive_bbox(
    pad_node: list[Any],
) -> tuple[float, float, float, float] | None:
    primitives = first_child(pad_node, "primitives")
    if primitives is None:
        return None
    xs: list[float] = []
    ys: list[float] = []
    for prim in primitives[1:]:
        if not isinstance(prim, list) or not prim:
            continue
        kind = prim[0]
        if kind == "gr_poly":
            pts = first_child(prim, "pts")
            if pts is not None:
                for xy in child_nodes(pts, "xy"):
                    if len(xy) >= 3:
                        xs.append(float(xy[1]))
                        ys.append(float(xy[2]))
        elif kind in ("gr_rect", "gr_line"):
            start = first_child(prim, "start")
            end = first_child(prim, "end")
            if start is not None and end is not None and len(start) >= 3 and len(end) >= 3:
                xs.extend([float(start[1]), float(end[1])])
                ys.extend([float(start[2]), float(end[2])])
        elif kind == "gr_circle":
            center = first_child(prim, "center")
            end = first_child(prim, "end")
            if center is not None and end is not None and len(center) >= 3 and len(end) >= 3:
                cx, cy = float(center[1]), float(center[2])
                r = math.hypot(float(end[1]) - cx, float(end[2]) - cy)
                xs.extend([cx - r, cx + r])
                ys.extend([cy - r, cy + r])
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def layer_bbox(root: list[Any], target_layer: str) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for tag in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly"):
        for item in child_nodes(root, tag):
            layer_node = first_child(item, "layer")
            if layer_node is None or len(layer_node) < 2 or layer_node[1] != target_layer:
                continue
            if tag in ("fp_line", "fp_rect"):
                start = first_child(item, "start")
                end = first_child(item, "end")
                if start and end and len(start) >= 3 and len(end) >= 3:
                    xs.extend([float(start[1]), float(end[1])])
                    ys.extend([float(start[2]), float(end[2])])
            elif tag == "fp_circle":
                center = first_child(item, "center")
                end = first_child(item, "end")
                if center and end and len(center) >= 3 and len(end) >= 3:
                    cx, cy = float(center[1]), float(center[2])
                    r = math.hypot(float(end[1]) - cx, float(end[2]) - cy)
                    xs.extend([cx - r, cx + r])
                    ys.extend([cy - r, cy + r])
            elif tag == "fp_arc":
                for pt_tag in ("start", "mid", "end"):
                    pt = first_child(item, pt_tag)
                    if pt and len(pt) >= 3:
                        xs.append(float(pt[1]))
                        ys.append(float(pt[2]))
            elif tag == "fp_poly":
                pts = first_child(item, "pts")
                if pts is not None:
                    for xy in child_nodes(pts, "xy"):
                        if len(xy) >= 3:
                            xs.append(float(xy[1]))
                            ys.append(float(xy[2]))
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def summarize(path: Path) -> str:
    root = parse_sexp(path.read_text(encoding="utf-8"), path)
    name = root[1] if len(root) > 1 and isinstance(root[1], str) else path.stem

    value = ""
    lcsc = ""
    for prop in child_nodes(root, "property"):
        if len(prop) >= 3 and isinstance(prop[1], str) and isinstance(prop[2], str):
            if prop[1] == "Value":
                value = prop[2]
            elif prop[1] == "LCSC Part":
                lcsc = prop[2]
    if not value:
        for text_node in child_nodes(root, "fp_text"):
            if len(text_node) >= 3 and text_node[1] == "value" and isinstance(text_node[2], str):
                value = text_node[2]
                break

    attr_node = first_child(root, "attr")
    attrs = [item for item in attr_node[1:] if isinstance(item, str)] if attr_node else []

    lines = [f"{path}: {name}"]
    if value and value != name:
        lines.append(f"  value: {value}")
    if lcsc:
        lines.append(f"  LCSC: {lcsc}")
    lines.append(f"  attr: {' '.join(attrs) if attrs else 'none'}")

    pads = child_nodes(root, "pad")
    lines.append(f"  pads: {len(pads)}")
    for pad in pads:
        if len(pad) < 4:
            continue
        number = str(pad[1]) if pad[1] != "" else '""'
        pad_type = str(pad[2])
        shape = str(pad[3])
        at_node = first_child(pad, "at")
        size_node = first_child(pad, "size")
        drill_node = first_child(pad, "drill")

        parts = [f"    {number} {pad_type} {shape}"]
        if at_node and len(at_node) >= 3:
            x, y = float(at_node[1]), float(at_node[2])
            parts.append(f"at ({fmt_num(x)}, {fmt_num(y)})")
            if len(at_node) >= 4:
                rot = float(at_node[3])
                if abs(rot) > 1e-6:
                    parts.append(f"rot {fmt_num(rot)}deg")
        if size_node and len(size_node) >= 3:
            sx, sy = float(size_node[1]), float(size_node[2])
            parts.append(f"size ({fmt_num(sx)}, {fmt_num(sy)})")
        if drill_node:
            drill_text = format_drill(drill_node)
            if drill_text:
                parts.append(f"drill {drill_text}")
        if shape == "custom":
            bbox = custom_primitive_bbox(pad)
            if bbox is not None:
                x0, y0, x1, y1 = bbox
                parts.append(
                    f"poly_size ({fmt_num(x1 - x0)}, {fmt_num(y1 - y0)})"
                )
        lines.append(" ".join(parts))

    for layer_name in ("F.Fab", "F.CrtYd"):
        bbox = layer_bbox(root, layer_name)
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            lines.append(
                f"  {layer_name}: ({fmt_num(x0)}, {fmt_num(y0)}) to ({fmt_num(x1)}, {fmt_num(y1)})"
                f" [{fmt_num(x1 - x0)} x {fmt_num(y1 - y0)}]"
            )

    models = [
        m[1] for m in child_nodes(root, "model") if len(m) >= 2 and isinstance(m[1], str)
    ]
    if models:
        for model in models:
            lines.append(f"  model: {model}")
    else:
        lines.append("  model: none")
    return "\n".join(lines)


def pad_world_bbox(pad_node: list[Any]) -> tuple[float, float, float, float] | None:
    at_node = first_child(pad_node, "at")
    size_node = first_child(pad_node, "size")
    if not at_node or len(at_node) < 3 or not size_node or len(size_node) < 3:
        return None
    px, py = float(at_node[1]), float(at_node[2])
    rot = float(at_node[3]) if len(at_node) >= 4 else 0.0
    sx, sy = float(size_node[1]), float(size_node[2])
    rad = math.radians(rot)
    hx = 0.5 * (sx * abs(math.cos(rad)) + sy * abs(math.sin(rad)))
    hy = 0.5 * (sx * abs(math.sin(rad)) + sy * abs(math.cos(rad)))
    x0, y0, x1, y1 = px - hx, py - hy, px + hx, py + hy

    primitives = first_child(pad_node, "primitives")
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


def node_stroke_width(node: list[Any]) -> float | None:
    stroke = first_child(node, "stroke")
    if stroke is not None:
        width = first_child(stroke, "width")
        if width and len(width) >= 2:
            return float(width[1])
    width = first_child(node, "width")
    if width and len(width) >= 2:
        return float(width[1])
    return None


def polygon_area(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    total = 0.0
    for idx, (x1, y1) in enumerate(points):
        x2, y2 = points[(idx + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) * 0.5


def is_absolute_model_path(model_path: str) -> bool:
    if model_path.startswith(("/", "~", "\\")):
        return True
    return len(model_path) >= 2 and model_path[1] == ":" and model_path[0].isalpha()


def validate(path: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a KiCad footprint file."""
    errors: list[str] = []
    warnings: list[str] = []
    root = parse_sexp(path.read_text(encoding="utf-8"), path)

    if root[0] != "footprint":
        errors.append(f"legacy ({root[0]} ...) format; upgrade to KiCad 10 (footprint ...)")

    attr_node = first_child(root, "attr")
    attrs = [item for item in attr_node[1:] if isinstance(item, str)] if attr_node else []
    pads = child_nodes(root, "pad")
    if not pads:
        errors.append("no pads found")

    pad_types: list[str] = []
    pad_bboxes: list[tuple[float, float, float, float]] = []
    for pad in pads:
        if len(pad) < 4:
            errors.append("malformed pad entry")
            continue
        number, pad_type, shape = str(pad[1]), str(pad[2]), str(pad[3])
        pad_types.append(pad_type)
        bb = pad_world_bbox(pad)
        if bb is not None:
            pad_bboxes.append(bb)
        layers_node = first_child(pad, "layers")
        layers = [item for item in layers_node[1:] if isinstance(item, str)] if layers_node else []
        if pad_type == "smd":
            if "F.Cu" not in layers and "B.Cu" not in layers and "*.Cu" not in layers:
                errors.append(f"SMD pad {number!r} missing copper layer")
            if "F.Mask" not in layers and "B.Mask" not in layers and "*.Mask" not in layers:
                warnings.append(f"SMD pad {number!r} missing solder mask layer")
            if "F.Paste" not in layers and "B.Paste" not in layers and "*.Paste" not in layers:
                warnings.append(f"SMD pad {number!r} missing solder paste layer")
        elif pad_type == "thru_hole":
            if first_child(pad, "drill") is None:
                errors.append(f"THT pad {number!r} missing (drill ...)")
            if "*.Cu" not in layers:
                errors.append(f"THT pad {number!r} missing *.Cu layer")
        if shape == "custom" and custom_primitive_bbox(pad) is None:
            errors.append(f"custom pad {number!r} has no recognizable primitives")

    has_tht = any(pt == "thru_hole" for pt in pad_types)
    has_smd = any(pt == "smd" for pt in pad_types)
    if has_smd and not has_tht and "through_hole" in attrs:
        errors.append("(attr through_hole) set on SMD-only footprint")
    if has_tht and "smd" in attrs:
        errors.append("(attr smd) set on footprint with through-hole pads")
    if not attrs and (has_smd or has_tht):
        warnings.append("missing (attr smd|through_hole)")

    fab_bbox = layer_bbox(root, "F.Fab")
    if fab_bbox is None:
        errors.append("missing F.Fab body outline")

    crtyd_bbox = layer_bbox(root, "F.CrtYd")
    if crtyd_bbox is None:
        errors.append("missing F.CrtYd courtyard")
    else:
        cx0, cy0, cx1, cy1 = crtyd_bbox
        if pad_bboxes:
            px0 = min(b[0] for b in pad_bboxes)
            py0 = min(b[1] for b in pad_bboxes)
            px1 = max(b[2] for b in pad_bboxes)
            py1 = max(b[3] for b in pad_bboxes)
            if cx0 > px0 + 1e-3 or cx1 < px1 - 1e-3 or cy0 > py0 + 1e-3 or cy1 < py1 - 1e-3:
                errors.append("F.CrtYd does not enclose all pads")
        if fab_bbox is not None:
            fx0, fy0, fx1, fy1 = fab_bbox
            if cx0 > fx0 + 1e-3 or cx1 < fx1 - 1e-3 or cy0 > fy0 + 1e-3 or cy1 < fy1 - 1e-3:
                errors.append("F.CrtYd does not enclose F.Fab body outline")

    for tag in ("fp_line", "fp_rect", "fp_circle", "fp_arc"):
        for item in child_nodes(root, tag):
            layer_node = first_child(item, "layer")
            if layer_node and len(layer_node) >= 2 and layer_node[1] == "F.SilkS":
                width = node_stroke_width(item)
                if width is not None and 0.0 < width < 0.149:
                    errors.append(f"F.SilkS {tag} stroke width {fmt_num(width)} mm < 0.15 mm")

    for poly in child_nodes(root, "fp_poly"):
        pts_node = first_child(poly, "pts")
        pts = [
            (float(xy[1]), float(xy[2]))
            for xy in (child_nodes(pts_node, "xy") if pts_node else [])
            if len(xy) >= 3
        ]
        if len(set(pts)) < 3 or polygon_area(pts) < 1e-6:
            errors.append("degenerate zero-area fp_poly")

    for text_node in child_nodes(root, "fp_text"):
        layer_node = first_child(text_node, "layer")
        if (
            len(text_node) >= 3
            and text_node[1] == "user"
            and layer_node
            and len(layer_node) >= 2
            and layer_node[1] == "F.SilkS"
        ):
            warnings.append(f"user text on F.SilkS: {text_node[2]!r}")

    for model in child_nodes(root, "model"):
        if len(model) >= 2 and isinstance(model[1], str):
            if is_absolute_model_path(model[1]):
                errors.append(f"absolute 3D model path: {model[1]}")
            else:
                warnings.append(f"3D model reference present: {model[1]}")

    has_lcsc = any(
        len(prop) >= 3 and prop[1] == "LCSC Part" and str(prop[2]).strip()
        for prop in child_nodes(root, "property")
    )
    if not has_lcsc:
        warnings.append('missing "LCSC Part" property')

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate footprint format, attributes, courtyard/fab, silkscreen, pads, and model paths.",
    )
    args = parser.parse_args()
    missing = [path for path in args.paths if not path.is_file()]
    if missing:
        for path in missing:
            print(f"missing: {path}", file=sys.stderr)
        return 2
    if args.check:
        error_count = 0
        warn_count = 0
        for path in args.paths:
            errors, warnings = validate(path)
            error_count += len(errors)
            warn_count += len(warnings)
            status = "FAIL" if errors else ("WARN" if warnings else "PASS")
            print(f"{status} {path}")
            for msg in errors:
                print(f"  ERROR: {msg}")
            for msg in warnings:
                print(f"  WARN: {msg}")
        print(f"checked {len(args.paths)} footprint(s): {error_count} error(s), {warn_count} warning(s)")
        return 1 if error_count else 0
    for path in args.paths:
        print(summarize(path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
