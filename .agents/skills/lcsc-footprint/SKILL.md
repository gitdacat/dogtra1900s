---
name: lcsc-footprint
description: Download and use the LCSC/EasyEDA footprint and 3D model for a purchased capture-board part. Use when choosing, checking, or replacing a footprint, when adopting LCSC footprints onto a board, when an LCSC package may differ from a generic KiCad library footprint, or when a realistic 3D model is needed. Triggers: LCSC footprint, EasyEDA footprint, 3D model, package mismatch, Cxxxxx footprint.
---

# LCSC footprints and 3D models

Every purchased part uses a datasheet-checked footprint and 3D model derived from the LCSC number that will be assembled (including standard passives and standard IC packages). A generic KiCad library footprint is a package-family land pattern, and the assembled LCSC part can have a different body, pad count, pitch, pin-1 orientation, or height.

## This repository

- Read `AGENTS.md`, `docs/tools.md`, `hardware/parts.md`, and `docs/reference/part-specs/README.md` first.
- Work on one variant at a time.
- Do not change schematics, PCBs, or fabrication outputs unless the current task asks for that change.
- Use the committed KiCad 10 footprints in `hardware/lib/lcsc.pretty/` first. Download again only when a BOM LCSC number is missing or a refresh is requested.
- Download fresh copies into `$TMPDIR` during a review. Write into `hardware/lib/lcsc.pretty/` only when the current task asks to update that library.
- Do not commit downloaded EasyEDA STEP/WRL files. Redistribution terms for those models are not clear. Keep them local.
- Printed copper with no purchased part (`ANT_LOOP_27MHz`, `WIRE_PAD`, test pads, solder jumpers) stays a custom `dogtra:` footprint.
- If EasyEDA has no data for an LCSC number, keep or draw a custom `dogtra:` footprint from the datasheet. Do not invent pad geometry.
- `easyeda2kicad` is the approved tool for this download. It is AGPL-3.0 and is installed separately; this repository does not vendor it.

## Install

```sh
python3 -m pip install easyeda2kicad
python3 -m easyeda2kicad --help
```

If `easyeda2kicad` is not on `PATH` (for example after a `--user` install into `$HOME/.local/bin`, or inside a virtual environment / KiCad's bundled Python), invoke it as `python3 -m easyeda2kicad`. On Python distributions enforcing PEP 668 (`externally-managed-environment`), install into a virtual environment or with `pipx`.

## Committed library

Downloaded BOM footprints live in [`hardware/lib/lcsc.pretty/`](../../../hardware/lib/lcsc.pretty/README.md). Each `<LCSC>.kicad_mod` file is upgraded to KiCad 10 `(footprint ...)` format via `kicad-cli fp upgrade` and patched by `fetch_bom_footprints.py` to strip 3D model paths and fix systematic `easyeda2kicad` defects:

- `(attr through_hole)` corrected to `(attr smd)` when all pads are SMD (e.g., `C19191232`, `C3193259`, `C42392418`).
- EasyEDA Layer 99 body outline moved from `F.CrtYd` to `F.Fab` (`0.12 mm` stroke) and replaced by a pad- and body-enclosing `F.CrtYd` rectangle (`0.25 mm` margin, `0.05 mm` stroke).
- Tiny EasyEDA corner origin dots (`r <= 0.06 mm`, `width <= 0.10 mm`) and degenerate zero-area polygons removed; remaining `F.SilkS` strokes clamped to at least `0.15 mm`.
- Pad copper geometry, pad numbers, drill sizes, and 0° orientation are preserved verbatim from EasyEDA for datasheet inspection.

Refresh or patch that library only when a task asks for it:

```sh
# Refresh all BOM LCSC IDs (exits non-zero if any BOM ID has no EasyEDA data)
python3 .agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py

# Refresh specific LCSC IDs only
python3 .agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py --lcsc-id C1732 C7302

# Re-run KiCad 10 upgrade and EasyEDA cleanup patches on existing files offline
python3 .agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py --patch-existing
```

## Download

```sh
mkdir -p "$TMPDIR/lcsc-fp"
python3 -m easyeda2kicad --footprint --3d --lcsc_id C1732 C7302 \
  --output "$TMPDIR/lcsc-fp/lcsc" --overwrite
```

This writes:

- `$TMPDIR/lcsc-fp/lcsc.pretty/*.kicad_mod`
- `$TMPDIR/lcsc-fp/lcsc.3dshapes/*.step` and `*.wrl`

Raw `easyeda2kicad` output uses older `(module ...)` syntax, writes absolute local 3D model paths, maps the EasyEDA body layer onto `F.CrtYd`, and can tag SMD footprints as `(attr through_hole)`. Run `fetch_bom_footprints.py` (or `kicad-cli fp upgrade` plus manual cleanup) before committing any footprint, and never leave an absolute local path in a committed `.kicad_mod`.

Summarize attributes, pads (including rotations, drills, and custom polygon extents), `F.Fab`/`F.CrtYd` extents, and model paths, and validate newly downloaded footprints for errors:

```sh
python3 -I .agents/skills/lcsc-footprint/scripts/summarize_footprint.py \
  hardware/lib/lcsc.pretty/C1732.kicad_mod \
  hardware/lib/lcsc.pretty/C724310.kicad_mod

python3 -I .agents/skills/lcsc-footprint/scripts/summarize_footprint.py --check \
  hardware/lib/lcsc.pretty/*.kicad_mod
```

## Validate after downloading a new part

Always validate every newly downloaded or updated library footprint before committing it to `hardware/lib/lcsc.pretty/` or adopting it into `hardware/lib/dogtra.pretty/`:

1. **Run the automated footprint check:**
   ```sh
   python3 -I .agents/skills/lcsc-footprint/scripts/summarize_footprint.py --check <file.kicad_mod>
   ```
   Fix all reported `ERROR` items and review every `WARN` item.
2. **Verify KiCad 10 loads the footprint cleanly:**
   Run `pcbnew.FootprintLoad("<lib_dir>", "<footprint_name>")` (or open it in KiCad 10 Footprint Editor) and confirm it loads with zero parse errors.
3. **Check for common library / conversion errors:**
   - **Wrong part or wrong package:** Confirm `(property "LCSC Part" ...)` matches the BOM LCSC number and that EasyEDA's `Value` / `descr` matches the expected component value, package, and ordering code (catches LCSC listing errors like `C1604` 2.2 nF vs 220 pF, `C1732`/`C1790` 0805 vs 0603, or `C42392418` wrong filter code).
   - **Legacy format or leaked 3D paths:** Must be KiCad 10 `(footprint ...)` format with no absolute local `(model ...)` paths and no committed STEP/WRL files.
   - **Wrong `(attr ...)` type:** SMD-only parts must be `(attr smd)` (not `(attr through_hole)` as `easyeda2kicad` can emit); THT parts must be `(attr through_hole)`.
   - **Pad geometry and layers:** Verify pad count, pad numbers (including unnumbered mechanical/NPTH pins and match against schematic symbol pins), pitch, pad sizes **including non-zero pad rotations**, custom polygon pad bounds and clearance to neighboring pads, drill diameters and annular rings (for THT), and required copper/mask/paste layers.
   - **Courtyard, fab, and silkscreen hygiene:** Confirm `F.Fab` has a `0.12 mm` body outline, `F.CrtYd` (`0.05 mm`) encloses both the body and all pads with margin, `F.SilkS` strokes are `>= 0.15 mm` with no tiny origin dots, degenerate zero-area polygons, stray body text, or silkscreen over pads, and Reference/Value text sits clear of pads and silkscreen.
   - **Pin 1, polarity, and 0° rotation:** Check pin-1 location, diode/LED polarity, and 0° orientation against the exact-part datasheet and JLCPCB/PCBWay CPL conventions.

## Check against the current board footprint

For each LCSC number on the variant BOM:

1. Open `hardware/lib/lcsc.pretty/<LCSC>.kicad_mod`, or download the footprint and 3D model if that file is missing.
2. Read the matching datasheet in `docs/reference/part-specs/`.
3. Compare pad count, pad numbers, pitch, pad sizes/rotations (and custom polygon extents), drill diameters (for THT), body size, and pin-1 orientation with the datasheet and with the footprint currently assigned on the schematic and PCB.
4. Compare the local 3D body with the datasheet outline and height.
5. Report matches and mismatches. Do not edit the board unless the current task asks for a footprint change.

Known examples already visible across the current BOMs and `hardware/parts.md`:

- `C1732` and `C1790` downloaded as `C0805`, while current BOMs assign `C_0603_1608Metric` (capacitance values also disagree with LCSC listings).
- `C19191232` (fitted Variant B `FL1`) has `2.97 mm` pad pitch and `1.60 × 3.24 mm` pads vs `2.50 mm` pitch and `1.60 × 2.20 mm` pads on `dogtra:CF_SMD_3P_7.0x3.0mm`.
- `C42392418` (DNP Variant B `FL2`) downloaded as a 4-pad filter footprint (`FILTER-SMD_HCCF3-10.700-F330IL04A20L`), while the BOM assigns 3-pin `dogtra:CF_SMD_3P_7.0x3.0mm`.
- `C724310` (fitted Variant A `L2`) has `1.75 × 4.20 mm` pads (rotated `90°`) at `±1.63 mm` vs `1.60 × 2.40 mm` at `±1.70 mm` on `dogtra:L_4.5x4.0mm`.

If EasyEDA fetch fails, as it can for some ceramic filters and inductors, record that gap and use the datasheet.

## Resolving LCSC vs. KiCad / datasheet disputes

When the LCSC/EasyEDA footprint, the KiCad library footprint, and the datasheet disagree, check what kind of discrepancy it is:

1. **Hard incompatibilities (stop and verify — do not compromise):**
   - Different package family, pad count, or pin numbering/polarity (for example 0603 vs 0805 on `C1732`/`C1790`, or 3-pin vs 4-pin on `C42392418`).
   - Incompatible pin pitch where the part leads would miss the pads or short neighboring pins.
   - Ambiguous pin-1 location or 0° orientation that could cause a rotated or reversed placement on JLCPCB/PCBWay assembly.
   - Missing exact-part datasheet combined with conflicting package dimensions: verify against an exact datasheet, replace with an unambiguous part, or flag as a blocker before ordering.

2. **Minor dimensional or clearance uncertainty (choose the option with less redo risk):**
   Because the capture boards finish in a single order with no reorder, when the package family matches and we are not 100% sure which land-pattern value is exact, bias toward the choice that is easier to assemble/rework and less likely to force a board respin:
   - **Courtyard, body outline, and component spacing:** Use the **larger** clearance / outer envelope (union of LCSC, KiCad, and datasheet max-tolerance dimensions) so neighboring parts cannot collide.
   - **Copper, keepout, and silkscreen clearances:** Use the **larger** clearance and keep silkscreen completely off pads.
   - **Through-hole drills:** Favor the **larger** drill that still preserves a full annular ring (an undersized hole blocks insertion and forces a respin, whereas a slightly larger hole within spec still solders cleanly).
   - **SMD pad length / span:** Cover the **union** of reasonable toe/heel extents when pad-to-pad spacing stays safe against solder bridging; on fine-pitch pins (such as `0.5 mm` MSOP-10), never widen pads at the expense of solder-mask dam / bridge clearance.
   - **Custom / thermal tabs:** Keep full contact area while preserving generous clearance to adjacent signal pins (for example `C3193259` SOT-89-3 tab vs pins 1 and 3).
   - **3D body height and outline:** Use the **larger** / **taller** envelope when checking mechanical clearance.
   - **Record the call:** Note the chosen geometry and reason in the footprint description or review notes so later edits do not silently revert it.

## Adopt a footprint

Only when the current task asks for a library or board change:

1. Verify the patched LCSC footprint from `hardware/lib/lcsc.pretty/` against the datasheet (pads, pitch, custom polygons, drills, body outline, and pin 1).
2. Clean up any remaining part-specific silkscreen clutter (such as literal EasyEDA body text like `A5`/`*` on `C19191232` or silkscreen overlapping pads) and confirm `F.Fab` (`0.12 mm`), `F.CrtYd` (`0.05 mm`), and `F.SilkS` (`>= 0.15 mm`) match `AGENTS.md`.
3. Check the 0° pin-1 orientation against JLCPCB/PCBWay CPL rotation conventions: many EasyEDA footprints differ by `90°` or `180°` from KiCad stock footprints (including `C2286`, `C10426`, `C116490`, `C82942`, `C47546`, `C3193259`, `C504891`, `C7302`, `C27985187`, `C7501268`). Verify placement orientation in the board renders and CPL before ordering.
4. Save the KiCad 10 `dogtra:` footprint in `hardware/lib/dogtra.pretty/` and keep the LCSC number in the `"LCSC Part"` property or description.
5. Point any 3D model at a local path that is not committed, or omit `(model ...)` from git.
6. Update the schematic footprint field and the PCB footprint together, one variant at a time.
7. Run ERC, DRC with schematic parity on a `$TMPDIR` copy, BOM/CPL checks, and a board review.

A substitute part must match the adopted footprint.

## 3D models

Use the LCSC 3D model for local inspection and renders when the body matches the datasheet. Official KiCad 3D models are generic package models. They are not evidence that the LCSC part fits.

Do not treat a successful download as proof that the footprint is correct. Check the datasheet.
