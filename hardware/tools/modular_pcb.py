#!/usr/bin/env python3
"""Incremental module-at-a-time PCB workflow for Dogtra 1900S capture boards.

Edits one variant and one module at a time in place without deleting variant
folders or regenerating unrelated boards. Uses KiCad 10 PCB_GROUP containers
and locked (SetLocked(True)) RF tracks/vias so Specctra DSN exports fixed RF
copper as '(type fix)' and bounded Freerouting routes only unlocked glue nets.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import pcbnew

HARDWARE_DIR = Path(__file__).resolve().parents[1]
MODULES_DIR = HARDWARE_DIR / "modules"
MANIFEST_PATH = MODULES_DIR / "manifest.json"
KICAD_CLI = "kicad-cli"
RF_INTERCONNECT_GROUP = "mod_rf_interconnect"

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
        "Freerouting not found. Install freerouting or set FREEROUTING_BIN / FREEROUTING_JAR."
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


def cmd_init_groups(manifest: dict, vkey: str) -> None:
    """Organize footprints, RF tracks/vias, and keepouts into PCB_GROUPs in place."""
    _, _, pcb_path, _ = variant_paths(manifest, vkey)
    vcfg = manifest["variants"][vkey]
    board = pcbnew.LoadBoard(str(pcb_path))

    # Build net -> owning module map for internal RF nets
    rf_net_to_group: dict[str, str] = {}
    ref_to_group: dict[str, str] = {}
    keepout_group_name = None

    for mname in vcfg["modules"]:
        mcfg = manifest["modules"][mname]
        gname = mcfg["pcb_group"]
        get_or_create_group(board, gname)
        for ref in mcfg["refs"]:
            ref_to_group[ref] = gname
        for net in mcfg.get("internal_rf_nets", []):
            rf_net_to_group[net] = gname
        if mcfg.get("owns_keepouts"):
            keepout_group_name = gname

    inter_rf_nets = set(manifest["inter_module_rf_nets"])
    all_rf_nets = set(manifest["locked_rf_nets"])
    inter_group = get_or_create_group(board, RF_INTERCONNECT_GROUP)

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
        if net in rf_net_to_group:
            grp = get_or_create_group(board, rf_net_to_group[net])
        elif net in inter_rf_nets:
            grp = inter_group
        else:
            grp = inter_group
        remove_from_other_groups(board, item, grp)
        if not grp.ContainsItem(item):
            grp.AddItem(item)
        if item.GetClass() == "PCB_VIA":
            locked_vias += 1
        else:
            locked_tracks += 1

    keepout_count = 0
    if keepout_group_name:
        kgrp = get_or_create_group(board, keepout_group_name)
        for zone in list(board.Zones()):
            if zone.GetIsRuleArea():
                remove_from_other_groups(board, zone, kgrp)
                if not kgrp.ContainsItem(zone):
                    kgrp.AddItem(zone)
                keepout_count += 1

    save_board_safely(pcb_path, board)
    print(
        f"[{vkey}] Grouped {fp_count} footprints across {len(vcfg['modules'])} modules, "
        f"locked {locked_tracks} RF tracks + {locked_vias} RF vias, grouped {keepout_count} keepouts."
    )


def cmd_lock_rf(manifest: dict, vkey: str) -> None:
    """Ensure all RF net tracks and vias are locked with SetLocked(True)."""
    cmd_init_groups(manifest, vkey)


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
    footprints: dict[str, dict] = {}
    locked_tracks: list[dict] = []
    locked_vias: list[dict] = []
    keepouts: list[dict] = []

    for item in list(grp.GetItems()):
        cls = item.GetClass()
        if cls == "FOOTPRINT":
            fp = pcbnew.Cast_to_FOOTPRINT(item)
            pos = fp.GetPosition()
            footprints[fp.GetReference()] = {
                "x": round(pcbnew.ToMM(pos.x) - ox, 4),
                "y": round(pcbnew.ToMM(pos.y) - oy, 4),
                "rot": round(fp.GetOrientationDegrees(), 2),
                "locked": bool(fp.IsLocked()),
            }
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
            keepouts.append({
                "layers": layers,
                "outline": pts,
                "no_tracks": bool(z.GetDoNotAllowTracks()),
                "no_vias": bool(z.GetDoNotAllowVias()),
                "no_zone_fills": bool(z.GetDoNotAllowZoneFills()),
                "no_pads": bool(z.GetDoNotAllowPads()),
                "no_footprints": bool(z.GetDoNotAllowFootprints()),
            })

    locked_tracks.sort(key=lambda t: (t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"]))
    locked_vias.sort(key=lambda v: (v["net"], v["x"], v["y"]))
    keepouts.sort(key=lambda k: (k["outline"][0] if k["outline"] else [0, 0]))

    payload = {
        "module": mname,
        "title": mcfg["title"],
        "pcb_group": mcfg["pcb_group"],
        "shared": mcfg["shared"],
        "variants": mcfg["variants"],
        "source_variant": vkey,
        "footprints": dict(sorted(footprints.items(), key=lambda kv: _ref_sort_key(kv[0]))),
        "locked_tracks": locked_tracks,
        "locked_vias": locked_vias,
        "keepouts": keepouts,
    }
    out_path = HARDWARE_DIR / mcfg["pcb_def"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    print(
        f"[{vkey}] Extracted '{mname}' -> {out_path.relative_to(HARDWARE_DIR)} "
        f"({len(footprints)} footprints, {len(locked_tracks)} locked tracks, "
        f"{len(locked_vias)} locked vias, {len(keepouts)} keepouts)."
    )


def cmd_apply_module(
    manifest: dict,
    vkey: str,
    mname: str,
    origin_override: tuple[float, float] | None = None,
    route_unlocked: bool = False,
    passes: int = 20,
) -> None:
    """Incrementally apply one PCB module definition to one variant in place."""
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
    if origin_override is not None:
        ox, oy = origin_override
        vcfg["module_origins"][mname] = [ox, oy]
        save_manifest(manifest)
    else:
        ox, oy = vcfg["module_origins"][mname]

    _, _, pcb_path, _ = variant_paths(manifest, vkey)
    board = pcbnew.LoadBoard(str(pcb_path))
    grp = get_or_create_group(board, mcfg["pcb_group"])

    # Remove ONLY tracks, vias, and keepout zones currently owned by this module group
    to_delete = []
    for item in list(grp.GetItems()):
        if item.GetClass() in ("PCB_TRACK", "PCB_VIA", "ZONE"):
            to_delete.append(item)
    for item in to_delete:
        grp.RemoveItem(item)
        board.Delete(item)

    # Update ONLY this module's footprints in place
    moved = 0
    for ref, fcfg in mod_def["footprints"].items():
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            raise RuntimeError(f"Footprint '{ref}' missing on {pcb_path}")
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(ox + fcfg["x"]), pcbnew.FromMM(oy + fcfg["y"])))
        fp.SetOrientationDegrees(float(fcfg["rot"]))
        fp.SetLocked(bool(fcfg.get("locked", False)))
        remove_from_other_groups(board, fp, grp)
        if not grp.ContainsItem(fp):
            grp.AddItem(fp)
        moved += 1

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

    fill_zones(board)
    save_board_safely(pcb_path, board)
    print(
        f"[{vkey}] Applied module '{mname}' at ({ox:.2f}, {oy:.2f}): "
        f"{moved} footprints, {added_tracks} locked tracks, {added_vias} locked vias, "
        f"{added_keepouts} keepouts."
    )

    if route_unlocked:
        cmd_route_unlocked(manifest, vkey, passes=passes)


def cmd_route_unlocked(
    manifest: dict,
    vkey: str,
    passes: int = 20,
    keep_dsn: bool = False,
) -> None:
    """Autoroute ONLY unlocked non-RF nets while keeping all locked RF copper fixed."""
    vdir, _, pcb_path, _ = variant_paths(manifest, vkey)
    board = pcbnew.LoadBoard(str(pcb_path))
    all_rf_nets = set(manifest["locked_rf_nets"])

    # Enforce lock on every RF track/via before removing unlocked glue routes
    locked_before = 0
    removed_unlocked = 0
    for item in list(board.GetTracks()):
        if item.GetNetname() in all_rf_nets:
            item.SetLocked(True)
        if item.IsLocked():
            locked_before += 1
        else:
            parent = item.GetParentGroup()
            if parent is not None:
                parent.RemoveItem(item)
            board.Delete(item)
            removed_unlocked += 1

    with tempfile.TemporaryDirectory() as td:
        tmp_pcb = Path(td) / pcb_path.name
        pro_src = pcb_path.with_suffix(".kicad_pro")
        if pro_src.exists():
            shutil.copy2(pro_src, tmp_pcb.with_suffix(".kicad_pro"))
        dsn_path = pcb_path.with_suffix(".dsn") if keep_dsn else Path(td) / f"{pcb_path.stem}.dsn"
        ses_path = pcb_path.with_suffix(".ses") if keep_dsn else Path(td) / f"{pcb_path.stem}.ses"

        pcbnew.SaveBoard(str(tmp_pcb), board)
        if not pcbnew.ExportSpecctraDSN(board, str(dsn_path)):
            raise RuntimeError(f"Specctra DSN export failed for {pcb_path}")

        dsn_text = dsn_path.read_text()
        fix_count = dsn_text.count("(type fix)")
        if locked_before > 0 and fix_count == 0:
            raise RuntimeError(
                f"Expected locked items to export as '(type fix)' in {dsn_path}, found 0."
            )

        fr_cmd = find_freerouting_cmd()
        cmd = fr_cmd + [
            "-de", str(dsn_path.resolve()),
            "-do", str(ses_path.resolve()),
            "-mp", str(passes),
        ]
        subprocess.run(cmd, check=True)

        routed = pcbnew.LoadBoard(str(tmp_pcb))
        if not pcbnew.ImportSpecctraSES(routed, str(ses_path)):
            raise RuntimeError(f"Specctra SES import failed for {pcb_path}")

        locked_after = sum(1 for item in routed.GetTracks() if item.IsLocked())
        if locked_after != locked_before:
            raise RuntimeError(
                f"Locked RF copper count changed across autoroute: before={locked_before}, after={locked_after}"
            )

        fill_zones(routed)
        save_board_safely(pcb_path, routed)

    print(
        f"[{vkey}] Routed unlocked nets (cleared {removed_unlocked} unlocked items, "
        f"preserved {locked_after} locked RF items as {fix_count} '(type fix)' entries)."
    )


def cmd_build(manifest: dict, vkey: str, render: bool = True) -> None:
    """Build and export fabrication outputs, ERC, DRC, BOM, CPL, and renders for ONE variant."""
    vdir, sch_path, pcb_path, _ = variant_paths(manifest, vkey)
    fab_dir = vdir / "fab"
    fab_dir.mkdir(parents=True, exist_ok=True)
    stem = pcb_path.stem

    erc_rpt = vdir / "erc.rpt"
    drc_rpt = vdir / "drc.rpt"

    subprocess.run(
        [KICAD_CLI, "sch", "erc", "-o", str(erc_rpt), "--severity-all", str(sch_path)],
        check=True,
    )
    export_bom_from_schematic(sch_path, fab_dir / f"{stem}-BOM.csv")

    subprocess.run(
        [KICAD_CLI, "pcb", "drc", "-o", str(drc_rpt), "--severity-all", str(pcb_path)],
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
            print(f"    {grp.GetName():22s}: {fps:2d} footprints, {trs:3d} tracks, {vias:2d} vias, {zones} keepouts")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_stat = sub.add_parser("status", help="Inspect PCB_GROUP modules and RF lock status")
    p_stat.add_argument("--variant", choices=["a455", "b107", "cdc"], help="Single variant (default: all)")

    p_init = sub.add_parser("init-groups", help="Group footprints/keepouts and lock RF copper in place")
    p_init.add_argument("--variant", required=True, choices=["a455", "b107", "cdc"])

    p_lock = sub.add_parser("lock-rf", help="Lock all RF tracks/vias and assign module groups in place")
    p_lock.add_argument("--variant", required=True, choices=["a455", "b107", "cdc"])

    p_ext = sub.add_parser("extract-module", help="Extract a PCB_GROUP module to hardware/modules/pcb/<m>.json")
    p_ext.add_argument("--variant", required=True, choices=["a455", "b107", "cdc"])
    p_ext.add_argument("--module", required=True)

    p_app = sub.add_parser("apply-module", help="Incrementally apply one PCB module to one variant in place")
    p_app.add_argument("--variant", required=True, choices=["a455", "b107", "cdc"])
    p_app.add_argument("--module", required=True)
    p_app.add_argument("--origin", nargs=2, type=float, metavar=("X_MM", "Y_MM"))
    p_app.add_argument("--route-unlocked", action="store_true")
    p_app.add_argument("--passes", type=int, default=20)

    p_rt = sub.add_parser("route-unlocked", help="Autoroute only unlocked non-RF nets on one variant")
    p_rt.add_argument("--variant", required=True, choices=["a455", "b107", "cdc"])
    p_rt.add_argument("--passes", type=int, default=20)
    p_rt.add_argument("--keep-dsn", action="store_true")

    p_bld = sub.add_parser("build", help="Run ERC, DRC, BOM, Gerbers, drill, CPL, and renders for one variant")
    p_bld.add_argument("--variant", required=True, choices=["a455", "b107", "cdc"])
    p_bld.add_argument("--no-render", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    manifest = load_manifest()
    args = build_parser().parse_args(argv)

    if args.command == "status":
        vkeys = [args.variant] if args.variant else list(manifest["variants"].keys())
        cmd_status(manifest, vkeys)
    elif args.command == "init-groups":
        cmd_init_groups(manifest, args.variant)
    elif args.command == "lock-rf":
        cmd_lock_rf(manifest, args.variant)
    elif args.command == "extract-module":
        cmd_extract_module(manifest, args.variant, args.module)
    elif args.command == "apply-module":
        origin = (args.origin[0], args.origin[1]) if args.origin else None
        cmd_apply_module(
            manifest,
            args.variant,
            args.module,
            origin_override=origin,
            route_unlocked=args.route_unlocked,
            passes=args.passes,
        )
    elif args.command == "route-unlocked":
        cmd_route_unlocked(manifest, args.variant, passes=args.passes, keep_dsn=args.keep_dsn)
    elif args.command == "build":
        cmd_build(manifest, args.variant, render=not args.no_render)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
