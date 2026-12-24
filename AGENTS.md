# AGENTS.md

Guidance for coding agents working in this repository.

## What this repository is

This project reverse-engineers the 27.195 MHz radio protocol of a Dogtra 1900S, with a later possibility of controlling the collar from a computer. The 1900S bit timing, tone spacing, and frame format are unpublished.

The work stays low budget and low power. Parts should be available from JLCPCB or PCBWay and orderable pre-assembled. The range of interest is about 10 metres.

## Working rules

- Use GitHub milestones and GitHub issues as the trackers.
- Existing issues can be assigned to milestones without asking. Propose any new issue or checklist before creating it, create it only after approval, and associate every new issue with a milestone.
- Record issue dependencies only in GitHub's native `blocked-by` metadata (`gh issue edit <n> --add-blocked-by <m>`), never as duplicate or bidirectional text inside issue descriptions. Not every issue has a dependency; add one only when an upstream issue genuinely blocks the work.
- One problem per issue. Do not combine several problems into one ticket.
- Issues are trackers, not complete solutions. Do not over-specify the solution in an issue; when adding exploration notes, state only roughly what needs to be investigated.
- Issue and pull request text describes the problem objectively. Do not name people, and do not write who said what.
- Use Grok Build when possible. A review of the boards is for Grok Build, not for the coordinator to do instead. A brainstorm checklist written for Grok Build to review is not itself the review.
- Use the external ESP32-C3 board on the current designs (revisiting external vs. onboard MCU and confirming the exact board model are tracked in [#50](https://github.com/gitdacat/dogtra1900s/issues/50) and [#51](https://github.com/gitdacat/dogtra1900s/issues/51)). Do not put an onboard ESP32 or USB-C on the capture boards unless decided there. Leave a header for power, I2C, and the signal pins.
- Fix known problems before ordering. The capture-board design is finished in a single order, and there must never be a reorder. More than one board variant exists so that the one order covers the cases that could fail. The number of variants is not fixed. There can be more or fewer than three. Do not leave a fallback for a later order.
- Use 4 copper layers and the current 75 x 100 mm (width by height) board size; if layout issues require more space, a larger board size within JLCPCB and PCBWay capability may be used.
- Before choosing a board size, layer count, or assembly quantity, check what JLCPCB and PCBWay can actually make and assemble.
- Order the minimum order of each variant. Do not write a numeric assembled-board quantity into the hardware documentation.
- Do not treat the variant A filter stock as a blocking issue.
- Prefer incremental edits. Do not regenerate every board from scratch on each change. Modularize, lay out or route one module at a time, and reuse modules between variants.
- Put the RF loop on whichever side is easier to lay out. The bottom edge counts as a side.
- RF connections that need deliberate routing must stay deliberately routed. Do not hand them to a full reroute on each regeneration.
- Stop design iteration when told to stop.
- After fixes, review for errors, potential problems, signal integrity, noise, and power, and loop until blocking issues are solved, unless the work is stopped.
- Use the LCSC/EasyEDA footprint and 3D model for every purchased part (including standard passives and standard IC packages), rather than keeping generic KiCad library footprints. Follow [`.agents/skills/lcsc-footprint/SKILL.md`](.agents/skills/lcsc-footprint/SKILL.md). Check each downloaded footprint against the datasheet before adopting it into `hardware/lib/dogtra.pretty/`. Keep downloaded EasyEDA 3D models out of git. Printed copper with no purchased part stays a custom `dogtra:` footprint.

## Read these first

- [README.md](README.md) — project overview and repository layout
- [docs/requirements.md](docs/requirements.md) — project and hardware requirements, including first-design scope exclusions
- [docs/design-notes.md](docs/design-notes.md) — unfrozen design discussion, technical notes, and open design questions
- [docs/tools.md](docs/tools.md) — developer environment, CLI tool setup, and modular layout/routing workflow
- [docs/research/official-remote-hardware/README.md](docs/research/official-remote-hardware/README.md) — reverse-engineering notes, teardown markings, related work, and open questions on the real remote
- [docs/reference/fcc/README.md](docs/reference/fcc/README.md) — public FCC filings
- [docs/reference/part-specs/README.md](docs/reference/part-specs/README.md) — capture-board component datasheets
- [hardware/README.md](hardware/README.md) — chosen hardware approach, current capture-board design, folder layout, stuffing/DNP roles, and fabrication files
- [hardware/parts.md](hardware/parts.md) — part selection, pre-assembly availability, and BOM discrepancy notes
- [firmware/README.md](firmware/README.md) — firmware status
- [.agents/README.md](.agents/README.md) — project-local agent skills, including LCSC footprint download and checks

Keep each document focused on the kind of content its name describes: requirements and scope boundaries in `docs/requirements.md`, unfrozen design discussion and open hardware design questions in `docs/design-notes.md`, developer environment setup in `docs/tools.md`, reverse-engineering findings and remote/protocol open questions in `docs/research/`, external filings and datasheets in `docs/reference/`, and capture-board design, libraries, variant files, scripts, and part availability in `hardware/` (see `hardware/README.md` for its internal layout). Treat `docs/design-notes.md` as unfrozen discussion.

## Verification, build, and single-variant check commands

There is no firmware code, unit-test suite, linter config, or GitHub Actions workflow yet. Verification runs through `kicad-cli`, KiCad's bundled Python (`pcbnew`), and optional `ngspice` decks. Run checks on the **single variant** you touched rather than rebuilding everything:

```sh
# Single-variant schematic ERC ("single test" for schematic edits)
kicad-cli sch erc -o hardware/variant-a-455/erc.rpt --severity-all --exit-code-violations hardware/variant-a-455/dogtra-rx-a455.kicad_sch

# Single-variant PCB DRC + schematic parity (checks saved zone fills; do not mask unfilled zones with --refill-zones)
kicad-cli pcb drc -o hardware/variant-a-455/drc.rpt --severity-all --schematic-parity --exit-code-violations hardware/variant-a-455/dogtra-rx-a455.kicad_pcb

# Single-variant fabrication exports and 3D renders
kicad-cli pcb export gerbers -o hardware/variant-a-455/fab --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts hardware/variant-a-455/dogtra-rx-a455.kicad_pcb
kicad-cli pcb export drill -o hardware/variant-a-455/fab --format excellon --excellon-units mm --generate-map hardware/variant-a-455/dogtra-rx-a455.kicad_pcb
kicad-cli pcb export pos -o hardware/variant-a-455/fab/dogtra-rx-a455-CPL.csv --format csv --units mm --side both --exclude-dnp hardware/variant-a-455/dogtra-rx-a455.kicad_pcb
kicad-cli pcb render -o hardware/renders/dogtra-rx-a455-top.png --side top --width 1500 --height 1000 --background opaque hardware/variant-a-455/dogtra-rx-a455.kicad_pcb
kicad-cli pcb render -o hardware/renders/dogtra-rx-a455-bottom.png --side bottom --width 1500 --height 1000 --background opaque hardware/variant-a-455/dogtra-rx-a455.kicad_pcb

# Syntax-check a single Python tool script and verify KiCad's bundled pcbnew (macOS path shown; Linux uses system python3)
python3 -m py_compile hardware/tools/generate_designs.py
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 -c "import pcbnew; print(pcbnew.Version())"

# Bounded headless Freerouting on unlocked nets (after ExportSpecctraDSN with locked RF copper as '(type fix)')
java -Djava.awt.headless=true -jar freerouting.jar -de <board>.dsn -do <board>.ses -mp 20

# Optional single SPICE deck check
ngspice -b <deck>.cir

# Download an LCSC footprint and 3D model into a scratch directory, then summarize and validate
python3 -m easyeda2kicad --footprint --3d --lcsc_id C1732 --output "$TMPDIR/lcsc-fp/lcsc" --overwrite
python3 -I .agents/skills/lcsc-footprint/scripts/summarize_footprint.py "$TMPDIR/lcsc-fp/lcsc.pretty/"*.kicad_mod
python3 -I .agents/skills/lcsc-footprint/scripts/summarize_footprint.py --check hardware/lib/lcsc.pretty/*.kicad_mod
```

- **Read-only inspection caveat:** Running KiCad 10's `kicad-cli pcb drc --schematic-parity` in place mutates the sibling `.kicad_prl` and creates a `~*.kicad_pro.lck` lockfile. For read-only checks, copy the variant folder into `$TMPDIR` first. Do not save KiCad 10 file-version upgrades into `hardware/` until [#49](https://github.com/gitdacat/dogtra1900s/issues/49) runs.

## Code, KiCad, and documentation style guidelines

### Python scripts (`hardware/tools/`)

- **Imports:** Begin files with `from __future__ import annotations`, followed by alphabetical standard-library imports, a blank line, and `import pcbnew` / local modules. Stick to the Python standard library plus KiCad's bundled `pcbnew` environment unless new dependencies are approved. `easyeda2kicad` is approved for downloading LCSC footprints and 3D models; do not import it from `hardware/tools/` scripts.
- **Formatting and types:** Use 4-space indentation, double quotes, and built-in generic type annotations (`dict[str, str]`, `list[Part]`, `tuple[str, int]`, `Path`, `-> None`). Resolve repository paths dynamically via `Path(__file__).resolve().parents[1]` rather than hardcoding machine-specific `/agent/...` or `/Users/...` paths.
- **Naming:** `snake_case` for functions/variables (`draw_loop_antenna`, `pcb_path`), `PascalCase` for classes (`SymbolCache`, `LibSymbol`), and `UPPER_SNAKE_CASE` for constants (`POWER_NETS`, `HEADER_PINS`).
- **Error handling and `pcbnew` safety:** Use `subprocess.run(..., check=True)` or `subprocess.check_call(...)` so non-zero `kicad-cli` exits fail loudly instead of silently passing via `subprocess.call`. Raise `ValueError` or `RuntimeError` with actionable context on missing pins, nets, or unbalanced S-expressions. Always snapshot `list(board.GetTracks())` before calling `board.Remove(item)` (mutating SWIG containers mid-iteration invalidates iterators), save staged `.kicad_pcb` edits carefully so `pcbnew.SaveBoard()` does not clobber `.kicad_pro`, and parse `.kicad_pcb` / `.kicad_sch` text with balanced parenthesis parsers rather than token-order regexes (attributes like `(locked yes)` shift token positions).

### KiCad files, naming, and BOMs (`hardware/lib/`, `hardware/variant-*/`)

- **Project and library naming:** Variant directories and stems stay paired (`variant-a-455/dogtra-rx-a455`, `variant-b-10m7/dogtra-rx-b107`, `variant-c-dc/dogtra-rx-cdc`). Custom symbols live in `hardware/lib/dogtra.kicad_sym` (`dogtra:<Name>`) and custom footprints in `hardware/lib/dogtra.pretty/<NAME>.kicad_mod` (always include the `dogtra:` library prefix on PCB footprints).
- **LCSC footprints:** Every purchased part adopts a datasheet-checked footprint derived from the LCSC/EasyEDA footprint for its LCSC number (falling back to a datasheet-drawn `dogtra:` footprint only when EasyEDA has no data). Upgraded and cleaned KiCad 10 reference footprints live in `hardware/lib/lcsc.pretty/`. After downloading any new part from a library, validate it for errors before committing or adopting (`summarize_footprint.py --check`, KiCad 10 `pcbnew.FootprintLoad`, wrong part/package/ordering-code check, `(attr smd|through_hole)`, rotated/custom/THT pad geometry and layers, `F.Fab`/`F.CrtYd`/`F.SilkS` hygiene, no absolute local `(model ...)` paths, and pin-1/CPL orientation against the datasheet). Store adopted footprints in `hardware/lib/dogtra.pretty/` instead of keeping generic KiCad package footprints. Convert raw `easyeda2kicad` `(module ...)` downloads to KiCad 10 format (`kicad-cli fp upgrade` / `fetch_bom_footprints.py`) and fix EasyEDA attribute/courtyard/silkscreen defects before placing them on a variant board. When LCSC, KiCad, and datasheet dimensions disagree, resolve hard mismatches (package, pad count, pitch, pin 1) before ordering; for minor dimensional or clearance uncertainty, choose the option with less redo risk (for example larger clearance, larger courtyard/keepout envelope, or safer drill with full annular ring) per [`.agents/skills/lcsc-footprint/SKILL.md`](.agents/skills/lcsc-footprint/SKILL.md).
- **Footprint conventions (`hardware/lib/dogtra.pretty/`):** Use tab-indented KiCad S-expressions, `mm` coordinates, `0.05 mm` stroke on `F.CrtYd`, `0.12 mm` stroke on `F.Fab`, and `1 x 1 mm` (`0.15 mm` thickness) font on `F.SilkS`. Printed copper features without placed parts (`ANT_LOOP_27MHz`, `WIRE_PAD`, test pads, solder jumpers) must carry `(attr smd exclude_from_pos_files exclude_from_bom)`.
- **Nets, copper, and exports:** Use `UPPER_SNAKE_CASE` signal names (`ADC_AUDIO`, `ADC_ENV`, `LO_RX`, `RX_IN`, `FSK_SEL`, `TX_EN`, `RX_MUTE`) and explicit rail names (`+3V3`, `+3V3_HDR`, `+3V3_RF`, `+3V3_A`, `+5V`, `GND`, `GND2`). Keep units in `mm`, route critical RF/LO/crystal traces with straight/45° segments marked `SetLocked(True)`, keep BOM columns as `Comment,Designator,Footprint,LCSC,Qty,DNP` (skipping `TP*`, `AE*`, `H*`, and power flags), and export CPL files with `--exclude-dnp`.

### Markdown, comments, and Git hygiene

- **Prose and comments:** Keep prose concise, objective, and free of emojis. Add code comments only when explaining non-obvious hardware/API invariants (such as pin-1 orientation, voltage limits, or SWIG/Specctra quirks).
- **Git and commits:** Use imperative commit subjects (`Verb ... (#N)`) and keep PRs focused on a single issue.

## Protocol knowledge

- Measure the 1900S bit length from a capture.
- Treat related public Dogtra work as hints only.
- Nothing in this repository is a decode of the 1900S protocol.

## Receive and transmit

- Start receive-only.
- Make captures by pressing one button at a time, at a couple of intensity levels, and on each dog channel.
- Transmit only after the receive decode is solid, with low power and the collar nearby.
- Keep stimulation commands off a dog while testing.
- The ESP32-C3 radio is 2.4 GHz only. Reception and transmission at 27.195 MHz need the separate RF path on the capture boards.

## Current repository state

- `firmware/` has no implementation yet. Add firmware only when the current task asks for it.
- `hardware/` currently holds capture-board variants A (`variant-a-455/`), B (`variant-b-10m7/`), and C (`variant-c-dc/`) in KiCad 10 format. The number of variants is not a fixed requirement. Each board is currently 75 mm × 100 mm (expandable within JLCPCB/PCBWay capability if layout requires it), 4 copper layers, and 1.6 mm thick. The boards currently connect to an external ESP32-C3 board through a labeled 2.54 mm header. Header J1 expects 3.3 V.
- Hardware notes record ERC and DRC results in `hardware/README.md` and in `variant-*/erc.rpt` and `variant-*/drc.rpt`.
- An I2C display and an I2C digit keypad are out of scope for the first hardware/PCB design.

## Working in hardware/

- Change only the files the current task names.
- `hardware/tools/generate_designs.py` deletes each variant folder and rebuilds the KiCad projects, PCBs, manufacturing files, and renders. Prefer incremental module edits over running that script.
- Keep the variants as separate designs.
- Target JLCPCB or PCBWay pre-assembly; parts are not ordered separately. Check part availability and verify that any substitute matches the LCSC footprint of the fitted part. Place an order only when the current task asks for it.
- Follow [hardware/README.md](hardware/README.md) for stackup, variants, and DNP options, and [hardware/parts.md](hardware/parts.md) for part selection and availability notes.

## Scope of a change

Stay inside the assigned task. Leave an unfrozen design choice unfrozen, and leave unpublished protocol details unpublished.
