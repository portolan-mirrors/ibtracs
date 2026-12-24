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
along = ibtracs._wrap_line([179.9, 180.0, 180.0, 179.9], [1.0, 2.0, 3.0, 4.0])
check(along is not None and along.geom_type == "LineString"
      and [x for x, _ in along.coords] == [179.9, 180.0, 180.0, 179.9],
      f"a track that runs along 180 and turns back stays whole on its side: {along}")
along_east = ibtracs._wrap_line([180.0, 180.0, 180.5], [1.0, 2.0, 3.0])
check(along_east is not None and along_east.geom_type == "LineString"
      and [x for x, _ in along_east.coords] == [-180.0, -180.0, -179.5],
      f"a track that starts along 180 takes the side it moves to: {along_east}")
west = ibtracs._wrap_line([-170.0, -180.0, -185.0], [1.0, 2.0, 3.0])
check(west is not None and west.geom_type == "MultiLineString"
      and west.geoms[1].coords[-1] == (175.0, 3.0), f"a westward crossing through -180: {west}")


# --- archiving superseded seasons ------------------------------------------
calls: list[str] = []


def fake_archive(label: str) -> dict:
    calls.append(label)
    return {"label": label}


final = {"hash": "h1", "provisional_rows": 0, "content_updated": "2026-12-20T09:00:00Z",
         "versions": [{"label": "2026-12-01T090000Z"}]}
prov = {"hash": "h1", "provisional_rows": 5, "content_updated": "2026-12-20T09:00:00Z", "versions": []}
versions, changed = build.revise(final, "h1", True, fake_archive)
check(not changed and calls == [] and versions == final["versions"], "an unchanged season is left alone")
versions, changed = build.revise(final, "h2", True, fake_archive)
check(changed and calls == ["2026-12-20T090000Z"]
      and [v["label"] for v in versions] == ["2026-12-01T090000Z", "2026-12-20T090000Z"],
      f"a changed final season is archived under the time it became current: {versions}")
calls.clear()
versions, changed = build.revise(prov, "h2", True, fake_archive)
check(changed and calls == [] and versions == [], "a provisional season is replaced in place")
versions, changed = build.revise(final, "h2", False, fake_archive)
check(changed and calls == [], "without --archive nothing is fetched")
versions, changed = build.revise(None, "h1", True, fake_archive)
check(changed and calls == [] and versions == [], "a new season has no versions")


def failing_archive(label: str) -> dict:
    raise RuntimeError("checksum mismatch")


try:
    build.revise(final, "h2", True, failing_archive)
    errors.append("a failed archive must stop the build")
except RuntimeError:
    pass

# archive_previous against a fake bucket: a first run archives the recorded
# file; a retry after a half-finished publish (current already replaced by
# this build) takes the archive it uploaded; anything else stops the build.
import tempfile  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    current = "track-points/1990s/1990/track-points-1990.parquet"
    archive = "track-points/1990s/1990/versions/2026-12-20T090000Z.parquet"
    served: dict[str, bytes] = {}

    def fake_fetch(url: str, dest: Path) -> None:
        import urllib.error

        rel = url[len(build.cd.PUBLIC_BASE) + 1:]
        if rel not in served:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        dest.write_bytes(served[rel])

    def digest(data: bytes) -> str:
        probe = Path(tmp) / "probe"
        probe.write_bytes(data)
        return build.sha256_file(probe)

    real_fetch, real_catalog = build.fetch, build.CATALOG
    build.fetch, build.CATALOG = fake_fetch, Path(tmp)
    try:
        old = {**final, "checksum": digest(b"A"), "rows": 1, "start": "a", "end": "b"}
        new_sum = digest(b"C")

        def attempt() -> str:
            try:
                entry = build.archive_previous("track-points", 1990, old, "2026-12-20T090000Z", new_sum)
            except RuntimeError:
                return "stopped"
            kept = Path(tmp) / archive
            if entry["checksum"] != old["checksum"] or build.sha256_file(kept) != old["checksum"]:
                return "wrong archive"
            return "ok"

        served = {current: b"A"}
        check(attempt() == "ok", "a first run archives the recorded published file")
        served = {current: b"C", archive: b"A"}
        check(attempt() == "ok", "a retry reuses the archive it already uploaded")
        served = {current: b"C"}
        check(attempt() == "stopped", "a replaced file with no archive stops the build")
        served = {current: b"B", archive: b"A"}
        check(attempt() == "stopped", "an unrecorded version in the bucket stops the build, not overwritten")
        served = {current: b"C", archive: b"X"}
        check(attempt() == "stopped", "an archive with other bytes than the recorded version stops the build")

        # check_published: every season, changed or not, before replacing.
        real_head = build.published_head
        heads_by_rel: dict[str, tuple[str, int] | None] = {}
        build.published_head = lambda rel: heads_by_rel.get(rel)
        try:
            rec = {"md5": "a" * 32, "size": 10}
            this = {"md5": "c" * 32, "size": 12}

            def guarded(recorded: dict = rec) -> str:
                try:
                    build.check_published("track-points", 1990, recorded, this)
                    return "ok"
                except RuntimeError:
                    return "stopped"

            heads_by_rel = {current: ("a" * 32, 10)}
            check(guarded() == "ok", "the recorded version may be replaced")
            heads_by_rel = {current: ("c" * 32, 12)}
            check(guarded() == "ok", "this build's own file from an earlier attempt is fine")
            heads_by_rel = {current: ("b" * 32, 10)}
            check(guarded() == "stopped", "an unrecorded version stops the build, even when rows revert")
            heads_by_rel = {}
            check(guarded() == "stopped", "a recorded season missing from the bucket stops the build")
            heads_by_rel = {current: ("x-2", 11)}
            check(guarded() == "stopped", "a multipart object of an unrecorded size stops the build")
            heads_by_rel = {current: ("x-2", 10)}
            check(guarded() == "ok", "a multipart object of the recorded size passes")
            heads_by_rel = {current: ("b" * 32, 11)}
            check(guarded({"size": 10}) == "stopped", "a state without md5 still compares sizes")
            heads_by_rel = {current: ("b" * 32, 12)}
            check(guarded({"size": 10}) == "stopped",
                  "a pre-MD5 state: the new file is still compared by its MD5, not only its size")
            heads_by_rel = {current: ("b" * 32, 10)}
            check(guarded({"size": 10}) == "ok", "a pre-MD5 state: the recorded size passes")
        finally:
            build.published_head = real_head
    finally:
        build.fetch, build.CATALOG = real_fetch, real_catalog

# A season of one position gets a Point footprint, not a degenerate polygon.
check(build.bbox_polygon([-50.0, 10.0, -50.0, 10.0])["type"] == "Point", "a zero-area bbox is a Point")
check(build.bbox_polygon([-50.0, 10.0, -49.0, 10.0])["type"] == "LineString", "a flat bbox is a LineString")


# --- sync.main: one HEAD per run, and never the recorded state -------------
heads: list[int] = []
runs: list[list[str]] = []
real_head, real_run = sync.ibtracs.head, sync.subprocess.run


def fake_head() -> dict:
    heads.append(1)
    return {"url": "u", "etag": '"new"', "last_modified": "x", "content_length": 1}


def fake_run(cmd, check):  # noqa: ARG001 - mirrors subprocess.run
    runs.append(cmd)
    out = Path(cmd[cmd.index("--state-out") + 1])
    out.write_text('{"collections": {}, "tiles": {}}')


def main_with(argv: list[str]) -> int:
    real_argv = sys.argv
    sys.argv = ["sync.py", *argv]
    try:
        return sync.main()
    finally:
        sys.argv = real_argv


sync.ibtracs.head, sync.subprocess.run = fake_head, fake_run
try:
    with tempfile.TemporaryDirectory() as tmp:
        side = str(Path(tmp) / "state.json")
        main_with(["--dry-run"])
        check(len(heads) == 1 and runs == [], "a dry run sends one HEAD and builds nothing")
        heads.clear()
        main_with(["--rebuild", "--state-out", side])
        check(heads == [] and len(runs) == 1, "--rebuild sends no HEAD and builds once")
        runs.clear()
        try:
            main_with(["--rebuild", "--state-out", str(sync.STATE)])
            errors.append("a rebuild into state/partitions.json must be refused")
        except SystemExit as exc:
            check(exc.code != 0 and runs == [], "the refusal builds nothing")
        try:
            main_with(["--rebuild"])
            errors.append("a rebuild without --state-out must be refused")
        except SystemExit as exc:
            check(exc.code != 0, "a rebuild without --state-out exits non-zero")
finally:
    sync.ibtracs.head, sync.subprocess.run = real_head, real_run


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
second = observation("2000001N10310", "2000-01-01 03:00:00")
second[schema.COLUMNS.index("LAT")], second[schema.COLUMNS.index("LON")] = "10.12345", "-50.98765"
good = fixture([schema.COLUMNS, units, observation("2000001N10310", "2000-01-01 00:00:00"), second])
bad = fixture([schema.COLUMNS, observation("2000001N10310", "2000-01-01 00:00:00"),
               observation("2000001N10310", "2000-01-01 03:00:00")])
import duckdb  # noqa: E402

try:
    duckdb.connect().execute("INSTALL spatial")
    spatial = True
except duckdb.IOException as exc:  # no network and no cached extension
    spatial = False
    print(f"note: CSV fixture tests skipped; DuckDB spatial cannot be installed ({exc})")
con = ibtracs.connect() if spatial else None
if con is not None:
    try:
        check(ibtracs.load_points(con, good) == 2, "both observations load, from a path with an apostrophe")
        facts = ibtracs.season_facts(con, "points", 2000)
        w, s_, e, n = facts["bbox"]
        check(w <= -50.98765 and s_ <= 10.0 and e >= -50.0 and n >= 10.12345,
              f"the rounded bbox encloses every position: {facts['bbox']}")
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
