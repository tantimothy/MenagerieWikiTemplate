#!/usr/bin/env python3
"""Fetch species category (genus), height and weight for every Pokemon in the collection from PokeAPI.

Writes source/pokemon_species.json:  {"0039": {"genus": {"en": "Balloon Pokémon", "ja": "...", ...},
  "height_m": 0.5, "weight_kg": 5.5, "forms": {"galar": {"height_m": .., "weight_kg": ..}}}}
Category names are species-level in PokeAPI; form-specific categories (Galarian Ponyta) go in
source/pokemon_species_overrides.json (checked against card images). Run once; re-run to refresh.
"""
import glob, json, os, re, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = {"en", "ja", "ja-Hrkt", "ko", "zh-Hans", "zh-Hant", "fr", "de", "es", "it"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "pokemon-tcg-wiki-species/1.0"})
    err = None
    for i in range(6):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:
            err = e
            time.sleep(1 + 2 * i)
    raise SystemExit("failed: %s (%s)" % (url, err))


def dexes():
    out = set()
    for f in glob.glob(os.path.join(ROOT, "source/albums/album*/data/page_*.json")):
        for s in json.load(open(f)).get("slots", []):
            for c in [s] + s.get("behind_cards", []):
                if c.get("slot_type") == "card":
                    m = re.search(r"#(\d{1,4})", c.get("subject", ""))
                    if m:
                        out.add(m.group(1).zfill(4))
    return sorted(out)


def one(d):
    sp = get(f"https://pokeapi.co/api/v2/pokemon-species/{int(d)}")
    genus = {g["language"]["name"]: g["genus"] for g in sp["genera"] if g["language"]["name"] in KEEP}
    rec = {"genus": genus, "forms": {}}
    for v in sp["varieties"]:
        p = get(v["pokemon"]["url"])
        h, w = p["height"] / 10, p["weight"] / 10
        if v["is_default"]:
            rec["height_m"], rec["weight_kg"] = h, w
        else:
            rec["forms"][p["name"][len(sp["name"]) + 1:]] = {"height_m": h, "weight_kg": w}
    return d, rec


CSV = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/pokemon_species_names.csv"
LANG_ID = {"1": "ja", "3": "ko", "4": "zh-Hant", "9": "en", "12": "zh-Hans", "5": "fr", "6": "de"}


def overlay_csv(res):
    """PokeAPI's CSV dump is more complete than its JSON for category names (Japanese kana, Chinese)."""
    import csv, io
    req = urllib.request.Request(CSV, headers={"User-Agent": "pokemon-tcg-wiki-species/1.0"})
    rows = csv.reader(io.StringIO(urllib.request.urlopen(req, timeout=60).read().decode("utf-8")))
    next(rows)
    for sid, lid, _name, genus in rows:
        d = sid.zfill(4)
        if d in res and genus and lid in LANG_ID:
            res[d]["genus"][LANG_ID[lid]] = genus
    for r in res.values():
        r["genus"].pop("ja-Hrkt", None)


if __name__ == "__main__":
    ds = dexes()
    with ThreadPoolExecutor(4) as ex:
        res = dict(ex.map(one, ds))
    overlay_csv(res)
    out = os.path.join(ROOT, "source/pokemon_species.json")
    from fileutil import write_if_changed
    write_if_changed(out, json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print(len(res), "species ->", out)
