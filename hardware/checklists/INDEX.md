# Capture-board checklists

Work through these checklists on Variants A, B, and C before placing the single capture-board order.

> **Review gate:** Do not place an order from these checklists alone. Passing ERC or DRC is not a substitute for the Grok Build board review.

## Recommended completion order

1. [`requirements.md`](requirements.md) — requirements, variant coverage, and board outline
2. [`drc-and-layout.md`](drc-and-layout.md) — schematic, DRC, parity, modularity, planes, keepouts, RF layout, decoupling, and mounting holes
3. [`clearance.md`](clearance.md) — fabrication, RF, and assembly clearance targets, plus KiCad Board Setup rule checks
4. [`electrical-rf.md`](electrical-rf.md) — electrical, RF, and circuit checks
5. [`silkscreen.md`](silkscreen.md) — silkscreen and PCB art
6. [`fab-and-parts.md`](fab-and-parts.md) — stackup, manufacturing outputs, and part verification
7. [`ordering.md`](ordering.md) — vendor order placement

## How to use these checklists

- **Scoring:** Numeric rules are `pass` / `fail`. Judgment checks record `pass`, `fix`, or `accept-risk` against the stated rationale and criteria.
- **Naming:** Checks refer to modules and component roles rather than board-specific reference labels. Module names follow [`hardware/modules/manifest.json`](../modules/manifest.json), and net names are architectural signal names.
- **Variant scope:** Checks apply to Variants A, B, and C unless marked otherwise.
  - The IF discriminator bypass jumper is **Variant A only**.
  - `LIM_IN` and the quadrature tank (`QUAD`) are **Variants A and B only**.

## Change-to-Re-Check Trigger Map

| Change category | Checklist files and checks to re-run | CLI / tool commands to run |
| --- | --- | --- |
| 1. Schematic values, stuffing, or BOM (`*.kicad_sch`, `hardware/parts.md`) | [`electrical-rf.md`](electrical-rf.md), [`fab-and-parts.md`](fab-and-parts.md) (BOM identity, multi-source validation, jumper defaults), [`ordering.md`](ordering.md), [`drc-and-layout.md`](drc-and-layout.md) (ERC, parity, cross-variant uniqueness, no open RF stubs) | `kicad-cli sch erc ...` on touched variants; `kicad-cli pcb drc --schematic-parity` in `$TMPDIR`; BOM/CPL export; `validate_rf.py audit --parity` and `validate_rf.py spice` |
| 2. Custom symbols, footprints, courtyards, paste, or silkscreen (`hardware/lib/*`) | [`drc-and-layout.md`](drc-and-layout.md) (parity, part-to-part SMD spacing), [`clearance.md`](clearance.md) (solder mask dam, courtyards, silkscreen), [`silkscreen.md`](silkscreen.md), [`fab-and-parts.md`](fab-and-parts.md) (footprint match, `F.Paste` exclusion, BOM/CPL) | `kicad-cli sch erc ...`; `kicad-cli pcb drc --schematic-parity` in `$TMPDIR`; `validate_rf.py audit`; Gerber, stencil, BOM, and CPL export review |
| 3. Printed loop, tuning, wire-pad, or keepouts in `antenna_rf` (`modules/antenna_rf.kicad_sch`, `hardware/modules/pcb/antenna_rf.json`) | [`requirements.md`](requirements.md), [`electrical-rf.md`](electrical-rf.md) (loop load, wire-pad strain relief, SPDT switch isolation/swing), [`clearance.md`](clearance.md) (keepouts, `ANT` feed clearance), [`drc-and-layout.md`](drc-and-layout.md) (keepouts, loop corners/arcs, no open stubs), [`silkscreen.md`](silkscreen.md), [`fab-and-parts.md`](fab-and-parts.md) (`F.Paste` exclusion, jumper defaults) | `modular_pcb.py verify-modules`; `modular_pcb.py apply-module` / `build` on affected variants; `kicad-cli pcb drc`; `validate_rf.py audit`, `validate_rf.py drc-probe`, and `validate_rf.py spice` |
| 4. Shared or inter-module locked RF copper (`hardware/modules/pcb/*.json`, `hardware/modules/pcb/inter_rf.json`) | [`drc-and-layout.md`](drc-and-layout.md) (module sync, locked RF copper, RF/LO/IF feed traces, IC ground pads), [`clearance.md`](clearance.md) (RF/LO net spacing, analog/IF separation, return-path continuity), [`electrical-rf.md`](electrical-rf.md) | `modular_pcb.py verify-modules`; `modular_pcb.py extract-module` / `apply-module` / `lock-rf` / `build`; `kicad-cli pcb drc`; `validate_rf.py audit` and `validate_rf.py drc-probe` |
| 5. Module placement or unlocked Specctra rerouting (`hardware/modules/manifest.json`, `modular_pcb.py route-unlocked`) | [`requirements.md`](requirements.md) (floorplanning), [`drc-and-layout.md`](drc-and-layout.md) (module sync, locked RF boundaries, SMD spacing, decoupling, ground islands, mounting holes), [`clearance.md`](clearance.md) (fabrication, analog/IF vs. digital, return-path continuity), [`silkscreen.md`](silkscreen.md) | `modular_pcb.py verify-modules`; `modular_pcb.py route-unlocked`; `modular_pcb.py build`; `kicad-cli pcb drc --schematic-parity` in `$TMPDIR`; `validate_rf.py audit` and `validate_rf.py drc-probe` |
| 6. Stackup, `.kicad_pro`, or `.kicad_dru` rules (`variant-*/*.kicad_pro`, `variant-*/*.kicad_dru`) | [`clearance.md`](clearance.md) (fabrication floors, Board Setup rules, `.kicad_dru` rule sync), [`drc-and-layout.md`](drc-and-layout.md) (DRC 0 violations), [`fab-and-parts.md`](fab-and-parts.md) (stackup and `.gbrjob` metadata) | `kicad-cli pcb drc` on all affected variants; `validate_rf.py drc-probe`; `.gbrjob` export and inspection; `check_checklists.py` when editing checklists |

## Related repository documents

- [`docs/requirements.md`](../../docs/requirements.md) — functional, interface, power, and manufacturing requirements
- [`hardware/README.md`](../README.md) — variants, stackup, stuffing, ERC/DRC status, and fabrication files
- [`hardware/parts.md`](../parts.md) — part selection, availability, and BOM/LCSC discrepancies
- [`docs/tools.md`](../../docs/tools.md) — KiCad CLI commands and modular layout workflow
- [`docs/reference/part-specs/`](../../docs/reference/part-specs/INDEX.md) — stored datasheets
- [`AGENTS.md`](../../AGENTS.md) — verification commands and repository rules

## Related tools and checks

- [`hardware/tools/validate_rf.py`](../tools/validate_rf.py) — reusable RF/clearance/DRC validation checks across variants
- [`hardware/tools/check_checklists.py`](../tools/check_checklists.py) — checklist hygiene and consistency validation
- [`hardware/tools/modular_pcb.py`](../tools/modular_pcb.py) — module sync, `hardware/modules/pcb/*.json` and `hardware/modules/pcb/inter_rf.json` verification, RF locking, and bounded unlocked routing (`verify-modules`, `build`, `route-unlocked`)

## Repo skills

- [`.agents/skills/kicad/SKILL.md`](../../.agents/skills/kicad/SKILL.md) — schematic, PCB, ERC, DRC, and Gerber review
- [`.agents/skills/bom/SKILL.md`](../../.agents/skills/bom/SKILL.md) — BOM fields, DNP rows, and LCSC coverage
- [`.agents/skills/lcsc/SKILL.md`](../../.agents/skills/lcsc/SKILL.md) — LCSC stock, package, and JLCPCB library status
- [`.agents/skills/datasheets/SKILL.md`](../../.agents/skills/datasheets/SKILL.md) — pin and limit data from stored PDFs
- [`.agents/skills/spice/SKILL.md`](../../.agents/skills/spice/SKILL.md) — analog subcircuit checks when ngspice is available
- [`.agents/skills/emc/SKILL.md`](../../.agents/skills/emc/SKILL.md) — decoupling, return path, and clock/RF layout screening
- [`.agents/skills/jlcpcb/SKILL.md`](../../.agents/skills/jlcpcb/SKILL.md) and [`.agents/skills/pcbway/SKILL.md`](../../.agents/skills/pcbway/SKILL.md) — fabricator capability and file format
- [`.agents/skills/jlc-production-review/SKILL.md`](../../.agents/skills/jlc-production-review/SKILL.md) — BOM/CPL consistency
