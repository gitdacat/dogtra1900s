# AGENTS.md

Guidance for coding agents working in this repository.

## What this repository is

This project reverse-engineers the radio protocol of a Dogtra 1900S, with a later possibility of controlling the collar from a computer. The 1900S bit timing, tone spacing, and frame format are unpublished.

The work stays low budget and low power. Parts should be available from JLCPCB or PCBWay and orderable pre-assembled. The range of interest is about 10 metres.

## Working rules

- Use GitHub milestones and GitHub issues as the trackers.
- Existing issues can be assigned to milestones without asking. Propose any new issue or checklist before creating it, create it only after approval, and associate every new issue with a milestone.
- One problem per issue. Do not combine several problems into one ticket.
- Issues are trackers, not complete solutions. Do not over-specify the solution in an issue.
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
- [docs/reference/fcc/README.md](docs/reference/fcc/README.md) — public FCC filings
- [docs/reference/part-specs/README.md](docs/reference/part-specs/README.md) — capture-board component datasheets
- [hardware/README.md](hardware/README.md) — chosen hardware approach, current capture-board design, folder layout, stuffing/DNP roles, and fabrication files
- [hardware/parts.md](hardware/parts.md) — part selection, pre-assembly availability, and BOM discrepancy notes
- [firmware/README.md](firmware/README.md) — firmware status

Keep each document focused on the kind of content its name describes: requirements and scope boundaries in `docs/requirements.md`, unfrozen design discussion and open hardware design questions in `docs/design-notes.md`, developer environment setup in `docs/tools.md`, reverse-engineering findings and remote/protocol open questions in `docs/research/`, external filings and datasheets in `docs/reference/`, and capture-board design, libraries, variant files, scripts, and part availability in `hardware/` (see `hardware/README.md` for its internal layout). Treat `docs/design-notes.md` as unfrozen discussion.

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
- `hardware/` currently holds capture-board variants A (`variant-a-455/`), B (`variant-b-10m7/`), and C (`variant-c-dc/`), still in KiCad 9 format pending the KiCad 10 upgrade ([#49](https://github.com/gitdacat/dogtra1900s/issues/49)). The number of variants is not a fixed requirement. Each board is currently 75 mm × 100 mm (expandable within JLCPCB/PCBWay capability if layout requires it), 4 copper layers, and 1.6 mm thick. The boards currently connect to an external ESP32-C3 board through a labeled 2.54 mm header. Header J1 expects 3.3 V.
- Hardware notes record ERC and DRC results in `hardware/README.md` and in `variant-*/erc.rpt` and `variant-*/drc.rpt`.
- An I2C display and an I2C digit keypad are out of scope for the first hardware/PCB design.

## Working in hardware/

- Change only the files the current task names.
- `hardware/tools/generate_designs.py` deletes each variant folder and rebuilds the KiCad projects, PCBs, manufacturing files, and renders. Prefer incremental module edits over running that script.
- Keep the variants as separate designs.
- Target JLCPCB or PCBWay pre-assembly; parts are not ordered separately. Check part availability and verify that any substitute matches the footprint. Place an order only when the current task asks for it.
- Follow [hardware/README.md](hardware/README.md) for stackup, variants, and DNP options, and [hardware/parts.md](hardware/parts.md) for part selection and availability notes.

## Scope of a change

Stay inside the assigned task. Leave an unfrozen design choice unfrozen, and leave unpublished protocol details unpublished.
