#!/usr/bin/env python3
"""Part specification registry linter, parts.md table sync, and blacklist enforcer.

Manages hardware/parts.json as the single design-scoped source of truth for
active parts, archived verified parts, verification sources, settled source
conflicts, notes, and blacklisted parts across Dogtra 1900S capture-board
variants without mutating KiCad .kicad_sch or .kicad_pcb files.

Subcommands:
  check      Validate hardware/parts.json, schematics, PCB footprints, BOM CSVs,
             local datasheets, and hardware/parts.md (default).
  sync       Regenerate the active, archived, and blacklist tables in hardware/parts.md.
  blacklist  Mark an LCSC number (or MPN) as blacklisted in hardware/parts.json.
  show       Inspect specs, use sites, sources, conflicts, notes, archived status,
             or blacklist status for an LCSC number, reference designator, or MPN.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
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

LOCAL_ONLY_SOURCES = {"local_datasheet"}
# Primary online sources for JLCPCB / PCBWay pre-assembly mapped to independence groups.
# LCSC and JLCPCB share one catalog group, so verification requires >=2 distinct groups
# (typically lcsc/jlcpcb + manufacturer_datasheet, or pcbway + manufacturer_datasheet).
ONLINE_SOURCE_GROUPS: dict[str, str] = {
    "lcsc": "jlcpcb_lcsc",
    "jlcpcb": "jlcpcb_lcsc",
    "pcbway": "pcbway",
    "manufacturer_datasheet": "manufacturer",
    "manufacturer_page": "manufacturer",
}
VALID_SOURCES = LOCAL_ONLY_SOURCES | set(ONLINE_SOURCE_GROUPS.keys())
CONFLICT_SOURCE_BASES = VALID_SOURCES | {"manufacturer"}

LCSC_RE = re.compile(r"^C[0-9]+$")
NON_PART_REF_PREFIXES = ("TP", "AE", "H", "#")
VARIANT_LABELS = {"a455": "A", "biq": "B", "both": "both-fitted"}
RETIRED_VARIANT_LABELS = {"b107": "B (retired 10.7 MHz)", "cdc": "C (deleted)"}
ALL_VARIANT_LABELS = {**VARIANT_LABELS, **RETIRED_VARIANT_LABELS}

BEGIN_MARKER = "<!-- BEGIN GENERATED PART REGISTRY (managed by hardware/tools/check_parts.py sync) -->"
END_MARKER = "<!-- END GENERATED PART REGISTRY -->"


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


@dataclass(frozen=True)
class SchSymbol:
    sch_path: Path
    ref: str
    value: str
    footprint: str
    lcsc: str
    mpn: str
    dnp: bool
    in_bom: bool


@dataclass(frozen=True)
class PcbFootprint:
    pcb_path: Path
    fp_id: str
    ref: str
    value: str
    lcsc: str
    has_lcsc_prop: bool
    mpn: str
    dnp: bool
    exclude_from_bom: bool


@dataclass(frozen=True)
class BomItem:
    bom_path: Path
    line: int
    ref: str
    comment: str
    footprint: str
    lcsc: str
    dnp: bool


def _lcsc_sort_key(code: str) -> tuple[int, int, str]:
    return (0, int(code[1:]), code) if LCSC_RE.match(code) else (1, 0, code)


def _ref_sort_key(ref: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)(.*)$", ref)
    return (m.group(1), int(m.group(2)), m.group(3)) if m else (ref, 0, "")


def _rel_display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _unescape_kicad_string(raw: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(raw):
        if raw[i] == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            out.append({"n": "\n", "r": "\r", "t": "\t"}.get(nxt, nxt))
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return "".join(out)


def _find_matching_paren(text: str, start: int) -> int:
    if start >= len(text) or text[start] != "(":
        raise ValueError(f"Expected '(' at offset {start}")
    depth, i, n, in_str = 1, start + 1, len(text), False
    while i < n and depth > 0:
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        i += 1
    if depth != 0:
        raise ValueError(f"Unbalanced S-expression at offset {start}")
    return i - 1


def _scan_atoms(text: str, start: int, end: int, limit: int = 6) -> list[tuple[str, bool]]:
    """Return leading `(value, is_quoted)` atom tokens inside `(...)` before any nested `(`."""
    atoms: list[tuple[str, bool]] = []
    i = start + 1
    while i < end and len(atoms) < limit:
        while i < end and text[i].isspace():
            i += 1
        if i >= end or text[i] in ("(", ")"):
            break
        if text[i] == '"':
            j = i + 1
            while j < end and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            if j >= end:
                raise ValueError(f"Unterminated string literal at offset {i}")
            atoms.append((_unescape_kicad_string(text[i + 1 : j]), True))
            i = j + 1
        else:
            j = i
            while j < end and not text[j].isspace() and text[j] not in ("(", ")"):
                j += 1
            atoms.append((text[i:j], False))
            i = j
    return atoms


def _iter_children(text: str, start: int, end: int) -> list[tuple[int, int, str]]:
    """Return `(child_start, child_end, head)` for every direct child S-expression."""
    children: list[tuple[int, int, str]] = []
    i, in_str = start + 1, False
    while i < end:
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
        elif ch == '"':
            in_str = True
            i += 1
        elif ch == "(":
            c_end = _find_matching_paren(text, i)
            head_tok = _scan_atoms(text, i, c_end, limit=1)
            children.append((i, c_end, head_tok[0][0] if head_tok else ""))
            i = c_end + 1
        else:
            i += 1
    return children


def _extract_property(text: str, start: int, end: int) -> tuple[str, str] | None:
    toks = _scan_atoms(text, start, end, limit=4)
    if len(toks) >= 4 and toks[1] == ("private", False):
        return (toks[2][0], toks[3][0])
    if len(toks) >= 3:
        return (toks[1][0], toks[2][0])
    return None


def parse_schematic(sch_path: Path) -> list[SchSymbol]:
    text = sch_path.read_text(encoding="utf-8")
    root_start = text.find("(")
    if root_start < 0:
        raise ValueError(f"Invalid schematic file: {sch_path}")
    root_end = _find_matching_paren(text, root_start)
    symbols: list[SchSymbol] = []
    for c_start, c_end, head in _iter_children(text, root_start, root_end):
        if head != "symbol":
            continue
        kids = _iter_children(text, c_start, c_end)
        if not any(kh == "lib_id" for _, _, kh in kids):
            continue
        props: dict[str, str] = {}
        dnp, in_bom = False, True
        for ks, ke, kh in kids:
            if kh == "property":
                kv = _extract_property(text, ks, ke)
                if kv:
                    props[kv[0]] = kv[1]
            elif kh == "dnp":
                toks = _scan_atoms(text, ks, ke, limit=2)
                dnp = len(toks) >= 2 and toks[1][0] == "yes"
            elif kh == "in_bom":
                toks = _scan_atoms(text, ks, ke, limit=2)
                in_bom = not (len(toks) >= 2 and toks[1][0] == "no")
        ref = props.get("Reference", "")
        if not ref or ref.startswith("#"):
            continue
        symbols.append(
            SchSymbol(
                sch_path=sch_path,
                ref=ref,
                value=props.get("Value", ""),
                footprint=props.get("Footprint", ""),
                lcsc=props.get("LCSC", "").strip(),
                mpn=props.get("MPN", "").strip(),
                dnp=dnp,
                in_bom=in_bom,
            )
        )
    return symbols


def parse_pcb(pcb_path: Path) -> list[PcbFootprint]:
    text = pcb_path.read_text(encoding="utf-8")
    root_start = text.find("(")
    if root_start < 0:
        raise ValueError(f"Invalid PCB file: {pcb_path}")
    root_end = _find_matching_paren(text, root_start)
    footprints: list[PcbFootprint] = []
    for c_start, c_end, head in _iter_children(text, root_start, root_end):
        if head != "footprint":
            continue
        fp_toks = _scan_atoms(text, c_start, c_end, limit=2)
        fp_id = fp_toks[1][0] if len(fp_toks) >= 2 else ""
        props: dict[str, str] = {}
        dnp, excl_bom = False, False
        for ks, ke, kh in _iter_children(text, c_start, c_end):
            if kh == "property":
                kv = _extract_property(text, ks, ke)
                if kv:
                    props[kv[0]] = kv[1]
            elif kh == "attr":
                words = {t[0] for t in _scan_atoms(text, ks, ke, limit=12)[1:]}
                dnp = "dnp" in words
                excl_bom = "exclude_from_bom" in words
        ref = props.get("Reference", "")
        if not ref or ref.startswith("#"):
            continue
        footprints.append(
            PcbFootprint(
                pcb_path=pcb_path,
                fp_id=fp_id,
                ref=ref,
                value=props.get("Value", ""),
                lcsc=props.get("LCSC", "").strip(),
                has_lcsc_prop="LCSC" in props,
                mpn=props.get("MPN", "").strip(),
                dnp=dnp,
                exclude_from_bom=excl_bom,
            )
        )
    return footprints


def collect_schematics(manifest: dict[str, Any], hw_dir: Path, vkeys: list[str]) -> dict[str, list[SchSymbol]]:
    cache: dict[Path, list[SchSymbol]] = {}
    out: dict[str, list[SchSymbol]] = {}
    for vk in vkeys:
        vcfg = manifest["variants"][vk]
        syms: list[SchSymbol] = []
        paths = [hw_dir / vcfg["folder"] / f"{vcfg['stem']}.kicad_sch"] + [
            hw_dir / manifest["modules"][m]["sch_file"] for m in vcfg["modules"]
        ]
        for path in paths:
            if path.exists():
                if path not in cache:
                    cache[path] = parse_schematic(path)
                syms.extend(cache[path])
        out[vk] = syms
    return out


def collect_pcbs(manifest: dict[str, Any], hw_dir: Path, vkeys: list[str]) -> dict[str, list[PcbFootprint]]:
    out: dict[str, list[PcbFootprint]] = {}
    for vk in vkeys:
        vcfg = manifest["variants"][vk]
        pcb_path = hw_dir / vcfg["folder"] / f"{vcfg['stem']}.kicad_pcb"
        if not pcb_path.exists():
            raise FileNotFoundError(f"PCB file not found: {pcb_path}")
        out[vk] = parse_pcb(pcb_path)
    return out


def collect_boms(manifest: dict[str, Any], hw_dir: Path, vkeys: list[str]) -> dict[str, list[BomItem]]:
    out: dict[str, list[BomItem]] = {}
    for vk in vkeys:
        vcfg = manifest["variants"][vk]
        bom_path = hw_dir / vcfg["folder"] / "fab" / f"{vcfg['stem']}-BOM.csv"
        if not bom_path.exists():
            raise FileNotFoundError(f"BOM CSV not found: {bom_path}")
        items: list[BomItem] = []
        with bom_path.open("r", encoding="utf-8-sig", newline="") as f:
            for lineno, row in enumerate(csv.DictReader(f), start=2):
                refs = [r.strip() for r in (row.get("Designator") or "").split(",") if r.strip()]
                for ref in refs:
                    items.append(
                        BomItem(
                            bom_path=bom_path,
                            line=lineno,
                            ref=ref,
                            comment=(row.get("Comment") or "").strip(),
                            footprint=(row.get("Footprint") or "").strip(),
                            lcsc=(row.get("LCSC") or "").strip(),
                            dnp=bool((row.get("DNP") or "").strip()),
                        )
                    )
        out[vk] = items
    return out


def is_non_purchased_copper(ref: str, footprint: str, in_bom: bool, dnp: bool) -> bool:
    if ref.startswith(NON_PART_REF_PREFIXES):
        return True
    if any(tag in footprint for tag in ("ANT_LOOP", "WIRE_PAD", "TESTPAD")):
        return True
    return "SolderJumper" in footprint and not in_bom and not dnp


def _footprint_matches(pcb_fp: str, expected_fp: str) -> bool:
    return pcb_fp == expected_fp if ":" in pcb_fp else pcb_fp == expected_fp.split(":", 1)[-1]


def _parse_sources_field(raw: Any) -> tuple[list[str], str | None]:
    """Normalize optional `sources` (list of names or dict of name -> ref/URL)."""
    if raw is None:
        return ([], None)
    if isinstance(raw, list):
        if any(not isinstance(s, str) or not s.strip() for s in raw):
            return ([], "'sources' list must contain non-empty strings.")
        return ([s.strip().lower() for s in raw], None)
    if isinstance(raw, dict):
        if any(not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip() for k, v in raw.items()):
            return ([], "'sources' object must map non-empty source names to non-empty references/URLs.")
        return ([k.strip().lower() for k in raw], None)
    return ([], "'sources' must be a list of source names or an object mapping source -> reference.")


def _index_blacklist_for(blacklist: dict[str, Any]) -> dict[tuple[str, str], list[str]]:
    by_site: dict[tuple[str, str], list[str]] = defaultdict(list)
    for bkey in sorted(blacklist.keys(), key=_lcsc_sort_key):
        entry = blacklist[bkey]
        if isinstance(entry, dict) and isinstance(entry.get("for"), str) and ":" in entry["for"]:
            vk, ref = entry["for"].split(":", 1)
            by_site[(vk.strip(), ref.strip())].append(bkey)
    return by_site


def _dnp_blacklist_detail(vkey: str, ref: str, bl_for: dict[tuple[str, str], list[str]], blacklist: dict[str, Any]) -> str:
    cands = bl_for.get((vkey, ref), [])
    if not cands:
        return ""
    issues = sorted({str(blacklist[c].get("issue", "")).strip() for c in cands if str(blacklist[c].get("issue", "")).strip()})
    tag = f" ({', '.join(issues)})" if issues else ""
    return f" [blacklisted candidates{tag}: {', '.join(cands)}]"


def check_registry(
    registry: dict[str, Any],
    parts_path: Path,
    part_specs_dir: Path,
    all_vkeys: list[str],
    diags: list[Diagnostic],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, list[str]]]:
    parts_rel = _rel_display(parts_path)
    parts = registry.get("parts")
    archived = registry.get("archived", {})
    blacklist = registry.get("blacklist")
    if not isinstance(parts, dict) or not isinstance(blacklist, dict) or not isinstance(archived, dict):
        diags.append(
            Diagnostic(
                "error",
                "schema-error",
                parts_rel,
                "root",
                "parts.json must define 'parts' and 'blacklist' objects (and optional 'archived' object).",
            )
        )
        return ({}, {}, {}, {})

    def add(sev: str, rule: str, tok: str, msg: str, loc: str = parts_rel) -> None:
        diags.append(Diagnostic(sev, rule, loc, tok, msg))

    valid_for_vkeys = set(all_vkeys) | set(RETIRED_VARIANT_LABELS)
    bl_mpns: dict[str, list[str]] = defaultdict(list)
    for bkey, bentry in sorted(blacklist.items(), key=lambda kv: _lcsc_sort_key(kv[0])):
        if not isinstance(bentry, dict) or not str(bentry.get("reason", "")).strip():
            add("error", "schema-error", bkey, f"Blacklist entry '{bkey}' requires a non-empty 'reason'.")
            continue
        bmpn = str(bentry.get("mpn", "")).strip()
        if bmpn and not bmpn.lower().startswith("unknown"):
            bl_mpns[bmpn.upper()].append(bkey)
        for_site = str(bentry.get("for", "")).strip()
        if for_site:
            parts_for = for_site.split(":", 1)
            if len(parts_for) != 2 or parts_for[0] not in valid_for_vkeys or not parts_for[1].strip():
                add("error", "schema-error", bkey, f"Blacklist entry '{bkey}' has invalid 'for' target '{for_site}' (expected '<variant>:<ref>').")

    for overlap in sorted(set(parts) & set(blacklist), key=_lcsc_sort_key):
        add("error", "overlap-blacklist-part", overlap, f"Part '{overlap}' appears in both 'parts' and 'blacklist'.")
    for overlap in sorted(set(parts) & set(archived), key=_lcsc_sort_key):
        add("error", "overlap-archived-part", overlap, f"Part '{overlap}' appears in both 'parts' and 'archived'.")
    for overlap in sorted(set(archived) & set(blacklist), key=_lcsc_sort_key):
        add("error", "overlap-blacklist-part", overlap, f"Part '{overlap}' appears in both 'archived' and 'blacklist'.")

    index_md = part_specs_dir / "INDEX.md"
    index_text = index_md.read_text(encoding="utf-8") if index_md.exists() else ""

    def validate_part_entry(lcsc: str, entry: Any, section_label: str) -> None:
        if not LCSC_RE.match(lcsc):
            add("error", "schema-error", lcsc, f"Registry key '{lcsc}' must match C12345.")
        if not isinstance(entry, dict):
            add("error", "schema-error", lcsc, f"Entry '{lcsc}' must be an object.")
            return

        for req in ("mpn", "spec", "value", "footprint"):
            if not str(entry.get(req, "")).strip():
                add("error", "schema-error", lcsc, f"{section_label} '{lcsc}' is missing required field '{req}'.")

        mpn = str(entry.get("mpn", "")).strip()
        if mpn and mpn.upper() in bl_mpns:
            bkeys = ", ".join(bl_mpns[mpn.upper()])
            add("error", "blacklisted-part", lcsc, f"{section_label} '{lcsc}' uses blacklisted MPN '{mpn}' ({bkeys}).")

        verified = entry.get("verified", False)
        if not isinstance(verified, bool):
            add("error", "schema-error", lcsc, f"'verified' for '{lcsc}' must be true or false.")
            verified = False

        sources, src_err = _parse_sources_field(entry.get("sources"))
        if src_err:
            add("error", "schema-error", lcsc, f"{section_label} '{lcsc}': {src_err}")
        else:
            for s in sorted({x for x in sources if x not in VALID_SOURCES}):
                add("error", "invalid-source", lcsc, f"Unknown source '{s}' in '{lcsc}'; allowed: {', '.join(sorted(VALID_SOURCES))}.")
            groups = sorted({ONLINE_SOURCE_GROUPS[s] for s in sources if s in ONLINE_SOURCE_GROUPS})
            if verified and len(groups) < 2:
                add(
                    "error",
                    "unverified-sources",
                    lcsc,
                    f"{section_label} '{lcsc}' is marked verified but 'sources' needs >=2 independent online source groups (jlcpcb_lcsc, pcbway, manufacturer); found {sources} (groups: {groups}).",
                )

        if not verified:
            add("warning", "unverified-part", lcsc, f"{section_label} '{lcsc}' ({mpn}) has not been verified against online sources.")

        conflict = entry.get("conflict")
        if conflict is not None:
            if not verified:
                add("error", "unresolved-conflict", lcsc, f"{section_label} '{lcsc}' records a 'conflict' while verified=false; verify and resolve it or move it to 'blacklist'.")
            if not isinstance(conflict, dict):
                add("error", "invalid-conflict", lcsc, f"'conflict' on '{lcsc}' must be an object with 'sources' and 'resolution'.")
            else:
                csources = conflict.get("sources")
                cres = str(conflict.get("resolution", "")).strip()
                valid_cs = (
                    isinstance(csources, dict)
                    and len(csources) >= 2
                    and all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip() for k, v in csources.items())
                )
                if isinstance(csources, dict):
                    for sk in csources:
                        sk_l = str(sk).strip().lower()
                        if sk_l and not (sk_l in CONFLICT_SOURCE_BASES or any(sk_l.startswith(f"{b}_") for b in CONFLICT_SOURCE_BASES)):
                            add("error", "invalid-source", lcsc, f"Conflict on '{lcsc}' uses unrecognized source key '{sk}'.")
                if not valid_cs or not cres:
                    add("error", "invalid-conflict", lcsc, f"Conflict on '{lcsc}' requires >=2 non-empty 'sources' entries and a non-empty 'resolution'.")

        ds_file = str(entry.get("datasheet", "")).strip()
        ds_exact = entry.get("datasheet_exact", True)
        if not isinstance(ds_exact, bool):
            add("error", "schema-error", lcsc, f"'datasheet_exact' for '{lcsc}' must be true or false.")
            ds_exact = True
        ds_accepted = entry.get("datasheet_accepted", False)
        if "datasheet_accepted" in entry and not isinstance(ds_accepted, bool):
            add("error", "schema-error", lcsc, f"'datasheet_accepted' for '{lcsc}' must be true or false.")
            ds_accepted = False
        note_text = str(entry.get("note", "")).strip()
        if ds_accepted:
            if not verified:
                add("error", "schema-error", lcsc, f"{section_label} '{lcsc}' sets datasheet_accepted=true while verified=false.")
            if not note_text:
                add("error", "schema-error", lcsc, f"{section_label} '{lcsc}' sets datasheet_accepted=true with an empty 'note'.")
        if ds_file:
            pdf_path = part_specs_dir / ds_file
            if not pdf_path.exists():
                add("error", "missing-datasheet-file", lcsc, f"Datasheet '{ds_file}' for '{lcsc}' does not exist.", _rel_display(pdf_path))
            elif index_text and ds_file not in index_text:
                add("error", "missing-datasheet-file", lcsc, f"Datasheet '{ds_file}' for '{lcsc}' is missing from part-specs/INDEX.md.", _rel_display(index_md))
        else:
            add("error", "missing-datasheet-file", lcsc, f"{section_label} '{lcsc}' has no 'datasheet' filename.")
        if not ds_exact and not (verified and ds_accepted and bool(note_text)):
            add("warning", "non-exact-datasheet", lcsc, f"{section_label} '{lcsc}' ({mpn}) has datasheet_exact=false ({ds_file or 'none'}).")

    for lcsc, entry in sorted(parts.items(), key=lambda kv: _lcsc_sort_key(kv[0])):
        validate_part_entry(lcsc, entry, "Active part")
    for lcsc, entry in sorted(archived.items(), key=lambda kv: _lcsc_sort_key(kv[0])):
        validate_part_entry(lcsc, entry, "Archived part")

    return (parts, archived, blacklist, bl_mpns)


def check_schematics(
    parts: dict[str, Any],
    archived: dict[str, Any],
    blacklist: dict[str, Any],
    bl_mpns: dict[str, list[str]],
    bl_for: dict[tuple[str, str], list[str]],
    sch_all: dict[str, list[SchSymbol]],
    selected: list[str],
    all_vkeys: list[str],
    parts_rel: str,
    diags: list[Diagnostic],
) -> dict[str, dict[str, SchSymbol]]:
    if set(selected) == set(all_vkeys):
        used = {s.lcsc for vk in all_vkeys for s in sch_all[vk] if s.lcsc}
        for unused in sorted(set(parts) - used, key=_lcsc_sort_key):
            diags.append(Diagnostic("warning", "unused-registry-part", parts_rel, unused, f"Active part '{unused}' is unused on any variant."))

    seen_syms: set[tuple[Path, str]] = set()
    sch_by_variant: dict[str, dict[str, SchSymbol]] = {}
    for vk in selected:
        vlabel = VARIANT_LABELS.get(vk, vk)
        by_ref: dict[str, SchSymbol] = {}
        val_fp_lcsc: dict[tuple[str, str], set[str]] = defaultdict(set)
        for sym in sch_all[vk]:
            by_ref[sym.ref] = sym
            skey = (sym.sch_path, sym.ref)
            dup = skey in seen_syms
            seen_syms.add(skey)
            loc = f"{_rel_display(sym.sch_path)} ({sym.ref})"
            if is_non_purchased_copper(sym.ref, sym.footprint, sym.in_bom, sym.dnp):
                continue
            if "SolderJumper" in sym.footprint:
                if not dup:
                    diags.append(Diagnostic("warning", "bom-nonpart-leak", loc, sym.ref, f"Solder jumper {sym.ref} lacks in_bom=no and leaks into BOM CSV."))
                continue
            for cand in (sym.mpn, sym.value):
                if cand and cand.upper() in bl_mpns and not dup:
                    bks = bl_mpns[cand.upper()]
                    diags.append(Diagnostic("error", "blacklisted-part", loc, cand, f"Symbol {sym.ref} uses blacklisted part '{cand}' ({', '.join(bks)}): {blacklist[bks[0]]['reason']}"))
            if not sym.lcsc:
                if not dup:
                    if sym.dnp:
                        detail = _dnp_blacklist_detail(vk, sym.ref, bl_for, blacklist)
                        diags.append(Diagnostic("warning", "missing-dnp-lcsc", loc, sym.ref, f"DNP symbol {sym.ref} ({sym.value}) has empty LCSC{detail}."))
                    else:
                        diags.append(Diagnostic("error", "missing-fitted-lcsc", loc, sym.ref, f"Fitted symbol {sym.ref} ({sym.value}) has empty LCSC."))
                continue
            if sym.lcsc in blacklist:
                if not dup:
                    diags.append(Diagnostic("error", "blacklisted-part", loc, sym.lcsc, f"Symbol {sym.ref} uses blacklisted LCSC '{sym.lcsc}': {blacklist[sym.lcsc]['reason']}"))
                continue
            if sym.lcsc in archived:
                if not dup:
                    diags.append(
                        Diagnostic(
                            "error",
                            "archived-part-used",
                            loc,
                            sym.lcsc,
                            f"Symbol {sym.ref} references archived LCSC '{sym.lcsc}'; move it from 'archived' to 'parts'.",
                        )
                    )
                continue
            if sym.lcsc not in parts:
                if not dup:
                    diags.append(Diagnostic("error", "unregistered-part", loc, sym.lcsc, f"Symbol {sym.ref} references unregistered LCSC '{sym.lcsc}'."))
                continue
            val_fp_lcsc[(sym.value, sym.footprint)].add(sym.lcsc)
            if not dup:
                p = parts[sym.lcsc]
                if sym.value != p.get("value"):
                    diags.append(Diagnostic("error", "value-mismatch", loc, sym.value, f"Symbol {sym.ref} ({sym.lcsc}) value '{sym.value}' != '{p.get('value')}'."))
                if sym.footprint != p.get("footprint"):
                    diags.append(Diagnostic("error", "footprint-mismatch", loc, sym.footprint, f"Symbol {sym.ref} ({sym.lcsc}) footprint '{sym.footprint}' != '{p.get('footprint')}'."))
        for (val, fp), lcscs in sorted(val_fp_lcsc.items()):
            if len(lcscs) > 1:
                codes = ", ".join(sorted(lcscs, key=_lcsc_sort_key))
                diags.append(Diagnostic("warning", "ambiguous-comment", f"variant {vlabel}", val, f"Distinct LCSC parts ({codes}) share value/comment '{val}' on '{fp}'."))
        sch_by_variant[vk] = by_ref
    return sch_by_variant


def check_pcbs(
    parts: dict[str, Any],
    archived: dict[str, Any],
    blacklist: dict[str, Any],
    bl_mpns: dict[str, list[str]],
    bl_for: dict[tuple[str, str], list[str]],
    pcb_all: dict[str, list[PcbFootprint]],
    sch_by_variant: dict[str, dict[str, SchSymbol]],
    selected: list[str],
    diags: list[Diagnostic],
) -> None:
    for vk in selected:
        vlabel = VARIANT_LABELS.get(vk, vk)
        sch_by_ref = sch_by_variant[vk]
        pcb_by_ref: dict[str, PcbFootprint] = {}
        for fp in pcb_all[vk]:
            pcb_by_ref[fp.ref] = fp
            loc = f"{_rel_display(fp.pcb_path)} ({fp.ref})"
            if fp.lcsc in blacklist:
                diags.append(Diagnostic("error", "blacklisted-part", loc, fp.lcsc, f"PCB {fp.ref} uses blacklisted LCSC '{fp.lcsc}': {blacklist[fp.lcsc]['reason']}"))
            for cand in (fp.mpn, fp.value):
                if cand and cand.upper() in bl_mpns:
                    bks = bl_mpns[cand.upper()]
                    diags.append(Diagnostic("error", "blacklisted-part", loc, cand, f"PCB {fp.ref} uses blacklisted part '{cand}' ({', '.join(bks)}): {blacklist[bks[0]]['reason']}"))
            if is_non_purchased_copper(fp.ref, fp.fp_id, not fp.exclude_from_bom, fp.dnp):
                continue
            if fp.lcsc and fp.lcsc in archived:
                diags.append(
                    Diagnostic(
                        "error",
                        "archived-part-used",
                        loc,
                        fp.lcsc,
                        f"PCB {fp.ref} references archived LCSC '{fp.lcsc}'; move it from 'archived' to 'parts'.",
                    )
                )
            elif fp.lcsc and fp.lcsc not in blacklist and fp.lcsc not in parts:
                diags.append(Diagnostic("error", "unregistered-part", loc, fp.lcsc, f"PCB {fp.ref} references unregistered LCSC '{fp.lcsc}'."))
            if "SolderJumper" in fp.fp_id:
                continue
            sym = sch_by_ref.get(fp.ref)
            if sym is None:
                diags.append(Diagnostic("error", "pcb-schematic-mismatch", loc, fp.ref, f"PCB footprint {fp.ref} not in schematic for variant {vlabel}."))
                continue
            if fp.value != sym.value:
                diags.append(Diagnostic("error", "pcb-schematic-mismatch", loc, fp.ref, f"PCB {fp.ref} Value '{fp.value}' != schematic '{sym.value}'."))
            if not _footprint_matches(fp.fp_id, sym.footprint):
                diags.append(Diagnostic("error", "pcb-schematic-mismatch", loc, fp.ref, f"PCB {fp.ref} footprint '{fp.fp_id}' != schematic '{sym.footprint}'."))
            if fp.dnp != sym.dnp:
                diags.append(Diagnostic("error", "pcb-schematic-mismatch", loc, fp.ref, f"PCB {fp.ref} DNP={fp.dnp} != schematic DNP={sym.dnp}."))
            if sym.lcsc:
                if not fp.has_lcsc_prop:
                    # Pre-existing missing PCB LCSC properties are tracked in #53.
                    diags.append(Diagnostic("warning", "missing-pcb-lcsc", loc, fp.ref, f"PCB {fp.ref} lacks LCSC property (tracked in #53; schematic has '{sym.lcsc}')."))
                elif fp.lcsc != sym.lcsc:
                    diags.append(Diagnostic("error", "pcb-schematic-mismatch", loc, fp.ref, f"PCB {fp.ref} LCSC '{fp.lcsc}' != schematic '{sym.lcsc}'."))
            elif fp.lcsc:
                diags.append(Diagnostic("error", "pcb-schematic-mismatch", loc, fp.ref, f"PCB {fp.ref} LCSC '{fp.lcsc}' != empty schematic LCSC."))
            elif fp.dnp:
                detail = _dnp_blacklist_detail(vk, fp.ref, bl_for, blacklist)
                diags.append(Diagnostic("warning", "missing-dnp-lcsc", loc, fp.ref, f"DNP PCB {fp.ref} ({fp.value}) has empty LCSC{detail}."))
            else:
                diags.append(Diagnostic("error", "missing-fitted-lcsc", loc, fp.ref, f"Fitted PCB {fp.ref} ({fp.value}) has empty LCSC."))

            reg_lcsc = fp.lcsc if fp.has_lcsc_prop else sym.lcsc
            if reg_lcsc in parts:
                p = parts[reg_lcsc]
                if fp.value != p.get("value"):
                    diags.append(Diagnostic("error", "value-mismatch", loc, fp.value, f"PCB {fp.ref} ({reg_lcsc}) value '{fp.value}' != '{p.get('value')}'."))
                if not _footprint_matches(fp.fp_id, str(p.get("footprint", ""))):
                    diags.append(Diagnostic("error", "footprint-mismatch", loc, fp.fp_id, f"PCB {fp.ref} ({reg_lcsc}) footprint '{fp.fp_id}' != '{p.get('footprint')}'."))

        for ref, sym in sorted(sch_by_ref.items(), key=lambda kv: _ref_sort_key(kv[0])):
            if not is_non_purchased_copper(sym.ref, sym.footprint, sym.in_bom, sym.dnp) and ref not in pcb_by_ref:
                diags.append(Diagnostic("error", "pcb-schematic-mismatch", f"variant {vlabel} ({ref})", ref, f"Schematic component {ref} missing from PCB."))


def check_boms(
    parts: dict[str, Any],
    archived: dict[str, Any],
    blacklist: dict[str, Any],
    bl_mpns: dict[str, list[str]],
    bl_for: dict[tuple[str, str], list[str]],
    bom_all: dict[str, list[BomItem]],
    sch_by_variant: dict[str, dict[str, SchSymbol]],
    selected: list[str],
    diags: list[Diagnostic],
) -> None:
    for vk in selected:
        vlabel = VARIANT_LABELS.get(vk, vk)
        sch_by_ref = sch_by_variant[vk]
        bom_by_ref: dict[str, BomItem] = {}
        for item in bom_all[vk]:
            bom_by_ref[item.ref] = item
            loc = f"{_rel_display(item.bom_path)}:{item.line} ({item.ref})"
            if item.comment and item.comment.upper() in bl_mpns:
                bks = bl_mpns[item.comment.upper()]
                diags.append(Diagnostic("error", "blacklisted-part", loc, item.comment, f"BOM {item.ref} uses blacklisted part '{item.comment}' ({', '.join(bks)}): {blacklist[bks[0]]['reason']}"))
            if item.lcsc in blacklist:
                diags.append(Diagnostic("error", "blacklisted-part", loc, item.lcsc, f"BOM {item.ref} uses blacklisted LCSC '{item.lcsc}': {blacklist[item.lcsc]['reason']}"))
            elif item.lcsc in archived:
                diags.append(
                    Diagnostic(
                        "error",
                        "archived-part-used",
                        loc,
                        item.lcsc,
                        f"BOM {item.ref} references archived LCSC '{item.lcsc}'; move it from 'archived' to 'parts'.",
                    )
                )
            elif item.lcsc and item.lcsc not in parts:
                diags.append(Diagnostic("error", "unregistered-part", loc, item.lcsc, f"BOM {item.ref} references unregistered LCSC '{item.lcsc}'."))
            elif item.lcsc in parts:
                p = parts[item.lcsc]
                if item.comment != p.get("value"):
                    diags.append(Diagnostic("error", "value-mismatch", loc, item.comment, f"BOM {item.ref} ({item.lcsc}) Comment '{item.comment}' != '{p.get('value')}'."))
                if item.footprint != p.get("footprint"):
                    diags.append(Diagnostic("error", "footprint-mismatch", loc, item.footprint, f"BOM {item.ref} ({item.lcsc}) Footprint '{item.footprint}' != '{p.get('footprint')}'."))
            elif not item.dnp and "SolderJumper" not in item.footprint:
                diags.append(Diagnostic("error", "missing-fitted-lcsc", loc, item.ref, f"Non-DNP BOM row {item.ref} ({item.comment}) has empty LCSC."))
            elif item.dnp:
                detail = _dnp_blacklist_detail(vk, item.ref, bl_for, blacklist)
                diags.append(Diagnostic("warning", "missing-dnp-lcsc", loc, item.ref, f"DNP BOM row {item.ref} ({item.comment}) has empty LCSC{detail}."))

            sym = sch_by_ref.get(item.ref)
            if sym is None:
                diags.append(Diagnostic("error", "bom-schematic-mismatch", loc, item.ref, f"BOM {item.ref} not found in schematic for variant {vlabel}."))
            elif (item.comment, item.footprint, item.lcsc, item.dnp) != (sym.value, sym.footprint, sym.lcsc, sym.dnp):
                diags.append(Diagnostic("error", "bom-schematic-mismatch", loc, item.ref, f"BOM {item.ref} disagrees with schematic (val/fp/lcsc/dnp)."))

        for ref, sym in sorted(sch_by_ref.items(), key=lambda kv: _ref_sort_key(kv[0])):
            if is_non_purchased_copper(sym.ref, sym.footprint, sym.in_bom, sym.dnp) or (not sym.in_bom and not sym.dnp):
                continue
            if ref not in bom_by_ref:
                diags.append(Diagnostic("error", "bom-schematic-mismatch", f"variant {vlabel} ({ref})", ref, f"Schematic component {ref} missing from BOM CSV."))


def _format_use_sites(lcsc: str, all_vkeys: list[str], sch_all: dict[str, list[SchSymbol]]) -> str:
    per_v: dict[str, str] = {}
    for vk in all_vkeys:
        refs = sorted(
            (f"{s.ref} (DNP)" if s.dnp else s.ref for s in sch_all[vk] if s.lcsc == lcsc),
            key=lambda r: _ref_sort_key(r.split(" ", 1)[0]),
        )
        if refs:
            per_v[vk] = ", ".join(refs)
    if not per_v:
        return "unused"
    grouped: dict[str, list[str]] = defaultdict(list)
    for vk, rstr in per_v.items():
        grouped[rstr].append(VARIANT_LABELS.get(vk, vk))
    return "; ".join(f"{'/'.join(vs)}: `{rs}`" for rs, vs in grouped.items())


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip() or "—"


def _format_part_cells(p: dict[str, Any]) -> tuple[str, str, str]:
    ds = str(p.get("datasheet", "")).strip()
    ds_cell = f"[{ds}](../docs/reference/part-specs/{ds})" if ds else "missing"
    if not p.get("datasheet_exact", True):
        ds_cell += " (series, accepted)" if p.get("datasheet_accepted") else " (series)"
    ver_cell = "`yes`" if p.get("verified") else "`no`"
    details: list[str] = []
    raw_sources = p.get("sources")
    if isinstance(raw_sources, dict) and raw_sources:
        details.append("Sources: " + ", ".join(f"{k} ({v})" for k, v in raw_sources.items()))
    elif isinstance(raw_sources, list) and raw_sources:
        details.append("Sources: " + ", ".join(str(s) for s in raw_sources))
    if isinstance(p.get("conflict"), dict) and p["conflict"].get("resolution"):
        details.append(f"Conflict resolved: {p['conflict']['resolution']}")
        csources = p["conflict"].get("sources")
        if isinstance(csources, dict) and csources:
            details.append("Conflict sources: " + "; ".join(f"{k}: {v}" for k, v in csources.items()))
    if p.get("note"):
        details.append(str(p["note"]).strip())
    return (ds_cell, ver_cell, _md_cell(" | ".join(details)))


def render_parts_md(registry: dict[str, Any], all_vkeys: list[str], sch_all: dict[str, list[SchSymbol]]) -> str:
    parts = registry.get("parts", {})
    archived = registry.get("archived", {})
    blacklist = registry.get("blacklist", {})
    lines = [
        BEGIN_MARKER,
        f"<!-- Registry summary: {len(parts)} active parts, {len(archived)} archived parts, {len(blacklist)} blacklisted entries -->",
        "",
        "### Active design parts (use sites, verification, and conflicts)",
        "",
        "| LCSC | MPN | Spec | Use sites (A / B) | Datasheet | Verified | Sources / Conflict / Note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for lcsc in sorted(parts, key=_lcsc_sort_key):
        p = parts[lcsc]
        ds_cell, ver_cell, details_cell = _format_part_cells(p)
        lines.append(
            f"| `{lcsc}` | `{_md_cell(str(p.get('mpn', '')))}` | {_md_cell(str(p.get('spec', '')))} | "
            f"{_format_use_sites(lcsc, all_vkeys, sch_all)} | {ds_cell} | {ver_cell} | {details_cell} |"
        )

    lines.extend(
        [
            "",
            "### Archived verified parts (unused on current A / B boards, kept as records)",
            "",
            "| LCSC | MPN | Spec | Footprint | Datasheet | Verified | Sources / Conflict / Note |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for lcsc in sorted(archived, key=_lcsc_sort_key):
        p = archived[lcsc]
        ds_cell, ver_cell, details_cell = _format_part_cells(p)
        lines.append(
            f"| `{lcsc}` | `{_md_cell(str(p.get('mpn', '')))}` | {_md_cell(str(p.get('spec', '')))} | "
            f"`{_md_cell(str(p.get('footprint', '')))}` | {ds_cell} | {ver_cell} | {details_cell} |"
        )

    lines.extend(["", "### Blacklisted parts", "", "| LCSC / Key | MPN | Reason | For / Issue | Replaced by |", "| --- | --- | --- | --- | --- |"])
    for bkey in sorted(blacklist, key=_lcsc_sort_key):
        b = blacklist[bkey]
        for_parts: list[str] = []
        if b.get("for") and ":" in str(b["for"]):
            vk, ref = str(b["for"]).split(":", 1)
            for_parts.append(f"{ALL_VARIANT_LABELS.get(vk, vk)}: `{ref}`")
        if b.get("issue"):
            for_parts.append(str(b["issue"]).strip())
        repl = f"`{b['replaced_by']}`" if b.get("replaced_by") else "—"
        lines.append(
            f"| `{bkey}` | `{_md_cell(str(b.get('mpn', '')))}` | {_md_cell(str(b.get('reason', '')))} | "
            f"{_md_cell(' '.join(for_parts))} | {repl} |"
        )
    lines.append(END_MARKER)
    return "\n".join(lines)


def sync_parts_md(parts_md_path: Path, rendered: str, dry_run: bool = False) -> bool:
    text = parts_md_path.read_text(encoding="utf-8")
    start, end = text.find(BEGIN_MARKER), text.find(END_MARKER)
    if start < 0 or end < start:
        raise ValueError(f"Missing generated registry markers in {parts_md_path}")
    new_text = text[:start] + rendered + text[end + len(END_MARKER) :]
    if new_text == text:
        return False
    if not dry_run:
        parts_md_path.write_text(new_text, encoding="utf-8")
    return True


def load_json(path: Path, label: str) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_variants(manifest: dict[str, Any], variant: str | None) -> list[str]:
    vkeys = list(manifest["variants"])
    if variant is None:
        return vkeys
    if variant not in vkeys:
        raise ValueError(f"Unknown variant '{variant}'; expected one of {', '.join(vkeys)}")
    return [variant]


def cmd_check(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hw_dir = args.manifest.resolve().parents[1]
    all_vkeys = list(manifest["variants"])
    selected = resolve_variants(manifest, args.variant)

    diags: list[Diagnostic] = []
    parts, archived, blacklist, bl_mpns = check_registry(registry, args.parts, args.part_specs_dir, all_vkeys, diags)
    bl_for = _index_blacklist_for(blacklist)
    sch_all = collect_schematics(manifest, hw_dir, all_vkeys)
    pcb_all = collect_pcbs(manifest, hw_dir, selected)
    bom_all = collect_boms(manifest, hw_dir, selected)

    sch_by_v = check_schematics(parts, archived, blacklist, bl_mpns, bl_for, sch_all, selected, all_vkeys, _rel_display(args.parts), diags)
    check_pcbs(parts, archived, blacklist, bl_mpns, bl_for, pcb_all, sch_by_v, selected, diags)
    check_boms(parts, archived, blacklist, bl_mpns, bl_for, bom_all, sch_by_v, selected, diags)

    if not args.no_parts_md and args.parts_md.exists():
        expected = render_parts_md(registry, all_vkeys, sch_all)
        text = args.parts_md.read_text(encoding="utf-8")
        s, e = text.find(BEGIN_MARKER), text.find(END_MARKER)
        if s < 0 or e < s or text[s : e + len(END_MARKER)] != expected:
            diags.append(Diagnostic("error", "unsynced-parts-md", _rel_display(args.parts_md), "GENERATED_BLOCK", "hardware/parts.md is out of sync; run 'check_parts.py sync'."))

    errors = [d for d in diags if d.severity == "error"]
    warnings = [d for d in diags if d.severity == "warning"]
    # Archived parts are unused records. Their warnings stay visible, but they
    # do not fail the strict pre-order gate. Errors on archived parts still fail.
    blocking_warnings = [d for d in warnings if d.token not in archived]
    failed = bool(errors) or (args.strict and bool(blocking_warnings))
    if args.json:
        print(
            json.dumps(
                {
                    "ok": not failed,
                    "strict": args.strict,
                    "variants": selected,
                    "active_count": len(parts),
                    "archived_count": len(archived),
                    "blacklist_count": len(blacklist),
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
        print(
            f"{'FAILED' if failed else 'OK'}: checked {len(parts)} active parts, {len(archived)} archived parts, "
            f"and {len(blacklist)} blacklisted entries across {', '.join(selected)} "
            f"({len(errors)} error(s), {len(warnings)} warning(s){', strict mode' if args.strict else ''})."
        )
    return 1 if failed else 0


def cmd_sync(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hw_dir = args.manifest.resolve().parents[1]
    all_vkeys = list(manifest["variants"])
    sch_all = collect_schematics(manifest, hw_dir, all_vkeys)
    changed = sync_parts_md(args.parts_md, render_parts_md(registry, all_vkeys, sch_all), dry_run=args.dry_run)
    if changed:
        print(f"{'Would update' if args.dry_run else 'Updated'} {_rel_display(args.parts_md)}")
    else:
        print("Already in sync (0 file changes).")
    return 0


def cmd_blacklist(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hw_dir = args.manifest.resolve().parents[1]
    lcsc = (args.lcsc or "").strip().upper()
    mpn = (args.mpn or "").strip()
    if not lcsc and not mpn:
        raise ValueError("Provide --lcsc or --mpn to blacklist a part.")
    if lcsc and not LCSC_RE.match(lcsc):
        raise ValueError(f"Invalid LCSC number '{lcsc}'; expected C12345.")

    key = lcsc or mpn
    parts = registry.setdefault("parts", {})
    archived = registry.get("archived", {})
    blacklist = registry.setdefault("blacklist", {})
    moved_from = ""
    if key in parts:
        old = parts.pop(key)
        mpn = mpn or str(old.get("mpn", ""))
        moved_from = "active"
    elif isinstance(archived, dict) and key in archived:
        old = archived.pop(key)
        mpn = mpn or str(old.get("mpn", ""))
        moved_from = "archived"
    entry: dict[str, str] = {"mpn": mpn or "unknown", "reason": args.reason.strip()}
    if args.for_site:
        entry["for"] = args.for_site.strip()
    if args.issue:
        entry["issue"] = args.issue.strip()
    if args.replaced_by:
        entry["replaced_by"] = args.replaced_by.strip().upper()
    blacklist[key] = entry
    registry["parts"] = {k: parts[k] for k in sorted(parts, key=_lcsc_sort_key)}
    if isinstance(archived, dict) and "archived" in registry:
        registry["archived"] = {k: archived[k] for k in sorted(archived, key=_lcsc_sort_key)}
    registry["blacklist"] = {k: blacklist[k] for k in sorted(blacklist, key=_lcsc_sort_key)}
    if not args.dry_run:
        args.parts.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    moved_tag = f" (moved from {moved_from})" if moved_from else ""
    print(f"{'Would blacklist' if args.dry_run else 'Blacklisted'} {key} ({entry['mpn']}){moved_tag}: {entry['reason']}")

    all_vkeys = list(manifest["variants"])
    sch_all = collect_schematics(manifest, hw_dir, all_vkeys)
    pcb_all = collect_pcbs(manifest, hw_dir, all_vkeys)
    hits = sorted(
        {
            f"{VARIANT_LABELS.get(vk, vk)}:{item.ref}"
            for vk in all_vkeys
            for item in (*sch_all[vk], *pcb_all[vk])
            if (lcsc and item.lcsc == lcsc) or (mpn and mpn.upper() in (item.mpn.upper(), item.value.upper()))
        }
    )
    if hits:
        print(f"Impacted board use sites (will fail 'check_parts.py check'): {', '.join(hits)}")
    return 0


def _print_part_record(key: str, status: str, p: dict[str, Any], all_vkeys: list[str], sch_all: dict[str, list[SchSymbol]]) -> None:
    if p.get("datasheet_exact", True):
        ds_tag = "exact"
    elif p.get("datasheet_accepted"):
        ds_tag = "series, accepted"
    else:
        ds_tag = "series"
    print(f"[{key}] {status} — {p.get('manufacturer', '')} {p.get('mpn', '')}")
    print(f"  Spec:      {p.get('spec', '')}")
    print(f"  Value/FP:  {p.get('value', '')} | {p.get('footprint', '')}")
    print(f"  Datasheet: {p.get('datasheet', '')} ({ds_tag})")
    print(f"  Verified:  {p.get('verified', False)} (sources: {p.get('sources', [])})")
    print(f"  Use sites: {_format_use_sites(key, all_vkeys, sch_all)}")
    if isinstance(p.get("conflict"), dict):
        print(f"  Conflict:  {p['conflict'].get('resolution', '')}")
        for sk, sv in p["conflict"].get("sources", {}).items():
            print(f"    - {sk}: {sv}")
    if p.get("note"):
        print(f"  Note:      {p['note']}")


def cmd_show(args: argparse.Namespace) -> int:
    registry = load_json(args.parts, "Part registry")
    manifest = load_json(args.manifest, "Module manifest")
    hw_dir = args.manifest.resolve().parents[1]
    all_vkeys = list(manifest["variants"])
    sch_all = collect_schematics(manifest, hw_dir, all_vkeys)

    q = args.target.strip()
    parts = registry.get("parts", {})
    archived = registry.get("archived", {})
    blacklist = registry.get("blacklist", {})
    bl_for = _index_blacklist_for(blacklist)

    ref_matches: list[tuple[str, SchSymbol]] = []
    if ":" in q:
        qv, qref = q.split(":", 1)
        for vk in all_vkeys:
            if qv.lower() in (vk.lower(), VARIANT_LABELS.get(vk, "").lower()):
                ref_matches.extend((vk, s) for s in sch_all[vk] if s.ref.upper() == qref.upper())
    else:
        for vk in all_vkeys:
            ref_matches.extend((vk, s) for s in sch_all[vk] if s.ref.upper() == q.upper())

    keys: list[str] = []
    qu = q.upper()
    if qu in parts or qu in archived or qu in blacklist:
        keys.append(qu)
    elif ref_matches:
        for vk, sym in ref_matches:
            print(f"Use site {VARIANT_LABELS.get(vk, vk)}:{sym.ref} | Value={sym.value!r} | Footprint={sym.footprint!r} | LCSC={sym.lcsc or '(empty)'} | DNP={sym.dnp}")
            if sym.lcsc and sym.lcsc not in keys:
                keys.append(sym.lcsc)
            for cand in bl_for.get((vk, sym.ref), []):
                if cand not in keys:
                    keys.append(cand)
        if not keys:
            return 0
    else:
        ql = q.lower()
        for k, p in parts.items():
            if ql in str(p.get("mpn", "")).lower() or ql in str(p.get("spec", "")).lower() or ql in str(p.get("note", "")).lower():
                keys.append(k)
        for k, p in archived.items():
            if ql in str(p.get("mpn", "")).lower() or ql in str(p.get("spec", "")).lower() or ql in str(p.get("note", "")).lower():
                if k not in keys:
                    keys.append(k)
        for k, b in blacklist.items():
            if ql in str(b.get("mpn", "")).lower() or ql in str(b.get("reason", "")).lower() or ql in str(b.get("for", "")).lower():
                if k not in keys:
                    keys.append(k)

    if not keys:
        print(f"No matching part, archived entry, blacklist entry, or designator for '{q}'.", file=sys.stderr)
        return 1

    for key in keys:
        if key in parts:
            _print_part_record(key, "ACTIVE", parts[key], all_vkeys, sch_all)
        elif key in archived:
            _print_part_record(key, "ARCHIVED", archived[key], all_vkeys, sch_all)
        elif key in blacklist:
            b = blacklist[key]
            print(f"[{key}] BLACKLISTED — {b.get('mpn', '')}")
            print(f"  Reason:    {b.get('reason', '')}")
            if b.get("for"):
                print(f"  For:       {b['for']}")
            if b.get("issue"):
                print(f"  Issue:     {b['issue']}")
            if b.get("replaced_by"):
                print(f"  Replaced:  {b['replaced_by']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parts", type=Path, default=DEFAULT_PARTS_PATH, help="Path to hardware/parts.json")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH, help="Path to hardware/modules/manifest.json")
    parser.add_argument("--parts-md", type=Path, default=DEFAULT_PARTS_MD_PATH, help="Path to hardware/parts.md")
    parser.add_argument("--part-specs-dir", type=Path, default=DEFAULT_PART_SPECS_DIR, help="Path to docs/reference/part-specs/")
    sub = parser.add_subparsers(dest="command")

    p_check = sub.add_parser("check", help="Validate parts.json, schematics, PCBs, BOMs, datasheets, and parts.md")
    p_check.add_argument("--variant", help="Check a single variant key from manifest.json")
    p_check.add_argument("--strict", action="store_true", help="Fail on warnings (unverified parts, unaccepted series datasheets, missing PCB/DNP LCSC, etc.)")
    p_check.add_argument("--json", action="store_true", help="Emit JSON diagnostics")
    p_check.add_argument("--no-parts-md", action="store_true", help="Skip hardware/parts.md sync check")

    p_sync = sub.add_parser("sync", help="Regenerate active, archived, and blacklist tables in hardware/parts.md")
    p_sync.add_argument("--dry-run", action="store_true", help="Preview without writing")

    p_bl = sub.add_parser("blacklist", help="Blacklist a bad or conflicted part in hardware/parts.json")
    p_bl.add_argument("--lcsc", help="LCSC part number (e.g. C1604)")
    p_bl.add_argument("--mpn", help="Manufacturer part number")
    p_bl.add_argument("--reason", required=True, help="Objective reason the part must not be used")
    p_bl.add_argument("--for", dest="for_site", default="", help="Optional target use site (e.g. b107:FL802)")
    p_bl.add_argument("--issue", default="", help="Related GitHub issue (e.g. #74)")
    p_bl.add_argument("--replaced-by", default="", help="Replacement LCSC number")
    p_bl.add_argument("--dry-run", action="store_true", help="Preview without writing")

    p_show = sub.add_parser("show", help="Show spec, verification state, sources, conflicts, notes, archived, or blacklist info")
    p_show.add_argument("target", help="LCSC number, reference designator (e.g. FL802), variant:ref, or MPN query")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw = sys.argv[1:] if argv is None else argv
    if not raw or (raw[0].startswith("-") and not any(t in {"check", "sync", "blacklist", "show", "-h", "--help"} for t in raw)):
        raw = [*raw, "check"]
    args = parser.parse_args(raw)
    return {"check": cmd_check, "sync": cmd_sync, "blacklist": cmd_blacklist, "show": cmd_show}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
