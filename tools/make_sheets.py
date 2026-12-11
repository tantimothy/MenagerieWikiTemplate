#!/usr/bin/env python3
"""Build QA check sheets (photo | reference, 6 cards per sheet) into source/work/<album>/qa/.
Requires: swiftc tools/sheet.swift -o tools/sheetbin   (macOS; ImageMagick/PIL are NOT needed)
Usage: python3 tools/make_sheets.py albums/albumN/inventory"""
import json, glob, os, subprocess
import sys
if len(sys.argv) < 2:
    sys.exit("usage: make_sheets.py <album inventory dir>")
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import paths
import imagepaths
_INV = os.path.abspath(sys.argv[1])
_AID = os.path.basename(os.path.dirname(_INV))
_QA = os.path.join(paths.work_dir(_AID), 'qa')
os.chdir(_INV); os.makedirs(_QA, exist_ok=True)
items = []
import re
for f in paths.page_files(paths.ROOT, _AID):
    p = json.load(open(f))
    for s in sorted(p['slots'], key=lambda x: x['slot']):
        row = dict(s, album=_AID, page=p['page'])
        if s.get('slot_type') == 'card' and imagepaths.reference(row) and imagepaths.photo(row):
            pg, sl = p['page'], s['slot']
            items.append((f"p{pg} s{sl} {str(s.get('subject'))[:18]} {s.get('collector_no')} {str(s.get('finish_rarity'))[:14]}",
                          os.path.join(paths.ROOT, imagepaths.photo(row)), os.path.join(paths.ROOT, imagepaths.reference(row))))
n = 0
for i in range(0, len(items), 6):
    n += 1
    args = [os.path.join(TOOLS, 'sheetbin'), os.path.join(_QA, f'sheet_{n:02d}.jpg')]
    for t in items[i:i + 6]:
        args += list(t)
    final = args[1]; tmp = final + '.tmp.jpg'; args[1] = tmp
    subprocess.run(args, check=True)
    new = open(tmp, 'rb').read()
    if os.path.exists(final) and open(final, 'rb').read() == new:
        os.remove(tmp)
    else:
        os.replace(tmp, final)
print(len(items), 'cards ->', n, 'sheets')
