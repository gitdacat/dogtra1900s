# Tools

Tools and incremental layout/routing workflow chosen for working on the hardware designs, verification checks, and issue tracking in this repository.

## Required

### KiCad 10

**KiCad 10** (`10.0.9+`) is the chosen CAD tool for schematic capture, PCB layout, design blocks, library management, ERC/DRC, and fabrication exports.

Committed files under `hardware/variant-*/` and `hardware/lib/` are in KiCad 10 format. Project `sym-lib-table` files resolve the standard symbol libraries through `${KICAD10_SYMBOL_DIR}`.

- **KiCad GUI** (`kicad`, Schematic Editor, PCB Editor) — inspect and make incremental edits to the variant projects (`hardware/variant-*/*.kicad_pro`), hierarchical sub-sheets, PCB groups / Design Blocks, and custom libraries (`hardware/lib/`).
- **`kicad-cli`** — run ERC, DRC (including `--schematic-parity`), manufacturing exports, format upgrades, and board renders from the command line.
- **`pcbnew` Python module** — bundled with KiCad for headless board inspection, reusable module-group stamping, and targeted surgical edits.

Verify installation:

```sh
kicad-cli --version
```

Common `kicad-cli` checks used on each variant:

```sh
# Electrical rules check (schematic)
kicad-cli sch erc -o erc.rpt --severity-all <board>.kicad_sch

# Design rules check (PCB + schematic parity on saved zone fills)
kicad-cli pcb drc -o drc.rpt --severity-all --schematic-parity <board>.kicad_pcb

# Top and bottom board renders
kicad-cli pcb render -o top.png --side top --width 1500 --height 1000 --background opaque <board>.kicad_pcb
kicad-cli pcb render -o bottom.png --side bottom --width 1500 --height 1000 --background opaque <board>.kicad_pcb

# Manufacturing outputs (Gerbers, Excellon drill, component placement)
kicad-cli pcb export gerbers -o fab --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts <board>.kicad_pcb
kicad-cli pcb export drill -o fab --format excellon --excellon-units mm --generate-map <board>.kicad_pcb
kicad-cli pcb export pos -o fab/<board>-CPL.csv --format csv --units mm --side both --exclude-dnp <board>.kicad_pcb
```

### Python 3

Python 3 with access to KiCad's `pcbnew` module is used for scripts under `hardware/tools/`.

- On Linux, `pcbnew` is typically installed into the system `python3` environment by the KiCad package.
- On macOS, use KiCad's bundled Python (for example `/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3`), since system `python3` does not include `pcbnew`.
- On Windows, use the Python shipped in the KiCad Command Prompt.

Verify `pcbnew` is importable from that interpreter:

```sh
# Replace python3 with KiCad's bundled python3 path on macOS/Windows
python3 -c "import pcbnew; print(pcbnew.Version())"
```

Note: `hardware/tools/generate_designs.py` hardcodes Linux paths (`/agent/repos/dogtra1900s/hardware` and `/tmp/freerouting/freerouting.jar`) and regenerates all variant folders from scratch. It reads standard symbol and footprint libraries from `KICAD10_SYMBOL_DIR` and `KICAD10_FOOTPRINT_DIR`, falling back to `/usr/share/kicad/symbols` and `/usr/share/kicad/footprints` when those variables are unset. Prefer incremental edits over running that script.

### Git and GitHub CLI (`gh`)

Work is tracked with GitHub milestones and issues.

```sh
git --version
gh auth status
```

## Modular layout and incremental routing workflow

Edits to the capture boards are made incrementally one module at a time rather than regenerating all variants from scratch (modularization of the current flat boards is tracked in [#19](https://github.com/gitdacat/dogtra1900s/issues/19)):

1. **Persistent KiCad source of truth:** Each variant's `.kicad_pro`, `.kicad_sch`, and `.kicad_pcb` files in `hardware/variant-*/` are tracked directly in git and edited in place—never deleted and rebuilt with `shutil.rmtree`.
2. **Shared schematic sub-sheets and PCB module groups:** Functional blocks shared across variants—power and `J1` header, `Si5351` clock/LO/TX switches, 27.195 MHz loop/T-R switch/tuning, audio and envelope conditioning, and the `MC3361` superhet core shared between Variants A and B—are organized into hierarchical `.kicad_sch` sub-sheets and reusable `pcbnew.PCB_GROUP` / KiCad 10 PCB Design Block modules with relative coordinates, pin-adjacent decoupling capacitors, and pre-placed `GND` vias to `In1.Cu`/`In2.Cu`.
3. **Deliberate, locked RF routing and 4-layer keepouts:** 27.195 MHz antenna, matching, T/R switch, LO, crystal, and IF filter traces are routed deliberately using straight/45° segments (keeping unfitted DNP pads inline with zero stub length) and locked with `SetLocked(True)` (or inside a locked `PCB_GROUP`). Antenna and tuning rule areas block copper pours, tracks, and vias across all four copper layers (`F.Cu`, `In1.Cu`, `In2.Cu`, `B.Cu`).
4. **Incremental surgery and bounded autorouting:** Local changes to one module or variant are applied via targeted `pcbnew` patch/surgery scripts under `hardware/tools/` or the KiCad GUI without disturbing locked modules or other variants. When headless Specctra autorouting (`pcbnew.ExportSpecctraDSN` -> Freerouting -> `pcbnew.ImportSpecctraSES`) is used, locked items export as `(type fix)` obstacles and survive intact while Freerouting routes only unlocked low-speed/control glue nets on `F.Cu`/`B.Cu`, keeping `In1.Cu` (`GND`) and `In2.Cu` (`GND2`) as solid ground planes.
5. **Verification and review gates:** Changes are checked with `kicad-cli sch erc`, `kicad-cli pcb drc --severity-all --schematic-parity` (on saved zone fills), optional batch `ngspice -b` checks on analog/RF stages, and **Grok Build** board reviews.

## Optional tools

### Java and Freerouting

Used for bounded Specctra DSN/SES autorouting of unlocked non-RF nets (`pcbnew.ExportSpecctraDSN` / `pcbnew.ImportSpecctraSES` with Freerouting `2.6+` CLI or `freerouting.jar`; also used by the legacy monolithic `hardware/tools/generate_designs.py` script).

- Install a Java Runtime Environment (JRE) and Freerouting (`freerouting` app/CLI or `freerouting.jar`).
- Never hand unlocked RF, crystal, or antenna-matching nets to a full-board autoroute; lock (`SetLocked(True)`) all deliberate RF and module copper first and block tracks as well as vias/pours inside antenna keepouts.

### `ngspice`

Optional batch SPICE simulator (`ngspice -b`) for checking RF matching, amplifier biasing, harmonic filtering, and analog ADC conditioning stages before layout changes.

### `easyeda2kicad`

Downloads the LCSC/EasyEDA footprint and 3D model for a purchased part. Use it through [`.agents/skills/lcsc-footprint/SKILL.md`](../.agents/skills/lcsc-footprint/SKILL.md).

```sh
python3 -m pip install easyeda2kicad
python3 -m easyeda2kicad --footprint --3d --lcsc_id C1732 --output "$TMPDIR/lcsc-fp/lcsc" --overwrite
```

Committed BOM reference footprints (upgraded to KiCad 10 format and cleaned with `fetch_bom_footprints.py`) are in [`hardware/lib/lcsc.pretty/`](../hardware/lib/lcsc.pretty/README.md). Download fresh copies into `$TMPDIR`. Check each footprint and its 0° orientation against the datasheet before adopting it into `hardware/lib/dogtra.pretty/`. Do not commit downloaded EasyEDA 3D models.

## Not yet chosen

- **ESP32-C3 firmware toolchain** — `firmware/` has no implementation yet, so no firmware SDK (such as ESP-IDF or PlatformIO/Arduino) is required yet.
