# IBTrACS v04r01: Portolan catalog

The git-backed [Portolan](https://www.portolan-sdi.org/) mirror of NOAA NCEI's
[International Best Track Archive for Climate Stewardship](https://www.ncei.noaa.gov/products/international-best-track-archive)
(IBTrACS) v04r01: every tropical cyclone position NCEI has compiled from the
world's forecast agencies, as season-partitioned GeoParquet and PMTiles.

- Published catalog: <https://data.source.coop/portolan-mirrors/ibtracs/catalog.json>
- Human-readable page: <https://source.coop/portolan-mirrors/ibtracs>
- Data browser: <https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/ibtracs/catalog.json>
- Upstream: <https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/> (no upstream STAC)
- Request: [portolan-data#51](https://github.com/portolan-sdi/portolan-data/issues/51)

Two collections, both partitioned by `SEASON` into one GeoParquet 2.0 file per
season and grouped into decade subcatalogs:

- `track-points`: one row per storm position, all 174 NCEI columns.
- `storm-tracks`: one line per storm with at least two distinct positions,
  with a lifetime summary, derived from the points by this repository.

## Layout

| Path | What it is |
|---|---|
| `catalog/` | The published tree. Tracked: catalog and collection JSON, `README.md`, `AGENTS.md`, styles, thumbnails, icon. Generated and ignored: season GeoParquet, item JSON, decade subcatalogs, `items.parquet`, PMTiles, `versions/` |
| `tools/schema.py` | NCEI's columns: names in CSV order, types, and descriptions from the column documentation |
| `tools/ibtracs.py` | Reads the CSV into DuckDB, checks it, builds the lines, writes a season's GeoParquet |
| `tools/catalog_def.py` | Titles, descriptions, providers, links and extensions |
| `tools/build.py` | Writes the data, PMTiles, STAC, `items.parquet`, README schema tables and `state/partitions.json` |
| `tools/styles.py` | Writes the MapLibre styles |
| `tools/thumbnail.sh` | Renders the thumbnails with chiitiler and the portolan-thumbnails skill |
| `tools/sync.py` | Probes the CSV and rebuilds when it changed |
| `tools/publish.py` | Syncs `catalog/` to the bucket. Dry run by default |
| `state/partitions.json` | Upstream fingerprint and per-season row hash, size and checksum at the last sync |
| `tests/` | The gates. `python3 tests/run_all.py` runs them all |

## Rebuild

Use a Python 3.12+ environment with the pinned build packages, `tippecanoe`
on `PATH`, and Node for the STAC validator:

```bash
uv venv .venv
uv pip install --python .venv 'duckdb==1.5.6' 'pyarrow==27.0.0' 'shapely==2.2.0' \
  'stac-geoparquet==0.9.1' 'geoparquet-io==1.8.0' 'rashid>=0.5.2,<0.6.0' pyyaml boto3 pyflakes
npm install --global stac-node-validator@2.0.0
export PATH="$PWD/.venv/bin:$PATH"   # build.py runs gpio by name
python tools/build.py --no-data      # STAC only, from state/partitions.json
CI_LIGHT=1 python tests/run_all.py  # the gates as CI runs them, without the data
```

`tools/build.py --no-data` is all a metadata or documentation change needs;
CI runs it and fails if the committed JSON or README schema tables differ
from what it writes. Without `CI_LIGHT=1` the gates also check the season
files, styles and documented queries against local data, which a fresh
checkout does not have; build it first (below).

To work on the data locally, build into a side state file so the recorded
state keeps describing what is published:

```bash
python tools/sync.py --force --state-out /tmp/state.json   # downloads the CSV, about 4 minutes
python tests/run_all.py
```

`tools/build.py` refuses a data build into `state/partitions.json`.

The DuckDB and gpio versions are pinned because the same versions write the
same bytes from the same CSV, so an unchanged season is never uploaded again.
`tools/build.py --csv PATH` builds from a local copy; unless it is the copy
the last sync read, it records no upstream headers, so the next sync rebuilds
from a verified download.

Thumbnails change only when a default style does:

```bash
CHIITILER=/path/to/chiitiler SKILL=/path/to/portolan-thumbnails bash tools/thumbnail.sh
```

## Publishing

Data reaches the bucket only through the sync workflow: dispatch
[`sync.yml`](.github/workflows/sync.yml) with `force` to rebuild and publish
now. It archives superseded final seasons before replacing them, which a
plain local build does not. From CI, `tools/publish.py --confirm` writes the
real bucket (`write_prefix` in `catalog.publish.yaml`) with the org-wide OIDC
role `arn:aws:iam::939788573396:role/source-coop-portolan-mirrors`. No
repository secret is involved.

A metadata or documentation change merged to `main` can be published from a
maintainer's machine with source-coop CLI credentials. `--tracked` publishes
only paths git tracks (as they are in the working tree, so publish from a
clean checkout of `main`), never a file only a local build generated. The
preflight refuses if a file they reference is not in the bucket at its
recorded size, or, where a local copy exists, differs from it: by checksum,
and by MD5 for objects uploaded in one part; above 64 MiB only by size.
A change that touches item JSON or `items.parquet` goes through the sync
workflow instead:

```bash
eval "$(source-coop creds --format env)"
env -u AWS_PROFILE \
  PUBLISH_WRITE_PREFIX=s3://portolan-mirrors/ibtracs \
  PUBLISH_ENDPOINT_URL=https://data.source.coop \
  python tools/publish.py --confirm --tracked
```

`tools/publish.py` uploads only files whose bytes changed and never deletes.
Above 64 MiB it compares by size, so the sync re-uploads a rebuilt PMTiles
file with `--force --include <path>` from `tools/sync.py --force-list`.

## How this mirror stays current

NCEI updates the CSV "three times a week (usually on Sunday, Tuesday, and
Thursday)" and rewrites recent seasons as provisional real-time tracks are
replaced by reanalysed best tracks. [`sync.yml`](.github/workflows/sync.yml)
runs daily at 09:37 UTC:

1. **probe**: one HEAD request; if `ETag`, `Last-Modified` and
   `Content-Length` equal `state/partitions.json`, the run ends.
2. **sync**: `tools/sync.py --rebuild` downloads the CSV (no second HEAD
   request) and runs `tools/build.py --archive`. Each season's rows are hashed; unchanged seasons rebuild
   byte-identical. A changed season that held no provisional rows is first
   downloaded from the bucket, checked against its recorded sha256 and kept as
   `versions/<time>.parquet`, an `archive` asset on its item, where `<time>`
   is when that version became current. Provisional seasons are replaced in
   place. The full gates run on the new build. Then the
   OIDC role publishes the archives, the large changed files, and the rest, and
   the documented queries run against the bucket.
3. **commit**: the new `state/partitions.json` and changed tracked JSON and
   READMEs are committed to `main` by `github-actions[bot]`, only after the
   bucket was published.
4. **report**: a failure opens or updates one "Scheduled sync failed" issue
   with recovery steps.

The build hashes each season's rows as typed from NCEI, geometry included
(not the `bbox` column it derives from the geometry), so it cannot tell an
NCEI revision from a change to this mirror's own conversion of those rows:
after such a change, the next sync archives every final season whose rows
changed. A change that alters only the file layout (compression, row
groups, the `bbox` column) replaces files in place. The one exception is history: on 2026-12-24, before registration,
storm-tracks lines in 65 seasons were rebuilt locally without `--archive` to
cut tracks correctly at the antimeridian, so the earlier files, published for
a few hours, were not archived.

[`docs-check.yml`](.github/workflows/docs-check.yml) runs weekly: every
documented query and claim check against the bucket, and the published JSON
and docs compared with `main`.

A dispatch with `force` rebuilds and publishes even when the CSV is unchanged;
`dry_run` only probes.

## Upstream gaps

- NCEI's metadata record states no license; the mirror relies on 17 U.S.C. 105
  for a work of the US Government.
- The column documentation gives no code list for `NADI_CAT` and no
  description for some New Delhi and BoM columns.

## License

Data: US public domain, produced by NOAA NCEI. Cite
[doi:10.25921/82ty-9e16](https://doi.org/10.25921/82ty-9e16). Tooling: see
[LICENSE](LICENSE).
