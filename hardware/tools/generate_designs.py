#!/usr/bin/env python3
"""Generate Dogtra 1900S KiCad projects, PCBs, and manufacturing files."""

from __future__ import annotations

import csv
import json
import math
import os
import re
import shutil
import subprocess
import uuid
from collections import defaultdict
from pathlib import Path

import pcbnew

ROOT = Path("/agent/repos/dogtra1900s/hardware")
LIB = ROOT / "lib"


def kicad_library_dir(var_name: str, fallback: str) -> Path:
    value = os.environ.get(var_name)
    if value:
        return Path(value)
    return Path(fallback)


SYM_DIR = kicad_library_dir("KICAD10_SYMBOL_DIR", "/usr/share/kicad/symbols")
FP_DIR = kicad_library_dir("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
KICAD_CLI = "kicad-cli"

POWER_NETS = {"GND", "+3V3", "+3V3_RF", "+3V3_A", "+5V", "+3V3_HDR", "+3V3_LDO"}
ANALOG_NETS = {
    "ADC_AUDIO", "ADC_ENV", "ADC_SPARE", "ADC_Q", "AUDIO_RAW", "AUDIO_FILT",
    "AUDIO_BIAS", "AUDIO_AC", "ENV_RAW", "ENV_RF", "RX_IN", "RX_ANT", "LO_RX",
    "QUAD", "ANT", "MIX_OUT", "LIM_IN", "+3V3_A", "+3V3_RF",
}

# Same pinout on every variant so one cable fits all three boards.
# Pin 1 is the square pad. The header expects 3.3 V, not 5 V.
HEADER_PINS = {
    "1": "+3V3_HDR",
    "2": "GND",
    "3": "I2C_SDA",
    "4": "I2C_SCL",
    "5": "ADC_AUDIO",
    "6": "ADC_ENV",
    "7": "FSK_SEL",
    "8": "TX_EN",
    "9": "RX_MUTE",
    "10": "ADC_SPARE",
    "11": "ADC_Q",
    "12": "GND",
}
HEADER_LABELS = [
    "3V3",
    "GND",
    "SDA",
    "SCL",
    "AUDIO",
    "ENV",
    "FSK",
    "TXEN",
    "MUTE",
    "SPARE",
    "Q",
    "GND",
]


def uid() -> str:
    return str(uuid.uuid4())


def extract_sexp(text: str, start: int) -> tuple[str, int]:
    depth = 0
    i = start
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start : i + 1], i + 1
        elif ch == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                i += 1
        i += 1
    raise ValueError("unbalanced sexp")


class LibSymbol:
    def __init__(self, lib_id: str, body: str):
        self.lib_id = lib_id
        self.body = body
        self.pins = self._parse_pins(body)
        self.extends = None
        m = re.search(r'\(extends "([^"]+)"\)', body)
        if m:
            self.extends = m.group(1)

    def _parse_pins(self, body: str) -> dict[str, dict]:
        pins = {}
        for m in re.finditer(r"\(pin\s+", body):
            block, _ = extract_sexp(body, m.start())
            at = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\)", block)
            num = re.search(r'\(number\s+"([^"]+)"', block)
            name = re.search(r'\(name\s+"([^"]*)"', block)
            hide = "(hide yes)" in block
            if at and num:
                pins[num.group(1)] = {
                    "x": float(at.group(1)),
                    "y": float(at.group(2)),
                    "rot": float(at.group(3)),
                    "name": name.group(1) if name else "",
                    "hide": hide,
                    "unit_block": block,
                }
        return pins


class SymbolCache:
    def __init__(self):
        self.libs: dict[str, str] = {}
        self.symbols: dict[str, LibSymbol] = {}

    def load_lib(self, libname: str) -> str:
        if libname not in self.libs:
            if libname == "dogtra":
                path = LIB / "dogtra.kicad_sym"
            else:
                path = SYM_DIR / f"{libname}.kicad_sym"
            self.libs[libname] = path.read_text()
        return self.libs[libname]

    def get(self, lib_id: str) -> LibSymbol:
        if lib_id in self.symbols:
            return self.symbols[lib_id]
        libname, name = lib_id.split(":", 1)
        text = self.load_lib(libname)
        needle = f'(symbol "{name}"'
        idx = text.find(needle)
        if idx < 0:
            raise KeyError(lib_id)
        body, _ = extract_sexp(text, idx)
        sym = LibSymbol(lib_id, body)
        if sym.extends:
            parent = self.get(f"{libname}:{sym.extends}")
            # Keep child properties, take pins/graphics from parent by rewriting names.
            rewritten = parent.body.replace(f'(symbol "{sym.extends}"', f'(symbol "{name}"', 1)
            rewritten = rewritten.replace(f'(symbol "{sym.extends}_', f'(symbol "{name}_')
            # Overlay child property values when present.
            for prop in ("Value", "Footprint", "Datasheet", "Description"):
                cm = re.search(rf'\(property "{prop}" "([^"]*)"', body)
                if cm:
                    rewritten = re.sub(
                        rf'\(property "{prop}" "[^"]*"',
                        f'(property "{prop}" "{cm.group(1)}"',
                        rewritten,
                        count=1,
                    )
            sym = LibSymbol(lib_id, rewritten)
        self.symbols[lib_id] = sym
        return sym

    def embed(self, lib_id: str, flatten: bool = True) -> str:
        if not flatten:
            libname, name = lib_id.split(":", 1)
            text = self.load_lib(libname)
            needle = f'(symbol "{name}"'
            idx = text.find(needle)
            if idx < 0:
                raise KeyError(lib_id)
            body, _ = extract_sexp(text, idx)
            body = body.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)
            body = body.replace(f'(symbol "{name}_', f'(symbol "{lib_id}_')
            body = re.sub(r'\(extends "([^"]+)"\)', rf'(extends "{libname}:\1")', body, count=1)
            return body
        sym = self.get(lib_id)
        libname, name = lib_id.split(":", 1)
        body = sym.body
        # Embedded symbols in schematics use Lib:Name as the top-level name.
        body = body.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)
        return body


CACHE = SymbolCache()


class Part:
    def __init__(
        self,
        ref: str,
        lib_id: str,
        value: str,
        footprint: str,
        x: float,
        y: float,
        pins: dict[str, str],
        lcsc: str = "",
        mpn: str = "",
        dnp: bool = False,
        rot: float = 0,
        pcb: tuple[float, float, float] | None = None,
        unit: int = 1,
    ):
        self.ref = ref
        self.lib_id = lib_id
        self.value = value
        self.footprint = footprint
        self.x = x
        self.y = y
        self.pins = pins
        self.lcsc = lcsc
        self.mpn = mpn or value
        self.dnp = dnp
        self.rot = rot
        self.pcb = pcb
        self.unit = unit


def rotate_xy(x: float, y: float, rot: float) -> tuple[float, float]:
    r = math.radians(rot)
    return (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))


def pin_abs(part: Part, pin: str) -> tuple[float, float, float]:
    sym = CACHE.get(part.lib_id)
    p = sym.pins[pin]
    dx, dy = rotate_xy(p["x"], p["y"], part.rot)
    # KiCad schematic Y grows downward in the file, symbol Y grows upward.
    return part.x + dx, part.y - dy, (p["rot"] + part.rot) % 360


def outward(rot: float) -> tuple[float, float]:
    # Pin rotation is the direction from the pin end toward the symbol body.
    # Outward is the opposite direction.
    r = math.radians(rot)
    return -math.cos(r), math.sin(r)


class Schematic:
    def __init__(self, title: str):
        self.title = title
        self.parts: list[Part] = []
        self.ncs: list[tuple[Part, str]] = []
        self.texts: list[tuple[str, float, float]] = []
        self.pwr_i = 1

    def add(self, part: Part) -> Part:
        self.parts.append(part)
        return part

    def nc(self, part: Part, pin: str) -> None:
        self.ncs.append((part, pin))

    def write(self, path: Path) -> None:
        # Spread parts so passive pin stubs cannot touch a neighbour.
        for part in self.parts:
            part.x = round((part.x * 2.0) / 1.27) * 1.27
            part.y = round((part.y * 2.0) / 1.27) * 1.27
        used = []
        seen = set()
        for part in self.parts:
            if part.lib_id not in seen:
                used.append(part.lib_id)
                seen.add(part.lib_id)
        for pwr in ("power:GND", "power:+3V3", "power:+5V", "dogtra:+3V3_RF", "power:PWR_FLAG"):
            if pwr not in seen:
                used.append(pwr)
                seen.add(pwr)

        lines = [
            "(kicad_sch",
            "\t(version 20260306)",
            '\t(generator "eeschema")',
            '\t(generator_version "10.0")',
            f'\t(uuid "{uid()}")',
            '\t(paper "A2")',
            "\t(title_block",
            f'\t\t(title "{self.title}")',
            '\t\t(date "2026-12-23")',
            '\t\t(rev "A")',
            '\t\t(company "dogtra1900s")',
            "\t)",
            "\t(lib_symbols",
        ]
        for lib_id in used:
            embed = CACHE.embed(lib_id)
            for raw in embed.splitlines():
                lines.append("\t\t" + raw)
        lines.append("\t)")

        wires = []
        labels = []
        power_syms = []

        def add_wire(x1, y1, x2, y2):
            wires.append(
                "\n".join(
                    [
                        "\t(wire",
                        f"\t\t(pts (xy {x1:.4f} {y1:.4f}) (xy {x2:.4f} {y2:.4f}))",
                        "\t\t(stroke (width 0) (type default))",
                        f'\t\t(uuid "{uid()}")',
                        "\t)",
                    ]
                )
            )

        def add_label(name, x, y, rot):
            labels.append(
                "\n".join(
                    [
                        f'\t(global_label "{name}"',
                        "\t\t(shape bidirectional)",
                        f"\t\t(at {x:.4f} {y:.4f} {rot:.0f})",
                        "\t\t(fields_autoplaced yes)",
                        "\t\t(effects (font (size 1.27 1.27)) (justify left))",
                        f'\t\t(uuid "{uid()}")',
                        '\t\t(property "Intersheetrefs" "${INTERSHEET_REFS}"',
                        f"\t\t\t(at {x:.4f} {y:.4f} 0)",
                        "\t\t\t(effects (font (size 1.27 1.27)) hide)",
                        "\t\t)",
                        "\t)",
                    ]
                )
            )

        def add_power(net, x, y):
            lib = {
                "GND": "power:GND",
                "+3V3": "power:+3V3",
                "+5V": "power:+5V",
                "+3V3_RF": "dogtra:+3V3_RF",
            }[net]
            ref = f"#PWR{self.pwr_i:03d}"
            self.pwr_i += 1
            # Place power symbol on the pin.
            power_syms.append(
                "\n".join(
                    [
                        "\t(symbol",
                        f'\t\t(lib_id "{lib}")',
                        f"\t\t(at {x:.4f} {y:.4f} 0)",
                        "\t\t(unit 1)",
                        "\t\t(exclude_from_sim no)",
                        "\t\t(in_bom no)",
                        "\t\t(on_board yes)",
                        "\t\t(dnp no)",
                        f'\t\t(uuid "{uid()}")',
                        f'\t\t(property "Reference" "{ref}" (at {x:.4f} {y + 2.54:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                        f'\t\t(property "Value" "{net}" (at {x:.4f} {y - 2.54:.4f} 0) (effects (font (size 1.27 1.27))))',
                        f'\t\t(property "Footprint" "" (at {x:.4f} {y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                        f'\t\t(property "Datasheet" "" (at {x:.4f} {y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                        f'\t\t(pin "1" (uuid "{uid()}"))',
                        "\t\t(instances",
                        '\t\t\t(project ""',
                        f'\t\t\t\t(path "/" (reference "{ref}") (unit 1))',
                        "\t\t\t)",
                        "\t\t)",
                        "\t)",
                    ]
                )
            )

        for part in self.parts:
            pin_uuids = []
            for pin in CACHE.get(part.lib_id).pins:
                pin_uuids.append(f'\t\t(pin "{pin}" (uuid "{uid()}"))')
            dnp = "yes" if part.dnp else "no"
            in_bom = "no" if part.dnp or part.ref.startswith(("TP", "AE", "H")) else "yes"
            lines += [
                "\t(symbol",
                f'\t\t(lib_id "{part.lib_id}")',
                f"\t\t(at {part.x:.4f} {part.y:.4f} {part.rot:.0f})",
                f"\t\t(unit {part.unit})",
                "\t\t(exclude_from_sim no)",
                f"\t\t(in_bom {in_bom})",
                "\t\t(on_board yes)",
                f"\t\t(dnp {dnp})",
                f'\t\t(uuid "{uid()}")',
                f'\t\t(property "Reference" "{part.ref}" (at {part.x:.4f} {part.y - 6.35:.4f} 0) (effects (font (size 1.27 1.27))))',
                f'\t\t(property "Value" "{part.value}" (at {part.x:.4f} {part.y + 6.35:.4f} 0) (effects (font (size 1.27 1.27))))',
                f'\t\t(property "Footprint" "{part.footprint}" (at {part.x:.4f} {part.y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "Datasheet" "" (at {part.x:.4f} {part.y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "LCSC" "{part.lcsc}" (at {part.x:.4f} {part.y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                *pin_uuids,
                "\t\t(instances",
                '\t\t\t(project ""',
                f'\t\t\t\t(path "/" (reference "{part.ref}") (unit {part.unit}))',
                "\t\t\t)",
                "\t\t)",
                "\t)",
            ]

            connected = set()
            for pin, net in part.pins.items():
                if pin not in CACHE.get(part.lib_id).pins:
                    raise KeyError(f"{part.ref} missing pin {pin} on {part.lib_id}")
                x, y, rot = pin_abs(part, pin)
                key = (round(x, 3), round(y, 3), net)
                if key in connected:
                    continue
                connected.add(key)
                ox, oy = outward(rot)
                lx, ly = x + ox * 2.54, y + oy * 2.54
                add_wire(x, y, lx, ly)
                # Global labels for every net, including power. A separate power island
                # carries the power symbols and PWR_FLAGs so stubs cannot short rails.
                label_rot = {0: 180, 90: 270, 180: 0, 270: 90}.get(int(rot) % 360, 0)
                add_label(net, lx, ly, label_rot)

        # Power island: one symbol and one flag per rail, well away from parts.
        for i, net in enumerate(("+5V", "+3V3", "+3V3_RF", "GND")):
            x, y = 25.4, 330.2 + i * 12.7
            add_power(net, x, y)
            add_label(net, x + 7.62, y, 0)
            add_wire(x, y, x + 7.62, y)
            # The header and the ferrite are passive, so every rail needs a flag.
            ref = f"#FLG{i+1:02d}"
            fx = x + 20.32
            lines += [
                "\t(symbol",
                '\t\t(lib_id "power:PWR_FLAG")',
                f"\t\t(at {fx:.4f} {y:.4f} 0)",
                "\t\t(unit 1)",
                "\t\t(exclude_from_sim no)",
                "\t\t(in_bom no)",
                "\t\t(on_board yes)",
                "\t\t(dnp no)",
                f'\t\t(uuid "{uid()}")',
                f'\t\t(property "Reference" "{ref}" (at {fx:.4f} {y - 2.54:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "Value" "PWR_FLAG" (at {fx:.4f} {y + 2.54:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "Footprint" "" (at {fx:.4f} {y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "Datasheet" "" (at {fx:.4f} {y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(pin "1" (uuid "{uid()}"))',
                "\t\t(instances",
                '\t\t\t(project ""',
                f'\t\t\t\t(path "/" (reference "{ref}") (unit 1))',
                "\t\t\t)",
                "\t\t)",
                "\t)",
            ]
            add_wire(x + 7.62, y, fx, y)

        # Passive rails that have no power-output pin still need a flag.
        for i, net in enumerate(("+3V3_HDR", "+3V3_A")):
            x, y = 55.88, 330.2 + i * 12.7
            add_label(net, x, y, 0)
            ref = f"#FLG{i+10:02d}"
            fx = x + 15.24
            lines += [
                "\t(symbol",
                '\t\t(lib_id "power:PWR_FLAG")',
                f"\t\t(at {fx:.4f} {y:.4f} 0)",
                "\t\t(unit 1)",
                "\t\t(exclude_from_sim no)",
                "\t\t(in_bom no)",
                "\t\t(on_board yes)",
                "\t\t(dnp no)",
                f'\t\t(uuid "{uid()}")',
                f'\t\t(property "Reference" "{ref}" (at {fx:.4f} {y - 2.54:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "Value" "PWR_FLAG" (at {fx:.4f} {y + 2.54:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "Footprint" "" (at {fx:.4f} {y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(property "Datasheet" "" (at {fx:.4f} {y:.4f} 0) (effects (font (size 1.27 1.27)) hide))',
                f'\t\t(pin "1" (uuid "{uid()}"))',
                "\t\t(instances",
                '\t\t\t(project ""',
                f'\t\t\t\t(path "/" (reference "{ref}") (unit 1))',
                "\t\t\t)",
                "\t\t)",
                "\t)",
            ]
            add_wire(x, y, fx, y)

        for text, x, y in self.texts:
            lines += [
                f'\t(text "{text}"',
                "\t\t(exclude_from_sim no)",
                f"\t\t(at {x:.4f} {y:.4f} 0)",
                "\t\t(effects (font (size 1.27 1.27)) (justify left bottom))",
                f'\t\t(uuid "{uid()}")',
                "\t)",
            ]

        for part, pin in self.ncs:
            x, y, _ = pin_abs(part, pin)
            lines += [
                "\t(no_connect",
                f"\t\t(at {x:.4f} {y:.4f})",
                f'\t\t(uuid "{uid()}")',
                "\t)",
            ]

        lines.extend(wires)
        lines.extend(labels)
        lines.extend(power_syms)
        lines += [
            "\t(sheet_instances",
            '\t\t(path "/" (page "1"))',
            "\t)",
            ")",
            "",
        ]
        path.write_text("\n".join(lines))


# Common LCSC / footprints
R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
L0603 = "Inductor_SMD:L_0603_1608Metric"
FB0603 = "Inductor_SMD:L_0603_1608Metric"

LCSC_R = {
    "0R": "C21189",
    "10R": "C109318",
    "22R": "C23345",
    "51R": "C23197",
    "100R": "C22775",
    "330R": "C23138",
    "470R": "C23179",
    "1k": "C21190",
    "1.5k": "C22843",
    "2.2k": "C4190",
    "4.7k": "C23162",
    "5.1k": "C23186",
    "10k": "C25804",
    "20k": "C4184",
    "47k": "C25819",
    "51k": "C23197",
    "68k": "C23231",
    "100k": "C25803",
    "470k": "C23178",
}
# Fix 51k - C23197 is 51 ohm. Use a known 51k if needed; 47k is fine as substitute in notes.
LCSC_R["51k"] = "C23206"

LCSC_C = {
    "18pF": "C1647",
    "22pF": "C1653",
    "27pF": "C1656",
    "33pF": "C1663",
    "47pF": "C1671",
    "68pF": "C1790",
    "100pF": "C14858",
    "180pF": "C1732",
    "220pF": "C1604",
    "1nF": "C1588",
    "10nF": "C57112",
    "100nF": "C14663",
    "1uF": "C15849",
    "10uF": "C19702",
    "10uF0805": "C15850",
}


def rpart(ref, value, x, y, a, b, pcb, dnp=False):
    return Part(ref, "Device:R", value, R0603, x, y, {"1": a, "2": b}, LCSC_R.get(value, ""), f"{value} 0603", dnp, pcb=pcb)


def cpart(ref, value, x, y, a, b, pcb, dnp=False, fp=C0603, lcsc=None):
    key = value if value in LCSC_C else value
    return Part(ref, "Device:C", value, fp, x, y, {"1": a, "2": b}, lcsc or LCSC_C.get(key, ""), f"{value} 0603", dnp, pcb=pcb)


def lpart(ref, value, x, y, a, b, pcb, lcsc="", fp=L0603, dnp=False):
    return Part(ref, "Device:L", value, fp, x, y, {"1": a, "2": b}, lcsc, value, dnp, pcb=pcb)


def add_common(sch: Schematic, variant: str) -> None:
    # External ESP32-C3 header, 3.3 V entry, Si5351, T/R, TX mux, antenna.
    sch.texts.append((f"{variant}  |  27.195 MHz Dogtra capture board  |  receive first", 25.4, 12.7))
    sch.texts.append(("J1 expects 3.3 V from the external ESP32-C3 board. Do not feed 5 V.", 25.4, 17.78))

    sch.add(
        Part(
            "J1",
            "Connector_Generic:Conn_01x12",
            "ESP32-C3 3V3",
            "Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Vertical",
            40.64,
            71.12,
            dict(HEADER_PINS),
            "C7501268",
            "ZX-PZ2.54-1-12PZZ",
            pcb=(8.0, 30.0, 0),
        )
    )
    # Default supply is header 3.3 V through JP1 pads 1-2, which are bridged.
    # J3 is a separate 5 V input. It is not header pin 1. JP1 pad 3 selects the LDO.
    sch.add(
        Part(
            "J3",
            "Connector_Generic:Conn_01x02",
            "5V IN",
            "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
            40.64,
            300.0,
            {"1": "+5V", "2": "GND"},
            "C27985187",
            "HC-PZ254-11.5L-1x2PZ",
            pcb=(8.0, 68.0, 0),
        )
    )
    sch.add(cpart("C1", "10uF0805", 71.12, 300.0, "+5V", "GND", (16.0, 64.0, 0), fp=C0805, lcsc="C15850"))
    sch.add(cpart("C2", "100nF", 91.44, 300.0, "+5V", "GND", (20.0, 64.0, 0)))
    sch.add(
        Part(
            "U3",
            "Regulator_Linear:ME6211C33M5",
            "ME6211C33M5G-N",
            "Package_TO_SOT_SMD:SOT-23-5",
            116.84,
            300.0,
            {"1": "+5V", "2": "GND", "3": "+5V", "5": "+3V3_LDO"},
            "C82942",
            "ME6211C33M5G-N",
            pcb=(20.0, 70.0, 0),
        )
    )
    sch.nc(sch.parts[-1], "4")
    sch.add(cpart("C3", "1uF", 142.24, 300.0, "+5V", "GND", (16.0, 74.0, 0)))
    sch.add(cpart("C8", "10uF", 162.56, 300.0, "+3V3_LDO", "GND", (26.0, 74.0, 0)))
    sch.add(
        Part(
            "JP1",
            "Jumper:SolderJumper_3_Bridged12",
            "3V3 SEL",
            "Jumper:SolderJumper-3_P1.3mm_Bridged12_Pad1.0x1.5mm",
            187.96,
            300.0,
            {"1": "+3V3_HDR", "2": "+3V3", "3": "+3V3_LDO"},
            pcb=(30.0, 68.0, 0),
        )
    )
    sch.add(cpart("C4", "10uF", 71.12, 40.64, "+3V3", "GND", (16.0, 28.0, 0)))
    sch.add(cpart("C5", "100nF", 71.12, 50.8, "+3V3", "GND", (16.0, 32.0, 0)))
    sch.add(
        Part(
            "FB2",
            "Device:FerriteBead",
            "600R@100MHz",
            FB0603,
            213.36,
            300.0,
            {"1": "+3V3", "2": "+3V3_A"},
            "C1002",
            "GZ1608D601TF",
            pcb=(36.0, 64.0, 0),
        )
    )
    sch.add(cpart("C9", "10uF", 279.4, 340.36, "+3V3_A", "GND", (42.0, 64.0, 0)))
    sch.add(cpart("C10", "100nF", 304.8, 340.36, "+3V3_A", "GND", (42.0, 68.0, 0)))
    sch.add(
        Part(
            "FB1",
            "Device:FerriteBead",
            "600R@100MHz",
            FB0603,
            96.52,
            45.72,
            {"1": "+3V3", "2": "+3V3_RF"},
            "C1002",
            "GZ1608D601TF",
            pcb=(22.0, 28.0, 0),
        )
    )
    sch.add(cpart("C6", "10uF", 116.84, 40.64, "+3V3_RF", "GND", (28.0, 28.0, 0)))
    sch.add(cpart("C7", "100nF", 116.84, 50.8, "+3V3_RF", "GND", (28.0, 32.0, 0)))
    sch.add(rpart("R5", "10k", 71.12, 91.44, "+3V3", "FSK_SEL", (16.0, 40.0, 0)))
    sch.add(rpart("R6", "10k", 71.12, 101.6, "TX_EN", "GND", (16.0, 44.0, 0)))
    sch.add(rpart("R7", "4.7k", 91.44, 91.44, "+3V3", "I2C_SDA", (22.0, 40.0, 0)))
    sch.add(rpart("R8", "4.7k", 91.44, 101.6, "+3V3", "I2C_SCL", (22.0, 44.0, 0)))
    sch.add(
        Part(
            "D1",
            "Device:LED",
            "LED",
            "LED_SMD:LED_0603_1608Metric",
            111.76,
            91.44,
            {"1": "GND", "2": "LED_A"},
            "C2286",
            "KT-0603R",
            pcb=(16.0, 52.0, 0),
        )
    )
    sch.add(rpart("R9", "1k", 132.08, 91.44, "+3V3", "LED_A", (22.0, 52.0, 0)))

    sch.add(
        Part(
            "U2",
            "Oscillator:Si5351A-B-GT",
            "SI5351A-B-GTR",
            "Package_SO:MSOP-10_3x3mm_P0.5mm",
            162.56,
            111.76,
            {
                "1": "+3V3_RF",
                "2": "XTAL_A",
                "3": "XTAL_B",
                "4": "I2C_SCL",
                "5": "I2C_SDA",
                "6": "TX_TONE1",
                "7": "+3V3_RF",
                "8": "GND",
                "9": "TX_TONE0",
                "10": "LO_RX",
            },
            "C504891",
            "SI5351A-B-GTR",
            pcb=(52.0, 22.0, 0),
        )
    )
    sch.add(cpart("C11", "100nF", 142.24, 96.52, "+3V3_RF", "GND", (52.0, 16.0, 0)))
    sch.add(cpart("C12", "100nF", 142.24, 127.0, "+3V3_RF", "GND", (56.0, 16.0, 0)))
    sch.add(
        Part(
            "Y1",
            "Device:Crystal_GND24",
            "25MHz",
            "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
            193.04,
            111.76,
            {"1": "XTAL_A", "2": "GND", "3": "XTAL_B", "4": "GND"},
            "C70582",
            "X322525MMB4SI",
            pcb=(52.0, 30.0, 0),
        )
    )
    sch.add(cpart("C13", "18pF", 213.36, 106.68, "XTAL_A", "GND", (48.0, 30.0, 90)))
    sch.add(cpart("C14", "18pF", 213.36, 116.84, "XTAL_B", "GND", (56.0, 30.0, 90)))

    # TX tone mux and enable. Default stuffing is Si5351 direct, buffer DNP.
    sch.add(
        Part(
            "U5",
            "dogtra:SW3157",
            "SN74LVC1G3157",
            "Package_TO_SOT_SMD:SOT-23-6",
            193.04,
            142.24,
            {"1": "TX_TONE1", "2": "GND", "3": "TX_TONE0", "4": "TX_RAW", "5": "+3V3", "6": "FSK_SEL"},
            "C10426",
            "SN74LVC1G3157DBVR",
            pcb=(64.0, 22.0, 0),
        )
    )
    sch.add(cpart("C15", "100nF", 233.68, 142.24, "+3V3", "GND", (64.0, 16.0, 0)))
    sch.add(rpart("R10", "22R", 193.04, 157.48, "TX_RAW", "TX_DRV", (70.0, 22.0, 0)))
    sch.add(
        Part(
            "U6",
            "dogtra:SW3157",
            "SN74LVC1G3157",
            "Package_TO_SOT_SMD:SOT-23-6",
            213.36,
            157.48,
            {"1": "TX_DRV", "2": "GND", "3": "GND", "4": "TX_SW", "5": "+3V3", "6": "TX_EN"},
            "C10426",
            "SN74LVC1G3157DBVR",
            pcb=(70.0, 28.0, 0),
        )
    )
    sch.add(cpart("C16", "100nF", 254.0, 157.48, "+3V3", "GND", (70.0, 34.0, 0)))
    # Default TX path bypasses the amplifier. Remove R31 and fit U9 to use the amplifier.
    sch.add(rpart("R31", "0R", 274.32, 157.48, "TX_SW", "TX_RF", (100.0, 22.0, 0)))
    sch.add(cpart("C38", "1nF", 294.64, 157.48, "TX_SW", "PA_IN", (100.0, 16.0, 0), dnp=True))
    sch.add(
        Part(
            "U9",
            "dogtra:GALI21",
            "GALI-21+",
            "Package_TO_SOT_SMD:SOT-89-3",
            314.96,
            157.48,
            {"1": "PA_IN", "2": "GND", "3": "PA_OUT"},
            "C3193259",
            "GALI-21+",
            dnp=True,
            pcb=(108.0, 16.0, 0),
        )
    )
    sch.add(rpart("R32", "10R", 335.28, 157.48, "+3V3_RF", "PA_BIAS", (114.0, 16.0, 0), dnp=True))
    sch.add(lpart("L3", "1uH", 355.6, 157.48, "PA_BIAS", "PA_OUT", (120.0, 16.0, 0), lcsc="C395005", dnp=True))
    sch.add(cpart("C39", "1nF", 375.92, 157.48, "PA_OUT", "TX_RF", (126.0, 16.0, 0), dnp=True))
    sch.add(cpart("C40", "100nF", 396.24, 157.48, "PA_BIAS", "GND", (114.0, 12.0, 0), dnp=True))

    # Antenna T/R: RX default, TX selected by TX_EN. Series resistors keep TX out of RX.
    sch.add(
        Part(
            "U7",
            "dogtra:SW3157",
            "SN74LVC1G3157",
            "Package_TO_SOT_SMD:SOT-23-6",
            254.0,
            50.8,
            {"1": "TX_RF", "2": "GND", "3": "RX_ANT", "4": "ANT", "5": "+3V3_RF", "6": "TX_EN"},
            "C10426",
            "SN74LVC1G3157DBVR",
            pcb=(78.0, 28.0, 0),
        )
    )
    sch.add(cpart("C17", "100nF", 254.0, 66.04, "+3V3_RF", "GND", (78.0, 34.0, 0)))
    sch.add(rpart("R11", "100R", 274.32, 66.04, "RX_ANT", "RX_IN", (84.0, 28.0, 0)))
    sch.add(
        Part(
            "AE1",
            "dogtra:ANT_LOOP",
            "printed loop",
            "dogtra:ANT_LOOP_27MHz",
            294.64,
            50.8,
            {"1": "ANT", "2": "ANT"},
            pcb=(100.0, 36.0, 0),
        )
    )
    sch.add(cpart("C18", "47pF", 314.96, 45.72, "ANT", "GND", (118.0, 28.0, 0)))
    sch.add(cpart("C19", "27pF", 314.96, 55.88, "ANT", "GND", (122.0, 28.0, 0), dnp=True))
    sch.add(cpart("C36", "100pF", 335.28, 45.72, "ANT", "GND", (118.0, 32.0, 0), dnp=True))
    sch.add(cpart("C37", "220pF", 355.6, 45.72, "ANT", "GND", (122.0, 32.0, 0), dnp=True))
    sch.add(
        Part(
            "CV1",
            "Device:C_Trim",
            "7-50pF",
            "Capacitor_SMD:C_Trimmer_Murata_TZB4-A",
            375.92,
            45.72,
            {"1": "ANT", "2": "GND"},
            "C125363",
            "TZB4R500AB10R00",
            pcb=(126.0, 28.0, 0),
        )
    )
    # Printed tuning sections. Default open. Bridge a jumper to add that section.
    sch.add(Part("JP2", "Jumper:SolderJumper_2_Open", "TUNE1", "Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", 396.24, 45.72, {"1": "ANT", "2": "TUNE_A"}, pcb=(118.0, 8.0, 0)))
    sch.add(Part("JP3", "Jumper:SolderJumper_2_Open", "TUNE2", "Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", 416.56, 45.72, {"1": "TUNE_A", "2": "TUNE_B"}, pcb=(128.0, 8.0, 0)))
    sch.add(Part("JP4", "Jumper:SolderJumper_2_Open", "TUNE3", "Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", 436.88, 45.72, {"1": "TUNE_B", "2": "TUNE_C"}, pcb=(138.0, 8.0, 0)))
    sch.add(Part("TP10", "dogtra:TESTPAD", "TUNE", "dogtra:TESTPAD_1.5mm", 457.2, 45.72, {"1": "TUNE_C"}, pcb=(100.0, 12.0, 0)))
    sch.add(
        Part(
            "J2",
            "dogtra:TESTPAD",
            "WIRE_ANT",
            "dogtra:WIRE_PAD",
            314.96,
            66.04,
            {"1": "ANT"},
            pcb=(116.0, 22.0, 0),
        )
    )
    sch.add(lpart("L1", "1uH", 294.64, 66.04, "ANT", "GND", (90.0, 22.0, 0), lcsc="C395005", dnp=True))

    # Debug pads
    pads = [
        ("TP1", "3V3", "+3V3", (8.0, 62.0, 0)),
        ("TP2", "GND", "GND", (12.0, 62.0, 0)),
        ("TP3", "SDA", "I2C_SDA", (16.0, 62.0, 0)),
        ("TP4", "SCL", "I2C_SCL", (20.0, 62.0, 0)),
        ("TP5", "AUDIO", "ADC_AUDIO", (24.0, 62.0, 0)),
        ("TP6", "ENV", "ADC_ENV", (28.0, 62.0, 0)),
        ("TP7", "TXEN", "TX_EN", (32.0, 90.0, 0)),
        ("TP8", "FSK", "FSK_SEL", (38.0, 90.0, 0)),
        ("TP9", "MUTE", "RX_MUTE", (44.0, 90.0, 0)),
    ]
    x = 40.64
    for ref, val, net, pcb in pads:
        sch.add(Part(ref, "dogtra:TESTPAD", val, "dogtra:TESTPAD_1.5mm", x, 172.72, {"1": net}, pcb=pcb))
        x += 12.7

    # Mounting holes as mechanical parts on PCB only; add as test? Skip schematic, add on PCB.


def add_mc3361_if(sch: Schematic, if_khz: int) -> None:
    """Shared MC3361 receiver. if_khz is 455 or 10700."""
    sch.add(
        Part(
            "U4",
            "dogtra:MC3361",
            "MC3361BPG-S16-R",
            "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
            162.56,
            203.2,
            {
                "1": "LO_RX",
                "2": "MC_OSC2",
                "3": "MIX_OUT",
                "4": "+3V3_RF",
                "5": "LIM_IN",
                "6": "MC_DEC1",
                "7": "MC_DEC2",
                "8": "QUAD",
                "9": "AUDIO_RAW",
                "10": "FILT_IN",
                "11": "FILT_OUT",
                "12": "SQUELCH",
                "13": "SCAN",
                "14": "MUTE",
                "15": "GND",
                "16": "RX_IN",
            },
            "C7302",
            "MC3361BPG-S16-R",
            pcb=(88.0, 42.0, 0),
        )
    )
    # Pin 13 is scan control, a squelch-state output. It is not RSSI, and its
    # high level is about 0.5 V below the supply, so it is left unconnected.
    sch.nc(sch.parts[-1], "13")
    sch.add(cpart("C20", "100nF", 132.08, 187.96, "+3V3_RF", "GND", (82.0, 42.0, 0)))
    sch.add(cpart("C21", "100nF", 132.08, 198.12, "MC_DEC1", "GND", (82.0, 46.0, 0)))
    sch.add(cpart("C22", "100nF", 132.08, 208.28, "MC_DEC2", "GND", (82.0, 50.0, 0)))
    sch.add(cpart("C23", "100nF", 132.08, 218.44, "MC_OSC2", "GND", (94.0, 36.0, 0)))
    sch.add(rpart("R12", "330R", 193.04, 187.96, "RX_IN", "GND", (80.0, 36.0, 0)))
    sch.add(cpart("C24", "68pF", 193.04, 198.12, "RX_IN", "GND", (80.0, 40.0, 0)))

    if if_khz == 455:
        sch.add(
            Part(
                "FL1",
                "dogtra:CF_LTC3",
                "HCCF2-455 17.5kHz",
                "dogtra:CF_LTC455U_3P",
                223.52,
                198.12,
                {"1": "MIX_OUT", "2": "LIM_IN", "3": "GND"},
                "C55862935",
                "HCCF2-455.000-LTCAUL",
                pcb=(88.0, 54.0, 0),
            )
        )
        sch.add(rpart("R13", "1.5k", 243.84, 187.96, "MIX_OUT", "GND", (82.0, 54.0, 0)))
        sch.add(rpart("R14", "1.5k", 243.84, 208.28, "LIM_IN", "GND", (94.0, 54.0, 0)))
        # Bypass if the 17.5 kHz filter is too narrow.
        sch.add(rpart("R15", "0R", 264.16, 198.12, "MIX_OUT", "LIM_IN", (88.0, 60.0, 0), dnp=True))
        # Quadrature LC, wider than the 4 kHz ceramic discriminator.
        sch.add(lpart("L2", "680uH", 223.52, 223.52, "QUAD", "+3V3_RF", (100.0, 46.0, 0), lcsc="C724310", fp="dogtra:L_4.5x4.0mm"))
        sch.add(cpart("C25", "180pF", 243.84, 223.52, "QUAD", "GND", (100.0, 50.0, 0)))
        sch.add(cpart("C26", "100pF", 264.16, 223.52, "QUAD", "GND", (104.0, 50.0, 0), dnp=True))
        sch.add(
            Part(
                "FL3",
                "dogtra:CF_3P",
                "CDBC455 DNP",
                "dogtra:CF_SMD_3P_6.2x6.0mm",
                284.48,
                223.52,
                {"1": "QUAD", "2": "GND", "3": "DISC_OUT"},
                "C19186009",
                "HCCD1-455.000-CDBC28L",
                dnp=True,
                pcb=(108.0, 50.0, 0),
            )
        )
        # Pin 3 is the discriminator audio output on the CDBC-style part. Leave the jumper open
        # unless FL3 is fitted and that output is the one wanted on the audio path.
        sch.add(Part("JP5", "Jumper:SolderJumper_2_Open", "DISC", "Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", 304.8, 223.52, {"1": "DISC_OUT", "2": "AUDIO_RAW"}, pcb=(108.0, 44.0, 0)))
    else:
        sch.add(
            Part(
                "FL1",
                "dogtra:CF_3P",
                "HCCF3-10.7 180kHz",
                "dogtra:CF_SMD_3P_7.0x3.0mm",
                223.52,
                198.12,
                {"1": "MIX_OUT", "2": "GND", "3": "LIM_IN"},
                "C19191232",
                "HCCF3-10.700-LTCVS3L",
                pcb=(88.0, 54.0, 0),
            )
        )
        sch.add(rpart("R13", "330R", 243.84, 187.96, "MIX_OUT", "GND", (82.0, 54.0, 0)))
        sch.add(rpart("R14", "330R", 243.84, 208.28, "LIM_IN", "GND", (94.0, 54.0, 0)))
        sch.add(rpart("R15", "0R", 264.16, 198.12, "MIX_OUT", "LIM_IN", (88.0, 60.0, 0), dnp=True))
        sch.add(
            Part(
                "FL2",
                "dogtra:CF_3P",
                "10.7MHz 280kHz DNP",
                "dogtra:CF_SMD_3P_7.0x3.0mm",
                284.48,
                198.12,
                {"1": "MIX_OUT", "2": "GND", "3": "LIM_IN"},
                "C42392418",
                "HCCF3-10.700-F280IL03A5L",
                dnp=True,
                pcb=(98.0, 54.0, 0),
            )
        )
        sch.add(lpart("L2", "4.7uH", 223.52, 223.52, "QUAD", "+3V3_RF", (100.0, 46.0, 0), lcsc="C2921054"))
        sch.add(cpart("C25", "47pF", 243.84, 223.52, "QUAD", "GND", (100.0, 50.0, 0)))
        sch.add(cpart("C26", "33pF", 264.16, 223.52, "QUAD", "GND", (104.0, 50.0, 0), dnp=True))

    # Filter amp is the MC3361 audio low-pass: pin 9 -> pin 10, output on pin 11.
    sch.add(cpart("C33", "1nF", 193.04, 233.68, "AUDIO_RAW", "FILT_IN", (94.0, 54.0, 0)))
    sch.add(rpart("R24", "68k", 213.36, 233.68, "FILT_OUT", "FILT_IN", (94.0, 58.0, 90)))
    sch.add(rpart("R25", "0R", 233.68, 233.68, "FILT_OUT", "AUDIO_FILT", (102.0, 54.0, 0)))
    # Default audio tap is the filtered discriminator output. R25 is populated.
    sch.add(cpart("C27", "100nF", 254.0, 233.68, "AUDIO_FILT", "AUDIO_AC", (94.0, 42.0, 0)))
    sch.add(rpart("R16", "10k", 274.32, 233.68, "AUDIO_AC", "AUDIO_BIAS", (94.0, 46.0, 0)))
    # Bias at 1.10 V so a 1.4 Vpp discriminator swing stays inside the 0 to 2.5 V ADC range.
    sch.add(rpart("R17", "20k", 294.64, 233.68, "+3V3_A", "AUDIO_BIAS", (94.0, 50.0, 0)))
    sch.add(rpart("R18", "10k", 314.96, 233.68, "AUDIO_BIAS", "GND", (98.0, 42.0, 0)))
    sch.add(cpart("C28", "10nF", 335.28, 233.68, "AUDIO_BIAS", "GND", (98.0, 46.0, 0)))
    sch.add(
        Part(
            "U8",
            "Amplifier_Operational:MCP6001-OT",
            "MCP6001T-I/OT",
            "Package_TO_SOT_SMD:SOT-23-5",
            304.8,
            203.2,
            {"1": "ADC_AUDIO", "2": "GND", "3": "AUDIO_BIAS", "4": "ADC_AUDIO", "5": "+3V3_A"},
            "C116490",
            "MCP6001T-I/OT",
            pcb=(108.0, 42.0, 0),
        )
    )
    sch.add(cpart("C29", "100nF", 325.12, 198.12, "+3V3_A", "GND", (108.0, 36.0, 0)))
    sch.add(rpart("R21", "100k", 274.32, 248.92, "SQUELCH", "GND", (112.0, 42.0, 0)))
    sch.add(rpart("R22", "10k", 294.64, 248.92, "RX_MUTE", "MUTE", (112.0, 38.0, 0)))
    # Spare ADC is the raw pin-9 audio, AC-coupled and biased to 1.10 V.
    sch.add(cpart("C32", "100nF", 314.96, 248.92, "AUDIO_RAW", "SPARE_AC", (116.0, 42.0, 0)))
    sch.add(rpart("R23", "10k", 335.28, 248.92, "SPARE_AC", "ADC_SPARE", (116.0, 46.0, 0)))
    sch.add(rpart("R28", "20k", 193.04, 264.16, "+3V3_A", "ADC_SPARE", (70.0, 86.0, 0)))
    sch.add(rpart("R29", "10k", 213.36, 264.16, "ADC_SPARE", "GND", (76.0, 86.0, 0)))
    sch.add(cpart("C35", "10nF", 233.68, 264.16, "ADC_SPARE", "GND", (82.0, 86.0, 0)))
    # Default envelope tap is LIM_IN, after mixer gain and the IF filter.
    # R33 is the fallback that taps RX_IN instead. Leave it open unless the IF tap is wrong.
    add_envelope_path(sch, "LIM_IN", "RX_IN")
    # Q ADC unused on the superhet variants; bias to 1.10 V so the pin is not floating.
    sch.add(rpart("R26", "20k", 254.0, 320.04, "+3V3_A", "ADC_Q", (100.0, 86.0, 0)))
    sch.add(rpart("R27", "10k", 274.32, 320.04, "ADC_Q", "GND", (106.0, 86.0, 0)))


def add_envelope_path(sch: Schematic, primary: str, fallback: str | None) -> None:
    """Amplify the chosen RF/IF tap, detect the envelope, and keep the ADC pin in range."""
    sch.add(cpart("C34", "1nF", 193.04, 360.68, primary, "ENV_SRC", (88.0, 88.0, 0)))
    if fallback:
        sch.add(rpart("R33", "0R", 213.36, 360.68, fallback, "ENV_SRC", (94.0, 88.0, 0), dnp=True))
    sch.add(cpart("C41", "1nF", 233.68, 360.68, "ENV_SRC", "LNA_IN", (100.0, 88.0, 0)))
    sch.add(
        Part(
            "U10",
            "dogtra:GALI21",
            "GALI-21+",
            "Package_TO_SOT_SMD:SOT-89-3",
            254.0,
            360.68,
            {"1": "LNA_IN", "2": "GND", "3": "LNA_OUT"},
            "C3193259",
            "GALI-21+",
            pcb=(108.0, 88.0, 0),
        )
    )
    sch.add(rpart("R34", "10R", 274.32, 360.68, "+3V3_RF", "LNA_BIAS", (116.0, 88.0, 0)))
    sch.add(lpart("L4", "1uH", 294.64, 360.68, "LNA_BIAS", "LNA_OUT", (122.0, 88.0, 0), lcsc="C395005"))
    sch.add(cpart("C42", "1nF", 314.96, 360.68, "LNA_OUT", "ENV_RF", (128.0, 88.0, 0)))
    sch.add(rpart("R35", "0R", 335.28, 360.68, "ENV_SRC", "ENV_RF", (134.0, 88.0, 0), dnp=True))
    sch.add(
        Part(
            "D3",
            "Diode:BAT54S",
            "BAT54S",
            "Package_TO_SOT_SMD:SOT-23",
            193.04,
            381.0,
            {"1": "ENV_RF", "2": "ENV_RAW", "3": "ENV_RAW"},
            "C47546",
            "BAT54S,215",
            pcb=(88.0, 94.0, 0),
        )
    )
    sch.add(cpart("C30", "1nF", 213.36, 381.0, "ENV_RAW", "GND", (94.0, 94.0, 0)))
    sch.add(rpart("R19", "47k", 233.68, 381.0, "ENV_RAW", "GND", (100.0, 94.0, 0)))
    # DC gain of about 3.3, then a divider, keeps a strong envelope inside 2.5 V.
    sch.add(
        Part(
            "U11",
            "Amplifier_Operational:MCP6001-OT",
            "MCP6001T-I/OT",
            "Package_TO_SOT_SMD:SOT-23-5",
            254.0,
            381.0,
            {"1": "ENV_AMP", "2": "GND", "3": "ENV_RAW", "4": "ENV_FB", "5": "+3V3_A"},
            "C116490",
            "MCP6001T-I/OT",
            pcb=(108.0, 94.0, 0),
        )
    )
    sch.add(rpart("R36", "20k", 274.32, 381.0, "ENV_AMP", "ENV_FB", (116.0, 94.0, 0)))
    sch.add(rpart("R37", "10k", 294.64, 381.0, "ENV_FB", "GND", (122.0, 94.0, 0)))
    sch.add(rpart("R20", "10k", 314.96, 381.0, "ENV_AMP", "ADC_ENV", (128.0, 94.0, 0)))
    sch.add(rpart("R30", "20k", 335.28, 381.0, "ADC_ENV", "GND", (134.0, 94.0, 0)))
    sch.add(cpart("C31", "10nF", 355.6, 381.0, "ADC_ENV", "GND", (140.0, 94.0, 0)))
    sch.add(cpart("C43", "100nF", 375.92, 381.0, "+3V3_A", "GND", (116.0, 90.0, 0)))


def add_direct_conversion(sch: Schematic) -> None:
    # Product detector + envelope detector. No MC3361, no ceramic IF guess.
    sch.add(cpart("C20", "47pF", 132.08, 198.12, "RX_IN", "GND", (86.0, 42.0, 0)))
    sch.add(lpart("L2", "1uH", 152.4, 198.12, "RX_IN", "GND", (86.0, 46.0, 0), lcsc="C395005"))
    sch.add(cpart("C21", "1nF", 172.72, 198.12, "RX_IN", "MIX_RF", (90.0, 42.0, 0)))
    sch.add(rpart("R12", "1k", 193.04, 187.96, "LO_RX", "MIX_LO", (90.0, 46.0, 0)))
    # Sum RF and LO into the detector anode. BAT54S: pin 1 anode, pin 3 cathode.
    sch.add(rpart("R22", "1k", 213.36, 187.96, "MIX_RF", "MIX_SUM", (84.0, 46.0, 0)))
    sch.add(rpart("R23", "1k", 233.68, 187.96, "MIX_LO", "MIX_SUM", (90.0, 50.0, 0)))
    sch.add(
        Part(
            "D2",
            "Diode:BAT54S",
            "BAT54S",
            "Package_TO_SOT_SMD:SOT-23",
            254.0,
            198.12,
            {"1": "MIX_SUM", "2": "AUDIO_RAW", "3": "AUDIO_RAW"},
            "C47546",
            "BAT54S,215",
            pcb=(96.0, 42.0, 0),
        )
    )

    sch.add(cpart("C22", "1nF", 274.32, 198.12, "AUDIO_RAW", "GND", (96.0, 48.0, 0)))
    sch.add(rpart("R13", "10k", 294.64, 198.12, "AUDIO_RAW", "GND", (100.0, 42.0, 0)))
    sch.add(cpart("C23", "100nF", 314.96, 198.12, "AUDIO_RAW", "AUDIO_AC", (100.0, 46.0, 0)))
    sch.add(rpart("R24", "10k", 335.28, 198.12, "AUDIO_AC", "AUDIO_BIAS", (104.0, 46.0, 0)))
    # 1.10 V bias and the series resistor keep the detector swing inside 0 to 2.5 V.
    sch.add(rpart("R14", "20k", 193.04, 213.36, "+3V3_A", "AUDIO_BIAS", (100.0, 50.0, 0)))
    sch.add(rpart("R15", "10k", 213.36, 213.36, "AUDIO_BIAS", "GND", (104.0, 42.0, 0)))
    sch.add(
        Part(
            "U8",
            "Amplifier_Operational:MCP6001-OT",
            "MCP6001T-I/OT",
            "Package_TO_SOT_SMD:SOT-23-5",
            325.12,
            198.12,
            {"1": "ADC_AUDIO", "2": "GND", "3": "AUDIO_BIAS", "4": "ADC_AUDIO", "5": "+3V3_A"},
            "C116490",
            "MCP6001T-I/OT",
            pcb=(108.0, 42.0, 0),
        )
    )
    sch.add(cpart("C24", "100nF", 345.44, 193.04, "+3V3_A", "GND", (108.0, 36.0, 0)))

    # C has no IF gain, so the envelope path amplifies RX_IN before the detector.
    add_envelope_path(sch, "RX_IN", None)
    sch.add(cpart("C27", "100nF", 335.28, 223.52, "AUDIO_RAW", "SPARE_AC", (116.0, 46.0, 0)))
    sch.add(rpart("R18", "10k", 193.04, 243.84, "SPARE_AC", "ADC_SPARE", (116.0, 50.0, 0)))
    sch.add(rpart("R26", "20k", 213.36, 243.84, "+3V3_A", "ADC_SPARE", (116.0, 58.0, 0)))
    sch.add(rpart("R27", "10k", 233.68, 243.84, "ADC_SPARE", "GND", (122.0, 58.0, 0)))
    # Q channel unused on this variant; bias to 1.10 V so the ADC pin is not floating.
    sch.add(rpart("R38", "20k", 254.0, 243.84, "+3V3_A", "ADC_Q", (108.0, 74.0, 0)))
    sch.add(rpart("R39", "10k", 274.32, 243.84, "ADC_Q", "GND", (108.0, 78.0, 0)))
    sch.add(rpart("R21", "10k", 294.64, 243.84, "RX_MUTE", "GND", (90.0, 52.0, 0)))


def build_schematic(variant: str) -> Schematic:
    titles = {
        "a455": "dogtra-rx-a455 superhet 455 kHz",
        "b107": "dogtra-rx-b107 superhet 10.7 MHz",
        "cdc": "dogtra-rx-cdc direct conversion",
    }
    sch = Schematic(titles[variant])
    add_common(sch, variant)
    if variant == "a455":
        add_mc3361_if(sch, 455)
    elif variant == "b107":
        add_mc3361_if(sch, 10700)
    else:
        add_direct_conversion(sch)
    return sch


def write_project(dirpath: Path, name: str) -> None:
    pro = {
        "board": {"design_settings": {"defaults": {}, "rules": {}}},
        "meta": {"filename": f"{name}.kicad_pro", "version": 1},
        "sheets": [["", ""]],
        "text_variables": {},
    }
    (dirpath / f"{name}.kicad_pro").write_text(json.dumps(pro, indent=2))
    # Local library tables
    libs = [
        "power", "Device", "Connector", "Connector_Generic", "Jumper", "Switch", "Regulator_Linear", "RF_Module",
        "Oscillator", "74xGxx", "Amplifier_Operational", "Diode", "RF_Amplifier",
    ]
    rows = ['(sym_lib_table', '  (lib (name "dogtra")(type "KiCad")(uri "${KIPRJMOD}/../lib/dogtra.kicad_sym")(options "")(descr "Dogtra custom"))']
    for lib in libs:
        rows.append(f'  (lib (name "{lib}")(type "KiCad")(uri "${{KICAD10_SYMBOL_DIR}}/{lib}.kicad_sym")(options "")(descr ""))')
    rows.append(')')
    (dirpath / "sym-lib-table").write_text("\n".join(rows) + "\n")
    (dirpath / "fp-lib-table").write_text(
        '(fp_lib_table\n  (lib (name "dogtra")(type "KiCad")(uri "${KIPRJMOD}/../lib/dogtra.pretty")(options "")(descr "Dogtra custom"))\n)\n'
    )


def load_fp(fp_id: str):
    lib, name = fp_id.split(":", 1)
    if lib == "dogtra":
        path = LIB / "dogtra.pretty"
    else:
        path = FP_DIR / f"{lib}.pretty"
    fp = pcbnew.FootprintLoad(str(path), name)
    if fp is None:
        raise RuntimeError(f"footprint not found: {fp_id}")
    return fp


def layout_for(title: str) -> dict[str, tuple[float, float, float]]:
    """Explicit placement on a 75 x 100 mm board, millimetres."""
    common = {
        "J1": (5.0, 12.0, 0),
        "J3": (5.0, 46.0, 0),
        "C1": (12.0, 46.0, 0),
        "C2": (17.0, 46.0, 0),
        "U3": (14.0, 52.0, 0),
        "C3": (12.0, 56.0, 0),
        "C8": (20.0, 56.0, 0),
        "JP1": (26.0, 50.0, 0),
        "FB2": (26.0, 56.0, 0),
        "C9": (36.0, 52.0, 0),
        "C10": (32.0, 52.0, 0),
        "C4": (16.0, 14.0, 0),
        "C5": (16.0, 18.0, 0),
        "FB1": (21.0, 14.0, 0),
        "C6": (26.0, 14.0, 0),
        "C7": (26.0, 18.0, 0),
        "R5": (16.0, 24.0, 0),
        "R6": (16.0, 28.0, 0),
        "R7": (21.0, 24.0, 0),
        "R8": (21.0, 28.0, 0),
        "D1": (16.0, 34.0, 0),
        "R9": (21.0, 34.0, 0),
        "U2": (40.0, 22.0, 0),
        "C11": (34.0, 16.0, 0),
        "C12": (46.0, 16.0, 0),
        "Y1": (40.0, 30.0, 0),
        "C13": (34.0, 30.0, 90),
        "C14": (46.0, 30.0, 90),
        "U5": (56.0, 20.0, 0),
        "C15": (56.0, 14.0, 0),
        "R10": (62.0, 20.0, 0),
        "U6": (68.0, 20.0, 0),
        "C16": (68.0, 14.0, 0),
        "U7": (58.0, 30.0, 0),
        "C17": (58.0, 36.0, 0),
        "R11": (64.0, 30.0, 0),
        "AE1": (50.0, 80.0, 0),
        "C18": (40.0, 64.0, 0),
        "C19": (45.0, 64.0, 0),
        "C36": (50.0, 64.0, 0),
        "C37": (55.0, 64.0, 0),
        "CV1": (62.0, 64.0, 0),
        "L1": (35.0, 64.0, 0),
        "J2": (70.0, 64.0, 0),
        "JP2": (40.0, 12.0, 0),
        "JP3": (50.0, 12.0, 0),
        "JP4": (60.0, 12.0, 0),
        "TP10": (68.0, 12.0, 0),
        "R31": (28.0, 8.0, 0),
        "C38": (33.0, 8.0, 0),
        "U9": (28.0, 40.0, 0),
        "R32": (34.0, 40.0, 0),
        "L3": (38.0, 34.0, 0),
        "C39": (44.0, 34.0, 0),
        "C40": (28.0, 32.0, 0),
        "C34": (8.0, 64.0, 0),
        "R33": (13.0, 64.0, 0),
        "C41": (18.0, 64.0, 0),
        "U10": (24.0, 64.0, 0),
        "R34": (30.0, 64.0, 0),
        "L4": (8.0, 70.0, 0),
        "C42": (13.0, 70.0, 0),
        "R35": (18.0, 70.0, 0),
        "D3": (24.0, 70.0, 0),
        "C30": (29.0, 70.0, 0),
        "R19": (8.0, 76.0, 0),
        "U11": (15.0, 76.0, 0),
        "R36": (22.0, 76.0, 0),
        "R37": (27.0, 76.0, 0),
        "R20": (8.0, 82.0, 0),
        "R30": (13.0, 82.0, 0),
        "C31": (18.0, 82.0, 0),
        "C43": (23.0, 82.0, 0),
        "TP1": (8.0, 94.0, 0),
        "TP2": (14.0, 94.0, 0),
        "TP3": (20.0, 94.0, 0),
        "TP4": (26.0, 94.0, 0),
        "TP5": (32.0, 94.0, 0),
        "TP6": (38.0, 94.0, 0),
        "TP7": (44.0, 94.0, 0),
        "TP8": (50.0, 94.0, 0),
        "TP9": (56.0, 94.0, 0),
    }
    if title.startswith("C "):
        common.update({
            "C20": (28.0, 44.0, 0),
            "L2": (34.0, 44.0, 0),
            "C21": (40.0, 44.0, 0),
            "R12": (28.0, 48.0, 0),
            "D2": (34.0, 48.0, 0),
            "C22": (40.0, 48.0, 0),
            "R13": (46.0, 48.0, 0),
            "C23": (52.0, 48.0, 0),
            "R14": (58.0, 44.0, 0),
            "R15": (64.0, 44.0, 0),
            "U8": (58.0, 50.0, 0),
            "C24": (66.0, 50.0, 0),
            "R18": (70.0, 48.0, 0),
            "C27": (52.0, 44.0, 0),
            "R21": (70.0, 44.0, 0),
            "R22": (46.0, 44.0, 0),
            "R23": (46.0, 40.0, 0),
            "R24": (70.0, 50.0, 0),
            "R26": (58.0, 56.0, 0),
            "R27": (64.0, 56.0, 0),
            "R38": (40.0, 56.0, 0),
            "R39": (46.0, 56.0, 0),
        })
        return common
    common.update({
        "U4": (42.0, 46.0, 0),
        "C20": (32.0, 42.0, 0),
        "C21": (32.0, 46.0, 0),
        "C22": (32.0, 50.0, 0),
        "C23": (50.0, 40.0, 0),
        "R12": (32.0, 36.0, 0),
        "C24": (38.0, 36.0, 0),
        "FL1": (54.0, 46.0, 0),
        "R13": (52.0, 36.0, 0),
        "R14": (58.0, 40.0, 0),
        "R15": (62.0, 46.0, 0),
        "L2": (52.0, 54.0, 0),
        "C25": (58.0, 54.0, 0),
        "C26": (64.0, 54.0, 0),
        "C27": (32.0, 56.0, 0),
        "R16": (38.0, 56.0, 0),
        "R17": (44.0, 56.0, 0),
        "R18": (32.0, 60.0, 0),
        "C28": (38.0, 60.0, 0),
        "U8": (46.0, 60.0, 0),
        "C29": (54.0, 60.0, 0),
        "R21": (60.0, 60.0, 0),
        "R22": (66.0, 60.0, 0),
        "R23": (38.0, 68.0, 0),
        "C32": (44.0, 68.0, 0),
        "R24": (50.0, 68.0, 0),
        "C33": (56.0, 68.0, 0),
        "R25": (62.0, 68.0, 0),
        "R26": (68.0, 54.0, 0),
        "R27": (68.0, 58.0, 0),
        "R28": (20.0, 88.0, 0),
        "R29": (26.0, 88.0, 0),
        "C35": (68.0, 86.0, 0),
    })
    if title.startswith("A "):
        common["FL3"] = (68.0, 46.0, 0)
        common["JP5"] = (68.0, 40.0, 0)
        common["FL1"] = (54.0, 46.0, 0)
    if title.startswith("B "):
        common["FL2"] = (68.0, 46.0, 0)
    return common


def draw_loop_antenna(board) -> None:
    ae = None
    for fp in board.GetFootprints():
        if fp.GetReference() == "AE1":
            ae = fp
            break
    if ae is None:
        return
    pads = {p.GetNumber(): p for p in ae.Pads()}
    if "1" not in pads or "2" not in pads:
        return
    net1 = pads["1"].GetNet()
    x = pcbnew.ToMM(ae.GetPosition().x)
    y = pcbnew.ToMM(ae.GetPosition().y)
    pts = [
        (x - 14, y),
        (x - 14, y - 9),
        (x + 14, y - 9),
        (x + 14, y),
        (x + 14, y + 9),
        (x - 14, y + 9),
        (x - 14, y),
    ]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        add_track(board, x1, y1, x2, y2, net1, pcbnew.F_Cu, 1.0)


def build_pcb(sch: Schematic, path: Path, title: str) -> None:
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    board.SetLayerName(pcbnew.In1_Cu, "GND")
    board.SetLayerName(pcbnew.In2_Cu, "GND2")
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    board.GetDesignSettings().SetBoardThickness(pcbnew.FromMM(1.6))
    settings = board.GetDesignSettings()
    settings.m_TrackMinWidth = pcbnew.FromMM(0.15)
    settings.m_MinClearance = pcbnew.FromMM(0.15)
    settings.m_CopperEdgeClearance = pcbnew.FromMM(0.3)
    netclass = settings.m_NetSettings.GetDefaultNetclass()
    netclass.SetClearance(pcbnew.FromMM(0.15))
    netclass.SetTrackWidth(pcbnew.FromMM(0.2))
    analog = pcbnew.NETCLASS("Analog")
    analog.SetClearance(pcbnew.FromMM(0.15))
    analog.SetTrackWidth(pcbnew.FromMM(0.25))
    settings.m_NetSettings.SetNetclass("Analog", analog)
    settings.m_ViasMinSize = pcbnew.FromMM(0.5)
    settings.m_MinThroughDrill = pcbnew.FromMM(0.2)

    # Unique refs: multi-unit symbols share a ref.
    placed = {}
    netinfo = {}

    def get_net(name: str):
        if name not in netinfo:
            item = pcbnew.NETINFO_ITEM(board, name)
            board.Add(item)
            netinfo[name] = item
            if name in ANALOG_NETS:
                settings.m_NetSettings.SetNetclassPatternAssignment(name, "Analog")
        return netinfo[name]

    for part in sch.parts:
        if part.ref in placed:
            # Merge pin nets onto already placed footprint.
            fp = placed[part.ref]
        else:
            if not part.pcb:
                continue
            fp = load_fp(part.footprint)
            fp.SetReference(part.ref)
            fp.SetValue(part.value)
            x, y, rot = layout_for(title).get(part.ref, part.pcb)
            fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
            fp.SetOrientationDegrees(rot)
            if part.dnp:
                fp.SetDNP(True)
            board.Add(fp)
            fp.Reference().SetLayer(pcbnew.F_Fab)
            placed[part.ref] = fp
        fp = placed[part.ref]
        for pad in fp.Pads():
            num = pad.GetNumber()
            if num in part.pins:
                pad.SetNet(get_net(part.pins[num]))

    # Mounting holes
    for i, (x, y) in enumerate(((3.5, 3.5), (71.5, 3.5), (3.5, 96.5), (71.5, 96.5)), start=1):
        fp = load_fp("MountingHole:MountingHole_2.2mm_M2")
        fp.SetReference(f"H{i}")
        fp.SetValue("M2")
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        fp.Reference().SetLayer(pcbnew.F_Fab)
        board.Add(fp)

    # Board outline 75 x 100 mm
    def edge(x1, y1, x2, y2):
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
        seg.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
        seg.SetWidth(pcbnew.FromMM(0.1))
        board.Add(seg)

    edge(0, 0, 75, 0)
    edge(75, 0, 75, 100)
    edge(75, 100, 0, 100)
    edge(0, 100, 0, 0)

    # Title
    txt = pcbnew.PCB_TEXT(board)
    txt.SetText(title)
    txt.SetLayer(pcbnew.F_SilkS)
    txt.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(28), pcbnew.FromMM(97.5)))
    txt.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.2), pcbnew.FromMM(1.2)))
    board.Add(txt)
    add_header_labels(board)

    draw_loop_antenna(board)
    draw_tuning_traces(board)
    add_antenna_keepouts(board)
    add_gnd_zone(board)
    pcbnew.SaveBoard(str(path), board)
    autoroute(path)
    routed = pcbnew.LoadBoard(str(path))
    remove_dangling_tracks(routed)
    fill_zones(routed)
    remove_illegal_gnd_vias(routed)
    stitch_gnd_islands(routed)
    stitch_gnd_planes(routed)
    fill_zones(routed)
    stitch_isolated_gnd_pads(routed)
    stitch_gnd_planes(routed)
    fill_zones(routed)
    join_gnd_islands(routed)
    fill_zones(routed)
    drop_unconnected_gnd_islands(routed)
    fill_zones(routed)
    stitch_remaining_gnd_islands(routed)
    fill_zones(routed)
    finish_open_signal_pads(routed)
    fill_zones(routed)
    stitch_gnd_pads_to_planes(routed)
    fill_zones(routed)
    pcbnew.SaveBoard(str(path), routed)


def add_header_labels(board) -> None:
    header = None
    for fp in board.GetFootprints():
        if fp.GetReference() == "J1":
            header = fp
            break
    if header is None:
        return
    x = pcbnew.ToMM(header.GetPosition().x)
    y = pcbnew.ToMM(header.GetPosition().y)
    note = pcbnew.PCB_TEXT(board)
    note.SetText("3V3 IN")
    note.SetLayer(pcbnew.F_SilkS)
    note.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x + 4.2), pcbnew.FromMM(y - 2.6)))
    note.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
    board.Add(note)
    for i, label in enumerate(HEADER_LABELS):
        text = pcbnew.PCB_TEXT(board)
        text.SetText(label)
        text.SetLayer(pcbnew.F_SilkS)
        text.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x + 3.6), pcbnew.FromMM(y + i * 2.54)))
        text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
        text.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
        board.Add(text)
    for fp in board.GetFootprints():
        if fp.GetReference() == "J3":
            x = pcbnew.ToMM(fp.GetPosition().x)
            y = pcbnew.ToMM(fp.GetPosition().y)
            for i, label in enumerate(("5V", "GND")):
                text = pcbnew.PCB_TEXT(board)
                text.SetText(label)
                text.SetLayer(pcbnew.F_SilkS)
                text.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(6.0), pcbnew.FromMM(y - 2.8 + i * 8.0)))
                text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
                text.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
                board.Add(text)
        if fp.GetReference() == "JP1":
            x = pcbnew.ToMM(fp.GetPosition().x)
            y = pcbnew.ToMM(fp.GetPosition().y)
            text = pcbnew.PCB_TEXT(board)
            text.SetText("3V3 LDO")
            text.SetLayer(pcbnew.F.SilkS if hasattr(pcbnew, "F") else pcbnew.F_SilkS)
            text.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y - 3.2)))
            text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
            board.Add(text)


def fill_zones(board) -> None:
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())


def pad_pos(pad):
    p = pad.GetPosition()
    return pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)


def add_track(board, x1, y1, x2, y2, net, layer, width=0.25):
    if abs(x1 - x2) < 0.01 and abs(y1 - y2) < 0.01:
        return
    tr = pcbnew.PCB_TRACK(board)
    tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
    tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
    tr.SetWidth(pcbnew.FromMM(width))
    tr.SetLayer(layer)
    tr.SetNet(net)
    board.Add(tr)


def add_via(board, x, y, net):
    via = pcbnew.PCB_VIA(board)
    via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    via.SetWidth(pcbnew.FromMM(0.6))
    via.SetDrill(pcbnew.FromMM(0.3))
    via.SetNet(net)
    board.Add(via)


def autoroute(pcb_path: Path) -> None:
    board = pcbnew.LoadBoard(str(pcb_path))
    dsn = pcb_path.with_suffix(".dsn")
    ses = pcb_path.with_suffix(".ses")
    if not pcbnew.ExportSpecctraDSN(board, str(dsn)):
        raise RuntimeError(f"DSN export failed for {pcb_path}")
    jar = Path("/tmp/freerouting/freerouting.jar")
    cmd = [
        "java", "-Djava.awt.headless=true", "-jar", str(jar),
        "-de", str(dsn.resolve()), "-do", str(ses.resolve()), "-mp", "20",
    ]
    subprocess.check_call(cmd, cwd=str(jar.parent))
    routed = pcbnew.LoadBoard(str(pcb_path))
    if not pcbnew.ImportSpecctraSES(routed, str(ses)):
        raise RuntimeError(f"SES import failed for {pcb_path}")
    pcbnew.SaveBoard(str(pcb_path), routed)


def remove_dangling_tracks(board) -> None:
    """Delete copper that does not reach another item of the same net."""
    tol = pcbnew.FromMM(0.05)

    def same(a, b):
        return abs(a.x - b.x) <= tol and abs(a.y - b.y) <= tol

    changed = True
    while changed:
        changed = False
        tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
        vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
        pads = [pad for fp in board.GetFootprints() for pad in fp.Pads()]
        doomed = []
        for track in tracks:
            net = track.GetNetname()
            ends = (track.GetStart(), track.GetEnd())
            connected = []
            for end in ends:
                hit = False
                for pad in pads:
                    if pad.GetNetname() == net and pad.HitTest(end, pcbnew.FromMM(0.15)):
                        hit = True
                        break
                if not hit:
                    for via in vias:
                        if via.GetNetname() == net and same(via.GetPosition(), end):
                            hit = True
                            break
                if not hit:
                    for other in tracks:
                        if other is track or other.GetNetname() != net:
                            continue
                        if other.GetLayer() != track.GetLayer() and not (
                            same(other.GetStart(), end) or same(other.GetEnd(), end)
                        ):
                            continue
                        if same(other.GetStart(), end) or same(other.GetEnd(), end) or other.HitTest(end, pcbnew.FromMM(0.15)):
                            hit = True
                            break
                connected.append(hit)
            if not all(connected):
                doomed.append(track)
        for track in doomed:
            board.Delete(track)
            changed = True


def _dist_point_seg(px, py, x1, y1, x2, y2) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _copper_clear(board, x, y, ignore_net="GND") -> bool:
    if not (3.0 < x < 72.0 and 3.0 < y < 97.0):
        return False
    via_radius = 0.3
    via_drill_r = 0.15
    clearance = 0.2
    hole_clearance = 0.3
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            px, py = pad_pos(pad)
            bb = pad.GetBoundingBox()
            pad_r = max(pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())) / 2
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                drill_r = pcbnew.ToMM(pad.GetDrillSize().x) / 2.0
                pad_r = max(pcbnew.ToMM(pad.GetSize().x), pcbnew.ToMM(pad.GetSize().y)) / 2.0
                if math.hypot(px - x, py - y) < via_radius + hole_clearance + pad_r + 0.2:
                    return False
                if math.hypot(px - x, py - y) < via_drill_r + hole_clearance + drill_r + 0.4:
                    return False
            if pad.GetNetname() == ignore_net:
                continue
            if math.hypot(px - x, py - y) < via_radius + clearance + pad_r:
                return False
    for track in board.GetTracks():
        if track.GetClass() == "PCB_VIA":
            px, py = pcbnew.ToMM(track.GetPosition().x), pcbnew.ToMM(track.GetPosition().y)
            other_drill_r = pcbnew.ToMM(track.GetDrill()) / 2
            if math.hypot(px - x, py - y) < via_drill_r + hole_clearance + other_drill_r + 0.2:
                return False
            if track.GetNetname() == ignore_net:
                continue
            other_r = pcbnew.ToMM(track.GetWidth(pcbnew.F_Cu)) / 2
            if math.hypot(px - x, py - y) < via_radius + clearance + other_r:
                return False
        else:
            if track.GetNetname() == ignore_net:
                continue
            x1, y1 = pcbnew.ToMM(track.GetStart().x), pcbnew.ToMM(track.GetStart().y)
            x2, y2 = pcbnew.ToMM(track.GetEnd().x), pcbnew.ToMM(track.GetEnd().y)
            half = pcbnew.ToMM(track.GetWidth()) / 2
            if _dist_point_seg(x, y, x1, y1, x2, y2) < via_radius + clearance + half:
                return False
    return True


def _point_in_outline(outline, x, y) -> bool:
    return outline.PointInside(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))


def remove_illegal_gnd_vias(board) -> None:
    """Drop GND vias that sit too close to a pad hole or another via."""
    for track in list(board.GetTracks()):
        if track.GetClass() != "PCB_VIA" or track.GetNetname() != "GND":
            continue
        x = pcbnew.ToMM(track.GetPosition().x)
        y = pcbnew.ToMM(track.GetPosition().y)
        board.Delete(track)
        if _copper_clear(board, x, y):
            gen_net = board.FindNet("GND")
            add_via(board, x, y, gen_net)


def stitch_gnd_islands(board) -> None:
    """Place a GND via in each filled pour island that is large enough."""
    gnd = board.FindNet("GND")
    if gnd is None:
        return
    for zone in board.Zones():
        if zone.GetNetname() != "GND":
            continue
        layer = zone.GetLayer()
        polys = zone.GetFilledPolysList(layer)
        if polys is None or polys.OutlineCount() <= 1:
            continue
        areas = []
        for i in range(polys.OutlineCount()):
            areas.append((abs(polys.Outline(i).Area()), i))
        areas.sort(reverse=True)
        for _, index in areas[1:]:
            outline = polys.Outline(index)
            box = outline.BBox()
            x1, y1 = pcbnew.ToMM(box.GetLeft()), pcbnew.ToMM(box.GetTop())
            x2, y2 = pcbnew.ToMM(box.GetRight()), pcbnew.ToMM(box.GetBottom())
            placed = False
            step = 0.4
            yy = y1
            while yy <= y2 and not placed:
                xx = x1
                while xx <= x2 and not placed:
                    back = next((z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.B_Cu), None)
                    back_main = _main_outline(back)
                    on_back = back_main is not None and _point_in_outline(back_main, xx, yy)
                    if _point_in_outline(outline, xx, yy) and on_back and _copper_clear(board, xx, yy):
                        add_via(board, xx, yy, gnd)
                        placed = True
                    xx += step
                yy += step


def stitch_gnd_planes(board) -> None:
    """Add a few GND vias so the front and back pours stay on one net."""
    gnd = board.FindNet("GND")
    if gnd is None:
        return
    zones = {zone.GetLayer(): zone for zone in board.Zones() if zone.GetNetname() == "GND"}
    front = zones.get(pcbnew.F_Cu)
    back = zones.get(pcbnew.B_Cu)
    if front is None or back is None:
        return
    placed = 0
    for x in range(10, 142, 6):
        for y in range(10, 92, 6):
            if placed >= 12:
                return
            if not _copper_clear(board, float(x), float(y)):
                continue
            front_main = _main_outline(front)
            back_main = _main_outline(back)
            if front_main is None or back_main is None:
                return
            if _point_in_outline(front_main, float(x), float(y)) and _point_in_outline(back_main, float(x), float(y)):
                add_via(board, float(x), float(y), gnd)
                placed += 1


def _main_outline(zone):
    if zone is None or not zone.IsFilled():
        return None
    polys = zone.GetFilledPolysList(zone.GetLayer())
    if polys is None or polys.OutlineCount() == 0:
        return None
    best = max(range(polys.OutlineCount()), key=lambda i: abs(polys.Outline(i).Area()))
    return polys.Outline(best)


def _track_clear(board, x1, y1, x2, y2, ignore_net="GND") -> bool:
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.25))
    for i in range(steps + 1):
        t = i / steps
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t
        # The first millimetre leaves the source pad and may sit beside a neighbour.
        if math.hypot(x - x1, y - y1) < 1.0:
            continue
        if not (1.0 < x < 74.0 and 1.0 < y < 99.0):
            return False
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                if pad.GetNetname() == ignore_net:
                    continue
                px, py = pad_pos(pad)
                bb = pad.GetBoundingBox()
                pad_r = max(pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())) / 2
                if math.hypot(px - x, py - y) < 0.15 + 0.2 + pad_r:
                    return False
        for track in board.GetTracks():
            if track.GetNetname() == ignore_net:
                continue
            if track.GetClass() == "PCB_VIA":
                px, py = pcbnew.ToMM(track.GetPosition().x), pcbnew.ToMM(track.GetPosition().y)
                if math.hypot(px - x, py - y) < 0.15 + 0.2 + 0.3:
                    return False
            elif track.GetLayer() == pcbnew.F_Cu:
                tx1, ty1 = pcbnew.ToMM(track.GetStart().x), pcbnew.ToMM(track.GetStart().y)
                tx2, ty2 = pcbnew.ToMM(track.GetEnd().x), pcbnew.ToMM(track.GetEnd().y)
                half = pcbnew.ToMM(track.GetWidth()) / 2
                if _dist_point_seg(x, y, tx1, ty1, tx2, ty2) < 0.15 + 0.2 + half:
                    return False
    return True


def stitch_isolated_gnd_pads(board) -> None:
    """Drop a GND via beside each SMD GND pad that the front pour did not join."""
    gnd = board.FindNet("GND")
    front = next((z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.F_Cu), None)
    back = next((z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.B_Cu), None)
    main = _main_outline(front)
    back_main = _main_outline(back)
    if gnd is None or main is None or back_main is None:
        return
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                continue
            x, y = pad_pos(pad)
            if _point_in_outline(main, x, y):
                continue
            placed = False
            for dx, dy in ((1.3, 0), (-1.3, 0), (0, 1.3), (0, -1.3), (1.3, 1.3), (-1.3, 1.3), (1.3, -1.3), (-1.3, -1.3)):
                vx, vy = x + dx, y + dy
                if not _copper_clear(board, vx, vy):
                    continue
                if not _point_in_outline(back_main, vx, vy):
                    continue
                if not _track_clear(board, x, y, vx, vy):
                    continue
                add_via(board, vx, vy, gnd)
                add_track(board, x, y, vx, vy, gnd, pcbnew.F_Cu, 0.25)
                placed = True
                break
            if placed:
                continue


def join_gnd_islands(board) -> None:
    """Tie isolated GND pads and pour islands back to the main ground pour."""
    gnd = board.FindNet("GND")
    front = next((z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.F_Cu), None)
    back = next((z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.B_Cu), None)
    if gnd is None or front is None:
        return

    def main_points_near(outline, x, y):
        found = []
        for radius in (4.0, 8.0, 16.0, 30.0):
            yy = y - radius
            while yy <= y + radius:
                xx = x - radius
                while xx <= x + radius:
                    if _point_in_outline(outline, xx, yy):
                        found.append((math.hypot(xx - x, yy - y), xx, yy))
                    xx += 1.0
                yy += 1.0
            if len(found) >= 8:
                break
        found.sort()
        return [(xx, yy) for _, xx, yy in found[:40]]

    def nearest_main_point(outline, x, y):
        best = None
        box = outline.BBox()
        # Search a local window first, then fall back to a coarse scan.
        for radius in (4.0, 8.0, 16.0, 40.0, 80.0):
            yy = y - radius
            while yy <= y + radius:
                xx = x - radius
                while xx <= x + radius:
                    if _point_in_outline(outline, xx, yy):
                        dist = math.hypot(xx - x, yy - y)
                        if best is None or dist < best[0]:
                            best = (dist, xx, yy)
                    xx += 0.5
                yy += 0.5
            if best is not None:
                return best[1], best[2]
        return None

    main = _main_outline(front)
    if main is None:
        return
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                continue
            x, y = pad_pos(pad)
            if _point_in_outline(main, x, y):
                continue
            targets = main_points_near(main, x, y)
            joined = False
            for tx, ty in targets:
                if math.hypot(tx - x, ty - y) < 0.4:
                    continue
                if _track_clear(board, x, y, tx, ty):
                    add_track(board, x, y, tx, ty, gnd, pcbnew.F_Cu, 0.3)
                    joined = True
                    break
                if _track_clear(board, x, y, tx, y) and _track_clear(board, tx, y, tx, ty):
                    add_track(board, x, y, tx, y, gnd, pcbnew.F_Cu, 0.3)
                    add_track(board, tx, y, tx, ty, gnd, pcbnew.F_Cu, 0.3)
                    joined = True
                    break
                if _track_clear(board, x, y, x, ty) and _track_clear(board, x, ty, tx, ty):
                    add_track(board, x, y, x, ty, gnd, pcbnew.F_Cu, 0.3)
                    add_track(board, x, ty, tx, ty, gnd, pcbnew.F_Cu, 0.3)
                    joined = True
                    break
            if not joined:
                continue

    # Join a split back pour to the front main pour with one via.
    if back is not None and back.IsFilled():
        back_main = _main_outline(back)
        polys = back.GetFilledPolysList(pcbnew.B_Cu)
        if back_main is not None and polys is not None and polys.OutlineCount() > 1:
            areas = sorted(((abs(polys.Outline(i).Area()), i) for i in range(polys.OutlineCount())), reverse=True)
            for _, index in areas[1:]:
                outline = polys.Outline(index)
                box = outline.BBox()
                placed = False
                yy = pcbnew.ToMM(box.GetTop())
                while yy <= pcbnew.ToMM(box.GetBottom()) and not placed:
                    xx = pcbnew.ToMM(box.GetLeft())
                    while xx <= pcbnew.ToMM(box.GetRight()) and not placed:
                        if (
                            _point_in_outline(outline, xx, yy)
                            and _point_in_outline(main, xx, yy)
                            and _copper_clear(board, xx, yy)
                        ):
                            add_via(board, xx, yy, gnd)
                            placed = True
                        xx += 0.5
                    yy += 0.5



def purge_tight_gnd_vias(board) -> None:
    """Delete GND vias that sit inside the copper clearance of another net."""
    doomed = []
    for track in list(board.GetTracks()):
        if track.GetClass() != "PCB_VIA" or track.GetNetname() != "GND":
            continue
        x, y = pcbnew.ToMM(track.GetPosition().x), pcbnew.ToMM(track.GetPosition().y)
        if not _copper_clear(board, x, y):
            doomed.append(track)
    for track in doomed:
        board.Delete(track)


def stitch_gnd_pads_to_planes(board) -> None:
    """Give every SMD ground pad a via into the inner ground planes."""
    gnd = board.FindNet("GND")
    if gnd is None:
        return
    existing = []
    for track in board.GetTracks():
        if track.GetClass() == "PCB_VIA" and track.GetNetname() == "GND":
            existing.append((pcbnew.ToMM(track.GetPosition().x), pcbnew.ToMM(track.GetPosition().y)))
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                continue
            x, y = pad_pos(pad)
            if any(math.hypot(x - vx, y - vy) < 1.8 for vx, vy in existing):
                continue
            placed = False
            for radius in (1.15, 1.45, 1.8, 2.2, 2.6):
                for dx, dy in (
                    (radius, 0), (-radius, 0), (0, radius), (0, -radius),
                    (radius, radius), (-radius, radius), (radius, -radius), (-radius, -radius),
                ):
                    vx, vy = x + dx, y + dy
                    if not _copper_clear(board, vx, vy):
                        continue
                    if not _track_clear(board, x, y, vx, vy):
                        continue
                    add_via(board, vx, vy, gnd)
                    add_track(board, x, y, vx, vy, gnd, pcbnew.F_Cu, 0.2)
                    existing.append((vx, vy))
                    placed = True
                    break
                if placed:
                    break


def finish_open_signal_pads(board) -> None:
    """Connect a signal pad the autorouter left open, using a clear elbow."""
    pads_by_net = defaultdict(list)
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() and pad.GetNetname() != "GND":
                pads_by_net[pad.GetNetname()].append(pad)
    for netname, pads in pads_by_net.items():
        ends = []
        for track in board.GetTracks():
            if track.GetNetname() != netname or track.GetClass() == "PCB_VIA":
                continue
            ends.append((pcbnew.ToMM(track.GetStart().x), pcbnew.ToMM(track.GetStart().y)))
            ends.append((pcbnew.ToMM(track.GetEnd().x), pcbnew.ToMM(track.GetEnd().y)))
        if not ends:
            continue
        net = pads[0].GetNet()
        for pad in pads:
            x, y = pad_pos(pad)
            if any(math.hypot(x - ex, y - ey) < 0.35 for ex, ey in ends):
                continue
            tx, ty = min(ends, key=lambda end: math.hypot(x - end[0], y - end[1]))
            if _track_clear(board, x, y, tx, y) and _track_clear(board, tx, y, tx, ty):
                add_track(board, x, y, tx, y, net, pcbnew.F_Cu, 0.2)
                add_track(board, tx, y, tx, ty, net, pcbnew.F_Cu, 0.2)
            elif _track_clear(board, x, y, x, ty) and _track_clear(board, x, ty, tx, ty):
                add_track(board, x, y, x, ty, net, pcbnew.F_Cu, 0.2)
                add_track(board, x, ty, tx, ty, net, pcbnew.F_Cu, 0.2)


def stitch_remaining_gnd_islands(board) -> None:
    """Drop a GND via into every front pour island that still misses the back pour."""
    gnd = board.FindNet("GND")
    front = next((z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.F_Cu and not z.GetIsRuleArea()), None)
    back = next((z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.B_Cu and not z.GetIsRuleArea()), None)
    if gnd is None or front is None or back is None:
        return
    back_main = _main_outline(back)
    polys = front.GetFilledPolysList(pcbnew.F_Cu)
    if polys is None or back_main is None:
        return
    for index in range(polys.OutlineCount()):
        outline = polys.Outline(index)
        box = outline.BBox()
        placed = False
        yy = pcbnew.ToMM(box.GetTop()) + 0.4
        while yy <= pcbnew.ToMM(box.GetBottom()) and not placed:
            xx = pcbnew.ToMM(box.GetLeft()) + 0.4
            while xx <= pcbnew.ToMM(box.GetRight()) and not placed:
                if (
                    _point_in_outline(outline, xx, yy)
                    and _point_in_outline(back_main, xx, yy)
                    and _copper_clear(board, xx, yy)
                ):
                    add_via(board, xx, yy, gnd)
                    placed = True
                xx += 0.35
            yy += 0.35


def drop_unconnected_gnd_islands(board) -> None:
    """Remove leftover GND slivers that are too small to stitch."""
    for zone in board.Zones():
        if zone.GetNetname() == "GND":
            zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)


def stitch_gnd_safe(board) -> None:
    """Join GND pour islands with vias that stay clear of other copper."""
    gnd = board.FindNet("GND")
    if gnd is None:
        return
    occupied = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() == "GND":
                continue
            bb = pad.GetBoundingBox()
            occupied.append((
                pcbnew.ToMM(bb.GetLeft()) - 0.6,
                pcbnew.ToMM(bb.GetTop()) - 0.6,
                pcbnew.ToMM(bb.GetRight()) + 0.6,
                pcbnew.ToMM(bb.GetBottom()) + 0.6,
            ))
    for track in board.GetTracks():
        if track.GetNetname() == "GND":
            continue
        if track.GetClass() == "PCB_VIA":
            p = track.GetPosition()
            x, y = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
            occupied.append((x - 0.7, y - 0.7, x + 0.7, y + 0.7))
        else:
            x1, y1 = pcbnew.ToMM(track.GetStart().x), pcbnew.ToMM(track.GetStart().y)
            x2, y2 = pcbnew.ToMM(track.GetEnd().x), pcbnew.ToMM(track.GetEnd().y)
            occupied.append((min(x1, x2) - 0.5, min(y1, y2) - 0.5, max(x1, x2) + 0.5, max(y1, y2) + 0.5))

    def clear(x, y):
        if not (3.0 < x < 72.0 and 3.0 < y < 97.0):
            return False
        for x1, y1, x2, y2 in occupied:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return False
        return True

    placed = []
    # Prefer a via beside each GND pad, then a coarse grid to join islands.
    candidates = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND":
                continue
            x, y = pad_pos(pad)
            candidates.extend([(x + 1.4, y), (x - 1.4, y), (x, y + 1.4), (x, y - 1.4)])
    for x in range(8, 145, 8):
        for y in range(8, 95, 8):
            candidates.append((float(x), float(y)))
    for x, y in candidates:
        if not clear(x, y):
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < 2.5 ** 2 for px, py in placed):
            continue
        add_via(board, x, y, gnd)
        placed.append((x, y))
        occupied.append((x - 0.7, y - 0.7, x + 0.7, y + 0.7))


def stitch_gnd(board) -> None:
    gnd = board.FindNet("GND")
    if gnd is None:
        return
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            x, y = pad_pos(pad)
            # Place a via just outside the pad if the spot is on the board.
            vx, vy = x, y + 1.3
            if 2.0 < vx < 104.0 and 2.0 < vy < 69.0:
                add_via(board, vx, vy, gnd)
                add_track(board, x, y, vx, vy, gnd, pcbnew.F_Cu, 0.25)


def route_board(board):
    """Two-layer maze router. GND is left to the copper pour plus local vias."""
    grid = 0.25
    width_mm = 74.0
    height_mm = 99.0
    nx = int(width_mm / grid) + 1
    ny = int(height_mm / grid) + 1

    def cell(x, y):
        return int(round(x / grid)), int(round(y / grid))

    def point(ix, iy):
        return ix * grid, iy * grid

    nets = defaultdict(list)
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname():
                nets[pad.GetNetname()].append(pad)

    # Occupancy: 0 free, otherwise net code. Two layers.
    occ = [[0] * (nx * ny), [0] * (nx * ny)]

    def mark_rect(layer, x1, y1, x2, y2, code, inflate):
        ix1 = max(0, int((min(x1, x2) - inflate) / grid))
        iy1 = max(0, int((min(y1, y2) - inflate) / grid))
        ix2 = min(nx - 1, int((max(x1, x2) + inflate) / grid) + 1)
        iy2 = min(ny - 1, int((max(y1, y2) + inflate) / grid) + 1)
        row = occ[layer]
        for iy in range(iy1, iy2 + 1):
            base = iy * nx
            for ix in range(ix1, ix2 + 1):
                idx = base + ix
                if row[idx] == 0 or row[idx] == code:
                    row[idx] = code

    net_code = {}
    next_code = 1
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            name = pad.GetNetname() or f"__pad_{fp.GetReference()}_{pad.GetNumber()}"
            if name not in net_code:
                net_code[name] = next_code
                next_code += 1
            bb = pad.GetBoundingBox()
            x1, y1 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
            x2, y2 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
            layers = [0, 1] if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD else [0]
            for layer in layers:
                mark_rect(layer, x1, y1, x2, y2, net_code[name], 0.2)

    def astar(start, goal, code):
        import heapq
        sx, sy = start
        gx, gy = goal
        openh = [(0, 0, sx, sy, 0)]
        prev = {}
        seen = {(sx, sy, 0): 0}
        while openh:
            _, cost, x, y, layer = heapq.heappop(openh)
            if (x, y) == (gx, gy):
                path = [(x, y, layer)]
                while (x, y, layer) != (sx, sy, 0) and (x, y, layer) in prev:
                    x, y, layer = prev[(x, y, layer)]
                    path.append((x, y, layer))
                path.reverse()
                return path
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx_, ny_ = x + dx, y + dy
                if not (1 <= nx_ < nx - 1 and 1 <= ny_ < ny - 1):
                    continue
                occv = occ[layer][ny_ * nx + nx_]
                if occv not in (0, code):
                    continue
                ncost = cost + 1
                state = (nx_, ny_, layer)
                if ncost < seen.get(state, 1e9):
                    seen[state] = ncost
                    prev[state] = (x, y, layer)
                    heapq.heappush(openh, (ncost + abs(nx_ - gx) + abs(ny_ - gy), ncost, nx_, ny_, layer))
            other = 1 - layer
            occv = occ[other][y * nx + x]
            if occv in (0, code):
                ncost = cost + 8
                state = (x, y, other)
                if ncost < seen.get(state, 1e9):
                    seen[state] = ncost
                    prev[state] = (x, y, layer)
                    heapq.heappush(openh, (ncost + abs(x - gx) + abs(y - gy), ncost, x, y, other))
        return None

    # Route shorter nets first, skip GND.
    order = sorted(
        ((name, pads) for name, pads in nets.items() if name != "GND" and len(pads) >= 2),
        key=lambda item: len(item[1]),
    )
    for name, pads in order:
        code = net_code[name]
        width = 0.35 if name in {"+3V3", "+5V", "+3V3_RF"} else 0.2
        anchors = []
        for pad in pads:
            x, y = pad_pos(pad)
            anchors.append(cell(x, y))
        connected = {anchors[0]}
        remaining = set(anchors[1:])
        # unique cells
        remaining = {a for a in remaining if a not in connected}
        while remaining:
            best = None
            for a in connected:
                for b in remaining:
                    d = abs(a[0] - b[0]) + abs(a[1] - b[1])
                    if best is None or d < best[0]:
                        best = (d, a, b)
            _, start, goal = best
            path = astar(start, goal, code)
            if not path:
                # Fallback straight segment so the net is at least attempted.
                x1, y1 = point(*start)
                x2, y2 = point(*goal)
                add_track(board, x1, y1, x2, y1, pads[0].GetNet(), pcbnew.B_Cu, width)
                add_track(board, x2, y1, x2, y2, pads[0].GetNet(), pcbnew.B_Cu, width)
                remaining.remove(goal)
                connected.add(goal)
                continue
            # Emit tracks and vias, mark occupancy.
            for (x1, y1, l1), (x2, y2, l2) in zip(path, path[1:]):
                px1, py1 = point(x1, y1)
                px2, py2 = point(x2, y2)
                if l1 != l2:
                    add_via(board, px1, py1, pads[0].GetNet())
                    mark_rect(0, px1, py1, px1, py1, code, 0.35)
                    mark_rect(1, px1, py1, px1, py1, code, 0.35)
                else:
                    layer = pcbnew.F_Cu if l1 == 0 else pcbnew.B_Cu
                    add_track(board, px1, py1, px2, py2, pads[0].GetNet(), layer, width)
                    mark_rect(l1, px1, py1, px2, py2, code, 0.25)
            remaining.remove(goal)
            connected.add(goal)
            connected.update((x, y) for x, y, _ in path)

    # Stitch a few GND vias in open areas.
    gnd = board.FindNet("GND")
    if gnd:
        for pad in nets.get("GND", []):
            if pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            x, y = pad_pos(pad)
            vx, vy = x + 1.1, y
            ix, iy = cell(vx, vy)
            if 1 <= ix < nx - 1 and 1 <= iy < ny - 1 and occ[0][iy * nx + ix] in (0, net_code.get("GND", -1)):
                add_via(board, vx, vy, gnd)
                add_track(board, x, y, vx, vy, gnd, pcbnew.F_Cu, 0.25)


def draw_tuning_traces(board) -> None:
    nets = {}
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() in {"ANT", "TUNE_A", "TUNE_B", "TUNE_C"}:
                nets.setdefault(pad.GetNetname(), pad.GetNet())
    # Open-ended loading traces along the top edge. Jumpers add one section at a time.
    segments = (
        ("ANT", 38.0, 5.5, 46.0, 5.5),
        ("TUNE_A", 48.0, 5.5, 56.0, 5.5),
        ("TUNE_B", 58.0, 5.5, 64.0, 5.5),
        ("TUNE_C", 66.0, 5.5, 69.0, 5.5),
    )
    for name, x1, y1, x2, y2 in segments:
        if name in nets:
            add_track(board, x1, y1, x2, y2, nets[name], pcbnew.F_Cu, 1.0)


def add_keepout(board, x1, y1, x2, y2) -> None:
    zone = pcbnew.ZONE(board)
    zone.SetIsRuleArea(True)
    zone.SetDoNotAllowZoneFills(True)
    zone.SetDoNotAllowVias(True)
    zone.SetDoNotAllowTracks(False)
    zone.SetDoNotAllowPads(False)
    zone.SetDoNotAllowFootprints(False)
    layers = pcbnew.LSET()
    layers.AddLayer(pcbnew.F_Cu)
    layers.AddLayer(pcbnew.In1_Cu)
    layers.AddLayer(pcbnew.In2_Cu)
    layers.AddLayer(pcbnew.B_Cu)
    zone.SetLayerSet(layers)
    outline = zone.Outline()
    outline.NewOutline()
    for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        outline.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
    board.Add(zone)


def add_antenna_keepouts(board) -> None:
    # Clear ground under the printed loop and the tuning traces on both sides.
    add_keepout(board, 34.5, 69.5, 65.5, 90.5)
    add_keepout(board, 36.0, 3.5, 70.5, 10.5)


def add_gnd_zone(board):
    for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        zone = pcbnew.ZONE(board)
        zone.SetLayer(layer)
        zone.SetNet(board.FindNet("GND"))
        zone.SetLocalClearance(pcbnew.FromMM(0.2))
        zone.SetMinThickness(pcbnew.FromMM(0.2))
        zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        outline = zone.Outline()
        outline.NewOutline()
        for x, y in ((0.6, 0.6), (74.4, 0.6), (74.4, 99.4), (0.6, 99.4)):
            outline.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        board.Add(zone)


def write_bom_cpl(sch: Schematic, outdir: Path, name: str) -> None:
    rows = []
    grouped = defaultdict(list)
    for part in sch.parts:
        if part.ref.startswith(("TP", "AE", "H", "#")):
            continue
        if part.unit != 1:
            continue
        grouped[(part.value, part.footprint, part.lcsc, part.dnp)].append(part.ref)
    bom_path = outdir / f"{name}-BOM.csv"
    with bom_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC", "Qty", "DNP"])
        for (value, fp, lcsc, dnp), refs in sorted(grouped.items(), key=lambda kv: kv[1][0]):
            w.writerow([value, ",".join(sorted(refs, key=lambda r: (r[0], int(re.sub(r"\D", "", r) or 0)))), fp, lcsc, len(refs), "DNP" if dnp else ""])

    # CPL from board later.


def export_fab(pcb_path: Path, outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        [KICAD_CLI, "pcb", "export", "gerbers", "-o", str(outdir), "--layers",
         "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts",
         str(pcb_path)]
    )
    subprocess.check_call(
        [KICAD_CLI, "pcb", "export", "drill", "-o", str(outdir), "--format", "excellon",
         "--excellon-units", "mm", "--generate-map", str(pcb_path)]
    )
    subprocess.check_call(
        [KICAD_CLI, "pcb", "export", "pos", "-o", str(outdir / (pcb_path.stem + "-CPL.csv")),
         "--format", "csv", "--units", "mm", "--side", "both", "--exclude-dnp", str(pcb_path)]
    )


def render_pcb(pcb_path: Path, out_top: Path, out_bot: Path) -> None:
    subprocess.check_call(
        [KICAD_CLI, "pcb", "render", "-o", str(out_top), "--side", "top",
         "--width", "1500", "--height", "1000", "--background", "opaque", str(pcb_path)]
    )
    subprocess.check_call(
        [KICAD_CLI, "pcb", "render", "-o", str(out_bot), "--side", "bottom",
         "--width", "1500", "--height", "1000", "--background", "opaque", str(pcb_path)]
    )


def run_erc(sch_path: Path, report: Path) -> str:
    subprocess.call([KICAD_CLI, "sch", "erc", "-o", str(report), "--severity-all", str(sch_path)])
    return report.read_text() if report.exists() else "ERC report missing"


def run_drc(pcb_path: Path, report: Path) -> str:
    subprocess.call([KICAD_CLI, "pcb", "drc", "-o", str(report), "--severity-all", str(pcb_path)])
    return report.read_text() if report.exists() else "DRC report missing"


def main():
    variants = {
        "a455": ("variant-a-455", "dogtra-rx-a455", "A 455kHz superhet"),
        "b107": ("variant-b-10m7", "dogtra-rx-b107", "B 10.7MHz superhet"),
        "cdc": ("variant-c-dc", "dogtra-rx-cdc", "C direct conversion"),
    }
    reports = {}
    for key, (folder, name, title) in variants.items():
        d = ROOT / folder
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        write_project(d, name)
        sch = build_schematic(key)
        sch_path = d / f"{name}.kicad_sch"
        sch.write(sch_path)
        pcb_path = d / f"{name}.kicad_pcb"
        build_pcb(sch, pcb_path, title)
        fab = d / "fab"
        fab.mkdir()
        write_bom_cpl(sch, fab, name)
        export_fab(pcb_path, fab)
        render_dir = ROOT / "renders"
        render_dir.mkdir(exist_ok=True)
        render_pcb(pcb_path, render_dir / f"{name}-top.png", render_dir / f"{name}-bottom.png")
        erc = run_erc(sch_path, d / "erc.rpt")
        drc = run_drc(pcb_path, d / "drc.rpt")
        reports[name] = {"erc": erc, "drc": drc}
        print("====", name, "ERC ====")
        print(erc[-2000:])
        print("====", name, "DRC ====")
        print(drc[-2000:])
    (ROOT / "erc-drc-summary.json").write_text(json.dumps({k: {kk: vv[-4000:] for kk, vv in v.items()} for k, v in reports.items()}, indent=2))


if __name__ == "__main__":
    main()
