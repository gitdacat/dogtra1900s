# dogtra1900s

Reverse-engineering the 27.195 MHz radio protocol of a Dogtra 1900S, with the later possibility of controlling the collar from a computer. The 1900S bit timing, tone spacing, and frame format are not known yet.

The work stays low budget and low power. Parts should be available from JLCPCB or PCBWay and orderable pre-assembled. The range of interest is about 10 metres.

## Repository layout

- [`docs/requirements.md`](docs/requirements.md) — functional, signaling, interface, power, manufacturing, scope, and safety requirements.
- [`docs/design-notes.md`](docs/design-notes.md) — unfrozen design discussion, technical notes, and open design questions.
- [`docs/tools.md`](docs/tools.md) — developer environment, CLI tool setup, and modular layout/routing workflow (KiCad, Python, Freerouting, Git/GitHub CLI).
- [`docs/research/`](docs/research/) — reverse-engineering and hardware research findings:
  - [`docs/research/official-remote-hardware/`](docs/research/official-remote-hardware/README.md) — teardown notes, chip markings, FCC comparison, related public work, open questions, and photos of the real remote.
- [`docs/reference/`](docs/reference/) — external third-party reference documents:
  - [`docs/reference/fcc/`](docs/reference/fcc/README.md) — public FCC filings (`SWN-ARCHANDSFREE` and `SWN-1900S`).
  - [`docs/reference/part-specs/`](docs/reference/part-specs/README.md) — manufacturer datasheets for capture-board components.
- [`hardware/`](hardware/) — KiCad 10 capture-board designs, libraries, manufacturing files, renders, scripts, and part availability notes. The design is finished in a single order with no reorder, using multiple board variants so the one order covers the cases that could fail:
  - [`hardware/README.md`](hardware/README.md) — chosen hardware approach, folder layout, board stackup, variants, power, header pinout, circuit overview, stuffing/DNP roles, fabrication files, and ERC/DRC status.
  - [`hardware/parts.md`](hardware/parts.md) — part selection, alternate candidates, rejected parts, pre-assembly availability notes, and BOM/LCSC discrepancies.
  - [`hardware/checklist-pre-ordering.md`](hardware/checklist-pre-ordering.md) — self-contained pre-production and pre-ordering checks for Variants A, B, and C.
  - [`hardware/checklist-clearance.md`](hardware/checklist-clearance.md) — fabrication, RF, and assembly clearance targets for JLCPCB and PCBWay.
  - [`hardware/modules/`](hardware/modules/) — shared hierarchical schematic sub-sheets, module manifest, and relative-coordinate PCB module definitions.
  - `hardware/variant-*/` — KiCad variant projects (`variant-a-455/`, `variant-b-10m7/`, `variant-c-dc/`), ERC/DRC reports, and `fab/` manufacturing outputs.
  - [`hardware/lib/`](hardware/lib/) — shared custom KiCad symbol and footprint libraries.
  - [`hardware/renders/`](hardware/renders/) — top and bottom 3D board renders.
  - [`hardware/tools/`](hardware/tools/) — incremental modular PCB CLI (`modular_pcb.py`; environment setup lives in [`docs/tools.md`](docs/tools.md)).
- [`firmware/`](firmware/) — firmware. Nothing is implemented yet.

Coding agents should also read [`AGENTS.md`](AGENTS.md).
