---
name: lcsc-footprint
description: Download and use the LCSC/EasyEDA footprint and 3D model for a purchased capture-board part. Use when choosing, checking, or replacing a footprint, when an LCSC package may differ from a generic KiCad library footprint, or when a realistic 3D model is needed. Triggers: LCSC footprint, EasyEDA footprint, 3D model, package mismatch, Cxxxxx footprint.
---

# LCSC footprints and 3D models

Purchased parts use the footprint and 3D model for the LCSC number that will be assembled. A generic KiCad library footprint is a package-family land pattern. The LCSC part can have a different body, pad count, pitch, or height.

## This repository

- Read `AGENTS.md`, `docs/tools.md`, `hardware/parts.md`, and `docs/reference/part-specs/README.md` first.
- Work on one variant at a time.
- Do not change schematics, PCBs, or fabrication outputs unless the current task asks for that change.
- Use the committed footprints in `hardware/lib/lcsc.pretty/` first. Download again only when a BOM LCSC number is missing or a refresh is requested.
- Download fresh copies into `$TMPDIR` during a review. Write into `hardware/lib/lcsc.pretty/` only when the current task asks to update that library.
- Do not commit downloaded EasyEDA STEP/WRL files. Redistribution terms for those models are not clear. Keep them local.
- Printed copper with no purchased part (`ANT_LOOP_27MHz`, `WIRE_PAD`, test pads, solder jumpers) stays a custom `dogtra:` footprint.
- If EasyEDA has no data for an LCSC number, keep or draw a custom footprint from the datasheet. Do not invent pad geometry.
- `easyeda2kicad` is the approved tool for this download. It is AGPL-3.0 and is installed separately; this repository does not vendor it.

## Install

```sh
python3 -m pip install easyeda2kicad
python3 -m easyeda2kicad --help
```

On this environment the script may land in `$HOME/.local/bin`. If `easyeda2kicad` is not on `PATH`, use `python3 -m easyeda2kicad`.

## Committed library

Downloaded BOM footprints are in [`hardware/lib/lcsc.pretty/`](../../../hardware/lib/lcsc.pretty/README.md). Open `<LCSC>.kicad_mod` for the current reference land pattern.

Refresh that library only when a task asks for it:

```sh
python3 .agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py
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

`easyeda2kicad` 1.0.1 writes older `(module ...)` files and absolute 3D paths. Convert an adopted footprint to KiCad 10 format before saving it under `hardware/lib/dogtra.pretty/`, and rewrite the model path. Do not leave an absolute `/tmp` path in a committed footprint.

Summarize pads and model paths:

```sh
python3 -I .agents/skills/lcsc-footprint/scripts/summarize_footprint.py \
  "$TMPDIR/lcsc-fp/lcsc.pretty/"*.kicad_mod
```

## Check against the current board footprint

For each LCSC number on the variant BOM:

1. Open `hardware/lib/lcsc.pretty/<LCSC>.kicad_mod`, or download the footprint and 3D model if that file is missing.
2. Read the matching datasheet in `docs/reference/part-specs/`.
3. Compare pad count, pad numbers, pitch, body size, and pin 1 with the footprint currently assigned on the schematic and PCB.
4. Compare the 3D body with the datasheet outline.
5. Report matches and mismatches. Do not edit the board unless the current task asks for a footprint change.

Known examples already recorded in `hardware/parts.md`:

- `C1732` LCSC footprint is `C0805`. The current BOM assigns `C_0603_1608Metric`.
- `C1790` current LCSC listing is 0805, while the BOM assigns 0603.
- `C42392418` current LCSC listing is SMD-4P, while the BOM assigns a 3-pin footprint.

If EasyEDA fetch fails, as it can for some ceramic filters, record that gap and use the datasheet.

## Adopt a footprint

Only when the current task asks for a library or board change:

1. Verify the LCSC footprint against the datasheet.
2. Save a KiCad 10 `dogtra:` footprint in `hardware/lib/dogtra.pretty/`.
3. Keep the LCSC number in the footprint description or a property.
4. Point the 3D model at a local path that is not committed, or omit the model from git.
5. Update the schematic footprint field and the PCB footprint together, one variant at a time.
6. Run ERC, DRC with schematic parity on a `$TMPDIR` copy, and a board review.

A substitute part must match the adopted footprint.

## 3D models

Use the LCSC 3D model for local inspection and renders when the body matches the datasheet. Official KiCad 3D models are generic package models. They are not evidence that the LCSC part fits.

Do not treat a successful download as proof that the footprint is correct. Check the datasheet.
