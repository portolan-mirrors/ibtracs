#!/usr/bin/env python3
"""Write the MapLibre styles in catalog/<collection>/styles/.

    python3 tools/styles.py

Each style reads the collection's PMTiles (track-points.pmtiles, layer
track_points; storm-tracks.pmtiles, layer storm_tracks), which tools/build.py
writes. tools/build.py also calls write_all before it registers the styles as
assets, so the JSON on disk always matches this file.

Every `match` value below was checked against the data with the queries in
each collection's AGENTS.md; tests/test_styles.py repeats that check on every
full build, so a value that disappears upstream fails the build.
"""
from __future__ import annotations

import json
from pathlib import Path

ATTRIBUTION = "IBTrACS v04r01, NOAA NCEI (US public domain)"
FALLBACK = "#9e9e9e"

# Saffir-Simpson colours as commonly drawn for hurricane tracks, with greys
# for the non-tropical USA_SSHS codes.
SSHS_POINTS = ["match", ["get", "USA_SSHS"],
               -5, "#bdbdbd", -4, "#8c8c8c", -3, "#a3a3a3", -2, "#8e7cc3",
               -1, "#2b83ba", 0, "#00a087", 1, "#e6b800", 2, "#f28e2b", 3, "#e15759", 4, "#c2185b", 5, "#67001f",
               FALLBACK]
# Storm tracks use a different ramp (magma), so the sibling defaults differ.
SSHS_LINES = ["match", ["get", "USA_SSHS_MAX"],
              -5, "#cfcfcf", -4, "#a6a6a6", -3, "#bdbdbd", -2, "#b4a7d6",
              -1, "#3b0f70", 0, "#641a80", 1, "#8c2981", 2, "#de4968", 3, "#f66e5c", 4, "#fe9f6d", 5, "#fcfdbf",
              FALLBACK]

POINT_STYLES = [
    {
        "name": "saffir-simpson", "default": True,
        "title": "Positions by Saffir-Simpson category (USA_SSHS)",
        "description": "Each position coloured by USA_SSHS: greys for unknown, post-tropical and disturbance, "
                       "lilac subtropical, blue tropical depression, green tropical storm, yellow to dark red categories 1 to 5.",
        "color": SSHS_POINTS,
    },
    {
        "name": "wmo-wind", "title": "Positions by WMO wind speed (knots)",
        "description": "WMO_WIND stepped at 34, 64, 83, 96, 113 and 137 knots. Grey where the responsible agency "
                       "reported no wind. Averaging periods differ by agency, so colours are not comparable across basins.",
        "color": ["step", ["coalesce", ["get", "WMO_WIND"], -1],
                  "#d9d9d9", 0, "#c6dbef", 34, "#6baed6", 64, "#2171b5", 83, "#08519c",
                  96, "#54278f", 113, "#a50f15", 137, "#67000d"],
    },
    {
        "name": "track-type", "title": "Positions by track type (best track, provisional, spur)",
        "description": "TRACK_TYPE: main (reanalysed best track) in blue, PROVISIONAL and US-PROVISIONAL "
                       "(real-time, to be replaced) in orange and red, spurs in grey.",
        "color": ["match", ["get", "TRACK_TYPE"],
                  "main", "#2c7fb8", "PROVISIONAL", "#f03b20", "US-PROVISIONAL", "#feb24c",
                  "spur-split", "#bdbdbd", "spur-merge", "#969696", "spur-other", "#737373", FALLBACK],
    },
    {
        "name": "nature", "title": "Positions by storm nature",
        "description": "NATURE: TS tropical, ET extratropical, SS subtropical, DS disturbance, NR not reported, "
                       "MX mixture of agency reports.",
        "color": ["match", ["get", "NATURE"],
                  "TS", "#e41a1c", "ET", "#377eb8", "SS", "#984ea3", "DS", "#4daf4a", "NR", "#bdbdbd",
                  "MX", "#ff7f00", FALLBACK],
    },
]

LINE_STYLES = [
    {
        "name": "peak-category", "default": True,
        "title": "Storm tracks by peak Saffir-Simpson category (USA_SSHS_MAX)",
        "description": "Each track coloured by the highest USA_SSHS any of its points reached: dark purple for "
                       "tropical depressions to pale yellow for category 5; greys for systems never classed tropical.",
        "color": SSHS_LINES,
    },
    {
        "name": "basin", "title": "Storm tracks by genesis basin",
        "description": "BASIN of the first point: NA North Atlantic, EP Eastern North Pacific, WP Western North "
                       "Pacific, NI North Indian, SI South Indian, SP Southern Pacific, SA South Atlantic.",
        "color": ["match", ["get", "BASIN"],
                  "NA", "#1b9e77", "EP", "#d95f02", "WP", "#7570b3", "NI", "#e7298a", "SI", "#66a61e",
                  "SP", "#e6ab02", "SA", "#a6761d", FALLBACK],
    },
    {
        "name": "provisional", "title": "Storm tracks: provisional or best track",
        "description": "PROVISIONAL true (real-time track NCEI will replace after reanalysis) in red; reanalysed "
                       "best tracks and spurs in blue.",
        # match labels must be strings or numbers, so a boolean uses case.
        "color": ["case",
                  ["==", ["get", "PROVISIONAL"], True], "#de2d26",
                  ["==", ["get", "PROVISIONAL"], False], "#3182bd",
                  FALLBACK],
    },
    {
        "name": "season", "title": "Storm tracks by season",
        "description": "SEASON stepped by quarter century, from grey (before 1900) to dark green (2000 and later).",
        "color": ["step", ["get", "SEASON"],
                  "#d9d9d9", 1900, "#c7e9c0", 1925, "#a1d99b", 1950, "#74c476", 1975, "#31a354", 2000, "#006d2c"],
    },
]

STYLES = {"track-points": POINT_STYLES, "storm-tracks": LINE_STYLES}
SOURCES = {"track-points": ("track-points.pmtiles", "track_points", 9),
           "storm-tracks": ("storm-tracks.pmtiles", "storm_tracks", 8)}


def style_doc(coll: str, style: dict) -> dict:
    tiles, layer, maxzoom = SOURCES[coll]
    source = {"type": "vector", "url": f"pmtiles://../{tiles}", "minzoom": 0, "maxzoom": maxzoom,
              "attribution": ATTRIBUTION}
    if coll == "track-points":
        layers = [{
            "id": "points", "type": "circle", "source": "ibtracs", "source-layer": layer,
            "paint": {
                "circle-color": style["color"],
                "circle-radius": ["interpolate", ["linear"], ["zoom"], 0, 1.3, 3, 1.8, 8, 4],
                "circle-opacity": 0.85,
            },
        }]
    else:
        layers = [{
            "id": "tracks", "type": "line", "source": "ibtracs", "source-layer": layer,
            "layout": {"line-cap": "round", "line-join": "round"},
            "paint": {
                "line-color": style["color"],
                "line-width": ["interpolate", ["linear"], ["zoom"], 0, 0.6, 4, 1.2, 8, 2.5],
                "line-opacity": 0.8,
            },
        }]
    return {"version": 8, "name": style["title"], "metadata": {"description": style["description"]},
            "sources": {"ibtracs": source}, "layers": layers}


def write_all(catalog: Path) -> None:
    for coll, styles in STYLES.items():
        out = catalog / coll / "styles"
        out.mkdir(parents=True, exist_ok=True)
        for style in styles:
            text = json.dumps(style_doc(coll, style), indent=2) + "\n"
            path = out / f"{style['name']}.json"
            if not path.exists() or path.read_text() != text:
                path.write_text(text)


if __name__ == "__main__":
    write_all(Path(__file__).resolve().parent.parent / "catalog")
