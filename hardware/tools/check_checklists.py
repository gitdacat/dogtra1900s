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
ALLOWED_DESIGNATOR_LOOKALIKES = {"C0G"}

# Standalone reference designators such as U201, C302, AE301, CV301, H1.
# Negative lookbehind/lookahead on '-' and '_' prevents false positives on
# hyphenated part families like ESP32-C3 while preserving rule-name checks below.
STANDALONE_REFDES_RE = re.compile(
    r"(?<![A-Za-z0-9_-])"
    r"(?:AE|CV|FB|FL|JP|TP|C|D|H|J|L|Q|R|U|Y)\d{1,4}[A-Z]?"
    r"(?![A-Za-z0-9_-])"
)

# Embedded designator tokens inside snake_case/kebab-case rule, range, or net identifiers
# such as rf_u201_track_clearance, ant_c302_pad, or H1-H4.
EMBEDDED_REFDES_RE = re.compile(
    r"(?i)(?:^|(?<=[_-]))"
    r"(?:ae|cv|fb|fl|jp|tp|[cdhjlqruy])\d{1,4}[a-z]?"
    r"(?=$|(?=[_-])|[.;,:`\"')\]])"
)

# Numeric assembled-board quantities forbidden by AGENTS.md.
BOARD_QTY_PATTERNS = (
    re.compile(r"\b\d+(?:\s|-)*(?:assembled\s+)?(?:boards?|pcs|pieces|panels?|units?)\b", re.IGNORECASE),
    re.compile(r"\b(?:qty|quantity|moq)\s*(?:[:=]|of)?\s*\d+\b", re.IGNORECASE),
    re.compile(r"\b(?:order|ordering|assemble|assembled)\s+(?:of\s+)?\d+\b", re.IGNORECASE),
)

# Matches Markdown links [label](target) while skipping images ![alt](src) if any.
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
        # 1. Check relative Markdown links.
        for match in MD_LINK_RE.finditer(raw_line):
            target = match.group(2).strip()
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

        # 2. Check standalone reference designators and manifest refs.
        seen_on_line: set[tuple[int, str]] = set()
        for match in STANDALONE_REFDES_RE.finditer(scan_line):
            tok = match.group(0)
            if tok in ALLOWED_DESIGNATOR_LOOKALIKES:
                continue
            key = (match.start(), tok)
            seen_on_line.add(key)
            kind = "manifest refdes" if tok in manifest_refs else "component refdes"
            issues.append(
                LintIssue(
                    file=rel_display,
                    line=lineno,
                    rule="forbidden-refdes",
                    token=tok,
                    message=f"Forbidden {kind} '{tok}' in checklist",
                )
            )

        # Check embedded designator substrings (e.g. rf_u201_track_clearance, _c302_).
        for match in EMBEDDED_REFDES_RE.finditer(scan_line):
            tok = match.group(0)
            if tok.upper() in ALLOWED_DESIGNATOR_LOOKALIKES:
                continue
            # Avoid double-reporting the exact same span already caught by STANDALONE_REFDES_RE.
            if any(start == match.start() and found.lower() == tok.lower() for start, found in seen_on_line):
                continue
            # Only flag embedded tokens if they match a known manifest ref OR contain an underscore/hyphen boundary.
            prev_ch = scan_line[match.start() - 1] if match.start() > 0 else ""
            next_ch = scan_line[match.end()] if match.end() < len(scan_line) else ""
            is_embedded_delim = prev_ch in ("_", "-") or next_ch in ("_", "-")
            if tok.lower() in manifest_refs_lower or is_embedded_delim:
                # Skip hyphenated IC/family names like ESP32-C3 or GALI-21+ if not a manifest ref.
                if prev_ch == "-" and tok.lower() not in manifest_refs_lower:
                    continue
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


def lint_directory(checklists_dir: Path, manifest_path: Path = MANIFEST_PATH) -> tuple[list[Path], list[LintIssue]]:
    if not checklists_dir.is_dir():
        raise FileNotFoundError(f"Checklists directory not found: {checklists_dir}")
    manifest_refs = load_manifest_refs(manifest_path)
    manifest_refs_lower = {ref.lower() for ref in manifest_refs}

    md_files = sorted(checklists_dir.glob("*.md"))
    if not md_files:
        raise FileNotFoundError(f"No Markdown files found in {checklists_dir}")

    all_issues: list[LintIssue] = []
    for md_path in md_files:
        all_issues.extend(check_file(md_path, manifest_refs, manifest_refs_lower))
    return md_files, all_issues


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lint hardware/checklists/*.md for forbidden refdes, board quantities, and broken links."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=DEFAULT_CHECKLISTS_DIR,
        help=f"Checklists directory (default: {DEFAULT_CHECKLISTS_DIR})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON report.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    checklists_dir = args.dir.resolve()

    md_files, issues = lint_directory(checklists_dir)

    if args.json:
        payload = {
            "ok": len(issues) == 0,
            "directory": str(checklists_dir),
            "files_checked": len(md_files),
            "issue_count": len(issues),
            "issues": [issue.to_dict() for issue in issues],
        }
        print(json.dumps(payload, indent=2))
    else:
        if issues:
            for issue in issues:
                print(f"{issue.file}:{issue.line}: [{issue.rule}] {issue.token} — {issue.message}")
            print(f"FAIL: {len(issues)} issue(s) across {len(md_files)} checklist file(s).")
        else:
            print(f"PASS: {len(md_files)} checklist file(s) checked, 0 issues.")

    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
