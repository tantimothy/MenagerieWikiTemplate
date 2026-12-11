#!/usr/bin/env python3
"""Reference images of the matching slots of the paired sets (source/set_counterparts.json).

  python3 tools/pair_images.py            fetch every missing image (TCGdex card scans), write menagerie/images/pairs/<set-slug>-<NNN>.jpg
                                          (420 px long edge, JPEG) and record where each came from in source/pair_images.json
  python3 tools/pair_images.py --check    list the slots that still have no image (no network)

One image per (set, collector number): the print at the matching slot, whether or not the collection owns it.
Never overwrites an existing file. `image_for(set_name, number)` returns the path relative to menagerie/ (images/pairs/...) or None;
the builders (export_app.py, build_sets.py) use it, the app reads it from `pairCards[].slotImagesA/B`.
"""
import json, os, subprocess, sys, tempfile, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sets
from fileutil import write_if_changed

DIR = os.path.join(ROOT, "menagerie", "images", "pairs")
LOG = os.path.join(ROOT, "source", "pair_images.json")
# set name -> (TCGdex language, TCGdex set id)
TCGDEX = {
    "Black Bolt (JP)": ("ja", "SV11B"), "White Flare (JP)": ("ja", "SV11W"),
    "Scarlet ex (JP)": ("ja", "SV1S"), "Violet ex (JP)": ("ja", "SV1V"),
    "Ancient Roar (JP)": ("ja", "SV4K"), "Future Flash (JP)": ("ja", "SV4M"),
    "Wild Force (JP)": ("ja", "SV5K"), "Cyber Judge (JP)": ("ja", "SV5M"),
    "Mega Brave (JP)": ("ja", "M1L"), "Mega Symphonia (JP)": ("ja", "M1S"),
    "Sword (JP)": ("ja", "S1W"), "Shield (JP)": ("ja", "S1H"),
    "Ultra Sun (JP)": ("ja", "SM5S"), "Ultra Moon (JP)": ("ja", "SM5M"),
    "Black Collection (JP)": ("ja", "BW1B"), "White Collection (JP)": ("ja", "BW1W"),
    "Freeze Bolt (JP)": ("ja", "BW6H"), "Cold Flare (JP)": ("ja", "BW6L"),
    "Blue Shock (JP)": ("ja", "XY8A"), "Red Flash (JP)": ("ja", "XY8B"),
    "Space Juggler (JP)": ("ja", "S10P"), "Time Gazer (JP)": ("ja", "S10D"),
    "Black Bolt": ("en", "sv10.5b"), "White Flare": ("en", "sv10.5w"),
}


def rel(set_name, number):
    return "images/pairs/%s-%03d.jpg" % (build_sets.safe(set_name), int(number))


def image_for(set_name, number, root=ROOT):
    r = rel(set_name, number)
    return r if os.path.exists(os.path.join(root, "menagerie", r)) else None


def wanted():
    d = json.load(open(os.path.join(ROOT, "source", "set_counterparts.json")))["pairs"]
    out = []
    for a, b, _conf, slots in d:
        for n, *_ in slots:
            for s in (a, b):
                if (s, int(n)) not in out:
                    out.append((s, int(n)))
    return out


# Scrydex answers 200 with this card-back placeholder for a card it does not have, so a 200 alone proves nothing
PLACEHOLDER_MD5 = "14bc00fbe48a20c4e018cc54b4d53b5b"
SCRYDEX_IDS = {"BW1B": ["bw1b", "bw1"], "BW1W": ["bw1w", "bw1"], "BW6H": ["bw6h", "bw6"], "BW6L": ["bw6l", "bw6"], "XY8A": ["xy8a", "xy8"], "XY8B": ["xy8b", "xy8"]}


def scrydex(set_name, number):
    import hashlib
    lang, sid = TCGDEX[set_name]
    if lang != "ja":
        return None, None
    for code in SCRYDEX_IDS.get(sid, [sid.lower()]):
        for num in (str(number), "%03d" % number):
            url = "https://images.scrydex.com/pokemon/%s_ja-%s/large" % (code, num)
            try:
                data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
            except Exception:  # noqa: BLE001
                continue
            if hashlib.md5(data).hexdigest() != PLACEHOLDER_MD5 and len(data) > 20000:
                return data, url
    return None, None


def fetch(set_name, number):
    try:
        data, url = fetch_tcgdex(set_name, number)
        if data:
            return data, url
    except Exception:  # noqa: BLE001
        pass
    return scrydex(set_name, number)


def fetch_tcgdex(set_name, number):
    lang, sid = TCGDEX[set_name]
    api = "https://api.tcgdex.net/v2/%s/sets/%s/%03d" % (lang, sid, number)
    req = urllib.request.Request(api, headers={"User-Agent": "Mozilla/5.0"})
    base = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8")).get("image")
    if not base:
        return None, api
    url = base + "/high.png"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=60).read(), url


def main():
    check = "--check" in sys.argv
    log = json.load(open(LOG)) if os.path.exists(LOG) else {}
    os.makedirs(DIR, exist_ok=True)
    missing = 0
    for s, n in wanted():
        r = rel(s, n)
        dst = os.path.join(ROOT, "menagerie", r)
        if os.path.exists(dst):
            continue
        if check:
            print("missing", s, n)
            missing += 1
            continue
        try:
            data, url = fetch(s, n)
        except Exception as e:  # noqa: BLE001
            print("FAILED", s, n, e)
            missing += 1
            continue
        if not data:
            print("NO IMAGE", s, n)
            missing += 1
            continue
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as t:
            t.write(data)
        subprocess.run(["sips", "-Z", "420", "-s", "format", "jpeg", "-s", "formatOptions", "75", t.name, "--out", dst], capture_output=True)
        os.unlink(t.name)
        if os.path.exists(dst):
            log[r] = dict(set=s, number=n, source=("Scrydex" if "scrydex" in url else "TCGdex") + " %s %s #%03d" % (TCGDEX[s][0], TCGDEX[s][1], n), url=url)
            print("ok", r)
    write_if_changed(LOG, json.dumps(log, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    print("%d slots still without an image" % missing)


if __name__ == "__main__":
    main()
