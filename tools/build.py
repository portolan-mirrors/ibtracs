#!/usr/bin/env python3
"""Build the catalog from NCEI's IBTrACS CSV.

    python3 tools/build.py --state-out S --csv path/to/ibtracs.ALL.list.v04r01.csv
    python3 tools/build.py --state-out S   # full build, downloads the CSV first
    python3 tools/build.py --no-data       # STAC only, from state/partitions.json

A full build writes, under catalog/ (git ignores all of it):

    <collection>/<decade>/<season>/<collection>-<season>.parquet   one season
    <collection>/<collection>.pmtiles                              all seasons

and records each season's measured facts (rows, extent, time span, size,
sha256, MD5, content hash) in the candidate state file S.
state/partitions.json, which git tracks, describes what is published; the
sync workflow commits S as state/partitions.json only after publishing, and
a full build refuses to write it.

Both modes then write the STAC from that state file: the item per season,
the decade subcatalogs and their docs, items.parquet, collection.json and the
root catalog.json. So CI, which has no data, writes the same JSON the last
full build published.

With --archive (the scheduled sync passes it), a season whose rows changed
and whose previous version held no provisional rows keeps that previous file
as an archived version: it is downloaded from the bucket, checked against its
recorded sha256, and stored under the item's versions/ directory. Provisional
seasons are replaced in place, because NCEI defines provisional tracks as
temporary.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import catalog_def as cd  # noqa: E402
import schema  # noqa: E402
import styles  # noqa: E402

ROOT = HERE.parent
CATALOG = ROOT / "catalog"
STATE = ROOT / "state" / "partitions.json"
CACHE = ROOT / ".cache"
PARQUET = "application/vnd.apache.parquet"
METADATA_DOCS = {
    "column-documentation": (schema.DOC_URL, "application/pdf", "IBTrACS v04r01 column documentation (NCEI)",
                             "NCEI's description of every CSV column, with units and code lists. The source of every table:columns description here."),
    "technical-details": (schema.TECH_URL, "application/pdf", "IBTrACS v04r01 technical details (NCEI)",
                          "NCEI's account of sources, provisional data, uncertainty and caveats for use."),
    "change-log": (cd.CHANGE_LOG, "text/plain", "IBTrACS v04r01 change log (NCEI)",
                   "Dates when NCEI added agency best track data or fixed bugs. A change here usually rewrites some seasons."),
}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def decade(season: int) -> str:
    return f"{season // 10 * 10}s"


def season_dir(coll: str, season: int) -> Path:
    return CATALOG / coll / decade(season) / str(season)


def data_name(coll: str, season: int) -> str:
    return f"{cd.COLLECTIONS[coll]['file']}-{season}.parquet"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return "1220" + digest.hexdigest()


def md5_file(path: Path) -> str:
    """The S3 ETag of a single-part upload."""
    digest = hashlib.md5()  # noqa: S324 - matches S3 ETags, not a security use
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def published_head(rel: str) -> tuple[str, int] | None:
    """(ETag, size) of a published object, or None when it is not in the bucket."""
    import ibtracs

    request = urllib.request.Request(f"{cd.PUBLIC_BASE}/{rel}", method="HEAD",
                                     headers={"User-Agent": ibtracs.USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return ((response.headers.get("ETag") or "").strip('"'),
                    int(response.headers.get("Content-Length") or -1))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def check_published(coll: str, season: int, old: dict, new: dict) -> None:
    """Stop if the bucket holds a version of a season that no state records.

    The bucket must hold the recorded file (old), or this build's file (new)
    from an earlier attempt that published it but did not commit the state.
    Anything else is a version that would be overwritten without an archive,
    for example after a half-finished publish followed by an NCEI revert.
    Compared by MD5 ETag for single-part objects when the state records an
    MD5, and by size otherwise (a multipart object, or a state older than the
    MD5 field), which catches every other version of a different size.
    """
    rel = f"{coll}/{decade(season)}/{season}/{data_name(coll, season)}"
    head = published_head(rel)
    if head is None:
        raise RuntimeError(f"{rel} is recorded but not in the bucket. Stop and find it.")
    etag, size = head

    def matches(version: dict) -> bool:
        # MD5 where both sides have one (single-part object, recorded MD5),
        # size otherwise.
        if "-" not in etag and "md5" in version:
            return etag == version["md5"]
        return size == version["size"]

    known = matches(old) or matches(new)
    if not known:
        raise RuntimeError(
            f"{rel}: the bucket holds a version that state/partitions.json does not record "
            "(neither the recorded file nor this build). Stop and find it before publishing."
        )


def fetch(url: str, dest: Path) -> None:
    import ibtracs
    request = urllib.request.Request(url, headers={"User-Agent": ibtracs.USER_AGENT})
    with urllib.request.urlopen(request, timeout=300) as response, open(dest, "wb") as out:
        shutil.copyfileobj(response, out)


# --------------------------------------------------------------------- data


def archive_previous(coll: str, season: int, old: dict, label: str, new_checksum: str) -> dict:
    """Keep the published file of a season, as recorded in old, under versions/.

    The published file is normally the recorded version, and becomes the
    archive. On a retry after a publish that failed half way, it can already
    be this build's file (new_checksum); then the archive uploaded last time
    (its label depends only on old, see revise) must be in the bucket. Any
    other published bytes are a version no state recorded, and the build
    stops rather than overwrite it.
    """
    rel = f"{coll}/{decade(season)}/{season}/{data_name(coll, season)}"
    archived = f"{coll}/{decade(season)}/{season}/versions/{label}.parquet"
    dest = CATALOG / archived
    dest.parent.mkdir(parents=True, exist_ok=True)
    fetch(f"{cd.PUBLIC_BASE}/{rel}", dest)
    current = sha256_file(dest)
    if current == new_checksum:
        try:
            fetch(f"{cd.PUBLIC_BASE}/{archived}", dest)
        except urllib.error.HTTPError as exc:
            dest.unlink(missing_ok=True)
            if exc.code != 404:
                raise
            raise RuntimeError(f"{rel} already holds this build's file but {archived} is not in "
                               "the bucket; the recorded version is lost. Stop and find it.") from exc
        current = sha256_file(dest)
    if current != old["checksum"]:
        dest.unlink()
        raise RuntimeError(
            f"{rel}: the bucket holds a version that state/partitions.json does not record "
            "(neither the recorded file nor this build). Stop and find it before publishing."
        )
    return {"label": label, "size": dest.stat().st_size, "checksum": old["checksum"],
            "hash": old["hash"], "rows": old["rows"], "start": old["start"], "end": old["end"]}


def revise(old: dict | None, new_hash: str, archive: bool, archive_fn) -> tuple[list[dict], bool]:
    """The versions list of a rebuilt season, and whether its rows changed.

    A changed season that held no provisional rows was final: with archive
    on, archive_fn(label) copies the published file to versions/<label> and
    returns its entry. A provisional season is replaced in place. The label
    is the time the superseded version became current (its content_updated,
    without colons), so it is fixed by the old state alone and a retried
    sync reuses it.
    """
    versions = list(old.get("versions", [])) if old else []
    if old is not None and old["hash"] == new_hash:
        return versions, False
    if old is not None and archive and old["provisional_rows"] == 0:
        label = old["content_updated"].replace(":", "")
        if label not in {v["label"] for v in versions}:
            versions.append(archive_fn(label))
    return versions, True


def build_data(csv_path: Path, upstream: dict, state: dict, archive: bool) -> dict:
    import ibtracs

    stamp = now()
    con = ibtracs.connect()
    rows = ibtracs.load_points(con, csv_path)
    written, skipped = ibtracs.build_lines(con)
    print(f"track points: {rows} rows; storm tracks: {written} lines, {skipped} single-position storms skipped")
    new: dict = {"upstream": upstream, "synced": stamp, "collections": {}}
    changed_any = False
    for coll, spec in cd.COLLECTIONS.items():
        old_parts = state.get("collections", {}).get(coll, {}).get("partitions", {})
        # Per table: a season whose storms all have one position has points
        # but no lines, and gets no storm-tracks item until a line exists.
        seasons = ibtracs.seasons(con, spec["table"])
        gone = sorted(set(old_parts) - {str(s) for s in seasons})
        if gone:
            raise RuntimeError(f"{coll}: seasons {gone} vanished upstream; review before publishing")
        parts = {}
        for season in seasons:
            old = old_parts.get(str(season))
            dest = season_dir(coll, season) / data_name(coll, season)
            ibtracs.write_season(con, spec["table"], season, dest)
            facts = ibtracs.season_facts(con, spec["table"], season)
            facts["hash"] = ibtracs.row_hash(con, spec["table"], season)
            facts.update(size=dest.stat().st_size, checksum=sha256_file(dest), md5=md5_file(dest))
            if archive and old is not None:
                # The sync: before anything is replaced, the bucket must hold
                # a version some state records.
                check_published(coll, season, old, facts)
            versions, changed = revise(old, facts["hash"], archive,
                                       lambda label: archive_previous(coll, season, old, label, facts["checksum"]))
            if changed:
                changed_any = True
                facts["content_updated"] = stamp
                if len(versions) > len(old.get("versions", []) if old else []):
                    print(f"  archived {coll} {season} as {versions[-1]['label']}")
            else:
                facts["content_updated"] = old["content_updated"]
            facts["versions"] = versions
            parts[str(season)] = facts
        new["collections"][coll] = {"partitions": parts}
        if coll == "storm-tracks":
            new["collections"][coll]["skipped_single_position_storms"] = skipped
    # Keep the last content change as `changed`, so an unchanged rebuild does
    # not look like new data.
    new["changed"] = stamp if changed_any else state.get("changed", stamp)
    build_tiles(con, new)
    new["documents"] = {}
    CACHE.mkdir(exist_ok=True)
    for key, (url, *_rest) in METADATA_DOCS.items():
        dest = CACHE / url.rsplit("/", 1)[1]
        fetch(url, dest)
        new["documents"][key] = {"size": dest.stat().st_size, "checksum": sha256_file(dest)}
    return new


def build_tiles(con, state: dict) -> None:
    """One PMTiles file per collection from all seasons."""
    import ibtracs

    CACHE.mkdir(exist_ok=True)
    tiles = {}
    queries = {
        "track-points": (
            "SELECT SID, NAME, SEASON, strftime(ISO_TIME, '%Y-%m-%dT%H:%M:%SZ') AS ISO_TIME, BASIN, NATURE, "
            "TRACK_TYPE, WMO_WIND, WMO_PRES, USA_WIND, USA_PRES, USA_SSHS, DIST2LAND, geometry "
            "FROM points ORDER BY USA_SSHS, ISO_TIME",
            ["-Z0", "-z9", "--drop-densest-as-needed", "--extend-zooms-if-still-dropping", "-r1"],
        ),
        "storm-tracks": (
            "SELECT SID, NAME, SEASON, BASIN, TRACK_TYPE, PROVISIONAL, USA_SSHS_MAX, USA_WIND_MAX, WMO_WIND_MAX, "
            "LANDFALL, strftime(START_TIME, '%Y-%m-%dT%H:%M:%SZ') AS START_TIME, geometry "
            "FROM lines ORDER BY USA_SSHS_MAX, SEASON",
            ["-Z0", "-z8", "--no-feature-limit", "--no-tile-size-limit", "--simplification=8"],
        ),
    }
    for coll, (sql, flags) in queries.items():
        spec = cd.COLLECTIONS[coll]
        seq = CACHE / f"{coll}.geojsonl"
        con.execute(f"COPY ({sql}) TO {ibtracs.sql_literal(seq)} WITH (FORMAT gdal, DRIVER 'GeoJSONSeq')")
        out = CATALOG / coll / f"{spec['file']}.pmtiles"
        subprocess.run(
            ["tippecanoe", "-q", "-f", "-o", str(out), "-l", spec["layer"], "-n", spec["title"], *flags, str(seq)],
            check=True,
        )
        seq.unlink()
        tiles[coll] = {"size": out.stat().st_size, "checksum": sha256_file(out)}
    state["tiles"] = tiles


# --------------------------------------------------------------------- STAC


def write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def bbox_polygon(b: list[float]) -> dict:
    """The footprint of a bbox: a Polygon, or a Point or LineString when the
    box has no area (a season of one position, or positions on one line)."""
    w, s, e, n = b
    if w == e and s == n:
        return {"type": "Point", "coordinates": [w, s]}
    if w == e or s == n:
        return {"type": "LineString", "coordinates": [[w, s], [e, n]]}
    return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}


def union_bbox(boxes: list[list[float]]) -> list[float]:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def make_item(coll: str, season: int, facts: dict) -> dict:
    spec = cd.COLLECTIONS[coll]
    noun = "positions" if coll == "track-points" else "storm tracks"
    provisional = facts["provisional_rows"]
    props = {
        "title": f"Season {season} {noun}",
        "description": (
            f"IBTrACS {noun} of season {season}. "
            + ("Holds provisional (real-time) tracks that NCEI replaces after reanalysis; "
               "this item is rewritten when it does." if provisional else
               "No provisional tracks: every track has had reanalysis (TRACK_TYPE main or spur).")
        ),
        "datetime": None,
        "start_datetime": facts["start"],
        "end_datetime": facts["end"],
        "updated": facts["content_updated"],
        "ibtracs:season": season,
        "ibtracs:storm_count": facts["storms"],
        "ibtracs:provisional_rows": provisional,
        "table:row_count": facts["rows"],
    }
    assets = {
        "data": {
            "href": f"./{data_name(coll, season)}",
            "type": PARQUET,
            "roles": ["data"],
            "title": f"{spec['title'].split(':')[0]}, season {season} (GeoParquet)",
            "description": f"Every {'track point' if coll == 'track-points' else 'storm line'} of season {season} as GeoParquet 2.0, zstd.",
            "file:size": facts["size"],
            "file:checksum": facts["checksum"],
        }
    }
    for version in facts.get("versions", []):
        assets[f"version-{version['label']}"] = {
            "href": f"./versions/{version['label']}.parquet",
            "type": PARQUET,
            "roles": ["archive"],
            "title": f"Season {season} as published from {version['label']} until a later revision",
            "description": "The file this item published from the time in its label until NCEI revised "
                           "the season. Never rewritten.",
            "file:size": version["size"],
            "file:checksum": version["checksum"],
            "table:row_count": version["rows"],
        }
    return {
        "type": "Feature",
        "stac_version": "1.1.0",
        "stac_extensions": [
            "https://stac-extensions.github.io/file/v2.1.0/schema.json",
            "https://stac-extensions.github.io/table/v1.2.0/schema.json",
        ],
        "id": str(season),
        "collection": coll,
        "geometry": bbox_polygon(facts["bbox"]),
        "bbox": facts["bbox"],
        "properties": props,
        "links": [
            {"rel": "root", "href": "../../../catalog.json", "type": "application/json", "title": cd.CATALOG["title"]},
            {"rel": "parent", "href": "../catalog.json", "type": "application/json",
             "title": f"Seasons {decade(season)[:-1]} to {int(decade(season)[:-1]) + 9}"},
            {"rel": "collection", "href": "../../collection.json", "type": "application/json", "title": spec["title"]},
        ],
        "assets": assets,
    }


def decade_docs(coll: str, dec: str, seasons: list[int], parts: dict) -> tuple[str, str]:
    spec = cd.COLLECTIONS[coll]
    first = int(dec[:-1])
    lines = [
        f"# {spec['title'].split(':')[0]}, seasons {first} to {first + 9}",
        "",
        f"[Open in data browser]({cd.BROWSER}/{coll}/{dec}/catalog.json) · [Source repository]({cd.REPO}) · "
        f"[Report a problem]({cd.REPO}/issues) · [Hosting repository]({cd.HOSTING})",
        "",
        f"This subcatalog groups the seasons {first} to {first + 9} of the [{coll}](../README.md) collection. "
        "It holds no data of its own. Each season below is one item with one GeoParquet file. Read the "
        "collection [README](../README.md) for the schema and the collection [AGENTS.md](../AGENTS.md) "
        "before you query.",
        "",
        "| Season | Item | Data |",
        "|---|---|---|",
    ]
    for season in seasons:
        lines.append(f"| {season} | [item]({cd.BROWSER}/{coll}/{dec}/{season}/{season}.json) | "
                     f"[{data_name(coll, season)}](./{season}/{data_name(coll, season)}) |")
    readme = "\n".join(lines) + "\n"
    agents = (
        f"# {coll} {dec}: agent notes\n\n"
        f"Subcatalog of [{coll}](../AGENTS.md); the collection AGENTS.md holds the schema, quirks and "
        "recipes. One item per season, id = the season year. To read only these seasons, list their files: "
        f"`{cd.S3_BASE}/{coll}/{dec}/*/{coll}-*.parquet` (in DuckDB, `SET s3_region = 'us-west-2'; "
        "SET s3_url_style = 'path';`), or read the per-season HTTPS URLs that the [README](./README.md) "
        "table links; HTTPS does not list directories.\n"
    )
    return readme, agents


def write_stac(state: dict) -> None:
    child_links, coll_updated = [], []
    for coll, spec in cd.COLLECTIONS.items():
        parts = state["collections"][coll]["partitions"]
        seasons = sorted(int(s) for s in parts)
        items = []
        decades: dict[str, list[int]] = {}
        for season in seasons:
            item = make_item(coll, season, parts[str(season)])
            write_json(season_dir(coll, season) / f"{season}.json", item)
            items.append(absolute_hrefs(item, f"{coll}/{decade(season)}/{season}/{season}.json"))
            decades.setdefault(decade(season), []).append(season)
        sub_links = []
        for dec, decade_seasons in decades.items():
            first = int(dec[:-1])
            title = f"Seasons {first} to {first + 9}"
            sub = {
                "type": "Catalog",
                "stac_version": "1.1.0",
                "stac_extensions": ["https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"],
                "id": f"{coll}-{dec}",
                "title": f"{spec['title'].split(':')[0]}, {title.lower()}",
                "description": f"The {coll} items of seasons {first} to {first + 9}, one per season. See the [collection README](../README.md).",
                "links": [
                    {"rel": "root", "href": "../../catalog.json", "type": "application/json", "title": cd.CATALOG["title"]},
                    {"rel": "parent", "href": "../collection.json", "type": "application/json", "title": spec["title"]},
                    {"rel": "describedby", "href": "./README.md", "type": "text/markdown", "title": "Subcatalog README"},
                    {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown", "title": "Subcatalog agent guide"},
                    *cd.nav_links(f"{coll}/{dec}/catalog.json"),
                    *[{"rel": "item", "href": f"./{s}/{s}.json", "type": "application/geo+json",
                       "title": f"Season {s}"} for s in decade_seasons],
                ],
            }
            write_json(CATALOG / coll / dec / "catalog.json", sub)
            readme, agents = decade_docs(coll, dec, decade_seasons, parts)
            (CATALOG / coll / dec / "README.md").write_text(readme)
            (CATALOG / coll / dec / "AGENTS.md").write_text(agents)
            sub_links.append({"rel": "child", "href": f"./{dec}/catalog.json", "type": "application/json", "title": title})
        write_column_table(coll)
        mirror = CATALOG / coll / "items.parquet"
        write_items_parquet(items, mirror)
        collection = make_collection(coll, state, parts, sub_links, mirror)
        write_json(CATALOG / coll / "collection.json", collection)
        coll_updated.append(collection["updated"])
        child_links.append({"rel": "child", "href": f"./{coll}/collection.json", "type": "application/json",
                            "title": spec["title"]})
    write_root(child_links, max(coll_updated))


def write_column_table(coll: str) -> None:
    """Fill the schema table between the column markers of the collection README."""
    path = CATALOG / coll / "README.md"
    begin, end = "<!-- columns:begin -->", "<!-- columns:end -->"
    text = path.read_text() if path.exists() else ""
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise SystemExit(f"{path.relative_to(ROOT)}: needs exactly one {begin} ... {end} pair "
                         "for the generated schema table")
    rows = ["| Column | Type | Meaning |", "|---|---|---|"]
    for col in cd.table_columns(cd.COLLECTIONS[coll]["table"]):
        meaning = (col["description"].replace("|", "/").replace("&", "&amp;")
                   .replace("<", "&lt;").replace(">", "&gt;"))
        rows.append(f"| `{col['name']}` | {col['type']} | {meaning} |")
    head, rest = text.split(begin, 1)
    _, tail = rest.split(end, 1)
    new = head + begin + "\n" + "\n".join(rows) + "\n" + end + tail
    if new != text:
        path.write_text(new)


def absolute_hrefs(item: dict, json_rel: str) -> dict:
    """A copy of item whose relative asset and link hrefs are absolute URLs.

    items.parquet sits at the collection root, not beside each item, so a
    relative href copied into it would resolve to the wrong place.
    """
    import copy
    import posixpath

    base = f"{cd.PUBLIC_BASE}/{posixpath.dirname(json_rel)}/"
    out = copy.deepcopy(item)
    for entry in [*out.get("links", []), *out.get("assets", {}).values()]:
        href = entry.get("href", "")
        if href and "://" not in href and not href.startswith(("#", "mailto:")):
            entry["href"] = cd.PUBLIC_BASE + "/" + posixpath.normpath(
                posixpath.join(base[len(cd.PUBLIC_BASE) + 1:], href))
    return out


def write_items_parquet(items: list[dict], path: Path) -> None:
    """The stac-geoparquet mirror of the items, with its geo and stac metadata."""
    import stac_geoparquet.arrow as sga

    table = sga.parse_stac_items_to_arrow(items).read_all()
    sga.to_parquet(table, path, compression="zstd")


def make_collection(coll: str, state: dict, parts: dict, sub_links: list[dict], mirror: Path) -> dict:
    spec = cd.COLLECTIONS[coll]
    facts = list(parts.values())
    upstream = state["upstream"]
    total_rows = sum(f["rows"] for f in facts)
    provisional = sorted(int(s) for s, f in parts.items() if f["provisional_rows"])
    assets = {
        "items": {
            "href": "./items.parquet", "type": PARQUET, "roles": ["collection-mirror"],
            "title": "Every season item as stac-geoparquet",
            "description": "One row per season item, with its properties and the href, size and checksum of its "
                           "GeoParquet file. Rebuilt by tools/build.py from the item JSON, which stays normative.",
            "file:size": mirror.stat().st_size, "file:checksum": sha256_file(mirror),
        },
        "source": {
            "href": upstream["url"], "type": "text/csv", "roles": ["source"],
            "title": "ibtracs.ALL.list.v04r01.csv (NCEI)",
            "description": "The NCEI CSV this collection was converted from, at its original location. NCEI rewrites "
                           "it in place; file:size and file:checksum describe the copy the last sync read "
                           "(ibtracs:source_updated is its Last-Modified time).",
            "file:size": upstream["content_length"], "file:checksum": upstream["sha256"],
        },
    }
    # The tiles as an asset as well as a rel:pmtiles link (PORTO-FMT-011): a
    # data browser draws assets, never links. Size and checksum are the
    # published file's, from the state, so a --no-data build writes them too.
    tiles = state["tiles"][coll]
    assets["pmtiles"] = {
        "href": f"./{spec['file']}.pmtiles", "type": "application/vnd.pmtiles", "roles": ["visual"],
        "title": spec["pmtiles_title"],
        "description": "Vector tiles of every season, for the styles below; the default style draws them. "
                       "Query the season GeoParquet for every column.",
        "file:size": tiles["size"], "file:checksum": tiles["checksum"], "pmtiles:layers": [spec["layer"]],
    }
    for key, (url, mtype, title, desc) in METADATA_DOCS.items():
        doc = state["documents"][key]
        assets[key] = {"href": url, "type": mtype, "roles": ["metadata"], "title": title, "description": desc,
                       "file:size": doc["size"], "file:checksum": doc["checksum"]}
    thumb = CATALOG / coll / "thumbnail.png"
    if thumb.exists():
        assets["thumbnail"] = {
            "href": "./thumbnail.png", "type": "image/png", "roles": ["thumbnail"],
            "title": f"{spec['title'].split(':')[0]} in the default style",
            "description": "Every season over a basemap in the default style, rendered by tools/thumbnail.sh.",
            "file:size": thumb.stat().st_size, "file:checksum": sha256_file(thumb),
        }
    for style in styles.STYLES[coll]:
        path = CATALOG / coll / "styles" / f"{style['name']}.json"
        assets[f"style-{style['name']}"] = {
            "href": f"./styles/{style['name']}.json", "type": "application/vnd.mapbox.style+json",
            "roles": ["style", "default"] if style.get("default") else ["style"],
            "title": style["title"], "description": style["description"],
            "file:size": path.stat().st_size, "file:checksum": sha256_file(path),
        }
    # None after a build from a local copy of unknown upstream identity.
    source_updated = None
    if upstream.get("last_modified"):
        source_updated = dt.datetime.strptime(upstream["last_modified"], "%a, %d %b %Y %H:%M:%S %Z").strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    links = [
        {"rel": "root", "href": "../catalog.json", "type": "application/json", "title": cd.CATALOG["title"]},
        {"rel": "parent", "href": "../catalog.json", "type": "application/json", "title": cd.CATALOG["title"]},
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown", "title": "Collection README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown", "title": "Collection agent guide"},
        *cd.LICENSE_LINKS,
        *cd.UPSTREAM_LINKS,
        {"rel": "pmtiles", "href": f"./{spec['file']}.pmtiles", "type": "application/vnd.pmtiles",
         "title": spec["pmtiles_title"], "pmtiles:layers": [spec["layer"]]},
        *cd.nav_links(f"{coll}/collection.json"),
        *sub_links,
    ]
    return {
        "type": "Collection",
        "stac_version": "1.1.0",
        "stac_extensions": cd.COMMON_EXTENSIONS,
        "id": coll,
        "title": spec["title"],
        "description": spec["description"],
        "license": "other",
        "keywords": spec["keywords"],
        "providers": cd.PROVIDERS,
        "extent": {
            "spatial": {"bbox": [union_bbox([f["bbox"] for f in facts])]},
            "temporal": {"interval": [[min(f["start"] for f in facts), max(f["end"] for f in facts)]]},
        },
        "updated": state["changed"],
        "ibtracs:source_updated": source_updated,
        "ibtracs:provisional_seasons": provisional,
        **({"ibtracs:skipped_single_position_storms": state["collections"][coll]["skipped_single_position_storms"]}
           if "skipped_single_position_storms" in state["collections"][coll] else {}),
        "sci:citation": cd.CITATION,
        "sci:doi": "10.25921/82ty-9e16",
        "partition:scheme": "directory",
        "partition:strategy": "temporal",
        "partition:keys": [{"name": "SEASON", "type": "int32",
                            "description": "Storm season; the directory below the decade group is the season year."}],
        "partition:file_count": len(facts),
        "partition:glob": f"{cd.S3_BASE}/{coll}/*/*/{spec['file']}-*.parquet",
        "table:primary_geometry": "geometry",
        "table:row_count": total_rows,
        "table:columns": cd.table_columns(spec["table"]),
        "assets": assets,
        "links": links,
    }


def write_root(child_links: list[dict], updated: str) -> None:
    # tools/icon.svg is the source; the PNG is what readers and graders load.
    icon = CATALOG / "_assets" / "icon.png"
    links = [
        {"rel": "self", "href": f"{cd.PUBLIC_BASE}/catalog.json", "type": "application/json"},
        {"rel": "root", "href": "./catalog.json", "type": "application/json", "title": cd.CATALOG["title"]},
        *child_links,
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown", "title": "Catalog README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown", "title": "Catalog agent guide"},
        *cd.LICENSE_LINKS,
        *cd.UPSTREAM_LINKS,
        *cd.nav_links("catalog.json"),
    ]
    if icon.exists():
        links.append({"rel": "icon", "href": "./_assets/icon.png", "type": "image/png",
                      "title": "Tropical cyclone symbol (catalog icon)"})
    write_json(CATALOG / "catalog.json", {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": ["https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"],
        "id": cd.CATALOG["id"],
        "title": cd.CATALOG["title"],
        "description": cd.CATALOG["description"],
        "keywords": cd.CATALOG["keywords"],
        "updated": updated,
        "links": links,
    })


# --------------------------------------------------------------------- main


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--csv", type=Path, help="a local copy of ibtracs.ALL.list.v04r01.csv")
    parser.add_argument("--no-data", action="store_true", help="write the STAC from state only")
    parser.add_argument("--archive", action="store_true",
                        help="archive superseded final seasons from the bucket (the sync passes this)")
    parser.add_argument("--state-out", type=Path, default=STATE, help="where to write the new state")
    args = parser.parse_args()

    styles.write_all(CATALOG)
    state = load_state()
    if not args.no_data and state and args.state_out.resolve() == STATE.resolve():
        # state/partitions.json describes what is published. A data build
        # writes a candidate state; it replaces the recorded one only after
        # the bucket is published (the sync workflow's commit job).
        raise SystemExit("a data build needs --state-out, a path other than state/partitions.json")
    if not args.no_data:
        import ibtracs
        csv_path = args.csv
        if csv_path is None:
            CACHE.mkdir(exist_ok=True)
            csv_path = CACHE / "ibtracs.ALL.list.v04r01.csv"
            upstream = ibtracs.download(csv_path)
            upstream["sha256"] = sha256_file(csv_path)
        else:
            # A local copy carries no upstream identity. If it is the file the
            # last sync read (same sha256), keep that sync's headers. Any other
            # copy is recorded with none, so the next probe is due and the
            # sync replaces the build with a verified download.
            digest = sha256_file(csv_path)
            recorded = state.get("upstream", {})
            if recorded.get("sha256") == digest:
                upstream = dict(recorded)
            else:
                print(f"note: {csv_path} is not the CSV the last sync read; "
                      "recording no upstream headers, so the next sync rebuilds")
                upstream = {"url": ibtracs.CSV_URL, "etag": None, "last_modified": None,
                            "content_length": csv_path.stat().st_size, "sha256": digest}
        upstream["checked"] = now()
        state = build_data(csv_path, upstream, state, args.archive)
        args.state_out.parent.mkdir(parents=True, exist_ok=True)
        args.state_out.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")
    elif not state:
        raise SystemExit("no state/partitions.json; run a full build first")
    write_stac(state)
    print(f"wrote STAC for {sum(len(c['partitions']) for c in state['collections'].values())} season items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
