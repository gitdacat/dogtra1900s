# Capture-board checklists

Work through these checklists on Variants A (`variant-a-455/`, stem `dogtra-rx-a455`), B (`variant-b-iq/`, stem `dogtra-rx-biq`), and the both-fitted board (`variant-both/`, stem `dogtra-rx-both`) before placing the single capture-board order.

> **Review gate:** Do not place an order from these checklists alone. Passing ERC or DRC is not a substitute for the board review.

## Recommended completion order

1. Check directly against [`docs/requirements.md`](../../docs/requirements.md) — verify variant coverage, RF/signaling, interface, power, and manufacturing requirements against the single requirements spec (never duplicate requirements into a checklist file, and never treat simulated or measured board results as requirements)
2. [`drc-and-layout.md`](drc-and-layout.md) — schematic, DRC, parity, board outline, floorplanning, modularity, planes, keepouts, RF layout, decoupling, and mounting holes
3. [`clearance.md`](clearance.md) — fabrication, RF, and assembly clearance targets, plus KiCad Board Setup rule checks
4. [`electrical-rf.md`](electrical-rf.md) — electrical, RF, and circuit checks
5. [`silkscreen.md`](silkscreen.md) — silkscreen and PCB art
6. [`fab-and-parts.md`](fab-and-parts.md) — stackup, manufacturing outputs, and part verification
7. [`ordering.md`](ordering.md) — vendor order placement

## How to use these checklists

- **Requirements source of truth:** Always check directly against [`docs/requirements.md`](../../docs/requirements.md). Never duplicate requirements into `hardware/checklists/`, and never treat simulated or measured board results as requirements.

- **Scoring:** Numeric rules are `pass` / `fail`. Judgment checks record `pass`, `fix`, or `accept-risk` against the stated rationale and criteria.
- **Naming:** Checks refer to modules and component roles rather than board-specific reference labels. Module names follow [`hardware/modules/manifest.json`](../modules/manifest.json), and net names are architectural signal names.
- **Variant scope:** Checks apply to Variants A and B and to the both-fitted board unless marked otherwise.
  - The `MC3361B` superhet core, 455 kHz ceramic IF filter / AC-coupled bypass, `470 µH` quadrature tank (`MIX_OUT`, `LIM_IN`, `QUAD`), and superhet audio conditioning (`mc3361_core`, `if_455`, `audio_superhet`) are on **Variant A (`a455`)** and on the **both-fitted** board.
  - The 27.195 MHz LC preselector, unilateral RF buffer, divide-by-4 quadrature LO, differential commutating I/Q mixers, and complex baseband amplifier/clamp chain (`rx_iq_sdr`) are on **Variant B (`biq`)** and on the **both-fitted** board.
  - The both-fitted board selects one receive path with a DIP switch. The default is the 455 kHz superhet path. Confirm the unused path is unpowered, the host matches the selected path, and no DIP position can short supplies or fight a driven output.

## Change-to-re-check trigger map

When modifying any hardware area below, re-run the matching checklist sections and automated scripts before committing:

| Hardware change | Re-check checklists | Automated checks |
| --- | --- | --- |
| Printed loop, tuning bank, or wire pad (`antenna_rf`) | [`electrical-rf.md`](electrical-rf.md), [`clearance.md`](clearance.md), [`fab-and-parts.md`](fab-and-parts.md), [`silkscreen.md`](silkscreen.md) | `modular_pcb.py verify-modules`, `modular_pcb.py build`, `validate_rf.py all` |
| Keepouts or custom DRC rules (`.kicad_dru`, `antenna_rf`) | [`clearance.md`](clearance.md), [`drc-and-layout.md`](drc-and-layout.md) | `modular_pcb.py verify-modules`, `validate_rf.py keepout-proof` |
| Envelope, TX LPF, DC block, Variant A 455 kHz IF/superhet, or Variant B quadrature I/Q SDR (`envelope`, `antenna_rf`, `mc3361_core`, `if_455`, `audio_superhet`, `rx_iq_sdr`) | [`electrical-rf.md`](electrical-rf.md), [`drc-and-layout.md`](drc-and-layout.md), [`fab-and-parts.md`](fab-and-parts.md) | `modular_pcb.py verify-modules`, `modular_pcb.py build`, `validate_rf.py all`, `.agents/skills/jlc-production-review/scripts/check_bom_cpl.py` |
| Clock, crystal load, or power rails (`si5351_clock`, `header_power`) | [`electrical-rf.md`](electrical-rf.md), [`clearance.md`](clearance.md), [`fab-and-parts.md`](fab-and-parts.md) | `modular_pcb.py build`, `validate_rf.py audit`, `validate_rf.py budgets`, `.agents/skills/jlc-production-review/scripts/check_bom_cpl.py` |
| BOM, LCSC, or solder-jumper/stuffing changes (any module) | [`fab-and-parts.md`](fab-and-parts.md), [`ordering.md`](ordering.md) | `python3 hardware/tools/check_parts.py check --strict`, `modular_pcb.py build`, `validate_rf.py audit`, `.agents/skills/jlc-production-review/scripts/check_bom_cpl.py` |
| Checklist prose edits (`hardware/checklists/*.md`) | [`INDEX.md`](INDEX.md) | `python3 hardware/tools/check_checklists.py` |

## Related repository documents

- [`docs/requirements.md`](../../docs/requirements.md) — functional, interface, power, and manufacturing requirements
- [`hardware/README.md`](../README.md) — variants, stackup, stuffing, ERC/DRC status, and fabrication files
- [`hardware/parts.md`](../parts.md) and [`hardware/parts.json`](../parts.json) — part verification workflow, active registry, settled conflicts, blacklist, and availability notes
- [`docs/tools.md`](../../docs/tools.md) — KiCad CLI commands and modular layout workflow
- [`docs/reference/part-specs/`](../../docs/reference/part-specs/INDEX.md) — stored datasheets
- [`AGENTS.md`](../../AGENTS.md) — verification commands and repository rules

## Repo skills

- [`.agents/skills/kicad/SKILL.md`](../../.agents/skills/kicad/SKILL.md) — schematic, PCB, ERC, DRC, and Gerber review
- [`.agents/skills/bom/SKILL.md`](../../.agents/skills/bom/SKILL.md) — BOM fields, DNP rows, and LCSC coverage
- [`.agents/skills/lcsc/SKILL.md`](../../.agents/skills/lcsc/SKILL.md) — LCSC stock, package, and JLCPCB library status
- [`.agents/skills/datasheets/SKILL.md`](../../.agents/skills/datasheets/SKILL.md) — pin and limit data from stored PDFs
- [`.agents/skills/spice/SKILL.md`](../../.agents/skills/spice/SKILL.md) — analog subcircuit checks when ngspice is available
- [`.agents/skills/emc/SKILL.md`](../../.agents/skills/emc/SKILL.md) — decoupling, return path, and clock/RF layout screening
- [`.agents/skills/jlcpcb/SKILL.md`](../../.agents/skills/jlcpcb/SKILL.md) (primary) and [`.agents/skills/pcbway/SKILL.md`](../../.agents/skills/pcbway/SKILL.md) (backup) — fabricator capability and file format
- [`.agents/skills/jlc-production-review/SKILL.md`](../../.agents/skills/jlc-production-review/SKILL.md) — BOM/CPL consistency
