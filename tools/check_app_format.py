#!/usr/bin/env python3
"""Check menagerie/collection.json against the input contract of the Pocket Menagerie app (APP-FORMAT.md).

  python3 tools/check_app_format.py [path/to/collection.json]      exit 1 on any violation

The app decodes with strict Swift types: a missing required key or a wrong JSON type in a strictly-typed field makes the
WHOLE collection fail to load. This script mirrors those rules; run it after any change to tools/export_app.py or the
generated data (lint_data.py --check-builds does too). Stdlib only.

Stacked cards (several cards in one pocket): a hidden card has the id '<album>:<page>:<slot>#<n>' and stackIndex n (int >= 2), the front
card of that pocket must exist in slots[]/cards[], and the id must be listed in its page's `stacks` ([{slot, cardIds}], slot within the page's
pockets, cardIds front to back, all existing). slots[] itself holds only front cards. `python3 tools/selftest_stacks.py` exercises these
rules (and the stacked-card tools) on a temp copy.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, I, N, B, A, O = "string", "int", "number", "bool", "array", "object"

# strict fields: type if present (null / absent is fine unless in REQUIRED)
ROOT_T = {"format": S, "generated": S, "albums": A, "cards": A, "sets": O, "lines": A, "illustrators": O, "decks": A, "glossary": O, "generationNotes": O, "regionalFormNotes": O, "legality": O, "labels": O, "seriesInfo": O, "connectingArt": A, "pokemonGroups": A}
ALBUM_T = {"id": S, "title": S, "subtitle": S, "cover": S, "coverPath": S, "pages": A}
PAGE_T = {"page": I, "theme": S, "notes": S, "slots": A, "stacks": A}
CARD_T = {"id": S, "album": S, "page": I, "slot": I, "name": S, "plainName": S, "subject": S, "printedName": S, "language": S, "languageGroup": S,
          "collectorNo": S, "setCode": S, "setName": S, "setGroup": S, "series": S, "year": I, "releaseDate": S, "pack": S, "finishText": S,
          "shortFinish": S, "rarity": S, "finish": S, "mechanics": A, "type": S, "hp": I, "stage": S, "retreat": I, "maxDamage": S, "attacks": S,
          "illustrator": S, "illustratorNative": S, "regulationMark": S, "legalStandard": B, "legalExpanded": B, "price": N, "high": N,
          "priceSource": S, "priceNotes": S, "confidence": S, "unclearReason": S, "notes": S, "resolutionNotes": S, "referenceNote": S,
          "fanMade": B, "tcgdexId": S, "photo": S, "ref": S, "photoPath": S, "refPath": S, "line": S, "dex": I, "generation": I, "fan": O, "translation": O, "stackIndex": I}
REQ = {"root": ["albums", "cards"], "album": ["id", "title", "pages"], "page": ["page", "slots"], "card": ["id", "album", "page", "slot", "name"]}


def kind(v):
    if isinstance(v, bool):
        return B
    if isinstance(v, int):
        return I
    if isinstance(v, float):
        return N
    return {str: S, list: A, dict: O}.get(type(v), "null")


def ok(v, t):
    k = kind(v)
    return k == t or (t == N and k == I)


def check_obj(o, table, req, where, out):
    if not isinstance(o, dict):
        out.append(f"{where}: must be an object")
        return False
    for k in req:
        if o.get(k) is None:
            out.append(f"{where}: required key '{k}' missing or null")
    for k, t in table.items():
        v = o.get(k)
        if v is not None and not ok(v, t):
            out.append(f"{where}: '{k}' must be {t}, found {kind(v)} ({str(v)[:40]!r})")
    return True


def rel_path(p, where, out):
    if not isinstance(p, str) or not p or p.startswith("/") or ".." in p.split("/") or "\\" in p:
        out.append(f"{where}: image path must be a relative forward-slash path without '..': {p!r}")


def check(doc, folder=None):
    out = []
    if not check_obj(doc, ROOT_T, REQ["root"], "root", out):
        return out
    f = doc.get("format")
    if f is not None and not str(f).startswith(("menagerie/", "pokebinder/")):
        out.append(f"root: format must start with 'menagerie/' (found {f!r})")
    ids = {}
    for i, c in enumerate(doc.get("cards") or []):
        w = f"cards[{i}]"
        if check_obj(c, CARD_T, REQ["card"], w, out):
            for k in ("photoPath", "refPath"):
                if c.get(k):
                    rel_path(c[k], f"{w}.{k}", out)
            for j, e in enumerate(c.get("imageList") or []):
                if not isinstance(e, dict) or not isinstance(e.get("path"), str):
                    out.append(f"{w}.imageList[{j}]: object with string 'path' required")
                else:
                    rel_path(e["path"], f"{w}.imageList[{j}].path", out)
            if isinstance(c.get("id"), str):
                if c["id"] in ids:
                    out.append(f"{w}: duplicate card id {c['id']}")
                ids[c["id"]] = c
                base = f"{c.get('album')}:{c.get('page')}:{c.get('slot')}"
                m = re.fullmatch(re.escape(base) + r"(?:#(\d+))?", c["id"])
                if not m:
                    out.append(f"{w}: id {c['id']!r} must equal '<album>:<page>:<slot>' (or '<album>:<page>:<slot>#<n>' for a stacked card)")
                elif m.group(1) is not None:
                    n = int(m.group(1))
                    if n < 2 or c.get("stackIndex") != n:
                        out.append(f"{w}: stacked card id {c['id']!r} needs n >= 2 and stackIndex == n (found stackIndex {c.get('stackIndex')!r})")
                elif c.get("stackIndex") is not None:
                    out.append(f"{w}: stackIndex is only allowed on a stacked card (id '<album>:<page>:<slot>#<n>')")
    listed = set()  # stacked card ids named by some page's stacks
    for i, a in enumerate(doc.get("albums") or []):
        w = f"albums[{i}]"
        if not check_obj(a, ALBUM_T, REQ["album"], w, out):
            continue
        if a.get("coverPath"):
            rel_path(a["coverPath"], w + ".coverPath", out)
        for j, p in enumerate(a.get("pages") or []):
            pw = f"{w}.pages[{j}]"
            if not check_obj(p, PAGE_T, REQ["page"], pw, out):
                continue
            for k in ("rows", "cols"):
                if p.get(k) is not None and (not isinstance(p[k], int) or isinstance(p[k], bool) or p[k] < 1):
                    out.append(f"{pw}: '{k}' must be an integer >= 1")
            single = str(p.get("layout") or "").lower() == "single"
            want = 1 if single else (p.get("rows") or 3) * (p.get("cols") or 3)
            if isinstance(p.get("slots"), list) and len(p["slots"]) != want:
                out.append(f"{pw}: needs {want} slots ({'single' if single else 'rows x cols'}), has {len(p['slots'])}")
            for s in p.get("slots") or []:
                if isinstance(s, str):
                    if s not in ids:
                        out.append(f"{pw}: slot refers to unknown card id {s!r}")
                    elif "#" in s:
                        out.append(f"{pw}: slots[] holds only front cards; stacked card {s!r} belongs in stacks")
                elif not isinstance(s, dict):
                    out.append(f"{pw}: a slot must be a card id string or an object {{type, notes}}")
            seen_slots = set()
            for k_, st in enumerate(p.get("stacks") or []):
                sw = f"{pw}.stacks[{k_}]"
                if not isinstance(st, dict):
                    out.append(f"{sw}: must be an object {{slot, cardIds}}")
                    continue
                sl = st.get("slot")
                if not isinstance(sl, int) or isinstance(sl, bool) or not 1 <= sl <= want:
                    out.append(f"{sw}: 'slot' must be an int between 1 and {want} (the page's pockets), found {sl!r}")
                    continue
                if sl in seen_slots:
                    out.append(f"{sw}: slot {sl} is listed twice")
                seen_slots.add(sl)
                cids = st.get("cardIds")
                if not isinstance(cids, list) or not cids or not all(isinstance(x, str) for x in cids):
                    out.append(f"{sw}: 'cardIds' must be a non-empty array of card id strings")
                    continue
                front = f"{a.get('id')}:{p.get('page')}:{sl}"
                slots_ = p.get("slots") or []
                if not (len(slots_) >= sl and slots_[sl - 1] == front and front in ids):
                    out.append(f"{sw}: pocket {sl} has stacked cards but its front card {front!r} is not in slots[]/cards[]")
                for x in cids:
                    if not x.startswith(front + "#"):
                        out.append(f"{sw}: card id {x!r} is not a stacked card of {front!r} ('{front}#<n>')")
                    elif x not in ids:
                        out.append(f"{sw}: refers to unknown card id {x!r}")
                    listed.add(x)
                ns = [int(x.split("#")[1]) for x in cids if re.fullmatch(re.escape(front) + r"#\d+", x)]
                if ns != sorted(ns) or len(set(ns)) != len(ns):
                    out.append(f"{sw}: cardIds must be listed front to back (increasing #n) without repeats")
    for cid in ids:
        if "#" in cid and cid not in listed:
            out.append(f"{cid}: stacked card is not listed in its page's stacks")
    images = doc.get("images")
    if folder:
        for c in doc.get("cards") or []:
            for k in ("photoPath", "refPath"):
                if c.get(k) and not os.path.exists(os.path.join(folder, c[k])):
                    out.append(f"{c.get('id')}: {k} file not found: {c[k]}")
        for g in doc.get("connectingArt") or []:
            if g.get("image") and not os.path.exists(os.path.join(folder, g["image"])):
                out.append(f"connectingArt {g.get('slug')}: image file not found: {g['image']}")
        for a in doc.get("albums") or []:
            if a.get("coverPath") and not os.path.exists(os.path.join(folder, a["coverPath"])):
                out.append(f"{a.get('id')}: cover file not found: {a['coverPath']}")
    return out


def check_hidden(doc, folder):
    """Optional card key `hiddenDetail`: {title, text, path}, all strings, path an existing relative image."""
    out = []
    for c in doc.get("cards") or []:
        h = c.get("hiddenDetail")
        if h is None:
            continue
        if not isinstance(h, dict) or not all(isinstance(h.get(k), str) and h.get(k) for k in ("title", "text", "path")):
            out.append(f"{c.get('id')}: hiddenDetail must be an object with strings title, text, path")
        else:
            rel_path(h["path"], f"{c.get('id')}.hiddenDetail.path", out)
            if folder and not os.path.exists(os.path.join(folder, h["path"])):
                out.append(f"{c.get('id')}: hiddenDetail file not found: {h['path']}")
    return out


def doc_sync(doc, text):
    """Every key the exporter really writes (root, album, page, card, image entry) must be named in APP-FORMAT.md."""
    seen = {"root": set(doc), "album": set(), "page": set(), "card": set(), "imageList entry": set()}
    for a in doc.get("albums") or []:
        seen["album"].update(a)
        for p in a.get("pages") or []:
            seen["page"].update(p)
    for c in doc.get("cards") or []:
        seen["card"].update(c)
        for e in c.get("imageList") or []:
            if isinstance(e, dict):
                seen["imageList entry"].update(e)
    return [f"APP-FORMAT.md does not mention {kind} key '{k}' (the exporter writes it): document it there" for kind, ks in seen.items() for k in sorted(ks) if "`" + k + "`" not in text and "`" + k + " " not in text and not re.search(r"`[^`]*\b" + re.escape(k) + r"\b[^`]*`", text)]


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "menagerie", "collection.json")
    try:
        doc = json.load(open(p))
    except (OSError, ValueError) as e:
        sys.exit(f"cannot read {p}: {e}")
    probs = check(doc, os.path.dirname(os.path.abspath(p))) + check_hidden(doc, os.path.dirname(os.path.abspath(p)))
    # the written contract must keep up with the exporter (only when the project has its APP-FORMAT.md)
    spec = os.path.join(ROOT, "APP-FORMAT.md")
    if os.path.exists(spec):
        probs += doc_sync(doc, open(spec, encoding="utf8").read())
    else:
        probs.append("APP-FORMAT.md is missing from the project root")
    for x in probs[:50]:
        print("  -", x)
    print(f"app format check: {'OK' if not probs else str(len(probs)) + ' problem(s)'} ({len(doc.get('cards') or [])} cards, {len(doc.get('albums') or [])} albums)")
    sys.exit(1 if probs else 0)


if __name__ == "__main__":
    main()
