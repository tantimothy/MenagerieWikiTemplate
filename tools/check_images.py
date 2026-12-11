#!/usr/bin/env python3
"""Find reference images that may show the wrong card: writes source/image_problems.json (macOS only: uses Apple's Vision framework).

  swiftc -O tools/imgocr.swift -o tools/imgocrbin ; swiftc -O tools/imgdist.swift -o tools/imgdistbin     (once)
  python3 tools/check_images.py            read the printed collector number off every reference image (OCR) and compare it with the card's own number;
                                           compare every photo with its reference image (image feature-print distance)

The page sets/_overview/problem-images shows the result. A different number is not always an error: the reference of a Chinese or Korean card is often the Japanese or
English print, which is numbered differently. Fixed references are listed on the page from their image records (note "replaces ...").
"""
import json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fileutil import write_if_changed

OCR = os.path.join(ROOT, "tools", "imgocrbin")
DIST = os.path.join(ROOT, "tools", "imgdistbin")


def main():
    for b in (OCR, DIST):
        if not os.path.exists(b):
            sys.exit(f"build {b} first (see the docstring)")
    d = json.load(open(os.path.join(ROOT, "menagerie", "collection.json")))
    cards = [c for c in d["cards"] if not c.get("fanMade")]
    refs = [os.path.join(ROOT, "menagerie", c["refPath"]) for c in cards if c.get("refPath")]
    out = subprocess.run([OCR], input="\n".join(refs) + "\n", capture_output=True, text=True).stdout
    ocr = {l.split("\t")[0]: l.rstrip("\n").split("\t", 1)[1] if "\t" in l else "" for l in out.splitlines()}
    mismatch, unknown = [], []
    for c in cards:
        if not c.get("refPath"):
            continue
        t = ocr.get(os.path.join(ROOT, "menagerie", c["refPath"]), "")
        m = re.search(r"([A-Za-z]*)0*(\d+)", str(c.get("collectorNo") or ""))
        if not m:
            unknown.append(c["id"])
            continue
        tok = set(re.findall(r"(?<!\d)0*(\d{1,4})(?!\d)", t))
        pairs = [a + "/" + b for a, b in re.findall(r"(\d{1,4})\s*/\s*(\d{1,4})", t)]
        if m.group(2) in tok:
            continue
        (mismatch if pairs else unknown).append(dict(id=c["id"], collectorNo=c.get("collectorNo"), refNumbers=pairs[:3]) if pairs else c["id"])
    pairs_in = "".join(f"{os.path.join(ROOT, 'menagerie', c['photoPath'])}\t{os.path.join(ROOT, 'menagerie', c['refPath'])}\n" for c in cards if c.get("photoPath") and c.get("refPath") and not c.get("stackIndex"))
    res = subprocess.run([DIST], input=pairs_in, capture_output=True, text=True).stdout
    far = []
    for l in res.splitlines():
        a, b, dist = l.split("\t")
        if float(dist) >= 0.95:
            m = re.search(r"images/(album\d)/p(\d+)_s(\d+)_", a)
            if m:
                far.append(dict(id=f"{m.group(1)}:{m.group(2)}:{m.group(3)}", distance=round(float(dist), 2)))
    write_if_changed(os.path.join(ROOT, "source", "image_problems.json"), json.dumps(dict(
        _doc="Written by tools/check_images.py. numberMismatch: the printed number on the reference differs from the card's collector number; noNumber: no number could be read; photoFarFromRef: the photo looks very unlike the reference (distance >= 0.95).",
        numberMismatch=mismatch, noNumber=unknown, photoFarFromRef=sorted(far, key=lambda x: -x["distance"])), indent=1, ensure_ascii=False) + "\n")
    print(f"{len(mismatch)} number mismatches, {len(unknown)} without a readable number, {len(far)} photos far from their reference")


if __name__ == "__main__":
    main()
