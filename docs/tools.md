# Tools

Tools to set up for working on the hardware designs, verification checks, and issue tracking in this repository.

## Required

### KiCad 9

The schematic, PCB, symbol library, and footprint files in `hardware/` use KiCad 9 (verified with KiCad 9.0.9).

- **KiCad GUI** (`kicad`, Schematic Editor, PCB Editor) — inspect and make incremental edits to the variant projects (`hardware/variant-*/*.kicad_pro`) and custom libraries (`hardware/lib/`).
- **`kicad-cli`** — run ERC, DRC, manufacturing exports, and board renders from the command line.
- **`pcbnew` Python module** — bundled with KiCad for scripted board inspection and targeted edits.

Verify installation:

```sh
kicad-cli --version
```

Common `kicad-cli` checks used on each variant:

```sh
# Electrical rules check (schematic)
kicad-cli sch erc -o erc.rpt --severity-all <board>.kicad_sch

# Design rules check (PCB)
kicad-cli pcb drc -o drc.rpt --severity-all <board>.kicad_pcb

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

Note: `hardware/tools/generate_designs.py` hardcodes Linux paths (`/agent/repos/dogtra1900s/hardware`, `/usr/share/kicad/symbols`, `/usr/share/kicad/footprints`, and `/tmp/freerouting/freerouting.jar`) and regenerates all variant folders from scratch. Prefer incremental edits over running that script.

### Git and GitHub CLI (`gh`)

Work is tracked with GitHub milestones and issues.

```sh
git --version
gh auth status
```

## Optional / legacy script dependency

### Java and Freerouting

Needed only when running Specctra DSN/SES autorouting (invoked headlessly via `java -Djava.awt.headless=true -jar freerouting.jar` by `hardware/tools/generate_designs.py`).

- Install a Java Runtime Environment (JRE) and `freerouting.jar`.
- Keep sensitive RF routes deliberately routed rather than handing them to a full autoroute.

## Not yet chosen

- **Modular layout and incremental routing workflow** — not chosen yet.
- **ESP32-C3 firmware toolchain** — `firmware/` has no implementation yet, so no firmware SDK (such as ESP-IDF or PlatformIO/Arduino) is required yet.
