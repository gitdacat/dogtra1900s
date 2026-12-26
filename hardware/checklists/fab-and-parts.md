# Stackup, manufacturing outputs, and part verification

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers.

- [ ] **4-layer stackup and `.gbrjob` metadata (A, B, C)** — Confirm 4 copper layers at `1.6 mm` thickness with `In1.Cu` named `GND` and `In2.Cu` named `GND2`, and verify KiCad stackup and `variant-*/fab/*-job.gbrjob` dielectric and copper thicknesses match the intended fabricator:
  - **JLCPCB (`JLC04161H-7628`):** `0.2104 mm` prepreg, `1.065 mm` core, and `0.0152 mm` inner copper.
  - **PCBWay** ([multi-layer laminated structure](https://www.pcbway.com/multi-layer-laminated-structure.html)): outer 1 oz / inner 1 oz regular builds depend on inner residual copper, with 7628 prepreg about `0.1855 / 0.1785 / 0.1715 mm` post-lamination over a `1.030 mm` core. Do not reuse JLCPCB `JLC04161H-7628` thicknesses for PCBWay.
  - **Why:** Wrong stackup metadata can change impedance, plane spacing, and the fabricator's build.
- [ ] **Multi-source part validation (A, B, C)** — Cross-check parts against more than one independent source using the BOM, LCSC, and datasheet skills listed in [`INDEX.md`](INDEX.md):
  - Check existing parts across independent sources and compare new parts before adding them.
  - Resolve any specification conflict and record it at the use site in [`hardware/parts.md`](../parts.md) or [`docs/reference/part-specs/INDEX.md`](../../docs/reference/part-specs/INDEX.md) so a later review does not re-flag a settled conflict.
  - Do not use parts with unresolved conflicts.
  - **Why:** A catalog value, photo, or second source that disagrees with the needed package or electrical spec can put the wrong part on the board.
- [ ] **BOM identity and footprint match (A, B, C)** — Every fitted part and every retained DNP fallback footprint matches its PCB footprint and [`hardware/parts.md`](../parts.md), with zero missing part identifiers and resolved multi-source conflicts recorded at the use site:
  - **JLCPCB:** Confirm LCSC number, MPN, value, and package (`pass`/`fail`: `0` missing LCSC numbers across all fitted parts and all retained DNP fallback footprints).
  - **PCBWay turnkey:** Confirm MPN, value, and package (`pass`/`fail`: `0` missing MPNs across all fitted parts and all retained DNP fallback footprints).
  - **Conflict log:** Any resolved multi-source catalog discrepancy is recorded at the use site in [`hardware/parts.md`](../parts.md) or [`docs/reference/part-specs/INDEX.md`](../../docs/reference/part-specs/INDEX.md).
  - **Why:** A missing LCSC/MPN or mismatched part identity blocks assembly, drops fallback footprints, or places the wrong package.
- [ ] **Unpopulated printed copper paste exclusion (A, B, C)** — Verify BOM/CPL-excluded bare copper features (printed 27.195 MHz loop pads, external wire-antenna pad, test pads, and open solder jumpers) omit `F.Paste` openings in the stencil Gerber.
  - **Check:** Inspect `F.Paste` / top stencil Gerbers and footprint pad definitions (`exclude_from_pos_files exclude_from_bom` items) to confirm zero solder-paste apertures exist on unpopulated bare copper features.
  - **Criteria:** `pass` if `F.Paste` has zero apertures over those bare copper features; `fail` if paste openings appear on any unpopulated copper feature.
  - **Why:** Unwanted solder paste on test pads, open jumpers, or antenna copper causes solder beads, bridged jumpers, or detuned copper.
- [ ] **Manufacturing exports and BOM/CPL formatting (A, B, C)** — Export and inspect Gerbers, drill files, `.gbrjob`, BOM, and CPL, and verify BOM/CPL consistency with the production-review skill in [`INDEX.md`](INDEX.md):
  - Exclude DNP footprints from CPL (`--exclude-dnp`) and mark them do-not-place on BOM upload.
  - Keep KiCad's Y-axis sign and select the fabricator's KiCad CPL import option when available.
  - Keep BOM columns as `Comment,Designator,Footprint,LCSC,Qty,DNP`.
  - **Why:** A DNP part on the CPL, a flipped Y axis, or an uninspected Gerber can assemble or fabricate the wrong board.
- [ ] **Solder-jumper defaults (A, B, C)** — Confirm default states before export:
  - Power-select solder jumper: pre-bridged on the header 3.3 V side.
  - Tuning solder jumpers: open.
  - Variant A IF discriminator bypass jumper: open.
  - **Why:** The wrong default can parallel two 3.3 V sources, add unintended loop loading, or connect the unused discriminator.
