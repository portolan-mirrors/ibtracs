#!/usr/bin/env python3
"""Unit tests for the sync decision and the antimeridian cut. No network.

Run: python3 tests/test_sync_tool.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import ibtracs  # noqa: E402
import sync  # noqa: E402

errors: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


# --- the probe ----------------------------------------------------------
recorded = {"etag": '"a"', "last_modified": "Tue, 22 Dec 2026 09:49:53 GMT", "content_length": 10}
check(sync.upstream_changed(recorded, dict(recorded)) == [], "identical headers must read as unchanged")
check(sync.upstream_changed(recorded, {**recorded, "etag": '"b"'}) == ["etag"], "a new ETag is a change")
check(sync.upstream_changed({}, recorded) == list(sync.SIGNAL), "a first run is always due")


# --- what changed, and what needs --force ---------------------------------
def state(hash_1980: str, checksum_tiles: str, size_tiles: int) -> dict:
    part = {"hash": hash_1980, "checksum": "c-" + hash_1980, "size": 10}
    return {
        "tiles": {"track-points": {"checksum": checksum_tiles, "size": size_tiles}},
        "collections": {"track-points": {"partitions": {"1980": part, "1981": {"hash": "x", "checksum": "cx", "size": 10}}}},
    }


old = state("h1", "t1", 100 * 1024 * 1024)
same = state("h1", "t1", 100 * 1024 * 1024)
new = state("h2", "t2", 100 * 1024 * 1024)
check(sync.changed_seasons(old, same) == {"track-points": []}, "no season changed")
check(sync.changed_seasons(old, new) == {"track-points": ["1980"]}, "only 1980 changed")
check(sync.forced_paths(old, same) == [], "unchanged tiles need no --force")
check(sync.forced_paths(old, new) == ["track-points/track-points.pmtiles"],
      f"changed multipart tiles need --force: {sync.forced_paths(old, new)}")
small = state("h2", "t2", 1024)
check(sync.forced_paths(old, small) == [], "a single-part upload is compared by MD5 and needs no --force")


# --- the antimeridian cut ---------------------------------------------------
line = ibtracs._wrap_line([170.0, 175.0, 185.0, 190.0], [10.0, 11.0, 12.0, 13.0])
check(line is not None and line.geom_type == "MultiLineString", "a crossing track becomes a MultiLineString")
if line is not None and line.geom_type == "MultiLineString":
    xs = [x for part in line.geoms for x, _ in part.coords]
    check(min(xs) >= -180 and max(xs) <= 180, f"coordinates wrapped into -180..180: {xs}")
    first, second = line.geoms
    check(first.coords[-1] == (180.0, 11.5), f"cut at 180 with interpolated latitude: {first.coords[-1]}")
    check(second.coords[0] == (-180.0, 11.5), f"second part starts at -180: {second.coords[0]}")
loop = ibtracs._wrap_line([130.0, 132.0, 131.0, 131.0, 133.0], [20.0, 21.0, 22.0, 20.5, 20.5])
check(loop is not None and loop.geom_type == "LineString", "a self-crossing loop stays one LineString")
check(ibtracs._wrap_line([100.0, 100.0], [10.0, 10.0]) is None, "one distinct position gives no line")
east = ibtracs._wrap_line([200.0, 210.0], [15.0, 16.0])
check(east is not None and list(east.coords) == [(-160.0, 15.0), (-150.0, 16.0)],
      f"a track wholly east of 180 is shifted by 360: {east}")

if errors:
    print("\n".join(f"error  {e}" for e in errors))
    raise SystemExit(1)
print("OK: sync decisions and the antimeridian cut behave as documented")
