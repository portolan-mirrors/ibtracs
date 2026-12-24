#!/usr/bin/env python3
"""The published STAC matches this checkout.

Compares every tracked JSON and Markdown file under catalog/ (catalog and
collection JSON, styles, READMEs, agent guides) with the object at
public_base. Images are not compared.
Run by the scheduled docs check (QUERY_REMOTE=1); skipped otherwise, because
it needs the network and a published catalog.

Run: QUERY_REMOTE=1 python3 tests/test_sync.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from publish import load_config  # noqa: E402

if os.environ.get("QUERY_REMOTE") != "1":
    print("skip: set QUERY_REMOTE=1 to compare with the published catalog")
    raise SystemExit(0)

config = load_config()
PUBLIC = config["public_base"].rstrip("/")
tracked = subprocess.run(
    ["git", "ls-files", config["publish_dir"]],
    cwd=ROOT, capture_output=True, text=True, check=True,
).stdout.split()

stale = []
compared = 0
for rel in tracked:
    if not rel.endswith((".json", ".md")):
        continue
    compared += 1
    key = rel.split("/", 1)[1]
    url = f"{PUBLIC}/{key}"
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            published = response.read()
    except Exception as exc:  # noqa: BLE001 - report any failure as stale
        stale.append(f"{key}: {exc}")
        continue
    if published != (ROOT / rel).read_bytes():
        stale.append(f"{key}: published copy differs from the checkout")

if stale:
    print("\n".join(f"error  {s}" for s in stale))
    print("run tools/publish.py --confirm to publish the default branch")
    raise SystemExit(1)
print(f"OK: {compared} tracked JSON and Markdown files match {PUBLIC} "
      f"(images not compared)")
