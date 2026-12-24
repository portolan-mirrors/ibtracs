#!/usr/bin/env python3
"""The published prose states no numbers measured from the data.

Every NCEI update changes row counts, storm counts and extents, but nothing
rewrites the prose. So the docs point at `table:row_count`, `extent` and
queries instead. This gate fails on a number with a thousands separator, or
on any current count from collection.json, appearing in a README.md,
AGENTS.md or a STAC description. It also checks that every README carries the
four navigation links.

Run: python3 tests/test_docs.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
SEPARATED = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?![\w])")
NAV = ("Open in data browser", "Source repository", "Report a problem", "Hosting repository")

counts: set[str] = set()
for path in CATALOG.glob("*/collection.json"):
    doc = json.loads(path.read_text())
    for key in ("table:row_count", "ibtracs:skipped_single_position_storms"):
        if isinstance(doc.get(key), int) and doc[key] >= 100:
            counts.add(str(doc[key]))

errors: list[str] = []
texts = [(p, p.read_text()) for p in sorted(CATALOG.rglob("*.md"))]
for path in [CATALOG / "catalog.json", *sorted(CATALOG.glob("*/collection.json"))]:
    texts.append((path, json.loads(path.read_text()).get("description", "")))
for path, text in texts:
    rel = path.relative_to(ROOT)
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    for match in SEPARATED.finditer(prose):
        errors.append(f"{rel}: hand-written count {match.group(0)!r}; point at the metadata or a query")
    for number in counts:
        if re.search(rf"(?<!\d){number}(?!\d)", prose):
            errors.append(f"{rel}: states the current count {number}; it drifts on the next update")
    if path.name == "README.md":
        missing = [n for n in NAV if n not in text]
        if missing:
            errors.append(f"{rel}: navigation links missing: {missing}")

if errors:
    print("\n".join(f"error  {e}" for e in errors))
    raise SystemExit(1)
print(f"OK: {len(texts)} documents state no data counts and READMEs carry navigation links")
