# Part selection and availability

The capture boards target JLCPCB or PCBWay pre-assembly rather than separate loose-part procurement. Per-variant bills of materials live in each variant's `fab/*-BOM.csv`, and component datasheets live in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

This file documents the part verification workflow, key part selections, alternate part candidates, pre-assembly availability notes, BOM/LCSC discrepancies, and the synced design part registry and blacklist generated from [`hardware/parts.json`](parts.json).

## Part verification, conflict resolution, and blacklisting workflow

[`hardware/parts.json`](parts.json) is the design-scoped source of truth for every purchased part used across Variants A, B, and C, unassigned/DNP use-site notes, and all blacklisted parts. [`hardware/tools/check_parts.py`](tools/check_parts.py) enforces it across schematics, PCB footprints, BOM CSVs, local datasheets, and this file.

### Verification states (`online_verification`)

- **`unverified`** — Initial state for existing parts not yet checked against independent online databases (LCSC, JLCPCB/PCBWay, and current manufacturer datasheets). Must not carry `conflicts` entries (record open pre-check notes in `flags`). Reported as a warning by `check_parts.py check` and as a failure by `check_parts.py check --strict`.
- **`verified`** — Confirmed across at least two independent online source groups recorded in `sources_checked` (excluding `local_datasheet`; recognized sources are `lcsc`/`jlcpcb` as one catalog group, `pcbway`, `manufacturer_datasheet`/`manufacturer_page` as one manufacturer group, `digikey`, `mouser`, `farnell`/`newark`, `arrow`, `tme`, `octopart`, `rs`) and the stored datasheet with matching electrical specs, tolerance, and package/footprint, with no specification conflicts.
- **`conflict_resolved`** — Sources disagreed (for example, a JLCPCB library-only listing vs. LCSC retail, or conflicting catalog text vs. manufacturer datasheet), the correct specification was confirmed across at least two independent online source groups recorded in `sources_checked`, and both the conflicting source readings and the resolution are recorded in `conflicts` inside `hardware/parts.json`.
- **`conflict_unresolved`** — Sources disagree and the correct specification has not been confirmed. Fails `check_parts.py check`; parts with unresolved conflicts must not be used.

### Workflow steps

1. **Inspect a part or use site** before modifying a schematic or reviewing a board:
   ```sh
   python3 hardware/tools/check_parts.py show C1002
   python3 hardware/tools/check_parts.py show FL802
   ```
2. **Add or update a part** in [`hardware/parts.json`](parts.json) with its MPN, manufacturer, required spec (including tolerance/dielectric/ratings), `expected_values`, `expected_footprints`, stored `datasheet` filename, `datasheet_match` (`exact`, `series`, or `missing`), `online_verification`, and `sources_checked`. For empty-LCSC DNP footprints whose candidate listings are conflicted or blacklisted, record a `use_site_notes` entry keyed by `<variant>:<ref>`.
3. **Resolve and record source conflicts** in the part's `conflicts` list (`sources`, `resolution`, `resolved_spec`), list at least two independent online source groups in `sources_checked`, and set `online_verification` to `"conflict_resolved"` so a later review does not re-flag a settled conflict.
4. **Sync use sites** so canonical metadata (`MPN`, `Part_Status`, and `Part_Note` on schematic symbols, plus `LCSC`, `MPN`, `Part_Status`, and `Part_Note` on PCB footprints) is stored as hidden KiCad properties (`(hide yes)` by design so multi-sentence notes do not clutter the sheets, while remaining inspectable in KiCad's Properties dialog and Symbol Fields Table) and surfaced in the generated tables below and via `check_parts.py show <ref>`:
   ```sh
   python3 hardware/tools/check_parts.py sync
   ```
5. **Blacklist bad, unresolvable, or low-confidence parts** (for example, unresolved source conflicts, missing/unmatched datasheet, or excessive tolerance) so they cannot be used on any board:
   ```sh
   python3 hardware/tools/check_parts.py blacklist --lcsc C1604 --reason "2.2nF X7R, not 220pF C0G" --issue "#54" --replaced-by C27675
   python3 hardware/tools/check_parts.py sync
   ```
6. **Lint / DRC the design** after edits and before ordering:
   ```sh
   # Fails (exit 1) on blacklisted parts (by LCSC or MPN), unregistered parts, spec/footprint
   # mismatches, unresolved or uncoupled conflicts, unverified status claims without >=2 online
   # sources, missing PDFs, schematic/PCB/BOM drift, or unsynced use-site metadata
   python3 hardware/tools/check_parts.py check

   # Single-variant check
   python3 hardware/tools/check_parts.py check --variant a455

   # Pre-order strict gate (also fails on unverified parts, non-exact datasheets,
   # flagged parts, missing DNP LCSC fields, ambiguous comments, and BOM non-part leaks)
   python3 hardware/tools/check_parts.py check --strict
   ```

## Part registry and blacklist

Generated from [`hardware/parts.json`](parts.json) and the variant schematics by `python3 hardware/tools/check_parts.py sync`. Do not edit between the generated markers by hand.

<!-- BEGIN GENERATED PART REGISTRY (managed by hardware/tools/check_parts.py sync) -->
<!-- Registry summary: 48 active parts, 1 use-site note(s), 13 blacklisted entries -->

### Active design parts (use sites, verification, and conflicts)

| LCSC | MPN | Spec | Use sites (A / B / C) | Datasheet | Online status | Conflicts / Flags |
| --- | --- | --- | --- | --- | --- | --- |
| `C1002` | `GZ1608D601TF` | 600R +/-25% @ 100MHz, 0.45R max DCR, 200mA, 0603 ferrite bead | A/B/C: `FB101, FB102` | [C1002-GZ1608D601TF.pdf](../docs/reference/part-specs/C1002-GZ1608D601TF.pdf) | `unverified` | Flag (#108): C1002 has no LCSC retail product page (JLCPCB SMT library-only listing); verify against JLCPCB SMT parts library and Sunlord GZ series datasheet during online check. |
| `C1588` | `CL10B102KB8NNNC` | 1nF +/-10% 50V X7R 0603 MLCC | A/B: `C401, C506`; C: `C401, C903, C905` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | Flag (#113): Shares schematic value / BOM comment '1nF' with C0G RF capacitor C163508 on the same 0603 footprint. |
| `C1647` | `CL10C180JB8NNNC` | 18pF +/-5% 50V C0G 0603 MLCC | A/B/C: `C203 (DNP), C204 (DNP)` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | Flag (#115): DNP C203/C204 specify 18pF, exceeding Si5351A datasheet crystal load limits (6-12pF total; <=4pF external caps when used). |
| `C1653` | `CL10C220JB8NNNC` | 22pF +/-5% 50V C0G 0603 MLCC | A/B/C: `C303` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C1663` | `CL10C330JB8NNNC` | 33pF +/-5% 50V C0G 0603 MLCC | A/C: `C304`; B: `C304, C802 (DNP)` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C1671` | `CL10C470JB8NNNC` | 47pF +/-5% 50V C0G 0603 MLCC | B: `C801`; C: `C901, C902` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C2286` | `KT-0603R` | Red LED 615-630nm, Vf 1.8-2.4V @ 20mA, If max 25mA, 0603 (datasheet pin 1=anode; KiCad LED_0603_1608Metric pad 1=cathode) | A/B/C: `D101` | [C2286-KT-0603R.pdf](../docs/reference/part-specs/C2286-KT-0603R.pdf) (series) | `unverified` | Flag (#108): Stored PDF titles '(0603-0.6 red)' without printing ordering code KT-0603R; verify MPN and cathode polarity in assembly preview. |
| `C4184` | `0603WAF2002T5E` | 20kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R403, R406, R408, R602, R605, R607`; C: `R403, R406, R408, R905, R951, R956, R958` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C7302` | `MC3361BPG-S16-R` | Low-voltage narrowband FM IF IC, 2.5-7.0V, SOP-16 (SOIC-16 3.9x9.9mm) | A/B: `U501` | [C7302-MC3361BPG-S16-R.pdf](../docs/reference/part-specs/C7302-MC3361BPG-S16-R.pdf) | `unverified` | — |
| `C10426` | `SN74LVC1G3157DBVR` | SPDT analog switch, 1.65-5.5V, ~7-9R Ron @ 3V, 300MHz BW, SOT-23-6 (DBV) | A/B/C: `U202, U203, U301` | [C10426-SN74LVC1G3157DBVR.pdf](../docs/reference/part-specs/C10426-SN74LVC1G3157DBVR.pdf) | `unverified` | — |
| `C14663` | `CC0603KRX7R9BB104` | 100nF +/-10% 50V X7R 0603 MLCC | A/B: `C102, C105, C107, C110, C201, C202, C205, C206, C301, C403, C404, C405, C406, C407, C501, C502, C503, C504, C601, C603, C604`; C: `C102, C105, C107, C110, C201, C202, C205, C206, C301, C403, C404, C405, C406, C407, C951, C952, C953` | [C14663-CC0603KRX7R9BB104.pdf](../docs/reference/part-specs/C14663-CC0603KRX7R9BB104.pdf) | `unverified` | — |
| `C14858` | `CL10C101JB8NNNC` | 100pF +/-5% 50V C0G 0603 MLCC | A: `C310, C312, C314, C702 (DNP)`; B/C: `C310, C312, C314` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C15849` | `CL10A105KB8NNNC` | 1uF +/-10% 50V X5R 0603 MLCC | A/B/C: `C103` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C15850` | `CL21A106KAYNNNE` | 10uF +/-10% 25V X5R 0805 MLCC | A/B/C: `C101` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C19702` | `CL10A106KP8NNNC` | 10uF +/-10% 10V X5R 0603 MLCC | A/B/C: `C104, C106, C108, C109` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) (series) | `unverified` | Flag (#108): Stored 2015 Samsung CL catalog lists CL10A106MP8NNN (+/-20%) rather than CL10A106KP8NNNC (+/-10%); verify tolerance and current datasheet online. |
| `C20526` | `MMBT3904` | NPN BJT, Vceo 40V, Ic 200mA, hFE 100-300, fT >=300MHz, SOT-23 (1=B, 2=E, 3=C) | A/B: `Q401, Q402`; C: `Q401, Q402, Q901` | [C20526-MMBT3904.pdf](../docs/reference/part-specs/C20526-MMBT3904.pdf) | `unverified` | — |
| `C21189` | `0603WAF0000T5E` | 0R jumper (<50mR max, 1A rated), 0603 | A/B: `R405 (DNP), R502 (DNP), R506, R507 (DNP)`; C: `R405 (DNP)` | [C21189-0603WAF0000T5E.pdf](../docs/reference/part-specs/C21189-0603WAF0000T5E.pdf) | `unverified` | — |
| `C21190` | `0603WAF1001T5E` | 1kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R105, R412`; C: `R105, R412, R901, R903, R904` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C22775` | `0603WAF1000T5E` | 100R +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R201, R301`; C: `R201, R301, R908` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C22808` | `0603WAF1500T5E` | 150R +/-1% 1/10W 75V 0603 thick-film resistor | A/B/C: `R413` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C22843` | `0603WAF1501T5E` | 1.5kR +/-1% 1/10W 75V 0603 thick-film resistor | A: `R701, R702` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C23138` | `0603WAF3300T5E` | 330R +/-1% 1/10W 75V 0603 thick-film resistor | A: `R404, R410, R501`; B: `R404, R410, R501, R801, R802`; C: `R404, R410, R907` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C23162` | `0603WAF4701T5E` | 4.7kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B/C: `R103, R104` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C23231` | `0603WAF6802T5E` | 68kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R505` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C25803` | `0603WAF1003T5E` | 100kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R411, R503`; C: `R411` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C25804` | `0603WAF1002T5E` | 10kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B: `R101, R102, R402, R407, R504, R601, R603, R604, R606, R608`; C: `R101, R102, R402, R407, R902, R906, R952, R953, R954, R955, R957, R959` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C25819` | `0603WAF4702T5E` | 47kR +/-1% 1/10W 75V 0603 thick-film resistor | A/B/C: `R401, R409` | [uni-royal-0603WAF.pdf](../docs/reference/part-specs/uni-royal-0603WAF.pdf) | `unverified` | — |
| `C27675` | `CL10C221JB8NNNC` | 220pF +/-5% 50V C0G 0603 MLCC | A/B/C: `C305, C313` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C28262` | `CL10C680JB8NNNC` | 68pF +/-5% 50V C0G 0603 MLCC | A/B: `C309, C505`; C: `C309` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | — |
| `C47546` | `BAT54S,215` | Dual series Schottky diode, Vr 30V, If 200mA, Cd <=10pF, SOT-23 (1=A1, 2=K2, 3=K1/A2) | A/B: `D401`; C: `D401, D901` | [C47546-BAT54S215.pdf](../docs/reference/part-specs/C47546-BAT54S215.pdf) | `unverified` | — |
| `C57112` | `0603B103K500NT` | 10nF +/-10% 50V X7R 0603 MLCC | A/B: `C402, C507, C602, C605`; C: `C402` | [fh-general-MLCC.pdf](../docs/reference/part-specs/fh-general-MLCC.pdf) | `unverified` | — |
| `C70582` | `X322525MMB4SI` | 25MHz crystal, 10pF CL (LCSC listing; series PDF lists 10pF/20pF/specify), <=50R ESR, 3.2x2.5mm 4-pad SMD | A/B/C: `Y201` | [yxc-YSX321SL.pdf](../docs/reference/part-specs/yxc-YSX321SL.pdf) (series) | `unverified` | Flag (#108): Stored yxc-YSX321SL.pdf is a series sheet ('10pF, 20pF, or specify') and does not name X322525MMB4SI; confirm 10pF CL and ppm tolerance online. |
| `C82942` | `ME6211C33M5G-N` | 3.3V +/-2% 500mA LDO, Vin 2.0-6.0V (6.5V abs max), SOT-23-5 (1=VIN, 2=VSS, 3=CE, 4=NC, 5=VOUT) | A/B/C: `U101` | [C82942-ME6211C33M5G-N.pdf](../docs/reference/part-specs/C82942-ME6211C33M5G-N.pdf) | `unverified` | — |
| `C116490` | `MCP6001T-I/OT` | 1MHz rail-to-rail op-amp, 1.8-6.0V, 100uA Iq, SOT-23-5 (1=VOUT, 2=VSS, 3=VIN+, 4=VIN-, 5=VDD) | A/B: `U402, U601`; C: `U402, U951` | [C116490-MCP6001T-I-OT.pdf](../docs/reference/part-specs/C116490-MCP6001T-I-OT.pdf) | `unverified` | — |
| `C124184` | `0603CG181J500NT` | 180pF +/-5% 50V C0G 0603 MLCC | A: `C701` | [fh-general-MLCC.pdf](../docs/reference/part-specs/fh-general-MLCC.pdf) | `unverified` | — |
| `C163508` | `CL10C102JB8NNNC` | 1nF +/-5% 50V C0G 0603 MLCC | A/B: `C311`; C: `C311, C904` | [samsung-CL-MLCC-catalog.pdf](../docs/reference/part-specs/samsung-CL-MLCC-catalog.pdf) | `unverified` | Flag (#113): Shares schematic value / BOM comment '1nF' with X7R capacitor C1588 on the same 0603 footprint. |
| `C395005` | `CMP160808UE1R0MT` | 1.0uH +/-20% (1MHz test), 0.30R max DCR, 75MHz min SRF, 150mA, 0603 multilayer ferrite power inductor | C: `L901` | [C395005-CMP160808UE1R0MT.pdf](../docs/reference/part-specs/C395005-CMP160808UE1R0MT.pdf) | `unverified` | Flag (#112): Variant C L901 uses a +/-20% multilayer ferrite power inductor (1MHz test, Q unspecified) in the 27.195MHz RX_IN shunt network. |
| `C502010` | `MLJ1608WR33JT000` | 330nH +/-5% RF inductor, Q >=15 @ 25MHz, 230MHz min SRF, 0.32R max DCR, 500mA, 0603 | A/B/C: `L303, L304` | [C502010-MLJ1608WR33JT000.pdf](../docs/reference/part-specs/C502010-MLJ1608WR33JT000.pdf) | `unverified` | — |
| `C504891` | `SI5351A-B-GTR` | I2C programmable 3-output CMOS clock generator, 2.5kHz-200MHz, 3.3V, 10-MSOP | A/B/C: `U201` | [C504891-SI5351A-B-GTR.pdf](../docs/reference/part-specs/C504891-SI5351A-B-GTR.pdf) | `unverified` | — |
| `C724310` | `YP0403-681M` | 680uH +/-20% (100kHz test), 10.0R max DCR, 180mA, 4.5x4.0x3.2mm unshielded power inductor | A: `L701` | [C724310-YP0403-681M.pdf](../docs/reference/part-specs/C724310-YP0403-681M.pdf) | `unverified` | Flag (#114): Variant A L701 +/-20% power inductor shifts 455kHz quadrature tank ~+/-45kHz (> +/-17.5kHz IF BW); datasheet land pattern F=4.5mm disagrees with dogtra:L_4.5x4.0mm pads (1.6x2.4mm). |
| `C2921054` | `WI0603LD4R7KST-C-HF` | 4.7uH +/-10% (7.9MHz test), Q typ 16, SRF typ 51MHz, 0.97R max DCR, 420mA, 1.80x1.25x1.10mm max wirewound 0603 | B: `L801` | [C2921054-WI0603LD4R7KST-C-HF.pdf](../docs/reference/part-specs/C2921054-WI0603LD4R7KST-C-HF.pdf) | `unverified` | Flag (#116): Variant B L801 +/-10% inductor shifts 10.7MHz quadrature tank ~+/-535kHz (> +/-180kHz IF BW); 1.80x1.25mm max body (1.02mm pad width) exceeds L_0603_1608Metric pad width (0.95mm). |
| `C2991685` | `0603CG331J101NT` | 330pF +/-5% 100V C0G 0603 MLCC | A/B/C: `C302` | [fh-general-MLCC.pdf](../docs/reference/part-specs/fh-general-MLCC.pdf) (series) | `unverified` | — |
| `C3273268` | `JZ400HV` | 8.0-40.0pF (+100%/-0% max), 350VDC, SRF 0.60GHz, 4.5x3.2x1.5mm SMD ceramic trimmer (pad 1 rotor=GND, pad 2 stator=ANT) | A/B/C: `CV301` | [C3273268-JZ400HV.pdf](../docs/reference/part-specs/C3273268-JZ400HV.pdf) | `unverified` | — |
| `C7501268` | `ZX-PZ2.54-1-12PZZ` | 1x12 2.54mm vertical THT pin header, 3A, PA6T, 1.02mm recommended drill | A/B/C: `J101` | [C7501268-ZX-PZ2.54-1-12PZZ.pdf](../docs/reference/part-specs/C7501268-ZX-PZ2.54-1-12PZZ.pdf) | `unverified` | — |
| `C19186009` | `HCCD1-455.000-CDBC28L` | 455kHz +/-4kHz ceramic discriminator (DNP fallback on Variant A) | A: `FL702 (DNP)` | [C19186009-HCCD1-455.000-CDBC28L.pdf](../docs/reference/part-specs/C19186009-HCCD1-455.000-CDBC28L.pdf) (series) | `unverified` | Flag (#111): Variant A DNP FL702 dogtra:CF_SMD_3P_6.2x6.0mm uses 3 collinear pads vs triangular SMD pads in HCCD1 PDF; ordering code CDBC28L is absent from stored PDF; +/-4kHz BW is narrower than 8.27kHz (#15). |
| `C19191232` | `HCCF3-10.700-LTCVS3L` | 10.7MHz 180+/-40kHz ceramic IF filter, 330R, 7.0x3.0mm 3-pin SMD (per LCSC listing; series PDF only) | B: `FL801` | [C19191232-HCCF3-10.700-LTCVS3L.pdf](../docs/reference/part-specs/C19191232-HCCF3-10.700-LTCVS3L.pdf) (series) | `unverified` | Flag (#110): Stored HCCF3 PDF covers both 7.0x3.0mm 3P and 3.45x3.10mm 4P packages without naming HCCF3-10.700-LTCVS3L; exact package and bandwidth are unconfirmed by datasheet. |
| `C27985187` | `HC-PZ254-11.5L-1x2PZ` | 1x2 2.54mm vertical THT pin header, 3A, PA6T, 1.02mm recommended drill | A/B/C: `J102` | [C27985187-HC-PZ254-11.5L-1x2PZ.pdf](../docs/reference/part-specs/C27985187-HC-PZ254-11.5L-1x2PZ.pdf) | `unverified` | — |
| `C55862935` | `HCCF2-455.000-LTCAUL` | 455+/-2kHz ceramic IF filter, >=+/-17.5kHz @ 6dB, <=5.0dB IL, 1.5kR, 6.5x6.0x4.0mm 3-pin SMD (1=IN, 2=OUT, 3=GND) | A: `FL701` | [C55862935-HCCF2-455.000-LTCAUL.pdf](../docs/reference/part-specs/C55862935-HCCF2-455.000-LTCAUL.pdf) | `unverified` | — |

### Unassigned / DNP use-site notes

| Use site | Value | Footprint | Status | Blacklisted candidates | Issue | Note |
| --- | --- | --- | --- | --- | --- | --- |
| B: `FL802 (DNP)` | `10.7MHz 280kHz DNP` | `dogtra:CF_SMD_3P_7.0x3.0mm` | `conflict_unresolved_dnp` | `C42392418`, `C51932972`, `C56588728` | #74 | No confirmed 3-pin 7.0x3.0mm 10.7MHz 280kHz part; candidates C42392418 (wrong 4P package), C51932972 (conflicting LCSC/JLCPCB tables vs photos/Chinese title), and C56588728 (missing freq/BW, 0 stock, pre-order only) are blacklisted. |

### Blacklisted parts

| LCSC / Key | MPN | Reason | Issue | Replaced by |
| --- | --- | --- | --- | --- |
| `C1604` | `0603B222K500NT` | Listing is 2.2nF X7R 0603, not the 220pF C0G part needed for C305. | #54 | `C27675` |
| `C1732` | `0805B271K500NT` | Listing is 270pF X7R 0805, matching neither the 180pF value nor the 0603 footprint of C701. | #54 | `C124184` |
| `C1790` | `CL21C101JBANNNC` | Listing is 100pF C0G 0805, matching neither the 68pF value nor the 0603 footprint of C505. | #54 | `C28262` |
| `C125363` | `TZB4R500AB10R00` | Out of stock on LCSC/JLCPCB. | — | `C3273268` |
| `C127028` | `UA31136G-P16-R` | Out of stock; TSSOP-16 package is not a drop-in match for SOIC-16 MC3361. | — | `C7302` |
| `C424399` | `SN74CBT3253` | 5V part; unsuitable for a 3.3V board. | — | `C10426` |
| `C529366` | `SI5351A-B-GT` | Mixed or out-of-stock availability on LCSC. | — | `C504891` |
| `C729172` | `SA636` | Out of stock / discontinued. | — | — |
| `C1526039` | `SA612A` | Requires ~4.5V supply; capture boards are 3.3V. | — | — |
| `C3193259` | `GALI-21+` | Requires >=7V supply with bias resistor for 3.5V @ 40mA; incompatible with 3.3V rail and ESP32-C3 regulator budget. | — | `C20526` |
| `C42392418` | `HCCF3-10.700-F280IL03A5L` | SMD-4P 3.5x3.1mm package does not match Variant B FL802 3-pin 7.0x3.0mm footprint. | #74 | — |
| `C51932972` | `HCCF3-10.700-F280IL03A5L` | Unresolved source conflict: LCSC/JLCPCB tables say SMD-4P 3.5x3.1mm +/-330kHz while photos show 3-pin 7x3mm marked A5 and Chinese title says 7x3x1.5 280+/-50kHz 4P. | #74 | — |
| `C56588728` | `unknown` | Missing frequency and bandwidth specifications, zero stock, pre-order only, and no LCSC retail page. | #74 | — |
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

Checked 23 Dec 2026 against LCSC / JLCPCB public pages:

- **In stock when checked (26 Dec 2026):** `C163508` (`CL10C102JB8NNNC` 1 nF 0603 C0G), `C22808` (`0603WAF1500T5E` 150 Ω 0603 Basic), `C502010` (`MLJ1608WR33JT000` 330 nH 0603 RF inductor), `C124184` (`0603CG181J500NT` 180 pF 0603 C0G), `C20526` (`MMBT3904` Basic SOT-23), `C3273268` (`JZ400HV` `CV301` trimmer), `C1653` (22 pF Basic), `C1663` (33 pF Basic), `C28262` (68 pF 0603 C0G), `C14858` (100 pF Basic), `C27675` (220 pF), `C2991685` (330 pF), plus previously checked `C7302`, `C504891`, `C55862935`, `C19191232`.
- **Listed on LCSC (stock not confirmed in-stock):** `C7501268` (1x12 through-hole header) needs stock re-checking.
- **Out of stock when checked:** `C125363` (`TZB4R500AB10R00`, replaced by `C3273268`), `C127028` (UA31136), `C6585890` (LTC455BW), `C729172` (SA636).
- **JLCPCB library-only part:** `C1002` ferrite bead (`GZ1608D601TF`) has no LCSC retail page.

## BOM vs LCSC listing discrepancies

Checked 24 Dec 2026 against LCSC and JLCPCB catalog pages and updated 26 Dec 2026:

- Resolved fitted parts: `C305` (`220 pF` 0603 C0G → `C27675`), `C505` (`68 pF` 0603 C0G → `C28262`), and `C701` (`180 pF` 0603 C0G → `C124184`). All fitted parts on Variants A, B, and C now have verified in-stock LCSC numbers matching value and footprint.
- Remaining DNP-only discrepancy — `FL802` on B: 10.7 MHz 280 kHz, footprint `dogtra:CF_SMD_3P_7.0x3.0mm`. Listed `C42392418` is SMD-4P 3.5 × 3.1 mm. `C51932972` catalog fields conflict: LCSC and JLCPCB list SMD-4P 3.5 × 3.1 mm and ±330 kHz, while the LCSC photos show a 3-terminal body about 7 × 3 mm marked A5 and the Chinese LCSC title says 7x3x1.5, 280±50 kHz, 4P. JLCPCB `C56588728` lists SMD-3P 7x3 mm, with no frequency or bandwidth, stock 0, pre-order only, and no LCSC retail page. Neither candidate is confirmed as the matching part. Matching LCSC number: missing.
