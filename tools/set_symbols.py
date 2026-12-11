#!/usr/bin/env python3
"""Fetch the set symbol of every set in the collection from TCGdex into sets/symbols/ (shown on card displays and set pages).

  python3 tools/set_symbols.py sync [--refresh] [--dry-run]    resolve each set, download missing symbols, record the set in sets_info.json
  python3 tools/set_symbols.py list                              show the set -> TCGdex set mapping and which symbols are on disk

Reads : source/albums/*/data/page_N.json (set_group, set_code, tcgdex_id), source/sets_info.json (`symbol` per set)
Writes: sets/symbols/<slug>.png   (slug = the set page's file name), and a `symbol` field in source/sets_info.json, one of
          "ptcg:<id>"           pokemontcg.io set id (English sets: api.pokemontcg.io/v2/sets, matched by set name)
          "limitless:jp:<code>" limitlesstcg.com Japanese set symbol (s3.limitlesstcg.com/sets/jp/<code>.png), matched by set code
          "tcgdex:<lang>:<id>"  TCGdex set (only a few recent sets have a symbol there)
          "url:<https://...>"   any PNG you point it at (use this for Japanese-only sets, no automatic source has them)
          "none"                no symbol for this set, do not look again
A `symbol` already in sets_info.json wins (edit it by hand to correct a match). Otherwise English-named sets are matched to pokemontcg.io by name,
then the most common TCGdex set id among the set's cards is tried. Sets from Chinese / Korean / Thai / Traditional-Chinese releases are never
matched automatically (their symbol is not the Japanese or English one). Japanese sets are matched by set code against limitlesstcg.com;
older ones it does not have stay without a symbol unless given a `url:`.
Needs network access; stdlib only.
"""
import glob, json, os, re, sys, urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import marks
from fileutil import write_if_changed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INFO = paths.ref_file("sets_info.json", ROOT)
API = "https://api.tcgdex.net/v2/"
NOT_AUTO = re.compile(r"\((CN|KR|TC|TH)\)$")


def get(url, binary=False):
    try:
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "pokemon-tcg-inventory"}), timeout=30).read()
        return data if binary else json.loads(data)
    except Exception:
        return None


def groups():
    """set_group -> {"ids": Counter of (lang, set id), "codes": set of set_code strings, "n": cards}"""
    out = defaultdict(lambda: {"ids": Counter(), "codes": set(), "n": 0})
    for f in paths.page_files(ROOT):
        if not re.search(r"page_\d+\.json$", f):
            continue
        for s in paths.all_slots(json.load(open(f))):
            if s.get("slot_type") != "card":
                continue
            g = out[s.get("set_group") or s.get("set_name") or "Unknown set"]
            g["n"] += 1
            if s.get("set_code"):
                g["codes"].add(str(s["set_code"]).split()[0])
            t = s.get("tcgdex_id")
            if t:
                lang = "ja" if s.get("language") == "Japanese" else "en"
                if ":" in t:
                    lang, t = t.split(":", 1)
                m = re.fullmatch(r"([A-Za-z0-9.]+)-[^-\s]+", t)
                if m:
                    g["ids"][(lang, m.group(1))] += 1
    return out


def ptcg_sets():
    """pokemontcg.io sets: {lower-case name: (id, symbol url)}"""
    d = (get("https://api.pokemontcg.io/v2/sets?select=id,name,images") or {}).get("data") or []
    return {x["name"].lower(): (x["id"], (x.get("images") or {}).get("symbol")) for x in d}


def limitless_codes():
    """limitlesstcg.com Japanese set codes: {lower-case code: exact code}"""
    req = urllib.request.Request("https://limitlesstcg.com/cards/jp", headers={"User-Agent": "Mozilla/5.0"})
    try:
        html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    except Exception:
        return {}
    return {c.lower(): c for c in re.findall(r'sets/jp/([A-Za-z0-9+._-]+)\.png', html)}


def set_lists():
    return {lang: {x["id"].lower(): x["id"] for x in (get(API + lang + "/sets") or [])} for lang in ("ja", "en")}


def resolve(name, g, lists, ptcg, lim):
    if NOT_AUTO.search(name) or name == "Unofficial / fan-made":
        return None
    prefer = "ja" if name.endswith("(JP)") else "en"
    if prefer == "en" and name.lower() in ptcg:
        return "ptcg:" + ptcg[name.lower()][0]
    if prefer == "ja":
        cands = [sid for (lang, sid), _ in g["ids"].most_common() if lang == "ja"] + sorted(g["codes"])
        for c in cands:
            if c.lower() in lim:
                return "limitless:jp:" + lim[c.lower()]
    if g["ids"]:
        (lang, sid), _ = sorted(g["ids"].items(), key=lambda kv: (-kv[1], kv[0][0] != prefer))[0]
        return f"{lang}:{sid}"
    for lang in (prefer, "ja" if prefer == "en" else "en"):
        for code in sorted(g["codes"]):
            if code.lower() in lists[lang]:
                return f"tcgdex:{lang}:{lists[lang][code.lower()]}"
    return None


def symbol_url(ref, ptcg):
    """The PNG url for a symbol reference, or None."""
    kind, _, rest = ref.partition(":")
    if kind == "url":
        return rest
    if kind == "limitless":
        return f"https://s3.limitlesstcg.com/sets/jp/{rest.split(':', 1)[1]}.png"
    if kind == "ptcg":
        return next((u for i, u in ptcg.values() if i == rest), None)
    if kind == "tcgdex":
        lang, sid = rest.split(":", 1)
        u = (get(f"{API}{lang}/sets/{sid}") or {}).get("symbol")
        return u + ".png" if u else None
    return None


def sync(refresh=False, dry=False):
    info = json.load(open(INFO))
    lists, ptcg, lim = set_lists(), ptcg_sets(), limitless_codes()
    os.makedirs(os.path.join(ROOT, marks.SYM_DIR), exist_ok=True)
    got = miss = 0
    for name, g in sorted(groups().items()):
        entry = info.setdefault(name, {})
        ref = entry.get("symbol")
        if ref == "none":
            continue
        if not ref:
            ref = resolve(name, g, lists, ptcg, lim)
            if not ref:
                miss += 1
                print(f"no match: {name}")
                continue
        dest = os.path.join(ROOT, marks.SYM_DIR, marks.slug(name) + ".png")
        if os.path.exists(dest) and not refresh:
            entry["symbol"] = ref
            continue
        if ref.count(":") == 1 and ref.split(":")[0] in ("ja", "en", "ko"):  # old format "<lang>:<id>"
            ref = "tcgdex:" + ref
        url = symbol_url(ref, ptcg)
        data = get(url, binary=True) if url else None
        if not data:
            miss += 1
            print(f"no symbol on TCGdex: {name} ({ref})")
            if not entry.get("symbol"):
                entry.pop("symbol", None)
            continue
        entry["symbol"] = ref
        if not dry:
            with open(dest, "wb") as fh:  # lint: allow-write
                fh.write(data)
        got += 1
    for k in [k for k, v in info.items() if not v]:  # a set seen only here without any info: do not create empty entries
        del info[k]
    if not dry:
        write_if_changed(INFO, json.dumps(info, indent=1, ensure_ascii=False) + "\n")
    print(f"{got} symbols downloaded, {miss} sets without a symbol; {len(glob.glob(os.path.join(ROOT, marks.SYM_DIR, '*.png')))} on disk")


def list_():
    info = json.load(open(INFO))
    for name, g in sorted(groups().items()):
        ref = (info.get(name) or {}).get("symbol")
        have = os.path.exists(os.path.join(ROOT, marks.SYM_DIR, marks.slug(name) + ".png"))
        print(f"{'ok ' if have else '-- '} {name}: {ref or '(none)'}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["sync"]:
        sync("--refresh" in a, "--dry-run" in a)
    elif a[:1] == ["list"]:
        list_()
    else:
        print(__doc__)
