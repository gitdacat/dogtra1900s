---
name: pcbway
description: PCBWay PCB fabrication and assembly — turnkey/consigned assembly, design rules, ordering workflow. Alternative to JLCPCB for manufacturing. Use with KiCad. Use this skill when the user mentions PCBWay, needs turnkey assembly (PCBWay sources parts by MPN), has parts not available on LCSC, needs assembled boards with non-LCSC components, wants to compare PCBWay vs JLCPCB, or needs assembly with parts sourced globally rather than from LCSC only. For gerber/CPL export, stencil ordering, and BOM management, see the `bom` skill.
---

## This repository

These constraints override conflicting instructions later in this file.

- Read `AGENTS.md`, `docs/tools.md`, `hardware/README.md`, and `hardware/parts.md` first.
- Work on one variant at a time under `hardware/variant-a-455/` or `hardware/variant-b-iq/`.
- Do not run `hardware/tools/generate_designs.py`. Prefer incremental module edits.
- Do not change schematics, PCBs, fabrication outputs, or firmware unless the current task asks for that change.
- For a read-only KiCad 10 DRC with `--schematic-parity`, copy the variant folder into `$TMPDIR` first. Do not refill zones to hide unfilled copper.
- Write analyzer JSON, SPICE decks, and other regenerable output under `$TMPDIR`, not into `hardware/`.
- Datasheets already live in `docs/reference/part-specs/`. Use those PDFs before downloading another copy.
- Part selection, LCSC numbers, and availability notes live in `hardware/parts.md`. A substitute must match the footprint.
- RF, LO, crystal, antenna, and IF traces stay deliberately routed and locked. Use the autorouter only on remaining unlocked nets.
- Keep `In1.Cu` as `GND` and `In2.Cu` as `GND2` solid ground planes. Committed `.kicad_pcb` stackups and analyses use JLCPCB `JLC04161H-7628` (primary, with layer thicknesses exported in `.gbrjob`); update stackup metadata and re-export `.gbrjob` before ordering if switching to PCBWay (backup).
- DigiKey, Mouser, and element14 skills are not installed here. Use LCSC and the local datasheets.
- Do not place orders, upload files, send messages to a fabricator, or write a numeric assembled-board quantity.
- Firmware is out of scope.
- Passing ERC, DRC, or an analyzer is not a substitute for the board review required by `AGENTS.md`.

# PCBWay — PCB Fabrication & Assembly

PCBWay is a PCB fabrication and assembly service based in Shenzhen, China. It is an alternative to JLCPCB with similar capabilities and pricing.

This repository pins **JLCPCB** as the primary fabrication and pre-assembly vendor and keeps **PCBWay** as backup. Parts are not ordered separately. Use this skill only when checking backup PCBWay capability, turnkey BOM/CPL expectations, or DFM constraints. Do not place an order unless the current task asks for that.

## Related Skills

| Skill | Purpose |
|-------|---------|
| `kicad` | Read/analyze KiCad project files, DFM scoring |
| `bom` | BOM management, gerber/CPL export, stencil ordering |
| `lcsc` | Search LCSC when checking parts that JLCPCB or PCBWay may assemble |
| `jlcpcb` | JLCPCB PCB fabrication & assembly (primary alternative) |
| `emc` | EMC pre-compliance risk analysis — run before fab to catch EMC issues |
| `spice` | SPICE simulation — verify analog subcircuits before committing to fab |

## Key Differences from JLCPCB

| Feature | PCBWay | JLCPCB |
|---------|--------|--------|
| Component sourcing | Turnkey (PCBWay sources by MPN) | LCSC parts library (you provide LCSC PNs) |
| Parts library | No fixed library — sources globally | LCSC library (basic/extended parts) |
| Assembly fee model | Quote-based per project | Per-part fees (basic free, extended $3 each) |
| Pricing turnaround | **Manual quote, 1–2 business days** | Instant online pricing |
| BOM format | MPN-based (manufacturer part numbers) | LCSC PN-based |

> **Plan around manual quoting.** PCBWay assembly requires a human-reviewed quote before you can place the order — typically 1-2 business days after uploading files. JLCPCB shows assembly pricing instantly at checkout. If you're prototyping and need to iterate quickly, the JLCPCB feedback loop is much tighter. PCBWay's value is in sourcing parts JLCPCB can't, not in turnaround speed.

**When to use PCBWay over JLCPCB:**
- Parts not available on LCSC — PCBWay sources globally by MPN
- Need turnkey sourcing — provide MPNs, PCBWay handles procurement
- Prefer quote-based pricing over per-part fee model
- Need consigned/kitted assembly (you ship parts to PCBWay)
- Timeline allows for the manual-quote turnaround

## Assembly Options

| Option | Description |
|--------|-------------|
| **Turnkey** | PCBWay sources all parts by MPN — you just provide the BOM |
| **Partial turnkey** | PCBWay sources some parts, you supply others |
| **Consigned/Kitted** | You supply all parts, PCBWay assembles |

## BOM Format for Assembly

PCBWay accepts XLS, XLSX, or CSV BOMs.

### Turnkey / Partial Turnkey BOM

```csv
Line#,Qty,Designator,MPN,Manufacturer,Description,Package,Type
1,3,"C1,C2,C5",GRM155R71C104KA88D,Murata,100nF 16V X7R MLCC,0402,SMD
2,1,U1,ESP32-S3-WROOM-1-N16R8,Espressif,ESP32-S3 WiFi/BT module,ESP32-S3-WROOM-1,SMD
```

Required columns:
| Column | Description |
|--------|-------------|
| `Line#` | Row number |
| `Qty` | Quantity per board |
| `Designator` | Reference designators (comma-separated) |
| `MPN` | Manufacturer Part Number — PCBWay sources by this |
| `Manufacturer` | Manufacturer name |
| `Description` | Part description |
| `Package` | Footprint/package name |
| `Type` | `SMD`, `THT` (through-hole), or `Hybrid` |

For turnkey, the **MPN** is the critical field — PCBWay uses it to source parts from their global supply chain.

### KiCad BOM Export for PCBWay

1. In KiCad, ensure MPN and Manufacturer fields are populated in symbol properties
2. Export via Edit Symbol Fields > Export CSV
3. Reformat columns to match PCBWay's expected format (add Line#, Qty, Type columns)

For gerber export settings and CPL format, see the `bom` skill — both JLCPCB and PCBWay use the same formats.

## PCB Design Rules (PCBWay Capabilities)

### Standard PCB (1-2 layers)

| Parameter | Minimum |
|-----------|---------|
| Trace width | 0.1mm (4mil) |
| Trace spacing | 0.1mm (4mil) |
| Via diameter | 0.3mm |
| Via drill | 0.15mm |
| Annular ring | 0.15mm (6mil) |
| Min hole size | 0.15mm |
| Board thickness | 0.2-3.2mm (default 1.6mm) |
| Min board size | 3x3mm |
| Max board size | 600x1200mm (1-2 layer) |

These minima are not one via recipe: a 0.3 mm via on a 0.15 mm drill leaves a (0.3 − 0.15) / 2 = 0.075 mm ring, below the 0.15 mm ring above. The numbers were not re-checked against PCBWay's current page; check its capability page for the via pad, drill and ring that apply together.

### Multi-layer (4+ layers)

| Parameter | Minimum |
|-----------|---------|
| Trace width | 0.09mm (3.5mil) |
| Trace spacing | 0.09mm (3.5mil) |
| Via drill | 0.15mm |
| Layer count | Up to 14 layers (standard), 24+ (advanced) |
| Max board size | 560x1150mm |

### Additional Capabilities

| Feature | Specification |
|---------|---------------|
| Copper weight (outer) | 1oz-8oz |
| Copper weight (inner) | 1oz-4oz |
| Solder mask colors | Green, Red, Yellow, Blue, White, Black, Matt Green, Matte Black, Purple |
| Silkscreen colors | White, Black, Yellow |
| Surface finishes | HASL (leaded/lead-free), ENIG, OSP, Hard Gold, Immersion Silver/Tin, ENEPIG |
| Impedance control | +/-10% tolerance |
| Castellated holes | >=0.4mm diameter |

### Importing DRU into KiCad

If you have a PCBWay `.kicad_dru` design rules file, import it in KiCad Board Editor > Board Setup > Design Rules > Import Settings.

## Assembly Constraints

- **Minimum order**: 5 PCBs
- **Sides**: Top, bottom, or both
- **Component types**: SMD, through-hole, or mixed
- **Fine-pitch**: BGA and QFP supported
- **Assembly drawings**: recommended (photos/diagrams of special placement)
- **Special instructions**: add notes for polarity, orientation, or non-standard placement

## File checks before any order

Do not upload files, request a quote, or place an order unless the current task asks for that. When a task does ask for fabrication files, use the commands in `AGENTS.md` and `docs/tools.md`. Check current PCBWay capability pages before choosing board size, layer count, or assembly options. The partner order API is not used here.

## Tips

- **MPN is what matters** — unlike JLCPCB (LCSC PNs), PCBWay sources globally by Manufacturer Part Number
- **Turnkey is easiest** — just provide MPNs in BOM, PCBWay handles sourcing
- **Assembly requires manual quoting** — unlike JLCPCB's instant pricing, PCBWay reviews your files and provides a custom quote (typically 1-2 business days). Factor this into your timeline.
- **Assembly drawings help** — submit photos or annotated PDFs for complex placement
- **Lead time varies** — turnkey assembly depends on component sourcing time; check with PCBWay
- **Rotation offsets** — PCBWay may have different rotation conventions than KiCad; verify with assembly drawings
- **Solder mask colors** — more options than JLCPCB (includes purple, matt variants)
- **Edge clearance** — keep copper >=0.3mm from board edge
