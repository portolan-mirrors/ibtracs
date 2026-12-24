#!/usr/bin/env python3
"""Bring the mirror level with NCEI's IBTrACS CSV. Run by .github/workflows/sync.yml.

    python3 tools/sync.py --dry-run                 # probe only: did the CSV change?
    python3 tools/sync.py --state-out S             # probe, and rebuild if it changed
    python3 tools/sync.py --rebuild --state-out S   # rebuild without probing

The probe is one HEAD request. NCEI serves ETag, Last-Modified and
Content-Length for the CSV; when all three equal the values recorded in
state/partitions.json, nothing changed and the run stops. Otherwise the
whole CSV is rebuilt (it is a few hundred MB and converts in minutes) with
tools/build.py --archive, which archives each superseded final season before
replacing it, and records the headers the download itself was served with.
Unchanged seasons rebuild byte-identical and publish.py skips them.

The workflow probes in one job and rebuilds in the next with --rebuild, so a
run sends NCEI one HEAD request and, when the CSV changed, one GET.

A rebuild needs --state-out, a path other than state/partitions.json: the
recorded state describes what is published, so the new state reaches git
only after the bucket is published (the workflow's commit job). The script
also writes, to --force-list, the published paths whose bytes changed but
whose size may not have: publish.py compares multipart uploads by size
alone, so the workflow re-uploads those with --force.

On GitHub Actions the probe's outcome is written to $GITHUB_OUTPUT as
changed=true or changed=false.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import ibtracs  # noqa: E402

ROOT = HERE.parent
STATE = ROOT / "state" / "partitions.json"
SIGNAL = ("etag", "last_modified", "content_length")
# publish.py's multipart threshold: above it, change detection is by size.
MULTIPART = 64 * 1024 * 1024


def upstream_changed(recorded: dict, probed: dict) -> list[str]:
    """The change-signal fields that differ; empty when the CSV is unchanged."""
    return [key for key in SIGNAL if recorded.get(key) != probed.get(key)]


def forced_paths(old: dict, new: dict) -> list[str]:
    """Published paths (under catalog/) that must be uploaded with --force."""
    paths = []
    for coll, facts in new.get("tiles", {}).items():
        before = old.get("tiles", {}).get(coll, {})
        if facts["checksum"] != before.get("checksum") and facts["size"] >= MULTIPART:
            paths.append(f"{coll}/{coll}.pmtiles")
    for coll, body in new.get("collections", {}).items():
        before = old.get("collections", {}).get(coll, {}).get("partitions", {})
        for season, facts in body["partitions"].items():
            prev = before.get(season, {})
            if facts["checksum"] != prev.get("checksum") and facts["size"] >= MULTIPART:
                decade = f"{int(season) // 10 * 10}s"
                paths.append(f"{coll}/{decade}/{season}/{coll}-{season}.parquet")
    return sorted(paths)


def changed_seasons(old: dict, new: dict) -> dict[str, list[str]]:
    out = {}
    for coll, body in new.get("collections", {}).items():
        before = old.get("collections", {}).get(coll, {}).get("partitions", {})
        out[coll] = sorted(s for s, f in body["partitions"].items()
                           if before.get(s, {}).get("hash") != f["hash"])
    return out


def write_output(**values: str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if not target:
        return
    with open(target, "a") as handle:
        for key, value in values.items():
            handle.write(f"{key}={value}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="probe only; change nothing")
    parser.add_argument("--force", action="store_true", help="rebuild even if the CSV is unchanged")
    parser.add_argument("--rebuild", action="store_true",
                        help="skip the probe and rebuild (the workflow probed in an earlier job)")
    parser.add_argument("--state-out", type=Path, help="where the rebuild writes the new state")
    parser.add_argument("--force-list", type=Path, help="write paths that need publish.py --force here")
    args = parser.parse_args()

    old = json.loads(STATE.read_text()) if STATE.exists() else {}
    if args.rebuild:
        due = True
    else:
        probed = ibtracs.head()
        diff = upstream_changed(old.get("upstream", {}), probed)
        print(f"upstream: {json.dumps(probed)}")
        if diff:
            print(f"changed fields since the last sync: {', '.join(diff)}")
        else:
            print("unchanged since the last sync")
        due = bool(diff) or args.force
        write_output(changed="true" if due else "false")
    if args.dry_run or not due:
        return 0
    if args.state_out is None or args.state_out.resolve() == STATE.resolve():
        parser.error("a rebuild needs --state-out, a path other than state/partitions.json; "
                     "the recorded state changes only after the bucket is published")

    subprocess.run([sys.executable, str(HERE / "build.py"), "--archive", "--state-out", str(args.state_out)],
                   check=True)
    new = json.loads(args.state_out.read_text())
    for coll, seasons in changed_seasons(old, new).items():
        print(f"{coll}: {len(seasons)} season(s) with changed rows: {' '.join(seasons) or '-'}")
    if args.force_list:
        args.force_list.write_text("".join(f"{p}\n" for p in forced_paths(old, new)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
