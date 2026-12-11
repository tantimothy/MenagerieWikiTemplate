"""Where a card's / album's images live, in one place.

All images the wiki and the app show are derived thumbnails in `menagerie/images/` (see tools/paths.py):
  menagerie/images/<album>/p<page>_s<slot>_photo.jpg   crop of the pocket from the owner's page photo (primary)
  menagerie/images/<album>/p<page>_s<slot>_ref.jpg     reference image of the real card (primary)
  menagerie/images/<album>/p<page>_s<slot>_b<n>_ref.jpg   a card stacked behind the front card (stack_index n >= 2; also _b<n>_photo)
  menagerie/images/<album>/cover.jpg                   album cover thumbnail
  menagerie/images/archive/<album>/...                 older / non-primary thumbnails (never shown unless a card lists them)
Every slot in source/albums/<album>/data/page_N.json carries `images`: a list of records
  {file, kind: photo|reference, role: primary|archive, source, width, height, sharpness, added, note, legacy, box}
`file` is relative to menagerie/images/. The builders only ever ask this module for paths (root-relative strings).
"""
import os

import paths
import refimages

IMAGES_REL = "menagerie/images"


def rel(file):
    """Project-root-relative path of an image record's file."""
    return f"{IMAGES_REL}/{file}"


def records(slot):
    """The slot's image records. A pointer to a shared reference image ({"print": key}, see refimages.py) comes back expanded into a normal
    record (a copy: write changes to the registry, not to it)."""
    out = []
    for r in slot.get("images") or []:
        if not isinstance(r, dict):
            continue
        if r.get("print"):
            e = refimages.expand(r)
            if e:
                out.append(e)
        elif r.get("file"):
            out.append(r)
    return out


def primary_record(slot, kind):
    rs = [r for r in records(slot) if r.get("kind") == kind]
    prim = [r for r in rs if r.get("role", "primary") == "primary"]
    return (prim or rs or [None])[0]


def _conv(c, kind):
    suffix = "photo" if kind == "photo" else "ref"
    return f"{c['album']}/{paths.image_stem(c['page'], c['slot'], paths.stack_n(c))}_{suffix}.jpg"


def _path(c, kind, root):
    r = primary_record(c, kind)
    if paths.stack_n(c) > 1:  # a hidden (stacked) card shows only its own primary images: an archived old photo is not "the photo"
        f = r["file"] if r and r.get("role", "primary") == "primary" else None
    else:
        f = r["file"] if r else (_conv(c, kind) if kind == "photo" else None)
    if not f:
        return None
    p = rel(f)
    return p if os.path.exists(os.path.join(root, p)) else None


def photo(c, root=paths.ROOT):
    """Root-relative path of the primary photo crop of a row/slot dict (needs album, page, slot), or None."""
    return _path(c, "photo", root)


def reference(c, root=paths.ROOT):
    """Root-relative path of the primary reference image, or None."""
    return _path(c, "reference", root)


def best(c, root=paths.ROOT):
    """Reference image if there is one, else the photo (what lists and grids show)."""
    return reference(c, root) or photo(c, root)


def cover(aid, root=paths.ROOT):
    p = rel(f"{aid}/cover.jpg")
    return p if os.path.exists(os.path.join(root, p)) else None


def all_files(c):
    """Every image file (primary and archive) a slot lists, as records."""
    return records(c)
