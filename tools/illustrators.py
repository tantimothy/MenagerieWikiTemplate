#!/usr/bin/env python3
"""Illustrator name registry: illustrators.json (project root) maps each illustrator's English/Latin name, as it appears on the
cards, to the native-script name when one is known.

  python3 tools/illustrators.py sync        # add every illustrator found in the inventory to the registry (native = null)
  python3 tools/illustrators.py list-todo <out.json>   # entries with native == null and not marked "latin_only" (for research)
  python3 tools/illustrators.py apply <results.json>   # merge researched entries

Rules (owner's instruction): the native-script name is shown next to the English one when a source establishes it; if only the
English name is known there is nothing to show. (An optional stricter gate, GATE = True, would show it only for illustrators of
whom the collection holds the same card in English and another language; the owner turned that off.) Entries:
  {"Yuka Morii": {"native": "森井 ゆか", "native_lang": "ja", "source": "url or site", "latin_only": false}}
`latin_only: true` = researched, the artist is credited only in Latin script (e.g. studios, handles like "sowsow"): stays null.
Optional gallery (photos about the artist, e.g. an exhibition): "gallery": {"title": "...", "credit": "...", "photos": [{"file": "exhibit-01.jpg", "caption": "..."}]}.
The photo files live in source/illustrator_gallery/<slug>/ (slug = ILL.slug(name)); gallery_items() resizes them to menagerie/images/gallery/<slug>/
(long edge 1200 px, JPEG) and returns [{path, caption}] for the pages and the app export. Missing files are skipped (lint reports them).
Cards keep only the English name (`illustrator`); the registry is looked up at build time, so a name is stored once.
"""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed

REG = paths.ref_file("illustrators.json", ROOT)


def load():
    try:
        return json.load(open(REG))
    except (OSError, ValueError):
        return {}


def gallery_items(name, entry, root=ROOT, make=True):
    """[{path, caption, file}] for an illustrator's gallery photos that exist; path is relative to menagerie/ (images/gallery/<slug>/<file>.jpg)."""
    import subprocess
    out = []
    g = (entry or {}).get("gallery")
    if not isinstance(g, dict):
        return out
    sl = slug(name)
    for ph in g.get("photos") or []:
        f = ph.get("file") if isinstance(ph, dict) else None
        src = os.path.join(root, "source", "illustrator_gallery", sl, f or "")
        if not f or not os.path.isfile(src):
            continue
        rel = "images/gallery/%s/%s.jpg" % (sl, os.path.splitext(f)[0])
        dst = os.path.join(root, "menagerie", rel)
        if make and (not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src)):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            dim = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", src], capture_output=True, text=True).stdout
            big = max([int(x) for x in re.findall(r"pixel(?:Width|Height): (\d+)", dim)] or [0]) > 1200   # never enlarge
            subprocess.run(["sips"] + (["-Z", "1200"] if big else []) + ["-s", "format", "jpeg", "-s", "formatOptions", "70", src, "--out", dst], capture_output=True)
        if os.path.exists(dst):
            out.append(dict(path=rel, caption=str(ph.get("caption") or ""), file=f))
    return out


def inventory_names():
    c = {}
    for f in sorted(paths.page_files(ROOT)):
        if re.search(r"page_\d+\.json$", f):
            for s in paths.all_slots(json.load(open(f))):
                if s.get("slot_type") == "card" and isinstance(s.get("illustrator"), str):
                    c[s["illustrator"]] = c.get(s["illustrator"], 0) + 1
    return c


GATE = False       # owner dropped the multi-language-copy condition: show the native name whenever a source states it (True = only for illustrators we hold the same card for in English + another language)
_QUAL = None


def qualified():
    """Illustrators with at least one card (same English card name by the same illustrator) owned in English AND in another
    language edition: only for those is the native-script name shown next to the English one."""
    global _QUAL
    if _QUAL is None:
        seen = {}
        for f in sorted(paths.page_files(ROOT)):
            if not re.search(r"page_\d+\.json$", f):
                continue
            for s in paths.all_slots(json.load(open(f))):
                if s.get("slot_type") == "card" and s.get("illustrator") and not s.get("fan_made"):
                    en = re.sub(r"\s*[(#\[].*$", "", str(s.get("subject") or "")).strip().lower()
                    lang = "English" if str(s.get("language") or "").startswith("English") else str(s.get("language") or "other")
                    seen.setdefault((s["illustrator"], en), set()).add(lang)
        _QUAL = {ill for (ill, en), langs in seen.items() if "English" in langs and len(langs) > 1}
    return _QUAL


def slug(name):
    """File-name slug of an illustrator ("Yuka Morii" -> "yuka-morii"); non-Latin characters are dropped."""
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:60] or "illustrator"


def native_of(reg, name):
    e = reg.get(name) or {}
    n = e.get("native") or None
    if n and GATE and name not in qualified():
        return None
    return n


def display(reg, name):
    """'English (native)' when a native-script name is known, else just the English name."""
    n = native_of(reg, name)
    return f"{name} ({n})" if n else str(name)


def links(reg, name):
    """External pages for an illustrator: [(label, url)]. PkmnCards only when verified to exist; Bulbapedia's own page only when a
    research source recorded one (otherwise its search page, which always works)."""
    import urllib.parse
    e = reg.get(name) or {}
    out = []
    if "bulbapedia" in str(e.get("source") or "").lower():
        out.append(("Bulbapedia", "https://bulbapedia.bulbagarden.net/wiki/" + urllib.parse.quote(name.replace(" ", "_"), safe="_'()")))
    else:
        out.append(("Bulbapedia search", "https://bulbapedia.bulbagarden.net/w/index.php?search=" + urllib.parse.quote(name)))
    if e.get("pkmncards"):
        out.append(("PkmnCards", e["pkmncards"]))
    else:
        out.append(("PkmnCards search", "https://pkmncards.com/?s=" + urllib.parse.quote(name)))
    return out


def verify_links():
    """Check which illustrators have a PkmnCards artist page (HTTP 200) and store it in the registry (`pkmncards`)."""
    import urllib.request, urllib.error
    from concurrent.futures import ThreadPoolExecutor
    reg = load()

    def check(name):
        url = f"https://pkmncards.com/artist/{slug(name)}/"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return name, (r.geturl() if r.status == 200 else None)
        except urllib.error.HTTPError as ex:
            return name, None if ex.code == 404 else "?"
        except Exception:
            return name, "?"
    ok = bad = unknown = 0
    with ThreadPoolExecutor(4) as ex:
        for name, url in ex.map(check, sorted(reg)):
            if url == "?":
                unknown += 1
                continue
            reg[name]["pkmncards"] = url
            ok += 1 if url else 0
            bad += 0 if url else 1
    save(reg)
    print(f"PkmnCards: {ok} artist pages found, {bad} not found, {unknown} could not be checked")


def save(reg):
    write_if_changed(REG, json.dumps(dict(sorted(reg.items(), key=lambda kv: kv[0].lower())), ensure_ascii=False, indent=1))


def sync():
    reg = load()
    added = 0
    for n in inventory_names():
        if n not in reg:
            reg[n] = {"native": None, "native_lang": None, "source": None, "latin_only": False}
            added += 1
    save(reg)
    print(f"{len(reg)} illustrators in registry ({added} added); {sum(1 for e in reg.values() if e.get('native'))} with a native name")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["sync"]:
        sync()
    elif a[:1] == ["verify-links"]:
        verify_links()
    elif a[:1] == ["list-todo"] and len(a) == 2:
        reg = load(); counts = inventory_names()
        todo = [{"name": n, "cards": counts.get(n, 0)} for n, e in sorted(reg.items()) if not e.get("native") and not e.get("latin_only")]
        write_if_changed(a[1], json.dumps(todo, ensure_ascii=False, indent=1)); print(len(todo), "to research")
    elif a[:1] == ["apply"] and len(a) >= 2:
        reg = load(); n = 0
        for p in a[1:]:
            for r in json.load(open(p)):
                if r.get("name") in reg:
                    reg[r["name"]].update({k: r.get(k) for k in ("native", "native_lang", "source", "latin_only") if k in r}); n += 1
        save(reg); print(f"applied {n} entries")
    else:
        print(__doc__)
