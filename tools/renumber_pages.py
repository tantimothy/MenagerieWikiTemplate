#!/usr/bin/env python3
"""Insert, add or shift the pages of an album.

  python3 tools/renumber_pages.py shift <album> --from N [--by K]     pages N.. move up by K (default 1), making room for a new page N
  python3 tools/renumber_pages.py add <album> <page> [--grid RxC]      new page file with empty pockets (page must not exist yet)
  python3 tools/renumber_pages.py remap <album> OLD:NEW [OLD:NEW ...]  renumber several pages at once (reorder pages); every OLD page must map to a distinct NEW number

`shift` renames page_N.json, updates `page` in the page and its slots (stacked behind_cards included), renames every thumbnail pN_sS_*
(primary and archive, also the stacked cards' pN_sS_bK_*) and the
image records that name them, and shifts the page numbers listed in album.json `updates`. uid, card data and the source `photo`
numbers are not touched; card ids (album:page:slot, album:page:slot#n) change with the page number. Rebuild afterwards:
  python3 tools/build_report.py albums/<album>/inventory ; python3 tools/build_collection.py
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed, dump_page


def data_dir(aid):
    return os.path.join(paths.source(), "albums", aid, "data")


def page_path(aid, n):
    return os.path.join(data_dir(aid), f"page_{n}.json")


def shift(aid, start, by):
    d = data_dir(aid)
    nums = sorted((int(m.group(1)) for f in os.listdir(d) for m in [re.fullmatch(r"page_(\d+)\.json", f)] if m), reverse=True)
    img_root = paths.images_dir()
    for n in [x for x in nums if x >= start]:
        m = n + by
        if os.path.exists(page_path(aid, m)):
            sys.exit(f"page_{m}.json exists; shift in descending order failed")
        doc = json.load(open(page_path(aid, n)))
        doc["page"] = m
        for s in paths.all_slots(doc):  # front cards and the cards stacked behind them (p<N>_s<S>_b<n>_* thumbnails)
            s["page"] = m
            for r in s.get("images") or []:
                if r.get("print"):  # shared reference image (tools/refimages.py): not named after the page
                    continue
                base = os.path.basename(r["file"])
                if base.startswith(f"p{n}_s"):
                    new = os.path.join(os.path.dirname(r["file"]), f"p{m}_s" + base[len(f"p{n}_s"):])
                    src, dst = os.path.join(img_root, r["file"]), os.path.join(img_root, new)
                    if os.path.exists(src):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        os.rename(src, dst)
                        os.utime(dst)  # fresh modification date (see _move_one)
                    r["file"] = new
        write_if_changed(page_path(aid, m), dump_page(doc))
        os.remove(page_path(aid, n))
    mp = paths.meta_path(aid)
    meta = json.load(open(mp))
    for u in meta.get("updates") or []:
        u["pages"] = [p + by if isinstance(p, int) and p >= start else p for p in u.get("pages") or []]
    write_if_changed(mp, json.dumps(meta, indent=1, ensure_ascii=False))
    print(f"{aid}: pages {start}.. moved by {by}")


def _move_one(aid, n, m):
    """Rename page n to the free number m (page file, `page` fields, thumbnails and their image records)."""
    img_root = paths.images_dir()
    if os.path.exists(page_path(aid, m)):
        sys.exit(f"page_{m}.json exists")
    doc = json.load(open(page_path(aid, n)))
    doc["page"] = m
    for s in paths.all_slots(doc):
        s["page"] = m
        for r in s.get("images") or []:
            if r.get("print"):  # shared reference image (tools/refimages.py): not named after the page
                continue
            base = os.path.basename(r["file"])
            if base.startswith(f"p{n}_s"):
                new = os.path.join(os.path.dirname(r["file"]), f"p{m}_s" + base[len(f"p{n}_s"):])
                src, dst = os.path.join(img_root, r["file"]), os.path.join(img_root, new)
                if os.path.exists(src):
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    os.rename(src, dst)
                    os.utime(dst)  # fresh modification date: a plain rename keeps the old one, and ChronoSync then warns about a "modification date roll-back"
                r["file"] = new
    write_if_changed(page_path(aid, m), dump_page(doc))
    os.remove(page_path(aid, n))


def remap(aid, mapping):
    """Apply {old page: new page} to the album at once (through temporary page numbers), also in album.json `updates`."""
    if len(set(mapping.values())) != len(mapping):
        sys.exit("two pages map to the same number")
    keep = {n for n in (int(m.group(1)) for f in os.listdir(data_dir(aid)) for m in [re.fullmatch(r"page_(\d+)\.json", f)] if m) if n not in mapping}
    if keep & set(mapping.values()):
        sys.exit("a new number is used by a page that is not moved")
    big = 100000
    for n in mapping:
        _move_one(aid, n, n + big)
    for n, m in mapping.items():
        _move_one(aid, n + big, m)
    mp = paths.meta_path(aid)
    meta = json.load(open(mp))
    for u in meta.get("updates") or []:
        u["pages"] = [mapping.get(p, p) if isinstance(p, int) else p for p in u.get("pages") or []]
    write_if_changed(mp, json.dumps(meta, indent=1, ensure_ascii=False))
    print(f"{aid}: renumbered {len(mapping)} pages")


def add(aid, n, rows=3, cols=3):
    if os.path.exists(page_path(aid, n)):
        sys.exit(f"{page_path(aid, n)} exists")
    slots = []
    for i in range(rows * cols):
        slots.append(dict(photo=None, page=n, slot=i + 1, row=i // cols + 1, col=i % cols + 1, slot_type="empty", subject="Empty pocket",
                          card_name_printed=None, language=None, collector_no=None, set_code=None, set_name=None, pack_product=None, finish_rarity=None,
                          hp=None, pokemon_type=None, attacks=None, tcgdex_id=None, clean_image_url=None, price_market_usd=None, approx_high_usd=None,
                          price_source=None, price_notes=None, confidence="high", unclear_reason=None, notes="Empty sleeve pocket.",
                          series=None, set_group=None, release_date=None, release_year=None, release_source=None, images=[]))
    doc = dict(page=n, photo=None, layout_notes=None, slots=slots)
    if (rows, cols) != (3, 3):
        doc["grid"] = {"rows": rows, "cols": cols}
    write_if_changed(page_path(aid, n), dump_page(doc))
    print(f"{aid}: new empty page {n}")


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "shift" and "--from" in a:
        shift(a[1], int(a[a.index("--from") + 1]), int(a[a.index("--by") + 1]) if "--by" in a else 1)
    elif len(a) >= 3 and a[0] == "remap":
        remap(a[1], {int(x.split(":")[0]): int(x.split(":")[1]) for x in a[2:]})
    elif len(a) >= 3 and a[0] == "add":
        r, c = (int(x) for x in a[a.index("--grid") + 1].lower().split("x")) if "--grid" in a else (3, 3)
        add(a[1], int(a[2]), r, c)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
