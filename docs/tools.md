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

### Git and GitHub CLI (`gh`)

Work is tracked with GitHub milestones and issues.

```sh
git --version
gh auth status
```

## Modular layout and incremental routing workflow

Edits to the capture boards are made incrementally one module at a time rather than regenerating all variants from scratch:

1. **Persistent KiCad source of truth:** Each variant's `.kicad_pro`, hierarchical root `.kicad_sch`, variant sub-sheets, and `.kicad_pcb` files in `hardware/variant-*/`—plus shared schematic sub-sheets and PCB module definitions in `hardware/modules/`—are tracked directly in git and edited in place, never deleted and rebuilt with `shutil.rmtree`.
2. **Shared schematic sub-sheets and PCB module groups:** `hardware/modules/manifest.json` defines the module boundaries, origins, and `locked_rf_nets`. Shared functional blocks (`header_power`, `si5351_clock`, `antenna_rf`, `envelope` across A/B/C; `mc3361_core` and `audio_superhet` across A/B) live in `hardware/modules/*.kicad_sch` and `hardware/modules/pcb/*.json`, mapped to `pcbnew.PCB_GROUP` containers (`mod_*`) on each board. Variant-specific blocks (`if_455`, `if_10m7`, `rx_direct_conv`, `audio_dc`) live in their own variant folders for schematics and in `hardware/modules/pcb/` for PCB module definitions.
3. **Deliberate, locked RF routing:** RF, antenna loop, tuning, LO, crystal, TX switch/PA, IF filter, and envelope RF nets listed in `locked_rf_nets` stay locked with `SetLocked(True)` inside their owning module `PCB_GROUP` (or `mod_rf_interconnect` for inter-module RF nets). Locked items export to Specctra `.dsn` as `(type fix)` and survive bounded Freerouting untouched.
4. **Incremental single-module CLI (`hardware/tools/modular_pcb.py`):** Use KiCad's bundled `python3` to inspect, edit, synchronize, route unlocked glue nets, and build one variant at a time without modifying other boards:

```sh
# Inspect module PCB_GROUPs and locked RF copper across variants
python3 hardware/tools/modular_pcb.py status

# After editing a module group on variant A (e.g. in KiCad GUI), extract it into hardware/modules/pcb/
python3 hardware/tools/modular_pcb.py extract-module --variant a455 --module si5351_clock

# Apply that single updated module to variant B in place (optionally shifting origin or routing unlocked nets)
python3 hardware/tools/modular_pcb.py apply-module --variant b107 --module si5351_clock
python3 hardware/tools/modular_pcb.py apply-module --variant b107 --module antenna_rf --origin 50 80 --route-unlocked

# Enforce locks on all RF nets, or reroute ONLY unlocked non-RF glue nets on one variant
python3 hardware/tools/modular_pcb.py lock-rf --variant a455
python3 hardware/tools/modular_pcb.py route-unlocked --variant a455 --passes 20

# Build one variant: ERC, schematic-driven BOM, DRC, Gerbers, drill, CPL, renders, and summary update
python3 hardware/tools/modular_pcb.py build --variant a455
```

5. **Verification and review gates:** Changes are checked per variant with `modular_pcb.py build --variant <v>` (or `kicad-cli sch erc` and `kicad-cli pcb drc --severity-all`), optional batch `ngspice -b` checks on analog/RF stages, and **Grok Build** board reviews.

## Optional tools

### Java and Freerouting

Used for bounded Specctra DSN/SES autorouting of unlocked non-RF nets (`modular_pcb.py route-unlocked`, which invokes `pcbnew.ExportSpecctraDSN` -> Freerouting -> `pcbnew.ImportSpecctraSES`).

- Install Freerouting (`freerouting` app/CLI or `freerouting.jar`). `modular_pcb.py` auto-detects `FREEROUTING_BIN`, `/Applications/freerouting.app/Contents/MacOS/freerouting` on macOS (which bundles its own JDK), `freerouting` on `PATH`, or `FREEROUTING_JAR`.
- Never hand unlocked RF, crystal, or antenna-matching nets to a full-board autoroute; keep all `locked_rf_nets` copper locked (`SetLocked(True)`) so Specctra exports it as `(type fix)`.

### `ngspice`

Optional batch SPICE simulator (`ngspice -b`) for checking RF matching, amplifier biasing, harmonic filtering, and analog ADC conditioning stages before layout changes.

## Not yet chosen

- **ESP32-C3 firmware toolchain** — `firmware/` has no implementation yet, so no firmware SDK (such as ESP-IDF or PlatformIO/Arduino) is required yet.
