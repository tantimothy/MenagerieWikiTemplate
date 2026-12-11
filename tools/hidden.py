#!/usr/bin/env python3
"""Hidden details on card artwork (for example Saya Tsuruta's hidden Poké Balls): spoilers the wiki and the app keep folded.

source/hidden_details.json holds one entry per print (key of source/reference_images.json): title, text, box (the object itself, as fractions
of the reference scan), found; optionally image (a sharper scan of the same artwork under source/, which box then refers to) and
inset (true: add an enlarged copy of the square lower on the card). This module draws a copy with a square around it of the reference scan into menagerie/images/hidden/ and tells the builders
what to show. To record a newly found detail, add its entry there and rebuild; do not write the location into the card's notes.

  python3 tools/hidden.py            draw / refresh every marked image
"""
import io
import json
import os

import paths
import refimages
from fileutil import write_if_changed

_CACHE = {}


def _entries(root):
    try:
        return json.load(open(paths.ref_file("hidden_details.json", root))).get("prints") or {}
    except OSError:
        return {}


def _draw(src, bounds, inset=False):
    """The reference scan with a red square (white edge) around the detail, with room to spare so its outline stays visible."""
    from PIL import Image, ImageDraw, ImageFilter
    rgba = Image.open(src).convert("RGBA")  # some scans have transparent corners: white, not black
    im = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")
    k = 3  # draw large and shrink: smooth edges
    big = im.resize((im.width * k, im.height * k), Image.LANCZOS)
    d = ImageDraw.Draw(big)
    l, t, r, b = bounds[0] * big.width, bounds[1] * big.height, bounds[2] * big.width, bounds[3] * big.height
    u = big.width / 509 / 3  # one third of a pixel of a 509-wide scan
    size = max(r - l, b - t)
    half = size / 2 + max(24 * u, size * 0.2)  # clear space between the object and the inner edge of the line
    cx, cy = (l + r) / 2, (t + b) / 2
    red, white = 9 * u, 4 * u
    outer = half + red + 2 * white
    d.rectangle([cx - outer, cy - outer, cx + outer, cy + outer], outline="white", width=round(red + 2 * white))
    inner = outer - white
    d.rectangle([cx - inner, cy - inner, cx + inner, cy + inner], outline=(228, 0, 40), width=round(red))
    if inset:  # an enlarged copy of what is inside the square, over the card's text area (low, so it never covers the artwork)
        side = round(big.width * 0.42)
        src_box = tuple(round(v / k) for v in (cx - half, cy - half, cx + half, cy + half))  # from the original pixels, not the enlarged ones
        zoom = im.crop(src_box).resize((side, side), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=3 * k, percent=90, threshold=2))
        x, y = (big.width - side) // 2, round(big.height * 0.535)
        big.paste(zoom, (x, y))
        for grow, colour, width in ((red + white, "white", red + white), (red, (228, 0, 40), red)):
            d.rectangle([x - grow, y - grow, x + side + grow, y + side + grow], outline=colour, width=round(width))
    buf = io.BytesIO()
    big.resize(im.size, Image.LANCZOS).save(buf, "JPEG", quality=90)
    return buf.getvalue()


def for_slot(slot, root=None):
    """{title, text, path} for a card with a hidden detail, else None. `path` is relative to menagerie/ (as in collection.json);
    the marked image is drawn on the way."""
    root = root or paths.ROOT
    key = next((r.get("print") for r in slot.get("images") or [] if isinstance(r, dict) and r.get("print") in _entries(root)), None)
    if not key:
        return None
    if (root, key) not in _CACHE:
        e = _entries(root)[key]
        ref = (json.load(open(paths.ref_file("reference_images.json", root)))["prints"].get(key) or {}).get("file")
        own = e.get("image")  # optional: a sharper scan of the same artwork to draw on, relative to source/
        src = paths.ref_file(own, root) if own else os.path.join(root, "menagerie", "images", ref or "")
        if not ref or not os.path.exists(src):
            return None
        path = "images/hidden/" + ref.split("/", 1)[1]
        write_if_changed(os.path.join(root, "menagerie", path), _draw(src, e["box"], bool(e.get("inset"))))
        _CACHE[(root, key)] = dict(title=e["title"], text=e["text"], path=path)
    return _CACHE[(root, key)]


def main():
    prints = _entries(paths.ROOT)
    n = sum(1 for k in prints if for_slot({"images": [{"print": k}]}))
    print(f"{n} of {len(prints)} hidden details drawn")


if __name__ == "__main__":
    main()
