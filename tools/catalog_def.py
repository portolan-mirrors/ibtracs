"""The fixed parts of the catalog: ids, titles, descriptions, providers and
links. tools/build.py combines these with the measured facts in
state/partitions.json to write the STAC.

Prose here holds no numbers measured from the data: counts and extents come
from the build, and the docs point to `table:row_count` and queries instead.
"""
from __future__ import annotations

import schema

PUBLIC_BASE = "https://data.source.coop/portolan-mirrors/ibtracs"
S3_BASE = "s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs"
REPO = "https://github.com/portolan-mirrors/ibtracs"
HOSTING = "https://source.coop/portolan-mirrors/ibtracs"
BROWSER = "https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/ibtracs"
CONTACT = "nissim@radiant.earth"

PRODUCT_PAGE = "https://www.ncei.noaa.gov/products/international-best-track-archive"
CSV_DIR = (
    "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/"
    "v04r01/access/csv/"
)
CHANGE_LOG = (
    "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/"
    "v04r01/doc/IBTrACS_v04r01_change_log.txt"
)
METADATA_RECORD = "https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc:C01552"
DOI = "https://doi.org/10.25921/82ty-9e16"
US_CODE = "https://www.law.cornell.edu/uscode/text/17/105"

PROVIDERS = [
    {
        "name": "NOAA National Centers for Environmental Information (NCEI)",
        "description": "Produces IBTrACS by merging the best track data of the WMO regional centres and other agencies.",
        "roles": ["producer", "licensor", "processor"],
        "url": PRODUCT_PAGE,
    },
    {
        "name": "Portolan Mirrors",
        "description": "Converts the NCEI CSV to GeoParquet and PMTiles and keeps the copy current.",
        "roles": ["host"],
        "url": REPO,
        "email": CONTACT,
    },
]

LICENSE_LINKS = [
    {
        "rel": "license",
        "href": US_CODE,
        "type": "text/html",
        "title": "17 U.S.C. 105: works of the US Government are not subject to copyright (US public domain)",
    },
]

CITATION = (
    "Gahtan, J., K. R. Knapp, C. J. Schreck, H. J. Diamond, J. P. Kossin, M. C. Kruk, 2024: International Best "
    "Track Archive for Climate Stewardship (IBTrACS) Project, Version 4r01. NOAA National Centers for "
    "Environmental Information. doi:10.25921/82ty-9e16"
)

UPSTREAM_LINKS = [
    {"rel": "via", "href": PRODUCT_PAGE, "type": "text/html", "title": "IBTrACS product page (NOAA NCEI)"},
    {"rel": "cite-as", "href": DOI, "type": "text/html", "title": "IBTrACS v04r01 dataset DOI"},
    {"rel": "describedby", "href": METADATA_RECORD, "type": "text/html",
     "title": "NCEI metadata record for IBTrACS v04r01, with use and distribution constraints"},
]


def nav_links(json_path: str) -> list[dict]:
    """The four navigation links, for the object published at json_path."""
    return [
        {"rel": "alternate", "href": f"{BROWSER}/{json_path}", "type": "text/html",
         "title": "Open in the Portolan data browser"},
        {"rel": "vcs", "href": REPO, "type": "text/html", "title": "Source repository of this catalog"},
        {"rel": "issues", "href": f"{REPO}/issues", "type": "text/html", "title": "Report a problem with this catalog"},
        {"rel": "about", "href": HOSTING, "type": "text/html", "title": "The mirror's page on Source Cooperative"},
    ]


CATALOG = {
    "id": "ibtracs",
    "title": "IBTrACS global tropical cyclone best tracks (v04r01)",
    "description": (
        "A mirror of NOAA NCEI's [International Best Track Archive for Climate Stewardship (IBTrACS) v04r01]"
        f"({PRODUCT_PAGE}): the positions, winds and pressures of every tropical cyclone that the WMO regional "
        "centres and other agencies have tracked since the 1840s, merged into one global record. "
        "This catalog converts NCEI's CSV into GeoParquet, one file per season, and adds vector tiles. "
        "Two collections: [track-points](./track-points/collection.json), one row per storm position with all "
        "of NCEI's columns, and [storm-tracks](./storm-tracks/collection.json), one line per storm. "
        "Recent seasons hold provisional (real-time) tracks that NCEI replaces after reanalysis; "
        "a scheduled job rebuilds the mirror whenever NCEI republishes the CSV. "
        "US public domain. Read [AGENTS.md](./AGENTS.md) before you query it."
    ),
    "keywords": ["tropical cyclone", "hurricane", "typhoon", "best track", "IBTrACS", "NOAA", "NCEI", "WMO",
                 "climate", "hazard"],
}

COMMON_EXTENSIONS = [
    "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json",
    "https://schemas.portolan-sdi.org/incubating/partition/v1.0.0/schema.json",
    "https://stac-extensions.github.io/table/v1.2.0/schema.json",
    "https://stac-extensions.github.io/file/v2.1.0/schema.json",
    "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json",
    "https://stac-extensions.github.io/scientific/v1.0.0/schema.json",
]

COLLECTIONS = {
    "track-points": {
        "title": "IBTrACS track points: storm positions with every agency's report",
        "table": "points",
        "file": "track-points",
        "layer": "track_points",
        "pmtiles_title": "Track points (vector tiles, every position from zoom 7)",
        "description": (
            "Every position of every storm in IBTrACS v04r01, one row per storm per time step, with every "
            "column of NCEI's CSV under NCEI's own names. The combined position (LAT, LON), the WMO agency's "
            "wind and pressure, and the reports of each source agency (USA_*, TOKYO_*, CMA_*, and so on) sit "
            "side by side, so a reader can see who reported what. Positions are mostly 3-hourly, many of them "
            "interpolated by IBTrACS: IFLAG says which. Wind speeds use different averaging periods per agency "
            "and are not directly comparable. TRACK_TYPE separates reanalysed best tracks (main) from "
            "PROVISIONAL and US-PROVISIONAL real-time tracks, which NCEI replaces after reanalysis, and from "
            "spurs, which NCEI advises leaving out of storm counts. One GeoParquet file per SEASON; "
            "seasons are grouped by decade. See [README](README.md) and [AGENTS.md](AGENTS.md)."
        ),
        "keywords": ["tropical cyclone", "best track", "track points", "wind speed", "central pressure",
                     "IBTrACS", "NOAA", "NCEI"],
    },
    "storm-tracks": {
        "title": "IBTrACS storm tracks: one line per storm with lifetime summary",
        "table": "lines",
        "file": "storm-tracks",
        "layer": "storm_tracks",
        "pmtiles_title": "Storm tracks (vector tiles)",
        "description": (
            "One line per storm (SID) in IBTrACS v04r01, drawn through the storm's track points in time order "
            "and cut at the antimeridian, with lifetime summaries computed from the points: peak wind, lowest "
            "pressure, highest Saffir-Simpson category, genesis basin, start and end time, and whether any "
            "point made landfall. Built by this mirror from the same CSV as "
            "[track-points](../track-points/collection.json); NCEI also publishes line shapefiles, which this "
            "collection does not copy. Storms with only one distinct position have no line and appear only in "
            "track-points. PROVISIONAL marks storms whose track is still real-time data. One GeoParquet file "
            "per SEASON; seasons are grouped by decade. See [README](README.md) and [AGENTS.md](AGENTS.md)."
        ),
        "keywords": ["tropical cyclone", "best track", "storm tracks", "hurricane", "typhoon", "IBTrACS",
                     "NOAA", "NCEI"],
    },
}


BBOX_COLUMN = {"name": "bbox", "type": "struct",
               "description": "Bounding box of the geometry (xmin, ymin, xmax, ymax), the GeoParquet 1.1 covering "
                              "column; filter on it to skip row groups. Added by this mirror."}


def table_columns(table: str) -> list[dict]:
    """table:columns for one table, with NCEI's descriptions."""
    if table == "points":
        cols = []
        for name in schema.COLUMNS:
            kind, text = schema.column(name)
            cols.append({"name": name, "type": kind, "description": text})
        cols.append({"name": "geometry", "type": "geometry",
                     "description": "Point at (LON wrapped to -180..180, LAT), WKB, OGC:CRS84. Added by this mirror."})
        cols.append(BBOX_COLUMN)
        return cols
    cols = [{"name": n, "type": t, "description": d} for n, t, d in schema.LINE_COLUMNS]
    cols.append({"name": "geometry", "type": "geometry",
                 "description": "LineString through the storm's positions in time order, or a MultiLineString when "
                                "the track crosses the antimeridian, WKB, OGC:CRS84. Added by this mirror."})
    cols.append(BBOX_COLUMN)
    return cols
