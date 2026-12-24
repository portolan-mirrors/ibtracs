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

import sys  # noqa: E402

sys.path.insert(0, str(ROOT / "tools"))
import catalog_def as cd  # noqa: E402

# Large measured counts are flagged anywhere. Small ones (such as the number
# of single-position storms) are flagged only next to a word that counts
# data, so a distance like "100 km" or "17 U.S.C. 105" is not mistaken for one.
COUNT_NOUN = (r"(?:\s+(?!(?:for|to|of|in|on|at|by|from|with|past|than|and|or|km|kt|nmile|degrees?)\b)"
              r"[A-Za-z][A-Za-z-]*){0,2}\s+(?:storms?|seasons?|rows?|lines?|positions?|points?|files?|tracks?|items?)\b")
counts: dict[str, bool] = {}
for path in CATALOG.glob("*/collection.json"):
    doc = json.loads(path.read_text())
    for key in ("table:row_count", "partition:file_count", "ibtracs:skipped_single_position_storms"):
        if isinstance(doc.get(key), int):
            counts[str(doc[key])] = doc[key] >= 1000


def nav_targets(readme: Path) -> dict[str, str]:
    """The four navigation links a README must carry, by label."""
    rel = readme.parent.relative_to(CATALOG).as_posix()
    if rel == ".":
        json_path = "catalog.json"
    elif (readme.parent / "collection.json").exists():
        json_path = f"{rel}/collection.json"
    else:
        json_path = f"{rel}/catalog.json"
    return {
        "Open in data browser": f"{cd.BROWSER}/{json_path}",
        "Source repository": cd.REPO,
        "Report a problem": f"{cd.REPO}/issues",
        "Hosting repository": cd.HOSTING,
    }


errors: list[str] = []
texts = [(p, p.read_text()) for p in sorted(CATALOG.rglob("*.md"))]
for path in [CATALOG / "catalog.json", *sorted(CATALOG.glob("*/collection.json"))]:
    texts.append((path, json.loads(path.read_text()).get("description", "")))
for path, text in texts:
    rel = path.relative_to(ROOT)
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    prose = re.sub(r"~~~.*?~~~", "", prose, flags=re.S)
    prose = re.sub(r"<!--.*?-->", "", prose, flags=re.S)
    # Counts are checked in inline code too (a reader sees them); links are
    # looked for only outside it (a link in backticks does not render).
    rendered = re.sub(r"`[^`\n]*`", "", prose)
    for match in SEPARATED.finditer(prose):
        errors.append(f"{rel}: hand-written count {match.group(0)!r}; point at the metadata or a query")
    for number, anywhere in counts.items():
        # A count may end a sentence ("... is 730868."), but is not part of a
        # longer number or a decimal.
        pattern = rf"(?<!\d)(?<!\d\.){number}(?!\d|\.\d)`?" + ("" if anywhere else COUNT_NOUN)
        if re.search(pattern, prose, flags=re.I):
            errors.append(f"{rel}: states the current count {number}; it drifts on the next update")
    if path.name == "README.md":
        # In the rendered text: not in a code block or an HTML comment.
        for label, href in nav_targets(path).items():
            if f"[{label}]({href})" not in rendered:
                errors.append(f"{rel}: no navigation link [{label}]({href})")

if errors:
    print("\n".join(f"error  {e}" for e in errors))
    raise SystemExit(1)
print(f"OK: {len(texts)} documents state no data counts and READMEs carry navigation links")
