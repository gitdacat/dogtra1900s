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
2. **Shared schematic sub-sheets and PCB module groups:** `hardware/modules/manifest.json` defines the module boundaries, origins, and `locked_rf_nets` for Variant A (`a455`, `hardware/variant-a-455/dogtra-rx-a455`) and Variant B (`biq`, `hardware/variant-b-iq/dogtra-rx-biq`). Shared functional blocks (`header_power`, `si5351_clock`, `antenna_rf`, `envelope` across Variants A and B) and Variant A's superhet blocks (`mc3361_core`, `audio_superhet`) live in `hardware/modules/*.kicad_sch` and `hardware/modules/pcb/*.json`, mapped to `pcbnew.PCB_GROUP` containers (`mod_*`) on each board. Variant-specific receiver sub-sheets (`if_455` in `hardware/variant-a-455/if_455.kicad_sch` for the 455 kHz MC3361B superhet, and `rx_iq_sdr` in `hardware/variant-b-iq/rx_iq_sdr.kicad_sch` / `mod_rx_iq_sdr` for the filterless quadrature I/Q SDR) live in their own variant folders for schematics and in `hardware/modules/pcb/` for PCB module definitions.
3. **Deliberate, locked RF routing:** RF, antenna loop, tuning, LO (including Variant B's ÷4 quadrature `LO_I`/`LO_Q`/`LO_QB`), crystal, TX switch/PA, 455 kHz IF filter/quadrature tank, 27.195 MHz LC preselector/buffer/I-Q mixer, and envelope RF nets listed in `locked_rf_nets` stay locked with `SetLocked(True)` inside their owning module `PCB_GROUP` (`mod_<m>`) or in `mod_rf_locked` for inter-module / legacy per-board RF copper. On the modularized boards, `hardware/modules/pcb/*.json` stores shared footprint placement, 4-layer keepouts, and locked intra-module RF copper while inter-module RF tracks stay locked in `mod_rf_locked`. Once deliberate shared RF traces are drawn inside a module group `mod_<m>` and locked, `extract-module` captures them in `hardware/modules/pcb/<m>.json` and `apply-module --route-unlocked` propagates them to the sibling variant (removing superseded legacy copper on those nets from `mod_rf_locked`). Locked items export to Specctra `.dsn` as `(type fix)` and survive bounded routing untouched.
4. **Incremental single-module CLI (`hardware/tools/modular_pcb.py`):** Use KiCad's bundled `python3` to inspect, verify, edit, synchronize, route incomplete unlocked glue nets (preserving unaffected unlocked routes and existing GND stitching vias, with post-route keepout-aware GND stitching and DRC reporting), and build one variant at a time without modifying other boards:

```sh
# Inspect module PCB_GROUPs and verify every variant matches hardware/modules/pcb/*.json with 0 unlocked RF items
python3 hardware/tools/modular_pcb.py status
python3 hardware/tools/modular_pcb.py verify-modules

# After editing a module group on variant A (placement, keepouts, and any deliberate locked RF tracks added to mod_<m>),
# extract it into hardware/modules/pcb/
python3 hardware/tools/modular_pcb.py extract-module --variant a455 --module si5351_clock

# Apply that single updated module to variant B (`biq`) in place; pass --route-unlocked when placement or module copper changed
# (apply-module checks DRC automatically and rolls back on regressions unless --allow-drc-errors is set)
python3 hardware/tools/modular_pcb.py apply-module --variant biq --module si5351_clock --route-unlocked
python3 hardware/tools/modular_pcb.py apply-module --variant biq --module antenna_rf --origin 62 75.5 --route-unlocked --timeout 600

# Enforce locks on all RF nets, or reroute incomplete unlocked non-RF glue nets
# (preserves unaffected unlocked routes and existing GND stitching vias)
python3 hardware/tools/modular_pcb.py lock-rf --variant a455
python3 hardware/tools/modular_pcb.py route-unlocked --variant a455 --passes 20 --timeout 600
python3 hardware/tools/modular_pcb.py route-unlocked --variant a455 --module si5351_clock --passes 20 --timeout 600

# Or plug in any external Specctra router instead of Freerouting
python3 hardware/tools/modular_pcb.py route-unlocked --variant a455 --dsn-only
python3 hardware/tools/modular_pcb.py route-unlocked --variant a455 --import-ses hardware/variant-a-455/dogtra-rx-a455.ses

# Build one variant (`a455` or `biq`): ERC, schematic-driven BOM, DRC, Gerbers, drill, CPL, renders, and summary update
python3 hardware/tools/modular_pcb.py build --variant a455
python3 hardware/tools/modular_pcb.py build --variant biq
```

5. **Verification and review gates:** Changes are checked per variant (`a455` and `biq`) with `modular_pcb.py verify-modules`, `modular_pcb.py build --variant <v>` (which runs ERC, DRC with `--schematic-parity` against each variant's custom `.kicad_dru`, BOM/CPL, Gerbers, and renders), `python3 hardware/tools/check_parts.py check --strict` (part specification registry, online verification, conflict visibility, and blacklist DRC across active, archived, and blacklisted entries), `hardware/tools/validate_rf.py budgets` and `hardware/tools/validate_rf.py all` (non-mutating RF audit, 4-layer keepout proof, `ngspice` simulations for Variant A's 455 kHz IF/quadrature tank and Variant B's 27.195 MHz LC preselector + ÷4 Johnson I/Q mixer + `TLV9062IDR` baseband/anti-alias LPF, 3.3 V RX/TX power budgets, and 10 m TX/RX link budgets), `hardware/tools/check_checklists.py` (designator-free checklist linter), and **Grok Build** board reviews:

```sh
# Run non-mutating RF/PCB/keepout/SPICE/budget checks (use KiCad's bundled python3 on macOS for audit/keepout-proof/all)
python3 hardware/tools/validate_rf.py audit --variant a455
python3 hardware/tools/validate_rf.py audit --variant biq
python3 hardware/tools/validate_rf.py keepout-proof
python3 hardware/tools/validate_rf.py spice
python3 hardware/tools/validate_rf.py budgets
python3 hardware/tools/validate_rf.py all
```

## Part verification and blacklisting workflow

[`hardware/parts.json`](../hardware/parts.json) stores the design-scoped part registry (active parts across Variants A and B, archived historical entries, verification sources, settled source conflicts, and optional notes) plus the blacklist of forbidden LCSC numbers and MPNs. Use `hardware/tools/check_parts.py` (standard-library Python 3; no `pcbnew` required; checks KiCad files read-only without mutating `.kicad_sch` or `.kicad_pcb`) to enforce it:

```sh
# Lint/DRC all variants (fails on blacklisted/unregistered parts, value/footprint mismatches,
# unverified conflict records, verified claims lacking >=2 independent online source groups,
# missing datasheets, schematic/PCB/BOM drift, or stale hardware/parts.md)
python3 hardware/tools/check_parts.py check

# Lint a single variant (`a455` or `biq`), or enforce the strict pre-order gate (fails on warnings too)
python3 hardware/tools/check_parts.py check --variant a455
python3 hardware/tools/check_parts.py check --variant biq
python3 hardware/tools/check_parts.py check --strict

# Regenerate the use-site, conflict, and blacklist tables in hardware/parts.md
python3 hardware/tools/check_parts.py sync

# Inspect spec, use sites, sources, settled conflicts, notes, or blacklist status
python3 hardware/tools/check_parts.py show C17701180
python3 hardware/tools/check_parts.py show FL701

# Blacklist a bad, unresolvable, or excessive-tolerance part
python3 hardware/tools/check_parts.py blacklist --lcsc <C#> --reason "<reason>" --issue "#<N>"
```

See [`hardware/parts.md`](../hardware/parts.md#part-verification-conflict-resolution-and-blacklisting-workflow) for verification rules and conflict-resolution details.

## Optional tools

### Freerouting 2.6+ (or another Specctra router)

Used for bounded Specctra DSN/SES autorouting of unlocked non-RF nets (`modular_pcb.py route-unlocked`, which rips only colliding, keepout, or dangling unlocked copper, temporarily locks surviving unlocked routes and GND vias so Specctra SES import keeps them, exports `.dsn` with that preserved copper and locked RF as `(type fix)`, routes remaining opens, imports `.ses`, restores unlocked glue, clamps fine-pitch neckdowns to `min_track_width`, and stitches only new or disconnected GND pour regions to `In1.Cu`/`In2.Cu`).

- **Freerouting `2.6+` is required** when using Freerouting (`freerouting` app/CLI with its bundled JDK 25, or `freerouting.jar` on JDK 25+). Older `2.1.x` releases are unsupported because they ignore `-mp` pass limits and omit SMD GND fanout vias when power planes exist (`route-unlocked` still enforces a hard `--timeout` wall-clock bound and runs post-SES GND stitching as safeguards).
- `modular_pcb.py` auto-detects `FREEROUTING_BIN`, `/Applications/freerouting.app/Contents/MacOS/freerouting` on macOS (which bundles its own JDK 25), `freerouting` on `PATH`, or `FREEROUTING_JAR`. Use `--dsn-only` / `--import-ses` to drive an alternative Specctra router.
- Verify installed version (expect `Freerouting v2.6.0` or newer):

```sh
# macOS bundled app (replace with 'freerouting' on Linux/PATH)
/Applications/freerouting.app/Contents/MacOS/freerouting --help | head -n 1
```

- Never hand unlocked RF, crystal, or antenna-matching nets to a full-board autoroute; keep all `locked_rf_nets` copper locked (`SetLocked(True)`) so Specctra exports it as `(type fix)`.

### `ngspice`

Optional batch SPICE simulator (`ngspice -b`) for checking RF matching, amplifier biasing, harmonic filtering, and analog ADC conditioning stages before layout changes.

## Not yet chosen

- **ESP32-C3 firmware toolchain** — `firmware/` has no implementation yet, so no firmware SDK (such as ESP-IDF or PlatformIO/Arduino) is required yet.
