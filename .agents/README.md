# Agent skills

Project-local skills for KiCad 10 capture-board review, SPICE checks, LCSC part checks, and fabrication-file checks.

Read [`AGENTS.md`](../AGENTS.md) first. These skills do not replace the repository rules.

| Skill | Use |
| --- | --- |
| [`kicad`](skills/kicad/SKILL.md) | Parse and review one variant schematic, PCB, or Gerber set |
| [`spice`](skills/spice/SKILL.md) | Run ngspice checks on detected analog subcircuits |
| [`emc`](skills/emc/SKILL.md) | Screen decoupling, return paths, clocks, and RF layout risks |
| [`datasheets`](skills/datasheets/SKILL.md) | Read pin and limit data from stored PDFs |
| [`bom`](skills/bom/SKILL.md) | Check BOM fields, DNP rows, and LCSC coverage |
| [`lcsc`](skills/lcsc/SKILL.md) | Check LCSC stock, package, and JLCPCB library status |
| [`lcsc-footprint`](skills/lcsc-footprint/SKILL.md) | Download and check the LCSC/EasyEDA footprint and 3D model for a purchased part |
| [`jlcpcb`](skills/jlcpcb/SKILL.md) | Check JLCPCB capability and fabrication-file format |
| [`pcbway`](skills/pcbway/SKILL.md) | Check PCBWay capability and fabrication-file format |
| [`readable-schematic-layout`](skills/readable-schematic-layout/SKILL.md) | Review readability and prove a presentation-only edit kept the netlist |
| [`jlc-production-review`](skills/jlc-production-review/SKILL.md) | Check BOM/CPL consistency and, later, factory production files |

License notices: [`NOTICE.md`](NOTICE.md).
