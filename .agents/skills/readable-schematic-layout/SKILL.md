---
name: readable-schematic-layout
description: Review or, when a task asks, clean up KiCad 10 schematics and layouts for readability and debug access, then prove the circuit did not change with netlist and pin-to-pad checks. Use when reviewing schematic readability, overlapping text, pin-to-pad mapping, or whether a presentation-only edit preserved connectivity.
---

# Readable schematic and layout checks

Adapted from the `readable-schematic-layout` skill. This copy keeps the verification method and drops the original redraw workflow, Konnect MCP steps, and 4-layer routing advice that conflicts with this repository.

## This repository

- Read `AGENTS.md` and `docs/tools.md` first.
- Work on one variant at a time under `hardware/variant-*/`.
- Do not redraw schematics, replace `dogtra:` symbols, rename nets, or restart layout unless the current task asks for that change.
- Keep existing net names (`ADC_AUDIO`, `LO_RX`, `+3V3_RF`, `GND`, `GND2`, and the other names already used on the boards).
- Keep custom symbols in `hardware/lib/dogtra.kicad_sym` and custom footprints in `hardware/lib/dogtra.pretty/`.
- `In1.Cu` is `GND` and `In2.Cu` is `GND2`. Do not treat `In2.Cu` as a routing layer.
- RF, LO, crystal, antenna, and IF copper stays deliberately routed and locked.
- For a read-only KiCad 10 DRC with `--schematic-parity`, copy the variant folder into `$TMPDIR` first.
- Write netlists and reports under `$TMPDIR`.
- Firmware is out of scope.

## Review without editing

Use this path when the task is a review:

1. Export a netlist from the variant root schematic.
2. Check pin numbers against PCB pads.
3. Run ERC on the schematic.
4. Look at the schematic and board renders for overlapping text, unlabeled test pads, and unclear DNP markings.
5. Report findings. Do not edit files.

```sh
kicad-cli sch export netlist --format kicadxml -o "$TMPDIR/variant.xml" hardware/variant-a-455/dogtra-rx-a455.kicad_sch
python3 -I .agents/skills/readable-schematic-layout/scripts/check_pin_pad.py "$TMPDIR/variant.xml" --pcb hardware/variant-a-455/dogtra-rx-a455.kicad_pcb
kicad-cli sch erc -o "$TMPDIR/erc.rpt" --severity-all hardware/variant-a-455/dogtra-rx-a455.kicad_sch
```

`check_pin_pad.py` must print `PASS`, or every `pad without pin` item must be explained. A `pin without pad` item is a defect.

## Presentation-only edits

Only when the current task asks for a readability edit:

1. Copy the current netlist to `$TMPDIR/base.xml` before editing.
2. Keep reference designators, values, footprints, LCSC fields, DNP flags, and net names.
3. After the edit, export `$TMPDIR/new.xml` and compare:

```sh
python3 -I .agents/skills/readable-schematic-layout/scripts/compare_netlist.py "$TMPDIR/base.xml" "$TMPDIR/new.xml" --names
```

The comparison must print `IDENTICAL`. Then rerun `check_pin_pad.py`, ERC, and, if the PCB changed, DRC with schematic parity on a `$TMPDIR` copy.

Passing these checks shows that connectivity and listed fields stayed the same. It does not show that the circuit is electrically correct.

## Layout notes that still apply

- Keep test pads reachable and labeled with the net name.
- Keep silkscreen off pads.
- Keep DNP footprints marked.
- Keep polarity and pin-1 marks where the current boards already use them.
- Do not move locked RF copper to make a drawing look cleaner.
