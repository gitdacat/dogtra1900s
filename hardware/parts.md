# Part selection and availability

The capture boards target JLCPCB or PCBWay pre-assembly rather than separate loose-part procurement. Per-variant bills of materials live in each variant's `fab/*-BOM.csv`, and component datasheets live in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

This file documents the part verification workflow, key part selections, alternate part candidates, pre-assembly availability notes, BOM/LCSC discrepancies, and the synced design part registry and blacklist generated from [`hardware/parts.json`](parts.json).

## Part verification, conflict resolution, and blacklisting workflow

[`hardware/parts.json`](parts.json) is the design-scoped single source of truth for every purchased part used across Variants A, B, and C and all blacklisted parts. [`hardware/tools/check_parts.py`](tools/check_parts.py) validates schematics, PCB footprints, BOM CSVs, and local datasheets read-only (keeping KiCad files free of duplicated status/note properties) and generates the tables below.

### Verification rules

- **`verified: false`** — Initial state for parts not yet confirmed online. Treated as a warning by `check_parts.py check` and a blocking failure by `check_parts.py check --strict`; actively verify every part before ordering.
- **`verified: true`** — Confirmed across at least two independent primary online source groups recorded in `sources` (as a list of names or `{source: reference/URL}`): `lcsc`/`jlcpcb` (ordering catalog group), `pcbway`, and `manufacturer_datasheet`/`manufacturer_page` (manufacturer group). `local_datasheet` may be noted as a baseline but does not count as an online source group.
- **`conflict`** (optional, only when `verified: true`) — Records differing readings when databases listing the same LCSC number (or the ordering listing vs. the manufacturer datasheet) disagreed, together with `resolution`, so a later review does not re-flag a settled discrepancy. Unresolved conflicts must not stay in `parts` — move them to `blacklist`.
- **`note`** (optional) — Kept whenever useful part context or an open issue reference is available; omitted when none is needed.
- **`blacklist`** — Rejected LCSC numbers or MPNs (with optional `for: "<variant>:<ref>"` linking rejected candidates to an unassigned DNP footprint, `issue`, and `replaced_by`). Blacklisted LCSC numbers and MPNs fail `check_parts.py check` across the registry, schematics, PCBs, and BOMs.

### Workflow steps

1. **Inspect a part or use site** before modifying a schematic or reviewing a board:
   ```sh
   python3 hardware/tools/check_parts.py show C1002
   python3 hardware/tools/check_parts.py show FL802
   ```
2. **Add or update a part** in [`hardware/parts.json`](parts.json) with `mpn`, `manufacturer`, `spec`, `value`, `footprint`, `datasheet` (plus `datasheet_exact: false` if only a series sheet is stored), `verified`, and optional `sources`, `conflict`, and `note`.
3. **Regenerate the summary tables** in this file (`sync` updates `hardware/parts.md` only and does not modify KiCad files):
   ```sh
   python3 hardware/tools/check_parts.py sync
   ```
4. **Blacklist bad or unresolvable parts** (for example, unresolved source conflicts, missing/unmatched datasheet, or excessive tolerance) so they cannot be used on any board:
   ```sh
   python3 hardware/tools/check_parts.py blacklist --lcsc C1604 --reason "2.2nF X7R, not 220pF C0G" --issue "#54" --replaced-by C27675
   python3 hardware/tools/check_parts.py sync
   ```
5. **Lint / DRC the design** after edits and before ordering:
   ```sh
   # Fails (exit 1) on blacklisted parts (by LCSC or MPN), unregistered parts, value/footprint
   # mismatches, unverified parts carrying conflicts, verified claims lacking >=2 independent
   # source groups, missing PDFs, schematic/PCB/BOM drift, or stale hardware/parts.md
   python3 hardware/tools/check_parts.py check

   # Single-variant check
   python3 hardware/tools/check_parts.py check --variant a455

   # Pre-order strict gate (also fails on unverified parts, series datasheets,
   # missing PCB/DNP LCSC fields, ambiguous comments, and BOM non-part leaks)
   python3 hardware/tools/check_parts.py check --strict
   ```

## Part registry and blacklist

Generated from [`hardware/parts.json`](parts.json) and the variant schematics by `python3 hardware/tools/check_parts.py sync`. Do not edit between the generated markers by hand.

<!-- BEGIN GENERATED PART REGISTRY (managed by hardware/tools/check_parts.py sync) -->
<!-- Registry summary: 47 active parts, 17 blacklisted entries -->

### Active design parts (use sites, verification, and conflicts)

| LCSC | MPN | Spec | Use sites (A / B / C) | Datasheet | Verified | Sources / Conflict / Note |
| --- | --- | --- | --- | --- | --- | --- |
| `C1002` | `GZ1608D601TF` | 600R +/-25% @ 100MHz, 0.45R max DCR, 200mA, 0603 ferrite bead | A/B: `FB101, FB102` | [C1002-GZ1608D601TF.pdf](../docs/reference/part-specs/C1002-GZ1608D601TF.pdf) | `yes` | Sources: jlcpcb (https://jlcpcb.com/partdetail/C1002), manufacturer_datasheet (docs/reference/part-specs/C1002-GZ1608D601TF.pdf) \| JLCPCB library lists GZ1608D601TF 600 ohm +/-25% @ 100 MHz, 450 mOhm DCR, 200 mA, 0603. No LCSC retail page. Sunlord GZ series sheet covers GZ1608. |
| `C1588` | `CL10B102KB8NNNC` | 1nF +/-10% 50V X7R 0603 MLCC | A: `C401, C506`; B: `C401` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C1588.html), jlcpcb (https://jlcpcb.com/partdetail/C1588), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) \| Shares '1nF' value/comment with C0G capacitor C163508 (#113). |
| `C1647` | `CL10C180JB8NNNC` | 18pF +/-5% 50V C0G 0603 MLCC | unused | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C1647.html), jlcpcb (https://jlcpcb.com/partdetail/C1647), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) \| DNP C203/C204 value exceeds Si5351A external crystal load cap limits (#115). |
| `C1653` | `CL10C220JB8NNNC` | 22pF +/-5% 50V C0G 0603 MLCC | A: `C303, C703`; B: `C303` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C1653.html), jlcpcb (https://jlcpcb.com/partdetail/C1653), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C1663` | `CL10C330JB8NNNC` | 33pF +/-5% 50V C0G 0603 MLCC | A: `C304, C704`; B: `C304` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C1663.html), jlcpcb (https://jlcpcb.com/partdetail/C1663), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C1671` | `CL10C470JB8NNNC` | 47pF +/-5% 50V C0G 0603 MLCC | A: `C705`; B: `C802` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C1671.html), jlcpcb (https://jlcpcb.com/partdetail/C1671), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C2286` | `KT-0603R` | Red LED 615-630nm, Vf 1.8-2.4V @ 20mA, If max 25mA, 0603 (datasheet pin 1=anode; KiCad pad 1=cathode) | A/B: `D101` | [C2286-KT-0603R.pdf](../docs/reference/part-specs/C2286-KT-0603R.pdf) (series) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C2286.html), jlcpcb (https://jlcpcb.com/partdetail/C2286), manufacturer_datasheet (docs/reference/part-specs/C2286-KT-0603R.pdf) \| LCSC and JLCPCB list KT-0603R. Part number KT-0603R is accepted as validated. The stored series sheet is titled '(0603-0.6 red)' and does not print KT-0603R; that missing print is settled and should not be reopened. Datasheet pin 1 is anode; KiCad LED_SMD:LED_0603_1608Metric pad 1 is cathode (#122). |
| `C4184` | `0603WAF2002T5E` | 20kR +/-1% 1/10W 75V 0603 thick-film resistor | A: `R403, R406, R408, R602, R605, R607, R703`; B: `R403, R406, R408, R801, R819, R825, R829` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C4184.html), jlcpcb (https://jlcpcb.com/partdetail/C4184), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C7302` | `MC3361BPG-S16-R` | Low-voltage narrowband FM IF IC, 2.5-7.0V, SOP-16 (SOIC-16 3.9x9.9mm) | A: `U501` | [C7302-MC3361BPG-S16-R.pdf](../docs/reference/part-specs/C7302-MC3361BPG-S16-R.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C7302.html), jlcpcb (https://jlcpcb.com/partdetail/C7302), manufacturer_datasheet (docs/reference/part-specs/C7302-MC3361BPG-S16-R.pdf) |
| `C7864` | `SN74LVC74ADR` | Dual positive-edge-triggered D flip-flop with clear and preset, 1.65-3.6V, fmax >=150MHz @ 3.3V, SOIC-14 (D) | B: `U801` | [C7864-SN74LVC74ADR.pdf](../docs/reference/part-specs/C7864-SN74LVC74ADR.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C7864.html), jlcpcb (https://jlcpcb.com/partdetail/C7864), manufacturer_datasheet (docs/reference/part-specs/C7864-SN74LVC74ADR.pdf) |
| `C10426` | `SN74LVC1G3157DBVR` | SPDT analog switch, 1.65-5.5V, ~7-9R Ron @ 3V, 300MHz BW, SOT-23-6 (DBV) | A: `U202, U203, U301`; B: `U202, U203, U301, U802, U803` | [C10426-SN74LVC1G3157DBVR.pdf](../docs/reference/part-specs/C10426-SN74LVC1G3157DBVR.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C10426.html), jlcpcb (https://jlcpcb.com/partdetail/C10426), manufacturer_datasheet (docs/reference/part-specs/C10426-SN74LVC1G3157DBVR.pdf) |
| `C14663` | `CC0603KRX7R9BB104` | 100nF +/-10% 50V X7R 0603 MLCC | A: `C102, C105, C107, C110, C201, C202, C205, C206, C301, C403, C404, C405, C406, C407, C501, C502, C503, C504, C508, C601, C603, C604, C706, C707, C708`; B: `C102, C105, C107, C110, C201, C202, C205, C206, C301, C403, C404, C405, C406, C407, C803, C806, C808, C809, C814, C815, C826` | [C14663-CC0603KRX7R9BB104.pdf](../docs/reference/part-specs/C14663-CC0603KRX7R9BB104.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C14663.html), jlcpcb (https://jlcpcb.com/partdetail/C14663), manufacturer_datasheet (docs/reference/part-specs/C14663-CC0603KRX7R9BB104.pdf) |
| `C14858` | `CL10C101JB8NNNC` | 100pF +/-5% 50V C0G 0603 MLCC | A: `C310, C312, C314`; B: `C310, C312, C314, C801, C818, C819, C823, C824` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C14858.html), jlcpcb (https://jlcpcb.com/partdetail/C14858), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C15849` | `CL10A105KB8NNNC` | 1uF +/-10% 50V X5R 0603 MLCC | A: `C103`; B: `C103, C816, C817, C821, C822` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C15849.html), jlcpcb (https://jlcpcb.com/partdetail/C15849), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C15850` | `CL21A106KAYNNNE` | 10uF +/-10% 25V X5R 0805 MLCC | A/B: `C101` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C15850.html), jlcpcb (https://jlcpcb.com/partdetail/C15850), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C19702` | `CL10A106KP8NNNC` | 10uF +/-10% 10V X5R 0603 MLCC | A/B: `C104, C106, C108, C109` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) (series) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C19702.html), jlcpcb (https://jlcpcb.com/partdetail/C19702), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) \| LCSC and JLCPCB list CL10A106KP8NNNC as 10uF +/-10% 10V X5R 0603. Part number CL10A106KP8NNNC is accepted as validated. The stored Samsung catalog lists CL10A106MP8NNN (+/-20%) and does not name CL10A106KP8NNNC; that missing name is settled and should not be reopened (#119). |
| `C20526` | `MMBT3904` | NPN BJT, Vceo 40V, Ic 200mA, hFE 100-300, fT >=300MHz, SOT-23 (1=B, 2=E, 3=C) | A: `Q401, Q402`; B: `Q401, Q402, Q801` | [C20526-MMBT3904.pdf](../docs/reference/part-specs/C20526-MMBT3904.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C20526.html), jlcpcb (https://jlcpcb.com/partdetail/C20526), manufacturer_datasheet (docs/reference/part-specs/C20526-MMBT3904.pdf) |
| `C21189` | `0603WAF0000T5E` | 0R jumper (<50mR max, 1A rated), 0603 | A: `R506` | [C21189-0603WAF0000T5E.pdf](../docs/reference/part-specs/C21189-0603WAF0000T5E.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C21189.html), jlcpcb (https://jlcpcb.com/partdetail/C21189), manufacturer_datasheet (docs/reference/part-specs/C21189-0603WAF0000T5E.pdf) |
| `C21190` | `0603WAF1001T5E` | 1kR +/-1% 1/10W 75V 0603 thick-film resistor | A: `R105, R412`; B: `R105, R412, R814, R815, R820, R821` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C21190.html), jlcpcb (https://jlcpcb.com/partdetail/C21190), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C22775` | `0603WAF1000T5E` | 100R +/-1% 1/10W 75V 0603 thick-film resistor | A: `R201, R301`; B: `R201, R301, R804` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C22775.html), jlcpcb (https://jlcpcb.com/partdetail/C22775), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C22808` | `0603WAF1500T5E` | 150R +/-1% 1/10W 75V 0603 thick-film resistor | A: `R413`; B: `R413, R810, R811` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C22808.html), jlcpcb (https://jlcpcb.com/partdetail/C22808), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C22843` | `0603WAF1501T5E` | 1.5kR +/-1% 1/10W 75V 0603 thick-film resistor | unused | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C22843.html), jlcpcb (https://jlcpcb.com/partdetail/C22843), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C23138` | `0603WAF3300T5E` | 330R +/-1% 1/10W 75V 0603 thick-film resistor | A: `R404, R410, R501`; B: `R404, R410, R803, R806, R807` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C23138.html), jlcpcb (https://jlcpcb.com/partdetail/C23138), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C23162` | `0603WAF4701T5E` | 4.7kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R103, R104` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C23162.html), jlcpcb (https://jlcpcb.com/partdetail/C23162), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C23231` | `0603WAF6802T5E` | 68kR +/-1% 1/10W 75V 0603 thick-film resistor | A: `R505` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C23231.html), jlcpcb (https://jlcpcb.com/partdetail/C23231), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C25803` | `0603WAF1003T5E` | 100kR +/-1% 1/10W 75V 0603 thick-film resistor | A: `R411, R503`; B: `R411, R816, R817, R822, R823` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C25803.html), jlcpcb (https://jlcpcb.com/partdetail/C25803), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C25804` | `0603WAF1002T5E` | 10kR +/-1% 1/10W 75V 0603 thick-film resistor | A: `R101, R102, R402, R407, R504, R601, R603, R604, R606, R608, R701, R702, R704`; B: `R101, R102, R402, R407, R802, R805, R809, R812, R813, R818, R824, R828, R830` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C25804.html), jlcpcb (https://jlcpcb.com/partdetail/C25804), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C25819` | `0603WAF4702T5E` | 47kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R401, R409` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C25819.html), jlcpcb (https://jlcpcb.com/partdetail/C25819), manufacturer_datasheet (docs/reference/part-specs/uni-royal-0603WAF.pdf) |
| `C27675` | `CL10C221JB8NNNC` | 220pF +/-5% 50V C0G 0603 MLCC | A/B: `C305, C313` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C27675.html), jlcpcb (https://jlcpcb.com/partdetail/C27675), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C28262` | `CL10C680JB8NNNC` | 68pF +/-5% 50V C0G 0603 MLCC | A: `C309, C505, C702`; B: `C309` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C28262.html), jlcpcb (https://jlcpcb.com/partdetail/C28262), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) |
| `C47546` | `BAT54S,215` | Dual series Schottky diode, Vr 30V, If 200mA, Cd <=10pF, SOT-23 (1=A1, 2=K2, 3=K1/A2) | A/B: `D401` | [C47546-BAT54S215.pdf](../docs/reference/part-specs/C47546-BAT54S215.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C47546.html), jlcpcb (https://jlcpcb.com/partdetail/C47546), manufacturer_datasheet (docs/reference/part-specs/C47546-BAT54S215.pdf) |
| `C57112` | `0603B103K500NT` | 10nF +/-10% 50V X7R 0603 MLCC | A: `C402, C507, C602, C605`; B: `C402, C805, C807, C810, C811, C812, C813` | [fh-general-MLCC.pdf](../docs/reference/part-specs/fh-general-MLCC.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C57112.html), jlcpcb (https://jlcpcb.com/partdetail/C57112), manufacturer_datasheet (docs/reference/part-specs/fh-general-MLCC.pdf) |
| `C70582` | `X322525MMB4SI` | 25MHz crystal, 10pF CL (LCSC listing; series PDF lists 10pF/20pF/specify), <=50R ESR, 3.2x2.5mm 4-pad SMD | A/B: `Y201` | [yxc-YSX321SL.pdf](../docs/reference/part-specs/yxc-YSX321SL.pdf) (series) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C70582.html), jlcpcb (https://jlcpcb.com/partdetail/C70582), manufacturer_datasheet (docs/reference/part-specs/yxc-YSX321SL.pdf) \| LCSC and JLCPCB list X322525MMB4SI as 25MHz +/-10ppm 10pF SMD3225-4P. Part number X322525MMB4SI is accepted as validated. The stored YSX321SL series sheet lists 10pF/20pF/specify and does not name X322525MMB4SI; that missing name is settled and should not be reopened (#120). |
| `C82942` | `ME6211C33M5G-N` | 3.3V +/-2% 500mA LDO, Vin 2.0-6.0V (6.5V abs max), SOT-23-5 (1=VIN, 2=VSS, 3=CE, 4=NC, 5=VOUT) | A/B: `U101` | [C82942-ME6211C33M5G-N.pdf](../docs/reference/part-specs/C82942-ME6211C33M5G-N.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C82942.html), jlcpcb (https://jlcpcb.com/partdetail/C82942), manufacturer_datasheet (docs/reference/part-specs/C82942-ME6211C33M5G-N.pdf) |
| `C116490` | `MCP6001T-I/OT` | 1MHz rail-to-rail op-amp, 1.8-6.0V, 100uA Iq, SOT-23-5 (1=VOUT, 2=VSS, 3=VIN+, 4=VIN-, 5=VDD) | A: `U402, U601`; B: `U402, U805` | [C116490-MCP6001T-I-OT.pdf](../docs/reference/part-specs/C116490-MCP6001T-I-OT.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C116490.html), jlcpcb (https://jlcpcb.com/partdetail/C116490), manufacturer_datasheet (docs/reference/part-specs/C116490-MCP6001T-I-OT.pdf) |
| `C124184` | `0603CG181J500NT` | 180pF +/-5% 50V C0G 0603 MLCC | A: `C701` | [fh-general-MLCC.pdf](../docs/reference/part-specs/fh-general-MLCC.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C124184.html), jlcpcb (https://jlcpcb.com/partdetail/C124184), manufacturer_datasheet (docs/reference/part-specs/fh-general-MLCC.pdf) |
| `C163508` | `CL10C102JB8NNNC` | 1nF +/-5% 50V C0G 0603 MLCC | A: `C311`; B: `C311, C804, C820, C825` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C163508.html), jlcpcb (https://jlcpcb.com/partdetail/C163508), manufacturer_datasheet (docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) \| Distinguished as '1nF C0G' from 1nF X7R capacitor C1588 (#113). |
| `C295109` | `NLV32T-471J-EF` | 470uH +/-5% (796kHz test), Q >=20 min @ 796kHz (~25 typ @ 455kHz), SRF >=4MHz, 40R max DCR, 25mA, 1210/3225 molded wound ferrite inductor | A: `L701` | [C295109-NLV32T-471J-EF.pdf](../docs/reference/part-specs/C295109-NLV32T-471J-EF.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C295109.html), jlcpcb (https://jlcpcb.com/partdetail/C295109), manufacturer_datasheet (docs/reference/part-specs/C295109-NLV32T-471J-EF.pdf) \| Conflict resolved: Treat C295109 (NLV32T-471J-EF) as a non-magnetically-shielded resin-molded wound ferrite inductor per TDK datasheet. Acceptable for Variant A's 455 kHz quadrature tank with ground-plane return and clearance from 27 MHz RF nets. \| Conflict sources: lcsc: Catalog description text says 'Magnetic Shielded Inductor'.; jlcpcb: Catalog description text says 'Magnetic Shielded Inductor'.; manufacturer_datasheet: TDK NLV32-EF datasheet (pp. 1, 6) specifies a non-magnetically-shielded resin-molded wound ferrite core. \| Replaces +/-20% power inductor C724310 on Variant A L701 (#114, #128). Recommended land pattern (2.0 mm gap, 1.2x2.0 mm pads, 4.4 mm outer span) matches KiCad Inductor_SMD:L_TDK_NLV32_3.2x2.5mm exactly. |
| `C398355` | `TLV9062IDR` | Dual 10MHz rail-to-rail I/O CMOS op-amp, 1.8-5.5V, 10nV/rtHz, 538uA/ch, SOIC-8 (D) | B: `U804` | [C398355-TLV9062IDR.pdf](../docs/reference/part-specs/C398355-TLV9062IDR.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C398355.html), jlcpcb (https://jlcpcb.com/partdetail/C398355), manufacturer_datasheet (docs/reference/part-specs/C398355-TLV9062IDR.pdf) |
| `C502010` | `MLJ1608WR33JT000` | 330nH +/-5% RF inductor, Q >=15 @ 25MHz, 230MHz min SRF, 0.32R max DCR, 500mA, 0603 | A: `L303, L304`; B: `L303, L304, L801` | [C502010-MLJ1608WR33JT000.pdf](../docs/reference/part-specs/C502010-MLJ1608WR33JT000.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C502010.html), jlcpcb (https://jlcpcb.com/partdetail/C502010), manufacturer_datasheet (docs/reference/part-specs/C502010-MLJ1608WR33JT000.pdf) |
| `C504891` | `SI5351A-B-GTR` | I2C programmable 3-output CMOS clock generator, 2.5kHz-200MHz, 3.3V, 10-MSOP | A/B: `U201` | [C504891-SI5351A-B-GTR.pdf](../docs/reference/part-specs/C504891-SI5351A-B-GTR.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C504891.html), jlcpcb (https://jlcpcb.com/partdetail/C504891), manufacturer_datasheet (docs/reference/part-specs/C504891-SI5351A-B-GTR.pdf) |
| `C2991685` | `0603CG331J101NT` | 330pF +/-5% 100V C0G 0603 MLCC | A/B: `C302` | [fh-general-MLCC.pdf](../docs/reference/part-specs/fh-general-MLCC.pdf) (series) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C2991685.html), jlcpcb (https://jlcpcb.com/partdetail/C2991685), manufacturer_datasheet (docs/reference/part-specs/fh-general-MLCC.pdf) \| LCSC and JLCPCB list 0603CG331J101NT as 330pF +/-5% 100V C0G 0603. Part number 0603CG331J101NT is accepted as validated. The stored FH general MLCC sheet covers conventional voltages Ur<=50V and does not list this 100V MPN; that missing coverage is settled and should not be reopened (#124). |
| `C3273268` | `JZ400HV` | 8.0-40.0pF (+100%/-0% max), 350VDC, SRF 0.60GHz, 4.5x3.2x1.5mm SMD ceramic trimmer (pad 1 rotor=GND, pad 2 stator=ANT) | A/B: `CV301` | [C3273268-JZ400HV.pdf](../docs/reference/part-specs/C3273268-JZ400HV.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C3273268.html), jlcpcb (https://jlcpcb.com/partdetail/C3273268), manufacturer_datasheet (docs/reference/part-specs/C3273268-JZ400HV.pdf) |
| `C7501268` | `ZX-PZ2.54-1-12PZZ` | 1x12 2.54mm vertical THT pin header, 3A, PA6T, 1.02mm recommended drill | A/B: `J101` | [C7501268-ZX-PZ2.54-1-12PZZ.pdf](../docs/reference/part-specs/C7501268-ZX-PZ2.54-1-12PZZ.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C7501268.html), jlcpcb (https://jlcpcb.com/partdetail/C7501268), manufacturer_datasheet (docs/reference/part-specs/C7501268-ZX-PZ2.54-1-12PZZ.pdf) |
| `C19191232` | `HCCF3-10.700-LTCVS3L` | 10.7MHz 180+/-40kHz ceramic IF filter, 330R, 7.0x3.0mm 3-pin SMD (per LCSC listing; series PDF only) | unused | [C19191232-HCCF3-10.700-LTCVS3L.pdf](../docs/reference/part-specs/C19191232-HCCF3-10.700-LTCVS3L.pdf) (series) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C19191232.html), jlcpcb (https://jlcpcb.com/partdetail/C19191232), manufacturer_datasheet (docs/reference/part-specs/C19191232-HCCF3-10.700-LTCVS3L.pdf) \| LCSC and JLCPCB list HCCF3-10.700-LTCVS3L, SMD-3P 7x3mm, 10.7MHz, 180kHz, 4dB. Part number HCCF3-10.700-LTCVS3L is accepted as validated. The stored HCCF3 series sheet covers both 3P and 4P packages and does not name LTCVS3L; that missing name is settled and should not be reopened. Product photo shows a 3-terminal 7x3mm body marked S3, matching dogtra:CF_SMD_3P_7.0x3.0mm (#110). |
| `C27985187` | `HC-PZ254-11.5L-1x2PZ` | 1x2 2.54mm vertical THT pin header, 3A, PA6T, 1.02mm recommended drill | A/B: `J102` | [C27985187-HC-PZ254-11.5L-1x2PZ.pdf](../docs/reference/part-specs/C27985187-HC-PZ254-11.5L-1x2PZ.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C27985187.html), jlcpcb (https://jlcpcb.com/partdetail/C27985187), manufacturer_datasheet (docs/reference/part-specs/C27985187-HC-PZ254-11.5L-1x2PZ.pdf) |
| `C55862935` | `HCCF2-455.000-LTCAUL` | 455+/-2kHz ceramic IF filter, >=+/-17.5kHz @ 6dB, <=5.0dB IL, 1.5kR, 6.5x6.0x4.0mm 3-pin SMD (1=IN, 2=OUT, 3=GND) | A: `FL701` | [C55862935-HCCF2-455.000-LTCAUL.pdf](../docs/reference/part-specs/C55862935-HCCF2-455.000-LTCAUL.pdf) | `yes` | Sources: lcsc (https://www.lcsc.com/product-detail/C55862935.html), jlcpcb (https://jlcpcb.com/partdetail/C55862935), manufacturer_datasheet (docs/reference/part-specs/C55862935-HCCF2-455.000-LTCAUL.pdf) \| Conflict resolved: Treat C55862935 as the 3-pin 6.5x6.0 mm filter named on the exact-part datasheet and shown in the LCSC product photo. The LCSC/JLCPCB SMD-4P package field is a catalog error. Board footprint dogtra:CF_LTC455U_3P matches the 3-pin drawing. \| Conflict sources: lcsc: Catalog package field SMD-4P, 6.5x6mm; product photo of C55862935 shows three terminals.; jlcpcb: Catalog package field SMD-4P, 6.5x6mm.; manufacturer_datasheet: HCCF2-455.000-LTCAUL drawing shows 3 pins (1 input, 2 output, 3 ground) and size 6.5x6.0x4.0 mm. \| Exact-part datasheet names HCCF2-455.000-LTCAUL. Catalog SMD-4P field conflicts with the 3-pin drawing and photo; conflict recorded and resolved. |

### Blacklisted parts

| LCSC / Key | MPN | Reason | For / Issue | Replaced by |
| --- | --- | --- | --- | --- |
| `C1604` | `0603B222K500NT` | Listing is 2.2nF X7R 0603, not 220pF C0G. | #54 | `C27675` |
| `C1732` | `0805B271K500NT` | Listing is 270pF X7R 0805, matching neither 180pF nor 0603. | #54 | `C124184` |
| `C1790` | `CL21C101JBANNNC` | Listing is 100pF C0G 0805, matching neither 68pF nor 0603. | #54 | `C28262` |
| `C125363` | `TZB4R500AB10R00` | Out of stock on LCSC/JLCPCB. | — | `C3273268` |
| `C127028` | `UA31136G-P16-R` | Out of stock; TSSOP-16 package is not a drop-in match for SOIC-16 MC3361. | — | `C7302` |
| `C395005` | `CMP160808UE1R0MT` | +/-20% ferrite power inductor with uncharacterized Q at 27.195 MHz; retired when Variant C was deleted (#112, #127). | #112 | — |
| `C424399` | `SN74CBT3253` | 5V part; unsuitable for a 3.3V board. | — | `C10426` |
| `C529366` | `SI5351A-B-GT` | Mixed or out-of-stock availability on LCSC. | — | `C504891` |
| `C724310` | `YP0403-681M` | Unshielded +/-20% DC/DC power inductor shifts 455 kHz tank outside FL701 passband and datasheet land pattern F=4.5 mm disagrees with old dogtra:L_4.5x4.0mm (#114, #128). | A: `L701` #114 | `C295109` |
| `C729172` | `SA636` | Out of stock / discontinued. | — | — |
| `C1526039` | `SA612A` | Requires ~4.5V supply; capture boards are 3.3V. | — | — |
| `C2921054` | `WI0603LD4R7KST-C-HF` | +/-10% wirewound 0603 inductor whose 1.02 mm recommended pad width exceeds L_0603_1608Metric 0.95 mm; retired with 10.7 MHz Variant B (#116, #129). | #116 | — |
| `C3193259` | `GALI-21+` | Requires >=7V supply with bias resistor for 3.5V @ 40mA; incompatible with 3.3V rail and ESP32-C3 regulator budget. | — | `C20526` |
| `C19186009` | `HCCD1-455.000-CDBC28L` | +/-4 kHz bandwidth fails >=8.27 kHz requirement, triangular 3-pin package disagreed with old collinear footprint, and dead DNP fallback FL702 was removed (#15, #111, #128). | #111 | — |
| `C42392418` | `HCCF3-10.700-F280IL03A5L` | SMD-4P 3.5x3.1mm package did not match retired 10.7 MHz Variant B FL802 3-pin 7.0x3.0mm footprint (#74, #129). | #74 | — |
| `C51932972` | `HCCF3-10.700-F280IL03A5L` | Unresolved conflict for retired 10.7 MHz Variant B FL802: LCSC/JLCPCB tables say SMD-4P 3.5x3.1mm +/-330kHz while photos show 3-pin 7x3mm marked A5 and Chinese title says 7x3x1.5 280+/-50kHz 4P (#74, #129). | #74 | — |
| `C56588728` | `unknown` | Missing frequency and bandwidth specifications, zero stock, pre-order only, and no LCSC retail page (checked for retired 10.7 MHz Variant B FL802, #74, #129). | #74 | — |
<!-- END GENERATED PART REGISTRY -->

## Key parts by variant

| Variant | BOM | Primary receive-path parts |
| --- | --- | --- |
| A (455 kHz superhet) | [`variant-a-455/fab/dogtra-rx-a455-BOM.csv`](variant-a-455/fab/dogtra-rx-a455-BOM.csv) | MC3361BPG-S16-R (`C7302`), HCCF2-455.000-LTCAUL 17.5 kHz filter (`C55862935`), 680 µH inductor (`C724310`), BAT54S (`C47546`) |
| B (10.7 MHz superhet) | [`variant-b-10m7/fab/dogtra-rx-b107-BOM.csv`](variant-b-10m7/fab/dogtra-rx-b107-BOM.csv) | MC3361BPG-S16-R (`C7302`), HCCF3-10.700-LTCVS3L 180 kHz filter (`C19191232`), 4.7 µH inductor (`C2921054`), BAT54S (`C47546`) |
| C (direct conversion) | [`variant-c-dc/fab/dogtra-rx-cdc-BOM.csv`](variant-c-dc/fab/dogtra-rx-cdc-BOM.csv) | BAT54S (`C47546`, two), MCP6001T-I/OT (`C116490`), 1 µH inductor (`C395005`) |

## Common active and specialty parts

| Function | Part | LCSC | Notes |
| --- | --- | --- | --- |
| ESP32-C3 header (J101) | ZX-PZ2.54-1-12PZZ, 1x12, 2.54 mm | `C7501268` | Through-hole; verify whether the chosen pre-assembly service places THT parts. |
| 5 V fallback header (J102) | HC-PZ254-11.5L-1x2PZ, 1x2, 2.54 mm | `C27985187` | Through-hole; optional 5 V input for U101. |
| Clock generator | SI5351A-B-GTR | `C504891` | MSOP-10. Preferred over `C529366` for stock availability. |
| 25 MHz crystal | X322525MMB4SI | `C70582` | 10 pF load capacitance; `C203`/`C204` external load caps are DNP so firmware selects the Si5351 internal 10 pF load (register 183). |
| RF switch | SN74LVC1G3157DBVR | `C10426` | Three per board (antenna T/R, FSK tone select, TX enable). |
| TX harmonic LPF inductors (L303, L304) | MLJ1608WR33JT000, 330 nH (TDK) | `C502010` | 0603 RF inductor (`Q = 15 min / ~35 typ @ 25 MHz`, `320 mΩ` DCR, `230 MHz` min SRF, `500 mA`), paired orthogonally with 0603 C0G `100 pF` (`C14858`) and `220 pF` (`C27675`) in a 5th-order ~35 MHz TX LPF, `100 Ω` TX damping `R201` (`C22775`), and `1 nF` C0G (`C163508`) post-switch DC block `C311`. |
| RF coupling / DC-block C0G capacitor (`C311`; `C904` on C) | CL10C102JB8NNNC, 1 nF 50 V C0G 0603 (Samsung) | `C163508` | C0G 0603 capacitor for post-switch antenna DC block `C311` (low transient discharge energy, zero X7R bias/temp drift) and Variant C `RX_IN` envelope tap `C904`. |
| Op-amp | MCP6001T-I/OT | `C116490` | Audio bias buffer / envelope buffer. |
| Envelope / detector diode | BAT54S | `C47546` | Dual series Schottky diode: Greinacher voltage doubler on `D401` (A, B, C); single-diode DC-biased product detector on `D901` (C). |
| Local 3.3 V regulator (U101) | ME6211C33M5G-N | `C82942` | Active only when solder jumper JP101 selects the 5 V fallback. |
| Envelope / Variant C RF buffer transistor (`Q401`, `Q402`; `Q901` on C) | MMBT3904 | `C20526` | JLCPCB Basic SOT-23 NPN transistor biased from `+3V3_RF`: `Q402` high-`Z_in` emitter-follower buffer + `Q401` common-emitter envelope amplifier on A/B/C (replaces `GALI-21+` `U401` and `L401`), plus `Q901` unilateral RF isolation buffer on C (`-20 dB` `LO_RX` backward leakage). |
| Antenna trimmer (CV301) | JZ400HV, 8–40 pF (Knowles Voltronics) | `C3273268` | SMD 4.5 × 3.2 mm (`C_Trimmer_Voltronics_JZ`); replaces out-of-stock `C125363` (`TZB4R500AB10R00`). Pad 1 (chamfered) is rotor (`GND`), pad 2 is stator (`ANT`). |
| Antenna tuning C0G bank (C302–C305, C309–C310) | 0603 C0G: 330 pF (`C2991685`), 22 pF (`C1653`), 33 pF (`C1663`), 220 pF (`C27675`), 68 pF (`C28262`), 100 pF (`C14858`) | See part list | Pre-assembled fixed `C302` (`330 pF`) plus 5 open-solder-jumper-selectable capacitors (`JP301`–`JP305`) covering `338–813 pF` with `CV301` (`+10 pF` min step overlap, zero loose-part soldering). |
| Power LED | KT-0603R | `C2286` | 3.3 V rail indicator; pad 1 is cathode. |
| Ferrite bead (FB101, FB102) | GZ1608D601TF, 600 Ω @ 100 MHz | `C1002` | JLCPCB library part (no LCSC retail page). |
| 0 Ω jumper | 0603 0 Ω | `C21189` | Unfitted filter/envelope fallback footprints (`R405`, `R502`, `R507`) and `R506` audio link. |

## Alternate part candidates

Alternate MPN/LCSC candidates considered for filter, crystal, and antenna tuning options (including both non-BOM alternates and DNP footprint options). For the full circuit-level list of DNP designators, see [README.md](README.md#default-stuffing-and-dnp-parts). Datasheets for these parts are stored in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

| Part | LCSC | Role / notes |
| --- | --- | --- |
| HCCF2-455.000-LTWCDL (10 kHz) | `C42392417` | Narrower 455 kHz filter option for Variant A (close to the ~8.27 kHz listed 20 dB bandwidth; use only after measuring). |
| LTC455BW (~30 kHz) | `C6585890` | Wider 455 kHz filter option. Out of stock when checked; package differs from Variant A `FL701` (would require hand-fit). |
| HCCD1-455.000-CDBC28L | `C19186009` | Variant A `FL702` ceramic discriminator (DNP). Listed 4 kHz bandwidth is narrower than 8.27 kHz. |
| HCFF3-10.700-F150IL10AL (150 kHz) | `C42392419` | Alternate 10.7 MHz filter bandwidth. |
| X322525MOB4SI (25 MHz, 12 pF) | `C9006` | Alternate crystal load capacitance for the Si5351. |
| 0603 antenna-load capacitors (47 pF, 150 pF, 470 pF) | `C1671`, `C37298`, `C36252` | Alternate 0603 C0G small-loop loading values (`C302`–`C305`, `C309`–`C310` are now pre-assembled behind `JP301`–`JP305`). |

## Rejected parts

All rejected, out-of-stock, voltage-incompatible, mismatched, and conflict-blocked parts are tracked and enforced in the [Blacklisted parts](#blacklisted-parts) table above (sourced from [`hardware/parts.json`](parts.json)).

## Availability notes

Checked 27 Dec 2026 against LCSC and JLCPCB public pages. PCBWay has no independent LCSC catalog; PCBWay turnkey assembly sources by MPN, so orderability is taken from the LCSC/JLCPCB listing of the same LCSC number.

- **JLCPCB assembly stock present when checked:** all 48 active registry parts, including `C1002`, `C1588`, `C15849`, `C7302`, `C504891`, `C55862935`, and `C19191232`. LCSC retail stock for `C1588` and `C15849` was 0 while JLCPCB assembly stock was present.
- **JLCPCB library-only part:** `C1002` ferrite bead (`GZ1608D601TF`) has no LCSC retail page.
- **Out of stock when checked:** `C125363` (`TZB4R500AB10R00`, replaced by `C3273268`), `C127028` (UA31136), `C6585890` (LTC455BW), `C729172` (SA636).
- **Accepted as validated for the part number after the 27 Dec 2026 check:** `C19702` (`CL10A106KP8NNNC`), `C70582` (`X322525MMB4SI`), `C2991685` (`0603CG331J101NT`), and `C19191232` (`HCCF3-10.700-LTCVS3L`). LCSC and JLCPCB listings of each LCSC number agree. The stored manufacturer sheets still do not name those ordering codes; `datasheet_exact` remains false.
- **Left unverified after the 27 Dec 2026 check:** `C19186009` (no exact-part drawing; footprint pads do not match the photographed triangular layout).

## BOM vs LCSC listing discrepancies

Checked 27 Dec 2026 against LCSC and JLCPCB catalog pages:

- Resolved fitted parts: `C305` (`220 pF` 0603 C0G → `C27675`), `C505` (`68 pF` 0603 C0G → `C28262`), and `C701` (`180 pF` 0603 C0G → `C124184`).
- Settled catalog conflict — `C55862935` (`FL701`): LCSC and JLCPCB package fields say SMD-4P 6.5 × 6 mm. The exact-part datasheet and the LCSC product photo show a 3-pin 6.5 × 6.0 mm body. Resolution is recorded on the verified registry entry.
- Remaining DNP-only discrepancy — `FL802` on B: 10.7 MHz 280 kHz, footprint `dogtra:CF_SMD_3P_7.0x3.0mm`. Listed `C42392418` is SMD-4P 3.5 × 3.1 mm. `C51932972` stays blacklisted: LCSC and JLCPCB tables list SMD-4P 3.5 × 3.1 mm and ±330 kHz, while the LCSC photos show a 3-terminal body about 7 × 3 mm marked A5. JLCPCB `C56588728` lists SMD-3P 7x3 mm, with no frequency or bandwidth, stock 0, pre-order only, and no LCSC retail page. No other orderable LCSC number matched 10.7 MHz, 280 kHz, and the 3-pin 7.0 × 3.0 mm footprint. Matching LCSC number: missing.
- Same-LCSC listing conflict needing a decision: none among the 48 active parts. `C51932972` remains blacklisted and is not assigned to `FL802` or any other use site.
