# LCSC footprints

Downloaded, upgraded, and cleaned LCSC/EasyEDA footprints for LCSC numbers on the current capture-board BOMs.
Each file is named `<LCSC>.kicad_mod`, with footprint name `<LCSC>`, the EasyEDA package name stored in the `Value` property, and the LCSC number stored in the `"LCSC Part"` property.

These files are a reference library (not wired into variant `fp-lib-table` files). The variant schematics and PCBs still use the footprints recorded in `fab/*-BOM.csv` until a later board change adopts checked footprints into `hardware/lib/dogtra.pretty/`.

Downloaded with `easyeda2kicad` 1.0.1, upgraded to KiCad 10 `(footprint ...)` format via `kicad-cli fp upgrade`, and cleaned with `.agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py`:

- 3D `(model ...)` blocks and absolute local paths were removed. Matching STEP/WRL files are not stored here.
- Mis-tagged `(attr through_hole)` attributes on SMD-only footprints (`C19191232`, `C3193259`, `C42392418`) were corrected to `(attr smd)`.
- EasyEDA Layer 99 body outlines were moved from `F.CrtYd` to `F.Fab` (`0.12 mm` stroke) and replaced by a pad- and body-enclosing `F.CrtYd` rectangle (`0.25 mm` margin, `0.05 mm` stroke).
- Tiny EasyEDA corner origin dots (`r <= 0.06 mm`, `width <= 0.10 mm`) and degenerate zero-area silkscreen polygons (`C116490`) were removed, and remaining `F.SilkS` strokes were clamped to at least `0.15 mm`.
- Pad copper geometry, pad numbers, drill sizes, and EasyEDA 0° orientation are preserved verbatim for datasheet comparison.

Check each footprint against the datasheet in `docs/reference/part-specs/` before adopting it. A successful download is not a land-pattern proof.

## How to use

1. Find the LCSC number on the variant BOM.
2. Open `hardware/lib/lcsc.pretty/<LCSC>.kicad_mod` if it exists.
3. Compare pad count, pad numbers, pitch, pad sizes/rotations, custom polygon extents, drill diameters, body size, and pin-1 orientation with the datasheet and with the footprint currently on the board.
4. If the LCSC footprint is missing, draw or keep a custom `dogtra:` footprint from the datasheet.
5. Adopt each datasheet-checked footprint (including passives and standard ICs) into `hardware/lib/dogtra.pretty/` only when a task asks for that board or library change, checking CPL rotation and any remaining silkscreen text on adoption.

Refresh or re-patch the library with:

```sh
python3 -m pip install easyeda2kicad
python3 .agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py
# Or re-run KiCad 10 upgrade/cleanup offline on existing files:
python3 .agents/skills/lcsc-footprint/scripts/fetch_bom_footprints.py --patch-existing
```

## Downloaded

| LCSC | EasyEDA package (`Value`) | Current BOM footprint | File |
| --- | --- | --- | --- |
| `C1002` | `L0603` | `Inductor_SMD:L_0603_1608Metric` | [C1002.kicad_mod](C1002.kicad_mod) |
| `C10426` | `SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR` | `Package_TO_SOT_SMD:SOT-23-6` | [C10426.kicad_mod](C10426.kicad_mod) |
| `C109318` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C109318.kicad_mod](C109318.kicad_mod) |
| `C116490` | `SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BR` | `Package_TO_SOT_SMD:SOT-23-5` | [C116490.kicad_mod](C116490.kicad_mod) |
| `C125363` | `CAP-ADJ-SMD_L4.5-W4.2-L` | `Capacitor_SMD:C_Trimmer_Murata_TZB4-A` | [C125363.kicad_mod](C125363.kicad_mod) |
| `C14663` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C14663.kicad_mod](C14663.kicad_mod) |
| `C14858` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C14858.kicad_mod](C14858.kicad_mod) |
| `C15849` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C15849.kicad_mod](C15849.kicad_mod) |
| `C15850` | `C0805` | `Capacitor_SMD:C_0805_2012Metric` | [C15850.kicad_mod](C15850.kicad_mod) |
| `C1588` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1588.kicad_mod](C1588.kicad_mod) |
| `C1604` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1604.kicad_mod](C1604.kicad_mod) |
| `C1647` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1647.kicad_mod](C1647.kicad_mod) |
| `C1656` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1656.kicad_mod](C1656.kicad_mod) |
| `C1663` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1663.kicad_mod](C1663.kicad_mod) |
| `C1671` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C1671.kicad_mod](C1671.kicad_mod) |
| `C1732` | `C0805` | `Capacitor_SMD:C_0603_1608Metric` | [C1732.kicad_mod](C1732.kicad_mod) |
| `C1790` | `C0805` | `Capacitor_SMD:C_0603_1608Metric` | [C1790.kicad_mod](C1790.kicad_mod) |
| `C19191232` | `FILTER-SMD_3P-L7.0-W3.0-P2.90-L` | `dogtra:CF_SMD_3P_7.0x3.0mm` | [C19191232.kicad_mod](C19191232.kicad_mod) |
| `C19702` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C19702.kicad_mod](C19702.kicad_mod) |
| `C21189` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C21189.kicad_mod](C21189.kicad_mod) |
| `C21190` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C21190.kicad_mod](C21190.kicad_mod) |
| `C22775` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C22775.kicad_mod](C22775.kicad_mod) |
| `C22843` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C22843.kicad_mod](C22843.kicad_mod) |
| `C2286` | `LED-SMD_L1.6-W0.8-R-RD` | `LED_SMD:LED_0603_1608Metric` | [C2286.kicad_mod](C2286.kicad_mod) |
| `C23138` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23138.kicad_mod](C23138.kicad_mod) |
| `C23162` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23162.kicad_mod](C23162.kicad_mod) |
| `C23231` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23231.kicad_mod](C23231.kicad_mod) |
| `C23345` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C23345.kicad_mod](C23345.kicad_mod) |
| `C25803` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C25803.kicad_mod](C25803.kicad_mod) |
| `C25804` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C25804.kicad_mod](C25804.kicad_mod) |
| `C25819` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C25819.kicad_mod](C25819.kicad_mod) |
| `C27985187` | `CONN-TH_HC-PZ254-11.5L-1X2PZ` | `Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical` | [C27985187.kicad_mod](C27985187.kicad_mod) |
| `C3193259` | `SOT-89-3_L4.5-W2.5-P1.50-LS4.2-BR` | `Package_TO_SOT_SMD:SOT-89-3` | [C3193259.kicad_mod](C3193259.kicad_mod) |
| `C395005` | `L0603` | `Inductor_SMD:L_0603_1608Metric` | [C395005.kicad_mod](C395005.kicad_mod) |
| `C4184` | `R0603` | `Resistor_SMD:R_0603_1608Metric` | [C4184.kicad_mod](C4184.kicad_mod) |
| `C42392418` | `FILTER-SMD_HCCF3-10.700-F330IL04A20L` | `dogtra:CF_SMD_3P_7.0x3.0mm` | [C42392418.kicad_mod](C42392418.kicad_mod) |
| `C47546` | `SOT-23-3_L3.0-W1.7-P0.95-LS2.9-BR` | `Package_TO_SOT_SMD:SOT-23` | [C47546.kicad_mod](C47546.kicad_mod) |
| `C504891` | `MSOP-10_L3.0-W3.0-P0.50-LS5.0-BL` | `Package_SO:MSOP-10_3x3mm_P0.5mm` | [C504891.kicad_mod](C504891.kicad_mod) |
| `C57112` | `C0603` | `Capacitor_SMD:C_0603_1608Metric` | [C57112.kicad_mod](C57112.kicad_mod) |
| `C70582` | `CRYSTAL-SMD_4P-L3.2-W2.5-BL` | `Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm` | [C70582.kicad_mod](C70582.kicad_mod) |
| `C724310` | `IND-SMD_L4.5-W4.0_YP0403` | `dogtra:L_4.5x4.0mm` | [C724310.kicad_mod](C724310.kicad_mod) |
| `C7302` | `SOIC-16_L9.9-W3.9-P1.27-LS6.0-BL` | `Package_SO:SOIC-16_3.9x9.9mm_P1.27mm` | [C7302.kicad_mod](C7302.kicad_mod) |
| `C7501268` | `HDR-TH_12P-P2.54-V-M` | `Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Vertical` | [C7501268.kicad_mod](C7501268.kicad_mod) |
| `C82942` | `SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BL` | `Package_TO_SOT_SMD:SOT-23-5` | [C82942.kicad_mod](C82942.kicad_mod) |

## EasyEDA data not found

These BOM LCSC numbers returned no EasyEDA footprint on 24 Dec 2026. Keep the current custom or KiCad footprint until a datasheet land pattern is drawn.

| LCSC | Current BOM footprint | Notes |
| --- | --- | --- |
| `C19186009` | `dogtra:CF_SMD_3P_6.2x6.0mm` | Variant A DNP `FL3` discriminator |
| `C2921054` | `Inductor_SMD:L_0603_1608Metric` | Variant B `L2` 4.7 µH inductor |
| `C55862935` | `dogtra:CF_LTC455U_3P` | Variant A fitted `FL1` 455 kHz filter |

## Known mismatches and adoption notes

- `C1732` and `C1790` downloaded as `C0805` (`270 pF` and `100 pF` in EasyEDA descriptions). The current BOMs assign `C_0603_1608Metric` (`180 pF` and `68 pF`; also tracked in `hardware/parts.md`).
- `C1604` downloaded with EasyEDA description `2.2nF (222) ±10% 50V`, while the current BOM comment is `220pF` (tracked in `hardware/parts.md`).
- `C19191232` (fitted Variant B `FL1`) has `2.97 mm` pad pitch (`5.94 mm` outer pad center span) and `1.60 × 3.24 mm` pads, vs `2.50 mm` pitch (`5.00 mm` span) and `1.60 × 2.20 mm` pads on `dogtra:CF_SMD_3P_7.0x3.0mm`. EasyEDA also includes `A5` and `*` silkscreen text on `F.SilkS` that should be cleaned up on adoption.
- `C42392418` (DNP Variant B `FL2`) downloaded as a 4-pad filter footprint (`FILTER-SMD_HCCF3-10.700-F330IL04A20L`, not the BOM ordering code `HCCF3-10.700-F280IL03A5L`), while the current BOM assigns 3-pin `dogtra:CF_SMD_3P_7.0x3.0mm`. Check the datasheet before adopting.
- `C724310` (fitted Variant A `L2`) has `1.75 × 4.20 mm` pads (rotated `90°`) at `±1.63 mm` vs `1.60 × 2.40 mm` at `±1.70 mm` on `dogtra:L_4.5x4.0mm`.
- **0° pin-1 orientation differences:** EasyEDA footprints for `C2286`, `C10426`, `C116490`, `C82942`, `C47546`, `C3193259`, `C504891`, `C7302`, `C27985187`, and `C7501268` are rotated `90°` or `180°` (or centered differently for pin headers) relative to the current KiCad stock footprints. Verify board rotation and JLCPCB/PCBWay CPL orientation when adopting them.
