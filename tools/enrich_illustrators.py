#!/usr/bin/env python3
"""Fill the `illustrator` field for cards that have none.

  python3 tools/enrich_illustrators.py [--dry-run]

Sources, in order (recorded in `illustrator_source`):
  "tcgdex"      the illustrator TCGdex publishes for the card's tcgdex_id (Korean/Chinese prints use the Japanese print's
                illustrator: same artwork, same artist)
  "fan_source"  the creator recorded in the card's `fan_source` (fan-made cards)
Cards still without an illustrator afterwards need the credit read from the photo ("Illus. <name>" at the card bottom):
use tools/enrich_illustrators.py --list-missing <out.json> to dump them for a translator/reader, then
tools/enrich_illustrators.py --apply <results.json> ([{"key": "album2:12:3", "illustrator": "Name", "source": "photo" | "jp print", "note": "..."}]).
Nothing is guessed: unknown stays null.
"""
import glob, json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import imagepaths
from fileutil import write_if_changed, dump_page

DRY = "--dry-run" in sys.argv


def pages():
    out = {}
    for f in sorted(paths.page_files(ROOT)):
        if re.search(r"page_\d+\.json$", f):
            out[f] = json.load(open(f))
    return out


def key_of(f, s):
    return paths.slot_key(paths.album_of(f), s)  # album:page:slot, a stacked card album:page:slot#n


def fetch(s):
    t = re.sub(r"\s*\(.*$", "", str(s.get("tcgdex_id") or "").strip())
    m = re.match(r"^(en|ja|ko|zh-tw|zh-cn)[:/](.+)$", t)
    if m:
        t = m.group(2)
    if not t:
        return None
    first = "en" if (s.get("language") or "").startswith("English") else "ja"
    for lang in (first, "ja" if first == "en" else "en"):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://api.tcgdex.net/v2/{lang}/cards/{urllib.parse.quote(t)}", headers={"User-Agent": "tcg-inventory"}), timeout=25) as r:
                d = json.load(r)
            if d.get("illustrator"):
                return d["illustrator"]
        except Exception:
            pass
    return None


def main():
    pg = pages()
    if "--apply" in sys.argv:
        idx = {key_of(f, s): s for f, p in pg.items() for s in paths.all_slots(p) if s.get("slot_type") == "card"}
        n = 0
        for path in sys.argv[sys.argv.index("--apply") + 1:]:
            for r in json.load(open(path)):
                s = idx.get(r.get("key"))
                if s is not None and r.get("illustrator"):
                    s["illustrator"], s["illustrator_source"] = r["illustrator"], r.get("source") or "photo"
                    n += 1
        changed = sum(1 for f, p in pg.items() if write_if_changed(f, dump_page(p)))
        print(f"applied {n} illustrators; page files changed: {changed}")
        return
    todo = [(f, s) for f, p in pg.items() for s in paths.all_slots(p) if s.get("slot_type") == "card" and not s.get("illustrator")]
    with ThreadPoolExecutor(8) as ex:
        names = list(ex.map(lambda fs: fetch(fs[1]) if fs[1].get("tcgdex_id") else None, todo))
    got = fan = 0
    for (f, s), n in zip(todo, names):
        if n:
            s["illustrator"], s["illustrator_source"] = n, "tcgdex"
            got += 1
        elif isinstance(s.get("fan_source"), dict) and s["fan_source"].get("creator_name"):
            s["illustrator"], s["illustrator_source"] = s["fan_source"]["creator_name"], "fan_source"
            fan += 1
    missing = [(f, s) for f, s in todo if not s.get("illustrator")]
    if "--list-missing" in sys.argv:
        out = sys.argv[sys.argv.index("--list-missing") + 1]
        rows = [{"key": key_of(f, s), "subject": s.get("subject"), "language": s.get("language"), "set": s.get("set_group"), "collector_no": s.get("collector_no"),
                 "photo": imagepaths.photo(dict(s, album=paths.album_of(f)))} for f, s in missing]
        write_if_changed(out, json.dumps(rows, ensure_ascii=False, indent=1))
    changed = 0
    if not DRY:
        for f, p in pg.items():
            if write_if_changed(f, dump_page(p)):
                changed += 1
    print(f"{len(todo)} cards without illustrator: {got} from TCGdex, {fan} from fan_source, {len(missing)} still unknown; page files changed: {changed}")


if __name__ == "__main__":
    main()
