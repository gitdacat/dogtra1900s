#!/usr/bin/env python3
"""Lint hardware/checklists/*.md for forbidden designators, board quantities, and broken links."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HARDWARE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = HARDWARE_DIR.parent
DEFAULT_CHECKLISTS_DIR = HARDWARE_DIR / "checklists"
MANIFEST_PATH = HARDWARE_DIR / "modules" / "manifest.json"

MOUNTING_HOLE_REFS = {"H1", "H2", "H3", "H4"}
# Legitimate non-designator engineering tokens that match refdes shapes.
ALLOWED_DESIGNATOR_LOOKALIKES = {
    "C0G", "L1", "L2", "L3", "L4",
}
# Hyphenated part-family / standard prefixes whose trailing token looks like a refdes.
ALLOWED_HYPHEN_PREFIXES = (
    "ESP32-", "GALI-", "SOT-", "SOIC-", "MSOP-", "TSSOP-", "TO-", "MIL-", "IPC-",
)

# Standalone or hyphen-range reference designators (case-insensitive) such as
# U201, c999, C302-C305, AE301, CV301, H1-H4.
STANDALONE_REFDES_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])"
    r"(?:AE|CV|FB|FL|JP|TP|[CDHJLQRUY])\d{1,4}[A-Z]?"
    r"(?![A-Za-z0-9_])"
)

# Embedded designator tokens inside snake_case/kebab-case rule or net identifiers
# such as rf_u201_track_clearance or ant_c302_pad.
EMBEDDED_REFDES_RE = re.compile(
    r"(?i)(?:^|(?<=[_-]))"
    r"(?:ae|cv|fb|fl|jp|tp|[cdhjlqruy])\d{1,4}[a-z]?"
    r"(?=$|(?=[_-])|[.;,:`\"')\]])"
)

# Numeric assembled-board quantities forbidden by AGENTS.md (allowing short
# modifiers like "5 capture boards" or "10 bare PCBs" while ignoring technical
# layer/dimension phrases such as "4-layer PCB" or "1 oz outer").
BOARD_QTY_PATTERNS = (
    re.compile(
        r"\b\d+(?:\s|-)+(?!layers?\b|copper\b|oz\b|mm\b|mil\b|pins?\b|turns?\b|poles?\b|order\b)"
        r"(?:(?:assembled|capture|bare|sample|prototype|production|separate|variant)\s+){0,2}"
        r"(?:boards?|pcbs?|pcs|pieces|panels?|units?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:qty|quantity|moq)\s*(?:[:=]|of)?\s*\d+\b", re.IGNORECASE),
    re.compile(r"\b(?:order|ordering|assemble|assembled)\s+(?:of\s+)?\d+\b", re.IGNORECASE),
)

# Matches inline code spans so Markdown link checks ignore code examples.
INLINE_CODE_RE = re.compile(r"`[^`]*`")

# Matches Markdown links [label](target) while skipping images ![alt](src).
MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)]+)\)")


@dataclass(frozen=True)
class LintIssue:
    file: str
    line: int
    rule: str
    token: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "line": self.line,
            "rule": self.rule,
            "token": self.token,
            "message": self.message,
        }


def load_manifest_refs(manifest_path: Path) -> set[str]:
    if not manifest_path.exists():
        raise FileNotFoundError(f"Module manifest not found: {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    refs: set[str] = set(MOUNTING_HOLE_REFS)
    for mod in data.get("modules", {}).values():
        for ref in mod.get("refs", []):
            refs.add(str(ref))
    return refs


def _strip_link_targets(line: str) -> str:
    """Replace Markdown link targets `(url)` with `()` so URLs do not trigger refdes checks."""
    return MD_LINK_RE.sub(lambda m: f"[{m.group(1)}]()", line)


def _extract_link_destination(raw_target: str) -> str:
    """Extract the URL/path portion of a Markdown link target, stripping optional title attributes."""
    target = raw_target.strip()
    if not target:
        return ""
    if target.startswith("<") and ">" in target:
        return target[1 : target.index(">")].strip()
    # Optional Markdown title follows whitespace (e.g. `INDEX.md "Index"`).
    return target.split()[0]


def _is_allowed_hyphen_family(line: str, start: int) -> bool:
    """Return True when the match immediately follows an allowlisted family prefix like ESP32-."""
    prefix_window = line[max(0, start - 10) : start].upper()
    return any(prefix_window.endswith(pfx) for pfx in ALLOWED_HYPHEN_PREFIXES)


def check_file(
    md_path: Path,
    manifest_refs: set[str],
    manifest_refs_lower: set[str],
) -> list[LintIssue]:
    issues: list[LintIssue] = []
    try:
        rel_display = str(md_path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        rel_display = str(md_path)

    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    has_index_ref = md_path.name == "INDEX.md"

    for lineno, raw_line in enumerate(lines, start=1):
        # 1. Check relative Markdown links (skipping inline code spans).
        link_scan = INLINE_CODE_RE.sub("", raw_line)
        for match in MD_LINK_RE.finditer(link_scan):
            target = _extract_link_destination(match.group(2))
            if not target:
                continue
            if target == "INDEX.md" or target.endswith("/INDEX.md") or target.startswith("INDEX.md#"):
                has_index_ref = True
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_no_anchor = target.split("#", 1)[0]
            if not target_no_anchor:
                continue
            resolved = (md_path.parent / target_no_anchor).resolve()
            if not resolved.exists():
                issues.append(
                    LintIssue(
                        file=rel_display,
                        line=lineno,
                        rule="broken-link",
                        token=target,
                        message=f"Relative Markdown link does not resolve: {target}",
                    )
                )

        if md_path.name != "INDEX.md" and "INDEX.md" in raw_line:
            has_index_ref = True

        # Strip link URLs before checking text/code tokens for refdes and board qty.
        scan_line = _strip_link_targets(raw_line)

        # 2. Check standalone and hyphen-range reference designators (case-insensitive).
        seen_on_line: set[tuple[int, str]] = set()
        for match in STANDALONE_REFDES_RE.finditer(scan_line):
            tok = match.group(0)
            if tok.upper() in ALLOWED_DESIGNATOR_LOOKALIKES:
                continue
            if _is_allowed_hyphen_family(scan_line, match.start()):
                continue
            # Allow package/voltage/part suffixes like "3.3V" (V not in prefix set) or "R3" inside "3-R3"?
            # Skip single-letter lowercase words like "d1" only if not a refdes; here prefix+digits is always refdes.
            key = (match.start(), tok)
            seen_on_line.add(key)
            kind = "manifest refdes" if tok.lower() in manifest_refs_lower else "component refdes"
            issues.append(
                LintIssue(
                    file=rel_display,
                    line=lineno,
                    rule="forbidden-refdes",
                    token=tok,
                    message=f"Forbidden {kind} '{tok}' in checklist",
                )
            )

        # Check embedded designator substrings inside snake_case/kebab-case identifiers.
        for match in EMBEDDED_REFDES_RE.finditer(scan_line):
            tok = match.group(0)
            if tok.upper() in ALLOWED_DESIGNATOR_LOOKALIKES:
                continue
            if _is_allowed_hyphen_family(scan_line, match.start()):
                continue
            if any(start == match.start() and found.lower() == tok.lower() for start, found in seen_on_line):
                continue
            prev_ch = scan_line[match.start() - 1] if match.start() > 0 else ""
            next_ch = scan_line[match.end()] if match.end() < len(scan_line) else ""
            is_embedded_delim = prev_ch in ("_", "-") or next_ch in ("_", "-")
            if tok.lower() in manifest_refs_lower or is_embedded_delim:
                issues.append(
                    LintIssue(
                        file=rel_display,
                        line=lineno,
                        rule="forbidden-embedded-refdes",
                        token=tok,
                        message=f"Forbidden embedded refdes '{tok}' in identifier",
                    )
                )

        # 3. Check forbidden numeric assembled-board quantities.
        for pat in BOARD_QTY_PATTERNS:
            for match in pat.finditer(scan_line):
                tok = match.group(0)
                issues.append(
                    LintIssue(
                        file=rel_display,
                        line=lineno,
                        rule="forbidden-board-qty",
                        token=tok,
                        message=f"Forbidden numeric board quantity '{tok}'",
                    )
                )

    if not has_index_ref:
        issues.append(
            LintIssue(
                file=rel_display,
                line=1,
                rule="missing-index-ref",
                token="INDEX.md",
                message="Checklist file must reference INDEX.md",
            )
        )

    return issues


def check_directory(checklists_dir: Path, manifest_path: Path) -> list[LintIssue]:
    if not checklists_dir.is_dir():
        raise FileNotFoundError(f"Checklists directory not found: {checklists_dir}")
    manifest_refs = load_manifest_refs(manifest_path)
    manifest_refs_lower = {r.lower() for r in manifest_refs}
    issues: list[LintIssue] = []
    for md_path in sorted(checklists_dir.glob("*.md")):
        issues.extend(check_file(md_path, manifest_refs, manifest_refs_lower))
    return issues


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir",
        type=Path,
        default=DEFAULT_CHECKLISTS_DIR,
        help="Checklist directory to lint (default: hardware/checklists)",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=MANIFEST_PATH,
        help="Path to hardware/modules/manifest.json",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    issues = check_directory(args.dir, args.manifest)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": len(issues) == 0,
                    "issue_count": len(issues),
                    "issues": [i.to_dict() for i in issues],
                },
                indent=2,
            )
        )
    elif issues:
        for issue in issues:
            print(f"{issue.file}:{issue.line}: [{issue.rule}] {issue.message}", file=sys.stderr)
        print(f"FAILED: {len(issues)} checklist lint issue(s) found.", file=sys.stderr)
    else:
        count = len(list(args.dir.glob("*.md")))
        print(f"OK: {count} checklist files passed (0 forbidden designators, 0 board quantities, 0 broken links).")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
