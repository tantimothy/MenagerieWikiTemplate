#!/usr/bin/env python3
"""Remove iCloud sync-conflict copies ("name 2.ext", "name 3.ext") from the project.

  python3 tools/clean_icloud_dupes.py            # dry run: list what would be removed
  python3 tools/clean_icloud_dupes.py --delete   # delete them

Safety rules (a copy is removed only if ALL hold):
  - an original with the same name minus the " N" suffix exists beside it,
  - the copy is not newer than the original (a newer copy is reported and kept for a human to look at),
  - it is not under any source/albums/*/originals/ folder (the immutable photos legitimately contain " - 2" etc.) or the drop/ folder
    (numbered photos there can be different photos, not copies).
Afterwards rebuild (tools/build_report.py per album, then tools/build_collection.py) — generated files are recreated from data/*.json.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
delete = "--delete" in sys.argv
removed = kept_newer = 0
for dp, dn, fn in os.walk(ROOT):
    if "/.git" in dp or "/originals" in dp or "/source/work" in dp or "/drop" in dp:
        continue
    for f in fn:
        m = re.fullmatch(r"(.+) (\d+)(\.[A-Za-z0-9]+)", f)
        if not m:
            continue
        orig = os.path.join(dp, m.group(1) + m.group(3))
        copy = os.path.join(dp, f)
        if not os.path.exists(orig):
            continue
        if os.path.getmtime(copy) > os.path.getmtime(orig) + 1:
            kept_newer += 1
            print("KEEP (copy is newer than original, check by hand):", os.path.relpath(copy, ROOT))
            continue
        removed += 1
        print(("removed: " if delete else "would remove: ") + os.path.relpath(copy, ROOT))
        if delete:
            os.remove(copy)
print(f"{removed} {'removed' if delete else 'to remove'}, {kept_newer} kept for review")
