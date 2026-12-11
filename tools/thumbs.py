#!/usr/bin/env python3
"""Manage thumbnails (the images in menagerie/images). Every slot's `images` list in source/albums/<album>/data/page_N.json records them.

  python3 tools/thumbs.py score                       measure width/height/sharpness for every record that lacks it
  python3 tools/thumbs.py add <album> <page> <slot> <file.jpg> [--kind photo|reference] [--source <original photo>] [--box x,y,w,h] [--note "..."] [--behind N]
        add a new thumbnail for a slot. It becomes the PRIMARY one only if it is clearer than the current primary; otherwise it is stored
        in menagerie/images/archive/ and listed as an archive image. Nothing is ever overwritten or deleted.
        --behind N: the image belongs to the card stacked behind the pocket's visible card with stack_index N (2, 3, ...; create the
        record first with pageedit.add_behind). Its files are named p<page>_s<slot>_b<N>_photo.jpg / _ref.jpg. A hidden card needs a
        primary reference image; a photo is optional (it is not visible in the page photo).
  python3 tools/thumbs.py promote <album> <page> <slot> <archived-file>      owner override: make an archived image the primary
  python3 tools/thumbs.py mark-empty <album> <page> <slot> <archived-file>   the archived photo shows an EMPTY pocket (the pocket was empty when the page was photographed):
        sets `empty_pocket: true` on its record. The file stays in the archive; the app export leaves it out, so a card's "Older images" only shows that card.
        (When a photo of a pocket is archived, check whether the pocket was empty at that time; an empty one must be marked.)
  python3 tools/thumbs.py mark-other <album> <page> <slot> <archived-file>   the archived image shows a DIFFERENT card than the one now in the slot (the card was replaced):
        sets `other_card: true`; same effect (kept in the archive, left out of the app export).

"Clearer" = sharpness (variance of the Laplacian at a normalised 400px width; tools/imgquality.swift). A new image becomes primary unless it is
more than 10% less sharp than the current primary (within 10% either way the newer one wins). Build the scorer once: swiftc -O tools/imgquality.swift -o tools/imgqualitybin
"""
import datetime, json, os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import imagepaths
import refimages
from fileutil import write_if_changed, dump_page

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "imgqualitybin")
MARGIN = 1.10


def measure(files):
    """{file: (width, height, sharpness)}"""
    out = {}
    for i in range(0, len(files), 100):
        res = subprocess.run([BIN] + files[i:i + 100], capture_output=True, text=True).stdout
        for line in res.splitlines():
            p, w, h, s = line.split("\t")
            out[p] = (int(w), int(h), float(s))
    return out


def load_page(aid, page):
    f = next(f for f in paths.page_files(paths.ROOT, aid) if json.load(open(f))["page"] == page)
    return f, json.load(open(f))


def save_page(f, doc):
    write_if_changed(f, dump_page(doc))


def slot_of(doc, slot, behind=1):
    s = paths.find_slot(doc, slot, behind)
    if s is None:
        sys.exit(f"page {doc.get('page')} has no slot {slot}" + (f" with a stacked card {behind} (add it with pageedit.add_behind first)" if behind > 1 else ""))
    return s


def cmd_score():
    n = 0
    for aid in paths.album_ids():
        for f in paths.page_files(paths.ROOT, aid):
            doc = json.load(open(f))
            need = [r for s in paths.all_slots(doc) for r in imagepaths.records(s) if r.get("sharpness") is None and not r.get("print")]
            if not need:
                continue
            m = measure([os.path.join(paths.images_dir(), r["file"]) for r in need])
            for r in need:
                v = m.get(os.path.join(paths.images_dir(), r["file"]))
                if v and v[2] >= 0:
                    r["width"], r["height"], r["sharpness"] = v
                    n += 1
            save_page(f, doc)
    print(f"scored {n} images")


def _set_pointer(s, key):
    """The slot's primary reference becomes a pointer to the shared image of its print (an ordinary primary reference record of the slot goes to its archive)."""
    img_root = paths.images_dir()
    s_imgs = s.setdefault("images", [])
    for r in s_imgs:
        if r.get("print") == key:
            return
    for r in s_imgs:
        if r.get("kind") == "reference" and r.get("role", "primary") == "primary" and r.get("file"):
            n = 1 + sum(1 for x in imagepaths.records(s) if x.get("kind") == "reference" and x.get("role") == "archive")
            arch = "archive/" + r["file"].split("/", 1)[0] + "/" + os.path.basename(r["file"])[:-4] + f"_{r.get('added') or 'old'}_{n}.jpg"
            if os.path.exists(os.path.join(img_root, r["file"])):
                os.makedirs(os.path.dirname(os.path.join(img_root, arch)), exist_ok=True)
                shutil.move(os.path.join(img_root, r["file"]), os.path.join(img_root, arch))
            r["file"], r["role"] = arch, "archive"
    s_imgs.append(refimages.pointer(key))


def _add_print_reference(key, s, f, doc, src, rec):
    """A new reference image for a print (shared by every copy): the sharper one is the primary, the other goes to the print's history."""
    img_root = paths.images_dir()
    reg = refimages.load()
    cur = reg["prints"].get(key)
    today = datetime.date.today().isoformat()
    promote = cur is None or rec["sharpness"] >= (cur.get("sharpness") or 0) / MARGIN
    hist = list(cur.get("history") or []) if cur else []
    if promote:
        if cur is not None:
            arch = refimages.history_file(key, f"{cur.get('added') or 'old'}_{len(hist) + 1}")
            os.makedirs(os.path.dirname(os.path.join(img_root, arch)), exist_ok=True)
            shutil.move(os.path.join(img_root, cur["file"]), os.path.join(img_root, arch))
            hist.append({k: v for k, v in dict(cur, file=arch, role="archive").items() if k != "history"})
        dest = refimages.file_for(key)
        verdict = "PRIMARY" + (" (old image of the print archived)" if cur else "")
        entry = dict(rec, file=dest, history=hist)
    else:
        dest = refimages.history_file(key, f"{today}_{len(hist) + 1}")
        verdict = f"ARCHIVE (sharpness {rec['sharpness']:.0f} is clearly below the print's {cur['sharpness']:.0f})"
        hist.append(dict(rec, file=dest, role="archive"))
        entry = dict(cur, history=hist)
    os.makedirs(os.path.dirname(os.path.join(img_root, dest)), exist_ok=True)
    shutil.copyfile(src, os.path.join(img_root, dest))
    entry.pop("kind", None)
    reg["prints"][key] = {k: v for k, v in entry.items() if v is not None}
    refimages.save()
    _set_pointer(s, key)
    save_page(f, doc)
    return dest, verdict


def cmd_add(a):
    aid, page, slot, src = a[0], int(a[1]), int(a[2]), a[3]
    opt = {a[i]: a[i + 1] for i in range(4, len(a) - 1, 2) if a[i].startswith("--")}
    kind = opt.get("--kind", "photo")
    if os.path.abspath(src).startswith(os.path.abspath(paths.images_dir()) + os.sep):
        sys.exit("the new file must come from outside menagerie/images (it would be moved into place)")
    if not os.path.exists(src):
        sys.exit(f"no such file: {src}")
    behind = int(opt.get("--behind") or 1)
    f, doc = load_page(aid, page)
    s = slot_of(doc, slot, behind)
    today = datetime.date.today().isoformat()
    suffix = "photo" if kind == "photo" else "ref"
    stem = f"{paths.image_stem(page, slot, behind)}_{suffix}"
    img_root = paths.images_dir()
    cur = imagepaths.primary_record(s, kind)
    if cur is not None and cur.get("role", "primary") != "primary":
        cur = None  # only archived images of this kind (e.g. a hidden card's old photo): the new one becomes the primary
    w, h, sharp = measure([os.path.abspath(src)])[os.path.abspath(src)]
    rec = dict(kind=kind, source=opt.get("--source"), added=today, width=w, height=h, sharpness=sharp)
    if "--box" in opt:
        rec["box"] = [int(x) for x in opt["--box"].split(",")]
    if opt.get("--note"):
        rec["note"] = opt["--note"]
    key = refimages.key_of(dict(s, album=aid)) if kind == "reference" else None
    if key:  # a reference image belongs to the print (set + number + language), shared by every copy of it (tools/refimages.py)
        rec = {k: v for k, v in rec.items() if k != "kind"}
        dest, verdict = _add_print_reference(key, s, f, doc, os.path.abspath(src), rec)
        print(f"{dest}: {verdict}; {w}x{h} sharpness {sharp:.0f} (print {key})")
        return
    # newer wins unless it is clearly less sharp (more than 10% below) than the current primary
    promote = cur is None or sharp >= (cur.get("sharpness") or 0) / MARGIN
    n = 1 + sum(1 for r in imagepaths.records(s) if r.get("kind") == kind and r.get("role") == "archive")
    if promote:
        if cur is not None:  # the old primary goes to the archive
            old_new = f"archive/{aid}/{stem}_{cur.get('added') or 'old'}_{n}.jpg"
            os.makedirs(os.path.dirname(os.path.join(img_root, old_new)), exist_ok=True)
            shutil.move(os.path.join(img_root, cur["file"]), os.path.join(img_root, old_new))
            cur["file"], cur["role"] = old_new, "archive"
        dest = f"{aid}/{stem}.jpg"
        rec.update(file=dest, role="primary")
        verdict = "PRIMARY" + (" (old primary archived)" if cur else "")
    else:
        dest = f"archive/{aid}/{stem}_{today}_{n}.jpg"
        rec.update(file=dest, role="archive")
        verdict = f"ARCHIVE (sharpness {sharp:.0f} is clearly below the primary's {cur['sharpness']:.0f})"
    os.makedirs(os.path.dirname(os.path.join(img_root, dest)), exist_ok=True)
    shutil.copyfile(src, os.path.join(img_root, dest))
    s.setdefault("images", []).append(rec)
    save_page(f, doc)
    print(f"{dest}: {verdict}; {w}x{h} sharpness {sharp:.0f}")


def cmd_promote(a):
    aid, page, slot, name = a[0], int(a[1]), int(a[2]), a[3]
    f, doc = load_page(aid, page)
    # the record may belong to the pocket's front card or to a card stacked behind it
    s = next((x for x in paths.all_slots(doc) if x["slot"] == slot and any(r["file"] == name and r.get("role") == "archive" for r in imagepaths.records(x))), None)
    if s is None:
        sys.exit(f"{name} is not an archived image of {aid} page {page} slot {slot}")
    new = next(r for r in imagepaths.records(s) if r["file"] == name and r.get("role") == "archive")
    key = refimages.key_of(dict(s, album=aid)) if new["kind"] == "reference" else None
    if key:  # the archived image becomes the shared reference image of the print; the current one goes to the print's history
        reg = refimages.load()
        cur_e = reg["prints"].get(key)
        img_root = paths.images_dir()
        hist = list(cur_e.get("history") or []) if cur_e else []
        if cur_e:
            arch = refimages.history_file(key, f"{cur_e.get('added') or 'old'}_{len(hist) + 1}")
            os.makedirs(os.path.dirname(os.path.join(img_root, arch)), exist_ok=True)
            shutil.move(os.path.join(img_root, cur_e["file"]), os.path.join(img_root, arch))
            hist.append({k: v for k, v in dict(cur_e, file=arch, role="archive").items() if k != "history"})
        top = refimages.file_for(key)
        os.makedirs(os.path.dirname(os.path.join(img_root, top)), exist_ok=True)
        shutil.move(os.path.join(img_root, name), os.path.join(img_root, top))
        ent = {k: v for k, v in new.items() if k not in ("kind", "role", "print", "other_card", "empty_pocket")}
        ent.update(file=top, history=hist)
        reg["prints"][key] = ent
        refimages.save()
        s["images"] = [r for r in s["images"] if not (r.get("file") == name and r.get("role") == "archive")]
        _set_pointer(s, key)
        save_page(f, doc)
        print(f"{top} is now the shared reference image of {key}")
        return
    cur = imagepaths.primary_record(s, new["kind"])
    if cur is not None and cur.get("role", "primary") != "primary":
        cur = None  # only archived images of this kind so far: nothing to demote
    img_root = paths.images_dir()
    stem = paths.image_stem(page, slot, paths.stack_n(s)) + "_" + ("photo" if new["kind"] == "photo" else "ref")
    top = f"{aid}/{stem}.jpg"
    n = 1 + sum(1 for r in imagepaths.records(s) if r.get("kind") == new["kind"] and r.get("role") == "archive")
    if cur:
        arch = f"archive/{aid}/{stem}_{cur.get('added') or 'old'}_{n}.jpg"
        shutil.move(os.path.join(img_root, cur["file"]), os.path.join(img_root, arch))
        cur["file"], cur["role"] = arch, "archive"
    shutil.move(os.path.join(img_root, name), os.path.join(img_root, top))
    new["file"], new["role"] = top, "primary"
    save_page(f, doc)
    print(f"{top} is now primary")


def cmd_mark_empty(a, flag="empty_pocket", what="an empty pocket"):
    aid, page, slot, name = a[0], int(a[1]), int(a[2]), a[3]
    f, doc = load_page(aid, page)
    r = next((r for x in paths.all_slots(doc) if x["slot"] == slot for r in imagepaths.records(x) if r["file"] == name and r.get("role") == "archive"), None)
    if r is None:
        sys.exit(f"{name} is not an archived image of {aid} page {page} slot {slot}")
    r[flag] = True
    save_page(f, doc)
    print(f"{name}: marked as {what}")


if __name__ == "__main__":
    c = sys.argv[1:2]
    if c == ["score"]:
        cmd_score()
    elif c == ["add"] and len(sys.argv) >= 6:
        cmd_add(sys.argv[2:])
    elif c == ["promote"] and len(sys.argv) >= 6:
        cmd_promote(sys.argv[2:])
    elif c == ["mark-empty"] and len(sys.argv) >= 6:
        cmd_mark_empty(sys.argv[2:])
    elif c == ["mark-other"] and len(sys.argv) >= 6:
        cmd_mark_empty(sys.argv[2:], "other_card", "a different card")
    else:
        print(__doc__)
