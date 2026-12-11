#!/usr/bin/env python3
"""Scaffold a new album from a folder of page photos (HEIC/JPEG), one photo per page.

  (naming: see README "Naming albums"; e.g. a clear album with an unmarked cover: --title "Charizard X's Clear Album")
  python3 tools/new_album.py <album id> <photo folder> --title "..." --subtitle "..." --grid 2x2 [--first-photo-is-cover] [--added YYYY-MM-DD] [--page-rule "..."]

What it does (nothing is overwritten; it refuses if the album already exists):
  - copies the photos (unchanged) to source/albums/<id>/originals/            (sorted by the number in the file name)
  - converts each to an upright full-size JPEG in source/work/<id>/converted/p<photo>.jpg  (tools/heic_to_upright_jpg)
  - with --first-photo-is-cover: writes the cover thumbnail menagerie/images/<id>/cover.jpg
  - writes source/albums/<id>/album.json  (added = today unless --added)
  - writes source/albums/<id>/data/page_N.json for every page: grid rows x cols, every slot an `unclear` placeholder (to be identified)
Page numbering: page = photo number (or photo number - 1 with --first-photo-is-cover, photo 1 becoming the cover thumbnail).
Page files carry `"grid": {"rows": R, "cols": C}` (default 3x3 when absent); slot row/col follow it.
Next steps: tools/crop_pockets.py to cut the pockets, identify each card, tools/thumbs.py add for the thumbnails (README §17).
"""
import datetime, json, os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed, dump_page


def num(f):
    m = re.findall(r"\d+", os.path.splitext(os.path.basename(f))[0])
    return int(m[-1]) if m else 0


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); return
    aid, src = a[0], a[1]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    rows, cols = [int(x) for x in opt("--grid", "3x3").split("x")]
    cover = "--first-photo-is-cover" in a
    if os.path.exists(paths.album_src(aid)):
        sys.exit(f"{aid} already exists")
    files = sorted([os.path.join(src, f) for f in os.listdir(src) if f.lower().endswith((".heic", ".jpg", ".jpeg", ".png"))], key=num)
    od, wd, dd = paths.originals_dir(aid), os.path.join(paths.work_dir(aid), "converted"), paths.data_dir(aid)
    for d in (od, wd, dd):
        os.makedirs(d, exist_ok=True)
    today = opt("--added", datetime.date.today().isoformat())
    n_pages = 0
    for f in files:
        n = num(f)
        shutil.copy2(f, os.path.join(od, os.path.basename(f)))
        out = os.path.join(wd, f"p{n}.jpg")
        r = subprocess.run([os.path.join(paths.ROOT, "tools", "heic_to_upright_jpg"), f, out], capture_output=True)
        if r.returncode != 0 or not os.path.exists(out):
            sys.exit("photo conversion failed for " + f + " (compile tools/heic_to_upright_jpg.swift with swiftc first, see README)")
        if cover and n == 1:
            cd = paths.images_dir(aid)
            os.makedirs(cd, exist_ok=True)
            subprocess.run(["sips", "-Z", "700", "-s", "format", "jpeg", out, "--out", os.path.join(cd, "cover.jpg")], capture_output=True)
            continue
        page = n - 1 if cover else n
        slots = []
        for s in range(1, rows * cols + 1):
            slots.append(dict(photo=n, page=page, slot=s, row=(s - 1) // cols + 1, col=(s - 1) % cols + 1, slot_type="unclear", subject=None, confidence="low",
                              unclear_reason="Not identified yet.", notes=None, images=[]))
        doc = dict(page=page, photo=n, grid=dict(rows=rows, cols=cols), layout_notes=None, slots=slots)
        write_if_changed(os.path.join(dd, f"page_{page}.json"), dump_page(doc))
        n_pages += 1
    meta = dict(title=opt("--title", aid), subtitle=opt("--subtitle", ""),
                page_rule=opt("--page-rule", "page = photo number - 1 (photo 1 = cover)" if cover else "page = photo number (every photo is one page; no cover photo)"),
                source_note=f"{len(files)} photos ({os.path.basename(files[0]).rsplit('.', 1)[-1].upper()}) converted to upright JPEG in source/work/{aid}/converted/", added=today, updates=[], updated=today)
    if cover:
        meta["cover"] = "cover.jpg"
    write_if_changed(paths.meta_path(aid), json.dumps(meta, indent=1, ensure_ascii=False))
    print(f"{aid}: {len(files)} photos, {n_pages} pages ({rows}x{cols}); originals in {od}")


if __name__ == "__main__":
    main()
