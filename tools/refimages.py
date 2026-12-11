"""Reference images are stored once per PRINT (a card of one set, number and language/region), not once per slot.

  source/reference_images.json   {"prints": {"<print key>": {file, source, width, height, sharpness, added, note, legacy, history: [...]}}}
  menagerie/images/refs/<set>/<number>-<region>.jpg   the primary reference image of the print (shared by every owned copy of it)
  menagerie/images/archive/refs/...                   older images of a print (listed in the entry's `history`)

A slot lists the shared image with a pointer record in its `images`:  {"kind": "reference", "role": "primary", "print": "<print key>"}
`imagepaths.records()` expands the pointer into a normal image record (file, source, ...), so every builder keeps asking imagepaths for paths.
Moving a card never touches its reference (only its own photos move). Different regions of the same card have different print keys and
so their own images; two copies of the same print share one image. A slot with no usable key (fan-made card, no collector number) keeps
an ordinary per-slot reference record (file in menagerie/images/<album>/p<page>_s<slot>_ref.jpg).

Print key = "<set group>|<collector number>|<language group>", for example "Black Bolt (JP)|078/086|Japanese".
"""
import json
import os
import re

import paths

_REG = None


def reg_path(root=paths.ROOT):
    return paths.ref_file("reference_images.json", root)


def load(root=paths.ROOT):
    global _REG
    if _REG is None:
        try:
            _REG = json.load(open(reg_path(root)))
        except OSError:
            _REG = {}
        _REG.setdefault("prints", {})
    return _REG


def reset():
    global _REG
    _REG = None


def save(root=paths.ROOT):
    reg = load(root)
    doc = {"_doc": "Reference images, one per print (set group | collector number | language group). See tools/refimages.py.", "prints": dict(sorted(reg["prints"].items()))}
    from fileutil import write_if_changed, dump_page
    write_if_changed(reg_path(root), json.dumps(doc, indent=1, ensure_ascii=False))
    reset()


def entry(key):
    return load()["prints"].get(key)


def _lang(c):
    v = re.sub(r"\s*\(.*$", "", c.get("language") or "Unknown").strip()
    return "English" if v.startswith("English") else v


def key_of(c):
    """Print key of a card/slot dict (needs set_group or set_name, collector_no, language), or None when it has no usable key."""
    if paths.is_fan(c):
        return None
    sg = c.get("set_group") or c.get("set_name")
    no = re.sub(r"\s+", "", str(c.get("collector_no") or ""))
    if not sg or not re.match(r"^[A-Za-z]{0,6}\d+(/[A-Za-z]{0,6}\d+)?$", no):
        return None
    return f"{sg}|{no}|{_lang(c)}"


def _slug(x):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(x)).strip("-").lower() or "x"


def file_for(key):
    """Relative file (under menagerie/images) of a print's primary reference image."""
    sg, no, lang = key.split("|")
    return f"refs/{_slug(sg)}/{_slug(no)}-{_slug(lang)}.jpg"


def history_file(key, tag):
    return f"archive/{file_for(key)[:-4]}_{tag}.jpg"


def pointer(key):
    return {"kind": "reference", "role": "primary", "print": key}


def expand(rec):
    """A pointer record as an ordinary image record (copy), or None when the registry has no such print."""
    e = entry(rec["print"])
    if not e or not e.get("file"):
        return None
    out = {k: v for k, v in e.items() if k != "history"}
    out.update(kind="reference", role=rec.get("role", "primary"), print=rec["print"])
    return out


def repoint(write=True):
    """After a card's set, number or language was corrected: point each slot at the print its data now names. If that print has no image yet, the
    slot's current image is copied to it (the old print keeps its own)."""
    import shutil
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fileutil import write_if_changed, dump_page
    reg = load()
    img_root = paths.images_dir()
    n = 0
    for aid in paths.album_ids():
        for f in paths.page_files(paths.ROOT, aid):
            doc = json.load(open(f))
            changed = False
            for s in paths.all_slots(doc):
                for r in s.get("images") or []:
                    if not r.get("print") or s.get("slot_type") != "card":
                        continue
                    new = key_of(dict(s, album=aid))
                    if new == r["print"] or not new:
                        continue
                    n += 1
                    print(f"{aid} page {doc['page']} slot {s['slot']}: {r['print']!r} -> {new!r}")
                    if write:
                        if new not in reg["prints"]:
                            old = reg["prints"][r["print"]]
                            dest = file_for(new)
                            os.makedirs(os.path.dirname(os.path.join(img_root, dest)), exist_ok=True)
                            shutil.copyfile(os.path.join(img_root, old["file"]), os.path.join(img_root, dest))
                            reg["prints"][new] = dict({k: v for k, v in old.items() if k != "history"}, file=dest, note=(old.get("note") or "") + f" (copied from print {r['print']})")
                        r["print"] = new
                        changed = True
            if changed:
                raw = open(f).read()
                write_if_changed(f, dump_page(doc))
    if write and n:
        save()
    print(f"{n} slot(s) re-pointed" if write else f"{n} slot(s) would be re-pointed")


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["repoint"]:
        repoint("--dry-run" not in sys.argv)
    else:
        print(__doc__)
