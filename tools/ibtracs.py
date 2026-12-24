"""Read NCEI's IBTrACS v04r01 CSV and write per-season GeoParquet.

Two tables come out of one CSV:

* track points: one row per CSV row, every NCEI column kept with its NCEI
  name, numeric columns typed, ISO_TIME parsed to a timestamp, plus a point
  geometry (longitude wrapped to -180..180).
* storm tracks: one row per SID, a line through the storm's points in time
  order, split at the antimeridian, with per-storm summary columns.

Both are written one file per SEASON. The functions here never touch the
network or the catalog tree; tools/build.py decides where files go.
"""
from __future__ import annotations

import csv
import hashlib
import math
import subprocess
import urllib.request
from pathlib import Path

import duckdb
import pyarrow as pa
import shapely
from shapely.geometry import LineString, MultiLineString

import schema

CSV_URL = (
    "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/"
    "v04r01/access/csv/ibtracs.ALL.list.v04r01.csv"
)
PROVISIONAL_TYPES = ("PROVISIONAL", "PROVISIONAL_spur", "US-PROVISIONAL", "US-PROVISIONAL_spur")
SQL_TYPES = {"string": "VARCHAR", "int32": "INTEGER", "double": "DOUBLE", "timestamp": "TIMESTAMP"}
BBOX = ("struct_pack(xmin := ST_XMin(geometry), ymin := ST_YMin(geometry), "
        "xmax := ST_XMax(geometry), ymax := ST_YMax(geometry)) AS bbox")
USER_AGENT = "portolan-mirrors-ibtracs/1 (+https://github.com/portolan-mirrors/ibtracs)"


def head(url: str = CSV_URL) -> dict:
    """ETag, Last-Modified and Content-Length of the upstream CSV: the change signal."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        headers = response.headers
        return {
            "url": url,
            "etag": headers.get("ETag"),
            "last_modified": headers.get("Last-Modified"),
            "content_length": int(headers.get("Content-Length") or 0),
        }


def download(dest: Path, url: str = CSV_URL) -> dict:
    """Download the CSV to dest. Returns the response headers it was served with."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=300) as response, open(tmp, "wb") as out:
        headers = response.headers
        while chunk := response.read(1 << 20):
            out.write(chunk)
    expected = int(headers.get("Content-Length") or 0)
    if expected and tmp.stat().st_size != expected:
        raise RuntimeError(f"short download: {tmp.stat().st_size} of {expected} bytes")
    tmp.replace(dest)
    return {
        "url": url,
        "etag": headers.get("ETag"),
        "last_modified": headers.get("Last-Modified"),
        "content_length": dest.stat().st_size,
    }


def connect(memory: str = "8GB") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{memory}'")
    con.execute("SET threads=4")
    con.execute("INSTALL spatial")
    con.execute("LOAD spatial")
    return con


def sql_literal(path: Path) -> str:
    """A path as a quoted SQL string literal."""
    return "'" + str(path).replace("'", "''") + "'"


def load_points(con: duckdb.DuckDBPyConnection, src: Path) -> int:
    """Create table `points` from the CSV. Fails on any schema or type surprise."""
    with open(src, newline="") as handle:
        reader = csv.reader(handle)
        header = [h.strip() for h in next(reader)]
        units = [u.strip() for u in next(reader)]
    # NCEI's second row gives units, not an observation. read_csv skips it,
    # so make sure it is there: SID and ISO_TIME carry no unit and LAT is in
    # degrees north. An observation in its place would be dropped silently.
    unit = dict(zip(header, units))
    if len(units) != len(header) or unit.get("SID") != "" or unit.get("LAT") != "degrees_north":
        raise RuntimeError(f"the second CSV row is not NCEI's units row: {units[:8]}")
    if header != schema.COLUMNS:
        added = [c for c in header if c not in schema.COLUMNS]
        removed = [c for c in schema.COLUMNS if c not in header]
        raise RuntimeError(f"IBTrACS CSV header changed: added {added}, removed {removed}")

    columns = ", ".join(f"'{name}': 'VARCHAR'" for name in header)
    con.execute(
        f"""CREATE OR REPLACE TABLE raw AS SELECT * FROM read_csv({sql_literal(src)}, skip=2, header=false,
            columns={{{columns}}}, nullstr=[' ', ''], quote='"', auto_detect=false)"""
    )
    raw_rows = con.execute("SELECT count(*) FROM raw").fetchone()[0]
    # Guard: every value in a numeric column must parse, and integer columns
    # must hold no fractions, or the typed copy would silently drop values.
    selects, checks = [], []
    for name in header:
        kind, _ = schema.column(name)
        q = f'"{name}"'
        if kind == "timestamp":
            selects.append(f"strptime({q}, '%Y-%m-%d %H:%M:%S') AS {q}")
        elif kind == "string":
            selects.append(f"trim({q}) AS {q}")
        else:
            selects.append(f"CAST({q} AS {SQL_TYPES[kind]}) AS {q}")
            checks.append(f"count({q}) - count(TRY_CAST({q} AS DOUBLE))")
            if kind == "int32":
                checks.append(f"count(*) FILTER (WHERE {q} LIKE '%.%')")
    bad = con.execute("SELECT " + ", ".join(checks) + " FROM raw").fetchone()
    if any(bad):
        offenders = [c for c, n in zip(checks, bad) if n]
        raise RuntimeError(f"unparseable numeric values: {offenders[:5]}")
    con.execute(
        f"""CREATE OR REPLACE TABLE points AS
            SELECT {", ".join(selects)},
                   ST_Point(((LON::DOUBLE + 180) % 360 + 360) % 360 - 180, LAT::DOUBLE) AS geometry
            FROM raw ORDER BY SEASON, SID, ISO_TIME"""
    )
    con.execute("DROP TABLE raw")
    rows = con.execute("SELECT count(*) FROM points").fetchone()[0]
    if rows != raw_rows or rows == 0:
        raise RuntimeError(f"row count changed in typing: {raw_rows} -> {rows}")
    nulls = con.execute(
        "SELECT count(*) FROM points WHERE SID IS NULL OR SEASON IS NULL OR ISO_TIME IS NULL OR LAT IS NULL OR LON IS NULL"
    ).fetchone()[0]
    if nulls:
        raise RuntimeError(f"{nulls} rows lack SID, SEASON, ISO_TIME or position")
    dupes = con.execute(
        "SELECT count(*) FROM (SELECT SID, ISO_TIME FROM points GROUP BY ALL HAVING count(*) > 1)"
    ).fetchone()[0]
    if dupes:
        raise RuntimeError(f"{dupes} (SID, ISO_TIME) pairs repeat; the guides document them as unique")
    mixed = con.execute(
        "SELECT count(*) FROM (SELECT SID FROM points GROUP BY SID HAVING count(DISTINCT TRACK_TYPE) > 1 OR count(DISTINCT SEASON) > 1)"
    ).fetchone()[0]
    if mixed:
        raise RuntimeError(f"{mixed} storms mix TRACK_TYPE or SEASON; the line summary assumes one each")
    return rows


def _band(x0: float, x1: float) -> int:
    """The 360-degree band, centred on 0 + 360k, that holds a segment's middle."""
    return math.floor(((x0 + x1) / 2 + 180) / 360)


def _wrap_line(lons: list[float], lats: list[float]):
    """A track in NCEI's continuous longitudes, cut where it crosses the
    antimeridian and shifted into -180..180. Returns a LineString or a
    MultiLineString, or None when the storm has fewer than two distinct
    positions.

    Each segment is first split at every antimeridian (180 + 360k) strictly
    inside it, so every piece lies in one band. A new part starts wherever
    consecutive pieces lie in different bands, which also handles a track
    with a position exactly on the antimeridian; a track that touches it and
    turns back stays one part. Each part is shifted by its band's multiple of
    360, so every position is kept modulo 360. The cut is done this way
    rather than with a polygon overlay, which would also split the line
    wherever a looping track crosses itself.
    """
    coords = [(float(x), float(y)) for x, y in zip(lons, lats)]
    coords = [c for i, c in enumerate(coords) if i == 0 or c != coords[i - 1]]
    if len(set(coords)) < 2:
        return None
    pieces = []
    for (x0, y0), (x1, y1) in zip(coords, coords[1:]):
        lo, hi = sorted((x0, x1))
        k0 = math.floor((lo - 180) / 360)
        crossings = [180 + 360 * k for k in range(k0, k0 + 4) if lo < 180 + 360 * k < hi]
        if x1 < x0:
            crossings.reverse()
        start = (x0, y0)
        for xc in crossings:
            point = (xc, y0 + (y1 - y0) * (xc - x0) / (x1 - x0))
            pieces.append((start, point))
            start = point
        pieces.append((start, (x1, y1)))
    # A piece that runs along an antimeridian (both ends on it) belongs to
    # neither side: give it the band of the piece before it (or, at the
    # start of the track, the next one), so a track that runs along the
    # meridian and turns back is not cut.
    on_meridian = [a[0] == b[0] and (a[0] - 180) % 360 == 0 for a, b in pieces]
    bands = [None if m else _band(a[0], b[0]) for (a, b), m in zip(pieces, on_meridian)]
    following = next((b for b in bands if b is not None), _band(pieces[0][0][0], pieces[0][1][0]))
    previous = None
    for i, band in enumerate(bands):
        if band is None:
            bands[i] = previous if previous is not None else following
        previous = bands[i]
    parts: list[tuple[int, list]] = []
    for (start, end), band in zip(pieces, bands):
        if parts and parts[-1][0] == band:
            parts[-1][1].append(end)
        else:
            parts.append((band, [start, end]))
    lines = []
    for band, part in parts:
        shifted = [(x - 360 * band, y) for x, y in part]
        if len(set(shifted)) >= 2:
            lines.append(LineString(shifted))
    if not lines:
        return None
    return lines[0] if len(lines) == 1 else MultiLineString(lines)


def build_lines(con: duckdb.DuckDBPyConnection) -> tuple[int, int]:
    """Create table `lines` from `points`. Returns (storms written, storms skipped)."""
    summary = con.execute(
        f"""SELECT SID, any_value(SEASON) AS SEASON, any_value(NUMBER) AS NUMBER,
                   arg_min(NAME, ISO_TIME) AS NAME, arg_min(BASIN, ISO_TIME) AS BASIN,
                   arg_min(SUBBASIN, ISO_TIME) AS SUBBASIN,
                   any_value(TRACK_TYPE) AS TRACK_TYPE,
                   any_value(TRACK_TYPE) IN {PROVISIONAL_TYPES} AS PROVISIONAL,
                   arg_min(USA_ATCF_ID, ISO_TIME) FILTER (WHERE USA_ATCF_ID IS NOT NULL) AS USA_ATCF_ID,
                   min(ISO_TIME) AS START_TIME, max(ISO_TIME) AS END_TIME,
                   count(*)::INTEGER AS POINT_COUNT,
                   max(WMO_WIND) AS WMO_WIND_MAX, min(WMO_PRES) AS WMO_PRES_MIN,
                   max(USA_WIND) AS USA_WIND_MAX, min(USA_PRES) AS USA_PRES_MIN,
                   max(USA_SSHS) AS USA_SSHS_MAX,
                   coalesce(bool_or(LANDFALL = 0), false) AS LANDFALL,
                   min(DIST2LAND) AS DIST2LAND_MIN,
                   list(LON ORDER BY ISO_TIME) AS lons, list(LAT ORDER BY ISO_TIME) AS lats,
                   list(BASIN ORDER BY ISO_TIME) AS basin_seq
            FROM points GROUP BY SID ORDER BY SEASON, SID"""
    ).arrow()
    if hasattr(summary, "read_all"):
        summary = summary.read_all()
    data = summary.to_pydict()
    wkb, keep, basins = [], [], []
    for i, (lons, lats, seq) in enumerate(zip(data["lons"], data["lats"], data["basin_seq"])):
        geom = _wrap_line(lons, lats)
        if geom is None:
            continue
        keep.append(i)
        wkb.append(shapely.to_wkb(geom))
        order = []
        for basin in seq:
            if basin not in order:
                order.append(basin)
        basins.append(",".join(order))
    names = [name for name, _, _ in schema.LINE_COLUMNS]
    table = summary.drop_columns(["lons", "lats", "basin_seq"]).take(pa.array(keep, pa.int64()))
    table = table.append_column("BASINS", pa.array(basins, pa.string()))
    table = table.append_column("wkb", pa.array(wkb, pa.binary()))
    table = table.select(names + ["wkb"])
    con.register("lines_arrow", table)
    con.execute(
        "CREATE OR REPLACE TABLE lines AS SELECT * EXCLUDE (wkb), ST_GeomFromWKB(wkb) AS geometry FROM lines_arrow"
    )
    con.unregister("lines_arrow")
    return len(keep), len(data["SID"]) - len(keep)


def seasons(con: duckdb.DuckDBPyConnection, table: str = "points") -> list[int]:
    """The seasons that hold at least one row of table."""
    return [row[0] for row in con.execute(f"SELECT DISTINCT SEASON FROM {table} ORDER BY 1").fetchall()]


def row_hash(con: duckdb.DuckDBPyConnection, table: str, season: int) -> str:
    """Order-independent hash of a season's rows: the content signal.

    A sum of per-row hashes ignores row order, and the row count guards against
    two changes that cancel out. Geometry is hashed as WKB.
    """
    value, count = con.execute(
        f"""SELECT sum(hash(t)::HUGEINT)::VARCHAR, count(*) FROM (
              SELECT * REPLACE (ST_AsWKB(geometry) AS geometry) FROM {table} WHERE SEASON = ?) t""",
        [season],
    ).fetchone()
    return f"{value}:{count}"


def write_season(con: duckdb.DuckDBPyConnection, table: str, season: int, dest: Path) -> None:
    """One season of one table as GeoParquet 2.0 (zstd)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Storms are kept whole and in time order, and the storms themselves are
    # ordered along a Hilbert curve through their track centroids, so nearby
    # storms share row groups. ST_Hilbert needs a fixed extent to be stable
    # across seasons.
    if table == "points":
        sql = f"""SELECT p.*, {BBOX} FROM points p JOIN (
                    SELECT SID, ST_Hilbert(ST_Point(avg(ST_X(geometry)), avg(ST_Y(geometry))),
                                           ST_Extent(ST_MakeEnvelope(-180, -90, 180, 90))) AS h
                    FROM points WHERE SEASON = {int(season)} GROUP BY SID) s USING (SID)
                  WHERE p.SEASON = {int(season)} ORDER BY s.h, p.SID, p.ISO_TIME"""
    else:
        sql = f"""SELECT *, {BBOX} FROM lines WHERE SEASON = {int(season)}
                  ORDER BY ST_Hilbert(ST_Centroid(geometry), ST_Extent(ST_MakeEnvelope(-180, -90, 180, 90))), SID"""
    tmp = dest.with_name(dest.name + ".tmp")
    # GeoParquet 2.0: the native Parquet GEOMETRY type, whose row-group
    # statistics let a reader skip row groups by bounding box.
    con.execute(
        f"""COPY ({sql}) TO {sql_literal(tmp)}
            (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 4096, GEOPARQUET_VERSION 'V2')"""
    )
    # The bbox struct is the GeoParquet covering column; gpio writes the
    # covering metadata that names it (DuckDB does not).
    subprocess.run(["gpio", "add", "bbox-metadata", str(tmp)], check=True, capture_output=True)
    tmp.replace(dest)


def season_facts(con: duckdb.DuckDBPyConnection, table: str, season: int) -> dict:
    """Extent, counts and provisional share of one season of one table."""
    time_cols = ("min(ISO_TIME)", "max(ISO_TIME)") if table == "points" else ("min(START_TIME)", "max(END_TIME)")
    row = con.execute(
        f"""SELECT count(*), count(DISTINCT SID),
                   min(ST_XMin(geometry)), min(ST_YMin(geometry)), max(ST_XMax(geometry)), max(ST_YMax(geometry)),
                   strftime({time_cols[0]}, '%Y-%m-%dT%H:%M:%SZ'), strftime({time_cols[1]}, '%Y-%m-%dT%H:%M:%SZ'),
                   count(*) FILTER (WHERE TRACK_TYPE IN {PROVISIONAL_TYPES})
            FROM {table} WHERE SEASON = ?""",
        [season],
    ).fetchone()
    return {
        "rows": row[0],
        "storms": row[1],
        # Rounded outward, so the STAC bbox always encloses the geometry.
        "bbox": [math.floor(row[2] * 1e4) / 1e4, math.floor(row[3] * 1e4) / 1e4,
                 math.ceil(row[4] * 1e4) / 1e4, math.ceil(row[5] * 1e4) / 1e4],
        "start": row[6],
        "end": row[7],
        "provisional_rows": row[8],
    }


def file_facts(path: Path) -> dict:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"size": path.stat().st_size, "checksum": "1220" + digest}
