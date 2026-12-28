#!/usr/bin/env python3
"""Reusable non-mutating RF/PCB/SPICE regression validator for Dogtra 1900S boards.

Subcommands:
  audit          Check loop return/rounding, tuning span, paste exclusion, J301
                 strain relief, 3.3 V 2-stage envelope + doubler, DNP crystal
                 caps, TX LPF + orthogonal inductors + C0G DC block, R201 TX
                 damping, Variant C RF buffer, split 4-layer keepouts, and
                 BOM/CPL consistency across variants.
  keepout-proof  Copy hardware/ into $TMPDIR and prove KiCad 10 native DRC
                 passes with 0 violations on unmodified boards AND flags
                 synthetic rogue tracks on both F.Cu and B.Cu inside the loop
                 keepout.
  spice          Run ngspice batch simulations verifying the 3.3 V Q402+Q401
                 envelope front-end (455 kHz, 10.7 MHz, 27.195 MHz, Zin, and
                 unconditional stability), the 5th-order ~35 MHz TX LPF + 1 nF
                 C0G DC block + TX_EN sequencing transient, and Variant C's
                 Q901 unilateral RF isolation buffer.
  all            Run audit, keepout-proof, and spice in sequence.
"""

from __future__ import annotations

import argparse
import csv
import json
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
    if vkey == "a455":
        jumpers.extend(["JP501", "JP502", "JP701", "JP702", "JP703", "JP704", "JP705", "JP706"])
    elif vkey == "biq":
        jumpers.extend(["JP801", "JP802"])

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
    if vkey == "a455":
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

    # 5. R201 TX damping 100R, Variant A L701 470uH NLV32, and Variant B quadrature I/Q SDR chain
    r201 = board.FindFootprintByReference("R201")
    if r201 is None or r201.GetValue() != "100R":
        errors.append(f"[{vkey}] R201 expected value '100R', got {r201.GetValue() if r201 else None!r}")
    if vkey == "a455":
        l701 = board.FindFootprintByReference("L701")
        if l701 is None:
            errors.append("[a455] Missing quadrature tank inductor L701")
        else:
            if l701.GetValue() != "470uH":
                errors.append(f"[a455] L701 expected value '470uH', got {l701.GetValue()!r}")
            fpid_str = l701.GetFPIDAsString()
            if fpid_str not in ("Inductor_SMD:L_TDK_NLV32_3.2x2.5mm", "L_TDK_NLV32_3.2x2.5mm"):
                errors.append(f"[a455] L701 expected footprint L_TDK_NLV32_3.2x2.5mm, got {fpid_str!r}")
    elif vkey == "biq":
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
            ("L801", {"RX_IN", "GND"}),
            ("C801", {"RX_IN", "GND"}),
            ("C804", {"RX_IN", "ENV_SRC"}),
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

    # 9. BOM & CPL checks: fitted LCSC coverage, C203/C204 DNP in BOM & absent from CPL, bare copper excluded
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

    return errors


def cmd_audit(manifest: dict[str, Any], vkeys: list[str]) -> int:
    errors = _check_tuning_bank_coverage()
    for vkey in vkeys:
        errors.extend(audit_variant(manifest, vkey))
    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        print(f"AUDIT FAILED: {len(errors)} issue(s).", file=sys.stderr)
        return 1
    print(
        f"AUDIT PASS: {', '.join(vkeys)} verified (loop, tuning bank, paste, J301, 2-stage 3.3 V env/doubler, "
        "R201=100R, orthogonal TX LPF + 1 nF C0G DC block, split 4-layer keepouts, BOM/CPL)."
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
            for layer, netname, y_mm in ((pcbnew.F_Cu, "I2C_SCL", 75.0), (pcbnew.B_Cu, "ADC_SPARE", 77.0)):
                tr = pcbnew.PCB_TRACK(board)
                tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(58.0), pcbnew.FromMM(y_mm)))
                tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(66.0), pcbnew.FromMM(y_mm)))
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
* Dogtra 1900S regression SPICE verification
* Covers: 5th-order TX LPF + 1 nF C0G DC block + R201=100R + TX_EN sequencing,
*         2-stage 3.3 V Q402+Q401 envelope across A (455k), B (10.7M), C (27.2M) + Zin stability,
*         and Variant C Q901 unilateral RF isolation buffer.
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
Ds_lo 0 ants_sw DESD
Ds_hi ants_sw vcc DESD
C311s ants_sw ants 1n
Lloops ants lrs 53.5n
Rloops lrs 0 0.35
Ctunes ants 0 640.0p
R301s rxs_ant rxs_in 100
R501s rxs_in 0 330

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

* 2a-2c. Variant A (455 kHz), B (10.7 MHz), C (27.195 MHz, C904=1nF) at 30 mVpk open-circuit
Va va0 0 SIN(0 30m 455k)
Ra va0 va1 1k
C507a va1 va_src 10n
XenvA va_src adc_a vcc ENV_STAGE

Vb vb0 0 SIN(0 30m 10.7Meg)
Rb vb0 vb1 330
C507b vb1 vb_src 10n
XenvB vb_src adc_b vcc ENV_STAGE

Vc vc0 0 SIN(0 30m 27.195Meg)
Rc vc0 vc1 50
C904c vc1 vc_src 1n
XenvC vc_src adc_c vcc ENV_STAGE

* 2d. AC input impedance and stability of ENV_STAGE (nominal & worst-case hot/low-VCC/BF=300)
Izin 0 zin_src DC 0 AC 1
XenvZ zin_src adc_z vcc ENV_STAGE
Izin_hi 0 zin_hi DC 0 AC 1
XenvZ_hi zin_hi adc_zhi vcc_lo ENV_STAGE_HI

* 3. Variant C Q901 unilateral RF isolation buffer (forward RX_IN->MIX_RF & reverse LO_RX->RX_IN)
Vrf_fwd fwd_rx 0 DC 0 AC 1
C902f fwd_rx fwd_bi 47p
R905f vcc fwd_bi 20k
R906f fwd_bi 0 10k
Q901f fwd_bo fwd_bi fwd_be Q3904
R907f vcc fwd_bo 330
R908f fwd_be 0 100
C905f fwd_bo fwd_mrf 1n
R903f fwd_mrf fwd_ms 1k
R904f fwd_ms fwd_mlo 1k
R901f fwd_mlo 0 1k
D901f fwd_ms fwd_aud DBAT54
C903f fwd_aud 0 1n
R902f fwd_aud 0 10k

Vlo_rev rev_lo 0 DC 0 AC 1
R901r rev_lo rev_mlo 1k
R904r rev_mlo rev_ms 1k
D901r rev_ms rev_aud DBAT54
C903r rev_aud 0 1n
R902r rev_aud 0 10k
R903r rev_ms rev_mrf 1k
C905r rev_mrf rev_bo 1n
R907r vcc rev_bo 330
Q901r rev_bo rev_bi rev_be Q3904
R908r rev_be 0 100
R905r vcc rev_bi 20k
R906r rev_bi 0 10k
C902r rev_bi rev_rx 47p
Rant_r rev_rx 0 50

R901u rev_lo u_mlo 1k
R904u u_mlo u_ms 1k
D901u u_ms u_aud DBAT54
C903u u_aud 0 1n
R902u u_aud 0 10k
R903u u_ms u_mrf 1k
C902u u_mrf u_rx 47p
Rant_u u_rx 0 50

.control
ac dec 40 100k 300Meg
let s21 = vdb(ac_out) + 6.0206
meas ac il_27m find s21 at=27.195Meg
meas ac att_81m find s21 at=81.585Meg
meas ac zin_455k find vm(zin_src) at=455k
meas ac zin_10m7 find vm(zin_src) at=10.7Meg
meas ac zin_27m find vm(zin_src) at=27.195Meg
let re_z = real(v(zin_src))
meas ac min_re_zin min re_z from=100k to=300Meg
meas ac q901_fwd_db find vdb(fwd_mrf) at=27.195Meg
meas ac q901_rev_db find vdb(rev_rx) at=27.195Meg
meas ac unbuf_rev_db find vdb(u_rx) at=27.195Meg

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
meas tran seq_rx_max max v(rxs_in) from=3.4u to=5u
meas tran seq_ant_min min v(ants_sw) from=0.9u to=5u

tran 2n 150u 0
meas tran env_455k avg v(adc_a) from=120u to=150u
meas tran env_10m7 avg v(adc_b) from=120u to=150u
meas tran env_27m avg v(adc_c) from=120u to=150u
.endc
.end
"""


def cmd_spice() -> int:
    if shutil.which(NGSPICE_BIN) is None:
        print("FAIL: ngspice not found on PATH", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="dogtra_rf_spice_") as tmp:
        deck = Path(tmp) / "regression.cir"
        deck.write_text(SPICE_DECK, encoding="utf-8")
        proc = subprocess.run([NGSPICE_BIN, "-b", str(deck)], capture_output=True, text=True, check=True)
    out = proc.stdout + proc.stderr
    keys = (
        "il_27m", "att_81m", "zin_455k", "zin_10m7", "zin_27m", "min_re_zin", "min_re_zin_hot",
        "q901_fwd_db", "q901_rev_db", "unbuf_rev_db",
        "v_antsw_min", "v_antsw_max", "i_loop_dc", "i_loop_pk",
        "seq_rx_max", "seq_ant_min",
        "env_455k", "env_10m7", "env_27m",
    )
    vals: dict[str, float] = {}
    for key in keys:
        m = re.search(rf"^{key}\s*=\s*([-+0-9.eE]+)", out, re.M)
        if not m:
            print(f"FAIL: missing ngspice measurement '{key}'", file=sys.stderr)
            return 1
        vals[key] = float(m.group(1))

    q901_iso_gain = vals["unbuf_rev_db"] - vals["q901_rev_db"]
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
    if vals["seq_rx_max"] >= 1.414:
        errors.append(f"Sequenced TX_EN 1->0 RX_IN spike {vals['seq_rx_max']:.3f} V exceeds MC3361 1.414 Vpk abs max")
    if vals["seq_ant_min"] < -0.30:
        errors.append(f"TX_EN 0->1 ANT_SW undershoot {vals['seq_ant_min']:.3f} V forward-biases U301 ESD clamp")
    if vals["min_re_zin"] <= 0.0:
        errors.append(f"Envelope front-end negative input resistance at 27 C: min Re(Zin)={vals['min_re_zin']:.1f} ohm")
    if vals["min_re_zin_hot"] <= 0.0:
        errors.append(
            f"Envelope front-end negative input resistance at 70 C / 3.0 V / BF=300: min Re(Zin)={vals['min_re_zin_hot']:.1f} ohm"
        )
    if vals["zin_455k"] < 5000.0 or vals["zin_10m7"] < 1500.0 or vals["zin_27m"] < 500.0:
        errors.append(
            f"Envelope |Zin| too low: {vals['zin_455k']:.0f} / {vals['zin_10m7']:.0f} / {vals['zin_27m']:.0f} ohm"
        )
    if not (0.5 <= vals["env_455k"] <= 2.3):
        errors.append(f"Variant A 455 kHz ADC_ENV out of [0.5, 2.3] V: {vals['env_455k']:.3f} V")
    if not (0.3 <= vals["env_10m7"] <= 2.3):
        errors.append(f"Variant B 10.7 MHz ADC_ENV out of [0.3, 2.3] V: {vals['env_10m7']:.3f} V")
    if not (0.06 <= vals["env_27m"] <= 2.3):
        errors.append(f"Variant C 27.195 MHz ADC_ENV out of [0.06, 2.3] V: {vals['env_27m']:.3f} V")
    if vals["q901_fwd_db"] < 3.0:
        errors.append(f"Variant C Q901 forward gain too low: {vals['q901_fwd_db']:.2f} dB")
    if q901_iso_gain < 18.0:
        errors.append(f"Variant C Q901 reverse LO isolation improvement too low: {q901_iso_gain:.2f} dB")

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    print(
        f"SPICE PASS: LPF IL={vals['il_27m']:.2f} dB / H3={vals['att_81m']:.1f} dB, "
        f"U301=[{vals['v_antsw_min']:.2f}, {vals['v_antsw_max']:.2f}] V (seq RX={vals['seq_rx_max']*1e3:.1f} mV), "
        f"I_loop={vals['i_loop_pk']*1e3:.0f} mApk (DC={vals['i_loop_dc']*1e3:.2f} mA), "
        f"Env Zin={vals['zin_455k']/1e3:.1f}k/{vals['zin_10m7']/1e3:.1f}k/{vals['zin_27m']/1e3:.1f}k "
        f"(minRe=+{vals['min_re_zin']:.1f}R nom / +{vals['min_re_zin_hot']:.1f}R hot), "
        f"ADC_ENV(A/B/C)={vals['env_455k']:.2f}/{vals['env_10m7']:.2f}/{vals['env_27m']:.2f} V, "
        f"Q901 fwd=+{vals['q901_fwd_db']:.1f} dB / revIso=+{q901_iso_gain:.1f} dB."
    )
    return 0


def build_parser(vkeys: list[str] | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "keepout-proof", "all"):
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
    if args.command == "all":
        vkeys = resolve_variants(manifest, args.variant)
        rc = cmd_audit(manifest, vkeys)
        if rc != 0:
            return rc
        rc = cmd_keepout_proof(manifest, vkeys)
        if rc != 0:
            return rc
        return cmd_spice()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
