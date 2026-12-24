# dogtra1900s

Starting notes for reverse-engineering the radio protocol of a Dogtra 1900S, with the later possibility of controlling the collar from a computer. The 1900S bit timing, tone spacing, and frame format are not known yet.

The work is meant to stay low budget and low power. Parts should be available from JLCPCB or PCBWay and orderable pre-assembled. The range of interest is about 10 metres.

## Folders

- [`docs/`](docs/) — project documents. The user requirements collected so far are in [`docs/requirements.md`](docs/requirements.md). Notes on the real remote hardware are in [`docs/official-remote-hardware.md`](docs/official-remote-hardware.md). Public FCC filings are in [`docs/fcc/`](docs/fcc/). Capture-board part datasheets are in [`docs/part-specs/`](docs/part-specs/).
- [`firmware/`](firmware/) — firmware. Nothing is implemented yet.
- [`hardware/`](hardware/) — KiCad PCB designs, manufacturing files, and the combined order list. Firmware is not part of this hardware drop. The design is finished in a single order, and there must never be a reorder. More than one board variant is used so that the one order covers the cases that could fail; see [`hardware/README.md`](hardware/README.md).

## Requirements

See [docs/requirements.md](docs/requirements.md). That document separates confirmed facts, design choices that were discussed but not frozen, and open questions.

Coding agents should also read [AGENTS.md](AGENTS.md).
