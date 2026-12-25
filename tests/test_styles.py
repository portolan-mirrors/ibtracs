#!/usr/bin/env python3
"""Every style is registered, and every `match` value in it occurs in the data.

The PMTiles the styles read is a visual asset, not only a rel:pmtiles link.

A legend entry for a value the data lacks is the most visible defect a map
can have, and an upstream release can remove a value. The registration half
runs everywhere; the data half needs the season GeoParquet, so it skips
under CI_LIGHT=1 and runs on every full build and sync.

Run: python3 tests/test_styles.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import styles  # noqa: E402

CATALOG = ROOT / "catalog"
errors: list[str] = []


def match_values(expr) -> tuple[str, list] | None:
    """(column, labels) of a ["match", ["get", col], v1, c1, ..., fallback], or of
    a ["case", ["==", ["get", col], v1], c1, ..., fallback] on one column."""
    if not (isinstance(expr, list) and expr):
        return None
    if expr[0] == "match":
        labels = expr[2:-1:2]
        bad = [v for v in labels if isinstance(v, bool) or not isinstance(v, (str, int, float, list))]
        if bad:
            errors.append(f"match labels must be strings or numbers, not {bad}")
        return expr[1][1], labels
    if expr[0] == "case":
        tests = expr[1:-1:2]
        if all(isinstance(t, list) and t[0] == "==" and t[1][0] == "get" for t in tests):
            columns = {t[1][1] for t in tests}
            if len(columns) == 1:
                return columns.pop(), [t[2] for t in tests]
    return None


for coll, defs in styles.STYLES.items():
    collection = json.loads((CATALOG / coll / "collection.json").read_text())
    registered = {a["href"] for a in collection["assets"].values() if "style" in a.get("roles", [])}
    defaults = sorted(a["href"] for a in collection["assets"].values()
                      if {"style", "default"} <= set(a.get("roles", [])))
    wanted = [f"./styles/{d['name']}.json" for d in defs if d.get("default")]
    if defaults != wanted or len(wanted) != 1:
        errors.append(f"{coll}: default style assets {defaults}, expected {wanted} from tools/styles.py")
    others = [k for k, a in collection["assets"].items()
              if "default" in a.get("roles", []) and "style" not in a.get("roles", [])]
    if others:
        errors.append(f"{coll}: non-style assets carry the default role: {others}")
    # A data browser draws assets, never links: the tiles the styles read must
    # be a visual asset, at the rel:pmtiles link's href, with size and checksum.
    tiles_href = f"./{styles.SOURCES[coll][0]}"
    links = [ln["href"] for ln in collection["links"] if ln.get("rel") == "pmtiles"]
    visual = [a for a in collection["assets"].values() if a.get("type") == "application/vnd.pmtiles"]
    if links != [tiles_href] or [a["href"] for a in visual] != [tiles_href]:
        errors.append(f"{coll}: expected one rel:pmtiles link and one PMTiles asset at {tiles_href}")
    elif "visual" not in visual[0].get("roles", []) or not {"file:size", "file:checksum"} <= visual[0].keys():
        errors.append(f"{coll}: the PMTiles asset needs the visual role, file:size and file:checksum")
    for style in defs:
        href = f"./styles/{style['name']}.json"
        if href not in registered:
            errors.append(f"{coll}: {href} is not registered as a style asset")
        on_disk = json.loads((CATALOG / coll / "styles" / f"{style['name']}.json").read_text())
        if on_disk != styles.style_doc(coll, style):
            errors.append(f"{coll}: {href} differs from tools/styles.py (run tools/build.py)")

if os.environ.get("CI_LIGHT") == "1":
    print("note: CI_LIGHT is set; match values not checked against data")
else:
    import duckdb

    con = duckdb.connect()
    for coll, defs in styles.STYLES.items():
        files = f"{CATALOG.as_posix()}/{coll}/*/*/{coll}-*.parquet"
        for style in defs:
            found = match_values(style["color"])
            if found is None:
                continue
            column, labels = found
            present = {row[0] for row in con.execute(
                f'SELECT DISTINCT "{column}" FROM read_parquet(\'{files}\')').fetchall()}
            for label in labels:
                if label not in present:
                    errors.append(f"{coll} style {style['name']}: {column} = {label!r} has no rows")

if errors:
    print("\n".join(f"error  {e}" for e in errors))
    raise SystemExit(1)
print("OK: styles registered, generated from tools/styles.py, and every match value occurs in the data")
