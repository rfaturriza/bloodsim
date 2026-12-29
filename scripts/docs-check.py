#!/usr/bin/env python3
"""Verify required documentation files, ADR indexing, placeholders, and relative Markdown links."""

import pathlib
import re
import sys

def main() -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    required = [
        "README.md",
        "LICENSE",
        "NOTICE",
        "CONTRIBUTING.md",
        "AGENTS.md",
        "CLAUDE.md",
        ".gitignore",
        "docs/PRD.md",
        "docs/ARCHITECTURE.md",
        "docs/SPEC-VM.md",
        "docs/SPEC-AOSP-GRAPHICS.md",
        "docs/SPEC-CROSSPLATFORM-ABI.md",
        "docs/SPEC-MCP-ADB.md",
        "docs/PLAN.md",
        "docs/RISK-REGISTER.md",
        "docs/adr/README.md",
        "packages/README.md",
        "scripts/README.md",
    ]
    missing = [p for p in required if not (root / p).is_file()]
    if missing:
        print("Missing required files:", missing, file=sys.stderr)
        return 1

    adr_index = (root / "docs/adr/README.md").read_text(encoding="utf-8")
    adr_files = sorted((root / "docs/adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
    unindexed = [f.name for f in adr_files if f.name not in adr_index]
    if unindexed:
        print("Unindexed ADR files:", unindexed, file=sys.stderr)
        return 1

    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    placeholder_re = re.compile(r"\b(TODO|TBD|FIXME)\b")
    broken = []
    placeholders = []

    for md in sorted(root.rglob("*.md")):
        if ".git" in md.parts or ".blood" in md.parts:
            continue
        text = md.read_text(encoding="utf-8")
        in_fence = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            if md.relative_to(root).parts[0] == "docs" and placeholder_re.search(line):
                placeholders.append(f"{md.relative_to(root)}:{lineno}: {stripped}")
            for m in link_re.finditer(line):
                target = m.group(1).strip()
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                rel_path = target.split("#", 1)[0]
                if not rel_path:
                    continue
                resolved = (md.parent / rel_path).resolve()
                if not resolved.exists():
                    broken.append(f"{md.relative_to(root)}:{lineno} -> {target}")

    if placeholders:
        print("Found placeholder markers in docs/:", file=sys.stderr)
        for p in placeholders:
            print(" ", p, file=sys.stderr)
        return 1

    if broken:
        print("Found broken relative links:", file=sys.stderr)
        for b in broken:
            print(" ", b, file=sys.stderr)
        return 1

    print(
        f"OK: {len(required)} required files, {len(adr_files)} indexed ADRs, "
        "0 broken links, 0 placeholders."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
