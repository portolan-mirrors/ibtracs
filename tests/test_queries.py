#!/usr/bin/env python3
"""Every ```sql block in a published README.md or AGENTS.md runs and returns
rows on a fresh connection with only its own setup statements, and every
claim check returns none.

The blocks read the public URLs: the HTTPS base and the S3 glob base. By
default both are rewritten to the local catalog/ tree, where tools/build.py
writes the data, so the same text is tested before and after publishing. With
QUERY_REMOTE=1 (the sync and the scheduled check) they run against the live
bucket unchanged. Under CI_LIGHT=1 without QUERY_REMOTE the check skips: a CI
clone has no data.

Markers, on the line before a fence: <!-- no-test --> skips it, <!-- empty-ok -->
allows no rows. A claim check is an HTML comment <!-- claim: SQL --> placed
next to the sentence it backs; the SQL selects rows that would contradict the
sentence, so it must return none.

Run: python3 tests/test_queries.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import catalog_def as cd  # noqa: E402

BASE = ROOT / "catalog"
FENCE = re.compile(r"(<!--\s*(no-test|empty-ok)\s*-->[ \t]*\n[ \t]*)?```sql\n(.*?)```", re.S)
CLAIM = re.compile(r"<!--\s*claim:\s*(.*?)-->", re.S)
PRELUDE = ["INSTALL spatial", "LOAD spatial", "INSTALL httpfs", "LOAD httpfs",
           "SET s3_region = 'us-west-2'", "SET s3_url_style = 'path'"]

remote = os.environ.get("QUERY_REMOTE") == "1"
if os.environ.get("CI_LIGHT") == "1" and not remote:
    print("skip: CI_LIGHT is set and QUERY_REMOTE is not; no data to query")
    raise SystemExit(0)

try:
    import duckdb
except ImportError:
    print("error  duckdb is not installed: pip install duckdb")
    raise SystemExit(1)


def localise(sql: str) -> str:
    if remote:
        return sql
    return sql.replace(cd.PUBLIC_BASE, BASE.as_posix()).replace(cd.S3_BASE, BASE.as_posix())


def run(sql: str, prelude: bool):
    """Run sql on a fresh connection. A documented block brings its own
    setup, as a reader's session would; a claim check gets the prelude."""
    con = duckdb.connect()
    try:
        for statement in PRELUDE if prelude else []:
            con.execute(statement)
        rows = None
        for statement in duckdb.extract_statements(localise(sql)):
            rows = con.execute(statement).fetchall()
        return rows
    finally:
        con.close()


errors: list[str] = []
ran = claims = 0
for doc in sorted(BASE.rglob("*.md")):
    text = doc.read_text()
    where = doc.relative_to(ROOT)
    for match in FENCE.finditer(text):
        marker, sql = match.group(2), match.group(3)
        if marker == "no-test":
            continue
        try:
            rows = run(sql, prelude=False)
            ran += 1
            if not rows and marker != "empty-ok":
                errors.append(f"{where}: no rows:\n{sql.strip()[:300]}")
        except duckdb.Error as exc:
            errors.append(f"{where}: failed: {exc}\n{sql.strip()[:300]}")
    for match in CLAIM.finditer(text):
        sql = match.group(1).strip()
        try:
            rows = run(sql, prelude=True)
            claims += 1
            if rows:
                errors.append(f"{where}: claim contradicted by {len(rows)} row(s):\n{sql[:300]}")
        except duckdb.Error as exc:
            errors.append(f"{where}: claim check failed: {exc}\n{sql[:300]}")

if errors:
    print("\n\n".join(f"error  {e}" for e in errors))
    raise SystemExit(1)
print(f"OK: {ran} documented queries returned rows and {claims} claim checks held "
      f"({'live bucket' if remote else 'local catalog'})")
