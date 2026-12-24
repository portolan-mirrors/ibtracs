# AGENTS.md: ibtracs repository

The git-backed Portolan catalog that mirrors NOAA NCEI's
[IBTrACS v04r01](https://www.ncei.noaa.gov/products/international-best-track-archive)
CSV as season-partitioned GeoParquet and PMTiles at
`https://data.source.coop/portolan-mirrors/ibtracs/`. Read
[README.md](README.md) first: it has the layout, the rebuild, publishing and
the sync.

Use conventional commits. Every commit passes `roborev review <sha> --wait`
before it is pushed. Org norms: [portolan-ops](https://github.com/portolan-sdi/portolan-ops/blob/main/norms/repos.md).

## The publish boundary

`catalog/` is the published catalog. Everything in it is published by
`tools/publish.py`, including the files `tools/build.py` generates there and
git ignores (season GeoParquet, item JSON, decade subcatalogs,
`items.parquet`, PMTiles, `versions/`). Nothing outside it is ever published.
Do not add a path outside `publish_dir` to `tools/publish.py`.

## Generated files: edit the generator

- Collection and catalog JSON, items, decade subcatalogs, `items.parquet`,
  `state/partitions.json`: `tools/build.py`, from `tools/catalog_def.py`
  (titles, descriptions, providers, links) and `tools/schema.py` (columns,
  types, NCEI's descriptions). CI rebuilds with `--no-data` and fails on a
  diff, so a hand edit to generated JSON cannot merge.
- The schema tables between `<!-- columns:begin -->` and
  `<!-- columns:end -->` in the collection READMEs: `tools/build.py`.
- Styles: `tools/styles.py`. Thumbnails: `tools/thumbnail.sh`.

The prose in `catalog/**/README.md` and `catalog/**/AGENTS.md` is edited
directly. It states no counts measured from the data, because NCEI updates
the file several times a week; `tests/test_docs.py` enforces that.

## Data never enters git

Never commit a GeoParquet or PMTiles file. Never edit a value from NCEI:
the build types and wraps, and refuses to guess when the CSV changes shape.

## Published agent guides

Every claim in a `catalog/**/AGENTS.md` is quoted from NCEI's documentation
or measured from the data, and every query in one runs. `tests/test_queries.py`
runs each SQL block and each `<!-- claim: -->` check locally; the sync and
the weekly docs check run them against the bucket.

## The conformance allow-list

`ACCEPTED` in `tests/test_conformance.py` is empty. Never add an entry without
a matching row in `docs/conformance.md` giving the rule, where it fires, why it
is accepted, and the issue tracking its removal.

## Upstream etiquette

One HEAD request a day, and one CSV download when it changed. Send the
`User-Agent` in `tools/ibtracs.py`.

## The links back to this repository

`catalog/catalog.json` carries absolute `vcs` and `issues` links to
<https://github.com/portolan-mirrors/ibtracs>. Keep them absolute.
