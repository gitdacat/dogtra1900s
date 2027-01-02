#!/usr/bin/env python3
"""Incremental module-at-a-time PCB workflow for Dogtra 1900S capture boards.

Edits one variant and one module at a time in place without deleting variant
folders or regenerating unrelated boards. Uses KiCad 10 PCB_GROUP containers
and locked (SetLocked(True)) RF tracks/vias so Specctra DSN exports fixed RF
copper as '(type fix)' and bounded routing touches only unlocked glue nets.
Unlocked reroutes keep unaffected glue copper and GND stitching vias; only
colliding, keepout, or dangling unlocked items are ripped before routing.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

import pcbnew

HARDWARE_DIR = Path(__file__).resolve().parents[1]
MODULES_DIR = HARDWARE_DIR / "modules"
MANIFEST_PATH = MODULES_DIR / "manifest.json"
KICAD_CLI = "kicad-cli"
RF_LOCKED_GROUP = "mod_rf_locked"
LEGACY_RF_GROUP = "mod_rf_interconnect"

LAYER_NAME_TO_ID = {
    "F.Cu": pcbnew.F_Cu,
    "In1.Cu": pcbnew.In1_Cu,
    "In2.Cu": pcbnew.In2_Cu,
    "B.Cu": pcbnew.B_Cu,
}
LAYER_ID_TO_NAME = {v: k for k, v in LAYER_NAME_TO_ID.items()}


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Module manifest not found: {MANIFEST_PATH}")
    return json.loads(MANIFEST_PATH.read_text())


def save_manifest(manifest: dict) -> None:
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n")


def variant_paths(manifest: dict, vkey: str) -> tuple[Path, Path, Path, Path]:
    if vkey not in manifest["variants"]:
        raise ValueError(f"Unknown variant '{vkey}'. Choose from: {', '.join(manifest['variants'])}")
    vcfg = manifest["variants"][vkey]
    vdir = HARDWARE_DIR / vcfg["folder"]
    stem = vcfg["stem"]
    return vdir, vdir / f"{stem}.kicad_sch", vdir / f"{stem}.kicad_pcb", vdir / f"{stem}.kicad_pro"


def save_board_safely(pcb_path: Path, board: pcbnew.BOARD) -> None:
    """Save .kicad_pcb in place without clobbering sibling .kicad_pro."""
    pro_path = pcb_path.with_suffix(".kicad_pro")
    pro_backup = pro_path.read_bytes() if pro_path.exists() else None
    try:
        pcbnew.SaveBoard(str(pcb_path), board)
    finally:
        if pro_backup is not None and (not pro_path.exists() or pro_path.read_bytes() != pro_backup):
            pro_path.write_bytes(pro_backup)


def find_group(board: pcbnew.BOARD, name: str) -> pcbnew.PCB_GROUP | None:
    for grp in list(board.Groups()):
        if grp.GetName() == name:
            return grp
    return None


def get_or_create_group(board: pcbnew.BOARD, name: str) -> pcbnew.PCB_GROUP:
    grp = find_group(board, name)
    if grp is None:
        grp = pcbnew.PCB_GROUP(board)
        grp.SetName(name)
        board.Add(grp)
    return grp


def remove_from_other_groups(board: pcbnew.BOARD, item: pcbnew.BOARD_ITEM, target: pcbnew.PCB_GROUP) -> None:
    parent = item.GetParentGroup()
    if parent is not None and parent.GetName() != target.GetName():
        parent.RemoveItem(item)


def fill_zones(board: pcbnew.BOARD) -> None:
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())


def sync_board_title(board: pcbnew.BOARD, manifest: dict, vkey: str) -> bool:
    """Center the variant's ungrouped board title PCB_TEXT at board_title_pos if configured."""
    vcfg = manifest["variants"][vkey]
    pos = vcfg.get("board_title_pos") or manifest.get("board_title_pos")
    title = vcfg.get("board_title")
    if not pos or not title:
        return False
    target = pcbnew.VECTOR2I(pcbnew.FromMM(float(pos[0])), pcbnew.FromMM(float(pos[1])))
    silk_lid = board.GetLayerID("F.Silkscreen")
    min_thick = pcbnew.FromMM(0.15)
    changed = False
    for drawing in board.GetDrawings():
        if drawing.GetClass() != "PCB_TEXT" or drawing.GetParentGroup() is not None:
            continue
        txt = pcbnew.Cast_to_PCB_TEXT(drawing)
        if txt.GetText() != title:
            continue
        if txt.GetPosition() != target:
            txt.SetPosition(target)
            changed = True
        if silk_lid >= 0 and txt.GetLayer() != silk_lid:
            txt.SetLayer(silk_lid)
            changed = True
        if txt.IsMirrored():
            txt.SetMirrored(False)
            changed = True
        if txt.GetTextThickness() < min_thick:
            txt.SetTextThickness(min_thick)
            changed = True
    return changed


def normalize_silkscreen_widths(board: pcbnew.BOARD, min_width_mm: float = 0.15) -> int:
    """Ensure all visible F.Silkscreen lines and text strokes are >= min_width_mm."""
    silk_lid = board.GetLayerID("F.Silkscreen")
    if silk_lid < 0:
        return 0
    min_w = pcbnew.FromMM(min_width_mm)
    changed = 0
    for fp in board.GetFootprints():
        rf = fp.Reference()
        if rf.IsVisible() and rf.GetLayer() == silk_lid and rf.GetTextThickness() < min_w:
            rf.SetTextThickness(min_w)
            changed += 1
        for g in fp.GraphicalItems():
            if g.GetLayer() != silk_lid:
                continue
            if g.GetClass() == "FP_TEXT":
                gt = pcbnew.Cast_to_FP_TEXT(g)
                if gt.IsVisible() and gt.GetTextThickness() < min_w:
                    gt.SetTextThickness(min_w)
                    changed += 1
            else:
                try:
                    if g.GetWidth() < min_w:
                        g.SetWidth(min_w)
                        changed += 1
                except Exception:
                    pass
    for drw in board.GetDrawings():
        if drw.GetLayer() != silk_lid:
            continue
        if drw.GetClass() == "PCB_TEXT":
            txt = pcbnew.Cast_to_PCB_TEXT(drw)
            if txt.IsVisible() and txt.GetTextThickness() < min_w:
                txt.SetTextThickness(min_w)
                changed += 1
        else:
            try:
                if drw.GetWidth() < min_w:
                    drw.SetWidth(min_w)
                    changed += 1
            except Exception:
                pass
    return changed


def _is_mounting_hole_keepout(board: pcbnew.BOARD, zone: pcbnew.ZONE) -> bool:
    """Return True when a rule area is an ungrouped mounting-hole clearance keepout."""
    if not zone.GetIsRuleArea() or zone.GetParentGroup() is not None:
        return False
    bb = zone.GetBoundingBox()
    cx = pcbnew.ToMM((bb.GetLeft() + bb.GetRight()) // 2)
    cy = pcbnew.ToMM((bb.GetTop() + bb.GetBottom()) // 2)
    for fp in board.GetFootprints():
        if not str(fp.GetReference()).startswith("H"):
            continue
        p = fp.GetPosition()
        if math.hypot(cx - pcbnew.ToMM(p.x), cy - pcbnew.ToMM(p.y)) < 0.5:
            return True
    return False


def sync_mounting_hole_keepouts(board: pcbnew.BOARD, radius_mm: float = 2.50) -> bool:
    """Maintain 4-layer copper/via/track keepouts around H* mounting holes for M2 hardware."""
    holes = [
        (pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y))
        for fp in sorted(board.GetFootprints(), key=lambda f: str(f.GetReference()))
        if str(fp.GetReference()).startswith("H")
    ]
    if not holes:
        return False

    existing = [z for z in list(board.Zones()) if _is_mounting_hole_keepout(board, z)]
    expected_pts = []
    for hx, hy in holes:
        pts = [
            (
                round(hx + radius_mm * math.cos(2.0 * math.pi * i / 16.0), 4),
                round(hy + radius_mm * math.sin(2.0 * math.pi * i / 16.0), 4),
            )
            for i in range(16)
        ]
        expected_pts.append(pts)

    if len(existing) == len(holes):
        all_match = True
        for z in existing:
            lset = z.GetLayerSet()
            if not all(lset.Contains(lid) for lid in LAYER_NAME_TO_ID.values()):
                all_match = False
                break
            if not (z.GetDoNotAllowTracks() and z.GetDoNotAllowVias() and z.GetDoNotAllowZoneFills()):
                all_match = False
                break
            bb = z.GetBoundingBox()
            w = pcbnew.ToMM(bb.GetWidth())
            h = pcbnew.ToMM(bb.GetHeight())
            if abs(w - 2.0 * radius_mm) > 0.05 or abs(h - 2.0 * radius_mm) > 0.05:
                all_match = False
                break
        if all_match:
            return False

    for z in existing:
        board.Delete(z)

    for pts in expected_pts:
        zone = pcbnew.ZONE(board)
        zone.SetIsRuleArea(True)
        zone.SetDoNotAllowTracks(True)
        zone.SetDoNotAllowVias(True)
        zone.SetDoNotAllowZoneFills(True)
        zone.SetDoNotAllowPads(False)
        zone.SetDoNotAllowFootprints(False)
        lset = pcbnew.LSET()
        for lid in LAYER_NAME_TO_ID.values():
            lset.AddLayer(lid)
        zone.SetLayerSet(lset)
        out = zone.Outline()
        out.NewOutline()
        for px, py in pts:
            out.Append(pcbnew.FromMM(px), pcbnew.FromMM(py))
        board.Add(zone)
    return True


RF_WIDE_ISOLATION_NETS = {
    "ANT", "ANT_SW", "TUNE_A", "TUNE_B", "TUNE_C", "TUNE_D", "TUNE_E",
    "RX_ANT", "RX_IN", "RX_IN_A", "RX_IN_B", "MC_RF_TANK", "MC_RF_IN", "LO_LPF1", "LO_ATT", "MC_OSC1", "TX_RF", "TX_LPF1", "TX_SW", "TX_RAW", "TX_DRV",
    "MC_OSC2",
    "ENV_BUF_IN", "ENV_BUF_E", "LNA_IN", "LNA_E", "LNA_OUT", "ENV_RF",
    "BUF_IN", "BUF_E", "BUF_OUT", "MIX_RF", "MIX_LO", "MIX_SUM",
    "RF_MIX", "MIX_I_RF", "MIX_Q_RF", "LO_I", "LO_Q", "LO_QB",
}
ANALOG_IF_ISOLATION_NETS = {
    "ADC_AUDIO", "ADC_SPARE", "ADC_Q", "AUDIO_RAW", "AUDIO_FILT", "AUDIO_AC",
    "AUDIO_BIAS", "ADC_ENV", "ENV_SRC", "ENV_SRC_A", "ENV_SRC_B", "ENV_RAW", "ENV_AMP", "LIM_IN",
    "MIX_OUT", "QUAD",
    "MIX_IP", "MIX_IN", "MIX_QP", "MIX_QN", "IQ_I_OUT", "IQ_Q_OUT",
    "VREF_IQ", "IQ_IP_AC", "IQ_IN_AC", "IQ_QP_AC", "IQ_QN_AC",
    "IQ_I_P", "IQ_I_N", "IQ_Q_P", "IQ_Q_N", "IQ_ATT_I", "IQ_ATT_Q",
    "VREF_DIV",
}


def _inject_dsn_isolation_rules(dsn_text: str) -> str:
    """Partition Specctra DSN classes so RF and analog/IF nets route with >=0.32 mm clearance.

    Because Specctra clearance between two classes is max(clr_a, clr_b),
    giving rf_wide and analog_if 320 um clearance separates them by >= 0.32 mm
    from all digital and power nets while keeping U201 (0.50 mm MSOP-10) and
    U301-6 (TX_EN vs +3V3_RF) pin breakouts unpinched at 150 um.
    """
    net_idx = dsn_text.find("(network")
    if net_idx < 0:
        return dsn_text
    depth = 0
    in_str = False
    net_end = -1
    for i in range(net_idx, len(dsn_text)):
        ch = dsn_text[i]
        if ch == '"':
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    net_end = i
                    break
    if net_end < 0:
        return dsn_text

    net_sec = dsn_text[net_idx:net_end]
    first_class = net_sec.find("(class ")
    if first_class < 0:
        return dsn_text

    class_tail = net_sec[first_class:]
    parsed = parse_sexp(f"(classes {class_tail})")
    via_tok = '"Via[0-3]_600:300_um"'
    all_nets: list[str] = []
    for ch in parsed[1:]:
        if not (isinstance(ch, list) and ch and ch[0] == "class"):
            continue
        for item in ch[2:]:
            if isinstance(item, list):
                if item and item[0] == "circuit":
                    uv = _find_child(item, "use_via")
                    if uv and len(uv) > 1:
                        via_tok = uv[1]
            else:
                all_nets.append(item)

    if not all_nets:
        return dsn_text

    buckets: dict[str, list[str]] = {
        "rf_wide": [],
        "analog_if": [],
        "kicad_default": [],
    }
    for tok in all_nets:
        name = _unq(tok)
        if name in RF_WIDE_ISOLATION_NETS:
            buckets["rf_wide"].append(tok)
        elif name in ANALOG_IF_ISOLATION_NETS:
            buckets["analog_if"].append(tok)
        else:
            buckets["kicad_default"].append(tok)

    # 320 um stays below SOT-23 350 um pad gap while enforcing >= 0.32 mm RF & analog/IF isolation
    specs = {
        "rf_wide": (250, 320),
        "analog_if": (250, 320),
        "kicad_default": (200, 150),
    }
    lines: list[str] = []
    for cname, toks in buckets.items():
        if not toks:
            continue
        w_um, clr_um = specs[cname]
        nets_str = " ".join(toks)
        lines.append(
            f"    (class {cname} {nets_str}\n"
            f"      (circuit\n"
            f"        (use_via {via_tok})\n"
            f"      )\n"
            f"      (rule\n"
            f"        (width {w_um})\n"
            f"        (clearance {clr_um})\n"
            f"      )\n"
            f"    )"
        )

    rebuilt = net_sec[:first_class] + "\n".join(lines).lstrip() + "\n  "
    out = dsn_text[:net_idx] + rebuilt + dsn_text[net_end:]
    # Upgrade all 4-layer antenna via_keepout polygons (named or unnamed) to full
    # wire+via keepouts so Freerouting never routes unlocked signals inside the loop.
    out = re.sub(
        r'\(via_keepout\s+"([^"]*)"\s+\(polygon\s+(F\.Cu|B\.Cu|GND|GND2)\b',
        r'(keepout "\1" (polygon \2',
        out,
    )
    # Add 0.80 mm perimeter wire keepout strips on F.Cu/B.Cu inside (structure ...)
    # so unlocked traces stay well inside the 0.60 mm-inset inner ground planes.
    # Specctra DSN uses 0.001 mm units with Y increasing upward from the bottom edge.
    width_um = 75000
    height_um = 100000
    bbox_match = re.search(
        r"\(boundary\s+\(path pcb 0\s+([0-9.\-]+)\s+([0-9.\-]+)\s+([0-9.\-]+)\s+([0-9.\-]+)\s+([0-9.\-]+)\s+([0-9.\-]+)\s+([0-9.\-]+)\s+([0-9.\-]+)",
        dsn_text,
    )
    if bbox_match:
        xs = [float(bbox_match.group(i)) for i in (1, 3, 5, 7)]
        ys = [float(bbox_match.group(i)) for i in (2, 4, 6, 8)]
        width_um = int(round(max(xs) - min(xs)))
        height_um = int(round(max(ys) - min(ys)))
    inset_um = 800
    edge_strips = (
        f'    (keepout "" (polygon F.Cu 0 0 0 {inset_um} 0 {inset_um} -{height_um} 0 -{height_um} 0 0))\n'
        f'    (keepout "" (polygon B.Cu 0 0 0 {inset_um} 0 {inset_um} -{height_um} 0 -{height_um} 0 0))\n'
        f'    (keepout "" (polygon F.Cu 0 {width_um - inset_um} 0 {width_um} 0 {width_um} -{height_um} {width_um - inset_um} -{height_um} {width_um - inset_um} 0))\n'
        f'    (keepout "" (polygon B.Cu 0 {width_um - inset_um} 0 {width_um} 0 {width_um} -{height_um} {width_um - inset_um} -{height_um} {width_um - inset_um} 0))\n'
        f'    (keepout "" (polygon F.Cu 0 0 0 {width_um} 0 {width_um} -{inset_um} 0 -{inset_um} 0 0))\n'
        f'    (keepout "" (polygon B.Cu 0 0 0 {width_um} 0 {width_um} -{inset_um} 0 -{inset_um} 0 0))\n'
        f'    (keepout "" (polygon F.Cu 0 0 -{height_um - inset_um} {width_um} -{height_um - inset_um} {width_um} -{height_um} 0 -{height_um} 0 -{height_um - inset_um}))\n'
        f'    (keepout "" (polygon B.Cu 0 0 -{height_um - inset_um} {width_um} -{height_um - inset_um} {width_um} -{height_um} 0 -{height_um} 0 -{height_um - inset_um}))\n'
    )
    anchor = '    (via "Via[0-3]_600:300_um")'
    if anchor in out:
        out = out.replace(anchor, edge_strips + anchor, 1)
    return out


# ---------------------------------------------------------------------------
# Module silkscreen and reference helpers
# ---------------------------------------------------------------------------

DISALLOWED_SILK_LAYERS = {"B.Silkscreen"}
REF_REQUIRED_KEYS = (
    "layer",
    "x",
    "y",
    "rot",
    "width",
    "height",
    "thickness",
    "visible",
    "h_justify",
    "v_justify",
    "keep_upright",
)
SILK_TEXT_REQUIRED_KEYS = (
    "text",
    "layer",
    "x",
    "y",
    "rot",
    "width",
    "height",
    "thickness",
    "h_justify",
    "v_justify",
    "visible",
)


def _norm_deg(angle: float) -> float:
    """Wrap a degree value into [0, 360) after 0.01-degree rounding."""
    wrapped = round(angle, 2) % 360.0
    if wrapped < 0.0:
        wrapped += 360.0
    if wrapped >= 360.0:
        wrapped = 0.0
    return wrapped


def _angle_diff_deg(a: float, b: float, period: float = 360.0) -> float:
    """Smallest circular angular difference in degrees within [0, period / 2]."""
    delta = (a - b) % period
    return min(delta, period - delta)


def _upright_deg(angle: float) -> float:
    """Fold a board text angle into KiCad's KeepUpright range [0, 90] U (270, 360)."""
    norm = _norm_deg(angle)
    if 90.0 < norm <= 270.0:
        return _norm_deg(norm - 180.0)
    return norm


def _silkscreen_text_sort_key(item: dict) -> tuple[str, float, float, str]:
    return (item["layer"], item["x"], item["y"], item["text"])


def _ref_local_placement(fp: pcbnew.FOOTPRINT) -> tuple[float, float, float]:
    """Return the reference offset and angle in the footprint's local frame.

    KiCad stores footprint text `x/y` in the footprint local frame;
    `GetFPRelativePosition()` matches those file coordinates. The stored
    text angle is the board angle, so the local angle is board text angle
    minus the footprint orientation. Rotating the footprint keeps these
    local values unchanged and carries the reference with the part.
    """
    rf = fp.Reference()
    rel = rf.GetFPRelativePosition()
    local_rot = _norm_deg(rf.GetTextAngleDegrees() - fp.GetOrientationDegrees())
    return round(pcbnew.ToMM(rel.x), 4), round(pcbnew.ToMM(rel.y), 4), local_rot


def _serialize_text_style(item: pcbnew.EDA_TEXT) -> dict:
    return {
        "width": round(pcbnew.ToMM(item.GetTextWidth()), 4),
        "height": round(pcbnew.ToMM(item.GetTextHeight()), 4),
        "thickness": round(pcbnew.ToMM(item.GetTextThickness()), 4),
        "visible": bool(item.IsVisible()),
        "h_justify": int(item.GetHorizJustify()),
        "v_justify": int(item.GetVertJustify()),
    }


def _apply_text_style(item: pcbnew.EDA_TEXT, cfg: dict) -> None:
    item.SetTextWidth(pcbnew.FromMM(float(cfg["width"])))
    item.SetTextHeight(pcbnew.FromMM(float(cfg["height"])))
    item.SetTextThickness(pcbnew.FromMM(float(cfg["thickness"])))
    item.SetVisible(bool(cfg["visible"]))
    item.SetHorizJustify(int(cfg["h_justify"]))
    item.SetVertJustify(int(cfg["v_justify"]))
    # Single-sided top silkscreen never uses mirrored text.
    item.SetMirrored(False)


def _text_style_matches(expected: dict, actual: dict, tol: float) -> bool:
    return (
        bool(expected["visible"]) == bool(actual["visible"])
        and int(expected["h_justify"]) == int(actual["h_justify"])
        and int(expected["v_justify"]) == int(actual["v_justify"])
        and abs(expected["width"] - actual["width"]) <= tol
        and abs(expected["height"] - actual["height"]) <= tol
        and abs(expected["thickness"] - actual["thickness"]) <= tol
    )


def _resolve_silkscreen_layer(board: pcbnew.BOARD, layer_name: str, context: str) -> int:
    lid = board.GetLayerID(layer_name)
    if lid < 0:
        raise ValueError(f"Unknown layer '{layer_name}' for {context}")
    canonical = board.GetLayerName(lid)
    if canonical in DISALLOWED_SILK_LAYERS:
        raise ValueError(f"Disallowed silkscreen layer '{layer_name}' ({canonical}) for {context} (top-side silkscreen only)")
    if canonical != layer_name:
        raise ValueError(f"Non-canonical layer alias '{layer_name}' for {context}; use '{canonical}'")
    return lid


def _serialize_ref(board: pcbnew.BOARD, fp: pcbnew.FOOTPRINT) -> dict:
    """Serialize a footprint reference in the footprint-local frame."""
    rf = fp.Reference()
    ref_x, ref_y, ref_rot = _ref_local_placement(fp)
    return {
        "layer": board.GetLayerName(rf.GetLayer()),
        "x": ref_x,
        "y": ref_y,
        "rot": ref_rot,
        **_serialize_text_style(rf),
        "keep_upright": bool(rf.IsKeepUpright()),
    }


def _apply_ref(board: pcbnew.BOARD, fp: pcbnew.FOOTPRINT, fp_rot: float, rcfg: dict) -> None:
    rf = fp.Reference()
    rf.SetLayer(_resolve_silkscreen_layer(board, rcfg["layer"], f"footprint {fp.GetReference()} ref"))
    rf.SetFPRelativePosition(
        pcbnew.VECTOR2I(pcbnew.FromMM(float(rcfg["x"])), pcbnew.FromMM(float(rcfg["y"])))
    )
    keep_upright = bool(rcfg["keep_upright"])
    # Stored rot is local to the footprint; KiCad text angle is the board angle,
    # folded into the upright half-plane when KeepUpright is enabled.
    board_rot = fp_rot + float(rcfg["rot"])
    rf.SetTextAngleDegrees(_upright_deg(board_rot) if keep_upright else _norm_deg(board_rot))
    _apply_text_style(rf, rcfg)
    rf.SetKeepUpright(keep_upright)


def _compare_ref(ref: str, ef: dict, af: dict, tol: float) -> list[str]:
    if "ref" not in ef or "ref" not in af:
        return [
            f"footprint {ref} missing ref silkscreen: def_has_ref={'ref' in ef} board_has_ref={'ref' in af}"
        ]
    er, ar = ef["ref"], af["ref"]
    missing = [key for key in REF_REQUIRED_KEYS if key not in er or key not in ar]
    if missing:
        return [f"footprint {ref} ref silkscreen missing keys {missing}: def={er} board={ar}"]
    rot_period = 180.0 if bool(er["keep_upright"]) else 360.0
    if (
        er["layer"] != ar["layer"]
        or bool(er["keep_upright"]) != bool(ar["keep_upright"])
        or abs(er["x"] - ar["x"]) > tol
        or abs(er["y"] - ar["y"]) > tol
        or _angle_diff_deg(er["rot"], ar["rot"], period=rot_period) > 0.01
        or not _text_style_matches(er, ar, tol)
    ):
        return [f"footprint {ref} ref silkscreen mismatch: def={er} board={ar}"]
    return []


def _serialize_silkscreen_text(board: pcbnew.BOARD, txt: pcbnew.PCB_TEXT, ox: float, oy: float) -> dict:
    p = txt.GetPosition()
    return {
        "text": txt.GetText(),
        "layer": board.GetLayerName(txt.GetLayer()),
        "x": round(pcbnew.ToMM(p.x) - ox, 4),
        "y": round(pcbnew.ToMM(p.y) - oy, 4),
        "rot": _norm_deg(txt.GetTextAngleDegrees()),
        **_serialize_text_style(txt),
    }


def _apply_silkscreen_text(
    board: pcbnew.BOARD, grp: pcbnew.PCB_GROUP, ox: float, oy: float, tdef: dict
) -> None:
    lid = _resolve_silkscreen_layer(board, tdef["layer"], f"module silkscreen text {tdef['text']!r}")
    pt = pcbnew.PCB_TEXT(board)
    pt.SetText(tdef["text"])
    pt.SetLayer(lid)
    pt.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(ox + float(tdef["x"])), pcbnew.FromMM(oy + float(tdef["y"]))))
    pt.SetTextAngleDegrees(_norm_deg(float(tdef["rot"])))
    _apply_text_style(pt, tdef)
    board.Add(pt)
    grp.AddItem(pt)


def _compare_silkscreen_texts(expected: dict, actual: dict, tol: float) -> list[str]:
    if "silkscreen_texts" not in expected or "silkscreen_texts" not in actual:
        return [
            f"missing silkscreen_texts key: def_has={'silkscreen_texts' in expected} "
            f"board_has={'silkscreen_texts' in actual}"
        ]
    exp_raw = expected["silkscreen_texts"]
    act_raw = actual["silkscreen_texts"]
    if len(exp_raw) != len(act_raw):
        return [f"silkscreen_texts count mismatch: def={len(exp_raw)} board={len(act_raw)}"]
    key_errors: list[str] = []
    for idx, entry in enumerate(exp_raw):
        missing = [key for key in SILK_TEXT_REQUIRED_KEYS if key not in entry]
        if missing:
            key_errors.append(f"silkscreen_texts[{idx}] missing keys {missing} in def: {entry}")
    for idx, entry in enumerate(act_raw):
        missing = [key for key in SILK_TEXT_REQUIRED_KEYS if key not in entry]
        if missing:
            key_errors.append(f"silkscreen_texts[{idx}] missing keys {missing} on board: {entry}")
    if key_errors:
        return key_errors

    exp_texts = sorted(exp_raw, key=_silkscreen_text_sort_key)
    act_texts = sorted(act_raw, key=_silkscreen_text_sort_key)
    diffs: list[str] = []
    for idx, (et, at) in enumerate(zip(exp_texts, act_texts)):
        if (
            et["text"] != at["text"]
            or et["layer"] != at["layer"]
            or abs(et["x"] - at["x"]) > tol
            or abs(et["y"] - at["y"]) > tol
            or _angle_diff_deg(et["rot"], at["rot"]) > 0.01
            or not _text_style_matches(et, at, tol)
        ):
            diffs.append(f"silkscreen_texts[{idx}] mismatch: def={et} board={at}")
    return diffs


def _check_module_silkscreen_invariants(
    board: pcbnew.BOARD, grp: pcbnew.PCB_GROUP, vkey: str, mname: str
) -> list[str]:
    """Ensure module-owned silkscreen stays top-side only and unmirrored."""
    errors: list[str] = []
    for item in grp.GetItems():
        cls = item.GetClass()
        if cls == "FOOTPRINT":
            fp = pcbnew.Cast_to_FOOTPRINT(item)
            rf = fp.Reference()
            lname = board.GetLayerName(rf.GetLayer())
            if lname in DISALLOWED_SILK_LAYERS:
                errors.append(f"[{vkey}:{mname}] footprint {fp.GetReference()} ref is on {lname}")
            if rf.IsMirrored():
                errors.append(f"[{vkey}:{mname}] footprint {fp.GetReference()} ref is mirrored")
        elif cls == "PCB_TEXT":
            txt = pcbnew.Cast_to_PCB_TEXT(item)
            lname = board.GetLayerName(txt.GetLayer())
            if lname in DISALLOWED_SILK_LAYERS:
                errors.append(f"[{vkey}:{mname}] silkscreen text {txt.GetText()!r} is on {lname}")
            if txt.IsMirrored():
                errors.append(f"[{vkey}:{mname}] silkscreen text {txt.GetText()!r} is mirrored")
    return errors


def run_drc_counts(pcb_path: Path) -> tuple[int, int, list[str]]:
    """Run KiCad DRC in a scratch copy so local .kicad_prl/lockfiles are never mutated."""
    with tempfile.TemporaryDirectory() as td:
        td_root = Path(td)
        td_path = td_root / pcb_path.parent.name
        td_path.mkdir(parents=True, exist_ok=True)
        lib_src = HARDWARE_DIR / "lib"
        if lib_src.exists():
            os.symlink(lib_src, td_root / "lib")
        tmp_pcb = td_path / pcb_path.name
        shutil.copy2(pcb_path, tmp_pcb)
        pro_src = pcb_path.with_suffix(".kicad_pro")
        if pro_src.exists():
            shutil.copy2(pro_src, tmp_pcb.with_suffix(".kicad_pro"))
        dru_src = pcb_path.with_suffix(".kicad_dru")
        if dru_src.exists():
            shutil.copy2(dru_src, tmp_pcb.with_suffix(".kicad_dru"))
        fplib_src = pcb_path.parent / "fp-lib-table"
        if fplib_src.exists():
            shutil.copy2(fplib_src, td_path / "fp-lib-table")
        rpt_json = td_root / "drc.json"
        subprocess.run(
            [KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", str(rpt_json), str(tmp_pcb)],
            check=True,
            capture_output=True,
            text=True,
        )
        data = json.loads(rpt_json.read_text())
    violations = data.get("violations", [])
    unconnected = data.get("unconnected_items", [])
    summaries = [f"{v.get('type', 'unknown')}: {v.get('description', '')}" for v in violations[:10]]
    return len(violations), len(unconnected), summaries


def find_freerouting_cmd() -> list[str]:
    """Locate a working Freerouting CLI executable or JAR."""
    env_bin = os.environ.get("FREEROUTING_BIN")
    if env_bin and Path(env_bin).exists():
        return [env_bin]
    mac_app = Path("/Applications/freerouting.app/Contents/MacOS/freerouting")
    if mac_app.exists():
        return [str(mac_app)]
    on_path = shutil.which("freerouting")
    if on_path:
        return [on_path]
    env_jar = os.environ.get("FREEROUTING_JAR")
    if env_jar and Path(env_jar).exists():
        return ["java", "-Djava.awt.headless=true", "-jar", env_jar]
    raise RuntimeError(
        "Freerouting 2.6+ is required but was not found. Install Freerouting 2.6+ "
        "(or set FREEROUTING_BIN / FREEROUTING_JAR), or pass --dsn-only / --import-ses "
        "to use an external Specctra router."
    )


def parse_sexp(text: str):
    """Balanced-parenthesis S-expression parser for KiCad files."""
    tokens: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c in "()":
            tokens.append(c)
            i += 1
        elif c == '"':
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
    stack: list[list] = [[]]
    for tok in tokens:
        if tok == "(":
            lst: list = []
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


def _unq(tok: str) -> str:
    if isinstance(tok, str) and len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        return tok[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return str(tok)


def _find_child(node: list, head: str):
    for ch in node[1:]:
        if isinstance(ch, list) and ch and ch[0] == head:
            return ch
    return None


def _find_children(node: list, head: str) -> list[list]:
    return [ch for ch in node[1:] if isinstance(ch, list) and ch and ch[0] == head]


def _ref_sort_key(ref: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)(.*)$", ref)
    if not m:
        return (ref, 0, "")
    return (m.group(1), int(m.group(2)), m.group(3))


def export_bom_from_schematic(sch_path: Path, bom_path: Path) -> None:
    """Generate BOM CSV directly from the hierarchical KiCad schematic netlist."""
    with tempfile.TemporaryDirectory() as td:
        net_path = Path(td) / "sch.net"
        subprocess.run(
            [KICAD_CLI, "sch", "export", "netlist", "-o", str(net_path), str(sch_path)],
            check=True,
        )
        root = parse_sexp(net_path.read_text())

    grouped: dict[tuple[str, str, str, bool], list[str]] = defaultdict(list)
    comps_node = _find_child(root, "components")
    if comps_node is None:
        raise RuntimeError(f"No (components ...) section in netlist for {sch_path}")

    for comp in _find_children(comps_node, "comp"):
        ref = _unq(_find_child(comp, "ref")[1])
        if ref.startswith(("TP", "AE", "H", "#")):
            continue
        value = _unq(_find_child(comp, "value")[1])
        fp_node = _find_child(comp, "footprint")
        footprint = _unq(fp_node[1]) if fp_node else ""
        props = {
            _unq(_find_child(p, "name")[1])
            for p in _find_children(comp, "property")
            if _find_child(p, "name") is not None
        }
        dnp = "dnp" in props
        if "exclude_from_bom" in props and not dnp:
            continue
        lcsc = ""
        fields = _find_child(comp, "fields")
        if fields:
            for fld in _find_children(fields, "field"):
                name_node = _find_child(fld, "name")
                if name_node and _unq(name_node[1]) == "LCSC":
                    lcsc = _unq(fld[2]) if len(fld) > 2 else ""
        grouped[(value, footprint, lcsc, dnp)].append(ref)

    bom_path.parent.mkdir(parents=True, exist_ok=True)
    with bom_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC", "Qty", "DNP"])
        rows = []
        for (value, fp, lcsc, dnp), refs in grouped.items():
            sorted_refs = sorted(refs, key=_ref_sort_key)
            rows.append((sorted_refs[0], value, ",".join(sorted_refs), fp, lcsc, len(sorted_refs), "DNP" if dnp else ""))
        rows.sort(key=lambda r: r[0])
        for _, value, refs_csv, fp, lcsc, qty, dnp_str in rows:
            writer.writerow([value, refs_csv, fp, lcsc, qty, dnp_str])


# ---------------------------------------------------------------------------
# Post-routing cleanup and keepout-aware GND pour stitching helpers
# ---------------------------------------------------------------------------


def _dist_point_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _board_bounds(board: pcbnew.BOARD) -> tuple[float, float, float, float]:
    bb = board.GetBoardEdgesBoundingBox()
    if bb.GetWidth() > 0 and bb.GetHeight() > 0:
        return (
            pcbnew.ToMM(bb.GetLeft()),
            pcbnew.ToMM(bb.GetTop()),
            pcbnew.ToMM(bb.GetRight()),
            pcbnew.ToMM(bb.GetBottom()),
        )
    return (0.0, 0.0, 75.0, 100.0)


def _point_in_poly_bbox_margin(zone: pcbnew.ZONE, x: float, y: float, margin_mm: float = 0.45) -> bool:
    outline = zone.Outline()
    pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    for i in range(outline.OutlineCount()):
        poly = outline.Outline(i)
        if poly.PointInside(pt):
            return True
        if margin_mm > 0.0:
            n = poly.PointCount()
            for j in range(n):
                a = poly.CPoint(j)
                b = poly.CPoint((j + 1) % n)
                if _dist_point_seg(
                    x, y,
                    pcbnew.ToMM(a.x), pcbnew.ToMM(a.y),
                    pcbnew.ToMM(b.x), pcbnew.ToMM(b.y),
                ) < margin_mm:
                    return True
    return False


def _in_keepout(keepouts: list[pcbnew.ZONE], x: float, y: float, margin_mm: float = 0.45) -> bool:
    return any(_point_in_poly_bbox_margin(kz, x, y, margin_mm) for kz in keepouts)


def _point_in_zone_fill(zone: pcbnew.ZONE | None, layer: int, x: float, y: float) -> bool:
    if zone is None or not zone.IsFilled():
        return False
    polys = zone.GetFilledPolysList(layer)
    if polys is None:
        return False
    pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    for i in range(polys.OutlineCount()):
        if polys.Outline(i).PointInside(pt):
            return True
    return False


def _dist_point_rect(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx = max(x1 - px, 0.0, px - x2)
    dy = max(y1 - py, 0.0, py - y2)
    return math.hypot(dx, dy)


def _pad_bbox_mm(pad: pcbnew.PAD) -> tuple[float, float, float, float]:
    bb = pad.GetBoundingBox()
    return (
        pcbnew.ToMM(bb.GetLeft()),
        pcbnew.ToMM(bb.GetTop()),
        pcbnew.ToMM(bb.GetRight()),
        pcbnew.ToMM(bb.GetBottom()),
    )


def _via_clear(
    board: pcbnew.BOARD,
    x: float,
    y: float,
    bounds: tuple[float, float, float, float],
    keepouts: list[pcbnew.ZONE],
    ignore_net: str = "GND",
) -> bool:
    bx1, by1, bx2, by2 = bounds
    if not (bx1 + 1.5 < x < bx2 - 1.5 and by1 + 1.5 < y < by2 - 1.5):
        return False
    if _in_keepout(keepouts, x, y, margin_mm=0.45):
        return False

    via_r = 0.30
    via_drill_r = 0.15
    clearance = max(pcbnew.ToMM(board.GetDesignSettings().m_MinClearance), 0.15) + 0.02
    hole_clr = max(pcbnew.ToMM(board.GetDesignSettings().m_HoleToHoleMin), 0.25) + 0.03

    for fp in board.GetFootprints():
        for pad in fp.Pads():
            pos = pad.GetPosition()
            px, py = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            rx1, ry1, rx2, ry2 = _pad_bbox_mm(pad)
            if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                drill_r = max(pcbnew.ToMM(pad.GetDrillSize().x), pcbnew.ToMM(pad.GetDrillSize().y)) / 2.0
                if _dist_point_rect(x, y, rx1, ry1, rx2, ry2) < via_r + hole_clr + 0.15:
                    return False
                if math.hypot(px - x, py - y) < via_drill_r + hole_clr + drill_r + 0.25:
                    return False
            if pad.GetNetname() == ignore_net:
                # Never place an untented GND via inside an SMD pad's solder-mask aperture
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                    if _dist_point_rect(x, y, rx1, ry1, rx2, ry2) < via_r + 0.08:
                        return False
                continue
            if _dist_point_rect(x, y, rx1, ry1, rx2, ry2) < via_r + clearance:
                return False

    for item in board.GetTracks():
        if item.GetClass() == "PCB_VIA":
            pos = item.GetPosition()
            px, py = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            other_drill_r = pcbnew.ToMM(item.GetDrill()) / 2.0
            if math.hypot(px - x, py - y) < via_drill_r + hole_clr + other_drill_r + 0.15:
                return False
            if item.GetNetname() == ignore_net:
                continue
            other_r = pcbnew.ToMM(item.GetWidth(pcbnew.F_Cu)) / 2.0
            if math.hypot(px - x, py - y) < via_r + clearance + other_r:
                return False
        else:
            if item.GetNetname() == ignore_net:
                continue
            s, e = item.GetStart(), item.GetEnd()
            half = pcbnew.ToMM(item.GetWidth()) / 2.0
            if _dist_point_seg(
                x, y,
                pcbnew.ToMM(s.x), pcbnew.ToMM(s.y),
                pcbnew.ToMM(e.x), pcbnew.ToMM(e.y),
            ) < via_r + clearance + half:
                return False
    return True


def _stub_clear(
    board: pcbnew.BOARD,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    bounds: tuple[float, float, float, float],
    keepouts: list[pcbnew.ZONE],
    ignore_net: str = "GND",
    stub_width: float = 0.20,
    layer: int = pcbnew.F_Cu,
) -> bool:
    bx1, by1, bx2, by2 = bounds
    steps = max(4, int(math.hypot(x2 - x1, y2 - y1) / 0.10))
    half_w = stub_width / 2.0
    clr = max(pcbnew.ToMM(board.GetDesignSettings().m_MinClearance), 0.15) + 0.015
    for i in range(steps + 1):
        t = i / steps
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t
        if not (bx1 + 0.8 < x < bx2 - 0.8 and by1 + 0.8 < y < by2 - 0.8):
            return False
        if _in_keepout(keepouts, x, y, margin_mm=0.25):
            return False
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                if pad.GetNetname() == ignore_net:
                    continue
                if not pad.IsOnLayer(layer) and pad.GetAttribute() not in (
                    pcbnew.PAD_ATTRIB_PTH,
                    pcbnew.PAD_ATTRIB_NPTH,
                ):
                    continue
                rx1, ry1, rx2, ry2 = _pad_bbox_mm(pad)
                if _dist_point_rect(x, y, rx1, ry1, rx2, ry2) < half_w + clr:
                    return False
        for item in board.GetTracks():
            if item.GetNetname() == ignore_net:
                continue
            if item.GetClass() == "PCB_VIA":
                pos = item.GetPosition()
                px, py = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
                other_r = pcbnew.ToMM(item.GetWidth(layer)) / 2.0
                if math.hypot(px - x, py - y) < half_w + clr + other_r:
                    return False
            elif item.GetLayer() == layer:
                s, e = item.GetStart(), item.GetEnd()
                half = pcbnew.ToMM(item.GetWidth()) / 2.0
                if _dist_point_seg(
                    x, y,
                    pcbnew.ToMM(s.x), pcbnew.ToMM(s.y),
                    pcbnew.ToMM(e.x), pcbnew.ToMM(e.y),
                ) < half_w + clr + half:
                    return False
    return True


def _add_gnd_via(board: pcbnew.BOARD, x: float, y: float, gnd_net) -> None:
    via = pcbnew.PCB_VIA(board)
    via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    via.SetWidth(pcbnew.FromMM(0.6))
    via.SetDrill(pcbnew.FromMM(0.3))
    via.SetNet(gnd_net)
    board.Add(via)


def _add_gnd_track(
    board: pcbnew.BOARD,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    gnd_net,
    width: float = 0.2,
    layer: int = pcbnew.F_Cu,
) -> None:
    tr = pcbnew.PCB_TRACK(board)
    tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
    tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
    tr.SetWidth(pcbnew.FromMM(width))
    tr.SetLayer(layer)
    tr.SetNet(gnd_net)
    board.Add(tr)


def clamp_min_track_width(board: pcbnew.BOARD) -> int:
    """Fix fine-pitch neckdowns emitted by Freerouting narrower than board min_track_width."""
    min_w = max(board.GetDesignSettings().m_TrackMinWidth, pcbnew.FromMM(0.15))
    fixed = 0
    for item in list(board.GetTracks()):
        if item.GetClass() != "PCB_TRACK" or item.IsLocked():
            continue
        if item.GetWidth() < min_w:
            item.SetWidth(min_w)
            fixed += 1
    return fixed


def _count_gnd_vias(board: pcbnew.BOARD) -> int:
    return sum(
        1
        for item in board.GetTracks()
        if item.GetClass() == "PCB_VIA" and item.GetNetname() == "GND"
    )


def _count_locked_rf(board: pcbnew.BOARD, rf_nets: set[str]) -> int:
    return sum(1 for item in board.GetTracks() if item.GetNetname() in rf_nets and item.IsLocked())


def _copper_layers_for_item(item: pcbnew.BOARD_ITEM) -> list[int]:
    if item.GetClass() == "PCB_VIA":
        return [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
    return [item.GetLayer()]


def _item_shape(item: pcbnew.BOARD_ITEM, layer: int):
    if item.GetClass() == "PCB_VIA":
        return item.GetEffectiveShape(layer)
    return item.GetEffectiveShape()


def _item_hits_keepout(item: pcbnew.BOARD_ITEM, keepouts: list[pcbnew.ZONE]) -> bool:
    """True when unlocked copper sits in a rule area that forbids that copper."""
    if item.GetClass() == "PCB_VIA":
        pos = item.GetPosition()
        x, y = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
        radius = pcbnew.ToMM(item.GetWidth(pcbnew.F_Cu)) / 2.0
        for kz in keepouts:
            if not kz.GetDoNotAllowVias():
                continue
            if _point_in_poly_bbox_margin(kz, x, y, margin_mm=radius):
                return True
        return False

    start, end = item.GetStart(), item.GetEnd()
    x1, y1 = pcbnew.ToMM(start.x), pcbnew.ToMM(start.y)
    x2, y2 = pcbnew.ToMM(end.x), pcbnew.ToMM(end.y)
    half = pcbnew.ToMM(item.GetWidth()) / 2.0
    layer = item.GetLayer()
    steps = max(4, int(math.hypot(x2 - x1, y2 - y1) / 0.20))
    for kz in keepouts:
        if not kz.GetLayerSet().Contains(layer):
            continue
        is_fcu_loop_keepout = (
            str(kz.GetZoneName()) == "loop_keepout_fcu"
            and item.GetNetname() not in ("ANT", "GND")
        )
        if not (kz.GetDoNotAllowTracks() or is_fcu_loop_keepout):
            continue
        for i in range(steps + 1):
            t = i / steps
            if _point_in_poly_bbox_margin(kz, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, margin_mm=half):
                return True
    return False


def _unlocked_item_collides(board: pcbnew.BOARD, item: pcbnew.BOARD_ITEM, clearance: int) -> bool:
    """True when unlocked copper collides with foreign pads, copper, or holes."""
    net = item.GetNetname()
    layers = _copper_layers_for_item(item)

    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() == net:
                continue
            pad_through_hole = pad.GetAttribute() in (
                pcbnew.PAD_ATTRIB_PTH,
                pcbnew.PAD_ATTRIB_NPTH,
            )
            for layer in layers:
                if not pad.IsOnLayer(layer) and not (item.GetClass() == "PCB_VIA" and pad_through_hole):
                    continue
                try:
                    pad_shape = pad.GetEffectiveShape(layer if pad.IsOnLayer(layer) else pcbnew.F_Cu)
                    item_shape = _item_shape(item, layer)
                except Exception:
                    continue
                if pad_shape.Collide(item_shape, clearance):
                    return True
            if item.GetClass() == "PCB_VIA" and pad.GetAttribute() in (
                pcbnew.PAD_ATTRIB_PTH,
                pcbnew.PAD_ATTRIB_NPTH,
            ):
                via_pos = item.GetPosition()
                pad_pos = pad.GetPosition()
                hole_clr = pcbnew.FromMM(0.25)
                via_drill_r = item.GetDrill() / 2.0
                pad_drill_r = max(pad.GetDrillSize().x, pad.GetDrillSize().y) / 2.0
                dx = via_pos.x - pad_pos.x
                dy = via_pos.y - pad_pos.y
                if dx * dx + dy * dy < (via_drill_r + pad_drill_r + hole_clr) ** 2:
                    return True

    for other in board.GetTracks():
        if other is item or other.GetNetname() == net:
            continue
        other_layers = set(_copper_layers_for_item(other))
        for layer in layers:
            if layer not in other_layers:
                continue
            try:
                if _item_shape(item, layer).Collide(_item_shape(other, layer), clearance):
                    return True
            except Exception:
                continue
        if item.GetClass() == "PCB_VIA" and other.GetClass() == "PCB_VIA":
            hole_clr = pcbnew.FromMM(0.25)
            dx = item.GetPosition().x - other.GetPosition().x
            dy = item.GetPosition().y - other.GetPosition().y
            min_d = item.GetDrill() / 2.0 + other.GetDrill() / 2.0 + hole_clr
            if dx * dx + dy * dy < min_d ** 2:
                return True
    return False


def rip_invalid_unlocked_copper(board: pcbnew.BOARD) -> int:
    """Remove unlocked tracks/vias that collide, enter keepouts, or hug board edges.

    Unaffected unlocked glue routes and GND stitching vias are left in place so a
    single-module reroute does not rebuild the rest of the board.
    """
    clearance = max(board.GetDesignSettings().m_MinClearance, pcbnew.FromMM(0.15))
    keepouts = [z for z in board.Zones() if z.GetIsRuleArea()]
    bx1, by1, bx2, by2 = _board_bounds(board)

    def _near_edge(item: pcbnew.BOARD_ITEM) -> bool:
        if item.GetClass() != "PCB_TRACK":
            return False
        hw = pcbnew.ToMM(item.GetWidth()) / 2.0
        for pt in (item.GetStart(), item.GetEnd()):
            px, py = pcbnew.ToMM(pt.x), pcbnew.ToMM(pt.y)
            if min(px - bx1, bx2 - px, py - by1, by2 - py) - hw < 0.75:
                return True
        return False

    removed = 0
    for item in list(board.GetTracks()):
        if item.IsLocked():
            continue
        if not (_item_hits_keepout(item, keepouts) or _near_edge(item) or _unlocked_item_collides(board, item, clearance)):
            continue
        parent = item.GetParentGroup()
        if parent is not None:
            parent.RemoveItem(item)
        board.Delete(item)
        removed += 1
    return removed


def rip_all_unlocked_copper(board: pcbnew.BOARD, rf_nets: set[str]) -> int:
    """Delete all unlocked non-RF tracks and vias while preserving locked RF copper."""
    removed = 0
    for item in list(board.GetTracks()):
        if item.IsLocked() or item.GetNetname() in rf_nets:
            continue
        parent = item.GetParentGroup()
        if parent is not None:
            parent.RemoveItem(item)
        board.Delete(item)
        removed += 1
    return removed


def lock_preserved_unlocked_copper(board: pcbnew.BOARD, rf_nets: set[str]) -> int:
    """Temporarily lock surviving unlocked copper so Specctra SES import keeps it.

    KiCad deletes unlocked tracks/vias on SES import and restores only locked
    items, which were exported as '(type fix)' and omitted from the .ses file.
    """
    locked = 0
    for item in board.GetTracks():
        if item.GetNetname() in rf_nets or item.IsLocked():
            continue
        item.SetLocked(True)
        locked += 1
    return locked


def unlock_non_rf_copper(board: pcbnew.BOARD, rf_nets: set[str]) -> int:
    """Restore unlocked state on non-RF glue copper after a Specctra round trip.

    Module-owned locked copper inside a mod_<m> PCB_GROUP (such as dedicated IC
    GND fanout vias) stays locked alongside all locked RF nets.
    """
    unlocked = 0
    for item in board.GetTracks():
        parent = item.GetParentGroup()
        in_locked_grp = parent is not None
        if item.GetNetname() in rf_nets or in_locked_grp:
            item.SetLocked(True)
            continue
        if item.IsLocked():
            item.SetLocked(False)
            unlocked += 1
    return unlocked


def remove_dangling_unlocked_tracks(board: pcbnew.BOARD) -> int:
    """Remove unlocked open-ended track stubs without touching locked RF copper."""
    tol = pcbnew.FromMM(0.05)

    def same(a, b) -> bool:
        return abs(a.x - b.x) <= tol and abs(a.y - b.y) <= tol

    removed = 0
    changed = True
    while changed:
        changed = False
        tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
        vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
        pads = [pad for fp in board.GetFootprints() for pad in fp.Pads()]
        doomed = []
        for track in tracks:
            if track.IsLocked():
                continue
            net = track.GetNetname()
            # Prune sub-0.01 mm zero-connectivity micro-stubs (both inside a single pad
            # and degenerate mid-trace artifacts, reconnecting any neighbor endpoint).
            if pcbnew.ToMM(track.GetLength()) < 0.01:
                s_pt, e_pt = track.GetStart(), track.GetEnd()
                in_pad = any(
                    pad.GetNetname() == net
                    and pad.HitTest(s_pt, 0)
                    and pad.HitTest(e_pt, 0)
                    for pad in pads
                )
                if not in_pad:
                    for other in tracks:
                        if other is track or other.IsLocked() or other.GetNetname() != net:
                            continue
                        if other.GetLayer() != track.GetLayer():
                            continue
                        if other.GetStart() == s_pt:
                            other.SetStart(e_pt)
                        elif other.GetEnd() == s_pt:
                            other.SetEnd(e_pt)
                doomed.append(track)
                continue
            ok = True
            for end in (track.GetStart(), track.GetEnd()):
                hit = False
                for pad in pads:
                    if pad.GetNetname() == net and pad.HitTest(end, pcbnew.FromMM(0.15)):
                        hit = True
                        break
                if not hit:
                    for via in vias:
                        if via.GetNetname() == net and same(via.GetPosition(), end):
                            hit = True
                            break
                if not hit:
                    for other in tracks:
                        if other is track or other.GetNetname() != net:
                            continue
                        if other.GetLayer() != track.GetLayer():
                            continue
                        if (
                            same(other.GetStart(), end)
                            or same(other.GetEnd(), end)
                            or other.HitTest(end, pcbnew.FromMM(0.15))
                        ):
                            hit = True
                            break
                if not hit:
                    ok = False
                    break
            if not ok:
                doomed.append(track)
        for track in doomed:
            parent = track.GetParentGroup()
            if parent is not None:
                parent.RemoveItem(track)
            board.Delete(track)
            removed += 1
            changed = True

        # Also remove unlocked non-GND vias connected on fewer than 2 copper layers
        tracks_now = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
        doomed_vias = []
        for via in vias:
            if via.IsLocked() or via.GetNetname() == "GND":
                continue
            net = via.GetNetname()
            vp = via.GetPosition()
            layers_hit: set[int] = set()
            for tr in tracks_now:
                if tr.GetNetname() != net:
                    continue
                if same(tr.GetStart(), vp) or same(tr.GetEnd(), vp) or tr.HitTest(vp, pcbnew.FromMM(0.15)):
                    layers_hit.add(tr.GetLayer())
            for pad in pads:
                if pad.GetNetname() == net and pad.HitTest(vp, pcbnew.FromMM(0.15)):
                    for lid in (pcbnew.F_Cu, pcbnew.B_Cu):
                        if pad.IsOnLayer(lid):
                            layers_hit.add(lid)
            if len(layers_hit) < 2:
                doomed_vias.append(via)
        for via in doomed_vias:
            parent = via.GetParentGroup()
            if parent is not None:
                parent.RemoveItem(via)
            board.Delete(via)
            removed += 1
            changed = True
    return removed


def stitch_gnd_to_planes(board: pcbnew.BOARD) -> int:
    """Stitch SMD GND pads and F.Cu/B.Cu GND pour islands to inner ground planes.

    Specctra DSN does not carry KiCad pour-island connectivity rules, so some
    routers (including Freerouting 2.1.x) emit zero GND vias when planes exist.
    Uses board.GetConnectivity() to check actual per-pad connectivity rather
    than distance heuristics, supports fine-pitch 0.15 mm fanout stubs, and
    stitches or trims any isolated F.Cu/B.Cu GND pour islands.
    """
    gnd_net = board.FindNet("GND")
    if gnd_net is None:
        return 0

    bounds = _board_bounds(board)
    keepouts = [z for z in board.Zones() if z.GetIsRuleArea()]
    gnd_zones = {
        z.GetLayer(): z
        for z in board.Zones()
        if not z.GetIsRuleArea() and z.GetNetname() == "GND"
    }
    inner_zone = gnd_zones.get(pcbnew.In1_Cu) or gnd_zones.get(pcbnew.In2_Cu)
    inner_layer = pcbnew.In1_Cu if pcbnew.In1_Cu in gnd_zones else pcbnew.In2_Cu
    if inner_zone is None:
        return 0

    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        zone = gnd_zones.get(layer)
        if zone is not None:
            zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)

    def gnd_through_points() -> list[tuple[float, float]]:
        pts: list[tuple[float, float]] = []
        for item in board.GetTracks():
            if item.GetClass() == "PCB_VIA" and item.GetNetname() == "GND":
                p = item.GetPosition()
                pts.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)))
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                if pad.GetNetname() == "GND" and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    p = pad.GetPosition()
                    pts.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)))
        return pts

    def item_connected_to_plane(conn, item: pcbnew.BOARD_ITEM) -> bool:
        for other in conn.GetConnectedItems(item):
            cls = other.GetClass()
            if cls == "PCB_VIA":
                return True
            if cls == "PAD" and pcbnew.Cast_to_PAD(other).GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                return True
            if cls == "ZONE":
                z = pcbnew.Cast_to_ZONE(other)
                if z.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu):
                    return True
        return False

    def disconnected_islands(conn, layer: int) -> list:
        zone = gnd_zones.get(layer)
        if zone is None or not zone.IsFilled():
            return []
        polys = zone.GetFilledPolysList(layer)
        if polys is None:
            return []
        through_pts = gnd_through_points()
        connected_anchors: list[tuple[float, float]] = []
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                if pad.GetNetname() == "GND" and pad.IsOnLayer(layer) and item_connected_to_plane(conn, pad):
                    p = pad.GetPosition()
                    connected_anchors.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)))
        for tr in board.GetTracks():
            if (
                tr.GetClass() == "PCB_TRACK"
                and tr.GetNetname() == "GND"
                and tr.GetLayer() == layer
                and item_connected_to_plane(conn, tr)
            ):
                s, e = tr.GetStart(), tr.GetEnd()
                connected_anchors.append((pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)))
                connected_anchors.append((pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)))

        bad = []
        for idx in range(polys.OutlineCount()):
            outline = polys.Outline(idx)
            if any(
                outline.PointInside(pcbnew.VECTOR2I(pcbnew.FromMM(tx), pcbnew.FromMM(ty)))
                for tx, ty in through_pts
            ):
                continue
            if any(
                outline.PointInside(pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay)))
                for ax, ay in connected_anchors
            ):
                continue
            bad.append(outline)
        return bad

    added = 0
    fill_zones(board)
    board.BuildConnectivity()
    conn = board.GetConnectivity()

    all_smd_connected = all(
        item_connected_to_plane(conn, pad)
        for fp in board.GetFootprints()
        for pad in fp.Pads()
        if pad.GetNetname() == "GND" and pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
    )
    need_plane_stitch = _count_gnd_vias(board) < 40
    if (
        conn.GetUnconnectedCount(True) == 0
        and all_smd_connected
        and not disconnected_islands(conn, pcbnew.F_Cu)
        and not disconnected_islands(conn, pcbnew.B_Cu)
        and not need_plane_stitch
    ):
        return 0

    angles = [i * (2.0 * math.pi / 16.0) for i in range(16)]
    unit_dirs = [(math.cos(a), math.sin(a)) for a in angles]

    # Pass 1: Give every disconnected SMD GND pad a path into the inner planes
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            if item_connected_to_plane(conn, pad):
                continue
            p = pad.GetPosition()
            px, py = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
            placed = False
            for stub_w in (0.20, 0.15):
                for radius in (0.75, 0.95, 1.15, 1.40, 1.70, 2.05, 2.45, 3.00):
                    for ux, uy in unit_dirs:
                        vx, vy = px + radius * ux, py + radius * uy
                        if not _point_in_zone_fill(inner_zone, inner_layer, vx, vy):
                            continue
                        if not _via_clear(board, vx, vy, bounds, keepouts):
                            continue
                        if not _stub_clear(board, px, py, vx, vy, bounds, keepouts, stub_width=stub_w):
                            continue
                        _add_gnd_via(board, vx, vy, gnd_net)
                        _add_gnd_track(board, px, py, vx, vy, gnd_net, width=stub_w)
                        added += 1
                        placed = True
                        break
                    if placed:
                        break
                if placed:
                    break

            # Fallback 2-segment fine-pitch fanout when straight rays are blocked
            if not placed:
                for step_d in (0.7, 1.0, 1.3):
                    for sx, sy in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)):
                        mx, my = px + sx * step_d, py + sy * step_d
                        if not _stub_clear(board, px, py, mx, my, bounds, keepouts, stub_width=0.15):
                            continue
                        for radius in (0.85, 1.15, 1.45, 1.80, 2.20):
                            for ux, uy in unit_dirs:
                                vx, vy = mx + radius * ux, my + radius * uy
                                if not _point_in_zone_fill(inner_zone, inner_layer, vx, vy):
                                    continue
                                if not _via_clear(board, vx, vy, bounds, keepouts):
                                    continue
                                if not _stub_clear(board, mx, my, vx, vy, bounds, keepouts, stub_width=0.15):
                                    continue
                                _add_gnd_via(board, vx, vy, gnd_net)
                                _add_gnd_track(board, px, py, mx, my, gnd_net, width=0.15)
                                _add_gnd_track(board, mx, my, vx, vy, gnd_net, width=0.15)
                                added += 1
                                placed = True
                                break
                            if placed:
                                break
                        if placed:
                            break
                    if placed:
                        break

            if placed:
                fill_zones(board)
                board.BuildConnectivity()
                conn = board.GetConnectivity()

    fill_zones(board)
    board.BuildConnectivity()
    conn = board.GetConnectivity()

    # Pass 2: Stitch any remaining disconnected F.Cu / B.Cu GND pour islands
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        for outline in disconnected_islands(conn, layer):
            box = outline.BBox()
            x1, y1 = pcbnew.ToMM(box.GetLeft()), pcbnew.ToMM(box.GetTop())
            x2, y2 = pcbnew.ToMM(box.GetRight()), pcbnew.ToMM(box.GetBottom())
            candidates: list[tuple[float, float]] = [((x1 + x2) / 2.0, (y1 + y2) / 2.0)]
            yy = y1 + 0.15
            while yy <= y2 - 0.15:
                xx = x1 + 0.15
                while xx <= x2 - 0.15:
                    candidates.append((xx, yy))
                    xx += 0.20
                yy += 0.20

            placed = False
            for xx, yy in candidates:
                pt = pcbnew.VECTOR2I(pcbnew.FromMM(xx), pcbnew.FromMM(yy))
                if (
                    outline.PointInside(pt)
                    and _point_in_zone_fill(inner_zone, inner_layer, xx, yy)
                    and _via_clear(board, xx, yy, bounds, keepouts)
                ):
                    _add_gnd_via(board, xx, yy, gnd_net)
                    added += 1
                    placed = True
                    break

            # If island is too narrow for a via inside it, bridge it to a nearby clear via
            if not placed:
                for ax, ay in candidates:
                    pt = pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay))
                    if not outline.PointInside(pt):
                        continue
                    for radius in (0.75, 1.00, 1.30, 1.70, 2.20):
                        for ux, uy in unit_dirs:
                            vx, vy = ax + radius * ux, ay + radius * uy
                            if not _point_in_zone_fill(inner_zone, inner_layer, vx, vy):
                                continue
                            if not _via_clear(board, vx, vy, bounds, keepouts):
                                continue
                            if not _stub_clear(board, ax, ay, vx, vy, bounds, keepouts, stub_width=0.15, layer=layer):
                                continue
                            _add_gnd_via(board, vx, vy, gnd_net)
                            _add_gnd_track(board, ax, ay, vx, vy, gnd_net, width=0.15, layer=layer)
                            added += 1
                            placed = True
                            break
                        if placed:
                            break
                    if placed:
                        break

    # Pass 3: Clean plane-stitching GND vias across open ground areas (including RF isolation corridor)
    bx1, by1, bx2, by2 = bounds
    front_zone = gnd_zones.get(pcbnew.F_Cu)
    back_zone = gnd_zones.get(pcbnew.B_Cu)
    if front_zone is not None and back_zone is not None and (
        added > 0 or conn.GetUnconnectedCount(True) > 0 or need_plane_stitch
    ):
        silk_boxes: list[tuple[float, float, float, float]] = []
        silk_lid = board.GetLayerID("F.Silkscreen")
        for fp in board.GetFootprints():
            rf = fp.Reference()
            if rf.IsVisible() and rf.GetLayer() == silk_lid:
                bb = rf.GetBoundingBox()
                silk_boxes.append((
                    pcbnew.ToMM(bb.GetLeft()),
                    pcbnew.ToMM(bb.GetTop()),
                    pcbnew.ToMM(bb.GetRight()),
                    pcbnew.ToMM(bb.GetBottom()),
                ))
        for drw in board.GetDrawings():
            if drw.GetClass() == "PCB_TEXT":
                txt = pcbnew.Cast_to_PCB_TEXT(drw)
                if txt.IsVisible() and txt.GetLayer() == silk_lid:
                    bb = txt.GetBoundingBox()
                    silk_boxes.append((
                        pcbnew.ToMM(bb.GetLeft()),
                        pcbnew.ToMM(bb.GetTop()),
                        pcbnew.ToMM(bb.GetRight()),
                        pcbnew.ToMM(bb.GetBottom()),
                    ))

        def clear_of_silk(x: float, y: float) -> bool:
            return all(_dist_point_rect(x, y, sx1, sy1, sx2, sy2) > 0.55 for sx1, sy1, sx2, sy2 in silk_boxes)

        fill_zones(board)
        coarse_added = 0
        through_pts = gnd_through_points()
        # First add a neat vertical GND via fence along the RF isolation corridor (x=49.5 mm)
        for fy in [25.0, 31.0, 37.0, 43.0, 49.0, 55.0, 61.0, 67.0, 73.0, 79.0, 85.0, 91.0]:
            fx = 49.5
            if (
                all(math.hypot(fx - tx, fy - ty) > 4.0 for tx, ty in through_pts)
                and _point_in_zone_fill(front_zone, pcbnew.F_Cu, fx, fy)
                and _point_in_zone_fill(back_zone, pcbnew.B_Cu, fx, fy)
                and _point_in_zone_fill(inner_zone, inner_layer, fx, fy)
                and _via_clear(board, fx, fy, bounds, keepouts)
                and clear_of_silk(fx, fy)
            ):
                _add_gnd_via(board, fx, fy, gnd_net)
                through_pts.append((fx, fy))
                coarse_added += 1
                added += 1

        y = by1 + 7.0
        while y < by2 - 5.0 and coarse_added < 55:
            x = bx1 + 7.0
            while x < bx2 - 5.0 and coarse_added < 55:
                if (
                    all(math.hypot(x - tx, y - ty) > 6.5 for tx, ty in through_pts)
                    and _point_in_zone_fill(front_zone, pcbnew.F_Cu, x, y)
                    and _point_in_zone_fill(back_zone, pcbnew.B_Cu, x, y)
                    and _point_in_zone_fill(inner_zone, inner_layer, x, y)
                    and _via_clear(board, x, y, bounds, keepouts)
                    and clear_of_silk(x, y)
                ):
                    _add_gnd_via(board, x, y, gnd_net)
                    through_pts.append((x, y))
                    coarse_added += 1
                    added += 1
                x += 8.0
            y += 8.0

    fill_zones(board)
    return added


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------


def _serialize_group(board: pcbnew.BOARD, grp: pcbnew.PCB_GROUP, ox: float, oy: float) -> dict:
    footprints: dict[str, dict] = {}
    locked_tracks: list[dict] = []
    locked_vias: list[dict] = []
    keepouts: list[dict] = []
    silkscreen_texts: list[dict] = []

    for item in list(grp.GetItems()):
        cls = item.GetClass()
        if cls == "FOOTPRINT":
            fp = pcbnew.Cast_to_FOOTPRINT(item)
            pos = fp.GetPosition()
            footprints[fp.GetReference()] = {
                "x": round(pcbnew.ToMM(pos.x) - ox, 4),
                "y": round(pcbnew.ToMM(pos.y) - oy, 4),
                "rot": _norm_deg(fp.GetOrientationDegrees()),
                "locked": bool(fp.IsLocked()),
                "ref": _serialize_ref(board, fp),
            }
        elif cls == "PCB_TEXT":
            txt = pcbnew.Cast_to_PCB_TEXT(item)
            silkscreen_texts.append(_serialize_silkscreen_text(board, txt, ox, oy))
        elif cls == "PCB_TRACK":
            tr = pcbnew.Cast_to_PCB_TRACK(item)
            if not tr.IsLocked():
                continue
            lname = LAYER_ID_TO_NAME.get(tr.GetLayer())
            if not lname:
                continue
            s, e = tr.GetStart(), tr.GetEnd()
            locked_tracks.append({
                "net": tr.GetNetname(),
                "layer": lname,
                "width": round(pcbnew.ToMM(tr.GetWidth()), 4),
                "x1": round(pcbnew.ToMM(s.x) - ox, 4),
                "y1": round(pcbnew.ToMM(s.y) - oy, 4),
                "x2": round(pcbnew.ToMM(e.x) - ox, 4),
                "y2": round(pcbnew.ToMM(e.y) - oy, 4),
            })
        elif cls == "PCB_VIA":
            via = pcbnew.Cast_to_PCB_VIA(item)
            if not via.IsLocked():
                continue
            p = via.GetPosition()
            locked_vias.append({
                "net": via.GetNetname(),
                "x": round(pcbnew.ToMM(p.x) - ox, 4),
                "y": round(pcbnew.ToMM(p.y) - oy, 4),
                "width": round(pcbnew.ToMM(via.GetWidth(pcbnew.F_Cu)), 4),
                "drill": round(pcbnew.ToMM(via.GetDrill()), 4),
            })
        elif cls == "ZONE":
            z = pcbnew.Cast_to_ZONE(item)
            if not z.GetIsRuleArea():
                continue
            lset = z.GetLayerSet()
            layers = [name for name, lid in LAYER_NAME_TO_ID.items() if lset.Contains(lid)]
            outline = z.Outline()
            pts = []
            if outline.OutlineCount() > 0:
                poly = outline.Outline(0)
                for idx in range(poly.PointCount()):
                    pt = poly.CPoint(idx)
                    pts.append([round(pcbnew.ToMM(pt.x) - ox, 4), round(pcbnew.ToMM(pt.y) - oy, 4)])
            kentry: dict = {
                "layers": layers,
                "outline": pts,
                "no_tracks": bool(z.GetDoNotAllowTracks()),
                "no_vias": bool(z.GetDoNotAllowVias()),
                "no_zone_fills": bool(z.GetDoNotAllowZoneFills()),
                "no_pads": bool(z.GetDoNotAllowPads()),
                "no_footprints": bool(z.GetDoNotAllowFootprints()),
            }
            zname = str(z.GetZoneName()).strip()
            if zname:
                kentry["name"] = zname
            keepouts.append(kentry)

    locked_tracks.sort(key=lambda t: (t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"]))
    locked_vias.sort(key=lambda v: (v["net"], v["x"], v["y"]))
    keepouts.sort(key=lambda k: (k["outline"][0] if k["outline"] else [0, 0], k["layers"], k.get("name", "")))
    silkscreen_texts.sort(key=_silkscreen_text_sort_key)

    return {
        "footprints": dict(sorted(footprints.items(), key=lambda kv: _ref_sort_key(kv[0]))),
        "locked_tracks": locked_tracks,
        "locked_vias": locked_vias,
        "keepouts": keepouts,
        "silkscreen_texts": silkscreen_texts,
    }


def cmd_init_groups(manifest: dict, vkey: str, reset_rf_groups: bool = False) -> None:
    """Organize footprints, keepouts, and locked RF copper into PCB_GROUPs in place.

    Module groups (mod_<m>) hold shared footprints, keepouts, and any deliberate
    module-owned locked RF copper. Board-level/legacy RF copper stays locked in
    mod_rf_locked so shared module JSON definitions never claim divergent copper
    from another variant.
    """
    _, _, pcb_path, _ = variant_paths(manifest, vkey)
    vcfg = manifest["variants"][vkey]
    board = pcbnew.LoadBoard(str(pcb_path))

    ref_to_group: dict[str, str] = {}
    module_group_names: set[str] = set()
    keepout_group_name = None

    for mname in vcfg["modules"]:
        mcfg = manifest["modules"][mname]
        gname = mcfg["pcb_group"]
        module_group_names.add(gname)
        get_or_create_group(board, gname)
        for ref in mcfg["refs"]:
            ref_to_group[ref] = gname
        if mcfg.get("owns_keepouts"):
            keepout_group_name = gname

    all_rf_nets = set(manifest["locked_rf_nets"])
    rf_locked_group = get_or_create_group(board, RF_LOCKED_GROUP)

    fp_count = 0
    for fp in list(board.GetFootprints()):
        gname = ref_to_group.get(fp.GetReference())
        if gname:
            grp = get_or_create_group(board, gname)
            remove_from_other_groups(board, fp, grp)
            if not grp.ContainsItem(fp):
                grp.AddItem(fp)
            fp_count += 1

    locked_tracks = 0
    locked_vias = 0
    for item in list(board.GetTracks()):
        net = item.GetNetname()
        if net not in all_rf_nets:
            continue
        item.SetLocked(True)
        parent = item.GetParentGroup()
        keep_in_mod = (
            not reset_rf_groups
            and parent is not None
            and parent.GetName() in module_group_names
        )
        target = parent if keep_in_mod else rf_locked_group
        remove_from_other_groups(board, item, target)
        if not target.ContainsItem(item):
            target.AddItem(item)
        if item.GetClass() == "PCB_VIA":
            locked_vias += 1
        else:
            locked_tracks += 1

    keepout_count = 0
    if keepout_group_name:
        kgrp = get_or_create_group(board, keepout_group_name)
        for zone in list(board.Zones()):
            if zone.GetIsRuleArea() and not _is_mounting_hole_keepout(board, zone):
                remove_from_other_groups(board, zone, kgrp)
                if not kgrp.ContainsItem(zone):
                    kgrp.AddItem(zone)
                keepout_count += 1

    # Remove empty legacy mod_rf_interconnect group if migrated to mod_rf_locked
    legacy = find_group(board, LEGACY_RF_GROUP)
    if legacy is not None and len(list(legacy.GetItems())) == 0:
        board.Delete(legacy)

    save_board_safely(pcb_path, board)
    print(
        f"[{vkey}] Grouped {fp_count} footprints across {len(vcfg['modules'])} modules, "
        f"locked {locked_tracks} RF tracks + {locked_vias} RF vias, grouped {keepout_count} keepouts."
    )


def cmd_lock_rf(manifest: dict, vkey: str) -> None:
    """Ensure all RF net tracks and vias are locked with SetLocked(True)."""
    cmd_init_groups(manifest, vkey, reset_rf_groups=False)


def cmd_extract_module(manifest: dict, vkey: str, mname: str) -> None:
    """Extract a PCB_GROUP module from a variant board into hardware/modules/pcb/<m>.json."""
    if mname not in manifest["modules"]:
        raise ValueError(f"Unknown module '{mname}'")
    vcfg = manifest["variants"][vkey]
    if mname not in vcfg["modules"]:
        raise ValueError(f"Variant '{vkey}' does not include module '{mname}'")
    mcfg = manifest["modules"][mname]
    _, _, pcb_path, _ = variant_paths(manifest, vkey)
    board = pcbnew.LoadBoard(str(pcb_path))

    grp = find_group(board, mcfg["pcb_group"])
    if grp is None:
        raise RuntimeError(
            f"Group '{mcfg['pcb_group']}' not found in {pcb_path}. Run 'init-groups --variant {vkey}' first."
        )

    ox, oy = vcfg["module_origins"][mname]
    serialized = _serialize_group(board, grp, ox, oy)

    payload = {
        "module": mname,
        "title": mcfg["title"],
        "pcb_group": mcfg["pcb_group"],
        "shared": mcfg["shared"],
        "variants": mcfg["variants"],
        **serialized,
    }
    out_path = HARDWARE_DIR / mcfg["pcb_def"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    print(
        f"[{vkey}] Extracted '{mname}' -> {out_path.relative_to(HARDWARE_DIR)} "
        f"({len(serialized['footprints'])} footprints, {len(serialized['locked_tracks'])} locked tracks, "
        f"{len(serialized['locked_vias'])} locked vias, {len(serialized['keepouts'])} keepouts, "
        f"{len(serialized['silkscreen_texts'])} silkscreen texts)."
    )


def _compare_module_data(expected: dict, actual: dict, tol: float = 0.005) -> list[str]:
    diffs: list[str] = []
    if set(expected["footprints"]) != set(actual["footprints"]):
        diffs.append(
            f"footprint ref mismatch: def={sorted(expected['footprints'])} board={sorted(actual['footprints'])}"
        )
    else:
        for ref, ef in expected["footprints"].items():
            af = actual["footprints"][ref]
            if (
                abs(ef["x"] - af["x"]) > tol
                or abs(ef["y"] - af["y"]) > tol
                or _angle_diff_deg(ef["rot"], af["rot"]) > 0.01
                or bool(ef["locked"]) != bool(af["locked"])
            ):
                diffs.append(f"footprint {ref} mismatch: def={ef} board={af}")
            diffs.extend(_compare_ref(ref, ef, af, tol))
    if len(expected["locked_tracks"]) != len(actual["locked_tracks"]):
        diffs.append(
            f"locked_tracks count mismatch: def={len(expected['locked_tracks'])} board={len(actual['locked_tracks'])}"
        )
    else:
        exp_tracks = sorted(
            expected["locked_tracks"],
            key=lambda t: (t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"]),
        )
        act_tracks = sorted(
            actual["locked_tracks"],
            key=lambda t: (t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"]),
        )
        for idx, (et, at) in enumerate(zip(exp_tracks, act_tracks)):
            if (
                et["net"] != at["net"]
                or et["layer"] != at["layer"]
                or abs(et["width"] - at["width"]) > tol
                or abs(et["x1"] - at["x1"]) > tol
                or abs(et["y1"] - at["y1"]) > tol
                or abs(et["x2"] - at["x2"]) > tol
                or abs(et["y2"] - at["y2"]) > tol
            ):
                diffs.append(f"locked_track[{idx}] mismatch: def={et} board={at}")
                break
    if len(expected["locked_vias"]) != len(actual["locked_vias"]):
        diffs.append(
            f"locked_vias count mismatch: def={len(expected['locked_vias'])} board={len(actual['locked_vias'])}"
        )
    else:
        exp_vias = sorted(
            expected["locked_vias"],
            key=lambda v: (v["net"], v["x"], v["y"], v["width"], v["drill"]),
        )
        act_vias = sorted(
            actual["locked_vias"],
            key=lambda v: (v["net"], v["x"], v["y"], v["width"], v["drill"]),
        )
        for idx, (ev, av) in enumerate(zip(exp_vias, act_vias)):
            if (
                ev["net"] != av["net"]
                or abs(ev["x"] - av["x"]) > tol
                or abs(ev["y"] - av["y"]) > tol
                or abs(ev["width"] - av["width"]) > tol
                or abs(ev["drill"] - av["drill"]) > tol
            ):
                diffs.append(f"locked_via[{idx}] mismatch: def={ev} board={av}")
                break
    if expected["keepouts"] != actual["keepouts"]:
        diffs.append(f"keepouts mismatch: def={len(expected['keepouts'])} board={len(actual['keepouts'])}")
    diffs.extend(_compare_silkscreen_texts(expected, actual, tol))
    return diffs


BOTH_MODULE_NET_ALIASES = {
    "mc3361_core": {
        "+3V3_RF": "+3V3_RF_A",
        "+3V3_A": "+3V3_A_A",
        "RX_IN": "RX_IN_A",
        "LO_RX": "LO_RX_A",
        "ENV_SRC": "ENV_SRC_A",
        "ADC_AUDIO": "ADC_AUDIO_A",
        "ADC_Q": "ADC_Q_A",
        "ADC_SPARE": "ADC_SPARE_A",
        "RX_MUTE": "RX_MUTE_A",
    },
    "if_455": {
        "+3V3_RF": "+3V3_RF_A",
        "+3V3_A": "+3V3_A_A",
        "RX_IN": "RX_IN_A",
        "LO_RX": "LO_RX_A",
        "ENV_SRC": "ENV_SRC_A",
        "ADC_AUDIO": "ADC_AUDIO_A",
        "ADC_Q": "ADC_Q_A",
        "ADC_SPARE": "ADC_SPARE_A",
        "RX_MUTE": "RX_MUTE_A",
    },
    "audio_superhet": {
        "+3V3_RF": "+3V3_RF_A",
        "+3V3_A": "+3V3_A_A",
        "RX_IN": "RX_IN_A",
        "LO_RX": "LO_RX_A",
        "ENV_SRC": "ENV_SRC_A",
        "ADC_AUDIO": "ADC_AUDIO_A",
        "ADC_Q": "ADC_Q_A",
        "ADC_SPARE": "ADC_SPARE_A",
        "RX_MUTE": "RX_MUTE_A",
    },
    "rx_iq_sdr": {
        "+3V3_RF": "+3V3_RF_B",
        "+3V3_A": "+3V3_A_B",
        "RX_IN": "RX_IN_B",
        "LO_RX": "LO_RX_B",
        "ENV_SRC": "ENV_SRC_B",
        "ADC_AUDIO": "ADC_AUDIO_B",
        "ADC_Q": "ADC_Q_B",
        "ADC_SPARE": "ADC_SPARE_B",
        "RX_MUTE": "RX_MUTE_B",
    },
}


def _alias_module_nets(module_data: dict, aliases: dict[str, str]) -> dict:
    """Rewrite module-definition net names for the both-fitted path-select aliases."""
    if not aliases:
        return module_data
    aliased = json.loads(json.dumps(module_data))
    for track in aliased.get("locked_tracks", []):
        track["net"] = aliases.get(track["net"], track["net"])
    for via in aliased.get("locked_vias", []):
        via["net"] = aliases.get(via["net"], via["net"])
    return aliased


def cmd_verify_modules(manifest: dict, vkeys: list[str]) -> None:
    """Verify every variant's PCB_GROUPs match hardware/modules/pcb/*.json and all RF copper is locked."""
    all_rf_nets = set(manifest["locked_rf_nets"])
    errors: list[str] = []

    for vkey in vkeys:
        vcfg = manifest["variants"][vkey]
        _, _, pcb_path, _ = variant_paths(manifest, vkey)
        board = pcbnew.LoadBoard(str(pcb_path))

        unlocked_rf = [
            item.GetNetname()
            for item in board.GetTracks()
            if item.GetNetname() in all_rf_nets and not item.IsLocked()
        ]
        if unlocked_rf:
            errors.append(f"[{vkey}] {len(unlocked_rf)} unlocked RF copper items (e.g. {sorted(set(unlocked_rf))[:5]})")

        for mname in vcfg["modules"]:
            mcfg = manifest["modules"][mname]
            def_path = HARDWARE_DIR / mcfg["pcb_def"]
            if not def_path.exists():
                errors.append(f"[{vkey}] missing module definition {def_path}")
                continue
            expected = json.loads(def_path.read_text())
            grp = find_group(board, mcfg["pcb_group"])
            if grp is None:
                errors.append(f"[{vkey}] missing PCB_GROUP '{mcfg['pcb_group']}'")
                continue
            ox, oy = vcfg["module_origins"][mname]
            errors.extend(_check_module_silkscreen_invariants(board, grp, vkey, mname))
            actual = _serialize_group(board, grp, ox, oy)
            if vkey == "both":
                expected = _alias_module_nets(expected, BOTH_MODULE_NET_ALIASES.get(mname, {}))
            for diff in _compare_module_data(expected, actual):
                errors.append(f"[{vkey}:{mname}] {diff}")

        inter_rf_path = MODULES_DIR / "pcb" / "inter_rf.json"
        if inter_rf_path.exists():
            inter_rf_all = json.loads(inter_rf_path.read_text())
            if vkey in inter_rf_all:
                rf_grp = find_group(board, RF_LOCKED_GROUP)
                if rf_grp is None:
                    errors.append(f"[{vkey}] missing PCB_GROUP '{RF_LOCKED_GROUP}' for inter_rf.json check")
                else:
                    exp_spec = inter_rf_all[vkey]
                    act_rf = _serialize_group(board, rf_grp, 0.0, 0.0)
                    exp_rf_data = {
                        "footprints": {},
                        "locked_tracks": exp_spec.get("tracks", []),
                        "locked_vias": exp_spec.get("vias", []),
                        "keepouts": [],
                        "silkscreen_texts": [],
                    }
                    for diff in _compare_module_data(exp_rf_data, act_rf):
                        errors.append(f"[{vkey}:{RF_LOCKED_GROUP}] {diff}")

        title_pos = vcfg.get("board_title_pos") or manifest.get("board_title_pos")
        board_title = vcfg.get("board_title")
        if title_pos and board_title:
            found_title = False
            for drawing in board.GetDrawings():
                if drawing.GetClass() != "PCB_TEXT" or drawing.GetParentGroup() is not None:
                    continue
                txt = pcbnew.Cast_to_PCB_TEXT(drawing)
                if txt.GetText() != board_title:
                    continue
                found_title = True
                p = txt.GetPosition()
                ax, ay = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
                if abs(ax - float(title_pos[0])) > 0.005 or abs(ay - float(title_pos[1])) > 0.005:
                    errors.append(
                        f"[{vkey}] board title {board_title!r} at ({ax:.2f}, {ay:.2f}), "
                        f"expected ({float(title_pos[0]):.2f}, {float(title_pos[1]):.2f})"
                    )
                if board.GetLayerName(txt.GetLayer()) != "F.Silkscreen" or txt.IsMirrored():
                    errors.append(f"[{vkey}] board title {board_title!r} must be unmirrored on F.Silkscreen")
            if not found_title:
                errors.append(f"[{vkey}] missing ungrouped board title text {board_title!r}")

    if errors:
        for err in errors:
            print("ERROR:", err)
        raise RuntimeError(f"Module verification failed with {len(errors)} issue(s).")
    print(f"Verified modules and RF locks cleanly across variants: {', '.join(vkeys)}.")


def cmd_apply_module(
    manifest: dict,
    vkey: str,
    mname: str,
    origin_override: tuple[float, float] | None = None,
    route_unlocked: bool = False,
    passes: int = 20,
    timeout: int = 600,
    allow_drc_errors: bool = False,
) -> None:
    """Incrementally apply one PCB module definition to one variant in place with DRC safety."""
    if mname not in manifest["modules"]:
        raise ValueError(f"Unknown module '{mname}'")
    vcfg = manifest["variants"][vkey]
    if mname not in vcfg["modules"]:
        raise ValueError(f"Variant '{vkey}' does not include module '{mname}'")
    mcfg = manifest["modules"][mname]
    def_path = HARDWARE_DIR / mcfg["pcb_def"]
    if not def_path.exists():
        raise FileNotFoundError(f"Module PCB definition not found: {def_path}")

    mod_def = json.loads(def_path.read_text())
    _, _, pcb_path, _ = variant_paths(manifest, vkey)

    orig_pcb_bytes = pcb_path.read_bytes()
    orig_manifest_bytes = MANIFEST_PATH.read_bytes()
    base_v, base_u, _ = run_drc_counts(pcb_path)

    if origin_override is not None:
        ox, oy = origin_override
        vcfg["module_origins"][mname] = [ox, oy]
        save_manifest(manifest)
    else:
        ox, oy = vcfg["module_origins"][mname]

    try:
        board = pcbnew.LoadBoard(str(pcb_path))
        grp = get_or_create_group(board, mcfg["pcb_group"])

        if "silkscreen_texts" not in mod_def:
            raise ValueError(f"Module definition '{def_path.name}' is missing required 'silkscreen_texts' key")

        # Remove ONLY tracks, vias, keepout zones, and module-owned silkscreen texts in this group
        del_classes = {"PCB_TRACK", "PCB_VIA", "ZONE", "PCB_TEXT"}
        to_delete = [
            item for item in list(grp.GetItems())
            if item.GetClass() in del_classes
        ]
        for item in to_delete:
            grp.RemoveItem(item)
            board.Delete(item)

        # Update ONLY this module's footprints in place and detect if any moved/rotated
        moved = 0
        moved_positions = False
        for ref, fcfg in mod_def["footprints"].items():
            fp = board.FindFootprintByReference(ref)
            if fp is None:
                raise RuntimeError(f"Footprint '{ref}' missing on {pcb_path}")
            fp_x, fp_y = ox + fcfg["x"], oy + fcfg["y"]
            new_pos = pcbnew.VECTOR2I(pcbnew.FromMM(fp_x), pcbnew.FromMM(fp_y))
            new_rot = float(fcfg["rot"])
            if fp.GetPosition() != new_pos or _angle_diff_deg(fp.GetOrientationDegrees(), new_rot) > 0.01:
                moved_positions = True
            fp.SetPosition(new_pos)
            fp.SetOrientationDegrees(new_rot)
            fp.SetLocked(bool(fcfg.get("locked", False)))
            if "ref" not in fcfg:
                raise ValueError(
                    f"Module definition '{def_path.name}' footprint '{ref}' is missing required 'ref' key"
                )
            _apply_ref(board, fp, new_rot, fcfg["ref"])
            remove_from_other_groups(board, fp, grp)
            if not grp.ContainsItem(fp):
                grp.AddItem(fp)
            moved += 1

        # If the shared module defines locked copper on specific internal RF nets,
        # clear superseded legacy copper for those same nets from mod_rf_locked.
        # When footprints moved, also clear stale inter_module_rf_nets copper
        # touching this module so moved inter-module RF nets are cleanly rerouted.
        all_rf_nets = set(manifest["locked_rf_nets"])
        module_copper_nets = (
            {t["net"] for t in mod_def.get("locked_tracks", [])}
            | {v["net"] for v in mod_def.get("locked_vias", [])}
        ) & all_rf_nets
        inter_rf_nets = set(mcfg.get("ports", [])) & set(manifest.get("inter_module_rf_nets", []))
        stale_rf_nets = set(module_copper_nets)
        if moved_positions:
            stale_rf_nets |= inter_rf_nets
        if stale_rf_nets:
            rf_grp = find_group(board, RF_LOCKED_GROUP)
            if rf_grp is not None:
                superseded = [
                    item for item in list(rf_grp.GetItems())
                    if item.GetClass() in ("PCB_TRACK", "PCB_VIA")
                    and item.GetNetname() in stale_rf_nets
                ]
                for item in superseded:
                    rf_grp.RemoveItem(item)
                    board.Delete(item)
            for item in list(board.GetTracks()):
                if item.GetParentGroup() is None and item.GetNetname() in stale_rf_nets:
                    board.Delete(item)

        # Re-create module-owned locked RF tracks
        added_tracks = 0
        for tcfg in mod_def.get("locked_tracks", []):
            net = board.FindNet(tcfg["net"])
            if net is None:
                raise RuntimeError(f"Net '{tcfg['net']}' not found on {pcb_path}")
            tr = pcbnew.PCB_TRACK(board)
            tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(ox + tcfg["x1"]), pcbnew.FromMM(oy + tcfg["y1"])))
            tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(ox + tcfg["x2"]), pcbnew.FromMM(oy + tcfg["y2"])))
            tr.SetWidth(pcbnew.FromMM(tcfg["width"]))
            tr.SetLayer(LAYER_NAME_TO_ID[tcfg["layer"]])
            tr.SetNet(net)
            tr.SetLocked(True)
            board.Add(tr)
            grp.AddItem(tr)
            added_tracks += 1

        # Re-create module-owned locked vias
        added_vias = 0
        for vdef in mod_def.get("locked_vias", []):
            net = board.FindNet(vdef["net"])
            if net is None:
                raise RuntimeError(f"Net '{vdef['net']}' not found on {pcb_path}")
            via = pcbnew.PCB_VIA(board)
            via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(ox + vdef["x"]), pcbnew.FromMM(oy + vdef["y"])))
            via.SetWidth(pcbnew.FromMM(vdef["width"]))
            via.SetDrill(pcbnew.FromMM(vdef["drill"]))
            via.SetNet(net)
            via.SetLocked(True)
            board.Add(via)
            grp.AddItem(via)
            added_vias += 1

        # Re-create module-owned 4-layer keepouts
        added_keepouts = 0
        for kdef in mod_def.get("keepouts", []):
            zone = pcbnew.ZONE(board)
            zone.SetIsRuleArea(True)
            if kdef.get("name"):
                zone.SetZoneName(str(kdef["name"]))
            zone.SetDoNotAllowTracks(bool(kdef["no_tracks"]))
            zone.SetDoNotAllowVias(bool(kdef["no_vias"]))
            zone.SetDoNotAllowZoneFills(bool(kdef["no_zone_fills"]))
            zone.SetDoNotAllowPads(bool(kdef["no_pads"]))
            zone.SetDoNotAllowFootprints(bool(kdef["no_footprints"]))
            lset = pcbnew.LSET()
            for lname in kdef["layers"]:
                lset.AddLayer(LAYER_NAME_TO_ID[lname])
            zone.SetLayerSet(lset)
            outline = zone.Outline()
            outline.NewOutline()
            for px, py in kdef["outline"]:
                outline.Append(pcbnew.FromMM(ox + px), pcbnew.FromMM(oy + py))
            board.Add(zone)
            grp.AddItem(zone)
            added_keepouts += 1

        # Re-create module-owned silkscreen texts
        added_texts = 0
        for tdef in mod_def["silkscreen_texts"]:
            _apply_silkscreen_text(board, grp, ox, oy, tdef)
            added_texts += 1

        sync_board_title(board, manifest, vkey)
        normalize_silkscreen_widths(board)
        sync_mounting_hole_keepouts(board)
        fill_zones(board)
        save_board_safely(pcb_path, board)

        if route_unlocked:
            cmd_route_unlocked(manifest, vkey, passes=passes, timeout=timeout, module=mname)

        after_v, after_u, sample_v = run_drc_counts(pcb_path)
        if not allow_drc_errors and (after_v > base_v or after_u > base_u):
            hint = "" if route_unlocked else " Re-run with --route-unlocked (or --allow-drc-errors for manual GUI cleanup)."
            raise RuntimeError(
                f"Applying '{mname}' to '{vkey}' regressed DRC "
                f"(violations {base_v}->{after_v}, unconnected {base_u}->{after_u}; "
                f"examples: {sample_v[:3]}). Rolled back {pcb_path.name}.{hint}"
            )
    except Exception:
        pcb_path.write_bytes(orig_pcb_bytes)
        MANIFEST_PATH.write_bytes(orig_manifest_bytes)
        raise

    print(
        f"[{vkey}] Applied module '{mname}' at ({ox:.2f}, {oy:.2f}): "
        f"{moved} footprints, {added_tracks} locked tracks, {added_vias} locked vias, "
        f"{added_keepouts} keepouts, {added_texts} silkscreen texts "
        f"(DRC: {after_v} violations, {after_u} unconnected)."
    )


def cmd_route_unlocked(
    manifest: dict,
    vkey: str,
    passes: int = 20,
    timeout: int = 600,
    keep_dsn: bool = False,
    dsn_only: bool = False,
    import_ses: Path | None = None,
    module: str | None = None,
    rip_all_unlocked: bool = False,
) -> None:
    """Autoroute incomplete unlocked nets, preserving locked RF copper and intact glue/GND vias."""
    if module is not None and module not in manifest["modules"]:
        raise ValueError(f"Unknown module '{module}'")
    _, _, pcb_path, _ = variant_paths(manifest, vkey)
    board = pcbnew.LoadBoard(str(pcb_path))
    all_rf_nets = set(manifest["locked_rf_nets"])
    gnd_vias_before = _count_gnd_vias(board)

    # Enforce lock on every RF track/via, then rip either all unlocked or only invalid unlocked copper.
    for item in list(board.GetTracks()):
        if item.GetNetname() in all_rf_nets:
            item.SetLocked(True)
    locked_rf_before = _count_locked_rf(board, all_rf_nets)
    if rip_all_unlocked:
        ripped = rip_all_unlocked_copper(board, all_rf_nets)
        dangling_before = 0
    else:
        ripped = rip_invalid_unlocked_copper(board)
        dangling_before = remove_dangling_unlocked_tracks(board)
    preserved_unlocked = lock_preserved_unlocked_copper(board, all_rf_nets)
    locked_before = sum(1 for item in board.GetTracks() if item.IsLocked())

    with tempfile.TemporaryDirectory() as td:
        tmp_pcb = Path(td) / pcb_path.name
        pro_src = pcb_path.with_suffix(".kicad_pro")
        if pro_src.exists():
            shutil.copy2(pro_src, tmp_pcb.with_suffix(".kicad_pro"))
        dru_src = pcb_path.with_suffix(".kicad_dru")
        if dru_src.exists():
            shutil.copy2(dru_src, tmp_pcb.with_suffix(".kicad_dru"))
        dsn_path = pcb_path.with_suffix(".dsn") if (keep_dsn or dsn_only) else Path(td) / f"{pcb_path.stem}.dsn"
        ses_path = import_ses if import_ses is not None else (
            pcb_path.with_suffix(".ses") if keep_dsn else Path(td) / f"{pcb_path.stem}.ses"
        )

        pcbnew.SaveBoard(str(tmp_pcb), board)
        if not pcbnew.ExportSpecctraDSN(board, str(dsn_path)):
            raise RuntimeError(f"Specctra DSN export failed for {pcb_path}")

        dsn_text = _inject_dsn_isolation_rules(dsn_path.read_text())
        dsn_path.write_text(dsn_text)
        fix_count = dsn_text.count("(type fix)")
        if locked_before > 0 and fix_count == 0:
            raise RuntimeError(
                f"Expected locked items to export as '(type fix)' in {dsn_path}, found 0."
            )

        scope = f" module '{module}'" if module else ""
        if dsn_only:
            print(
                f"[{vkey}] Exported {dsn_path.relative_to(HARDWARE_DIR)} after{scope} "
                f"localized unlocked cleanup ({locked_rf_before} locked RF items, "
                f"{preserved_unlocked} preserved unlocked items as {fix_count} '(type fix)' entries, "
                f"ripped {ripped} colliding items, removed {dangling_before} dangling stubs, "
                f"GND vias {gnd_vias_before})."
            )
            return

        if import_ses is None:
            fr_cmd = find_freerouting_cmd()
            threads = max(1, (os.cpu_count() or 2) - 1)
            cmd = fr_cmd + [
                "-de", str(dsn_path.resolve()),
                "-do", str(ses_path.resolve()),
                "-mp", str(passes),
                "-mt", str(threads),
            ]
            try:
                subprocess.run(cmd, check=True, timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"Freerouting timed out after {timeout}s on {vkey}. "
                    f"Freerouting 2.6+ is required (2.1.x ignores -mp pass limits); "
                    f"upgrade Freerouting, increase --timeout, or use --dsn-only / --import-ses."
                ) from exc
        elif not ses_path.exists():
            raise FileNotFoundError(f"SES file not found: {ses_path}")

        routed = pcbnew.LoadBoard(str(tmp_pcb))
        if not pcbnew.ImportSpecctraSES(routed, str(ses_path)):
            raise RuntimeError(f"Specctra SES import failed for {pcb_path}")

        locked_after = sum(1 for item in routed.GetTracks() if item.IsLocked())
        if locked_after != locked_before:
            raise RuntimeError(
                f"Locked copper count changed across autoroute: before={locked_before}, after={locked_after}"
            )
        locked_rf_after = _count_locked_rf(routed, all_rf_nets)
        if locked_rf_after != locked_rf_before:
            raise RuntimeError(
                f"Locked RF copper count changed across autoroute: before={locked_rf_before}, after={locked_rf_after}"
            )

        # Discard any stray unlocked fanout stubs/vias emitted on already-locked RF nets
        pre_routed_rf_nets = {
            item.GetNetname()
            for item in routed.GetTracks()
            if item.IsLocked() and item.GetNetname() in all_rf_nets
        }
        for item in list(routed.GetTracks()):
            if not item.IsLocked() and item.GetNetname() in pre_routed_rf_nets:
                parent = item.GetParentGroup()
                if parent is not None:
                    parent.RemoveItem(item)
                routed.Delete(item)

        unlock_non_rf_copper(routed, all_rf_nets)
        clamped = clamp_min_track_width(routed)
        dangling = remove_dangling_unlocked_tracks(routed)
        stitched = stitch_gnd_to_planes(routed)
        fill_zones(routed)
        gnd_vias_after = _count_gnd_vias(routed)
        save_board_safely(pcb_path, routed)

    drc_v, drc_u, _ = run_drc_counts(pcb_path)
    print(
        f"[{vkey}] Routed unlocked nets{scope} (ripped {ripped} colliding unlocked items, "
        f"removed {dangling_before + dangling} dangling stubs, preserved {preserved_unlocked} "
        f"unlocked items and {locked_rf_after} locked RF items as {fix_count} '(type fix)' entries, "
        f"clamped {clamped} narrow stubs, stitched {stitched} GND vias, "
        f"GND vias {gnd_vias_before}->{gnd_vias_after}; DRC: {drc_v} violations, {drc_u} unconnected)."
    )


def cmd_build(manifest: dict, vkey: str, render: bool = True) -> None:
    """Build and export fabrication outputs, ERC, DRC, BOM, CPL, and renders for ONE variant."""
    vdir, sch_path, pcb_path, _ = variant_paths(manifest, vkey)
    fab_dir = vdir / "fab"
    fab_dir.mkdir(parents=True, exist_ok=True)
    stem = pcb_path.stem

    board = pcbnew.LoadBoard(str(pcb_path))
    title_changed = sync_board_title(board, manifest, vkey)
    silk_changed = normalize_silkscreen_widths(board) > 0
    hole_changed = sync_mounting_hole_keepouts(board)
    if title_changed or silk_changed or hole_changed:
        if hole_changed:
            fill_zones(board)
        save_board_safely(pcb_path, board)

    erc_rpt = vdir / "erc.rpt"
    drc_rpt = vdir / "drc.rpt"

    # Write full --severity-all ERC report, and fail loudly on any ERC error.
    subprocess.run(
        [KICAD_CLI, "sch", "erc", "-o", str(erc_rpt), "--severity-all", str(sch_path)],
        check=True,
    )
    with tempfile.TemporaryDirectory(prefix="dogtra_build_check_") as td:
        tmp_dir = Path(td)
        subprocess.run(
            [
                KICAD_CLI, "sch", "erc", "-o", str(tmp_dir / "erc_err.rpt"),
                "--severity-error", "--exit-code-violations", str(sch_path),
            ],
            check=True,
        )
        export_bom_from_schematic(sch_path, fab_dir / f"{stem}-BOM.csv")

        # Run DRC with --schematic-parity in an isolated $TMPDIR copy so KiCad 10
        # does not mutate sibling .kicad_prl or leave ~*.kicad_pro.lck lockfiles.
        tmp_hw = tmp_dir / "hardware"
        shutil.copytree(HARDWARE_DIR, tmp_hw)
        tmp_pcb = tmp_hw / vdir.name / f"{stem}.kicad_pcb"
        subprocess.run(
            [
                KICAD_CLI, "pcb", "drc", "-o", str(drc_rpt),
                "--severity-all", "--schematic-parity", "--exit-code-violations",
                str(tmp_pcb),
            ],
            check=True,
        )
    subprocess.run(
        [
            KICAD_CLI, "pcb", "export", "gerbers", "-o", str(fab_dir),
            "--layers", "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts",
            str(pcb_path),
        ],
        check=True,
    )
    subprocess.run(
        [
            KICAD_CLI, "pcb", "export", "drill", "-o", str(fab_dir),
            "--format", "excellon", "--excellon-units", "mm", "--generate-map",
            str(pcb_path),
        ],
        check=True,
    )
    subprocess.run(
        [
            KICAD_CLI, "pcb", "export", "pos", "-o", str(fab_dir / f"{stem}-CPL.csv"),
            "--format", "csv", "--units", "mm", "--side", "both", "--exclude-dnp",
            str(pcb_path),
        ],
        check=True,
    )

    if render:
        render_dir = HARDWARE_DIR / "renders"
        render_dir.mkdir(parents=True, exist_ok=True)
        for side, suffix in (("top", "top"), ("bottom", "bottom")):
            subprocess.run(
                [
                    KICAD_CLI, "pcb", "render", "-o", str(render_dir / f"{stem}-{suffix}.png"),
                    "--side", side, "--width", "1500", "--height", "1000",
                    "--background", "opaque", str(pcb_path),
                ],
                check=True,
            )

    summary_path = HARDWARE_DIR / "erc-drc-summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    summary[stem] = {
        "erc": erc_rpt.read_text()[-4000:],
        "drc": drc_rpt.read_text()[-4000:],
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")

    erc_summary = [line for line in erc_rpt.read_text().splitlines() if line.startswith(" ** ERC")]
    drc_summary = [line for line in drc_rpt.read_text().splitlines() if line.startswith("** Found")]
    print(f"[{vkey}] Build complete ({fab_dir.relative_to(HARDWARE_DIR)}):")
    for line in erc_summary + drc_summary:
        print(f"  {line.strip()}")


def cmd_status(manifest: dict, vkeys: list[str]) -> None:
    """Print PCB_GROUP module and locked-RF status for the selected variants."""
    all_rf_nets = set(manifest["locked_rf_nets"])
    for vkey in vkeys:
        _, _, pcb_path, _ = variant_paths(manifest, vkey)
        board = pcbnew.LoadBoard(str(pcb_path))
        groups = sorted(list(board.Groups()), key=lambda g: g.GetName())
        rf_locked = 0
        rf_unlocked = 0
        other_tracks = 0
        for item in board.GetTracks():
            if item.GetNetname() in all_rf_nets:
                if item.IsLocked():
                    rf_locked += 1
                else:
                    rf_unlocked += 1
            else:
                other_tracks += 1
        print(f"=== {vkey} ({pcb_path.relative_to(HARDWARE_DIR)}) ===")
        print(f"  Groups: {len(groups)} | RF copper: {rf_locked} locked, {rf_unlocked} unlocked | Non-RF items: {other_tracks}")
        for grp in groups:
            items = list(grp.GetItems())
            fps = sum(1 for x in items if x.GetClass() == "FOOTPRINT")
            trs = sum(1 for x in items if x.GetClass() == "PCB_TRACK")
            vias = sum(1 for x in items if x.GetClass() == "PCB_VIA")
            zones = sum(1 for x in items if x.GetClass() == "ZONE")
            txts = sum(1 for x in items if x.GetClass() == "PCB_TEXT")
            print(f"    {grp.GetName():22s}: {fps:2d} footprints, {trs:3d} tracks, {vias:2d} vias, {zones} keepouts, {txts:2d} silk texts")


def cmd_sync_schematic(manifest: dict, vkey: str) -> None:
    """Incrementally sync new footprints, updated values/LCSC, and pad nets from schematic netlist."""
    _, sch_path, pcb_path, _ = variant_paths(manifest, vkey)
    with tempfile.TemporaryDirectory() as td:
        net_path = Path(td) / "sch.net"
        subprocess.run(
            [KICAD_CLI, "sch", "export", "netlist", "-o", str(net_path), str(sch_path)],
            check=True,
        )
        root = parse_sexp(net_path.read_text())

    comps_node = _find_child(root, "components")
    nets_node = _find_child(root, "nets")
    if comps_node is None or nets_node is None:
        raise RuntimeError(f"Malformed netlist exported from {sch_path}")

    comps: dict[str, dict[str, str]] = {}
    for comp in _find_children(comps_node, "comp"):
        ref_node = _find_child(comp, "ref")
        if ref_node is None:
            continue
        ref = _unq(ref_node[1])
        val_node = _find_child(comp, "value")
        fp_node = _find_child(comp, "footprint")
        sp_node = _find_child(comp, "sheetpath")
        ts_node = _find_child(comp, "tstamps")
        sheet_ts = ""
        if sp_node is not None:
            sp_ts = _find_child(sp_node, "tstamps")
            if sp_ts is not None:
                sheet_ts = _unq(sp_ts[1])
        sym_ts = _unq(ts_node[1]) if ts_node is not None else ""
        sheet_clean = sheet_ts.strip("/")
        sym_clean = sym_ts.strip("/")
        if sheet_clean and sym_clean:
            full_path = f"/{sheet_clean}/{sym_clean}"
        elif sym_clean:
            full_path = f"/{sym_clean}"
        else:
            full_path = ""
        lcsc = ""
        desc = ""
        fields = _find_child(comp, "fields")
        if fields is not None:
            for fld in _find_children(fields, "field"):
                name_node = _find_child(fld, "name")
                if name_node and len(fld) > 2:
                    fname = _unq(name_node[1])
                    if fname == "LCSC":
                        lcsc = _unq(fld[2])
                    elif fname == "Description":
                        desc = _unq(fld[2])
        for prop in _find_children(comp, "property"):
            p_name = _find_child(prop, "name")
            p_val = _find_child(prop, "value")
            if p_name and p_val and _unq(p_name[1]) == "Description":
                desc = _unq(p_val[1])
        fp_str = _unq(fp_node[1]) if fp_node is not None else ""
        if ref.startswith("#") or not fp_str:
            continue
        comps[ref] = {
            "value": _unq(val_node[1]) if val_node is not None else "",
            "footprint": fp_str,
            "path": full_path,
            "lcsc": lcsc,
            "description": desc,
        }

    net_names: set[str] = set()
    pin_to_net: dict[str, dict[str, str]] = defaultdict(dict)
    for net_el in _find_children(nets_node, "net"):
        name_node = _find_child(net_el, "name")
        if name_node is None:
            continue
        nname = _unq(name_node[1])
        net_names.add(nname)
        for node in _find_children(net_el, "node"):
            r_el = _find_child(node, "ref")
            p_el = _find_child(node, "pin")
            if r_el is not None and p_el is not None:
                pin_to_net[_unq(r_el[1])][_unq(p_el[1])] = nname

    board = pcbnew.LoadBoard(str(pcb_path))

    # Ensure all schematic nets exist on the board before binding pads
    added_nets = 0
    for nname in sorted(net_names):
        if board.FindNet(nname) is None:
            ni = pcbnew.NETINFO_ITEM(board, nname)
            board.Add(ni)
            added_nets += 1

    # Index existing footprints by FPID string for exact in-board template cloning
    templates: dict[str, pcbnew.FOOTPRINT] = {}
    for fp in board.GetFootprints():
        fpid = fp.GetFPIDAsString()
        if fpid and fpid not in templates:
            templates[fpid] = fp

    # Preserve existing sheet-path prefixes per module so invalid-hex sheet UUIDs never churn existing footprints
    module_sheet_prefix: dict[str, str] = {}
    ref_to_module: dict[str, str] = {}
    for mname in manifest["variants"][vkey]["modules"]:
        for mref in manifest["modules"][mname]["refs"]:
            ref_to_module[mref] = mname
    for fp in board.GetFootprints():
        mname = ref_to_module.get(fp.GetReference())
        if mname and mname not in module_sheet_prefix:
            pstr = fp.GetPath().AsString()
            parts = [s for s in pstr.split("/") if s]
            if len(parts) >= 2:
                module_sheet_prefix[mname] = parts[0]

    def _set_named_field(fp: pcbnew.FOOTPRINT, fname: str, val: str) -> None:
        if hasattr(fp, "GetFieldByName"):
            fld = fp.GetFieldByName(fname)
            if fld is not None:
                fld.SetText(val)

    added_refs: list[str] = []
    updated_fps = 0
    for ref, info in sorted(comps.items(), key=lambda kv: _ref_sort_key(kv[0])):
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            fpid = info["footprint"]
            tmpl = templates.get(fpid)
            if tmpl is None:
                raise RuntimeError(f"[{vkey}] Cannot clone missing footprint '{ref}' ({fpid}): no template on board")
            dup = pcbnew.Cast_to_FOOTPRINT(tmpl.Duplicate(False))
            dup.SetParent(board)
            dup.SetReference(ref)
            dup.SetValue(info["value"])
            new_path = info["path"]
            mname = ref_to_module.get(ref)
            if mname and mname in module_sheet_prefix and new_path:
                sym_id = [s for s in new_path.split("/") if s][-1]
                new_path = f"/{module_sheet_prefix[mname]}/{sym_id}"
            if new_path:
                dup.SetPath(pcbnew.KIID_PATH(new_path))
            if info["lcsc"]:
                _set_named_field(dup, "LCSC", info["lcsc"])
            _set_named_field(dup, "Description", info["description"])
            parent_grp = dup.GetParentGroup()
            if parent_grp is not None:
                parent_grp.RemoveItem(dup)
            board.Add(dup)
            fp = dup
            added_refs.append(ref)
        else:
            changed = False
            if fp.GetValue() != info["value"]:
                fp.SetValue(info["value"])
                changed = True
            if info["lcsc"]:
                cur_fld = fp.GetFieldByName("LCSC") if hasattr(fp, "GetFieldByName") else None
                cur_txt = cur_fld.GetText() if cur_fld is not None else (
                    fp.GetFieldText("LCSC") if hasattr(fp, "GetFieldText") else ""
                )
                if cur_txt != info["lcsc"]:
                    _set_named_field(fp, "LCSC", info["lcsc"])
                    changed = True
            cur_desc_fld = fp.GetFieldByName("Description") if hasattr(fp, "GetFieldByName") else None
            cur_desc = cur_desc_fld.GetText() if cur_desc_fld is not None else ""
            if cur_desc != info["description"]:
                _set_named_field(fp, "Description", info["description"])
                changed = True
            if changed:
                updated_fps += 1

        # Bind every pad to its schematic net
        ref_pins = pin_to_net.get(ref, {})
        zero_net = board.FindNet(0)
        for pad in fp.Pads():
            pnum = str(pad.GetNumber())
            if not pnum:
                continue
            target_name = ref_pins.get(pnum)
            if target_name is None:
                if pad.GetNetCode() != 0 and zero_net is not None:
                    pad.SetNet(zero_net)
            else:
                target_net = board.FindNet(target_name)
                if target_net is None:
                    raise RuntimeError(f"[{vkey}] Net '{target_name}' missing on board for {ref}.{pnum}")
                if pad.GetNetname() != target_name:
                    pad.SetNet(target_net)

    save_board_safely(pcb_path, board)
    print(f"[{vkey}] Synced schematic netlist: +{added_nets} nets, +{len(added_refs)} footprints, {updated_fps} updated.")
    if added_refs:
        print(
            f"[{vkey}] WARNING: cloned footprints {added_refs} sit at template coordinates outside module groups; "
            "place them or run apply-module before routing/building."
        )


def cmd_apply_inter_rf(manifest: dict, vkey: str, inter_rf_path: Path) -> None:
    """Apply deliberate locked inter-module RF tracks/vias into mod_rf_locked for one variant."""
    data = json.loads(inter_rf_path.read_text())
    if vkey not in data:
        raise ValueError(f"Variant '{vkey}' not found in {inter_rf_path}")
    spec = data[vkey]
    _, _, pcb_path, _ = variant_paths(manifest, vkey)
    board = pcbnew.LoadBoard(str(pcb_path))
    rf_grp = get_or_create_group(board, RF_LOCKED_GROUP)

    for item in [x for x in list(rf_grp.GetItems()) if x.GetClass() in ("PCB_TRACK", "PCB_VIA")]:
        rf_grp.RemoveItem(item)
        board.Delete(item)

    inter_nets = set(manifest.get("inter_module_rf_nets", []))
    for item in list(board.GetTracks()):
        if item.GetNetname() in inter_nets and item.GetParentGroup() is None:
            board.Delete(item)

    added_tracks = 0
    for tcfg in spec.get("tracks", []):
        net = board.FindNet(tcfg["net"])
        if net is None:
            raise RuntimeError(f"Net '{tcfg['net']}' not found on {pcb_path}")
        tr = pcbnew.PCB_TRACK(board)
        tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(tcfg["x1"]), pcbnew.FromMM(tcfg["y1"])))
        tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(tcfg["x2"]), pcbnew.FromMM(tcfg["y2"])))
        tr.SetWidth(pcbnew.FromMM(tcfg["width"]))
        tr.SetLayer(LAYER_NAME_TO_ID[tcfg["layer"]])
        tr.SetNet(net)
        tr.SetLocked(True)
        board.Add(tr)
        rf_grp.AddItem(tr)
        added_tracks += 1

    added_vias = 0
    for vdef in spec.get("vias", []):
        net = board.FindNet(vdef["net"])
        if net is None:
            raise RuntimeError(f"Net '{vdef['net']}' not found on {pcb_path}")
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vdef["x"]), pcbnew.FromMM(vdef["y"])))
        via.SetWidth(pcbnew.FromMM(vdef["width"]))
        via.SetDrill(pcbnew.FromMM(vdef["drill"]))
        via.SetNet(net)
        via.SetLocked(True)
        board.Add(via)
        rf_grp.AddItem(via)
        added_vias += 1

    fill_zones(board)
    save_board_safely(pcb_path, board)
    print(f"[{vkey}] Applied deliberate locked inter-module RF copper ({added_tracks} tracks, {added_vias} vias).")


def build_parser(vkeys: list[str] | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    v_choices = vkeys if vkeys else None

    p_stat = sub.add_parser("status", help="Inspect PCB_GROUP modules and RF lock status")
    p_stat.add_argument("--variant", choices=v_choices, help="Single variant (default: all)")

    p_ver = sub.add_parser("verify-modules", help="Verify PCB_GROUPs match modules/pcb/*.json and all RF copper is locked")
    p_ver.add_argument("--variant", choices=v_choices, help="Single variant (default: all)")

    p_init = sub.add_parser("init-groups", help="Group footprints/keepouts and lock RF copper in place")
    p_init.add_argument("--variant", required=True, choices=v_choices)
    p_init.add_argument("--reset-rf-groups", action="store_true", help="Move all locked RF copper to mod_rf_locked")

    p_lock = sub.add_parser("lock-rf", help="Lock all RF tracks/vias in place")
    p_lock.add_argument("--variant", required=True, choices=v_choices)

    p_ext = sub.add_parser("extract-module", help="Extract a PCB_GROUP module to hardware/modules/pcb/<m>.json")
    p_ext.add_argument("--variant", required=True, choices=v_choices)
    p_ext.add_argument("--module", required=True)

    p_sync = sub.add_parser("sync-schematic", help="Incrementally sync new footprints, values/LCSC, and pad nets from schematic netlist")
    p_sync.add_argument("--variant", required=True, choices=v_choices)

    p_app = sub.add_parser("apply-module", help="Incrementally apply one PCB module to one variant in place")
    p_app.add_argument("--variant", required=True, choices=v_choices)
    p_app.add_argument("--module", required=True)
    p_app.add_argument("--origin", nargs=2, type=float, metavar=("X_MM", "Y_MM"))
    p_app.add_argument("--route-unlocked", action="store_true")
    p_app.add_argument("--passes", type=int, default=20)
    p_app.add_argument("--timeout", type=int, default=600)
    p_app.add_argument("--allow-drc-errors", action="store_true")

    p_appa = sub.add_parser("apply-all", help="Apply all PCB modules defined in manifest.json to one variant in place")
    p_appa.add_argument("--variant", required=True, choices=v_choices)
    p_appa.add_argument("--allow-drc-errors", action="store_true")
    p_appa.add_argument("--inter-rf", type=Path, help="Optional JSON of deliberate locked inter-module RF tracks/vias (defaults to modules/pcb/inter_rf.json if present)")

    p_rt = sub.add_parser("route-unlocked", help="Autoroute incomplete unlocked non-RF nets on one variant (requires Freerouting 2.6+ or --import-ses)")
    p_rt.add_argument("--variant", required=True, choices=v_choices)
    p_rt.add_argument("--module", help="Module whose edit triggered this localized unlocked reroute")
    p_rt.add_argument("--passes", type=int, default=20)
    p_rt.add_argument("--timeout", type=int, default=600)
    p_rt.add_argument("--keep-dsn", action="store_true")
    p_rt.add_argument("--dsn-only", action="store_true", help="Export DSN with preserved copper as (type fix) and stop")
    p_rt.add_argument("--import-ses", type=Path, help="Import an externally routed SES file instead of running Freerouting")
    p_rt.add_argument("--rip-all-unlocked", action="store_true", help="Delete all unlocked non-RF tracks/vias before routing")

    p_bld = sub.add_parser("build", help="Run ERC, DRC, BOM, Gerbers, drill, CPL, and renders for one variant")
    p_bld.add_argument("--variant", required=True, choices=v_choices)
    p_bld.add_argument("--no-render", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    manifest = load_manifest()
    args = build_parser(list(manifest["variants"].keys())).parse_args(argv)

    if args.command == "status":
        vkeys = [args.variant] if args.variant else list(manifest["variants"].keys())
        cmd_status(manifest, vkeys)
    elif args.command == "verify-modules":
        vkeys = [args.variant] if args.variant else list(manifest["variants"].keys())
        cmd_verify_modules(manifest, vkeys)
    elif args.command == "init-groups":
        cmd_init_groups(manifest, args.variant, reset_rf_groups=args.reset_rf_groups)
    elif args.command == "lock-rf":
        cmd_lock_rf(manifest, args.variant)
    elif args.command == "extract-module":
        cmd_extract_module(manifest, args.variant, args.module)
    elif args.command == "sync-schematic":
        cmd_sync_schematic(manifest, args.variant)
    elif args.command == "apply-module":
        origin = (args.origin[0], args.origin[1]) if args.origin else None
        cmd_apply_module(
            manifest,
            args.variant,
            args.module,
            origin_override=origin,
            route_unlocked=args.route_unlocked,
            passes=args.passes,
            timeout=args.timeout,
            allow_drc_errors=args.allow_drc_errors,
        )
    elif args.command == "apply-all":
        for mname in manifest["variants"][args.variant]["modules"]:
            cmd_apply_module(
                manifest,
                args.variant,
                mname,
                allow_drc_errors=args.allow_drc_errors,
            )
        inter_rf_path = args.inter_rf if args.inter_rf is not None else (MODULES_DIR / "pcb" / "inter_rf.json")
        if inter_rf_path.exists():
            cmd_apply_inter_rf(manifest, args.variant, inter_rf_path)
    elif args.command == "route-unlocked":
        cmd_route_unlocked(
            manifest,
            args.variant,
            passes=args.passes,
            timeout=args.timeout,
            keep_dsn=args.keep_dsn,
            dsn_only=args.dsn_only,
            import_ses=args.import_ses,
            module=args.module,
            rip_all_unlocked=args.rip_all_unlocked,
        )
    elif args.command == "build":
        cmd_build(manifest, args.variant, render=not args.no_render)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
