# AGENTS.md

Guidance for coding agents working in this repository.

## What this repository is

This project reverse-engineers the radio protocol of a Dogtra 1900S, with a later possibility of controlling the collar from a computer. The 1900S bit timing, tone spacing, and frame format are unpublished.

The work stays low budget and low power. Parts should be available from JLCPCB or PCBWay and orderable pre-assembled. The range of interest is about 10 metres.

## Working rules

- Use GitHub milestones and GitHub issues as the trackers for the work.
- One problem per issue. Do not put several problems in one ticket.
- Issues are trackers, not complete solutions. Do not over-specify the solution in an issue.
- Issue and pull request text should describe the work objectively. Do not name people, and do not write who asked for or wanted something.
- Use Grok Build for repository work when possible.
- Prefer incremental edits to the board design. Do not regenerate every board from scratch on each change. Modularize the design so modules can be edited and reused.

## Read these first

- [README.md](README.md) — project overview and folder map
- [docs/requirements.md](docs/requirements.md) — confirmed facts, requirements, unfrozen discussion, open questions, and the recorded PCB decision
- [hardware/README.md](hardware/README.md) — current capture-board design
- [hardware/ORDER.md](hardware/ORDER.md) — combined order list and ordering notes
- [firmware/README.md](firmware/README.md) — firmware status

`docs/requirements.md` separates confirmed facts, requirements, design choices that were discussed but not frozen, out-of-scope items, and open questions. Treat the unfrozen section as discussion. The later PCB decision section, together with the files under `hardware/`, records the current boards.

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
- `hardware/` holds three KiCad 9 capture-board variants: A (`variant-a-455/`), B (`variant-b-10m7/`), and C (`variant-c-dc/`). Each board is 75 mm × 100 mm, 4 copper layers, and 1.6 mm thick. The boards connect to an external ESP32-C3 board through a labeled 2.54 mm header. Header J1 expects 3.3 V.
- Hardware notes record ERC and DRC results in `hardware/README.md` and in `variant-*/erc.rpt` and `variant-*/drc.rpt`.
- An I2C display and an I2C digit keypad are out of scope for the first hardware/PCB design.

## Working in hardware/

- Change only the files the current task names.
- `hardware/tools/generate_designs.py` deletes each variant folder and rebuilds the KiCad projects, PCBs, manufacturing files, and renders. Prefer incremental module edits over running that script.
- Keep the three variants as separate designs. Order notes say to upload them as separate orders.
- Recheck LCSC numbers and stock on the order day. Match any substitute to the footprint. Place an order only when the current task asks for it.
- Follow [hardware/ORDER.md](hardware/ORDER.md) for stackup, Gerbers, BOM, CPL, DNP parts, and hand-solder items.

## Scope of a change

Stay inside the assigned task. Leave an unfrozen design choice unfrozen, and leave unpublished protocol details unpublished.
