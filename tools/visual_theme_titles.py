#!/usr/bin/env python3
"""Add the visual themes (source/visual_themes.json) to the page titles.

  python3 tools/visual_theme_titles.py            list what would change
  python3 tools/visual_theme_titles.py --write    write `visual_themes: [labels]` into source/albums/*/data/page_N.json

A theme page entry [album, page, note, in_title] with in_title true adds the theme's `title_label` to that page; pagetheme.page_theme then shows
"<label>, <label> — <page name>" (the themes first; a "Mixed: ..." page name, which only lists the first cards, is dropped). Owner-stated themes are always added; scan-derived themes only when at most one card of the page does not fit.
The page keeps its other name; a page without such themes loses a stale `visual_themes` field. Rebuild afterwards.
"""
import json, os, re, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fileutil import write_if_changed, dump_page


def dump(d, raw):
    return dump_page(d)


def main():
    write = "--write" in sys.argv
    themes = json.load(open(os.path.join(ROOT, "source", "visual_themes.json"))).get("themes", [])
    want = defaultdict(list)
    for t in themes:
        for pg in t.get("pages", []):
            if len(pg) > 3 and pg[3]:
                want[(pg[0], int(pg[1]))].append(t.get("title_label") or t["name"])
    n = 0
    for f in sorted(__import__("glob").glob(os.path.join(ROOT, "source", "albums", "album*", "data", "page_*.json"))):
        album = f.split(os.sep)[-3]
        raw = open(f).read()
        d = json.loads(raw)
        new = want.get((album, int(d["page"])), [])
        if (d.get("visual_themes") or []) == new:
            continue
        n += 1
        print(f"{album} p{d['page']}: {d.get('visual_themes')} -> {new}")
        if write:
            if dump(d, raw) != raw:
                print("  (skipped: file does not round-trip)", f)
                continue
            out = {}
            for k, v in d.items():
                if k == "visual_themes":
                    continue
                out[k] = v
                if k == "page" and new:
                    out["visual_themes"] = new
            write_if_changed(f, dump(out, raw))
    print(f"{n} page(s) {'updated' if write else 'would change'}")


if __name__ == "__main__":
    main()
