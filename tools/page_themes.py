#!/usr/bin/env python3
"""Name album pages after a theme that covers EVERY card on the page.

  python3 tools/page_themes.py            list the proposed names (no changes)
  python3 tools/page_themes.py --write    write them as `theme` (with `theme_auto: true`) into source/albums/*/data/page_N.json

Run it after a rebuild (it reads menagerie/collection.json). A page gets a name when all its cards share an evolution line, or else
(type / mechanic / rarity / language / set / series / generation). Rules:
  - a page with a hand-written `theme` (no `theme_auto`) is never touched;
  - a page already named by the automatic Illustrator rule (album 4) keeps that;
  - a page with `theme_auto: true` whose cards no longer share a theme loses its `theme` (the automatic name in build_report.py applies again);
  - re-run after moving cards so the names follow the cards.
"""
import ast, csv, json, os, re, sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fileutil import write_if_changed, dump_page

MECH = {"mega-ex": "Mega ex", "ex": "ex", "ex-old": "EX", "gx": "GX", "v": "V", "vmax": "VMAX", "vstar": "VSTAR", "radiant": "Radiant",
        "supporter": "Supporter", "item": "Item", "stadium": "Stadium", "tool": "Tool", "prism-star": "Prism Star", "break-lvx": "BREAK"}
RARITY = {"double-rare": "Double Rare", "art-rare": "Art Rare", "super-rare": "Super Rare", "common": "Common", "uncommon": "Uncommon", "rare": "Rare",
          "ultra-rare": "Ultra Rare", "special-art-rare": "Special Art Rare", "triple-rare": "Triple Rare", "shiny": "Shiny", "no-symbol": None}


def mechs(c):
    m = c.get("mechanics")
    if isinstance(m, str):
        try:
            m = ast.literal_eval(m)
        except (ValueError, SyntaxError):
            m = []
    return [x for x in (m or []) if x != "regular"]


def same(cs, fn):
    vals = {fn(c) for c in cs}
    return next(iter(vals)) if len(vals) == 1 and None not in vals else None


def line_label(title):
    return (title.split(" →")[0] + " line") if len(title) > 48 else title + " line"


def name_for(cs, lines):
    if not cs:
        return None
    lang = same(cs, lambda c: c.get("languageGroup"))
    lang_txt = f" ({lang})" if lang and lang not in ("English",) else ""
    ln = same(cs, lambda c: c.get("line"))
    mech = same(cs, lambda c: ",".join(sorted(mechs(c))) or None)
    mech_txt = " ".join(MECH.get(k, k) for k in mech.split(",")) if mech else ""
    if ln and ln in lines:
        extra = ", ".join(x for x in (mech_txt, lang if lang_txt else "") if x)
        return line_label(lines[ln]) + (f" ({extra})" if extra else "")
    typ = same(cs, lambda c: c.get("type"))
    typ = None if typ in ("Unknown", "") else typ
    rar = RARITY.get(same(cs, lambda c: c.get("rarity")) or "", None)
    # no evolution line: the theme must combine at least two traits (type, mechanic, rarity, non-English language) to be distinctive;
    # a single bare trait (Colorless, Common, VMAX, Supporter, Japanese, a series ...) falls back to the automatic name
    traits = [x for x in (typ, mech_txt, rar, lang if lang_txt else None) if x]
    if len(traits) < 2:
        return None
    if mech == "supporter" and not typ:
        return (f"{rar} " if rar else "") + "Supporter cards" + lang_txt
    if rar:
        label = " ".join(x for x in (typ, mech_txt, rar + "s" if (typ or mech_txt) else rar + " cards") if x)
    else:
        label = " ".join(x for x in ((typ + "-type") if typ and not mech_txt else typ, mech_txt) if x) + " cards"
    return label + lang_txt


def dump(d, raw):
    return dump_page(d)


def main():
    write = "--write" in sys.argv
    d = json.load(open(os.path.join(ROOT, "menagerie", "collection.json")))
    lines = {l["slug"]: l["title"] for l in d["lines"]}
    pages = defaultdict(list)
    for c in d["cards"]:
        pages[(c["album"], int(c["page"]))].append(c)
    cur = {}
    for a in range(1, 8):
        p = os.path.join(ROOT, "albums", f"album{a}", "inventory", "album_inventory.csv")
        if os.path.exists(p):
            for r in csv.DictReader(open(p)):
                cur[(f"album{a}", int(r["page"]))] = r["theme"]
    changed = 0
    for (album, page), cs in sorted(pages.items()):
        f = os.path.join(ROOT, "source", "albums", album, "data", f"page_{page}.json")
        raw = open(f).read()
        pj = json.loads(raw)
        if pj.get("theme") and not pj.get("theme_auto"):
            continue  # hand-written
        if not pj.get("theme") and str(cur.get((album, page), "")).startswith("Illustrator:"):
            continue  # automatic illustrator name
        new = name_for(cs, lines)
        old = pj.get("theme") if pj.get("theme_auto") else None
        if new == old:
            continue
        changed += 1
        print(f"{album[5:]} p{page} ({len(cs)} cards): {cur.get((album, page))!r} -> {new!r}")
        if write:
            out = {}
            for k, v in pj.items():
                if k in ("theme", "theme_auto"):
                    continue
                out[k] = v
                if k == "page" and new:
                    out["theme"] = new
                    out["theme_auto"] = True
            if dump(pj, raw) != raw:
                print("  (skipped: file does not round-trip)", f)
                continue
            write_if_changed(f, dump(out, raw))
    print(f"{changed} page(s) {'updated' if write else 'would change'}")


if __name__ == "__main__":
    main()
