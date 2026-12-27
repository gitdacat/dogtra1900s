# Stackup, manufacturing outputs, and part verification

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers.

- [ ] **4-layer stackup and `.gbrjob` metadata (A, B, C)** — Confirm 4 copper layers at `1.6 mm` thickness with `In1.Cu` named `GND` and `In2.Cu` named `GND2`, and verify KiCad stackup and `variant-*/fab/*-job.gbrjob` dielectric and copper thicknesses match the intended fabricator:
  - **JLCPCB (`JLC04161H-7628`):** `0.2104 mm` prepreg, `1.065 mm` core, and `0.0152 mm` inner copper.
  - **PCBWay** ([multi-layer laminated structure](https://www.pcbway.com/multi-layer-laminated-structure.html)): outer 1 oz / inner 1 oz regular builds depend on inner residual copper, with 7628 prepreg about `0.1855 / 0.1785 / 0.1715 mm` post-lamination over a `1.030 mm` core. Do not reuse JLCPCB `JLC04161H-7628` thicknesses for PCBWay.
  - **Why:** Wrong stackup metadata can change impedance, plane spacing, and the fabricator's build.
- [ ] **Multi-source part validation (A, B, C)** — Cross-check parts against JLCPCB/LCSC or PCBWay and the manufacturer datasheet using [`hardware/parts.json`](../parts.json), `python3 hardware/tools/check_parts.py check --strict`, and the BOM, LCSC, and datasheet skills listed in [`INDEX.md`](INDEX.md):
  - Actively verify existing parts across independent primary sources and compare new parts before adding them; keep notes and source references when available and treat missing online verification as a blocking pre-order issue.
  - Record any specification conflict and its confirmed resolution in [`hardware/parts.json`](../parts.json) (backed by at least two independent primary source groups) and run `python3 hardware/tools/check_parts.py sync` so the resolution and use sites stay together in [`hardware/parts.md`](../parts.md) and `check_parts.py show`, preventing a later review from re-flagging a settled conflict.
  - Blacklist (`check_parts.py blacklist`) and do not use parts with unresolved conflicts, low datasheet confidence, or unacceptable tolerance.
  - **Why:** A catalog value, photo, or second source that disagrees with the needed package or electrical spec can put the wrong part on the board.
- [ ] **BOM identity and footprint match (A, B, C)** — Every fitted part has a verified in-stock LCSC number matching its value and footprint (zero empty LCSC fields on fitted rows; `.agents/skills/jlc-production-review/scripts/check_bom_cpl.py` passes on A, B, and C), and every intended DNP part matches [`hardware/parts.md`](../parts.md):
  - **JLCPCB:** Confirm LCSC number, MPN, value, and package.
  - **PCBWay turnkey:** Confirm MPN, value, and package.
  - **Why:** A missing or mismatched part identity blocks assembly or places the wrong package.
- [ ] **Unpopulated printed copper paste exclusion (A, B, C)** — Verify BOM/CPL-excluded bare copper features (printed 27.195 MHz loop pads, external wire-antenna pad, test pads, and open solder jumpers) and DNP crystal load capacitor pads omit `F.Paste` openings in the stencil Gerber.
  - **Check:** Inspect `F.Paste` / top stencil Gerbers and footprint pad definitions (`exclude_from_pos_files exclude_from_bom` items and DNP crystal load pads) to confirm zero solder-paste apertures exist on those pads.
  - **Criteria:** `pass` if `F.Paste` has zero apertures over those bare copper and DNP crystal-load pads; `fail` if paste openings appear on any of them.
  - **Why:** Unwanted solder paste on test pads, open jumpers, antenna copper, or crystal pads causes solder beads, bridged jumpers, or detuned RF/crystal stray capacitance.
- [ ] **Manufacturing exports and BOM/CPL formatting (A, B, C)** — Export and inspect Gerbers, drill files, `.gbrjob`, BOM, and CPL, and verify BOM/CPL consistency with `.agents/skills/jlc-production-review/scripts/check_bom_cpl.py` (production-review skill in [`INDEX.md`](INDEX.md)):
  - Exclude DNP footprints from CPL (`--exclude-dnp`) and mark them do-not-place on BOM upload.
  - Keep KiCad's Y-axis sign, select the fabricator's KiCad CPL import option when available, and visually confirm polarized / asymmetric package rotation offsets (`SOT-23` `+180°` convention and trimmer rotor chamfer) in the fabricator's 3D/2D assembly preview before checkout.
  - Keep BOM columns as `Comment,Designator,Footprint,LCSC,Qty,DNP`.
  - **Why:** A DNP part on the CPL, a flipped Y axis, a 180°-rotated SOT-23/trimmer, or an uninspected Gerber can assemble or fabricate the wrong board.
- [ ] **Solder-jumper defaults (A, B, C)** — Confirm default states before export:
  - Power-select solder jumper: pre-bridged on the header 3.3 V side.
  - Tuning solder jumpers: open.
  - Variant A IF discriminator bypass jumper: open.
  - **Why:** The wrong default can parallel two 3.3 V sources, add unintended loop loading, or connect the unused discriminator.
