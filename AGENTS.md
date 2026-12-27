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
- When an issue still has remaining problems, open GitHub issues to track any of those remaining problems that are not already tracked, and close the original issue. Do not hold the original issue open indefinitely. This is the default workflow. Opening those tracking issues still follows the rules above: propose each new issue, create it only after approval, associate it with a milestone, and keep one problem per issue.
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

## Read these first

- [README.md](README.md) — project overview and repository layout
- [docs/requirements.md](docs/requirements.md) — project and hardware requirements, including first-design scope exclusions
- [docs/design-notes.md](docs/design-notes.md) — unfrozen design discussion, technical notes, and open design questions
- [docs/tools.md](docs/tools.md) — developer environment, CLI tool setup, and modular layout/routing workflow
- [docs/research/official-remote-hardware/README.md](docs/research/official-remote-hardware/README.md) — reverse-engineering notes, teardown markings, related work, and open questions on the real remote
- [docs/reference/fcc/INDEX.md](docs/reference/fcc/INDEX.md) — public FCC filings
- [docs/reference/part-specs/INDEX.md](docs/reference/part-specs/INDEX.md) — capture-board component datasheets
- [hardware/README.md](hardware/README.md) — chosen hardware approach, current capture-board design, folder layout, stuffing/DNP roles, and fabrication files
- [hardware/parts.md](hardware/parts.md) — part selection, pre-assembly availability, and BOM discrepancy notes
- [firmware/README.md](firmware/README.md) — firmware status

Keep each document focused on the kind of content its name describes: requirements and scope boundaries in `docs/requirements.md`, unfrozen design discussion and open hardware design questions in `docs/design-notes.md`, developer environment setup in `docs/tools.md`, reverse-engineering findings and remote/protocol open questions in `docs/research/`, external filings and datasheets in `docs/reference/`, and capture-board design, libraries, variant files, scripts, and part availability in `hardware/` (see `hardware/README.md` for its internal layout). Treat `docs/design-notes.md` as unfrozen discussion.

## Verification, build, and single-variant check commands

There is no firmware code, unit-test suite, linter config, or GitHub Actions workflow yet. Verification runs through `kicad-cli`, KiCad's bundled Python (`pcbnew`), and optional `ngspice` decks. Run checks on the **single variant** you touched rather than rebuilding everything:

```sh
# Single-variant modular build, module sync, and bounded unlocked routing (macOS KiCad python3 shown; Linux uses system python3; Freerouting 2.6+ required for route-unlocked)
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py status
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py verify-modules
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py extract-module --variant a455 --module si5351_clock
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py apply-module --variant b107 --module si5351_clock --route-unlocked
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py route-unlocked --variant a455 --passes 20 --timeout 600
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py build --variant a455

# Single-variant schematic ERC ("single test" for schematic edits)
kicad-cli sch erc -o hardware/variant-a-455/erc.rpt --severity-all --exit-code-violations hardware/variant-a-455/dogtra-rx-a455.kicad_sch

# Single-variant PCB DRC (checks saved zone fills; do not mask unfilled zones with --refill-zones; add --schematic-parity when working on #53)
kicad-cli pcb drc -o hardware/variant-a-455/drc.rpt --severity-all --exit-code-violations hardware/variant-a-455/dogtra-rx-a455.kicad_pcb

# Syntax-check a single Python tool script and verify KiCad's bundled pcbnew
python3 -m py_compile hardware/tools/modular_pcb.py
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 -c "import pcbnew; print(pcbnew.Version())"

# Part specification linter, parts.md table sync, and blacklist check (add --variant a455 for single variant; --strict for pre-order gate)
python3 hardware/tools/check_parts.py check
python3 hardware/tools/check_parts.py sync

# Optional single SPICE deck check
ngspice -b <deck>.cir
```

- **Read-only inspection caveat:** Running KiCad 10's `kicad-cli pcb drc --schematic-parity` in place mutates the sibling `.kicad_prl` and creates a `~*.kicad_pro.lck` lockfile. For read-only checks, copy `hardware/` (including `modules/` and `lib/` alongside the variant folder) into `$TMPDIR` first.

## Code, KiCad, and documentation style guidelines

### Python scripts (`hardware/tools/`)

- **Imports:** Begin files with `from __future__ import annotations`, followed by alphabetical standard-library imports, a blank line, and `import pcbnew` / local modules. Stick to the Python standard library plus KiCad's bundled `pcbnew` environment unless new dependencies are approved.
- **Formatting and types:** Use 4-space indentation, double quotes, and built-in generic type annotations (`dict[str, str]`, `list[Part]`, `tuple[str, int]`, `Path`, `-> None`). Resolve repository paths dynamically via `Path(__file__).resolve().parents[1]` rather than hardcoding machine-specific `/agent/...` or `/Users/...` paths.
- **Naming:** `snake_case` for functions/variables (`draw_loop_antenna`, `pcb_path`), `PascalCase` for classes (`SymbolCache`, `LibSymbol`), and `UPPER_SNAKE_CASE` for constants (`POWER_NETS`, `HEADER_PINS`).
- **Error handling and `pcbnew` safety:** Use `subprocess.run(..., check=True)` or `subprocess.check_call(...)` so non-zero `kicad-cli` exits fail loudly instead of silently passing via `subprocess.call`. Raise `ValueError` or `RuntimeError` with actionable context on missing pins, nets, or unbalanced S-expressions. Always snapshot `list(board.GetTracks())` before calling `board.Delete(item)` (mutating SWIG containers mid-iteration invalidates iterators, and `board.Delete(item)` avoids SWIG memory leaks caused by `board.Remove(item)`), save staged `.kicad_pcb` edits carefully so `pcbnew.SaveBoard()` does not clobber `.kicad_pro`, and parse `.kicad_pcb` / `.kicad_sch` text with balanced parenthesis parsers rather than token-order regexes (attributes like `(locked yes)` shift token positions).

### KiCad files, naming, and BOMs (`hardware/lib/`, `hardware/variant-*/`)

- **Project and library naming:** Variant directories and stems stay paired (`variant-a-455/dogtra-rx-a455`, `variant-b-10m7/dogtra-rx-b107`, `variant-c-dc/dogtra-rx-cdc`). Custom symbols live in `hardware/lib/dogtra.kicad_sym` (`dogtra:<Name>`) and custom footprints in `hardware/lib/dogtra.pretty/<NAME>.kicad_mod` (always include the `dogtra:` library prefix on PCB footprints).
- **Footprint conventions (`hardware/lib/dogtra.pretty/`):** Use tab-indented KiCad S-expressions, `mm` coordinates, `0.05 mm` stroke on `F.CrtYd`, `0.12 mm` stroke on `F.Fab`, and `1 x 1 mm` (`0.15 mm` thickness) font on `F.SilkS`. Printed copper features without placed parts must carry `exclude_from_pos_files exclude_from_bom` — `(attr smd exclude_from_pos_files exclude_from_bom)` for SMD features (`ANT_LOOP_27MHz`, test pads, solder jumpers) and `(attr through_hole exclude_from_pos_files exclude_from_bom)` for through-hole `WIRE_PAD`.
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
- `hardware/` currently holds capture-board variants A (`variant-a-455/`), B (`variant-b-10m7/`), and C (`variant-c-dc/`) in KiCad 10 format. The number of variants is not a fixed requirement. Each board is currently 75 mm × 100 mm (expandable within JLCPCB/PCBWay capability if layout requires it), 4 copper layers, and 1.6 mm thick. The boards currently connect to an external ESP32-C3 board through a labeled 2.54 mm header. Header J101 expects 3.3 V.
- Hardware notes record ERC and DRC results in `hardware/README.md` and in `variant-*/erc.rpt` and `variant-*/drc.rpt`.
- An I2C display and an I2C digit keypad are out of scope for the first hardware/PCB design.

## Working in hardware/

- Change only the files the current task names.
- Edit shared modules in `hardware/modules/` and variant files in `hardware/variant-*/` incrementally in place via KiCad 10 or `hardware/tools/modular_pcb.py` (`verify-modules`, `extract-module`, `apply-module`, `lock-rf`, `route-unlocked`, `build`). Do not regenerate boards from scratch.
- Keep `locked_rf_nets` tracks and vias (defined in `hardware/modules/manifest.json`) locked with `SetLocked(True)` inside their module `PCB_GROUP` (`mod_*` or `mod_rf_locked`) before running `route-unlocked` so Specctra exports them as `(type fix)`.
- Keep the variants as separate designs.
- Target JLCPCB or PCBWay pre-assembly; parts are not ordered separately. Check part availability and verify that any substitute matches the footprint. Place an order only when the current task asks for it.
- Treat `hardware/parts.json` as the single source of truth for active parts, verification sources, settled source conflicts, notes, and blacklisted parts (with `LCSC` on schematics as the link key; do not inject synced status/note properties into `.kicad_sch` or `.kicad_pcb` files). Actively verify parts against JLCPCB/LCSC or PCBWay and the manufacturer datasheet, keep notes and source references when available, treat missing online verification as an issue (`python3 hardware/tools/check_parts.py check --strict` must pass before ordering), run `python3 hardware/tools/check_parts.py sync` to update `hardware/parts.md`, and blacklist unresolvable or bad parts instead of using them.
- Follow [hardware/README.md](hardware/README.md) for stackup, variants, modular layout, and DNP options, and [hardware/parts.md](hardware/parts.md) for part selection and availability notes.

## Scope of a change

Stay inside the assigned task. Leave an unfrozen design choice unfrozen, and leave unpublished protocol details unpublished.
