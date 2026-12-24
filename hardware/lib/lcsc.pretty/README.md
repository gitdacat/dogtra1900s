# LCSC footprints

Downloaded LCSC/EasyEDA footprints for LCSC numbers on the current capture-board BOMs.
Each file is named by LCSC number. The EasyEDA footprint name is kept inside the file.

These files are a reference library. The variant schematics and PCBs still use the footprints recorded in `fab/*-BOM.csv` until a later board change adopts a checked LCSC footprint.

Downloaded with `easyeda2kicad` 1.0.1. Absolute 3D model paths were removed. The matching STEP/WRL files are not stored here.

The files are in the older `(module ...)` format written by `easyeda2kicad` 1.0.1. Convert a footprint to KiCad 10 format before placing it on a variant board.

Check each footprint against the datasheet in `docs/reference/part-specs/` before adopting it. A successful download is not a land-pattern proof.

## How to use

1. Find the LCSC number on the variant BOM.
2. Open `hardware/lib/lcsc.pretty/<LCSC>.kicad_mod` if it exists.
3. Compare pad count, pad numbers, pitch, body size, and pin 1 with the datasheet and with the footprint currently on the board.
4. If the LCSC footprint is missing, draw or keep a custom footprint from the datasheet.
5. Adopt a checked footprint into `hardware/lib/dogtra.pretty/` only when a task asks for that board or library change.

Refresh the library with:

```sh
python3 -m pip install easyeda2kicad
python3 .agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py
```

## Downloaded

| LCSC | EasyEDA footprint | Current BOM footprint | File |
| --- | --- | --- | --- |
| `C1002` | `easyeda2kicad:L0603` | `Inductor_SMD:L_0603_1608Metric` | [C1002.kicad_mod](C1002.kicad_mod) |
| `C10426` | `easyeda2kicad:SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR` | `Package_TO_SOT_SMD:SOT-23-6` | [C10426.kicad_mod](C10426.kicad_mod) |
| `C109318` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C109318.kicad_mod](C109318.kicad_mod) |
| `C116490` | `easyeda2kicad:SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BR` | `Package_TO_SOT_SMD:SOT-23-5` | [C116490.kicad_mod](C116490.kicad_mod) |
| `C125363` | `easyeda2kicad:CAP-ADJ-SMD_L4.5-W4.2-L` | `Capacitor_SMD:C_Trimmer_Murata_TZB4-A` | [C125363.kicad_mod](C125363.kicad_mod) |
| `C14663` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C14663.kicad_mod](C14663.kicad_mod) |
| `C14858` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C14858.kicad_mod](C14858.kicad_mod) |
| `C15849` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C15849.kicad_mod](C15849.kicad_mod) |
| `C15850` | `easyeda2kicad:C0805` | `Capacitor_SMD:C_0805_2012Metric` | [C15850.kicad_mod](C15850.kicad_mod) |
| `C1588` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1588.kicad_mod](C1588.kicad_mod) |
| `C1604` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1604.kicad_mod](C1604.kicad_mod) |
| `C1647` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1647.kicad_mod](C1647.kicad_mod) |
| `C1656` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1656.kicad_mod](C1656.kicad_mod) |
| `C1663` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1663.kicad_mod](C1663.kicad_mod) |
| `C1671` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1671.kicad_mod](C1671.kicad_mod) |
| `C1732` | `easyeda2kicad:C0805` | `Capacitor_SMD:C_0603_1608Metric` | [C1732.kicad_mod](C1732.kicad_mod) |
| `C1790` | `easyeda2kicad:C0805` | `Capacitor_SMD:C_0603_1608Metric` | [C1790.kicad_mod](C1790.kicad_mod) |
| `C19191232` | `easyeda2kicad:FILTER-SMD_3P-L7.0-W3.0-P2.90-L` | `dogtra:CF_SMD_3P_7.0x3.0mm` | [C19191232.kicad_mod](C19191232.kicad_mod) |
| `C19702` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C19702.kicad_mod](C19702.kicad_mod) |
| `C21189` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C21189.kicad_mod](C21189.kicad_mod) |
| `C21190` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C21190.kicad_mod](C21190.kicad_mod) |
| `C22775` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C22775.kicad_mod](C22775.kicad_mod) |
| `C22843` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C22843.kicad_mod](C22843.kicad_mod) |
| `C2286` | `easyeda2kicad:LED-SMD_L1.6-W0.8-R-RD` | `LED_SMD:LED_0603_1608Metric` | [C2286.kicad_mod](C2286.kicad_mod) |
| `C23138` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23138.kicad_mod](C23138.kicad_mod) |
| `C23162` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23162.kicad_mod](C23162.kicad_mod) |
| `C23231` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23231.kicad_mod](C23231.kicad_mod) |
| `C23345` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23345.kicad_mod](C23345.kicad_mod) |
| `C25803` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C25803.kicad_mod](C25803.kicad_mod) |
| `C25804` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C25804.kicad_mod](C25804.kicad_mod) |
| `C25819` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C25819.kicad_mod](C25819.kicad_mod) |
| `C27985187` | `easyeda2kicad:CONN-TH_HC-PZ254-11.5L-1X2PZ` | `Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical` | [C27985187.kicad_mod](C27985187.kicad_mod) |
| `C3193259` | `easyeda2kicad:SOT-89-3_L4.5-W2.5-P1.50-LS4.2-BR` | `Package_TO_SOT_SMD:SOT-89-3` | [C3193259.kicad_mod](C3193259.kicad_mod) |
| `C395005` | `easyeda2kicad:L0603` | `Inductor_SMD:L_0603_1608Metric` | [C395005.kicad_mod](C395005.kicad_mod) |
| `C4184` | `easyeda2kicad:R0603` | `Resistor_SMD:R_0603_1608Metric` | [C4184.kicad_mod](C4184.kicad_mod) |
| `C42392418` | `easyeda2kicad:FILTER-SMD_HCCF3-10.700-F330IL04A20L` | `dogtra:CF_SMD_3P_7.0x3.0mm` | [C42392418.kicad_mod](C42392418.kicad_mod) |
| `C47546` | `easyeda2kicad:SOT-23-3_L3.0-W1.7-P0.95-LS2.9-BR` | `Package_TO_SOT_SMD:SOT-23` | [C47546.kicad_mod](C47546.kicad_mod) |
| `C504891` | `easyeda2kicad:MSOP-10_L3.0-W3.0-P0.50-LS5.0-BL` | `Package_SO:MSOP-10_3x3mm_P0.5mm` | [C504891.kicad_mod](C504891.kicad_mod) |
| `C57112` | `easyeda2kicad:C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C57112.kicad_mod](C57112.kicad_mod) |
| `C70582` | `easyeda2kicad:CRYSTAL-SMD_4P-L3.2-W2.5-BL` | `Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm` | [C70582.kicad_mod](C70582.kicad_mod) |
| `C724310` | `easyeda2kicad:IND-SMD_L4.5-W4.0_YP0403` | `dogtra:L_4.5x4.0mm` | [C724310.kicad_mod](C724310.kicad_mod) |
| `C7302` | `easyeda2kicad:SOIC-16_L9.9-W3.9-P1.27-LS6.0-BL` | `Package_SO:SOIC-16_3.9x9.9mm_P1.27mm` | [C7302.kicad_mod](C7302.kicad_mod) |
| `C7501268` | `easyeda2kicad:HDR-TH_12P-P2.54-V-M` | `Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Vertical` | [C7501268.kicad_mod](C7501268.kicad_mod) |
| `C82942` | `easyeda2kicad:SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BL` | `Package_TO_SOT_SMD:SOT-23-5` | [C82942.kicad_mod](C82942.kicad_mod) |

## EasyEDA data not found

These BOM LCSC numbers returned no EasyEDA footprint on 24 Dec 2026. Keep the current custom or KiCad footprint until a datasheet land pattern is drawn.

| LCSC | Current BOM footprint | Notes |
| --- | --- | --- |
| `C19186009` | `dogtra:CF_SMD_3P_6.2x6.0mm` | Variant A DNP `FL3` discriminator |
| `C2921054` | `Inductor_SMD:L_0603_1608Metric` | Variant B `L2` 4.7 µH inductor |
| `C55862935` | `dogtra:CF_LTC455U_3P` | Variant A fitted `FL1` 455 kHz filter |

## Known mismatches already visible

- `C1732` and `C1790` downloaded as `C0805`. The current BOMs assign `C_0603_1608Metric`.
- `C42392418` downloaded as a 4-pad filter footprint. The current Variant B BOM assigns `dogtra:CF_SMD_3P_7.0x3.0mm`. The EasyEDA footprint name is `FILTER-SMD_HCCF3-10.700-F330IL04A20L`, which is not the BOM ordering code `HCCF3-10.700-F280IL03A5L`. Check the datasheet before using it.
