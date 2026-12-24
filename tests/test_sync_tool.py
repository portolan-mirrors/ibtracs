#!/usr/bin/env python3
"""Unit tests for the sync decision and the antimeridian cut. No network.

Run: python3 tests/test_sync_tool.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build  # noqa: E402
import ibtracs  # noqa: E402
import schema  # noqa: E402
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

# Positions exactly on the antimeridian (storm 1942361S12172 has 179.8, 180.0,
# 180.3): split there, keep every position modulo 360.
on = ibtracs._wrap_line([179.8, 180.0, 180.3], [1.0, 2.0, 3.0])
check(on is not None and on.geom_type == "MultiLineString", f"a track through 180.0 is split: {on}")
if on is not None and on.geom_type == "MultiLineString":
    check(on.geoms[0].coords[-1] == (180.0, 2.0) and on.geoms[1].coords[0] == (-180.0, 2.0),
          f"the split is at the observed meridian position: {on}")
    check(abs(on.geoms[1].coords[-1][0] - (180.3 - 360)) < 1e-9, f"180.3 maps to -179.7: {on}")
touch = ibtracs._wrap_line([179.8, 180.0, 179.9], [1.0, 2.0, 3.0])
check(touch is not None and touch.geom_type == "LineString", f"touching 180 and turning back stays whole: {touch}")
west = ibtracs._wrap_line([-170.0, -180.0, -185.0], [1.0, 2.0, 3.0])
check(west is not None and west.geom_type == "MultiLineString"
      and west.geoms[1].coords[-1] == (175.0, 3.0), f"a westward crossing through -180: {west}")


# --- archiving superseded seasons ------------------------------------------
calls: list[str] = []


def fake_archive(label: str) -> dict:
    calls.append(label)
    return {"label": label}


final = {"hash": "h1", "provisional_rows": 0, "versions": [{"label": "2026-12-01"}]}
prov = {"hash": "h1", "provisional_rows": 5, "versions": []}
versions, changed = build.revise(final, "h1", True, "2026-12-24", fake_archive)
check(not changed and calls == [] and versions == final["versions"], "an unchanged season is left alone")
versions, changed = build.revise(final, "h2", True, "2026-12-24", fake_archive)
check(changed and calls == ["2026-12-24"] and [v["label"] for v in versions] == ["2026-12-01", "2026-12-24"],
      f"a changed final season is archived and keeps its earlier versions: {versions}")
again = {**final, "versions": versions}
versions, _ = build.revise(again, "h3", True, "2026-12-24", fake_archive)
check(versions[-1]["label"] == "2026-12-24-2", f"a second revision on one day gets its own label: {versions}")
calls.clear()
versions, changed = build.revise(prov, "h2", True, "2026-12-24", fake_archive)
check(changed and calls == [] and versions == [], "a provisional season is replaced in place")
versions, changed = build.revise(final, "h2", False, "2026-12-24", fake_archive)
check(changed and calls == [], "without --archive nothing is fetched")
versions, changed = build.revise(None, "h1", True, "2026-12-24", fake_archive)
check(changed and calls == [] and versions == [], "a new season has no versions")


def failing_archive(label: str) -> dict:
    raise RuntimeError("checksum mismatch")


try:
    build.revise(final, "h2", True, "2026-12-24", failing_archive)
    errors.append("a failed archive must stop the build")
except RuntimeError:
    pass


# --- the CSV's units row -----------------------------------------------------
def fixture(rows: list[list[str]]) -> Path:
    import csv
    import tempfile

    handle = tempfile.NamedTemporaryFile("w", suffix="it's.csv", delete=False, newline="")
    writer = csv.writer(handle)
    for row in rows:
        writer.writerow(row)
    handle.close()
    return Path(handle.name)


def observation(sid: str, time: str) -> list[str]:
    values = {"SID": sid, "SEASON": "2000", "NUMBER": "1", "BASIN": "NA", "ISO_TIME": time,
              "LAT": "10.0", "LON": "-50.0", "TRACK_TYPE": "main"}
    return [values.get(c, " ") for c in schema.COLUMNS]


units = [{"SEASON": "Year", "LAT": "degrees_north", "LON": "degrees_east"}.get(c, " ") for c in schema.COLUMNS]
good = fixture([schema.COLUMNS, units, observation("2000001N10310", "2000-01-01 00:00:00"),
                observation("2000001N10310", "2000-01-01 03:00:00")])
bad = fixture([schema.COLUMNS, observation("2000001N10310", "2000-01-01 00:00:00"),
               observation("2000001N10310", "2000-01-01 03:00:00")])
con = ibtracs.connect()
try:
    check(ibtracs.load_points(con, good) == 2, "both observations load, from a path with an apostrophe")
except Exception as exc:  # noqa: BLE001
    errors.append(f"the fixture CSV failed to load: {exc}")
try:
    ibtracs.load_points(con, bad)
    errors.append("a CSV without the units row must be refused, not lose its first observation")
except RuntimeError:
    pass
good.unlink()
bad.unlink()

if errors:
    print("\n".join(f"error  {e}" for e in errors))
    raise SystemExit(1)
print("OK: sync decisions and the antimeridian cut behave as documented")
