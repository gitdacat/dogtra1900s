# dogtra1900s

Reverse-engineering the 27.195 MHz radio protocol of a Dogtra 1900S, with the later possibility of controlling the collar from a computer. The 1900S bit timing, tone spacing, and frame format are not known yet.

The work stays low budget and low power. JLCPCB is pinned as the primary PCB fabrication and pre-assembly vendor (`JLC04161H-7628` stackup and LCSC/JLCPCB part sourcing, with PCBWay kept as backup). The range of interest is about 10 metres.

## Repository layout

- [`docs/requirements.md`](docs/requirements.md) — functional, signaling, interface, power, manufacturing, scope, and intended-use requirements.
- [`docs/design-notes.md`](docs/design-notes.md) — unfrozen design discussion, technical notes, and open design questions.
- [`docs/tools.md`](docs/tools.md) — developer environment, CLI tool setup, and modular layout/routing workflow (KiCad, Python, Freerouting, Git/GitHub CLI).
- [`docs/research/`](docs/research/) — reverse-engineering and hardware research findings:
  - [`docs/research/official-remote-hardware/`](docs/research/official-remote-hardware/README.md) — teardown notes, chip markings, FCC comparison, related public work, open questions, and photos of the real remote.
- [`docs/reference/`](docs/reference/) — external third-party reference documents:
  - [`docs/reference/fcc/`](docs/reference/fcc/INDEX.md) — public FCC filings (`SWN-ARCHANDSFREE` and `SWN-1900S`).
  - [`docs/reference/part-specs/`](docs/reference/part-specs/INDEX.md) — manufacturer datasheets for capture-board components.
- [`hardware/`](hardware/) — KiCad 10 capture-board designs, libraries, manufacturing files, renders, scripts, and part availability notes. The design is finished in a single order with no reorder, using two complementary board variants (`variant-a-455/` and `variant-b-iq/`) so the single order covers both narrowband 455 kHz superhet reception and filterless quadrature I/Q SDR capture:
  - [`hardware/README.md`](hardware/README.md) — chosen hardware approach, folder layout, board stackup, variants, power and link budgets, header pinout, circuit overview, stuffing/DNP roles, fabrication files, and ERC/DRC status.
  - [`hardware/parts.md`](hardware/parts.md) — part selection, alternate candidates, blacklisted/archived parts, pre-assembly availability notes, and BOM/LCSC verification.
  - [`hardware/checklists/`](hardware/checklists/INDEX.md) — pre-production, clearance, and ordering checklists for Variants A and B.
  - [`hardware/modules/`](hardware/modules/) — shared hierarchical schematic sub-sheets, module manifest, and relative-coordinate PCB module definitions.
  - `hardware/variant-*/` — KiCad variant projects (`variant-a-455/` for the 455 kHz MC3361B superhet `dogtra-rx-a455` and `variant-b-iq/` for the high-gain quadrature I/Q SDR `dogtra-rx-biq`), ERC/DRC reports, and `fab/` manufacturing outputs.
  - [`hardware/lib/`](hardware/lib/) — shared custom KiCad symbol and footprint libraries.
  - [`hardware/renders/`](hardware/renders/) — top and bottom 3D board renders.
  - [`hardware/tools/`](hardware/tools/) — incremental modular PCB CLI (`modular_pcb.py`), RF/SPICE/budget validator (`validate_rf.py`), part specification linter (`check_parts.py`), and checklist linter (`check_checklists.py`); environment setup lives in [`docs/tools.md`](docs/tools.md).
- [`firmware/`](firmware/) — firmware. Nothing is implemented yet.

Coding agents should also read [`AGENTS.md`](AGENTS.md).
