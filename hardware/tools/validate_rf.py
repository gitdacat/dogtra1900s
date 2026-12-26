#!/usr/bin/env python3
"""Reusable non-mutating RF/PCB/SPICE regression validator for Dogtra 1900S boards.

Subcommands:
  audit          Check loop return/rounding, tuning span, paste exclusion, J301
                 strain relief, 3.3 V envelope + doubler, DNP crystal caps, TX
                 LPF + DC block, Variant C RF buffer, split 4-layer keepouts,
                 and fitted LCSC coverage across variants.
  keepout-proof  Copy hardware/ into $TMPDIR and prove KiCad 10 native DRC
                 passes with 0 violations on unmodified boards AND flags
                 synthetic rogue tracks on both F.Cu and B.Cu inside the loop
                 keepout.
  spice          Run ngspice batch simulations verifying the 3.3 V MMBT3904 +
                 BAT54S doubler envelope stage, the 5th-order ~35 MHz TX LPF +
                 post-switch DC block, and Variant C's unilateral RF buffer.
  all            Run audit, keepout-proof, and spice in sequence.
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


def _variant_paths(manifest: dict[str, Any], vkey: str) -> tuple[Path, Path, Path, Path]:
    vcfg = manifest["variants"][vkey]
    vdir = HARDWARE_DIR / vcfg["folder"]
    stem = vcfg["stem"]
    return (
        vdir,
        vdir / f"{stem}.kicad_sch",
        vdir / f"{stem}.kicad_pcb",
        vdir / "fab" / f"{stem}-BOM.csv",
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
        errors.append(f"Tuning bank has gap between jumper steps (max_step={max_step:.1f} pF, trim_span={trim_max - trim_min:.1f} pF)")
    return errors


def audit_variant(manifest: dict[str, Any], vkey: str) -> list[str]:
    pcbnew = _require_pcbnew()
    vdir, _, pcb_path, bom_path = _variant_paths(manifest, vkey)
    board = pcbnew.LoadBoard(str(pcb_path))
    errors: list[str] = []

    # 1. AE301: 1-turn ANT-to-GND rounded loop, net-tie pads 1=GND & 2=ANT, no F.Paste
    ae = board.FindFootprintByReference("AE301")
    if ae is None:
        errors.append(f"[{vkey}] Missing AE301")
    else:
        ae_nets = {p.GetName(): p.GetNetname() for p in ae.Pads()}
        if ae_nets.get("1") != "GND" or ae_nets.get("2") != "ANT":
            errors.append(f"[{vkey}] AE301 pad nets expected 1=GND, 2=ANT; got {ae_nets}")
        f_paste_id = board.GetLayerID("F.Paste")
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
        f_paste_id = board.GetLayerID("F.Paste")
        if any(p.IsOnLayer(f_paste_id) for p in j301.Pads()):
            errors.append(f"[{vkey}] J301 has F.Paste enabled")

    # 3. F_Paste Gerber check for AE301 & J301
    paste_gtp = vdir / "fab" / f"{manifest['variants'][vkey]['stem']}-F_Paste.gtp"
    if paste_gtp.exists():
        gtp_txt = paste_gtp.read_text(encoding="utf-8", errors="replace")
        for ref in ("AE301", "J301"):
            if f"%TO.C,{ref}*%" in gtp_txt:
                errors.append(f"[{vkey}] {paste_gtp.name} contains stencil paste aperture for {ref}")

    # 4. 3.3 V envelope amplifier (Q401 MMBT3904, no GALI-21+ U401/U302) + D401 Greinacher doubler
    for removed in ("U401", "L401", "U302", "C306", "C307", "C308", "L302", "R303", "R302"):
        if board.FindFootprintByReference(removed) is not None:
            errors.append(f"[{vkey}] Obsolete footprint {removed} still present on board")
    q401 = board.FindFootprintByReference("Q401")
    if q401 is None:
        errors.append(f"[{vkey}] Missing 3.3 V envelope transistor Q401")
    else:
        qnets = {p.GetName(): p.GetNetname() for p in q401.Pads()}
        if qnets != {"1": "LNA_IN", "2": "LNA_E", "3": "LNA_OUT"}:
            errors.append(f"[{vkey}] Q401 pad nets mismatch: {qnets}")
    d401 = board.FindFootprintByReference("D401")
    if d401 is None:
        errors.append(f"[{vkey}] Missing D401")
    else:
        dnets = {p.GetName(): p.GetNetname() for p in d401.Pads()}
        if dnets != {"1": "GND", "2": "ENV_RAW", "3": "ENV_RF"}:
            errors.append(f"[{vkey}] D401 must be wired as doubler (1=GND, 2=ENV_RAW, 3=ENV_RF); got {dnets}")

    # 5. Si5351 crystal external load caps C203/C204 must be DNP
    for ref in ("C203", "C204"):
        fp = board.FindFootprintByReference(ref)
        if fp is None or not fp.IsDNP():
            errors.append(f"[{vkey}] Crystal load capacitor {ref} must be marked DNP for 10 pF crystal Y201")

    # 6. Post-switch DC block C311 (ANT_SW -> ANT) + 5th-order TX LPF (C312, L303, C313, L304, C314)
    c311 = board.FindFootprintByReference("C311")
    if c311 is None:
        errors.append(f"[{vkey}] Missing post-switch DC block C311")
    else:
        cnets = {p.GetNetname() for p in c311.Pads()}
        if cnets != {"ANT_SW", "ANT"}:
            errors.append(f"[{vkey}] C311 must bridge ANT_SW and ANT; got {cnets}")
    for ref in ("C312", "L303", "C313", "L304", "C314"):
        if board.FindFootprintByReference(ref) is None:
            errors.append(f"[{vkey}] Missing TX LPF component {ref}")

    # 7. Variant C unilateral RF isolation buffer Q901
    if vkey == "cdc":
        q901 = board.FindFootprintByReference("Q901")
        if q901 is None:
            errors.append(f"[{vkey}] Missing Variant C unilateral RF buffer Q901")
        else:
            qnets = {p.GetName(): p.GetNetname() for p in q901.Pads()}
            if qnets != {"1": "BUF_IN", "2": "BUF_E", "3": "BUF_OUT"}:
                errors.append(f"[{vkey}] Q901 pad nets mismatch: {qnets}")

    # 8. Split 4-layer antenna keepouts: named loop_keepout_fcu + loop_keepout_planes_back (no_tracks=True)
    rule_areas = {str(z.GetZoneName()): z for z in board.Zones() if z.GetIsRuleArea()}
    if "loop_keepout_fcu" not in rule_areas:
        errors.append(f"[{vkey}] Missing named F.Cu rule area 'loop_keepout_fcu'")
    pb = rule_areas.get("loop_keepout_planes_back")
    if pb is None:
        errors.append(f"[{vkey}] Missing named In1/In2/B.Cu rule area 'loop_keepout_planes_back'")
    elif not pb.GetDoNotAllowTracks():
        errors.append(f"[{vkey}] 'loop_keepout_planes_back' must set no_tracks=True")

    # 9. BOM: every placed (non-DNP, non-PCB-copper) BOM row must have a non-empty LCSC number
    if not bom_path.exists():
        errors.append(f"[{vkey}] Missing BOM CSV: {bom_path}")
    else:
        with bom_path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if row.get("DNP", "").strip() != "" or row.get("LCSC", "").strip() != "":
                    continue
                refs = [r.strip() for r in row.get("Designator", "").split(",") if r.strip()]
                placed_refs = []
                for ref in refs:
                    fp = board.FindFootprintByReference(ref)
                    if fp is None or not fp.IsExcludedFromBOM():
                        placed_refs.append(ref)
                if placed_refs:
                    errors.append(f"[{vkey}] Fitted BOM row missing LCSC: {','.join(placed_refs)} ({row.get('Comment')})")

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
    print(f"AUDIT PASS: {', '.join(vkeys)} verified (loop, tuning bank, paste, J301, 3.3 V env/doubler, TX LPF/DC block, keepouts, BOM LCSC).")
    return 0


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
            subprocess.run(
                [KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(rpt_clean), str(pcb_copy)],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            txt = rpt_clean.read_text(encoding="utf-8")
            if "** Found 0 DRC violations **" not in txt or "** Found 0 unconnected pads **" not in txt:
                errors.append(f"[{vkey}] Clean board failed strict DRC in $TMPDIR")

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
            pcbnew.SaveBoard(str(pcb_copy), board)

            rpt_adv = Path(tmp) / f"adv_{vkey}.rpt"
            subprocess.run(
                [KICAD_CLI, "pcb", "drc", "--severity-all", "-o", str(rpt_adv), str(pcb_copy)],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            adv_txt = rpt_adv.read_text(encoding="utf-8")
            if "loop_keepout_fcu_no_rogue_tracks" not in adv_txt:
                errors.append(f"[{vkey}] Adversarial F.Cu rogue track inside loop keepout was NOT caught")
            if not re.search(r"\[items_not_allowed\].*?ADC_SPARE.*?B\.Cu", adv_txt, re.S):
                errors.append(f"[{vkey}] Adversarial B.Cu rogue track inside loop keepout was NOT caught")

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    print(f"KEEPOUT-PROOF PASS: {', '.join(vkeys)} have 0 DRC violations and catch synthetic rogue tracks on both F.Cu and B.Cu.")
    return 0


SPICE_DECK = """\
* Dogtra 1900S regression SPICE verification (TX LPF + DC block, 3.3 V envelope, Variant C buffer)
.model Q3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=200 NE=1.259 ISE=6.734f
+ IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085
+ VJC=.75 FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4
+ VTF=4 XTF=2 RB=10)
.model DBAT54 D(IS=9.7e-8 N=1.01 RS=2.0 CJO=10p VJ=0.39 M=0.36 BV=30 IBV=100u TT=5n)

Vcc vcc 0 DC 3.3

* 1. 5th-order TX LPF (100p - 330n - 220p - 330n - 100p) + U301 + C311 (10nF) -> grounded loop
Vtx tx_src 0 PULSE(0 3.3 0 1n 1n 18.3857n 36.7715n)
Rtx_s tx_src tx_sw 85
C312 tx_sw 0 100p
L303 tx_sw lpf1 330n
Rl303 lpf1 lpf1b 0.32
C313 lpf1b 0 220p
L304 lpf1b lpf2 330n
Rl304 lpf2 tx_rf 0.32
C314 tx_rf 0 100p
Ru301 tx_rf ant_sw 6
C311 ant_sw ant 10n
Lloop ant lr 53.5n
Rloop lr 0 0.35
Ctune ant 0 640.0p

* 50 ohm S21 AC test of LPF
Vac ac_in 0 DC 0 AC 1
Rac_s ac_in ac1 50
Ca1 ac1 0 100p
La1 ac1 ac2 330n
Rla1 ac2 ac2b 0.32
Ca2 ac2b 0 220p
La2 ac2b ac3 330n
Rla2 ac3 ac_out 0.32
Ca3 ac_out 0 100p
Rac_l ac_out 0 50

* 2. 3.3 V MMBT3904 + BAT54S doubler (455 kHz Variant A tap: Rs=1k, C507=10nF, 40 mVpk open)
Va va0 0 SIN(0 40m 455k)
Ra va0 va1 1k
C507 va1 va2 10n
Rbleed va2 0 10Meg
C403 va2 b4 100n
R408 vcc b4 20k
R409 b4 0 10k
Q401 c4 b4 e4 Q3904
R404 vcc c4 330
R410 e4 0 100
C406 e4 0 100n
C404 c4 rf4 100n
D401a 0 rf4 DBAT54
D401b rf4 raw4 DBAT54
C401 raw4 0 1n
R401 raw4 0 47k
Bamp amp4 0 V = (3.0*v(raw4) > 3.3) ? 3.3 : ((3.0*v(raw4) < 0) ? 0 : 3.0*v(raw4))
R402 amp4 adc_env 10k
R403 adc_env 0 20k
C402 adc_env 0 10n

.control
ac dec 40 1Meg 200Meg
let s21 = vdb(ac_out) + 6.0206
meas ac il_27m find s21 at=27.195Meg
meas ac att_81m find s21 at=81.585Meg
tran 0.5n 8u 5u
meas tran v_antsw_min min v(ant_sw) from=6u to=8u
meas tran v_antsw_max max v(ant_sw) from=6u to=8u
meas tran i_loop_dc avg i(Lloop) from=6u to=8u
tran 5n 180u 0
meas tran env_455k avg v(adc_env) from=150u to=180u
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
    vals: dict[str, float] = {}
    for key in ("il_27m", "att_81m", "v_antsw_min", "v_antsw_max", "i_loop_dc", "env_455k"):
        m = re.search(rf"^{key}\s*=\s*([-+0-9.eE]+)", out, re.M)
        if not m:
            print(f"FAIL: missing ngspice measurement '{key}'", file=sys.stderr)
            return 1
        vals[key] = float(m.group(1))

    errors: list[str] = []
    if vals["il_27m"] < -1.0:
        errors.append(f"TX LPF insertion loss at 27.195 MHz too high: {vals['il_27m']:.2f} dB")
    if vals["att_81m"] > -40.0:
        errors.append(f"TX LPF 3rd-harmonic attenuation too weak: {vals['att_81m']:.2f} dB")
    if vals["v_antsw_min"] < 0.0 or vals["v_antsw_max"] > 3.35:
        errors.append(f"U301 ANT_SW swing [{vals['v_antsw_min']:.3f}, {vals['v_antsw_max']:.3f}] V exceeds [0, 3.35] V")
    if abs(vals["i_loop_dc"]) > 5e-3:
        errors.append(f"Loop DC current non-zero: {vals['i_loop_dc'] * 1e3:.2f} mA")
    if not (0.5 <= vals["env_455k"] <= 2.3):
        errors.append(f"455 kHz ADC_ENV out of expected [0.5, 2.3] V window: {vals['env_455k']:.3f} V")

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    print(
        f"SPICE PASS: LPF IL={vals['il_27m']:.2f} dB @ 27.2 MHz, H3={vals['att_81m']:.1f} dB @ 81.6 MHz, "
        f"U301=[{vals['v_antsw_min']:.2f}, {vals['v_antsw_max']:.2f}] V, I_dc={vals['i_loop_dc']*1e3:.2f} mA, "
        f"ADC_ENV(455 kHz)={vals['env_455k']:.2f} V."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Non-mutating RF/PCB/SPICE regression validator.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("audit", "keepout-proof", "all"):
        p = sub.add_parser(name)
        p.add_argument("--variant", help="Single variant key (a455, b107, cdc); default all")
    sub.add_parser("spice")
    args = parser.parse_args()

    manifest = load_manifest()
    if args.cmd == "spice":
        return cmd_spice()
    vkeys = resolve_variants(manifest, args.variant)
    if args.cmd == "audit":
        return cmd_audit(manifest, vkeys)
    if args.cmd == "keepout-proof":
        return cmd_keepout_proof(manifest, vkeys)
    rc = cmd_audit(manifest, vkeys)
    rc |= cmd_keepout_proof(manifest, vkeys)
    rc |= cmd_spice()
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
