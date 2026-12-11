#!/usr/bin/env python3
"""Move a card (or an art card / sticker, slot_type decorative) to an empty pocket: renames its thumbnails, updates the page data, logs the update in album.json.

  python3 tools/move_card.py <album:page:slot> <album:page:slot> [--note "why"]     e.g.  album2:4:8 album2:11:4

- The target pocket must be empty. Its old empty-pocket photo is kept in menagerie/images/archive/ (nothing is deleted).
- The card keeps its `uid`; its image files are renamed to the new location (primary and archive ones) and listed in the slot's images[]. Moved files get a fresh modification date (a plain rename keeps the old one, and ChronoSync then warns about a "modification date roll-back").
- Cards stacked behind it in the same pocket (`behind_cards`) move with it: they keep their uid and stack_index, take the new
  page/slot/row/col/photo, and their images p<page>_s<slot>_b<n>_* are renamed the same way. A single hidden card cannot be moved
  on its own (edit the page files: move its record out of behind_cards, then fix its images with thumbs.py).
- The vacated pocket becomes an empty pocket without a photo until the page is photographed again.
- A card moved into a different album gets its own `added` date (today) there.
- album.json `updates` gets an entry and `updated` moves to today (the lint checks both). Moving a batch (one page's worth, or one re-arrangement) with the SAME --note logs ONE entry per album, its `pages` the union; give a batch one shared note.
Afterwards rebuild: python3 tools/build_report.py albums/<album>/inventory (each album touched) and python3 tools/build_collection.py.
"""
import copy, datetime, json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import imagepaths
from fileutil import write_if_changed, dump_page


def parse(ref):
    if re.fullmatch(r"album\d+:\d+:\d+#\d+", ref):
        sys.exit(f"'{ref}' is a card stacked behind another one: move_card.py moves a whole pocket (its front card with the cards behind it)")
    m = re.fullmatch(r"(album\d+):(\d+):(\d+)", ref)
    if not m:
        sys.exit(f"bad slot reference '{ref}' (use album2:4:8)")
    return m.group(1), int(m.group(2)), int(m.group(3))


def load(aid, page):
    f = next((f for f in paths.page_files(paths.ROOT, aid) if json.load(open(f))["page"] == page), None)
    if not f:
        sys.exit(f"no data file for {aid} page {page}")
    return f, json.load(open(f))


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); return
    note = a[a.index("--note") + 1] if "--note" in a else None
    (a1, p1, s1), (a2, p2, s2) = parse(a[0]), parse(a[1])
    f1, d1 = load(a1, p1)
    f2, d2 = (f1, d1) if (a1, p1) == (a2, p2) else load(a2, p2)
    src = next(s for s in d1["slots"] if s["slot"] == s1)
    tgt = next(s for s in d2["slots"] if s["slot"] == s2)
    if src.get("slot_type") not in ("card", "decorative"):  # decorative = art card / sticker: moves like a card
        sys.exit(f"{a[0]} is not a card or an art card")
    if tgt.get("slot_type") != "empty":
        sys.exit(f"{a[1]} is not an empty pocket (it holds a {tgt.get('slot_type')})")
    today = datetime.date.today().isoformat()
    root = paths.images_dir()
    # 1. keep the target pocket's old photo(s) in the archive
    kept = []
    for r in imagepaths.records(tgt):
        n = f"archive/{a2}/p{p2}_s{s2}_empty-pocket_{r.get('added') or 'old'}.jpg"
        if os.path.exists(os.path.join(root, r["file"])):
            os.makedirs(os.path.dirname(os.path.join(root, n)), exist_ok=True)
            shutil.move(os.path.join(root, r["file"]), os.path.join(root, n))
            os.utime(os.path.join(root, n), None)  # a rename keeps the old modification date; a sync tool (ChronoSync) then sees an older file replacing a newer one
            kept.append(dict(r, file=n, role="archive", note="empty pocket before the card was placed here"))
    # 2. move the card's thumbnails to the new location
    moved = copy.deepcopy(src)
    old_prefix = f"p{p1}_s{s1}_"
    for card in paths.all_slots({"slots": [moved]}):  # the front card and every card stacked behind it (p<page>_s<slot>_b<n>_*)
        for r in card.get("images") or []:
            if r.get("print"):  # the shared reference image of the print stays where it is
                continue
            base = os.path.basename(r["file"])
            assert base.startswith(old_prefix), base
            new = ("archive/" if r.get("role") == "archive" else "") + f"{a2}/p{p2}_s{s2}_" + base[len(old_prefix):]
            os.makedirs(os.path.dirname(os.path.join(root, new)), exist_ok=True)
            if os.path.exists(os.path.join(root, r["file"])):
                shutil.move(os.path.join(root, r["file"]), os.path.join(root, new))
                os.utime(os.path.join(root, new), None)  # see above: give the moved file a fresh modification date
            r["file"] = new
    moved.setdefault("images", []).extend(kept)
    for card in paths.all_slots({"slots": [moved]}):
        card["slot"], card["row"], card["col"] = s2, tgt.get("row"), tgt.get("col")
        card["page"] = p2
        card["photo"] = d2.get("photo", card.get("photo"))
        card.setdefault("moved", []).append(dict(date=today, **{"from": paths.slot_key(a1, dict(card, page=p1, slot=s1))}))
        if a1 != a2:
            if card.get("slot_type") == "card":  # art cards carry no `added`
                card["added"], card["added_note"] = today, f"moved from {paths.slot_key(a1, dict(card, page=p1, slot=s1))}"
    # 3. vacate the source pocket
    vac = copy.deepcopy(tgt)
    vac["slot"], vac["row"], vac["col"], vac["page"] = s1, src.get("row"), src.get("col"), p1
    vac["images"] = []
    vac["photo"] = d1.get("photo", vac.get("photo"))
    vac["notes"] = "Empty sleeve pocket."
    d2["slots"][d2["slots"].index(tgt)] = moved
    d1["slots"][d1["slots"].index(src)] = vac
    for f, d in {f1: d1, f2: d2}.items():
        write_if_changed(f, dump_page(d))
    # 4. log in album.json
    label = re.sub(r"\s*[(#\[].*$", "", str(src.get("subject") or "card")).strip()
    for aid, pages in ((a1, [p1]), (a2, [p2])) if a1 != a2 else ((a1, sorted({p1, p2})),):
        mp = paths.meta_path(aid)
        meta = json.load(open(mp))
        entry = dict(date=today, pages=pages, note=note or f"{label} moved from {a[0]} to {a[1]}.")
        same = next((u for u in meta.setdefault("updates", []) if u.get("date") == today and u.get("note") == entry["note"]), None)
        if same:  # moving several cards with one --note is ONE log entry; its pages are the union
            same["pages"] = sorted(set(same.get("pages") or []) | set(pages))
        else:
            meta["updates"].append(entry)
        meta["updated"] = max(u["date"] for u in meta["updates"] + [dict(date=meta.get("added") or today)])
        write_if_changed(mp, json.dumps(meta, indent=1, ensure_ascii=False))
    print(f"moved {label} {a[0]} -> {a[1]}; rebuild the album report(s) and the collection")


if __name__ == "__main__":
    main()
