#!/usr/bin/env python3
"""RF claim validation, non-mutating PCB/DRC audits, and ngspice prototyping.

Subcommands:
  audit      Run geometric, schematic-netlist, BOM/LCSC, and optional parity checks.
  drc-probe  Test tightened clearances and split 4-layer keepouts in $TMPDIR.
  spice      Run ngspice behavioral/circuit simulations comparing baseline vs. Phase 1 candidates.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HARDWARE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = HARDWARE_DIR.parent
MODULES_DIR = HARDWARE_DIR / "modules"
MANIFEST_PATH = MODULES_DIR / "manifest.json"
KICAD_CLI = "kicad-cli"
NGSPICE_BIN = "ngspice"

F0_HZ = 27.195e6
MU0 = 4.0e-7 * math.pi
CU_1OZ_THICKNESS_MM = 0.035
PREPREG_MM = 0.2104  # JLC04161H-7628 outer-to-In1.Cu thickness
ER_EFF_FR4 = 3.4     # Effective dielectric constant for 0603/microstrip stray estimate

RF_NETS_FOR_DNP_AUDIT = {
    "ANT",
    "TUNE_A",
    "TUNE_B",
    "TUNE_C",
    "RX_ANT",
    "RX_IN",
    "LO_RX",
    "TX_SW",
    "TX_RF",
    "PA_IN",
    "PA_OUT",
    "PA_BIAS",
    "MIX_OUT",
    "LIM_IN",
    "QUAD",
    "ENV_SRC",
}
ALLOWED_LOOP_KEEPOUT_NETS = {"ANT"}
ALLOWED_TUNE_KEEPOUT_NETS = {"ANT", "TUNE_A", "TUNE_B", "TUNE_C"}


def _require_pcbnew():
    """Lazily import KiCad's pcbnew so standard Python 3 can still run `spice`."""
    try:
        import pcbnew  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "pcbnew is required for this subcommand. Run with KiCad's bundled Python "
            "(/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 "
            "on macOS or system python3 with KiCad bindings on Linux)."
        ) from exc
    return pcbnew


def load_manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Module manifest not found: {MANIFEST_PATH}")
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def resolve_variants(manifest: dict[str, Any], variant: str | None) -> list[str]:
    variants = list(manifest.get("variants", {}).keys())
    if variant is None:
        return variants
    if variant not in variants:
        raise ValueError(f"Unknown variant '{variant}'. Choose from: {', '.join(variants)}")
    return [variant]


def parse_sexp(text: str) -> Any:
    """Balanced-parenthesis S-expression parser for KiCad files."""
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
            j = i + 1
            while j < n and text[j] != '"':
                if text[j] == "\\":
                    j += 2
                else:
                    j += 1
            tokens.append(text[i : j + 1])
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()"':
                j += 1
            tokens.append(text[i:j])
            i = j
    stack: list[list[Any]] = [[]]
    for tok in tokens:
        if tok == "(":
            lst: list[Any] = []
            stack[-1].append(lst)
            stack.append(lst)
        elif tok == ")":
            if len(stack) == 1:
                raise ValueError("Unbalanced closing parenthesis in S-expression")
            stack.pop()
        else:
            stack[-1].append(tok)
    if len(stack) != 1 or not stack[0]:
        raise ValueError("Unbalanced S-expression")
    return stack[0][0]


def _unq(tok: Any) -> str:
    s = str(tok)
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return s


def _find_child(node: list[Any], head: str) -> list[Any] | None:
    for ch in node[1:]:
        if isinstance(ch, list) and ch and ch[0] == head:
            return ch
    return None


def _find_children(node: list[Any], head: str) -> list[list[Any]]:
    return [ch for ch in node[1:] if isinstance(ch, list) and ch and ch[0] == head]


def _parse_cap_pf(val_str: str) -> float | None:
    s = val_str.strip().lower()
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*(pf|nf|uf|µf|f)?$", s)
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2) or "pf"
    if unit == "pf":
        return num
    if unit == "nf":
        return num * 1e3
    if unit in ("uf", "µf"):
        return num * 1e6
    if unit == "f":
        return num * 1e12
    return None


def _parse_trimmer_pf(val_str: str) -> tuple[float, float] | None:
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*[-–]\s*([0-9]+(?:\.[0-9]+)?)\s*pf$", val_str.strip().lower())
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def _dist_point_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _dist_seg_seg(
    ax1: float,
    ay1: float,
    ax2: float,
    ay2: float,
    bx1: float,
    by1: float,
    bx2: float,
    by2: float,
) -> float:
    def _ccw(px1: float, py1: float, px2: float, py2: float, px3: float, py3: float) -> float:
        return (px2 - px1) * (py3 - py1) - (py2 - py1) * (px3 - px1)

    def _on_seg(px: float, py: float, qx: float, qy: float, rx: float, ry: float) -> bool:
        return min(px, rx) - 1e-9 <= qx <= max(px, rx) + 1e-9 and min(py, ry) - 1e-9 <= qy <= max(py, ry) + 1e-9

    d1 = _ccw(bx1, by1, bx2, by2, ax1, ay1)
    d2 = _ccw(bx1, by1, bx2, by2, ax2, ay2)
    d3 = _ccw(ax1, ay1, ax2, ay2, bx1, by1)
    d4 = _ccw(ax1, ay1, ax2, ay2, bx2, by2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0
    if abs(d1) < 1e-9 and _on_seg(bx1, by1, ax1, ay1, bx2, by2):
        return 0.0
    if abs(d2) < 1e-9 and _on_seg(bx1, by1, ax2, ay2, bx2, by2):
        return 0.0
    if abs(d3) < 1e-9 and _on_seg(ax1, ay1, bx1, by1, ax2, ay2):
        return 0.0
    if abs(d4) < 1e-9 and _on_seg(ax1, ay1, bx2, by2, ax2, ay2):
        return 0.0
    return min(
        _dist_point_seg(ax1, ay1, bx1, by1, bx2, by2),
        _dist_point_seg(ax2, ay2, bx1, by1, bx2, by2),
        _dist_point_seg(bx1, by1, ax1, ay1, ax2, ay2),
        _dist_point_seg(bx2, by2, ax1, ay1, ax2, ay2),
    )


def _dist_point_rect(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx = max(x1 - px, 0.0, px - x2)
    dy = max(y1 - py, 0.0, py - y2)
    return math.hypot(dx, dy)


def _dist_seg_rect(
    sx1: float,
    sy1: float,
    sx2: float,
    sy2: float,
    rx1: float,
    ry1: float,
    rx2: float,
    ry2: float,
) -> float:
    if (rx1 <= sx1 <= rx2 and ry1 <= sy1 <= ry2) or (rx1 <= sx2 <= rx2 and ry1 <= sy2 <= ry2):
        return 0.0
    edges = [
        (rx1, ry1, rx2, ry1),
        (rx2, ry1, rx2, ry2),
        (rx2, ry2, rx1, ry2),
        (rx1, ry2, rx1, ry1),
    ]
    return min(_dist_seg_seg(sx1, sy1, sx2, sy2, ex1, ey1, ex2, ey2) for ex1, ey1, ex2, ey2 in edges)


def _point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            x_int = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < x_int:
                inside = not inside
    return inside


def _seg_intersects_poly(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    poly: list[tuple[float, float]],
) -> bool:
    if _point_in_poly(x1, y1, poly) or _point_in_poly(x2, y2, poly):
        return True
    if _point_in_poly(0.5 * (x1 + x2), 0.5 * (y1 + y2), poly):
        return True
    n = len(poly)
    for i in range(n):
        px1, py1 = poly[i]
        px2, py2 = poly[(i + 1) % n]
        if _dist_seg_seg(x1, y1, x2, y2, px1, py1, px2, py2) == 0.0:
            return True
    return False


# ---------------------------------------------------------------------------
# Schematic & Netlist Parsing Helpers
# ---------------------------------------------------------------------------


def export_schematic_netlist(sch_path: Path) -> dict[str, Any]:
    """Export hierarchical KiCad netlist in $TMPDIR and return parsed pins/nets/components."""
    with tempfile.TemporaryDirectory() as td:
        net_path = Path(td) / "sch.net"
        subprocess.run(
            [KICAD_CLI, "sch", "export", "netlist", "-o", str(net_path), str(sch_path)],
            check=True,
            capture_output=True,
            text=True,
        )
        root = parse_sexp(net_path.read_text(encoding="utf-8"))

    components: dict[str, dict[str, Any]] = {}
    comps_node = _find_child(root, "components")
    if comps_node is None:
        raise RuntimeError(f"Missing (components ...) section in exported netlist for {sch_path}")

    for comp in _find_children(comps_node, "comp"):
        ref = _unq(_find_child(comp, "ref")[1])
        val = _unq(_find_child(comp, "value")[1])
        fp_node = _find_child(comp, "footprint")
        footprint = _unq(fp_node[1]) if fp_node else ""
        dnp = any(
            _find_child(p, "name") is not None and _unq(_find_child(p, "name")[1]) == "dnp"
            for p in _find_children(comp, "property")
        )
        lcsc = ""
        fields = _find_child(comp, "fields")
        if fields:
            for fld in _find_children(fields, "field"):
                name_node = _find_child(fld, "name")
                if name_node and _unq(name_node[1]) == "LCSC":
                    lcsc = _unq(fld[2]) if len(fld) > 2 else ""
        components[ref] = {
            "ref": ref,
            "value": val,
            "footprint": footprint,
            "dnp": dnp,
            "lcsc": lcsc,
            "pins": {},
        }

    nets_node = _find_child(root, "nets")
    nets: dict[str, list[tuple[str, str]]] = {}
    if nets_node:
        for net in _find_children(nets_node, "net"):
            name_node = _find_child(net, "name")
            if not name_node:
                continue
            net_name = _unq(name_node[1]).lstrip("/")
            nodes = []
            for node in _find_children(net, "node"):
                ref_n = _find_child(node, "ref")
                pin_n = _find_child(node, "pin")
                if ref_n and pin_n:
                    r = _unq(ref_n[1])
                    p = _unq(pin_n[1])
                    nodes.append((r, p))
                    if r in components:
                        components[r]["pins"][p] = net_name
            nets[net_name] = nodes

    return {"components": components, "nets": nets}


def parse_antenna_tuning_from_sch(sch_path: Path) -> dict[str, Any]:
    """Parse antenna_rf.kicad_sch directly for tuning capacitors, trimmer, jumpers, and inductors."""
    root = parse_sexp(sch_path.read_text(encoding="utf-8"))
    caps_fitted: dict[str, float] = {}
    caps_dnp: dict[str, float] = {}
    trimmer: tuple[float, float] | None = None
    jumpers: list[str] = []
    inductors: dict[str, tuple[str, bool]] = {}

    for sym in _find_children(root, "symbol"):
        props: dict[str, str] = {}
        for prop in _find_children(sym, "property"):
            if len(prop) >= 3:
                props[_unq(prop[1])] = _unq(prop[2])
        ref = props.get("Reference", "")
        val = props.get("Value", "")
        dnp_node = _find_child(sym, "dnp")
        is_dnp = dnp_node is not None and _unq(dnp_node[1]) == "yes"

        if ref == "CV301":
            trimmer = _parse_trimmer_pf(val)
        elif ref.startswith("C") and ref[1:].isdigit():
            idx = int(ref[1:])
            if 302 <= idx <= 305:
                cap_pf = _parse_cap_pf(val)
                if cap_pf is not None:
                    if is_dnp:
                        caps_dnp[ref] = cap_pf
                    else:
                        caps_fitted[ref] = cap_pf
        elif ref.startswith("JP30"):
            jumpers.append(ref)
        elif ref.startswith("L30"):
            inductors[ref] = (val, is_dnp)

    return {
        "caps_fitted_pf": caps_fitted,
        "caps_dnp_pf": caps_dnp,
        "trimmer_pf": trimmer,
        "jumpers": sorted(jumpers),
        "inductors": inductors,
    }


# ---------------------------------------------------------------------------
# Inductance & Electromagnetic Calculators
# ---------------------------------------------------------------------------


def grover_rect_loop_nh(a_mm: float, b_mm: float, trace_w_mm: float, thickness_mm: float = CU_1OZ_THICKNESS_MM) -> float:
    """Grover free-space self-inductance (nH) of a rectangular planar trace loop."""
    a = a_mm * 1e-3
    b = b_mm * 1e-3
    r0 = 0.2235 * (trace_w_mm + thickness_mm) * 1e-3
    d = math.hypot(a, b)
    # Grover rectangular wire/strip loop inductance (external + internal ~0.25*(a+b))
    l_h = (MU0 / math.pi) * (
        a * math.log((2.0 * a * b) / (r0 * (a + d)))
        + b * math.log((2.0 * a * b) / (r0 * (b + d)))
        + 2.0 * d
        - 2.0 * (a + b)
        + 0.25 * (a + b)
    )
    return l_h * 1e9


def neumann_rect_mutual_nh(
    a1_mm: float,
    b1_mm: float,
    a2_mm: float,
    b2_mm: float,
    dz_mm: float,
    nx: int = 24,
    ny: int = 36,
) -> float:
    """Numerical Neumann mutual inductance (nH) between two concentric rectangles separated by dz."""
    a1, b1 = a1_mm * 1e-3, b1_mm * 1e-3
    a2, b2 = a2_mm * 1e-3, b2_mm * 1e-3
    dz = dz_mm * 1e-3

    def _seg_integral(
        p_len: float,
        p_offset: float,
        n_p: int,
        q_len: float,
        q_offset: float,
        n_q: int,
        transverse_sep: float,
    ) -> float:
        # Parallel segments along same axis (one at +p_offset, one at +q_offset)
        dp = p_len / n_p
        dq = q_len / n_q
        r2_perp = transverse_sep * transverse_sep + dz * dz
        total = 0.0
        for i in range(n_p):
            u = -0.5 * p_len + (i + 0.5) * dp
            for j in range(n_q):
                v = -0.5 * q_len + (j + 0.5) * dq
                r = math.sqrt((u - v) ** 2 + r2_perp)
                total += (dp * dq) / r
        return total

    # Horizontal sides (top+top, bottom+bottom, top+bottom, bottom+top)
    m_h = 2.0 * _seg_integral(a1, b1 / 2.0, nx, a2, b2 / 2.0, nx, (b2 - b1) / 2.0) - 2.0 * _seg_integral(
        a1, b1 / 2.0, nx, a2, b2 / 2.0, nx, (b2 + b1) / 2.0
    )
    # Vertical sides (left+left, right+right, left+right, right+left)
    m_v = 2.0 * _seg_integral(b1, a1 / 2.0, ny, b2, a2 / 2.0, ny, (a2 - a1) / 2.0) - 2.0 * _seg_integral(
        b1, a1 / 2.0, ny, b2, a2 / 2.0, ny, (a2 + a1) / 2.0
    )
    m_h_henry = (MU0 / (4.0 * math.pi)) * (m_h + m_v)
    return m_h_henry * 1e9


def corner_chamfer_delta_nh(
    a_mm: float,
    b_mm: float,
    trace_w_mm: float,
    radius_mm: float,
) -> tuple[float, float, float]:
    """Return (perimeter_delta_mm, area_delta_mm2, inductance_delta_nh) for 4 rounded corners."""
    # 4 quarter-circle corners of radius r replace 4 sharp 90-degree corners:
    # delta_P = 4 * (pi/2 - 2) * r, delta_A = 4 * (pi/4 - 1) * r^2
    delta_p = 4.0 * (0.5 * math.pi - 2.0) * radius_mm
    delta_a = 4.0 * (0.25 * math.pi - 1.0) * (radius_mm ** 2)
    l_sharp = grover_rect_loop_nh(a_mm, b_mm, trace_w_mm)
    # Effective dimensions preserving perimeter & area reduction via equivalent side scaling
    scale = math.sqrt(max(0.1, (a_mm * b_mm + delta_a) / (a_mm * b_mm)))
    l_round = grover_rect_loop_nh(a_mm * scale, b_mm * scale, trace_w_mm)
    return delta_p, delta_a, l_round - l_sharp


def required_cap_pf(inductance_nh: float, freq_hz: float = F0_HZ) -> float:
    l_h = inductance_nh * 1e-9
    c_f = 1.0 / ((2.0 * math.pi * freq_hz) ** 2 * l_h)
    return c_f * 1e12


# ---------------------------------------------------------------------------
# Audit Subcommand
# ---------------------------------------------------------------------------


def _audit_variant(
    manifest: dict[str, Any],
    vkey: str,
    run_parity: bool,
) -> dict[str, Any]:
    pcbnew = _require_pcbnew()
    vcfg = manifest["variants"][vkey]
    vdir = HARDWARE_DIR / vcfg["folder"]
    stem = vcfg["stem"]
    sch_path = vdir / f"{stem}.kicad_sch"
    pcb_path = vdir / f"{stem}.kicad_pcb"
    bom_path = vdir / "fab" / f"{stem}-BOM.csv"

    board = pcbnew.LoadBoard(str(pcb_path))
    netlist = export_schematic_netlist(sch_path)
    tuning_sch = parse_antenna_tuning_from_sch(MODULES_DIR / "antenna_rf.kicad_sch")

    # 1. Loop topology (#11)
    ae_pcb = board.FindFootprintByReference("AE301")
    ae_pcb_pads = {p.GetNumber(): p.GetNetname() for p in ae_pcb.Pads()} if ae_pcb else {}
    ae_sch_pads = netlist["components"].get("AE301", {}).get("pins", {})
    pcb_nets = set(ae_pcb_pads.values())
    sch_nets = set(ae_sch_pads.values())
    is_true_loop = len(pcb_nets) == 2 and "GND" in pcb_nets and len(sch_nets) == 2 and "GND" in sch_nets
    loop_topology = {
        "status": "PASS" if is_true_loop else "FAIL",
        "schematic_pads": ae_sch_pads,
        "pcb_pads": ae_pcb_pads,
        "issue": None if is_true_loop else "AE301 terminals share the same net (shorted loop, no GND return)",
    }

    # 2. Loop dimensions, 4-layer GND keepout proximity, L_fs, L_eff, corner deltas, C_res (#11, #86)
    loop_tracks = [
        t
        for t in board.GetTracks()
        if t.GetClass() == "PCB_TRACK"
        and t.GetNetname() == "ANT"
        and pcbnew.ToMM(t.GetWidth()) >= 0.9
        and board.GetLayerName(t.GetLayer()) == "F.Cu"
    ]
    if not loop_tracks:
        raise RuntimeError(f"[{vkey}] Could not locate F.Cu >= 0.9 mm loop tracks on net ANT")

    xs: list[float] = []
    ys: list[float] = []
    widths: list[float] = []
    for t in loop_tracks:
        xs.extend([pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetEnd().x)])
        ys.extend([pcbnew.ToMM(t.GetStart().y), pcbnew.ToMM(t.GetEnd().y)])
        widths.append(pcbnew.ToMM(t.GetWidth()))
    lx1, lx2 = min(xs), max(xs)
    ly1, ly2 = min(ys), max(ys)
    loop_w_mm = round(lx2 - lx1, 3)
    loop_h_mm = round(ly2 - ly1, 3)
    trace_w_mm = round(sum(widths) / len(widths), 3)
    area_mm2 = round(loop_w_mm * loop_h_mm, 2)
    perim_mm = round(2.0 * (loop_w_mm + loop_h_mm), 2)
    l_fs_nh = grover_rect_loop_nh(loop_w_mm, loop_h_mm, trace_w_mm)

    # Measure keepout boundary around the loop across mod_antenna_rf rule areas
    ant_grp = None
    for grp in board.Groups():
        if grp.GetName() == "mod_antenna_rf":
            ant_grp = grp
            break

    keepout_reports: list[dict[str, Any]] = []
    loop_keepout_poly: list[tuple[float, float]] | None = None
    loop_cx = 0.5 * (lx1 + lx2)
    loop_cy = 0.5 * (ly1 + ly2)

    all_tracks_and_vias = list(board.GetTracks())
    layer_id_names = {
        pcbnew.F_Cu: "F.Cu",
        pcbnew.In1_Cu: "In1.Cu",
        pcbnew.In2_Cu: "In2.Cu",
        pcbnew.B_Cu: "B.Cu",
    }

    for zone in board.Zones():
        if not zone.GetIsRuleArea():
            continue
        parent = zone.GetParentGroup()
        pname = parent.GetName() if parent is not None else None
        if pname != "mod_antenna_rf":
            continue
        outline = zone.Outline()
        if outline.OutlineCount() == 0:
            continue
        poly_obj = outline.Outline(0)
        pts = [(round(pcbnew.ToMM(poly_obj.CPoint(i).x), 4), round(pcbnew.ToMM(poly_obj.CPoint(i).y), 4)) for i in range(poly_obj.PointCount())]
        px1, py1 = min(p[0] for p in pts), min(p[1] for p in pts)
        px2, py2 = max(p[0] for p in pts), max(p[1] for p in pts)
        lset = zone.GetLayerSet()
        layers = [lname for lid, lname in layer_id_names.items() if lset.Contains(lid)]
        is_loop_ko = _point_in_poly(loop_cx, loop_cy, pts)
        if is_loop_ko:
            loop_keepout_poly = pts

        allowed = ALLOWED_LOOP_KEEPOUT_NETS if is_loop_ko else ALLOWED_TUNE_KEEPOUT_NETS
        intrusions: list[dict[str, Any]] = []
        for item in all_tracks_and_vias:
            net = item.GetNetname()
            if item.GetClass() == "PCB_VIA":
                vx = pcbnew.ToMM(item.GetPosition().x)
                vy = pcbnew.ToMM(item.GetPosition().y)
                if _point_in_poly(vx, vy, pts):
                    intrusions.append(
                        {
                            "type": "via",
                            "net": net,
                            "layers": layers,
                            "x": round(vx, 3),
                            "y": round(vy, 3),
                            "locked": bool(item.IsLocked()),
                        }
                    )
            elif item.GetClass() == "PCB_TRACK":
                lid = item.GetLayer()
                lname = layer_id_names.get(lid, board.GetLayerName(lid))
                if not lset.Contains(lid):
                    continue
                sx1, sy1 = pcbnew.ToMM(item.GetStart().x), pcbnew.ToMM(item.GetStart().y)
                sx2, sy2 = pcbnew.ToMM(item.GetEnd().x), pcbnew.ToMM(item.GetEnd().y)
                if _seg_intersects_poly(sx1, sy1, sx2, sy2, pts):
                    # Any track on inner/bottom layers OR any non-allowed net on F.Cu is an intrusion.
                    if lname != "F.Cu" or net not in allowed:
                        intrusions.append(
                            {
                                "type": "track",
                                "net": net,
                                "layer": lname,
                                "length_mm": round(math.hypot(sx2 - sx1, sy2 - sy1), 3),
                                "locked": bool(item.IsLocked()),
                            }
                        )

        keepout_reports.append(
            {
                "role": "loop_keepout" if is_loop_ko else "tuning_keepout",
                "bbox_mm": [round(px1, 2), round(py1, 2), round(px2, 2), round(py2, 2)],
                "layers": layers,
                "no_tracks": bool(zone.GetDoNotAllowTracks()),
                "no_vias": bool(zone.GetDoNotAllowVias()),
                "no_zone_fills": bool(zone.GetDoNotAllowZoneFills()),
                "intrusions": intrusions,
            }
        )

    # Coplanar GND clearance from loop centerline on all 4 sides (left, right, top, bottom)
    edge_lid = board.GetLayerID("Edge.Cuts")
    edge_xs: list[float] = []
    edge_ys: list[float] = []
    for drw in board.GetDrawings():
        if drw.GetLayer() != edge_lid:
            continue
        if drw.GetClass() == "PCB_SHAPE":
            s = drw.GetStart()
            e = drw.GetEnd()
            edge_xs.extend([pcbnew.ToMM(s.x), pcbnew.ToMM(e.x)])
            edge_ys.extend([pcbnew.ToMM(s.y), pcbnew.ToMM(e.y)])
    if edge_xs and edge_ys:
        bx1, by1, bx2, by2 = min(edge_xs), min(edge_ys), max(edge_xs), max(edge_ys)
    else:
        ebb = board.GetBoardEdgesBoundingBox()
        bx1, by1, bx2, by2 = (
            pcbnew.ToMM(ebb.GetLeft()),
            pcbnew.ToMM(ebb.GetTop()),
            pcbnew.ToMM(ebb.GetRight()),
            pcbnew.ToMM(ebb.GetBottom()),
        )
    if loop_keepout_poly:
        kx1 = min(p[0] for p in loop_keepout_poly)
        ky1 = min(p[1] for p in loop_keepout_poly)
        kx2 = max(p[0] for p in loop_keepout_poly)
        ky2 = max(p[1] for p in loop_keepout_poly)
        gap_left = round(lx1 - kx1, 3)
        gap_right = round(kx2 - lx2, 3)
        gap_top = round(ly1 - ky1, 3)
        gap_bottom = round(ky2 - ly2, 3)
        # Neumann eddy coupling estimate: coplanar GND aperture on In1.Cu/In2.Cu/F.Cu/B.Cu
        gnd_a = kx2 - kx1
        gnd_b = ky2 - ky1
        l_gnd_frame = grover_rect_loop_nh(gnd_a, gnd_b, 2.5)
        m_gnd_in1 = neumann_rect_mutual_nh(loop_w_mm, loop_h_mm, gnd_a, gnd_b, PREPREG_MM)
        # Mutual inductance lowers effective inductance by k^2 * L_fs (~M^2 / L_gnd)
        delta_l_eddy = (m_gnd_in1 ** 2) / max(1.0, l_gnd_frame)
        # Also include full board-edge proximity range (typical 15-30% eddy reduction for tight 1.5-2.7 mm gaps)
        l_eff_nom = l_fs_nh - delta_l_eddy
        l_eff_low = l_fs_nh * 0.72  # Worst-case strong eddy loading (e.g. ~52 nH)
        l_eff_high = l_eff_nom
    else:
        gap_left = gap_right = gap_top = gap_bottom = 0.0
        l_eff_nom = l_fs_nh * 0.80
        l_eff_low = l_fs_nh * 0.72
        l_eff_high = l_fs_nh * 0.85

    corner_deltas = {}
    for radius in (2.0, 2.5, 3.0):
        dp, da, dl = corner_chamfer_delta_nh(loop_w_mm, loop_h_mm, trace_w_mm, radius)
        corner_deltas[f"r_{radius:.1f}mm"] = {
            "perimeter_delta_mm": round(dp, 3),
            "area_delta_mm2": round(da, 3),
            "inductance_delta_nh": round(dl, 3),
        }

    c_fitted_fixed = sum(tuning_sch["caps_fitted_pf"].values())
    c_dnp_sum = sum(tuning_sch["caps_dnp_pf"].values())
    trim_min, trim_max = tuning_sch["trimmer_pf"] or (0.0, 0.0)
    c_fitted_range = [round(c_fitted_fixed + trim_min, 1), round(c_fitted_fixed + trim_max, 1)]
    c_with_dnp_range = [round(c_fitted_fixed + trim_min, 1), round(c_fitted_fixed + c_dnp_sum + trim_max, 1)]

    c_req_fs = required_cap_pf(l_fs_nh)
    c_req_eff_nom = required_cap_pf(l_eff_nom)
    c_req_eff_low = required_cap_pf(l_eff_low)

    loop_calc = {
        "loop_rect_mm": [loop_w_mm, loop_h_mm],
        "trace_width_mm": trace_w_mm,
        "enclosed_area_mm2": area_mm2,
        "perimeter_mm": perim_mm,
        "grover_l_fs_nh": round(l_fs_nh, 2),
        "keepout_gaps_from_loop_centerline_mm": {
            "left": gap_left,
            "right": gap_right,
            "top": gap_top,
            "bottom": gap_bottom,
            "right_board_edge_margin": round(bx2 - lx2, 3),
            "bottom_board_edge_margin": round(by2 - ly2, 3),
        },
        "neumann_l_eff_nom_nh": round(l_eff_nom, 2),
        "l_eff_range_nh": [round(l_eff_low, 2), round(l_eff_high, 2)],
        "corner_rounding_deltas": corner_deltas,
        "c_req_27m195_pf": {
            "at_l_fs": round(c_req_fs, 1),
            "at_l_eff_nom": round(c_req_eff_nom, 1),
            "at_l_eff_low": round(c_req_eff_low, 1),
        },
        "schematic_tuning": tuning_sch,
        "fitted_c_range_pf": c_fitted_range,
        "fitted_plus_dnp_c_range_pf": c_with_dnp_range,
        "fitted_covers_27m195": c_fitted_range[0] <= c_req_eff_nom <= c_fitted_range[1],
        "fitted_plus_dnp_covers_l_eff_low": c_with_dnp_range[0] <= c_req_eff_low <= c_with_dnp_range[1],
    }

    # 3. ANT feed track clearance, micro-segments, and decoupling cap distances (#84, #85, #9)
    ant_feed_tracks = [
        t
        for t in board.GetTracks()
        if t.GetClass() == "PCB_TRACK"
        and t.GetNetname() == "ANT"
        and pcbnew.ToMM(t.GetWidth()) < 0.9
    ]
    min_ant_gap_mm = 999.0
    min_ant_gap_detail: dict[str, Any] | None = None

    for tr in ant_feed_tracks:
        lid = tr.GetLayer()
        hw = pcbnew.ToMM(tr.GetWidth()) / 2.0
        ax1, ay1 = pcbnew.ToMM(tr.GetStart().x), pcbnew.ToMM(tr.GetStart().y)
        ax2, ay2 = pcbnew.ToMM(tr.GetEnd().x), pcbnew.ToMM(tr.GetEnd().y)

        for other in board.GetTracks():
            onet = other.GetNetname()
            if onet in ("ANT", "GND", ""):
                continue
            if other.GetClass() == "PCB_VIA":
                vx, vy = pcbnew.ToMM(other.GetPosition().x), pcbnew.ToMM(other.GetPosition().y)
                vr = pcbnew.ToMM(other.GetWidth(lid)) / 2.0
                gap = _dist_point_seg(vx, vy, ax1, ay1, ax2, ay2) - hw - vr
                if gap < min_ant_gap_mm:
                    min_ant_gap_mm = gap
                    min_ant_gap_detail = {"other": f"via[{onet}]", "layer": board.GetLayerName(lid), "gap_mm": round(gap, 4)}
            elif other.GetLayer() == lid:
                bx1_, by1_ = pcbnew.ToMM(other.GetStart().x), pcbnew.ToMM(other.GetStart().y)
                bx2_, by2_ = pcbnew.ToMM(other.GetEnd().x), pcbnew.ToMM(other.GetEnd().y)
                ohw = pcbnew.ToMM(other.GetWidth()) / 2.0
                gap = _dist_seg_seg(ax1, ay1, ax2, ay2, bx1_, by1_, bx2_, by2_) - hw - ohw
                if gap < min_ant_gap_mm:
                    min_ant_gap_mm = gap
                    min_ant_gap_detail = {"other": f"track[{onet}]", "layer": board.GetLayerName(lid), "gap_mm": round(gap, 4)}

        for fp in board.GetFootprints():
            fref = fp.GetReference()
            if fref == "AE301":
                continue
            for pad in fp.Pads():
                pnet = pad.GetNetname()
                if pnet in ("ANT", "GND", ""):
                    continue
                if not pad.IsOnLayer(lid):
                    continue
                bb = pad.GetBoundingBox()
                gap = _dist_seg_rect(
                    ax1,
                    ay1,
                    ax2,
                    ay2,
                    pcbnew.ToMM(bb.GetLeft()),
                    pcbnew.ToMM(bb.GetTop()),
                    pcbnew.ToMM(bb.GetRight()),
                    pcbnew.ToMM(bb.GetBottom()),
                ) - hw
                if gap < min_ant_gap_mm:
                    min_ant_gap_mm = gap
                    min_ant_gap_detail = {
                        "other": f"pad[{fref}.{pad.GetNumber()}:{pnet}]",
                        "layer": board.GetLayerName(lid),
                        "gap_mm": round(gap, 4),
                    }

    # Micro-segments (< 0.01 mm) across board and near U201
    u201_fp = board.FindFootprintByReference("U201")
    u201_pos = (
        (pcbnew.ToMM(u201_fp.GetPosition().x), pcbnew.ToMM(u201_fp.GetPosition().y))
        if u201_fp
        else (0.0, 0.0)
    )
    micro_segments: list[dict[str, Any]] = []
    for tr in board.GetTracks():
        if tr.GetClass() != "PCB_TRACK":
            continue
        sx, sy = pcbnew.ToMM(tr.GetStart().x), pcbnew.ToMM(tr.GetStart().y)
        ex, ey = pcbnew.ToMM(tr.GetEnd().x), pcbnew.ToMM(tr.GetEnd().y)
        length = math.hypot(ex - sx, ey - sy)
        if length < 0.01:
            dist_u201 = math.hypot(sx - u201_pos[0], sy - u201_pos[1])
            micro_segments.append(
                {
                    "net": tr.GetNetname(),
                    "layer": board.GetLayerName(tr.GetLayer()),
                    "length_mm": round(length, 5),
                    "locked": bool(tr.IsLocked()),
                    "pos_mm": [round(sx, 3), round(sy, 3)],
                    "near_u201": dist_u201 <= 6.0,
                }
            )

    # Decoupling capacitor distances to RF IC supply pins
    decoupling_pairs = [
        ("U101", ["1"], ["C102", "C103"]),
        ("U201", ["1", "7"], ["C201", "C202"]),
        ("U301", ["5"], ["C301"]),
        ("U402", ["5"], ["C405"]),
        ("U501", ["4"], ["C501"]),
    ]
    decoupling_distances: list[dict[str, Any]] = []
    for ic_ref, pin_nums, cap_refs in decoupling_pairs:
        ic_fp = board.FindFootprintByReference(ic_ref)
        if not ic_fp:
            continue
        ic_pads = [p for p in ic_fp.Pads() if p.GetNumber() in pin_nums]
        for cap_ref in cap_refs:
            cap_fp = board.FindFootprintByReference(cap_ref)
            if not cap_fp:
                continue
            cap_vcc_pads = [p for p in cap_fp.Pads() if p.GetNetname() not in ("GND", "")]
            if not ic_pads or not cap_vcc_pads:
                continue
            best_dist = min(
                math.hypot(
                    pcbnew.ToMM(ip.GetPosition().x) - pcbnew.ToMM(cp.GetPosition().x),
                    pcbnew.ToMM(ip.GetPosition().y) - pcbnew.ToMM(cp.GetPosition().y),
                )
                for ip in ic_pads
                for cp in cap_vcc_pads
            )
            decoupling_distances.append(
                {
                    "ic": ic_ref,
                    "cap": cap_ref,
                    "supply_pin_to_cap_mm": round(best_dist, 2),
                }
            )

    clearance_micro_audit = {
        "min_ant_feed_gap_mm": round(min_ant_gap_mm, 4) if min_ant_gap_detail else None,
        "min_ant_feed_gap_detail": min_ant_gap_detail,
        "micro_segments_lt_0_01mm": micro_segments,
        "decoupling_distances": decoupling_distances,
    }

    # 4. Printed feature paste/silkscreen & wire-pad audit (#80, #12)
    printed_features: list[dict[str, Any]] = []
    paste_lid = board.GetLayerID("F.Paste")
    silk_lid = board.GetLayerID("F.Silkscreen")
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        fref = fp.GetReference()
        if not (fref in ("AE301", "J301") or fp.IsExcludedFromBOM() or fp.IsExcludedFromPosFiles()):
            continue
        pads_with_paste = [p.GetNumber() for p in fp.Pads() if paste_lid >= 0 and p.IsOnLayer(paste_lid)]
        rf = fp.Reference()
        printed_features.append(
            {
                "ref": fref,
                "excluded_from_bom": bool(fp.IsExcludedFromBOM()),
                "excluded_from_pos": bool(fp.IsExcludedFromPosFiles()),
                "pads_with_f_paste": pads_with_paste,
                "ref_visible_on_silk": bool(rf.IsVisible() and rf.GetLayer() == silk_lid),
            }
        )

    j301_fp = board.FindFootprintByReference("J301")
    wire_pad_audit: dict[str, Any] = {"present": j301_fp is not None}
    if j301_fp:
        j_pos = j301_fp.GetPosition()
        jx, jy = pcbnew.ToMM(j_pos.x), pcbnew.ToMM(j_pos.y)
        pad_types = [
            "PTH"
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
            else ("NPTH" if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else "SMD")
            for p in j301_fp.Pads()
        ]
        bb = j301_fp.Pads()[0].GetBoundingBox() if j301_fp.Pads() else j301_fp.GetBoundingBox()
        edge_clear = min(
            pcbnew.ToMM(bb.GetLeft()) - bx1,
            bx2 - pcbnew.ToMM(bb.GetRight()),
            pcbnew.ToMM(bb.GetTop()) - by1,
            by2 - pcbnew.ToMM(bb.GetBottom()),
        )
        # Check for any strain-relief PTH/NPTH hole within 6 mm of J301 (excluding H1..H4 mounting holes)
        strain_holes = []
        for fp in board.GetFootprints():
            r = fp.GetReference()
            if r.startswith("H"):
                continue
            for p in fp.Pads():
                if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                    d = math.hypot(pcbnew.ToMM(p.GetPosition().x) - jx, pcbnew.ToMM(p.GetPosition().y) - jy)
                    if d <= 6.0:
                        strain_holes.append({"ref": r, "dist_mm": round(d, 2)})
        wire_pad_audit.update(
            {
                "pos_mm": [round(jx, 2), round(jy, 2)],
                "pad_types": pad_types,
                "edge_clearance_mm": round(edge_clear, 3),
                "strain_relief_holes_within_6mm": strain_holes,
                "has_strain_relief": bool(strain_holes) or "PTH" in pad_types,
            }
        )

    # 5. DNP RF branch/stub audit (#29)
    # Build track adjacency graph per net to measure dead-end spur length leading into DNP RF pads.
    tracks_by_net: dict[str, list[tuple[float, float, float, float, float]]] = defaultdict(list)
    for tr in board.GetTracks():
        if tr.GetClass() != "PCB_TRACK":
            continue
        net = tr.GetNetname()
        if net in RF_NETS_FOR_DNP_AUDIT:
            tracks_by_net[net].append(
                (
                    pcbnew.ToMM(tr.GetStart().x),
                    pcbnew.ToMM(tr.GetStart().y),
                    pcbnew.ToMM(tr.GetEnd().x),
                    pcbnew.ToMM(tr.GetEnd().y),
                    pcbnew.ToMM(tr.GetWidth()),
                )
            )

    active_pads_by_net: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for fp in board.GetFootprints():
        if fp.IsDNP():
            continue
        for pad in fp.Pads():
            net = pad.GetNetname()
            if net in RF_NETS_FOR_DNP_AUDIT:
                active_pads_by_net[net].append((pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)))

    dnp_stubs: list[dict[str, Any]] = []
    for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
        if not fp.IsDNP():
            continue
        rf_pads = [p for p in fp.Pads() if p.GetNetname() in RF_NETS_FOR_DNP_AUDIT]
        if not rf_pads:
            continue
        for pad in rf_pads:
            net = pad.GetNetname()
            px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
            segs = tracks_by_net.get(net, [])
            # Walk graph from pad to nearest active pad or branch point of degree >= 3
            visited: set[int] = set()
            stub_len = 0.0
            cur_pts = [(px, py)]
            for _ in range(12):
                next_pts: list[tuple[float, float]] = []
                for cx, cy in cur_pts:
                    # Stop if an active pad is right at this vertex
                    if any(math.hypot(cx - ax, cy - ay) < 0.35 for ax, ay in active_pads_by_net.get(net, [])):
                        continue
                    incident = []
                    for idx, (sx, sy, ex, ey, _w) in enumerate(segs):
                        if idx in visited:
                            continue
                        if math.hypot(cx - sx, cy - sy) < 0.08:
                            incident.append((idx, ex, ey, math.hypot(ex - sx, ey - sy)))
                        elif math.hypot(cx - ex, cy - ey) < 0.08:
                            incident.append((idx, sx, sy, math.hypot(ex - sx, ey - sy)))
                    # Count total degree at (cx, cy) including already visited
                    deg = sum(
                        1
                        for sx, sy, ex, ey, _w in segs
                        if math.hypot(cx - sx, cy - sy) < 0.08 or math.hypot(cx - ex, cy - ey) < 0.08
                    )
                    if deg >= 3 and stub_len > 0.0:
                        continue
                    for idx, nx, ny, slen in incident:
                        visited.add(idx)
                        stub_len += slen
                        next_pts.append((nx, ny))
                if not next_pts:
                    break
                cur_pts = next_pts

            # Estimate lumped stray capacitance: ~0.12 pF/mm microstrip over 0.21 mm prepreg + ~0.15 pF pad
            est_stray_pf = round(0.15 + 0.12 * stub_len, 2)
            dnp_stubs.append(
                {
                    "ref": fp.GetReference(),
                    "pin": pad.GetNumber(),
                    "net": net,
                    "stub_length_mm": round(stub_len, 2),
                    "est_stray_pf": est_stray_pf,
                }
            )

    # 6. BOM LCSC completeness (#71-#74)
    bom_missing_fitted: list[dict[str, str]] = []
    bom_missing_dnp: list[dict[str, str]] = []
    bom_pcb_features: list[dict[str, str]] = []
    if bom_path.exists():
        with bom_path.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                lcsc = (row.get("LCSC") or "").strip()
                if lcsc:
                    continue
                fp_name = (row.get("Footprint") or "").strip()
                dnp_flag = (row.get("DNP") or "").strip().upper() == "DNP"
                entry = {
                    "designator": row.get("Designator", ""),
                    "comment": row.get("Comment", ""),
                    "footprint": fp_name,
                }
                if fp_name.startswith("Jumper:") or fp_name == "dogtra:WIRE_PAD":
                    bom_pcb_features.append(entry)
                elif dnp_flag:
                    bom_missing_dnp.append(entry)
                else:
                    bom_missing_fitted.append(entry)

    # 7. Optional DRC + schematic-parity in $TMPDIR
    parity_report: dict[str, Any] | None = None
    if run_parity:
        with tempfile.TemporaryDirectory() as td:
            hw_copy = Path(td) / "hardware"
            shutil.copytree(HARDWARE_DIR, hw_copy)
            pcb_copy = hw_copy / vcfg["folder"] / f"{stem}.kicad_pcb"
            rpt_path = Path(td) / "drc-parity.json"
            subprocess.run(
                [
                    KICAD_CLI,
                    "pcb",
                    "drc",
                    "--format",
                    "json",
                    "--severity-all",
                    "--schematic-parity",
                    "-o",
                    str(rpt_path),
                    str(pcb_copy),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            if rpt_path.exists():
                drc_data = json.loads(rpt_path.read_text(encoding="utf-8"))
                parity_report = {
                    "violations_by_type": dict(Counter(v.get("type", "unknown") for v in drc_data.get("violations", []))),
                    "unconnected_count": len(drc_data.get("unconnected_items", [])),
                    "parity_by_type": dict(Counter(v.get("type", "unknown") for v in drc_data.get("schematic_parity", []))),
                }

    return {
        "variant": vkey,
        "loop_topology": loop_topology,
        "loop_inductance": loop_calc,
        "keepouts": keepout_reports,
        "clearance_and_micro_stubs": clearance_micro_audit,
        "printed_features": printed_features,
        "wire_pad": wire_pad_audit,
        "dnp_rf_stubs": dnp_stubs,
        "bom_lcsc": {
            "bom_file": str(bom_path.relative_to(REPO_ROOT)),
            "missing_fitted": bom_missing_fitted,
            "missing_dnp": bom_missing_dnp,
            "non_placed_pcb_features": bom_pcb_features,
        },
        "parity": parity_report,
    }


def cmd_audit(args: argparse.Namespace) -> int:
    manifest = load_manifest()
    vkeys = resolve_variants(manifest, args.variant)
    results = [_audit_variant(manifest, vkey, args.parity) for vkey in vkeys]

    if args.json:
        print(json.dumps({"variants": results}, indent=2))
        return 0

    for res in results:
        vkey = res["variant"]
        print(f"=== Variant {vkey} RF & Layout Audit ===")

        lt = res["loop_topology"]
        print(f"  Loop topology (#11): {lt['status']} — sch={lt['schematic_pads']} pcb={lt['pcb_pads']}")
        if lt["issue"]:
            print(f"    -> {lt['issue']}")

        lc = res["loop_inductance"]
        print(
            f"  Loop geometry (#11,#86): {lc['loop_rect_mm'][0]} x {lc['loop_rect_mm'][1]} mm "
            f"(w={lc['trace_width_mm']} mm, A={lc['enclosed_area_mm2']} mm^2, P={lc['perimeter_mm']} mm)"
        )
        print(
            f"    L_fs (Grover)={lc['grover_l_fs_nh']} nH, "
            f"L_eff (4-layer eddy)={lc['neumann_l_eff_nom_nh']} nH "
            f"[range {lc['l_eff_range_nh'][0]}..{lc['l_eff_range_nh'][1]} nH]"
        )
        gaps = lc["keepout_gaps_from_loop_centerline_mm"]
        print(
            f"    Keepout gaps (mm): L={gaps['left']}, R={gaps['right']}, "
            f"T={gaps['top']}, B={gaps['bottom']} "
            f"(board edge: R={gaps['right_board_edge_margin']}, B={gaps['bottom_board_edge_margin']})"
        )
        cd = lc["corner_rounding_deltas"]
        print(
            "    Corner rounding delta L: "
            + ", ".join(f"{k}={v['inductance_delta_nh']} nH" for k, v in cd.items())
        )
        creq = lc["c_req_27m195_pf"]
        print(
            f"    C_res(27.195 MHz): @L_fs={creq['at_l_fs']} pF, "
            f"@L_eff_nom={creq['at_l_eff_nom']} pF, @L_eff_low={creq['at_l_eff_low']} pF | "
            f"Fitted={lc['fitted_c_range_pf']} pF (covers={lc['fitted_covers_27m195']}), "
            f"Fitted+DNP={lc['fitted_plus_dnp_c_range_pf']} pF"
        )

        print("  4-layer keepouts (#52):")
        for ko in res["keepouts"]:
            print(
                f"    {ko['role']} bbox={ko['bbox_mm']} layers={ko['layers']} "
                f"no_tracks={ko['no_tracks']} no_vias={ko['no_vias']} no_zone_fills={ko['no_zone_fills']} "
                f"intrusions={len(ko['intrusions'])}"
            )
            for intr in ko["intrusions"][:6]:
                print(f"      intrusion: {intr}")

        cl = res["clearance_and_micro_stubs"]
        print(
            f"  ANT feed min gap (#85): {cl['min_ant_feed_gap_mm']} mm "
            f"({cl['min_ant_feed_gap_detail']})"
        )
        near_u201 = [m for m in cl["micro_segments_lt_0_01mm"] if m["near_u201"]]
        print(
            f"  Micro-segments <0.01 mm (#84): total={len(cl['micro_segments_lt_0_01mm'])}, "
            f"near_U201={len(near_u201)}"
        )
        for ms in cl["micro_segments_lt_0_01mm"][:5]:
            print(f"    {ms}")
        print(
            "  Decoupling distances (#9): "
            + ", ".join(f"{d['cap']}->{d['ic']}={d['supply_pin_to_cap_mm']}mm" for d in cl["decoupling_distances"])
        )

        print("  Printed features (#80) & wire pad (#12):")
        for pf in res["printed_features"]:
            if pf["ref"] in ("AE301", "J301") or pf["pads_with_f_paste"]:
                print(
                    f"    {pf['ref']}: F.Paste={pf['pads_with_f_paste']}, "
                    f"ref_silk_visible={pf['ref_visible_on_silk']}"
                )
        wp = res["wire_pad"]
        if wp.get("present"):
            print(
                f"    J301: pos={wp['pos_mm']}, pads={wp['pad_types']}, "
                f"edge_clr={wp['edge_clearance_mm']} mm, strain_relief={wp['has_strain_relief']}"
            )

        print(f"  DNP RF branch/stubs (#29): {len(res['dnp_rf_stubs'])} pad(s)")
        for st in sorted(res["dnp_rf_stubs"], key=lambda x: -x["stub_length_mm"])[:8]:
            print(
                f"    {st['ref']}.{st['pin']} ({st['net']}): "
                f"stub={st['stub_length_mm']} mm, est_stray~{st['est_stray_pf']} pF"
            )

        bom = res["bom_lcsc"]
        print(
            f"  BOM LCSC (#71-#74): missing_fitted={[x['designator'] for x in bom['missing_fitted']]}, "
            f"missing_dnp={[x['designator'] for x in bom['missing_dnp']]}"
        )

        if res["parity"] is not None:
            pr = res["parity"]
            print(
                f"  DRC + schematic parity: violations={pr['violations_by_type']}, "
                f"unconnected={pr['unconnected_count']}, parity={pr['parity_by_type']}"
            )
    return 0


# ---------------------------------------------------------------------------
# DRC-Probe Subcommand
# ---------------------------------------------------------------------------


def _probe_variant_drc(manifest: dict[str, Any], vkey: str) -> dict[str, Any]:
    pcbnew = _require_pcbnew()
    vcfg = manifest["variants"][vkey]
    vdir = HARDWARE_DIR / vcfg["folder"]
    stem = vcfg["stem"]

    with tempfile.TemporaryDirectory() as td:
        hw_copy = Path(td) / "hardware"
        shutil.copytree(HARDWARE_DIR, hw_copy)
        vdir_copy = hw_copy / vcfg["folder"]
        pcb_copy = vdir_copy / f"{stem}.kicad_pcb"
        dru_copy = vdir_copy / f"{stem}.kicad_dru"

        # Assign explicit rule-area names in the temp PCB copy so A.intersectsArea(...) can target them.
        board = pcbnew.LoadBoard(str(pcb_copy))
        ae_fp = board.FindFootprintByReference("AE301")
        loop_pos = ae_fp.GetPosition() if ae_fp else pcbnew.VECTOR2I(0, 0)
        for zone in board.Zones():
            if not zone.GetIsRuleArea():
                continue
            parent = zone.GetParentGroup()
            if parent is None or parent.GetName() != "mod_antenna_rf":
                continue
            bb = zone.GetBoundingBox()
            if bb.Contains(loop_pos):
                zone.SetZoneName("ant_loop_keepout")
            else:
                zone.SetZoneName("ant_tune_keepout")
        pcbnew.SaveBoard(str(pcb_copy), board)

        # Patch .kicad_dru with tightened clearances + split 4-layer keepout rules.
        dru_text = dru_copy.read_text(encoding="utf-8") if dru_copy.exists() else "(version 1)\n"
        dru_text = re.sub(
            r'(\(rule\s+"ant_feed_clearance"\s*\(constraint\s+clearance\s+\(min\s+)[^)]+(\)\))',
            r"\g<1>0.50mm\g<2>",
            dru_text,
        )
        dru_text = re.sub(
            r'(\(rule\s+"rf_u201_track_clearance"\s*\(constraint\s+clearance\s+\(min\s+)[^)]+(\)\))',
            r"\g<1>0.30mm\g<2>",
            dru_text,
        )
        dru_text += """
(rule "probe_loop_keepout_tracks"
    (constraint disallow track)
    (condition "A.intersectsArea('ant_loop_keepout') && (A.NetName != 'ANT' || A.Layer != 'F.Cu')")
)

(rule "probe_tune_keepout_tracks"
    (constraint disallow track)
    (condition "A.intersectsArea('ant_tune_keepout') && (A.Layer != 'F.Cu' || (A.NetName != 'ANT' && A.NetName != 'TUNE_A' && A.NetName != 'TUNE_B' && A.NetName != 'TUNE_C'))")
)
"""
        dru_copy.write_text(dru_text, encoding="utf-8")

        rpt_path = Path(td) / "probe-drc.json"
        subprocess.run(
            [KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", str(rpt_path), str(pcb_copy)],
            check=False,
            capture_output=True,
            text=True,
        )
        data = json.loads(rpt_path.read_text(encoding="utf-8"))

    violations = data.get("violations", [])
    items_out = [
        {
            "type": v.get("type", "unknown"),
            "severity": v.get("severity", "error"),
            "description": v.get("description", ""),
            "items": [it.get("description", "") for it in v.get("items", [])],
        }
        for v in violations
    ]
    return {
        "variant": vkey,
        "violation_count": len(items_out),
        "unconnected_count": len(data.get("unconnected_items", [])),
        "violations": items_out,
    }


def cmd_drc_probe(args: argparse.Namespace) -> int:
    manifest = load_manifest()
    vkeys = resolve_variants(manifest, args.variant)
    reports = [_probe_variant_drc(manifest, vkey) for vkey in vkeys]

    if args.json:
        print(json.dumps({"variants": reports}, indent=2))
        return 0

    for rep in reports:
        print(
            f"=== Variant {rep['variant']} DRC Probe "
            f"(ant_feed=0.50mm, rf_u201=0.30mm, split keepouts) ==="
        )
        print(f"  Violations: {rep['violation_count']}, Unconnected: {rep['unconnected_count']}")
        for idx, v in enumerate(rep["violations"], start=1):
            print(f"  {idx}. [{v['type']}] {v['description']}")
            for it in v["items"]:
                print(f"       - {it}")
    return 0


# ---------------------------------------------------------------------------
# SPICE Subcommand
# ---------------------------------------------------------------------------


def _run_ngspice(deck_path: Path) -> str:
    if shutil.which(NGSPICE_BIN) is None:
        raise RuntimeError(f"'{NGSPICE_BIN}' executable not found on PATH")
    res = subprocess.run(
        [NGSPICE_BIN, "-b", str(deck_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout


def _parse_meas(stdout: str) -> dict[str, float]:
    out: dict[str, float] = {}
    pat = re.compile(r"^\s*([A-Za-z0-9_]+)\s*=\s*([-+]?[0-9]+(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?)\b")
    for line in stdout.splitlines():
        m = pat.match(line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


def _spice_loop(workdir: Path) -> dict[str, Any]:
    # Candidate C0G bank: 412 pF fixed base (330 pF + 82 pF) + 4 switched 0603 C0G steps
    # [27, 56, 100, 200] pF + CV301 (7-50 pF, span 43 pF).
    # Max step = 29 pF -> guaranteed >= 14 pF overlap between adjacent states, zero gaps!
    base_pf = 412.0
    steps_pf = [27.0, 56.0, 100.0, 200.0]
    trim_min, trim_max = 7.0, 50.0

    states = []
    for mask in range(1 << len(steps_pf)):
        switched = sum(steps_pf[i] for i in range(len(steps_pf)) if (mask >> i) & 1)
        c_min = base_pf + switched + trim_min
        c_max = base_pf + switched + trim_max
        states.append(
            {
                "mask": f"{mask:04b}",
                "switched_pf": switched,
                "c_min_pf": c_min,
                "c_max_pf": c_max,
                "l_max_nh": round(1e9 / (((2.0 * math.pi * F0_HZ) ** 2) * (c_min * 1e-12)), 2),
                "l_min_nh": round(1e9 / (((2.0 * math.pi * F0_HZ) ** 2) * (c_max * 1e-12)), 2),
            }
        )
    states.sort(key=lambda s: s["c_min_pf"])

    overlaps = [round(states[i]["c_max_pf"] - states[i + 1]["c_min_pf"], 1) for i in range(len(states) - 1)]
    min_overlap_pf = min(overlaps)
    has_gap = any(ov < 0.0 for ov in overlaps)

    # Run ngspice AC sweep for baseline vs candidate across L_eff = 45, 55, 65, 70 nH
    l_values = [45.0, 55.0, 65.0, 70.0]
    best_by_l: dict[float, dict[str, Any]] = {}
    deck_lines = [
        "* Case 1: Loop Antenna Resonance & Tuning Bank (Baseline vs Phase 1 Candidate)",
        "V1 src 0 DC 0 AC 1",
        "* Baseline Case A: Shorted loop (both AE301 pads on ANT) with optional L301=1uH + 47pF + 28pF",
        "Rsrc_short src n_short 200",
        "L301_short n_short 0 1u",
        "Ctot_short n_short 0 75p",
        "Rloss_short n_short 0 5k",
        "* Baseline Case B: 1-turn ANT-to-GND loop (L=55nH) with fitted 47pF + 28pF (75pF)",
        "Rsrc_b55 src n_b55 200",
        "L_b55 n_b55 n_b55_r 55n",
        "R_b55 n_b55_r 0 0.25",
        "C_b55 n_b55 0 75p",
    ]
    for l_nh in l_values:
        c_req = required_cap_pf(l_nh)
        # Pick matching jumper state and midpoint trimmer capacitance
        chosen = next(s for s in states if s["c_min_pf"] <= c_req <= s["c_max_pf"])
        c_trim = round(c_req - base_pf - chosen["switched_pf"], 2)
        best_by_l[l_nh] = {
            "c_req_pf": round(c_req, 1),
            "jumper_mask": chosen["mask"],
            "switched_pf": chosen["switched_pf"],
            "cv301_pf": c_trim,
        }
        tag = f"l{int(l_nh)}"
        deck_lines.extend(
            [
                f"* Candidate 1-turn loop L_eff={l_nh} nH (mask={chosen['mask']}, C_tot={c_req:.2f} pF)",
                f"Rsrc_{tag} src n_{tag} 200",
                f"L_{tag} n_{tag} n_{tag}_r {l_nh}n",
                f"R_{tag} n_{tag}_r 0 0.25",
                f"C_{tag} n_{tag} 0 {c_req:.2f}p",
            ]
        )

    deck_lines.extend(
        [
            ".control",
            "ac dec 400 10meg 80meg",
            "meas ac f_short max_at vmag(n_short)",
            "meas ac v27_short find vmag(n_short) at=27.195meg",
            "meas ac f_b55 max_at vmag(n_b55)",
            "meas ac v27_b55 find vmag(n_b55) at=27.195meg",
        ]
    )
    for l_nh in l_values:
        tag = f"l{int(l_nh)}"
        deck_lines.append(f"meas ac f_{tag} max_at vmag(n_{tag})")
        deck_lines.append(f"meas ac v27_{tag} find vmag(n_{tag}) at=27.195meg")
    deck_lines.extend(["quit", ".endc", ".end"])

    deck_path = workdir / "loop.cir"
    deck_path.write_text("\n".join(deck_lines) + "\n", encoding="utf-8")
    meas = _parse_meas(_run_ngspice(deck_path))

    for l_nh in l_values:
        tag = f"l{int(l_nh)}"
        best_by_l[l_nh]["sim_f_res_mhz"] = round(meas[f"f_{tag}"] / 1e6, 3)
        best_by_l[l_nh]["sim_vmag_27m2"] = round(meas[f"v27_{tag}"], 4)

    return {
        "case": "loop",
        "deck": str(deck_path),
        "baseline": {
            "shorted_plus_1uh_f_res_mhz": round(meas["f_short"] / 1e6, 3),
            "shorted_plus_1uh_vmag_27m2": round(meas["v27_short"], 4),
            "one_turn_55nh_75pf_f_res_mhz": round(meas["f_b55"] / 1e6, 3),
            "one_turn_55nh_75pf_vmag_27m2": round(meas["v27_b55"], 4),
        },
        "candidate_bank": {
            "fixed_base_pf": base_pf,
            "switched_steps_pf": steps_pf,
            "trimmer_span_pf": [trim_min, trim_max],
            "total_c_span_pf": [states[0]["c_min_pf"], states[-1]["c_max_pf"]],
            "l_eff_coverage_nh": [states[-1]["l_min_nh"], states[0]["l_max_nh"]],
            "min_adjacent_overlap_pf": min_overlap_pf,
            "has_tuning_gap": has_gap,
            "per_leff_results": {str(int(k)): v for k, v in best_by_l.items()},
        },
    }


def _spice_envelope(workdir: Path) -> dict[str, Any]:
    # Compare 3.3V-only baseline (starved GALI-21+, 1 nF caps, single diode)
    # against 3.3V-native NPN (~5.6 mA) + 100 nF coupling + BAT54S Greinacher doubler + MCP6001 buffer.
    deck_ac_dc = workdir / "envelope_ac_op.cir"
    deck_ac_dc.write_text(
        """* Case 2a: Envelope Detector 3.3V DC Operating Point & AC Frequency Response
.model DBAT D(IS=2e-7 RS=2.4 N=1.05 CJO=10p VJ=0.34 M=0.35 BV=30)
.model QNPN NPN(IS=1e-14 BF=180 VAF=80 IKF=0.15 RE=0.5 RC=2 CJE=4p CJC=2p TF=0.35n)

Vdd_b vdd_b 0 DC 3.3
Vdd_c vdd_c 0 DC 3.3

* Baseline: GALI-21+ behavioral model on 3.3V with R404=10R, L401=1uH, C403=C404=1nF
Vin_b in_b 0 DC 0 AC 1
Rsrc_b in_b b_in 50
C403_b b_in b_mmic_in 1n
Rin_b b_mmic_in 0 50
R404_b vdd_b b_bias 10
L401_b b_bias b_out 1u
Gmmic_dc b_out 0 value={0.040 * max(0, (v(b_out)-2.95)/0.55) + 1e-4*v(b_out)}
Gmmic_ac b_out 0 value={0.08 * min(1, max(0.05, (v(b_out)-2.8)/0.7)) * v(b_mmic_in)}
Rout_b b_out 0 100
C404_b b_out env_rf_b 1n
Rleak_b env_rf_b 0 100Meg
D401_b env_rf_b env_raw_b DBAT
C401_b env_raw_b 0 1n
R401_b env_raw_b 0 47k

* Candidate: 3.3V NPN CE stage + 100nF coupling + BAT54S Greinacher doubler
Vin_c in_c 0 DC 0 AC 1
Rsrc_c in_c c_in 50
C_in_c c_in c_base 100n
R_b1 vdd_c c_base 10k
R_b2 c_base 0 5.6k
Q1 c_col c_base c_em QNPN
R_e c_em 0 68
R_ebyp c_em c_ebyp 15
C_ebyp c_ebyp 0 100n
R_c vdd_c c_col 150
C_out_c c_col env_rf_c 100n
D1 0 env_rf_c DBAT
D2 env_rf_c env_raw_c DBAT
C_hold env_raw_c 0 1n
R_hold env_raw_c 0 47k

.control
op
let idd_b_ma = -i(Vdd_b) * 1000
let idd_c_ma = -i(Vdd_c) * 1000
let v_b_out = v(b_out)
let v_c_col = v(c_col)
print idd_b_ma idd_c_ma v_b_out v_c_col
ac dec 100 100k 40meg
meas ac b_gain_455k find vmag(env_rf_b) at=455k
meas ac b_gain_10m7 find vmag(env_rf_b) at=10.7meg
meas ac b_gain_27m2 find vmag(env_rf_b) at=27.195meg
meas ac c_gain_455k find vmag(env_rf_c) at=455k
meas ac c_gain_10m7 find vmag(env_rf_c) at=10.7meg
meas ac c_gain_27m2 find vmag(env_rf_c) at=27.195meg
quit
.endc
.end
""",
        encoding="utf-8",
    )
    ac_out = _run_ngspice(deck_ac_dc)
    ac_meas = _parse_meas(ac_out)

    # Sweep amplitude at 455 kHz, 10.7 MHz, and 27.195 MHz for monotonic 0-2.5V ADC_ENV verification
    amplitudes_mv = [10, 30, 60, 120, 200]
    freqs = [("455k", 455e3, "5n", "80u", "60u"), ("10m7", 10.7e6, "0.5n", "25u", "18u"), ("27m2", 27.195e6, "0.25n", "20u", "14u")]
    sweep_results: dict[str, list[dict[str, float]]] = {}

    for flabel, f_hz, tstep, tstop, tmeas_start in freqs:
        rows: list[dict[str, float]] = []
        for amp_mv in amplitudes_mv:
            amp_v = amp_mv * 1e-3
            tdeck = workdir / f"env_tran_{flabel}_{amp_mv}mv.cir"
            tdeck.write_text(
                f"""* Envelope transient at {flabel} {amp_mv}mVpk
.model DBAT D(IS=2e-7 RS=2.4 N=1.05 CJO=10p VJ=0.34 M=0.35 BV=30)
.model QNPN NPN(IS=1e-14 BF=180 VAF=80 IKF=0.15 RE=0.5 RC=2 CJE=4p CJC=2p TF=0.35n)
Vdd vdd 0 DC 3.3
Vin in_s 0 SIN(0 {amp_v:.5f} {f_hz:.1f})
Rsrc in_s c_in 50
C_in c_in c_base 100n
R_b1 vdd c_base 10k
R_b2 c_base 0 5.6k
Q1 c_col c_base c_em QNPN
R_e c_em 0 68
R_ebyp c_em c_ebyp 15
C_ebyp c_ebyp 0 100n
R_c vdd c_col 150
C_out c_col env_rf 100n
D1 0 env_rf DBAT
D2 env_rf env_raw DBAT
C_hold env_raw 0 1n
R_hold env_raw 0 47k
* Behavioral MCP6001 non-inverting 3x buffer (R406=20k, R407=10k) clamped to 0..3.28V + 10k/33k divider (0-2.5V range)
B_buf env_amp 0 V={{min(3.28, max(0.0, 3.0 * v(env_raw)))}}
R_div1 env_amp adc_env 10k
R_div2 adc_env 0 33k
.control
tran {tstep} {tstop}
meas tran env_raw_v avg v(env_raw) from={tmeas_start} to={tstop}
meas tran adc_env_v avg v(adc_env) from={tmeas_start} to={tstop}
quit
.endc
.end
""",
                encoding="utf-8",
            )
            tmeas = _parse_meas(_run_ngspice(tdeck))
            rows.append(
                {
                    "vin_pk_mv": float(amp_mv),
                    "env_raw_v": round(tmeas["env_raw_v"], 4),
                    "adc_env_v": round(tmeas["adc_env_v"], 4),
                }
            )
        sweep_results[flabel] = rows

    monotonic = all(
        all(rows[i]["adc_env_v"] < rows[i + 1]["adc_env_v"] for i in range(len(rows) - 1))
        and all(0.0 <= r["adc_env_v"] <= 2.55 for r in rows)
        for rows in sweep_results.values()
    )

    return {
        "case": "envelope",
        "deck": str(deck_ac_dc),
        "baseline_3v3": {
            "v_mmic_collector_v": round(ac_meas["v_b_out"], 3),
            "supply_current_ma": round(ac_meas["idd_b_ma"], 2),
            "gain_to_env_rf_455k": round(ac_meas["b_gain_455k"], 4),
            "gain_to_env_rf_10m7": round(ac_meas["b_gain_10m7"], 4),
            "gain_to_env_rf_27m2": round(ac_meas["b_gain_27m2"], 4),
        },
        "candidate_3v3": {
            "v_npn_collector_v": round(ac_meas["v_c_col"], 3),
            "supply_current_ma": round(ac_meas["idd_c_ma"], 2),
            "supply_under_10ma": ac_meas["idd_c_ma"] < 10.0,
            "gain_to_env_rf_455k": round(ac_meas["c_gain_455k"], 3),
            "gain_to_env_rf_10m7": round(ac_meas["c_gain_10m7"], 3),
            "gain_to_env_rf_27m2": round(ac_meas["c_gain_27m2"], 3),
            "adc_env_monotonic_0_to_2v5": monotonic,
            "amplitude_sweeps": sweep_results,
        },
    }


def _spice_tr_switch(workdir: Path) -> dict[str, Any]:
    per = 1.0 / F0_HZ
    t_start = 40.0 * per
    t_stop = 60.0 * per

    deck = workdir / "tr_switch.cir"
    deck.write_text(
        f"""* Case 3: SN74LVC1G3157 T/R Switch, TX Harmonics, DC-Block & Variant C LO Leakage
.model DESD D(IS=1e-13 RS=2 N=1.05 CJO=0.5p BV=20)
.subckt SW3157_TXON com nc no vcc gnd
R_on com no 8
C_no no gnd 5.2p
C_com com gnd 5.2p
C_nc nc gnd 5.2p
C_feed com nc 0.45p
D_g1 gnd com DESD
D_v1 com vcc DESD
D_g2 gnd no DESD
D_v2 no vcc DESD
D_g3 gnd nc DESD
D_v3 nc vcc DESD
.ends

Vdd vcc 0 DC 3.3

* --- Baseline: Direct 3.3V square wave -> R201=22R -> U203(8R) -> U301(8R) -> grounded loop ---
Vtx_b tx_b 0 PULSE(0 3.3 0 1n 1n {per / 2.0 - 1e-9:.9e} {per:.9e})
R201_b tx_b u203_b_in 22
R_u203_b u203_b_in u203_b_out 8
X301_b ant_b rx_in_b u203_b_out vcc 0 SW3157_TXON
Lloop_b ant_b ant_b_g 55n
Rloop_b ant_b_g sens_b 1.2
Vmeas_b sens_b 0 DC 0
Cloop_b ant_b 0 622.6p
Rrx_b rx_in_b 0 330

* --- Candidate: 5th-order 35MHz Chebyshev LPF (100p/330n/180p/330n/100p) + post-switch DC-block + RX shunt ---
* U203 CMOS output already swings 0..3.3V (1.65V DC avg), so DC-coupling through L2/L4 centers X301_c at 1.65V with zero RC bias lag.
Vtx_c tx_c 0 PULSE(0 3.3 0 1n 1n {per / 2.0 - 1e-9:.9e} {per:.9e})
R201_c tx_c u203_c_in 22
R_u203_c u203_c_in lpf_in 8
C1_lpf lpf_in 0 100p
L2_lpf lpf_in lpf_mid 330n
C2_lpf lpf_mid 0 180p
L4_lpf lpf_mid lpf_out 330n
C3_lpf lpf_out 0 100p
X301_c sw_ant_c rx_in_c lpf_out vcc 0 SW3157_TXON
* Optional RX shunt switch (8R to GND during TX)
R_rx_shunt rx_in_c 0 8
Cdc_ant_c sw_ant_c ant_c 4.7n
Lloop_c ant_c ant_c_g 55n
Rloop_c ant_c_g sens_c 1.2
Vmeas_c sens_c 0 DC 0
Cloop_c ant_c 0 622.6p

* --- Standalone LPF 50R S21 & Variant C backward LO_RX -> ANT leakage (RX mode) ---
Vac_lpf lpf_ac_src 0 DC 0 AC 2
R_ac_s lpf_ac_src lpf_ac_in 50
C1_ac lpf_ac_in 0 100p
L2_ac lpf_ac_in lpf_ac_mid 330n
C2_ac lpf_ac_mid 0 180p
L4_ac lpf_ac_mid lpf_ac_out 330n
C3_ac lpf_ac_out 0 100p
R_ac_l lpf_ac_out 0 50

* Variant C backward LO leakage (27.195MHz 1.65Vpk LO_RX -> C_feed(0.45p)/mixer -> R301 -> U301(8R) -> 50R loop)
Vlo_varc lo_src 0 DC 0 AC 1.65
* Baseline Variant C: direct passive BAT54S mixer coupling (~2.5pF stray + 1k R902/R903) -> R301=100R -> U301(8R) -> ANT(50R)
C_mix_b lo_src rx_varc_b 2.5p
R301_varc_b rx_varc_b ant_varc_b 108
Rant_varc_b ant_varc_b 0 50
* Candidate Variant C: series 330R / RX shunt isolation (~20 dB additional reverse isolation)
C_mix_c lo_src rx_varc_c 0.25p
R301_varc_c rx_varc_c ant_varc_c 330
Rant_varc_c ant_varc_c 0 50

.control
ac dec 200 1meg 200meg
meas ac lpf_il_27m2 find vdb(lpf_ac_out) at=27.195meg
meas ac lpf_atten_81m6 find vdb(lpf_ac_out) at=81.585meg
meas ac lpf_atten_136m find vdb(lpf_ac_out) at=135.975meg
meas ac varc_lo_leak_b find vdb(ant_varc_b) at=27.195meg
meas ac varc_lo_leak_c find vdb(ant_varc_c) at=27.195meg

tran 0.1n {t_stop:.9e} {t_start:.9e}
meas tran i_dc_loop_b avg i(Vmeas_b)
meas tran i_dc_loop_c avg i(Vmeas_c)
meas tran v_ant_b_min min v(ant_b)
meas tran v_ant_b_max max v(ant_b)
meas tran v_sw_c_min min v(sw_ant_c)
meas tran v_sw_c_max max v(sw_ant_c)
meas tran v_rx_leak_b pp v(rx_in_b)
meas tran v_rx_leak_c pp v(rx_in_c)
linearize v(ant_b) v(ant_c)
fft v(ant_b) v(ant_c)
meas sp b_f1 max vmag(ant_b) from=24meg to=30meg
meas sp b_f3 max vmag(ant_b) from=78meg to=85meg
meas sp b_f5 max vmag(ant_b) from=130meg to=142meg
meas sp c_f1 max vmag(ant_c) from=24meg to=30meg
meas sp c_f3 max vmag(ant_c) from=78meg to=85meg
meas sp c_f5 max vmag(ant_c) from=130meg to=142meg
quit
.endc
.end
""",
        encoding="utf-8",
    )
    meas = _parse_meas(_run_ngspice(deck))

    def _dbc(h_val: float, f1_val: float) -> float:
        return round(20.0 * math.log10(max(1e-12, h_val) / max(1e-12, f1_val)), 2)

    b_f3_dbc = _dbc(meas["b_f3"], meas["b_f1"])
    b_f5_dbc = _dbc(meas["b_f5"], meas["b_f1"])
    c_f3_dbc = _dbc(meas["c_f3"], meas["c_f1"])
    c_f5_dbc = _dbc(meas["c_f5"], meas["c_f1"])

    return {
        "case": "tr-switch",
        "deck": str(deck),
        "baseline": {
            "dc_loop_short_ma": round(meas["i_dc_loop_b"] * 1e3, 2),
            "v_ant_min_v": round(meas["v_ant_b_min"], 3),
            "v_ant_max_v": round(meas["v_ant_b_max"], 3),
            "tx_to_rx_leak_vpp": round(meas["v_rx_leak_b"], 4),
            "f1_27m2_vpk": round(meas["b_f1"], 4),
            "h3_81m6_dbc": b_f3_dbc,
            "h5_136m_dbc": b_f5_dbc,
            "varc_lo_to_ant_dbv": round(meas["varc_lo_leak_b"], 2),
        },
        "candidate": {
            "lpf_50r_il_27m2_db": round(-meas["lpf_il_27m2"], 3),
            "lpf_50r_rej_81m6_db": round(-meas["lpf_atten_81m6"], 2),
            "lpf_50r_rej_136m_db": round(-meas["lpf_atten_136m"], 2),
            "dc_loop_current_ma": round(meas["i_dc_loop_c"] * 1e3, 3),
            "v_sw_ant_min_v": round(meas["v_sw_c_min"], 3),
            "v_sw_ant_max_v": round(meas["v_sw_c_max"], 3),
            "tx_to_rx_leak_vpp": round(meas["v_rx_leak_c"], 5),
            "f1_27m2_vpk": round(meas["c_f1"], 4),
            "h3_81m6_dbc": c_f3_dbc,
            "h5_136m_dbc": c_f5_dbc,
            "h3_extra_suppression_db": round(b_f3_dbc - c_f3_dbc, 2),
            "h5_extra_suppression_db": round(b_f5_dbc - c_f5_dbc, 2),
            "varc_lo_to_ant_dbv": round(meas["varc_lo_leak_c"], 2),
            "varc_lo_leak_reduction_db": round(meas["varc_lo_leak_b"] - meas["varc_lo_leak_c"], 2),
        },
    }


def _spice_crystal_mixer(workdir: Path) -> dict[str, Any]:
    # 1. Crystal load capacitance (25 MHz X322525MMB4SI, C_L = 10 pF)
    # C_eff = C_internal + (C203 * C204) / (C203 + C204) + C_stray
    c_internal_pf = 10.0  # Si5351 default crystal load capacitance register (or 8 pF option)
    c_stray_pf = 2.5
    c203_pf = 18.0
    c204_pf = 18.0
    c_eff_fitted = c_internal_pf + (c203_pf * c204_pf) / (c203_pf + c204_pf) + c_stray_pf
    # With C203/C204 DNP and Si5351 CL=8 pF setting + 2.5 pF stray -> ~10.5 pF (within 0.5 pF of 10 pF!)
    c_eff_dnp_cl8 = 8.0 + c_stray_pf
    c_eff_dnp_cl10 = 10.0 + c_stray_pf

    # Motional pulling estimate: df/f = Cm / (2 * (C0 + C_L))
    cm_pf = 0.015  # Typical 25 MHz 3225 crystal motional capacitance (~15 fF)
    c0_pf = 3.0

    def _pull_ppm(cl_pf: float) -> float:
        return 1e6 * cm_pf * (1.0 / (2.0 * (c0_pf + cl_pf)) - 1.0 / (2.0 * (c0_pf + 10.0)))

    # 2. MC3361 input match & Variant B 10.7 MHz image rejection in ngspice
    deck = workdir / "crystal_mixer.cir"
    deck.write_text(
        """* Case 4: MC3361 Input Match (A/B) & Variant B Preselector Image Rejection
Vant src 0 DC 0 AC 2

* Baseline: R301=100R -> R501=330R -> C505=68pF -> MC3361 RF_IN (3.3k || 2.2pF)
Rsrc_b src rx_ant_b 50
R301_b rx_ant_b rx_in_b 100
R501_b rx_in_b mix_node_b 330
C505_b mix_node_b mc_in_b 68p
Rmc_b mc_in_b 0 3.3k
Cmc_b mc_in_b 0 2.2p

* Candidate: 2-pole 27.195 MHz LC preselector + impedance match (all 0603 E12)
Rsrc_c src rx_ant_c 50
C_in rx_ant_c n1 22p
L1_tank n1 n1_r 330n
R1_q n1_r 0 1.5
C1_tank n1 0 82p
C_cpl n1 mc_in_c 8.2p
L2_tank mc_in_c n2_r 470n
R2_q n2_r 0 2.0
C2_tank mc_in_c 0 68p
Rmc_c mc_in_c 0 3.3k
Cmc_c mc_in_c 0 2.2p

.control
ac dec 400 1meg 60meg
meas ac b_vdb_27m2 find vdb(mc_in_b) at=27.195meg
meas ac b_img_lo find vdb(mc_in_b) at=5.795meg
meas ac b_img_hi find vdb(mc_in_b) at=48.595meg
meas ac c_vdb_27m2 find vdb(mc_in_c) at=27.195meg
meas ac c_vdb_peak max vdb(mc_in_c) from=24meg to=30meg
meas ac c_f_peak max_at vdb(mc_in_c) from=24meg to=30meg
meas ac c_img_lo find vdb(mc_in_c) at=5.795meg
meas ac c_img_hi find vdb(mc_in_c) at=48.595meg
quit
.endc
.end
""",
        encoding="utf-8",
    )
    meas = _parse_meas(_run_ngspice(deck))

    # Transducer power gain GT = V_dbv + 10*log10(50 / 3300) = V_dbv - 18.195 dB
    gt_offset = 10.0 * math.log10(50.0 / 3300.0)
    b_gt = meas["b_vdb_27m2"] + gt_offset
    c_gt = meas["c_vdb_27m2"] + gt_offset

    return {
        "case": "crystal-mixer",
        "deck": str(deck),
        "crystal_load_25mhz": {
            "target_cl_pf": 10.0,
            "fitted_18pf_cl_eff_pf": round(c_eff_fitted, 2),
            "fitted_18pf_pull_ppm": round(_pull_ppm(c_eff_fitted), 1),
            "dnp_si5351_cl8_eff_pf": round(c_eff_dnp_cl8, 2),
            "dnp_si5351_cl8_pull_ppm": round(_pull_ppm(c_eff_dnp_cl8), 1),
            "dnp_si5351_cl10_eff_pf": round(c_eff_dnp_cl10, 2),
            "dnp_si5351_cl10_pull_ppm": round(_pull_ppm(c_eff_dnp_cl10), 1),
        },
        "mc3361_mixer_input": {
            "baseline": {
                "vdb_27m2": round(meas["b_vdb_27m2"], 2),
                "transducer_gain_db": round(b_gt, 2),
                "img_rej_5m795_db": round(meas["b_vdb_27m2"] - meas["b_img_lo"], 2),
                "img_rej_48m595_db": round(meas["b_vdb_27m2"] - meas["b_img_hi"], 2),
            },
            "candidate_lc_preselector": {
                "peak_freq_mhz": round(meas["c_f_peak"] / 1e6, 3),
                "vdb_27m2": round(meas["c_vdb_27m2"], 2),
                "transducer_gain_db": round(c_gt, 2),
                "gain_improvement_db": round(c_gt - b_gt, 2),
                "img_rej_5m795_db": round(meas["c_vdb_27m2"] - meas["c_img_lo"], 2),
                "img_rej_48m595_db": round(meas["c_vdb_27m2"] - meas["c_img_hi"], 2),
            },
        },
    }


def cmd_spice(args: argparse.Namespace) -> int:
    cases = ["loop", "envelope", "tr-switch", "crystal-mixer"] if args.case == "all" else [args.case]

    def _run_all(workdir: Path) -> list[dict[str, Any]]:
        workdir.mkdir(parents=True, exist_ok=True)
        out: list[dict[str, Any]] = []
        for c in cases:
            if c == "loop":
                out.append(_spice_loop(workdir))
            elif c == "envelope":
                out.append(_spice_envelope(workdir))
            elif c == "tr-switch":
                out.append(_spice_tr_switch(workdir))
            elif c == "crystal-mixer":
                out.append(_spice_crystal_mixer(workdir))
        return out

    if args.workdir is not None:
        results = _run_all(args.workdir.resolve())
    else:
        with tempfile.TemporaryDirectory() as td:
            results = _run_all(Path(td))

    if args.json:
        print(json.dumps({"cases": results}, indent=2))
        return 0

    for res in results:
        c = res["case"]
        print(f"=== SPICE Case: {c} ===")
        if c == "loop":
            b = res["baseline"]
            cand = res["candidate_bank"]
            print(
                f"  Baseline shorted+1uH (75pF): f_res={b['shorted_plus_1uh_f_res_mhz']} MHz, "
                f"|V_27.195|={b['shorted_plus_1uh_vmag_27m2']}"
            )
            print(
                f"  Baseline 1-turn 55nH+75pF:   f_res={b['one_turn_55nh_75pf_f_res_mhz']} MHz, "
                f"|V_27.195|={b['one_turn_55nh_75pf_vmag_27m2']}"
            )
            print(
                f"  Candidate 0603 C0G bank: base={cand['fixed_base_pf']} pF + steps={cand['switched_steps_pf']} pF "
                f"+ CV301={cand['trimmer_span_pf']} pF"
            )
            print(
                f"    C_span={cand['total_c_span_pf']} pF -> covers L_eff={cand['l_eff_coverage_nh']} nH | "
                f"min_overlap={cand['min_adjacent_overlap_pf']} pF, gaps={cand['has_tuning_gap']}"
            )
            for l_key, row in cand["per_leff_results"].items():
                print(
                    f"    L_eff={l_key} nH: C_req={row['c_req_pf']} pF (mask={row['jumper_mask']}, "
                    f"CV301={row['cv301_pf']} pF) -> f_res={row['sim_f_res_mhz']} MHz, |V_27.195|={row['sim_vmag_27m2']}"
                )
        elif c == "envelope":
            b = res["baseline_3v3"]
            cand = res["candidate_3v3"]
            print(
                f"  Baseline (3.3V GALI-21+): V_out={b['v_mmic_collector_v']} V, I_dd={b['supply_current_ma']} mA, "
                f"|H_env|@455k/10.7M/27.2M = {b['gain_to_env_rf_455k']} / {b['gain_to_env_rf_10m7']} / {b['gain_to_env_rf_27m2']}"
            )
            print(
                f"  Candidate (3.3V NPN + BAT54S doubler): V_c={cand['v_npn_collector_v']} V, "
                f"I_dd={cand['supply_current_ma']} mA (<10mA={cand['supply_under_10ma']}), "
                f"|H_env|@455k/10.7M/27.2M = {cand['gain_to_env_rf_455k']} / {cand['gain_to_env_rf_10m7']} / {cand['gain_to_env_rf_27m2']}"
            )
            print(f"    ADC_ENV monotonic 0..2.5 V across all 3 frequencies: {cand['adc_env_monotonic_0_to_2v5']}")
            for flabel, rows in cand["amplitude_sweeps"].items():
                pts = ", ".join(f"{int(r['vin_pk_mv'])}mV->{r['adc_env_v']}V" for r in rows)
                print(f"      {flabel}: {pts}")
        elif c == "tr-switch":
            b = res["baseline"]
            cand = res["candidate"]
            print(
                f"  Baseline direct CMOS -> grounded loop: I_dc={b['dc_loop_short_ma']} mA, "
                f"V_ant=[{b['v_ant_min_v']}, {b['v_ant_max_v']}] V, RX_leak={b['tx_to_rx_leak_vpp']} Vpp, "
                f"H3={b['h3_81m6_dbc']} dBc, H5={b['h5_136m_dbc']} dBc, VarC_LO_leak={b['varc_lo_to_ant_dbv']} dBV"
            )
            print(
                f"  Candidate 5th-order 35MHz LPF + DC-block: IL_27.2M={cand['lpf_50r_il_27m2_db']} dB, "
                f"50R_rej@81.6M/136M={cand['lpf_50r_rej_81m6_db']}/{cand['lpf_50r_rej_136m_db']} dB"
            )
            print(
                f"    I_dc_loop={cand['dc_loop_current_ma']} mA, V_sw=[{cand['v_sw_ant_min_v']}, {cand['v_sw_ant_max_v']}] V, "
                f"RX_leak={cand['tx_to_rx_leak_vpp']} Vpp, H3={cand['h3_81m6_dbc']} dBc (+{cand['h3_extra_suppression_db']} dB), "
                f"H5={cand['h5_136m_dbc']} dBc (+{cand['h5_extra_suppression_db']} dB), "
                f"VarC_LO_leak_red={cand['varc_lo_leak_reduction_db']} dB"
            )
        elif c == "crystal-mixer":
            x = res["crystal_load_25mhz"]
            m = res["mc3361_mixer_input"]
            print(
                f"  25 MHz crystal (target C_L={x['target_cl_pf']} pF): "
                f"fitted_18pF -> C_eff={x['fitted_18pf_cl_eff_pf']} pF ({x['fitted_18pf_pull_ppm']} ppm), "
                f"DNP(CL=8pF) -> C_eff={x['dnp_si5351_cl8_eff_pf']} pF ({x['dnp_si5351_cl8_pull_ppm']} ppm)"
            )
            mb, mc = m["baseline"], m["candidate_lc_preselector"]
            print(
                f"  MC3361 input baseline (100R+330R+68pF): G_T={mb['transducer_gain_db']} dB, "
                f"img_rej(5.8M/48.6M)={mb['img_rej_5m795_db']}/{mb['img_rej_48m595_db']} dB"
            )
            print(
                f"  Candidate 2-pole 27.2MHz LC preselector: f_pk={mc['peak_freq_mhz']} MHz, "
                f"G_T={mc['transducer_gain_db']} dB (+{mc['gain_improvement_db']} dB), "
                f"img_rej(5.8M/48.6M)={mc['img_rej_5m795_db']}/{mc['img_rej_48m595_db']} dB"
            )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="RF claim validation, non-mutating KiCad PCB/DRC audits, and ngspice prototyping."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_audit = sub.add_parser("audit", help="Run non-mutating RF, layout, and BOM audits.")
    p_audit.add_argument("--variant", choices=["a455", "b107", "cdc"], default=None, help="Single variant to audit (default: all).")
    p_audit.add_argument("--parity", action="store_true", help="Also run kicad-cli pcb drc --schematic-parity in $TMPDIR.")
    p_audit.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_audit.set_defaults(func=cmd_audit)

    p_probe = sub.add_parser("drc-probe", help="Test tightened clearances and split 4-layer keepouts in $TMPDIR.")
    p_probe.add_argument("--variant", choices=["a455", "b107", "cdc"], default=None, help="Single variant to probe (default: all).")
    p_probe.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_probe.set_defaults(func=cmd_drc_probe)

    p_spice = sub.add_parser("spice", help="Run ngspice simulations for baseline vs. Phase 1 candidates.")
    p_spice.add_argument(
        "--case",
        choices=["all", "loop", "envelope", "tr-switch", "crystal-mixer"],
        default="all",
        help="Simulation case to run (default: all).",
    )
    p_spice.add_argument("--workdir", type=Path, default=None, help="Optional directory to keep generated .cir decks.")
    p_spice.add_argument("--json", action="store_true", help="Emit JSON output.")
    p_spice.set_defaults(func=cmd_spice)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
