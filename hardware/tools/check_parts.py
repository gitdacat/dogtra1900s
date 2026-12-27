#!/usr/bin/env python3
"""Part specification registry linter, use-site sync tool, and blacklist enforcer.

Manages hardware/parts.json as the design-scoped source of truth for component
specifications, online-source verification state, settled specification
conflicts, local audit flags, and blacklisted parts across Dogtra 1900S
capture-board variants.

Subcommands:
  check      Validate hardware/parts.json, schematics, PCB footprints, BOM CSVs,
             local datasheets, and synced use-site metadata (default).
  sync       Write canonical hidden properties (MPN, Part_Status, Part_Note)
             into .kicad_sch symbols and .kicad_pcb footprints, and update the
             generated registry tables in hardware/parts.md.
  blacklist  Mark an LCSC number (or MPN) as blacklisted in hardware/parts.json.
  show       Inspect canonical specs, use sites, conflicts, flags, or blacklist
             status for an LCSC number, reference designator, or MPN.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HARDWARE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = HARDWARE_DIR.parent
DEFAULT_PARTS_PATH = HARDWARE_DIR / "parts.json"
DEFAULT_MANIFEST_PATH = HARDWARE_DIR / "modules" / "manifest.json"
DEFAULT_PARTS_MD_PATH = HARDWARE_DIR / "parts.md"
DEFAULT_PART_SPECS_DIR = REPO_ROOT / "docs" / "reference" / "part-specs"

VALID_ONLINE_STATUSES = {
    "unverified",
    "verified",
    "conflict_resolved",
    "conflict_unresolved",
}
VALID_DATASHEET_MATCHES = {"exact", "series", "missing"}
LOCAL_ONLY_SOURCES = {"local_datasheet"}
# Recognized independent primary online verification sources mapped to their independence group.
# Aggregators (such as Octopart) are excluded because they can mirror a single distributor listing.
# LCSC and JLCPCB share the same underlying catalog for standard parts, so verifying a part
# requires >=2 distinct groups (for example, lcsc + manufacturer_datasheet or jlcpcb + digikey).
ONLINE_SOURCE_GROUPS: dict[str, str] = {
    "lcsc": "lcsc_jlcpcb",
    "jlcpcb": "lcsc_jlcpcb",
    "pcbway": "pcbway",
    "manufacturer_datasheet": "manufacturer",
    "manufacturer_page": "manufacturer",
    "digikey": "digikey",
    "mouser": "mouser",
    "farnell": "farnell",
    "newark": "farnell",
    "arrow": "arrow",
    "tme": "tme",
    "rs": "rs",
}
VALID_SOURCES = LOCAL_ONLY_SOURCES | set(ONLINE_SOURCE_GROUPS.keys())
CONFLICT_SOURCE_BASES = VALID_SOURCES | {"manufacturer"}
LCSC_RE = re.compile(r"^C[0-9]+$")
NON_PART_REF_PREFIXES = ("TP", "AE", "H", "#")
SYNCED_PROPS = ("MPN", "Part_Status", "Part_Note")
USE_SITE_SYNCED_PROPS = ("Part_Status", "Part_Note")

BEGIN_MARKER = "<!-- BEGIN GENERATED PART REGISTRY (managed by hardware/tools/check_parts.py sync) -->"
END_MARKER = "<!-- END GENERATED PART REGISTRY -->"

VARIANT_LABELS = {
    "a455": "A",
    "b107": "B",
    "cdc": "C",
}


@dataclass(frozen=True)
class Diagnostic:
    severity: str  # "error" or "warning"
    rule: str
    location: str
    token: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "rule": self.rule,
            "location": self.location,
            "token": self.token,
            "message": self.message,
        }


@dataclass
class SchSymbol:
    sch_path: Path
    module: str
    start: int
    end: int
    ref: str
    value: str
    footprint: str
    lcsc: str
    mpn: str
    part_status: str
    part_note: str
    dnp: bool
    in_bom: bool
    at_xy: tuple[str, str]
    prop_spans: dict[str, tuple[int, int]]
    last_prop_end: int
    prop_indent: str


@dataclass
class PcbFootprint:
    pcb_path: Path
    start: int
    end: int
    fp_id: str
    layer: str
    fp_uuid: str
    ref: str
    value: str
    lcsc: str
    has_lcsc_prop: bool
    mpn: str
    part_status: str
    part_note: str
    dnp: bool
    exclude_from_bom: bool
    prop_spans: dict[str, tuple[int, int]]
    last_prop_end: int
    prop_indent: str


@dataclass(frozen=True)
class BomItem:
    variant: str
    bom_path: Path
    line: int
    ref: str
    comment: str
    footprint: str
    lcsc: str
    dnp: bool


def _lcsc_sort_key(code: str) -> tuple[int, int, str]:
    if LCSC_RE.match(code):
        return (0, int(code[1:]), code)
    return (1, 0, code)


def _ref_sort_key(ref: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)(.*)$", ref)
    if not m:
        return (ref, 0, "")
    return (m.group(1), int(m.group(2)), m.group(3))


def _escape_kicad_string(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def _unescape_kicad_string(raw: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "r":
                out.append("\r")
            elif nxt == "t":
                out.append("\t")
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _find_matching_paren(text: str, start: int) -> int:
    if start >= len(text) or text[start] != "(":
        raise ValueError(f"Expected '(' at offset {start}")
    depth = 1
    i = start + 1
    in_string = False
    n = len(text)
    while i < n and depth > 0:
        ch = text[i]
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
        i += 1
    if depth != 0:
        raise ValueError(f"Unbalanced S-expression starting at offset {start}")
    return i - 1


def _scan_sexp_tokens(text: str, start: int, end: int, limit: int = 6) -> list[tuple[str, int, int, bool]]:
    """Scan up to `limit` leading tokens inside an S-expression `( ... )`.

    Returns tuples of `(value, tok_start, tok_end, is_quoted)` for atoms only;
    stops descending at nested `(`.
    """
    tokens: list[tuple[str, int, int, bool]] = []
    i = start + 1
    while i < end and len(tokens) < limit:
        while i < end and text[i].isspace():
            i += 1
        if i >= end or text[i] in ("(", ")"):
            break
        if text[i] == '"':
            j = i + 1
            while j < end:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    break
                j += 1
            if j >= end or text[j] != '"':
                raise ValueError(f"Unterminated string literal at offset {i}")
            tokens.append((_unescape_kicad_string(text[i + 1 : j]), i, j + 1, True))
            i = j + 1
        else:
            j = i
            while j < end and not text[j].isspace() and text[j] not in ("(", ")"):
                j += 1
            tokens.append((text[i:j], i, j, False))
            i = j
    return tokens


def _iter_direct_children(text: str, parent_start: int, parent_end: int) -> list[tuple[int, int, str]]:
    """Return `(start, end, head)` for every direct child S-expression list."""
    children: list[tuple[int, int, str]] = []
    i = parent_start + 1
    in_string = False
    while i < parent_end:
        ch = text[i]
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "(":
            c_end = _find_matching_paren(text, i)
            toks = _scan_sexp_tokens(text, i, c_end, limit=1)
            head = toks[0][0] if toks else ""
            children.append((i, c_end, head))
            i = c_end + 1
            continue
        i += 1
    return children


def parse_schematic_symbols_from_text(text: str, sch_path: Path, module: str) -> list[SchSymbol]:
    """Parse placed symbol instances from KiCad 10 `.kicad_sch` text."""
    root_start = text.find("(")
    if root_start < 0:
        raise ValueError(f"Empty or invalid schematic file: {sch_path}")
    root_end = _find_matching_paren(text, root_start)

    symbols: list[SchSymbol] = []
    for c_start, c_end, head in _iter_direct_children(text, root_start, root_end):
        if head != "symbol":
            continue
        children = _iter_direct_children(text, c_start, c_end)
        # Placed symbols contain `(lib_id ...)`; library definitions do not.
        if not any(ch_head == "lib_id" for _, _, ch_head in children):
            continue

        props: dict[str, str] = {}
        prop_spans: dict[str, tuple[int, int]] = {}
        last_prop_end = c_start
        prop_indent = "\t\t"
        dnp = False
        in_bom = True
        at_xy = ("0", "0")

        for ch_start, ch_end, ch_head in children:
            if ch_head == "at":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=4)
                if len(toks) >= 3:
                    at_xy = (toks[1][0], toks[2][0])
            elif ch_head == "dnp":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=2)
                dnp = len(toks) >= 2 and toks[1][0] == "yes"
            elif ch_head == "in_bom":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=2)
                in_bom = not (len(toks) >= 2 and toks[1][0] == "no")
            elif ch_head == "property":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=4)
                if len(toks) >= 4 and toks[1][0] == "private" and not toks[1][3]:
                    pname, pval = toks[2][0], toks[3][0]
                elif len(toks) >= 3:
                    pname, pval = toks[1][0], toks[2][0]
                else:
                    continue
                props[pname] = pval
                prop_spans[pname] = (ch_start, ch_end)
                if ch_end > last_prop_end:
                    last_prop_end = ch_end
                line_start = text.rfind("\n", 0, ch_start)
                if line_start >= 0:
                    indent_candidate = text[line_start + 1 : ch_start]
                    if indent_candidate and indent_candidate.isspace():
                        prop_indent = indent_candidate

        ref = props.get("Reference", "")
        if not ref or ref.startswith("#"):
            continue
        symbols.append(
            SchSymbol(
                sch_path=sch_path,
                module=module,
                start=c_start,
                end=c_end,
                ref=ref,
                value=props.get("Value", ""),
                footprint=props.get("Footprint", ""),
                lcsc=props.get("LCSC", "").strip(),
                mpn=props.get("MPN", "").strip(),
                part_status=props.get("Part_Status", "").strip(),
                part_note=props.get("Part_Note", "").strip(),
                dnp=dnp,
                in_bom=in_bom,
                at_xy=at_xy,
                prop_spans=prop_spans,
                last_prop_end=last_prop_end,
                prop_indent=prop_indent,
            )
        )
    return symbols


def parse_schematic_symbols(sch_path: Path, module: str) -> list[SchSymbol]:
    """Parse placed symbol instances from a KiCad 10 `.kicad_sch` file."""
    return parse_schematic_symbols_from_text(sch_path.read_text(encoding="utf-8"), sch_path, module)


def parse_pcb_footprints_from_text(text: str, pcb_path: Path) -> list[PcbFootprint]:
    """Parse placed footprint instances from KiCad 10 `.kicad_pcb` text."""
    root_start = text.find("(")
    if root_start < 0:
        raise ValueError(f"Empty or invalid PCB file: {pcb_path}")
    root_end = _find_matching_paren(text, root_start)

    footprints: list[PcbFootprint] = []
    for c_start, c_end, head in _iter_direct_children(text, root_start, root_end):
        if head != "footprint":
            continue
        fp_toks = _scan_sexp_tokens(text, c_start, c_end, limit=3)
        fp_id = fp_toks[1][0] if len(fp_toks) >= 2 else ""

        props: dict[str, str] = {}
        prop_spans: dict[str, tuple[int, int]] = {}
        last_prop_end = c_start
        prop_indent = "\t\t"
        layer = "F.Cu"
        fp_uuid = ""
        dnp = False
        exclude_from_bom = False

        for ch_start, ch_end, ch_head in _iter_direct_children(text, c_start, c_end):
            if ch_head == "layer":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=2)
                if len(toks) >= 2:
                    layer = toks[1][0]
            elif ch_head == "uuid":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=2)
                if len(toks) >= 2:
                    fp_uuid = toks[1][0]
            elif ch_head == "attr":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=12)
                attr_words = {t[0] for t in toks[1:]}
                dnp = "dnp" in attr_words
                exclude_from_bom = "exclude_from_bom" in attr_words
            elif ch_head == "property":
                toks = _scan_sexp_tokens(text, ch_start, ch_end, limit=4)
                if len(toks) >= 4 and toks[1][0] == "private" and not toks[1][3]:
                    pname, pval = toks[2][0], toks[3][0]
                elif len(toks) >= 3:
                    pname, pval = toks[1][0], toks[2][0]
                else:
                    continue
                props[pname] = pval
                prop_spans[pname] = (ch_start, ch_end)
                if ch_end > last_prop_end:
                    last_prop_end = ch_end
                line_start = text.rfind("\n", 0, ch_start)
                if line_start >= 0:
                    indent_candidate = text[line_start + 1 : ch_start]
                    if indent_candidate and indent_candidate.isspace():
                        prop_indent = indent_candidate

        ref = props.get("Reference", "")
        if not ref or ref.startswith("#"):
            continue
        footprints.append(
            PcbFootprint(
                pcb_path=pcb_path,
                start=c_start,
                end=c_end,
                fp_id=fp_id,
                layer=layer,
                fp_uuid=fp_uuid,
                ref=ref,
                value=props.get("Value", ""),
                lcsc=props.get("LCSC", "").strip(),
                has_lcsc_prop="LCSC" in props,
                mpn=props.get("MPN", "").strip(),
                part_status=props.get("Part_Status", "").strip(),
                part_note=props.get("Part_Note", "").strip(),
                dnp=dnp,
                exclude_from_bom=exclude_from_bom,
                prop_spans=prop_spans,
                last_prop_end=last_prop_end,
                prop_indent=prop_indent,
            )
        )
    return footprints


def parse_pcb_footprints(pcb_path: Path) -> list[PcbFootprint]:
    """Parse placed footprint instances from a KiCad 10 `.kicad_pcb` file."""
    return parse_pcb_footprints_from_text(pcb_path.read_text(encoding="utf-8"), pcb_path)


def load_json(path: Path, label: str) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_variants(manifest: dict[str, Any], variant: str | None) -> list[str]:
    vkeys = list(manifest["variants"].keys())
    if variant is None:
        return vkeys
    if variant not in vkeys:
        raise ValueError(f"Unknown variant '{variant}'. Expected one of: {', '.join(vkeys)}")
    return [variant]


def collect_variant_schematics(
    manifest: dict[str, Any],
    hardware_dir: Path,
    vkeys: list[str],
) -> dict[str, list[SchSymbol]]:
    """Load placed symbols per variant across root and module schematics."""
    per_variant: dict[str, list[SchSymbol]] = {}
    parsed_cache: dict[Path, list[SchSymbol]] = {}

    for vkey in vkeys:
        vcfg = manifest["variants"][vkey]
        syms: list[SchSymbol] = []
        root_sch = hardware_dir / vcfg["folder"] / f"{vcfg['stem']}.kicad_sch"
        if root_sch.exists():
            if root_sch not in parsed_cache:
                parsed_cache[root_sch] = parse_schematic_symbols(root_sch, "root")
            syms.extend(parsed_cache[root_sch])
        for mname in vcfg["modules"]:
            mcfg = manifest["modules"][mname]
            sch_path = hardware_dir / mcfg["sch_file"]
            if sch_path not in parsed_cache:
                parsed_cache[sch_path] = parse_schematic_symbols(sch_path, mname)
            syms.extend(parsed_cache[sch_path])
        per_variant[vkey] = syms
    return per_variant


def collect_variant_pcbs(
    manifest: dict[str, Any],
    hardware_dir: Path,
    vkeys: list[str],
) -> dict[str, list[PcbFootprint]]:
    """Load placed footprints per variant from each variant's `.kicad_pcb`."""
    per_variant: dict[str, list[PcbFootprint]] = {}
    for vkey in vkeys:
        vcfg = manifest["variants"][vkey]
        pcb_path = hardware_dir / vcfg["folder"] / f"{vcfg['stem']}.kicad_pcb"
        if not pcb_path.exists():
            raise FileNotFoundError(f"PCB file not found for {vkey}: {pcb_path}")
        per_variant[vkey] = parse_pcb_footprints(pcb_path)
    return per_variant


def map_schematic_variants(
    manifest: dict[str, Any],
    hardware_dir: Path,
) -> dict[Path, list[str]]:
    """Return owning variant keys for every root and module `.kicad_sch` path."""
    owners: dict[Path, list[str]] = defaultdict(list)
    for vkey, vcfg in manifest["variants"].items():
        root_sch = (hardware_dir / vcfg["folder"] / f"{vcfg['stem']}.kicad_sch").resolve()
        if root_sch.exists() and vkey not in owners[root_sch]:
            owners[root_sch].append(vkey)
        for mname in vcfg["modules"]:
            sch_path = (hardware_dir / manifest["modules"][mname]["sch_file"]).resolve()
            if vkey not in owners[sch_path]:
                owners[sch_path].append(vkey)
    return dict(owners)


def _footprint_matches(pcb_fp_id: str, expected_fp: str) -> bool:
    """Compare a PCB footprint id against a library-qualified KiCad footprint name.

    Pre-existing board footprints may omit the library prefix (`C_0603_1608Metric`
    vs `Capacitor_SMD:C_0603_1608Metric`); compare exact string when prefixed,
    otherwise compare the footprint basename.
    """
    if ":" in pcb_fp_id:
        return pcb_fp_id == expected_fp
    return pcb_fp_id == expected_fp.split(":", 1)[-1]


def collect_variant_boms(
    manifest: dict[str, Any],
    hardware_dir: Path,
    vkeys: list[str],
) -> dict[str, list[BomItem]]:
    """Read committed `fab/*-BOM.csv` rows expanded by reference designator."""
    per_variant: dict[str, list[BomItem]] = {}
    for vkey in vkeys:
        vcfg = manifest["variants"][vkey]
        bom_path = hardware_dir / vcfg["folder"] / "fab" / f"{vcfg['stem']}-BOM.csv"
        items: list[BomItem] = []
        if not bom_path.exists():
            raise FileNotFoundError(f"BOM CSV not found for {vkey}: {bom_path}")
        with bom_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for lineno, row in enumerate(reader, start=2):
                refs = [r.strip() for r in (row.get("Designator") or "").split(",") if r.strip()]
                comment = (row.get("Comment") or "").strip()
                fp = (row.get("Footprint") or "").strip()
                lcsc = (row.get("LCSC") or "").strip()
                dnp = bool((row.get("DNP") or "").strip())
                for ref in refs:
                    items.append(
                        BomItem(
                            variant=vkey,
                            bom_path=bom_path,
                            line=lineno,
                            ref=ref,
                            comment=comment,
                            footprint=fp,
                            lcsc=lcsc,
                            dnp=dnp,
                        )
                    )
        per_variant[vkey] = items
    return per_variant


def is_non_purchased_copper(ref: str, footprint: str, in_bom: bool, dnp: bool) -> bool:
    """Return True for printed copper features (loop, wire pad, test pads, excluded jumpers)."""
    if ref.startswith(NON_PART_REF_PREFIXES):
        return True
    if "ANT_LOOP" in footprint or "WIRE_PAD" in footprint or "TESTPAD" in footprint:
        return True
    if "SolderJumper" in footprint and not in_bom and not dnp:
        return True
    return False


def format_part_status(part: dict[str, Any]) -> str:
    tokens = [str(part.get("online_verification", "unverified"))]
    ds_match = str(part.get("datasheet_match", "missing"))
    if ds_match != "exact":
        tokens.append(f"ds:{ds_match}")
    if part.get("conflicts"):
        tokens.append("conflict-note")
    if part.get("flags"):
        tokens.append("flagged")
    return ", ".join(tokens)


def format_part_note(part: dict[str, Any]) -> str:
    notes: list[str] = []
    status = str(part.get("online_verification", "unverified"))
    conflict_prefix = "Conflict unresolved" if status == "conflict_unresolved" else "Conflict resolved"
    for conflict in part.get("conflicts", []):
        res = str(conflict.get("resolution", "")).strip()
        if res:
            notes.append(f"{conflict_prefix}: {res}")
    for flag in part.get("flags", []):
        text = str(flag.get("note", "")).strip()
        issue = str(flag.get("issue", "")).strip()
        if text:
            prefix = f"Flag ({issue})" if issue else "Flag"
            notes.append(f"{prefix}: {text}")
    return " | ".join(notes)


def index_use_site_notes(registry: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    """Index `use_site_notes` entries by `(variant, ref)`."""
    raw = registry.get("use_site_notes", {})
    if not isinstance(raw, dict):
        return {}
    indexed: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in raw.values():
        if not isinstance(entry, dict):
            continue
        vkey = str(entry.get("variant", "")).strip()
        ref = str(entry.get("ref", "")).strip()
        if vkey and ref:
            indexed[(vkey, ref)] = entry
    return indexed


def format_use_site_status(entry: dict[str, Any]) -> str:
    return str(entry.get("status", "")).strip()


def format_use_site_note(entry: dict[str, Any]) -> str:
    status = format_use_site_status(entry)
    note = str(entry.get("note", "")).strip()
    issue = str(entry.get("issue", "")).strip()
    label = "Unresolved conflict" if status.startswith("conflict_unresolved") else "Use-site note"
    prefix = f"{label} ({issue})" if issue else label
    return f"{prefix}: {note}" if note else ""


def resolve_use_site_note_for_sch(
    sch_variants: list[str],
    ref: str,
    notes_index: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any] | None:
    """Resolve a unique `use_site_notes` entry for a symbol across variants sharing one `.kicad_sch`."""
    matched: list[dict[str, Any]] = []
    for vkey in sch_variants:
        entry = notes_index.get((vkey, ref))
        if entry is not None:
            matched.append(entry)
    if not matched:
        return None
    first_pair = (format_use_site_status(matched[0]), format_use_site_note(matched[0]))
    for other in matched[1:]:
        if (format_use_site_status(other), format_use_site_note(other)) != first_pair:
            raise ValueError(
                f"Conflicting use_site_notes across variants {sch_variants} for shared symbol '{ref}'."
            )
    return matched[0]


def _format_use_sites_cell(
    lcsc: str,
    all_vkeys: list[str],
    sch_by_variant: dict[str, list[SchSymbol]],
) -> str:
    """Summarize per-variant reference designators compactly, grouping identical sets."""
    per_v: dict[str, str] = {}
    for vkey in all_vkeys:
        refs = []
        for sym in sch_by_variant[vkey]:
            if sym.lcsc == lcsc:
                refs.append(f"{sym.ref} (DNP)" if sym.dnp else sym.ref)
        refs.sort(key=lambda s: _ref_sort_key(s.split(" ", 1)[0]))
        if refs:
            per_v[vkey] = ", ".join(refs)

    if not per_v:
        return "unused"

    grouped: dict[str, list[str]] = defaultdict(list)
    for vkey, ref_str in per_v.items():
        grouped[ref_str].append(VARIANT_LABELS.get(vkey, vkey))

    parts: list[str] = []
    for ref_str, vlabels in grouped.items():
        parts.append(f"{'/'.join(vlabels)}: `{ref_str}`")
    return "; ".join(parts)


def _escape_md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_parts_markdown_block(
    registry: dict[str, Any],
    all_vkeys: list[str],
    sch_by_variant: dict[str, list[SchSymbol]],
) -> str:
    """Render the generated Design Part Registry and Blacklist tables for hardware/parts.md."""
    parts = registry.get("parts", {})
    use_site_notes = registry.get("use_site_notes", {})
    blacklist = registry.get("blacklist", {})

    summary_parts = [f"{len(parts)} active parts"]
    if use_site_notes:
        summary_parts.append(f"{len(use_site_notes)} use-site note(s)")
    summary_parts.append(f"{len(blacklist)} blacklisted entries")

    lines: list[str] = [
        BEGIN_MARKER,
        f"<!-- Registry summary: {', '.join(summary_parts)} -->",
        "",
        "### Active design parts (use sites, verification, and conflicts)",
        "",
        "| LCSC | MPN | Spec | Use sites (A / B / C) | Datasheet | Online status | Conflicts / Flags |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    for lcsc in sorted(parts.keys(), key=_lcsc_sort_key):
        p = parts[lcsc]
        mpn = _escape_md_cell(str(p.get("mpn", "")))
        spec = _escape_md_cell(str(p.get("spec", "")))
        uses = _format_use_sites_cell(lcsc, all_vkeys, sch_by_variant)
        ds_file = str(p.get("datasheet", "")).strip()
        ds_match = str(p.get("datasheet_match", "missing"))
        if ds_file:
            ds_link = f"[{ds_file}](../docs/reference/part-specs/{ds_file})"
            ds_cell = ds_link if ds_match == "exact" else f"{ds_link} ({ds_match})"
        else:
            ds_cell = f"missing ({ds_match})"
        status = f"`{p.get('online_verification', 'unverified')}`"
        note = format_part_note(p)
        note_cell = _escape_md_cell(note) if note else "—"
        lines.append(
            f"| `{lcsc}` | `{mpn}` | {spec} | {uses} | {ds_cell} | {status} | {note_cell} |"
        )

    if isinstance(use_site_notes, dict) and use_site_notes:
        sch_lookup: dict[tuple[str, str], SchSymbol] = {}
        for vkey in all_vkeys:
            for sym in sch_by_variant[vkey]:
                sch_lookup[(vkey, sym.ref)] = sym

        lines.extend(
            [
                "",
                "### Unassigned / DNP use-site notes",
                "",
                "| Use site | Value | Footprint | Status | Blacklisted candidates | Issue | Note |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for ukey in sorted(use_site_notes.keys()):
            entry = use_site_notes[ukey]
            if not isinstance(entry, dict):
                continue
            vkey = str(entry.get("variant", "")).strip()
            ref = str(entry.get("ref", "")).strip()
            vlabel = VARIANT_LABELS.get(vkey, vkey)
            sym = sch_lookup.get((vkey, ref))
            ref_disp = f"{ref} (DNP)" if (sym and sym.dnp) else ref
            val_cell = f"`{_escape_md_cell(sym.value)}`" if sym else "—"
            fp_cell = f"`{_escape_md_cell(sym.footprint)}`" if sym else "—"
            status_cell = f"`{_escape_md_cell(format_use_site_status(entry))}`"
            cands = [str(c).strip() for c in entry.get("candidates_blacklisted", []) if str(c).strip()]
            cands_cell = ", ".join(f"`{c}`" for c in cands) if cands else "—"
            issue_cell = str(entry.get("issue", "")).strip() or "—"
            note_cell = _escape_md_cell(str(entry.get("note", ""))) or "—"
            lines.append(
                f"| {vlabel}: `{ref_disp}` | {val_cell} | {fp_cell} | {status_cell} | {cands_cell} | {issue_cell} | {note_cell} |"
            )

    lines.extend(
        [
            "",
            "### Blacklisted parts",
            "",
            "| LCSC / Key | MPN | Reason | Issue | Replaced by |",
            "| --- | --- | --- | --- | --- |",
        ]
    )

    for key in sorted(blacklist.keys(), key=_lcsc_sort_key):
        b = blacklist[key]
        mpn = _escape_md_cell(str(b.get("mpn", "")))
        reason = _escape_md_cell(str(b.get("reason", "")))
        issue = str(b.get("issue", "")).strip() or "—"
        replaced = str(b.get("replaced_by", "")).strip()
        replaced_cell = f"`{replaced}`" if replaced else "—"
        lines.append(
            f"| `{key}` | `{mpn}` | {reason} | {issue} | {replaced_cell} |"
        )

    lines.append(END_MARKER)
    return "\n".join(lines)


def _update_property_value_in_block(block: str, prop_name: str, new_value: str) -> str:
    """Replace the value literal of a `(property "Name" "Old" ...)` block."""
    toks = _scan_sexp_tokens(block, 0, len(block) - 1, limit=4)
    if len(toks) >= 4 and toks[1][0] == "private" and not toks[1][3]:
        val_tok = toks[3]
    elif len(toks) >= 3:
        val_tok = toks[2]
    else:
        raise ValueError(f"Malformed property block for '{prop_name}': {block[:80]}")
    _, val_start, val_end, _ = val_tok
    escaped = _escape_kicad_string(new_value)
    return block[:val_start] + f'"{escaped}"' + block[val_end:]


def _build_kicad10_property(name: str, value: str, at_xy: tuple[str, str], indent: str) -> str:
    inner = indent + "\t"
    escaped_name = _escape_kicad_string(name)
    escaped_val = _escape_kicad_string(value)
    return (
        f'\n{indent}(property "{escaped_name}" "{escaped_val}"\n'
        f"{inner}(at {at_xy[0]} {at_xy[1]} 0)\n"
        f"{inner}(hide yes)\n"
        f"{inner}(show_name no)\n"
        f"{inner}(do_not_autoplace no)\n"
        f"{inner}(effects\n"
        f"{inner}\t(font (size 1.27 1.27))\n"
        f"{inner})\n"
        f"{indent})"
    )


def _pcb_property_uuid(vkey: str, fp: PcbFootprint, prop_name: str) -> str:
    """Derive a deterministic RFC 4122 UUID for a synced KiCad 10 PCB footprint property."""
    try:
        ns = uuid.UUID(fp.fp_uuid)
    except ValueError:
        ns = uuid.NAMESPACE_URL
    return str(uuid.uuid5(ns, f"dogtra1900s:pcb-prop:{vkey}:{fp.ref}:{prop_name}"))


def _build_kicad10_pcb_property(
    name: str,
    value: str,
    fp_layer: str,
    prop_uuid: str,
    indent: str,
) -> str:
    inner = indent + "\t"
    fab_layer = "B.Fab" if fp_layer == "B.Cu" else "F.Fab"
    escaped_name = _escape_kicad_string(name)
    escaped_val = _escape_kicad_string(value)
    return (
        f'\n{indent}(property "{escaped_name}" "{escaped_val}"\n'
        f"{inner}(at 0 0 0)\n"
        f'{inner}(layer "{fab_layer}")\n'
        f"{inner}(hide yes)\n"
        f'{inner}(uuid "{prop_uuid}")\n'
        f"{inner}(effects\n"
        f"{inner}\t(font\n"
        f"{inner}\t\t(size 1.27 1.27)\n"
        f"{inner}\t)\n"
        f"{inner})\n"
        f"{indent})"
    )


def _remove_property_span(text: str, prop_start: int, prop_end: int) -> tuple[int, int]:
    """Expand `(prop_start, prop_end + 1)` backwards to include its leading newline + indent."""
    line_start = text.rfind("\n", 0, prop_start)
    if line_start >= 0 and text[line_start + 1 : prop_start].isspace():
        return (line_start, prop_end + 1)
    return (prop_start, prop_end + 1)


def compute_synced_schematic_text(
    text: str,
    sch_path: Path,
    module: str,
    registry: dict[str, Any],
    sch_variants: list[str] | None = None,
) -> tuple[str, int]:
    """Compute updated `.kicad_sch` text with synced MPN, Part_Status, and Part_Note properties."""
    symbols = parse_schematic_symbols_from_text(text, sch_path, module)
    parts = registry.get("parts", {})
    notes_index = index_use_site_notes(registry)
    owners = sch_variants or []

    # Collect surgical edits as `(replace_start, replace_end, replacement_text)` and apply back-to-front.
    edits: list[tuple[int, int, str]] = []
    updated_symbols = 0

    for sym in symbols:
        desired: dict[str, str] | None = None
        prop_order: tuple[str, ...] = SYNCED_PROPS

        if sym.lcsc and sym.lcsc in parts:
            part = parts[sym.lcsc]
            desired = {
                "MPN": str(part.get("mpn", "")),
                "Part_Status": format_part_status(part),
                "Part_Note": format_part_note(part),
            }
        elif not sym.lcsc:
            uentry = resolve_use_site_note_for_sch(owners, sym.ref, notes_index)
            if uentry is not None:
                prop_order = USE_SITE_SYNCED_PROPS
                desired = {
                    "Part_Status": format_use_site_status(uentry),
                    "Part_Note": format_use_site_note(uentry),
                }

        if desired is None:
            continue

        sym_changed = False
        inserts: list[str] = []

        for pname in prop_order:
            target_val = desired[pname]
            existing = sym.prop_spans.get(pname)
            if pname == "Part_Note" and not target_val:
                if existing is not None:
                    rm_start, rm_end = _remove_property_span(text, existing[0], existing[1])
                    edits.append((rm_start, rm_end, ""))
                    sym_changed = True
                continue

            if existing is not None:
                p_start, p_end = existing
                old_block = text[p_start : p_end + 1]
                new_block = _update_property_value_in_block(old_block, pname, target_val)
                if new_block != old_block:
                    edits.append((p_start, p_end + 1, new_block))
                    sym_changed = True
            else:
                inserts.append(_build_kicad10_property(pname, target_val, sym.at_xy, sym.prop_indent))
                sym_changed = True

        if inserts:
            edits.append((sym.last_prop_end + 1, sym.last_prop_end + 1, "".join(inserts)))
        if sym_changed:
            updated_symbols += 1

    if not edits:
        return (text, 0)

    edits.sort(key=lambda e: (e[0], e[1]), reverse=True)
    new_text = text
    for start, end, repl in edits:
        new_text = new_text[:start] + repl + new_text[end:]
    return (new_text, updated_symbols)


def sync_schematic_file(
    sch_path: Path,
    module: str,
    registry: dict[str, Any],
    sch_variants: list[str] | None = None,
    dry_run: bool = False,
) -> tuple[bool, int]:
    """Sync canonical MPN, Part_Status, and Part_Note properties into one `.kicad_sch` file."""
    text = sch_path.read_text(encoding="utf-8")
    new_text, updated_symbols = compute_synced_schematic_text(
        text, sch_path, module, registry, sch_variants=sch_variants
    )
    if new_text == text:
        return (False, 0)
    if not dry_run:
        sch_path.write_text(new_text, encoding="utf-8")
    return (True, updated_symbols)


def compute_synced_pcb_text(
    text: str,
    pcb_path: Path,
    vkey: str,
    sch_symbols: list[SchSymbol],
    registry: dict[str, Any],
) -> tuple[str, int]:
    """Compute updated `.kicad_pcb` text with synced hidden MPN, Part_Status, and Part_Note properties.

    Pre-existing missing PCB `LCSC` properties are tracked separately in #53; `sync` does not add
    `LCSC` fields to footprints that do not already carry them.
    """
    footprints = parse_pcb_footprints_from_text(text, pcb_path)
    parts = registry.get("parts", {})
    notes_index = index_use_site_notes(registry)
    sch_by_ref = {s.ref: s for s in sch_symbols}

    edits: list[tuple[int, int, str]] = []
    updated_fps = 0

    for fp in footprints:
        if is_non_purchased_copper(fp.ref, fp.fp_id, not fp.exclude_from_bom, fp.dnp):
            continue
        if "SolderJumper" in fp.fp_id:
            continue
        sym = sch_by_ref.get(fp.ref)
        # Do not silently mask PCB vs schematic LCSC drift; let `check` flag it.
        if fp.has_lcsc_prop and sym is not None and fp.lcsc != sym.lcsc:
            continue

        target_lcsc = fp.lcsc if fp.has_lcsc_prop else (sym.lcsc if sym is not None else "")
        desired: dict[str, str] | None = None
        prop_order: tuple[str, ...] = SYNCED_PROPS

        if target_lcsc and target_lcsc in parts:
            part = parts[target_lcsc]
            desired = {
                "MPN": str(part.get("mpn", "")),
                "Part_Status": format_part_status(part),
                "Part_Note": format_part_note(part),
            }
        elif not target_lcsc:
            uentry = notes_index.get((vkey, fp.ref))
            if uentry is not None:
                prop_order = USE_SITE_SYNCED_PROPS
                desired = {
                    "Part_Status": format_use_site_status(uentry),
                    "Part_Note": format_use_site_note(uentry),
                }

        if desired is None:
            continue

        fp_changed = False
        inserts: list[str] = []

        for pname in prop_order:
            target_val = desired[pname]
            existing = fp.prop_spans.get(pname)
            if pname == "Part_Note" and not target_val:
                if existing is not None:
                    rm_start, rm_end = _remove_property_span(text, existing[0], existing[1])
                    edits.append((rm_start, rm_end, ""))
                    fp_changed = True
                continue

            if existing is not None:
                p_start, p_end = existing
                old_block = text[p_start : p_end + 1]
                new_block = _update_property_value_in_block(old_block, pname, target_val)
                if new_block != old_block:
                    edits.append((p_start, p_end + 1, new_block))
                    fp_changed = True
            else:
                prop_uuid = _pcb_property_uuid(vkey, fp, pname)
                inserts.append(
                    _build_kicad10_pcb_property(pname, target_val, fp.layer, prop_uuid, fp.prop_indent)
                )
                fp_changed = True

        if inserts:
            edits.append((fp.last_prop_end + 1, fp.last_prop_end + 1, "".join(inserts)))
        if fp_changed:
            updated_fps += 1

    if not edits:
        return (text, 0)

    edits.sort(key=lambda e: (e[0], e[1]), reverse=True)
    new_text = text
    for start, end, repl in edits:
        new_text = new_text[:start] + repl + new_text[end:]
    return (new_text, updated_fps)


def sync_pcb_file(
    pcb_path: Path,
    vkey: str,
    sch_symbols: list[SchSymbol],
    registry: dict[str, Any],
    dry_run: bool = False,
) -> tuple[bool, int]:
    """Sync canonical MPN, Part_Status, and Part_Note properties into one `.kicad_pcb` file."""
    text = pcb_path.read_text(encoding="utf-8")
    new_text, updated_fps = compute_synced_pcb_text(text, pcb_path, vkey, sch_symbols, registry)
    if new_text == text:
        return (False, 0)
    if not dry_run:
        pcb_path.write_text(new_text, encoding="utf-8")
    return (True, updated_fps)


def sync_parts_markdown(
    parts_md_path: Path,
    rendered_block: str,
    dry_run: bool = False,
) -> bool:
    """Replace the marker-bounded generated block inside hardware/parts.md."""
    if not parts_md_path.exists():
        raise FileNotFoundError(f"Parts markdown file not found: {parts_md_path}")
    text = parts_md_path.read_text(encoding="utf-8")
    start = text.find(BEGIN_MARKER)
    end = text.find(END_MARKER)
    if start < 0 or end < 0 or end < start:
        raise ValueError(
            f"Missing '{BEGIN_MARKER}' / '{END_MARKER}' markers in {parts_md_path}"
        )
    end_after = end + len(END_MARKER)
    new_text = text[:start] + rendered_block + text[end_after:]
    if new_text == text:
        return False
    if not dry_run:
        parts_md_path.write_text(new_text, encoding="utf-8")
    return True


def _rel_display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def validate_all(
    registry: dict[str, Any],
    manifest: dict[str, Any],
    hardware_dir: Path,
    parts_path: Path,
    parts_md_path: Path,
    part_specs_dir: Path,
    selected_variants: list[str],
    check_parts_md: bool = True,
) -> list[Diagnostic]:
    """Run all part registry, schematic, BOM, datasheet, and sync checks."""
    diags: list[Diagnostic] = []
    parts_rel = _rel_display(parts_path)

    parts = registry.get("parts")
    blacklist = registry.get("blacklist")
    if not isinstance(parts, dict) or not isinstance(blacklist, dict):
        diags.append(
            Diagnostic(
                "error",
                "schema-error",
                parts_rel,
                "parts/blacklist",
                "parts.json must define top-level 'parts' and 'blacklist' objects.",
            )
        )
        return diags

    # Build blacklist lookup sets (both LCSC/key and exact MPNs where known).
    blacklisted_keys = set(blacklist.keys())
    blacklisted_mpns: dict[str, list[str]] = defaultdict(list)
    for bkey, bentry in sorted(blacklist.items(), key=lambda kv: _lcsc_sort_key(kv[0])):
        if not isinstance(bentry, dict) or not str(bentry.get("reason", "")).strip():
            diags.append(
                Diagnostic(
                    "error",
                    "schema-error",
                    parts_rel,
                    bkey,
                    f"Blacklist entry '{bkey}' must include a non-empty 'reason'.",
                )
            )
            continue
        bmpn = str(bentry.get("mpn", "")).strip()
        if bmpn and not bmpn.lower().startswith("unknown"):
            blacklisted_mpns[bmpn.upper()].append(bkey)

    # Check overlap between active parts and blacklist.
    for overlap in sorted(set(parts.keys()) & blacklisted_keys, key=_lcsc_sort_key):
        diags.append(
            Diagnostic(
                "error",
                "overlap-blacklist-part",
                parts_rel,
                overlap,
                f"Part '{overlap}' appears in both 'parts' and 'blacklist'.",
            )
        )

    # Read docs/reference/part-specs/INDEX.md for cross-checking stored PDFs.
    index_md = part_specs_dir / "INDEX.md"
    index_text = index_md.read_text(encoding="utf-8") if index_md.exists() else ""

    # Validate each registered part entry.
    for lcsc, entry in sorted(parts.items(), key=lambda kv: _lcsc_sort_key(kv[0])):
        if not LCSC_RE.match(lcsc):
            diags.append(
                Diagnostic(
                    "error",
                    "schema-error",
                    parts_rel,
                    lcsc,
                    f"Registry key '{lcsc}' must be an LCSC number shaped like C12345.",
                )
            )
        if not isinstance(entry, dict):
            diags.append(
                Diagnostic("error", "schema-error", parts_rel, lcsc, f"Entry '{lcsc}' must be an object.")
            )
            continue

        mpn = str(entry.get("mpn", "")).strip()
        if not mpn:
            diags.append(
                Diagnostic("error", "schema-error", parts_rel, lcsc, f"Entry '{lcsc}' is missing 'mpn'.")
            )
        elif mpn.upper() in blacklisted_mpns:
            bkeys = ", ".join(blacklisted_mpns[mpn.upper()])
            diags.append(
                Diagnostic(
                    "error",
                    "blacklisted-part",
                    parts_rel,
                    lcsc,
                    f"Active part '{lcsc}' uses blacklisted MPN '{mpn}' (blacklisted under '{bkeys}').",
                )
            )

        status = str(entry.get("online_verification", ""))
        if status not in VALID_ONLINE_STATUSES:
            diags.append(
                Diagnostic(
                    "error",
                    "schema-error",
                    parts_rel,
                    lcsc,
                    f"Invalid online_verification '{status}' for '{lcsc}'.",
                )
            )
        elif status == "conflict_unresolved":
            diags.append(
                Diagnostic(
                    "error",
                    "unresolved-conflict",
                    parts_rel,
                    lcsc,
                    f"Part '{lcsc}' ({mpn}) has an unresolved specification conflict and must not be used.",
                )
            )
        elif status == "unverified":
            diags.append(
                Diagnostic(
                    "warning",
                    "online-unverified",
                    parts_rel,
                    lcsc,
                    f"Part '{lcsc}' ({mpn}) has not been verified against online sources.",
                )
            )

        sources_checked = entry.get("sources_checked", [])
        if not isinstance(sources_checked, list) or any(
            not isinstance(s, str) or not s.strip() for s in sources_checked
        ):
            diags.append(
                Diagnostic(
                    "error",
                    "schema-error",
                    parts_rel,
                    lcsc,
                    f"'sources_checked' for '{lcsc}' must be a list of non-empty strings.",
                )
            )
        else:
            normalized_sources = [s.strip().lower() for s in sources_checked]
            unknown_sources = sorted({s for s in normalized_sources if s not in VALID_SOURCES})
            for unk in unknown_sources:
                diags.append(
                    Diagnostic(
                        "error",
                        "invalid-source",
                        parts_rel,
                        lcsc,
                        f"Unknown source '{unk}' in 'sources_checked' for '{lcsc}'; allowed: {', '.join(sorted(VALID_SOURCES))}.",
                    )
                )
            if status in ("verified", "conflict_resolved"):
                independent_groups = sorted(
                    {ONLINE_SOURCE_GROUPS[s] for s in normalized_sources if s in ONLINE_SOURCE_GROUPS}
                )
                if len(independent_groups) < 2:
                    diags.append(
                        Diagnostic(
                            "error",
                            "unverified-sources",
                            parts_rel,
                            lcsc,
                            f"Part '{lcsc}' is marked '{status}' but 'sources_checked' must include >=2 independent online source groups (excluding 'local_datasheet'; lcsc/jlcpcb share one catalog group); found {sources_checked} (groups: {independent_groups}).",
                        )
                    )

        conflicts = entry.get("conflicts", [])
        if not isinstance(conflicts, list):
            diags.append(
                Diagnostic("error", "schema-error", parts_rel, lcsc, f"'conflicts' for '{lcsc}' must be a list.")
            )
        else:
            if status == "conflict_resolved" and not conflicts:
                diags.append(
                    Diagnostic(
                        "error",
                        "unresolved-conflict",
                        parts_rel,
                        lcsc,
                        f"Part '{lcsc}' is marked 'conflict_resolved' with no conflict record.",
                    )
                )
            if conflicts and status not in ("conflict_resolved", "conflict_unresolved"):
                diags.append(
                    Diagnostic(
                        "error",
                        "unresolved-conflict",
                        parts_rel,
                        lcsc,
                        f"Part '{lcsc}' records specification conflict(s) but online_verification is '{status}'; set 'conflict_resolved' or 'conflict_unresolved'.",
                    )
                )
            for idx, conflict in enumerate(conflicts, start=1):
                sources = conflict.get("sources") if isinstance(conflict, dict) else None
                res = str(conflict.get("resolution", "")).strip() if isinstance(conflict, dict) else ""
                rspec = str(conflict.get("resolved_spec", "")).strip() if isinstance(conflict, dict) else ""
                valid_sources = (
                    isinstance(sources, dict)
                    and len(sources) >= 2
                    and all(
                        isinstance(sk, str) and sk.strip() and isinstance(sv, str) and sv.strip()
                        for sk, sv in sources.items()
                    )
                )
                if isinstance(sources, dict):
                    for sk in sources:
                        sk_norm = str(sk).strip().lower()
                        if sk_norm and not (
                            sk_norm in CONFLICT_SOURCE_BASES
                            or any(sk_norm.startswith(f"{base}_") for base in CONFLICT_SOURCE_BASES)
                        ):
                            diags.append(
                                Diagnostic(
                                    "error",
                                    "invalid-source",
                                    parts_rel,
                                    lcsc,
                                    f"Conflict #{idx} on '{lcsc}' uses unrecognized source key '{sk}'; prefix with a recognized source ({', '.join(sorted(CONFLICT_SOURCE_BASES))}).",
                                )
                            )
                if not valid_sources or (status != "conflict_unresolved" and (not res or not rspec)):
                    diags.append(
                        Diagnostic(
                            "error",
                            "unresolved-conflict",
                            parts_rel,
                            lcsc,
                            f"Conflict #{idx} on '{lcsc}' must record >=2 non-empty sources, 'resolution', and 'resolved_spec'.",
                        )
                    )

        ds_match = str(entry.get("datasheet_match", ""))
        ds_file = str(entry.get("datasheet", "")).strip()
        if ds_match not in VALID_DATASHEET_MATCHES:
            diags.append(
                Diagnostic(
                    "error",
                    "schema-error",
                    parts_rel,
                    lcsc,
                    f"Invalid datasheet_match '{ds_match}' for '{lcsc}'.",
                )
            )
        if ds_file:
            pdf_path = part_specs_dir / ds_file
            if not pdf_path.exists():
                diags.append(
                    Diagnostic(
                        "error",
                        "missing-datasheet-file",
                        _rel_display(pdf_path),
                        lcsc,
                        f"Referenced datasheet '{ds_file}' for '{lcsc}' does not exist.",
                    )
                )
            elif index_text and ds_file not in index_text:
                diags.append(
                    Diagnostic(
                        "error",
                        "missing-datasheet-file",
                        _rel_display(index_md),
                        lcsc,
                        f"Datasheet '{ds_file}' for '{lcsc}' is missing from part-specs/INDEX.md.",
                    )
                )
        elif ds_match != "missing":
            diags.append(
                Diagnostic(
                    "error",
                    "missing-datasheet-file",
                    parts_rel,
                    lcsc,
                    f"Entry '{lcsc}' has datasheet_match='{ds_match}' but no 'datasheet' filename.",
                )
            )

        if ds_match in ("series", "missing"):
            diags.append(
                Diagnostic(
                    "warning",
                    "non-exact-datasheet",
                    parts_rel,
                    lcsc,
                    f"Part '{lcsc}' ({mpn}) has datasheet_match='{ds_match}' ({ds_file or 'none'}).",
                )
            )

        for flag in entry.get("flags", []):
            note = str(flag.get("note", "")).strip()
            issue = str(flag.get("issue", "")).strip()
            suffix = f" ({issue})" if issue else ""
            diags.append(
                Diagnostic(
                    "warning",
                    "flagged-part",
                    parts_rel,
                    lcsc,
                    f"Flagged part '{lcsc}' ({mpn}){suffix}: {note}",
                )
            )

    # Load all variants so cross-variant checks and parts.md sync always have full context.
    all_vkeys = list(manifest["variants"].keys())
    sch_all = collect_variant_schematics(manifest, hardware_dir, all_vkeys)
    bom_all = collect_variant_boms(manifest, hardware_dir, all_vkeys)
    pcb_all = collect_variant_pcbs(manifest, hardware_dir, selected_variants)

    # Validate optional use_site_notes (for empty-LCSC / DNP use sites such as FL802).
    use_site_notes_raw = registry.get("use_site_notes", {})
    notes_index: dict[tuple[str, str], dict[str, Any]] = {}
    if not isinstance(use_site_notes_raw, dict):
        diags.append(
            Diagnostic(
                "error",
                "schema-error",
                parts_rel,
                "use_site_notes",
                "'use_site_notes' in parts.json must be an object.",
            )
        )
    else:
        sch_lookup_all: dict[tuple[str, str], SchSymbol] = {
            (vk, sym.ref): sym for vk in all_vkeys for sym in sch_all[vk]
        }
        for ukey, uentry in sorted(use_site_notes_raw.items()):
            if not isinstance(uentry, dict):
                diags.append(
                    Diagnostic("error", "schema-error", parts_rel, ukey, f"use_site_notes['{ukey}'] must be an object.")
                )
                continue
            uvk = str(uentry.get("variant", "")).strip()
            uref = str(uentry.get("ref", "")).strip()
            ustatus = format_use_site_status(uentry)
            unote = str(uentry.get("note", "")).strip()
            if uvk not in all_vkeys or not uref or not ustatus or not unote:
                diags.append(
                    Diagnostic(
                        "error",
                        "schema-error",
                        parts_rel,
                        ukey,
                        f"use_site_notes['{ukey}'] must define valid 'variant', 'ref', 'status', and 'note'.",
                    )
                )
                continue
            if ukey != f"{uvk}:{uref}":
                diags.append(
                    Diagnostic(
                        "error",
                        "schema-error",
                        parts_rel,
                        ukey,
                        f"use_site_notes key '{ukey}' must match '{uvk}:{uref}'.",
                    )
                )
            cands = uentry.get("candidates_blacklisted", [])
            if not isinstance(cands, list):
                diags.append(
                    Diagnostic(
                        "error",
                        "schema-error",
                        parts_rel,
                        ukey,
                        f"'candidates_blacklisted' for '{ukey}' must be a list.",
                    )
                )
            else:
                for cand in cands:
                    cand_s = str(cand).strip()
                    if cand_s not in blacklisted_keys:
                        diags.append(
                            Diagnostic(
                                "error",
                                "schema-error",
                                parts_rel,
                                cand_s or ukey,
                                f"use_site_notes['{ukey}'] lists candidate '{cand_s}' that is not in 'blacklist'.",
                            )
                        )
            notes_index[(uvk, uref)] = uentry
            sym = sch_lookup_all.get((uvk, uref))
            if sym is None:
                diags.append(
                    Diagnostic(
                        "warning",
                        "unused-registry-part",
                        parts_rel,
                        ukey,
                        f"use_site_notes['{ukey}'] does not match any symbol in variant '{uvk}'.",
                    )
                )
            elif sym.lcsc:
                diags.append(
                    Diagnostic(
                        "error",
                        "stale-use-site-note",
                        parts_rel,
                        ukey,
                        f"Symbol {uvk}:{uref} now has LCSC '{sym.lcsc}'; track notes on parts['{sym.lcsc}'] and remove use_site_notes['{ukey}'].",
                    )
                )
            elif not sym.dnp and ustatus.startswith("conflict_unresolved"):
                diags.append(
                    Diagnostic(
                        "error",
                        "unresolved-conflict",
                        parts_rel,
                        ukey,
                        f"Fitted symbol {uvk}:{uref} has unresolved use-site conflict '{ustatus}': {unote}",
                    )
                )

    used_lcsc_all: set[str] = set()
    for vkey in all_vkeys:
        for sym in sch_all[vkey]:
            if sym.lcsc:
                used_lcsc_all.add(sym.lcsc)

    # Warn if registry contains stale parts unused on any variant.
    if set(selected_variants) == set(all_vkeys):
        for unused in sorted(set(parts.keys()) - used_lcsc_all, key=_lcsc_sort_key):
            diags.append(
                Diagnostic(
                    "warning",
                    "unused-registry-part",
                    parts_rel,
                    unused,
                    f"Active registry entry '{unused}' is not used by any capture-board variant.",
                )
            )

    # Validate each selected variant's schematics, PCB footprints, and BOM CSV.
    checked_sch_symbols: set[tuple[Path, str]] = set()
    for vkey in selected_variants:
        vlabel = VARIANT_LABELS.get(vkey, vkey)
        sch_by_ref: dict[str, SchSymbol] = {}
        val_fp_to_lcsc: dict[tuple[str, str], set[str]] = defaultdict(set)

        for sym in sch_all[vkey]:
            sch_by_ref[sym.ref] = sym
            sch_key = (sym.sch_path, sym.ref)
            already_checked = sch_key in checked_sch_symbols
            checked_sch_symbols.add(sch_key)
            loc = f"{_rel_display(sym.sch_path)} ({sym.ref})"

            if is_non_purchased_copper(sym.ref, sym.footprint, sym.in_bom, sym.dnp):
                continue

            if "SolderJumper" in sym.footprint:
                if not already_checked:
                    diags.append(
                        Diagnostic(
                            "warning",
                            "bom-nonpart-leak",
                            loc,
                            sym.ref,
                            f"Solder jumper {sym.ref} lacks 'in_bom no' / exclude_from_bom and exports into BOM CSV with empty LCSC.",
                        )
                    )
                continue

            # Check blacklisted MPN or Value even if LCSC is blank or changed.
            for candidate in (sym.mpn, sym.value):
                if candidate and candidate.upper() in blacklisted_mpns:
                    bkeys_list = blacklisted_mpns[candidate.upper()]
                    bkeys_str = ", ".join(bkeys_list)
                    reason = blacklist[bkeys_list[0]]["reason"]
                    if not already_checked:
                        diags.append(
                            Diagnostic(
                                "error",
                                "blacklisted-part",
                                loc,
                                candidate,
                                f"Schematic symbol {sym.ref} uses blacklisted part '{candidate}' ({bkeys_str}): {reason}",
                            )
                        )

            if not sym.lcsc:
                if not already_checked:
                    uentry = notes_index.get((vkey, sym.ref))
                    if sym.dnp:
                        detail = ""
                        if uentry is not None:
                            uissue = str(uentry.get("issue", "")).strip()
                            ucands = ", ".join(str(c) for c in uentry.get("candidates_blacklisted", []))
                            issue_tag = f" {uissue}" if uissue else ""
                            cands_tag = f"; blacklisted candidates: {ucands}" if ucands else ""
                            detail = f" [{format_use_site_status(uentry)}{issue_tag}{cands_tag}]"
                        diags.append(
                            Diagnostic(
                                "warning",
                                "missing-dnp-lcsc",
                                loc,
                                sym.ref,
                                f"DNP symbol {sym.ref} ({sym.value}) has an empty LCSC field{detail}.",
                            )
                        )
                    else:
                        diags.append(
                            Diagnostic(
                                "error",
                                "missing-fitted-lcsc",
                                loc,
                                sym.ref,
                                f"Fitted symbol {sym.ref} ({sym.value}) has an empty LCSC field.",
                            )
                        )
                    if uentry is not None:
                        exp_status = format_use_site_status(uentry)
                        exp_note = format_use_site_note(uentry)
                        if sym.part_status != exp_status or sym.part_note != exp_note:
                            diags.append(
                                Diagnostic(
                                    "error",
                                    "unsynced-schematic",
                                    loc,
                                    sym.ref,
                                    f"Symbol {sym.ref} use-site note properties out of sync with parts.json; run 'check_parts.py sync'.",
                                )
                            )
                continue

            if sym.lcsc in blacklisted_keys:
                if not already_checked:
                    reason = blacklist[sym.lcsc]["reason"]
                    diags.append(
                        Diagnostic(
                            "error",
                            "blacklisted-part",
                            loc,
                            sym.lcsc,
                            f"Schematic symbol {sym.ref} uses blacklisted LCSC '{sym.lcsc}': {reason}",
                        )
                    )
                continue

            if sym.lcsc not in parts:
                if not already_checked:
                    diags.append(
                        Diagnostic(
                            "error",
                            "unregistered-part",
                            loc,
                            sym.lcsc,
                            f"Schematic symbol {sym.ref} references unregistered LCSC '{sym.lcsc}'. Add it to hardware/parts.json.",
                        )
                    )
                continue

            part = parts[sym.lcsc]
            val_fp_to_lcsc[(sym.value, sym.footprint)].add(sym.lcsc)

            if not already_checked:
                exp_vals = list(part.get("expected_values", []))
                exp_fps = list(part.get("expected_footprints", []))
                if exp_vals and sym.value not in exp_vals:
                    diags.append(
                        Diagnostic(
                            "error",
                            "value-mismatch",
                            loc,
                            sym.value,
                            f"Symbol {sym.ref} ({sym.lcsc}) value '{sym.value}' disagrees with expected {exp_vals}.",
                        )
                    )
                if exp_fps and sym.footprint not in exp_fps:
                    diags.append(
                        Diagnostic(
                            "error",
                            "footprint-mismatch",
                            loc,
                            sym.footprint,
                            f"Symbol {sym.ref} ({sym.lcsc}) footprint '{sym.footprint}' disagrees with expected {exp_fps}.",
                        )
                    )

                # Verify synced hidden schematic properties match hardware/parts.json.
                exp_mpn = str(part.get("mpn", ""))
                exp_status = format_part_status(part)
                exp_note = format_part_note(part)
                if sym.mpn != exp_mpn or sym.part_status != exp_status or sym.part_note != exp_note:
                    diags.append(
                        Diagnostic(
                            "error",
                            "unsynced-schematic",
                            loc,
                            sym.ref,
                            f"Symbol {sym.ref} ({sym.lcsc}) hidden properties out of sync with parts.json; run 'check_parts.py sync'.",
                        )
                    )

        # Flag ambiguous schematic value / BOM comment reused across different LCSC parts on the same footprint.
        for (val, fp), lcscs in sorted(val_fp_to_lcsc.items()):
            if len(lcscs) > 1:
                sorted_lcscs = ", ".join(sorted(lcscs, key=_lcsc_sort_key))
                diags.append(
                    Diagnostic(
                        "warning",
                        "ambiguous-comment",
                        f"variant {vlabel}",
                        val,
                        f"Distinct LCSC parts ({sorted_lcscs}) share identical value/comment '{val}' on footprint '{fp}'.",
                    )
                )

        # Validate PCB footprints against blacklist, registry, and schematic.
        pcb_by_ref: dict[str, PcbFootprint] = {}
        for fp in pcb_all[vkey]:
            pcb_by_ref[fp.ref] = fp
            ploc = f"{_rel_display(fp.pcb_path)} ({fp.ref})"

            if fp.lcsc in blacklisted_keys:
                reason = blacklist[fp.lcsc]["reason"]
                diags.append(
                    Diagnostic(
                        "error",
                        "blacklisted-part",
                        ploc,
                        fp.lcsc,
                        f"PCB footprint {fp.ref} uses blacklisted LCSC '{fp.lcsc}': {reason}",
                    )
                )

            for candidate in (fp.mpn, fp.value):
                if candidate and candidate.upper() in blacklisted_mpns:
                    bkeys_list = blacklisted_mpns[candidate.upper()]
                    bkeys_str = ", ".join(bkeys_list)
                    reason = blacklist[bkeys_list[0]]["reason"]
                    diags.append(
                        Diagnostic(
                            "error",
                            "blacklisted-part",
                            ploc,
                            candidate,
                            f"PCB footprint {fp.ref} uses blacklisted part '{candidate}' ({bkeys_str}): {reason}",
                        )
                    )

            if is_non_purchased_copper(fp.ref, fp.fp_id, not fp.exclude_from_bom, fp.dnp):
                continue

            if "SolderJumper" in fp.fp_id:
                if fp.lcsc and fp.lcsc not in blacklisted_keys and fp.lcsc not in parts:
                    diags.append(
                        Diagnostic(
                            "error",
                            "unregistered-part",
                            ploc,
                            fp.lcsc,
                            f"PCB footprint {fp.ref} references unregistered LCSC '{fp.lcsc}'.",
                        )
                    )
                continue

            if fp.lcsc and fp.lcsc not in blacklisted_keys and fp.lcsc not in parts:
                diags.append(
                    Diagnostic(
                        "error",
                        "unregistered-part",
                        ploc,
                        fp.lcsc,
                        f"PCB footprint {fp.ref} references unregistered LCSC '{fp.lcsc}'. Add it to hardware/parts.json.",
                    )
                )

            sym = sch_by_ref.get(fp.ref)
            if sym is None:
                diags.append(
                    Diagnostic(
                        "error",
                        "pcb-schematic-mismatch",
                        ploc,
                        fp.ref,
                        f"PCB footprint {fp.ref} is not found in schematic for variant {vlabel}.",
                    )
                )
                continue

            if fp.value != sym.value:
                diags.append(
                    Diagnostic(
                        "error",
                        "pcb-schematic-mismatch",
                        ploc,
                        fp.ref,
                        f"PCB footprint {fp.ref} Value '{fp.value}' disagrees with schematic '{sym.value}'.",
                    )
                )
            if not _footprint_matches(fp.fp_id, sym.footprint):
                diags.append(
                    Diagnostic(
                        "error",
                        "pcb-schematic-mismatch",
                        ploc,
                        fp.ref,
                        f"PCB footprint {fp.ref} '{fp.fp_id}' disagrees with schematic '{sym.footprint}'.",
                    )
                )
            if fp.dnp != sym.dnp:
                diags.append(
                    Diagnostic(
                        "error",
                        "pcb-schematic-mismatch",
                        ploc,
                        fp.ref,
                        f"PCB footprint {fp.ref} DNP={fp.dnp} disagrees with schematic DNP={sym.dnp}.",
                    )
                )
            if sym.lcsc:
                if not fp.has_lcsc_prop:
                    # Pre-existing missing PCB LCSC properties are tracked in #53; warn here so
                    # `--strict` blocks pre-order until #53 restores schematic-PCB field parity.
                    diags.append(
                        Diagnostic(
                            "warning",
                            "missing-pcb-lcsc",
                            ploc,
                            fp.ref,
                            f"PCB footprint {fp.ref} is missing an LCSC property (tracked in #53; schematic has '{sym.lcsc}').",
                        )
                    )
                elif fp.lcsc != sym.lcsc:
                    diags.append(
                        Diagnostic(
                            "error",
                            "pcb-schematic-mismatch",
                            ploc,
                            fp.ref,
                            f"PCB footprint {fp.ref} LCSC '{fp.lcsc}' disagrees with schematic '{sym.lcsc}'.",
                        )
                    )
            else:
                if fp.lcsc:
                    diags.append(
                        Diagnostic(
                            "error",
                            "pcb-schematic-mismatch",
                            ploc,
                            fp.ref,
                            f"PCB footprint {fp.ref} LCSC '{fp.lcsc}' disagrees with empty schematic LCSC.",
                        )
                    )
                elif fp.dnp:
                    uentry = notes_index.get((vkey, fp.ref))
                    detail = ""
                    if uentry is not None:
                        uissue = str(uentry.get("issue", "")).strip()
                        ucands = ", ".join(str(c) for c in uentry.get("candidates_blacklisted", []))
                        issue_tag = f" {uissue}" if uissue else ""
                        cands_tag = f"; blacklisted candidates: {ucands}" if ucands else ""
                        detail = f" [{format_use_site_status(uentry)}{issue_tag}{cands_tag}]"
                    diags.append(
                        Diagnostic(
                            "warning",
                            "missing-dnp-lcsc",
                            ploc,
                            fp.ref,
                            f"DNP PCB footprint {fp.ref} ({fp.value}) has an empty LCSC field{detail}.",
                        )
                    )
                else:
                    diags.append(
                        Diagnostic(
                            "error",
                            "missing-fitted-lcsc",
                            ploc,
                            fp.ref,
                            f"Fitted PCB footprint {fp.ref} ({fp.value}) has an empty LCSC field.",
                        )
                    )

            registry_lcsc = fp.lcsc if fp.has_lcsc_prop else sym.lcsc
            if registry_lcsc in parts:
                part = parts[registry_lcsc]
                exp_vals = list(part.get("expected_values", []))
                exp_fps = list(part.get("expected_footprints", []))
                if exp_vals and fp.value not in exp_vals:
                    diags.append(
                        Diagnostic(
                            "error",
                            "value-mismatch",
                            ploc,
                            fp.value,
                            f"PCB footprint {fp.ref} ({registry_lcsc}) value '{fp.value}' disagrees with expected {exp_vals}.",
                        )
                    )
                if exp_fps and not any(_footprint_matches(fp.fp_id, efp) for efp in exp_fps):
                    diags.append(
                        Diagnostic(
                            "error",
                            "footprint-mismatch",
                            ploc,
                            fp.fp_id,
                            f"PCB footprint {fp.ref} ({registry_lcsc}) footprint '{fp.fp_id}' disagrees with expected {exp_fps}.",
                        )
                    )
                exp_mpn = str(part.get("mpn", ""))
                exp_status = format_part_status(part)
                exp_note = format_part_note(part)
                if fp.mpn != exp_mpn or fp.part_status != exp_status or fp.part_note != exp_note:
                    diags.append(
                        Diagnostic(
                            "error",
                            "unsynced-pcb",
                            ploc,
                            fp.ref,
                            f"PCB footprint {fp.ref} ({registry_lcsc}) hidden properties out of sync with parts.json; run 'check_parts.py sync'.",
                        )
                    )
            elif not registry_lcsc:
                uentry = notes_index.get((vkey, fp.ref))
                if uentry is not None:
                    exp_status = format_use_site_status(uentry)
                    exp_note = format_use_site_note(uentry)
                    if fp.part_status != exp_status or fp.part_note != exp_note:
                        diags.append(
                            Diagnostic(
                                "error",
                                "unsynced-pcb",
                                ploc,
                                fp.ref,
                                f"PCB footprint {fp.ref} use-site note properties out of sync with parts.json; run 'check_parts.py sync'.",
                            )
                        )

        for ref, sym in sorted(sch_by_ref.items(), key=lambda kv: _ref_sort_key(kv[0])):
            if is_non_purchased_copper(sym.ref, sym.footprint, sym.in_bom, sym.dnp):
                continue
            if ref not in pcb_by_ref:
                diags.append(
                    Diagnostic(
                        "error",
                        "pcb-schematic-mismatch",
                        f"variant {vlabel} ({ref})",
                        ref,
                        f"Schematic component {ref} is missing from variant {vlabel} PCB.",
                    )
                )

        # Cross-check committed BOM CSV against schematic and registry.
        bom_by_ref: dict[str, BomItem] = {}
        for item in bom_all[vkey]:
            bom_by_ref[item.ref] = item
            bloc = f"{_rel_display(item.bom_path)}:{item.line} ({item.ref})"

            if item.comment and item.comment.upper() in blacklisted_mpns:
                bkeys_list = blacklisted_mpns[item.comment.upper()]
                bkeys_str = ", ".join(bkeys_list)
                reason = blacklist[bkeys_list[0]]["reason"]
                diags.append(
                    Diagnostic(
                        "error",
                        "blacklisted-part",
                        bloc,
                        item.comment,
                        f"BOM row for {item.ref} uses blacklisted part '{item.comment}' ({bkeys_str}): {reason}",
                    )
                )

            if item.lcsc in blacklisted_keys:
                reason = blacklist[item.lcsc]["reason"]
                diags.append(
                    Diagnostic(
                        "error",
                        "blacklisted-part",
                        bloc,
                        item.lcsc,
                        f"BOM row for {item.ref} uses blacklisted LCSC '{item.lcsc}': {reason}",
                    )
                )
            elif item.lcsc and item.lcsc not in parts:
                diags.append(
                    Diagnostic(
                        "error",
                        "unregistered-part",
                        bloc,
                        item.lcsc,
                        f"BOM row for {item.ref} references unregistered LCSC '{item.lcsc}'.",
                    )
                )
            elif item.lcsc in parts:
                part = parts[item.lcsc]
                exp_vals = list(part.get("expected_values", []))
                exp_fps = list(part.get("expected_footprints", []))
                if exp_vals and item.comment not in exp_vals:
                    diags.append(
                        Diagnostic(
                            "error",
                            "value-mismatch",
                            bloc,
                            item.comment,
                            f"BOM row {item.ref} ({item.lcsc}) Comment '{item.comment}' disagrees with expected {exp_vals}.",
                        )
                    )
                if exp_fps and item.footprint not in exp_fps:
                    diags.append(
                        Diagnostic(
                            "error",
                            "footprint-mismatch",
                            bloc,
                            item.footprint,
                            f"BOM row {item.ref} ({item.lcsc}) Footprint '{item.footprint}' disagrees with expected {exp_fps}.",
                        )
                    )
            elif not item.dnp and "SolderJumper" not in item.footprint:
                diags.append(
                    Diagnostic(
                        "error",
                        "missing-fitted-lcsc",
                        bloc,
                        item.ref,
                        f"Non-DNP BOM row {item.ref} ({item.comment}) has an empty LCSC field.",
                    )
                )
            elif item.dnp:
                uentry = notes_index.get((vkey, item.ref))
                detail = ""
                if uentry is not None:
                    uissue = str(uentry.get("issue", "")).strip()
                    ucands = ", ".join(str(c) for c in uentry.get("candidates_blacklisted", []))
                    issue_tag = f" {uissue}" if uissue else ""
                    cands_tag = f"; blacklisted candidates: {ucands}" if ucands else ""
                    detail = f" [{format_use_site_status(uentry)}{issue_tag}{cands_tag}]"
                diags.append(
                    Diagnostic(
                        "warning",
                        "missing-dnp-lcsc",
                        bloc,
                        item.ref,
                        f"DNP BOM row {item.ref} ({item.comment}) has an empty LCSC field{detail}.",
                    )
                )

            sym = sch_by_ref.get(item.ref)
            if sym is None:
                diags.append(
                    Diagnostic(
                        "error",
                        "bom-schematic-mismatch",
                        bloc,
                        item.ref,
                        f"BOM designator {item.ref} not found in schematic for variant {vlabel}.",
                    )
                )
            else:
                if (
                    item.comment != sym.value
                    or item.footprint != sym.footprint
                    or item.lcsc != sym.lcsc
                    or item.dnp != sym.dnp
                ):
                    diags.append(
                        Diagnostic(
                            "error",
                            "bom-schematic-mismatch",
                            bloc,
                            item.ref,
                            f"BOM row for {item.ref} disagrees with schematic (val/fp/lcsc/dnp).",
                        )
                    )

        # Ensure every BOM-eligible schematic symbol is present in committed BOM CSV.
        for ref, sym in sorted(sch_by_ref.items(), key=lambda kv: _ref_sort_key(kv[0])):
            if is_non_purchased_copper(sym.ref, sym.footprint, sym.in_bom, sym.dnp):
                continue
            if not sym.in_bom and not sym.dnp:
                continue
            if ref not in bom_by_ref:
                diags.append(
                    Diagnostic(
                        "error",
                        "bom-schematic-mismatch",
                        f"variant {vlabel} ({ref})",
                        ref,
                        f"Schematic component {ref} is missing from committed BOM CSV.",
                    )
                )

    # Verify hardware/parts.md generated registry block is in sync.
    if check_parts_md and parts_md_path.exists():
        expected_block = render_parts_markdown_block(registry, all_vkeys, sch_all)
        md_text = parts_md_path.read_text(encoding="utf-8")
        start = md_text.find(BEGIN_MARKER)
        end = md_text.find(END_MARKER)
        if start < 0 or end < 0 or end < start:
            diags.append(
                Diagnostic(
                    "error",
                    "unsynced-parts-md",
                    _rel_display(parts_md_path),
                    "GENERATED_BLOCK",
                    "hardware/parts.md is missing generated part-registry markers; run 'check_parts.py sync'.",
                )
            )
        else:
            actual_block = md_text[start : end + len(END_MARKER)]
            if actual_block != expected_block:
                diags.append(
                    Diagnostic(
                        "error",
                        "unsynced-parts-md",
                        _rel_display(parts_md_path),
                        "GENERATED_BLOCK",
                        "hardware/parts.md generated part registry is out of sync with hardware/parts.json; run 'check_parts.py sync'.",
                    )
                )

    return diags


def cmd_check(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hardware_dir = args.manifest.resolve().parents[1]
    selected = resolve_variants(manifest, args.variant)

    diags = validate_all(
        registry=registry,
        manifest=manifest,
        hardware_dir=hardware_dir,
        parts_path=args.parts,
        parts_md_path=args.parts_md,
        part_specs_dir=args.part_specs_dir,
        selected_variants=selected,
        check_parts_md=not args.no_parts_md,
    )

    errors = [d for d in diags if d.severity == "error"]
    warnings = [d for d in diags if d.severity == "warning"]
    failed = bool(errors) or (args.strict and bool(warnings))

    if args.json:
        print(
            json.dumps(
                {
                    "ok": not failed,
                    "strict": args.strict,
                    "variants": selected,
                    "active_parts": len(registry.get("parts", {})),
                    "blacklisted_parts": len(registry.get("blacklist", {})),
                    "error_count": len(errors),
                    "warning_count": len(warnings),
                    "diagnostics": [d.to_dict() for d in diags],
                },
                indent=2,
            )
        )
    else:
        for d in errors:
            print(f"ERROR   [{d.rule}] {d.location}: {d.message}", file=sys.stderr)
        for d in warnings:
            print(f"WARNING [{d.rule}] {d.location}: {d.message}")
        status_word = "FAILED" if failed else "OK"
        print(
            f"{status_word}: checked {len(registry.get('parts', {}))} registered parts and "
            f"{len(registry.get('blacklist', {}))} blacklisted entries across "
            f"{', '.join(selected)} ({len(errors)} error(s), {len(warnings)} warning(s)"
            f"{', strict mode' if args.strict else ''})."
        )
    return 1 if failed else 0


def cmd_sync(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hardware_dir = args.manifest.resolve().parents[1]
    selected = resolve_variants(manifest, args.variant)
    all_vkeys = list(manifest["variants"].keys())

    changed_files: list[str] = []
    total_syms = 0
    total_fps = 0

    if not args.no_schematics:
        sch_owners = map_schematic_variants(manifest, hardware_dir)
        target_schs: list[tuple[Path, str]] = []
        seen_paths: set[Path] = set()
        for vkey in selected:
            vcfg = manifest["variants"][vkey]
            root_sch = hardware_dir / vcfg["folder"] / f"{vcfg['stem']}.kicad_sch"
            if root_sch.exists() and root_sch not in seen_paths:
                seen_paths.add(root_sch)
                target_schs.append((root_sch, "root"))
            for mname in vcfg["modules"]:
                sch_path = hardware_dir / manifest["modules"][mname]["sch_file"]
                if sch_path not in seen_paths:
                    seen_paths.add(sch_path)
                    target_schs.append((sch_path, mname))

        for sch_path, module in target_schs:
            owners = sch_owners.get(sch_path.resolve(), [])
            changed, sym_count = sync_schematic_file(
                sch_path, module, registry, sch_variants=owners, dry_run=args.dry_run
            )
            if changed:
                changed_files.append(_rel_display(sch_path))
                total_syms += sym_count

    # Load schematics after schematic sync so PCB sync and parts.md see current schematic state.
    sch_all = collect_variant_schematics(manifest, hardware_dir, all_vkeys)

    if not args.no_pcbs:
        for vkey in selected:
            vcfg = manifest["variants"][vkey]
            pcb_path = hardware_dir / vcfg["folder"] / f"{vcfg['stem']}.kicad_pcb"
            if pcb_path.exists():
                changed, fp_count = sync_pcb_file(
                    pcb_path, vkey, sch_all[vkey], registry, dry_run=args.dry_run
                )
                if changed:
                    changed_files.append(_rel_display(pcb_path))
                    total_fps += fp_count

    if not args.no_parts_md:
        rendered = render_parts_markdown_block(registry, all_vkeys, sch_all)
        if sync_parts_markdown(args.parts_md, rendered, dry_run=args.dry_run):
            changed_files.append(_rel_display(args.parts_md))

    verb = "Would update" if args.dry_run else "Updated"
    if changed_files:
        print(
            f"{verb} {len(changed_files)} file(s) "
            f"({total_syms} schematic symbol(s), {total_fps} PCB footprint(s)):"
        )
        for f in changed_files:
            print(f"  - {f}")
    else:
        print("Already in sync (0 file changes).")
    return 0


def cmd_blacklist(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hardware_dir = args.manifest.resolve().parents[1]

    lcsc = (args.lcsc or "").strip().upper()
    mpn = (args.mpn or "").strip()
    if not lcsc and not mpn:
        raise ValueError("Provide --lcsc (preferred) or --mpn to blacklist a part.")
    if lcsc and not LCSC_RE.match(lcsc):
        raise ValueError(f"Invalid LCSC number '{lcsc}'; expected format C12345.")

    key = lcsc or mpn
    parts = registry.setdefault("parts", {})
    blacklist = registry.setdefault("blacklist", {})

    moved_from_active = False
    if key in parts:
        existing = parts.pop(key)
        if not mpn:
            mpn = str(existing.get("mpn", ""))
        moved_from_active = True

    blacklist[key] = {
        "mpn": mpn or "unknown",
        "reason": args.reason.strip(),
        "issue": (args.issue or "").strip(),
        "replaced_by": (args.replaced_by or "").strip(),
    }

    # Keep parts and blacklist keys deterministically sorted.
    registry["parts"] = {k: parts[k] for k in sorted(parts.keys(), key=_lcsc_sort_key)}
    registry["blacklist"] = {k: blacklist[k] for k in sorted(blacklist.keys(), key=_lcsc_sort_key)}

    if not args.dry_run:
        save_json(args.parts, registry)

    action = "Would blacklist" if args.dry_run else "Blacklisted"
    origin = " (moved from active parts)" if moved_from_active else ""
    print(f"{action} {key} ({mpn or 'unknown'}){origin}: {args.reason.strip()}")

    # Report any current board use sites (schematic or PCB) impacted by this blacklist entry.
    all_vkeys = list(manifest["variants"].keys())
    sch_all = collect_variant_schematics(manifest, hardware_dir, all_vkeys)
    pcb_all = collect_variant_pcbs(manifest, hardware_dir, all_vkeys)
    hits: list[str] = []
    seen_hits: set[str] = set()
    for vkey in all_vkeys:
        vlabel = VARIANT_LABELS.get(vkey, vkey)
        for sym in sch_all[vkey]:
            if (lcsc and sym.lcsc == lcsc) or (mpn and mpn.upper() in (sym.mpn.upper(), sym.value.upper())):
                tag = f"{vlabel}:{sym.ref}"
                if tag not in seen_hits:
                    seen_hits.add(tag)
                    hits.append(tag)
        for fp in pcb_all[vkey]:
            if (lcsc and fp.lcsc == lcsc) or (mpn and mpn.upper() in (fp.mpn.upper(), fp.value.upper())):
                tag = f"{vlabel}:{fp.ref}"
                if tag not in seen_hits:
                    seen_hits.add(tag)
                    hits.append(tag)
    if hits:
        print(f"Impacted board use sites (will fail 'check_parts.py check'): {', '.join(hits)}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hardware_dir = args.manifest.resolve().parents[1]
    all_vkeys = list(manifest["variants"].keys())
    sch_all = collect_variant_schematics(manifest, hardware_dir, all_vkeys)

    query = args.target.strip()
    parts = registry.get("parts", {})
    use_site_notes = registry.get("use_site_notes", {})
    notes_index = index_use_site_notes(registry)
    blacklist = registry.get("blacklist", {})

    # Resolve reference designator queries (e.g. FL801, FL802, L701, C311) or variant:ref (e.g. b107:FL802).
    ref_matches: list[tuple[str, SchSymbol]] = []
    if ":" in query:
        qv, qref = query.split(":", 1)
        for vkey in all_vkeys:
            if vkey.lower() == qv.lower() or VARIANT_LABELS.get(vkey, "").lower() == qv.lower():
                for sym in sch_all[vkey]:
                    if sym.ref.upper() == qref.upper():
                        ref_matches.append((vkey, sym))
    else:
        for vkey in all_vkeys:
            for sym in sch_all[vkey]:
                if sym.ref.upper() == query.upper():
                    ref_matches.append((vkey, sym))

    matched_keys: list[str] = []
    printed_use_site = False
    if query.upper() in parts or query.upper() in blacklist:
        matched_keys.append(query.upper())
    elif ref_matches:
        printed_use_site = True
        for vkey, sym in ref_matches:
            vlabel = VARIANT_LABELS.get(vkey, vkey)
            print(
                f"Use site {vlabel}:{sym.ref} | Value={sym.value!r} | Footprint={sym.footprint!r} | "
                f"LCSC={sym.lcsc or '(empty)'} | DNP={sym.dnp}"
            )
            if sym.lcsc and sym.lcsc not in matched_keys:
                matched_keys.append(sym.lcsc)
            uentry = notes_index.get((vkey, sym.ref))
            if uentry is not None:
                print(f"  Use-site status: {format_use_site_status(uentry)}")
                if uentry.get("issue"):
                    print(f"  Issue:           {uentry.get('issue')}")
                print(f"  Note:            {uentry.get('note', '')}")
                cands = [str(c).strip() for c in uentry.get("candidates_blacklisted", []) if str(c).strip()]
                if cands:
                    print(f"  Blacklisted candidates: {', '.join(cands)}")
                    for cand in cands:
                        if cand not in matched_keys:
                            matched_keys.append(cand)
        if not matched_keys:
            return 0
    else:
        q_low = query.lower()
        for k, entry in parts.items():
            if q_low in str(entry.get("mpn", "")).lower() or q_low in str(entry.get("spec", "")).lower():
                matched_keys.append(k)
        for k, entry in blacklist.items():
            if q_low in str(entry.get("mpn", "")).lower() or q_low in str(entry.get("reason", "")).lower():
                if k not in matched_keys:
                    matched_keys.append(k)
        for ukey, uentry in (use_site_notes.items() if isinstance(use_site_notes, dict) else []):
            if not isinstance(uentry, dict):
                continue
            if (
                q_low in ukey.lower()
                or q_low in str(uentry.get("note", "")).lower()
                or q_low in str(uentry.get("status", "")).lower()
            ):
                printed_use_site = True
                print(f"[{ukey}] USE-SITE NOTE — {format_use_site_status(uentry)}")
                if uentry.get("issue"):
                    print(f"  Issue:         {uentry.get('issue')}")
                print(f"  Note:          {uentry.get('note', '')}")
                cands = [str(c).strip() for c in uentry.get("candidates_blacklisted", []) if str(c).strip()]
                if cands:
                    print(f"  Blacklisted candidates: {', '.join(cands)}")
                    for cand in cands:
                        if cand not in matched_keys:
                            matched_keys.append(cand)

    if not matched_keys and not printed_use_site:
        print(f"No matching part, blacklist entry, or designator found for '{query}'.", file=sys.stderr)
        return 1

    for key in matched_keys:
        if key in parts:
            p = parts[key]
            uses = _format_use_sites_cell(key, all_vkeys, sch_all)
            print(f"[{key}] ACTIVE — {p.get('manufacturer', '')} {p.get('mpn', '')}")
            print(f"  Spec:          {p.get('spec', '')}")
            print(f"  Values:        {p.get('expected_values', [])}")
            print(f"  Footprints:    {p.get('expected_footprints', [])}")
            print(f"  Datasheet:     {p.get('datasheet', '')} (match: {p.get('datasheet_match', '')})")
            print(f"  Online check:  {p.get('online_verification', '')} (sources: {p.get('sources_checked', [])})")
            print(f"  Use sites:     {uses}")
            for idx, c in enumerate(p.get("conflicts", []), start=1):
                print(f"  Conflict #{idx}:  {c.get('resolution', '')} [resolved: {c.get('resolved_spec', '')}]")
                for sname, sdesc in c.get("sources", {}).items():
                    print(f"    - {sname}: {sdesc}")
            for idx, fl in enumerate(p.get("flags", []), start=1):
                issue_str = f" ({fl.get('issue')})" if fl.get("issue") else ""
                print(f"  Flag #{idx}{issue_str}:     [{fl.get('rule', '')}] {fl.get('note', '')}")
        elif key in blacklist:
            b = blacklist[key]
            print(f"[{key}] BLACKLISTED — {b.get('mpn', '')}")
            print(f"  Reason:        {b.get('reason', '')}")
            if b.get("issue"):
                print(f"  Issue:         {b.get('issue')}")
            if b.get("replaced_by"):
                print(f"  Replaced by:   {b.get('replaced_by')}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--parts",
        type=Path,
        default=DEFAULT_PARTS_PATH,
        help="Path to hardware/parts.json",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to hardware/modules/manifest.json",
    )
    parser.add_argument(
        "--parts-md",
        type=Path,
        default=DEFAULT_PARTS_MD_PATH,
        help="Path to hardware/parts.md",
    )
    parser.add_argument(
        "--part-specs-dir",
        type=Path,
        default=DEFAULT_PART_SPECS_DIR,
        help="Path to docs/reference/part-specs/",
    )

    sub = parser.add_subparsers(dest="command")

    p_check = sub.add_parser("check", help="Lint/DRC parts, schematics, PCB footprints, BOMs, datasheets, and blacklist")
    p_check.add_argument("--variant", choices=["a455", "b107", "cdc"], help="Check a single variant")
    p_check.add_argument(
        "--strict",
        action="store_true",
        help="Fail with exit code 1 on warnings (online-unverified, flagged parts, non-exact datasheets, etc.)",
    )
    p_check.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    p_check.add_argument("--no-parts-md", action="store_true", help="Skip checking hardware/parts.md sync")

    p_sync = sub.add_parser(
        "sync",
        help="Sync canonical hidden part metadata into .kicad_sch files, .kicad_pcb footprints, and hardware/parts.md",
    )
    p_sync.add_argument("--variant", choices=["a455", "b107", "cdc"], help="Sync schematics and PCB for a single variant")
    p_sync.add_argument("--dry-run", action="store_true", help="Report planned changes without writing files")
    p_sync.add_argument("--no-schematics", action="store_true", help="Skip updating .kicad_sch symbol properties")
    p_sync.add_argument("--no-pcbs", action="store_true", help="Skip updating .kicad_pcb footprint properties")
    p_sync.add_argument("--no-parts-md", action="store_true", help="Skip updating hardware/parts.md")

    p_bl = sub.add_parser("blacklist", help="Mark a part as bad/blacklisted in hardware/parts.json")
    p_bl.add_argument("--lcsc", help="LCSC part number to blacklist (e.g. C1604)")
    p_bl.add_argument("--mpn", help="Manufacturer part number (optional if --lcsc is already in parts.json)")
    p_bl.add_argument("--reason", required=True, help="Objective reason the part must not be used")
    p_bl.add_argument("--issue", default="", help="Related GitHub issue reference (e.g. #74)")
    p_bl.add_argument("--replaced-by", default="", help="Replacement LCSC number, if any")
    p_bl.add_argument("--dry-run", action="store_true", help="Preview without modifying hardware/parts.json")

    p_show = sub.add_parser("show", help="Show spec, verification state, conflicts, flags, or blacklist info")
    p_show.add_argument("target", help="LCSC number (e.g. C1002), reference designator (e.g. L701), or MPN query")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    # Allow running without a subcommand to default to `check`.
    raw_argv = sys.argv[1:] if argv is None else argv
    if not raw_argv or raw_argv[0].startswith("-"):
        # Insert 'check' only if no subcommand appears after top-level options.
        subcommands = {"check", "sync", "blacklist", "show", "-h", "--help"}
        if not any(tok in subcommands for tok in raw_argv):
            raw_argv = [*raw_argv, "check"]
    args = parser.parse_args(raw_argv)

    if args.command == "check":
        return cmd_check(args)
    if args.command == "sync":
        return cmd_sync(args)
    if args.command == "blacklist":
        return cmd_blacklist(args)
    if args.command == "show":
        return cmd_show(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
