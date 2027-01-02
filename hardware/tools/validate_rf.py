#!/usr/bin/env python3
"""Reusable non-mutating RF/PCB/SPICE regression validator for Dogtra 1900S boards.

Subcommands:
  audit          Check loop return/rounding, antenna & 455 kHz quad tuning
                 spans, paste exclusion, J301 strain relief, 3.3 V 2-stage
                 envelope + doubler, TX LPF + orthogonal inductors + C0G DC
                 block, R201 TX damping, Variant A 455 kHz IF/quad tank,
                 Variant B quadrature I/Q SDR chain, split 4-layer keepouts,
                 JLCPCB JLC04161H-7628 stackup in .kicad_pcb and .gbrjob,
                 and BOM/CPL consistency across variants.
  keepout-proof  Copy hardware/ into $TMPDIR and prove KiCad 10 native DRC
                 passes with 0 violations on unmodified boards AND flags
                 synthetic rogue tracks on both F.Cu and B.Cu inside the loop
                 keepout.
  spice          Run ngspice batch simulations verifying:
                   1) Shared 5th-order ~35 MHz TX LPF + 1 nF C0G DC block +
                      R201=100R + TX_EN sequencing + 3.3 V Q402+Q401 envelope
                      (A=455 kHz, B=27.195 MHz, Zin, 27 C & 70 C stability),
                   2) Variant A (a455) AC-coupled FL701 1.5 kOhm termination +
                      0 uA DC pull, JP502+C508 bypass, 470 uH quadrature tank
                      (default & JP706 wide damping), and audio_superhet LPF,
                   3) Variant B (biq) 27.195 MHz LC preselector + Q801 RF
                      buffer (forward gain & reverse LO isolation), TLV9062
                      baseband I/Q diff amp + anti-alias LPF, and full
                      transient 27.195 MHz RF + 27.190 MHz 0/90 deg I/Q mixer,
                      JP801/JP802 150R attenuator step, and ADC overdrive clamp,
                   4) +3V3_RF and +3V3_A RC rail-filter AC peaking and
                      10 kHz attenuation at DC-biased capacitor corners.
  budgets        Verify 3.3 V RX/TX power budgets (external ESP32-C3 header &
                 500 mA ME6211 LDO fallback) and 10 m TX (17 dBuV/m Peak) &
                 RX (22 dBuV/m Peak) link-budget margins for Variants A and B.
  all            Run audit, keepout-proof, spice, and budgets in sequence.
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
from pathlib import Path
from typing import Any

HARDWARE_DIR = Path(__file__).resolve().parents[1]
MODULES_DIR = HARDWARE_DIR / "modules"
MANIFEST_PATH = MODULES_DIR / "manifest.json"
KICAD_CLI = "kicad-cli"
NGSPICE_BIN = "ngspice"

# Primary vendor stackup: JLCPCB JLC04161H-7628 (4-layer, 1.6 mm, 1 oz outer / 0.5 oz inner).
# Prepreg 7628 er = 4.4; 1.065 mm FR4 core er = 4.43.
JLC04161H_7628_PCB_STACKUP: tuple[tuple[str, str, float, float | None], ...] = (
    ("F.Cu", "copper", 0.035, None),
    ("dielectric 1", "prepreg", 0.2104, 4.4),
    ("In1.Cu", "copper", 0.0152, None),
    ("dielectric 2", "core", 1.065, 4.43),
    ("In2.Cu", "copper", 0.0152, None),
    ("dielectric 3", "prepreg", 0.2104, 4.4),
    ("B.Cu", "copper", 0.035, None),
)
JLC04161H_7628_GBRJOB_STACKUP: tuple[tuple[str, str, float], ...] = (
    ("F.Cu", "Copper", 0.035),
    ("F.Cu/GND", "Dielectric", 0.2104),
    ("GND", "Copper", 0.0152),
    ("GND/GND2", "Dielectric", 1.065),
    ("GND2", "Copper", 0.0152),
    ("GND2/B.Cu", "Dielectric", 0.2104),
    ("B.Cu", "Copper", 0.035),
)


def _extract_balanced_sexp(text: str, start: int) -> list[Any]:
    """Parse one balanced KiCad S-expression starting at text[start] == '('."""
    if start < 0 or start >= len(text) or text[start] != "(":
        raise ValueError(f"Expected '(' at index {start}")
    stack: list[list[Any]] = []
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch == "(":
            node: list[Any] = []
            if stack:
                stack[-1].append(node)
            stack.append(node)
            i += 1
        elif ch == ")":
            completed = stack.pop()
            i += 1
            if not stack:
                return completed
        elif ch == '"':
            j = i + 1
            buf: list[str] = []
            while j < n:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                elif c == '"':
                    break
                else:
                    buf.append(c)
                    j += 1
            if j >= n:
                raise ValueError("Unterminated string literal in KiCad S-expression")
            stack[-1].append("".join(buf))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            stack[-1].append(text[i:j])
            i = j
    raise ValueError("Unbalanced parentheses in KiCad S-expression")


def _check_jlc_stackup(vkey: str, pcb_path: Path, gbrjob_path: Path) -> list[str]:
    """Verify .kicad_pcb (stackup ...) and fab/*-job.gbrjob match JLCPCB JLC04161H-7628."""
    errors: list[str] = []
    pcb_txt = pcb_path.read_text(encoding="utf-8")
    setup_idx = pcb_txt.find("\t(setup\n")
    if setup_idx < 0:
        setup_idx = pcb_txt.find("(setup")
    if setup_idx < 0:
        errors.append(f"[{vkey}] Missing (setup ...) block in {pcb_path.name}")
    else:
        setup_sexp = _extract_balanced_sexp(pcb_txt, pcb_txt.find("(", setup_idx))
        stackup_node = next(
            (child for child in setup_sexp[1:] if isinstance(child, list) and child and child[0] == "stackup"),
            None,
        )
        if stackup_node is None:
            errors.append(f"[{vkey}] Missing (stackup ...) block in {pcb_path.name} (expected JLC04161H-7628)")
        else:
            cu_diel: list[dict[str, Any]] = []
            for child in stackup_node[1:]:
                if not (isinstance(child, list) and len(child) >= 2 and child[0] == "layer"):
                    continue
                props = {
                    sub[0]: sub[1]
                    for sub in child[2:]
                    if isinstance(sub, list) and len(sub) >= 2 and isinstance(sub[0], str)
                }
                ltype = props.get("type")
                if ltype in ("copper", "prepreg", "core"):
                    cu_diel.append(
                        {
                            "name": child[1],
                            "type": ltype,
                            "thickness": float(props["thickness"]) if "thickness" in props else None,
                            "epsilon_r": float(props["epsilon_r"]) if "epsilon_r" in props else None,
                        }
                    )
            if len(cu_diel) != len(JLC04161H_7628_PCB_STACKUP):
                errors.append(
                    f"[{vkey}] {pcb_path.name} stackup expected {len(JLC04161H_7628_PCB_STACKUP)} copper/dielectric "
                    f"layers, found {len(cu_diel)}"
                )
            else:
                for got, (exp_name, exp_type, exp_th, exp_er) in zip(cu_diel, JLC04161H_7628_PCB_STACKUP):
                    if got["name"] != exp_name or got["type"] != exp_type:
                        errors.append(
                            f"[{vkey}] {pcb_path.name} stackup layer mismatch: expected ({exp_name}, {exp_type}), "
                            f"got ({got['name']}, {got['type']})"
                        )
                    if got["thickness"] is None or abs(got["thickness"] - exp_th) > 1e-4:
                        errors.append(
                            f"[{vkey}] {pcb_path.name} stackup {exp_name} thickness expected {exp_th} mm, "
                            f"got {got['thickness']}"
                        )
                    if exp_er is not None and (got["epsilon_r"] is None or abs(got["epsilon_r"] - exp_er) > 1e-3):
                        errors.append(
                            f"[{vkey}] {pcb_path.name} stackup {exp_name} epsilon_r expected {exp_er}, "
                            f"got {got['epsilon_r']}"
                        )

    if not gbrjob_path.exists():
        errors.append(f"[{vkey}] Missing Gerber job file: {gbrjob_path}")
        return errors

    gbr = json.loads(gbrjob_path.read_text(encoding="utf-8"))
    gs = gbr.get("GeneralSpecs", {})
    if gs.get("LayerNumber") != 4:
        errors.append(f"[{vkey}] {gbrjob_path.name} LayerNumber expected 4, got {gs.get('LayerNumber')!r}")
    bth = gs.get("BoardThickness")
    if bth is None or abs(float(bth) - 1.6) > 0.01:
        errors.append(f"[{vkey}] {gbrjob_path.name} BoardThickness expected 1.6 mm, got {bth!r}")
    if gs.get("ImpedanceControlled"):
        errors.append(
            f"[{vkey}] {gbrjob_path.name} sets ImpedanceControlled=true; keep dielectric_constraints=no "
            "for standard JLCPCB JLC04161H-7628 / Economic PCBA"
        )

    mat = [
        entry for entry in gbr.get("MaterialStackup", [])
        if entry.get("Type") in ("Copper", "Dielectric")
    ]
    if len(mat) != len(JLC04161H_7628_GBRJOB_STACKUP):
        errors.append(
            f"[{vkey}] {gbrjob_path.name} MaterialStackup expected {len(JLC04161H_7628_GBRJOB_STACKUP)} "
            f"Copper/Dielectric entries, found {len(mat)}"
        )
    else:
        for got, (exp_name, exp_type, exp_th) in zip(mat, JLC04161H_7628_GBRJOB_STACKUP):
            if got.get("Name") != exp_name or got.get("Type") != exp_type:
                errors.append(
                    f"[{vkey}] {gbrjob_path.name} MaterialStackup entry mismatch: expected ({exp_name}, {exp_type}), "
                    f"got ({got.get('Name')}, {got.get('Type')})"
                )
            th = got.get("Thickness")
            if th is None or abs(float(th) - exp_th) > 1e-4:
                errors.append(
                    f"[{vkey}] {gbrjob_path.name} MaterialStackup {exp_name} Thickness expected {exp_th} mm, got {th!r}"
                )
            if "DielectricConstant" in got:
                errors.append(
                    f"[{vkey}] {gbrjob_path.name} MaterialStackup {exp_name} unexpectedly includes "
                    f"DielectricConstant={got['DielectricConstant']!r}; .gbrjob should carry thicknesses only "
                    "(dielectric_constraints=no)"
                )
    return errors


def _require_pcbnew():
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
    vkeys = list(manifest["variants"].keys())
    if variant is None:
        return vkeys
    if variant not in vkeys:
        raise ValueError(f"Unknown variant '{variant}'. Expected one of: {', '.join(vkeys)}")
    return [variant]


def _variant_paths(manifest: dict[str, Any], vkey: str) -> tuple[Path, Path, Path, Path, Path]:
    vcfg = manifest["variants"][vkey]
    vdir = HARDWARE_DIR / vcfg["folder"]
    stem = vcfg["stem"]
    return (
        vdir,
        vdir / f"{stem}.kicad_sch",
        vdir / f"{stem}.kicad_pcb",
        vdir / "fab" / f"{stem}-BOM.csv",
        vdir / "fab" / f"{stem}-CPL.csv",
    )


def _check_tuning_bank_coverage() -> list[str]:
    """Verify fixed C302 + jumper-selectable C0G bank + CV301 cover 338-813 pF with positive overlap."""
    fixed_pf = 330.0
    trim_min, trim_max = 8.0, 40.0
    switched = [22.0, 33.0, 68.0, 100.0, 220.0]
    combos: list[float] = []
    for mask in range(1 << len(switched)):
        combos.append(fixed_pf + sum(v for i, v in enumerate(switched) if mask & (1 << i)))
    combos = sorted(set(combos))
    span_min = combos[0] + trim_min
    span_max = combos[-1] + trim_max
    max_step = max(combos[i + 1] - combos[i] for i in range(len(combos) - 1))
    min_overlap = (trim_max - trim_min) - max_step
    errors: list[str] = []
    if span_min > 350.0 or span_max < 800.0:
        errors.append(f"Tuning bank span [{span_min:.1f}, {span_max:.1f}] pF misses target [350, 800] pF")
    if min_overlap <= 0.0:
        errors.append(
            f"Tuning bank has gap between jumper steps (max_step={max_step:.1f} pF, trim_span={trim_max - trim_min:.1f} pF)"
        )
    return errors


def _check_quad_tank_coverage() -> tuple[list[str], dict[str, float]]:
    """Verify Variant A C701 + JP702..JP705 (68/22/33/47 pF) + 12 pF stray cover L701=470 uH +/-5% and +/-15% with <=14 pF step."""
    f0_hz = 455.0e3
    l_nom_h = 470.0e-6
    c_fixed_pf = 180.0
    c_stray_pf = 12.0
    switched_pf = [68.0, 22.0, 33.0, 47.0]
    combos_pf = sorted(
        {
            c_fixed_pf + c_stray_pf + sum(v for i, v in enumerate(switched_pf) if mask & (1 << i))
            for mask in range(1 << len(switched_pf))
        }
    )

    def _c_req_pf(l_h: float) -> float:
        return 1.0e12 / (((2.0 * math.pi * f0_hz) ** 2) * l_h)

    c_lo_5 = _c_req_pf(l_nom_h * 1.05)
    c_hi_5 = _c_req_pf(l_nom_h * 0.95)
    c_lo_15 = _c_req_pf(l_nom_h * 1.15)
    c_hi_15 = _c_req_pf(l_nom_h * 0.85)

    # Check step granularity across all combinations bracketing the +/-15% inductance window
    bracket = [c for c in combos_pf if (c_lo_15 - 15.0) <= c <= (c_hi_15 + 15.0)]
    max_step_15 = max(bracket[i + 1] - bracket[i] for i in range(len(bracket) - 1))

    errors: list[str] = []
    if combos_pf[0] > c_lo_5 or combos_pf[-1] < c_hi_5:
        errors.append(
            f"[a455] Quad tank cap bank [{combos_pf[0]:.1f}, {combos_pf[-1]:.1f}] pF misses L701 +/-5% [{c_lo_5:.1f}, {c_hi_5:.1f}] pF"
        )
    if combos_pf[0] > c_lo_15 or combos_pf[-1] < c_hi_15:
        errors.append(
            f"[a455] Quad tank cap bank [{combos_pf[0]:.1f}, {combos_pf[-1]:.1f}] pF misses L701 +/-15% [{c_lo_15:.1f}, {c_hi_15:.1f}] pF"
        )
    if max_step_15 > 14.0:
        errors.append(
            f"[a455] Quad tank cap bank step {max_step_15:.1f} pF exceeds 14.0 pF limit across +/-15% window"
        )
    stats = {
        "c_min_pf": combos_pf[0],
        "c_def_pf": c_fixed_pf + 68.0 + c_stray_pf,
        "c_max_pf": combos_pf[-1],
        "c_lo_5_pf": c_lo_5,
        "c_hi_5_pf": c_hi_5,
        "c_lo_15_pf": c_lo_15,
        "c_hi_15_pf": c_hi_15,
        "max_step_pf": max_step_15,
    }
    return errors, stats


def _zone_layer_ids(zone) -> set[int]:
    return set(zone.GetLayerSet().Seq())


def audit_variant(manifest: dict[str, Any], vkey: str) -> list[str]:
    pcbnew = _require_pcbnew()
    vdir, _, pcb_path, bom_path, cpl_path = _variant_paths(manifest, vkey)
    board = pcbnew.LoadBoard(str(pcb_path))
    errors: list[str] = []
    f_paste_id = board.GetLayerID("F.Paste")

    # 1. AE301: 1-turn ANT-to-GND rounded loop, net-tie pads 1=GND & 2=ANT, no F.Paste
    ae = board.FindFootprintByReference("AE301")
    if ae is None:
        errors.append(f"[{vkey}] Missing AE301")
    else:
        ae_nets = {p.GetName(): p.GetNetname() for p in ae.Pads()}
        if ae_nets.get("1") != "GND" or ae_nets.get("2") != "ANT":
            errors.append(f"[{vkey}] AE301 pad nets expected 1=GND, 2=ANT; got {ae_nets}")
        if any(p.IsOnLayer(f_paste_id) for p in ae.Pads()):
            errors.append(f"[{vkey}] AE301 still has F.Paste enabled on pad(s)")
        arc_count = sum(
            1 for g in ae.GraphicalItems()
            if hasattr(g, "GetShape") and g.GetShape() == pcbnew.SHAPE_T_ARC
        )
        if arc_count < 4:
            errors.append(f"[{vkey}] AE301 expected 4 rounded fp_arc corners, found {arc_count}")

    # 2. J301: PTH solder pad + NPTH strain-relief hole, no F.Paste
    j301 = board.FindFootprintByReference("J301")
    if j301 is None:
        errors.append(f"[{vkey}] Missing J301")
    else:
        attrs = [p.GetAttribute() for p in j301.Pads()]
        if pcbnew.PAD_ATTRIB_PTH not in attrs or pcbnew.PAD_ATTRIB_NPTH not in attrs:
            errors.append(f"[{vkey}] J301 must have both PTH and NPTH strain-relief pads")
        if any(p.IsOnLayer(f_paste_id) for p in j301.Pads()):
            errors.append(f"[{vkey}] J301 has F.Paste enabled")

    jumpers = [
        "JP101", "JP301", "JP302", "JP303", "JP304", "JP305", "JP401",
    ]
    if vkey in ("a455", "both"):
        jumpers.extend(["JP501", "JP502", "JP701", "JP702", "JP703", "JP704", "JP705", "JP706"])
    if vkey in ("biq", "both"):
        jumpers.extend(["JP801", "JP802"])
    if vkey == "both":
        sw = board.FindFootprintByReference("SW901")
        if sw is None:
            errors.append(f"[{vkey}] Missing path and TX_EN DIP switch SW901")

    for jref in jumpers:
        jfp = board.FindFootprintByReference(jref)
        if jfp is None:
            errors.append(f"[{vkey}] Missing solder jumper {jref}")
        elif any(p.IsOnLayer(f_paste_id) for p in jfp.Pads()):
            errors.append(f"[{vkey}] Solder jumper {jref} still has F.Paste enabled")

    # 3. F_Paste Gerber check for AE301, J301, removed C203/C204, and all solder jumpers
    paste_gtp = vdir / "fab" / f"{manifest['variants'][vkey]['stem']}-F_Paste.gtp"
    if not paste_gtp.exists():
        errors.append(f"[{vkey}] Missing F_Paste Gerber: {paste_gtp}")
    else:
        gtp_txt = paste_gtp.read_text(encoding="utf-8", errors="replace")
        for ref in ("AE301", "J301", "C203", "C204", *jumpers):
            if f"%TO.C,{ref}*%" in gtp_txt:
                errors.append(f"[{vkey}] {paste_gtp.name} contains stencil paste aperture for {ref}")

    # 4. 3.3 V 2-stage envelope front-end + removed obsolete/DNP footprints
    removed_refs = [
        "U401", "L401", "U302", "C306", "C307", "C308", "L302", "R303", "R302",
        "C203", "C204", "R405", "R502", "R507",
    ]
    if vkey in ("a455", "both"):
        removed_refs.append("FL702")
    for removed in removed_refs:
        if board.FindFootprintByReference(removed) is not None:
            errors.append(f"[{vkey}] Obsolete footprint {removed} still present on board")

    expected_pin_maps = {
        "Q402": {"1": "ENV_BUF_IN", "2": "ENV_BUF_E", "3": "+3V3_RF"},
        "Q401": {"1": "LNA_IN", "2": "LNA_E", "3": "LNA_OUT"},
        "D401": {"1": "GND", "2": "ENV_RAW", "3": "ENV_RF"},
    }
    for ref, exp in expected_pin_maps.items():
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            errors.append(f"[{vkey}] Missing envelope component {ref}")
        else:
            got = {p.GetName(): p.GetNetname() for p in fp.Pads()}
            if got != exp:
                errors.append(f"[{vkey}] {ref} pad nets mismatch: expected {exp}, got {got}")

    expected_two_pin_sets = {
        "R411": {"ENV_SRC", "GND"},
        "R412": {"ENV_BUF_E", "GND"},
        "R413": {"ENV_BUF_E", "LNA_IN"},
        "C407": {"+3V3_RF", "GND"},
    }
    for ref, exp_set in expected_two_pin_sets.items():
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            errors.append(f"[{vkey}] Missing envelope component {ref}")
        else:
            got_set = {p.GetNetname() for p in fp.Pads()}
            if got_set != exp_set:
                errors.append(f"[{vkey}] {ref} pad nets expected {exp_set}, got {got_set}")
            if ref == "R413" and fp.GetValue() != "150R":
                errors.append(f"[{vkey}] R413 expected value '150R' for corner stability, got {fp.GetValue()!r}")

    # 5. R201 TX damping 100R, #30 U303/C315 shunt T/R switch, Variant A (#14 C-tap + #21 LO LPF + L701), Variant B SDR
    r201 = board.FindFootprintByReference("R201")
    if r201 is None or r201.GetValue() != "100R":
        errors.append(f"[{vkey}] R201 expected value '100R', got {r201.GetValue() if r201 else None!r}")

    # #30: Shunt-to-GND RX_ANT T/R isolation switch U303 + C315 bypass
    u303 = board.FindFootprintByReference("U303")
    if u303 is None:
        errors.append(f"[{vkey}] Missing RX_ANT shunt T/R isolation switch U303 (#30)")
    else:
        if u303.GetValue() != "SN74LVC1G3157":
            errors.append(f"[{vkey}] U303 expected value 'SN74LVC1G3157', got {u303.GetValue()!r}")
        u303_nets = {p.GetName(): p.GetNetname() for p in u303.Pads()}
        exp_u303 = {"1": "RX_ANT", "2": "GND", "3": "GND", "4": "GND", "5": "+3V3_RF", "6": "TX_EN"}
        if u303_nets != exp_u303:
            errors.append(f"[{vkey}] U303 pad nets expected {exp_u303}, got {u303_nets}")
    c315 = board.FindFootprintByReference("C315")
    if c315 is None:
        errors.append(f"[{vkey}] Missing U303 decoupling capacitor C315 (#30)")
    else:
        if c315.GetValue() != "100nF":
            errors.append(f"[{vkey}] C315 expected value '100nF', got {c315.GetValue()!r}")
        got_c315 = {p.GetNetname() for p in c315.Pads()}
        if got_c315 != {"+3V3_RF", "GND"}:
            errors.append(f"[{vkey}] C315 pad nets expected {{'+3V3_RF', 'GND'}}, got {got_c315}")

    if vkey in ("a455", "both"):
        rx_in = "RX_IN_A" if vkey == "both" else "RX_IN"
        lo_rx = "LO_RX_A" if vkey == "both" else "LO_RX"
        l701 = board.FindFootprintByReference("L701")
        if l701 is None:
            errors.append(f"[{vkey}] Missing quadrature tank inductor L701")
        else:
            if l701.GetValue() != "470uH":
                errors.append(f"[{vkey}] L701 expected value '470uH', got {l701.GetValue()!r}")
            fpid_str = l701.GetFPIDAsString()
            if fpid_str not in ("Inductor_SMD:L_TDK_NLV32_3.2x2.5mm", "L_TDK_NLV32_3.2x2.5mm"):
                errors.append(f"[{vkey}] L701 expected footprint L_TDK_NLV32_3.2x2.5mm, got {fpid_str!r}")

        # #14 C-tap 27.195 MHz preselector + pin-16 DC block & #21 3rd-order LO Pi LPF
        a455_rf_expected = {
            "R501": ("100k", {rx_in, "GND"}),
            "C509": ("180pF", {rx_in, "GND"}),
            "C510": ("220pF", {rx_in, "MC_RF_TANK"}),
            "L501": ("330nH", {"MC_RF_TANK", "GND"}),
            "C511": ("1nF C0G", {"MC_RF_TANK", "MC_RF_IN"}),
            "R508": ("330R", {lo_rx, "LO_LPF1"}),
            "C512": ("100pF", {"LO_LPF1", "GND"}),
            "L502": ("330nH", {"LO_LPF1", "LO_ATT"}),
            "C513": ("100pF", {"LO_ATT", "GND"}),
            "R509": ("330R", {"LO_ATT", "GND"}),
            "C505": ("1nF C0G", {"LO_ATT", "MC_OSC1"}),
        }
        for ref, (exp_val, exp_nets) in a455_rf_expected.items():
            fp = board.FindFootprintByReference(ref)
            if fp is None:
                errors.append(f"[{vkey}] Missing RF/LO filter component {ref} (#14/#21)")
            else:
                if fp.GetValue() != exp_val:
                    errors.append(f"[{vkey}] {ref} expected value {exp_val!r}, got {fp.GetValue()!r}")
                got_nets = {p.GetNetname() for p in fp.Pads()}
                if got_nets != exp_nets:
                    errors.append(f"[{vkey}] {ref} pad nets expected {exp_nets}, got {got_nets}")
        u501 = board.FindFootprintByReference("U501")
        if u501 is not None:
            p16 = next((p for p in u501.Pads() if p.GetName() == "16"), None)
            if p16 is None or p16.GetNetname() != "MC_RF_IN":
                errors.append(
                    f"[{vkey}] U501 pin 16 must connect to AC-coupled MC_RF_IN, got {p16.GetNetname() if p16 else None!r}"
                )
        l501 = board.FindFootprintByReference("L501")
        l502 = board.FindFootprintByReference("L502")
        if l501 is not None and l502 is not None:
            ang_diff = abs((l501.GetOrientationDegrees() - l502.GetOrientationDegrees()) % 180.0 - 90.0)
            if ang_diff > 1.0:
                errors.append(
                    f"[{vkey}] Unshielded inductors L501 ({l501.GetOrientationDegrees()}°) and "
                    f"L502 ({l502.GetOrientationDegrees()}°) must be orthogonal (90° apart)"
                )
            sep_mm = math.hypot(
                pcbnew.ToMM(l501.GetPosition().x - l502.GetPosition().x),
                pcbnew.ToMM(l501.GetPosition().y - l502.GetPosition().y),
            )
            if sep_mm < 8.0:
                errors.append(f"[{vkey}] L501/L502 center separation {sep_mm:.2f} mm < 8.0 mm LO-to-RF spacing minimum")
    if vkey in ("biq", "both"):
        rx_in_b = "RX_IN_B" if vkey == "both" else "RX_IN"
        env_src_b = "ENV_SRC_B" if vkey == "both" else "ENV_SRC"
        biq_expected_values = {
            "L801": "330nH",
            "C801": "100pF",
            "Q801": "MMBT3904",
            "C804": "1nF C0G",
            "U801": "SN74LVC74ADR",
            "U802": "SN74LVC1G3157",
            "U803": "SN74LVC1G3157",
            "U804": "TLV9062IDR",
            "U805": "MCP6001T-I/OT",
        }
        for ref, exp_val in biq_expected_values.items():
            fp = board.FindFootprintByReference(ref)
            if fp is None:
                errors.append(f"[biq] Missing quadrature I/Q SDR component {ref}")
            elif fp.GetValue() != exp_val:
                errors.append(f"[biq] {ref} expected value {exp_val!r}, got {fp.GetValue()!r}")
        q801 = board.FindFootprintByReference("Q801")
        if q801 is not None:
            q801_nets = {p.GetName(): p.GetNetname() for p in q801.Pads()}
            exp_q801 = {"1": "BUF_IN", "2": "BUF_E", "3": "BUF_OUT"}
            if q801_nets != exp_q801:
                errors.append(f"[biq] Q801 pad nets expected {exp_q801}, got {q801_nets}")
        for ref, exp_set in (
            ("L801", {rx_in_b, "GND"}),
            ("C801", {rx_in_b, "GND"}),
            ("C804", {rx_in_b, env_src_b}),
        ):
            fp = board.FindFootprintByReference(ref)
            if fp is not None:
                got_set = {p.GetNetname() for p in fp.Pads()}
                if got_set != exp_set:
                    errors.append(f"[biq] {ref} pad nets expected {exp_set}, got {got_set}")

    # 6. Post-switch 1 nF C0G DC block C311 + 5th-order TX LPF pad nets & orthogonal L303/L304
    c311 = board.FindFootprintByReference("C311")
    if c311 is None:
        errors.append(f"[{vkey}] Missing post-switch DC block C311")
    else:
        cnets = {p.GetNetname() for p in c311.Pads()}
        if cnets != {"ANT_SW", "ANT"}:
            errors.append(f"[{vkey}] C311 must bridge ANT_SW and ANT; got {cnets}")
        if c311.GetValue() != "1nF C0G":
            errors.append(f"[{vkey}] C311 expected value '1nF C0G', got {c311.GetValue()!r}")

    lpf_nets = {
        "C312": {"TX_SW", "GND"},
        "L303": {"TX_SW", "TX_LPF1"},
        "C313": {"TX_LPF1", "GND"},
        "L304": {"TX_LPF1", "TX_RF"},
        "C314": {"TX_RF", "GND"},
    }
    for ref, exp_set in lpf_nets.items():
        fp = board.FindFootprintByReference(ref)
        if fp is None:
            errors.append(f"[{vkey}] Missing TX LPF component {ref}")
        else:
            got_set = {p.GetNetname() for p in fp.Pads()}
            if got_set != exp_set:
                errors.append(f"[{vkey}] TX LPF {ref} pad nets expected {exp_set}, got {got_set}")
    l303 = board.FindFootprintByReference("L303")
    l304 = board.FindFootprintByReference("L304")
    if l303 is not None and l304 is not None:
        ang_diff = abs((l303.GetOrientationDegrees() - l304.GetOrientationDegrees()) % 180.0 - 90.0)
        if ang_diff > 1.0:
            errors.append(
                f"[{vkey}] TX LPF inductors L303 ({l303.GetOrientationDegrees()}°) and "
                f"L304 ({l304.GetOrientationDegrees()}°) must be orthogonal (90° apart)"
            )

    # 7. Split 4-layer antenna keepouts: exact layer sets and rule flags
    rule_areas = {str(z.GetZoneName()): z for z in board.Zones() if z.GetIsRuleArea()}
    fcu = rule_areas.get("loop_keepout_fcu")
    if fcu is None:
        errors.append(f"[{vkey}] Missing named F.Cu rule area 'loop_keepout_fcu'")
    else:
        if _zone_layer_ids(fcu) != {pcbnew.F_Cu}:
            errors.append(f"[{vkey}] 'loop_keepout_fcu' must span only F.Cu")
        if not (fcu.GetDoNotAllowVias() and fcu.GetDoNotAllowZoneFills()):
            errors.append(f"[{vkey}] 'loop_keepout_fcu' must set no_vias=True and no_zone_fills=True")

    pb = rule_areas.get("loop_keepout_planes_back")
    if pb is None:
        errors.append(f"[{vkey}] Missing named In1/In2/B.Cu rule area 'loop_keepout_planes_back'")
    else:
        if _zone_layer_ids(pb) != {pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu}:
            errors.append(f"[{vkey}] 'loop_keepout_planes_back' must span In1.Cu, In2.Cu, and B.Cu")
        if not (pb.GetDoNotAllowTracks() and pb.GetDoNotAllowVias() and pb.GetDoNotAllowZoneFills()):
            errors.append(
                f"[{vkey}] 'loop_keepout_planes_back' must set no_tracks=True, no_vias=True, and no_zone_fills=True"
            )

    # 9. BOM & CPL checks: fitted LCSC coverage, removed C203/C204 and bare-copper features excluded from BOM/CPL
    if not bom_path.exists():
        errors.append(f"[{vkey}] Missing BOM CSV: {bom_path}")
    else:
        dnp_bom_refs: set[str] = set()
        all_bom_refs: set[str] = set()
        with bom_path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                refs = [r.strip() for r in row.get("Designator", "").split(",") if r.strip()]
                all_bom_refs.update(refs)
                if row.get("DNP", "").strip() != "":
                    dnp_bom_refs.update(refs)
                    continue
                if row.get("LCSC", "").strip() != "":
                    continue
                placed_refs = []
                for ref in refs:
                    fp = board.FindFootprintByReference(ref)
                    if fp is None or not fp.IsExcludedFromBOM():
                        placed_refs.append(ref)
                if placed_refs:
                    errors.append(
                        f"[{vkey}] Fitted BOM row missing LCSC: {','.join(placed_refs)} ({row.get('Comment')})"
                    )
        for ref in ("C203", "C204", "AE301", "J301", *jumpers):
            if ref in all_bom_refs:
                errors.append(f"[{vkey}] Bare-copper/removed feature {ref} must be excluded from {bom_path.name}")

    if not cpl_path.exists():
        errors.append(f"[{vkey}] Missing CPL CSV: {cpl_path}")
    else:
        with cpl_path.open(encoding="utf-8", newline="") as fh:
            cpl_refs = {row.get("Ref", row.get("Designator", "")).strip() for row in csv.DictReader(fh)}
        for ref in ("C203", "C204", "AE301", "J301", *jumpers):
            if ref in cpl_refs:
                errors.append(f"[{vkey}] Non-placed/DNP reference {ref} must be absent from {cpl_path.name}")

    # 10. Exact-polygon SMD pad-to-via clearance (#96): reject copper overlaps or tight mask-to-drill dams
    vias = [t for t in board.GetTracks() if isinstance(t, pcbnew.PCB_VIA)]
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or not pad.IsOnLayer(pcbnew.F_Cu):
                continue
            poly = pad.GetEffectivePolygon(pcbnew.F_Cu)
            px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
            for via in vias:
                vx, vy = pcbnew.ToMM(via.GetPosition().x), pcbnew.ToMM(via.GetPosition().y)
                if abs(vx - px) > 3.0 or abs(vy - py) > 3.0:
                    continue
                dist_mm = pcbnew.ToMM(poly.Distance(via.GetPosition()))
                cu_gap = dist_mm - (pcbnew.ToMM(via.GetWidth(pcbnew.F_Cu)) / 2.0)
                drill_gap = dist_mm - (pcbnew.ToMM(via.GetDrillValue()) / 2.0)
                if cu_gap < 0.05 or drill_gap < 0.20:
                    errors.append(
                        f"[{vkey}] Tight/overlapping via ({via.GetNetname()} @ {vx:.2f},{vy:.2f}) near SMD pad "
                        f"{ref}.{pad.GetNumber()}: cu_gap={cu_gap:+.4f} mm, drill_gap={drill_gap:+.4f} mm"
                    )

    # 11. Primary JLCPCB JLC04161H-7628 stackup in .kicad_pcb and fab/*-job.gbrjob (#17)
    gbrjob_path = vdir / "fab" / f"{manifest['variants'][vkey]['stem']}-job.gbrjob"
    errors.extend(_check_jlc_stackup(vkey, pcb_path, gbrjob_path))

    # 12. Open RF solder jumpers routed inline with zero open-branch stubs (#29)
    inline_jumpers: list[tuple[str, str]] = [
        ("JP301", "ANT"),
        ("JP302", "ANT"),
        ("JP303", "ANT"),
        ("JP304", "ANT"),
        ("JP305", "ANT"),
    ]
    if vkey == "a455":
        inline_jumpers.append(("JP501", "RX_IN"))
    elif vkey == "both":
        inline_jumpers.append(("JP501", "RX_IN_A"))
    for jref, jnet in inline_jumpers:
        jfp = board.FindFootprintByReference(jref)
        if jfp is None:
            continue
        j_pads = [p for p in jfp.Pads() if p.GetNetname() == jnet]
        if not j_pads:
            errors.append(f"[{vkey}] Inline jumper {jref} missing pad on net {jnet} (#29)")
            continue
        for jpad in j_pads:
            px, py = pcbnew.ToMM(jpad.GetPosition().x), pcbnew.ToMM(jpad.GetPosition().y)
            dirs: list[float] = []
            passes_through = False
            for t in board.GetTracks():
                if not isinstance(t, pcbnew.PCB_TRACK) or t.GetNetname() != jnet:
                    continue
                x1, y1 = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
                x2, y2 = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
                seg_len = math.hypot(x2 - x1, y2 - y1)
                if seg_len < 0.05:
                    continue
                d1 = math.hypot(x1 - px, y1 - py)
                d2 = math.hypot(x2 - px, y2 - py)
                if d1 <= 0.15:
                    dirs.append(math.atan2(y2 - y1, x2 - x1))
                elif d2 <= 0.15:
                    dirs.append(math.atan2(y1 - y2, x1 - x2))
                else:
                    # Check if pad center lies strictly on the interior of the segment
                    proj = ((px - x1) * (x2 - x1) + (py - y1) * (y2 - y1)) / (seg_len ** 2)
                    if 0.05 < proj < 0.95:
                        perp = abs((px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)) / seg_len
                        if perp <= 0.15:
                            passes_through = True
            # Require strict collinear deg=2 pass-through (rejecting deg=1 stubs, deg>=3 tees, and bends)
            collinear_deg2 = len(dirs) == 2 and math.cos(dirs[0] - dirs[1]) <= -0.95
            clean_pass_through = passes_through and len(dirs) == 0
            if not (collinear_deg2 or clean_pass_through):
                errors.append(
                    f"[{vkey}] Open RF jumper {jref}.{jpad.GetNumber()} on {jnet} is not a collinear deg=2 "
                    f"pass-through (incident={len(dirs)}, passes_through={passes_through}) (#29)"
                )

    return errors


def cmd_audit(manifest: dict[str, Any], vkeys: list[str]) -> int:
    errors = _check_tuning_bank_coverage()
    if "a455" in vkeys or "both" in vkeys:
        qt_errors, _ = _check_quad_tank_coverage()
        errors.extend(qt_errors)
    for vkey in vkeys:
        errors.extend(audit_variant(manifest, vkey))
    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        print(f"AUDIT FAILED: {len(errors)} issue(s).", file=sys.stderr)
        return 1
    print(
        f"AUDIT PASS: {', '.join(vkeys)} verified (loop, tuning/quad banks, paste, J301, 2-stage 3.3 V env/doubler, "
        "R201=100R, orthogonal TX LPF + 1 nF C0G DC block, split 4-layer keepouts, SMD pad-to-via clearance, "
        "JLC04161H-7628 stackup, BOM/CPL)."
    )
    return 0


def _save_board_preserving_pro(pcbnew, pcb_path: Path, board) -> None:
    pro_path = pcb_path.with_suffix(".kicad_pro")
    pro_backup = pro_path.read_bytes() if pro_path.exists() else None
    try:
        pcbnew.SaveBoard(str(pcb_path), board)
    finally:
        if pro_backup is not None:
            pro_path.write_bytes(pro_backup)


def cmd_keepout_proof(manifest: dict[str, Any], vkeys: list[str]) -> int:
    pcbnew = _require_pcbnew()
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="dogtra_rf_keepout_") as tmp:
        tmp_hw = Path(tmp) / "hardware"
        shutil.copytree(HARDWARE_DIR, tmp_hw)
        for vkey in vkeys:
            vcfg = manifest["variants"][vkey]
            pcb_copy = tmp_hw / vcfg["folder"] / f"{vcfg['stem']}.kicad_pcb"
            rpt_clean = Path(tmp) / f"clean_{vkey}.rpt"
            try:
                subprocess.run(
                    [
                        KICAD_CLI, "pcb", "drc", "--severity-all", "--exit-code-violations",
                        "-o", str(rpt_clean), str(pcb_copy),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except subprocess.CalledProcessError:
                errors.append(f"[{vkey}] Clean board failed strict DRC in $TMPDIR")
                continue
            txt = rpt_clean.read_text(encoding="utf-8")
            if "** Found 0 DRC violations **" not in txt or "** Found 0 unconnected pads **" not in txt:
                errors.append(f"[{vkey}] Clean board DRC report did not confirm 0 violations / 0 unconnected pads")

            # Inject rogue F.Cu + B.Cu tracks inside the loop keepout and confirm KiCad flags both
            board = pcbnew.LoadBoard(str(pcb_copy))
            loop = board.FindFootprintByReference("AE301")
            if loop is None:
                errors.append(f"[{vkey}] Missing AE301 for keepout-proof")
                continue
            loop_x = pcbnew.ToMM(loop.GetPosition().x)
            loop_y = pcbnew.ToMM(loop.GetPosition().y)
            for layer, netname, y_off in ((pcbnew.F_Cu, "I2C_SCL", -0.5), (pcbnew.B_Cu, "ADC_SPARE", 1.5)):
                tr = pcbnew.PCB_TRACK(board)
                tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(loop_x - 4.0), pcbnew.FromMM(loop_y + y_off)))
                tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(loop_x + 4.0), pcbnew.FromMM(loop_y + y_off)))
                tr.SetWidth(pcbnew.FromMM(0.2))
                tr.SetLayer(layer)
                tr.SetNet(board.FindNet(netname))
                board.Add(tr)
            _save_board_preserving_pro(pcbnew, pcb_copy, board)

            rpt_adv = Path(tmp) / f"adv_{vkey}.rpt"
            adv_proc = subprocess.run(
                [
                    KICAD_CLI, "pcb", "drc", "--severity-all", "--exit-code-violations",
                    "-o", str(rpt_adv), str(pcb_copy),
                ],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if adv_proc.returncode == 0:
                errors.append(f"[{vkey}] Adversarial DRC unexpectedly exited 0 with rogue keepout tracks")
            adv_txt = rpt_adv.read_text(encoding="utf-8")
            if "loop_keepout_fcu_no_rogue_tracks" not in adv_txt:
                errors.append(f"[{vkey}] Adversarial F.Cu rogue track inside loop keepout was NOT caught")
            if not re.search(r"\[items_not_allowed\].*?ADC_SPARE.*?B\.Cu", adv_txt, re.S):
                errors.append(f"[{vkey}] Adversarial B.Cu rogue track inside loop keepout was NOT caught")

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    print(
        f"KEEPOUT-PROOF PASS: {', '.join(vkeys)} have 0 DRC violations and catch synthetic rogue tracks on both F.Cu and B.Cu."
    )
    return 0


SPICE_DECK = """\
* Dogtra 1900S shared RF/TX/envelope regression SPICE deck
* Covers: 5th-order TX LPF + 1 nF C0G DC block + R201=100R + TX_EN sequencing,
*         and 2-stage 3.3 V Q402+Q401 envelope across A (455 kHz) & B (27.195 MHz, C804=1nF C0G) + Zin stability.
.model Q3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=200 NE=1.259 ISE=6.734f
+ IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085
+ VJC=.75 FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4
+ VTF=4 XTF=2 RB=10)
.model Q3904_HI NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=300 NE=1.259 ISE=6.734f
+ IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085
+ VJC=.75 FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4
+ VTF=4 XTF=2 RB=10)
.model DBAT54 D(IS=9.7e-8 N=1.01 RS=2.0 CJO=10p VJ=0.39 M=0.36 BV=30 IBV=100u TT=5n)
.model DESD D(IS=1e-12 N=1.05 RS=1.5)
.model SWON SW(Ron=6 Roff=10Meg Vt=1.65 Vh=0.05)
.model SW3157_SH SW(Ron=8 Roff=10Meg Vt=1.65 Vh=0.05)

Vcc vcc 0 DC 3.3
Vcc_lo vcc_lo 0 DC 3.0

* 1a. 5th-order TX LPF + U301 + C311 (1 nF C0G) with R201=100R (Si5351 50R + U202 6R + R201 100R + U203 6R = 162R)
Vtx tx_src 0 PULSE(0 3.3 0 1n 1n 18.3857n 36.7715n)
Rtx_s tx_src tx_sw 162
C312 tx_sw 0 100p
L303 tx_sw lpf1 330n
Rl303 lpf1 lpf1b 1.61
Cp303 tx_sw lpf1b 0.75p
C313 lpf1b 0 220p
L304 lpf1b lpf2 330n
Rl304 lpf2 tx_rf 1.61
Cp304 lpf1b tx_rf 0.75p
C314 tx_rf 0 100p
Ru301 tx_rf ant_sw 6
C311 ant_sw ant 1n
Lloop ant lr 53.5n
Rloop lr 0 0.35
Ctune ant 0 640.0p

* 1b. 50 ohm S21 AC test of LPF (TDK MLJ1608WR33JT000 typ Q=35 @ 25 MHz, SRF=320 MHz -> Rs=1.61R, Cp=0.75p)
Vac ac_in 0 DC 0 AC 1
Rac_s ac_in ac1 50
Ca1 ac1 0 100p
La1 ac1 ac2 330n
Rla1 ac2 ac2b 1.61
Cpa1 ac1 ac2b 0.75p
Ca2 ac2b 0 220p
La2 ac2b ac3 330n
Rla2 ac3 ac_out 1.61
Cpa2 ac2b ac_out 0.75p
Ca3 ac_out 0 100p
Rac_l ac_out 0 50

* 1c. Sequenced TX_EN 0->1 and 1->0 transient (CLK1/2 disabled low 1 us before TX_EN drops)
Vtx_seq txs 0 PULSE(0 3.3 0 1n 1n 18.3857n 36.7715n)
Vclk_en clken 0 PWL(0 3.3 2.5u 3.3 2.505u 0 5u 0)
Vtxen2 txen2 0 PWL(0 0 1u 0 1.005u 3.3 3.5u 3.3 3.505u 0 5u 0)
Vrxen2 rxen2 0 PWL(0 3.3 1u 3.3 1.005u 0 3.5u 0 3.505u 3.3 5u 3.3)
Btx_gated txg 0 V = (v(clken) > 1.65) ? v(txs) : 0
Rtxs txg txs_in 156
Su203s txs_in txs_sw txen2 0 SWON
C312s txs_sw 0 100p
L303s txs_sw lpf_s1 330n
Rl303s lpf_s1 lpf_s1b 0.32
C313s lpf_s1b 0 220p
L304s lpf_s1b lpf_s2 330n
Rl304s lpf_s2 txs_rf 0.32
C314s txs_rf 0 100p
Su301s_tx txs_rf ants_sw txen2 0 SWON
Su301s_rx rxs_ant ants_sw rxen2 0 SWON
Su303s_sh rxs_ant 0 txen2 0 SW3157_SH
Clk_trs ants_sw rxs_ant 1.24p
Ds_lo 0 ants_sw DESD
Ds_hi ants_sw vcc DESD
C311s ants_sw ants 1n
Lloops ants lrs 53.5n
Rloops lrs 0 0.35
Ctunes ants 0 640.0p
R301s rxs_ant rxs_in 100
R501s rxs_in 0 100k
C509s rxs_in 0 180p
C510s rxs_in rxs_tank 220p
L501s rxs_tank rxs_l 330n
Rl501s rxs_l 0 1.61
C511s rxs_tank rxs_p16 1n
Rmc16s rxs_p16 0 3.3k
Cmc16s rxs_p16 0 2.2p

* 1d. (#30) T/R switch AC TX-to-RX isolation @ 27.195 MHz: single U301 vs U301 + shunt U303
Vtx_iso tx_iso_s 0 DC 0 AC 1
Clk_iso1 tx_iso_s iso1_ant 1.24p
Coff_iso1 iso1_ant 0 5.2p
R301_iso1 iso1_ant iso1_in 100
R501_iso1 iso1_in 0 100k
C509_iso1 iso1_in 0 180p
C510_iso1 iso1_in iso1_tk 220p
L501_iso1 iso1_tk iso1_l 330n
Rl501_iso1 iso1_l 0 1.61
C511_iso1 iso1_tk iso1_p16 1n
Rmc16_iso1 iso1_p16 0 3.3k
Cmc16_iso1 iso1_p16 0 2.2p

Clk_iso2 tx_iso_s iso2_ant 1.24p
Ru303_iso2 iso2_ant 0 8
Cu303_iso2 iso2_ant 0 17.3p
R301_iso2 iso2_ant iso2_in 100
R501_iso2 iso2_in 0 100k
C509_iso2 iso2_in 0 180p
C510_iso2 iso2_in iso2_tk 220p
L501_iso2 iso2_tk iso2_l 330n
Rl501_iso2 iso2_l 0 1.61
C511_iso2 iso2_tk iso2_p16 1n
Rmc16_iso2 iso2_p16 0 3.3k
Cmc16_iso2 iso2_p16 0 2.2p

* 2. 2-stage 3.3 V envelope subcircuit (R411=100k bleed, Q402 EF, R413=150R, Q401 CE, D401 doubler)
.subckt ENV_STAGE env_src adc_env vcc
R411 env_src 0 100k
C403 env_src buf_in 100n
R408 vcc buf_in 20k
R409 buf_in 0 47k
Q402 vcc buf_in buf_e Q3904
R412 buf_e 0 1k
R413 buf_e lna_in 150
Q401 lna_out lna_in lna_e Q3904
R404 vcc lna_out 330
R410 lna_e 0 330
C406 lna_e 0 100n
C404 lna_out env_rf 100n
D401a 0 env_rf DBAT54
D401b env_rf env_raw DBAT54
C401 env_raw 0 1n
R401 env_raw 0 47k
Bamp env_amp 0 V = (3.0*v(env_raw) > 3.3) ? 3.3 : ((3.0*v(env_raw) < 0) ? 0 : 3.0*v(env_raw))
R402 env_amp adc_env 10k
R403 adc_env 0 20k
C402 adc_env 0 10n
.ends

* 2-hot. Worst-case high-beta (BF=300), low-VCC (3.0 V) stability probe (swept at TEMP=70 C)
.subckt ENV_STAGE_HI env_src adc_env vcc
R411 env_src 0 100k
C403 env_src buf_in 100n
R408 vcc buf_in 20k
R409 buf_in 0 47k
Q402 vcc buf_in buf_e Q3904_HI
R412 buf_e 0 1k
R413 buf_e lna_in 150
Q401 lna_out lna_in lna_e Q3904_HI
R404 vcc lna_out 330
R410 lna_e 0 330
C406 lna_e 0 100n
C404 lna_out env_rf 100n
D401a 0 env_rf DBAT54
D401b env_rf env_raw DBAT54
C401 env_raw 0 1n
R401 env_raw 0 47k
Bamp env_amp 0 V = (3.0*v(env_raw) > 3.0) ? 3.0 : ((3.0*v(env_raw) < 0) ? 0 : 3.0*v(env_raw))
R402 env_amp adc_env 10k
R403 adc_env 0 20k
C402 adc_env 0 10n
.ends

* 2a-2b. Variant A (455 kHz, C507=10nF) and Variant B (27.195 MHz, C804=1nF C0G) at 30 mVpk open-circuit
Va va0 0 SIN(0 30m 455k)
Ra va0 va1 1k
C507a va1 va_src 10n
XenvA va_src adc_a vcc ENV_STAGE

Vb vb0 0 SIN(0 30m 27.195Meg)
Rb vb0 vb1 50
C804b vb1 vb_src 1n
XenvB vb_src adc_b vcc ENV_STAGE

* 2c. AC input impedance and stability of ENV_STAGE (nominal & worst-case hot/low-VCC/BF=300)
Izin 0 zin_src DC 0 AC 1
XenvZ zin_src adc_z vcc ENV_STAGE
Izin_hi 0 zin_hi DC 0 AC 1
XenvZ_hi zin_hi adc_zhi vcc_lo ENV_STAGE_HI

.control
ac dec 40 100k 300Meg
let s21 = vdb(ac_out) + 6.0206
meas ac il_27m find s21 at=27.195Meg
meas ac att_81m find s21 at=81.585Meg
meas ac iso_single_db find vdb(iso1_in) at=27.195Meg
meas ac iso_shunt_db find vdb(iso2_in) at=27.195Meg
meas ac iso_shunt_p16_db find vdb(iso2_p16) at=27.195Meg
meas ac zin_455k find vm(zin_src) at=455k
meas ac zin_27m find vm(zin_src) at=27.195Meg
let re_z = real(v(zin_src))
meas ac min_re_zin min re_z from=100k to=300Meg

set temp = 70
ac dec 40 100k 300Meg
let re_zhi = real(v(zin_hi))
meas ac min_re_zin_hot min re_zhi from=100k to=300Meg
set temp = 27

tran 0.5n 8u 5u
meas tran v_antsw_min min v(ant_sw) from=6u to=8u
meas tran v_antsw_max max v(ant_sw) from=6u to=8u
meas tran i_loop_dc avg i(Lloop) from=6u to=8u
meas tran i_loop_pk max i(Lloop) from=6u to=8u

tran 1n 5u 0
meas tran tx_leak_p16 max v(rxs_p16) from=1.5u to=2.5u
meas tran seq_rx_max max v(rxs_p16) from=3.4u to=5u
meas tran seq_ant_min min v(ants_sw) from=0.9u to=5u

tran 2n 150u 0
meas tran env_455k avg v(adc_a) from=120u to=150u
meas tran env_27m avg v(adc_b) from=120u to=150u
.endc
.end
"""

SPICE_DECK_A = """\
* Variant A (a455) 455 kHz superhet SPICE verification
* Covers: AC-coupled FL701 10k||1.8k termination + 0 uA DC pull, JP502+C508 bypass,
*         455 kHz L701=470uH quadrature tank (default & JP706 wide), and audio_superhet LPF.
.model DCLAMP D(IS=1e-15 N=0.02)

.subckt MCP6001_OP inp inn out vdd vss
Evm vmid 0 VALUE = {0.5*(v(vdd)+v(vss))}
G1 vmid int inp inn 1m
Rp1 int vmid 100Meg
Cp1 int vmid 159.15p
Dhi int vdd DCLAMP
Dlo vss int DCLAMP
Bout out_i 0 V = min(v(vdd), max(v(vss), v(int)))
Rout out_i out 25
.ends

Vcc_a vcc_a 0 DC 3.3

* 1. AC-coupled 10k FL701 termination (MIX_OUT: 1.8k || 10k; LIM_IN: 1.8k || 10k || C507+ENV 10.5k)
Vpin3 vpin3 0 DC 2.0
Rmc3 vpin3 mix_z 1.8k
Vdc_p3 mix_z mix_zc 0
C707 mix_zc if_tin 100n
R701 if_tin 0 10k
Izterm 0 mix_z DC 0 AC 1

Vpin5 vpin5 0 DC 1.4
Rmc5 vpin5 lim_z 1.8k
Vdc_p5 lim_z lim_zc 0
C708 lim_zc if_tout 100n
R702 if_tout 0 10k
C507z lim_z env_tap 10n
Renv_z env_tap 0 10.5k
Izlim 0 lim_z DC 0 AC 1

* 2. AC-coupled JP502 + C508=100nF IF bypass between pin 3 (2.0 V) and pin 5 (1.4 V)
Vbyp_s byp_s 0 DC 2.0 AC 1
Rmc3_b byp_s mix_byp 1.8k
C707b mix_byp tin_b 100n
R701b tin_b 0 10k
Rjp502 mix_byp if_byp 0.05
Vdc_byp if_byp if_byp_c 0
C508 if_byp_c lim_byp 100n
Vbyp_dc5 vdc5_b 0 DC 1.4
Rmc5_b lim_byp vdc5_b 1.8k
C708b lim_byp tout_b 100n
R702b tout_b 0 10k

* 3. 455 kHz quadrature tank (L701=470uH Qu=25 -> Rs=53.75R, C_tot=260pF, MC3361B pin-8 Rp=50k)
Iq_def 0 quad_def DC 0 AC 1
L701d quad_def ql_d 470u
Rl701d ql_d 0 53.75
Ctot_d quad_def 0 260p
Rmc8_d quad_def 0 50k
R703d quad_def 0 20k

Iq_wide 0 quad_wide DC 0 AC 1
L701w quad_wide ql_w 470u
Rl701w ql_w 0 53.75
Ctot_w quad_wide 0 260p
Rmc8_w quad_wide 0 50k
R703w quad_wide 0 20k
R704w quad_wide 0 10k

* 4. Full AUDIO_RAW (U501.9 Zo=400R, 2.0 Vdc) -> R506=1k -> AUDIO_FILT (U501.14 mute) -> audio_superhet -> ADC_AUDIO
Vaud_ac aud_raw_ac 0 DC 2.0 AC 1
Rmc9_ac aud_raw_ac aud_p9_ac 400
R506_ac aud_p9_ac aud_filt_ac 1k
Rmute_off aud_filt_ac 0 10Meg
C601a aud_filt_ac aud_ac_n 100n
R601a aud_ac_n aud_bias_a 10k
R602a vcc_a aud_bias_a 20k
R603a aud_bias_a 0 10k
C602a aud_bias_a 0 10n
Xu601a aud_bias_a adc_aud_a adc_aud_a vcc_a 0 MCP6001_OP

* Muted path check (RX_MUTE LOW -> U501.12=0.30 V -> U501.14 Ron=10R to GND)
Rmc9_m aud_raw_ac aud_p9_m 400
R506_m aud_p9_m aud_filt_m 1k
Rmute_on aud_filt_m 0 10
C601m aud_filt_m aud_m_n 100n
R601m aud_m_n aud_bias_m 10k
R602m vcc_a aud_bias_m 20k
R603m aud_bias_m 0 10k
C602m aud_bias_m 0 10n
Xu601m aud_bias_m adc_aud_m adc_aud_m vcc_a 0 MCP6001_OP

Vaud_tr aud_raw_tr 0 SIN(2.0 1.65 1k)
Rmc9_tr aud_raw_tr aud_p9_tr 400
R506_tr aud_p9_tr aud_filt_tr 1k
Rmute_tr aud_filt_tr 0 10Meg
C601t aud_filt_tr aud_tr_n 100n
R601t aud_tr_n aud_bias_t 10k
R602t vcc_a aud_bias_t 20k
R603t aud_bias_t 0 10k
C602t aud_bias_t 0 10n
Xu601t aud_bias_t adc_aud_t adc_aud_t vcc_a 0 MCP6001_OP

* 5. (#21) External LO_RX 3rd-order LC Pi LPF + AC coupling (R508=330R, C512=100p, L502=330n, C513=100p, R509=330R, C505=1n -> U501.1)
Vlo_ac lo_src 0 DC 1.65 AC 2.1008
Rsi_lo lo_src lo_rx_n 50
R508_lo lo_rx_n lo_lpf1_n 330
C512_lo lo_lpf1_n 0 100p
L502_lo lo_lpf1_n lo_l502_n 330n
Rl502_lo lo_l502_n lo_att_n 1.61
Cp502_lo lo_lpf1_n lo_att_n 0.75p
C513_lo lo_att_n 0 100p
R509_lo lo_att_n 0 330
Vdc_lo lo_att_n lo_att_c 0
C505_lo lo_att_c mc_osc1_n 1n
Vpin1_dc pin1_bias 0 DC 1.4
Rpin1_lo mc_osc1_n pin1_bias 1.5k
Cpin1_lo mc_osc1_n 0 5p

* 5b. Transient square-wave LO_RX probe for settled Vrms and Si5351 CLK0 RMS current
Vlo_tr lo_tr_s 0 PULSE(0 3.3 0 1n 1n 17.698n 37.397n)
Vlo_im lo_tr_s lo_tr_m 0
Rsi_tr lo_tr_m lo_tr_rx 50
R508_tr lo_tr_rx lo_tr_1 330
C512_tr lo_tr_1 0 100p
L502_tr lo_tr_1 lo_tr_l 330n
Rl502_tr lo_tr_l lo_tr_2 1.61
Cp502_tr lo_tr_1 lo_tr_2 0.75p
C513_tr lo_tr_2 0 100p
R509_tr lo_tr_2 0 330
C505_tr lo_tr_2 lo_tr_p1 1n
Rpin1_tr lo_tr_p1 pin1_bias 1.5k
Cpin1_tr lo_tr_p1 0 5p

* 6. (#14) Variant A 27.195 MHz C-tap preselector + pin-16 DC block (R501=100k, C509=180p, C510=220p, L501=330n, C511=1n C0G)
Vrf_a rfa_src 0 DC 0 AC 2
Rport_a rfa_src rfa_ant 50
C311_a rfa_ant rfa_sw 1n
Ru301_a rfa_sw rfa_rxant 7
Cu301_a rfa_rxant 0 17.3p
Cu303_a rfa_rxant 0 5.2p
R301_a rfa_rxant rfa_rxin 100
R501_a rfa_rxin 0 100k
C509_a rfa_rxin 0 180p
C510_a rfa_rxin rfa_tank 220p
L501_a rfa_tank rfa_l 330n
Rl501_a rfa_l 0 1.61
Cp501_a rfa_tank 0 0.75p
Cstray_a rfa_tank 0 3p
Vdc_p16 rfa_tank rfa_tankc 0
C511_a rfa_tankc rfa_p16 1n
Vpin16_dc pin16_bias 0 DC 1.4
Rpin16_a rfa_p16 pin16_bias 3.3k
Cpin16_a rfa_p16 0 2.2p

* 6b. Worst-case MLJ1608WR33JT000 Q_min=15 @ 25 MHz (Rs=3.76R) corners for #14 preselector & #21 LO Pi LPF
Rsi_loq lo_src lo_rx_q 50
R508_loq lo_rx_q lo_lpf1_q 330
C512_loq lo_lpf1_q 0 100p
L502_loq lo_lpf1_q lo_l502_q 330n
Rl502_loq lo_l502_q lo_att_q 3.76
Cp502_loq lo_lpf1_q lo_att_q 0.75p
C513_loq lo_att_q 0 100p
R509_loq lo_att_q 0 330
C505_loq lo_att_q mc_osc1_q 1n
Rpin1_loq mc_osc1_q pin1_bias 1.5k
Cpin1_loq mc_osc1_q 0 5p

Rport_aq rfa_src rfa_antq 50
C311_aq rfa_antq rfa_swq 1n
Ru301_aq rfa_swq rfa_rxantq 7
Cu301_aq rfa_rxantq 0 17.3p
Cu303_aq rfa_rxantq 0 5.2p
R301_aq rfa_rxantq rfa_rxinq 100
R501_aq rfa_rxinq 0 100k
C509_aq rfa_rxinq 0 180p
C510_aq rfa_rxinq rfa_tankq 220p
L501_aq rfa_tankq rfa_lq 330n
Rl501_aq rfa_lq 0 3.76
Cp501_aq rfa_tankq 0 0.75p
Cstray_aq rfa_tankq 0 3p
C511_aq rfa_tankq rfa_p16q 1n
Rpin16_aq rfa_p16q pin16_bias 3.3k
Cpin16_aq rfa_p16q 0 2.2p

.control
op
let idc_p3 = abs(i(vdc_p3))
let idc_p5 = abs(i(vdc_p5))
let idc_byp = abs(i(vdc_byp))
let idc_lo = abs(i(vdc_lo))
let idc_p16 = abs(i(vdc_p16))
print idc_p3
print idc_p5
print idc_byp
print idc_lo
print idc_p16

ac lin 3501 300k 650k
meas ac z_term_455k find vm(mix_z) at=455k
meas ac z_lim_455k find vm(lim_z) at=455k
let byp_il = vdb(mix_byp) - vdb(lim_byp)
meas ac byp_il_455k find byp_il at=455k
meas ac zpk_def max vm(quad_def) from=300k to=650k
meas ac f0_def max_at vm(quad_def) from=300k to=650k
let z3_def = zpk_def / sqrt(2)
meas ac flo_def when vm(quad_def)=z3_def rise=1
meas ac fhi_def when vm(quad_def)=z3_def fall=1
meas ac zpk_wide max vm(quad_wide) from=300k to=650k
meas ac f0_wide max_at vm(quad_wide) from=300k to=650k
let z3_wide = zpk_wide / sqrt(2)
meas ac flo_wide when vm(quad_wide)=z3_wide rise=1
meas ac fhi_wide when vm(quad_wide)=z3_wide fall=1

ac dec 200 10 100k
meas ac aud_pk_db max vdb(adc_aud_a) from=50 to=5k
let aud_3db = aud_pk_db - 3.0103
meas ac aud_hpf_hz when vdb(adc_aud_a)=aud_3db rise=1
meas ac aud_lpf_hz when vdb(adc_aud_a)=aud_3db fall=1
let mute_att = vdb(adc_aud_a) - vdb(adc_aud_m)
meas ac mute_att_1k find mute_att at=1k

ac dec 200 100k 200Meg
meas ac lo_osc1_pk find vm(mc_osc1_n) at=26.74Meg
meas ac lo_h1_db find vdb(mc_osc1_n) at=26.74Meg
meas ac lo_h3_db find vdb(mc_osc1_n) at=80.22Meg
meas ac lo_h5_db find vdb(mc_osc1_n) at=133.7Meg
meas ac prea_pk_db max vdb(rfa_p16) from=15Meg to=40Meg
meas ac prea_f0_hz max_at vdb(rfa_p16) from=15Meg to=40Meg
let prea_3db = prea_pk_db - 3.0103
meas ac prea_flo_hz when vdb(rfa_p16)=prea_3db rise=1
meas ac prea_fhi_hz when vdb(rfa_p16)=prea_3db fall=1
meas ac prea_27m_db find vdb(rfa_p16) at=27.195Meg
meas ac prea_455k_db find vdb(rfa_p16) at=455k
meas ac prea_1m_db find vdb(rfa_p16) at=1Meg
meas ac prea_81m_db find vdb(rfa_p16) at=81.585Meg
meas ac loq_osc1_pk find vm(mc_osc1_q) at=26.74Meg
meas ac loq_h1_db find vdb(mc_osc1_q) at=26.74Meg
meas ac loq_h3_db find vdb(mc_osc1_q) at=80.22Meg
meas ac loq_h5_db find vdb(mc_osc1_q) at=133.7Meg
meas ac preaq_pk_db max vdb(rfa_p16q) from=15Meg to=40Meg
meas ac preaq_f0_hz max_at vdb(rfa_p16q) from=15Meg to=40Meg
meas ac preaq_27m_db find vdb(rfa_p16q) at=27.195Meg
meas ac preaq_455k_db find vdb(rfa_p16q) at=455k
meas ac preaq_1m_db find vdb(rfa_p16q) at=1Meg
meas ac preaq_81m_db find vdb(rfa_p16q) at=81.585Meg

tran 0.2n 12u 10u
let lo_ac_w = v(lo_tr_p1) - 1.4
meas tran lo_tr_rms rms lo_ac_w from=10.5u to=12u
meas tran lo_clk0_rms rms i(Vlo_im) from=10.5u to=12u

alter @vlo_tr[pulse] = [ 0 0 0 1n 1n 1n 1 ]
tran 20u 10m 6m
meas tran aud_dc avg v(adc_aud_t) from=6m to=10m
meas tran aud_min min v(adc_aud_t) from=6m to=10m
meas tran aud_max max v(adc_aud_t) from=6m to=10m
.endc
.end
"""

SPICE_DECK_B = """\
* Variant B (biq) Quadrature I/Q SDR SPICE verification
* Covers: 27.195 MHz LC preselector + Q801 buffer + reverse LO isolation,
*         TLV9062 10 MHz GBW diff-to-ADC channel, and full 27.195/27.190 MHz I/Q mixer + clamp.
.model Q3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=200 NE=1.259 ISE=6.734f
+ IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085
+ VJC=.75 FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4
+ VTF=4 XTF=2 RB=10)
.model DCLAMP D(IS=1e-15 N=0.02)
.model SW3157_HI SW(Ron=8 Roff=10Meg Vt=1.65 Vh=0.05)
.model SW3157_LO SW(Ron=10Meg Roff=8 Vt=1.65 Vh=0.05)

.subckt TLV9062_OP inp inn out vdd vss
Evm vmid 0 VALUE = {0.5*(v(vdd)+v(vss))}
G1 vmid int inp inn 1m
Rp1 int vmid 100Meg
Cp1 int vmid 15.9155p
Dhi int vdd DCLAMP
Dlo vss int DCLAMP
Bout out_i 0 V = min(v(vdd), max(v(vss), v(int)))
Rout out_i out 20
.ends

.subckt IQ_BB_CH mix_p mix_n vref vdd adc_out op_out
Cac_p mix_p ac_p 1u
R_in_p ac_p inp 1k
R_fb_p inp vref 100k
C_fb_p inp vref 100p
Cac_n mix_n ac_n 1u
R_in_n ac_n inn 1k
R_fb_n inn op_out 100k
C_fb_n inn op_out 100p
Xop inp inn op_out vdd 0 TLV9062_OP
Rdiv1 op_out adc_out 10k
Rdiv2 adc_out 0 20k
Cadc adc_out 0 1n
.ends

Vcc_rf vcc_rf 0 DC 3.3
Vcc_a  vcc_a  0 DC 3.3
Vvref  vref   0 DC 1.65

* 1a. Forward AC sweep: 27.195 MHz LC preselector (L801=330nH Q=35, C801=100pF+4pF, C804+ENV tap) + loaded Q801
Vrf_ac rf_port 0 DC 0 AC 2
Rport rf_port rx_ant_ac 50
R301a rx_ant_ac rx_in_ac 100
L801a rx_in_ac l801_n 330n
Rl801a l801_n 0 1.61
C801a rx_in_ac 0 104p
C804a rx_in_ac env_ac_n 1n
Renv_ac env_ac_n 0 650
C802a rx_in_ac buf_in_ac 47p
R801a vcc_rf buf_in_ac 20k
R802a buf_in_ac 0 10k
Q801a buf_out_ac buf_in_ac buf_e_ac Q3904
R803a vcc_rf buf_out_ac 330
R804a buf_e_ac 0 100
C805a buf_out_ac rf_mix_ac 10n
R805a rf_mix_ac vref 10k
Rmix_ld_ac rf_mix_ac vref 169

* Unloaded Q801 reference probe (driven from separate VCVS copy of rx_in_ac so rx_in_ac is not double-loaded)
E_rx_copy rx_in_u 0 rx_in_ac 0 1.0
C802u rx_in_u buf_in_u 47p
R801u vcc_rf buf_in_u 20k
R802u buf_in_u 0 10k
Q801u buf_out_u buf_in_u buf_e_u Q3904
R803u vcc_rf buf_out_u 330
R804u buf_e_u 0 100
C805u buf_out_u rf_mix_u 10n
R805u rf_mix_u vref 10k

* 1b. Reverse LO isolation sweep: AC 1 V at RF_MIX back through Q801 to RX_IN
Vlo_leak rf_mix_rev 0 DC 1.65 AC 1
C805r buf_out_rev rf_mix_rev 10n
R803r vcc_rf buf_out_rev 330
Q801r buf_out_rev buf_in_rev buf_e_rev Q3904
R804r buf_e_rev 0 100
R801r vcc_rf buf_in_rev 20k
R802r buf_in_rev 0 10k
C802r rx_in_rev buf_in_rev 47p
L801r rx_in_rev l801_rn 330n
Rl801r l801_rn 0 1.61
C801r rx_in_rev 0 104p
C804r rx_in_rev env_rev_n 1n
Renv_rev env_rev_n 0 650
R301r rx_in_rev rx_ant_rev 100
Rport_r rx_ant_rev 0 50

* 2. U804 (TLV9062 10 MHz GBW) baseband diff-to-ADC AC sweep (10 Hz..500 kHz):
*    (a) ideal 0-ohm baseband drive, and (b) mixer-loaded source (~1000R effective 50%-duty + 10nF C810/C811)
Vbb_p bb_p 0 DC 1.65 AC 0.5
Vbb_n bb_n 0 DC 1.65 AC -0.5
Xbb_ac bb_p bb_n vref vcc_a adc_bb_ac op_bb_ac IQ_BB_CH

Rmix_sp bb_p bb_lp 1k
C810_ac bb_lp 0 10n
Rmix_sn bb_n bb_ln 1k
C811_ac bb_ln 0 10n
Xbb_e2e bb_lp bb_ln vref vcc_a adc_e2e_ac op_e2e_ac IQ_BB_CH

* 3. Full transient: 27.195 MHz RF + 27.190 MHz 0/90 deg commutating mixer -> U804 -> ADC_AUDIO & ADC_Q
Vlo_i lo_i 0 PULSE(0 3.3 0 0.4n 0.4n 17.98912n 36.77823n)
Vlo_q lo_q 0 PULSE(0 3.3 9.19456n 0.4n 0.4n 17.98912n 36.77823n)

.subckt IQ_RX_CHAIN rf_gen lo_i lo_q vcc_rf vcc_a vref adc_i adc_q r_att=1e8
Rport rf_gen rx_ant 50
R301 rx_ant rx_in 100
L801 rx_in l801_n 330n
Rl801 l801_n 0 1.61
C801 rx_in 0 104p
C804 rx_in env_ld 1n
Renv env_ld 0 650
C802 rx_in buf_in 47p
R801 vcc_rf buf_in 20k
R802 buf_in 0 10k
Q801 buf_out buf_in buf_e Q3904
R803 vcc_rf buf_out 330
R804 buf_e 0 100
C805 buf_out rf_mix 10n
R805 rf_mix vref 10k
R806 rf_mix mix_i_rf 330
Su802_p mix_i_rf mix_ip lo_i 0 SW3157_LO
Su802_n mix_i_rf mix_in lo_i 0 SW3157_HI
C810 mix_ip 0 10n
C811 mix_in 0 10n
Ratt_i mix_ip mix_in {r_att}
R807 rf_mix mix_q_rf 330
Su803_p mix_q_rf mix_qp lo_q 0 SW3157_LO
Su803_n mix_q_rf mix_qn lo_q 0 SW3157_HI
C812 mix_qp 0 10n
C813 mix_qn 0 10n
Ratt_q mix_qp mix_qn {r_att}
Xbbi mix_ip mix_in vref vcc_a adc_i op_i IQ_BB_CH
Xbbq mix_qp mix_qn vref vcc_a adc_q op_q IQ_BB_CH
.ends

Vrf_nom rf_nom 0 SIN(0 10m 27.195Meg)
Xrx_nom rf_nom lo_i lo_q vcc_rf vcc_a vref adc_i_nom adc_q_nom IQ_RX_CHAIN r_att=100Meg
Xrx_att rf_nom lo_i lo_q vcc_rf vcc_a vref adc_i_att adc_q_att IQ_RX_CHAIN r_att=150

Vrf_ovd rf_ovd 0 SIN(0 100m 27.195Meg)
Xrx_ovd rf_ovd lo_i lo_q vcc_rf vcc_a vref adc_i_ovd adc_q_ovd IQ_RX_CHAIN r_att=100Meg

.control
ac lin 2000 1Meg 100Meg
meas ac pre_pk_db max vdb(rx_in_ac) from=15Meg to=40Meg
meas ac pre_f0_hz max_at vdb(rx_in_ac) from=15Meg to=40Meg
let pre_3db = pre_pk_db - 3.0103
meas ac pre_flo_hz when vdb(rx_in_ac)=pre_3db rise=1
meas ac pre_fhi_hz when vdb(rx_in_ac)=pre_3db fall=1
meas ac pre_1m_db find vdb(rx_in_ac) at=1Meg
meas ac pre_27m_db find vdb(rx_in_ac) at=27.195Meg
meas ac pre_81m_db find vdb(rx_in_ac) at=81.585Meg
let q801_av_db = vdb(rf_mix_ac) - vdb(rx_in_ac)
meas ac q801_fwd_27m find q801_av_db at=27.195Meg
let q801_u_db = vdb(rf_mix_u) - vdb(rx_in_ac)
meas ac q801_unld_27m find q801_u_db at=27.195Meg
meas ac rf_fwd_tot_27m find vdb(rf_mix_ac) at=27.195Meg
meas ac rev_rx_27m find vdb(rx_in_rev) at=27.195Meg

ac dec 400 10 500k
meas ac bb_op_mid max vdb(op_bb_ac) from=500 to=5k
let bb_op_3db = bb_op_mid - 3.0103
meas ac bb_op_lpf_hz when vdb(op_bb_ac)=bb_op_3db fall=1
meas ac bb_adc_mid max vdb(adc_bb_ac) from=500 to=5k
let bb_3db = bb_adc_mid - 3.0103
meas ac bb_hpf_hz when vdb(adc_bb_ac)=bb_3db rise=1
meas ac bb_lpf_hz when vdb(adc_bb_ac)=bb_3db fall=1
meas ac bb_41k7_db find vdb(adc_bb_ac) at=41.7k
meas ac bb_83k3_db find vdb(adc_bb_ac) at=83.3k
meas ac e2e_mid max vdb(adc_e2e_ac) from=500 to=5k
let e2e_3db = e2e_mid - 3.0103
let e2e_6db = e2e_mid - 6.0206
meas ac e2e_lpf_3db_hz when vdb(adc_e2e_ac)=e2e_3db fall=1
meas ac e2e_lpf_6db_hz when vdb(adc_e2e_ac)=e2e_6db fall=1
meas ac e2e_41k7_db find vdb(adc_e2e_ac) at=41.7k
meas ac e2e_83k3_db find vdb(adc_e2e_ac) at=83.3k

tran 2n 450u 100u
meas tran i_dc avg v(adc_i_nom) from=250u to=450u
meas tran q_dc avg v(adc_q_nom) from=250u to=450u
meas tran i_pp pp v(adc_i_nom) from=250u to=450u
meas tran q_pp pp v(adc_q_nom) from=250u to=450u
meas tran t_i_r1 when v(adc_i_nom)=1.10 rise=1 td=110u
meas tran t_i_r2 when v(adc_i_nom)=1.10 rise=2 td=110u
meas tran t_q_r1 when v(adc_q_nom)=1.10 rise=1 td=110u
meas tran t_q_r2 when v(adc_q_nom)=1.10 rise=2 td=110u
meas tran i_att_pp pp v(adc_i_att) from=250u to=450u
meas tran q_att_pp pp v(adc_q_att) from=250u to=450u
meas tran ovd_i_min min v(adc_i_ovd) from=250u to=450u
meas tran ovd_i_max max v(adc_i_ovd) from=250u to=450u
meas tran ovd_q_min min v(adc_q_ovd) from=250u to=450u
meas tran ovd_q_max max v(adc_q_ovd) from=250u to=450u
.endc
.end
"""

SPICE_DECK_BIQ_CLK = """\
* Variant B (#21) 108.78 MHz LO_RX digital clock integrity (Si5351A 50R + 38.8mm 60R microstrip -> U801 13 pF)
Vclk_biq clk_b_s 0 PULSE(0 3.3 0 1n 1n 3.596n 9.1929n)
Rsi_biq clk_b_s clk_b_tx 50
Tline_biq clk_b_tx 0 clk_b_rx 0 Z0=60 TD=0.25n
Cu801_biq clk_b_rx 0 13p

.control
tran 0.05n 100n 50n
meas tran vb_clk_min min v(clk_b_rx) from=60n to=100n
meas tran vb_clk_max max v(clk_b_rx) from=60n to=100n
meas tran vb_clk_tr trig v(clk_b_rx) val=0.8 rise=2 targ v(clk_b_rx) val=2.0 rise=2
.endc
.end
"""


def _run_ngspice_deck(tmp_dir: Path, name: str, deck_text: str, keys: tuple[str, ...]) -> dict[str, float]:
    deck = tmp_dir / f"{name}.cir"
    deck.write_text(deck_text, encoding="utf-8")
    proc = subprocess.run([NGSPICE_BIN, "-b", str(deck)], capture_output=True, text=True, check=True)
    out = proc.stdout + proc.stderr
    vals: dict[str, float] = {}
    for key in keys:
        m = re.search(rf"^{key}\s*=\s*([-+0-9.eE]+)", out, re.M)
        if not m:
            raise RuntimeError(f"[{name}] missing ngspice measurement '{key}'")
        vals[key] = float(m.group(1))
    return vals


def _run_all_spice() -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
    shared_keys = (
        "il_27m", "att_81m", "iso_single_db", "iso_shunt_db", "iso_shunt_p16_db",
        "zin_455k", "zin_27m", "min_re_zin", "min_re_zin_hot",
        "v_antsw_min", "v_antsw_max", "i_loop_dc", "i_loop_pk",
        "tx_leak_p16", "seq_rx_max", "seq_ant_min", "env_455k", "env_27m",
    )
    a_keys = (
        "idc_p3", "idc_p5", "idc_byp", "idc_lo", "idc_p16",
        "z_term_455k", "z_lim_455k", "byp_il_455k",
        "f0_def", "flo_def", "fhi_def", "f0_wide", "flo_wide", "fhi_wide",
        "aud_hpf_hz", "aud_lpf_hz", "mute_att_1k",
        "lo_osc1_pk", "lo_h1_db", "lo_h3_db", "lo_h5_db", "lo_tr_rms", "lo_clk0_rms",
        "prea_pk_db", "prea_f0_hz", "prea_flo_hz", "prea_fhi_hz",
        "prea_27m_db", "prea_455k_db", "prea_1m_db", "prea_81m_db",
        "loq_osc1_pk", "loq_h1_db", "loq_h3_db", "loq_h5_db",
        "preaq_pk_db", "preaq_f0_hz", "preaq_27m_db", "preaq_455k_db", "preaq_1m_db", "preaq_81m_db",
        "aud_dc", "aud_min", "aud_max",
    )
    b_keys = (
        "pre_pk_db", "pre_f0_hz", "pre_flo_hz", "pre_fhi_hz", "pre_1m_db", "pre_27m_db", "pre_81m_db",
        "q801_fwd_27m", "q801_unld_27m", "rf_fwd_tot_27m", "rev_rx_27m",
        "bb_op_mid", "bb_op_lpf_hz", "bb_adc_mid", "bb_hpf_hz", "bb_lpf_hz", "bb_41k7_db", "bb_83k3_db",
        "e2e_mid", "e2e_lpf_3db_hz", "e2e_lpf_6db_hz", "e2e_41k7_db", "e2e_83k3_db",
        "i_dc", "q_dc", "i_pp", "q_pp", "t_i_r1", "t_i_r2", "t_q_r1", "t_q_r2",
        "i_att_pp", "q_att_pp", "ovd_i_min", "ovd_i_max", "ovd_q_min", "ovd_q_max",
    )
    b_clk_keys = ("vb_clk_min", "vb_clk_max", "vb_clk_tr")
    with tempfile.TemporaryDirectory(prefix="dogtra_rf_spice_") as tmp:
        tdir = Path(tmp)
        vals = _run_ngspice_deck(tdir, "shared", SPICE_DECK, shared_keys)
        va = _run_ngspice_deck(tdir, "variant_a", SPICE_DECK_A, a_keys)
        vb = _run_ngspice_deck(tdir, "variant_b", SPICE_DECK_B, b_keys)
        vb.update(_run_ngspice_deck(tdir, "variant_b_clk", SPICE_DECK_BIQ_CLK, b_clk_keys))
    return vals, va, vb


def _ac_peak_db(deck: str) -> tuple[float, float]:
    with tempfile.TemporaryDirectory(prefix="dogtra_rail_") as tmp:
        path = Path(tmp) / "rail.cir"
        path.write_text(deck, encoding="utf-8")
        proc = subprocess.run([NGSPICE_BIN, "-b", str(path)], capture_output=True, text=True, check=True)
    rows: list[tuple[float, float]] = []
    for line in (proc.stdout + proc.stderr).splitlines():
        match = re.match(r"\s*\d+\s+([0-9.eE+-]+)\s+([0-9.eE+-]+)", line)
        if match:
            rows.append((float(match.group(1)), float(match.group(2))))
    if not rows:
        raise RuntimeError("rail-filter ngspice deck produced no AC samples")
    freq, gain = max(rows, key=lambda item: item[1])
    return gain, freq


def _ac_gain_db(deck: str, freq_hz: float) -> float:
    with tempfile.TemporaryDirectory(prefix="dogtra_rail_") as tmp:
        path = Path(tmp) / "rail.cir"
        path.write_text(deck, encoding="utf-8")
        proc = subprocess.run([NGSPICE_BIN, "-b", str(path)], capture_output=True, text=True, check=True)
    rows: list[tuple[float, float]] = []
    for line in (proc.stdout + proc.stderr).splitlines():
        match = re.match(r"\s*\d+\s+([0-9.eE+-]+)\s+([0-9.eE+-]+)", line)
        if match:
            rows.append((float(match.group(1)), float(match.group(2))))
    if not rows:
        raise RuntimeError("rail-filter ngspice deck produced no AC samples")
    return min(rows, key=lambda item: abs(item[0] - freq_hz))[1]


def _check_rail_filters() -> tuple[list[str], dict[str, float]]:
    """Check +3V3_RF and +3V3_A RC transfer peaking and 10 kHz attenuation."""
    rf_wc = """
Vin in 0 AC 1
R1 in out 1.01
C1 out 0 6u
C2 out 0 16u
Rload out 0 41
.ac dec 80 100 1e6
.print ac vdb(out)
.end
"""
    analog_wc = """
Vin in 0 AC 1
R1 in out 10
C1 out 0 6u
Rload out 0 1236
.ac dec 80 100 1e6
.print ac vdb(out)
.end
"""
    rf_db, rf_hz = _ac_peak_db(rf_wc)
    a_db, a_hz = _ac_peak_db(analog_wc)
    rf_10k = _ac_gain_db(rf_wc, 1.0e4)
    a_10k = _ac_gain_db(analog_wc, 1.0e4)
    errors: list[str] = []
    if rf_db > 0.2:
        errors.append(f"+3V3_RF rail filter peaks {rf_db:+.2f} dB at {rf_hz:.0f} Hz (> +0.2 dB)")
    if a_db > 0.2:
        errors.append(f"+3V3_A rail filter peaks {a_db:+.2f} dB at {a_hz:.0f} Hz (> +0.2 dB)")
    if rf_10k > -4.0:
        errors.append(f"+3V3_RF rail filter attenuation at 10 kHz is {rf_10k:+.2f} dB (need <= -4.0 dB)")
    if a_10k > -10.0:
        errors.append(f"+3V3_A rail filter attenuation at 10 kHz is {a_10k:+.2f} dB (need <= -10.0 dB)")
    return errors, {"rf_wc_db": rf_db, "a_wc_db": a_db, "rf_10k_db": rf_10k, "a_10k_db": a_10k}


def cmd_spice(
    precomputed: tuple[dict[str, float], dict[str, float], dict[str, float]] | None = None,
) -> int:
    if shutil.which(NGSPICE_BIN) is None:
        print("FAIL: ngspice not found on PATH", file=sys.stderr)
        return 1
    try:
        vals, va, vb = precomputed if precomputed is not None else _run_all_spice()
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []
    if vals["il_27m"] < -1.0:
        errors.append(f"TX LPF insertion loss at 27.195 MHz too high: {vals['il_27m']:.2f} dB")
    if vals["att_81m"] > -40.0:
        errors.append(f"TX LPF 3rd-harmonic attenuation too weak: {vals['att_81m']:.2f} dB")
    if vals["v_antsw_min"] < 0.0 or vals["v_antsw_max"] > 3.35:
        errors.append(f"U301 ANT_SW swing [{vals['v_antsw_min']:.3f}, {vals['v_antsw_max']:.3f}] V exceeds [0, 3.35] V")
    if abs(vals["i_loop_dc"]) > 5e-3:
        errors.append(f"Loop DC current non-zero: {vals['i_loop_dc'] * 1e3:.2f} mA")
    if vals["i_loop_pk"] < 0.08:
        errors.append(f"TX loop peak RF current too low: {vals['i_loop_pk'] * 1e3:.1f} mA")
    iso_gain_db = vals["iso_single_db"] - vals["iso_shunt_db"]
    if vals["iso_shunt_db"] > -50.0 or vals["iso_shunt_p16_db"] > -48.0 or iso_gain_db < 30.0:
        errors.append(
            f"U301+U303 shunt TX-to-RX isolation too weak: RX_IN={vals['iso_shunt_db']:.1f} dB, "
            f"U501.16={vals['iso_shunt_p16_db']:.1f} dB (delta={iso_gain_db:.1f} dB vs single U301)"
        )
    if vals["tx_leak_p16"] >= 0.020:
        errors.append(f"TX-mode leakage at U501.16 too high: {vals['tx_leak_p16']*1e3:.2f} mVpk (>= 20 mVpk)")
    if vals["seq_rx_max"] >= 1.414:
        errors.append(f"Sequenced TX_EN 1->0 U501.16 spike {vals['seq_rx_max']:.3f} V exceeds MC3361 1.414 Vpk abs max")
    if vals["seq_ant_min"] < -0.30:
        errors.append(f"TX_EN 0->1 ANT_SW undershoot {vals['seq_ant_min']:.3f} V forward-biases U301 ESD clamp")
    if vals["min_re_zin"] <= 0.0 or vals["min_re_zin_hot"] <= 0.0:
        errors.append(f"Envelope negative Re(Zin): {vals['min_re_zin']:.1f} / {vals['min_re_zin_hot']:.1f} ohm")
    if vals["zin_455k"] < 5000.0 or vals["zin_27m"] < 500.0:
        errors.append(f"Envelope |Zin| too low: {vals['zin_455k']:.0f} / {vals['zin_27m']:.0f} ohm")
    if not (0.5 <= vals["env_455k"] <= 2.3) or not (0.06 <= vals["env_27m"] <= 2.3):
        errors.append(f"ADC_ENV out of range: A={vals['env_455k']:.3f} V, B={vals['env_27m']:.3f} V")

    bw_def = va["fhi_def"] - va["flo_def"]
    ql_def = va["f0_def"] / bw_def
    bw_wide = va["fhi_wide"] - va["flo_wide"]
    ql_wide = va["f0_wide"] / bw_wide
    lo_osc1_rms = va["lo_osc1_pk"] / math.sqrt(2.0)
    lo_att3_db = va["lo_h1_db"] - va["lo_h3_db"]
    lo_att5_db = va["lo_h1_db"] - va["lo_h5_db"]
    lo_h3_dbc = -(lo_att3_db + 20.0 * math.log10(3.0))
    lo_h5_dbc = -(lo_att5_db + 20.0 * math.log10(5.0))
    prea_bw = va["prea_fhi_hz"] - va["prea_flo_hz"]
    prea_rej_455k = va["prea_27m_db"] - va["prea_455k_db"]
    prea_rej_1m = va["prea_27m_db"] - va["prea_1m_db"]
    prea_rej_81m = va["prea_27m_db"] - va["prea_81m_db"]
    if not (1450.0 <= va["z_term_455k"] <= 1600.0):
        errors.append(f"[a455] FL701 MIX_OUT |Z_term| @ 455 kHz out of [1450, 1600] ohm: {va['z_term_455k']:.1f} ohm")
    if not (1250.0 <= va["z_lim_455k"] <= 1600.0):
        errors.append(f"[a455] FL701 LIM_IN |Z_term| (w/ C507+ENV) @ 455 kHz out of [1250, 1600] ohm: {va['z_lim_455k']:.1f} ohm")
    if (
        va["idc_p3"] >= 1e-9 or va["idc_p5"] >= 1e-9 or va["idc_byp"] >= 1e-9
        or va["idc_lo"] >= 1e-9 or va["idc_p16"] >= 1e-9
    ):
        errors.append(
            f"[a455] Non-zero DC bias pull: p3={va['idc_p3']:.2e}/p5={va['idc_p5']:.2e}/"
            f"byp={va['idc_byp']:.2e}/lo={va['idc_lo']:.2e}/p16={va['idc_p16']:.2e} A"
        )
    if abs(va["byp_il_455k"]) >= 0.2:
        errors.append(f"[a455] JP502+C508 bypass IL @ 455 kHz >= 0.2 dB: {va['byp_il_455k']:.4f} dB")
    if not (452e3 <= va["f0_def"] <= 458e3) or not (7.0 <= ql_def <= 8.5) or not (50e3 <= bw_def <= 68e3):
        errors.append(f"[a455] Default quad tank out of spec: f0={va['f0_def']/1e3:.2f}k, QL={ql_def:.2f}, BW={bw_def/1e3:.1f}k")
    if not (3.2 <= ql_wide <= 4.3) or not (105e3 <= bw_wide <= 140e3):
        errors.append(f"[a455] Wide quad tank out of spec: QL={ql_wide:.2f}, BW={bw_wide/1e3:.1f}k")
    if not (1.05 <= va["aud_dc"] <= 1.15) or not (1.4e3 <= va["aud_lpf_hz"] <= 4.5e3) or not (50.0 <= va["aud_hpf_hz"] <= 150.0):
        errors.append(
            f"[a455] audio_superhet bias/BW out of spec: DC={va['aud_dc']:.3f} V, HPF={va['aud_hpf_hz']:.0f} Hz, LPF={va['aud_lpf_hz']:.0f} Hz"
        )
    if va["mute_att_1k"] < 35.0:
        errors.append(f"[a455] RX_MUTE attenuation @ 1 kHz too weak: {va['mute_att_1k']:.1f} dB")
    if not (0.15 <= lo_osc1_rms <= 0.35) or not (0.15 <= va["lo_tr_rms"] <= 0.35):
        errors.append(f"[a455] Filtered LO_RX level at U501 pin 1 out of [0.15, 0.35] Vrms: AC={lo_osc1_rms:.3f}, TR={va['lo_tr_rms']:.3f} Vrms")
    if lo_att3_db < 22.0 or lo_att5_db < 38.0 or va["lo_clk0_rms"] >= 8e-3:
        errors.append(
            f"[a455] LO_RX Pi LPF spec fail (#21): att3={lo_att3_db:.1f} dB ({lo_h3_dbc:.1f} dBc), "
            f"att5={lo_att5_db:.1f} dB ({lo_h5_dbc:.1f} dBc), I_clk0={va['lo_clk0_rms']*1e3:.2f} mArms"
        )
    if (
        not (25.5e6 <= va["prea_f0_hz"] <= 28.0e6)
        or not (2.5e6 <= prea_bw <= 6.0e6)
        or prea_rej_455k < 55.0
        or prea_rej_1m < 45.0
        or prea_rej_81m < 22.0
    ):
        errors.append(
            f"[a455] C-tap preselector spec fail (#14): f0={va['prea_f0_hz']/1e6:.2f} MHz, "
            f"BW={prea_bw/1e6:.2f} MHz, rej 455k/1M/81.6M={prea_rej_455k:.1f}/{prea_rej_1m:.1f}/{prea_rej_81m:.1f} dB"
        )
    loq_osc1_rms = va["loq_osc1_pk"] / math.sqrt(2.0)
    loq_att3_db = va["loq_h1_db"] - va["loq_h3_db"]
    loq_att5_db = va["loq_h1_db"] - va["loq_h5_db"]
    preaq_rej_455k = va["preaq_pk_db"] - va["preaq_455k_db"]
    preaq_rej_1m = va["preaq_pk_db"] - va["preaq_1m_db"]
    preaq_rej_81m = va["preaq_pk_db"] - va["preaq_81m_db"]
    preaq_il_delta = va["prea_27m_db"] - va["preaq_27m_db"]
    if (
        not (0.15 <= loq_osc1_rms <= 0.35)
        or loq_att3_db < 22.0
        or loq_att5_db < 38.0
        or not (25.5e6 <= va["preaq_f0_hz"] <= 28.0e6)
        or preaq_rej_455k < 55.0
        or preaq_rej_1m < 45.0
        or preaq_rej_81m < 20.0
        or preaq_il_delta > 2.0
    ):
        errors.append(
            f"[a455] Q_min=15 corner fail: LO={loq_osc1_rms:.3f} Vrms (att3/5={loq_att3_db:.1f}/{loq_att5_db:.1f} dB), "
            f"preselector f0={va['preaq_f0_hz']/1e6:.2f} MHz, dIL={preaq_il_delta:.2f} dB, "
            f"rej={preaq_rej_455k:.1f}/{preaq_rej_1m:.1f}/{preaq_rej_81m:.1f} dB"
        )
    if not (0.0 < va["aud_min"] < va["aud_max"] < 2.5):
        errors.append(f"[a455] audio_superhet swing [{va['aud_min']:.3f}, {va['aud_max']:.3f}] V outside (0, 2.5) V")

    pre_bw = vb["pre_fhi_hz"] - vb["pre_flo_hz"]
    rej_1m = vb["pre_pk_db"] - vb["pre_1m_db"]
    rej_81m = vb["pre_pk_db"] - vb["pre_81m_db"]
    rev_iso = -vb["rev_rx_27m"]
    att_41k7 = vb["bb_adc_mid"] - vb["bb_41k7_db"]
    att_83k3 = vb["bb_adc_mid"] - vb["bb_83k3_db"]
    e2e_att_41k7 = vb["e2e_mid"] - vb["e2e_41k7_db"]
    e2e_att_83k3 = vb["e2e_mid"] - vb["e2e_83k3_db"]
    f_bb_i = 1.0 / (vb["t_i_r2"] - vb["t_i_r1"])
    f_bb_q = 1.0 / (vb["t_q_r2"] - vb["t_q_r1"])
    iq_bal_db = abs(20.0 * math.log10(vb["i_pp"] / vb["q_pp"]))
    iq_phase_deg = ((vb["t_i_r2"] - vb["t_q_r2"]) / (vb["t_i_r2"] - vb["t_i_r1"]) * 360.0) % 360.0
    # Peak ADC output / peak RF generator amplitude (0.010 Vpk): true voltage gain in dB
    rf_to_adc_db = 20.0 * math.log10(0.25 * (vb["i_pp"] + vb["q_pp"]) / 0.010)
    att_step_i = 20.0 * math.log10(vb["i_pp"] / vb["i_att_pp"])
    att_step_q = 20.0 * math.log10(vb["q_pp"] / vb["q_att_pp"])
    if not (25.0e6 <= vb["pre_f0_hz"] <= 28.5e6) or not (5.0e6 <= pre_bw <= 15.0e6):
        errors.append(f"[biq] Preselector f0={vb['pre_f0_hz']/1e6:.2f}M / BW={pre_bw/1e6:.2f}M out of spec")
    if rej_1m < 25.0 or rej_81m < 14.0 or vb["q801_unld_27m"] < 5.0 or rev_iso < 20.0:
        errors.append(
            f"[biq] Preselector/Q801 RF spec fail: rej1M={rej_1m:.1f}, rej81M={rej_81m:.1f}, "
            f"fwd_ld={vb['q801_fwd_27m']:.1f}, fwd_unld={vb['q801_unld_27m']:.1f}, iso={rev_iso:.1f} dB"
        )
    if not (36.0 <= vb["bb_adc_mid"] <= 37.0) or not (150.0 <= vb["bb_hpf_hz"] <= 170.0):
        errors.append(f"[biq] TLV9062 gain/HPF fail: {vb['bb_adc_mid']:.2f} dB, HPF={vb['bb_hpf_hz']:.1f} Hz")
    if not (12.0e3 <= vb["bb_op_lpf_hz"] <= 17.5e3) or not (11.0e3 <= vb["bb_lpf_hz"] <= 17.5e3):
        errors.append(f"[biq] TLV9062 LPF fail: op={vb['bb_op_lpf_hz']/1e3:.2f}k, adc={vb['bb_lpf_hz']/1e3:.2f}k")
    if not (9.5e3 <= vb["e2e_lpf_3db_hz"] <= 14.0e3) or not (14.5e3 <= vb["e2e_lpf_6db_hz"] <= 20.0e3):
        errors.append(
            f"[biq] Mixer-loaded E2E LPF out of range: -3dB={vb['e2e_lpf_3db_hz']/1e3:.2f}k, -6dB={vb['e2e_lpf_6db_hz']/1e3:.2f}k"
        )
    if att_41k7 <= 10.0 or att_83k3 <= 22.0 or e2e_att_41k7 <= 18.0 or e2e_att_83k3 <= 32.0:
        errors.append(
            f"[biq] Anti-alias stopband weak: bb 41.7k/83.3k={att_41k7:.1f}/{att_83k3:.1f} dB, "
            f"e2e={e2e_att_41k7:.1f}/{e2e_att_83k3:.1f} dB"
        )
    if not (4850.0 <= f_bb_i <= 5150.0) or not (4850.0 <= f_bb_q <= 5150.0):
        errors.append(f"[biq] Baseband beat freq mismatch: I={f_bb_i:.1f} Hz, Q={f_bb_q:.1f} Hz")
    if iq_bal_db >= 1.0 or not (85.0 <= iq_phase_deg <= 95.0) or rf_to_adc_db < 26.0:
        errors.append(f"[biq] I/Q mixer fail: bal={iq_bal_db:.3f} dB, phase={iq_phase_deg:.2f} deg, gain={rf_to_adc_db:.1f} dB")
    if not (12.0 <= att_step_i <= 19.0) or not (12.0 <= att_step_q <= 19.0) or abs(att_step_i - att_step_q) >= 0.2:
        errors.append(f"[biq] JP801/JP802 step fail: I={att_step_i:.2f} dB, Q={att_step_q:.2f} dB")
    if not (1.05 <= vb["i_dc"] <= 1.15) or not (1.05 <= vb["q_dc"] <= 1.15):
        errors.append(f"[biq] I/Q DC bias out of [1.05, 1.15] V: I={vb['i_dc']:.3f} V, Q={vb['q_dc']:.3f} V")
    if not (0.0 < vb["ovd_i_min"] < vb["ovd_i_max"] < 2.25) or not (0.0 < vb["ovd_q_min"] < vb["ovd_q_max"] < 2.25):
        errors.append(
            f"[biq] 10x overdrive clamp exceeded (0, 2.25) V: "
            f"I=[{vb['ovd_i_min']:.3f}, {vb['ovd_i_max']:.3f}], Q=[{vb['ovd_q_min']:.3f}, {vb['ovd_q_max']:.3f}] V"
        )
    if vb["vb_clk_min"] > 0.2 or vb["vb_clk_max"] < 3.1 or vb["vb_clk_tr"] > 2.0e-9:
        errors.append(
            f"[biq] 108.78 MHz LO_RX clock integrity fail (#21): "
            f"[{vb['vb_clk_min']:.3f}, {vb['vb_clk_max']:.3f}] V, tr(0.8-2.0V)={vb['vb_clk_tr']*1e9:.2f} ns"
        )

    rail_errors, rail_peaks = _check_rail_filters()
    errors.extend(rail_errors)

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    print(
        f"SPICE PASS [rails]: +3V3_RF worst peak {rail_peaks['rf_wc_db']:+.2f} dB, "
        f"10 kHz {rail_peaks['rf_10k_db']:+.2f} dB; "
        f"+3V3_A worst peak {rail_peaks['a_wc_db']:+.2f} dB, "
        f"10 kHz {rail_peaks['a_10k_db']:+.2f} dB."
    )
    print(
        f"SPICE PASS [shared]: LPF IL={vals['il_27m']:.2f} dB / H3={vals['att_81m']:.1f} dB, "
        f"T/R iso(U301+U303)={vals['iso_shunt_db']:.1f} dB RX_IN / {vals['iso_shunt_p16_db']:.1f} dB U501.16 "
        f"(+{iso_gain_db:.1f} dB vs single U301; TX leak={vals['tx_leak_p16']*1e3:.2f} mVpk, seq={vals['seq_rx_max']*1e3:.2f} mVpk), "
        f"U301=[{vals['v_antsw_min']:.2f}, {vals['v_antsw_max']:.2f}] V, "
        f"I_loop={vals['i_loop_pk']*1e3:.0f} mApk (DC={vals['i_loop_dc']*1e3:.2f} mA), "
        f"Env Zin={vals['zin_455k']/1e3:.1f}k/{vals['zin_27m']/1e3:.1f}k "
        f"(minRe=+{vals['min_re_zin']:.1f}R nom / +{vals['min_re_zin_hot']:.1f}R hot), "
        f"ADC_ENV(A/B)={vals['env_455k']:.2f}/{vals['env_27m']:.2f} V."
    )
    print(
        f"SPICE PASS [a455]: Preselector f0={va['prea_f0_hz']/1e6:.2f} MHz BW={prea_bw/1e6:.2f} MHz "
        f"(rej 455k/1M/81.6M={prea_rej_455k:.1f}/{prea_rej_1m:.1f}/{prea_rej_81m:.1f} dB, Idc_p16={va['idc_p16']*1e9:.3f} nA), "
        f"LO Pi LPF={va['lo_tr_rms']*1e3:.1f} mVrms (H3={lo_h3_dbc:.1f}/H5={lo_h5_dbc:.1f} dBc, I_clk0={va['lo_clk0_rms']*1e3:.2f} mArms), "
        f"Z_term(in/out)={va['z_term_455k']:.1f}/{va['z_lim_455k']:.1f}R "
        f"(Idc={max(va['idc_p3'], va['idc_p5'], va['idc_lo'], va['idc_p16'])*1e9:.3f} nA), "
        f"JP502+C508 IL={va['byp_il_455k']:.4f} dB (Idc={va['idc_byp']*1e9:.3f} nA), "
        f"Quad def f0={va['f0_def']/1e3:.2f} kHz QL={ql_def:.2f} (BW={bw_def/1e3:.1f} kHz) / "
        f"wide QL={ql_wide:.2f} (BW={bw_wide/1e3:.1f} kHz), "
        f"Audio DC={va['aud_dc']:.3f} V HPF={va['aud_hpf_hz']:.0f} Hz LPF={va['aud_lpf_hz']/1e3:.2f} kHz "
        f"MUTE=-{va['mute_att_1k']:.1f} dB swing=[{va['aud_min']:.3f}, {va['aud_max']:.3f}] V."
    )
    print(
        f"SPICE PASS [biq]: Preselector f0={vb['pre_f0_hz']/1e6:.2f} MHz BW={pre_bw/1e6:.2f} MHz "
        f"(rej 1M={rej_1m:.1f} dB / 81.6M={rej_81m:.1f} dB, Q801_ld={vb['q801_fwd_27m']:+.1f} / unld={vb['q801_unld_27m']:+.1f} dB, revIso={rev_iso:.1f} dB), "
        f"LO_RX 108.78M=[{vb['vb_clk_min']:.3f}, {vb['vb_clk_max']:.3f}] V tr={vb['vb_clk_tr']*1e9:.2f} ns, "
        f"TLV9062 gain={vb['bb_adc_mid']:.2f} dB (op={vb['bb_op_mid']:.2f} dB) HPF={vb['bb_hpf_hz']:.1f} Hz "
        f"LPF={vb['bb_lpf_hz']/1e3:.2f} kHz (op={vb['bb_op_lpf_hz']/1e3:.2f} kHz; E2E -3/-6dB={vb['e2e_lpf_3db_hz']/1e3:.2f}/{vb['e2e_lpf_6db_hz']/1e3:.2f} kHz, "
        f"41.7k=-{e2e_att_41k7:.1f} dB, 83.3k=-{e2e_att_83k3:.1f} dB), "
        f"I/Q 5kHz={f_bb_i:.0f}/{f_bb_q:.0f} Hz bal={iq_bal_db:.3f} dB phase={iq_phase_deg:.2f} deg "
        f"RFgen->ADC=+{rf_to_adc_db:.1f} dB JP801/802=-{att_step_i:.2f}/-{att_step_q:.2f} dB "
        f"DC={vb['i_dc']:.3f}/{vb['q_dc']:.3f} V clamp=[{min(vb['ovd_i_min'], vb['ovd_q_min']):.3f}, {max(vb['ovd_i_max'], vb['ovd_q_max']):.3f}] V."
    )
    return 0


SPICE_DECK_BUDGET = """\
* Dogtra 1900S power-budget & RX_IN impedance SPICE probe
.model Q3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=200 NE=1.259 ISE=6.734f
+ IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085
+ VJC=.75 FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4
+ VTF=4 XTF=2 RB=10)
.model Q3904_HI NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=300 NE=1.259 ISE=6.734f
+ IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085
+ VJC=.75 FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4
+ VTF=4 XTF=2 RB=10)

* 1. Nominal 3.3 V NPN bias currents (27 C)
Vcc_env_nom v_env_n 0 DC 3.3
R408n v_env_n buf_in_n 20k
R409n buf_in_n 0 47k
Q402n v_env_n buf_in_n buf_e_n Q3904
R412n buf_e_n 0 1k
R413n buf_e_n lna_in_n 150
Q401n lna_out_n lna_in_n lna_e_n Q3904
R404n v_env_n lna_out_n 330
R410n lna_e_n 0 330

Vcc_q8_nom v_q8_n 0 DC 3.3
R801n v_q8_n b8_in_n 20k
R802n b8_in_n 0 10k
Q801n b8_out_n b8_in_n b8_e_n Q3904
R803n v_q8_n b8_out_n 330
R804n b8_e_n 0 100

* 2. Worst-case high-current corner (3.6 V, BF=300, +/-1% resistor skew, 70 C)
Vcc_env_hi v_env_h 0 DC 3.6
R408h v_env_h buf_in_h 19.8k
R409h buf_in_h 0 47.47k
Q402h v_env_h buf_in_h buf_e_h Q3904_HI
R412h buf_e_h 0 990
R413h buf_e_h lna_in_h 148.5
Q401h lna_out_h lna_in_h lna_e_h Q3904_HI
R404h v_env_h lna_out_h 326.7
R410h lna_e_h 0 326.7

Vcc_q8_hi v_q8_h 0 DC 3.6
R801h v_q8_h b8_in_h 19.8k
R802h b8_in_h 0 10.1k
Q801h b8_out_h b8_in_h b8_e_h Q3904_HI
R803h v_q8_h b8_out_h 326.7
R804h b8_e_h 0 99

* 3. Variant B RX_IN input impedance at 27.195 MHz
Vcc_rfz v_rfz 0 DC 3.3
Vvrefz vrefz 0 DC 1.65
Irxb 0 rxb_in DC 0 AC 1
L801z rxb_in l801z_n 330n
Rl801z l801z_n 0 1.61
C801z rxb_in 0 104p
C804z rxb_in envz_ld 1n
Renvz envz_ld 0 1200
C802z rxb_in bufz_in 47p
R801z v_rfz bufz_in 20k
R802z bufz_in 0 10k
Q801z bufz_out bufz_in bufz_e Q3904
R803z v_rfz bufz_out 330
R804z bufz_e 0 100
C805z bufz_out rfz_mix 10n
R805z rfz_mix vrefz 10k
Rmixz rfz_mix vrefz 169

* 3b. Variant A RX_IN input impedance & C-tap step-up gain at 27.195 MHz (#14)
Irxa 0 rxa_in DC 0 AC 1
R501z rxa_in 0 100k
C509z rxa_in 0 180p
C510z rxa_in rxa_tk 220p
L501z rxa_tk rxa_l 330n
Rl501z rxa_l 0 1.61
Cp501z rxa_tk 0 0.75p
Cstray_az rxa_tk 0 3p
C511z rxa_tk rxa_p16 1n
Rmc16z rxa_p16 0 3.3k
Cmc16z rxa_p16 0 2.2p

* 4. Shared TX driver VDDO load current & tuned loop peak RF current
Vtx tx_src 0 PULSE(0 3.3 0 1n 1n 18.3857n 36.7715n)
Vmeas tx_src tx_m 0
Rtx_s tx_m tx_sw 162
C312 tx_sw 0 100p
L303 tx_sw lpf1 330n
Rl303 lpf1 lpf1b 1.61
Cp303 tx_sw lpf1b 0.75p
C313 lpf1b 0 220p
L304 lpf1b lpf2 330n
Rl304 lpf2 tx_rf 1.61
Cp304 lpf1b tx_rf 0.75p
C314 tx_rf 0 100p
Ru301 tx_rf ant_sw 6
C311 ant_sw ant 1n
Lloop ant lr 53.5n
Rloop lr 0 0.35
Ctune ant 0 640.0p

* 4b. Variant A LO_RX Pi LPF Si5351A CLK0 average VDDO load current (#21)
Vlo_b lo_b_s 0 PULSE(0 3.3 0 1n 1n 17.698n 37.397n)
Vlo_bm lo_b_s lo_b_m 0
Rsi_b lo_b_m lo_b_rx 50
R508_b lo_b_rx lo_b_1 330
C512_b lo_b_1 0 100p
L502_b lo_b_1 lo_b_l 330n
Rl502_b lo_b_l lo_b_2 1.61
Cp502_b lo_b_1 lo_b_2 0.75p
C513_b lo_b_2 0 100p
R509_b lo_b_2 0 330
C505_b lo_b_2 lo_b_p1 1n
Vpin1_b pin1_b 0 DC 1.4
Rpin1_b lo_b_p1 pin1_b 1.5k
Cpin1_b lo_b_p1 0 5p

.control
set temp = 27
op
let i_env_typ = -i(Vcc_env_nom)
let i_q801_typ = -i(Vcc_q8_nom)
print i_env_typ
print i_q801_typ

ac lin 21 26Meg 28Meg
meas ac z_rxb_mag find vm(rxb_in) at=27.195Meg
meas ac z_rxb_re find vr(rxb_in) at=27.195Meg
meas ac z_rxb_im find vi(rxb_in) at=27.195Meg
meas ac z_rxa_mag find vm(rxa_in) at=27.195Meg
meas ac z_rxa_re find vr(rxa_in) at=27.195Meg
meas ac z_rxa_im find vi(rxa_in) at=27.195Meg
meas ac v_rxa_p16 find vm(rxa_p16) at=27.195Meg

tran 0.5n 8u 5u
let i_vdd_inst = v(tx_src) * i(Vmeas) / 3.3
meas tran i_vddo_tx_typ avg i_vdd_inst from=6u to=8u
meas tran i_tx_drv_rms rms i(Vmeas) from=6u to=8u
meas tran i_loop_pk max i(Lloop) from=6u to=8u
let i_lo_vdd = v(lo_b_s) * i(Vlo_bm) / 3.3
meas tran i_lo_a455_typ avg i_lo_vdd from=6u to=8u

set temp = 70
op
let i_env_max = -i(Vcc_env_hi)
let i_q801_max = -i(Vcc_q8_hi)
print i_env_max
print i_q801_max
.endc
.end
"""


def _monopole_params(length_m: float, lam_m: float, omega: float, wire_r_m: float = 0.5e-3) -> tuple[float, float, float]:
    """Return (h_eff_m, R_rad_ohm, X_in_ohm) for a vertical monopole of length_m."""
    k = 2.0 * math.pi / lam_m
    if length_m >= 0.245 * lam_m:
        return lam_m / (2.0 * math.pi), 36.5, 0.0
    heff = (lam_m / (2.0 * math.pi)) * math.tan(0.5 * k * length_m)
    x_in = -60.0 * (math.log(2.0 * length_m / wire_r_m) - 1.0) / math.tan(k * length_m)
    if length_m < 0.1 * lam_m:
        r_rad = 40.0 * (math.pi ** 2) * ((length_m / lam_m) ** 2)
    else:
        r_rad = 36.5 * ((math.sin(0.5 * k * length_m) / math.sin(0.25 * math.pi)) ** 2)
    _ = omega
    return heff, r_rad, x_in


def cmd_budgets(
    vkeys: list[str] | None = None,
    precomputed: tuple[dict[str, float], dict[str, float], dict[str, float]] | None = None,
) -> int:
    if shutil.which(NGSPICE_BIN) is None:
        print("FAIL: ngspice not found on PATH", file=sys.stderr)
        return 1

    repo_root = HARDWARE_DIR.parent
    specs_dir = repo_root / "docs" / "reference" / "part-specs"
    req_path = repo_root / "docs" / "requirements.md"
    required_specs = (
        "C504891-SI5351A-B-GTR.pdf",
        "C7302-MC3361BPG-S16-R.pdf",
        "C7864-SN74LVC74ADR.pdf",
        "C398355-TLV9062IDR.pdf",
        "C116490-MCP6001T-I-OT.pdf",
        "C20526-MMBT3904.pdf",
        "C10426-SN74LVC1G3157DBVR.pdf",
        "C94869-LTST-C190KRKT.pdf",
        "C82942-ME6211C33M5G-N.pdf",
        "uni-royal-0603WAF.pdf",
    )
    errors: list[str] = []
    if not req_path.exists():
        errors.append(f"Missing requirements file: {req_path}")
    for pdf in required_specs:
        if not (specs_dir / pdf).exists():
            errors.append(f"Missing component datasheet in part-specs: {pdf}")

    budget_keys = (
        "i_env_typ", "i_q801_typ", "z_rxb_mag", "z_rxb_re", "z_rxb_im",
        "z_rxa_mag", "z_rxa_re", "z_rxa_im", "v_rxa_p16",
        "i_vddo_tx_typ", "i_tx_drv_rms", "i_loop_pk", "i_lo_a455_typ", "i_env_max", "i_q801_max",
    )
    b_keys = (
        "bb_lpf_hz", "i_pp", "q_pp",
    )
    try:
        with tempfile.TemporaryDirectory(prefix="dogtra_rf_budgets_") as tmp:
            tdir = Path(tmp)
            bp = _run_ngspice_deck(tdir, "budget_probe", SPICE_DECK_BUDGET, budget_keys)
            if precomputed is not None:
                vals, _, vb = precomputed
                if abs(bp["i_loop_pk"] - vals["i_loop_pk"]) > 2e-3:
                    errors.append(
                        f"TX loop current mismatch between SPICE decks: {bp['i_loop_pk']:.4f} vs {vals['i_loop_pk']:.4f} A"
                    )
            else:
                vb = _run_ngspice_deck(tdir, "variant_b_gain", SPICE_DECK_B, b_keys)
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    check_vkeys = vkeys if vkeys is not None else ["a455", "biq", "both"]

    # --- 1. 3.3 V Power Budgets (derived from part-specs datasheets + SPICE operating points) ---
    f_rf_hz = 27.195e6
    f_lo_4x_hz = 4.0 * f_rf_hz  # 108.78 MHz quadrature divider input on Variant B

    # Si5351A-B-GTR (C504891, Rev 1.3 Table 4 p. 8): IDD=22 mA typ / 35 mA max; IDDOx=2.2 mA typ / 5.6 mA max @ 5 pF
    i_si_core_typ, i_si_core_max = 22.0, 35.0
    i_si_iddo_typ, i_si_iddo_max = 2.20, 5.60
    # Variant B CLK0 @ 108.78 MHz drives U801 1CLK+2CLK (2x5 pF + ~3 pF trace = 13 pF <= 15 pF max)
    i_si_iddo_biq_rx_typ = 13.0e-12 * 3.3 * f_lo_4x_hz * 1e3 + 1.10  # 5.77 mA typ
    i_si_iddo_biq_rx_max = 15.0e-12 * 3.6 * f_lo_4x_hz * 1e3 + 3.60  # 9.47 mA max
    i_tx_rf_vddo_typ = bp["i_vddo_tx_typ"] * 1e3  # 2.65 mA tuned (ngspice)
    i_tx_rf_vddo_max = (0.25 * 3.6 / (50.0 + 6.0 + 99.0 + 6.0)) * 1e3  # 5.59 mA detuned/shorted @ 3.6 V

    # MC3361BPG-S16-R (C7302 p. 3): 4.0 mA typ (Squelch OFF, pin 12 pulled to +3V3_RF via R503=100k);
    # 9.0 mA conservative max (covers Squelch ON / RX_MUTE LOW 6.0 mA + process margin)
    i_mc3361_typ, i_mc3361_max = 4.00, 9.00
    # Si5351A CLK0 -> R508 (330R) + Pi LPF (100p/330n/100p) + R509 (330R) average VDDO current on Variant A (#21).
    # Typ measured directly by ngspice (3.19 mA @ 3.3 V); conservative max @ 3.6 V / -1% R / Rsi=45R weights the
    # capacitive-short half-cycle upper bound (0.72 * 4.84 mA) and resistive DC tail (0.28 * 2.58 mA) = 4.21 mA max.
    i_lo_att_a455_typ = bp["i_lo_a455_typ"] * 1e3
    i_lo_att_a455_max = (0.5 * 3.6 / (45.0 + 326.7) * 0.72 + 0.5 * 3.6 / (45.0 + 326.7 + 326.7) * 0.28) * 1e3  # 4.21 mA max

    # SN74LVC74ADR (C7864 p. 5 & Sec 6.12 p. 8): Icc static <=10 uA, Cpd=26 pF/FF @ 3.3 V
    # Johnson /4 ring: outputs toggle at 27.195 MHz (equiv 54.39 MHz /2 toggle) + 108.78 MHz clock tree + ~22.4 pF load
    i_u801_rx_typ = (2.0 * 26.0e-12 * 3.3 * (2.0 * f_rf_hz) + 22.4e-12 * 3.3 * f_rf_hz) * 1e3 + 3.00  # 14.34 mA
    i_u801_rx_max = (2.0 * 26.0e-12 * 3.6 * f_lo_4x_hz + 25.0e-12 * 3.6 * f_rf_hz) * 1e3 + 0.01  # 22.82 mA
    i_u801_tx_typ, i_u801_tx_max = 0.001, 0.010  # CLK0 disabled during TX

    # SN74LVC1G3157DBVR (C10426 p. 4): 1 uA typ / 10 uA max static; U301+U303 on +3V3_RF, U202+U203 on +3V3
    i_sw_rf_typ, i_sw_rf_max = 0.002, 0.020
    i_sw3_rx_typ, i_sw3_rx_max = 0.002, 0.020
    i_sw3_tx_typ, i_sw3_tx_max = 0.010, 0.050
    i_mix_sw_rx_typ = (2.0 * 12.0e-12 * 3.3 * f_rf_hz) * 1e3 + 0.002  # 2.16 mA
    i_mix_sw_rx_max = (2.0 * 18.0e-12 * 3.6 * f_rf_hz) * 1e3 + 0.020  # 3.54 mA
    i_mix_sw_tx_typ, i_mix_sw_tx_max = 0.002, 0.020

    # NPN stages from SPICE operating-point probe (Q402+Q401 envelope, Q801 RF buffer)
    i_env_npn_typ, i_env_npn_max = bp["i_env_typ"] * 1e3, bp["i_env_max"] * 1e3
    i_q801_typ, i_q801_max = bp["i_q801_typ"] * 1e3, bp["i_q801_max"] * 1e3

    # Op-amps & +3V3_A dividers: MCP6001T-I/OT (C116490 p. 3: 0.10 mA typ / 0.17 mA max),
    # TLV9062IDR (C398355 p. 16: 0.538 mA/ch typ / 0.800 mA/ch max over -40..125 C)
    i_3v3a_a455_typ = 2.0 * 0.10 + (3.3 / 10.0) + 0.08  # U402+U601 + 3x30k bias + env divider = 0.61 mA
    i_3v3a_a455_max = 2.0 * 0.17 + (3.6 / 9.9) + (3.6 / 14.85)  # 0.95 mA
    i_3v3a_biq_typ = (2.0 * 0.538 + 0.11) + (2.0 * 0.10 + 0.165 + 0.055 + 0.08)  # U804 + U402/U805 + divs = 1.69 mA
    i_3v3a_biq_max = (2.0 * 0.800 + 0.24) + (2.0 * 0.17 + 0.182 + 0.061 + 0.242)  # 2.67 mA

    # D101 LED (C94869 LTST-C190KRKT: Vf 1.60..2.40 V, typ 2.0 V, R105=1k) + pull-ups (R101=10k FSK_SEL, R103/R104=4.7k I2C)
    i_led_typ, i_led_max = (3.3 - 2.00) / 1.0, (3.6 - 1.60) / 0.99  # 1.30 mA typ, 2.02 mA max
    i_pull_rx_typ, i_pull_tx_typ = 0.00, 0.5 * (3.3 / 10.0)  # 50% FSK_SEL low in TX
    i_pull_max = (3.6 / 9.9) + (3.6 / 4.653)  # FSK_SEL low + active I2C clock/data low = 1.14 mA

    # ME6211C33M5G-N 500 mA LDO quiescent (C82942 p. 8 & Fig 4 p. 14): 60 uA typ, 120 uA max
    i_ldo_q_typ, i_ldo_q_max = 0.06, 0.12
    ldo_limit_ma = 500.0
    esp32_hdr_budget_ma = 100.0
    rf_series_ohm = 1.01  # R108 1 ohm +/-1%

    # Assemble per-rail (+3V3 direct, +3V3_RF via R108, +3V3_A via R106) & total 3.3 V currents
    pwr: dict[str, dict[str, float]] = {
        "a455_rx": {
            "rf_typ": (i_si_core_typ + i_si_iddo_typ + i_lo_att_a455_typ) + i_mc3361_typ + i_env_npn_typ + i_sw_rf_typ,
            "rf_max": (i_si_core_max + i_si_iddo_max + i_lo_att_a455_max) + i_mc3361_max + i_env_npn_max + i_sw_rf_max,
            "a_typ": i_3v3a_a455_typ,
            "a_max": i_3v3a_a455_max,
            "d_typ": i_led_typ + i_pull_rx_typ + i_sw3_rx_typ,
            "d_max": i_led_max + i_pull_max + i_sw3_rx_max,
        },
        "a455_tx": {
            "rf_typ": (i_si_core_typ + 2.0 * i_si_iddo_typ + i_tx_rf_vddo_typ) + i_mc3361_typ + i_env_npn_typ + i_sw_rf_typ,
            "rf_max": (i_si_core_max + 3.0 * i_si_iddo_max + i_tx_rf_vddo_max + i_lo_att_a455_max) + i_mc3361_max + i_env_npn_max + i_sw_rf_max,
            "a_typ": i_3v3a_a455_typ,
            "a_max": i_3v3a_a455_max,
            "d_typ": i_led_typ + i_pull_tx_typ + i_sw3_tx_typ,
            "d_max": i_led_max + i_pull_max + i_sw3_tx_max,
        },
        "biq_rx": {
            "rf_typ": (i_si_core_typ + i_si_iddo_biq_rx_typ) + i_u801_rx_typ + i_q801_typ + i_env_npn_typ + i_mix_sw_rx_typ + i_sw_rf_typ,
            "rf_max": (i_si_core_max + i_si_iddo_biq_rx_max) + i_u801_rx_max + i_q801_max + i_env_npn_max + i_mix_sw_rx_max + i_sw_rf_max,
            "a_typ": i_3v3a_biq_typ,
            "a_max": i_3v3a_biq_max,
            "d_typ": i_led_typ + i_pull_rx_typ + i_sw3_rx_typ,
            "d_max": i_led_max + i_pull_max + i_sw3_rx_max,
        },
        "biq_tx": {
            "rf_typ": (i_si_core_typ + 2.0 * i_si_iddo_typ + i_tx_rf_vddo_typ) + i_u801_tx_typ + i_q801_typ + i_env_npn_typ + i_mix_sw_tx_typ + i_sw_rf_typ,
            "rf_max": (i_si_core_max + 2.0 * i_si_iddo_max + i_tx_rf_vddo_max) + i_u801_tx_max + i_q801_max + i_env_npn_max + i_mix_sw_tx_max + i_sw_rf_max,
            "a_typ": i_3v3a_biq_typ,
            "a_max": i_3v3a_biq_max,
            "d_typ": i_led_typ + i_pull_tx_typ + i_sw3_tx_typ,
            "d_max": i_led_max + i_pull_max + i_sw3_tx_max,
        },
    }
    for mode_key, d in pwr.items():
        d["tot_typ"] = d["rf_typ"] + d["a_typ"] + d["d_typ"]
        d["tot_max"] = d["rf_max"] + d["a_max"] + d["d_max"]
        d["ldo_in_typ"] = d["tot_typ"] + i_ldo_q_typ
        d["ldo_in_max"] = d["tot_max"] + i_ldo_q_max
        d["ldo_pd_max_mw"] = (5.0 - 3.234) * d["ldo_in_max"]

    if bp["i_tx_drv_rms"] * 1e3 >= 8.0:
        errors.append(f"Si5351A TX driver tuned RMS current {bp['i_tx_drv_rms']*1e3:.2f} mA >= 8.0 mA limit")

    budget_keys = []
    for vkey in check_vkeys:
        if vkey == "both":
            budget_keys.extend(["a455", "biq"])
        else:
            budget_keys.append(vkey)
    for vkey in budget_keys:
        for mode in ("rx", "tx"):
            mk = f"{vkey}_{mode}"
            d = pwr[mk]
            if d["tot_max"] >= esp32_hdr_budget_ma:
                errors.append(
                    f"[{mk}] Max 3.3 V current {d['tot_max']:.2f} mA exceeds {esp32_hdr_budget_ma:.0f} mA header budget"
                )
            if d["ldo_in_max"] > 0.25 * ldo_limit_ma:
                errors.append(
                    f"[{mk}] Max LDO current {d['ldo_in_max']:.2f} mA exceeds 25% of 500 mA ME6211 rating"
                )
            if d["ldo_pd_max_mw"] >= 200.0:
                errors.append(
                    f"[{mk}] Max U101 SOT-23-5 dissipation {d['ldo_pd_max_mw']:.1f} mW too close to 300 mW abs max"
                )
            rf_drop_mv = d["rf_max"] * rf_series_ohm
            if rf_drop_mv >= 100.0:
                errors.append(
                    f"[{mk}] +3V3_RF RC drop {rf_drop_mv:.1f} mV >= 100 mV at {d['rf_max']:.1f} mA"
                )
            analog_drop_mv = d["a_max"] * 10.0
            if analog_drop_mv >= 40.0:
                errors.append(
                    f"[{mk}] +3V3_A RC drop {analog_drop_mv:.1f} mV >= 40 mV at {d['a_max']:.2f} mA"
                )

    # --- 2. 10 m TX & RX Link-Budget Verification against docs/requirements.md ---
    c_mps = 299_792_458.0
    lam_m = c_mps / f_rf_hz
    k_rad_m = 2.0 * math.pi / lam_m
    omega = 2.0 * math.pi * f_rf_hz
    eta_0 = 120.0 * math.pi

    # AE301 28 x 18 mm centerline loop with R=2.5 mm rounded corners
    a_loop_m2 = (28.0e-3 * 18.0e-3) - (4.0 - math.pi) * ((2.5e-3) ** 2)  # 4.98635e-4 m^2
    l_loop_h = 53.5e-9
    r_loop_ohm = 0.35
    x_loop_ohm = omega * l_loop_h
    q_u_loop = x_loop_ohm / r_loop_ohm
    r_p_unloaded = q_u_loop * x_loop_ohm

    # 2a. 10 m TX link budget: exact magnetic-dipole equatorial E-field vs 17.0 dBuV/m Peak requirement
    r_10m = 10.0
    tx_req_dbuvm = 17.0
    i_loop_pk = bp["i_loop_pk"]
    near_factor_10m = math.sqrt(1.0 + 1.0 / ((k_rad_m * r_10m) ** 2))
    e_tx_10m_pk = (eta_0 * (k_rad_m ** 2) * a_loop_m2 * i_loop_pk / (4.0 * math.pi * r_10m)) * near_factor_10m
    e_tx_10m_dbuvm = 20.0 * math.log10(e_tx_10m_pk * 1.0e6)
    e_tx_10m_eddy_dbuvm = e_tx_10m_dbuvm + 20.0 * math.log10(0.80)  # conservative 20% ground-pour eddy reduction
    tx_margin_db = e_tx_10m_dbuvm - tx_req_dbuvm
    tx_margin_eddy_db = e_tx_10m_eddy_dbuvm - tx_req_dbuvm
    e_tx_3m_pk = (eta_0 * (k_rad_m ** 2) * a_loop_m2 * i_loop_pk / (4.0 * math.pi * 3.0)) * math.sqrt(
        1.0 + 1.0 / ((k_rad_m * 3.0) ** 2)
    )
    e_tx_3m_dbuvm = 20.0 * math.log10(e_tx_3m_pk * 1.0e6)

    if tx_margin_db < 6.0 or tx_margin_eddy_db < 6.0:
        errors.append(
            f"10 m TX field {e_tx_10m_dbuvm:.2f} dBuV/m ({e_tx_10m_eddy_dbuvm:.2f} dBuV/m eddy-derated) "
            f"has < +6.0 dB margin over {tx_req_dbuvm:.1f} dBuV/m Peak"
        )
    if e_tx_3m_dbuvm >= 80.0:
        errors.append(f"3 m TX field {e_tx_3m_dbuvm:.2f} dBuV/m exceeds FCC 15.227 80 dBuV/m avg / 100 dBuV/m pk")

    # 2b. RX tank loading & sensitivity for Variant A (a455) and Variant B (biq)
    rx_req_10m_dbuvm = 22.0  # Peak @ 10 m (includes -4.32 dB unc and -6 dB margin from SWN-ARCHANDSFREE)
    e_rx_10m_pk = (10.0 ** (rx_req_10m_dbuvm / 20.0)) * 1.0e-6
    e_rx_10m_rms = e_rx_10m_pk / math.sqrt(2.0)

    # Variant A RX load on ANT from SPICE_DECK_BUDGET complex Z(RX_IN) + C-tap step-up (#14) & U303 5.2pF off-cap (#30)
    def _rx_ant_load(z_rxin: complex) -> tuple[float, float]:
        # Back-substitute from V(RX_IN) = 1 V through R301(100R), U303 off-cap (5.2pF), U301(7R, 17.3pF), C311(1nF)
        v_n = 1.0 + 0j
        i_n = 1.0 / z_rxin
        v_n += i_n * 100.0
        i_n += v_n * (1j * omega * 5.2e-12)
        i_n += v_n * (1j * omega * 8.65e-12)
        v_n += i_n * 7.0
        i_n += v_n * (1j * omega * 8.65e-12)
        v_n += i_n / (1j * omega * 1.0e-9)
        z_ant_ld = v_n / i_n
        g_sh = (1.0 / z_ant_ld).real
        rp_load = 1.0 / (1.0 / r_p_unloaded + g_sh)
        return rp_load, abs(1.0 / v_n)

    z_rxa_c = complex(bp["z_rxa_re"], bp["z_rxa_im"])
    r_p_load_a, h_ant_to_rxin_a = _rx_ant_load(z_rxa_c)
    q_l_a = r_p_load_a / x_loop_ohm
    h_rxin_to_p16_a = bp["v_rxa_p16"] / bp["z_rxa_mag"]
    div_ant_to_rxa = h_ant_to_rxin_a * h_rxin_to_p16_a
    v_sens_a_rms = 2.0e-6  # MC3361B -3 dB limiting sensitivity (C7302 p. 3)

    # Variant B RX load on ANT from SPICE_DECK_BUDGET complex Z(RX_IN) + U303 5.2pF off-cap (#30)
    z_rxb_c = complex(bp["z_rxb_re"], bp["z_rxb_im"])
    r_p_load_b, div_ant_to_rxb = _rx_ant_load(z_rxb_c)
    q_l_b = r_p_load_b / x_loop_ohm

    # Variant B RX_IN-to-ADC complex gain & 10 dB DSP SNR sensitivity (10 kHz channel BW inside 83.3 kSPS)
    # SPICE_DECK_B drives 10 mVpk behind Rport(50)+R301(100)=150R into Z(RX_IN)
    v_rxin_b_spice_pk = 0.010 * bp["z_rxb_mag"] / math.hypot(150.0 + bp["z_rxb_re"], bp["z_rxb_im"])
    v_adc_iq_pk = 0.25 * (vb["i_pp"] + vb["q_pp"])
    g_rxb_to_adc_ch = v_adc_iq_pk / v_rxin_b_spice_pk
    g_rxb_to_adc_iq = g_rxb_to_adc_ch * math.sqrt(2.0)  # complex I+jQ envelope gain
    v_adc_min_snr_rms = 1.0e-3  # ~1 mVrms (10 dB SNR above ~0.32 mVrms DSP-filtered ADC floor)
    v_sens_b_rms = v_adc_min_snr_rms / g_rxb_to_adc_iq

    # Induced RX_IN voltages at 10 m worst-case 22 dBuV/m Peak:
    # (i) AE301 28x18 mm loop alone, (ii) J301 0.50 m short whip, (iii) J301 lambda/4 (2.76 m) wire fallback
    v_oc_loop_10m_rms = k_rad_m * a_loop_m2 * e_rx_10m_rms
    v_rxa_loop_10m_rms = v_oc_loop_10m_rms * q_l_a * div_ant_to_rxa

    heff_05m, r_05m, x_05m = _monopole_params(0.50, lam_m, omega)
    v_rxa_w05_10m_rms = (e_rx_10m_rms * heff_05m) * (r_p_load_a / math.hypot(r_05m + r_p_load_a, x_05m)) * div_ant_to_rxa

    heff_qwave, r_qwave, x_qwave = _monopole_params(0.25 * lam_m, lam_m, omega)
    v_rxa_qwave_10m_rms = (
        (e_rx_10m_rms * heff_qwave) * (r_p_load_a / math.hypot(r_qwave + r_p_load_a, x_qwave)) * div_ant_to_rxa
    )
    rx_a_qwave_10m_margin_db = 20.0 * math.log10(v_rxa_qwave_10m_rms / v_sens_a_rms)

    # Bench & multi-metre capture against FCC-measured remotes:
    # SWN-ARCHANDSFREE worst-case (43.40 - 4.32 = 39.08 dBuV/m Peak @ 3 m) & nominal (43.40 dBuV/m @ 3 m),
    # and SWN-1900S worst-case (59.35 - 3.56 = 55.79 dBuV/m Peak @ 3 m)
    def _remote_eq_erms(e3_pk_dbuvm: float, dist_m: float, include_near_h: bool = True) -> float:
        e3_rms = ((10.0 ** (e3_pk_dbuvm / 20.0)) * 1.0e-6) / math.sqrt(2.0)
        if not include_near_h:
            return e3_rms * (3.0 / dist_m)
        nf = math.sqrt((1.0 + 1.0 / ((k_rad_m * dist_m) ** 2)) / (1.0 + 1.0 / ((k_rad_m * 3.0) ** 2)))
        return e3_rms * (3.0 / dist_m) * nf

    v_rxa_loop_05m_wc = k_rad_m * a_loop_m2 * _remote_eq_erms(43.40 - 4.32, 0.50) * q_l_a * div_ant_to_rxa
    v_rxa_loop_03m_wc = k_rad_m * a_loop_m2 * _remote_eq_erms(43.40 - 4.32, 0.30) * q_l_a * div_ant_to_rxa
    rx_a_loop_05m_margin_db = 20.0 * math.log10(v_rxa_loop_05m_wc / v_sens_a_rms)
    rx_a_loop_03m_margin_db = 20.0 * math.log10(v_rxa_loop_03m_wc / v_sens_a_rms)

    v_rxb_loop_025m_nom = k_rad_m * a_loop_m2 * _remote_eq_erms(43.40, 0.25) * q_l_b * div_ant_to_rxb
    v_rxb_loop_05m_1900s = k_rad_m * a_loop_m2 * _remote_eq_erms(59.35 - 3.56, 0.50) * q_l_b * div_ant_to_rxb
    rx_b_loop_025m_margin_db = 20.0 * math.log10(v_rxb_loop_025m_nom / v_sens_b_rms)
    rx_b_loop_05m_1900s_margin_db = 20.0 * math.log10(v_rxb_loop_05m_1900s / v_sens_b_rms)

    v_rxb_qwave_3m_wc = (
        (_remote_eq_erms(43.40 - 4.32, 3.0, include_near_h=False) * heff_qwave)
        * (r_p_load_b / math.hypot(r_qwave + r_p_load_b, x_qwave))
        * div_ant_to_rxb
    )
    v_rxb_qwave_10m_1900s = (
        (_remote_eq_erms(59.35 - 3.56, 10.0, include_near_h=False) * heff_qwave)
        * (r_p_load_b / math.hypot(r_qwave + r_p_load_b, x_qwave))
        * div_ant_to_rxb
    )
    rx_b_qwave_3m_margin_db = 20.0 * math.log10(v_rxb_qwave_3m_wc / v_sens_b_rms)
    rx_b_qwave_10m_1900s_margin_db = 20.0 * math.log10(v_rxb_qwave_10m_1900s / v_sens_b_rms)

    if "a455" in check_vkeys or "both" in check_vkeys:
        if rx_a_qwave_10m_margin_db < 6.0:
            errors.append(
                f"[a455] 10 m 22 dBuV/m RX via J301 quarter-wave fallback margin {rx_a_qwave_10m_margin_db:+.2f} dB < +6.0 dB"
            )
        if rx_a_loop_05m_margin_db < 6.0:
            errors.append(
                f"[a455] 0.50 m bench capture margin on AE301 printed loop {rx_a_loop_05m_margin_db:+.2f} dB < +6.0 dB"
            )
    if "biq" in check_vkeys or "both" in check_vkeys:
        if rx_b_loop_025m_margin_db < 6.0 or rx_b_loop_05m_1900s_margin_db < 6.0:
            errors.append(
                f"[biq] AE301 bench capture margin too low: {rx_b_loop_025m_margin_db:+.2f} dB (0.25m ARC) / "
                f"{rx_b_loop_05m_1900s_margin_db:+.2f} dB (0.50m 1900S)"
            )
        if rx_b_qwave_3m_margin_db < 0.0 or rx_b_qwave_10m_1900s_margin_db < 6.0:
            errors.append(
                f"[biq] J301 multi-metre RX margin too low: 3m ARC={rx_b_qwave_3m_margin_db:+.2f} dB, "
                f"10m 1900S={rx_b_qwave_10m_1900s_margin_db:+.2f} dB"
            )

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        print(f"BUDGETS FAILED: {len(errors)} issue(s).", file=sys.stderr)
        return 1

    print(
        f"BUDGETS PASS [power 3.3 V]: "
        f"a455 RX={pwr['a455_rx']['tot_typ']:.1f}/{pwr['a455_rx']['tot_max']:.1f} mA "
        f"TX={pwr['a455_tx']['tot_typ']:.1f}/{pwr['a455_tx']['tot_max']:.1f} mA, "
        f"biq RX={pwr['biq_rx']['tot_typ']:.1f}/{pwr['biq_rx']['tot_max']:.1f} mA "
        f"TX={pwr['biq_tx']['tot_typ']:.1f}/{pwr['biq_tx']['tot_max']:.1f} mA (typ/max, all <100 mA hdr & "
        f"<={max(d['ldo_in_max'] for d in pwr.values())/ldo_limit_ma*100.0:.1f}% of 500 mA ME6211, "
        f"U101 Pd_max={max(d['ldo_pd_max_mw'] for d in pwr.values()):.0f}/300 mW, "
        f"TX drv={bp['i_tx_drv_rms']*1e3:.2f} mArms)."
    )
    print(
        f"BUDGETS PASS [link 27.195 MHz]: "
        f"10m TX AE301={e_tx_10m_dbuvm:.2f} dBuV/m Pk (+{tx_margin_db:.2f} dB vs 17 dBuV/m; "
        f"eddy-derated {e_tx_10m_eddy_dbuvm:.2f} dBuV/m, +{tx_margin_eddy_db:.2f} dB; 3m={e_tx_3m_dbuvm:.2f} dBuV/m); "
        f"RX a455 (2 uVrms): 10m@22dBuV/m J301 lam/4={v_rxa_qwave_10m_rms*1e6:.2f} uVrms ({rx_a_qwave_10m_margin_db:+.2f} dB, "
        f"0.5m whip={v_rxa_w05_10m_rms*1e6:.2f} uVrms, loop={v_rxa_loop_10m_rms*1e9:.1f} nVrms), "
        f"AE301 bench 0.50m/0.30m={v_rxa_loop_05m_wc*1e6:.2f}/{v_rxa_loop_03m_wc*1e6:.2f} uVrms "
        f"({rx_a_loop_05m_margin_db:+.2f}/{rx_a_loop_03m_margin_db:+.2f} dB); "
        f"RX biq ({v_sens_b_rms*1e6:.1f} uVrms @10dB SNR): AE301 0.25m ARC={v_rxb_loop_025m_nom*1e6:.1f} uVrms "
        f"({rx_b_loop_025m_margin_db:+.2f} dB) / 0.50m 1900S={v_rxb_loop_05m_1900s*1e6:.1f} uVrms ({rx_b_loop_05m_1900s_margin_db:+.2f} dB), "
        f"J301 lam/4 3m ARC={v_rxb_qwave_3m_wc*1e6:.1f} uVrms ({rx_b_qwave_3m_margin_db:+.2f} dB) / "
        f"10m 1900S={v_rxb_qwave_10m_1900s*1e6:.0f} uVrms ({rx_b_qwave_10m_1900s_margin_db:+.2f} dB)."
    )
    return 0


def build_parser(vkeys: list[str] | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "keepout-proof", "budgets", "all"):
        p = sub.add_parser(name)
        p.add_argument("--variant", choices=vkeys if vkeys else None, default=None)
    sub.add_parser("spice")
    return parser


def main(argv: list[str] | None = None) -> int:
    manifest = load_manifest()
    args = build_parser(list(manifest["variants"].keys())).parse_args(argv)
    if args.command == "audit":
        return cmd_audit(manifest, resolve_variants(manifest, args.variant))
    if args.command == "keepout-proof":
        return cmd_keepout_proof(manifest, resolve_variants(manifest, args.variant))
    if args.command == "spice":
        return cmd_spice()
    if args.command == "budgets":
        return cmd_budgets(resolve_variants(manifest, args.variant))
    if args.command == "all":
        vkeys = resolve_variants(manifest, args.variant)
        rc = cmd_audit(manifest, vkeys)
        if rc != 0:
            return rc
        rc = cmd_keepout_proof(manifest, vkeys)
        if rc != 0:
            return rc
        try:
            spice_results = _run_all_spice()
        except (RuntimeError, subprocess.CalledProcessError) as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        rc = cmd_spice(precomputed=spice_results)
        if rc != 0:
            return rc
        return cmd_budgets(vkeys, precomputed=spice_results)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
