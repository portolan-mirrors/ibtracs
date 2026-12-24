#!/usr/bin/env python3
"""Every collection publishes an items.parquet that mirrors its item JSON.

The mirror must be stac-geoparquet with id, stac_version, assets, bbox and
geometry columns, hold exactly one row per item JSON in the collection, and be
registered as a collection asset with the collection-mirror role and the
checksum of the file on disk. tools/build.py writes it in both modes, so this
runs in CI too.

Run: python3 tests/test_items.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
REQUIRED = {"id", "stac_version", "assets", "bbox", "geometry"}

try:
    import pyarrow.parquet as pq
except ImportError:
    print("error  pyarrow is not installed: pip install pyarrow")
    raise SystemExit(1)

errors: list[str] = []
checked = 0
for coll_path in sorted(CATALOG.glob("*/collection.json")):
    coll_dir = coll_path.parent
    collection = json.loads(coll_path.read_text())
    mirror = coll_dir / "items.parquet"
    name = coll_dir.name
    if not mirror.exists():
        errors.append(f"{name}: items.parquet is missing (run tools/build.py)")
        continue
    asset = collection.get("assets", {}).get("items", {})
    if "collection-mirror" not in asset.get("roles", []) or asset.get("href") != "./items.parquet":
        errors.append(f"{name}: no collection-mirror asset for ./items.parquet")
    digest = "1220" + hashlib.sha256(mirror.read_bytes()).hexdigest()
    if asset.get("file:checksum") != digest:
        errors.append(f"{name}: items asset file:checksum does not match items.parquet")
    table = pq.read_table(mirror)
    missing = REQUIRED - set(table.column_names)
    if missing:
        errors.append(f"{name}: items.parquet lacks {sorted(missing)}")
        continue
    items = {json.loads(p.read_text())["id"] for p in coll_dir.glob("*/*/*.json")
             if json.loads(p.read_text()).get("type") == "Feature"}
    rows = table.column("id").to_pylist()
    if len(rows) != len(set(rows)) or set(rows) != items:
        errors.append(f"{name}: items.parquet ids differ from the item JSON "
                      f"({len(rows)} rows, {len(items)} items)")
    if set(table.column("collection").to_pylist()) != {name}:
        errors.append(f"{name}: items.parquet rows name another collection")
    checked += 1

if not checked and not errors:
    errors.append("no collection with items found")
if errors:
    print("\n".join(f"error  {e}" for e in errors))
    raise SystemExit(1)
print(f"OK: {checked} collections publish an items.parquet that mirrors their items")
