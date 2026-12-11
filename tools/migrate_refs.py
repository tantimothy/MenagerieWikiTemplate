#!/usr/bin/env python3
"""One-off migration: reference images per print instead of per slot (see tools/refimages.py).

  python3 tools/migrate_refs.py            dry run: list the groups, duplicates and conflicts
  python3 tools/migrate_refs.py --write    do it: files move to menagerie/images/refs/, source/reference_images.json is written, the
                                           slots' primary reference records become pointers

Cards are grouped by print key (set group | collector number | language group). Per group the sharpest primary reference is kept; a copy
that is byte-identical is removed, a copy that differs is kept in the print's history (archive/refs/...) and reported, so nothing is lost.
Cards with no usable key (fan-made cards, no collector number) are left alone.
"""
import hashlib
import json
import os
import shutil
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import imagepaths
import paths
import refimages
from fileutil import write_if_changed


def sha(f):
    return hashlib.sha1(open(f, "rb").read()).hexdigest()


def main():
    write = "--write" in sys.argv
    img_root = paths.images_dir()
    groups = defaultdict(list)  # key -> [(page file, doc, slot, record)]
    docs = {}
    for aid in paths.album_ids():
        for f in paths.page_files(paths.ROOT, aid):
            doc = json.load(open(f))
            docs[f] = doc
            for s in paths.all_slots(doc):
                if s.get("slot_type") != "card":
                    continue
                recs = [r for r in (s.get("images") or []) if isinstance(r, dict) and r.get("kind") == "reference" and r.get("role", "primary") == "primary" and r.get("file")]
                if not recs:
                    continue
                key = refimages.key_of(dict(s, album=aid))
                if key and os.path.exists(os.path.join(img_root, recs[0]["file"])):
                    groups[key].append((f, s, recs[0], paths.slot_key(aid, dict(s, page=doc["page"]))))
    dup = {k: v for k, v in groups.items() if len(v) > 1}
    conflicts = []
    for k, v in dup.items():
        if len({sha(os.path.join(img_root, r["file"])) for _, _, r, _ in v}) > 1:
            conflicts.append(k)
    print(f"{sum(len(v) for v in groups.values())} keyed slots, {len(groups)} prints, {len(dup)} prints held more than once ({sum(len(v) - 1 for v in dup.values())} files to remove), {len(conflicts)} of them with images that differ")
    for k in conflicts:
        print("  differs:", k, [x[3] for x in dup[k]], [(round(x[2].get("sharpness") or 0), (x[2].get("source") or "")[:40]) for x in dup[k]])
    if not write:
        return
    reg = refimages.load()
    removed = merged = 0
    for key, members in groups.items():
        members.sort(key=lambda m: (-(m[2].get("sharpness") or 0), m[3]))
        best = members[0][2]
        dest = refimages.file_for(key)
        os.makedirs(os.path.dirname(os.path.join(img_root, dest)), exist_ok=True)
        entry = {k: v for k, v in best.items() if k not in ("file", "kind", "role", "box") and v is not None}
        entry["file"] = dest
        h0 = sha(os.path.join(img_root, best["file"]))
        hist = []
        for _, _, r, sid in members[1:]:
            fp = os.path.join(img_root, r["file"])
            if r["file"] == best["file"]:
                continue
            if sha(fp) == h0:
                os.remove(fp)
                removed += 1
            else:
                arch = refimages.history_file(key, f"merged-{sid.replace(':', '-')}")
                os.makedirs(os.path.dirname(os.path.join(img_root, arch)), exist_ok=True)
                shutil.move(fp, os.path.join(img_root, arch))
                hist.append({k: v for k, v in dict(r, file=arch, role="archive", note=f"merged from {sid}: differs from the print's reference image").items() if k != "kind"} | {"kind": "reference"})
                merged += 1
        shutil.move(os.path.join(img_root, best["file"]), os.path.join(img_root, dest))
        if hist:
            entry["history"] = hist
        reg["prints"][key] = entry
        for f, s, r, sid in members:
            s["images"] = [refimages.pointer(key) if x is r else x for x in s["images"]]
    refimages.save()
    for f, doc in docs.items():
        raw = open(f).read()
        write_if_changed(f, json.dumps(doc, indent=1 if raw.startswith('{\n "') else 2, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
    print(f"done: {len(groups)} prints in source/reference_images.json, {removed} duplicate files removed, {merged} differing copies kept in the history")


if __name__ == "__main__":
    main()
