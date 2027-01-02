# AGENTS.md

Guidance for coding agents working in this repository.

## What this repository is

This project reverse-engineers the 27.195 MHz radio protocol of a Dogtra 1900S, with a later possibility of controlling the collar from a computer. The 1900S bit timing, tone spacing, and frame format are unpublished.

The work stays low budget and low power. JLCPCB is pinned as the primary PCB fabrication and pre-assembly vendor (`JLC04161H-7628` stackup, Gerber `.gbrjob` metadata, LCSC/JLCPCB sourcing, and analysis baselines), keeping PCBWay as backup. The range of interest is about 10 metres.

## Working rules

- **Requirements governance:** `docs/requirements.md` is the single requirements source of truth. Any edit to `docs/requirements.md` requires **triple confirmation** with the user (three explicit confirmations before editing). Checklists must check directly against `docs/requirements.md` — never create a duplicate `requirements.md` under `hardware/checklists/`, and never treat simulated or measured board results as requirements.
- Use GitHub milestones and GitHub issues as the trackers.
- Existing issues can be assigned to milestones without asking. Propose any new issue or checklist before creating it, create it only after approval, and associate every new issue with a milestone.
- Record issue dependencies only in GitHub's native `blocked-by` metadata (`gh issue edit <n> --add-blocked-by <m>`), never as duplicate or bidirectional text inside issue descriptions. Not every issue has a dependency; add one only when an upstream issue genuinely blocks the work.
- One problem per issue. Do not combine several problems into one ticket.
- When an issue still has remaining problems, open GitHub issues to track any of those remaining problems that are not already tracked, and close the original issue. Do not hold the original issue open indefinitely, including while waiting for approval of those tracking issues. This is the default workflow. Associate each new tracking issue with a milestone, and keep one problem per issue.
- Issues are trackers, not complete solutions. Do not over-specify the solution in an issue; when adding exploration notes, state only roughly what needs to be investigated.
- Issue and pull request text describes the problem objectively. Do not name people, and do not write who said what.
- Use Grok Build when possible. A review of the boards is for Grok Build, not for the coordinator to do instead. A brainstorm checklist written for Grok Build to review is not itself the review.
- Use the external ESP32-C3 board on the current designs (revisiting external vs. onboard MCU and confirming the exact board model are tracked in [#50](https://github.com/gitdacat/dogtra1900s/issues/50) and [#51](https://github.com/gitdacat/dogtra1900s/issues/51)). Do not put an onboard ESP32 or USB-C on the capture boards unless decided there. Leave a header for power, I2C, and the signal pins.
- Fix known problems before ordering. The capture-board design is finished in a single order, and there must never be a reorder. More than one board variant exists so that the one order covers the cases that could fail. The number of variants is not fixed (the current lineup has two variants: `a455` and `biq`). Do not leave a fallback for a later order.
- Use 4 copper layers (`JLC04161H-7628` primary stackup) and the current 75 x 100 mm (width by height) board size; if layout issues require more space, a larger board size within JLCPCB (primary) and PCBWay (backup) capability may be used.
- Before choosing a board size, layer count, or assembly quantity, check what JLCPCB (primary) — and PCBWay (backup) if switching vendors — can actually make and assemble.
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
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py apply-module --variant biq --module si5351_clock --route-unlocked
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py route-unlocked --variant a455 --passes 20 --timeout 600
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/modular_pcb.py build --variant a455

# Single-variant schematic ERC ("single test" for schematic edits)
kicad-cli sch erc -o hardware/variant-a-455/erc.rpt --severity-all --exit-code-violations hardware/variant-a-455/dogtra-rx-a455.kicad_sch

# Single-variant PCB DRC (checks saved zone fills; do not mask unfilled zones with --refill-zones; add --schematic-parity when checking netlist parity)
kicad-cli pcb drc -o hardware/variant-a-455/drc.rpt --severity-all --exit-code-violations hardware/variant-a-455/dogtra-rx-a455.kicad_pcb

# Syntax-check a single Python tool script and verify KiCad's bundled pcbnew
python3 -m py_compile hardware/tools/modular_pcb.py
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 -c "import pcbnew; print(pcbnew.Version())"

# Part specification linter, parts.md table sync, and strict pre-order gate (add --variant a455 or --variant biq for single variant)
python3 hardware/tools/check_parts.py check
python3 hardware/tools/check_parts.py check --strict
python3 hardware/tools/check_parts.py sync

# Non-mutating RF/PCB/keepout/SPICE/budget regression validator (add --variant a455 or --variant biq where supported)
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/validate_rf.py budgets
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/tools/validate_rf.py all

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

- **Project and library naming:** Variant directories and stems stay paired (`variant-a-455/dogtra-rx-a455`, `variant-b-iq/dogtra-rx-biq`). Custom symbols live in `hardware/lib/dogtra.kicad_sym` (`dogtra:<Name>`) and custom footprints in `hardware/lib/dogtra.pretty/<NAME>.kicad_mod` (always include the `dogtra:` library prefix on PCB footprints).
- **Footprint conventions (`hardware/lib/dogtra.pretty/`):** Use tab-indented KiCad S-expressions, `mm` coordinates, `0.05 mm` stroke on `F.CrtYd`, `0.12 mm` stroke on `F.Fab`, and `1 x 1 mm` (`0.15 mm` thickness) font on `F.SilkS`. Printed copper features without placed parts must carry `exclude_from_pos_files exclude_from_bom` — `(attr smd exclude_from_pos_files exclude_from_bom)` for SMD features (`ANT_LOOP_27MHz`, test pads, solder jumpers) and `(attr through_hole exclude_from_pos_files exclude_from_bom)` for through-hole `WIRE_PAD`.
- **Nets, copper, and exports:** Use `UPPER_SNAKE_CASE` signal names (`ADC_AUDIO`, `ADC_Q`, `ADC_SPARE`, `ADC_ENV`, `LO_RX`, `LO_I`, `LO_Q`, `RX_IN`, `FSK_SEL`, `TX_EN`, `RX_MUTE`) and explicit rail names (`+3V3`, `+3V3_HDR`, `+3V3_RF`, `+3V3_A`, `+5V`, `GND`, `GND2`). Keep units in `mm`, route critical RF/LO/crystal traces with straight/45° segments marked `SetLocked(True)`, keep BOM columns as `Comment,Designator,Footprint,LCSC,Qty,DNP` (skipping `TP*`, `AE*`, `H*`, and power flags), and export CPL files with `--exclude-dnp`.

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
- `hardware/` currently holds the 2-variant capture-board lineup in KiCad 10 format (75 mm × 100 mm, 4 copper layers, 1.6 mm thick `JLC04161H-7628` stackup; expandable within JLCPCB primary / PCBWay backup capability if layout requires it), connecting to an external ESP32-C3 board through a shared 3.3 V 2.54 mm header (`J101`; hiding the `J101`, `J102`, and `AE301` reference-designator silkscreen labels with `visible: false` is an intentional design choice because those headers and printed loop use functional silkscreen labels/art instead). The number of variants is not a fixed requirement:
  - **Variant A (`a455`, `hardware/variant-a-455/`, stem `dogtra-rx-a455`) — 455 kHz MC3361B superhet:** Shared `antenna_rf` pairs `U301` with shunt-to-GND RX isolation switch `U303`/`C315` (`-58.1 dB` TX-to-RX isolation at `RX_IN`, `0 Ohm` series RX loss) and inline zero-stub `JP301`-`JP305` on `ANT`. Default filtered mode routes `RX_IN` inline through `JP501` into a 27.195 MHz C-tap preselector + pin-16 DC block (`R501 = 100 kOhm` bleed, `C509 = 180 pF`, `C510 = 220 pF`, `L501 = 330 nH`, `C511 = 1 nF C0G` -> `f0 = 26.65 MHz`, `BW = 4.13 MHz`, `63.5 dB` @ 455 kHz / `25.3 dB` @ 81.6 MHz, `0 nA` DC pull), injects `LO_RX` into `U501` pin 1 via a 3rd-order LC Pi harmonic LPF (`R508 = 330 Ohm`, `C512 = 100 pF`, `L502 = 330 nH` orthogonal to `L501`, `C513 = 100 pF`, `R509 = 330 Ohm`, `C505 = 1 nF C0G` -> `208.6 mVrms`, `-35.6 dBc` H3, `-55.9 dBc` H5, `4.74 mArms` `CLK0`, `0 nA` DC pull), uses `FL701` (`HCCF2-455.000-LTCAUL`, `C55862935`, >= 35 kHz / +/-17.5 kHz @ -6 dB) with AC-coupled 10 kOhm termination (`C707`/`R701`, `C708`/`R702` -> 1525.4 ohm input / 1331.9 ohm output with `C507` tap @ 455 kHz, 0 nA DC pull), `L701 = 470 uH +/-5%` (`TDK NLV32T-471J-EF`, `C295109`, `Inductor_SMD:L_TDK_NLV32_3.2x2.5mm`) returned directly to `+3V3_RF` with `C706` decoupling, `C701` (180 pF) plus pre-assembled C0G cap-bank `JP702`-`JP705` (68 pF pre-bridged, 22/33/47 pF open), default `R703 = 20 kOhm` damping (`f0 = 456.1 kHz`, `Q_L = 7.47`, `-3 dB BW = 61.1 kHz`), and `U501.9` -> `R506 = 1 kOhm` (with active-LOW `RX_MUTE` via `R503`/`R504` on pin 12 and pin 14 switch giving `-42.3 dB` mute) -> `audio_superhet` (`1.10 V` DC bias, `83 Hz` HPF, `-3 dB LPF = 4.01 kHz`). An uncharacterized wider-IF bench fallback bridges `JP502` (`C508 = 100 nF`, `0.0003 dB` IL, `0 nA` DC pull), cuts `JP701` (`FL701` GND disconnect), and bridges `JP706` (`R704 = 10 kOhm` parallel damping -> `Q_L = 3.74`, `-3 dB BW = 122.3 kHz`, ~60-80 kHz estimated linear FM). Former dead DNP parts (`FL702` `C19186009` blacklisted, old `L701` `C724310` blacklisted, `C203`/`C204` `C1647` & `0R` `C21189` archived) are eliminated, and `R405`/`R502`/`R507` are bare-copper solder jumpers `JP401`/`JP501`/`JP502`.
  - **Variant B (`biq`, `hardware/variant-b-iq/`, stem `dogtra-rx-biq`) — High-Gain Quadrature I/Q SDR:** Non-MC3361, filterless, modulation-agnostic direct-conversion / low-IF complex I/Q receiver (`rx_iq_sdr` / `mod_rx_iq_sdr`, `801+` ref block) reusing `header_power`, `si5351_clock`, `antenna_rf`, and `envelope` unchanged on the same 3.3 V `J101` pinout. It pairs a `27.195 MHz` parallel LC preselector (`L801 = 330 nH` `C502010` || `C801 = 100 pF` `C14858`, `f0 = 26.41 MHz`, `-3 dB BW = 12.86 MHz`, `32.6 dB` rejection @ 1 MHz, `15.2 dB` @ 81.6 MHz) and `Q801` (`MMBT3904`, `+6.9 dB` unloaded / `-1.5 dB` mixer-loaded stage gain, `27.2 dB` reverse LO isolation, `C804 = 1 nF C0G` `C163508` tapping `RX_IN` -> `ENV_SRC`) with `Si5351A CLK0` at `4x f_LO` (~`108.78 MHz`, unfiltered CMOS clock driven directly by the `Si5351A` `~50 Ohm` internal output driver, no discrete series resistor; `[0.001, 3.299] V`, `tr = 0.50 ns`) driving `U801` (`SN74LVC74ADR`, `C7864`, `SOIC-14`, `f_max >= 150 MHz @ 3.3 V, -40..85 C`) ÷4 Johnson quadrature divider (`LO_I` 0 deg, `LO_Q` 90 deg) and two `SN74LVC1G3157` (`U802`, `U803`, `C10426`) differential commutating I/Q mixers (`R806`/`R807 = 330 R`, `C810`-`C813 = 10 nF`, optional symmetric `-17.5 dB` attenuators `JP801`/`JP802` + `R810`/`R811 = 150 R`), followed by `U805` (`MCP6001T-I/OT`) `1.65 V` `VREF_IQ` buffer and `U804` (`TLV9062IDR`, `C398355`, 10 MHz RRIO dual op-amp, `G = 100`, `HPF = 155 Hz`, `LPF = 14.0 kHz` op-amp / `11.3 kHz` after `1 nF C0G` / `10.8 kHz` `-3 dB` & `16.3 kHz` `-6 dB` mixer-loaded end-to-end = `21.6 kHz` `-3 dB` / `32.6 kHz` `-6 dB` complex BW for ESP32-C3 interleaved ~`41.7 kS/s`/ch `ADC1`, `20.2 dB` @ 41.7 kHz & `35.7 dB` @ 83.3 kHz end-to-end stopband) with `10k/20k` output clamps (`[0.00, 2.20] V` hard-clamped, `1.10 V` midpoint on `ADC_AUDIO` = I, `ADC_Q` = Q, `ADC_SPARE` = 1.10 V ref; verified I/Q balance `0.004 dB`, phase `91.05 deg`, RF-generator-to-ADC gain `+30.8 dB` / `+32.8 dB` per channel from `RX_IN`).
- Hardware notes and validators record ERC, DRC, schematic parity, 3.3 V power budgets, 10 m link budgets, and part verification in `hardware/README.md`, `hardware/parts.md`, and `variant-*/erc.rpt` and `variant-*/drc.rpt`: both `a455` and `biq` pass KiCad 10.0.9 with `0` ERC errors (`6` pre-existing `Jumper` `lib_symbol_mismatch` warnings), `0` DRC violations, `0` unconnected pads, and `0` schematic parity errors; 3.3 V draw is `37.1 / 63.3 mA` RX and `38.9 / 80.1 mA` TX on `a455` and `53.7 / 86.3 mA` RX and `38.6 / 67.3 mA` TX on `biq` (`typ / max`, all `< 100 mA` `J101` header budget, `+3V3_RF` RC drop `< 82 mV`, `< 18%` of `500 mA` `ME6211` LDO); 10 m TX printed loop reaches `35.49 dBuV/m` Peak (`+18.49 dB` over `17 dBuV/m`, `+16.55 dB` eddy-derated, `-52.9 dB` below FCC 47 CFR 15.227), 10 m `J301` quarter-wave RX margin is `+18.77 dB` over `22 dBuV/m` Peak on `a455` (`+12.25 dB` `AE301` bench loop @ 0.5 m) and `+13.38..+19.64 dB` multi-metre on `biq` (`+6.59 dB` @ 0.25 m / `+7.19 dB` @ 0.5 m bench loop); and `check_parts.py check` reports `45` active parts, `9` archived parts, `17` blacklisted entries, `0` errors, and `1` warning for archived `C281107`, whose summary series sheet is not marked accepted. `check --strict` still reports that unused archived-part warning and does not fail on it.
- An I2C display and an I2C digit keypad are out of scope for the first hardware/PCB design.

## Working in hardware/

- Change only the files the current task names.
- Edit shared modules in `hardware/modules/` and variant files in `hardware/variant-*/` incrementally in place via KiCad 10 or `hardware/tools/modular_pcb.py` (`verify-modules`, `extract-module`, `apply-module`, `lock-rf`, `route-unlocked`, `build`). Do not regenerate boards from scratch.
- Keep `locked_rf_nets` tracks and vias (defined in `hardware/modules/manifest.json`) locked with `SetLocked(True)` inside their module `PCB_GROUP` (`mod_*` or `mod_rf_locked`) before running `route-unlocked` so Specctra exports them as `(type fix)`.
- Keep the variants as separate designs.
- Target JLCPCB as the primary pre-assembly vendor (with `JLC04161H-7628` pinned in `.kicad_pcb` stackups and engineering analyses and its layer thicknesses exported in `fab/*-job.gbrjob`, keeping PCBWay as backup); parts are not ordered separately. Check part availability and verify that any substitute matches the footprint. Place an order only when the current task asks for it.
- Treat `hardware/parts.json` as the single source of truth for active parts, verification sources, settled source conflicts, notes, and blacklisted parts (with `LCSC` on schematics as the link key; do not inject synced status/note properties into `.kicad_sch` or `.kicad_pcb` files). Actively verify parts against JLCPCB/LCSC (primary; or PCBWay if using backup) and the manufacturer datasheet, keep notes and source references when available, treat missing online verification as an issue (`python3 hardware/tools/check_parts.py check --strict` must pass before ordering), run `python3 hardware/tools/check_parts.py sync` to update `hardware/parts.md`, and blacklist unresolvable or bad parts instead of using them.
- Keep the stored datasheet PDFs for unused archived parts. `docs/reference/part-specs/C17701180-MTQH201210S100MBT.pdf` is kept on purpose even though `C17701180` is unused, and `docs/reference/part-specs/C281107-MGFL1608F100MT-LF.pdf` is kept for the same unused-part record. Do not delete those files because the parts are no longer fitted.
- Follow [hardware/README.md](hardware/README.md) for stackup, variants, modular layout, and DNP options, and [hardware/parts.md](hardware/parts.md) for part selection and availability notes.

## Scope of a change

Stay inside the assigned task. Leave an unfrozen design choice unfrozen, and leave unpublished protocol details unpublished.
