#!/usr/bin/env python3
"""Cut the pockets of a converted page photo into 700px crops (first pass for a human/agent to verify and refine).

  python3 tools/crop_pockets.py <album id> <page> --out <dir> [--box SLOT:x0,y0,x1,y1 ...]

Reads source/work/<album>/converted/p<photo>.jpg for the page (photo number from the page file) and its grid (rows x cols).
Default boxes: the photo split into an even grid with a 3% margin; override a slot with --box SLOT:x0,y0,x1,y1 (FRACTIONS 0-1 of the
image width/height, y measured from the top). Writes <dir>/p<page>_s<slot>.jpg. (sips: crop offsets are Y before X; use 1, not 0.)
Check the crops by eye (tools/sheetbin or a viewer) before registering them with tools/thumbs.py add.
"""
import json, os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths


def main():
    a = sys.argv[1:]
    if len(a) < 2 or "--out" not in a:
        print(__doc__); return
    aid, page = a[0], int(a[1])
    out = a[a.index("--out") + 1]
    boxes = {}
    for i, x in enumerate(a):
        if x == "--box":
            s, c = a[i + 1].split(":")
            boxes[int(s)] = [float(v) for v in c.split(",")]
    f = next(x for x in paths.page_files(paths.ROOT, aid) if json.load(open(x))["page"] == page)
    d = json.load(open(f))
    g = d.get("grid") or {"rows": 3, "cols": 3}
    src = os.path.join(paths.work_dir(aid), "converted", f"p{d['photo']}.jpg")
    w = int(subprocess.run(["sips", "-g", "pixelWidth", src], capture_output=True, text=True).stdout.split(":")[-1])
    h = int(subprocess.run(["sips", "-g", "pixelHeight", src], capture_output=True, text=True).stdout.split(":")[-1])
    os.makedirs(out, exist_ok=True)
    m = 0.03
    for s in range(1, g["rows"] * g["cols"] + 1):
        r, c = (s - 1) // g["cols"], (s - 1) % g["cols"]
        b = boxes.get(s) or [m + c * (1 - 2 * m) / g["cols"], m + r * (1 - 2 * m) / g["rows"], m + (c + 1) * (1 - 2 * m) / g["cols"], m + (r + 1) * (1 - 2 * m) / g["rows"]]
        x0, y0, x1, y1 = int(b[0] * w), int(b[1] * h), int(b[2] * w), int(b[3] * h)
        tmp = os.path.join(out, f"_t{s}.jpg")
        subprocess.run(["sips", "--cropOffset", str(max(1, y0)), str(max(1, x0)), "--cropToHeightWidth", str(y1 - y0), str(x1 - x0), src, "--out", tmp], capture_output=True)
        subprocess.run(["sips", "-Z", "700", "-s", "format", "jpeg", tmp, "--out", os.path.join(out, f"p{page}_s{s}.jpg")], capture_output=True)
        os.remove(tmp)
    print(f"{aid} page {page}: {g['rows']}x{g['cols']} crops in {out}")


if __name__ == "__main__":
    main()
